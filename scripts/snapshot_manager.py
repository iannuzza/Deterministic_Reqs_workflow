"""Creation and completeness validation for immutable approved snapshots."""

from __future__ import annotations

import json
from contextvars import ContextVar
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path
from typing import Mapping, Sequence

from approved_profile_resolver import resolve_approved_profiles
from audit_log import record_event
from canonical_store import connect, create_snapshot_id, fingerprint, snapshot_material, utc_now
from requirement_allocation_policy import requires_hierarchy_parent
from source_table_requirements import validate_interconnect_memory_map_metadata


class SnapshotError(RuntimeError):
    pass


_verified_rows: ContextVar[dict | None] = ContextVar("_verified_snapshot_rows", default=None)


def reuse_snapshot_row_validation(func):
    """Reuse successful byte-identical row checks only within the outer call."""
    @wraps(func)
    def wrapped(*args, **kwargs):
        if _verified_rows.get() is not None:
            return func(*args, **kwargs)
        token = _verified_rows.set({})
        try:
            return func(*args, **kwargs)
        finally:
            _verified_rows.reset(token)
    return wrapped


def validate_snapshot_row(row, *, require_approved: bool = True) -> None:
    if row is None:
        raise SnapshotError("Snapshot does not exist.")
    if require_approved and row["status"] != "approved":
        raise SnapshotError(f"Snapshot is not approved: {row['status']}")
    for field in ("canonical_revision_set_json", "mapping_revision_set_json", "content_fingerprint"):
        if not row[field]:
            raise SnapshotError(f"Snapshot is incomplete: {field}")
    if row["status"] == "impacted" and require_approved:
        raise SnapshotError("Impacted snapshots cannot support authoritative generation.")
    metadata = json.loads(row["metadata_json"] or "{}")
    if "review_bundle" in metadata:
        from frozen_review import validate_review_bundle

        validate_review_bundle(metadata["review_bundle"])
        material = snapshot_material(
            json.loads(row["canonical_revision_set_json"]), json.loads(row["mapping_revision_set_json"]),
            metadata["profiles"], metadata["retrieval"], bool(row["semantic_enabled"]),
        )
        material["semantic_fallback_enabled"] = bool(metadata.get("semantic_fallback_enabled", False))
        material["review_bundle"] = metadata["review_bundle"]
        if fingerprint(material) != row["content_fingerprint"]:
            raise SnapshotError("Complete review snapshot fingerprint mismatch.")


