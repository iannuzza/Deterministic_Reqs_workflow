"""Approved-snapshot boundary for derived SysML generation."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import asdict
import json
import logging
import os
from pathlib import Path
import re
import sys
from typing import TYPE_CHECKING, Callable, Iterable, Iterator, Mapping

from audit_log import record_event
from approved_snapshot_resolver import resolve_authoritative_input
from sysml_projection_cache import SysMLProjectionCache

if TYPE_CHECKING:
    from workflow_routing import IPOSFunctionalInput

_descriptive_models: ContextVar[dict[tuple[str, IPOSFunctionalInput, str | None, bool], dict] | None] = ContextVar(
    "_sysml_descriptive_models", default=None,
)


@contextmanager
def reuse_sysml_descriptive_models() -> Iterator[None]:
    if _descriptive_models.get() is not None:
        yield
        return
    token = _descriptive_models.set({})
    try:
        yield
    finally:
        _descriptive_models.reset(token)


class SysMLCompletenessError(RuntimeError):
    """Raised when generated SysML omits approved requirements in scope."""


def _readiness_projection_evidence(functional: IPOSFunctionalInput, snapshot_id: str, source_path: Path) -> dict:
    from validate_downstream_coherence import human_label_key
    from workflow_routing import _ipos_admitted_records

    # Check live shared-use integrity before discounting snapshot-only provenance.
    _ipos_admitted_records(functional)

    def unbind(record):
        if record.get("snapshot_id") == snapshot_id:
            record.pop("snapshot_id")
        return record

    evidence = asdict(functional)
    owner = human_label_key(functional.block)
    candidates = functional.candidate_requirement_records
    evidence["candidate_requirement_records"] = (
        bool(candidates), [(name, identity, text, None if source == str(source_path) else source)
                           for name, identity, text, source in candidates if human_label_key(name) == owner],
    )
    evidence["provenance"] = [
        None if value == "approved snapshot:" + snapshot_id else
        "snapshot architecture profile:" + functional.block if re.fullmatch(
            r"snapshot architecture profile:[0-9a-f]{64}:" + re.escape(functional.block), value) else value
        for value in functional.provenance
    ]
    evidence["descriptive_source_records"] = [
        (identity, text, unbind(json.loads(metadata)))
        for identity, text, metadata in functional.descriptive_source_records
    ]
    shared = []
    for identity, text, metadata in functional.shared_context_records:
        record = unbind(json.loads(metadata))
        binding = json.loads(record["provenance_json"])
        unbind(binding["record"])
        for support in binding["supporting_records"]:
            unbind(support)
        shared.append((identity, text, {**record, "provenance_json": binding}))
    evidence["shared_context_records"] = shared
    return evidence


def resolve_sysml_descriptive_model(
    repo_root: Path, contract, *, block: str, domain: str, readiness_only: bool = False, verify_audit: bool = False,
) -> dict:
    from workflow_routing import _ipos_document_contract, _ipos_plan_residuals, _ipos_preflight, build_ipos_claim_plan
    from validate_downstream_coherence import classify_descriptive_findings

    functional = contract.ipos_descriptive_input(repo_root, block=block, domain=domain)
    cache = _descriptive_models.get()
    key = None
    persisted = readiness_only or verify_audit
    template = _ipos_document_contract()["sha256"] if cache is not None or persisted else None
    if cache is not None:
        key = (contract.snapshot_id, functional, template, readiness_only)
        if key in cache:
            return deepcopy(cache[key])
        if readiness_only and (full := cache.get((contract.snapshot_id, functional, template, False))) is not None:
            return deepcopy({name: value for name, value in full.items() if name != "audit"})
    persistent = None
    if persisted and template is not None and os.environ.get("SYSML_READINESS_FULL") != "1":
        if readiness_only:
            evidence = _readiness_projection_evidence(functional, contract.snapshot_id, contract.requirement_input.source_path)
        else:
            evidence = {"snapshot_id": contract.snapshot_id, "functional": asdict(functional)}
        try:
            persistent = SysMLProjectionCache(repo_root, block, domain, evidence, template,
                                               kind="readiness" if readiness_only else "audit")
            saved = persistent.read()
        except (OSError, ValueError, KeyError) as error:
            logging.getLogger(__name__).warning("SysML projection cache unavailable for %s: %s", block, error)
            persistent = None
        else:
            if saved is not None and _ipos_document_contract()["sha256"] == template:
                model = {"snapshot_id": contract.snapshot_id, **saved, "authority": False}
                if cache is not None and key is not None:
                    cache[key] = deepcopy(model)
                print(f"[SYSML_PROJECTION] {contract.snapshot_id} | {block} | reused", file=sys.stderr)
                return model
    if persisted:
        print(f"[SYSML_PROJECTION] {contract.snapshot_id} | {block} | recomputing", file=sys.stderr)
    plan = build_ipos_claim_plan(functional)
    findings, sections, audit = _ipos_preflight(functional, plan)
    classified = classify_descriptive_findings(findings)
    hard = classified["hard_findings"]
    if hard:
        raise SysMLCompletenessError("Governed descriptive integrity failed: " + "; ".join(hard))
    projection = {"sections": sections, "residuals": _ipos_plan_residuals(functional, plan, classified["residuals"])}
    model = {"snapshot_id": contract.snapshot_id, **projection, "authority": False}
    if not readiness_only:
        model["audit"] = audit
    if (cache is not None or persistent is not None) and _ipos_document_contract()["sha256"] == template:
        if cache is not None and key is not None:
            cache[key] = deepcopy(model)
        if persistent is not None:
            try:
                persistent.write(projection if readiness_only else {**projection, "audit": audit})
            except OSError as error:
                logging.getLogger(__name__).warning("Cannot save SysML projection cache for %s: %s", block, error)
    return model


def validate_snapshot_requirement_coverage(
    snapshot,
    requirements: Iterable[Mapping[str, str]],
    requirements_by_block: Mapping[str, Iterable[Mapping[str, str]]],
    *,
    partial_export: bool = False,
) -> dict[str, object]:
    """Verify that every approved mapped requirement is emitted under its block."""
    from validate_downstream_coherence import canonical_human_label, human_label_key

    emitted_by_block = {
        human_label_key(block): {
            str(row.get("source_req_id") or row.get("canonical_id") or "").strip()
            for row in rows
            if str(row.get("source_req_id") or row.get("canonical_id") or "").strip()
        }
        for block, rows in requirements_by_block.items()
    }
    system_emitted = {
        str(row.get("source_req_id") or row.get("canonical_id") or "").strip()
        for row in requirements
        if str(row.get("source_req_id") or row.get("canonical_id") or "").strip()
    }
    links = getattr(snapshot, "source_links", {}) or {}
    expected_by_block: dict[str, set[str]] = {}
    for row in getattr(snapshot, "rows", ()):
        canonical_id = str(row.get("canonical_id") or "").strip()
        source_id = str(row.get("source_req_id") or "").strip()
        identifiers = {item for item in (canonical_id, source_id, *links.get(canonical_id, ())) if item}
        mapping_value = str((getattr(snapshot, "mapping", {}) or {}).get(canonical_id, ""))
        owners = [item.strip() for item in mapping_value.replace(",", ";").split(";") if item.strip() and item.strip() != "Unassigned"]
        for owner in owners or ["__system__"]:
            owner_key = owner if owner == "__system__" else human_label_key(owner)
            expected_by_block.setdefault(owner_key, set()).update(identifiers)

    missing: dict[str, list[str]] = {}
    digital_subsystem_key = human_label_key("Digital Subsystem")
    for block, identifiers in expected_by_block.items():
        if block == "__system__":
            continue
        emitted = emitted_by_block.get(block, set())
        if block == digital_subsystem_key:
            emitted = emitted | system_emitted
        present = {item for item in identifiers if item in emitted}
        if not present:
            missing[canonical_human_label(block)] = sorted(identifiers)
    result = {"expected_by_block": expected_by_block, "emitted_by_block": emitted_by_block, "missing_by_block": missing, "partial_export": partial_export}
    if missing and not partial_export:
        details = "; ".join(f"{block}: {', '.join(values)}" for block, values in sorted(missing.items()))
        raise SysMLCompletenessError(f"Approved snapshot requirements are missing from SysML block output: {details}")
    return result


def require_sysml_snapshot(repo_root: Path, *, project_id: str, snapshot_id: str | None, use_latest_approved: bool):
    return resolve_authoritative_input(repo_root, "sysml", project_id=project_id, snapshot_id=snapshot_id, use_latest_approved=use_latest_approved)


def generate_sysml_from_snapshot(
    repo_root: Path,
    *,
    project_id: str,
    snapshot_id: str | None,
    use_latest_approved: bool,
    output_path: Path,
    generator: Callable[[object, Path], None],
) -> Path:
    snapshot = require_sysml_snapshot(repo_root, project_id=project_id, snapshot_id=snapshot_id, use_latest_approved=use_latest_approved)
    generator(snapshot, output_path)
    record_event(repo_root, event_type="sysml_generated", entity_type="sysml", entity_id=str(output_path), actor="system", message="SysML generated from approved immutable snapshot", project_id=project_id, payload={"snapshot_id": snapshot.snapshot_id, "output_path": str(output_path)})
    return output_path
