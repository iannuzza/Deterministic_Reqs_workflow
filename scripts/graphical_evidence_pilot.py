#!/usr/bin/env python3
"""Build an isolated, review-only graphical-evidence pilot."""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import posixpath
import re
import shutil
import sqlite3
import subprocess
from process_launch import run_background
import sys
import zipfile
from collections import Counter, defaultdict
from itertools import combinations
from bisect import bisect_right
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Iterable, NotRequired, TypedDict
from xml.etree import ElementTree

if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import networkx as nx
import pymupdf
from openpyxl import load_workbook
from openpyxl.comments import Comment
from openpyxl.formatting.formatting import ConditionalFormattingList
from openpyxl.formatting.rule import FormulaRule
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.styles import Alignment, Font, PatternFill, Protection
from openpyxl.utils.exceptions import IllegalCharacterError, InvalidFileException
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.utils import get_column_letter

from mapping_review_sync import ALLOWED_REVIEW_DECISIONS, _review_catalogue, apply_review_color_rules
from descriptive_review_proposals import LEVEL_CHOICES


FIGURE_SHEET = "Figure Requirements Review"
FIGURE_BASELINE = "Figure Review Baseline"
FIGURE_CHOICES = "Figure Review Choices"
FIGURE_GAPS = "Figure Interpretation Gaps"
FIGURE_DESCRIPTION_RULE = "figure-bound-context-v2"
FIGURE_DESCRIPTION_STYLE = "contextual-event-bound-v1"
FIGURE_BEHAVIOR_RULE = "functional-path-bound-v1"
FIGURE_ADMISSION_RULE = "cached-caption-admission-v1"
FIGURE_PUBLICATION_POLICY = "image_only"
CONTENT_CLASSES = frozenset({"Requirement", "Description"})
PROPOSAL_KINDS = frozenset({
    "additional_evidence", "proposed_revision", "new_requirement",
    "unresolved_correspondence",
})
SCOPE_LEVELS = frozenset({"system", "subsystem", "block", "unresolved"})
INTERPRETATION_ASPECTS = {
    "block_diagram": (
        "block_list", "functions", "connections", "interactions", "hierarchy",
    ),
    "fsm": (
        "state_list", "transitions", "conditions", "actions", "reset_recovery",
    ),
    "timing": (
        "signal_list", "signal_behavior", "reference_clock_or_state",
        "signal_relationships", "conditions_and_quantities",
    ),
    "flowchart": ("steps", "sequence", "branches_and_conditions", "exceptions"),
    "diagram": ("participants", "relationships", "functional_meaning"),
}
CAPTION_RE = re.compile(
    r"^\s*(?P<label>(?:Figure|Fig(?:ure)?\.?|Diagram|Table)\s+\d+[A-Za-z]?)"
    r"\s*[:.-]?\s*(?P<title>\S.*)\s*$",
    re.IGNORECASE,
)
TABLE_LABEL_RE = re.compile(r"^\s*Table\b", re.IGNORECASE)
SOURCE_ID_RE = re.compile(r"\b[A-Z][A-Z0-9]*(?:[_-][A-Z0-9]+)*_\d{3,}\b")
TEXT_EDGE_RE = re.compile(
    r"^\s*(?P<source>[^<>]{1,60}?)\s*"
    r"(?P<edge>--\[(?P<guard>[^\]]{1,100})\](?:/\[(?P<action>[^\]]{1,100})\])?-->"
    r"|-\[(?P<guard2>[^\]]{1,100})\]->|->|=>|→)\s*"
    r"(?P<target>[^<>]{1,60}?)\s*$"
)
TIMING_VALUE_RE = re.compile(
    r"(?<![\w.])(?P<value>\d+(?:\.\d+)?)\s*"
    r"(?P<unit>ns|us|µs|μs|ms|s|clock\s+cycles?|clk\s+cycles?)\b",
    re.IGNORECASE,
)
EQUATION_RE = re.compile(r"(?:[=<>≤≥±∑∫√]|\b(?:sin|cos|log|exp)\s*\()", re.IGNORECASE)

REVIEW_FIELDS = (
    "candidate_id", "figure_id", "source_spec_id", "source_revision_id",
    "source_kind", "source_file", "source_sha256", "page", "figure_label",
    "figure_type", "region_bbox_pdf_points", "content_class", "proposal_kind",
    "source_req_id", "related_req_ids", "evidence_text", "evidence_sha256",
    "figure_labels", "interpretation_coverage", "unresolved_portions",
    "machine_proposal_statement", "candidate_statement", "approved_classification",
    "matched_canonical_id", "figure_scope_level", "figure_scope_node",
    "figure_scope_path", "requirement_scope_level", "requirement_scope_node",
    "requirement_scope_path", "mapping_rationale", "translation_review_decision",
    "translation_reviewer", "translation_reviewed_at",
    "translation_approval_fingerprint", "mapping_review_decision",
    "mapping_reviewer", "mapping_reviewed_at", "mapping_approval_fingerprint",
    "record_state", "reviewer_notes",
    "review_caption", "analyzed_image",
    "source_section", "source_context",
    "description_rationale",
    "reuse_documents", "reuse_role",
    "mapping_reference",
    "publication_sections_json",
)
HIDDEN_REVIEW_FIELDS = frozenset({
    "candidate_id", "figure_id", "source_spec_id", "source_revision_id",
    "source_kind", "source_sha256", "region_bbox_pdf_points", "source_req_id",
    "evidence_text", "evidence_sha256", "figure_labels", "interpretation_coverage",
    "translation_reviewed_at", "translation_approval_fingerprint",
    "mapping_reviewed_at", "mapping_approval_fingerprint", "analyzed_image",
    "mapping_reviewer",
})
FIGURE_REVIEW_FIELDS = frozenset({
    "machine_proposal_statement",
    "content_class", "proposal_kind", "approved_classification",
    "matched_canonical_id", "figure_scope_level", "figure_scope_node",
    "requirement_scope_level", "requirement_scope_node", "mapping_rationale",
    "translation_review_decision", "translation_reviewer",
    "mapping_review_decision", "reuse_documents", "reuse_role", "publication_sections_json",
})


@dataclass(frozen=True)
class SourcePDF:
    path: Path
    relative_path: str
    source_spec_id: str
    source_revision_id: str
    source_kind: str
    source_name: str


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _fingerprint(value: object) -> str:
    return _sha256_bytes(_json(value).encode("utf-8"))


def _normalize(value: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", value.casefold()).split())


def discover_project_pdfs(repo_root: Path) -> list[SourcePDF]:
    context_path = repo_root / "config" / "project_context.json"
    context = json.loads(context_path.read_text(encoding="utf-8"))
    project_id = str(context.get("project_name") or "")
    primary_path = Path(str(context.get("source_spec_path") or ""))
    if not project_id or not primary_path.parts:
        raise ValueError("Project context must define project_name and source_spec_path.")

    database_path = repo_root / "data" / "canonical" / "canonical_store.sqlite"
    connection = sqlite3.connect(f"file:{database_path.resolve()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        specs = connection.execute(
            "SELECT source_spec_id, source_name, source_kind FROM source_specs "
            "WHERE project_id = ? AND source_kind IN ('primary', 'supplementary') "
            "ORDER BY CASE source_kind WHEN 'primary' THEN 0 ELSE 1 END, source_name",
            (project_id,),
        ).fetchall()
        if not specs:
            raise ValueError(f"No canonical primary or supplementary sources found for {project_id}.")

        results: list[SourcePDF] = []
        seen: set[tuple[str, str]] = set()
        for spec in specs:
            source_name = str(spec["source_name"])
            if spec["source_kind"] == "primary" and Path(source_name).name != primary_path.name:
                continue
            physical_path = repo_root / primary_path if spec["source_kind"] == "primary" else repo_root / "specs" / source_name
            physical_path = physical_path.resolve()
            if not physical_path.is_file():
                raise FileNotFoundError(f"Configured source PDF does not exist: {physical_path}")
            try:
                relative_path = physical_path.relative_to(repo_root.resolve()).as_posix()
            except ValueError as exc:
                raise ValueError(f"Source PDF resolves outside the project: {physical_path}") from exc

            integration = connection.execute(
                "SELECT source_revision_id FROM source_integration_records "
                "WHERE source_spec_id = ? "
                "AND COALESCE(json_extract(metadata_json, '$.ingestion_mode'), '') <> 'source_table_extension' "
                "ORDER BY created_at DESC, integration_record_id DESC LIMIT 1",
                (spec["source_spec_id"],),
            ).fetchone()
            revision = integration or connection.execute(
                "SELECT source_revision_id FROM source_revisions WHERE source_spec_id = ? "
                "AND COALESCE(json_extract(metadata_json, '$.ingestion_mode'), '') <> 'source_table_extension' "
                "ORDER BY ingestion_timestamp DESC, source_revision_id DESC LIMIT 1",
                (spec["source_spec_id"],),
            ).fetchone()
            revision_id = str(revision["source_revision_id"]) if revision else ""
            identity = (str(spec["source_spec_id"]), relative_path)
            if identity in seen:
                continue
            seen.add(identity)
            results.append(SourcePDF(
                path=physical_path,
                relative_path=relative_path,
                source_spec_id=str(spec["source_spec_id"]),
                source_revision_id=revision_id,
                source_kind=str(spec["source_kind"]),
                source_name=source_name,
            ))
        if not results or not any(source.source_kind == "primary" for source in results):
            raise ValueError("The configured primary PDF is not registered in canonical source metadata.")
        return results
    finally:
        connection.close()


def _caption_lines(
    page: pymupdf.Page, reference_audit: list[dict] | None = None,
) -> list[tuple[str, str, tuple[float, float, float, float]]]:
    result = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            text = " ".join(span.get("text", "") for span in line.get("spans", [])).strip()
            match = CAPTION_RE.match(text)
            if not match:
                continue
            bbox = tuple(float(value) for value in line["bbox"])
            result.append((match.group("label").strip(), match.group("title").strip(), bbox))
    # A second, lower caption with the same title owns the intervening artwork.
    graphics = [tuple(drawing["rect"]) for drawing in page.get_drawings()]
    graphics.extend(tuple(rect) for image in page.get_images(full=True)
                    for rect in page.get_image_rects(image[0]))
    admitted = []
    for item in result:
        target = _reference_caption_target(item, result, graphics)
        if any(rect[1] >= page.rect.height * .15 and rect[1] < item[2][1]
               and rect[3] > max(0, item[2][1] - 460)
               and rect[2] - rect[0] > 40 and rect[3] - rect[1] > 40 for rect in graphics):
            target = None
        adjacent_checked = False
        document = page.parent
        if target and document is not None and 0 < page.number < len(document) - 1:
            adjacent_checked = True
            for number in (page.number - 1, page.number + 1):
                adjacent = document[number]
                text = adjacent.get_text("text")
                captions = [CAPTION_RE.match(line) for line in text.splitlines()]
                captions = [match for match in captions if match]
                if any(_normalize(match["title"]) == _normalize(item[1]) for match in captions):
                    adjacent_checked = False
                body_graphics = [tuple(drawing["rect"]) for drawing in adjacent.get_drawings()]
                body_graphics.extend(tuple(rect) for image in adjacent.get_images(full=True)
                                     for rect in adjacent.get_image_rects(image[0]))
                if any(
                    rect[1] >= adjacent.rect.height * .15 and rect[2] - rect[0] > 40
                    and rect[3] - rect[1] > 40 for rect in body_graphics
                ) or any(_edges_from_line(line) for line in text.splitlines()):
                    adjacent_checked = False
        if not target or not adjacent_checked:
            admitted.append(item)
        elif reference_audit is not None:
            reference_audit.append({
                "caption": item[0] + ": " + item[1], "caption_bbox": list(item[2]),
                "diagram_caption": target[0] + ": " + target[1],
                "checked_pages": [page.number, page.number + 1, page.number + 2],
                "reason": "Reference title has no independent artwork; a separately captioned same-title diagram follows and both adjacent source pages contain no potentially displaced body artwork.",
            })
    return admitted


def _reference_caption_target(reference, captions, graphics):
    label, title, box = reference
    targets = [
        item for item in captions
        if item[0] != label and _normalize(item[1]) == _normalize(title)
        and item[2][1] > box[3]
        and any(rect[1] >= box[3] and rect[3] <= item[2][1]
                and rect[2] - rect[0] > 40 and rect[3] - rect[1] > 40 for rect in graphics)
    ]
    return targets[0] if len(targets) == 1 else None


def _caption_exclusion_key(row: dict[str, str]) -> tuple[str, str, str, str, str]:
    return (row["source_file"], row["source_sha256"], row["source_revision_id"], row["page"], row["figure_label"])


def _load_caption_exclusions(workbook_path: Path) -> list[dict]:
    path = workbook_path.with_name("figure_caption_exclusions.json")
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1 or payload.get("rule_id") != FIGURE_ADMISSION_RULE:
        raise ValueError("Caption exclusions have an unknown admission contract.")
    entries = payload.get("exclusions")
    if not isinstance(entries, list) or any(
        entry.get("status") != "PROVEN_REFERENCE_ONLY" or not entry.get("original_row")
        or not entry.get("page_reviews") for entry in entries
    ):
        raise ValueError("Caption exclusions require retained original rows and adjacent-page evidence.")
    for entry in entries:
        page = int(entry["original_row"]["page"])
        reviews = entry["page_reviews"]
        if (page <= 1 or len(reviews) != 3 or {review.get("page") for review in reviews} != {page - 1, page, page + 1}
            or any(review.get("displaced_panel_check") != "NO_INDEPENDENT_PANEL_FOR_REFERENCE"
                   or not review.get("note") or not re.fullmatch(r"[0-9a-f]{64}", review.get("page_png_sha256", ""))
                   or not re.fullmatch(r"[0-9a-f]{64}", review.get("text_sha256", "")) for review in reviews)):
            raise ValueError("Caption exclusions lack complete same-revision adjacent-page review hashes.")
    return entries


def verify_reference_only_caption(
    repo_root: Path, workbook_path: Path, row: dict[str, str], page_reviews: list[dict],
) -> dict:
    from retrieval.source_context import retrieve_page_evidence

    database = _figure_retrieval_database(repo_root, workbook_path)
    page = int(row["page"])
    if page <= 1:
        raise ValueError("Reference exclusion needs both adjacent cached source pages.")
    expected = {page - 1, page, page + 1}
    if len(page_reviews) != 3 or {review.get("page") for review in page_reviews} != expected:
        raise ValueError("Reference exclusion needs both adjacent cached source pages.")
    cached_pages = {}
    for review in page_reviews:
        data = retrieve_page_evidence(database, row["source_file"], row["source_sha256"], review["page"])
        if (review.get("page_png_sha256") != _sha256_bytes(data["page_png"])
            or review.get("text_sha256") != _sha256_bytes(data["text"].encode("utf-8"))
            or review.get("displaced_panel_check") != "NO_INDEPENDENT_PANEL_FOR_REFERENCE"
            or not str(review.get("note", "")).strip()):
            raise ValueError("Reference exclusion has unverified or incomplete cached-page review.")
        cached_pages[review["page"]] = data
    current = cached_pages[page]
    captions = []
    for block in current["layout"].get("blocks", []):
        for line in block.get("lines", []):
            match = CAPTION_RE.match(" ".join(span["text"] for span in line.get("spans", [])))
            if match:
                captions.append((match["label"].strip(), match["title"].strip(), line["bbox"]))
    caption = json.loads(row["evidence_text"])["caption"]
    match = CAPTION_RE.match(caption)
    references = [item for item in captions if match and item[0] == match["label"]
                  and _normalize(item[1]) == _normalize(match["title"])]
    graphics = [block["bbox"] for block in current["layout"].get("blocks", []) if block.get("type") == 1]
    graphics.extend(vector["rect"] for vector in current["vectors"] if vector.get("rect"))
    target = _reference_caption_target(references[0], captions, graphics) if len(references) == 1 else None
    if target is None:
        raise ValueError("No unique separately captioned diagram proves this entry reference-only.")
    reference_box = references[0][2]
    region = json.loads(row["region_bbox_pdf_points"])
    if region[3] > reference_box[3] + 2 or any(
        rect[1] >= current["geometry"]["rect"][3] * .15
        and rect[1] < reference_box[1] and rect[3] > region[1]
        and rect[2] - rect[0] > 40 and rect[3] - rect[1] > 40 for rect in graphics
    ):
        raise ValueError("The reference crop may contain independent graphical evidence; retain it.")
    return {
        "status": "PROVEN_REFERENCE_ONLY", "rule_id": FIGURE_ADMISSION_RULE,
        "original_row": dict(row), "page_reviews": page_reviews,
        "reference_caption": caption, "diagram_caption": target[0] + ": " + target[1],
        "diagram_caption_bbox": list(target[2]),
        "reason": "Caption-only title reference precedes prose and a separately captioned diagram; both adjacent pages checked in the same cached revision.",
    }


def _union_bbox(boxes: Iterable[tuple[float, float, float, float]]) -> tuple[float, float, float, float]:
    values = list(boxes)
    if not values:
        return (0.0, 0.0, 0.0, 0.0)
    return (
        min(box[0] for box in values), min(box[1] for box in values),
        max(box[2] for box in values), max(box[3] for box in values),
    )


def _figure_bbox(page: pymupdf.Page, caption_bbox: tuple[float, float, float, float]) -> tuple[tuple[float, float, float, float], int, int]:
    band_top = max(0.0, caption_bbox[1] - 460.0)
    band_bottom = caption_bbox[3] + 24.0
    graphics: list[tuple[float, float, float, float]] = []
    raster_count = 0
    vector_count = 0
    for image in page.get_images(full=True):
        for rect in page.get_image_rects(image[0]):
            box = tuple(float(value) for value in rect)
            if box[1] <= band_bottom and box[3] >= band_top and box[2] - box[0] > 4 and box[3] - box[1] > 4:
                graphics.append(box)
                raster_count += 1
    for drawing in page.get_drawings():
        rect = tuple(float(value) for value in drawing["rect"])
        if rect[1] <= band_bottom and rect[3] >= band_top and rect[2] - rect[0] > 3 and rect[3] - rect[1] > 3:
            graphics.append(rect)
            vector_count += len(drawing.get("items", []))
    if graphics:
        bbox = _union_bbox([*graphics, caption_bbox])
    else:
        bbox = caption_bbox
    return bbox, raster_count, vector_count


def _text_lines(page: pymupdf.Page, bbox: tuple[float, float, float, float]) -> list[tuple[str, tuple[float, float, float, float]]]:
    lines: list[tuple[str, tuple[float, float, float, float]]] = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            text = " ".join(span.get("text", "") for span in line.get("spans", [])).strip()
            if not text:
                continue
            line_bbox = tuple(float(value) for value in line["bbox"])
            center_x = (line_bbox[0] + line_bbox[2]) / 2
            center_y = (line_bbox[1] + line_bbox[3]) / 2
            if bbox[0] <= center_x <= bbox[2] and bbox[1] <= center_y <= bbox[3]:
                lines.append((text, line_bbox))
    return lines


def _nearby_context(lines: list[str], caption: str) -> str:
    index = next((idx for idx, line in enumerate(lines) if line.strip() == caption.strip()), -1)
    if index < 0:
        return ""
    selected = []
    for line in lines[max(0, index - 3):index + 4]:
        value = " ".join(line.split())
        if not value or value == caption or len(value) < 20:
            continue
        if SOURCE_ID_RE.search(value) or re.match(r"^(?:\d+(?:\.\d+)*\.?|Table\s+\d+)\b", value, re.I):
            continue
        if re.search(r"\b(?:shall|must|required to)\b", value, re.I):
            continue
        selected.append(value)
    return " ".join(selected)


def _infer_figure_type(caption: str, context: str) -> str:
    text = f"{caption} {context}".casefold()
    if re.search(r"\b(?:fsm|state machine|state diagram)\b", text):
        return "fsm"
    if re.search(r"\b(?:timing|waveform|time diagram|clock scheme)\b", text):
        return "timing"
    if re.search(r"\b(?:flowchart|flow diagram|flow)\b", text):
        return "flowchart"
    if re.search(r"\b(?:block diagram|block architecture)\b", text):
        return "block_diagram"
    if re.search(r"\b(?:schematic|circuit)\b", text):
        return "schematic"
    return "diagram"


def _edge_from_line(line: str) -> tuple[str, str, str] | None:
    match = TEXT_EDGE_RE.match(line)
    if not match:
        return None
    source = " ".join(match.group("source").split()).strip(" -:")
    target = " ".join(match.group("target").split()).strip(" -:")
    if not source or not target or source.casefold() == target.casefold():
        return None
    guard = match.group("guard") or match.group("guard2") or ""
    action = match.group("action") or ""
    qualifier = " / ".join(part.strip() for part in (guard, action) if part.strip())
    return source, target, qualifier


def _edges_from_line(line: str) -> list[tuple[str, str, str]]:
    explicit = _edge_from_line(line)
    if explicit and explicit[2]:
        return [explicit]
    nodes = [" ".join(value.split()).strip(" -:") for value in re.split(r"\s*(?:->|=>|→)\s*", line)]
    if len(nodes) > 2 and all(nodes):
        return [(source, target, "") for source, target in zip(nodes, nodes[1:])]
    if explicit:
        return [explicit]
    return []


def _contains_equation_notation(labels: list[str]) -> bool:
    text = " ".join(labels)
    text = re.sub(
        r"--\[[^\]]+\](?:/\[[^\]]+\])?-->|-\[[^\]]+\]->|-->|->|=>|→",
        " ",
        text,
    )
    return bool(EQUATION_RE.search(text))


def _rectangles(page: pymupdf.Page, bbox: tuple[float, float, float, float]) -> list[tuple[float, float, float, float]]:
    result = set()
    for drawing in page.get_drawings():
        for item in drawing.get("items", []):
            if item[0] != "re":
                continue
            rect = item[1]
            box = tuple(round(float(value), 2) for value in rect)
            if box[2] - box[0] < 18 or box[3] - box[1] < 12:
                continue
            if bbox[0] <= (box[0] + box[2]) / 2 <= bbox[2] and bbox[1] <= (box[1] + box[3]) / 2 <= bbox[3]:
                result.add(box)
    return sorted(result, key=lambda value: (value[1], value[0], value[2], value[3]))


def _containment_edges(
    page: pymupdf.Page,
    bbox: tuple[float, float, float, float],
    text_lines: list[tuple[str, tuple[float, float, float, float]]],
) -> list[tuple[str, str, str]]:
    rectangles = _rectangles(page, bbox)
    labels_by_rect: dict[tuple[float, float, float, float], set[str]] = defaultdict(set)
    for text, line_box in text_lines:
        if len(text) > 100:
            continue
        owners = [
            rect for rect in rectangles
            if rect[0] <= line_box[0] and line_box[2] <= rect[2]
            and rect[1] <= line_box[1] and line_box[3] <= rect[3]
        ]
        if owners:
            owner = min(
                owners,
                key=lambda rect: (rect[2] - rect[0]) * (rect[3] - rect[1]),
            )
            labels_by_rect[owner].add(text)
    labeled = [
        (rect, next(iter(labels)))
        for rect, labels in labels_by_rect.items()
        if len(labels) == 1
    ]
    relations = []
    for child_rect, child_label in labeled:
        parents = [
            (parent_rect, parent_label)
            for parent_rect, parent_label in labeled
            if parent_rect != child_rect
            and parent_label.casefold() != child_label.casefold()
            and parent_rect[0] <= child_rect[0] and parent_rect[1] <= child_rect[1]
            and parent_rect[2] >= child_rect[2] and parent_rect[3] >= child_rect[3]
        ]
        if parents:
            _, parent_label = min(
                parents,
                key=lambda item: (item[0][2] - item[0][0]) * (item[0][3] - item[0][1]),
            )
            relations.append((parent_label, child_label, "explicit_rectangle_containment"))
    return sorted(set(relations), key=lambda item: (item[0].casefold(), item[1].casefold()))


def _ocr_status() -> tuple[str, object | None]:
    executable = shutil.which("tesseract")
    if not executable:
        return "not_available:tesseract_not_found", None
    if importlib.util.find_spec("pytesseract") is None:
        return "not_available:pytesseract_not_installed", None
    import pytesseract

    version = run_background(
        [executable, "--version"], check=True, capture_output=True, text=True,
    ).stdout.splitlines()[0]
    pytesseract.pytesseract.tesseract_cmd = executable
    return "available:" + version, pytesseract


def _ocr_page(page: pymupdf.Page, pytesseract: object) -> str:
    from io import BytesIO
    from PIL import Image
    from pytesseract import Output

    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(2, 2), alpha=False)
    image = Image.open(BytesIO(pixmap.tobytes("png")))
    result = pytesseract.image_to_data(image, output_type=Output.DICT)
    words = [
        word.strip() for word, confidence in zip(result["text"], result["conf"])
        if word.strip() and float(confidence) >= 40
    ]
    return " ".join(words)


def _candidate_id(identity: object) -> str:
    return "FIGCAND-" + _fingerprint(identity)[:24]


def _is_graphical_region(
    label: str,
    figure_id: str,
    format_review: dict[str, str] | None = None,
) -> bool:
    observed_format = (format_review or {}).get(figure_id)
    if observed_format is not None:
        return observed_format == "diagram"
    return TABLE_LABEL_RE.match(label) is None


def _candidate(
    source: SourcePDF,
    source_sha256: str,
    page_no: int,
    figure_id: str,
    figure_label: str,
    figure_type: str,
    bbox: tuple[float, float, float, float],
    content_class: str,
    proposal_kind: str,
    evidence_text: str,
    statement: str,
    labels: list[str],
    coverage: str,
    unresolved: str,
    related_ids: list[str],
    relation_key: str,
) -> dict[str, str]:
    identity = {
        "source_sha256": source_sha256, "page": page_no,
        "figure_id": figure_id, "relation": relation_key,
        "content_class": content_class,
    }
    return {
        "candidate_id": _candidate_id(identity),
        "figure_id": figure_id,
        "source_spec_id": source.source_spec_id,
        "source_revision_id": source.source_revision_id,
        "source_kind": source.source_kind,
        "source_file": source.relative_path,
        "source_sha256": source_sha256,
        "page": str(page_no),
        "figure_label": figure_label,
        "figure_type": figure_type,
        "region_bbox_pdf_points": _json([round(value, 2) for value in bbox]),
        "content_class": content_class,
        "proposal_kind": proposal_kind,
        "source_req_id": "",
        "related_req_ids": ";".join(related_ids),
        "evidence_text": evidence_text,
        "evidence_sha256": _sha256_bytes(evidence_text.encode("utf-8")),
        "figure_labels": "; ".join(labels),
        "interpretation_coverage": coverage,
        "unresolved_portions": unresolved,
        "machine_proposal_statement": statement,
        "candidate_statement": statement,
        "approved_classification": "",
        "matched_canonical_id": "",
        "figure_scope_level": "unresolved",
        "figure_scope_node": "",
        "figure_scope_path": "",
        "requirement_scope_level": "unresolved",
        "requirement_scope_node": "",
        "requirement_scope_path": "",
        "mapping_rationale": "",
        "translation_review_decision": "pending_review",
        "translation_reviewer": "",
        "translation_reviewed_at": "",
        "translation_approval_fingerprint": "",
        "mapping_review_decision": "pending_review",
        "mapping_reviewer": "",
        "mapping_reviewed_at": "",
        "mapping_approval_fingerprint": "",
        "record_state": "active",
        "reviewer_notes": "",
        "review_caption": str(json.loads(evidence_text).get("caption") or figure_label),
        "analyzed_image": "",
        "source_section": "",
        "source_context": "",
        "description_rationale": "",
        "reuse_documents": "",
        "reuse_role": "context",
        "mapping_reference": "",
    }


def extract_source_figures(
    source: SourcePDF,
    format_review: dict[str, str] | None = None,
) -> tuple[list[dict[str, str]], list[dict[str, object]]]:
    source_sha256 = _sha256_file(source.path)
    candidates: list[dict[str, str]] = []
    findings: list[dict[str, object]] = []
    ocr_status, ocr_engine = _ocr_status()
    document = pymupdf.open(source.path)
    try:
        for page_no, page in enumerate(document, start=1):
            reference_audit = []
            captions = _caption_lines(page, reference_audit)
            for audit in reference_audit:
                excluded = _candidate(
                    source, source_sha256, page_no, "FIG-" + _fingerprint(audit)[:20],
                    CAPTION_RE.match(audit["caption"])["label"], "diagram", tuple(audit["caption_bbox"]),
                    "Description", "unresolved_correspondence", _json(audit),
                    audit["reason"], [], "source_caption_admission", "", [], "caption_reference",
                )
                finding = _finding("caption_reference_excluded", excluded, audit["reason"],
                                   ["source revision SHA-256", "current and both adjacent pages"])
                finding["excluded_reference_row"] = excluded
                findings.append(finding)
            if not captions or len(captions) > 4:
                continue
            page_text = page.get_text("text", sort=True)
            text_lines = [line.strip() for line in page_text.splitlines() if line.strip()]
            related_ids = sorted(set(SOURCE_ID_RE.findall(page_text)))
            for label, title, caption_bbox in captions:
                caption = f"{label}: {title}"
                bbox, raster_count, vector_count = _figure_bbox(page, caption_bbox)
                if raster_count == 0 and vector_count < 8:
                    continue
                figure_id = "FIG-" + _fingerprint({
                    "source_sha256": source_sha256, "page": page_no,
                    "label": label, "title": title,
                    "bbox": [round(value, 1) for value in bbox],
                })[:20]
                if not _is_graphical_region(label, figure_id, format_review):
                    continue
                lines_in_region = _text_lines(page, bbox)
                native_labels = []
                for text, _ in lines_in_region:
                    if text.casefold() == caption.casefold() or CAPTION_RE.match(text) or TABLE_LABEL_RE.match(text):
                        continue
                    if len(text) <= 90 and not re.fullmatch(r"\d{1,4}", text):
                        native_labels.append(" ".join(text.split()))
                native_labels = list(dict.fromkeys(native_labels))[:40]
                context = _nearby_context(text_lines, caption)
                figure_type = _infer_figure_type(title, context)
                ocr_text = ""
                this_ocr_status = ocr_status
                if raster_count and ocr_engine is not None:
                    ocr_text = _ocr_page(page, ocr_engine)
                    this_ocr_status = "checked"
                if ocr_text:
                    native_labels.extend(
                        value for value in ocr_text.split()
                        if value.casefold() not in {label.casefold() for label in native_labels}
                    )
                evidence_text = _json({
                    "caption": caption,
                    "page_text": page_text,
                    "native_figure_labels": native_labels,
                    "ocr_text": ocr_text,
                    "source_page": page_no,
                    "region_bbox_pdf_points": [round(value, 2) for value in bbox],
                })
                unresolved = []
                coverage_parts = ["native_text"]
                if vector_count:
                    coverage_parts.append(f"vector_items:{vector_count}")
                if raster_count:
                    coverage_parts.append(f"raster_images:{raster_count}")
                    if this_ocr_status != "checked":
                        unresolved.append("Raster figure labels/topology not checked by OCR.")
                if vector_count and not any(_edges_from_line(text) for text, _ in lines_in_region):
                    unresolved.append("Vector connector topology not interpreted.")
                if _contains_equation_notation(native_labels):
                    unresolved.append("Equation interpretation adapter is not implemented or checked.")
                if not native_labels and not ocr_text:
                    unresolved.append("Figure labels and internal semantics require human interpretation.")
                if not context:
                    unresolved.append("No nearby descriptive text was deterministically associated.")
                label_clause = (
                    " Extracted labels: " + "; ".join(native_labels[:14]) + "."
                    if native_labels else ""
                )
                context_clause = (
                    " Adjacent source text: " + context
                    if context else ""
                )
                description = (
                    f'The source presents "{title}" as a {figure_type.replace("_", " ")} diagram.'
                    + label_clause + context_clause
                )
                coverage = ";".join(coverage_parts + [f"ocr:{this_ocr_status}"])
                figure_candidate = _candidate(
                    source, source_sha256, page_no, figure_id, label, figure_type, bbox,
                    "Description",
                    "unresolved_correspondence",
                    evidence_text, description, native_labels, coverage,
                    " ".join(unresolved), related_ids, "figure_description",
                )
                candidates.append(figure_candidate)

                graph = nx.DiGraph()
                explicit_lines = [text for text, _ in lines_in_region]
                for text in explicit_lines:
                    for edge in _edges_from_line(text):
                        graph.add_edge(edge[0], edge[1], qualifier=edge[2], evidence=text)
                for source_node, target_node, edge_data in sorted(
                    graph.edges(data=True), key=lambda edge: (edge[0].casefold(), edge[1].casefold()),
                ):
                    qualifier = edge_data.get("qualifier", "")
                    if figure_type == "fsm":
                        text = f'The FSM shall support a transition from "{source_node}" to "{target_node}"'
                    elif figure_type == "flowchart":
                        text = f'The depicted procedure shall proceed from "{source_node}" to "{target_node}"'
                    else:
                        text = f'The diagram shall preserve the depicted relationship from "{source_node}" to "{target_node}"'
                    if qualifier:
                        text += f' when "{qualifier}"'
                    text += "."
                    edge_candidate = _candidate(
                        source, source_sha256, page_no, figure_id, label, figure_type, bbox,
                        "Requirement", "new_requirement",
                        _json({"page": page_no, "caption": caption, "explicit_relation": edge_data["evidence"]}),
                        text, [source_node, target_node],
                        "native_text_explicit_relation", "", related_ids,
                        f"edge:{source_node}:{target_node}:{qualifier}",
                    )
                    candidates.append(edge_candidate)

                if figure_type == "timing":
                    for text, _ in lines_in_region:
                        for match in TIMING_VALUE_RE.finditer(text):
                            literal = " ".join(match.group(0).split())
                            timing_statement = (
                                f'The timing diagram explicitly labels "{literal}".'
                            )
                            candidates.append(_candidate(
                                source, source_sha256, page_no, figure_id, label, figure_type, bbox,
                                "Requirement", "new_requirement",
                                _json({"page": page_no, "caption": caption, "explicit_timing_text": text}),
                                timing_statement, [text], "native_text_explicit_timing",
                                "No timing is inferred from drawing scale.", related_ids,
                                f"timing:{literal}:{text}",
                            ))

                if figure_type == "block_diagram":
                    for parent, child, relation_kind in _containment_edges(page, bbox, lines_in_region):
                        containment_statement = (
                            f'The block diagram depicts "{child}" enclosed within "{parent}".'
                        )
                        containment_evidence = _json({
                            "page": page_no,
                            "caption": caption,
                            "explicit_containment": [parent, child],
                        })
                        candidates.append(_candidate(
                            source, source_sha256, page_no, figure_id, label, figure_type, bbox,
                            "Description", "unresolved_correspondence",
                            containment_evidence,
                            containment_statement, [parent, child],
                            relation_kind, "Enclosure is not treated as allocation or ownership.",
                            related_ids, f"containment:{parent}:{child}",
                        ))
                        candidates.append(_candidate(
                            source, source_sha256, page_no, figure_id, label, figure_type, bbox,
                            "Requirement", "new_requirement",
                            containment_evidence,
                            f'The design shall preserve the depicted containment of "{child}" within "{parent}".',
                            [parent, child], relation_kind,
                            "Candidate structural constraint; confirm the intended design scope and do not infer ownership.",
                            related_ids, f"containment_requirement:{parent}:{child}",
                        ))

                if raster_count and this_ocr_status != "checked":
                    findings.append(_finding(
                        "ocr_not_checked", figure_candidate,
                        "Raster content is present, but a local OCR engine was unavailable; figure meaning is partial.",
                        ["native text", f"raster images: {raster_count}", f"OCR: {this_ocr_status}"],
                    ))
                if vector_count and "Vector connector topology not interpreted." in unresolved:
                    findings.append(_finding(
                        "vector_topology_not_checked", figure_candidate,
                        "Vector primitives were inventoried, but connector direction/ownership was not inferred.",
                        ["native text", f"vector items: {vector_count}"],
                    ))
                if "Equation interpretation adapter is not implemented or checked." in unresolved:
                    findings.append(_finding(
                        "equation_adapter_not_checked", figure_candidate,
                        "Mathematical notation was detected; no equation interpretation was performed.",
                        ["native figure labels"],
                    ))
                findings.append(_finding(
                    "unresolved_hierarchical_mapping", figure_candidate,
                    "Figure and proposal scopes remain unresolved until the reviewer selects existing hierarchy nodes.",
                    ["canonical source registry", "approved block catalogue", "figure page"],
                ))
    finally:
        document.close()
    unique = {row["candidate_id"]: row for row in candidates}
    return list(unique.values()), findings


