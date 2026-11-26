"""Consolidate source evidence and all retrieval channels into the configured RAG."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from build_rag_index import index_cached_sources
from retrieval.index_store import rag_database_path, prepare_index
from retrieval.source_evidence import merge_source_evidence


def consolidate(repo_root: Path, existing_caches: list[Path], workbooks: list[Path]) -> dict:
    repo_root = repo_root.resolve()
    database = rag_database_path(repo_root)
    workbooks = [path if path.is_absolute() else repo_root / path for path in workbooks]
    if any(repo_root not in path.resolve().parents or not path.is_file() for path in workbooks):
        raise ValueError("Figure workbook pointers must refer to existing files inside this project.")
    backup = None
    if database.is_file():
        backup_dir = repo_root / "artifacts" / "validation" / ("rag_unification_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
        backup_dir.mkdir(parents=True)
        backup = backup_dir / database.name
        original = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
        saved = sqlite3.connect(backup)
        try:
            original.backup(saved)
        finally:
            saved.close()
            original.close()
    imports = [
        merge_source_evidence(database, path if path.is_absolute() else repo_root / path)
        for path in existing_caches
    ]
    indexed = index_cached_sources(repo_root, database)
    connection = prepare_index(database)
    try:
        counts = connection.execute(
            """SELECT source_file,source_type,COUNT(*) FROM chunks
                GROUP BY source_file,source_type ORDER BY source_file,source_type""",
        ).fetchall()
        cached = connection.execute(
            """SELECT h.source_file,h.sha256,r.page_count FROM source_evidence_heads h
                JOIN source_evidence_revisions r ON r.source_file=h.source_file AND r.sha256=h.sha256
                ORDER BY h.source_file""",
        ).fetchall()
        archived = connection.execute("SELECT COUNT(*) FROM rag_chunk_history").fetchone()[0]
        check = connection.execute("PRAGMA quick_check").fetchone()[0]
        if check != "ok":
            raise RuntimeError("Unified RAG integrity check failed: " + check)
    finally:
        connection.close()
    context = json.loads((repo_root / "config" / "project_context.json").read_text(encoding="utf-8"))
    manifest_path = Path(context.get("rag_manifest_path") or "artifacts/rag/index_manifest.json")
    if not manifest_path.is_absolute():
        manifest_path = repo_root / manifest_path
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    manifest.update(
        db_path=str(database), source_files=sorted({row[0] for row in counts}),
        chunks_indexed=sum(row[2] for row in counts),
        pages_indexed=sum(row[2] for row in cached),
        chunk_source_types={
            kind: sum(count for _, row_kind, count in counts if row_kind == kind)
            for kind in sorted({row[1] for row in counts})
        },
        unified_source_evidence=[{"source_file": row[0], "sha256": row[1], "pages": row[2]} for row in cached],
        indexing_policy="incremental per source; previous chunks archived; immutable source revisions retained",
        semantic_index_status="Rebuild optional semantic index after corpus changes; stale indices are rejected.",
    )
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    for workbook in workbooks:
        workbook.with_name("figure_retrieval_context.json").write_text(json.dumps({
            "schema_version": 1, "rag_db_path": str(database.relative_to(repo_root)),
            "routing": "project-configured single RAG; legacy caches are backups only",
        }, indent=2) + "\n", encoding="utf-8")
    result = {
        "database": str(database), "backup": str(backup) if backup else None,
        "imports": imports, "indexed_sources": indexed,
        "source_type_counts": [{"source_file": source, "source_type": kind, "chunks": count}
                               for source, kind, count in counts],
        "source_revisions": manifest["unified_source_evidence"], "archived_previous_chunks": archived,
        "integrity": check, "PDF_files_read": False, "canonical_approval_changes": False,
    }
    receipt = repo_root / "artifacts" / "validation" / "unified_rag_verification.json"
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--existing-cache", action="append", type=Path, default=[])
    parser.add_argument("--figure-workbook", action="append", type=Path, default=[])
    args = parser.parse_args()
    print(json.dumps(consolidate(args.repo_root, args.existing_cache, args.figure_workbook), indent=2))
