"""Version-bound protocol references, separate from project requirement authority."""

from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from retrieval.index_store import prepare_index, rag_database_path
from retrieval.source_context import retrieve_page_evidence, retrieve_source_context
from retrieval.source_evidence import cache_pdf_source, source_identity


_METADATA_FIELDS = ("variant", "specification_id", "revision", "title")
_CAPTION = re.compile(
    r"(?im)^[ \t]*(?P<kind>Figure|Table)\s+(?P<label>[A-Z]?\d+(?:[-.]\d+)*|[A-Z]-\d+)"
    r"[ \t]*[:.-]?[ \t]+(?P<title>[^\n]+)"
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _key(value: str) -> str:
    key = re.sub(r"[^a-z0-9]+", "_", value.strip().casefold()).strip("_")
    if not key:
        raise ValueError("Enter a nonempty protocol type using letters or digits.")
    return key


def protocol_library_settings(repo_root: Path) -> dict:
    repo_root = repo_root.resolve()
    config_path = repo_root / "config" / "protocol_specifications.json"
    config = json.loads(config_path.read_text(encoding="utf-8")) if config_path.is_file() else {}
    owner = repo_root
    marker = repo_root / "config" / "validation_mode.json"
    if config.get("shared_with_source_project", True) and marker.is_file():
        validation = json.loads(marker.read_text(encoding="utf-8"))
        if Path(validation["trial_root"]).resolve() != repo_root:
            raise ValueError("The validation marker does not identify this workflow root.")
        owner = Path(validation["source_root"]).resolve()
        if not (owner / "config" / "project_context.json").is_file():
            raise ValueError("The shared protocol library's source project is unavailable.")
        owner_config = owner / "config" / "protocol_specifications.json"
        config = json.loads(owner_config.read_text(encoding="utf-8")) if owner_config.is_file() else config
    library = Path(config.get("library_path", "protocol_specifications"))
    library = (library if library.is_absolute() else owner / library).resolve()
    database = library / "rag_index.sqlite"
    if database in {
        rag_database_path(owner), rag_database_path(repo_root),
        (owner / "data" / "canonical" / "canonical_store.sqlite").resolve(),
        (repo_root / "data" / "canonical" / "canonical_store.sqlite").resolve(),
    }:
        raise ValueError("Protocol references must not use a project/canonical database.")
    types = config.get("protocol_types", ["AHB", "I2C", "SPI"])
    if not isinstance(types, list) or not types or any(not isinstance(value, str) or not value.strip() for value in types):
        raise ValueError("Protocol types must be a nonempty list of display labels.")
    return {"owner_root": owner, "library_path": library, "database_path": database, "protocol_types": types}


def _prepare_catalogue(database: Path) -> sqlite3.Connection:
    connection = prepare_index(database)
    connection.row_factory = sqlite3.Row
    connection.executescript("""
        CREATE TABLE IF NOT EXISTS protocol_references(
            reference_id TEXT PRIMARY KEY, protocol_type TEXT NOT NULL, protocol_key TEXT NOT NULL,
            variant TEXT NOT NULL, specification_id TEXT NOT NULL, revision TEXT NOT NULL,
            title TEXT NOT NULL, source_file TEXT NOT NULL, source_sha256 TEXT NOT NULL,
            original_filename TEXT NOT NULL, status TEXT NOT NULL, identity_status TEXT NOT NULL,
            page_count INTEGER NOT NULL, chunk_count INTEGER NOT NULL, packet_file TEXT NOT NULL,
            imported_at TEXT NOT NULL, actor TEXT NOT NULL, error TEXT NOT NULL,
            UNIQUE(protocol_key,source_sha256));
        CREATE TABLE IF NOT EXISTS protocol_reference_events(
            event_id INTEGER PRIMARY KEY, reference_id TEXT NOT NULL, event TEXT NOT NULL,
            at TEXT NOT NULL, actor TEXT NOT NULL, details_json TEXT NOT NULL);
    """)
    connection.commit()
    return connection


def list_protocol_specifications(repo_root: Path) -> list[dict]:
    database = protocol_library_settings(repo_root)["database_path"]
    if not database.is_file():
        return []
    connection = sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        return [dict(row) for row in connection.execute(
            "SELECT * FROM protocol_references ORDER BY protocol_key,variant,revision,reference_id"
        )]
    finally:
        connection.close()


def protocol_reference(repo_root: Path, reference_id: str, *, require_indexed: bool = True) -> dict:
    if not re.fullmatch(r"PROTOCOL-[0-9a-f]{24}", reference_id):
        raise ValueError("Select one explicit protocol reference ID.")
    matches = [row for row in list_protocol_specifications(repo_root) if row["reference_id"] == reference_id]
    if len(matches) != 1:
        raise ValueError("The selected protocol reference does not exist in this library.")
    if require_indexed and matches[0]["status"] != "indexed":
        raise ValueError("Protocol import is incomplete: " + matches[0]["error"])
    return matches[0]


def _packet_path(settings: dict, reference: dict) -> Path:
    path = (settings["owner_root"] / reference["packet_file"]).resolve()
    if settings["library_path"] not in path.parents:
        raise ValueError("Protocol review packet resolves outside its configured library.")
    return path


def protocol_review_packet(repo_root: Path, reference_id: str) -> dict:
    settings = protocol_library_settings(repo_root)
    reference = protocol_reference(repo_root, reference_id)
    packet = json.loads(_packet_path(settings, reference).read_text(encoding="utf-8"))
    if packet["reference"]["source_sha256"] != reference["source_sha256"]:
        raise ValueError("Protocol review packet is bound to another source revision.")
    return {**packet, "reference": reference}


def import_protocol_specification(
    repo_root: Path, source: Path, protocol_type: str, *, actor: str,
    variant: str = "", specification_id: str = "", revision: str = "", title: str = "",
) -> dict:
    """Import once; later queries use this library's text and graphical RAG cache."""
    from scripts.build_rag_index import index_source_pages

    settings = protocol_library_settings(repo_root)
    owner, database = settings["owner_root"], settings["database_path"]
    source = source.expanduser().resolve()
    if not source.is_file() or source.suffix.casefold() != ".pdf":
        raise ValueError("Choose an existing protocol specification PDF.")
    if not actor.strip():
        raise ValueError("An explicit import actor is required.")
    protocol_type = protocol_type.strip()
    key, digest = _key(protocol_type), _sha(source)
    reference_id = "PROTOCOL-" + hashlib.sha256((key + ":" + digest).encode()).hexdigest()[:24]
    folder = settings["library_path"] / key / digest[:24]
    stored = folder / "source.pdf"
    packet_path = folder / "review_packet.json"
    metadata = {name: value.strip() for name, value in {
        "variant": variant, "specification_id": specification_id, "revision": revision, "title": title,
    }.items()}
    folder.mkdir(parents=True, exist_ok=True)
    if stored.exists():
        if _sha(stored) != digest:
            raise ValueError("Immutable stored protocol PDF has changed; refusing to overwrite it.")
    elif source != stored:
        shutil.copy2(source, stored)
    if _sha(stored) != digest or _sha(source) != digest:
        raise ValueError("Protocol source changed while it was being copied.")
    identity = source_identity(owner, stored)
    packet_file = source_identity(owner, packet_path)
    connection = _prepare_catalogue(database)
    try:
        previous = connection.execute(
            "SELECT * FROM protocol_references WHERE reference_id=?", (reference_id,),
        ).fetchone()
        if previous and previous["status"] == "indexed":
            if any(value and value != previous[name] for name, value in metadata.items()):
                raise ValueError("This PDF is already imported; update its declared identity explicitly.")
            from retrieval.protocol_quality import protocol_readability_report

            quality = protocol_readability_report(repo_root, reference_id)
            if quality["status"] == "FAILED_INTEGRITY":
                raise ValueError("Protocol import integrity audit failed; see " + quality["excel_report"])
            return {"status": "reused", "reference": dict(previous), "pdf_parsed": False,
                    "readability_status": quality["status"], "diagnostic_excel": quality["excel_report"],
                    "user_approval_required": False}
        with connection:
            connection.execute(
                """INSERT OR REPLACE INTO protocol_references VALUES
                   (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (reference_id, protocol_type, key, metadata["variant"], metadata["specification_id"],
                 metadata["revision"], metadata["title"], identity, digest, source.name,
                 "importing", "unconfirmed", 0, 0, packet_file, _now(), actor.strip(), ""),
            )
        try:
            cached = cache_pdf_source(database, stored, identity)
            context = retrieve_source_context(owner, identity, database_path=database, source_sha256=digest)
            if context["status"] != "INDEXED" or not context["source_revision_check"].startswith("SHA-256 matches"):
                raise ValueError("Protocol source cache is incomplete: " + "; ".join(context["issues"]))
            indexed = index_source_pages(
                owner, identity, context["page_texts"], database_path=database,
                source_sha256=digest, source_kind="protocol_reference", authored_revision=metadata["revision"],
            )
            inventory = []
            for page, text in enumerate(context["page_texts"], 1):
                for match in _CAPTION.finditer(text):
                    inventory.append({
                        "kind": match["kind"].casefold(), "caption": match[0].strip(), "page": page,
                        "start": match.start(), "end": match.end(),
                        "text_sha256": hashlib.sha256(match[0].encode("utf-8")).hexdigest(),
                        "interpretation_status": "NOT_CHECKED",
                    })
            identity_status = "declared" if all(
                metadata[name] for name in ("variant", "specification_id", "revision")
            ) else "unconfirmed"
            with connection:
                connection.execute(
                    """UPDATE protocol_references SET status='indexed',identity_status=?,
                       page_count=?,chunk_count=?,error='' WHERE reference_id=?""",
                    (identity_status, len(context["page_texts"]), indexed["chunks"], reference_id),
                )
                reference = dict(connection.execute(
                    "SELECT * FROM protocol_references WHERE reference_id=?", (reference_id,),
                ).fetchone())
                packet = {
                    "schema_version": 1, "reference": reference,
                    "authority": "Protocol reference evidence only; not project requirements or applicability approval.",
                    "source_inventory": inventory,
                    "identity_reading_pages": [
                        {"page": page, "text": text} for page, text in enumerate(context["page_texts"][:3], 1)
                    ],
                    "graphical_evidence": {
                        "status": "CACHED_ORIGINAL_PAGES_LAYOUT_VECTORS_AND_EMBEDDED_RASTERS",
                        "page_count": len(context["page_texts"]),
                        "access": "protocol_page_evidence(reference_id, page); no PDF reread",
                    },
                    "protocol_semantics": {
                        "status": "NOT_CHECKED", "signal_roles": "NOT_CHECKED",
                        "timing_diagrams": "NOT_CHECKED", "architecture_relationships": "NOT_CHECKED",
                        "applicability": "NOT_SELECTED",
                        "next_action": "Continue automatic source-bound analysis, report uncertainty and determine the applicable variant before project comparison. Import requires no user approval.",
                    },
                    "OCR_status": "NOT_CHECKED; native extraction only",
                }
                packet_path.write_text(json.dumps(packet, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
                connection.execute(
                    "INSERT INTO protocol_reference_events(reference_id,event,at,actor,details_json) VALUES (?,?,?,?,?)",
                    (reference_id, "imported", _now(), actor.strip(), json.dumps({
                        "source_sha256": digest, "source_file": identity,
                        "pages": reference["page_count"], "chunks": reference["chunk_count"],
                        "pdf_parsed": cached["pdf_parsed"], "project_authority_changed": False,
                    })),
                )
            from retrieval.protocol_quality import protocol_readability_report

            quality = protocol_readability_report(repo_root, reference_id)
            if quality["status"] == "FAILED_INTEGRITY":
                raise ValueError("Protocol import integrity audit failed; see " + quality["excel_report"])
            return {"status": "imported", "reference": reference, "pdf_parsed": cached["pdf_parsed"],
                    "figure_captions": sum(item["kind"] == "figure" for item in inventory),
                    "table_captions": sum(item["kind"] == "table" for item in inventory),
                    "readability_status": quality["status"], "diagnostic_excel": quality["excel_report"],
                    "user_approval_required": False}
        except (OSError, ValueError, sqlite3.Error, RuntimeError) as exc:
            with connection:
                connection.execute(
                    "UPDATE protocol_references SET status='failed',error=? WHERE reference_id=?",
                    (str(exc), reference_id),
                )
            raise
    finally:
        connection.close()


def update_protocol_identity(
    repo_root: Path, reference_id: str, *, actor: str,
    variant: str, specification_id: str, revision: str, title: str,
) -> dict:
    if not actor.strip() or not all(value.strip() for value in (variant, specification_id, revision)):
        raise ValueError("Identity declaration requires actor, protocol variant, specification ID and revision.")
    reference = protocol_reference(repo_root, reference_id)
    metadata = {name: value.strip() for name, value in {
        "variant": variant, "specification_id": specification_id, "revision": revision, "title": title,
    }.items()}
    settings = protocol_library_settings(repo_root)
    connection = _prepare_catalogue(settings["database_path"])
    try:
        with connection:
            connection.execute(
                """UPDATE protocol_references SET variant=?,specification_id=?,revision=?,title=?,
                   identity_status='declared' WHERE reference_id=?""",
                (*[metadata[name] for name in _METADATA_FIELDS], reference_id),
            )
            connection.execute(
                "UPDATE rag_indexed_sources SET authored_revision=? WHERE source_file=? AND source_sha256=?",
                (metadata["revision"], reference["source_file"], reference["source_sha256"]),
            )
            connection.execute(
                "INSERT INTO protocol_reference_events(reference_id,event,at,actor,details_json) VALUES (?,?,?,?,?)",
                (reference_id, "identity_declared", _now(), actor.strip(), json.dumps(metadata)),
            )
    finally:
        connection.close()
    updated = protocol_reference(repo_root, reference_id)
    packet = protocol_review_packet(repo_root, reference_id)
    packet["reference"] = updated
    _packet_path(settings, updated).write_text(
        json.dumps(packet, indent=2, ensure_ascii=True) + "\n", encoding="utf-8",
    )
    return updated


def protocol_page_catalogue(repo_root: Path, reference_id: str) -> list[dict]:
    """Return small page-layout metadata for lazy, cache-only document viewing."""
    reference = protocol_reference(repo_root, reference_id)
    connection = sqlite3.connect(protocol_library_settings(repo_root)["database_path"].as_uri() + "?mode=ro", uri=True)
    try:
        rows = connection.execute(
            "SELECT page,geometry_json FROM source_evidence_pages WHERE source_file=? AND sha256=? ORDER BY page",
            (reference["source_file"], reference["source_sha256"]),
        ).fetchall()
    finally:
        connection.close()
    if [row[0] for row in rows] != list(range(1, reference["page_count"] + 1)):
        raise ValueError("The protocol RAG lacks complete revision-bound page coverage.")
    result = []
    for page, data in rows:
        geometry = json.loads(data)
        rect, scale = geometry["rect"], geometry["render_scale"]
        if len(rect) != 4 or any(not math.isfinite(value) for value in rect) or not math.isfinite(scale) or scale <= 0:
            raise ValueError("The cached protocol page has invalid render geometry.")
        width = math.ceil(rect[2] * scale) - math.floor(rect[0] * scale)
        height = math.ceil(rect[3] * scale) - math.floor(rect[1] * scale)
        if width <= 0 or height <= 0:
            raise ValueError("The cached protocol page has empty image dimensions.")
        result.append({"page": page, "pixel_width": width, "pixel_height": height,
                       "source_sha256": reference["source_sha256"]})
    return result


def protocol_page_evidence(repo_root: Path, reference_id: str, page: int) -> dict:
    if type(page) is not int or page < 1:
        raise ValueError("Enter a positive protocol source page number.")
    reference = protocol_reference(repo_root, reference_id)
    return retrieve_page_evidence(
        protocol_library_settings(repo_root)["database_path"], reference["source_file"],
        reference["source_sha256"], page,
    )


def query_protocol_specifications(
    repo_root: Path, protocol_type: str, reference_id: str, query: str, *, top_k: int = 8,
) -> dict:
    from scripts.approved_vocabulary import load_approved_vocabulary
    from scripts.query_rag_index import (
        _chunk_columns, _controlled_terms, _fetch_lexical, _fetch_normalized, _fts_or_query, _rrf_fuse,
    )

    if not 1 <= top_k <= 50:
        raise ValueError("Protocol retrieval top_k must be between 1 and 50.")
    reference = protocol_reference(repo_root, reference_id)
    if reference["protocol_key"] != _key(protocol_type):
        raise ValueError("The selected reference belongs to a different protocol type.")
    lexical_query = _fts_or_query(query)
    if not lexical_query:
        raise ValueError("Enter a nonempty protocol reference query.")
    settings = protocol_library_settings(repo_root)
    context_path = settings["owner_root"] / "config" / "project_context.json"
    context = json.loads(context_path.read_text(encoding="utf-8"))
    vocabulary = load_approved_vocabulary(settings["owner_root"], context)
    normalized_query = _fts_or_query(_controlled_terms(query, vocabulary))
    connection = sqlite3.connect(settings["database_path"].as_uri() + "?mode=ro", uri=True)
    try:
        columns = _chunk_columns(connection)
        filters = {"source_file": reference["source_file"], "source_sha256": reference["source_sha256"]}
        lexical = _fetch_lexical(connection, lexical_query, top_k, columns, **filters)
        normalized = _fetch_normalized(connection, normalized_query, top_k, columns, **filters)
        results = _rrf_fuse(lexical, normalized, top_k, 60)
    finally:
        connection.close()
    return {
        "reference": reference, "method": "revision_bound_lexical_and_approved_normalization",
        "results": results, "protocol_applicability": "NOT_SELECTED", "pdf_files_read": False,
    }


def export_protocol_page_view(repo_root: Path, reference_id: str, page: int) -> Path:
    evidence = protocol_page_evidence(repo_root, reference_id, page)
    folder = protocol_library_settings(repo_root)["library_path"] / "page_views" / reference_id
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"page_{page:04d}.png"
    if path.exists() and path.read_bytes() != evidence["page_png"]:
        raise ValueError("The existing protocol page preview differs from cached source pixels.")
    if not path.exists():
        path.write_bytes(evidence["page_png"])
    return path


def propose_protocol_analysis(repo_root: Path, reference_id: str, proposal: dict, *, actor: str) -> dict:
    """Record citation-verified reference analysis; no standard-import approval."""
    reference = protocol_reference(repo_root, reference_id)
    if not actor.strip() or proposal.get("source_sha256") != reference["source_sha256"]:
        raise ValueError("Protocol analysis requires an actor and the exact imported source SHA-256.")
    claims = proposal.get("claims")
    if not isinstance(claims, list) or not claims:
        raise ValueError("Protocol analysis needs explicit source-supported claims.")
    identities = set()
    for claim in claims:
        if (
            not claim.get("claim_id") or claim["claim_id"] in identities
            or claim.get("topic") not in {"identity", "signals", "timing", "architecture", "applicability"}
            or not isinstance(claim.get("statement"), str) or not claim["statement"].strip()
            or not claim.get("evidence")
        ):
            raise ValueError("Protocol claims need unique IDs, a review topic, text and source evidence.")
        identities.add(claim["claim_id"])
        for span in claim["evidence"]:
            page = protocol_page_evidence(repo_root, reference_id, span["page"])
            start, end = span["start"], span["end"]
            if not 0 <= start < end <= len(page["text"]):
                raise ValueError("Protocol analysis has an invalid source span.")
            if hashlib.sha256(page["text"][start:end].encode("utf-8")).hexdigest() != span["text_sha256"]:
                raise ValueError("Protocol analysis text differs from its cited RAG evidence.")
            if span.get("page_png_sha256") and hashlib.sha256(page["page_png"]).hexdigest() != span["page_png_sha256"]:
                raise ValueError("Protocol analysis graphic differs from its cited RAG page.")
    settings = protocol_library_settings(repo_root)
    packet = protocol_review_packet(repo_root, reference_id)
    packet["draft_analysis"] = {
        "status": "SOURCE_BOUND_REFERENCE_ANALYSIS", "source_sha256": reference["source_sha256"],
        "actor": actor.strip(), "at": _now(), "claims": claims,
        "applicability": "NOT_SELECTED", "project_authority_changed": False,
        "user_approval_required": False,
    }
    topics = {claim["topic"] for claim in claims}
    packet["protocol_semantics"].update(
        status="SOURCE_BOUND_REFERENCE_ANALYSIS",
        signal_roles="SOURCE_BOUND_REFERENCE_ANALYSIS" if "signals" in topics else "NOT_CHECKED",
        timing_diagrams="SOURCE_BOUND_REFERENCE_ANALYSIS" if "timing" in topics else "NOT_CHECKED",
        architecture_relationships="SOURCE_BOUND_REFERENCE_ANALYSIS" if "architecture" in topics else "NOT_CHECKED",
        applicability="NOT_SELECTED",
        user_approval_required=False,
        next_action="Use source-bound reference knowledge and report uncertainty; no standard-import approval is required. Determine project compatibility before applying protocol checks.",
    )
    _packet_path(settings, reference).write_text(
        json.dumps(packet, indent=2, ensure_ascii=True) + "\n", encoding="utf-8",
    )
    connection = _prepare_catalogue(settings["database_path"])
    try:
        with connection:
            connection.execute(
                "INSERT INTO protocol_reference_events(reference_id,event,at,actor,details_json) VALUES (?,?,?,?,?)",
                (reference_id, "analysis_proposed", _now(), actor.strip(),
                 json.dumps({"claim_ids": sorted(identities), "source_sha256": reference["source_sha256"]})),
            )
    finally:
        connection.close()
    return packet["draft_analysis"]
