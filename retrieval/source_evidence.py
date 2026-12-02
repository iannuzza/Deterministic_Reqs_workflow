"""Revision-bound source evidence stored in the local RAG database."""

from __future__ import annotations

import base64
import hashlib
import json
import math
import re
import sqlite3
from io import BytesIO
from pathlib import Path

import pymupdf
from PIL import Image, ImageChops
from retrieval.index_store import rag_database_path


_SCHEMA = """
CREATE TABLE IF NOT EXISTS source_evidence_revisions(
    source_file TEXT NOT NULL, sha256 TEXT NOT NULL, pdf_bytes BLOB NOT NULL,
    page_count INTEGER NOT NULL, metadata_json TEXT NOT NULL,
    PRIMARY KEY(source_file, sha256));
CREATE TABLE IF NOT EXISTS source_evidence_heads(
    source_file TEXT PRIMARY KEY, sha256 TEXT NOT NULL, size INTEGER NOT NULL,
    mtime_ns INTEGER NOT NULL, ctime_ns INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS source_evidence_pages(
    source_file TEXT NOT NULL, sha256 TEXT NOT NULL, page INTEGER NOT NULL,
    text TEXT NOT NULL, layout_json TEXT NOT NULL, vector_json TEXT NOT NULL,
    page_png BLOB NOT NULL, geometry_json TEXT NOT NULL,
    PRIMARY KEY(source_file, sha256, page));
CREATE VIRTUAL TABLE IF NOT EXISTS source_evidence_text_fts
    USING fts5(source_file UNINDEXED, sha256 UNINDEXED, page UNINDEXED, text);
"""


def _json_value(value):
    if isinstance(value, bytes):
        return {"encoding": "base64", "data": base64.b64encode(value).decode("ascii")}
    if isinstance(value, (pymupdf.Rect, pymupdf.Point, pymupdf.Quad)):
        return list(value)
    raise TypeError("Unsupported source-graphics value: " + type(value).__name__)


def decode_cached_raster(block: dict) -> Image.Image:
    """Replay legacy bitmap/mask pixels for unchanged historical asset bindings."""
    encoded = block.get("image", {})
    if encoded.get("encoding") != "base64":
        raise ValueError("Cached embedded raster bytes are unavailable; no PDF fallback is permitted.")
    with Image.open(BytesIO(base64.b64decode(encoded["data"], validate=True))) as original:
        image = original.convert("RGBA")
    try:
        encoded_mask = block.get("mask")
        if encoded_mask:
            if encoded_mask.get("encoding") != "base64":
                raise ValueError("The cached raster transparency mask has no valid byte encoding.")
            with Image.open(BytesIO(base64.b64decode(encoded_mask["data"], validate=True))) as original_mask:
                mask = original_mask.convert("L")
            try:
                if mask.size != image.size:
                    raise ValueError("Cached raster and transparency-mask dimensions differ.")
                with image.getchannel("A") as alpha, ImageChops.multiply(alpha, mask) as combined:
                    image.putalpha(combined)
            finally:
                mask.close()
        with Image.new("RGBA", image.size, "white") as background:
            return Image.alpha_composite(background, image).convert("RGB")
    finally:
        image.close()