def create_approved_snapshot(
    repo_root: Path,
    *,
    project_id: str,
    canonical_revision_ids: Sequence[str],
    mapping_ids: Sequence[str],
    approved_by: str,
    retrieval: Mapping[str, str | None],
    semantic_enabled: bool,
    semantic_fallback_enabled: bool = False,
    profile_kinds: Sequence[str] = ("vocabulary", "taxonomy", "architecture"),
    review_bundle: dict | None = None,
) -> str:
    if len(canonical_revision_ids) != len(mapping_ids):
        raise SnapshotError(
            "Snapshot completeness failure: every canonical requirement must have exactly one approved mapping. "
            f"revisions={len(canonical_revision_ids)}, mappings={len(mapping_ids)}"
        )
    profiles = resolve_approved_profiles(repo_root, project_id=project_id, profile_kinds=profile_kinds)
    profile_hashes = {kind: str(row["content_fingerprint"]) for kind, row in profiles.items()}
    material = snapshot_material(canonical_revision_ids, mapping_ids, profile_hashes, retrieval, semantic_enabled)
    material["semantic_fallback_enabled"] = bool(semantic_fallback_enabled)
    metadata = {"semantic_fallback_enabled": bool(semantic_fallback_enabled),
                "profiles": profile_hashes, "retrieval": dict(retrieval)}
    if review_bundle is not None:
        from frozen_review import validate_review_bundle

        payload = validate_review_bundle(review_bundle)
        if fingerprint(payload["architecture_profile"]) != profile_hashes.get("architecture"):
            raise SnapshotError("Frozen review architecture differs from approved snapshot profile.")
        material["review_bundle"] = review_bundle
        metadata["review_bundle"] = review_bundle
    approved_at = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    snapshot_id = create_snapshot_id({**material, "approved_by": approved_by, "approved_at": approved_at})
    connection = connect(repo_root)
    try:
        missing_revisions = [
            item for item in canonical_revision_ids
            if connection.execute(
                "SELECT 1 FROM canonical_requirement_revisions WHERE revision_id = ?", (item,)
            ).fetchone() is None
        ]
        invalid_source_table_metadata = []
        for revision_id in canonical_revision_ids:
            row = connection.execute(
                """SELECT cr.source_req_id, crr.metadata_json
                     FROM canonical_requirement_revisions crr
                     JOIN canonical_requirements cr
                       ON cr.canonical_requirement_id = crr.canonical_requirement_id
                    WHERE crr.revision_id = ?""",
                (revision_id,),
            ).fetchone()
            if row is None:
                continue
            revision_metadata = json.loads(row["metadata_json"] or "{}")
            table_metadata = revision_metadata.get("source_table_metadata")
            if table_metadata is None:
                continue
            try:
                validate_interconnect_memory_map_metadata(
                    table_metadata,
                    expected_source_req_id=str(row["source_req_id"] or ""),
                )
            except ValueError as exc:
                invalid_source_table_metadata.append(f"{revision_id}: {exc}")
        missing_mappings = [item for item in mapping_ids if connection.execute("SELECT 1 FROM architecture_mappings WHERE mapping_id = ? AND lifecycle_state = 'approved'", (item,)).fetchone() is None]
        incomplete_allocations = []
        for item in mapping_ids:
            row = connection.execute(
                """SELECT allocation_class, owning_target, lineage_mode,
                          source_origin_req_ids, hierarchy_parent_req_ids
                     FROM architecture_mappings
                    WHERE mapping_id = ? AND lifecycle_state = 'approved'""",
                (item,),
            ).fetchone()
            if row is None or any(not str(row[field] or "").strip() for field in (
                "allocation_class", "owning_target", "lineage_mode", "source_origin_req_ids"
            )) or (
                requires_hierarchy_parent(str(row["allocation_class"] or "").strip(), str(row["lineage_mode"] or "").strip())
                and not str(row["hierarchy_parent_req_ids"] or "").strip()
            ):
                incomplete_allocations.append(item)
        if missing_revisions or missing_mappings or incomplete_allocations or invalid_source_table_metadata:
            raise SnapshotError(
                "Snapshot completeness failure: "
                f"revisions={missing_revisions}, mappings={missing_mappings}, "
                f"incomplete_allocations={incomplete_allocations}, "
                f"invalid_source_table_metadata={invalid_source_table_metadata}"
            )
        connection.execute(
            """INSERT INTO snapshots(
                snapshot_id, project_id, snapshot_kind, status, canonical_revision_set_json,
                mapping_revision_set_json, vocabulary_profile_version, vocabulary_profile_hash,
                taxonomy_profile_version, taxonomy_profile_hash, retrieval_config_version,
                retrieval_config_hash, semantic_enabled, content_fingerprint, approved_by,
                approved_at, created_at, metadata_json)
                VALUES (?, ?, 'mapping', 'approved', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (snapshot_id, project_id, json.dumps(sorted(canonical_revision_ids)), json.dumps(sorted(mapping_ids)), profiles.get("vocabulary", {}).get("revision_number"), profile_hashes.get("vocabulary"), profiles.get("taxonomy", {}).get("revision_number"), profile_hashes.get("taxonomy"), retrieval.get("version"), retrieval.get("hash"), int(semantic_enabled), fingerprint(material), approved_by, approved_at, approved_at, json.dumps(metadata, sort_keys=True)),
        )
        connection.commit()
    finally:
        connection.close()
    record_event(repo_root, event_type="snapshot_created", entity_type="snapshot", entity_id=snapshot_id, actor=approved_by, message="Approved immutable snapshot created", project_id=project_id, payload=material)
    return snapshot_id


def resolve_approved_snapshot(repo_root: Path, *, snapshot_id: str | None = None, use_latest_approved: bool = False):
    from canonical_store import resolve_snapshot
    connection = connect(repo_root)
    try:
        try:
            row = resolve_snapshot(connection, snapshot_id=snapshot_id, use_latest_approved=use_latest_approved)
        except (LookupError, PermissionError, ValueError) as exc:
            raise SnapshotError(str(exc)) from exc
        result = dict(row)
        verified = _verified_rows.get()
        if verified is None:
            validate_snapshot_row(row)
        else:
            key = (repo_root.resolve(), result["snapshot_id"])
            if verified.get(key) != result:
                validate_snapshot_row(row)
                verified[key] = result.copy()
        return result
    finally:
        connection.close()
