"""Deterministic, artifact-only Stage 1 descriptive evidence projection."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import tempfile
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Sequence, Tuple


_OVERVIEW_HEADING = re.compile(
    r"\b(?:overview|introduction|architecture|functional\s+(?:description|overview))\b",
    re.IGNORECASE,
)
_REQUIREMENT_MARKER = re.compile(
    r"^\s*\[[A-Z][A-Z0-9_-]*\]\s+(?:Definition|Assumption|Comment|Requirement)\b",
    re.IGNORECASE,
)


def _page_body_lines(text: str) -> List[Tuple[int, str]]:
    lines = list(enumerate(text.splitlines(), start=1))
    content = [index for index, (_number, line) in enumerate(lines)
               if line.strip() and not re.fullmatch(r"\d{1,4}", line.strip())]
    return lines[content[0]:content[-1] + 1] if content else []


def _continues_paragraph(previous: str, following: str) -> bool:
    previous, following = previous.strip(), following.strip()
    return bool(previous and following and not re.search(r"[.!?]\s*$", previous) and (
        re.match(r"[a-z]", following)
        or re.search(r"\b(?:the|a|an|and|or|of|to|with|for|in|on|by)$|-$", previous, re.I)))


def _ocr_extract_lines(index_path: Path) -> List[Tuple[int, int, str]]:
    """Read only Stage 1 OCR extracts listed by the artifact directory."""
    extracts_dir = index_path.parent
    if not extracts_dir.exists():
        return []
    rows: List[Tuple[int, int, str]] = []
    for path in sorted(extracts_dir.glob("*.txt")):
        match = re.search(r"_p(\d+)\.txt$", path.name)
        page = int(match.group(1)) if match else 0
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        rows.extend((page, number, line.rstrip()) for number, line in enumerate(lines, start=1))
    return rows


def _runtime_block_match(statement: str, block_names: Sequence[str]) -> List[str]:
    matches: List[str] = []
    for block_name in sorted({name.strip() for name in block_names if name.strip()}):
        tokens = [re.escape(token) for token in re.split(r"[-_\s]+", block_name) if token]
        if tokens and re.search(r"\b" + r"[-_\s]+".join(tokens) + r"\b", statement, re.IGNORECASE):
            matches.append(block_name)
    return matches


def _location(locations: Sequence[Tuple[int, int]]) -> str:
    first_page, first_line = locations[0]
    last_page, last_line = locations[-1]
    if first_page == last_page:
        return f"Stage 1 OCR page {first_page}, lines {first_line}-{last_line}"
    return (
        f"Stage 1 OCR page {first_page}, line {first_line}, through "
        f"page {last_page}, line {last_line}"
    )


def extract_stage1_descriptive_evidence(
    index_path: Path,
    *,
    block_names: Sequence[str] = (),
) -> List[Dict[str, str]]:
    """Project complete descriptive paragraphs from Stage 1 OCR artifacts.

    The extractor is intentionally unaware of project names, block catalogs, and
    document-specific topics. Runtime artifacts provide candidate block labels;
    ambiguous matches remain system-scoped and are never assigned by guessing.
    """
    lines = _ocr_extract_lines(index_path)
    paragraphs: List[Tuple[str, List[Tuple[int, int]]]] = []
    active = False
    current: List[Tuple[int, int, str]] = []

    def flush() -> None:
        if not current:
            return
        statement = re.sub(r"\s+", " ", " ".join(text.strip() for _page, _line, text in current)).strip()
        if statement:
            paragraphs.append((statement, [(page, line) for page, line, _text in current]))
        current.clear()

    for page, line_number, raw_line in lines:
        line = raw_line.strip()
        heading = re.match(r"^\s*\d+(?:\.\d+)*\.\s+(.+?)\s*$", line)
        if heading:
            if re.search(r"\.{2,}|\s\d+\s*$", heading.group(1)):
                heading = None
        if heading:
            flush()
            if _OVERVIEW_HEADING.search(heading.group(1)):
                active = True
                continue
            if active:
                break
        if not active:
            continue
        if _REQUIREMENT_MARKER.match(line):
            flush()
            break
        if not line or re.fullmatch(r"\d{1,3}", line) or re.match(r"^(?:Figure|Table)\s+\d+\b", line, re.IGNORECASE):
            flush()
            continue
        if line.startswith(("•", "- ", "* ")):
            candidate = re.sub(r"^(?:•|-|\*)\s*", "", line).strip()
            matches = _runtime_block_match(candidate, block_names)
            if len(matches) == 1 and candidate:
                flush()
                paragraphs.append((candidate.rstrip(".") + ".", [(page, line_number)]))
            else:
                flush()
            continue
        current.append((page, line_number, line))
    flush()

    records: List[Dict[str, str]] = []
    for statement, locations in paragraphs:
        if len(statement) < 20 or not re.search(r"[.!?]\s*$", statement):
            continue
        if re.search(r"\b(?:shall|must|required to)\b", statement, re.IGNORECASE):
            continue
        matches = _runtime_block_match(statement, block_names)
        scope = "block_local" if len(matches) == 1 else "system"
        record = {
            "statement": statement,
            "source": _location(locations),
            "source_evidence": statement,
            "scope": scope,
            "record_type": "stage1_descriptive_evidence",
            "evidence_kind": "descriptive",
        }
        if len(matches) == 1:
            record["mapped_block"] = matches[0]
        records.append(record)
    return records


def extract_indexed_descriptive_candidates(
    index_path: Path,
    *,
    source_context: Mapping[str, Mapping[str, str]] | None = None,
) -> List[Dict[str, str]]:
    """Extract review candidates only; indexed material does not confer approval."""
    with index_path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not {"source_file", "page", "text_file"}.issubset(reader.fieldnames or ()):
            raise ValueError("Descriptive source index is missing identity/page/text fields")
        indexed = list(reader)
    sources: Dict[str, Dict[int, Path]] = {}
    for row in indexed:
        source = str(row.get("source_file") or "").strip()
        text_file = str(row.get("text_file") or "").strip()
        if not source or not text_file:
            raise ValueError("Descriptive source index contains an incomplete entry")
        page = int(row["page"])
        if page < 1:
            raise ValueError("Descriptive source page must be positive")
        path = Path(text_file)
        if not path.is_absolute():
            path = index_path.parent / path
        path = path.resolve(strict=True)
        if path.suffix.lower() != ".txt":
            raise ValueError("Descriptive extraction accepts indexed text artifacts only")
        pages = sources.setdefault(source, {})
        if page in pages and pages[page] != path:
            raise ValueError("Conflicting descriptive source page identity")
        pages[page] = path

    records: List[Dict[str, str]] = []
    reference_heading = r"contents|references?|abbreviations|terms\s+and"
    excluded_heading = re.compile(
        r"\b(?:requirements?|parameters?|ports?|i/o\s+list|register\s+map|"
        + reference_heading + r")\b", re.I,
    )
    from generate_stage1_requirements import TIMING_UNIT_ONLY_RE

    marker = re.compile(r"^\s*\[[^\]]+\]\s*(?:requirement|assumption|definition|comment|$)", re.I)
    narrative_marker = re.compile(r"^\s*\[([^\]]+)\]\s*(Definition|Description|Comment)\b\s*[:.]?\s*(.*)$", re.I)
    for source, pages in sources.items():
        context = dict((source_context or {}).get(source, {}))
        headings: List[Tuple[str, str]] = []
        current: List[Tuple[int, int, str, str, str]] = []
        active = False
        narrative_id = ""
        narrative_class = ""
        previous_page = 0

        def flush() -> None:
            if not current:
                return
            statement = " ".join(text.strip() for _page, _line, text, _path, _hash in current)
            spans = [{"page": page, "line": line, "text_file": path, "artifact_sha256": digest}
                     for page, line, _text, path, digest in current]
            current.clear()
            if len(statement) < 20 or len(statement.split()) < 4:
                return
            if re.search(r"\b(?:shall|must|required to)\b|\bCovers:\s*", statement, re.I):
                return
            text_hash = hashlib.sha256(statement.encode("utf-8")).hexdigest()
            section = headings[-1][0] if headings else ""
            identity = json.dumps([source, context, section, spans, text_hash], sort_keys=True)
            records.append({
                "record_id": "source-context-" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24],
                "statement": statement,
                "source_file": source,
                "source_revision": str(context.get("source_revision") or ""),
                "source_revision_id": str(context.get("source_revision_id") or ""),
                "ingestion_id": str(context.get("ingestion_id") or ""),
                "section": section,
                "section_context_json": json.dumps(headings, ensure_ascii=True),
                "source_spans_json": json.dumps(spans, sort_keys=True),
                "content_sha256": text_hash,
                "evidence_kind": "descriptive",
                "admission_state": "candidate",
                **({"source_tag_id": narrative_id, "source_content_class": narrative_class} if narrative_id else {}),
            })

        for page, path in sorted(pages.items()):
            if previous_page and page != previous_page + 1:
                flush()
                active = False
                narrative_id = ""
                headings.clear()
            raw = path.read_bytes()
            digest = hashlib.sha256(raw).hexdigest()
            lines = _page_body_lines(raw.decode("utf-8-sig"))
            if current and lines and not _continues_paragraph(current[-1][2], lines[0][1]):
                flush()
            previous_page = page
            for line_number, raw_line in lines:
                line = raw_line.strip()
                narrative = narrative_marker.match(line)
                if narrative:
                    flush()
                    narrative_id, narrative_class = narrative[1], narrative[2].lower()
                    active = bool(headings) and not any(re.search(r"\b(?:" + reference_heading + r")\b", title, re.I)
                                                       for _number, title in headings)
                    if active and narrative[3]:
                        current.append((page, line_number, raw_line, str(path), digest))
                    continue
                heading = re.fullmatch(r"(\d+(?:\.\d+)*)\.?\s+(.+)", line)
                if heading and re.match(r"[-/\\]", heading[2]):
                    heading = None
                if heading and TIMING_UNIT_ONLY_RE.fullmatch(heading[2].strip(" .")):
                    heading = None
                if (heading and headings and (narrative_id or heading[2].endswith(":"))
                    and tuple(map(int, heading[1].split("."))) < tuple(map(int, headings[-1][0].split(".")))):
                    heading = None
                if heading and re.search(r"\.{2,}|\s\d+\s*$", heading[2]):
                    flush()
                    active = False
                    continue
                if heading:
                    flush()
                    narrative_id = ""
                    depth = heading[1].count(".")
                    while headings and headings[-1][0].count(".") >= depth:
                        headings.pop()
                    headings.append((heading[1], heading[2]))
                    active = not any(excluded_heading.search(title) for _number, title in headings)
                    continue
                if marker.match(line) or line.upper() == "[END]":
                    flush()
                    active = False
                    narrative_id = ""
                    continue
                if re.match(r"^Figure\s+\d+\b", line, re.I):
                    flush()
                    continue
                if re.match(r"^Table\s+\d+\b", line, re.I):
                    flush()
                    active = False
                    continue
                if re.fullmatch(r"\d{1,4}", line):
                    continue
                if not line:
                    flush()
                    continue
                if active and not re.search(r"\t|\|", raw_line):
                    current.append((page, line_number, raw_line, str(path), digest))
                elif current:
                    flush()
        flush()
    return records


def validate_stage1_descriptive_records(records: Iterable[Mapping[str, object]]) -> List[str]:
    """Validate the shared evidence shape without validating normative authority."""
    findings: List[str] = []
    for index, record in enumerate(records):
        statement = str(record.get("statement") or "").strip()
        source = str(record.get("source") or "").strip()
        scope = str(record.get("scope") or "").strip()
        if not statement or not source:
            findings.append(f"stage1_descriptive_record_{index}_missing_statement_or_provenance")
        if scope not in {"system", "block_local"}:
            findings.append(f"stage1_descriptive_record_{index}_invalid_scope")
        if re.search(r"\b(?:shall|must|required to)\b", statement, re.IGNORECASE):
            findings.append(f"stage1_descriptive_record_{index}_contains_normative_modality")
        if re.search(r"\bCovers:\s*", statement, re.IGNORECASE):
            findings.append(f"stage1_descriptive_record_{index}_contains_normative_linkage")
    return findings


def extract_cached_descriptive_candidates(repo_root: Path, *, contexts: list[dict] | None = None) -> list[dict]:
    """Reuse the paragraph parser on cached native pages, never old authored text."""
    from descriptive_text_origin import indexed_native_origin, registered_contexts, text_hash

    contexts = registered_contexts(repo_root) if contexts is None else contexts
    records = []
    for source_number, context in enumerate(contexts):
        with tempfile.TemporaryDirectory(prefix="native-descriptive-") as directory:
            temporary = Path(directory)
            index = temporary / "index.csv"
            with index.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=["source_file", "page", "text_file"])
                writer.writeheader()
                for page, text in enumerate(context["page_texts"], 1):
                    path = temporary / f"native-{source_number}-{page}.txt"
                    path.write_text(text, encoding="utf-8")
                    writer.writerow({"source_file": context["source_file"], "page": page, "text_file": str(path)})
            extracted = extract_indexed_descriptive_candidates(index)
        for record in extracted:
            origin = indexed_native_origin(
                context, record["statement"], json.loads(record["source_spans_json"]),
                source_spec_id=context["source_spec_id"], source_revision_id=context["source_revision_id"],
            )
            spans = [{
                **span, "text_file": f"rag://{context['source_sha256']}/page/{span['page']}",
                "artifact_sha256": text_hash(context["page_texts"][span["page"] - 1]),
            } for span in origin["spans"]]
            identity = json.dumps([context["source_file"], context["source_revision_id"], origin["spans"],
                                   record["content_sha256"]], sort_keys=True)
            records.append({
                **record, "record_id": "source-context-" + text_hash(identity)[:24],
                "source_spec_id": context["source_spec_id"], "source_revision_id": context["source_revision_id"],
                "source_pdf_sha256": context["source_sha256"],
                "source_spans_json": json.dumps(spans, sort_keys=True),
                "deterministic_origin_json": json.dumps(origin, sort_keys=True),
                "origin_status": "VERIFIED_CACHED_NATIVE_TEXT",
                "review_decision": "pending", "mapped_block": "", "domain": "", "review_rationale": "",
            })
    return records


def _source_table_extension_revisions(repo_root: Path) -> set[str]:
    import sqlite3

    database = repo_root / "data/canonical/canonical_store.sqlite"
    if not database.is_file():
        return set()
    connection = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        return {row[0] for row in connection.execute(
            """SELECT source_revision_id FROM source_revisions
                WHERE json_extract(metadata_json, '$.ingestion_mode')='source_table_extension'""",
        )}
    finally:
        connection.close()


def _record_source_context_recovery(repo_root: Path, event: str, record: dict, **details) -> None:
    path = repo_root / "artifacts/stage1_specs/source_context_revision_audit.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"event": event, "record": record, **details}, sort_keys=True) + "\n")


def _unchanged_descriptive_uses(record: dict, updated_statement: str) -> tuple[list[dict], list[str]]:
    from governed_descriptive_scope import descriptive_uses

    statement = record["statement"]
    retained, affected = [], []
    for use in descriptive_uses(record):
        start, end = use.get("start"), use.get("end")
        if (type(start) is int and type(end) is int
                and 0 <= start < end <= min(len(statement), len(updated_statement))
                and statement[start:end] == updated_statement[start:end]):
            retained.append(use)
        else:
            affected.append(str(use.get("use_id") or "<missing use_id>"))
    return retained, affected


def refresh_cached_descriptive_records(repo_root: Path, previous: list[dict], candidates: list[dict],
                                       *, contexts: list[dict]) -> list[dict]:
    """Retain human choices only with recomputed source origin; keep blocked records for review."""
    from descriptive_text_origin import DescriptiveOriginError, literal_origin, normalize, text_hash, verify_record_origin

    remaining = list(candidates)
    result = []
    replacements = {}
    extension_revisions = _source_table_extension_revisions(repo_root)
    for original in previous:
        old = dict(original)
        if (
            old.get("source_revision_id") in extension_revisions
            and old.get("review_decision") == "pending"
            and not any(old.get(field) for field in ("mapped_block", "domain", "review_rationale"))
            and json.loads(old.get("approved_uses_json") or "[]") == []
        ):
            _record_source_context_recovery(repo_root, "retired_non_document_revision_candidate", old)
            continue
        sources = [context for context in contexts
                   if context["source_spec_id"] == old.get("source_spec_id")
                   and context["source_revision_id"] == old.get("source_revision_id")]
        try:
            if len(sources) != 1:
                raise DescriptiveOriginError("Retained record has no unique registered source/revision.")
            spans = json.loads(old["source_spans_json"])
            source_name = Path(sources[0]["source_file"]).stem
            if any(re.match(r"(.+)_p\d+\.txt$", Path(span["text_file"]).name)
                   and not Path(span["text_file"]).stem.startswith(source_name + "_p") for span in spans):
                raise DescriptiveOriginError("Retained record source metadata conflicts with its indexed source filename.")
            if old.get("deterministic_origin_json"):
                verify_record_origin(repo_root, old)
                origin = json.loads(old["deterministic_origin_json"])
            else:
                origin = literal_origin(sources[0], old["statement"], source_spec_id=old["source_spec_id"],
                                        source_revision_id=old["source_revision_id"],
                                        pages=sorted({span["page"] for span in spans}))
            old.update(deterministic_origin_json=json.dumps(origin, sort_keys=True),
                       origin_status="VERIFIED_CACHED_NATIVE_TEXT")
            if (
                original.get("origin_gap") == "Retained record has no unique registered source/revision."
                and original.get("origin_status") == "BLOCKED_UNVERIFIED_SOURCE"
                and original.get("content_sha256") == text_hash(original["statement"])
                and original.get("previous_review_json")
            ):
                saved_review = json.loads(original["previous_review_json"])
                review_fields = {
                    "review_decision", "mapped_block", "domain", "review_rationale",
                    "required_for_review", "evidence_scope", "approved_uses_json", "classification",
                }
                if saved_review.get("review_decision") in {"approved", "pending", "rejected"}:
                    old.update({key: value for key, value in saved_review.items() if key in review_fields})
                    old["origin_gap"] = ""
                    _record_source_context_recovery(
                        repo_root, "recovered_unchanged_registered_source_review", original,
                        restored_review=saved_review, verified_origin=origin,
                    )
            if old.get("review_decision") != "rejected":
                completed = _complete_retained_source_context(old, candidates)
                if completed is not None:
                    review = {field: original[field] for field in (
                        "mapped_block", "domain", "review_rationale", "evidence_scope",
                        "approved_uses_json", "classification",
                    ) if field in original}
                    history = json.loads(original.get("previous_context_records_json") or "[]")
                    history.append({key: value for key, value in original.items()
                                    if key != "previous_context_records_json"})
                    retained, affected = _unchanged_descriptive_uses(original, completed["statement"])
                    if affected:
                        review["approved_uses_json"] = json.dumps(retained, sort_keys=True)
                        _record_source_context_recovery(
                            repo_root, "source_context_changed_reviewed_excerpts", original,
                            affected_use_ids=affected,
                            updated_content_sha256=completed["content_sha256"],
                        )
                    old.update(completed)
                    old.update(review)
                    old.update(
                        record_id=original["record_id"], review_decision="pending", required_for_review=True,
                        previous_context_records_json=json.dumps(history, sort_keys=True),
                        source_context_refresh_rule="native-context-completion-v1",
                    )
            remaining = [
                record for record in remaining
                if not (record["source_revision_id"] == old["source_revision_id"]
                        and normalize(record["statement"]) == normalize(old["statement"]))
            ]
        except (DescriptiveOriginError, json.JSONDecodeError, KeyError) as error:
            old["origin_status"] = "BLOCKED_UNVERIFIED_SOURCE"
            old["origin_gap"] = str(error)
            old["previous_review_json"] = old.get("previous_review_json") or json.dumps({
                field: original[field] for field in (
                    "review_decision", "mapped_block", "domain", "review_rationale", "required_for_review",
                    "evidence_scope", "approved_uses_json", "classification",
                ) if field in original
            }, sort_keys=True)
            if old.get("review_decision") != "rejected":
                old["review_decision"] = "pending"
                old["required_for_review"] = True
            old.pop("deterministic_origin_json", None)
            if old.get("review_decision") != "rejected" and old.get("section"):
                original_spans = json.loads(original.get("source_spans_json") or "[]")
                names = {
                    match[1] for span in original_spans
                    if (match := re.fullmatch(r"(.+)_p\d+\.txt", Path(str(span.get("text_file", ""))).name))
                }
                actual = [context for context in contexts if Path(context["source_file"]).stem in names]
                if len(actual) == 1:
                    pages = {span["page"] for span in original_spans}
                    for proposal in remaining:
                        if (proposal["source_spec_id"] != actual[0]["source_spec_id"]
                            or proposal["source_revision_id"] != actual[0]["source_revision_id"]
                            or not (proposal.get("section") == old["section"]
                                    or str(proposal.get("section", "")).startswith(old["section"] + "."))
                            or not pages.intersection(span["page"] for span in json.loads(proposal["source_spans_json"]))):
                            continue
                        proposed = replacements.setdefault(proposal["record_id"], dict(proposal, replacement_for_json="[]"))
                        affected = json.loads(proposed["replacement_for_json"])
                        if old["record_id"] not in affected:
                            affected.append(old["record_id"])
                        proposed["replacement_for_json"] = json.dumps(affected)
                        proposed["proposed_mapped_block"] = str(old.get("mapped_block") or "")
                        proposed["proposed_domain"] = str(old.get("domain") or "")
                        proposed["review_rationale"] = "Source-bound replacement proposal; old record remains blocked until explicitly rejected or corrected by authoritative review."
        result.append(old)
    # A refresh must not expand an existing human-selected collection to every
    # paragraph merely because the native cache has finer paragraph boundaries.
    previous_revisions = {(record.get("source_spec_id"), record.get("source_revision_id"))
                          for record in previous}
    new_source_records = [
        record for record in remaining
        if (record["source_spec_id"], record["source_revision_id"]) not in previous_revisions
    ]
    added = {record["record_id"]: record for record in [*new_source_records, *replacements.values()]}
    retained = {record["record_id"]: record for record in result}
    for identity in set(retained) & set(added):
        if any(retained[identity].get(field) != added[identity].get(field)
               for field in ("statement", "source_spec_id", "source_revision_id", "content_sha256")):
            raise ValueError("Replacement candidate conflicts with an existing review identity: " + identity)
    return [*result, *[record for identity, record in added.items() if identity not in retained]]


def _complete_retained_source_context(record: dict, candidates: list[dict]) -> dict | None:
    """Complete retained fragments from a unique native paragraph, without joining unrelated records."""
    from descriptive_text_origin import normalize

    old = normalize(record["statement"])
    original_spans = json.loads(record["deterministic_origin_json"])["spans"]
    first, last = original_spans[0], original_spans[-1]
    matches = []
    for candidate in candidates:
        if (candidate["source_spec_id"], candidate["source_revision_id"]) != (
            record["source_spec_id"], record["source_revision_id"],
        ):
            continue
        complete = normalize(candidate["statement"])
        if not re.search(r"(?<!\S)" + re.escape(old) + r"(?!\S)", complete):
            continue
        spans = json.loads(candidate["deterministic_origin_json"])["spans"]
        if (spans[0]["page"], spans[0]["start"]) > (first["page"], first["start"]) or (
            spans[-1]["page"], spans[-1]["end"]) < (last["page"], last["end"]):
            continue
        if old != complete or record.get("section") != candidate["section"]:
            matches.append(candidate)
    if len(matches) > 1:
        raise ValueError("Ambiguous complete native context for retained record: " + record["record_id"])
    return matches[0] if matches else None


def audit_descriptive_source_context(repo_root: Path, records: list[dict], candidates: list[dict]) -> list[dict]:
    """Audit every row, including approved/rejected rows; origin alone is not completeness."""
    from descriptive_text_origin import DescriptiveOriginError, normalize, verify_record_origin

    audit = []
    for row, record in enumerate(records, 2):
        entry = {"review_row": row, "record_id": record["record_id"],
                 "review_decision": record.get("review_decision", "pending"), "section": record.get("section", ""),
                 "source_file": record.get("source_file", ""), "native_candidate_ids": [], "gap": ""}
        try:
            verify_record_origin(repo_root, record)
        except DescriptiveOriginError as error:
            entry.update(context_status="source_origin_unverified", gap=str(error))
        else:
            if record.get("figure_image") is not None:
                entry["context_status"] = "image_only_source_binding"
            else:
                text = normalize(record["statement"])
                covered = [False] * len(text)
                for candidate in candidates:
                    if (candidate["source_spec_id"], candidate["source_revision_id"]) != (
                        record["source_spec_id"], record["source_revision_id"],
                    ):
                        continue
                    paragraph = normalize(candidate["statement"])
                    for match in re.finditer(r"(?<!\S)" + re.escape(paragraph) + r"(?!\S)", text):
                        entry["native_candidate_ids"].append(candidate["record_id"])
                        covered[match.start():match.end()] = [True] * (match.end() - match.start())
                complete = all(flag or character.isspace() for flag, character in zip(covered, text))
                entry["context_status"] = "complete_native_context" if complete else "native_context_not_established"
                if not complete:
                    entry["gap"] = "Source quote verified; complete native paragraph coverage is not established. Review source context; do not fill missing content."
        if record.get("review_decision") == "rejected":
            entry["preserved_rejection"] = True
        audit.append(entry)
    return audit


def stage_descriptive_owner_review(records: list[dict], block_defs: Mapping) -> list[dict]:
    """Prepare unresolved historical owners for review, never create/remap blocks."""
    staged = []
    for source in records:
        record = dict(source)
        if (record.get("review_decision") == "approved"
            and record.get("evidence_scope", "block_local") == "block_local"
            and record.get("mapped_block") not in block_defs):
            record["previous_scope_review_json"] = json.dumps({
                field: record.get(field, "") for field in ("review_decision", "mapped_block", "domain", "review_rationale")
            }, sort_keys=True)
            record["review_decision"] = "pending"
            record["required_for_review"] = True
            record["review_scope_gap"] = "Retained owner is absent from the prepared architecture. Review a supported owner, shared scope/destination, or reject; no block is created automatically."
        staged.append(record)
    return staged


def complete_reviewed_inventory_sections(
    records: list[dict], candidates: list[dict], inventory_audit: list[dict],
) -> list[dict]:
    """Expose uncovered native text in retained architectural sections without broad collection expansion."""
    from descriptive_text_origin import normalize
    from governed_descriptive_scope import descriptive_scope

    retained = {entry["block"] for entry in inventory_audit
                if entry["status"] == "restored_source_backed_inventory"}
    anchors = [
        record for record in records if record.get("mapped_block") in retained
        and record.get("review_decision") == "approved"
        and record.get("origin_status") == "VERIFIED_CACHED_NATIVE_TEXT"
        and record.get("figure_image") is None and record.get("section")
        and descriptive_scope(record) == "block_local"
    ]
    result = list(records)
    indexes = {record["record_id"]: index for index, record in enumerate(records)}
    for candidate in candidates:
        matched = [
            anchor for anchor in anchors
            if (candidate["source_spec_id"], candidate["source_revision_id"])
            == (anchor["source_spec_id"], anchor["source_revision_id"])
            and (candidate["section"] == anchor["section"]
                 or candidate["section"].startswith(anchor["section"] + "."))
        ]
        if not matched or any(normalize(candidate["statement"]) in normalize(anchor["statement"])
                              for anchor in matched):
            continue
        candidate_blocks = json.dumps(sorted({anchor["mapped_block"] for anchor in matched}))
        if candidate["record_id"] in indexes:
            index = indexes[candidate["record_id"]]
            existing = result[index]
            if existing.get("review_decision") == "pending":
                result[index] = dict(existing, required_for_review=True,
                                     inventory_candidate_blocks_json=candidate_blocks)
            continue
        result.append(dict(
            candidate, required_for_review=True,
            inventory_candidate_blocks_json=candidate_blocks,
            review_rationale="Additional native text in a reviewed architecture section; explicit scope/owner review required.",
        ))
        indexes[candidate["record_id"]] = len(result) - 1
    return result