def cache_pdf_source(database: Path, source: Path, source_file: str) -> dict:
    """Ingestion only. An unchanged source is reused without reading or parsing it."""
    database.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database)
    try:
        connection.executescript(_SCHEMA)
        stat = source.stat()
        head = connection.execute(
            "SELECT sha256,size,mtime_ns,ctime_ns FROM source_evidence_heads WHERE source_file=?",
            (source_file,),
        ).fetchone()
        if head and head[1:] == (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns):
            return {"source_file": source_file, "sha256": head[0], "status": "reused", "pdf_parsed": False}
        data = source.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        existing = connection.execute(
            "SELECT page_count FROM source_evidence_revisions WHERE source_file=? AND sha256=?",
            (source_file, digest),
        ).fetchone()
        with connection:
            if existing is None:
                with pymupdf.open(stream=data, filetype="pdf") as document:
                    if document.needs_pass:
                        raise ValueError("Encrypted source PDF requires an explicit ingestion password.")
                    metadata = {
                        "pdf_metadata": document.metadata, "toc": document.get_toc(),
                        "extraction": "native text, layout, embedded raster data, vector primitives, full-page PNG",
                        "ocr_status": "NOT_CHECKED", "semantic_interpretation": "NOT_CHECKED",
                    }
                    connection.execute(
                        "INSERT INTO source_evidence_revisions VALUES (?,?,?,?,?)",
                        (source_file, digest, data, len(document), json.dumps(metadata)),
                    )
                    for number, page in enumerate(document, 1):
                        text = page.get_text("text", sort=True)
                        layout = json.dumps(page.get_text("dict"), default=_json_value)
                        vectors = json.dumps(page.get_drawings(), default=_json_value)
                        png = page.get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5), alpha=False).tobytes("png")
                        connection.execute(
                            "INSERT INTO source_evidence_pages VALUES (?,?,?,?,?,?,?,?)",
                            (source_file, digest, number, text, layout, vectors, png,
                             json.dumps({"rect": list(page.rect), "rotation": page.rotation, "render_scale": 1.5})),
                        )
                        connection.execute(
                            "INSERT INTO source_evidence_text_fts VALUES (?,?,?,?)",
                            (source_file, digest, number, text),
                        )
            after = source.stat()
            if (after.st_size, after.st_mtime_ns, after.st_ctime_ns) != (
                stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns,
            ):
                raise ValueError("Source PDF changed during evidence ingestion; no new revision installed.")
            connection.execute(
                "INSERT OR REPLACE INTO source_evidence_heads VALUES (?,?,?,?,?)",
                (source_file, digest, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns),
            )
        return {
            "source_file": source_file, "sha256": digest,
            "status": "imported" if existing is None else "reused_revision",
            "pdf_parsed": existing is None,
        }
    finally:
        connection.close()


def merge_source_evidence(database: Path, existing_database: Path) -> dict:
    """Consolidate an existing evidence cache without touching any PDF file."""
    if database.resolve() == existing_database.resolve():
        return {"database": str(database), "imported_revisions": 0}
    original = sqlite3.connect(existing_database.resolve().as_uri() + "?mode=ro", uri=True)
    original.row_factory = sqlite3.Row
    database.parent.mkdir(parents=True, exist_ok=True)
    target = sqlite3.connect(database)
    try:
        if not original.execute(
            "SELECT 1 FROM sqlite_master WHERE name='source_evidence_revisions'",
        ).fetchone():
            raise ValueError("The selected database has no source evidence cache to consolidate.")
        target.executescript(_SCHEMA)
        imported = 0
        with target:
            for revision in original.execute("SELECT * FROM source_evidence_revisions"):
                identity = (revision["source_file"], revision["sha256"])
                present = target.execute(
                    "SELECT pdf_bytes,page_count FROM source_evidence_revisions WHERE source_file=? AND sha256=?",
                    identity,
                ).fetchone()
                if present:
                    if present != (revision["pdf_bytes"], revision["page_count"]):
                        raise ValueError("Conflicting cached source revisions; no evidence was overwritten.")
                    if target.execute(
                        "SELECT COUNT(*) FROM source_evidence_pages WHERE source_file=? AND sha256=?", identity,
                    ).fetchone()[0] != revision["page_count"]:
                        raise ValueError("The destination cache contains an incomplete source revision.")
                    continue
                if hashlib.sha256(revision["pdf_bytes"]).hexdigest() != revision["sha256"]:
                    raise ValueError("Cached source bytes do not match their source revision hash.")
                pages = original.execute(
                    "SELECT * FROM source_evidence_pages WHERE source_file=? AND sha256=? ORDER BY page", identity,
                ).fetchall()
                if [page["page"] for page in pages] != list(range(1, revision["page_count"] + 1)):
                    raise ValueError("The selected source cache has missing pages.")
                target.execute(
                    "INSERT INTO source_evidence_revisions VALUES (?,?,?,?,?)",
                    (revision["source_file"], revision["sha256"], revision["pdf_bytes"],
                     revision["page_count"], revision["metadata_json"]),
                )
                for page in pages:
                    target.execute(
                        "INSERT INTO source_evidence_pages VALUES (?,?,?,?,?,?,?,?)",
                        tuple(page[name] for name in (
                            "source_file", "sha256", "page", "text", "layout_json", "vector_json", "page_png", "geometry_json",
                        )),
                    )
                    target.execute("INSERT INTO source_evidence_text_fts VALUES (?,?,?,?)", (
                        page["source_file"], page["sha256"], page["page"], page["text"],
                    ))
                imported += 1
            for head in original.execute("SELECT * FROM source_evidence_heads"):
                present = target.execute(
                    "SELECT sha256 FROM source_evidence_heads WHERE source_file=?", (head["source_file"],),
                ).fetchone()
                if present and present[0] != head["sha256"]:
                    raise ValueError("Different current source revisions require explicit ingestion selection.")
                target.execute("INSERT OR IGNORE INTO source_evidence_heads VALUES (?,?,?,?,?)", tuple(
                    head[name] for name in ("source_file", "sha256", "size", "mtime_ns", "ctime_ns")
                ))
        return {"database": str(database), "imported_revisions": imported}
    finally:
        target.close()
        original.close()


