"""Source-bound phase inventory preservation; no image inference or authored facts."""

from __future__ import annotations

import hashlib
import re
import unicodedata

RULE_ID = "source-phase-inventory-v1"
_ITEM = r"[A-Za-z][A-Za-z0-9_]*(?:/[A-Za-z][A-Za-z0-9_]*)*"
_LIST = re.compile(_ITEM + r"(?:(?:\s*,\s*|\s+(?:and|or)\s+)" + _ITEM + r"){1,}", re.I)
_PHASE = re.compile(
    r"(?m)^[ \t]*(?:[o\u2022-][ \t]+)?(?P<name>[A-Za-z][A-Za-z0-9_ /-]{0,40}):[ \t]*where\b",
    re.I,
)
_MEASUREMENT = re.compile(r"\b(?:measurements?|measures|acquisitions?)\b", re.I)


class PhaseInventoryGap(ValueError):
    """The source cannot establish one unambiguous phase-scoped inventory."""


def _plain(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


def _members(groups: list[str]) -> set[str]:
    return {member.casefold() for group in groups for member in group.split("/")}


def _split_list(text: str) -> list[str]:
    return [value.strip() for value in re.split(r"\s*,\s*|\s+(?:and|or)\s+", text, flags=re.I) if value.strip()]


def derive_phase_inventory(records: list[dict]) -> dict:
    phases, inventories = [], []
    for record in records:
        text = record["text"]
        for start in _PHASE.finditer(text):
            ending = re.search(r"\.(?:\s|$)", text[start.end():])
            if ending is None:
                raise PhaseInventoryGap("A source phase definition has no complete sentence boundary.")
            end = start.end() + ending.end()
            body = _plain(text[start.end():end])
            active = re.search(
                r"\ball\b[^.!?]{0,65}\b(?:measurements?|measures|acquisitions?)\b"
                r"(?P<qualifier>[^.!?]{0,50})\b(?:executed|performed|acquired)\b", body, re.I,
            )
            terminal = re.search(r"\b(?:measurements?|measures|acquisitions?)\b[^.!?]{0,40}\b(?:finished|complete|completed)\b",
                                 body, re.I)
            if active and not re.search(r"\b(?:not|never|no)\b", active["qualifier"], re.I):
                role = "all_configured_measurements"
            elif terminal:
                role = "measurement_complete"
            else:
                continue
            phases.append({
                "name": _plain(start["name"]), "role": role, "record_id": record["record_id"],
                "definition": body,
                "start": start.start(), "end": end,
                "source_text_sha256": hashlib.sha256(text[start.start():end].encode("utf-8")).hexdigest(),
            })
        for match in re.finditer(
            r"\b(?:With|Where|For)\s+(?P<symbol>[A-Za-z])\s*=\s*(?P<items>" + _LIST.pattern + r")(?=[.;\n]|$)",
            text, re.I,
        ):
            preceding = _plain(text[max(0, match.start() - 900):match.start()])
            if not re.search(r"\b(?:frame\s+slots?|single\s+operation|measurement\s+interval)\b", preceding, re.I):
                continue
            groups = _split_list(match["items"])
            if any("/" in group for group in groups) or len(_members(groups)) != len(groups):
                raise PhaseInventoryGap("The source measurement-domain declaration is ambiguous.")
            inventories.append({
                "members": groups, "record_id": record["record_id"], "symbol": match["symbol"],
                "start": match.start(), "end": match.end(),
                "source_text_sha256": hashlib.sha256(match[0].encode("utf-8")).hexdigest(),
            })
    if not any(phase["role"] == "all_configured_measurements" for phase in phases):
        raise PhaseInventoryGap("No source phase explicitly executes all configured measurements.")
    if not any(phase["role"] == "measurement_complete" for phase in phases):
        raise PhaseInventoryGap("The source does not establish a separate measurement-complete phase.")
    if len({phase["name"].casefold() for phase in phases}) != len(phases):
        raise PhaseInventoryGap("Source phase names are duplicated or ambiguous.")
    if not inventories or len({_members_key(item["members"]) for item in inventories}) != 1:
        raise PhaseInventoryGap("No single source-bound measurement domain could be established.")
    return {"rule_id": RULE_ID, "phases": phases, "inventory": inventories[0]}


def _members_key(groups: list[str]) -> tuple[str, ...]:
    return tuple(sorted(_members(groups)))


def describe_source_phases(records: list[dict]) -> dict:
    """Generate fresh phase clauses; no previous description is an input."""
    model = derive_phase_inventory(records)
    phases = []
    for phase in model["phases"]:
        text = f'Source-defined phase "{phase["name"]}": {phase["definition"]}'
        members = []
        if phase["role"] == "all_configured_measurements":
            members = [item.upper() for item in model["inventory"]["members"]]
            text += " The source-defined measurement domain of this phase is " + ", ".join(members) + (
                "; execution remains subject to the source's user-configuration condition."
            )
        phases.append({"name": phase["name"], "role": phase["role"], "measurements": members, "text": text})
    return {"rule_id": RULE_ID, "model": model, "phases": phases,
            "text": "\n\n".join(phase["text"] for phase in phases), "legacy_description_used": False}


def _sentences(text: str, phase_name: str) -> list[re.Match]:
    name = r"\s+".join(re.escape(word) for word in phase_name.split())
    return [
        match for match in re.finditer(r"[^.!?]+[.!?]", text)
        if re.search(r"\b" + name + r"\s+phase\b|\bphase\s+" + name + r"\b", match[0], re.I)
    ]


def _present(text: str, item: str) -> bool:
    return bool(re.search(r"(?<!\w)" + re.escape(item) + r"(?!\w)", text, re.I))


def validate_phase_inventory(text: str, model: dict) -> list[dict]:
    findings = []
    expected = model["inventory"]["members"]
    for phase in model["phases"]:
        sentences = _sentences(text, phase["name"])
        if len(sentences) != 1:
            findings.append({"phase": phase["name"], "issue": "missing_or_ambiguous_phase_clause"})
            continue
        sentence = sentences[0][0]
        if phase["role"] == "all_configured_measurements":
            missing = [item for item in expected if not _present(sentence, item)]
            if missing:
                findings.append({"phase": phase["name"], "issue": "phase_inventory_incomplete", "missing": missing})
        elif re.search(r"\b(?:executes?|performs?|acquires?|accommodates?)\b", sentence, re.I) and any(
            _present(sentence, item) for item in expected
        ):
            findings.append({"phase": phase["name"], "issue": "measurement_inventory_in_completed_phase"})
    return findings


def _display_groups(text: str, inventory: list[str]) -> list[str]:
    expected = _members(inventory)
    for marker in re.finditer(r"\b(?:frame\s+slots?|measurements?|operations?)\b", text, re.I):
        prefix = text[:marker.start()].rstrip()
        for match in _LIST.finditer(prefix):
            if match.end() == len(prefix):
                groups = _split_list(match[0])
                if _members(groups) == expected:
                    return groups
    return inventory


def repair_phase_inventory(text: str, records: list[dict]) -> dict:
    model = derive_phase_inventory(records)
    findings = validate_phase_inventory(text, model)
    if any(finding["issue"] != "phase_inventory_incomplete" for finding in findings):
        raise PhaseInventoryGap("Existing phase clauses are missing, ambiguous or assign measurements to a completed phase.")
    groups = _display_groups(text, model["inventory"]["members"])
    display = ", ".join(groups[:-1]) + (" and " + groups[-1] if len(groups) > 1 else groups[0])
    replacements = []
    for phase in model["phases"]:
        if phase["role"] != "all_configured_measurements":
            continue
        sentence = _sentences(text, phase["name"])[0]
        if not any(finding["phase"] == phase["name"] for finding in findings):
            continue
        noun = _MEASUREMENT.search(sentence[0])
        if noun is None:
            raise PhaseInventoryGap("The active-phase clause has no explicit measurement noun.")
        start = sentence.start() + noun.end()
        end = start
        existing = re.match(r"\s*\(([^)]*)\)", text[start:sentence.end()])
        if existing:
            existing_groups = _split_list(existing[1])
            if not _members(existing_groups) <= _members(model["inventory"]["members"]):
                raise PhaseInventoryGap("The existing phase inventory contains entries not bound to this source domain.")
            end += existing.end()
        replacements.append({"start": start, "end": end, "before": text[start:end], "after": " (" + display + ")"})
    result = text
    for replacement in sorted(replacements, key=lambda item: item["start"], reverse=True):
        result = result[:replacement["start"]] + replacement["after"] + result[replacement["end"]:]
    remaining = validate_phase_inventory(result, model)
    if remaining:
        raise PhaseInventoryGap("Source-scoped measurement completeness was not achieved.")
    preserved = [
        {"phase": phase["name"], "sentence": _sentences(text, phase["name"])[0][0]}
        for phase in model["phases"] if phase["role"] == "measurement_complete"
    ]
    if any(_sentences(result, item["phase"])[0][0] != item["sentence"] for item in preserved):
        raise ValueError("Phase-inventory correction changed a measurement-complete clause.")
    return {
        "rule_id": RULE_ID, "text": result, "model": model, "display_inventory": groups,
        "findings_before": findings, "findings_after": remaining, "replacements": replacements,
        "preserved_phase_clauses": preserved, "whole_image_interpretation_checked": False,
    }
