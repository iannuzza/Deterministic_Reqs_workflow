"""Render snapshot-bound matrices and original figures without review fallbacks."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import zipfile
from pathlib import Path
from urllib.parse import quote, unquote
from xml.etree import ElementTree

from frozen_review import resolve_review_bundle
from governed_descriptive_scope import DOCUMENT_SECTIONS, figure_reuse_documents


def reviewed_figure_sections(row: dict) -> dict[str, str | list[str]]:
    value = row.get("publication_sections_json", "")
    if not value:
        return {}
    try:
        sections = json.loads(value)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("Invalid reviewed figure paragraph destinations.") from exc
    documents = figure_reuse_documents(row["reuse_documents"])
    if (not isinstance(sections, dict) or set(sections) != documents
            or not documents <= set(DOCUMENT_SECTIONS)):
        raise ValueError("Reviewed figure paragraph destinations must cover exactly the approved reuse documents.")
    from validate_downstream_coherence import human_label_key
    level = row.get("figure_scope_level", row.get("requirement_scope_level", ""))
    owner = row.get("figure_scope_node", row.get("requirement_scope_node", ""))
    for document, value in sections.items():
        multi = isinstance(value, list)
        if multi and (document != "DRS" or level != "block" or len(value) < 2):
            raise ValueError("Multiple reviewed destinations require a block-scoped DRS figure.")
        values = value if multi else [value]
        if any(not isinstance(section, str) or not section.strip() or section != section.strip()
               for section in values):
            raise ValueError("Reviewed figure paragraph destination is empty or invalid.")
        if len(set(values)) != len(values):
            raise ValueError("Duplicate reviewed figure paragraph destination.")
        owner_sections = 0
        for section in values:
            if section.startswith("block:"):
                if (document not in {"SRS", "ARS", "DRS"} or level != "block"
                        or human_label_key(section.removeprefix("block:")) != human_label_key(owner)):
                    raise ValueError("Reviewed figure paragraph destination conflicts with its approved owner.")
                owner_sections += 1
            elif not re.fullmatch(r"[1-9]\d*(?:\.\d+)*", section):
                raise ValueError("Reviewed figure paragraph destination must identify a numbered paragraph.")
            elif level == "block" and document in {"SRS", "ARS", "DRS"} and not multi:
                raise ValueError("Reviewed block figure requires its approved owner paragraph.")
        if multi and owner_sections != 1:
            raise ValueError("Multiple DRS destinations must include the approved owner paragraph once.")
    return sections


def figure_destinations(payload: dict, document: str, *, block: str = "", domain: str = "") -> list[dict]:
    from validate_downstream_coherence import human_label_key

    selected = []
    for figure in payload["figures"]:
        row = figure["review"]
        documents = figure_reuse_documents(row["reuse_documents"])
        if document not in documents:
            continue
        reviewed_sections = reviewed_figure_sections(row)
        scope_level = (row.get("figure_scope_level", row["requirement_scope_level"])
                       if document in {"SRS", "DRS"} or document in reviewed_sections
                       else row["requirement_scope_level"])
        scope_node = (row.get("figure_scope_node", row["requirement_scope_node"])
                      if document in {"SRS", "DRS"} or document in reviewed_sections
                      else row["requirement_scope_node"])
        revisions = [revision["crop"] for revision in payload.get("crop_revisions", [])
                     if revision["crop"]["figure_id"] == figure.get("figure_id")
                     and revision["crop"]["source_sha256"] == row.get("source_sha256")
                     and figure["candidate_id"] in revision["crop"]["mapping_ids"]]
        if len(revisions) > 1:
            raise ValueError("Conflicting frozen crops for figure: " + figure["candidate_id"])
        if revisions:
            figure = {**figure, "asset_sha256": revisions[0]["asset_sha256"]}
        if document == "IPOS":
            if human_label_key(scope_node) != human_label_key(block):
                continue
            if domain not in {"digital", "analog"}:
                raise ValueError("Approved figure requires an engineering IPOS consumer domain: " + figure["candidate_id"])
        elif scope_level not in {"system", "subsystem"} and not (
            scope_level == "block" and (document == "DRS" or document in reviewed_sections)):
            raise ValueError("Figure placement requires a concrete destination element: " + figure["candidate_id"])
        role = row["reuse_role"]
        if role not in DOCUMENT_SECTIONS.get(document, {}):
            raise ValueError("Unsupported approved figure placement: " + figure["candidate_id"])
        section = reviewed_sections.get(document) or DOCUMENT_SECTIONS.get(document, {}).get(role)
        if not section:
            raise ValueError("Unsupported approved figure placement: " + figure["candidate_id"])
        if (document not in reviewed_sections and document == "SRS" and scope_level == "subsystem"
                and human_label_key(scope_node) == human_label_key("Digital")):
            section = "5"
        if document not in reviewed_sections and document == "DRS" and scope_level == "block":
            if not scope_node.strip():
                raise ValueError("Approved block figure has no destination: " + figure["candidate_id"])
            section = "block:" + scope_node
        selected.append({**figure, "section": section})
    return selected


def validate_ipos_figure_owners(payload: dict, domain: str, inventory_blocks: set[str],
                                materialized_blocks: set[str]) -> None:
    unmaterialized = sorted(name for name in inventory_blocks - materialized_blocks
                            if figure_destinations(payload, "IPOS", block=name, domain=domain))
    if unmaterialized:
        raise ValueError("Approved IPOS figures have no document for: " + ", ".join(unmaterialized))


def materialize_image(payload: dict, figure: dict, output_path: Path, *, image_dir: Path | None = None) -> Path:
    digest = figure["asset_sha256"]
    data = base64.b64decode(payload["assets"][digest], validate=True)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("Frozen figure bytes changed: " + figure["candidate_id"])
    path = (image_dir if image_dir is not None else output_path.parent / "figure_images") / (digest[:24] + ".png")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.read_bytes() != data:
            raise ValueError("Published figure asset changed: " + str(path))
    else:
        path.write_bytes(data)
    return path


def _section_range(lines: list[str], number: str, *, direct_body: bool = False) -> tuple[int, int]:
    headings = [(index, match) for index, line in enumerate(lines)
                if (match := re.match(r"^(#{1,6})\s+(?:\*\*)?(\d+(?:\.\d+)*)\.?\s+", line))]
    if number.startswith("block:"):
        from validate_downstream_coherence import human_label_key
        key = human_label_key(number.removeprefix("block:"))
        matches = [(index, match) for index, match in headings
                   if human_label_key(re.sub(r"\s*\{#[^}]+\}", "", lines[index][match.end():]).strip(" *")) == key]
    else:
        matches = [(index, match) for index, match in headings if match[2] == number]
    if len(matches) != 1:
        raise ValueError("Approved publication section missing or ambiguous: " + number)
    start, heading = matches[0]
    end = next((index for index, match in headings
                if index > start and len(match[1]) <= len(heading[1])), len(lines))
    if direct_body:
        end = next((index for index in range(start + 1, end)
                    if re.match(r"^#{1,6}\s", lines[index])), end)
    return start, end


def publication_figures(payload: dict, document: str, *, block: str = "", domain: str = "") -> list[dict]:
    groups = {}
    for figure in figure_destinations(payload, document, block=block, domain=domain):
        row = figure["review"]
        identity = (row.get("source_file", ""), row.get("source_sha256", ""),
                    figure.get("figure_id", figure["candidate_id"]))
        binding = (row.get("page", ""), row.get("region_bbox_pdf_points", ""),
                   figure["asset_sha256"], figure["caption"])
        if identity not in groups:
            groups[identity] = {**figure, "binding": binding, "mapping_ids": [], "sections": set()}
        group = groups[identity]
        if group["binding"] != binding:
            raise ValueError("Conflicting approved figure panels or captions: " + figure["candidate_id"])
        group["mapping_ids"].append(figure["candidate_id"])
        section = figure["section"]
        group["sections"].add(tuple(sorted(section if isinstance(section, list) else [section])))
    result = []
    for identity, group in groups.items():
        if len(group["sections"]) != 1:
            raise ValueError("Figure requires reviewed primary placement: " + ", ".join(group["mapping_ids"]))
        group["mapping_ids"] = sorted(group["mapping_ids"])
        sections = next(iter(group["sections"]))
        for section in sections:
            anchor_identity = identity if len(sections) == 1 else (*identity, section)
            anchor = "figure-" + hashlib.sha256(json.dumps(anchor_identity).encode()).hexdigest()[:20]
            result.append({**group, "section": section, "anchor": anchor})
    return result


def figure_source_context(repo_root: Path, payload: dict, document: str) -> list[dict]:
    """Select literal frozen uses with an authored reference to the exact figure."""
    from descriptive_text_origin import verify_record_origin
    from governed_descriptive_scope import descriptive_uses, shared_scope_findings

    figures = publication_figures(payload, document)
    profile = payload.get("architecture_profile", {})
    records = profile.get("governed_source_context", {}).get("records", [])
    numbers = {}
    for figure in figures:
        number = re.match(r"^Figure\s+(\d+)\b", figure["caption"], re.I)
        if number:
            key = (figure["review"].get("source_file"), figure["review"].get("source_sha256"), number[1])
            numbers.setdefault(key, []).append(figure.get("figure_id", figure["candidate_id"]))
    audit = []
    for figure in figures:
        row = figure["review"]
        entry = {"figure_id": figure.get("figure_id", figure["candidate_id"]), "anchor": figure["anchor"],
                 "caption": figure["caption"], "mapping_ids": figure["mapping_ids"],
                 "status": "GAP", "reason": "no_approved_direct_source_paragraph",
                 "excerpt": "", "source_record_id": "", "use_id": "", "rejected_candidates": []}
        number = re.match(r"^Figure\s+(\d+)\b", figure["caption"], re.I)
        if not number or len(numbers[(row.get("source_file"), row.get("source_sha256"), number[1])]) != 1:
            entry["reason"] = "missing_or_ambiguous_native_figure_number"
            audit.append(entry)
            continue
        reference = re.compile(r"\bFigure\s+" + re.escape(number[1]) + r"\b", re.I)
        candidates = []
        for record in records:
            if (record.get("review_decision") != "approved"
                    or record.get("evidence_kind") != "descriptive"
                    or record.get("publication_policy") == "image_only"
                    or not record.get("source_file") or not record.get("source_revision_fingerprint")
                    or record.get("source_revision_fingerprint") != row.get("source_sha256")
                    or Path(str(record.get("source_file", "")).replace("\\", "/")).name
                    != Path(str(row.get("source_file", "")).replace("\\", "/")).name
                    or not reference.search(str(record.get("statement", "")))):
                continue
            try:
                if hashlib.sha256(record["statement"].encode("utf-8")).hexdigest() != record.get("content_sha256"):
                    raise ValueError("Frozen source paragraph text hash changed.")
                findings = shared_scope_findings(record, records, profile.get("block_defs", {}))
                if findings:
                    raise ValueError("; ".join(findings))
                verify_record_origin(repo_root, record)
                for use in descriptive_uses(record):
                    if (use["document"] != document or use["role"] != row["reuse_role"]
                            or use.get("block", "")):
                        continue
                    excerpt = record["statement"][use["start"]:use["end"]]
                    if not reference.search(excerpt):
                        continue
                    if re.search(r"\b(?:shall|must|required to|Covers:)\b|^\s*#|\|", excerpt, re.I | re.M):
                        raise ValueError("Source excerpt is normative or structural, not descriptive.")
                    candidates.append({"excerpt": excerpt, "source_record_id": record["record_id"],
                                       "use_id": use["use_id"], "source_file": record["source_file"],
                                       "source_revision_sha256": record["source_revision_fingerprint"],
                                       "source_spec_id": record["source_spec_id"],
                                       "source_revision_id": record["source_revision_id"]})
            except (ValueError, OSError, KeyError, TypeError) as exc:
                entry["rejected_candidates"].append({"source_record_id": record.get("record_id", ""),
                                                     "reason": str(exc)})
        if len(candidates) == 1 and not entry["rejected_candidates"]:
            entry.update(candidates[0], status="SELECTED", reason="approved_frozen_native_figure_reference")
        elif candidates:
            entry["reason"] = "ambiguous_or_unverified_source_paragraph"
        elif entry["rejected_candidates"]:
            entry["reason"] = "unverified_or_unsupported_source_paragraph"
        audit.append(entry)
    return audit


def render_figures(lines: list[str], payload: dict, output_path: Path, document: str,
                   *, block: str = "", domain: str = "", source_context: list[dict] | None = None) -> list[str]:
    output = list(lines)
    index_heading_re = re.compile(r"^(#{2,6})\s+(?:\*\*)?List of figures(?:\*\*)?(?:\s+\{#[^}]+\})?\s*$")
    placeholders = [(position, match) for position, line in enumerate(output)
                    if (match := index_heading_re.fullmatch(line))]
    if placeholders:
        if len(placeholders) != 1 or placeholders[0][1][1] != "####":
            raise ValueError("Figure publication requires one empty navigation placeholder.")
        start = placeholders[0][0]
        end = next((position for position in range(start + 1, len(output))
                    if re.match(r"^#{1,6}\s", output[position])), len(output))
        if any(line.strip() for line in output[start + 1:end]):
            raise ValueError("Figure publication must run once on fresh generated Markdown.")
    figures = publication_figures(payload, document, block=block, domain=domain)
    placements = []
    resolved = set()
    for figure in figures:
        start, end = _section_range(output, figure["section"], direct_body=True)
        key = (figure["review"].get("source_file", ""), figure["review"].get("source_sha256", ""),
               figure.get("figure_id", figure["candidate_id"]), start)
        if key in resolved:
            raise ValueError("Reviewed figure destinations resolve to the same paragraph: " + figure["candidate_id"])
        resolved.add(key)
        placements.append((end, figure))
    ordered = sorted(placements, key=lambda value: (value[0], value[1]["anchor"]))
    index = ["## List of figures {#list-of-figures}", ""]
    for _end, figure in ordered:
        anchor = figure["anchor"]
        caption = figure["caption"].replace("[", r"\[").replace("]", r"\]")
        index.append(f"- [{caption}](#{anchor})")
    if not figures:
        index.append("No approved figures are assigned to this document.")
    index.append("")
    for end, figure in reversed(ordered):
        image = materialize_image(payload, figure, output_path)
        relative = quote(os.path.relpath(image, output_path.parent).replace("\\", "/"), safe="/")
        anchor = figure["anchor"]
        caption = figure["caption"].replace("[", r"\[").replace("]", r"\]")
        mappings = ",".join(figure["mapping_ids"])
        context = next((entry for entry in source_context or [] if entry["anchor"] == anchor
                        and entry["status"] == "SELECTED"), None)
        introduction = (["", "<!-- figure-source-context: " + context["source_record_id"]
                         + "::" + context["use_id"] + " -->", "", *context["excerpt"].splitlines(), ""]
                        if context else [])
        output[end:end] = ["", f"<!-- figure-mappings: {mappings} -->", "", *introduction,
                   f"![](<{relative}>)", "", f"[{caption}]{{#{anchor}}}", ""]
    if placeholders:
        start = next(position for position, line in enumerate(output) if index_heading_re.fullmatch(line))
        end = next((position for position in range(start + 1, len(output))
                    if re.match(r"^#{1,6}\s", output[position])), len(output))
        index[0] = "#### **List of figures** {#list-of-figures}"
        output[start:end] = index
    else:
        first_content = next((position for position, line in enumerate(output)
                              if re.match(r"^#{1,6}\s+(?:\*\*)?1\.?\s+", line)), len(output))
        output[first_content:first_content] = index
    return output


def strip_generated_figures(lines: list[str], known_figures: list[dict]) -> list[str]:
    """Remove only complete, identified generated figure groups and index entries."""
    known = {figure["anchor"]: figure for figure in known_figures}
    output = list(lines)
    for index in range(len(output) - 1, -1, -1):
        if not output[index].startswith("<!-- figure-mappings: "):
            continue
        end = index + 1
        while end < len(output) and not output[end].strip():
            end += 1
        if end >= len(output) or not re.fullmatch(r"!\[\]\(<[^>]+>\)", output[end]):
            raise ValueError("Unrecognized generated figure image after mapping marker.")
        end += 1
        while end < len(output) and not output[end].strip():
            end += 1
        caption = re.fullmatch(r"\[(.*)\]\{#(figure-[a-f0-9]+)\}", output[end]) if end < len(output) else None
        if caption is None or caption[2] not in known:
            raise ValueError("Unrecognized generated figure caption or source identity.")
        figure = known[caption[2]]
        expected_caption = figure["caption"].replace("[", r"\[").replace("]", r"\]")
        if caption[1] != expected_caption:
            raise ValueError("Generated figure caption differs from its frozen baseline.")
        marker = "<!-- figure-mappings: " + ",".join(figure["mapping_ids"]) + " -->"
        if output[index] != marker:
            raise ValueError("Generated figure mapping marker differs from its frozen baseline.")
        del output[index:end + 1]
    indexes = [index for index, line in enumerate(output)
               if re.fullmatch(r"(?:## List of figures|#### \*\*List of figures\*\*) \{#list-of-figures\}", line)]
    if len(indexes) != 1:
        raise ValueError("Existing IPOS requires exactly one generated figure index.")
    start = indexes[0]
    end = next((index for index in range(start + 1, len(output))
                if re.match(r"^#{1,6}\s", output[index])), len(output))
    for line in output[start + 1:end]:
        if not line.strip() or line == "No approved figures are assigned to this document.":
            continue
        match = re.fullmatch(r"- \[.*\]\(#(figure-[a-f0-9]+)\)", line)
        if match is None or match[1] not in known:
            raise ValueError("Unknown content in the generated figure index; refusing removal.")
    output[start:end] = [output[start], ""]
    if any(re.match(r"!\[", line) for line in output):
        raise ValueError("Unbound image outside generated figure groups; review required.")
    return output


def technical_figure_projection(lines: list[str], known_figures: list[dict]) -> str:
    return "\n".join(line.rstrip() for line in strip_generated_figures(lines, known_figures) if line.strip())


def refresh_ipos_figures(
    lines: list[str], payload: dict, baseline: dict, output_path: Path, *, block: str,
) -> list[str]:
    old = publication_figures(baseline, "IPOS", block=block, domain="digital")
    stripped = strip_generated_figures(lines, old)
    refreshed = render_figures(stripped, payload, output_path, "IPOS", block=block, domain="digital")
    new = publication_figures(payload, "IPOS", block=block, domain="digital")
    if technical_figure_projection(lines, old) != technical_figure_projection(refreshed, new):
        raise ValueError("Image integration changed existing IPOS technical content: " + block)
    return refreshed


def render_xbar_matrix(rows: list[dict], approved_ids: set[str]) -> list[str]:
    cells = {}
    for row in rows:
        ids = {value.strip() for value in str(row.get("Requirement IDs") or "").split(";") if value.strip()}
        if not ids:
            continue
        source = str(row.get("From block") or "").strip()
        destination = str(row.get("To block") or "").strip()
        if not source or not destination or not ids <= approved_ids:
            raise ValueError("XBAR connection is outside approved snapshot requirement scope.")
        cells.setdefault((source, destination), set()).update(ids)
    if not cells:
        return ["No approved XBAR connections are assigned to this snapshot.", ""]
    sources = list(dict.fromkeys(source for source, _destination in cells))
    destinations = list(dict.fromkeys(destination for _source, destination in cells))
    def escape(value: str) -> str:
        return value.replace("|", r"\|").replace("\n", " ")
    lines = ["| Source / Destination | " + " | ".join(map(escape, destinations)) + " |",
             "| --- | " + " | ".join("---" for _ in destinations) + " |"]
    for source in sources:
        lines.append("| " + escape(source) + " | " + " | ".join(
            "; ".join(escape(identity) for identity in sorted(cells.get((source, destination), ())))
            for destination in destinations) + " |")
    return [*lines, ""]


def render_xbar_subsection(lines: list[str], rows: list[dict], approved_ids: set[str]) -> list[str]:
    from workflow_routing import spec_anchor_slug
    start, end = _section_range(lines, "3")
    if any(re.match(r"^#{1,6}\s+.*\bXBAR Connection Matrix\b", line) for line in lines[start + 1:end]):
        raise ValueError("XBAR matrix publication requires fresh generated Markdown.")
    if any(re.match(r"^#{1,6}\s+(?:\*\*)?3\.1(?:\s|\.)", line) for line in lines[start + 1:end]):
        raise ValueError("XBAR 3.1 requires Main Functions and following subsections to start at 3.2.")
    insertion = next((index for index in range(start + 1, end)
                      if re.match(r"^#{1,6}\s", lines[index])), end)
    level = len(re.match(r"^#+", lines[start])[0]) + 1
    title = "3.1 XBAR Connection Matrix"
    heading = f"{'#' * level} **{title}** {{#{spec_anchor_slug(title)}}}"
    output = list(lines)
    output[insertion:insertion] = ["", heading, "", *render_xbar_matrix(rows, approved_ids)]
    return output


def publish_spec(repo_root: Path, snapshot_id: str, markdown_path: Path, document: str,
                 *, block: str = "", domain: str = "", xbar_rows: list[dict] | None = None,
                 approved_connection_ids: set[str] | None = None,
                 frozen_payload: dict | None = None) -> None:
    payload = resolve_review_bundle(repo_root, snapshot_id) if frozen_payload is None else frozen_payload
    lines = markdown_path.read_text(encoding="utf-8").splitlines()
    if xbar_rows is not None:
        lines = render_xbar_subsection(lines, xbar_rows, approved_connection_ids or set())
    context = figure_source_context(repo_root, payload, document) if document == "SRS" else []
    lines = render_figures(lines, payload, markdown_path, document, block=block, domain=domain,
                           source_context=context)
    markdown_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if document == "SRS":
        report = markdown_path.with_name(markdown_path.stem + "_figure_context_report.json")
        gaps = sum(entry["status"] == "GAP" for entry in context)
        report.write_text(json.dumps({"snapshot_id": snapshot_id, "document": document,
                                     "authority": False, "gap_count": gaps, "figures": context},
                                    indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"Figure source context: {len(context) - gaps}/{len(context)} selected; "
              f"{gaps} explicit gaps. Report: {report}")


def _sysml_figure_links(payload: dict, path: Path, model_dir: Path, document: str, *,
                        block: str = "", domain: str = "", documentary_owner: str = ""):
    seen = set()
    for figure in figure_destinations(payload, document, block=block, domain=domain):
        asset = model_dir / "figure_images" / (figure["asset_sha256"][:24] + ".png")
        relative = quote(os.path.relpath(asset, path.parent).replace("\\", "/"), safe="/")
        caption = figure["caption"]
        if documentary_owner:
            caption = f"{documentary_owner} (IPOS documentation only): {caption}"
        caption = caption.replace("*/", "* /").replace("[", r"\[").replace("]", r"\]")
        link = f"doc /* [{caption}](<{relative}>) */;"
        if link not in seen:
            seen.add(link)
            yield figure, asset, link


def _sysml_documentary_owners(payload: dict, scope, domain: str):
    from ipos_documentation import descriptive_blocks
    from validate_downstream_coherence import human_label_key

    modeled = {human_label_key(block.name) for block in scope.blocks}
    return [owner for owner in sorted(descriptive_blocks(payload.get("architecture_profile", {}), domain))
            if human_label_key(owner) not in modeled]


def _sysml_subsystem_figure_links(payload: dict, path: Path, model_dir: Path, document: str,
                                  scope, domain: str):
    yield from _sysml_figure_links(payload, path, model_dir, document)
    for owner in _sysml_documentary_owners(payload, scope, domain):
        yield from _sysml_figure_links(payload, path, model_dir, "IPOS", block=owner, domain=domain,
                                      documentary_owner=owner)


def sysml_figure_documentation(payload: dict, output_path: Path, document: str, *,
                               model_dir: Path, block: str = "", domain: str = "", scope=None) -> list[str]:
    if scope is not None:
        links = _sysml_subsystem_figure_links(payload, output_path, model_dir, document, scope, domain)
    else:
        links = _sysml_figure_links(payload, output_path, model_dir, document, block=block, domain=domain)
    lines = []
    for figure, asset, link in links:
        materialize_image(payload, figure, output_path, image_dir=asset.parent)
        lines.append("        " + link)
    return lines


def validate_figure_model_scope(payload: dict, scope) -> None:
    from validate_downstream_coherence import human_label_key

    blocks = {human_label_key(block.name): block for block in scope.blocks}
    documentary = {human_label_key(name) for domain in ("digital", "analog")
                   for name in _sysml_documentary_owners(payload, scope, domain)}
    for figure in payload["figures"]:
        row = figure["review"]
        if "IPOS" not in figure_reuse_documents(row["reuse_documents"]):
            continue
        owner = (row.get("figure_scope_node", row["requirement_scope_node"])
                 if "IPOS" in reviewed_figure_sections(row) else row["requirement_scope_node"])
        if human_label_key(owner) in documentary:
            continue
        block = blocks.get(human_label_key(owner))
        if block is None or block.target not in {"Digital IPOS", "Analog IPOS"}:
            raise ValueError("Approved figure targets an unmaterialized or conflicting IPOS scope: " + figure["candidate_id"])


def _sysml_part_figure_links(text: str, definition: str) -> set[str]:
    # Match generated definitions, ignoring braces in comments and string literals.
    tokens = re.finditer(
        r'//[^\r\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'
        r'\bpart\s+def\s+([A-Za-z_]\w*)\s*\{|\bdoc\s+(/\*[\s\S]*?\*/)\s*;|[{}]',
        text,
    )
    depth = 0
    owner_depth = None
    links = set()
    for token in tokens:
        if token[1]:
            depth += 1
            if token[1] == definition:
                owner_depth = depth
        elif token[2] and depth == owner_depth:
            links.add(token[0])
        elif token[0] == "{":
            depth += 1
        elif token[0] == "}":
            if depth == owner_depth:
                return links
            depth -= 1
    return set()


def validate_sysml_publication(repo_root: Path, snapshot_id: str, scope, *,
                               frozen_payload: dict | None = None) -> None:
    payload = resolve_review_bundle(repo_root, snapshot_id) if frozen_payload is None else frozen_payload
    validate_figure_model_scope(payload, scope)
    model_dir = scope.system_path.parent
    models = [
        (scope.system_path, scope.system_definition, _sysml_figure_links(payload, scope.system_path, model_dir, "SRS")),
        (scope.system_path, "AnalogSubsystem",
         _sysml_subsystem_figure_links(payload, scope.system_path, model_dir, "ARS", scope, "analog")),
        (scope.digital_path, "DigitalSubsystem",
         _sysml_subsystem_figure_links(payload, scope.digital_path, model_dir, "DRS", scope, "digital")),
    ]
    models.extend((block.path, block.definition, _sysml_figure_links(
        payload, block.path, model_dir, "IPOS", block=block.name,
        domain="digital" if block.target == "Digital IPOS" else "analog")) for block in scope.blocks)
    digests: dict[Path, str] = {}
    for path, definition, links in models:
        expected = list(links)
        if not expected:
            continue
        actual = _sysml_part_figure_links(path.read_text(encoding="utf-8"), definition)
        for figure, asset, link in expected:
            if link not in actual or not asset.is_file():
                raise ValueError(f"SysML approved image link or asset missing for {definition}: {figure['candidate_id']}")
            if asset not in digests:
                digests[asset] = hashlib.sha256(asset.read_bytes()).hexdigest()
            if digests[asset] != figure["asset_sha256"]:
                raise ValueError("SysML image differs from frozen bytes: " + figure["candidate_id"])


def spec_publication_findings(repo_root: Path, snapshot_id: str, markdown_path: Path,
                              docx_path: Path, document: str, *, block: str = "", domain: str = "") -> list[str]:
    from snapshot_manager import SnapshotError

    try:
        validate_spec_publication(repo_root, snapshot_id, markdown_path, docx_path, document,
                                  block=block, domain=domain)
    except (SnapshotError, ValueError, OSError, KeyError, zipfile.BadZipFile, ElementTree.ParseError) as exc:
        return [f"{document} figure publication: {exc}"]
    return []


def validate_spec_publication(repo_root: Path, snapshot_id: str, markdown_path: Path,
                              docx_path: Path, document: str, *, block: str = "", domain: str = "",
                              frozen_payload: dict | None = None) -> None:
    payload = resolve_review_bundle(repo_root, snapshot_id) if frozen_payload is None else frozen_payload
    figures = publication_figures(payload, document, block=block, domain=domain)
    source_context = figure_source_context(repo_root, payload, document) if document == "SRS" else []
    markdown = markdown_path.read_text(encoding="utf-8")
    if len(re.findall(r"^(?:## List of figures|#### \*\*List of figures\*\*) \{#list-of-figures\}$", markdown, re.M)) != 1:
        raise ValueError("Missing or duplicated figure index: " + str(markdown_path))
    lines = markdown.splitlines()
    image_matches = list(re.finditer(r"!\[[^\n]*\]\(<([^>]+)>\)", markdown))
    if len(image_matches) != len(figures):
        raise ValueError("Published figure count differs from approved destination count.")
    with zipfile.ZipFile(docx_path) as archive:
        body = ElementTree.fromstring(archive.read("word/document.xml"))
        relationships = ElementTree.fromstring(archive.read("word/_rels/document.xml.rels"))
        word = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        drawing = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
        relation = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
        targets = {entry.get("Id"): entry.get("Target") for entry in relationships}
        bookmarks = {entry.get(word + "name") for entry in body.iter(word + "bookmarkStart")}
        anchors = {entry.get(word + "anchor") for entry in body.iter(word + "hyperlink")}
        embedded = []
        for blip in body.iter(drawing + "blip"):
            target = targets.get(blip.get(relation + "embed"), "")
            if not target.startswith("media/"):
                raise ValueError("Published figure is not an embedded original image.")
            embedded.append(hashlib.sha256(archive.read("word/" + target)).hexdigest())
        if sorted(embedded) != sorted(figure["asset_sha256"] for figure in figures):
            raise ValueError("DOCX original-image coverage differs from frozen destinations.")
        docx_text = " ".join(entry.text or "" for entry in body.iter(word + "t"))
        docx_body = body.find(word + "body")
        if docx_body is None:
            raise ValueError("Published DOCX has no document body.")
        docx_children = list(docx_body)
        docx_lines = []
        for paragraph in docx_children:
            style = paragraph.find(word + "pPr/" + word + "pStyle")
            level = re.fullmatch(r"Heading([1-6])", style.get(word + "val", "")) if style is not None else None
            text = "".join(node.text or "" for node in paragraph.iter(word + "t"))
            docx_lines.append("#" * int(level[1]) + " " + text if level else "")
        for figure in figures:
            anchor = figure["anchor"]
            if anchor not in bookmarks or anchor not in anchors:
                raise ValueError("DOCX figure bookmark/index target missing: " + figure["candidate_id"])
            caption_paragraphs = [paragraph for paragraph in body.iter(word + "p")
                                  if any(node.get(word + "name") == anchor
                                         for node in paragraph.iter(word + "bookmarkStart"))]
            if (len(caption_paragraphs) != 1
                    or caption_paragraphs[0].find(word + "pPr/" + word + "jc") is None
                    or caption_paragraphs[0].find(word + "pPr/" + word + "jc").get(word + "val") != "center"):
                raise ValueError("Published figure caption is not centered: " + figure["candidate_id"])
            caption = figure["caption"].replace("[", r"\[").replace("]", r"\]")
            heading = f"[{caption}]{{#{anchor}}}"
            if lines.count(heading) != 1 or f"[{caption}](#{anchor})" not in markdown:
                raise ValueError("Markdown figure caption/index target missing: " + figure["candidate_id"])
            mapping_marker = "<!-- figure-mappings: " + ",".join(figure["mapping_ids"]) + " -->"
            start, end = _section_range(lines, figure["section"], direct_body=True)
            if lines[start:end].count(mapping_marker) != 1:
                raise ValueError("Published figure mapping coverage changed: " + figure["candidate_id"])
            if not start < lines.index(heading) < end:
                raise ValueError("Figure outside approved section: " + figure["candidate_id"])
            start, end = _section_range(docx_lines, figure["section"], direct_body=True)
            if not start < docx_children.index(caption_paragraphs[0]) < end:
                raise ValueError("DOCX figure outside approved section: " + figure["candidate_id"])
            if " ".join(figure["caption"].split()) not in " ".join(docx_text.split()):
                raise ValueError("DOCX original caption missing: " + figure["candidate_id"])
            context = next((entry for entry in source_context if entry["anchor"] == anchor
                            and entry["status"] == "SELECTED"), None)
            if context:
                marker = ("<!-- figure-source-context: " + context["source_record_id"]
                          + "::" + context["use_id"] + " -->")
                expected = marker + "\n\n" + context["excerpt"] + "\n\n" + heading
                if expected not in markdown or " ".join(context["excerpt"].split()) not in " ".join(docx_text.split()):
                    raise ValueError("Frozen pre-figure source excerpt is missing or changed: " + figure["candidate_id"])
    for match in image_matches:
        path = (markdown_path.parent / unquote(match[1])).resolve()
        if not path.is_relative_to(markdown_path.parent.resolve()) or not path.is_file():
            raise ValueError("Published figure link is not a portable local asset.")
        if hashlib.sha256(path.read_bytes()).hexdigest() not in payload["assets"]:
            raise ValueError("Published figure bytes differ from frozen original.")