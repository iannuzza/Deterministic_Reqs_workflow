"""Verify descriptive text against pinned cached source, never supplied authorship labels."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from pathlib import Path
from typing import Mapping

RULE = "cached-native-text-origin-v1"


class DescriptiveOriginError(ValueError):
    """Selected text has no reproducible source derivation."""


def normalize(text: str) -> str:
    return " ".join(text.split())


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def verify_registered_source(repo_root: Path, source_file: str, source_spec_id: str, source_revision_id: str) -> None:
    database = repo_root / "data" / "canonical" / "canonical_store.sqlite"
    if not database.is_file() or not source_spec_id or not source_revision_id:
        raise DescriptiveOriginError("Descriptive source identity/revision is not registered.")
    context_path = repo_root / "config" / "project_context.json"
    if not context_path.is_file():
        raise DescriptiveOriginError("No selected project context for source verification.")
    project = json.loads(context_path.read_text(encoding="utf-8"))
    connection = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        source = connection.execute(
            """SELECT s.source_name,s.source_kind FROM source_specs s JOIN source_revisions r
                 ON r.source_spec_id=s.source_spec_id
                WHERE s.source_spec_id=? AND r.source_revision_id=? AND s.project_id=?""",
            (source_spec_id, source_revision_id, project.get("project_name")),
        ).fetchone()
    finally:
        connection.close()
    if source is None or source[1] not in {"primary", "supplementary"}:
        raise DescriptiveOriginError("Descriptive source filename conflicts with its registered identity/revision.")
    expected = Path(str(project.get("source_spec_path", ""))) if source[1] == "primary" else Path("specs") / source[0]
    if expected.is_absolute():
        try:
            expected = expected.relative_to(repo_root.resolve())
        except ValueError as error:
            raise DescriptiveOriginError("Registered source resolves outside the selected project.") from error
    if Path(source[0]).name != expected.name or Path(source_file).as_posix() != expected.as_posix():
        raise DescriptiveOriginError("Descriptive source filename conflicts with its registered identity/revision.")


def source_context(repo_root: Path, source_file: str, source_sha256: str = "") -> dict:
    from retrieval.source_context import retrieve_source_context

    context = retrieve_source_context(repo_root, source_file, source_sha256=source_sha256)
    if (context["status"] != "INDEXED" or not context.get("source_sha256")
        or not context["source_revision_check"].startswith("SHA-256 matches")):
        raise DescriptiveOriginError("No immutable cached source revision for " + source_file)
    return context


def _source_tokens(context: dict, pages: list[int] | None = None) -> tuple[str, list[tuple[int, int, int]]]:
    words, locations = [], []
    for page in pages or list(range(1, len(context["page_texts"]) + 1)):
        if not 1 <= page <= len(context["page_texts"]):
            raise DescriptiveOriginError("Source page is outside the pinned revision.")
        text = context["page_texts"][page - 1]
        for line in re.finditer(r"[^\r\n]+", text):
            if re.fullmatch(r"\s*\d{1,4}\s*", line[0]):
                continue
            for word in re.finditer(r"\S+", line[0]):
                words.append(word[0])
                locations.append((page, line.start() + word.start(), line.start() + word.end()))
    return " ".join(words), locations


def literal_origin(context: dict, text: str, *, source_spec_id: str = "", source_revision_id: str = "",
                   pages: list[int] | None = None) -> dict:
    normalized, locations = _source_tokens(context, pages)
    needle = normalize(text)
    if not needle:
        raise DescriptiveOriginError("Empty text cannot establish source origin.")
    matches = list(re.finditer(r"(?<!\S)" + re.escape(needle) + r"(?!\S)", normalized))
    if len(matches) != 1:
        raise DescriptiveOriginError("Text is not one unique literal passage in its cached source revision.")
    first = normalized[:matches[0].start()].count(" ")
    selected = locations[first:first + len(needle.split())]
    spans = []
    for page, start, end in selected:
        if (spans and spans[-1]["page"] == page
            and not context["page_texts"][page - 1][spans[-1]["end"]:start].strip()):
            spans[-1]["end"] = end
        else:
            spans.append({"page": page, "start": start, "end": end})
    for span in spans:
        quoted = context["page_texts"][span["page"] - 1][span["start"]:span["end"]]
        span["text_sha256"] = text_hash(quoted)
    return {
        "rule": RULE, "method": "literal_whitespace_join", "source_file": context["source_file"],
        "source_pdf_sha256": context["source_sha256"], "source_spec_id": source_spec_id,
        "source_revision_id": source_revision_id, "spans": spans, "text_sha256": text_hash(text),
    }


def indexed_native_origin(context: dict, text: str, lines: list[dict], *,
                          source_spec_id: str, source_revision_id: str) -> dict:
    """Bind parser-selected native lines, including repeated literal passages."""
    spans = []
    for selected in lines:
        page, line = selected["page"], selected["line"]
        raw = context["page_texts"][page - 1]
        matches = list(re.finditer(r"[^\r\n]*(?:\r\n|\r|\n|$)", raw))
        matches = [match for match in matches if match.start() < len(raw)]
        if not 1 <= line <= len(matches):
            raise DescriptiveOriginError("Native parser line is outside its cached page.")
        match = matches[line - 1]
        fragment = match[0].rstrip("\r\n")
        spans.append({"page": page, "line": line, "start": match.start(), "end": match.start() + len(fragment),
                      "text_sha256": text_hash(fragment)})
    reconstructed = " ".join(context["page_texts"][span["page"] - 1][span["start"]:span["end"]].strip() for span in spans)
    if reconstructed != text:
        raise DescriptiveOriginError("Native parser output cannot be reconstructed from its source lines.")
    return {"rule": RULE, "method": "literal_whitespace_join", "source_file": context["source_file"],
            "source_pdf_sha256": context["source_sha256"], "source_spec_id": source_spec_id,
            "source_revision_id": source_revision_id, "spans": spans, "text_sha256": text_hash(text)}


def verify_literal_origin(repo_root: Path, text: str, origin: Mapping) -> None:
    if (origin.get("rule") != RULE or origin.get("method") != "literal_whitespace_join"
        or origin.get("text_sha256") != text_hash(text) or not origin.get("spans")
        or not re.fullmatch(r"[0-9a-f]{64}", str(origin.get("source_pdf_sha256", "")))):
        raise DescriptiveOriginError("Descriptive text has no supported deterministic source-origin contract.")
    verify_registered_source(repo_root, str(origin["source_file"]), str(origin.get("source_spec_id", "")),
                             str(origin.get("source_revision_id", "")))
    context = source_context(repo_root, str(origin["source_file"]), str(origin["source_pdf_sha256"]))
    fragments = []
    previous = (0, -1)
    for span in origin["spans"]:
        page, start, end = span.get("page"), span.get("start"), span.get("end")
        if (type(page) is not int or not 1 <= page <= len(context["page_texts"])
            or type(start) is not int or type(end) is not int
            or not 0 <= start < end <= len(context["page_texts"][page - 1])
            or (page, start) < previous):
            raise DescriptiveOriginError("Descriptive source spans are invalid or reordered.")
        fragment = context["page_texts"][page - 1][start:end]
        if text_hash(fragment) != span.get("text_sha256"):
            raise DescriptiveOriginError("Descriptive source span differs from its pinned cached revision.")
        fragments.append(fragment)
        previous = (page, end)
    if normalize(" ".join(fragments)) != normalize(text):
        raise DescriptiveOriginError("Descriptive text differs from its verified source derivation.")


def verify_record_origin(repo_root: Path, record: Mapping) -> None:
    if record.get("figure_image") is not None:
        verify_image_only_record(repo_root, record)
        return
    try:
        origin = json.loads(record.get("deterministic_origin_json") or "{}")
    except (TypeError, json.JSONDecodeError) as error:
        raise DescriptiveOriginError("Invalid descriptive origin JSON.") from error
    if (origin.get("source_revision_id") != record.get("source_revision_id")
        or origin.get("source_spec_id") != record.get("source_spec_id")):
        raise DescriptiveOriginError("Descriptive origin belongs to another registered source/revision.")
    source_name = Path(str(record.get("source_file", ""))).name
    if source_name != Path(str(origin.get("source_file", ""))).name:
        raise DescriptiveOriginError("Descriptive origin belongs to a different source file.")
    verify_literal_origin(repo_root, str(record.get("statement", "")), origin)


def verify_image_only_record(repo_root: Path, record: Mapping) -> None:
    from retrieval.source_evidence import verify_cached_figure
    from retrieval.index_store import rag_database_path
    from retrieval.source_context import retrieve_page_evidence
    from graphical_evidence_pilot import CAPTION_RE

    figure = record["figure_image"]
    if (record.get("publication_policy") != "image_only"
        or record.get("statement") != figure.get("caption")
        or figure.get("verification_status") != "MATCHED_CACHED_PAGE_PIXELS"):
        raise DescriptiveOriginError("Figure reuse must contain verified image/caption only, not rewritten figure prose.")
    verify_registered_source(repo_root, figure["source_file"], str(record.get("source_spec_id", "")),
                             str(record.get("source_revision_id", "")))
    if Path(str(record.get("source_file", ""))).name != Path(figure["source_file"]).name:
        raise DescriptiveOriginError("Image source metadata conflicts with its cached source.")
    database = rag_database_path(repo_root)
    try:
        verify_cached_figure(
            database, figure["source_file"], figure["source_pdf_sha256"], int(figure["source_page"]),
            figure["source_region"], Path(figure["path"]), regions=figure.get("image_regions"),
        )
        cached = retrieve_page_evidence(database, figure["source_file"], figure["source_pdf_sha256"], int(figure["source_page"]))
    except (ValueError, OSError) as error:
        raise DescriptiveOriginError("Image source binding is not verified: " + str(error)) from error
    requested = CAPTION_RE.match(figure["caption"])
    if requested is None:
        raise DescriptiveOriginError("Image caption has no source figure/table identity.")
    matches = []
    for block in cached["layout"].get("blocks", []):
        for line in block.get("lines", []):
            found = CAPTION_RE.match(" ".join(span.get("text", "") for span in line.get("spans", [])))
            if found and all(normalize(found[group]).casefold() == normalize(requested[group]).casefold()
                             for group in ("label", "title")):
                matches.append(line)
    if len(matches) != 1:
        raise DescriptiveOriginError("Image caption is not uniquely bound to cached native source layout.")
    box = matches[0]["bbox"]
    x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    regions = figure.get("image_regions") or [{"page": int(figure["source_page"]), "region": figure["source_region"]}]
    containing = [
        part for part in regions if part["page"] == int(figure["source_page"])
        and part["region"][0] <= x <= part["region"][2] and part["region"][1] <= y <= part["region"][3]
    ]
    if len(containing) != 1:
        raise DescriptiveOriginError("Image caption is not bound to exactly one reviewed source region.")


def joined_origin(texts_and_origins: list[tuple[str, dict]]) -> dict:
    return {"rule": RULE, "method": "unique_source_join",
            "parts": [{"text": text, "origin": origin} for text, origin in texts_and_origins]}


def verify_joined_origin(repo_root: Path, text: str, origin: Mapping) -> None:
    if origin.get("rule") != RULE or origin.get("method") != "unique_source_join" or not origin.get("parts"):
        raise DescriptiveOriginError("Inventory text has no deterministic source derivation.")
    pieces = []
    for part in origin["parts"]:
        verify_literal_origin(repo_root, part["text"], part["origin"])
        clean = normalize(part["text"])
        if clean not in pieces:
            pieces.append(clean)
    if text != "; ".join(pieces):
        raise DescriptiveOriginError("Inventory text differs from its source-based composition.")


def registered_contexts(repo_root: Path) -> list[dict]:
    from graphical_evidence_pilot import discover_project_pdfs

    result = []
    for source in discover_project_pdfs(repo_root):
        context = source_context(repo_root, source.relative_path)
        result.append({**context, "source_spec_id": source.source_spec_id,
                       "source_revision_id": source.source_revision_id,
                       "source_kind": source.source_kind})
    return result


def inventory_origin(definition: Mapping, contexts: list[dict]) -> dict:
    text = str(definition.get("function", ""))
    parts = []
    for piece in text.split("; "):
        candidates = []
        for context in contexts:
            try:
                origin = literal_origin(context, piece, source_spec_id=context["source_spec_id"],
                                        source_revision_id=context["source_revision_id"])
            except DescriptiveOriginError:
                continue
            candidates.append(origin)
        if len(candidates) != 1:
            raise DescriptiveOriginError("Inventory function is not uniquely derived from cached source.")
        parts.append((piece, candidates[0]))
    return joined_origin(parts)


def verify_inventory_origin(repo_root: Path, definition: Mapping) -> None:
    if str(definition.get("function", "")).strip():
        try:
            origin = json.loads(definition.get("function_origin_json") or "{}")
        except (TypeError, json.JSONDecodeError) as error:
            raise DescriptiveOriginError("Invalid inventory function origin JSON.") from error
        verify_joined_origin(repo_root, str(definition["function"]), origin)
    for field in ("inputs", "outputs"):
        text = str(definition.get(field, "")).strip()
        if not text or text == "N/A" or text.startswith("User review required:"):
            continue
        try:
            field_origin = json.loads(definition.get(field + "_origin_json") or "{}")
        except (TypeError, json.JSONDecodeError) as error:
            raise DescriptiveOriginError("Invalid inventory " + field + " origin JSON.") from error
        verify_joined_origin(repo_root, text, field_origin)


def verified_inventory_text(definition: Mapping, contexts: list[dict]) -> dict:
    """Do not use unverified stored prose as S2 inference/preview input."""
    result = dict(definition)
    unverified = {}
    for field in ("function", "inputs", "outputs"):
        text = str(definition.get(field, "")).strip()
        if not text or text == "N/A":
            continue
        try:
            origin = inventory_origin({"function": text}, contexts)
        except DescriptiveOriginError as error:
            unverified[field] = {"previous_text": text, "gap": str(error)}
            result[field] = ""
        else:
            result[field + "_origin_json"] = json.dumps(origin, sort_keys=True)
    if unverified:
        result["unverified_text_review_json"] = json.dumps(unverified, sort_keys=True)
    return result


SOURCE_INVENTORY_RULE = "reviewed-source-block-inventory-v1"


def _approved_inventory_records(owner: str, records: list[dict]) -> list[dict]:
    from governed_descriptive_scope import descriptive_scope

    return [
        record for record in records
        if record.get("mapped_block") == owner and record.get("review_decision") == "approved"
        and record.get("origin_status") == "VERIFIED_CACHED_NATIVE_TEXT"
        and record.get("evidence_kind") == "descriptive" and record.get("figure_image") is None
        and descriptive_scope(record) == "block_local"
    ]


def refresh_reviewed_source_inventory(repo_root: Path, profile: dict, records: list[dict]) -> None:
    """Compose retained inventory functions only from currently approved local source text."""
    for owner, definition in profile.get("block_defs", {}).items():
        if definition.get("inventory_discovery_rule") != SOURCE_INVENTORY_RULE:
            continue
        selected = _approved_inventory_records(owner, records)
        for record in selected:
            verify_record_origin(repo_root, record)
        # A source-only function may be retained when no descriptive mapping was its basis.
        if not selected and not definition.get("inventory_source_record_ids"):
            continue
        definition["function"] = "; ".join(dict.fromkeys(normalize(record["statement"]) for record in selected))
        definition["function_origin_json"] = json.dumps(joined_origin([
            (record["statement"], json.loads(record["deterministic_origin_json"])) for record in selected
        ]), sort_keys=True)
        definition["inventory_source_record_ids"] = [record["record_id"] for record in selected]
        definition["function_origin_status"] = (
            "VERIFIED_CACHED_NATIVE_TEXT" if selected else "NOT_CHECKED_NO_VERIFIED_FUNCTION"
        )


def preserve_reviewed_source_blocks(
    repo_root: Path, block_defs: dict, reviewed_defs: dict, records: list[dict], *, contexts: list[dict],
) -> list[dict]:
    """Audit every reviewed/source owner; preserve verified inventory without creating allocations."""
    audit = []
    owners = sorted(set(reviewed_defs) | {
        record["mapped_block"] for record in records if record.get("mapped_block")
        and record.get("evidence_kind") == "descriptive" and record.get("figure_image") is None
    })
    for owner in owners:
        if owner == "Unassigned":
            continue
        if owner in block_defs:
            audit.append({"block": owner, "status": "present_in_requirement_inventory"})
            continue
        previous = reviewed_defs.get(owner)
        if not isinstance(previous, dict):
            audit.append({"block": owner, "status": "excluded_unknown_reviewed_owner"})
            continue
        if str(previous.get("entity_kind") or "").lower() not in {"", "concrete_block"}:
            audit.append({"block": owner, "status": "excluded_non_concrete_entity"})
            continue
        selected = _approved_inventory_records(owner, records)
        gaps = []
        verified = []
        for record in selected:
            try:
                verify_record_origin(repo_root, record)
            except DescriptiveOriginError as error:
                gaps.append({"record_id": record["record_id"], "gap": str(error)})
            else:
                verified.append(record)
        safe = verified_inventory_text(previous, contexts)
        if not verified and not str(safe.get("function") or "").strip():
            audit.append({
                "block": owner, "status": "excluded_no_verified_source", "origin_gaps": gaps,
                "inventory_origin_gaps": {
                    field: value["gap"] for field, value in
                    json.loads(safe.get("unverified_text_review_json") or "{}").items()
                },
            })
            continue
        safe.update(
            inventory_discovery_rule=SOURCE_INVENTORY_RULE,
            inventory_source_record_ids=[record["record_id"] for record in verified],
            candidate_requirement_count=0, candidate_relations={},
        )
        block_defs[owner] = safe
        refresh_reviewed_source_inventory(repo_root, {"block_defs": {owner: safe}}, verified)
        verify_inventory_origin(repo_root, safe)
        audit.append({
            "block": owner, "status": "restored_source_backed_inventory",
            "source_record_ids": safe["inventory_source_record_ids"], "origin_gaps": gaps,
        })
    return audit


def source_inventory_findings(profile: dict) -> list[str]:
    """Reject dropped restored blocks or functions that retain rejected/remapped descriptive text."""
    findings = []
    definitions = profile.get("block_defs", {})
    for entry in profile.get("source_inventory_audit", []):
        if entry.get("status") != "restored_source_backed_inventory":
            continue
        owner = entry["block"]
        if owner not in definitions:
            findings.append("source_inventory_missing_reviewed_block:" + owner)
        elif definitions[owner].get("inventory_discovery_rule") != SOURCE_INVENTORY_RULE:
            findings.append("source_inventory_missing_discovery_binding:" + owner)
    records = profile.get("governed_source_context", {}).get("records", [])
    for owner, definition in definitions.items():
        if definition.get("inventory_discovery_rule") != SOURCE_INVENTORY_RULE:
            continue
        selected = _approved_inventory_records(owner, records)
        bound = definition.get("inventory_source_record_ids", [])
        if not selected and not bound:
            continue
        expected = "; ".join(dict.fromkeys(normalize(record["statement"]) for record in selected))
        if bound != [record["record_id"] for record in selected] or definition.get("function") != expected:
            findings.append("source_inventory_review_composition_mismatch:" + owner)
    return findings
