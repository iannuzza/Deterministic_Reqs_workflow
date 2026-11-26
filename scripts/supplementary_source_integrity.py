"""Source-bounded supplementary text preservation checks, without authority writes."""

import csv
import json
import re
from pathlib import Path

from openpyxl import load_workbook
from mapping_review_sync import ALLOWED_REVIEW_DECISIONS
from source_table_requirements import decode_source_table_metadata, validate_interconnect_memory_map_metadata


TAGGED_REQUIREMENT_HEADER_RE = re.compile(
    r"\[\s*(?P<id>[A-Z][A-Z0-9]*(?:[_-][A-Z0-9]+)*_?\s*\d+)\s*\]\s*REQUIREMENT\s*: ?",
    re.IGNORECASE,
)


def _normalize_tagged_lines(lines):
    normalized = []
    index = 0
    while index < len(lines):
        current = " ".join(lines[index].split())
        if index + 1 < len(lines) and "[" in current and "]" not in current:
            current = f"{current} {lines[index + 1].strip()}"
            normalized.extend([current, ""])
            index += 2
            continue
        normalized.append(current)
        index += 1
    return normalized


def bounded_source_bodies(page_texts):
    lines = []
    locations = []
    for page_no, text in enumerate(page_texts, start=1):
        for line_no, line in enumerate(_normalize_tagged_lines(text.splitlines()), start=1):
            lines.append(line)
            locations.append((page_no, line_no))
    text = "\n".join(lines)
    headers = list(TAGGED_REQUIREMENT_HEADER_RE.finditer(text))
    bodies = []
    for position, header in enumerate(headers):
        boundary = headers[position + 1].start() if position + 1 < len(headers) else len(text)
        end = re.search(r"\[END\]", text[header.end():boundary], re.IGNORECASE)
        source_id = re.sub(r"\s+", "", header.group("id"))
        if end is None:
            raise ValueError(f"Supplementary body lacks a bounded [END]: {source_id}")
        page_no, line_no = locations[text.count("\n", 0, header.start())]
        body = " ".join(text[header.end():header.end() + end.start()].split())
        if not body:
            raise ValueError(f"Empty supplementary body: {source_id}")
        bodies.append({"source_req_id": source_id, "requirement_statement": body,
                       "source_page": str(page_no), "source_chunk_id": f"p{page_no:03d}:l{line_no}"})
    return bodies


def validate_staged_bodies(staged, page_texts):
    bodies = bounded_source_bodies(page_texts)
    for row in staged:
        matches = [body for body in bodies if body["source_req_id"] == row.get("source_req_id")]
        if (len(matches) != 1 or matches[0]["source_page"] != row.get("source_page")
                or " ".join(row.get("requirement_statement", "").split()) != matches[0]["requirement_statement"]):
            raise ValueError(f"Supplementary body preservation validation failed: {row.get('source_req_id')}@p{row.get('source_page')}")


