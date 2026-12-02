"""Validation of reviewed documentary IPOS figure destinations."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path

DESCRIPTIVE_STATUS = "Descriptive-only IPOS: no approved normative requirements; not assessed as RTL-ready."


def apply_approved_documentation(repo_root: Path, profile: dict) -> dict:
    path = repo_root / "config/approved_ipos_documentation.json"
    if not path.is_file():
        return profile
    for block, plan in json.loads(path.read_text(encoding="utf-8")).items():
        definition = profile["block_defs"][block]
        if definition.get("ipos_documentation", plan) != plan:
            raise ValueError("Conflicting approved IPOS documentary plans: " + block)
        definition["ipos_documentation"] = plan
        documentation_plan(profile, block, plan["domain"])
    return profile


def documentation_plan(profile: Mapping, block: str, domain: str) -> dict:
    from validate_downstream_coherence import human_label_key

    definitions = [(name, value) for name, value in profile.get("block_defs", {}).items()
                   if human_label_key(name) == human_label_key(block)]
    if len(definitions) != 1:
        raise ValueError("IPOS documentary owner is missing or ambiguous: " + block)
    name, definition = definitions[0]
    plan = definition.get("ipos_documentation")
    if plan is None:
        return {}
    if (not isinstance(plan, dict) or plan.get("mode") not in {"descriptive_only", "normative"}
            or plan.get("domain") not in {"digital", "analog"}
            or not str(plan.get("reviewed_by", "")).strip()
            or not str(plan.get("reviewed_at", "")).strip()):
        raise ValueError("IPOS documentary scope requires an explicit reviewed mode/domain: " + name)
    if plan["domain"] != domain:
        return {}
    if definition.get("entity_kind", "concrete_block") != "concrete_block":
        raise ValueError("IPOS documentary scope requires an approved concrete block: " + name)
    records = {record["record_id"]: record for record in
               profile.get("governed_source_context", {}).get("records", ())}
    sections = plan.get("sections", [])
    groups = plan.get("function_groups", [])
    if not isinstance(sections, list) or not isinstance(groups, list):
        raise ValueError("Invalid documentary sections/function groups: " + name)
    seen = set()
    for section in sections:
        number = section.get("number", "")
        if (not re.fullmatch(r"1\.(?:1|2|4(?:\.[1-9]\d*)?)", number)
                or number in seen or not section.get("title", "").strip()):
            raise ValueError("Invalid or duplicate documentary paragraph: " + str(number))
        seen.add(number)
        if not section.get("sources") and not section.get("figure_ids"):
            raise ValueError("Documentary paragraph has no approved evidence: " + number)
        for use in section.get("sources", []):
            record = records.get(use.get("record_id"))
            if (record is None or record.get("review_decision") != "approved"
                    or record.get("evidence_scope") != "block_local"
                    or human_label_key(record.get("mapped_block", "")) != human_label_key(name)
                    or record.get("domain") != domain):
                raise ValueError("Documentary paragraph requires approved same-owner source evidence: " + number)
            start, end = use.get("start"), use.get("end")
            text = record["statement"]
            if (type(start) is not int or type(end) is not int or not 0 <= start < end <= len(text)
                    or text[start:end] != text[start:end].strip()):
                raise ValueError("Documentary source excerpt boundaries are invalid: " + number)
            if re.search(r"\b(?:shall|must|required to)\b", text[start:end], re.I):
                raise ValueError("Descriptive-only prose must not introduce normative requirements: " + number)
    if plan["mode"] == "descriptive_only" and not {"1.1", "1.2"} <= seen:
        raise ValueError("Descriptive IPOS requires supported 1.1 and 1.2 paragraphs: " + name)
    if plan["mode"] == "descriptive_only" and any(
            not section.get("sources") for section in sections if section["number"] in {"1.1", "1.2"}):
        raise ValueError("Descriptive IPOS purpose and scope require approved text, not only images: " + name)
    source_ids = set()
    for group in groups:
        if not group.get("title", "").strip() or not group.get("source_ids"):
            raise ValueError("Functional grouping requires a label and approved source identities: " + name)
        if source_ids.intersection(group["source_ids"]):
            raise ValueError("One source cannot silently authorize conflicting function groups: " + name)
        source_ids.update(group["source_ids"])
    return plan


def descriptive_blocks(profile: Mapping, domain: str) -> dict[str, dict]:
    result = {}
    for name in profile.get("block_defs", {}):
        plan = documentation_plan(profile, name, domain)
        if plan.get("mode") == "descriptive_only":
            result[name] = plan
    return result


def validate_documentary_figure_bindings(payload: Mapping) -> None:
    from snapshot_publication import figure_destinations

    for domain in ("digital", "analog"):
        for owner, plan in descriptive_blocks(payload["architecture_profile"], domain).items():
            actual = {(figure["figure_id"], figure["section"])
                      for figure in figure_destinations(payload, "IPOS", block=owner, domain=domain)}
            expected = {(identity, section["number"]) for section in plan["sections"]
                        for identity in section.get("figure_ids", ())}
            if expected != actual:
                raise ValueError(f"Documentary figure placement differs from approved review for {owner}: "
                                 f"missing={sorted(expected - actual)}, extra={sorted(actual - expected)}")


def documentary_lines(profile: Mapping, block: str, domain: str) -> list[str]:
    plan = documentation_plan(profile, block, domain)
    if plan.get("mode") != "descriptive_only":
        raise ValueError("A descriptive-only IPOS requires an approved opt-in: " + block)
    records = {record["record_id"]: record for record in profile["governed_source_context"]["records"]}
    lines = []
    for section in plan["sections"]:
        number = section["number"]
        if number.startswith("1.4.") and "### 1.4 Supported block functions" not in lines:
            lines.extend(["### 1.4 Supported block functions", ""])
        lines.extend([("#### " if number.count(".") > 1 else "### ") + number + " " + section["title"], ""])
        for use in section.get("sources", []):
            text = records[use["record_id"]]["statement"][use["start"]:use["end"]]
            lines.extend(["<!-- approved-documentary-source: " + use["record_id"]
                          + f" [{use['start']}:{use['end']}] -->", "", text, ""])
    return lines


def validate_documentary_output(profile: Mapping, block: str, domain: str, markdown: Path,
                                *, snapshot_id: str) -> list[str]:
    from workflow_routing import _document_snapshot_id
    from spec_document_contract import drs_document_events

    plan = documentation_plan(profile, block, domain)
    if plan.get("mode") != "descriptive_only":
        return ["descriptive_ipos_opt_in_missing"]
    findings = []
    if _document_snapshot_id(markdown) != snapshot_id:
        findings.append("descriptive_ipos_snapshot_mismatch")
    records = {record["record_id"]: record for record in profile["governed_source_context"]["records"]}
    for path in (markdown, markdown.with_suffix(".docx")):
        if not path.is_file():
            findings.append("descriptive_ipos_artifact_missing:" + path.name)
            continue
        by_number = {}
        current = ""
        events = drs_document_events(path)
        document_text = " ".join(event.get("text", "") for event in events)
        if DESCRIPTIVE_STATUS not in document_text:
            findings.append("descriptive_ipos_status_missing:" + path.suffix)
        if ("Covers:" in document_text or any(
                re.match(r"^(?:\*\*)?\[?IPOS-[A-Z0-9-]+-\d{3}\]?", event.get("text", ""))
                for event in events)):
            findings.append("descriptive_ipos_normative_content_not_allowed:" + path.suffix)
        for event in events:
            if event["kind"] == "heading":
                match = re.match(r"^(1\.\d+(?:\.\d+)*)\s+", event["text"])
                current = match[1] if match else ""
            elif event["kind"] == "paragraph" and current:
                by_number.setdefault(current, []).append(event["text"])
        for section in plan["sections"]:
            actual = " ".join(" ".join(by_number.get(section["number"], [])).split())
            for use in section.get("sources", []):
                expected = " ".join(records[use["record_id"]]["statement"][use["start"]:use["end"]].split())
                if expected not in actual:
                    findings.append("descriptive_ipos_source_or_paragraph_changed:" + path.suffix + ":" + section["number"])
    return findings
