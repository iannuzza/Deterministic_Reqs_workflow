"""Project-configurable traceability and upstream-reference rules."""

from __future__ import annotations

import re
from pathlib import Path
from collections.abc import Mapping, Sequence


_ID_RE = re.compile(r"^[A-Z][A-Z0-9_-]*$")


def check_snapshot_covers_alignment(
    markdown: str, trace_rows: Sequence[Mapping[str, str]], approved_targets: Mapping[str, str],
    *, document: str = "DRS",
) -> list[str]:
    if document not in {"DRS", "ARS"}:
        raise ValueError("Unsupported snapshot Covers consumer: " + document)
    source_by_id = {row.get(f"{document.lower()}_req_id", ""): row.get("source_req_id", "")
                    for row in trace_rows}
    header = rf"^\s*\*\*\[({document}-REQ-\d{{3}})\]\s+Requirement:\*\*\s*\n"
    blocks = re.findall(header + rf"(.*?)(?=^\s*\*\*\[{document}-REQ-\d{{3}}\]\s+Requirement:\*\*\s*$|\Z)",
                        markdown, flags=re.M | re.S)
    findings = []
    for requirement_id, block in blocks:
        source_id = source_by_id.get(requirement_id)
        covers = re.findall(r"^\s*Covers:\s*(.+?)\s*$", block, flags=re.M)
        if not source_id or approved_targets.get(source_id) != document:
            findings.append(f"{requirement_id} source {source_id} is not allocated to {document} in the approved snapshot")
        if covers != [source_id]:
            findings.append(f"{requirement_id} Covers must reference exactly its approved snapshot source {source_id}")
    return findings


def _repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _source_name(value: str) -> str:
    return Path((value or "").replace("\\", "/")).name.casefold()


def is_direct_upstream_source_id(value: str) -> bool:
    """Classify supplementary IDs by their reference to an approved device block."""
    candidate = (value or "").strip()
    if not candidate:
        return False
    inventory_path = _repo_root() / "artifacts" / "stage2_mirco_arc" / "block_inventory.csv"
    try:
        import csv
        candidate_tokens = re.findall(r"[a-z0-9]+", candidate.casefold())
        with inventory_path.open("r", encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                block = (row.get("Block") or "").strip()
                entity_kind = (row.get("Entity kind") or "concrete_block").strip().casefold()
                if not block or block.casefold() == "unassigned" or entity_kind != "concrete_block":
                    continue
                block_tokens = re.findall(r"[a-z0-9]+", block.casefold())
                width = len(block_tokens)
                if width and any(candidate_tokens[index:index + width] == block_tokens for index in range(len(candidate_tokens) - width + 1)):
                    return True
    except OSError:
        return False
    return False


def is_valid_upstream_reference(value: str) -> bool:
    """Validate one Covers reference without coupling it to a project ID namespace."""
    candidate = (value or "").strip()
    if not candidate or candidate.lower() == "none" or ";" in candidate or "," in candidate:
        return False
    return bool(_ID_RE.fullmatch(candidate)) and (
        bool(re.fullmatch(r"SRS-REQ-\d+", candidate, re.IGNORECASE))
        or is_direct_upstream_source_id(candidate)
    )


def is_srs_requirement_id(value: str) -> bool:
    return bool(re.fullmatch(r"SRS-REQ-\d+", (value or "").strip(), re.IGNORECASE))