def cached_figure_image(
    database: Path, source_file: str, source_sha256: str, page: int,
    region: list[float], *, regions: list[dict] | None = None,
) -> Image.Image:
    """Crop exact revision-bound RAG pixels; never rerender the source PDF."""
    if regions is not None:
        if not regions:
            raise ValueError("A figure image needs at least one source region.")
        parts = []
        try:
            for part in regions:
                if type(part.get("page")) is not int or part["page"] < 1 or not isinstance(part.get("region"), list):
                    raise ValueError("Figure image regions need an exact source page and coordinate list.")
                parts.append(cached_figure_image(
                    database, source_file, source_sha256, part["page"], part["region"],
                ))
            image = Image.new("RGB", (max(part.width for part in parts), sum(part.height for part in parts)), "white")
            offset = 0
            edge_bands = []
            for part in parts:
                left = (image.width - part.width) // 2
                image.paste(part, (left, offset))
                edge_bands.extend(
                    (x0 + left, y0 + offset, x1 + left, y1 + offset)
                    for x0, y0, x1, y1 in part.info.get("source_clip_edge_bands", [])
                )
                offset += part.height
            image.info["source_clip_edge_bands"] = edge_bands
            return image
        finally:
            for part in parts:
                part.close()
    connection = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        if not connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='source_evidence_pages'",
        ).fetchone():
            raise ValueError("Source images are not cached. Run the one-time source-cache ingestion first.")
        stored = connection.execute(
            "SELECT page_png,geometry_json FROM source_evidence_pages WHERE source_file=? AND sha256=? AND page=?",
            (source_file, source_sha256, page),
        ).fetchone()
    finally:
        connection.close()
    if stored is None:
        raise ValueError("The reviewed figure's source revision/page is not in the RAG evidence cache.")
    if len(region) != 4 or any(not math.isfinite(value) for value in region):
        raise ValueError("The reviewed figure region has invalid coordinates.")
    scale = json.loads(stored[1])["render_scale"]
    with Image.open(BytesIO(stored[0])) as cached:
        box = (
            max(0, math.floor(region[0] * scale)), max(0, math.floor(region[1] * scale)),
            min(cached.width, math.ceil(region[2] * scale)), min(cached.height, math.ceil(region[3] * scale)),
        )
        if box[2] <= box[0] or box[3] <= box[1]:
            raise ValueError("The reviewed figure region is outside the cached source page.")
        image = cached.crop(box).convert("RGB")
        inside = (
            min(image.width, max(0, math.ceil(region[0] * scale) - box[0])),
            min(image.height, max(0, math.ceil(region[1] * scale) - box[1])),
            min(image.width, max(0, math.floor(region[2] * scale) - box[0])),
            min(image.height, max(0, math.floor(region[3] * scale) - box[1])),
        )
        bands = [
            (0, 0, image.width, inside[1]),
            (0, inside[3], image.width, image.height),
            (0, inside[1], inside[0], inside[3]),
            (inside[2], inside[1], image.width, inside[3]),
        ]
        image.info["source_clip_edge_bands"] = [
            band for band in bands if band[0] < band[2] and band[1] < band[3]
        ]
        return image