def _validate_graphical_candidates(ingestion_dir, staged, reviews, pages, metadata):
    source_hash = str(metadata.get("source_pdf_sha256") or "")
    if not re.fullmatch(r"[0-9a-f]{64}", source_hash):
        raise ValueError("Graphical ingestion metadata lacks the source PDF SHA-256.")
    source_copy = ingestion_dir / str(metadata.get("source_pdf_copy") or "")
    if not source_copy.is_file():
        raise ValueError("Graphical ingestion package lacks its immutable PDF evidence copy.")
    import hashlib

    def approval_fingerprint(value):
        payload = json.dumps(
            value, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    digest = hashlib.sha256()
    with source_copy.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != source_hash:
        raise ValueError("Graphical ingestion PDF evidence hash does not match its manifest.")
    import pymupdf

    document = pymupdf.open(source_copy)
    try:
        extracted_pages = [page.get_text("text", sort=True).strip() for page in document]
    finally:
        document.close()
    if extracted_pages != [row["text"].strip() for row in sorted(pages, key=lambda row: int(row["page"]))]:
        raise ValueError("Graphical extracted page text does not match the immutable PDF evidence copy.")

    candidate_ids = {row.get("staged_id", "") for row in staged}
    if len(candidate_ids) != len(staged) or "" in candidate_ids:
        raise ValueError("Graphical ingestion contains missing or duplicate candidate IDs.")
    if set(candidate_ids) != {row.get("staged_id", "") for row in reviews}:
        raise ValueError("Graphical review/staging candidate identity mismatch.")
    if set(candidate_ids) != set(metadata.get("figure_candidate_ids", [])):
        raise ValueError("Graphical candidate IDs do not match the source manifest.")
    page_numbers = {int(row["page"]) for row in pages}
    allowed_categories = {"new", "refines"}
    for row in staged:
        candidate_id = row["staged_id"]
        if not re.fullmatch(r"FIGCAND-[0-9a-f]{24}", candidate_id):
            raise ValueError(f"Invalid generated figure candidate identity: {candidate_id}")
        if row.get("source_req_id", "").strip():
            raise ValueError("Graphical candidates cannot be written as authored source_req_id values.")
        if not row.get("requirement_statement", "").strip():
            raise ValueError(f"Graphical candidate text is empty: {candidate_id}")
        if not re.fullmatch(r"[0-9a-f]{64}", row.get("evidence_sha256", "")):
            raise ValueError(f"Graphical candidate evidence hash is invalid: {candidate_id}")
        if row.get("source_sha256") != source_hash:
            raise ValueError(f"Graphical candidate source hash mismatch: {candidate_id}")
        try:
            page_number = int(row.get("source_page", ""))
        except ValueError as exc:
            raise ValueError(f"Graphical candidate page is invalid: {candidate_id}") from exc
        if page_number not in page_numbers:
            raise ValueError(f"Graphical candidate page is not in the extracted source: {candidate_id}")
        if not row.get("figure_id", "").startswith("FIG-"):
            raise ValueError(f"Graphical candidate lacks a stable figure identity: {candidate_id}")
        if row.get("source_chunk_id", "") != f"{row['figure_id']}:{candidate_id}":
            raise ValueError(f"Graphical candidate provenance key mismatch: {candidate_id}")
        if row.get("req_class", "").casefold() not in allowed_categories:
            raise ValueError(f"Graphical candidate merge category is unsupported: {candidate_id}")
        if row.get("content_class", "") != "Requirement":
            raise ValueError(f"Only explicitly classified graphical requirements may enter canonical staging: {candidate_id}")
        if row.get("proposal_kind", "") not in {"new_requirement", "proposed_revision"}:
            raise ValueError(f"Graphical candidate correspondence is unresolved: {candidate_id}")
        if not row.get("classification", "").strip():
            raise ValueError(f"Graphical candidate lacks an approved classification: {candidate_id}")
        review_decision = row.get("review_decision", "").casefold()
        if review_decision not in {"approved", "reassigned"}:
            raise ValueError(f"Unapproved graphical candidate entered the merge package: {candidate_id}")
        if review_decision not in ALLOWED_REVIEW_DECISIONS:
            raise ValueError(f"Invalid graphical review decision: {candidate_id}")
        if row.get("translation_review_decision", "").casefold() not in {"approved", "reassigned"}:
            raise ValueError(f"Unapproved translation entered the merge package: {candidate_id}")
        if not row.get("translation_reviewer", "").strip() or not row.get("translation_reviewed_at", "").strip():
            raise ValueError(f"Graphical translation approval lacks reviewer metadata: {candidate_id}")
        if row.get("mapping_review_decision", "").casefold() not in {"approved", "reassigned"}:
            raise ValueError(f"Unapproved mapping entered the merge package: {candidate_id}")
        if not row.get("mapping_reviewer", "").strip() or not row.get("mapping_reviewed_at", "").strip():
            raise ValueError(f"Graphical mapping approval lacks reviewer metadata: {candidate_id}")
        if not row.get("translation_approval_fingerprint") or not row.get("mapping_approval_fingerprint"):
            raise ValueError(f"Graphical candidate lacks bound translation/mapping approvals: {candidate_id}")
        translation_binding = approval_fingerprint({
            "source_sha256": row["source_sha256"],
            "evidence_sha256": row["evidence_sha256"],
            "candidate_statement": row["requirement_statement"],
            "content_class": row["content_class"],
            "proposal_kind": row["proposal_kind"],
        })
        mapping_binding = approval_fingerprint({
            "source_sha256": row["source_sha256"],
            "evidence_sha256": row["evidence_sha256"],
            "candidate_statement": row["requirement_statement"],
            "content_class": row["content_class"],
            "proposal_kind": row["proposal_kind"],
            "figure_scope_level": row["figure_scope_level"],
            "figure_scope_node": row["figure_scope_node"],
            "figure_scope_path": row["figure_scope_path"],
            "requirement_scope_level": row["requirement_scope_level"],
            "requirement_scope_node": row["requirement_scope_node"],
            "requirement_scope_path": row["requirement_scope_path"],
            "mapping_rationale": row["mapping_rationale"],
            "approved_classification": row["classification"],
            "matched_canonical_id": row["matched_canonical_id"],
            "reuse_documents": row.get("reuse_documents", ""),
            "reuse_role": row.get("reuse_role", "context"),
        })
        if row["translation_approval_fingerprint"] != translation_binding:
            raise ValueError(f"Graphical translation approval is stale or unbound: {candidate_id}")
        if row["mapping_approval_fingerprint"] != mapping_binding:
            raise ValueError(f"Graphical mapping approval is stale or unbound: {candidate_id}")
        for prefix in ("figure", "requirement"):
            if row.get(f"{prefix}_scope_level", "").casefold() not in {"system", "subsystem", "block"}:
                raise ValueError(f"Graphical {prefix} scope level is unresolved: {candidate_id}")
            if not row.get(f"{prefix}_scope_node", "").strip() or not row.get(f"{prefix}_scope_path", "").strip():
                raise ValueError(f"Graphical {prefix} hierarchy mapping is incomplete: {candidate_id}")
        if not row.get("mapping_rationale", "").strip():
            raise ValueError(f"Graphical mapping lacks reviewer rationale: {candidate_id}")
        if row["proposal_kind"] == "proposed_revision":
            if row.get("req_class") != "refines" or not row.get("matched_canonical_id", "").strip():
                raise ValueError(f"Graphical proposed revision lacks a canonical target: {candidate_id}")
        elif row.get("req_class") != "new" or row.get("matched_canonical_id", "").strip():
            raise ValueError(f"New graphical requirement has an invalid canonical target/category: {candidate_id}")

    immutable_fields = (
        "staged_id", "source_req_id", "requirement_statement", "source_spec",
        "source_revision", "source_page", "source_chunk_id", "source_sha256",
        "evidence_sha256", "figure_id", "matched_canonical_id", "req_class",
        "content_class", "proposal_kind", "classification",
        "figure_scope_level", "figure_scope_node", "figure_scope_path",
        "requirement_scope_level", "requirement_scope_node", "requirement_scope_path",
        "mapping_rationale",
        "reuse_documents", "reuse_role",
        "translation_review_decision", "translation_approval_fingerprint",
        "translation_reviewer", "translation_reviewed_at",
        "mapping_review_decision", "mapping_approval_fingerprint",
        "mapping_reviewer", "mapping_reviewed_at",
    )
    staged_by_id = {row["staged_id"]: row for row in staged}
    for review in reviews:
        identity = review.get("staged_id", "")
        for field in immutable_fields:
            if (review.get(field) or "").strip() != (staged_by_id[identity].get(field) or "").strip():
                raise ValueError(f"Graphical review/staging {field} mismatch: {identity}")
    return staged


def validate_ingestion_batch(ingestion_dir, staged_rows=None, review_rows=None):
    def read_rows(name):
        with (ingestion_dir / name).open(encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))

    staged = read_rows("normalized_requirements.csv") if staged_rows is None else staged_rows
    reviews = read_rows("comparison_results.csv") if review_rows is None else review_rows
    metadata_path = ingestion_dir / "source_metadata.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8")) if metadata_path.exists() else {}
    graphical_mode = metadata.get("ingestion_mode") == "graphical_evidence"
    primary_mode = metadata.get("source_kind") == "primary"
    review_sets = [reviews]
    workbook_path = ingestion_dir / "comparison_results.xlsx"
    if review_rows is None and workbook_path.exists():
        workbook = load_workbook(workbook_path, read_only=True, data_only=False)
        try:
            values = list(workbook["Source Ingestion Review"].iter_rows(values_only=True))
            headers = [str(value or "").strip() for value in values[0]] if values else []
            if len(set(headers)) != len(headers):
                raise ValueError("Duplicate supplementary workbook columns")
            review_sets.append([dict(zip(headers, ["" if value is None else str(value).strip() for value in row]))
                                for row in values[1:] if any(value is not None and str(value).strip() for value in row)])
        finally:
            workbook.close()
    if primary_mode:
        for row in staged:
            table_metadata = decode_source_table_metadata(row.get("source_table_metadata_json"))
            if not table_metadata or table_metadata.get("kind") != "top_level_interconnect_memory_map":
                continue
            validated = validate_interconnect_memory_map_metadata(
                table_metadata,
                expected_source_req_id=str(row.get("source_req_id") or ""),
            )
            provenance = validated["provenance"]
            expected_chunk = (
                f"cached-page:{provenance['source_revision_sha256']}:p{provenance['source_page']}:"
                f"chars{provenance['span_start_char']}-{provenance['span_end_char']}"
            )
            if (
                str(row.get("source_page") or "") != str(provenance["source_page"])
                or str(row.get("source_section") or "") != str(validated["source_section"])
                or str(row.get("source_chunk_id") or "") != expected_chunk
            ):
                raise ValueError(f"Primary source-table provenance mismatch: {row.get('source_req_id')}")
    else:
        pages = read_rows("raw_ocr_pages.csv")
        page_numbers = [int(row["page"]) for row in pages]
        if sorted(page_numbers) != list(range(1, len(pages) + 1)):
            raise ValueError("Supplementary extracted pages are missing or duplicated")
        index_rows = read_rows("ocr_index.csv")
        indexed_pages = {int(row["page"]): row for row in index_rows}
        if len(indexed_pages) != len(index_rows) or set(indexed_pages) != set(page_numbers):
            raise ValueError("Supplementary extraction index/page mismatch")
        for row in pages:
            text_path = ingestion_dir / "ocr_extracts" / Path(indexed_pages[int(row["page"])]["text_file"]).name
            if not text_path.exists() or text_path.read_text(encoding="utf-8").strip() != row["text"].strip():
                raise ValueError("Supplementary extracted text/raw-page mismatch")
        ordered_pages = [row["text"] for row in sorted(pages, key=lambda row: int(row["page"]))]
        if graphical_mode:
            _validate_graphical_candidates(ingestion_dir, staged, reviews, pages, metadata)
        else:
            validate_staged_bodies(staged, ordered_pages)
    staged_by_id = {row["staged_id"]: row for row in staged}
    if len(staged_by_id) != len(staged):
        raise ValueError("Duplicate supplementary staged/review IDs")
    for reviews in review_sets:
        if len({row.get("staged_id", "") for row in reviews}) != len(reviews):
            raise ValueError("Duplicate supplementary staged/review IDs")
        if set(staged_by_id) != {row.get("staged_id", "") for row in reviews}:
            raise ValueError("Supplementary review/staging identity mismatch")
        for review in reviews:
            staged_row = staged_by_id[review["staged_id"]]
            for field in (
                "source_req_id", "requirement_statement", "source_spec", "source_revision",
                "source_page", "source_section", "source_chunk_id", "source_table_metadata_json",
            ):
                if review.get(field, "").strip() != staged_row.get(field, "").strip():
                    raise ValueError(f"Supplementary review changed staged {field}: {review['staged_id']}")
    return staged