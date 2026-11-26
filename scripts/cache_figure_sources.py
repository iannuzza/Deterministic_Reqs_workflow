"""Populate the configured shared RAG with source text and graphical evidence."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from graphical_evidence_pilot import discover_project_pdfs
from retrieval.source_evidence import cache_pdf_source, merge_source_evidence
from retrieval.index_store import rag_database_path
from build_rag_index import index_cached_sources


def prepare_reference_index(repo_root: Path, workbook_path: Path) -> dict:
    repo_root, workbook_path = repo_root.resolve(), workbook_path.resolve()
    if (
        repo_root / "artifacts" / "validation" not in workbook_path.parents
        and not (repo_root / "config" / "validation_mode.json").is_file()
    ):
        raise ValueError("Source-cache preparation is limited to the isolated validation workflow.")
    database = rag_database_path(repo_root)
    legacy = workbook_path.with_name("figure_retrieval_context.json")
    if legacy.exists():
        existing = Path(json.loads(legacy.read_text(encoding="utf-8"))["rag_db_path"])
        if not existing.is_absolute():
            existing = repo_root / existing
        if existing.resolve() != database:
            merge_source_evidence(database, existing)
    results = [
        cache_pdf_source(database, source.path, source.relative_path)
        for source in discover_project_pdfs(repo_root)
    ]
    indexed = index_cached_sources(repo_root, database)
    config = {"schema_version": 1, "rag_db_path": str(database.relative_to(repo_root))}
    workbook_path.with_name("figure_retrieval_context.json").write_text(
        json.dumps(config, indent=2) + "\n", encoding="utf-8",
    )
    result = {
        "database": str(database), "source_imports": results,
        "indexed_sources": indexed,
        "subsequent_reference_requests": "RAG query only; no PDF or OCR access",
        "ocr_and_semantic_coverage": "NOT_CHECKED unless separately reviewed",
    }
    workbook_path.with_name("figure_source_cache_manifest.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8",
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--workbook", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(prepare_reference_index(args.repo_root, args.workbook), indent=2))