def verify_cached_figure(
    database: Path, source_file: str, source_sha256: str, page: int,
    region: list[float], image_path: Path, *, regions: list[dict] | None = None,
) -> None:
    """Verify a local image against RAG pixels, without reopening the source PDF."""
    with cached_figure_image(database, source_file, source_sha256, page, region, regions=regions) as crop, \
            Image.open(image_path) as actual:
        rendered = actual.convert("RGB")
        if crop.size != rendered.size or crop.tobytes() != rendered.tobytes():
            raise ValueError("The figure image differs from the original source pixels cached in RAG.")


def cached_native_figure_image(
    database: Path, source_file: str, source_sha256: str, page: int, region: list[float],
) -> Image.Image:
    """Replay legacy native assets; new publication uses full source composition."""
    from retrieval.source_context import retrieve_page_evidence

    data = retrieve_page_evidence(database, source_file, source_sha256, page)
    candidates = [block for block in data["layout"].get("blocks", [])
                  if block.get("type") == 1 and len(block.get("bbox", [])) == 4
                  and len(region) == 4
                  and all(math.isfinite(value) for value in region)
                  and all(abs(left - right) <= 1e-6 for left, right in zip(block["bbox"], region))]
    if len(candidates) != 1:
        raise ValueError("The requested region does not identify one exact cached native raster.")
    return decode_cached_raster(candidates[0])


CURRENT_RENDER_POLICY = "cached-pdf-native-density-visible-strokes-v2"
LEGACY_RENDER_POLICY = "cached-pdf-native-density-minimum-300dpi-v1"


def verify_rendered_figure_fidelity(
    database: Path, source_file: str, source_sha256: str, regions: list[dict], image: Image.Image,
) -> dict:
    from retrieval.render_fidelity import require_render_fidelity

    if not regions:
        raise ValueError("Rendering verification requires exact source regions.")
    first = regions[0]
    with cached_figure_image(database, source_file, source_sha256, first["page"], first["region"],
                             regions=regions) as reference:
        with Image.new("L", reference.size, 255) as mask:
            for band in reference.info.get("source_clip_edge_bands", []):
                mask.paste(0, band)
            return require_render_fidelity(reference, image, comparison_mask=mask)