def _finding(
    issue_type: str,
    candidate: dict[str, str],
    explanation: str,
    checking_coverage: list[str],
    relevant_statements: list[str] | None = None,
) -> dict[str, object]:
    identity = {
        "type": issue_type,
        "candidate_id": candidate["candidate_id"],
        "source_sha256": candidate["source_sha256"],
        "evidence_sha256": candidate["evidence_sha256"],
        "statement": candidate["candidate_statement"],
    }
    return {
        "issue_id": "FIGISSUE-" + _fingerprint(identity)[:24],
        "issue_type": issue_type,
        "affected_records": [candidate["candidate_id"]],
        "exact_provenance": {
            "source_file": candidate["source_file"],
            "source_sha256": candidate["source_sha256"],
            "source_revision_id": candidate["source_revision_id"],
            "page": candidate["page"],
            "figure_id": candidate["figure_id"],
            "figure_label": candidate["figure_label"],
            "region_bbox_pdf_points": candidate["region_bbox_pdf_points"],
        },
        "relevant_statements": relevant_statements or [candidate["candidate_statement"]],
        "explanation": explanation,
        "impact": "Review-only pilot finding; it does not change canonical data, mappings, freeze state, or generation gates.",
        "checking_coverage": checking_coverage,
    }


def _cross_reference_findings(repo_root: Path, candidates: list[dict[str, str]]) -> list[dict[str, object]]:
    context = json.loads((repo_root / "config" / "project_context.json").read_text(encoding="utf-8"))
    project_id = str(context.get("project_name") or "")
    database_path = repo_root / "data" / "canonical" / "canonical_store.sqlite"
    connection = sqlite3.connect(f"file:{database_path.resolve()}?mode=ro", uri=True)
    try:
        canonical_rows = connection.execute(
            """SELECT cr.canonical_requirement_id, cr.source_req_id, crr.requirement_text
                 FROM canonical_requirements cr
                 JOIN canonical_requirement_revisions crr ON crr.revision_id = cr.current_revision_id
                WHERE cr.project_id = ?""",
            (project_id,),
        ).fetchall()
    finally:
        connection.close()

    findings: list[dict[str, object]] = []
    canonical_by_text: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for canonical_id, source_id, text in canonical_rows:
        canonical_by_text[_normalize(str(text))].append(
            (str(canonical_id), str(source_id or ""), str(text)),
        )
    candidate_groups: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for candidate in candidates:
        statement_key = _normalize(candidate["candidate_statement"])
        if not statement_key:
            continue
        candidate_groups[(candidate["content_class"], statement_key)].append(candidate)
        if candidate["content_class"] != "Requirement":
            continue
        for canonical_id, source_id, canonical_text in canonical_by_text.get(statement_key, []):
            finding = _finding(
                "exact_canonical_duplicate",
                candidate,
                "The proposed requirement exactly matches a current canonical requirement after deterministic normalization.",
                ["candidate text", "current canonical requirement text"],
                [candidate["candidate_statement"], canonical_text],
            )
            finding["issue_id"] = "FIGISSUE-" + _fingerprint({
                "type": "exact_canonical_duplicate",
                "candidate_id": candidate["candidate_id"],
                "canonical_id": canonical_id,
            })[:24]
            finding["affected_records"] = [candidate["candidate_id"], canonical_id]
            finding["canonical_source_req_id"] = source_id
            findings.append(finding)

    for (content_class, statement_key), group in candidate_groups.items():
        if len(group) < 2:
            continue
        candidate_ids = sorted(candidate["candidate_id"] for candidate in group)
        finding = _finding(
            "duplicate_graphical_candidates",
            group[0],
            "Multiple graphical candidates have exactly matching normalized statements; review as one or more evidence links.",
            ["candidate text normalized for exact equality"],
            [candidate["candidate_statement"] for candidate in group],
        )
        finding["issue_id"] = "FIGISSUE-" + _fingerprint({
            "type": "duplicate_graphical_candidates",
            "content_class": content_class,
            "statement": statement_key,
            "candidate_ids": candidate_ids,
        })[:24]
        finding["affected_records"] = candidate_ids
        finding["exact_provenance"] = [
            {
                "source_file": candidate["source_file"],
                "source_sha256": candidate["source_sha256"],
                "source_revision_id": candidate["source_revision_id"],
                "page": candidate["page"],
                "figure_id": candidate["figure_id"],
                "region_bbox_pdf_points": candidate["region_bbox_pdf_points"],
            }
            for candidate in group
        ]
        findings.append(finding)
    return findings


def _cross_source_not_checked_finding(
    sources: list[SourcePDF],
    candidates: list[dict[str, str]],
) -> dict[str, object]:
    source_provenance = [
        {
            "source_file": source.relative_path,
            "source_sha256": _sha256_file(source.path),
            "source_revision_id": source.source_revision_id,
            "source_spec_id": source.source_spec_id,
        }
        for source in sources
    ]
    identity = {
        "issue_type": "cross_source_consistency_not_checked",
        "sources": source_provenance,
    }
    return {
        "issue_id": "FIGISSUE-" + _fingerprint(identity)[:24],
        "issue_type": "cross_source_consistency_not_checked",
        "affected_records": sorted(candidate["candidate_id"] for candidate in candidates),
        "exact_provenance": {"sources": source_provenance},
        "relevant_statements": [
            "Semantic consistency across source text, tables, figures, ownership/allocation, and descriptive evidence was not fully checked.",
            "Exact normalized duplicates and review-catalogue membership were checked; partial overlap and contradiction inference were not.",
        ],
        "explanation": "The pilot performs bounded deterministic cross-checks only and must not be interpreted as a complete consistency assessment.",
        "impact": "Review-only pilot finding; no canonical, mapping, freeze, or generation authority is changed.",
        "checking_coverage": [
            "exact normalized candidate-to-canonical requirement matching",
            "exact normalized duplicate candidate matching",
            "approved hierarchy catalogue membership",
            "cross-source semantic, ownership/allocation, and partial-overlap checks NOT_CHECKED",
        ],
    }


def _decision_sheet_digest(workbook_path: Path) -> tuple[str, dict[str, object]]:
    workbook = load_workbook(workbook_path, read_only=True, data_only=False)
    try:
        sheet_data = {}
        for name in workbook.sheetnames:
            if name in {FIGURE_SHEET, FIGURE_BASELINE, FIGURE_CHOICES, FIGURE_GAPS}:
                continue
            worksheet = workbook[name]
            rows = [
                [cell.value for cell in row]
                for row in worksheet.iter_rows()
            ]
            sheet_data[name] = rows
        serialized = _json(sheet_data)
        return _sha256_bytes(serialized.encode("utf-8")), sheet_data
    finally:
        workbook.close()


def _figure_review_headers_match(headers: list[str]) -> bool:
    previous_length = len(REVIEW_FIELDS) - 1
    lengths = (len(REVIEW_FIELDS), *(previous_length - offset for offset in (0, 1, 3, 4, 6, 8)))
    return any(headers == list(REVIEW_FIELDS[:length]) for length in lengths)


def _read_review_rows(workbook_path: Path) -> list[dict[str, str]]:
    workbook = load_workbook(workbook_path, data_only=False)
    try:
        if FIGURE_SHEET not in workbook.sheetnames:
            return []
        worksheet = workbook[FIGURE_SHEET]
        rows = list(worksheet.iter_rows())
        headers = [str(cell.value or "").strip() for cell in rows[0]] if rows else []
        if not _figure_review_headers_match(headers):
            raise ValueError("Figure review columns do not match the governed pilot schema.")
        result = []
        seen = set()
        for row in rows[1:]:
            if not any(cell.value not in (None, "") for cell in row):
                continue
            if any(cell.data_type == "f" for cell in row):
                raise ValueError("Formulas are not allowed in Figure Requirements Review.")
            record = {
                field: "" if cell.value is None else str(cell.value).strip()
                for field, cell in zip(REVIEW_FIELDS, row)
            }
            for field in REVIEW_FIELDS:
                record.setdefault(field, "")
            if not record["candidate_id"] or record["candidate_id"] in seen:
                raise ValueError("Figure review contains a missing or duplicate candidate_id.")
            seen.add(record["candidate_id"])
            result.append(record)
        return result
    finally:
        workbook.close()


def _translation_binding(row: dict[str, str]) -> str:
    return _fingerprint({
        "source_sha256": row["source_sha256"],
        "evidence_sha256": row["evidence_sha256"],
        "candidate_statement": row["candidate_statement"],
        "content_class": row["content_class"],
        "proposal_kind": row["proposal_kind"],
    })


def reviewed_image_path(workbook_path: Path, row: dict[str, str]) -> Path:
    relative = Path(row.get("analyzed_image", ""))
    if not row.get("analyzed_image") or relative.is_absolute():
        raise ValueError("The selected figure has no valid local image link. Refresh the isolated pilot.")
    image_path = (workbook_path.parent / relative).resolve()
    image_root = (workbook_path.parent / "figure_images").resolve()
    if image_path.parent != image_root or image_path.suffix.casefold() != ".png":
        raise ValueError("The figure image link must point to a PNG in the workbook's figure_images directory.")
    if not image_path.is_file():
        raise FileNotFoundError(f"The analyzed figure image is missing: {image_path}")
    return image_path


def _review_image_regions(row: dict[str, str]) -> list[dict] | None:
    return json.loads(row["evidence_text"]).get("image_regions")


def _render_figure_images(
    source: SourcePDF,
    candidates: list[dict[str, str]],
    output_dir: Path,
    *,
    database: Path,
) -> None:
    from retrieval.source_evidence import cached_figure_image, resolve_cached_figure_regions, verify_cached_figure

    if not candidates:
        return
    image_dir = output_dir / "figure_images"
    image_dir.mkdir(exist_ok=True)
    for row in candidates:
        if row["source_file"] != source.relative_path:
            raise ValueError("Figure image candidate belongs to a different source.")
        relative = Path("figure_images") / f"{row['figure_id']}.png"
        image_path = output_dir / relative
        region = json.loads(row["region_bbox_pdf_points"])
        if not image_path.exists():
            evidence = json.loads(row["evidence_text"])
            resolution = resolve_cached_figure_regions(
                database, row["source_file"], row["source_sha256"], int(row["page"]), evidence["caption"], region,
            )
            if resolution["status"] == "repair_needed":
                evidence["image_regions"] = resolution["regions"]
                evidence["image_binding_note"] = resolution["reason"]
                row["evidence_text"] = _json(evidence)
                row["evidence_sha256"] = _sha256_bytes(row["evidence_text"].encode("utf-8"))
            with cached_figure_image(
                database, row["source_file"], row["source_sha256"], int(row["page"]), region,
                regions=_review_image_regions(row),
            ) as image:
                image.save(image_path)
        verify_cached_figure(
            database, row["source_file"], row["source_sha256"], int(row["page"]), region, image_path,
            regions=_review_image_regions(row),
        )
        row["analyzed_image"] = str(relative)


def _prepared_figure(repo_root: Path, source_sha256: str, figure_id: str) -> tuple[dict, Path] | None:
    directory = repo_root / "artifacts/validation/figure_crop_review"
    matches = []
    for path in directory.rglob("review.json"):
        report = json.loads(path.read_text(encoding="utf-8"))
        for item in report["figures"]:
            if item.get("source_sha256") == source_sha256 and item.get("figure_id") == figure_id:
                matches.append((report.get("revision", 1), item, path.parent))
    if not matches:
        return None
    latest = max(item[0] for item in matches)
    candidates = [(item, parent) for revision, item, parent in matches if revision == latest]
    if len({item.get("proposed_sha256", item["status"]) for item, _parent in candidates}) != 1:
        raise ValueError("Conflicting saved image preparations for the same source figure.")
    item, parent = candidates[0]
    if item["status"] == "proposed":
        path = (parent / item["proposed_image"]).resolve()
        if not path.is_relative_to(directory.resolve()) or _sha256_file(path) != item["proposed_sha256"]:
            raise ValueError("Saved S2 image bytes changed; regeneration is not permitted.")
    return dict(item), parent


