#!/usr/bin/env python3
"""Promote the approved primary Stage 1 corpus through the canonical merge path."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

from merge_engine import merge_staging_batch, register_staged_ingestion
from canonical_store import connect, record_audit
from source_table_requirements import decode_source_table_metadata, validate_interconnect_memory_map_metadata


def _read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return [{key: (value or "").strip() for key, value in row.items()} for row in csv.DictReader(handle)]


def _write_rows(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def prepare_primary_ingestion(repo_root: Path, *, source_req_ids: set[str] | None = None) -> Path:
    context_path = repo_root / "config/project_context.json"
    context = json.loads(context_path.read_text(encoding="utf-8"))
    source_name = Path(str(context["source_spec_path"])).name
    corpus_path = repo_root / "artifacts/stage1_requirements/requirements_summary.csv"
    source_rows = [row for row in _read_rows(corpus_path) if row.get("source_req_id")]
    if source_req_ids is not None:
        source_rows = [row for row in source_rows if row["source_req_id"] in source_req_ids]
    if not source_rows:
        raise ValueError(f"Primary corpus has no source_req_id rows: {corpus_path}")
    table_revision_hashes = set()
    for row in source_rows:
        metadata = decode_source_table_metadata(row.get("source_table_metadata_json"))
        if metadata and metadata.get("kind") == "top_level_interconnect_memory_map":
            validated = validate_interconnect_memory_map_metadata(
                metadata,
                expected_source_req_id=row["source_req_id"],
            )
            table_revision_hashes.add(str(validated["provenance"]["source_revision_sha256"]))
    source_revision = next(iter(table_revision_hashes)) if len(table_revision_hashes) == 1 else "stage1-approved"
    digest = hashlib.sha256(json.dumps(source_rows, sort_keys=True).encode("utf-8")).hexdigest()[:24]
    ingestion_dir = repo_root / "artifacts/source_ingestion" / f"primary_{digest}"
    ingestion_dir.mkdir(parents=True, exist_ok=True)
    normalized = []
    review = []
    for row in source_rows:
        requirement_id = row["source_req_id"]
        table_metadata = decode_source_table_metadata(row.get("source_table_metadata_json"))
        if table_metadata and table_metadata.get("kind") == "top_level_interconnect_memory_map":
            provenance = table_metadata["provenance"]
            source_page = str(provenance["source_page"])
            source_section = str(table_metadata["source_section"])
            source_chunk_id = (
                f"cached-page:{provenance['source_revision_sha256']}:p{source_page}:"
                f"chars{provenance['span_start_char']}-{provenance['span_end_char']}"
            )
        else:
            source_page = row.get("source_section_owner", "")
            source_section = row.get("source_section_owner", "")
            source_chunk_id = row.get("source_section_owner", "")
        common = {
            "staged_id": f"primary:{requirement_id}",
            "source_req_id": requirement_id,
            "requirement_statement": row.get("requirement_statement", ""),
            "source_spec": source_name,
            "source_revision": source_revision,
            "source": row.get("source", ""),
            "source_page": source_page,
            "source_section": source_section,
            "source_chunk_id": source_chunk_id,
            "source_table_metadata_json": row.get("source_table_metadata_json", ""),
            "classification": row.get("category", "unknown"),
            "req_class": "new",
        }
        normalized.append(common)
        review.append({
            **common,
            "matched_canonical_id": "",
            "match_reason": "approved primary Stage 1 source corpus",
            "recommended_action": "merge",
            "review_decision": "approved",
            "reviewer_notes": "",
        })
    _write_rows(ingestion_dir / "normalized_requirements.csv", list(normalized[0]), normalized)
    _write_rows(ingestion_dir / "comparison_results.csv", list(review[0]), review)
    metadata = {
        "project_id": context.get("project_name") or repo_root.name,
        "source_spec": source_name,
        "source_kind": "primary",
        "source_revision": source_revision,
        "source_scope": "system",
        "target_scope": "system",
        "ingestion_id": f"primary_{digest}",
        "approved_by": "stage1-approved",
    }
    (ingestion_dir / "source_metadata.json").write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return ingestion_dir


def ingest_primary(
    repo_root: Path, reviewer: str, *, source_req_ids: set[str] | None = None,
) -> dict[str, object]:
    ingestion_dir = prepare_primary_ingestion(repo_root, source_req_ids=source_req_ids)
    staging_batch_id = register_staged_ingestion(repo_root, ingestion_dir)
    context = json.loads((repo_root / "config/project_context.json").read_text(encoding="utf-8"))
    project_id = str(context.get("project_name") or repo_root.name)
    result = merge_staging_batch(repo_root, project_id=project_id, staging_batch_id=staging_batch_id, approved_by=reviewer)
    return {"ingestion_dir": str(ingestion_dir), "staging_batch_id": staging_batch_id, **result}


def synchronize_primary_source_tables(repo_root: Path) -> int:
    """Admit new verified table facts and refresh their derived review-corpus rows."""
    primary = repo_root / "artifacts/stage1_requirements/requirements_summary.csv"
    if not primary.is_file():
        return 0
    table_rows = [row for row in _read_rows(primary) if row.get("source_table_metadata_json")]
    if not table_rows:
        return 0
    result = repo_root / "artifacts/orchestrator/stage_01_result.md"
    if not result.is_file() or not re.search(r"(?m)^- Status: PASS\s*$", result.read_text(encoding="utf-8")):
        raise ValueError("Source-table admission requires a passing Stage 1 gate.")
    from crosscheck_stage1_requirements_rag import _init_requirement_id_rules, _rag_check_source_table

    _init_requirement_id_rules(repo_root)
    identities = [row["source_req_id"] for row in table_rows]
    if len(identities) != len(set(identities)):
        raise ValueError("Duplicate primary source-table Req_IDs require source review.")
    for row in table_rows:
        status = _rag_check_source_table(row, repo_root)
        if status is None or status[0] != "ok":
            raise ValueError(f"Source-table admission failed for {row['source_req_id']}: {status}")
    context = json.loads((repo_root / "config/project_context.json").read_text(encoding="utf-8"))
    project_id = str(context.get("project_name") or repo_root.name)
    missing = set()
    connection = connect(repo_root)
    try:
        for row in table_rows:
            current = connection.execute(
                """SELECT crr.requirement_text, crr.metadata_json
                     FROM canonical_requirements cr
                     JOIN canonical_requirement_revisions crr ON crr.revision_id=cr.current_revision_id
                    WHERE cr.project_id=? AND cr.source_req_id=?""",
                (project_id, row["source_req_id"]),
            ).fetchall()
            if not current:
                missing.add(row["source_req_id"])
                continue
            metadata = decode_source_table_metadata(row["source_table_metadata_json"])
            if (
                len(current) != 1
                or current[0]["requirement_text"] != row["requirement_statement"]
                or json.loads(current[0]["metadata_json"] or "{}").get("source_table_metadata") != metadata
            ):
                raise ValueError(f"Existing canonical source table requires explicit revision review: {row['source_req_id']}")
    finally:
        connection.close()
    if missing:
        ingest_primary(repo_root, reviewer="deterministic-stage1-source-table", source_req_ids=missing)
    _qualify_source_table_extensions(repo_root, project_id, table_rows)
    corpus = repo_root / "artifacts/stage1_requirements/integrated_requirements.csv"
    if corpus.is_file():
        existing = _read_rows(corpus)
        by_id = {(row.get("source_req_id") or row.get("id")): row for row in existing}
        changed = False
        for row in table_rows:
            previous = by_id.get(row["source_req_id"])
            if previous is None:
                existing.append(row)
                changed = True
            elif any(previous.get(field, "") != row.get(field, "") for field in (
                "requirement_statement", "source_table_metadata_json", "derivation_kind",
            )):
                raise ValueError(f"Integrated source table differs from canonical facts: {row['source_req_id']}")
        if changed:
            fields = list(dict.fromkeys(key for row in existing for key in row))
            _write_rows(corpus, fields, existing)
    return len(missing)


def _qualify_source_table_extensions(repo_root: Path, project_id: str, table_rows: list[dict[str, str]]) -> None:
    """Keep incremental table admission from replacing the registered document revision."""
    connection = connect(repo_root)
    try:
        revisions = set()
        for row in table_rows:
            revisions.update(item[0] for item in connection.execute(
                """SELECT DISTINCT rp.source_revision_id FROM requirement_provenance rp
                     JOIN canonical_requirements cr ON cr.current_revision_id=rp.revision_id
                    WHERE cr.project_id=? AND cr.source_req_id=?""", (project_id, row["source_req_id"]),
            ))
        for revision_id in revisions:
            revision = connection.execute(
                "SELECT source_spec_id, metadata_json FROM source_revisions WHERE source_revision_id=?",
                (revision_id,),
            ).fetchone()
            metadata = json.loads(revision["metadata_json"] or "{}")
            if metadata.get("ingestion_mode") == "source_table_extension":
                continue
            other_document = connection.execute(
                """SELECT 1 FROM source_revisions WHERE source_spec_id=? AND source_revision_id<>?
                     AND COALESCE(json_extract(metadata_json, '$.ingestion_mode'), '')<>'source_table_extension'""",
                (revision["source_spec_id"], revision_id),
            ).fetchone()
            staged = connection.execute(
                "SELECT auxiliary_json FROM staged_requirements WHERE source_revision_id=?", (revision_id,),
            ).fetchall()
            if not other_document or not staged or any(
                not json.loads(item["auxiliary_json"] or "{}").get("source_table_metadata") for item in staged
            ):
                continue
            updated = {**metadata, "ingestion_mode": "source_table_extension"}
            encoded = json.dumps(updated, sort_keys=True)
            connection.execute("UPDATE source_revisions SET metadata_json=? WHERE source_revision_id=?",
                               (encoded, revision_id))
            connection.execute(
                "UPDATE source_integration_records SET metadata_json=? WHERE source_revision_id=?",
                (encoded, revision_id),
            )
            record_audit(
                connection, project_id=project_id, event_type="source_table_extension_qualified",
                entity_type="source_revision", entity_id=revision_id, actor="deterministic-source-table",
                payload={"previous_metadata": metadata, "metadata": updated},
            )
        connection.commit()
    finally:
        connection.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Merge the approved primary Stage 1 corpus into canonical SQLite.")
    parser.add_argument("--reviewer", required=True)
    args = parser.parse_args()
    print(json.dumps(ingest_primary(Path(__file__).resolve().parents[1], args.reviewer), indent=2, default=list))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())