def cached_publication_figure_image(
    database: Path, source_file: str, source_sha256: str, regions: list[dict], *,
    render_policy: str = CURRENT_RENDER_POLICY,
    allow_rendering_warning: bool = False,
) -> tuple[Image.Image, dict]:
    """Render the complete cached PDF composition for every new figure."""
    from retrieval.render_fidelity import RenderFidelityError

    if not regions:
        raise ValueError("Native publication requires reviewed source regions.")
    if render_policy not in {CURRENT_RENDER_POLICY, LEGACY_RENDER_POLICY}:
        raise ValueError("Unsupported source rendering policy.")

    def intersects(left, right) -> bool:
        return (max(left[0], right[0]) < min(left[2], right[2])
                and max(left[1], right[1]) < min(left[3], right[3]))

    connection = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        stored = connection.execute(
            "SELECT pdf_bytes FROM source_evidence_revisions WHERE source_file=? AND sha256=?",
            (source_file, source_sha256),
        ).fetchone()
    finally:
        connection.close()
    if stored is None:
        raise ValueError("Native-resolution publication requires the exact source PDF bytes in RAG; no file fallback.")
    if hashlib.sha256(stored[0]).hexdigest() != source_sha256:
        raise ValueError("Cached source PDF bytes differ from the approved source revision.")
    parts = []
    try:
        with pymupdf.open(stream=stored[0], filetype="pdf") as document:
            scale = 300 / 72 if render_policy == LEGACY_RENDER_POLICY else 0.0
            for part in regions:
                if type(part.get("page")) is not int or not 1 <= part["page"] <= len(document):
                    raise ValueError("Native publication source page is invalid.")
                box = part["region"]
                if (len(box) != 4 or any(not math.isfinite(value) for value in box)
                        or box[0] >= box[2] or box[1] >= box[3]):
                    raise ValueError("Native publication source region is invalid.")
                page = document[part["page"] - 1]
                if not page.rect.contains(pymupdf.Rect(box)):
                    raise ValueError("Native publication region exceeds the cached source page.")
                for image in page.get_image_info():
                    bounds = image["bbox"]
                    if (bounds[0] < bounds[2] and bounds[1] < bounds[3] and intersects(bounds, box)):
                        scale = max(scale, image["width"] / (bounds[2] - bounds[0]),
                                    image["height"] / (bounds[3] - bounds[1]))
            if scale == 0:
                scale = 300 / 72
            elif render_policy == CURRENT_RENDER_POLICY:
                scale = math.ceil(scale)
            sizes = [(math.ceil((part["region"][2] - part["region"][0]) * scale + 1),
                      math.ceil((part["region"][3] - part["region"][1]) * scale + 1))
                     for part in regions]
            pixels = max(width for width, _height in sizes) * sum(height for _width, height in sizes)
            if pixels > 100_000_000:
                raise ValueError("Native publication exceeds the 100-megapixel safety budget; no downsampling applied.")
            for part in regions:
                pixmap = document[part["page"] - 1].get_pixmap(
                    matrix=pymupdf.Matrix(scale, scale), clip=pymupdf.Rect(part["region"]),
                    colorspace=pymupdf.csRGB, alpha=False, annots=True,
                )
                parts.append(Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples))
        combined = Image.new("RGB", (max(part.width for part in parts), sum(part.height for part in parts)), "white")
        offset = 0
        for part in parts:
            combined.paste(part, ((combined.width - part.width) // 2, offset))
            offset += part.height
        try:
            fidelity = verify_rendered_figure_fidelity(
                database, source_file, source_sha256, regions, combined)
        except RenderFidelityError as exc:
            if not allow_rendering_warning:
                combined.close()
                raise
            fidelity = exc.report
        except ValueError:
            combined.close()
            raise
        metadata = {
            "image_source": "cached_source_native_render", "render_scale": scale,
            "render_policy": render_policy,
        }
        if render_policy == CURRENT_RENDER_POLICY or allow_rendering_warning:
            metadata["render_fidelity"] = fidelity
        return combined, metadata
    finally:
        for part in parts:
            part.close()


def propose_cached_figure_crop(
    database: Path, source_file: str, source_sha256: str, page: int,
    caption: str, region: list[float], *, regions: list[dict] | None = None,
) -> dict:
    from retrieval.source_context import retrieve_page_evidence

    data = retrieve_page_evidence(database, source_file, source_sha256, page)
    normalize = lambda value: re.sub(r"^(figure\s+\d+)\s*:\s*", r"\1 ", " ".join(value.split()).casefold())
    lines = [line for block in data["layout"].get("blocks", []) for line in block.get("lines", [])]
    captions = [line["bbox"] for line in lines
                if normalize("".join(span.get("text", "") for span in line.get("spans", []))) == normalize(caption)]
    result = {"authority": False, "review_required": True, "source_file": source_file,
              "source_sha256": source_sha256, "page": page, "caption": caption,
              "previous_region": region, "rule": "unique-native-raster-before-caption-v1"}
    if len(captions) != 1:
        return {**result, "status": "unresolved", "reason": "Caption is not unique in cached native layout."}
    if regions is not None:
        proposal = _propose_caption_bound_graphics(
            database, source_file, source_sha256, page, captions[0], regions, result,
        )
        return _refine_cached_crop_text(database, source_file, source_sha256, proposal)
    candidates = [block["bbox"] for block in data["layout"].get("blocks", [])
                  if block.get("type") == 1 and block.get("bbox")
                  and block["bbox"][3] <= captions[0][1]
                  and max(block["bbox"][0], region[0]) < min(block["bbox"][2], region[2])
                  and max(block["bbox"][1], region[1]) < min(block["bbox"][3], region[3])
                  and max(block["bbox"][0], captions[0][0]) < min(block["bbox"][2], captions[0][2])]
    if len(candidates) != 1:
        proposal = _propose_caption_bound_graphics(
            database, source_file, source_sha256, page, captions[0],
            [{"page": page, "region": region}], result,
        )
    else:
        proposal = {**result, "status": "proposed", "regions": [{"page": page, "region": candidates[0]}],
                    "caption_match_rule": "exact-text-with-optional-figure-number-colon",
                    "reason": "Exact cached raster bounds; review must confirm all diagram labels and overlays are retained."}
    return _refine_cached_crop_text(database, source_file, source_sha256, proposal)


def _refine_cached_crop_text(database: Path, source_file: str, source_sha256: str, proposal: dict) -> dict:
    from retrieval.source_context import retrieve_page_evidence

    if proposal["status"] != "proposed":
        return proposal
    refined = []
    for part in proposal["regions"]:
        data = retrieve_page_evidence(database, source_file, source_sha256, part["page"])
        original = part["region"]
        box = list(original)
        pixel = 1 / data["geometry"]["render_scale"]
        for block in data["layout"].get("blocks", []):
            for line in block.get("lines", []):
                text = "".join(span.get("text", "") for span in line.get("spans", [])).strip()
                rect = line["bbox"]
                if (not text or max(rect[0], original[0]) >= min(rect[2], original[2])
                        or max(rect[1], original[1]) >= min(rect[3], original[3])):
                    continue
                center_y = (rect[1] + rect[3]) / 2
                if center_y < original[1]:
                    box[1] = max(box[1], rect[3] + pixel)
                elif center_y > original[3]:
                    box[3] = min(box[3], rect[1] - pixel)
                elif re.match(r"^(?:Figure|Fig\.?|Table)\s+\d+\b", text, re.I):
                    return {**proposal, "status": "unresolved",
                            "reason": "Source caption overlaps the proposed artwork; explicit boundary review required."}
                else:
                    box = [min(box[0], rect[0]), min(box[1], rect[1]),
                           max(box[2], rect[2]), max(box[3], rect[3])]
        lines = [(line["bbox"], "".join(span.get("text", "") for span in line.get("spans", [])).strip())
                 for block in data["layout"].get("blocks", []) for line in block.get("lines", [])]
        previous = None
        while previous != box:
            previous = list(box)
            for rect, text in lines:
                if (not text or not original[1] <= (rect[1] + rect[3]) / 2 <= original[3]
                        or max(rect[0], box[0]) >= min(rect[2], box[2])):
                    continue
                if re.match(r"^(?:Figure|Fig\.?|Table)\s+\d+\b", text, re.I):
                    return {**proposal, "status": "unresolved",
                            "reason": "Source caption overlaps the proposed artwork; explicit boundary review required."}
                box = [min(box[0], rect[0]), min(box[1], rect[1]),
                       max(box[2], rect[2]), max(box[3], rect[3])]
        refined.append({"page": part["page"], "region": box})
    if refined == proposal["regions"]:
        return proposal
    return {**proposal, "regions": refined, "rule": "caption-bounded-cached-graphics-v2",
            "reason": "Complete intersecting internal labels retained; clipped external edge prose excluded. Human review required."}


def _propose_caption_bound_graphics(
    database: Path, source_file: str, source_sha256: str, caption_page: int,
    caption_box: list[float], reviewed_regions: list[dict], result: dict,
) -> dict:
    from retrieval.source_context import retrieve_page_evidence

    def valid(box) -> bool:
        return (isinstance(box, (tuple, list)) and len(box) == 4
                and all(math.isfinite(value) for value in box)
                and box[0] <= box[2] and box[1] <= box[3])

    selected = []
    for part in reviewed_regions:
        data = retrieve_page_evidence(database, source_file, source_sha256, part["page"])
        bounds = part["region"]
        if not valid(bounds):
            raise ValueError("Reviewed figure region has invalid cached geometry.")
        lines = [(line["bbox"], "".join(span.get("text", "") for span in line.get("spans", [])).strip())
                 for block in data["layout"].get("blocks", []) for line in block.get("lines", [])]
        top, bottom = bounds[1], bounds[3]
        if part["page"] == caption_page:
            bottom = min(bottom, caption_box[1])
            previous_captions = [box[3] for box, text in lines
                                 if re.match(r"^(?:Figure|Fig\.?|Table)\s+\d+\b", text, re.I)
                                 and box[3] <= caption_box[1]]
            top = max([top, *previous_captions])
        def eligible(box) -> bool:
            return (valid(box) and box[1] >= top and box[3] <= bottom
                    and max(box[0], bounds[0]) < min(box[2], bounds[2]))

        rasters = [block["bbox"] for block in data["layout"].get("blocks", [])
                   if block.get("type") == 1 and eligible(block.get("bbox"))]
        graphics = rasters or [vector["rect"] for vector in data["vectors"]
                               if eligible(vector.get("rect"))]
        if not graphics:
            continue
        # Work back from the caption to the last vertically connected artwork group.
        graphics.sort(key=lambda box: box[3], reverse=True)
        group = [graphics[0]]
        group_top = graphics[0][1]
        for box in graphics[1:]:
            if box[3] < group_top - 12:
                break
            group.append(box)
            group_top = min(group_top, box[1])
        box = [min(item[0] for item in group), min(item[1] for item in group),
               max(item[2] for item in group), max(item[3] for item in group)]
        if box[2] - box[0] < 20 or box[3] - box[1] < 10:
            continue
        labels = [line_box for line_box, text in lines if text and valid(line_box)
                  and line_box[1] >= top and line_box[3] <= bottom
                  and not re.match(r"^(?:Figure|Fig\.?|Table)\s+\d+\b", text, re.I)
                  and line_box[1] < box[3] + 4 and line_box[3] > box[1] - 4
                  and line_box[0] < box[2] + 12 and line_box[2] > box[0] - 12]
        if labels:
            box = [min(box[0], *(item[0] for item in labels)),
                   min(box[1], *(item[1] for item in labels)),
                   max(box[2], *(item[2] for item in labels)),
                   max(box[3], *(item[3] for item in labels))]
        page_bounds = data["geometry"]["rect"]
        box = [max(page_bounds[0], box[0] - 1), max(top, box[1] - 1),
               min(page_bounds[2], box[2] + 1), min(bottom, box[3] + 1)]
        selected.append({"page": part["page"], "region": box})
    if not selected:
        return {**result, "status": "unresolved", "reason": "No caption-bound artwork in the reviewed cached regions."}
    return {**result, "status": "proposed", "regions": selected,
            "rule": "caption-bounded-cached-graphics-v2",
            "reason": "Cached artwork bounds and overlapping labels, excluding source captions; human review required."}


def resolve_cached_figure_regions(
    database: Path, source_file: str, source_sha256: str, page: int,
    caption: str, region: list[float],
) -> dict:
    """Check caption-leading graphical pages against rendered RAG evidence."""
    from PIL import ImageChops, ImageDraw
    from retrieval.source_context import retrieve_page_evidence

    data = retrieve_page_evidence(database, source_file, source_sha256, page)
    normalize = lambda text: " ".join(text.split()).casefold()
    lines = [line for block in data["layout"].get("blocks", []) for line in block.get("lines", [])]
    captions = [line["bbox"] for line in lines
                if normalize("".join(span["text"] for span in line.get("spans", []))) == normalize(caption)]
    if len(captions) != 1:
        return {"status": "not_resolved", "reason": "Caption is not unique in cached native layout."}
    box = captions[0]
    before = ["".join(span["text"] for span in line.get("spans", [])).strip()
              for line in lines if line["bbox"][3] <= box[1]]
    if any(text and not text.isdigit() for text in before):
        return {"status": "not_applicable", "reason": "Caption follows source prose or another labelled panel."}
    scale = data["geometry"]["render_scale"]
    with Image.open(BytesIO(data["page_png"])) as original:
        pixels = original.convert("RGB")
    try:
        with Image.new("RGB", pixels.size, "white") as white:
            mask = ImageChops.difference(pixels, white).convert("L").point(lambda value: 255 if value > 4 else 0)
        try:
            draw = ImageDraw.Draw(mask)
            for line in lines:
                coords = line["bbox"]
                draw.rectangle([coords[0] * scale - 2, coords[1] * scale - 2,
                                coords[2] * scale + 2, coords[3] * scale + 2], fill=0)
            rasters = [block["bbox"] for block in data["layout"].get("blocks", []) if block.get("type") == 1]
            body_top = min((rect[1] for rect in rasters), default=data["geometry"]["rect"][3])
            for vector in data["vectors"]:
                rect = vector.get("rect")
                if rect and rect[3] <= min(body_top, data["geometry"]["rect"][3] * .15):
                    draw.rectangle([rect[0] * scale - 2, rect[1] * scale - 2,
                                    rect[2] * scale + 2, rect[3] * scale + 2], fill=0)
            draw.rectangle([0, math.ceil(box[1] * scale), mask.width, mask.height], fill=0)
            body_pixels = mask.histogram()[255]
            draw.rectangle([math.floor(region[0] * scale), math.floor(region[1] * scale),
                            math.ceil(region[2] * scale) - 1, math.ceil(region[3] * scale) - 1], fill=0)
            missed = mask.histogram()[255]
        finally:
            mask.close()
    finally:
        pixels.close()
    if body_pixels:
        if not missed:
            return {"status": "verified", "reason": "Rendered graphical prefix is inside the existing crop."}
        return {"status": "repair_needed", "reason": "Rendered diagram extends outside native crop bounds.",
                "missed_graphical_pixels": missed,
                "regions": [{"page": page, "region": [0, 0, data["geometry"]["rect"][2], box[3]]}]}
    if page > 1:
        previous = retrieve_page_evidence(database, source_file, source_sha256, page - 1)
        texts = [text.strip() for text in previous["text"].splitlines() if text.strip()]
        bounds = previous["geometry"]["rect"]
        images = [block for block in previous["layout"].get("blocks", []) if block.get("type") == 1
                  and block["bbox"][2] - block["bbox"][0] > (bounds[2] - bounds[0]) * .2
                  and block["bbox"][3] - block["bbox"][1] > (bounds[3] - bounds[1]) * .2]
        if texts and all(text.isdigit() for text in texts) and len(images) == 1:
            return {"status": "repair_needed", "reason": "Diagram precedes its caption on the previous source page.",
                    "regions": [{"page": page - 1, "region": bounds}, {"page": page, "region": box}]}
    return {"status": "not_resolved", "reason": "No unique rendered diagram precedes this caption."}


def cached_caption_image_point(
    database: Path, source_file: str, source_sha256: str,
    page: int, caption_box: list[float], regions: list[dict],
) -> tuple[float, float]:
    from retrieval.source_context import retrieve_page_evidence

    sizes, matches = [], []
    for index, part in enumerate(regions):
        data = retrieve_page_evidence(database, source_file, source_sha256, part["page"])
        with cached_figure_image(database, source_file, source_sha256, part["page"], part["region"]) as image:
            sizes.append(image.size)
        x, y = (caption_box[0] + caption_box[2]) / 2, (caption_box[1] + caption_box[3]) / 2
        rect = part["region"]
        if part["page"] == page and rect[0] <= x <= rect[2] and rect[1] <= y <= rect[3]:
            scale = data["geometry"]["render_scale"]
            matches.append((index, x * scale - max(0, math.floor(rect[0] * scale)),
                            y * scale - max(0, math.floor(rect[1] * scale))))
    if len(matches) != 1:
        raise ValueError("The caption must belong to exactly one cached image region.")
    width, height = max(size[0] for size in sizes), sum(size[1] for size in sizes)
    index, x, y = matches[0]
    return ((x + (width - sizes[index][0]) // 2) / width,
            (y + sum(size[1] for size in sizes[:index])) / height)


def source_identity(repo_root: Path, source: Path) -> str:
    source = source.resolve()
    try:
        return source.relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        return source.as_posix()


def read_source_page_texts(repo_root: Path, source: Path) -> list[str]:
    """Source-import boundary: cache once, then obtain all text through RAG."""
    from retrieval.source_context import retrieve_source_context

    database = rag_database_path(repo_root)
    identity = source_identity(repo_root, source)
    cached = cache_pdf_source(database, source, identity)
    result = retrieve_source_context(
        repo_root, identity, database_path=database, source_sha256=cached["sha256"],
    )
    if result["status"] != "INDEXED":
        raise ValueError("Source evidence cache is incomplete: " + "; ".join(result["issues"]))
    return result["page_texts"]