def write_snapshot_crop_proposals(
    repo_root: Path, snapshot_id: str, *, revision: int = 1,
    figure_ids: Iterable[str] | None = None, native_resolution: bool = False,
    crop_regions: dict[tuple[str, str], list[dict]] | None = None,
) -> Path:
    import base64
    from frozen_review import require_validation_mode, resolve_review_bundle
    from retrieval.source_evidence import (
        CURRENT_RENDER_POLICY, cached_publication_figure_image, propose_cached_figure_crop,
    )

    repo_root = repo_root.resolve()
    require_validation_mode(repo_root)
    from governed_descriptive_scope import FIGURE_DOCUMENTS, figure_reuse_documents
    payload = resolve_review_bundle(repo_root, snapshot_id)
    output = (repo_root / "artifacts/validation/figure_crop_review" / snapshot_id).resolve()
    if not output.is_relative_to(repo_root / "artifacts/validation/figure_crop_review"):
        raise ValueError("Crop proposals must remain inside the selected validation root.")
    if type(revision) is not int or revision < 1:
        raise ValueError("Crop review revision must be a positive integer.")
    if revision > 1:
        output = output / ("revision-" + str(revision))
    if output.exists():
        raise FileExistsError("Crop review already exists; preserve the saved review: " + str(output))
    database = _figure_retrieval_database(repo_root, repo_root / "artifacts/stage1_specs/architecture_mapping_preview.xlsx")
    groups = {}
    selected_ids = set(figure_ids) if figure_ids is not None else None
    for figure in payload["figures"]:
        if not FIGURE_DOCUMENTS.intersection(figure_reuse_documents(figure["review"]["reuse_documents"])):
            continue
        if selected_ids is not None and figure["figure_id"] not in selected_ids:
            continue
        key = (figure["review"]["source_sha256"], figure["figure_id"])
        groups.setdefault(key, []).append(figure)
    if selected_ids is not None and {key[1] for key in groups} != selected_ids:
        raise ValueError("Crop corrections must reference existing snapshot-bound publication figures.")
    output.mkdir(parents=True)
    manifest = {"snapshot_id": snapshot_id, "revision": revision, "authority": False, "approvals_granted": 0,
                "status": "REQUIRES_HUMAN_REVIEW", "figures": []}
    lines = ["# Figure Crop Review", "", "Snapshot ID: " + snapshot_id, "",
             "Proposals only. Saved workbook, approved images and snapshot are unchanged.", "",
             "Confirm the complete diagram, labels and overlays; reject any incomplete crop.", ""]
    for identity, figures in sorted(groups.items()):
        figure = figures[0]
        row = figure["review"]
        token = hashlib.sha256(_json(identity).encode()).hexdigest()[:20]
        directory = output / token
        directory.mkdir()
        original = directory / "original.png"
        original.write_bytes(base64.b64decode(payload["assets"][figure["asset_sha256"]], validate=True))
        prepared = _prepared_figure(repo_root, *identity)
        if prepared is not None:
            proposal, previous_directory = prepared
            if (proposal["original_sha256"] != figure["asset_sha256"]
                    or proposal["source_file"] != row["source_file"] or proposal["caption"] != figure["caption"]
                    or (crop_regions is not None and crop_regions.get(identity) != proposal.get("regions"))):
                raise ValueError("Source figure preparation changed; reuse requires unchanged source and crop bindings.")
            if proposal["status"] == "proposed":
                candidate = directory / "proposed.png"
                candidate.write_bytes((previous_directory / proposal["proposed_image"]).read_bytes())
                proposal["proposed_image"] = str(candidate.relative_to(output))
            proposal["original_image"] = str(original.relative_to(output))
            proposal["destinations"] = [{key: item["review"].get(key, "") for key in (
                "candidate_id", "reuse_documents", "reuse_role", "requirement_scope_node",
                "requirement_scope_level", "source_section", "related_req_ids")} for item in figures]
            manifest["figures"].append(proposal)
            lines.extend(["## " + figure["caption"], "", "Reused saved S2 preparation; no rendering.", ""])
            continue
        region = json.loads(row["region_bbox_pdf_points"])
        reviewed_regions = _review_image_regions(row)
        if crop_regions is not None:
            if identity not in crop_regions or not crop_regions[identity]:
                raise ValueError("Native-quality revision requires the selected crop's exact source regions.")
            proposal = {
                "status": "proposed", "authority": False, "review_required": True,
                "source_file": row["source_file"], "source_sha256": row["source_sha256"],
                "page": int(row["page"]), "caption": figure["caption"], "previous_region": region,
                "regions": crop_regions[identity], "rule": "preserve-reviewed-regions-native-quality-v1",
                "reason": "Same reviewed boundaries; source-native quality revision only. New review required.",
            }
        else:
            proposal = propose_cached_figure_crop(database, row["source_file"], row["source_sha256"],
                                                 int(row["page"]), figure["caption"], region,
                                                 **({"regions": reviewed_regions} if reviewed_regions else {}))
        proposal.update(figure_id=figure["figure_id"], original_image=str(original.relative_to(output)),
                        original_sha256=figure["asset_sha256"],
                        destinations=[{key: item["review"].get(key, "") for key in (
                            "candidate_id", "reuse_documents", "reuse_role", "requirement_scope_node",
                            "requirement_scope_level", "source_section", "related_req_ids")} for item in figures])
        image = None
        if proposal["status"] == "proposed":
            try:
                image, metadata = cached_publication_figure_image(
                    database, row["source_file"], row["source_sha256"], proposal["regions"],
                    allow_rendering_warning=True)
                if (metadata.get("image_source") != "cached_source_native_render"
                        or metadata.get("render_policy") != CURRENT_RENDER_POLICY):
                    image.close()
                    image = None
                    raise ValueError("Complete cached-PDF composition is required; bitmap-only output is forbidden.")
                if metadata.get("render_fidelity", {}).get("status") not in {"PASS", "FAIL"}:
                    image.close()
                    image = None
                    raise ValueError("Initial rendering diagnostics are required.")
                proposal.update(metadata)
            except ValueError as exc:
                proposal.update(status="unresolved", reason="Native source unavailable: " + str(exc))
                from retrieval.render_fidelity import RenderFidelityError
                if isinstance(exc, RenderFidelityError):
                    proposal["render_fidelity_failure"] = exc.report
        lines.extend(["## " + figure["caption"], "", "Status: " + proposal["status"], "",
                      f"Original: [{token}/original.png]({token}/original.png)", ""])
        if image is not None:
            candidate = directory / "proposed.png"
            with image:
                proposal.update(width=image.width, height=image.height,
                                rgb_sha256=hashlib.sha256(image.tobytes()).hexdigest())
                image.save(candidate)
            proposal.update(proposed_image=str(candidate.relative_to(output)), proposed_sha256=_sha256_file(candidate))
            lines.extend([f"Proposed: [{token}/proposed.png]({token}/proposed.png)", ""])
            lines.extend(["Pixel source: " + proposal["image_source"] + "; " + str(proposal["width"])
                          + " x " + str(proposal["height"])
                          + " pixels. No AI, sharpening or preview-image enlargement. Source bitmap detail remains source-limited.", ""])
        lines.extend([proposal["reason"], "", "Destinations: `" + _json(proposal["destinations"]) + "`", ""])
        manifest["figures"].append(proposal)
    (output / "review.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (output / "review.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output


def repair_pending_figure_image(
    repo_root: Path, workbook_path: Path, candidate_id: str, user_id: str,
    *, restore_reviewed_source: bool = False,
) -> dict:
    repo_root, workbook_path = repo_root.resolve(), workbook_path.resolve()
    if not user_id.strip():
        raise ValueError("An explicit user ID is required for figure image repair.")
    if (
        repo_root / "artifacts" / "validation" not in workbook_path.parents
        and not (repo_root / "config" / "validation_mode.json").is_file()
    ):
        raise ValueError("Image repair is limited to the isolated validation workflow.")
    if workbook_path.with_name("~$" + workbook_path.name).exists():
        raise ValueError("Save and close the figure review workbook before repairing its image.")
    before_workbook = _sha256_file(workbook_path)
    rows = _read_review_rows(workbook_path)
    matches = [row for row in rows if row["candidate_id"] == candidate_id and row["record_state"] == "active"]
    if len(matches) != 1:
        raise ValueError("Image repair requires one active figure candidate.")
    row = matches[0]
    image_path = reviewed_image_path(workbook_path, row)
    before_image = _sha256_file(image_path)
    aliases = [item for item in rows if item["record_state"] == "active"
               and item["analyzed_image"] == row["analyzed_image"]]
    for item in aliases:
        if any(item[key] != row[key] for key in (
            "figure_id", "source_file", "source_sha256", "source_revision_id", "page", "region_bbox_pdf_points",
        )):
            raise ValueError("An image alias belongs to a different source/revision/figure region.")
        if (
            item["translation_review_decision"] != "pending_review"
            or item["mapping_review_decision"] != "pending_review"
            or item["translation_approval_fingerprint"] or item["mapping_approval_fingerprint"]
            or json.loads(item["evidence_text"]).get("descriptive_synthesis")
        ):
            if not restore_reviewed_source:
                raise ValueError("A reviewed or interpreted image cannot be replaced by pending-image repair.")
            evidence = json.loads(item["evidence_text"])
            binding = evidence.get("descriptive_synthesis", {}).get("figure_binding", {})
            if (FIGURE_PUBLICATION_POLICY != "image_only" or item["content_class"] != "Description"
                    or item["mapping_review_decision"] not in {"approved", "reassigned"}
                    or item["mapping_approval_fingerprint"] != _mapping_binding(item)
                    or binding.get("image_sha256") != before_image
                    or any(str(binding.get(key, "")) != item[key] for key in (
                        "figure_id", "source_file", "source_sha256", "source_revision_id", "page"))
                    or binding.get("image_regions") != (_review_image_regions(item) or [
                        {"page": int(item["page"]), "region": json.loads(item["region_bbox_pdf_points"])}])):
                raise ValueError("Reviewed image restoration requires unchanged approved source/pixel bindings.")
    prepared = _prepared_figure(repo_root, row["source_sha256"], row["figure_id"])
    if prepared is None:
        raise ValueError("No saved S2 source image to restore; image regeneration is not permitted.")
    proposal, prepared_directory = prepared
    data = (prepared_directory / proposal["original_image"]).read_bytes()
    if (_sha256_bytes(data) != proposal["original_sha256"]
            or proposal["source_file"] != row["source_file"] or str(proposal["page"]) != row["page"]
            or proposal["previous_region"] != json.loads(row["region_bbox_pdf_points"])):
        raise ValueError("Saved S2 source image binding changed.")
    region = json.loads(row["region_bbox_pdf_points"])
    if image_path.read_bytes() == data:
        return {"status": "already_verified", "candidate_id": candidate_id, "image_sha256": before_image}
    backup_dir = workbook_path.parent / "image_backups"
    backup_dir.mkdir(exist_ok=True)
    backup = backup_dir / f"{row['figure_id']}-{before_image[:16]}.png"
    if backup.exists() and _sha256_file(backup) != before_image:
        raise ValueError("Existing image-repair backup has unexpected content.")
    if not backup.exists():
        shutil.copy2(image_path, backup)
    with NamedTemporaryFile(suffix=".png", dir=image_path.parent, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        temporary.write_bytes(data)
        if (_sha256_file(workbook_path) != before_workbook
                or workbook_path.with_name("~$" + workbook_path.name).exists()
                or _sha256_file(image_path) != before_image):
            raise ValueError("Workbook or image changed during repair; no replacement was made.")
        temporary.replace(image_path)
    finally:
        temporary.unlink(missing_ok=True)
    result = {
        "status": "repaired", "candidate_id": candidate_id, "figure_id": row["figure_id"],
        "source_file": row["source_file"], "source_sha256": row["source_sha256"],
        "source_revision_id": row["source_revision_id"], "page": row["page"],
        "region_bbox_pdf_points": region, "prepared_by": user_id.strip(), "at": _now(),
        "previous_image_sha256": before_image, "image_sha256": _sha256_file(image_path),
        "workbook_sha256": before_workbook, "backup": str(backup),
        "verification": "COPIED_SAVED_S2_SOURCE_BYTES", "workbook_changed": False,
        "approvals_granted": 0, "pdf_files_read": False,
        "restore_reviewed_source": restore_reviewed_source,
        "preserved_mapping_bindings": {item["candidate_id"]: item["mapping_approval_fingerprint"]
                                       for item in aliases},
    }
    with workbook_path.with_name("figure_image_repair_history.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(_json(result) + "\n")
    return result


def _mapping_binding(row: dict[str, str]) -> str:
    return _fingerprint({
        "source_sha256": row["source_sha256"],
        "source_revision_id": row["source_revision_id"], "figure_id": row["figure_id"],
        "page": row["page"], "region_bbox_pdf_points": row["region_bbox_pdf_points"],
        "image_regions": _review_image_regions(row),
        "caption": json.loads(row["evidence_text"]).get("caption"),
        **({"evidence_sha256": row["evidence_sha256"], "candidate_statement": row["candidate_statement"]}
           if row["content_class"] != "Description" else {}),
        "content_class": row["content_class"],
        "proposal_kind": row["proposal_kind"],
        "figure_scope_level": row["figure_scope_level"],
        "figure_scope_node": row["figure_scope_node"],
        "figure_scope_path": row["figure_scope_path"],
        "requirement_scope_level": row["requirement_scope_level"],
        "requirement_scope_node": row["requirement_scope_node"],
        "requirement_scope_path": row["requirement_scope_path"],
        "mapping_rationale": row["mapping_rationale"],
        "approved_classification": row["approved_classification"],
        "matched_canonical_id": row["matched_canonical_id"],
        "reuse_documents": row.get("reuse_documents", ""),
        "reuse_role": row.get("reuse_role", "context"),
        **({"publication_sections_json": row["publication_sections_json"],
            "source_section": row.get("source_section", ""), "source_context": row.get("source_context", "")}
           if row.get("publication_sections_json") else {}),
    })


def _refresh_approval(
    row: dict[str, str],
    prefix: str,
    binding: str,
    history: list[dict[str, str]],
) -> None:
    decision_field = prefix + "_review_decision"
    fingerprint_field = prefix + "_approval_fingerprint"
    reviewer_field = prefix + "_reviewer"
    reviewed_at_field = prefix + "_reviewed_at"
    decision = row[decision_field].casefold()
    if decision not in ALLOWED_REVIEW_DECISIONS:
        raise ValueError(f"Invalid {decision_field} for {row['candidate_id']}: {row[decision_field]}")
    prior_fingerprint = row[fingerprint_field]
    if decision in {"approved", "reassigned"}:
        if prior_fingerprint and prior_fingerprint != binding:
            history.append({
                "event": "approval_invalidated", "candidate_id": row["candidate_id"],
                "review_kind": prefix, "previous_decision": decision,
                "previous_fingerprint": prior_fingerprint, "at": _now(),
            })
            row[decision_field] = "pending_review"
            row[fingerprint_field] = ""
            row[reviewed_at_field] = ""
        elif not prior_fingerprint:
            row[fingerprint_field] = binding
            row[reviewed_at_field] = _now()
            history.append({
                "event": "approval_bound", "candidate_id": row["candidate_id"],
                "review_kind": prefix, "reviewer": row[reviewer_field],
                "fingerprint": binding, "at": row[reviewed_at_field],
            })


def _reconcile_review_text(workbook, rows: list[dict[str, str]], events: list[dict]) -> None:
    if FIGURE_BASELINE not in workbook.sheetnames:
        return
    values = workbook[FIGURE_BASELINE].iter_rows(values_only=True)
    headers = next(values)
    baseline = {
        str(values[0]): {str(key): "" if value is None else str(value).strip()
                         for key, value in zip(headers, values)}
        for values in values if values[0]
    }
    for row in rows:
        previous = baseline.get(row["candidate_id"])
        if previous is None or row["machine_proposal_statement"] == previous["machine_proposal_statement"]:
            continue
        if (
            row["candidate_statement"] != previous["candidate_statement"]
            and row["candidate_statement"] != row["machine_proposal_statement"]
        ):
            raise ValueError(
                "Conflicting U/V review text edits; reconcile the two texts before refresh: " + row["candidate_id"]
            )
        evidence = json.loads(row["evidence_text"])
        existing = evidence.get("review_text_override", {})
        generated = existing.get("generated_statement", previous["machine_proposal_statement"])
        evidence["review_text_override"] = {
            "origin": "human_column_U", "candidate_id": row["candidate_id"],
            "generated_statement": generated,
            "reviewed_text_sha256": _sha256_bytes(row["machine_proposal_statement"].encode("utf-8")),
            "semantic_status": "reviewer-authored text; source interpretation and approval remain separate",
        }
        serialized = _json(evidence)
        if len(serialized) > 32767:
            raise ValueError("Reviewed text evidence exceeds Excel's cell limit: " + row["candidate_id"])
        events.append({
            "event": "review_text_edited", "candidate_id": row["candidate_id"], "field": "machine_proposal_statement",
            "previous_text": previous["machine_proposal_statement"],
            "reviewed_text": row["machine_proposal_statement"], "at": _now(),
            "reviewer": row["translation_reviewer"],
        })
        row.update(candidate_statement=row["machine_proposal_statement"], evidence_text=serialized,
                   evidence_sha256=_sha256_bytes(serialized.encode("utf-8")))


def _merge_candidate_rows(
    existing_rows: list[dict[str, str]],
    discovered: list[dict[str, str]],
    history: list[dict[str, str]],
    format_review: dict[str, str] | None = None,
    *,
    preserve_saved_choices: bool = False,
) -> list[dict[str, str]]:
    current_by_id = {
        row["candidate_id"]: row for row in existing_rows
        if _is_graphical_region(row["figure_label"], row["figure_id"], format_review)
    }
    discovered_by_id = {
        row["candidate_id"]: row for row in discovered
        if _is_graphical_region(row["figure_label"], row["figure_id"], format_review)
    }
    result = []
    image_links = {
        row["figure_id"]: row.get("analyzed_image", "") for row in discovered_by_id.values()
    }
    for candidate_id, proposed in sorted(discovered_by_id.items()):
        previous = current_by_id.pop(candidate_id, None)
        if previous is None:
            row = dict(proposed)
        else:
            row = dict(previous)
            old_machine = previous["machine_proposal_statement"]
            review_override = json.loads(previous["evidence_text"]).get("review_text_override")
            if previous["candidate_statement"] == old_machine and not preserve_saved_choices and not review_override:
                row["candidate_statement"] = proposed["machine_proposal_statement"]
            for field in REVIEW_FIELDS:
                if field in {
                    "content_class", "proposal_kind", "reuse_documents", "reuse_role", "publication_sections_json",
                    "candidate_statement", "translation_review_decision",
                    "translation_reviewer", "translation_reviewed_at",
                    "translation_approval_fingerprint", "mapping_review_decision",
                    "mapping_reviewer", "mapping_reviewed_at",
                    "mapping_approval_fingerprint", "approved_classification",
                    "matched_canonical_id", "figure_scope_level", "figure_scope_node",
                    "figure_scope_path", "requirement_scope_level",
                    "requirement_scope_node", "requirement_scope_path",
                    "mapping_rationale", "reviewer_notes",
                }:
                    continue
                if field == "review_caption" and previous.get(field):
                    continue
                if field == "machine_proposal_statement" and review_override:
                    continue
                row[field] = proposed.get(field, "")
            if review_override:
                updated_evidence = json.loads(row["evidence_text"])
                updated_evidence["review_text_override"] = dict(
                    review_override,
                    generated_statement=(
                        review_override["generated_statement"] if preserve_saved_choices
                        else proposed["machine_proposal_statement"]
                    ),
                )
                row["evidence_text"] = _json(updated_evidence)
                row["evidence_sha256"] = _sha256_bytes(row["evidence_text"].encode("utf-8"))
            row["record_state"] = "active"
            if (
                previous["mapping_review_decision"] == "pending_review"
                and not previous["mapping_rationale"]
                and not previous["figure_scope_node"] and not previous["requirement_scope_node"]
                and proposed.get("requirement_scope_node")
            ):
                for field in (
                    "approved_classification", "mapping_rationale",
                    "figure_scope_level", "figure_scope_node", "figure_scope_path",
                    "requirement_scope_level", "requirement_scope_node", "requirement_scope_path",
                ):
                    row[field] = proposed[field]
        if not row.get("reuse_role") and not preserve_saved_choices:
            row["reuse_role"] = "context"
        if not row["translation_reviewer"] and row["mapping_reviewer"]:
            row["translation_reviewer"] = row["mapping_reviewer"]
        if row["translation_reviewer"] and (
            not row["mapping_reviewer"] or not row["mapping_approval_fingerprint"]
        ):
            row["mapping_reviewer"] = row["translation_reviewer"]
        node = row["requirement_scope_node"]
        for prefix in ("figure", "requirement"):
            if row[f"{prefix}_scope_node"] and not row[f"{prefix}_scope_path"]:
                row[f"{prefix}_scope_path"] = row[f"{prefix}_scope_node"]
        if node and not row.get("reuse_documents") and not preserve_saved_choices:
            row["reuse_documents"] = LEVEL_CHOICES.get(node, "IPOS")
        _refresh_approval(row, "translation", _translation_binding(row), history)
        _refresh_approval(row, "mapping", _mapping_binding(row), history)
        result.append(row)
    for candidate_id, old in sorted(current_by_id.items()):
        row = dict(old)
        if preserve_saved_choices:
            result.append(row)
            continue
        row["analyzed_image"] = image_links.get(row["figure_id"], row.get("analyzed_image", ""))
        if row["record_state"] != "superseded":
            row["record_state"] = "superseded"
            history.append({
                "event": "candidate_superseded", "candidate_id": candidate_id,
                "at": _now(),
            })
        result.append(row)
    return sorted(result, key=lambda row: (row["source_file"].casefold(), int(row["page"]), row["candidate_id"]))


def _scope_level(node: str) -> str:
    if node == "System":
        return "system"
    return "subsystem" if node in LEVEL_CHOICES else "block"


def _approved_database_mapping_proposals(repo_root: Path) -> dict[tuple[str, str, str], list[dict[str, str]]]:
    database = repo_root / "data" / "canonical" / "canonical_store.sqlite"
    if not database.is_file():
        return {}
    context = json.loads((repo_root / "config" / "project_context.json").read_text(encoding="utf-8"))
    connection = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        rows = connection.execute(
            """SELECT DISTINCT rp.source_spec_id, rp.source_revision_id,
                      COALESCE(rp.source_req_id, cr.source_req_id) AS source_req_id,
                      am.approved_block, crr.approved_classification, am.mapping_id
                 FROM architecture_mappings am
                 JOIN canonical_requirements cr
                   ON cr.canonical_requirement_id = am.canonical_requirement_id
                 JOIN canonical_requirement_revisions crr ON crr.revision_id = cr.current_revision_id
                 JOIN requirement_provenance rp ON rp.revision_id = cr.current_revision_id
                WHERE am.project_id = ? AND cr.project_id = am.project_id
                  AND am.lifecycle_state = 'approved' AND cr.lifecycle_state = 'approved'""",
            (str(context.get("project_name") or repo_root.name),),
        ).fetchall()
    finally:
        connection.close()
    result: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        key = (str(row["source_spec_id"]), str(row["source_revision_id"]), str(row["source_req_id"] or ""))
        result[key].append({
            "approved_block": str(row["approved_block"] or ""),
            "approved_classification": str(row["approved_classification"] or ""),
            "mapping_id": str(row["mapping_id"]),
        })
    return result


def _propose_review_mappings(repo_root: Path, workbook_path: Path, candidates: list[dict[str, str]]) -> None:
    references = {
        reference["candidate_id"]: reference for reference in collect_figure_mapping_references(
            repo_root, workbook_path, candidates, include_reviewed=True,
        )
    }
    for candidate in candidates:
        if (
            candidate["mapping_review_decision"] != "pending_review"
            or candidate["figure_scope_node"] or candidate["requirement_scope_node"]
        ):
            continue
        _apply_scope_proposal(
            candidate, references.get(candidate["candidate_id"], {}).get("scope_proposal", {}),
        )


def _apply_scope_proposal(candidate: dict[str, str], proposal: dict) -> None:
    if proposal.get("status") != "pending_user_review":
        return
    for prefix in ("figure", "requirement"):
        candidate[f"{prefix}_scope_level"] = proposal["scope_level"]
        candidate[f"{prefix}_scope_node"] = proposal["node"]
        candidate[f"{prefix}_scope_path"] = proposal["node"]
    candidate["approved_classification"] = proposal["classification"]
    candidate["mapping_rationale"] = proposal["rationale"]
    candidate["reuse_documents"] = LEVEL_CHOICES.get(proposal["node"], "IPOS")


def _figure_interpretation_audit_rows(worksheet, rows) -> tuple[list[str], list[list[str]]]:
    headers = [
        "candidate_id", "figure", "source_reference", "retrieval_route",
        "interpretation_status", "review_decision", "supporting_record_ids", "gap",
    ]
    audit_rows = []
    issues = {
        issue["affected_records"][0]: issue for issue in _interpretation_findings(rows)
    }
    for row in rows:
        if row["record_state"] != "active" or row["content_class"] != "Description":
            continue
        evidence = json.loads(row["evidence_text"])
        lookup = evidence.get("rag_description_lookup", {})
        synthesis = evidence.get("descriptive_synthesis", {})
        issue = issues.get(row["candidate_id"])
        if issue is None:
            continue
        audit_rows.append([
            row["candidate_id"], row["review_caption"] or row["figure_label"],
            f"{row['source_file']}, PDF page {row['page']}",
            lookup.get("route", "prepared_source_interpretation" if synthesis else "NOT_CHECKED"),
            "PARTIAL" if synthesis and issue else ("NOT_CHECKED" if issue else "covered_requires_review"),
            row["translation_review_decision"],
            ";".join(record["record_id"] for record in lookup.get("records", [])),
            issue["explanation"] if issue else "Source-bound interpretation remains subject to explicit approval.",
        ])
        if issue:
            index = next(
                row_index for row_index, candidate in enumerate(rows, start=2)
                if candidate["candidate_id"] == row["candidate_id"]
            )
            for area in (f"T{index}", f"V{index}", f"AT{index}"):
                worksheet.conditional_formatting.add(area, FormulaRule(
                    formula=["TRUE"], fill=PatternFill("solid", fgColor="FFF2CC"),
                ))
    return headers, audit_rows


def _reuse_document_choices() -> list[str]:
    return [",".join(items) for size in range(1, 5)
            for items in combinations(("IPOS", "DRS", "SRS", "ARS"), size)]


def _figure_review_controls(workbook, worksheet, merged, candidates) -> None:
    from governed_descriptive_scope import DOCUMENT_ROLES

    catalogue = _review_catalogue(workbook)
    choices = workbook[FIGURE_CHOICES] if FIGURE_CHOICES in workbook.sheetnames else workbook.create_sheet(FIGURE_CHOICES)
    choices.delete_rows(1, choices.max_row)
    lists = {
        "All": catalogue,
        "System": [node for node in catalogue if _scope_level(node) == "system"],
        "Subsystem": [node for node in catalogue if _scope_level(node) == "subsystem"],
        "Block": [node for node in catalogue if _scope_level(node) == "block"],
        "Classification": ["System", "Digital", "Analog"],
        "ReuseDocuments": _reuse_document_choices(),
    }
    for column, (name, values) in enumerate(lists.items(), 1):
        choices.cell(1, column, name)
        for index, value in enumerate(values, 2):
            choices.cell(index, column, value)
        range_name = "Figure" + name + "Choices"
        if range_name in workbook.defined_names:
            del workbook.defined_names[range_name]
        letter = get_column_letter(column)
        workbook.defined_names.add(DefinedName(
            range_name, attr_text=f"'{FIGURE_CHOICES}'!${letter}$2:${letter}${max(2, len(values) + 1)}",
        ))
    choices.sheet_state = "hidden"
    baseline = workbook[FIGURE_BASELINE] if FIGURE_BASELINE in workbook.sheetnames else workbook.create_sheet(FIGURE_BASELINE)
    baseline.delete_rows(1, baseline.max_row)
    baseline.append([*REVIEW_FIELDS, "validated_row_approval"])
    for row in merged:
        approved = (
            row["record_state"] == "active"
            and (row["content_class"] == "Description" and FIGURE_PUBLICATION_POLICY == "image_only"
                 or row["translation_review_decision"] in {"approved", "reassigned"})
            and row["mapping_review_decision"] in {"approved", "reassigned"}
            and not _row_review_errors(row, set(catalogue))
        )
        baseline.append([*[row.get(field, "") for field in REVIEW_FIELDS], approved])
    for cells in baseline:
        for cell in cells:
            if isinstance(cell.value, str):
                cell.data_type = "s"
    baseline.sheet_state = "hidden"
    worksheet.conditional_formatting = ConditionalFormattingList()
    state_column = get_column_letter(REVIEW_FIELDS.index("record_state") + 1)
    proposal_column = get_column_letter(REVIEW_FIELDS.index("proposal_kind") + 1)
    class_column = get_column_letter(REVIEW_FIELDS.index("content_class") + 1)
    translation_column = get_column_letter(REVIEW_FIELDS.index("translation_review_decision") + 1)
    mapping_column = get_column_letter(REVIEW_FIELDS.index("mapping_review_decision") + 1)
    active_formula = f'AND(${state_column}2="active",${translation_column}2<>"rejected",${mapping_column}2<>"rejected")'
    approved_formula = (
        f'AND(N("figure-local-review-colors-v1")=0,${state_column}2="active",'
        f'EXACT(${translation_column}2,"approved"),EXACT(${mapping_column}2,"approved"))'
    )
    required_formulas = {}
    for field in FIGURE_REVIEW_FIELDS:
        applicable = "TRUE"
        if FIGURE_PUBLICATION_POLICY == "image_only" and field in {"machine_proposal_statement", "translation_review_decision"}:
            applicable = f'${class_column}2<>"Description"'
        elif field == "matched_canonical_id":
            applicable = f'${proposal_column}2="proposed_revision"'
        elif field in {"reuse_documents", "reuse_role", "publication_sections_json"}:
            applicable = f'AND(${class_column}2="Description",${proposal_column}2="additional_evidence")'
        required_formulas[field] = f"AND({active_formula},{applicable})"
    apply_review_color_rules(
        worksheet, FIGURE_REVIEW_FIELDS, approved_formula,
        pending_color="F4B183", required_formulas=required_formulas,
    )
    audit_headers, audit_rows = _figure_interpretation_audit_rows(worksheet, merged)
    comments = {
        "machine_proposal_statement": "Editable review text (U). Save/close Excel with the validation GUI running: shared validation automatically synchronizes V, audits your edit and invalidates stale approvals. Refresh Saved Review only reloads the window. Orange is pending; green requires validated item approval.",
        "candidate_statement": "Read-only text under review. Existing text is preserved; approve it through translation_review_decision rather than editing this cell.",
        "source_context": "Source provenance remains read-only. Follow this cell's hyperlink to open the full scrollable context text, or select it and expand Excel's formula bar. Row height can also be resized.",
        "translation_review_decision": "Main text approval control. approved approves the exact candidate text/evidence; mapping approval is separate.",
        "translation_reviewer": "Single reviewer name for both translation and mapping approval. Mapping reviewer is populated as hidden audit metadata; earlier recorded reviewer identities are preserved.",
        "mapping_review_decision": "Approves scope, classification and selected reuse destinations. Does not approve the translation.",
        "approved_classification": "Source domain: System, Digital or Analog. This is not an approval flag.",
        "figure_scope_level": "Overall figure scope: system; an existing intermediate domain (subsystem); an existing block; or unresolved. It is not a document destination.",
        "requirement_scope_level": "Scope of this derived item, independent of the overall figure. Main Controller/ADSP are blocks in the current governed catalogue, not automatically subsystems.",
        "reuse_documents": "Select a complete document combination; a selection replaces the cell. Comma-separated manual entry is also allowed. IPOS requires an existing block.",
        "reuse_role": "Descriptive paragraph role. The existing destination checker decides whether the selected role is supported for each document.",
        "publication_sections_json": 'Reviewed exact paragraph per approved reuse document. For a block-scoped DRS figure, use e.g. {"IPOS":"1.5.1","DRS":["4.7.1","block:Core"]} to repeat it. Include every reuse document; placement does not change ownership.',
        "proposal_kind": "additional_evidence adds descriptive context to the reuse pool; new_requirement/proposed_revision use canonical staging. Pending items never become generation authority.",
        "mapping_reference": "Script-retrieved paragraph/requirement references and existing mapped-block candidates. These are review aids, not an assignment or approval of this figure's scope.",
    }
    if FIGURE_PUBLICATION_POLICY == "image_only":
        comments.update({
            "machine_proposal_statement": "Image-only review: source caption, not generated image prose. Approval of this text is not required for image reuse.",
            "candidate_statement": "Source caption used for image-only reuse; no OCR/LLM description is rendered in specifications.",
            "translation_review_decision": "Legacy text-review history only. Image reuse requires verified pixels and mapping/destination approval, not text approval.",
            "translation_reviewer": "Reviewer identity retained for mapping approval; no automatic text approval is required.",
        })
    for field, text in comments.items():
        worksheet.cell(1, REVIEW_FIELDS.index(field) + 1).comment = Comment(text, "Review workflow")
    worksheet.cell(1, REVIEW_FIELDS.index("mapping_review_decision") + 1).comment = Comment(
        comments["mapping_review_decision"] + " Orange marks required outstanding review inputs. "
        "After Save/Close, the running GUI automatically validates both saved approvals; applicable orange cells become green. "
        "Editing alone never approves; changing approved inputs restores orange.",
        "Review workflow",
    )
    for prefix in ("figure", "requirement"):
        level = get_column_letter(REVIEW_FIELDS.index(prefix + "_scope_level") + 1)
        node = get_column_letter(REVIEW_FIELDS.index(prefix + "_scope_node") + 1)
        validation = DataValidation(
            type="list",
            formula1=f'INDIRECT(IF(${level}2="system","FigureSystemChoices",IF(${level}2="subsystem","FigureSubsystemChoices",IF(${level}2="block","FigureBlockChoices","FigureAllChoices"))))',
            allow_blank=True, showDropDown=False,
        )
        validation.showErrorMessage = True
        validation.error = "Select an existing catalogue choice appropriate to the scope level."
        worksheet.add_data_validation(validation)
        validation.add(f"{node}2:{node}{max(2, worksheet.max_row)}")
    for field, formula, strict in (
        ("approved_classification", "=FigureClassificationChoices", True),
        ("reuse_documents", "=FigureReuseDocumentsChoices", False),
        ("reuse_role", '"' + ",".join(sorted(set(role for roles in DOCUMENT_ROLES.values() for role in roles))) + '"', True),
    ):
        column = get_column_letter(REVIEW_FIELDS.index(field) + 1)
        validation = DataValidation(type="list", formula1=formula, allow_blank=True, showDropDown=False)
        validation.showErrorMessage = strict
        validation.showInputMessage = True
        validation.prompt = comments.get(field, "Choose an approved review value.")[:255]
        worksheet.add_data_validation(validation)
        validation.add(f"{column}2:{column}{max(2, worksheet.max_row)}")


def _preserve_other_review_extensions(source: Path, destination: Path) -> None:
    def sheet_parts(archive):
        main = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
        relation = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
        links = {
            entry.attrib["Id"]: (
                entry.attrib["Target"].lstrip("/") if entry.attrib["Target"].startswith("/")
                else posixpath.normpath(posixpath.join("xl", entry.attrib["Target"]))
            )
            for entry in ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        }
        return {
            sheet.attrib["name"]: links[sheet.attrib[relation]]
            for sheet in ElementTree.fromstring(archive.read("xl/workbook.xml")).find(main + "sheets")
        }

    replacements = {}
    with zipfile.ZipFile(source) as original, zipfile.ZipFile(destination) as updated:
        targets = sheet_parts(updated)
        for name, part in sheet_parts(original).items():
            if name in {FIGURE_SHEET, FIGURE_BASELINE, FIGURE_CHOICES} or name not in targets:
                continue
            text = original.read(part).decode("utf-8")
            extension = re.search(r"<extLst\b[^>]*>.*?</extLst>", text, re.S)
            if extension is None:
                continue
            namespaces = re.findall(r'\s+xmlns(?::[\w.-]+)?="[^"]+"', re.search(r"<worksheet\b[^>]*>", text)[0])
            existing_declarations = extension[0].split(">", 1)[0]
            namespaces = [
                namespace for namespace in namespaces
                if namespace.strip().split("=", 1)[0] + "=" not in existing_declarations
            ]
            preserved = extension[0].replace("<extLst", "<extLst" + "".join(namespaces), 1)
            target = targets[name]
            body = re.sub(r"<extLst\b[^>]*>.*?</extLst>", "", updated.read(target).decode("utf-8"), flags=re.S)
            replacements[target] = body.replace("</worksheet>", preserved + "</worksheet>").encode("utf-8")
    if not replacements:
        return
    with NamedTemporaryFile(suffix=".xlsx", dir=destination.parent, delete=False) as handle:
        rewritten = Path(handle.name)
    with zipfile.ZipFile(destination) as archive, zipfile.ZipFile(rewritten, "w", zipfile.ZIP_DEFLATED) as output:
        for entry in archive.infolist():
            output.writestr(entry, replacements.get(entry.filename, archive.read(entry.filename)))
    rewritten.replace(destination)


def refresh_figure_document_choices(workbook_path: Path) -> None:
    """Update only the figure-document control without changing reviewed values."""
    workbook_path = Path(workbook_path)
    if workbook_path.with_name("~$" + workbook_path.name).exists():
        raise ValueError("Save and close the figure review workbook before refreshing it.")
    before_hash = _sha256_file(workbook_path)
    before_rows = _read_review_rows(workbook_path)
    before_digest, _ = _decision_sheet_digest(workbook_path)
    with NamedTemporaryFile(suffix=".xlsx", prefix=workbook_path.stem + ".",
                            dir=workbook_path.parent, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        shutil.copy2(workbook_path, temporary)
        workbook = load_workbook(temporary)
        try:
            worksheet = workbook[FIGURE_SHEET]
            if not _figure_review_headers_match([str(cell.value or "").strip() for cell in worksheet[1]]):
                raise ValueError("An existing Figure Requirements Review sheet has an unknown schema.")
            choices = workbook[FIGURE_CHOICES]
            header = "ReuseDocuments"
            columns = [cell.column for cell in choices[1] if cell.value == header]
            if len(columns) > 1:
                raise ValueError("Duplicate figure document choice columns.")
            column = columns[0] if columns else choices.max_column + 1
            choices.cell(1, column, header)
            for index in range(2, max(choices.max_row, len(_reuse_document_choices()) + 1) + 1):
                choices.cell(index, column).value = None
            for index, value in enumerate(_reuse_document_choices(), 2):
                choices.cell(index, column, value)
            name = "FigureReuseDocumentsChoices"
            if name in workbook.defined_names:
                del workbook.defined_names[name]
            letter = get_column_letter(column)
            workbook.defined_names.add(DefinedName(
                name, attr_text=f"'{FIGURE_CHOICES}'!${letter}$2:${letter}${len(_reuse_document_choices()) + 1}"))
            reuse_column = get_column_letter(REVIEW_FIELDS.index("reuse_documents") + 1)
            probe = f"{reuse_column}2"
            validations = [item for item in worksheet.data_validations.dataValidation if probe in item]
            expected = {f"{reuse_column}{index}" for index in range(2, max(2, worksheet.max_row) + 1)}
            if (len(validations) != 1
                    or len(validations[0].sqref.ranges) != 1
                    or any(cell not in validations[0] for cell in expected)):
                raise ValueError("Unexpected reuse document validation; refusing to alter the workbook.")
            validations[0].formula1 = "=" + name
            validations[0].showErrorMessage = False
            validations[0].showInputMessage = True
            validations[0].prompt = "Select the complete combination; selecting replaces the cell."
            worksheet.cell(1, REVIEW_FIELDS.index("reuse_documents") + 1).comment = Comment(
                "Select a complete document combination; a selection replaces the cell. "
                "Comma-separated manual entry is also allowed.", "Review workflow")
            section_column = REVIEW_FIELDS.index("publication_sections_json") + 1
            worksheet.cell(1, section_column).comment = Comment(
                'Reviewed paragraph per reuse document. A DRS block figure may use '
                '{"IPOS":"1.5.1","DRS":["4.7.1","block:Core"]}.', "Review workflow")
            for row in worksheet.iter_rows(min_row=2, min_col=section_column, max_col=section_column):
                row[0].protection = Protection(locked=False)
            workbook.save(temporary)
        finally:
            workbook.close()
        _preserve_other_review_extensions(workbook_path, temporary)
        if _read_review_rows(temporary) != before_rows or _decision_sheet_digest(temporary)[0] != before_digest:
            raise ValueError("Dropdown refresh changed reviewed values or another review sheet.")
        if (_sha256_file(workbook_path) != before_hash
                or workbook_path.with_name("~$" + workbook_path.name).exists()):
            raise ValueError("The workbook changed or opened during refresh; save, close and retry.")
        temporary.replace(workbook_path)
    finally:
        temporary.unlink(missing_ok=True)


def _write_review_sheet(
    workbook_path: Path,
    candidates: list[dict[str, str]],
    format_review: dict[str, str] | None = None,
    *,
    draft_updates: dict[str, dict[str, str]] | None = None,
    preserve_saved_choices: bool = False,
    caption_exclusions: list[dict] | None = None,
) -> tuple[str, str]:
    if workbook_path.with_name("~$" + workbook_path.name).exists():
        raise ValueError("Save and close the figure review workbook before refreshing it.")
    before_file_hash = _sha256_file(workbook_path)
    before_digest, _ = _decision_sheet_digest(workbook_path)
    with NamedTemporaryFile(
        suffix=".xlsx", prefix=workbook_path.stem + ".", dir=workbook_path.parent, delete=False,
    ) as handle:
        temporary = Path(handle.name)
    shutil.copy2(workbook_path, temporary)
    workbook = load_workbook(temporary)
    try:
        if FIGURE_GAPS in workbook.sheetnames:
            del workbook[FIGURE_GAPS]
        if FIGURE_SHEET in workbook.sheetnames:
            worksheet = workbook[FIGURE_SHEET]
            if not _figure_review_headers_match([str(cell.value or "").strip() for cell in worksheet[1]]):
                raise ValueError("An existing Figure Requirements Review sheet has an unknown schema.")
            existing_rows = _read_review_rows(temporary)
            worksheet.delete_rows(1, worksheet.max_row)
        else:
            worksheet = workbook.create_sheet(FIGURE_SHEET)
            existing_rows = []
        history_path = workbook_path.with_name("approval_history.jsonl")
        history = []
        if history_path.exists():
            history = [
                json.loads(line)
                for line in history_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
        events: list[dict[str, str]] = []
        _reconcile_review_text(workbook, existing_rows, events)
        if draft_updates is None:
            if preserve_saved_choices:
                candidates = [row for row in existing_rows if row["record_state"] == "active"]
            merged = _merge_candidate_rows(
                existing_rows, candidates, events, format_review,
                preserve_saved_choices=preserve_saved_choices,
            )
        else:
            if set(draft_updates) - {row["candidate_id"] for row in existing_rows}:
                raise ValueError("Draft compilation references an unknown figure candidate.")
            merged = [dict(row, **draft_updates.get(row["candidate_id"], {})) for row in existing_rows]
        exclusions = _load_caption_exclusions(workbook_path) if caption_exclusions is None else caption_exclusions
        excluded = {_caption_exclusion_key(entry["original_row"]) for entry in exclusions
                    if entry["status"] == "PROVEN_REFERENCE_ONLY"}
        merged = [row for row in merged if _caption_exclusion_key(row) not in excluded]
        worksheet.append(list(REVIEW_FIELDS))
        for row in merged:
            if row["content_class"] == "Description" and FIGURE_PUBLICATION_POLICY == "image_only":
                caption = str(json.loads(row["evidence_text"])["caption"])
                if row["machine_proposal_statement"] != caption or row["candidate_statement"] != caption:
                    events.append({"event": "image_prose_retired", "candidate_id": row["candidate_id"],
                                   "previous_row": dict(row), "at": _now()})
                    row.update(machine_proposal_statement=caption, candidate_statement=caption,
                               translation_review_decision="pending_review", translation_approval_fingerprint="")
                root = next((parent for parent in workbook_path.parents
                             if (parent / "config" / "project_context.json").is_file()), None)
                assessment = _image_only_assessment(root, workbook_path, row)
                evidence = json.loads(row["evidence_text"])
                evidence["image_only_assessment"] = assessment
                row["evidence_text"] = _json(evidence)
                row["evidence_sha256"] = _sha256_bytes(row["evidence_text"].encode("utf-8"))
            row["description_rationale"] = row.get("description_rationale") or _description_rationale(row)
            worksheet.append([row.get(field, "") for field in REVIEW_FIELDS])
        header_fill = PatternFill("solid", fgColor="1F4E78")
        editable = {
            "machine_proposal_statement",
            "content_class", "proposal_kind",
            "approved_classification", "matched_canonical_id",
            "figure_scope_level", "figure_scope_node", "figure_scope_path",
            "requirement_scope_level", "requirement_scope_node",
            "requirement_scope_path", "mapping_rationale",
            "translation_review_decision", "translation_reviewer",
            "mapping_review_decision", "reviewer_notes",
            "reuse_documents", "reuse_role", "publication_sections_json",
        }
        for cell in worksheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for row_cells in worksheet.iter_rows(min_row=2):
            image_link = row_cells[REVIEW_FIELDS.index("analyzed_image")].value
            for cell, field in zip(row_cells, REVIEW_FIELDS):
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                cell.protection = Protection(locked=field not in editable)
                if (field in {"machine_proposal_statement", "candidate_statement", "translation_review_decision"}
                    and row_cells[REVIEW_FIELDS.index("content_class")].value == "Description"
                    and FIGURE_PUBLICATION_POLICY == "image_only"):
                    cell.protection = Protection(locked=True)
                if field in {"figure_label", "review_caption", "analyzed_image"} and image_link and cell.value:
                    cell.hyperlink = str(image_link)
                    cell.font = Font(color="0563C1", underline="single")
                if field == "source_context" and cell.value:
                    context_dir = workbook_path.parent / "figure_contexts"
                    context_dir.mkdir(exist_ok=True)
                    identity = str(row_cells[REVIEW_FIELDS.index("candidate_id")].value)
                    relative = Path("figure_contexts") / (_fingerprint(identity)[:20] + ".txt")
                    (workbook_path.parent / relative).write_text(str(cell.value), encoding="utf-8")
                    cell.hyperlink = str(relative)
                    cell.font = Font(color="0563C1", underline="single")
        for index, field in enumerate(REVIEW_FIELDS, start=1):
            dimension = worksheet.column_dimensions[get_column_letter(index)]
            dimension.hidden = field in HIDDEN_REVIEW_FIELDS
            dimension.width = (
                75 if field in {"evidence_text", "candidate_statement", "machine_proposal_statement", "unresolved_portions", "source_context", "description_rationale", "mapping_reference"}
                else 45 if field in {"review_caption", "analyzed_image"}
                else 30 if field == "source_file"
                else 8 if field == "page"
                else 30 if field in {"figure_labels", "mapping_rationale", "figure_scope_path", "requirement_scope_path"}
                else 18
            )
        worksheet.freeze_panes = "J2"
        worksheet.auto_filter.ref = worksheet.dimensions
        worksheet.data_validations.dataValidation = []
        choices = (
            ("content_class", ",".join(sorted(CONTENT_CLASSES))),
            ("proposal_kind", ",".join(sorted(PROPOSAL_KINDS))),
            ("translation_review_decision", ",".join(sorted(ALLOWED_REVIEW_DECISIONS))),
            ("mapping_review_decision", ",".join(sorted(ALLOWED_REVIEW_DECISIONS))),
            ("figure_scope_level", ",".join(sorted(SCOPE_LEVELS))),
            ("requirement_scope_level", ",".join(sorted(SCOPE_LEVELS))),
        )
        headers = list(REVIEW_FIELDS)
        for field, values in choices:
            validation = DataValidation(type="list", formula1=f'"{values}"', allow_blank=False)
            validation.showErrorMessage = True
            validation.errorStyle = "stop"
            worksheet.add_data_validation(validation)
            validation.add(f"{get_column_letter(headers.index(field) + 1)}2:{get_column_letter(headers.index(field) + 1)}{max(2, worksheet.max_row)}")
        if "Approved Block Choices" not in workbook.sheetnames:
            raise ValueError("Cannot map figure evidence without the canonical Approved Block Choices sheet.")
        _figure_review_controls(workbook, worksheet, merged, candidates)
        audit_headers, audit_rows = _figure_interpretation_audit_rows(worksheet, merged)
        worksheet.protection.sheet = True
        worksheet.protection.selectLockedCells = False
        worksheet.protection.selectUnlockedCells = False
        worksheet.protection.autoFilter = False
        worksheet.protection.formatColumns = False
        worksheet.protection.formatRows = False
        worksheet.sheet_view.showGridLines = True
        audit_fields = HIDDEN_REVIEW_FIELDS | {
            "canonical_requirement_id", "supplementary_staged_id", "supplementary_source_chunk_id",
        }
        for review_sheet in workbook.worksheets:
            if review_sheet.sheet_state != "visible":
                continue
            for header in review_sheet[1]:
                if str(header.value or "").strip() in audit_fields:
                    review_sheet.column_dimensions[header.column_letter].hidden = True
        workbook.save(temporary)
    finally:
        workbook.close()
    _preserve_other_review_extensions(workbook_path, temporary)
    after_digest, _ = _decision_sheet_digest(temporary)
    if before_digest != after_digest:
        temporary.unlink(missing_ok=True)
        raise RuntimeError("Pilot workbook update changed an existing review sheet.")
    if _sha256_file(workbook_path) != before_file_hash or workbook_path.with_name("~$" + workbook_path.name).exists():
        temporary.unlink(missing_ok=True)
        raise ValueError("The workbook changed or opened during preparation. Save/close and retry.")
    temporary.replace(workbook_path)
    from review_audit_report import update_review_audit_report

    try:
        update_review_audit_report(
            workbook_path,
            {FIGURE_GAPS: (audit_headers, audit_rows)},
        )
    except (OSError, ValueError, KeyError, zipfile.BadZipFile,
            IllegalCharacterError, InvalidFileException) as exc:
        print(f"[WARN] Figure interpretation audit report could not be updated; figure review continues: {exc}")
    if events:
        with history_path.open("a", encoding="utf-8", newline="\n") as handle:
            for event in events:
                handle.write(_json(event) + "\n")
    return before_digest, after_digest


def _row_review_errors(row: dict[str, str], catalogue: set[str]) -> list[dict[str, object]]:
    findings = []
    if row["record_state"] != "active":
        return findings
    if row["content_class"] not in CONTENT_CLASSES:
        findings.append(_finding("invalid_content_class", row, "Content class must be Requirement or Description.", ["review sheet schema"]))
    if row["proposal_kind"] not in PROPOSAL_KINDS:
        findings.append(_finding("invalid_proposal_kind", row, "Proposal kind is not in the governed candidate set.", ["review sheet schema"]))
    if row["source_req_id"]:
        findings.append(_finding("invented_source_id", row, "A figure candidate must not present a generated identity as a source-authored ID.", ["review sheet provenance"]))
    for field in ("translation_review_decision", "mapping_review_decision"):
        if row[field].casefold() not in ALLOWED_REVIEW_DECISIONS:
            findings.append(_finding("invalid_review_decision", row, f"{field} is not an existing review decision.", ["existing review decision vocabulary"]))
    if (row["content_class"] != "Description" or FIGURE_PUBLICATION_POLICY != "image_only") and row["translation_review_decision"].casefold() in {"approved", "reassigned"}:
        if row["translation_approval_fingerprint"] != _translation_binding(row):
            findings.append(_finding("stale_translation_approval", row, "Translation approval is not bound to current text and evidence.", ["approval fingerprint"]))
        if not row["translation_reviewer"] or not row["translation_reviewed_at"]:
            findings.append(_finding("incomplete_translation_approval", row, "Translation approval requires a reviewer and review timestamp.", ["Figure Requirements Review"]))
    if row["mapping_review_decision"].casefold() in {"approved", "reassigned"}:
        if row["content_class"] == "Description" and row["proposal_kind"] == "additional_evidence":
            from governed_descriptive_scope import figure_reuse_documents
            try:
                figure_reuse_documents(row.get("reuse_documents", ""))
            except ValueError as exc:
                findings.append(_finding("invalid_reuse_documents", row, str(exc), ["Figure Requirements Review"]))
        if row.get("publication_sections_json"):
            from snapshot_publication import reviewed_figure_sections
            try:
                reviewed_figure_sections(row)
                if not row.get("source_context", "").strip():
                    raise ValueError("Reviewed figure paragraph placement requires verified native source context.")
            except ValueError as exc:
                findings.append(_finding("invalid_publication_destination", row, str(exc), ["Figure Requirements Review"]))
        if row["mapping_approval_fingerprint"] != _mapping_binding(row):
            findings.append(_finding("stale_mapping_approval", row, "Mapping approval is not bound to current scope and evidence.", ["approval fingerprint"]))
        if not row["mapping_reviewer"] or not row["mapping_reviewed_at"]:
            findings.append(_finding("incomplete_mapping_approval", row, "Mapping approval requires a reviewer and review timestamp.", ["Figure Requirements Review"]))
        for scope in ("figure", "requirement"):
            node = row[f"{scope}_scope_node"]
            level = row[f"{scope}_scope_level"]
            if not node or node not in catalogue or level != _scope_level(node):
                findings.append(_finding("invalid_approved_mapping", row, f"Approved {scope} mapping must target an existing catalogue node at a valid hierarchy level.", ["Approved Block Choices"]))
            if not row[f"{scope}_scope_path"].strip():
                findings.append(_finding("incomplete_approved_mapping", row, f"Approved {scope} mapping needs its catalogue path/key.", ["Figure Requirements Review"]))
        if not row["mapping_rationale"].strip():
            findings.append(_finding("missing_mapping_rationale", row, "Approved mapping requires a reviewer rationale.", ["Figure Requirements Review"]))
        if row["approved_classification"] not in {"System", "Digital", "Analog"}:
            findings.append(_finding("invalid_approved_classification", row, "Select System, Digital or Analog as the source domain.", ["Approved Block Choices"]))
    if not row["candidate_statement"].strip() and (row["content_class"] != "Description" or FIGURE_PUBLICATION_POLICY != "image_only"):
        findings.append(_finding("missing_candidate_text", row, "Candidate translation is empty.", ["Figure Requirements Review"]))
    return findings


def _review_errors(workbook_path: Path) -> list[dict[str, object]]:
    workbook = load_workbook(workbook_path, read_only=True, data_only=False)
    try:
        if FIGURE_SHEET not in workbook.sheetnames:
            raise ValueError("The isolated workbook lacks Figure Requirements Review.")
        catalogue = set(_review_catalogue(workbook))
        baseline_text = {}
        if FIGURE_BASELINE in workbook.sheetnames:
            values = workbook[FIGURE_BASELINE].iter_rows(values_only=True)
            headers = next(values)
            text_column = headers.index("machine_proposal_statement")
            baseline_text = {str(row[0]): str(row[text_column] or "") for row in values if row[0]}
    finally:
        workbook.close()
    rows = _read_review_rows(workbook_path)
    findings = [
        finding for row in rows
        for finding in _row_review_errors(row, catalogue)
    ]
    findings.extend(
        _finding("unsynchronized_review_text", row,
                 "Column U changed: save/close and run saved-review validation (automatic in the GUI) before using this item.",
                 ["saved workbook review text"])
        for row in rows if row["candidate_id"] in baseline_text
        and row["machine_proposal_statement"] != baseline_text[row["candidate_id"]]
    )
    return findings


def _read_existing_issues(path: Path) -> list[dict[str, object]]:
    if not path.exists():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1 or not isinstance(payload.get("issues"), list):
        raise ValueError("Existing graphical issue report has an unsupported schema.")
    return payload["issues"]


def _exclude_table_history(
    output_dir: Path,
    existing_rows: list[dict[str, str]],
    old_issues: list[dict[str, object]],
    format_review: dict[str, str] | None = None,
) -> list[dict[str, object]]:
    table_rows = [
        row for row in existing_rows
        if not _is_graphical_region(row["figure_label"], row["figure_id"], format_review)
    ]
    if not table_rows:
        return old_issues
    table_ids = {row["candidate_id"] for row in table_rows}
    archive_path = output_dir / "excluded_table_analysis.json"
    archive = json.loads(archive_path.read_text(encoding="utf-8")) if archive_path.exists() else {
        "schema_version": 1,
        "reason": "Tables are outside graphical analysis; their review belongs to the existing table workflow.",
        "authority": "Exclusion audit only; these records are not graphical candidates or active findings.",
        "candidates": [],
        "issues": [],
    }
    archived_rows = {row["candidate_id"]: row for row in archive["candidates"]}
    archived_issues = {issue["issue_id"]: issue for issue in archive["issues"]}
    archived_rows.update({row["candidate_id"]: row for row in table_rows})
    retained_issues = []
    for issue in old_issues:
        affected = set(issue.get("affected_records", []))
        if not affected.intersection(table_ids):
            retained_issues.append(issue)
            continue
        archived_issues[issue["issue_id"]] = issue
        provenance = issue.get("exact_provenance", {})
        if affected - table_ids and isinstance(provenance, dict) and "sources" in provenance:
            retained_issues.append({
                **issue,
                "affected_records": sorted(affected - table_ids),
            })
    archive["candidates"] = sorted(archived_rows.values(), key=lambda row: row["candidate_id"])
    archive["issues"] = sorted(archived_issues.values(), key=lambda issue: issue["issue_id"])
    archive["updated_at"] = _now()
    archive_path.write_text(
        json.dumps(archive, indent=2, ensure_ascii=True, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return retained_issues


def _merge_issue_history(
    old_issues: list[dict[str, object]],
    current_findings: list[dict[str, object]],
) -> list[dict[str, object]]:
    old_by_id = {str(issue["issue_id"]): issue for issue in old_issues}
    current_by_id = {str(issue["issue_id"]): issue for issue in current_findings}
    merged = []
    for issue_id, finding in sorted(current_by_id.items()):
        previous = old_by_id.pop(issue_id, None)
        row = dict(previous or {})
        row.update(finding)
        row.setdefault("first_seen", _now())
        row["last_seen"] = _now()
        row.setdefault("review_status", "open")
        row.setdefault("reviewer", "")
        row.setdefault("resolution", "")
        merged.append(row)
    for issue_id, previous in sorted(old_by_id.items()):
        row = dict(previous)
        if row.get("review_status") not in {"resolved", "superseded"}:
            row["review_status"] = "superseded"
            row["superseded_at"] = _now()
        merged.append(row)
    return sorted(merged, key=lambda row: str(row["issue_id"]))


def _write_issue_reports(output_dir: Path, issues: list[dict[str, object]], coverage: dict[str, object]) -> None:
    payload = {
        "schema_version": 1,
        "generated_at": _now(),
        "status": "NOT_CHECKED" if any(
            issue.get("issue_type", "").endswith("_not_checked") for issue in issues
        ) else ("PARTIAL" if issues else "REVIEW_REQUIRED"),
        "authority": "review_only; no canonical, mapping, freeze, or generation writes",
        "checking_coverage": coverage,
        "issues": issues,
    }
    json_path = output_dir / "contradictions_ambiguities.json"
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=True, sort_keys=True) + "\n", encoding="utf-8")
    counts = Counter(str(issue["issue_type"]) for issue in issues)
    lines = [
        "# Graphical Evidence Pilot - Contradictions and Ambiguities",
        "",
        f"- Status: **{payload['status']}**",
        "- Authority: review-only; no issue changes a specification or workflow gate.",
        "- Open, resolved, and superseded history is preserved across pilot reruns.",
        "",
        "## Coverage",
        "",
        f"- Sources inspected: {coverage.get('source_count', 0)}",
        f"- Figures/regions inventoried: {coverage.get('figure_count', 0)}",
        f"- Candidates: {coverage.get('candidate_count', 0)}",
        f"- Raster OCR: {coverage.get('ocr_status', 'NOT_CHECKED')}",
        f"- Context-bound descriptive rewrites: {coverage.get('contextual_description_count', 0)}",
        "- Contextual prose is realized from locally interpreted, source-bound facts using the shared descriptive composer; it is not automatic OCR or approved translation.",
        "- source_section and source_context retain the containing section, paragraphs before/after and exact cited source spans, separately from rewritten machine_proposal_statement prose.",
        "- description_rationale explains why a figure has only a minimal summary or a partial interpretation; it is review commentary, not specification prose or an exclusion decision.",
        "- Type-specific coverage tracks block functions/connections/hierarchy, FSM states/transitions/conditions, and timing signals/reference relationships. Missing interpretation remains NOT_CHECKED.",
        f"- Format-reviewed source regions: {coverage.get('format_reviewed_regions', 0)}",
        "- Actual tables are excluded based on the recorded title/format/content review, not caption prefixes alone.",
        "- Original source captions remain traceable; reviewed caption corrections do not alter source PDFs.",
        "- Click the figure caption or analyzed_image hyperlink in Figure Requirements Review, or use GUI Architecture Map Review > Review Figure Images (Pilot).",
        "- Image links open local snapshots of the recorded PDF evidence region; adjacent source context may be visible.",
        "",
        "## Findings",
        "",
    ]
    if not issues:
        lines.append("No findings recorded; this is not a claim of complete consistency.")
    else:
        for issue_type, count in sorted(counts.items()):
            lines.append(f"- `{issue_type}`: {count}")
        lines.append("")
        for issue in issues:
            lines.extend([
                f"### {issue['issue_id']} - {issue['issue_type']}",
                "",
                f"- Review status: {issue.get('review_status', 'open')}",
                f"- Affected records: {', '.join(issue.get('affected_records', []))}",
                f"- Explanation: {issue.get('explanation', '')}",
                f"- Impact: {issue.get('impact', '')}",
                f"- Provenance: `{_json(issue.get('exact_provenance', {}))}`",
                f"- Resolution: {issue.get('resolution', '') or 'Not resolved'}",
                "",
            ])
    (output_dir / "contradictions_ambiguities.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_candidates_csv(path: Path, candidates: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(REVIEW_FIELDS), extrasaction="ignore")
        writer.writeheader()
        writer.writerows(candidates)


class FigureSemanticSupport(TypedDict):
    record_id: str
    text: str


class FigureRelationship(TypedDict):
    kind: str
    container: NotRequired[str]
    members: NotRequired[list[str]]
    endpoints: NotRequired[list[list[str]]]


class FigureDescriptionFact(TypedDict):
    subject: str
    action: str
    objects: list[str]
    source_refs: list[str]
    condition: NotRequired[str]
    modality: NotRequired[str]
    negative: NotRequired[bool]
    plural_subject: NotRequired[bool]
    qualifiers: NotRequired[list[str]]
    coordination: NotRequired[str]
    relationship_refs: NotRequired[list[str]]
    semantic_support: NotRequired[list[FigureSemanticSupport]]


def _figure_relationship_realization(
    item: FigureDescriptionFact,
    relationships: dict[str, FigureRelationship],
    support: dict[str, str],
) -> tuple[FigureDescriptionFact, dict[str, object]]:
    from workflow_routing import _descriptive_join

    identities = item.get("relationship_refs", [])
    if not identities:
        return item, {}
    if not isinstance(identities, list) or any(identity not in relationships for identity in identities):
        raise ValueError("Figure fact references an unknown depicted relationship.")
    bindings = item.get("semantic_support", [])
    for binding in bindings:
        record_id, quote = binding["record_id"], binding["text"]
        if (
            record_id == "figure" or record_id not in item["source_refs"]
            or record_id not in support or not quote.strip()
            or " ".join(quote.split()) not in " ".join(support[record_id].split())
        ):
            raise ValueError("Figure relationship semantic support is not bound to its associated source text.")
    audit = {
        "relationship_refs": identities,
        "semantic_support": bindings,
        "realization_basis": "source_bound_semantics" if bindings else "depicted_relationship",
    }
    if bindings:
        return {
            **item,
            "qualifiers": [*item.get("qualifiers", []), "according to the associated source text"],
        }, audit

    observations = []
    for identity in identities:
        relationship = relationships[identity]
        kind = relationship["kind"]
        if kind in {"containment", "separate_blocks"}:
            members = relationship.get("members")
            if not isinstance(members, list) or not members or any(not isinstance(member, str) or not member.strip() for member in members):
                raise ValueError("Depicted containment or separate blocks require explicit member labels.")
            if kind == "containment":
                container = relationship.get("container")
                if not isinstance(container, str) or not container.strip():
                    raise ValueError("Depicted containment requires an explicit drawn boundary.")
                if len(identities) == 1:
                    return {
                        "subject": f"The depicted {container} boundary", "action": "enclose",
                        "objects": members, "source_refs": item["source_refs"],
                    }, audit
                observations.append(f"{_descriptive_join(members)} within the depicted {container} boundary")
            else:
                observations.append(f"{_descriptive_join(members)} as separately drawn blocks")
        elif kind == "connections":
            endpoints = relationship.get("endpoints")
            if (
                not isinstance(endpoints, list) or not endpoints
                or any(not isinstance(pair, list) or len(pair) != 2 or any(
                    not isinstance(endpoint, str) or not endpoint.strip() for endpoint in pair
                ) for pair in endpoints)
            ):
                raise ValueError("Depicted connections require explicit pairs of endpoint labels.")
            links = list(dict.fromkeys(f"between {left} and {right}" for left, right in endpoints))
            observations.append(("a connection " if len(links) == 1 else "connections ") + _descriptive_join(links))
        else:
            raise ValueError("Unknown depicted relationship kind: " + str(kind))
    return {
        "subject": "The diagram", "action": "show", "objects": observations,
        "source_refs": item["source_refs"],
    }, audit


def _apply_description_proposals(
    sources: list[SourcePDF],
    candidates: list[dict[str, str]],
    proposal_path: Path,
) -> None:
    if not proposal_path.exists():
        return
    raise ValueError("Legacy authored description proposals cannot generate figure text. Use deterministic full regeneration.")
    from workflow_routing import (
        DRS_DESCRIPTIVE_PROFILE,
        DescriptiveFact,
        compose_descriptive_paragraphs,
        literal_synthesis_conflict,
        natural_descriptive_prose_findings,
        validate_descriptive_paragraphs,
    )

    payload = json.loads(proposal_path.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1 or payload.get("source_sha256") != {
        source.relative_path: _sha256_file(source.path) for source in sources
    }:
        raise ValueError("Figure description proposals are not bound to the current source PDFs.")
    sources_by_name = {source.relative_path: source for source in sources}
    source_texts: dict[str, list[str]] = {}
    for figure_id, proposal in payload["proposals"].items():
        matches = [
            row for row in candidates
            if row["figure_id"] == figure_id and row["content_class"] == "Description"
            and row["proposal_kind"] == "unresolved_correspondence"
        ]
        if len(matches) != 1:
            raise ValueError(f"Figure description proposal has no unique active description: {figure_id}")
        candidate = matches[0]
        source = sources_by_name[candidate["source_file"]]
        figure_page = int(candidate["page"])
        original_evidence = {
            key: value for key, value in json.loads(candidate["evidence_text"]).items()
            if key not in {"source_context", "descriptive_synthesis"}
        }
        context_records = []
        before_figure = []
        after_figure = []
        with pymupdf.open(source.path) as document:
            page_texts = [page.get_text("text", sort=True) for page in document]
            source_texts[source.relative_path] = page_texts
            caption_label, caption_title = original_evidence["caption"].split(":", 1)
            caption_pattern = (
                r"\s+".join(re.escape(word) for word in caption_label.split())
                + r"\s*[:.-]?\s*"
                + r"\s+".join(re.escape(word) for word in caption_title.split())
            )
            caption_matches = list(re.finditer(caption_pattern, page_texts[figure_page - 1]))
            if len(caption_matches) != 1:
                raise ValueError(f"Figure caption is not uniquely located in its source page: {figure_id}")
            caption_match = caption_matches[0]
            for record in proposal["context_records"]:
                context_source_name = record.get("source_file", source.relative_path)
                if context_source_name not in sources_by_name:
                    raise ValueError(f"Figure context references an unknown project source: {figure_id}")
                context_source = sources_by_name[context_source_name]
                if context_source_name not in source_texts:
                    with pymupdf.open(context_source.path) as context_document:
                        source_texts[context_source_name] = [
                            page.get_text("text", sort=True) for page in context_document
                        ]
                context_pages = source_texts[context_source_name]
                first_page, last_page = record["first_page"], record["last_page"]
                if not 1 <= first_page <= last_page <= len(context_pages):
                    raise ValueError(f"Figure context has an invalid page range: {figure_id}")
                boundaries = []
                for page_number, anchor in (
                    (first_page, record["start_anchor"]), (last_page, record["end_anchor"]),
                ):
                    pattern = r"\s+".join(re.escape(word) for word in anchor.split())
                    found = list(re.finditer(pattern, context_pages[page_number - 1]))
                    if not anchor.strip() or len(found) != 1:
                        raise ValueError(f"Figure context anchor is missing or ambiguous: {figure_id}")
                    boundaries.append(found[0])
                spans = []
                for page_number in range(first_page, last_page + 1):
                    text = context_pages[page_number - 1]
                    start = boundaries[0].start() if page_number == first_page else 0
                    end = boundaries[1].end() if page_number == last_page else len(text)
                    if end <= start:
                        raise ValueError(f"Figure context boundaries are reversed: {figure_id}")
                    spans.append({
                        "page": page_number, "start": start, "end": end,
                        "text": text[start:end],
                        "source_file": context_source_name,
                        "source_sha256": _sha256_file(context_source.path),
                    })
                    if context_source_name != source.relative_path:
                        continue
                    if page_number < figure_page:
                        before_figure.append(text[start:end])
                    elif page_number > figure_page:
                        after_figure.append(text[start:end])
                    else:
                        if start < caption_match.start():
                            before_figure.append(text[start:min(end, caption_match.start())])
                        if end > caption_match.end():
                            after_figure.append(text[max(start, caption_match.end()):end])
                context_records.append({
                    "record_id": record["record_id"], "kind": record["kind"], "spans": spans,
                })

        support = {
            record["record_id"]: "\n".join(span["text"] for span in record["spans"])
            for record in context_records
        }
        if len(support) != len(context_records) or "figure" in support:
            raise ValueError(f"Figure context has duplicate or reserved record identities: {figure_id}")
        support["figure"] = _json(original_evidence)
        paragraphs = []
        fact_support = []
        for group_number, group in enumerate(proposal["paragraphs"], start=1):
            facts = []
            for item in group:
                refs = item["source_refs"]
                if not refs or len(set(refs)) != len(refs) or set(refs) - support.keys():
                    raise ValueError(f"Figure descriptive fact has missing or unknown source support: {figure_id}")
                if not isinstance(item["objects"], list) or not item["objects"]:
                    raise ValueError(f"Figure descriptive fact requires an object list: {figure_id}")
                item, relationship_audit = _figure_relationship_realization(
                    item, proposal.get("relationships", {}), support,
                )
                fact = DescriptiveFact(
                    subject=item["subject"], action=item["action"], objects=tuple(item["objects"]),
                    source=f"{candidate['source_file']}:{figure_id}:" + ",".join(refs),
                    statement="\n".join(support[ref] for ref in refs),
                    scope="architecture", section=proposal["prose_role"],
                    domain="shared", layer="integration",
                    condition=item.get("condition", ""), modality=item.get("modality", ""),
                    negative=item.get("negative", False),
                    plural_subject=item.get("plural_subject", False),
                    qualifiers=tuple(item.get("qualifiers", [])),
                    coordination=item.get("coordination", "and"),
                )
                facts.append(fact)
                fact_support.append({
                    "fact_id": fact.fact_id, "paragraph": group_number,
                    "source_refs": refs,
                    **relationship_audit,
                })
            realized = compose_descriptive_paragraphs(facts, profile=DRS_DESCRIPTIVE_PROFILE)
            findings = validate_descriptive_paragraphs(
                realized, facts=facts, profile=DRS_DESCRIPTIVE_PROFILE,
            )
            if findings:
                raise ValueError(f"Figure descriptive synthesis failed: {figure_id}: " + "; ".join(findings))
            paragraphs.append(" ".join(paragraph.text for paragraph in realized))
        prose = "\n\n".join(paragraphs)
        if not prose.strip() or natural_descriptive_prose_findings(prose):
            raise ValueError(f"Figure description is empty or not descriptive prose: {figure_id}")
        if literal_synthesis_conflict(prose, [
            text for identity, text in support.items() if identity != "figure" and len(text.strip()) >= 80
        ]):
            raise ValueError(f"Figure description copies a source context instead of re-elaborating it: {figure_id}")
        interpretation = proposal["interpretation"]
        interpretation_type = interpretation["figure_type"]
        aspects = interpretation["aspects"]
        if (
            interpretation_type not in INTERPRETATION_ASPECTS
            or set(aspects) != set(INTERPRETATION_ASPECTS[interpretation_type])
        ):
            raise ValueError(f"Figure interpretation lacks its type-specific coverage dimensions: {figure_id}")
        for aspect in aspects.values():
            if aspect["status"] not in {"covered", "partial", "not_checked", "unresolved"}:
                raise ValueError(f"Figure interpretation has an invalid coverage status: {figure_id}")
            references = aspect["paragraphs"]
            if (
                not isinstance(references, list)
                or any(type(index) is not int or not 1 <= index <= len(paragraphs) for index in references)
                or (aspect["status"] in {"covered", "partial"} and not references)
                or not aspect["notes"].strip()
            ):
                raise ValueError(f"Figure interpretation requires paragraph support and an explicit coverage note: {figure_id}")
        evidence = {
            **original_evidence,
            "source_context": {
                "section": proposal["section"],
                "containing_paragraph": proposal["containing_paragraph"],
                "records": context_records,
                "before_figure": "\n\n".join(before_figure).strip(),
                "after_figure": "\n\n".join(after_figure).strip(),
            },
            "descriptive_synthesis": {
                "method": "shared_descriptive_fact_composition",
                "authority": "pending figure translation review only",
                "fact_support": fact_support,
                "proposal_sha256": _fingerprint(proposal),
                "limitations": proposal.get("limitations", []),
                "interpretation": interpretation,
                **({"relationships": proposal["relationships"]} if proposal.get("relationships") else {}),
            },
        }
        candidate["evidence_text"] = _json(evidence)
        candidate["evidence_sha256"] = _sha256_bytes(candidate["evidence_text"].encode("utf-8"))
        candidate["machine_proposal_statement"] = prose
        candidate["candidate_statement"] = prose
        candidate["source_section"] = proposal["section"] + "\n" + proposal["containing_paragraph"]
        candidate["source_context"] = "\n\n".join([
            f"Section: {proposal['section']}\nParagraph: {proposal['containing_paragraph']}",
            *(
                f"{record['record_id']} ({record['kind']})\n"
                + "\n".join(
                    f"{span['source_file']}, PDF page {span['page']}, "
                    f"characters {span['start']}:{span['end']}:\n{span['text']}"
                    for span in record["spans"]
                )
                for record in context_records
            ),
        ])
        candidate["related_req_ids"] = ";".join(sorted(
            set(filter(None, candidate["related_req_ids"].split(";")))
            | set(SOURCE_ID_RE.findall(candidate["source_context"]))
        ))
        coverage = candidate["interpretation_coverage"].split(";")
        for value in ("bound_before_after_context", "shared_descriptive_fact_composition", "local_visual_interpretation"):
            if value not in coverage:
                coverage.append(value)
        candidate["interpretation_coverage"] = ";".join(coverage)
        for resolved_gap in (
            "Figure labels and internal semantics require human interpretation.",
            "No nearby descriptive text was deterministically associated.",
        ):
            candidate["unresolved_portions"] = candidate["unresolved_portions"].replace(resolved_gap, "").strip()
        if proposal.get("limitations"):
            for limitation in proposal["limitations"]:
                if limitation not in candidate["unresolved_portions"]:
                    candidate["unresolved_portions"] = (candidate["unresolved_portions"] + " " + limitation).strip()


def _description_rationale(candidate: dict[str, str], figure_note: str = "") -> str:
    if candidate["record_state"] != "active" or candidate["content_class"] != "Description":
        return ""
    synthesis = json.loads(candidate["evidence_text"]).get("descriptive_synthesis")
    if synthesis is None:
        lookup = json.loads(candidate["evidence_text"]).get("rag_description_lookup", {})
        explanation = figure_note or (
            "Only a caption/native-label inventory is available; no context-bound descriptive "
            "interpretation has been prepared for this figure."
        )
        if lookup:
            explanation += " RAG routes attempted: " + ", ".join(
                attempt["stage"] for attempt in lookup["attempts"]
            ) + ". "
            explanation += lookup.get("not_filled_reason") or (
                "Retrieved source fragments still need interpretation; no complete supported prose was composed."
                if lookup["records"] else "No complete source-text support was found in the exact containing paragraph."
            )
        return (
            explanation
            + " Detailed interpretation is NOT CHECKED, not a finding that the figure has no "
            "requirements or useful descriptive content. Review the linked image with its "
            "associated paragraph and definitions before completing the translation."
        )
    incomplete = [
        name for name, aspect in synthesis["interpretation"]["aspects"].items()
        if aspect["status"] != "covered"
    ]
    return (
        "A context-bound descriptive rewrite is present. "
        + ("Coverage remains partial for: " + ", ".join(incomplete) + ". " if incomplete else "")
        + (f"{len(synthesis.get('limitations', []))} source fragments remain unsupported and are retained in the evidence audit. "
           if synthesis.get("method") == "shared_RAG_contextual_semantic_composition_v1"
           and synthesis.get("limitations") else "")
        + "Translation still requires explicit review; see unresolved_portions for the remaining limitations."
    )


def _image_only_assessment(repo_root: Path | None, workbook_path: Path, row: dict[str, str]) -> dict:
    from retrieval.source_evidence import verify_cached_figure

    if repo_root is None:
        return {"status": "NOT_CHECKED", "gap": "No configured project context is available for image verification."}
    try:
        verify_cached_figure(
            _figure_retrieval_database(repo_root, workbook_path), row["source_file"], row["source_sha256"],
            int(row["page"]), json.loads(row["region_bbox_pdf_points"]), reviewed_image_path(workbook_path, row),
            regions=_review_image_regions(row),
        )
    except (ValueError, OSError) as error:
        return {"status": "NOT_CHECKED", "gap": "Image source binding is not verified: " + str(error)}
    return {"status": "VERIFIED", "gap": "", "publication_policy": "image_only"}


def _figure_description_quality(candidate: dict[str, str]) -> dict:
    evidence = json.loads(candidate["evidence_text"])
    if candidate["content_class"] == "Description" and FIGURE_PUBLICATION_POLICY == "image_only":
        assessment = evidence.get("image_only_assessment", {"status": "NOT_CHECKED", "gap": "Source image has not been checked for image-only reuse."})
        return {
            "candidate_id": candidate["candidate_id"], "figure": candidate["review_caption"] or candidate["figure_label"],
            "figure_type": candidate["figure_type"], "description_style": "image_only_caption",
            "status": "IMAGE_ONLY_REQUIRES_MAPPING_APPROVAL",
            "gaps": [assessment["gap"]] if assessment["status"] != "VERIFIED" else [],
            "review_decision": candidate["mapping_review_decision"], "source_completeness_approved": False,
        }
    synthesis = evidence.get("descriptive_synthesis", {})
    figure_type = synthesis.get("interpretation", {}).get("figure_type", candidate["figure_type"])
    gaps = []
    if synthesis.get("method") == "local-pixel-topology-v1":
        gaps.extend(synthesis.get("limitations", []))
    elif synthesis.get("method") == "source-phase-inventory-v1":
        gaps.append("Only the source-defined phase inventory was verified; retained description and complete image/timing semantics are not newly certified.")
    elif synthesis.get("method") == FIGURE_DESCRIPTION_RULE:
        gaps.append("Legacy supplied observations are not verified script-origin image analysis; retained review text is not deterministic machine evidence.")
    if not synthesis:
        gaps.append("Only inventory/caption text is available; contextual relationships are not described.")
    elif synthesis.get("description_style") != FIGURE_DESCRIPTION_STYLE and figure_type in {"timing", "fsm"}:
        gaps.append(
            "The complete ordered signal sequence, clock/interval endpoints and source conditions need the contextual description check."
            if figure_type == "timing" else
            "Directed state connections, paths/loops and shown transition conditions/actions need the contextual description check."
        )
    if evidence.get("review_text_override"):
        gaps.append("Reviewer-authored wording requires explicit semantic review; generated-fact checks do not certify new claims.")
    if figure_type in {"flowchart", "fsm", "block_diagram"} and not synthesis.get("behavioral_checks"):
        gaps.append("Functional container roles, directed control/data/status paths, entry/exit, loops and interfaces are not behaviorally crosschecked.")
    math = synthesis.get("math_algorithm", {})
    if math.get("blockers"):
        gaps.extend(math["blockers"])
    return {
        "candidate_id": candidate["candidate_id"], "figure": candidate["review_caption"] or candidate["figure_label"],
        "figure_type": figure_type, "description_style": synthesis.get("description_style", "legacy_or_unchecked"),
        "status": "REQUIRES_REVIEW" if gaps else "STRUCTURE_CHECKED_REQUIRES_APPROVAL",
        "gaps": gaps, "review_decision": candidate["translation_review_decision"],
        "source_completeness_approved": False,
    }


def _interpretation_findings(candidates: list[dict[str, str]]) -> list[dict[str, object]]:
    findings = []
    for candidate in candidates:
        if candidate["record_state"] != "active" or candidate["content_class"] != "Description":
            continue
        evidence = json.loads(candidate["evidence_text"])
        synthesis = evidence.get("descriptive_synthesis")
        quality = _figure_description_quality(candidate)
        quality_note = " Description-quality gaps: " + "; ".join(quality["gaps"]) if quality["gaps"] else ""
        if FIGURE_PUBLICATION_POLICY == "image_only":
            if quality["gaps"]:
                findings.append(_finding(
                    "image_only_source_binding_not_checked", candidate, "; ".join(quality["gaps"]),
                    ["image-only source pixels/caption/placement; no automatic image-description prose"],
                ))
            continue
        if synthesis is None:
            aspects = INTERPRETATION_ASPECTS.get(candidate["figure_type"], INTERPRETATION_ASPECTS["diagram"])
            findings.append(_finding(
                "descriptive_interpretation_not_checked", candidate,
                "The caption/label summary is not a full contextual description; "
                "the following dimensions still need source-bound interpretation: " + ", ".join(aspects) + ". "
                + (candidate.get("description_rationale") or _description_rationale(candidate)) + quality_note,
                ["native caption/text inventory", "type-specific descriptive interpretation NOT_CHECKED"],
            ))
        else:
            aspects = synthesis["interpretation"]["aspects"]
            incomplete = [name for name, value in aspects.items() if value["status"] != "covered"]
            if incomplete:
                findings.append(_finding(
                    "descriptive_interpretation_partial", candidate,
                    "Context-bound prose is available, but these interpretation dimensions are not complete: "
                    + ", ".join(incomplete) + "." + quality_note,
                    [f"{name}:{value['status']}: {value['notes']}" for name, value in aspects.items()],
                ))
            elif quality["gaps"]:
                findings.append(_finding(
                    "description_quality_incomplete", candidate, quality_note.strip(),
                    ["full figure description-quality review; approval is separate"],
                ))
    return findings


def run_pilot(repo_root: Path, output_dir: Path | None = None) -> dict[str, object]:
    repo_root = repo_root.resolve()
    workbook_source = repo_root / "artifacts" / "stage1_specs" / "architecture_mapping_preview.xlsx"
    output_dir = (output_dir or repo_root / "artifacts" / "validation" / "graphical_evidence_pilot_20261029").resolve()
    if output_dir == repo_root or repo_root not in output_dir.parents:
        raise ValueError("Pilot output must be a new directory inside artifacts/validation.")
    if output_dir == workbook_source.parent or workbook_source.resolve() == output_dir:
        raise ValueError("The pilot output cannot be the official workbook directory.")
    output_dir.mkdir(parents=True, exist_ok=True)
    pilot_workbook = output_dir / "architecture_mapping_preview_pilot.xlsx"
    manifest_path = output_dir / "pilot_manifest.json"
    source_sha = _sha256_file(workbook_source)
    if manifest_path.exists():
        prior_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if prior_manifest.get("active_workbook_sha256_at_start") != source_sha:
            raise RuntimeError("The active workbook changed after pilot creation; start a new isolated pilot directory.")
    else:
        shutil.copy2(workbook_source, pilot_workbook)

    sources = discover_project_pdfs(repo_root)
    format_review_path = output_dir / "figure_format_review.json"
    format_review: dict[str, str] = {}
    caption_corrections: dict[str, str] = {}
    description_notes: dict[str, str] = {}
    if format_review_path.exists():
        reviewed_formats = json.loads(format_review_path.read_text(encoding="utf-8"))
        if (
            reviewed_formats.get("schema_version") != 1
            or reviewed_formats.get("source_sha256")
            != {source.relative_path: _sha256_file(source.path) for source in sources}
            or not isinstance(reviewed_formats.get("formats"), dict)
            or any(value not in {"table", "diagram"} for value in reviewed_formats["formats"].values())
        ):
            raise ValueError("Figure format review has an invalid schema or refers to different source PDFs.")
        format_review = reviewed_formats["formats"]
        caption_corrections = reviewed_formats.get("caption_corrections", {})
        description_notes = reviewed_formats.get("description_notes", {})
        if not isinstance(description_notes, dict) or any(
            not isinstance(note, str) or not note.strip() for note in description_notes.values()
        ):
            raise ValueError("Figure description notes must be nonempty text bound to the reviewed figure IDs.")
    all_candidates: list[dict[str, str]] = []
    findings: list[dict[str, object]] = []
    for source in sources:
        source_candidates, source_findings = extract_source_figures(source, format_review)
        for candidate in source_candidates:
            if candidate["figure_id"] in caption_corrections:
                candidate["review_caption"] = caption_corrections[candidate["figure_id"]]
        _render_figure_images(
            source, source_candidates, output_dir,
            database=_figure_retrieval_database(repo_root, pilot_workbook),
        )
        all_candidates.extend(source_candidates)
        findings.extend(source_findings)

    _apply_description_proposals(sources, all_candidates, output_dir / "figure_description_proposals.json")
    _propose_review_mappings(repo_root, pilot_workbook, all_candidates)
    for candidate in all_candidates:
        candidate["description_rationale"] = _description_rationale(
            candidate, description_notes.get(candidate["figure_id"], ""),
        )
    findings.extend(_interpretation_findings(all_candidates))
    for candidate in all_candidates:
        if candidate["figure_scope_node"] == "" or candidate["requirement_scope_node"] == "":
            findings.append(_finding(
                "unresolved_hierarchical_mapping", candidate,
                "No architecture node was inferred; select an existing node and record rationale.",
                ["active Approved Block Choices catalogue"],
            ))
    by_id = {}
    for candidate in all_candidates:
        by_id.setdefault(candidate["candidate_id"], candidate)
    all_candidates = sorted(
        by_id.values(),
        key=lambda row: (row["source_file"].casefold(), int(row["page"]), row["candidate_id"]),
    )
    issues_path = output_dir / "contradictions_ambiguities.json"
    old_issues = _exclude_table_history(
        output_dir, _read_review_rows(pilot_workbook), _read_existing_issues(issues_path),
        format_review,
    )
    before_digest, after_digest = _write_review_sheet(pilot_workbook, all_candidates, format_review)
    review_findings = _review_errors(pilot_workbook)
    findings.extend(review_findings)
    findings.extend(_cross_reference_findings(repo_root, all_candidates))
    findings.append(_cross_source_not_checked_finding(sources, all_candidates))

    issues = _merge_issue_history(old_issues, findings)
    source_hashes = {source.relative_path: _sha256_file(source.path) for source in sources}
    coverage = {
        "source_count": len(sources),
        "sources": [asdict(source) | {"path": source.relative_path} for source in sources],
        "source_sha256": source_hashes,
        "figure_count": len({row["figure_id"] for row in all_candidates}),
        "candidate_count": len(all_candidates),
        "contextual_description_count": sum(
            "descriptive_synthesis" in json.loads(row["evidence_text"])
            for row in all_candidates if row["content_class"] == "Description"
        ),
        "ocr_status": _ocr_status()[0],
        "review_decision_vocabulary": sorted(ALLOWED_REVIEW_DECISIONS),
        "existing_review_sheets_unchanged": before_digest == after_digest,
        "pending_candidates_block_generation": False,
        "tables_in_graphical_analysis": False if format_review else "NOT_CHECKED",
        "format_review_method": (
            "Recorded local visual review of caption titles and actual image format/content; not translation or mapping approval."
            if format_review else "Caption triage only; actual content format NOT_CHECKED."
        ),
        "format_reviewed_regions": len(format_review),
    }
    _write_candidates_csv(output_dir / "figure_candidates.csv", all_candidates)
    (output_dir / "evidence_inventory.json").write_text(
        json.dumps({
            "schema_version": 1,
            "sources": coverage["sources"],
            "source_sha256": source_hashes,
            "figures": [
                {
                    "candidate_id": row["candidate_id"], "figure_id": row["figure_id"],
                    "source_file": row["source_file"], "source_sha256": row["source_sha256"],
                    "source_revision_id": row["source_revision_id"], "page": row["page"],
                    "figure_label": row["figure_label"], "figure_type": row["figure_type"],
                    "region_bbox_pdf_points": row["region_bbox_pdf_points"],
                    "interpretation_coverage": row["interpretation_coverage"],
                    "unresolved_portions": row["unresolved_portions"],
                    "review_caption": row["review_caption"],
                    "analyzed_image": row["analyzed_image"],
                    "source_section": row["source_section"],
                    "source_context": row["source_context"],
                    "description_rationale": row["description_rationale"],
                    "descriptive_interpretation": json.loads(row["evidence_text"]).get(
                        "descriptive_synthesis", {},
                    ).get("interpretation", {}),
                }
                for row in all_candidates if row["content_class"] == "Description"
            ],
        }, indent=2, ensure_ascii=True, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    _write_issue_reports(output_dir, issues, coverage)
    diff = {
        "active_workbook": workbook_source.relative_to(repo_root).as_posix(),
        "active_workbook_sha256": source_sha,
        "pilot_workbook": pilot_workbook.relative_to(repo_root).as_posix(),
        "existing_review_sheet_values_sha256_before": before_digest,
        "existing_review_sheet_values_sha256_after": after_digest,
        "existing_review_sheets_unchanged": before_digest == after_digest,
        "added_sheet": FIGURE_SHEET,
        "candidate_rows": len(all_candidates),
        "official_workbook_modified": False,
    }
    (output_dir / "workbook_diff.json").write_text(
        json.dumps(diff, indent=2, ensure_ascii=True, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    manifest = {
        "schema_version": 1,
        "created_at": prior_manifest.get("created_at", _now()) if manifest_path.exists() else _now(),
        "updated_at": _now(),
        "status": "pilot_review_required",
        "active_workbook_sha256_at_start": source_sha,
        "pilot_workbook": pilot_workbook.name,
        "source_sha256": source_hashes,
        "source_count": len(sources),
        "figure_count": coverage["figure_count"],
        "candidate_count": len(all_candidates),
        "contextual_description_count": coverage["contextual_description_count"],
        "official_workbook_modified": False,
        "canonical_database_modified": False,
        "frozen_artifacts_modified": False,
        "official_outputs_modified": False,
        "reviewed_edits_completed": False,
        "approved_merge_completed": False,
        "freeze_revalidation_completed": False,
        "downstream_coherence_status": "BLOCKED_33_FINDINGS_UNCHANGED",
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=True, sort_keys=True) + "\n", encoding="utf-8")
    reuse = prepare_descriptive_reuse(repo_root, pilot_workbook)
    return {
        "output_dir": str(output_dir), **coverage, "issue_count": len(issues),
        "descriptive_reuse_candidates": len(reuse["governed_source_context"]["records"]),
        "eligible_descriptive_reuse": len(reuse["eligible_record_ids"]),
    }


def approved_merge_candidates(
    workbook_path: Path,
    repo_root: Path | None = None,
) -> list[dict[str, str]]:
    review_rows = _read_review_rows(workbook_path)
    review_errors = _review_errors(workbook_path)
    blocked_ids = {
        str(issue["affected_records"][0])
        for issue in review_errors
        if issue.get("affected_records")
    }
    active_rows = [row for row in review_rows if row["record_state"] == "active"]
    if repo_root is not None:
        for issue in _cross_reference_findings(repo_root.resolve(), active_rows):
            if issue["issue_type"] in {"exact_canonical_duplicate", "duplicate_graphical_candidates"}:
                blocked_ids.update(
                    str(candidate_id)
                    for candidate_id in issue.get("affected_records", [])
                    if str(candidate_id).startswith("FIGCAND-")
                )
    result = []
    for row in review_rows:
        if row["record_state"] != "active":
            continue
        if row["content_class"] != "Requirement":
            continue
        if row["translation_review_decision"].casefold() not in {"approved", "reassigned"}:
            continue
        if row["mapping_review_decision"].casefold() not in {"approved", "reassigned"}:
            continue
        if row["translation_approval_fingerprint"] != _translation_binding(row):
            continue
        if row["mapping_approval_fingerprint"] != _mapping_binding(row):
            continue
        if row["proposal_kind"] not in {"new_requirement", "proposed_revision"}:
            continue
        if not row["candidate_statement"].strip() or not row["approved_classification"].strip():
            continue
        if row["proposal_kind"] == "proposed_revision" and not row["matched_canonical_id"].strip():
            continue
        if row["candidate_id"] in blocked_ids:
            continue
        result.append(row)
    return result


def prepare_descriptive_reuse(repo_root: Path, workbook_path: Path) -> dict[str, object]:
    from approved_snapshot_resolver import validate_governed_source_context
    from descriptive_review_proposals import requested_destination_rows
    from governed_descriptive_scope import serialize_descriptive_destinations
    from retrieval.source_evidence import verify_cached_figure

    profile = json.loads((repo_root / "config" / "stage2_mirco_arc_profile.json").read_text(encoding="utf-8"))
    workbook = load_workbook(workbook_path, read_only=True, data_only=False)
    try:
        catalogue = _review_catalogue(workbook)
    finally:
        workbook.close()
    errors = _review_errors(workbook_path)
    blocked = {identity for issue in errors for identity in issue["affected_records"]}
    records, destinations, issues = [], [], list(errors)
    original_records = profile.get("governed_source_context", {}).get("records", [])
    for row in _read_review_rows(workbook_path):
        if row["record_state"] != "active" or row["proposal_kind"] != "additional_evidence":
            continue
        if row["content_class"] != "Description":
            issues.append({"candidate_id": row["candidate_id"], "message": "additional_evidence reuse requires Description content."})
            continue
        if not re.fullmatch(r"FIGCAND-[0-9a-f]{24}", row["candidate_id"]):
            raise ValueError("Invalid generated figure identity in descriptive reuse.")
        source = repo_root / row["source_file"]
        if _sha256_bytes(row["evidence_text"].encode("utf-8")) != row["evidence_sha256"]:
            raise ValueError("Figure descriptive reuse evidence hash is inconsistent.")
        extract = workbook_path.parent / "descriptive_evidence" / (row["candidate_id"] + ".json")
        extract.parent.mkdir(exist_ok=True)
        extract.write_text(row["evidence_text"] + "\n", encoding="utf-8")
        text = str(json.loads(row["evidence_text"])["caption"])
        node = row["requirement_scope_node"]
        classification = row["approved_classification"]
        documents = row.get("reuse_documents", "")
        role = row.get("reuse_role") or "context"
        section = row["source_section"].splitlines()[0] if row["source_section"] else row["review_caption"]
        number, _, title = section.partition(" ")
        record = {
            "record_id": "figure-context-" + row["candidate_id"],
            "statement": text, "content_sha256": _sha256_bytes(text.encode("utf-8")),
            "source_file": str(source.resolve()), "source_spec_id": row["source_spec_id"],
            "source_revision_id": row["source_revision_id"],
            "source_spans_json": _json([{
                "text_file": str(extract.resolve()), "page": int(row["page"]), "line": 1,
                "artifact_sha256": _sha256_file(extract),
            }]),
            "section": section, "section_context_json": _json([[number, title or section]]),
            "evidence_kind": "descriptive", "admission_state": "candidate",
            "review_decision": "pending", "evidence_scope": "shared", "approved_uses_json": "[]",
            "mapped_block": node if node not in LEVEL_CHOICES else "",
            "domain": classification.casefold(), "review_rationale": row["mapping_rationale"],
            "figure_candidate_id": row["candidate_id"], "figure_id": row["figure_id"],
            "publication_policy": FIGURE_PUBLICATION_POLICY,
            "source_pdf_sha256": row["source_sha256"], "figure_evidence_sha256": row["evidence_sha256"],
            "translation_approval_fingerprint": row["translation_approval_fingerprint"],
            "mapping_approval_fingerprint": row["mapping_approval_fingerprint"],
        }
        image = reviewed_image_path(workbook_path, row)
        image_verified = True
        try:
            verify_cached_figure(
                _figure_retrieval_database(repo_root, workbook_path), row["source_file"],
                row["source_sha256"], int(row["page"]), json.loads(row["region_bbox_pdf_points"]), image,
                regions=_review_image_regions(row),
            )
        except ValueError as exc:
            image_verified = False
            issues.append({
                "candidate_id": row["candidate_id"],
                "message": "Image verification remains NOT_CHECKED: " + str(exc),
            })
        record["figure_image"] = {
            "path": str(image), "sha256": _sha256_file(image), "caption": text,
            "source_file": row["source_file"], "source_page": int(row["page"]),
            "source_pdf_sha256": row["source_sha256"], "kind": "original_pdf_region_render",
            "verification_status": "MATCHED_CACHED_PAGE_PIXELS" if image_verified else "NOT_CHECKED",
            "source_region": json.loads(row["region_bbox_pdf_points"]),
            "image_regions": _review_image_regions(row),
        }
        synthesis = json.loads(row["evidence_text"]).get("descriptive_synthesis", {})
        if FIGURE_PUBLICATION_POLICY != "image_only" and image_verified and synthesis.get("method") == FIGURE_DESCRIPTION_RULE:
            from PIL import Image

            binding = synthesis["figure_binding"]
            panel_path = workbook_path.parent / "figure_panels" / (
                row["figure_id"] + "-" + binding["panel_sha256"][:16] + ".png"
            )
            panel_path.parent.mkdir(exist_ok=True)
            with Image.open(image) as rendered:
                region = binding["panel_region"]
                panel = rendered.crop((
                    int(region[0] * rendered.width), int(region[1] * rendered.height),
                    int(region[2] * rendered.width), int(region[3] * rendered.height),
                )).convert("RGB")
                if _sha256_bytes(panel.tobytes()) != binding["panel_sha256"]:
                    raise ValueError("Figure panel changed after interpretation: " + row["candidate_id"])
                panel.save(panel_path)
            record["figure_image"].update(
                path=str(panel_path), sha256=_sha256_file(panel_path), kind="verified_original_figure_panel",
                original_image_path=str(image), original_image_sha256=_sha256_file(image),
                figure_binding=binding, interpretation_rule=FIGURE_DESCRIPTION_RULE,
            )
            record["figure_scope_path"] = row["figure_scope_path"]
            record["requirement_scope_path"] = row["requirement_scope_path"]
        selected = []
        if documents and node and text and classification:
            request = {
                "document": documents, "block": node if "IPOS" in documents.upper() else "",
                "domain": classification.casefold(), "role": role, "excerpt": text,
                "start": "0", "end": str(len(text)), "rationale": row["mapping_rationale"],
            }
            try:
                selected = requested_destination_rows(
                    request, record, [*original_records, record], profile, catalogue,
                )
            except ValueError as exc:
                issues.append({"candidate_id": row["candidate_id"], "message": str(exc)})
        else:
            issues.append({"candidate_id": row["candidate_id"], "message": "Reuse remains pending: select a scope, source domain and reuse documents."})
        approved = (
            row["candidate_id"] not in blocked
            and image_verified
            and row["mapping_review_decision"] in {"approved", "reassigned"}
            and row["mapping_approval_fingerprint"] == _mapping_binding(row)
            and bool(selected) and all(destination["support_status"] == "ready" for destination in selected)
        )
        if approved:
            approved_destinations = [dict(destination, review_decision="approved") for destination in selected]
            record.update(serialize_descriptive_destinations(record, "shared", approved_destinations))
            record["review_decision"] = "approved"
            support_ids = {
                identity for destination in selected
                for identity in destination["supporting_record_ids"].split(";") if identity
            }
            context = {"version": 1, "records": [
                *[original for original in original_records if original["record_id"] in support_ids], record,
            ]}
            findings = validate_governed_source_context(
                dict(profile, governed_source_context=context),
            )
            if findings:
                issues.extend({"candidate_id": row["candidate_id"], "message": finding} for finding in findings)
                record.update(review_decision="pending", approved_uses_json="[]")
            else:
                selected = approved_destinations
        for destination in selected:
            if destination["support_status"] != "ready":
                issues.append({"candidate_id": row["candidate_id"], "message": destination["support_status"]})
        records.append(record)
        destinations.extend(selected)
    result = {
        "schema_version": 1, "authority": "isolated descriptive reuse pool; no snapshot or generation authority",
        "governed_source_context": {"version": 1, "records": records},
        "destination_proposals": destinations,
        "eligible_record_ids": [record["record_id"] for record in records if record["review_decision"] == "approved"],
        "issues": issues,
    }
    (workbook_path.parent / "graphical_descriptive_reuse.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=True, sort_keys=True) + "\n", encoding="utf-8",
    )
    return result


def _rag_text_spans(page_texts: list[str], offsets: list[int], start: int, end: int) -> list[dict]:
    return [
        {"page": index + 1, "start": max(0, start - offset),
         "end": min(len(page_texts[index]), end - offset),
         "at_page_end": end - offset >= len(page_texts[index]),
         "text": page_texts[index][max(0, start - offset):min(len(page_texts[index]), end - offset)]}
        for index, offset in enumerate(offsets)
        if offset < end and offset + len(page_texts[index]) > start
    ]


def _indexed_scope_reference(
    row: dict[str, str],
    page_texts: list[str],
    mappings: dict[str, list[dict[str, str]]],
) -> dict[str, object]:
    offsets = []
    length = 0
    for text in page_texts:
        offsets.append(length)
        length += len(text) + 3
    text = "\n\f\n".join(page_texts)
    page_number = int(row["page"])
    if not 1 <= page_number <= len(page_texts):
        raise ValueError("Figure reference has an invalid source page: " + row["candidate_id"])
    evidence = json.loads(row["evidence_text"])
    caption = str(evidence.get("caption") or "")
    caption_label, separator, title = caption.partition(":")
    if not separator:
        raise ValueError("Figure evidence lacks its source caption: " + row["candidate_id"])
    pattern = (
        r"\s+".join(re.escape(word) for word in caption_label.split())
        + r"\s*[:.-]?\s*"
        + r"\s+".join(re.escape(word) for word in title.split())
    )
    positions = list(re.finditer(pattern, page_texts[page_number - 1]))
    base = {
        "candidate_id": row["candidate_id"], "figure_id": row["figure_id"],
        "source_file": row["source_file"], "source_sha256": row["source_sha256"],
        "source_revision_id": row["source_revision_id"], "page": page_number, "caption": caption,
        "authority": "deterministic source-location references only; no scope assignment or approval",
    }
    located = len(positions) == 1
    start = offsets[page_number - 1] + (positions[0].start() if located else 0)
    end = offsets[page_number - 1] + (positions[0].end() if located else len(page_texts[page_number - 1]))
    headings = []
    current_top = 0
    for match in re.finditer(
        r"(?m)^[ \t]*(?P<number>\d+(?:\.\d+)+|\d+\.)\.?[ \t]+(?P<title>[A-Za-z][^\n\f]*)$", text,
    ):
        number, heading = match["number"].rstrip("."), match["title"].strip()
        if re.search(r"\.{2,}|\s\d+\s*$", heading):
            continue
        top = int(number.split(".", 1)[0])
        if "." not in number and top < current_top:
            continue
        current_top = top
        headings.append((match.start(), match.end(), number, heading))
    stack = []
    for heading in headings:
        if heading[0] > start:
            break
        while stack and not heading[2].startswith(stack[-1][2] + "."):
            stack.pop()
        stack.append(heading)
    known_number = re.match(r"^(\d+(?:\.\d+)*)\.?\s+", row["source_section"])
    confirmed = [
        heading for heading in headings
        if known_number and heading[2] == known_number[1] and heading in stack
    ]
    functional = [
        heading for heading in stack
        if not re.search(r"\b(?:requirements?|description|parameters?|ports?|i/o\s+list)\b", heading[3], re.I)
    ]
    section = confirmed[-1] if confirmed else (functional[-1] if functional else (stack[-1] if stack else None))
    section_start = section[0] if section else offsets[page_number - 1]
    section_end = next(
        (heading[0] for heading in headings
         if section and heading[0] > section[0]
         and not heading[2].startswith(section[2] + ".")),
        len(text) if section else offsets[page_number - 1] + len(page_texts[page_number - 1]),
    )
    headers = list(re.finditer(
        r"(?im)^[ \t]*\[\s*(?P<id>[A-Z][A-Z0-9_\s-]*?)\s*\]\s*"
        r"(?P<kind>Requirement|Description|Definition|Assumption|Comment)\b[ \t]*:?", text,
    ))
    records = []
    for index, header in enumerate(headers):
        limit = headers[index + 1].start() if index + 1 < len(headers) else len(text)
        terminator = re.search(r"\[\s*END\s*\]", text[header.end():limit], re.I)
        last = header.end() + terminator.end() if terminator else limit
        records.append({
            "id": re.sub(r"\s+", "", header["id"]), "kind": header["kind"],
            "start": header.start(), "end": last, "bounded": terminator is not None,
            "body_start": header.end(),
            "body_end": header.end() + terminator.start() if terminator else limit,
            "first_page": bisect_right(offsets, header.start()),
            "last_page": bisect_right(offsets, max(header.start(), last - 1)),
        })
    containing = [
        record for record in records
        if located and record["bounded"] and record["start"] <= start and record["end"] >= end
    ]
    section_records = [record for record in records if section_start <= record["start"] < section_end]
    preceding = [record for record in section_records if record["end"] <= start][-2:]
    following = [record for record in section_records if record["start"] >= end][:2]
    selected_records = containing or [*preceding, *following]
    reference_ids = list(dict.fromkeys(record["id"] for record in section_records))
    target_support: dict[str, set[str]] = defaultdict(set)
    target_provenance: dict[str, set[str]] = defaultdict(set)
    for identity in ([record["id"] for record in containing] if containing else reference_ids):
        for mapping in mappings.get(identity, []):
            node = mapping.get("approved_block") or ""
            if node:
                target_support[node].add(identity)
                target_provenance[node].add(mapping.get("mapping_id") or "reviewed workbook requirement " + identity)
    authored_targets = sorted({
        target.strip()
        for record in (containing or section_records)
        for target in re.findall(r"\[\s*TO\s*:\s*([^\]]+)\]", text[record["start"]:record["end"]], re.I)
    })
    before = text[max(section_start, start - 1000):start].strip()
    after = text[end:min(section_end, end + 1000)].strip()
    section_label = f"{section[2]}. {section[3]}" if section else "NOT_CHECKED: no numbered parent heading found"
    lines = [
        f"Source: {row['source_file']}, PDF page {page_number}; {caption}.",
        "Source section reference: " + section_label,
        "Indexed heading chain: " + (" > ".join(f"{h[2]} {h[3]}" for h in stack) or "not found"),
    ]
    if not located:
        lines.append("The caption text is merged/ambiguous in the index. The following references are page/section context only; exact caption-to-paragraph correspondence remains NOT_CHECKED.")
    for label, selected in (("Containing authored record", containing), ("Nearest preceding authored record", preceding), ("Nearest following authored record", following)):
        if selected:
            lines.append(label + ": " + "; ".join(
                f"{record['id']} ({record['kind']}, PDF pages {record['first_page']}-{record['last_page']})"
                for record in selected
            ))
    if not containing:
        lines.append("No complete tagged record encloses the caption; nearby IDs are context references, not authored IDs for the figure.")
    if target_support:
        lines.append("Existing mapped targets associated with " + (
            "the containing record (reference candidates only):" if containing else "this section's records (reference candidates only):"
        ))
        for node, ids in sorted(target_support.items()):
            ordered = sorted(ids)
            lines.append(f"- {node}: " + ", ".join(ordered[:8])
                         + (f" (+{len(ordered) - 8} more IDs in report)" if len(ordered) > 8 else ""))
    else:
        lines.append("No matching approved catalogue mapping was found for these source records.")
    if authored_targets:
        lines.append("Authored [TO] targets, retained without alias conversion: " + ", ".join(authored_targets))
    if before:
        lines.append("RAG source excerpt before the caption (bounded window):\n" + before)
    if after:
        lines.append("RAG source excerpt after the caption (bounded window):\n" + after)
    lines.append("These references do not establish hierarchy, behavioral ownership or complete image interpretation; scope remains for user review.")
    paragraph = stack[-1] if stack else None
    paragraph_start = paragraph[1] if paragraph else offsets[page_number - 1]
    paragraph_end = next(
        (heading[0] for heading in headings if paragraph and heading[0] > paragraph[0]
         and not heading[2].startswith(paragraph[2] + ".")),
        len(text) if paragraph else offsets[page_number - 1] + len(page_texts[page_number - 1]),
    )
    description_records = []
    context_records = list(containing)
    for record in [
        record for record in records
        if record["bounded"] and paragraph_start <= record["start"] < paragraph_end
        and record["end"] <= paragraph_end
    ]:
        if record not in context_records:
            context_records.append(record)
    for record in context_records:
        body = text[record["body_start"]:record["body_end"]]
        captions = re.findall(r"(?im)^[ \t]*((?:Figure|Fig\.?)\s+\d+[A-Za-z]?)\s*[:.-]", body)
        if any(_normalize(label) != _normalize(caption_label) for label in captions):
            continue
        description_records.append({
            "record_id": record["id"], "kind": record["kind"],
            "association": "enclosing_record" if record in containing else "paragraph_context",
            "spans": _rag_text_spans(page_texts, offsets, record["body_start"], record["body_end"]),
        })
    prefix_end = min(
        [start, *[record["start"] for record in records if paragraph_start <= record["start"] < start]],
    )
    for fragment in re.finditer(r"\S[^\f]*?(?=\n[ \t]*\n|\f|\Z)", text[paragraph_start:prefix_end]):
        first, last = paragraph_start + fragment.start(), paragraph_start + fragment.end()
        description_records.append({
            "record_id": f"context:p{bisect_right(offsets, first)}:{first - offsets[bisect_right(offsets, first) - 1]}",
            "kind": "Description", "association": "paragraph_context",
            "spans": _rag_text_spans(page_texts, offsets, first, last),
        })
    return {
        **base, "status": "source_reference_found" if located else "partial_source_reference", "section": section_label,
        "heading_chain": [{"number": h[2], "title": h[3], "page": bisect_right(offsets, h[0])} for h in stack],
        "caption_span": {
            "page": page_number, "start": positions[0].start(), "end": positions[0].end(), "text": positions[0][0],
        } if located else None,
        "section_span": {"first_page": bisect_right(offsets, section_start), "last_page": bisect_right(offsets, max(section_start, section_end - 1))},
        "section_source_spans": [
            {"page": index + 1, "start": max(0, section_start - offset),
             "end": min(len(page_texts[index]), section_end - offset)}
            for index, offset in enumerate(offsets)
            if offset < section_end and offset + len(page_texts[index]) > section_start
        ],
        "section_context_text": text[section_start:section_end],
        "containing_records": containing, "nearby_records": selected_records, "section_record_ids": reference_ids,
        "mapped_target_references": [{
            "node": node, "supporting_source_ids": sorted(ids),
            "mapping_provenance": sorted(target_provenance[node]),
        } for node, ids in sorted(target_support.items())],
        "authored_targets": authored_targets, "before_excerpt": before, "after_excerpt": after,
        "description_section": f"{paragraph[2]}. {paragraph[3]}" if paragraph else section_label,
        "description_records": description_records,
        "reference_text": "\n\n".join(lines).replace("\f", "\n[PDF page boundary]\n"),
    }


def _figure_retrieval_database(repo_root: Path, workbook_path: Path) -> Path:
    from retrieval.index_store import rag_database_path

    return rag_database_path(repo_root)


def collect_figure_mapping_references(
    repo_root: Path, workbook_path: Path, rows: list[dict[str, str]], *,
    include_reviewed: bool = False,
) -> list[dict[str, object]]:
    from retrieval.source_context import retrieve_source_context

    pending = [
        row for row in rows if row["record_state"] == "active"
        and (include_reviewed or (
            row["translation_review_decision"] in {"pending_review", "approved", "reassigned"}
            and row["mapping_review_decision"] == "pending_review"
        ))
    ]
    if not pending:
        return []
    workbook = load_workbook(workbook_path, read_only=True, data_only=False)
    node_domains: dict[str, set[str]] = defaultdict(set)
    reviewed_source_domains: dict[tuple[str, str, str], set[str]] = defaultdict(set)
    reviewed_descriptions = []
    try:
        catalogue = set(_review_catalogue(workbook))
        reviewed_mappings = defaultdict(list)
        if "Architecture Mapping Review" in workbook.sheetnames:
            values = workbook["Architecture Mapping Review"].iter_rows(values_only=True)
            headers = next(values)
            for record in values:
                record = dict(zip(headers, record))
                if record.get("review_decision") in {"approved", "reassigned"} and record.get("approved_block") in catalogue:
                    reviewed_mappings[str(record["requirement_id"])].append({
                        "approved_block": str(record["approved_block"]),
                        "approved_classification": str(record.get("approved_classification") or ""),
                    })
                    if record.get("approved_classification") in {"System", "Digital", "Analog"}:
                        node_domains[str(record["approved_block"])].add(str(record["approved_classification"]))
        if "Descriptive Content Review" in workbook.sheetnames:
            values = workbook["Descriptive Content Review"].iter_rows(values_only=True)
            headers = next(values)
            for record in values:
                record = dict(zip(headers, record))
                domain = str(record.get("domain") or "").capitalize()
                if record.get("review_decision") == "approved" and domain in {"System", "Digital", "Analog"}:
                    reviewed_descriptions.append(record)
                    reviewed_source_domains[(
                        str(record.get("source_revision_id") or ""),
                        Path(str(record.get("source_file") or "")).name,
                        str(record.get("mapped_block") or ""),
                    )].add(domain)
    finally:
        workbook.close()
    database_mappings = _approved_database_mapping_proposals(repo_root)
    for options in database_mappings.values():
        for option in options:
            if option["approved_classification"] in {"System", "Digital", "Analog"}:
                node_domains[option["approved_block"]].add(option["approved_classification"])
    profile_path = repo_root / "config" / "stage2_mirco_arc_profile.json"
    profile = json.loads(profile_path.read_text(encoding="utf-8")) if profile_path.exists() else {}
    source_aliases = profile.get("source_section_aliases", {})
    source_contexts = {}
    database_path = _figure_retrieval_database(repo_root, workbook_path)
    results = []
    for row in pending:
        source = row["source_file"]
        source_key = (source, row["source_sha256"])
        if source_key not in source_contexts:
            source_contexts[source_key] = retrieve_source_context(
                repo_root, source, database_path=database_path, source_sha256=row["source_sha256"],
            )
        context = source_contexts[source_key]
        related_ids = [identity for identity in row["related_req_ids"].split(";") if identity]
        exact_authority = []
        for identity in related_ids:
            options = [
                dict(option, source_req_id=identity) for option in database_mappings.get((
                    row["source_spec_id"], row["source_revision_id"], identity,
                ), []) if option["approved_block"] in catalogue
            ]
            if not options:
                exact_authority = []
                break
            exact_authority.extend(options)
        if context["status"] != "INDEXED":
            reference = {
                "candidate_id": row["candidate_id"], "figure_id": row["figure_id"],
                "source_file": source, "page": int(row["page"]), "status": context["status"],
                "source_sha256": row["source_sha256"], "source_revision_check": context["source_revision_check"],
                "exact_source_authority": exact_authority,
                "retrieval_database": context["database"], "issues": context["issues"],
                "pdf_files_read": False, "reference_text":
                    f"RAG reference: {source}, PDF page {row['page']}.\n"
                    + "\n".join(context["issues"])
                    + "\nParagraph correspondence is NOT_CHECKED; only existing exact revision-bound authority can propose scope.",
            }
            reference["scope_proposal"] = _scope_from_rag_reference(reference, catalogue, node_domains, source_aliases)
            reference["reference_text"] += "\nMapping proposal: " + str(reference["scope_proposal"].get(
                "rationale", reference["scope_proposal"].get("reason", ""),
            ))
            results.append(reference)
            continue
        mappings = {identity: list(options) for identity, options in reviewed_mappings.items()}
        for (spec_id, revision_id, identity), options in database_mappings.items():
            if spec_id == row["source_spec_id"] and revision_id == row["source_revision_id"]:
                mappings.setdefault(identity, []).extend(
                    option for option in options if option["approved_block"] in catalogue
                )
        reference = _indexed_scope_reference(row, context["page_texts"], mappings)
        reference["exact_source_authority"] = exact_authority
        reference["paragraph_context_nodes"] = sorted(_catalogue_nodes_in_source_text(
            reference.pop("section_context_text"), catalogue, source_aliases,
        ))
        description_references = []
        for record in reviewed_descriptions:
            if (
                record.get("source_revision_id") != row["source_revision_id"]
                or Path(str(record.get("source_file") or "")).name != Path(source).name
                or (record.get("source_sha256") and record["source_sha256"] != row["source_sha256"])
            ):
                continue
            spans = json.loads(str(record.get("source_spans_json") or "[]"))
            overlap = [
                span for span in spans
                if isinstance(span.get("start"), int) and isinstance(span.get("end"), int)
                and any(
                    span.get("page") == section_span["page"]
                    and span["start"] < section_span["end"] and span["end"] > section_span["start"]
                    for section_span in reference["section_source_spans"]
                )
            ]
            node = str(record.get("mapped_block") or record.get("domain") or "").capitalize()
            if record.get("mapped_block"):
                node = str(record["mapped_block"])
            if overlap and node in catalogue:
                description_references.append({
                    "record_id": str(record.get("record_id") or ""), "node": node,
                    "source_spans": overlap,
                })
        reference["reviewed_description_references"] = description_references
        reference.update(
            retrieval_database=context["database"], pdf_files_read=False,
            source_revision_check=context["source_revision_check"],
            retrieved_chunk_ids=[chunk["chunk_id"] for chunk in context["chunks"] if (
                reference.get("section_span", {}).get("first_page", int(row["page"]))
                <= chunk["page"]
                <= reference.get("section_span", {}).get("last_page", int(row["page"]))
            )],
        )
        reference["reference_text"] = str(reference["reference_text"]) + (
            f"\n\nRetrieval DB: {context['database']}\n{context['source_revision_check']}\nNo PDF files were opened."
        )
        source_domains = dict(node_domains)
        for (revision_id, source_name, node), domains in reviewed_source_domains.items():
            if revision_id == row["source_revision_id"] and source_name == Path(row["source_file"]).name:
                source_domains[node] = domains
        reference["reviewed_node_classifications"] = {
            node: next(iter(domains)) for node, domains in source_domains.items()
            if len(domains) == 1
        }
        reference["scope_proposal"] = _scope_from_rag_reference(
            reference, catalogue, source_domains, source_aliases,
        )
        reference["reference_text"] += (
            "\n\nParagraph-context catalogue references (not inferred ownership): "
            + (", ".join(reference["paragraph_context_nodes"]) or "none")
            + "\nReviewed descriptions overlapping this exact RAG section: "
            + ("; ".join(f"{r['record_id']} -> {r['node']}" for r in description_references) or "none")
            + "\nMapping proposal: " + str(reference["scope_proposal"].get(
                "rationale", reference["scope_proposal"].get("reason", ""),
            ))
        )
        results.append(reference)
    return results


def _catalogue_nodes_in_source_text(value: str, catalogue: set[str], aliases: dict) -> set[str]:
    from validate_downstream_coherence import human_label_key, normalize_human_label

    keys = {" " + human_label_key(value) + " ", " " + normalize_human_label(value) + " "}
    return {
        node for node in catalogue
        if any(
            " " + form + " " in key
            for label in (node, *aliases.get(node, []))
            for form in {human_label_key(label), normalize_human_label(label)} if form
            for key in keys
        )
    }


def _scope_from_rag_reference(reference: dict, catalogue: set[str], node_domains: dict[str, set[str]], aliases: dict) -> dict:
    exact_authority = reference.get("exact_source_authority", [])
    if not reference.get("source_revision_check", "").startswith("SHA-256 matches") and not exact_authority:
        return {
            "status": "unresolved", "candidate_nodes": [],
            "reason": "The RAG source revision is not verified; references alone cannot assign a scope.",
        }
    containing_ids = {record["id"] for record in reference.get("containing_records", [])}
    containing_nodes = {
        target["node"] for target in reference.get("mapped_target_references", [])
        if containing_ids.intersection(target.get("supporting_source_ids", []))
    } & catalogue
    heading_nodes = set()
    basis = ""
    for heading in reference.get("heading_chain", []):
        matches = _catalogue_nodes_in_source_text(heading["title"], catalogue, aliases)
        if matches:
            heading_nodes = matches
            basis = f"RAG heading {heading['number']}: {heading['title']} (page {heading['page']})"
    descriptions = reference.get("reviewed_description_references", [])
    description_nodes = {record["node"] for record in descriptions} & catalogue
    context_nodes = set(reference.get("paragraph_context_nodes", [])) & catalogue
    named = heading_nodes
    if containing_nodes:
        named = containing_nodes
        basis = "Reviewed mappings of the authored record enclosing this image: " + ", ".join(sorted(containing_ids))
    elif len(heading_nodes) > 1:
        return {
            "status": "unresolved", "candidate_nodes": sorted(heading_nodes),
            "reason": "The paragraph heading matches conflicting catalogue identities; no owner was selected.",
        }
    elif not heading_nodes or heading_nodes <= set(LEVEL_CHOICES):
        if len(description_nodes) == 1:
            named = description_nodes
            basis = "Reviewed description context overlapping the image's RAG paragraph: " + ", ".join(
                record["record_id"] for record in descriptions
            )
        elif len(context_nodes) == 1 and not heading_nodes:
            named = context_nodes
            basis = "The exact RAG paragraph context uniquely references this catalogue node"
    if not named and exact_authority:
        named = {record["approved_block"] for record in exact_authority}
        basis = "Existing revision-bound source references: " + "; ".join(
            f"{record['source_req_id']} / DB mapping {record['mapping_id']}" for record in exact_authority
        )
    if not named:
        named = {target["node"] for target in reference.get("mapped_target_references", [])}
        basis = "Existing reviewed requirement mappings associated with RAG section " + reference.get("section", "")
        if len(named) != 1 and reference.get("status") == "source_reference_found" and reference.get("caption_span"):
            actors = named | context_nodes | description_nodes
            domains = [
                {node} if node in LEVEL_CHOICES else node_domains.get(node, set()) for node in actors
            ]
            shared_domains = set.intersection(*domains) if domains and all(len(d) == 1 for d in domains) else set()
            level_nodes = shared_domains & set(LEVEL_CHOICES) & catalogue
            node = next(iter(level_nodes)) if len(level_nodes) == 1 else (
                "System" if actors and "System" in catalogue else ""
            )
            if node:
                return {
                    "status": "pending_user_review", "node": node, "scope_level": _scope_level(node),
                    "classification": node, "candidate_nodes": sorted(actors),
                    "proposal_precision": "hierarchy_only",
                    "rationale": (
                        f"PENDING proposal (broad RAG review context only): {node}. "
                        f"Source {reference.get('source_file', '')}, PDF page {reference.get('page', '')}; "
                        f"{reference.get('caption', '')}; section {reference.get('section', '')}. "
                        + (
                            "Paragraph/requirement-context targets share this reviewed source domain. "
                            if len(level_nodes) == 1 else
                            "The source context involves multiple catalogue targets; use their system review container. "
                        )
                        + "This is a coarse review hierarchy, not an inferred block owner, allocation or "
                        "implementation hierarchy. Exact placement and image interpretation require user review."
                    ),
                }
    if len(named) != 1:
        return {
            "status": "unresolved", "candidate_nodes": sorted(named),
            "reason": "The paragraph, reviewed descriptions and requirements do not establish a unique target. "
                      "Any existing broad review container is not a verified image owner.",
        }
    node = next(iter(named))
    domains = node_domains.get(node, set())
    domain = node if node in LEVEL_CHOICES else (next(iter(domains)) if len(domains) == 1 else "")
    return {
        "status": "pending_user_review", "node": node, "scope_level": _scope_level(node),
        "classification": domain, "source_file": reference["source_file"], "source_page": reference["page"],
        "source_sha256": reference.get("source_sha256", ""), "basis": basis,
        "rationale": "PENDING proposal from " + basis
                     + ". This identifies a source-context block, not approved ownership or implementation hierarchy. "
                     + ("The caption correspondence is partial; verify the image. " if reference["status"] != "source_reference_found" else "")
                     + "Reference source: " + reference["source_file"] + ", PDF page " + str(reference["page"]),
    }


def _figure_source_body(value: str) -> str:
    value = re.sub(r"\[\s*(?:TO|END|Vpriority|Covers)\s*:?[^\]]*\]", "", value, flags=re.I)
    value = re.sub(r"(?im)^[ \t]*(?:Figure|Table|Fig\.?)\s+\d+[A-Za-z]?\s*[:.-][^\n]*", "", value)
    return " ".join(value.split()).strip()


def _compose_figure_source_records(records: list[dict]) -> tuple[str, list[dict], list[dict]]:
    from workflow_routing import (
        DRS_DESCRIPTIVE_PROFILE, NormalizedSourceRecord, SemanticUnit,
        _project_explicit_descriptive_clause, _shared_descriptive_source_spans, compose_descriptive_paragraphs,
        project_normative_descriptive_clause, validate_descriptive_paragraphs,
    )

    paragraphs, units, omitted = [], [], []
    for item in records:
        body = _figure_source_body("\n".join(
            re.sub(r"\n[ \t]*\n[ \t]*\d+[ \t]*$", "", span["text"])
            if span.get("at_page_end") else span["text"]
            for span in item["spans"]
        ))
        record = NormalizedSourceRecord(
            item["record_id"], body, "source_reference", "architecture",
            (item["record_id"],), "pending_review", "Revision-bound RAG paragraph support, not figure ownership.",
        )
        facts = []
        for span in _shared_descriptive_source_spans(record.record_id, body):
            if re.search(r"\b(?:shall|must)\b", span.text, re.I):
                projected, reason = project_normative_descriptive_clause(record, span.text)
            else:
                projected, reason = _project_explicit_descriptive_clause(
                    record, span.text, owner="", domain="shared", require_actor=False,
                )
            facts.extend(projected)
            if not projected:
                omitted.append({"record_id": record.record_id, "reason": reason,
                                "start": span.start, "end": span.end})
        if not facts:
            continue
        facts = tuple(replace(
            fact, scope="architecture", domain="shared", layer="integration",
            section="operating_concept", evidence_kind="descriptive", owner="",
        ) for fact in facts)
        realized = compose_descriptive_paragraphs(facts, profile=DRS_DESCRIPTIVE_PROFILE)
        errors = validate_descriptive_paragraphs(realized, facts=facts, profile=DRS_DESCRIPTIVE_PROFILE)
        if errors:
            raise ValueError("RAG figure prose lost source meaning: " + record.record_id + ": " + "; ".join(errors))
        prose = " ".join(paragraph.text for paragraph in realized)
        unit = SemanticUnit(
            "figure-context-" + _fingerprint((record.record_id, prose))[:20],
            "operating_concept", prose, (record.record_id,), len(units),
        )
        units.append({
            "unit_id": unit.unit_id, "source_record_ids": list(unit.source_record_ids),
            "semantic_sha256": _fingerprint({
                "unit": asdict(unit), "record": asdict(record),
                "fact_ids": [fact.fact_id for fact in facts],
            }),
        })
        paragraphs.append(prose)
    return "\n\n".join(paragraphs), units, omitted


def _load_bound_figure_interpretations(workbook_path: Path) -> dict:
    path = workbook_path.with_name("figure_bound_interpretations.json")
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1 or payload.get("rule_id") != FIGURE_DESCRIPTION_RULE:
        raise ValueError("Figure-bound interpretations do not implement the current general policy.")
    if not isinstance(payload.get("figures"), dict):
        raise ValueError("Figure-bound interpretations must be keyed by figure identity.")
    figures = {}
    for figure_id, proposal in payload["figures"].items():
        proposal = dict(proposal)
        observations = []
        for observation in proposal.get("observations", []):
            references = observation.get("source_support_ids", [])
            support = list(observation.get("source_support", []))
            for identity in references:
                if identity not in payload.get("record_supports", {}):
                    raise ValueError("Figure observation references unknown contextual source support: " + identity)
                support.append(payload["record_supports"][identity])
            observations.append(dict(observation, source_support=support) if references else observation)
        proposal["observations"] = observations
        source = payload.get("sources", {}).get(proposal.get("source_key"))
        if source is None:
            figures[figure_id] = proposal
        else:
            figures[figure_id] = dict(proposal, identity={
                **source, "figure_id": figure_id, "page": proposal["page"],
            })
    return figures


def _resolve_math_io_bindings(database: Path, row: dict[str, str], algorithm: dict) -> dict:
    from retrieval.source_context import retrieve_page_evidence

    requests = algorithm.get("io_correspondence", [])
    if not requests:
        return algorithm
    pages = {}

    def page_text(page):
        if page not in pages:
            pages[page] = retrieve_page_evidence(
                database, row["source_file"], row["source_sha256"], page,
            )["text"]
        return pages[page]

    bindings = []
    for request in requests:
        text = page_text(request["page"])
        port = request["port"]
        matches = list(re.finditer(
            r"(?m)^[ \t]*" + re.escape(port) + r"[ \t]+(?P<direction>input|output)\b"
            r"[ \t]*(?P<type>\[[^\]\n]+\])?[^\n]*", text,
        ))
        if len(matches) != 1:
            raise ValueError("Formula correspondence needs one exact I/O-list signal: " + port)
        match = matches[0]
        declared_type = re.sub(r"\s+", "", match["type"] or "")
        if match["direction"] != request["direction"] or declared_type != request["declared_type"]:
            raise ValueError("Formula/I/O direction or type mismatch: " + port)
        width = 1
        parameter_evidence = None
        literal = re.fullmatch(r"\[(\d+):(\d+)\]", declared_type)
        if literal:
            width = abs(int(literal[1]) - int(literal[2])) + 1
        elif declared_type:
            parameter = request.get("width_parameter", {})
            if declared_type != "[" + parameter.get("name", "") + "-1:0]":
                raise ValueError("Formula/I/O width needs an explicit source parameter binding: " + port)
            parameter_text = page_text(parameter["page"])
            found = list(re.finditer(
                r"(?m)^[ \t]*" + re.escape(parameter["name"]) + r"[ \t]+int[ \t]+(?P<value>\d+)\b",
                parameter_text,
            ))
            if len(found) != 1:
                raise ValueError("Formula/I/O width parameter is missing or ambiguous: " + port)
            width = int(found[0]["value"])
            parameter_evidence = {
                "page": parameter["page"], "start": found[0].start(), "end": found[0].end(),
                "text_sha256": _sha256_bytes(found[0][0].encode("utf-8")),
            }
        if width != request["width"]:
            raise ValueError("Formula/I/O resolved width mismatch: " + port)
        for signal in request.get("formula_signals", []):
            bits = re.search(r"\[(\d+):(\d+)\]$", signal)
            if bits and max(int(bits[1]), int(bits[2])) >= width:
                raise ValueError("Formula bit slice is outside its I/O signal width: " + signal)
        bindings.append({
            **request, "verification": "MATCHED_EXACT_RAG_IO_ROW",
            "source_file": row["source_file"], "source_sha256": row["source_sha256"],
            "row_span": {"page": request["page"], "start": match.start(), "end": match.end(),
                         "text_sha256": _sha256_bytes(match[0].encode("utf-8"))},
            **({"parameter_evidence": parameter_evidence} if parameter_evidence else {}),
        })
    used = {
        signal for equation in algorithm["equations"]
        for value in (equation["lhs"], equation["rhs"], equation.get("source_expansion", ""))
        for signal in re.findall(r"\b[A-Za-z_]\w*\[\d+:\d+\]", value)
    }
    bound = {signal for item in bindings for signal in item.get("formula_signals", [])}
    if used - bound:
        raise ValueError("Formula signals lack exact I/O or source-intermediate correspondence: " + ", ".join(sorted(used - bound)))
    return {
        **algorithm, "io_correspondence": bindings,
        "io_correspondence_status": (
            "MATCHED_IO_WITH_EXPLICIT_INTERMEDIATE_CONTEXT"
            if any(item.get("binding_kind") == "source_intermediate" for item in bindings)
            else "MATCHED_SOURCE_IO"
        ),
    }


def _render_math_algorithm(algorithm: dict) -> tuple[str, dict]:
    equations = algorithm.get("equations", [])
    symbols = algorithm.get("symbols", [])
    if not equations or not symbols:
        raise ValueError("A mathematical figure requires transcribed equations and symbol definitions.")
    lines = ["Mathematical transcription (source indices/signs retained; angle-bracket bit slices normalized to brackets):"]
    blockers = list(algorithm.get("source_issues", []))
    assignments: dict[str, set[str]] = defaultdict(set)
    identities = set()
    for equation in equations:
        if any(not isinstance(equation.get(key), str) or not equation[key].strip()
               for key in ("equation_id", "lhs", "rhs", "explanation")):
            raise ValueError("A mathematical equation requires an identity, both sides and an explanation.")
        if equation["equation_id"] in identities:
            raise ValueError("Mathematical equation identities must be unique.")
        identities.add(equation["equation_id"])
        assignments[equation["lhs"]].add(equation["rhs"])
        if "..." in equation["rhs"] and not algorithm.get("ellipsis_description"):
            blockers.append(equation["equation_id"] + ": source ellipsis is not an executable expression.")
        lines.extend([
            equation["equation_id"] + ": " + equation["lhs"] + " = " + equation["rhs"],
            "Meaning: " + equation["explanation"],
        ])
        if equation.get("source_expansion"):
            lines.append("Expansion printed in source: " + equation["source_expansion"])
    for lhs, expressions in assignments.items():
        if len(expressions) > 1:
            blockers.append("Conflicting repeated assignment target in source: " + lhs)
    lines.append("Symbols and dependencies:")
    for symbol in symbols:
        if not symbol.get("name") or not symbol.get("meaning"):
            raise ValueError("Mathematical symbols require explicit names and meanings.")
        lines.append(symbol["name"] + ": " + symbol["meaning"])
    if algorithm.get("ellipsis_description"):
        lines.append("Meaning of the source ellipsis: " + algorithm["ellipsis_description"])
    if algorithm.get("io_correspondence"):
        lines.append("Correspondence to source I/O-list signals:")
        for binding in algorithm["io_correspondence"]:
            lines.append(
                (", ".join(binding.get("formula_signals", [])) or "Selection/control context") + " -> " + binding["port"]
                + " (" + binding["direction"] + ", " + binding["declared_type"] + "): " + binding["meaning"]
            )
    semantics = algorithm.get("numeric_semantics", {})
    lines.append("Numerical and update semantics:")
    for key in ("signedness", "widths", "rounding", "overflow", "update_order", "initialization"):
        value = semantics.get(key, "UNRESOLVED")
        lines.append(key + ": " + value)
        if "UNRESOLVED" in value.upper():
            blockers.append("Unresolved numerical/update semantics: " + key)
    blockers = list(dict.fromkeys(blockers))
    status = "NOT_READY" if blockers else "PENDING_SEMANTIC_REVIEW"
    if algorithm.get("implementation_status") == "READY":
        raise ValueError("Review-data math transcription cannot declare RTL/test-generation readiness.")
    lines.append("RTL/test-generation status: " + status)
    lines.extend("Review blocker: " + issue for issue in blockers)
    return "\n".join(lines), {**algorithm, "implementation_status": status, "blockers": blockers}


def _validate_behavioral_model(
    proposal: dict, observation_prose: dict[str, str], corroboration: dict[str, list[str]],
) -> dict | None:
    model = proposal.get("behavioral_model")
    if model is None:
        return None
    if proposal.get("math_algorithm") or proposal.get("figure_type") == "timing":
        raise ValueError("Behavioral updates cannot replace timing or mathematical descriptions.")
    if model.get("rule_id") != FIGURE_BEHAVIOR_RULE:
        raise ValueError("Unknown behavioral coverage contract.")
    components, links = model.get("components"), model.get("links")
    coverage = model.get("coverage", {})
    if not components or not links or any(
        not coverage.get(aspect) for aspect in ("entry_exit", "configuration", "loops", "interfaces", "limitations")
    ):
        raise ValueError("Behavioral coverage needs functional components, directed links and explicit entry/exit, configuration, loops, interfaces and limitations.")

    def explained(item: dict, fields: tuple[str, ...]) -> None:
        prose = observation_prose.get(item.get("observation_id"), "")
        if not prose or any(not str(item.get(field, "")).strip()
                            or _normalize(item[field]) not in _normalize(prose) for field in fields):
            raise ValueError("Behavioral description omits a bound role, path, guard or effect.")

    names = {item.get("name") for item in components}
    if len(names) != len(components) or None in names or "" in names:
        raise ValueError("Behavioral components need unique names.")
    for item in components:
        explained(item, ("name", "role"))
        if item.get("parent"):
            if item["parent"] not in names:
                raise ValueError("Behavioral container membership names an unknown parent.")
            explained(item, ("parent",))
    for link in links:
        if link.get("source") not in names or link.get("target") not in names:
            raise ValueError("Behavioral path endpoints must name declared components.")
        if link.get("kind") not in {"control", "data", "status"}:
            raise ValueError("Behavioral paths must distinguish control, data and status.")
        explained(link, ("source", "target", "relationship", "effect", "condition"))
        if _normalize(link["source"]) not in _normalize(link["relationship"]) or (
            _normalize(link["target"]) not in _normalize(link["relationship"])
        ):
            raise ValueError("A behavioral path must explain its directed relationship, not list endpoints.")
    for aspect, claims in coverage.items():
        if not isinstance(claims, list) or not claims:
            raise ValueError("Behavioral coverage requires explained observations: " + aspect)
        for claim in claims:
            if not isinstance(claim, dict):
                raise ValueError("Behavioral coverage requires explained observations: " + aspect)
            explained(claim, ("explanation",))
    observations = {item["observation_id"]: item for item in proposal["observations"]}
    for semantic in model.get("source_semantics", []):
        explained(semantic, ("meaning",))
        if not observations[semantic["observation_id"]].get("source_support"):
            raise ValueError("Status/interface semantics require exact cached source corroboration.")
        if not semantic.get("source_text") or _normalize(semantic["source_text"]) not in _normalize(
            "\n".join(corroboration.get(semantic["observation_id"], []))
        ):
            raise ValueError("Status/interface semantics omit their exact source text.")
    return {
        "rule_id": FIGURE_BEHAVIOR_RULE, "components": len(components),
        "directed_links": len(links), "path_kinds": sorted({item["kind"] for item in links}),
        "coverage": coverage, "source_semantics": len(model.get("source_semantics", [])),
        "source_completeness_approved": False,
    }


def _compose_bound_figure_description(
    repo_root: Path, workbook_path: Path, row: dict[str, str], proposal: dict,
) -> tuple[str, dict]:
    from PIL import Image
    from retrieval.source_evidence import verify_cached_figure
    from retrieval.source_context import retrieve_page_evidence
    from workflow_routing import (
        DRS_DESCRIPTIVE_PROFILE, DescriptiveFact, SemanticUnit,
        compose_descriptive_paragraphs, validate_descriptive_paragraphs,
    )

    identity = {
        key: row[key] for key in ("figure_id", "source_file", "source_sha256", "source_revision_id", "page")
    }
    if proposal.get("identity") != identity:
        raise ValueError("Interpretation belongs to another source/revision/figure: " + row["candidate_id"])
    image_path = reviewed_image_path(workbook_path, row)
    if proposal.get("image_sha256") != _sha256_file(image_path):
        raise ValueError("Figure interpretation refers to a changed review image: " + row["candidate_id"])
    database = _figure_retrieval_database(repo_root, workbook_path)
    verify_cached_figure(database, row["source_file"], row["source_sha256"], int(row["page"]),
                         json.loads(row["region_bbox_pdf_points"]), image_path,
                         regions=_review_image_regions(row))
    region = proposal.get("panel_region")
    if (
        not isinstance(region, list) or len(region) != 4
        or any(type(value) not in (int, float) for value in region)
        or not 0 <= region[0] < region[2] <= 1 or not 0 <= region[1] < region[3] <= 1
    ):
        raise ValueError("Figure interpretation requires a bounded image-panel region.")
    with Image.open(image_path) as image:
        box = (int(region[0] * image.width), int(region[1] * image.height),
               int(region[2] * image.width), int(region[3] * image.height))
        panel = image.crop(box).convert("RGB")
        panel_sha = _sha256_bytes(panel.tobytes())
        image_size = image.size
    cached_page = retrieve_page_evidence(database, row["source_file"], row["source_sha256"], int(row["page"]))
    caption = str(json.loads(row["evidence_text"])["caption"])
    caption_boxes = [
        line["bbox"] for block in cached_page["layout"].get("blocks", [])
        for line in block.get("lines", [])
        if _normalize("".join(span["text"] for span in line.get("spans", []))) == _normalize(caption)
    ]
    if len(caption_boxes) != 1:
        raise ValueError("The figure caption is not uniquely bound to cached image layout: " + row["candidate_id"])
    caption_box = caption_boxes[0]
    source_region = json.loads(row["region_bbox_pdf_points"])
    scale = cached_page["geometry"]["render_scale"]
    caption_point = (
        ((caption_box[0] + caption_box[2]) / 2 - source_region[0]) * scale / image_size[0],
        ((caption_box[1] + caption_box[3]) / 2 - source_region[1]) * scale / image_size[1],
    )
    if _review_image_regions(row):
        from retrieval.source_evidence import cached_caption_image_point

        caption_point = cached_caption_image_point(
            database, row["source_file"], row["source_sha256"], int(row["page"]),
            caption_box, _review_image_regions(row),
        )
    if not region[0] <= caption_point[0] <= region[2] or not region[1] <= caption_point[1] <= region[3]:
        raise ValueError("The selected panel belongs to a different figure caption: " + row["candidate_id"])
    if proposal.get("figure_type") not in INTERPRETATION_ASPECTS:
        raise ValueError("Unknown figure interpretation type.")
    observations = proposal.get("observations")
    if not isinstance(observations, list) or not observations:
        raise ValueError("A figure description requires explicit graphical observations.")
    paragraphs, units, ids = [], [], set()
    observation_prose = {}
    corroboration = {}
    contextual_support = {}
    style = proposal.get("description_style")
    if style not in {None, FIGURE_DESCRIPTION_STYLE}:
        raise ValueError("Figure description uses an unsupported general writing style.")
    if style == FIGURE_DESCRIPTION_STYLE and proposal["figure_type"] == "timing" and not any(
        len(observation.get("sequence_steps", [])) >= 2 for observation in observations
    ):
        raise ValueError("A contextual timing description must explain an ordered signal sequence, not a label inventory.")
    if style == FIGURE_DESCRIPTION_STYLE and proposal["figure_type"] == "fsm" and not any(
        observation.get("state_transitions") for observation in observations
    ):
        raise ValueError("A contextual FSM description must explain directed state connections, not a state inventory.")
    for observation in observations:
        observation_id = observation.get("observation_id")
        if not observation_id or observation_id in ids:
            raise ValueError("Graphical observations need distinct identities.")
        ids.add(observation_id)
        if observation.get("basis") != "depicted_in_bound_panel":
            raise ValueError("Paragraph membership is not figure-specific semantic support.")
        if not observation.get("objects") or not observation.get("note"):
            raise ValueError("A graphical observation needs objects and an interpretation note.")
        text_support = []
        for span in observation.get("source_support", []):
            cached = retrieve_page_evidence(database, row["source_file"], row["source_sha256"], span["page"])
            start, end = span["start"], span["end"]
            if not 0 <= start < end <= len(cached["text"]):
                raise ValueError("Figure-specific source corroboration has invalid spans.")
            text = cached["text"][start:end]
            if _sha256_bytes(text.encode("utf-8")) != span["text_sha256"]:
                raise ValueError("Figure-specific source corroboration changed.")
            if not span.get("correspondence"):
                raise ValueError("Source support needs explicit correspondence to a graphical observation.")
            text_support.append(text)
            if span.get("record_id"):
                contextual_support[_fingerprint(span)] = span
        if style == FIGURE_DESCRIPTION_STYLE:
            claim = " ".join((observation["subject"], *observation["objects"],
                              observation.get("condition", ""), *observation.get("qualifiers", [])))
            intervals = observation.get("timing_intervals", [])
            if re.search(r"\b\d+(?:\.\d+)?\s*(?:(?:clock\s+)?cycles?\b|(?:ms|us|ns)\b)", claim, re.I) and not intervals:
                raise ValueError("A contextual cycle interval needs explicit start/end events and a clock reference.")
            for interval in intervals:
                for field in ("start_event", "end_event", "duration", "clock_reference"):
                    value = interval.get(field, "")
                    if not value or _normalize(value) not in _normalize(claim):
                        raise ValueError("Contextual timing description omits its " + field + ".")
                refs = interval.get("supporting_record_ids", [])
                if not refs or set(refs) - {span.get("record_id") for span in observation.get("source_support", [])}:
                    raise ValueError("Timing endpoints require explicit revision-bound source-record support.")
                for count, unit in re.findall(r"(\d+(?:\.\d+)?)\s*((?:clock\s+)?cycles?|ms|us|ns)\b",
                                              interval["duration"], re.I):
                    unit_pattern = r"(?:clock\s+)?cycles?" if "cycle" in unit.casefold() else re.escape(unit)
                    if not re.search(r"(?<!\d)" + re.escape(count) + r"\s*" + unit_pattern + r"\b",
                                     "\n".join(text_support), re.I):
                        raise ValueError("The timing quantity is not corroborated by its cited source text.")
            positions = []
            for step in observation.get("sequence_steps", []):
                position = _normalize(claim).find(_normalize(step))
                if not step.strip() or position < 0:
                    raise ValueError("A timing sequence step is missing from its descriptive claim.")
                positions.append(position)
            if positions != sorted(positions) or len(positions) != len(set(positions)):
                raise ValueError("The descriptive signal sequence is reordered or duplicated.")
            transitions = observation.get("state_transitions", [])
            for transition in transitions:
                for field in ("source_state", "target_state"):
                    value = transition.get(field, "")
                    if not value or _normalize(value) not in _normalize(claim):
                        raise ValueError("An FSM transition is missing its " + field + ".")
                for field in ("condition", "action"):
                    value = transition.get(field)
                    if value and _normalize(value) not in _normalize(claim):
                        raise ValueError("The FSM description omits a depicted transition " + field + ".")
            if transitions and re.search(r"\b(?:when|if|unless)\b", claim, re.I) and not any(
                transition.get("condition") for transition in transitions
            ):
                raise ValueError("An FSM guard cannot be invented for unlabelled transitions.")
        fact = DescriptiveFact(
            subject=observation["subject"], action=observation["action"],
            objects=tuple(observation["objects"]),
            source=row["figure_id"] + ":" + observation_id,
            statement=_json(observation) + "\n" + "\n".join(text_support),
            scope="architecture", section="operating_concept", domain="shared", layer="integration",
            condition=observation.get("condition", ""),
            plural_subject=observation.get("plural_subject", False),
            qualifiers=tuple(observation.get("qualifiers", [])),
            negative=observation.get("negative", False),
        )
        realized = compose_descriptive_paragraphs([fact], profile=DRS_DESCRIPTIVE_PROFILE)
        errors = validate_descriptive_paragraphs(realized, facts=[fact], profile=DRS_DESCRIPTIVE_PROFILE)
        if errors:
            raise ValueError("Figure-bound prose validation failed: " + "; ".join(errors))
        prose = " ".join(paragraph.text for paragraph in realized)
        unit = SemanticUnit(row["figure_id"] + ":" + observation_id, "operating_concept", prose,
                            (row["figure_id"] + ":" + observation_id,), len(units))
        units.append({
            "unit_id": unit.unit_id, "figure_id": row["figure_id"], "panel_sha256": panel_sha,
            "observation_id": observation_id, "text_sha256": _sha256_bytes(prose.encode("utf-8")),
            "fact_sha256": _fingerprint(asdict(fact)),
        })
        paragraphs.append(prose)
        observation_prose[observation_id] = prose
        corroboration[observation_id] = text_support
    math_model = None
    if proposal.get("math_algorithm"):
        algorithm = _resolve_math_io_bindings(database, row, proposal["math_algorithm"])
        text, math_model = _render_math_algorithm(algorithm)
        paragraphs.append(text)
        units.append({
            "unit_id": row["figure_id"] + ":math-model", "figure_id": row["figure_id"],
            "panel_sha256": panel_sha, "observation_id": "math-model",
            "text_sha256": _sha256_bytes(text.encode("utf-8")), "fact_sha256": _fingerprint(math_model),
        })
    synthesis = {
        "method": FIGURE_DESCRIPTION_RULE, "rule_id": FIGURE_DESCRIPTION_RULE,
        "authority": "pending figure-specific interpretation; no text/mapping approval",
        "figure_binding": {**identity, "image_sha256": proposal["image_sha256"],
                           "panel_region": region, "panel_sha256": panel_sha,
                           "caption_bbox_pdf_points": caption_box},
        "proposal_sha256": _fingerprint(proposal), "units": units,
        "limitations": proposal.get("limitations", []),
        "interpretation": {"figure_type": proposal["figure_type"], "aspects": {
            aspect: {"status": "partial", "paragraphs": list(range(1, len(paragraphs) + 1)),
                     "notes": "Explicit panel observations support the prose; exhaustive interpretation and approval remain separate."}
            for aspect in INTERPRETATION_ASPECTS[proposal["figure_type"]]
        }},
    }
    if style:
        synthesis["description_style"] = style
        synthesis["contextual_support"] = list(contextual_support.values())
        synthesis["quality_checks"] = {
            "ordered_sequence_steps": sum(len(item.get("sequence_steps", [])) for item in observations),
            "directed_state_connections": sum(len(item.get("state_transitions", [])) for item in observations),
            "explicit_timing_intervals": sum(len(item.get("timing_intervals", [])) for item in observations),
        }
    if math_model:
        synthesis["math_algorithm"] = math_model
    behavioral_checks = _validate_behavioral_model(proposal, observation_prose, corroboration)
    if behavioral_checks:
        synthesis["behavioral_checks"] = behavioral_checks
    for label in proposal.get("signals_described", []):
        if _normalize(label) not in _normalize("\n\n".join(paragraphs)):
            raise ValueError("Declared timing-signal coverage is missing from the description: " + label)
    for aspect, observation_ids in proposal.get("covered_aspects", {}).items():
        if aspect not in synthesis["interpretation"]["aspects"] or not observation_ids or set(observation_ids) - ids:
            raise ValueError("Covered interpretation aspects require explicit figure-bound observation support.")
        if proposal["figure_type"] == "timing" and (
            (aspect == "signal_list" and not proposal.get("signals_described"))
            or (aspect == "conditions_and_quantities" and not any(item.get("timing_intervals") for item in observations))
        ):
            raise ValueError("Timing coverage cannot close without declared signals and source-bound intervals.")
        synthesis["interpretation"]["aspects"][aspect] = {
            "status": "covered",
            "paragraphs": [index for index, item in enumerate(observations, 1)
                           if item["observation_id"] in observation_ids],
            "notes": "Declared source-bound observations cover this figure aspect; reviewer approval and implementation readiness remain separate.",
        }
    return "\n\n".join(paragraphs), synthesis


def analyze_cached_figure(repo_root: Path, workbook_path: Path, row: dict[str, str]) -> tuple[str, dict]:
    from PIL import Image
    from deterministic_figure_analysis import RULE_ID, analyze_local_image, fingerprint, render_analysis
    from retrieval.source_context import retrieve_page_evidence, retrieve_source_context
    from retrieval.source_evidence import verify_cached_figure

    database = _figure_retrieval_database(repo_root, workbook_path)
    review_image = reviewed_image_path(workbook_path, row)
    binding_gaps = []
    try:
        verify_cached_figure(
            database, row["source_file"], row["source_sha256"], int(row["page"]),
            json.loads(row["region_bbox_pdf_points"]), review_image, regions=_review_image_regions(row),
        )
    except ValueError as error:
        if str(error) != "The figure image differs from the original source pixels cached in RAG.":
            raise
        binding_gaps.append(
            "The existing workbook-linked image does not match the cached source crop. "
            "This description uses the immutable cached source only; displayed-image correspondence is NOT_CHECKED."
        )
    evidence = json.loads(row["evidence_text"])
    interpretation_type = _infer_figure_type(evidence["caption"], "")
    prepared = _prepared_figure(repo_root, row["source_sha256"], row["figure_id"])
    if prepared is None or prepared[0]["status"] != "proposed":
        raise ValueError("Figure analysis requires the saved S2 image; no crop or rendering is performed.")
    proposal, prepared_directory = prepared
    if len(proposal["regions"]) != 1:
        raise ValueError("Multipart figure analysis is not supported without regenerating image panels.")
    parts = proposal["regions"]
    analyzed, text_parts = [], []
    context = retrieve_source_context(
        repo_root, row["source_file"], database_path=database, source_sha256=row["source_sha256"],
    )
    if context["status"] != "INDEXED" or not context["source_revision_check"].startswith("SHA-256 matches"):
        raise ValueError("Deterministic source corroboration requires the exact immutable cached revision.")
    for part in parts:
        page = part["page"]
        data = retrieve_page_evidence(database, row["source_file"], row["source_sha256"], page)
        caption_boxes = [
            line["bbox"] for block in data["layout"].get("blocks", []) for line in block.get("lines", [])
            if _normalize("".join(span.get("text", "") for span in line.get("spans", []))) == _normalize(evidence["caption"])
        ]
        panel_gaps = list(binding_gaps)
        if len(caption_boxes) != 1 and page == int(row["page"]):
            panel_gaps.append("The caption is not uniquely resolved in cached native layout; exact panel admission is NOT_CHECKED.")
        image = Image.open(prepared_directory / proposal["proposed_image"])
        composition = proposal
        try:
            if composition["image_source"] != "cached_source_native_render":
                raise ValueError("Figure analysis requires the complete cached-PDF composition.")
            analysis = analyze_local_image(image, workbook_path.parent / "figure_analysis_cache")
        finally:
            image.close()
        analysis = dict(analysis, source_page=page, source_bbox=list(part["region"]),
                        image_source=composition["image_source"],
                        source_render_scale=composition["render_scale"],
                        source_composition_policy=composition["render_policy"])
        analysis["gaps"] = list(analysis["gaps"]) + panel_gaps
        if interpretation_type == "timing":
            analysis["gaps"].append("Waveform edge order, interval endpoints, reference clocks and numeric durations require deterministic timing interpretation; OCR/geometry alone does not certify them.")
        if re.search(r"[=<>]|\b(?:equation|formula|algorithm)\b", " ".join(
            line["text"] for line in analysis.get("recognized_text_lines", [])
        ) + " " + evidence["caption"], re.I):
            analysis["gaps"].append("Equation signs, indices, widths, numeric semantics and update order are not certified by OCR transcription.")
        if panel_gaps:
            analysis["status"] = "NOT_CHECKED"
        from phase_inventory_review import PhaseInventoryGap, describe_source_phases

        source_records = [
            {"record_id": f"{row['source_sha256']}:pages:{max(1, page - 1)}-{min(len(context['page_texts']), page + 1)}",
             "text": "\n".join(context["page_texts"][max(0, page - 2):min(len(context["page_texts"]), page + 1)])},
        ]
        if re.search(r"\b(?:phase|time.?slot)\b", evidence["caption"], re.I):
            try:
                analysis["source_phases"] = describe_source_phases(source_records)
            except PhaseInventoryGap as error:
                analysis["gaps"].append("Source-defined phase inventory is NOT_CHECKED: " + str(error))
        labels = {re.sub(r"\s+", " ", node["label"].partition("(")[0]).strip().casefold()
                  for node in analysis["nodes"]}
        labels = {label for label in labels if len(label) >= 4}
        support = []
        for number in range(max(1, page - 1), min(len(context["page_texts"]), page + 1) + 1):
            source_text = context["page_texts"][number - 1]
            for match in re.finditer(r"[^.!?]+[.!?]", source_text):
                quote = match[0].strip()
                normalized = " ".join(quote.casefold().split())
                if (len(quote) > 500 or re.search(r"\b(?:shall|must|required to)\b|Requirement:", quote, re.I)
                    or not any(re.search(r"(?<!\w)" + re.escape(label) + r"(?!\w)", normalized) for label in labels)):
                    continue
                support.append({
                    "page": number, "start": match.start(), "end": match.end(),
                    "text_sha256": _sha256_bytes(match[0].encode("utf-8")), "text": quote,
                    "basis": "literal cached text matching an OCR-bound node; not a new graph relationship",
                })
        analysis["source_support"] = support
        analyzed.append(analysis)
        text_parts.append(render_analysis(analysis))
    if not analyzed:
        raise ValueError("No cached panel was available for deterministic image analysis.")
    synthesis = {
        "method": RULE_ID, "rule_id": RULE_ID, "origin": "script_local_ocr_and_geometry",
        "authority": "machine proposal requiring review; no semantic completeness or approval",
        "generation_scope": "fresh_cached_pixels_and_native_source_only",
        "legacy_description_used": False,
        "raster_decoding": "complete_cached_pdf_composition",
        "crop_geometry_rule": proposal["rule"],
        "figure_binding": {
            **{field: row[field] for field in ("figure_id", "source_file", "source_sha256", "source_revision_id", "page")},
            "image_sha256": _sha256_file(review_image), "image_regions": parts,
        },
        "analysis_parts": analyzed, "analysis_sha256": fingerprint(analyzed),
        "interpretation": {
            "figure_type": interpretation_type,
            "aspects": {aspect: {
                "status": "partial", "paragraphs": [],
                "notes": "Local OCR and geometry provide reproducible structural evidence; complete functional semantics remain NOT_CHECKED.",
            } for aspect in INTERPRETATION_ASPECTS[interpretation_type]},
        },
        "limitations": list(dict.fromkeys(gap for analysis in analyzed for gap in analysis["gaps"])),
        "source_native_context_sha256": _fingerprint([
            {"page": number, "text": context["page_texts"][number - 1]}
            for number in sorted({number for part in parts for number in
                range(max(1, part["page"] - 1), min(len(context["page_texts"]), part["page"] + 1) + 1)})
        ]),
        "llm_used": False, "copilot_observations_used": False,
    }
    return "\n\n".join(text_parts), synthesis


def _phase_inventory_records(repo_root: Path, workbook_path: Path, row: dict[str, str], reference: dict | None = None) -> list[dict]:
    from phase_inventory_review import PhaseInventoryGap
    from retrieval.source_context import retrieve_page_evidence

    evidence = json.loads(row["evidence_text"])
    records = evidence.get("source_context", {}).get("records", [])
    if not records:
        records = (reference or {}).get("description_records", [])
    definitions = [record for record in records if "definition" in str(record.get("kind", "")).casefold()]
    if not definitions:
        raise PhaseInventoryGap("No source-bound complete definition is available for phase inventory validation.")
    database = _figure_retrieval_database(repo_root, workbook_path)
    verified = []
    for record in definitions:
        texts, spans = [], []
        for span in record["spans"]:
            source_file = span.get("source_file", row["source_file"])
            source_sha = span.get("source_sha256", row["source_sha256"])
            if source_file != row["source_file"] or source_sha != row["source_sha256"]:
                raise ValueError("Phase inventory evidence belongs to a different source/revision.")
            cached = retrieve_page_evidence(database, source_file, source_sha, span["page"])
            start, end = span["start"], span["end"]
            if not 0 <= start < end <= len(cached["text"]):
                raise ValueError("Phase inventory source span is invalid.")
            text = cached["text"][start:end]
            if ("text" in span and text != span["text"]) or (
                "text_sha256" in span and _sha256_bytes(text.encode("utf-8")) != span["text_sha256"]
            ):
                raise ValueError("Phase inventory source text no longer matches the cached revision.")
            texts.append(text)
            spans.append({
                "page": span["page"], "start": start, "end": end,
                "source_file": source_file, "source_sha256": source_sha,
                "text_sha256": _sha256_bytes(text.encode("utf-8")),
            })
        verified.append({"record_id": record["record_id"], "text": "\n".join(texts), "spans": spans})
    return verified


def _phase_inventory_update(
    repo_root: Path, workbook_path: Path, row: dict[str, str], reference: dict | None = None,
) -> tuple[dict[str, str], dict]:
    from phase_inventory_review import RULE_ID, repair_phase_inventory
    from retrieval.source_evidence import verify_cached_figure

    evidence = json.loads(row["evidence_text"])
    previous = evidence.get("descriptive_synthesis", {})
    baseline = previous.get("baseline_statement", row["machine_proposal_statement"]) if previous.get("method") == RULE_ID else row["machine_proposal_statement"]
    records = _phase_inventory_records(repo_root, workbook_path, row, reference)
    result = repair_phase_inventory(baseline, records)
    image = reviewed_image_path(workbook_path, row)
    verify_cached_figure(
        _figure_retrieval_database(repo_root, workbook_path), row["source_file"], row["source_sha256"],
        int(row["page"]), json.loads(row["region_bbox_pdf_points"]), image, regions=_review_image_regions(row),
    )
    analysis = {
        "rule_id": RULE_ID, "source_records": records, "correction": result,
        "figure_binding": {
            **{field: row[field] for field in ("figure_id", "source_file", "source_sha256", "source_revision_id", "page")},
            "image_sha256": _sha256_file(image),
        },
        "baseline_statement_sha256": _sha256_bytes(baseline.encode("utf-8")),
        "llm_used": False, "copilot_observations_used": False,
        "whole_image_interpretation_checked": False,
    }
    if result["text"] == row["machine_proposal_statement"] and previous.get("method") != RULE_ID:
        return {}, analysis
    synthesis = {
        "method": RULE_ID, "origin": "cached_native_definition_and_retained_review_text",
        "authority": "phase-inventory correction requiring reapproval; retained wording is not newly machine-certified",
        "baseline_statement": baseline, "analysis_sha256": _fingerprint(analysis),
        "phase_inventory_analysis": analysis,
        "interpretation": previous.get("interpretation", {
            "figure_type": row["figure_type"],
            "aspects": {aspect: {"status": "partial", "paragraphs": [],
                                "notes": "Only source-defined phase inventory was checked."}
                        for aspect in INTERPRETATION_ASPECTS.get(row["figure_type"], INTERPRETATION_ASPECTS["diagram"])},
        }),
        "limitations": previous.get("limitations", []),
        "retained_description_origin": "Previously reviewed wording retained outside the corrected inventory.",
    }
    evidence["descriptive_synthesis"] = synthesis
    serialized = _json(evidence)
    if len(serialized) > 32767 or len(result["text"]) > 32767:
        raise ValueError("Phase-inventory correction exceeds the Excel cell limit; no truncation applied.")
    fields = {
        "machine_proposal_statement": result["text"], "candidate_statement": result["text"],
        "evidence_text": serialized, "evidence_sha256": _sha256_bytes(serialized.encode("utf-8")),
        "description_rationale": "Phase-scoped measurement inventory verified against exact cached native source; other phase clauses preserved. Full image/timing interpretation is not newly certified.",
    }
    return fields, analysis


def compile_phase_inventory_review(
    repo_root: Path, workbook_path: Path, user_id: str, *, candidate_ids: tuple[str, ...],
    authorize_reviewed_updates: bool = False,
) -> dict:
    from phase_inventory_review import PhaseInventoryGap, RULE_ID

    raise ValueError("Retained-text phase repair is superseded. Regenerate all descriptions from source with --regenerate-all-descriptions.")

    repo_root, workbook_path = repo_root.resolve(), workbook_path.resolve()
    if (repo_root not in workbook_path.parents or not user_id.strip() or not candidate_ids
        or not (repo_root / "config" / "validation_mode.json").is_file()):
        raise ValueError("Phase-inventory repair requires explicit current candidates, an isolated validation root and audit actor.")
    if workbook_path.with_name("~$" + workbook_path.name).exists():
        raise ValueError("Save and close Excel before phase-inventory repair.")
    before_hash = _sha256_file(workbook_path)
    rows = {row["candidate_id"]: row for row in _read_review_rows(workbook_path)}
    if set(candidate_ids) - rows.keys():
        raise ValueError("Phase-inventory repair references an unknown candidate.")
    updates, events, findings, analyses = {}, [], [], {}
    for identity in candidate_ids:
        row = rows[identity]
        evidence = json.loads(row["evidence_text"])
        if (row["record_state"] != "active" or row["content_class"] != "Description"
            or evidence.get("review_text_override") or row["machine_proposal_statement"] != row["candidate_statement"]):
            raise ValueError("Phase repair cannot overwrite inactive, unsynchronized or human-authored text: " + identity)
        if any(row[prefix + "_review_decision"] != "pending_review" or row[prefix + "_approval_fingerprint"]
               for prefix in ("translation", "mapping")) and not authorize_reviewed_updates:
            raise ValueError("Reviewed phase descriptions require explicit reapproval authorization.")
        try:
            fields, analysis = _phase_inventory_update(repo_root, workbook_path, row)
        except PhaseInventoryGap as error:
            findings.append({"candidate_id": identity, "status": "NOT_CHECKED", "gap": str(error)})
            continue
        analyses[identity] = analysis
        if not fields or all(row.get(field) == value for field, value in fields.items()):
            continue
        events.append({"event": "source_phase_inventory_corrected", "candidate_id": identity,
                       "actor": user_id, "at": _now(), "previous_row": row,
                       "analysis_sha256": _fingerprint(analysis)})
        for prefix in ("translation", "mapping"):
            if row[prefix + "_review_decision"] != "pending_review" or row[prefix + "_approval_fingerprint"]:
                fields[prefix + "_review_decision"] = "pending_review"
                fields[prefix + "_approval_fingerprint"] = ""
        updates[identity] = fields
    if _sha256_file(workbook_path) != before_hash:
        raise ValueError("The workbook changed during phase-inventory preparation.")
    if updates:
        _write_review_sheet(workbook_path, [], draft_updates=updates, preserve_saved_choices=True)
        with workbook_path.with_name("approval_history.jsonl").open("a", encoding="utf-8") as handle:
            for event in events:
                handle.write(_json(event) + "\n")
    after = {row["candidate_id"]: row for row in _read_review_rows(workbook_path)}
    if set(after) != set(rows) or any(after[identity] != row for identity, row in rows.items() if identity not in updates):
        raise RuntimeError("Phase-inventory repair changed unrelated rows or lifecycle state.")
    return {
        "status": "NOT_CHECKED" if findings else "PASS_PHASE_INVENTORY_ONLY",
        "rule_id": RULE_ID, "updated_candidates": sorted(updates), "findings": findings,
        "unrelated_rows_identical": len(rows) - len(updates), "analyses": analyses,
        "whole_image_interpretation_checked": False, "llm_used": False, "pdf_files_read": False,
        "rag_rebuilt": False, "approvals_granted": 0,
    }


def compile_deterministic_figure_review(
    repo_root: Path, workbook_path: Path, user_id: str, *, candidate_ids: tuple[str, ...] = (),
    authorize_reviewed_updates: bool = False, regenerate_all_descriptions: bool = False,
) -> dict:
    if FIGURE_PUBLICATION_POLICY == "image_only":
        raise ValueError("Automatic image-description generation is disabled. Use image-only source verification and mapping review.")
    repo_root, workbook_path = repo_root.resolve(), workbook_path.resolve()
    if (repo_root not in workbook_path.parents or not user_id.strip()
        or not (repo_root / "config" / "validation_mode.json").is_file()):
        raise ValueError("Deterministic figure correction requires the selected isolated validation root and audit actor.")
    if workbook_path.with_name("~$" + workbook_path.name).exists():
        raise ValueError("Save and close Excel before deterministic figure analysis.")
    if regenerate_all_descriptions and (candidate_ids or not authorize_reviewed_updates):
        raise ValueError("Full regeneration requires explicit reviewed-update authorization and cannot use a partial candidate selector.")
    baseline_hash = _sha256_file(workbook_path)
    rows = {row["candidate_id"]: row for row in _read_review_rows(workbook_path)}
    if set(candidate_ids) - rows.keys():
        raise ValueError("Deterministic analysis references an unknown figure candidate.")
    updates, events, skipped, analyses = {}, [], [], {}
    analysis_path = workbook_path.with_name("figure_deterministic_analysis.json")
    previous_artifact = analysis_path.read_bytes() if analysis_path.exists() else None
    payload = json.loads(previous_artifact) if previous_artifact else {"schema_version": 1, "figures": {}}
    for identity, row in rows.items():
        if candidate_ids and identity not in candidate_ids:
            continue
        evidence = json.loads(row["evidence_text"])
        old = evidence.get("descriptive_synthesis", {})
        kind = old.get("interpretation", {}).get("figure_type", row["figure_type"])
        reason = ""
        if row["record_state"] != "active" or row["content_class"] != "Description":
            reason = "Not an active description."
        elif kind == "timing" or old.get("math_algorithm"):
            if not regenerate_all_descriptions:
                reason = "Timing/mathematical description is outside behavioral correction scope."
        elif evidence.get("review_text_override") or row["candidate_statement"] != row["machine_proposal_statement"]:
            if not regenerate_all_descriptions:
                reason = "Saved human wording is protected."
        elif any(row[prefix + "_review_decision"] != "pending_review"
                 or row[prefix + "_approval_fingerprint"] for prefix in ("translation", "mapping")) and not authorize_reviewed_updates:
            reason = "Reviewed payload requires explicit reapproval authorization."
        if reason:
            skipped.append({"candidate_id": identity, "reason": reason})
            continue
        if regenerate_all_descriptions:
            clean_evidence = {
                key: value for key, value in evidence.items()
                if key in {"caption", "source_page", "region_bbox_pdf_points", "image_regions", "image_binding_note"}
            }
            if "caption" not in clean_evidence:
                raise ValueError("The source caption is missing; full regeneration cannot use legacy prose as a substitute.")
            generation_row = dict(row, evidence_text=_json(clean_evidence),
                                  figure_type=_infer_figure_type(clean_evidence["caption"], ""),
                                  machine_proposal_statement="", candidate_statement="")
            text, synthesis = analyze_cached_figure(repo_root, workbook_path, generation_row)
            evidence = clean_evidence
        else:
            text, synthesis = analyze_cached_figure(repo_root, workbook_path, row)
        analyses[identity] = synthesis
        if text == row["machine_proposal_statement"] and old == synthesis:
            continue
        payload["figures"][identity] = synthesis
        events.append({
            "event": "deterministic_pixel_description_replaced", "candidate_id": identity,
            "actor": user_id, "at": _now(), "previous_row": row,
            "previous_origin": old.get("origin", "NOT_MACHINE_VERIFIED; may include prior agent-authored observations"),
            "new_analysis_sha256": synthesis["analysis_sha256"],
        })
        evidence["descriptive_synthesis"] = synthesis
        serialized = _json(evidence)
        if len(serialized) > 32767:
            # Keep full OCR/topology in the shared audit, not a truncated Excel cell.
            evidence["descriptive_synthesis"] = {
                key: value for key, value in synthesis.items() if key != "analysis_parts"
            } | {"analysis_artifact": analysis_path.name}
            serialized = _json(evidence)
        if len(serialized) > 32767 or len(text) > 32767:
            raise ValueError("Deterministic description/evidence exceeds the Excel cell limit; no truncation was applied.")
        fields = {
            "machine_proposal_statement": text, "candidate_statement": text,
            "evidence_text": serialized, "evidence_sha256": _sha256_bytes(serialized.encode("utf-8")),
            "description_rationale": "Generated by local OCR and pixel geometry only; no Copilot/LLM observations. Functional completeness remains NOT_CHECKED.",
        }
        for prefix in ("translation", "mapping"):
            if row[prefix + "_review_decision"] != "pending_review" or row[prefix + "_approval_fingerprint"]:
                fields[prefix + "_review_decision"] = "pending_review"
                fields[prefix + "_approval_fingerprint"] = ""
        updates[identity] = fields
        if regenerate_all_descriptions:
            print(f"Deterministic figure analysis prepared {len(analyses)}: {identity}", file=sys.stderr, flush=True)
    if regenerate_all_descriptions:
        expected = {identity for identity, row in rows.items()
                    if row["record_state"] == "active" and row["content_class"] == "Description"}
        if set(analyses) != expected or any(
            result.get("legacy_description_used") is not False for result in analyses.values()
        ):
            raise RuntimeError("Full regeneration did not cover every active description without legacy inputs.")
    if (_sha256_file(workbook_path) != baseline_hash
        or (analysis_path.read_bytes() if analysis_path.exists() else None) != previous_artifact):
        raise ValueError("Workbook or deterministic analysis artifact changed during preparation.")
    if updates:
        _write_review_sheet(workbook_path, [], draft_updates=updates, preserve_saved_choices=True)
        analysis_path.write_text(_json(payload) + "\n", encoding="utf-8")
        with workbook_path.with_name("approval_history.jsonl").open("a", encoding="utf-8") as handle:
            for event in events:
                handle.write(_json(event) + "\n")
    after = {row["candidate_id"]: row for row in _read_review_rows(workbook_path)}
    if set(after) != set(rows) or any(after[identity] != row for identity, row in rows.items() if identity not in updates):
        raise RuntimeError("Deterministic compilation changed unrelated rows or lifecycle state.")
    return {
        "status": "PASS_WITH_INTERPRETATION_GAPS", "updated_candidates": sorted(updates),
        "skipped": skipped, "unrelated_rows_identical": len(rows) - len(updates),
        "source": "configured RAG cached pixels", "llm_used": False, "copilot_observations_used": False,
        "pdf_files_read": False, "rag_rebuilt": False, "approvals_granted": 0,
        "analysis_statuses": {identity: [part["status"] for part in synthesis["analysis_parts"]]
                              for identity, synthesis in analyses.items()},
        "regenerated_all_active_descriptions": regenerate_all_descriptions,
        "active_descriptions_analyzed": len(analyses),
        "legacy_producers_remaining": sum(
            row["record_state"] == "active" and row["content_class"] == "Description"
            and json.loads(row["evidence_text"]).get("descriptive_synthesis", {}).get("method") != "local-pixel-topology-v1"
            for row in after.values()
        ),
    }


def apply_behavioral_figure_reviews(
    repo_root: Path, workbook_path: Path, proposals: dict[str, dict], user_id: str, *,
    authorize_reviewed_updates: bool = False, caption_reviews: dict[str, list[dict]] | None = None,
) -> dict:
    """Apply source-bound behavioral evidence, retaining all unrelated review payloads."""
    if proposals:
        raise ValueError("Externally authored figure observations are forbidden. Use the shared --analyze-images execution path.")
    repo_root, workbook_path = repo_root.resolve(), workbook_path.resolve()
    if (repo_root not in workbook_path.parents
        or not (repo_root / "config" / "validation_mode.json").is_file() or not user_id.strip()):
        raise ValueError("Behavioral review updates require an isolated validation root and explicit audit actor.")
    if workbook_path.with_name("~$" + workbook_path.name).exists():
        raise ValueError("Save and close Excel before behavioral review updates.")
    before_hash = _sha256_file(workbook_path)
    rows = {row["candidate_id"]: row for row in _read_review_rows(workbook_path)}
    caption_reviews = caption_reviews or {}
    if not (proposals or caption_reviews) or (set(proposals) | set(caption_reviews)) - rows.keys():
        raise ValueError("Behavioral updates require explicit existing review candidates.")
    if set(proposals) & set(caption_reviews):
        raise ValueError("A reference-only entry cannot also receive a behavioral description.")
    bound_path = workbook_path.with_name("figure_bound_interpretations.json")
    payload = json.loads(bound_path.read_text(encoding="utf-8"))
    before_bound = bound_path.read_bytes()
    ledger_path = workbook_path.with_name("figure_caption_exclusions.json")
    before_ledger = ledger_path.read_bytes() if ledger_path.exists() else None
    exclusions = _load_caption_exclusions(workbook_path)
    updates, events, changed = {}, [], []
    for identity, proposal in proposals.items():
        row = rows[identity]
        evidence = json.loads(row["evidence_text"])
        previous_synthesis = evidence.get("descriptive_synthesis", {})
        previous_type = previous_synthesis.get("interpretation", {}).get("figure_type", row["figure_type"])
        if previous_type == "timing" or previous_synthesis.get("math_algorithm"):
            raise ValueError("Timing and mathematical review payloads are outside behavioral correction scope: " + identity)
        reviewed = any(row[prefix + "_review_decision"] != "pending_review"
                       or row[prefix + "_approval_fingerprint"] for prefix in ("translation", "mapping"))
        if (row["record_state"] != "active" or row["content_class"] != "Description"
            or row["machine_proposal_statement"] != row["candidate_statement"]):
            raise ValueError("Only synchronized active descriptions can receive behavioral updates: " + identity)
        if (reviewed or evidence.get("review_text_override")) and not authorize_reviewed_updates:
            raise ValueError("Reviewed or human-authored descriptions require explicit reapproval authorization: " + identity)
        if not proposal.get("behavioral_model"):
            raise ValueError("A behavioral update requires functional/path evidence, not a step inventory.")
        text, synthesis = _compose_bound_figure_description(repo_root, workbook_path, row, proposal)
        if text == row["machine_proposal_statement"] and synthesis == evidence.get("descriptive_synthesis"):
            continue
        events.append({
            "event": "behavioral_description_revised", "candidate_id": identity, "at": _now(),
            "actor": user_id, "authorized_reviewed_update": authorize_reviewed_updates,
            "previous_row": row, "new_statement_sha256": _sha256_bytes(text.encode("utf-8")),
        })
        evidence.pop("review_text_override", None)
        evidence["descriptive_synthesis"] = synthesis
        serialized = _json(evidence)
        if len(serialized) > 32767:
            raise ValueError("Behavioral evidence exceeds the Excel cell limit: " + identity)
        fields = {
            "machine_proposal_statement": text, "candidate_statement": text,
            "evidence_text": serialized, "evidence_sha256": _sha256_bytes(serialized.encode("utf-8")),
        }
        for prefix in ("translation", "mapping"):
            if row[prefix + "_review_decision"] != "pending_review" or row[prefix + "_approval_fingerprint"]:
                fields[prefix + "_review_decision"] = "pending_review"
                fields[prefix + "_approval_fingerprint"] = ""
        fields["description_rationale"] = _description_rationale(dict(row, **fields))
        updates[identity] = fields
        payload["figures"][row["figure_id"]] = proposal
        changed.append(identity)
    for identity, reviews in caption_reviews.items():
        entry = verify_reference_only_caption(repo_root, workbook_path, rows[identity], reviews)
        entry.update(audit_actor=user_id, at=_now())
        exclusions.append(entry)
        events.append({"event": "caption_reference_excluded", "candidate_id": identity, "at": _now(),
                       "actor": user_id, "proof": entry})
    if (_sha256_file(workbook_path) != before_hash or bound_path.read_bytes() != before_bound
        or (ledger_path.read_bytes() if ledger_path.exists() else None) != before_ledger):
        raise ValueError("Workbook or review evidence changed during preparation.")
    _write_review_sheet(workbook_path, [], draft_updates=updates, preserve_saved_choices=True,
                        caption_exclusions=exclusions)
    bound_path.write_text(_json(payload) + "\n", encoding="utf-8")
    if exclusions:
        ledger_path.write_text(_json({
            "schema_version": 1, "rule_id": FIGURE_ADMISSION_RULE, "exclusions": exclusions,
        }) + "\n", encoding="utf-8")
    if events:
        with workbook_path.with_name("approval_history.jsonl").open("a", encoding="utf-8") as handle:
            for event in events:
                handle.write(_json(event) + "\n")
    after = {row["candidate_id"]: row for row in _read_review_rows(workbook_path)}
    affected = set(changed) | set(caption_reviews)
    if any(after.get(identity) != row for identity, row in rows.items() if identity not in affected):
        raise RuntimeError("Behavioral update changed an unrelated figure decision.")
    if any(identity in after for identity in caption_reviews):
        raise RuntimeError("A proven reference-only entry remains in the review sheet.")
    return {
        "status": "PASS", "changed_candidates": changed, "excluded_candidates": sorted(caption_reviews),
        "unrelated_rows_verified": len(rows) - len(affected),
        "active_candidates": sum(row["record_state"] == "active" for row in after.values()),
        "approvals_granted": 0, "pdf_files_read": False, "rule_id": FIGURE_BEHAVIOR_RULE,
    }


def repair_caption_bound_figure_reviews(
    repo_root: Path, workbook_path: Path, proposals: dict[str, dict], user_id: str,
) -> dict:
    """Apply explicit observations against complete cached images, preserving other reviews."""
    if any(proposal.get("observations") for proposal in proposals.values()):
        raise ValueError("Authored image observations are forbidden; use deterministic --analyze-images after pixel repair.")
    from retrieval.source_evidence import cached_figure_image, resolve_cached_figure_regions, verify_cached_figure

    repo_root, workbook_path = repo_root.resolve(), workbook_path.resolve()
    if repo_root not in workbook_path.parents:
        raise ValueError("The review workbook must remain inside the selected validation root.")
    if not user_id.strip() or not (repo_root / "config" / "validation_mode.json").is_file():
        raise ValueError("Caption-bound repair needs an explicit audit actor and isolated validation workflow.")
    if workbook_path.with_name("~$" + workbook_path.name).exists():
        raise ValueError("Save and close Excel before caption-bound repair.")
    before_hash = _sha256_file(workbook_path)
    rows = {row["candidate_id"]: row for row in _read_review_rows(workbook_path)}
    if not proposals or set(proposals) - rows.keys():
        raise ValueError("Image correction requires explicit existing review candidates.")
    if any(row["machine_proposal_statement"] != row["candidate_statement"] for row in rows.values()):
        raise ValueError("Synchronize saved U/V edits before repairing image-bound review text.")
    database = _figure_retrieval_database(repo_root, workbook_path)
    bound_path = workbook_path.with_name("figure_bound_interpretations.json")
    payload = json.loads(bound_path.read_text(encoding="utf-8"))
    bound_hash = _sha256_file(bound_path)
    updates, staged, backups, results = {}, {}, {}, []
    committed = False
    try:
        for identity, supplied in proposals.items():
            row = rows[identity]
            evidence = json.loads(row["evidence_text"])
            if (row["record_state"] != "active"
                or any(row[field] != "pending_review" for field in ("translation_review_decision", "mapping_review_decision"))
                or row["translation_approval_fingerprint"] or row["mapping_approval_fingerprint"]
                or evidence.get("review_text_override")):
                raise ValueError("Caption-bound repair cannot overwrite reviewed or human-authored text: " + identity)
            image = reviewed_image_path(workbook_path, row)
            if any(other["candidate_id"] != identity and other["analyzed_image"] == row["analyzed_image"]
                   for other in rows.values()):
                raise ValueError("A shared image needs explicit alias review before repair: " + identity)
            resolution = resolve_cached_figure_regions(
                database, row["source_file"], row["source_sha256"], int(row["page"]),
                evidence["caption"], json.loads(row["region_bbox_pdf_points"]),
            )
            proposed_row = dict(row)
            if resolution["status"] == "repair_needed":
                evidence["image_regions"] = resolution["regions"]
                evidence["image_binding_note"] = resolution["reason"]
                with NamedTemporaryFile(suffix=".png", dir=image.parent, delete=False) as handle:
                    temporary = Path(handle.name)
                staged[image] = temporary
                backups[image] = image.read_bytes()
                with cached_figure_image(database, row["source_file"], row["source_sha256"], int(row["page"]),
                                         json.loads(row["region_bbox_pdf_points"]), regions=resolution["regions"]) as pixels:
                    pixels.save(temporary)
                proposed_row["analyzed_image"] = str(temporary.relative_to(workbook_path.parent))
            elif resolution["status"] != "verified":
                raise ValueError("Image binding is not resolved: " + resolution["reason"])
            proposed_row["evidence_text"] = _json(evidence)
            proposal = dict(supplied, identity={key: row[key] for key in
                ("figure_id", "source_file", "source_sha256", "source_revision_id", "page")},
                image_sha256=_sha256_file(staged.get(image, image)), panel_region=[0, 0, 1, 1],
                description_style=FIGURE_DESCRIPTION_STYLE)
            text, synthesis = _compose_bound_figure_description(repo_root, workbook_path, proposed_row, proposal)
            evidence["previous_figure_translation"] = {
                "statement": row["machine_proposal_statement"], "synthesis": evidence.get("descriptive_synthesis"),
                "reason": "Source-image/caption review correction", "audit_actor": user_id,
            }
            evidence["descriptive_synthesis"] = synthesis
            serialized = _json(evidence)
            if len(serialized) > 32767:
                raise ValueError("Corrected figure evidence exceeds the Excel cell limit.")
            fields = {"machine_proposal_statement": text, "candidate_statement": text,
                      "evidence_text": serialized, "evidence_sha256": _sha256_bytes(serialized.encode("utf-8"))}
            fields["description_rationale"] = _description_rationale(dict(row, **fields))
            updates[identity] = fields
            payload["figures"][row["figure_id"]] = proposal
            results.append({"candidate_id": identity, "figure": row["review_caption"],
                            "image_repaired": image in staged, "image_regions": evidence.get("image_regions"),
                            "statement": text})
        if (_sha256_file(workbook_path) != before_hash or _sha256_file(bound_path) != bound_hash
            or workbook_path.with_name("~$" + workbook_path.name).exists()):
            raise ValueError("Workbook or interpretation data changed during preparation.")
        for image, data in backups.items():
            if image.read_bytes() != data:
                raise ValueError("Review image changed during preparation.")
            backup_dir = workbook_path.parent / "image_backups"
            backup_dir.mkdir(exist_ok=True)
            backup = backup_dir / (image.stem + "-" + _sha256_bytes(data)[:16] + ".png")
            if backup.exists() and backup.read_bytes() != data:
                raise ValueError("Image backup content conflicts with the original.")
            if not backup.exists():
                backup.write_bytes(data)
            staged[image].replace(image)
        _write_review_sheet(workbook_path, [], draft_updates=updates, preserve_saved_choices=True)
        committed = True
        bound_path.write_text(_json(payload) + "\n", encoding="utf-8")
        for identity in proposals:
            row = dict(rows[identity], **updates[identity])
            verify_cached_figure(database, row["source_file"], row["source_sha256"], int(row["page"]),
                                 json.loads(row["region_bbox_pdf_points"]), reviewed_image_path(workbook_path, row),
                                 regions=_review_image_regions(row))
        return {"status": "PASS", "figures": results}
    finally:
        if not committed:
            for image, data in backups.items():
                temporary = staged[image]
                if not temporary.exists() and image.exists():
                    image.write_bytes(data)
        for temporary in staged.values():
            temporary.unlink(missing_ok=True)


def _propose_rag_figure_description(
    repo_root: Path, row: dict[str, str], reference: dict, *,
    workbook_path: Path | None = None, bound_interpretations: dict | None = None,
) -> dict[str, str]:
    if FIGURE_PUBLICATION_POLICY == "image_only":
        return {}
    evidence = json.loads(row["evidence_text"])
    old_synthesis = evidence.get("descriptive_synthesis", {})
    if evidence.get("review_text_override"):
        return {}
    kind = old_synthesis.get("interpretation", {}).get("figure_type", row["figure_type"])
    legacy_machine = old_synthesis.get("method") == "shared_RAG_contextual_semantic_composition_v1"
    if (
        row["content_class"] != "Description" or row["translation_review_decision"] != "pending_review"
        or row["mapping_review_decision"] != "pending_review"
        or row["translation_approval_fingerprint"] or row["mapping_approval_fingerprint"]
        or row["reviewer_notes"] or row["candidate_statement"] != row["machine_proposal_statement"]
        or old_synthesis.get("method") == "local-pixel-topology-v1"
        or reference.get("status") not in {"source_reference_found", "partial_source_reference"}
        or not reference.get("source_revision_check", "").startswith("SHA-256 matches")
    ):
        return {}
    from approved_vocabulary import load_approved_vocabulary
    from query_rag_index import _controlled_terms

    records = reference.get("description_records", [])
    attempts = []
    title = str(evidence["caption"]).partition(":")[2].strip()
    exact = [
        item["record_id"] for item in records
        if title.casefold() in " ".join(span["text"] for span in item["spans"]).casefold()
    ]
    attempts.append({"stage": "exact_lexical", "matched_record_ids": exact})
    route = "exact_lexical"
    exact_prose, _, exact_omitted = _compose_figure_source_records(
        [item for item in records if item["record_id"] in exact],
    )
    if len(exact) != len(records) or not exact_prose or exact_omitted:
        route = "normalized_lexical"
        normalized = []
        if records:
            project = json.loads((repo_root / "config" / "project_context.json").read_text(encoding="utf-8"))
            vocabulary = load_approved_vocabulary(repo_root, project)
            query_terms = set(_controlled_terms(title, vocabulary).split())
            normalized = [
                item["record_id"] for item in records
                if query_terms and query_terms <= set(_controlled_terms(
                    " ".join(span["text"] for span in item["spans"]), vocabulary,
                ).split())
            ]
        attempts.append({"stage": route, "matched_record_ids": normalized})
        normalized_prose, _, normalized_omitted = _compose_figure_source_records(
            [item for item in records if item["record_id"] in normalized],
        )
        if len(normalized) != len(records) or not normalized_prose or normalized_omitted:
            route = "contextual_semantic"
            attempts.append({
                "stage": route, "matched_record_ids": [item["record_id"] for item in records],
                "basis": "Exact containing paragraph/enclosing records; shared condition/predicate interpretation, not proximity or guessed ownership.",
            })
    _, _, omitted = _compose_figure_source_records(records)
    if workbook_path is None:
        raise ValueError("Deterministic image analysis requires the selected review workbook.")
    prose, synthesis = analyze_cached_figure(repo_root, workbook_path, row)
    analysis_path = workbook_path.with_name("figure_deterministic_analysis.json")
    analysis_payload = json.loads(analysis_path.read_text(encoding="utf-8")) if analysis_path.exists() else {
        "schema_version": 1, "figures": {},
    }
    analysis_payload["figures"][row["candidate_id"]] = synthesis
    analysis_path.write_text(_json(analysis_payload) + "\n", encoding="utf-8")
    synthesis = {key: value for key, value in synthesis.items() if key != "analysis_parts"} | {
        "analysis_artifact": analysis_path.name,
    }
    lookup = {
        "route": route, "attempts": attempts, "source_file": row["source_file"],
        "source_sha256": row["source_sha256"], "source_revision_id": row["source_revision_id"],
        "section": reference["description_section"], "omitted_records": omitted,
        "role": "retrieved_context_only", "rule_id": "local-pixel-topology-v1",
        "association_status": "script_local_ocr_and_geometry",
        "records": [
            {**{key: item[key] for key in ("record_id", "kind", "association")},
             "spans": [{key: span[key] for key in ("page", "start", "end")} | {
                 "text_sha256": _sha256_bytes(span["text"].encode("utf-8")),
             } for span in item["spans"]]}
            for item in records
        ],
    }
    source_context = "\n\n".join(
        item["record_id"] + " (" + item["association"] + ")\n"
        + "\n".join(f"PDF page {span['page']}, characters {span['start']}:{span['end']}:\n{span['text']}"
                    for span in item["spans"])
        for item in records
    )
    if synthesis and synthesis.get("contextual_support"):
        from retrieval.source_context import retrieve_page_evidence

        cited_context = []
        for span in synthesis["contextual_support"]:
            cached = retrieve_page_evidence(
                _figure_retrieval_database(repo_root, workbook_path), row["source_file"],
                row["source_sha256"], span["page"],
            )
            text = cached["text"][span["start"]:span["end"]]
            cited_context.append(
                f"{span['record_id']}, PDF page {span['page']}, characters {span['start']}:{span['end']}:\n"
                + text + "\nFigure correspondence: " + span["correspondence"]
            )
        source_context = "\n\n".join(cited_context)
    if synthesis and synthesis.get("math_algorithm", {}).get("io_correspondence"):
        from retrieval.source_context import retrieve_page_evidence

        cited_pages, io_context = {}, []
        for binding in synthesis["math_algorithm"]["io_correspondence"]:
            parameter_span = binding.get("parameter_evidence")
            if parameter_span:
                cached_parameter = retrieve_page_evidence(
                    _figure_retrieval_database(repo_root, workbook_path), row["source_file"],
                    row["source_sha256"], parameter_span["page"],
                )["text"]
                io_context.append(
                    f"Width parameter, PDF page {parameter_span['page']}:\n"
                    + cached_parameter[parameter_span["start"]:parameter_span["end"]]
                )
            span = binding["row_span"]
            if span["page"] not in cited_pages:
                cited_pages[span["page"]] = retrieve_page_evidence(
                    _figure_retrieval_database(repo_root, workbook_path), row["source_file"],
                    row["source_sha256"], span["page"],
                )["text"]
            io_context.append(
                f"PDF page {span['page']}, characters {span['start']}:{span['end']}:\n"
                + cited_pages[span["page"]][span["start"]:span["end"]]
                + "\nFormula correspondence: " + binding["meaning"]
            )
        source_context = "\n\n".join(io_context)
    if len(source_context) > 32767 or len(prose) > 32767:
        lookup["not_filled_reason"] = "Source context/prose exceeds Excel's cell limit; no evidence was silently truncated."
        prose = ""
    evidence["rag_description_lookup"] = lookup
    if legacy_machine:
        evidence.pop("descriptive_synthesis", None)
    fields = {}
    if prose:
        evidence["descriptive_synthesis"] = synthesis
        fields.update(
            machine_proposal_statement=prose, candidate_statement=prose,
            source_section=reference["description_section"], source_context=source_context,
            interpretation_coverage=row["interpretation_coverage"] + ";figure_bound_panel_interpretation",
        )
        if synthesis.get("math_algorithm", {}).get("io_correspondence"):
            fields["unresolved_portions"] = row["unresolved_portions"].replace(
                "Equation interpretation adapter is not implemented or checked.", "",
            ).strip()
    elif legacy_machine:
        statement = f'The source presents "{title}". Figure-specific interpretation remains NOT_CHECKED.'
        fields.update(machine_proposal_statement=statement, candidate_statement=statement,
                      source_context=source_context, source_section=reference["description_section"])
    serialized = _json(evidence)
    if len(serialized) > 32767:
        raise ValueError("RAG figure evidence exceeds Excel's cell limit: " + row["candidate_id"])
    fields.update(evidence_text=serialized, evidence_sha256=_sha256_bytes(serialized.encode("utf-8")))
    fields["description_rationale"] = _description_rationale(dict(row, **fields))
    return fields


def _cross_figure_replication_errors(rows: list[dict[str, str]]) -> list[str]:
    paragraphs: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        if row["record_state"] != "active" or row["content_class"] != "Description":
            continue
        method = json.loads(row["evidence_text"]).get("descriptive_synthesis", {}).get("method")
        if method not in {FIGURE_DESCRIPTION_RULE, "shared_RAG_contextual_semantic_composition_v1"}:
            continue
        for paragraph in row["machine_proposal_statement"].split("\n\n"):
            key = " ".join(paragraph.casefold().split())
            if key:
                paragraphs[key].append(row)
    errors = []
    for members in paragraphs.values():
        identities = {(row["source_file"], row["source_sha256"], row["figure_id"]) for row in members}
        if len(identities) > 1:
            errors.append("replicated descriptive claim across distinct figures: " + ", ".join(
                sorted({row["candidate_id"] for row in members}),
            ))
    return list(dict.fromkeys(errors))


def crosscheck_figure_review(repo_root: Path, workbook_path: Path) -> dict:
    from retrieval.source_context import retrieve_source_context

    rows = _read_review_rows(workbook_path)
    bound_interpretations = _load_bound_figure_interpretations(workbook_path) if any(
        json.loads(row["evidence_text"]).get("descriptive_synthesis", {}).get("method") == FIGURE_DESCRIPTION_RULE
        for row in rows if row["record_state"] == "active"
    ) else {}
    contexts, errors, checked = {}, [], 0
    for entry in _load_caption_exclusions(workbook_path):
        proof = verify_reference_only_caption(
            repo_root, workbook_path, entry["original_row"], entry["page_reviews"],
        )
        if proof["diagram_caption"] != entry["diagram_caption"]:
            errors.append("Caption exclusion no longer matches its separately captioned diagram.")
        if any(_caption_exclusion_key(row) == _caption_exclusion_key(entry["original_row"]) for row in rows):
            errors.append("A proven reference-only caption was reintroduced into the review workbook.")
    for row in rows:
        if row["record_state"] != "active":
            continue
        evidence = json.loads(row["evidence_text"])
        synthesis = evidence.get("descriptive_synthesis", {})
        if row["content_class"] == "Description" and FIGURE_PUBLICATION_POLICY == "image_only":
            assessment = _image_only_assessment(repo_root, workbook_path, row)
            if assessment["status"] != "VERIFIED":
                errors.append(row["candidate_id"] + ": " + assessment["gap"])
            if row["candidate_statement"] != str(evidence["caption"]) or row["machine_proposal_statement"] != str(evidence["caption"]):
                errors.append(row["candidate_id"] + ": image-only U/V must contain only the source caption")
            continue
        if synthesis.get("method") == "source-phase-inventory-v1":
            expected_fields, expected_analysis = _phase_inventory_update(repo_root, workbook_path, row)
            override = evidence.get("review_text_override")
            generated = override.get("generated_statement") if override else row["machine_proposal_statement"]
            if (generated != expected_fields["machine_proposal_statement"]
                or synthesis["analysis_sha256"] != _fingerprint(expected_analysis)
                or synthesis["phase_inventory_analysis"] != expected_analysis):
                errors.append(row["candidate_id"] + ": source-scoped phase inventory/prose mismatch")
        if synthesis.get("method") == "local-pixel-topology-v1":
            expected_prose, expected_synthesis = analyze_cached_figure(repo_root, workbook_path, row)
            if synthesis.get("analysis_artifact"):
                artifact = workbook_path.with_name(synthesis["analysis_artifact"])
                if artifact.name != "figure_deterministic_analysis.json":
                    raise ValueError("Unexpected deterministic analysis artifact path.")
                full = json.loads(artifact.read_text(encoding="utf-8"))["figures"].get(row["candidate_id"])
                if full != expected_synthesis:
                    errors.append(row["candidate_id"] + ": cached-pixel analysis artifact mismatch")
                expected_synthesis = {
                    key: value for key, value in expected_synthesis.items() if key != "analysis_parts"
                } | {"analysis_artifact": artifact.name}
            override = evidence.get("review_text_override")
            generated = override.get("generated_statement") if override else row["machine_proposal_statement"]
            if synthesis != expected_synthesis or generated != expected_prose:
                errors.append(row["candidate_id"] + ": deterministic pixel/text provenance mismatch")
        if synthesis.get("method") == "shared_RAG_contextual_semantic_composition_v1":
            errors.append(row["candidate_id"] + ": paragraph-context claims have no figure-specific admission")
        if synthesis.get("method") == FIGURE_DESCRIPTION_RULE:
            proposal = bound_interpretations.get(row["figure_id"])
            if proposal is None:
                errors.append(row["candidate_id"] + ": missing figure-bound interpretation proposal")
            else:
                expected_prose, expected_synthesis = _compose_bound_figure_description(
                    repo_root, workbook_path, row, proposal,
                )
                override = evidence.get("review_text_override")
                generated = override.get("generated_statement") if override else row["machine_proposal_statement"]
                if synthesis != expected_synthesis or generated != expected_prose:
                    errors.append(row["candidate_id"] + ": figure-specific observation/prose belonging mismatch")
                if override and (
                    override.get("candidate_id") != row["candidate_id"]
                    or override.get("origin") != "human_column_U"
                    or override.get("reviewed_text_sha256") != _sha256_bytes(row["machine_proposal_statement"].encode("utf-8"))
                    or row["candidate_statement"] != row["machine_proposal_statement"]
                ):
                    errors.append(row["candidate_id"] + ": unsynchronized reviewer-authored text override")
                if any(unit["figure_id"] != row["figure_id"] for unit in synthesis.get("units", [])):
                    errors.append(row["candidate_id"] + ": semantic unit belongs to another figure")
        lookup = evidence.get("rag_description_lookup")
        if not lookup:
            continue
        if _sha256_bytes(row["evidence_text"].encode("utf-8")) != row["evidence_sha256"]:
            errors.append(row["candidate_id"] + ": changed evidence fingerprint")
        key = (row["source_file"], row["source_sha256"])
        if key not in contexts:
            contexts[key] = retrieve_source_context(repo_root, key[0], source_sha256=key[1])
        context = contexts[key]
        if context["status"] != "INDEXED" or not context["source_revision_check"].startswith("SHA-256 matches"):
            errors.append(row["candidate_id"] + ": source revision not verified")
            continue
        if any(lookup[name] != row[name] for name in ("source_file", "source_sha256", "source_revision_id")):
            errors.append(row["candidate_id"] + ": lookup source/revision mismatch")
        stages = [attempt["stage"] for attempt in lookup["attempts"]]
        if not stages or stages[0] != "exact_lexical" or (
            lookup["route"] == "contextual_semantic"
            and stages != ["exact_lexical", "normalized_lexical", "contextual_semantic"]
        ):
            errors.append(row["candidate_id"] + ": RAG fallback stages were bypassed")
        records = []
        for item in lookup["records"]:
            spans = []
            for span in item["spans"]:
                page, start, end = span["page"], span["start"], span["end"]
                if not 1 <= page <= len(context["page_texts"]) or not 0 <= start < end <= len(context["page_texts"][page - 1]):
                    errors.append(row["candidate_id"] + ": invalid RAG source span")
                    continue
                text = context["page_texts"][page - 1][start:end]
                if _sha256_bytes(text.encode("utf-8")) != span["text_sha256"]:
                    errors.append(row["candidate_id"] + ": RAG source text changed")
                spans.append({"page": page, "start": start, "end": end, "text": text,
                              "at_page_end": end == len(context["page_texts"][page - 1])})
            records.append(dict(item, spans=spans))
        record_ids = {item["record_id"] for item in records}
        if len(record_ids) != len(records):
            errors.append(row["candidate_id"] + ": duplicate source support identity")
        for attempt in lookup["attempts"]:
            if set(attempt["matched_record_ids"]) - record_ids:
                errors.append(row["candidate_id"] + ": query cites unknown source support")
        if lookup["route"] in {"exact_lexical", "normalized_lexical"}:
            selected = set(lookup["attempts"][-1]["matched_record_ids"])
            selected_prose, _, selected_omissions = _compose_figure_source_records(
                [item for item in records if item["record_id"] in selected],
            )
            expected_stages = ["exact_lexical"] if lookup["route"] == "exact_lexical" else [
                "exact_lexical", "normalized_lexical",
            ]
            if stages != expected_stages or selected != record_ids or not selected_prose or selected_omissions:
                errors.append(row["candidate_id"] + ": insufficient lexical support bypassed RAG fallback")
        synthesis = evidence.get("descriptive_synthesis", {})
        if synthesis.get("method") == FIGURE_DESCRIPTION_RULE and (
            lookup.get("rule_id") != FIGURE_DESCRIPTION_RULE or lookup.get("role") != "retrieved_context_only"
        ):
            errors.append(row["candidate_id"] + ": top-down figure admission policy was bypassed")
        checked += 1
    errors.extend(_cross_figure_replication_errors(rows))
    gaps = _interpretation_findings(rows)
    quality_review = [
        _figure_description_quality(row) for row in rows
        if row["record_state"] == "active" and row["content_class"] == "Description"
    ]
    from review_audit_report import report_path_for

    report_path = report_path_for(workbook_path)
    if report_path.is_file():
        try:
            workbook = load_workbook(report_path, read_only=True, data_only=True)
            try:
                reported = {
                    str(values[0]) for values in workbook[FIGURE_GAPS].iter_rows(min_row=2, values_only=True)
                    if values[4] in {"PARTIAL", "NOT_CHECKED"}
                } if FIGURE_GAPS in workbook.sheetnames else set()
            finally:
                workbook.close()
        except (OSError, ValueError, KeyError, zipfile.BadZipFile,
                IllegalCharacterError, InvalidFileException) as exc:
            print(f"[WARN] Figure interpretation audit report could not be read; review continues: {exc}")
            reported = set()
    else:
        reported = set()
    missing = {issue["affected_records"][0] for issue in gaps} - reported
    return {
        "status": "PASS" if not errors else "FAIL", "errors": errors,
        "figures_checked": sum(row["record_state"] == "active" and row["content_class"] == "Description" for row in rows),
        "active_candidates_checked": sum(row["record_state"] == "active" for row in rows),
        "RAG_descriptions_checked": checked, "interpretation_gap_count": len(gaps),
        "rule_id": FIGURE_DESCRIPTION_RULE, "cross_figure_replication_checked": True,
        "figure_specific_belonging_checked": True,
        "reviewer_authored_overrides": sum(
            bool(json.loads(row["evidence_text"]).get("review_text_override"))
            for row in rows if row["record_state"] == "active"
        ),
        "description_quality_checked": len(quality_review),
        "description_quality_review": quality_review,
        "interpretation_findings": gaps, "interpretation_gaps_unreported": sorted(missing),
        "audit_report": str(report_path) if report_path.is_file() else "",
        "pdf_files_read": False, "approvals_granted": 0,
    }


def compile_first_figure_draft(
    repo_root: Path, workbook_path: Path, user_id: str, *, propose_reuse_ids: tuple[str, ...] = (),
) -> dict[str, object]:
    repo_root, workbook_path = repo_root.resolve(), workbook_path.resolve()
    user_id = user_id.strip()
    if not user_id:
        raise ValueError("An explicit user ID is required for draft compilation.")
    if repo_root not in workbook_path.parents:
        raise ValueError("The draft workbook must be inside the selected project.")
    if (
        repo_root / "artifacts" / "validation" not in workbook_path.parents
        and not (repo_root / "config" / "validation_mode.json").is_file()
    ):
        raise ValueError("First draft compilation is limited to the isolated pilot or validation workflow.")
    if workbook_path.with_name("~$" + workbook_path.name).exists():
        raise ValueError("Save and close the figure review workbook before compiling a draft.")
    rows = _read_review_rows(workbook_path)
    bound_interpretations = {}
    if not rows:
        raise ValueError("The workbook has no Figure Requirements Review rows.")
    baseline_hash = _sha256_file(workbook_path)
    active = [dict(row) for row in rows if row["record_state"] == "active"]
    references = {
        record["candidate_id"]: record for record in collect_figure_mapping_references(
            repo_root, workbook_path, rows,
        )
    }
    if set(propose_reuse_ids) - {row["candidate_id"] for row in rows if row["record_state"] == "active"}:
        raise ValueError("Additional reuse was requested for an unknown active figure.")
    if propose_reuse_ids:
        references.update({
            record["candidate_id"]: record for record in collect_figure_mapping_references(
                repo_root, workbook_path,
                [row for row in rows if row["candidate_id"] in propose_reuse_ids],
                include_reviewed=True,
            )
        })
    history_path = workbook_path.with_name("figure_draft_history.jsonl")
    previous_values: dict[str, dict[str, str]] = defaultdict(dict)
    if history_path.exists():
        for line in history_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                event = json.loads(line)
                previous_values[event["candidate_id"]].update(event["proposed_values"])
    scope_fields = [
        f"{scope}_scope_{suffix}" for scope in ("figure", "requirement") for suffix in ("level", "node", "path")
    ] + ["approved_classification", "mapping_rationale"]
    refinable = {
        row["candidate_id"] for row in rows
        if row["mapping_review_decision"] == "pending_review" and not row["mapping_approval_fingerprint"]
        and row["mapping_rationale"].startswith("PENDING proposal (broad RAG review context only)")
        and all(previous_values[row["candidate_id"]].get(field) == row[field] for field in scope_fields)
        and references.get(row["candidate_id"], {}).get("scope_proposal", {}).get("status") == "pending_user_review"
        and references[row["candidate_id"]]["scope_proposal"].get("proposal_precision") != "hierarchy_only"
    }
    proposals = {row["candidate_id"]: row for row in active}
    for identity, reference in references.items():
        proposal = proposals[identity]
        hint = reference.get("scope_proposal", {})
        if (
            not proposal["requirement_scope_node"] or identity in refinable
        ) and hint.get("status") == "pending_user_review":
            _apply_scope_proposal(proposal, hint)
    updates: dict[str, dict[str, str]] = {}
    events = []
    skipped = 0
    unresolved = []
    review_findings = []
    for row in rows:
        if row["record_state"] != "active":
            continue
        if (
            row["mapping_review_decision"] != "pending_review"
            or row["translation_review_decision"] not in {"pending_review", "approved", "reassigned"}
            or row["mapping_approval_fingerprint"]
        ):
            skipped += 1
            continue
        fields: dict[str, str] = {}
        previous = previous_values[row["candidate_id"]]

        def propose(field: str, value: str, *, placeholder: str = "", replace_generated: bool = False) -> None:
            current = row[field]
            if field in previous and current != previous[field]:
                return
            if value and current != value and (
                current in {"", placeholder} or (replace_generated and previous.get(field) == current)
            ):
                fields[field] = value

        if all(field not in previous or row[field] == previous[field]
               for field in ("candidate_statement", "machine_proposal_statement")):
            fields.update(_propose_rag_figure_description(
                repo_root, row, references.get(row["candidate_id"], {}),
                workbook_path=workbook_path, bound_interpretations=bound_interpretations,
            ))
        human_rationale = bool(row["mapping_rationale"] and not row["mapping_rationale"].startswith("PENDING proposal"))
        untouched_choice = not (
            row["reviewer_notes"] or row["translation_reviewer"] or row["mapping_reviewer"] or human_rationale
        ) and row["translation_review_decision"] == "pending_review" and not row["translation_approval_fingerprint"]
        if untouched_choice:
            propose("content_class", "Description")
            if fields.get("content_class", row["content_class"]) == "Description":
                propose("proposal_kind", "additional_evidence", placeholder="unresolved_correspondence")
        proposed = proposals[row["candidate_id"]]
        refining = row["candidate_id"] in refinable
        if proposed["mapping_rationale"].startswith("PENDING proposal") and not human_rationale:
            for scope in ("figure", "requirement"):
                if refining or row[f"{scope}_scope_node"] in {"", proposed[f"{scope}_scope_node"]}:
                    for suffix in ("level", "node", "path"):
                        field = f"{scope}_scope_{suffix}"
                        propose(field, proposed[field], placeholder="unresolved" if suffix == "level" else "",
                                replace_generated=refining)
            if refining or row["requirement_scope_node"] in {"", proposed["requirement_scope_node"]}:
                propose("approved_classification", proposed["approved_classification"], replace_generated=refining)
                propose("mapping_rationale", proposed["mapping_rationale"], replace_generated=refining)
        for scope in ("figure", "requirement"):
            node = fields.get(f"{scope}_scope_node", row[f"{scope}_scope_node"])
            if node:
                propose(f"{scope}_scope_path", node)
                propose(f"{scope}_scope_level", _scope_level(node), placeholder="unresolved")
        node = fields.get("requirement_scope_node", row["requirement_scope_node"])
        if node:
            reference = references.get(row["candidate_id"], {})
            domain = reference.get("reviewed_node_classifications", {}).get(node, "")
            if node in LEVEL_CHOICES:
                domain = node
            propose("approved_classification", domain)
        if node and fields.get("proposal_kind", row["proposal_kind"]) == "additional_evidence":
            propose("reuse_documents", LEVEL_CHOICES.get(node, "IPOS"), replace_generated=refining)
            propose("reuse_role", "context")
        if row["translation_review_decision"] == "pending_review":
            propose("translation_reviewer", user_id)
        propose("mapping_reviewer", row["translation_reviewer"] or fields.get("translation_reviewer", user_id))
        if not node:
            unresolved.append({
                "candidate_id": row["candidate_id"], "figure": row["review_caption"] or row["figure_label"],
                "reason": "No unique source-bound governed mapping is available; scope remains unresolved.",
            })
        if row["candidate_id"] in references:
            reference = str(references[row["candidate_id"]]["reference_text"])
            reviewed_row = dict(row, **fields)
            required_fields = [
                "approved_classification", "figure_scope_node", "requirement_scope_node",
                "mapping_rationale", "translation_reviewer",
            ]
            if reviewed_row["proposal_kind"] == "additional_evidence":
                required_fields.extend(("reuse_documents", "reuse_role"))
            if reviewed_row["proposal_kind"] == "proposed_revision":
                required_fields.append("matched_canonical_id")
            missing = [field for field in required_fields if not reviewed_row[field]]
            if reviewed_row["proposal_kind"] == "unresolved_correspondence":
                missing.append("proposal_kind: resolve correspondence")
            source_interpretation = (
                "partial/requires review"
                if json.loads(reviewed_row["evidence_text"]).get("descriptive_synthesis")
                else "NOT_CHECKED"
            )
            note = (
                "Missing/requires user decision: " + ", ".join(missing) + "."
                if missing else "Draft fields are prepared; explicit user approval is still required."
            )
            reference += "\n\nDRAFT REVIEW: " + note + " Descriptive interpretation: " + source_interpretation + "."
            review_findings.append({
                "candidate_id": row["candidate_id"], "figure": row["review_caption"],
                "scope_node": reviewed_row["requirement_scope_node"],
                "classification": reviewed_row["approved_classification"],
                "missing_fields": missing, "description_interpretation": source_interpretation,
                "approval_granted": False,
            })
            if (
                row["mapping_reference"] in {"", previous.get("mapping_reference", "")}
                and row["mapping_reference"] != reference
            ):
                fields["mapping_reference"] = reference
        if fields:
            updates[row["candidate_id"]] = fields
            events.append({
                "event": "first_draft_compiled", "candidate_id": row["candidate_id"],
                "prepared_by": user_id, "at": _now(), "source_sha256": row["source_sha256"],
                "evidence_sha256": row["evidence_sha256"],
                "previous_values": {field: row[field] for field in fields},
                "proposed_values": fields, "approval_granted": False,
            })
    for row in rows:
        if row["candidate_id"] not in propose_reuse_ids:
            continue
        if row["content_class"] != "Description" or row["proposal_kind"] != "additional_evidence":
            raise ValueError("Additional reuse requires a Description/additional_evidence record.")
        hint = references.get(row["candidate_id"], {}).get("scope_proposal", {})
        if hint.get("status") != "pending_user_review":
            raise ValueError("The indexed source does not establish a unique additional reuse proposal.")
        document = LEVEL_CHOICES.get(hint["node"])
        if not document:
            raise ValueError("Block/IPOS reuse needs an explicitly reviewed concrete destination block.")
        previous_documents = row["reuse_documents"] or LEVEL_CHOICES.get(row["requirement_scope_node"], "")
        documents = [value for value in re.split(r"[,;\s]+", previous_documents) if value]
        if document in documents:
            continue
        fields = updates.setdefault(row["candidate_id"], {})
        fields["reuse_documents"] = ",".join([*documents, document])
        fields.update(
            mapping_review_decision="pending_review", mapping_approval_fingerprint="",
            mapping_reviewed_at="",
        )
        if row["mapping_review_decision"] != "pending_review":
            skipped = max(0, skipped - 1)
        for scope in ("figure", "requirement"):
            if not row[f"{scope}_scope_path"] and row[f"{scope}_scope_node"]:
                fields[f"{scope}_scope_path"] = row[f"{scope}_scope_node"]
        if not row["mapping_rationale"]:
            fields["mapping_rationale"] = (
                "PENDING additional reuse proposal from " + hint["basis"]
                + ". Existing scope remains " + row["requirement_scope_node"]
                + "; document reuse does not change ownership."
            )
        fields["mapping_reference"] = str(references[row["candidate_id"]]["reference_text"])
        review_findings.append({
            "candidate_id": row["candidate_id"], "figure": row["review_caption"],
            "scope_node": row["requirement_scope_node"],
            "classification": row["approved_classification"], "missing_fields": [],
            "description_interpretation": "partial/requires review",
            "approval_granted": False, "mapping_reapproval_reason": "Additional document reuse proposed explicitly by user.",
        })
        events.append({
            "event": "additional_reuse_proposed_mapping_approval_invalidated",
            "candidate_id": row["candidate_id"], "prepared_by": user_id, "at": _now(),
            "source_sha256": row["source_sha256"], "evidence_sha256": row["evidence_sha256"],
            "previous_values": {field: row[field] for field in fields},
            "proposed_values": dict(fields), "approval_granted": False,
        })
    proposed_rows = [dict(row, **updates.get(row["candidate_id"], {})) for row in rows]
    duplication_errors = _cross_figure_replication_errors(proposed_rows)
    if duplication_errors:
        raise ValueError("Figure descriptions were replicated before write: " + "; ".join(duplication_errors))
    from review_audit_report import report_has_sheet

    needs_gap_refresh = not report_has_sheet(workbook_path, FIGURE_GAPS)
    backup = None
    if updates or needs_gap_refresh:
        if _sha256_file(workbook_path) != baseline_hash:
            raise ValueError("The workbook changed during draft compilation; save/close and retry.")
        backup_dir = workbook_path.parent / "draft_backups"
        backup_dir.mkdir(exist_ok=True)
        backup = backup_dir / f"{workbook_path.stem}_before_draft_{baseline_hash[:16]}.xlsx"
        if not backup.exists():
            shutil.copy2(workbook_path, backup)
        _write_review_sheet(workbook_path, active, draft_updates=updates)
        with history_path.open("a", encoding="utf-8", newline="\n") as handle:
            for event in events:
                handle.write(_json(event) + "\n")
    crosscheck = crosscheck_figure_review(repo_root, workbook_path)
    workbook_path.with_name("figure_draft_crosscheck.json").write_text(
        json.dumps(crosscheck, indent=2, ensure_ascii=True) + "\n", encoding="utf-8",
    )
    workbook_path.with_name("figure_description_quality.json").write_text(
        json.dumps({
            "schema_version": 1, "rule_id": FIGURE_DESCRIPTION_RULE,
            "description_style": FIGURE_DESCRIPTION_STYLE,
            "records": crosscheck["description_quality_review"],
            "interpretation_gap_count": crosscheck["interpretation_gap_count"],
            "authority": "Derived review findings only; no approval or implementation-readiness claim",
        }, indent=2, ensure_ascii=True) + "\n", encoding="utf-8",
    )
    if crosscheck["errors"]:
        raise ValueError("Figure draft crosscheck failed: " + "; ".join(crosscheck["errors"]))
    result = {
        "status": "pending_user_review", "prepared_by": user_id,
        "workbook": str(workbook_path), "updated_rows": len(updates),
        "updated_cells": sum(len(values) for values in updates.values()),
        "preserved_reviewed_rows": skipped,
        "preserved_requirement_candidates": sum(
            row["record_state"] == "active" and row["content_class"] == "Requirement" for row in rows
        ),
        "unresolved": unresolved, "approvals_granted": 0,
        "backup": str(backup) if backup else None,
        "mapping_references": len(references),
        "pending_review_findings": review_findings,
        "description_rewrites": sum("candidate_statement" in fields for fields in updates.values()),
        "RAG_query_routes": dict(Counter(
            json.loads(fields["evidence_text"])["rag_description_lookup"]["route"]
            for fields in updates.values() if "evidence_text" in fields
        )),
        "figure_bound_descriptions": sum(
            json.loads(row["evidence_text"]).get("descriptive_synthesis", {}).get("method") == FIGURE_DESCRIPTION_RULE
            for row in proposed_rows if row["record_state"] == "active"
        ),
        "interpretation_crosscheck": {
            key: value for key, value in crosscheck.items()
            if key not in {"interpretation_findings", "description_quality_review"}
        },
    }
    workbook_path.with_name("figure_mapping_references.json").write_text(
        json.dumps({"schema_version": 1, "method": "deterministic_RAG_and_governed_mapping_lookup",
                    "scope_assignment_changed": False, "pdf_files_read": False,
                    "records": list(references.values())},
                   indent=2, ensure_ascii=True) + "\n", encoding="utf-8",
    )
    workbook_path.with_name("figure_draft_summary.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=True) + "\n", encoding="utf-8",
    )
    return result


def inspect_saved_figure_review(workbook_path: Path) -> dict:
    """Inspect saved approval state without changing decisions or rebuilding evidence."""
    rows = _read_review_rows(workbook_path)
    if not rows:
        return {"has_figure_review": False, "needs_validation": False,
                "active_review_count": 0, "validated_approval_count": 0, "invalid_approvals": []}
    workbook = load_workbook(workbook_path, read_only=True, data_only=False)
    try:
        catalogue = set(_review_catalogue(workbook))
        baseline = {}
        if FIGURE_BASELINE in workbook.sheetnames:
            values = workbook[FIGURE_BASELINE].iter_rows(values_only=True)
            headers = next(values)
            baseline = {str(values[0]): dict(zip(headers, values)) for values in values if values[0]}
    finally:
        workbook.close()
    needs_validation, validated, invalid, active = False, 0, [], 0
    for row in rows:
        if row["record_state"] != "active":
            continue
        active += 1
        previous = baseline.get(row["candidate_id"])
        changed = previous is None or any(
            row[field] != str(previous.get(field) or "").strip() for field in REVIEW_FIELDS
        )
        errors = _row_review_errors(row, catalogue)
        unbound = any(error["issue_type"] in {
            "stale_translation_approval", "stale_mapping_approval",
        } for error in errors)
        needs_validation = needs_validation or changed or unbound
        selected = any(row[field] in {"approved", "reassigned"}
                       for field in ("translation_review_decision", "mapping_review_decision"))
        complete = all(row[field] in {"approved", "reassigned"}
                       for field in ("translation_review_decision", "mapping_review_decision"))
        if complete and not errors and not changed and previous.get("validated_row_approval") is True:
            validated += 1
        elif selected and (errors or changed):
            invalid.append({
                "candidate_id": row["candidate_id"], "figure": row["review_caption"],
                "errors": [error["explanation"] for error in errors]
                + (["Saved review changes have not been validated."] if changed else []),
            })
    return {"has_figure_review": True, "needs_validation": needs_validation,
            "active_review_count": active, "validated_approval_count": validated, "invalid_approvals": invalid}


def refresh_saved_figure_review(repo_root: Path, workbook_path: Path) -> dict[str, object]:
    from retrieval.source_context import retrieve_source_context

    rows = [row for row in _read_review_rows(workbook_path) if row["record_state"] == "active"]
    format_path = workbook_path.parent / "figure_format_review.json"
    formats = None
    if format_path.exists():
        reviewed = json.loads(format_path.read_text(encoding="utf-8"))
        for relative, digest in reviewed["source_sha256"].items():
            cached = retrieve_source_context(
                repo_root, relative, database_path=_figure_retrieval_database(repo_root, workbook_path),
                source_sha256=digest,
            )
            if cached["status"] != "INDEXED" or not cached["source_revision_check"].startswith("SHA-256 matches"):
                raise ValueError("The reviewed source revision is not fully cached in RAG; run source-cache ingestion first.")
        formats = reviewed["formats"]
    _write_review_sheet(workbook_path, rows, formats, preserve_saved_choices=True)
    result = prepare_descriptive_reuse(repo_root, workbook_path)
    result["approval_status"] = inspect_saved_figure_review(workbook_path)
    return result


def create_graphical_ingestion_package(
    repo_root: Path,
    package_dir: Path,
    source: SourcePDF,
    approved_rows: list[dict[str, str]],
) -> Path:
    if not approved_rows:
        raise ValueError("Cannot create an empty graphical-evidence ingestion package.")
    source_hash = _sha256_file(source.path)
    if any(row["source_sha256"] != source_hash for row in approved_rows):
        raise ValueError("Approved candidates refer to a different source PDF revision.")
    package_dir.mkdir(parents=True, exist_ok=False)
    extract_dir = package_dir / "ocr_extracts"
    extract_dir.mkdir()
    pdf_copy = package_dir / "source_evidence.pdf"
    shutil.copy2(source.path, pdf_copy)
    document = pymupdf.open(source.path)
    try:
        page_texts = [page.get_text("text", sort=True) for page in document]
    finally:
        document.close()
    normalized_rows = []
    review_rows = []
    for row in approved_rows:
        if row["source_req_id"]:
            raise ValueError("Figure candidate must not be written as an authored source_req_id.")
        page_no = int(row["page"])
        if page_no < 1 or page_no > len(page_texts):
            raise ValueError(f"Approved candidate has an invalid source page: {row['candidate_id']}")
        if row["proposal_kind"] == "proposed_revision" and not row["matched_canonical_id"]:
            raise ValueError("A proposed revision requires an explicit canonical target.")
        staged = {
            "staged_id": row["candidate_id"],
            "source_req_id": "",
            "requirement_statement": row["candidate_statement"],
            "source_spec": source.source_name,
            "source_revision": source.source_revision_id or source_hash,
            "source_page": str(page_no),
            "source_chunk_id": f"{row['figure_id']}:{row['candidate_id']}",
            "req_class": "refines" if row["proposal_kind"] == "proposed_revision" else "new",
            "classification": row["approved_classification"],
            "review_decision": "approved",
            "reuse_documents": row.get("reuse_documents", ""),
            "reuse_role": row.get("reuse_role", "context"),
            "content_class": row["content_class"],
            "figure_scope_level": row["figure_scope_level"],
            "figure_scope_node": row["figure_scope_node"],
            "figure_scope_path": row["figure_scope_path"],
            "requirement_scope_level": row["requirement_scope_level"],
            "requirement_scope_node": row["requirement_scope_node"],
            "requirement_scope_path": row["requirement_scope_path"],
            "translation_review_decision": row["translation_review_decision"],
            "translation_reviewer": row["translation_reviewer"],
            "translation_reviewed_at": row["translation_reviewed_at"],
            "translation_approval_fingerprint": row["translation_approval_fingerprint"],
            "mapping_review_decision": row["mapping_review_decision"],
            "mapping_reviewer": row["mapping_reviewer"],
            "mapping_reviewed_at": row["mapping_reviewed_at"],
            "mapping_approval_fingerprint": row["mapping_approval_fingerprint"],
            "reviewer_notes": row["reviewer_notes"],
            "figure_id": row["figure_id"],
            "source_sha256": source_hash,
            "evidence_sha256": row["evidence_sha256"],
            "proposal_kind": row["proposal_kind"],
            "matched_canonical_id": row["matched_canonical_id"],
            "mapping_target_node": row["requirement_scope_node"],
            "mapping_target_path": row["requirement_scope_path"],
            "mapping_rationale": row["mapping_rationale"],
        }
        normalized_rows.append(staged)
        review_rows.append(dict(staged))
    if len({row["requirement_statement"] for row in normalized_rows}) != len(normalized_rows):
        raise ValueError("Duplicate approved candidate statements must be resolved before canonical staging.")
    fields = list(normalized_rows[0])
    for filename, rows, columns in (
        ("normalized_requirements.csv", normalized_rows, fields),
        ("comparison_results.csv", review_rows, fields),
        ("raw_ocr_pages.csv", [
            {"source_spec": source.source_name, "page": str(index), "text": text}
            for index, text in enumerate(page_texts, start=1)
        ], ["source_spec", "page", "text"]),
        ("ocr_index.csv", [
            {
                "source_file": str(source.path), "page": str(index),
                "text_file": str(extract_dir / f"{source.path.stem}_p{index:03d}.txt"),
                "status": "native-pdf-text",
            }
            for index in range(1, len(page_texts) + 1)
        ], ["source_file", "page", "text_file", "status"]),
    ):
        with (package_dir / filename).open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
    for index, text in enumerate(page_texts, start=1):
        (extract_dir / f"{source.path.stem}_p{index:03d}.txt").write_text(text + "\n", encoding="utf-8")
    context = json.loads((repo_root / "config" / "project_context.json").read_text(encoding="utf-8"))
    ingestion_id = "figure_" + _fingerprint({
        "source_sha256": source_hash,
        "candidate_ids": sorted(row["candidate_id"] for row in approved_rows),
    })[:20]
    metadata = {
        "ingestion_mode": "graphical_evidence",
        "ingestion_id": ingestion_id,
        "source_spec": source.source_name,
        "source_kind": source.source_kind,
        "source_scope": "",
        "target_scope": "",
        "source_revision": source.source_revision_id or source_hash,
        "source_revision_date": "",
        "source_pdf_sha256": source_hash,
        "source_pdf_copy": pdf_copy.name,
        "project_id": str(context.get("project_name") or ""),
        "figure_candidate_ids": sorted(row["candidate_id"] for row in approved_rows),
    }
    (package_dir / "source_metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=True, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return package_dir


def merge_approved_pilot_candidates(
    repo_root: Path,
    output_dir: Path,
    reviewer: str,
) -> list[dict[str, object]]:
    if not reviewer.strip():
        raise ValueError("An explicit reviewer is required for the pilot merge.")
    workbook_path = output_dir / "architecture_mapping_preview_pilot.xlsx"
    eligible = approved_merge_candidates(workbook_path, repo_root)
    if not eligible:
        return []
    canonical_root = output_dir / "canonical_pilot"
    database_path = canonical_root / "data" / "canonical" / "canonical_store.sqlite"
    if not database_path.exists():
        database_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(repo_root / "data" / "canonical" / "canonical_store.sqlite", database_path)
        (canonical_root / "config").mkdir(parents=True, exist_ok=True)
        shutil.copy2(repo_root / "config" / "project_context.json", canonical_root / "config" / "project_context.json")
    sources = discover_project_pdfs(repo_root)
    sources_by_hash = {_sha256_file(source.path): source for source in sources}
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in eligible:
        grouped[row["source_sha256"]].append(row)
    from merge_engine import merge_staging_batch, register_staged_ingestion

    results = []
    for source_hash, rows in sorted(grouped.items()):
        source = sources_by_hash.get(source_hash)
        if source is None:
            raise ValueError("Approved figure candidates do not match a currently registered source PDF.")
        ingestion_id = "figure_" + _fingerprint({
            "source_sha256": source_hash,
            "candidate_ids": sorted(row["candidate_id"] for row in rows),
        })[:20]
        package_dir = canonical_root / "artifacts" / "source_ingestion" / ingestion_id
        if not package_dir.exists():
            package_dir.parent.mkdir(parents=True, exist_ok=True)
            create_graphical_ingestion_package(repo_root, package_dir, source, rows)
        staging_batch_id = register_staged_ingestion(canonical_root, package_dir)
        project_id = str(json.loads(
            (canonical_root / "config" / "project_context.json").read_text(encoding="utf-8")
        ).get("project_name") or canonical_root.name)
        result = merge_staging_batch(
            canonical_root,
            project_id=project_id,
            staging_batch_id=staging_batch_id,
            approved_by=reviewer,
        )
        results.append({
            "staging_batch_id": staging_batch_id,
            "source_sha256": source_hash,
            "candidate_ids": sorted(row["candidate_id"] for row in rows),
            **result,
        })
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Create an isolated graphical-evidence review pilot.")
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--merge-approved", action="store_true")
    parser.add_argument("--reviewer", default="")
    args = parser.parse_args()
    result = run_pilot(args.repo_root, args.output_dir)
    if args.merge_approved:
        result["isolated_canonical_merges"] = merge_approved_pilot_candidates(
            args.repo_root.resolve(),
            Path(result["output_dir"]),
            args.reviewer,
        )
    print(json.dumps(result, indent=2, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
