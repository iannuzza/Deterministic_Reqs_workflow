import json
import argparse
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from build_rag_index import index_cached_sources, index_source_pages
from query_rag_index import _chunk_columns, _fetch_lexical, _fetch_normalized
from retrieval.index_store import prepare_index, rag_database_path
from retrieval.source_evidence import cache_pdf_source, merge_source_evidence
from retrieval.source_context import retrieve_source_context
import graphical_evidence_pilot as figures


class UnifiedRagTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        (self.root / "config").mkdir()
        (self.root / "specs").mkdir()
        (self.root / "config" / "project_context.json").write_text(json.dumps({
            "project_name": "Example", "source_spec_path": "specs/primary.pdf",
            "rag_db_path": "artifacts/rag/rag_index.sqlite",
        }), encoding="utf-8")
        (self.root / "config" / "domain_vocabulary.json").write_text("{}", encoding="utf-8")
        self.database = rag_database_path(self.root)

    def tearDown(self):
        self.temporary.cleanup()

    def pdf(self, name, content):
        source = self.root / "specs" / name
        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((40, 50), content, fontsize=9)
            page.draw_rect((40, 130, 180, 200))
            document.save(source)
        return source

    def query(self, term, **filters):
        connection = sqlite3.connect(self.database)
        try:
            return _fetch_lexical(connection, term, 30, _chunk_columns(connection), **filters)
        finally:
            connection.close()

    def test_primary_and_multiple_supplements_share_lexical_and_normalized_queries(self):
        identities = ("primary.pdf", "supplement_a.pdf", "supplement_b.pdf")
        for index, name in enumerate(identities):
            source = self.pdf(name, f"Sharedidentifier source{index}\nTable 1: Values\nVoltage {index}\nFigure 1: Scheme\nReset")
            cached = cache_pdf_source(self.database, source, "specs/" + name)
            index_source_pages(self.root, "specs/" + name,
                               retrieve_source_context(self.root, "specs/" + name, source_sha256=cached["sha256"])["page_texts"],
                               source_kind="primary" if index == 0 else "supplementary")
        results = self.query("Sharedidentifier")
        self.assertEqual({row["source_file"] for row in results}, {"specs/" + name for name in identities})
        self.assertTrue(all(len(row["source_sha256"]) == 64 for row in results))
        self.assertEqual(
            {row["source_file"] for row in self.query("Sharedidentifier", source_file="specs/supplement_b.pdf")},
            {"specs/supplement_b.pdf"},
        )
        self.assertTrue(self.query("Voltage", source_type="table"))
        self.assertTrue(self.query("Scheme", source_type="figure"))
        connection = sqlite3.connect(self.database)
        try:
            self.assertEqual(
                {row["source_file"] for row in _fetch_normalized(connection, "sharedidentifier", 30, _chunk_columns(connection))},
                {"specs/" + name for name in identities},
            )
            ids = connection.execute("SELECT id FROM chunks ORDER BY id").fetchall()
        finally:
            connection.close()
        with patch("pymupdf.open", side_effect=AssertionError("PDF reread")):
            result = index_cached_sources(self.root)
        self.assertFalse(any(row["changed"] for row in result))
        connection = sqlite3.connect(self.database)
        try:
            self.assertEqual(connection.execute("SELECT id FROM chunks ORDER BY id").fetchall(), ids)
        finally:
            connection.close()

    def test_new_source_or_revision_never_erases_other_sources_or_old_evidence(self):
        first = self.pdf("primary.pdf", "Oldrevision uniqueoldtoken")
        cached = cache_pdf_source(self.database, first, "specs/primary.pdf")
        index_cached_sources(self.root)
        index_source_pages(self.root, "specs/additional.html", {1: "Unrelatedtoken data"})
        first.unlink()
        first = self.pdf("primary.pdf", "Newrevision uniquenewtoken")
        changed = cache_pdf_source(self.database, first, "specs/primary.pdf")
        self.assertNotEqual(cached["sha256"], changed["sha256"])
        index_cached_sources(self.root)
        self.assertTrue(self.query("uniquenewtoken"))
        self.assertFalse(self.query("uniqueoldtoken"))
        self.assertTrue(self.query("Unrelatedtoken"))
        old = retrieve_source_context(self.root, "specs/primary.pdf", source_sha256=cached["sha256"])
        self.assertIn("uniqueoldtoken", old["page_texts"][0])
        connection = sqlite3.connect(self.database)
        try:
            self.assertGreater(connection.execute("SELECT COUNT(*) FROM rag_chunk_history").fetchone()[0], 0)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM source_evidence_revisions").fetchone()[0], 2)
        finally:
            connection.close()

    def test_cache_merge_keeps_legacy_chunks_and_indexes_images_without_pdf_access(self):
        connection = prepare_index(self.database)
        connection.close()
        index_source_pages(self.root, "legacy.html", {1: "Legacytoken must remain searchable"})
        cached_db = self.root / "old_figure_cache.sqlite"
        source = self.pdf("supplement_a.pdf", "Supplementtoken")
        cached = cache_pdf_source(cached_db, source, "specs/supplement_a.pdf")
        with patch("pymupdf.open", side_effect=AssertionError("PDF reread")):
            merge_source_evidence(self.database, cached_db)
            index_cached_sources(self.root)
        self.assertTrue(self.query("Legacytoken"))
        self.assertTrue(self.query("Supplementtoken"))
        connection = sqlite3.connect(self.database)
        try:
            self.assertGreater(connection.execute(
                "SELECT length(page_png) FROM source_evidence_pages WHERE sha256=?", (cached["sha256"],),
            ).fetchone()[0], 0)
        finally:
            connection.close()

    def test_rag_heading_or_unanimous_mapping_becomes_pending_scope_proposal(self):
        reference = {
            "source_file": "specs/example.pdf", "source_sha256": "a" * 64, "page": 7,
            "status": "source_reference_found", "section": "5.1. Unit One integration",
            "source_revision_check": "SHA-256 matches the requested immutable cached source revision.",
            "heading_chain": [{"number": "5.1", "title": "Unit One integration", "page": 6}],
            "mapped_target_references": [],
        }
        hint = figures._scope_from_rag_reference(reference, {"Unit One", "Unit Two"}, {"Unit One": {"Digital"}}, {})
        self.assertEqual(hint["node"], "Unit One")
        self.assertEqual(hint["scope_level"], "block")
        self.assertEqual(hint["classification"], "Digital")
        self.assertEqual(hint["status"], "pending_user_review")
        reference["heading_chain"] = []
        reference["mapped_target_references"] = [{"node": "Unit One"}, {"node": "Unit Two"}]
        self.assertEqual(
            figures._scope_from_rag_reference(reference, {"Unit One", "Unit Two"}, {}, {})["status"],
            "unresolved",
        )
        reference["mapped_target_references"] = [{"node": "Unit One"}]
        self.assertEqual(
            figures._scope_from_rag_reference(reference, {"Unit One"}, {"Unit One": {"Digital"}}, {})["node"],
            "Unit One",
        )

    def test_transcribed_text_is_retained_and_not_overwritten_by_cached_native_text(self):
        source = self.pdf("primary.pdf", "Native source")
        cached = cache_pdf_source(self.database, source, "specs/primary.pdf")
        index_source_pages(self.root, "specs/primary.pdf", {1: "OCRaddition alongside native source"},
                           source_sha256=cached["sha256"], text_files={1: "existing_extract.txt"})
        index_cached_sources(self.root)
        self.assertTrue(self.query("OCRaddition"))
        connection = sqlite3.connect(self.database)
        try:
            self.assertEqual(connection.execute("SELECT text_file FROM chunks").fetchone()[0], "existing_extract.txt")
        finally:
            connection.close()

    def test_semantic_index_rejects_stale_unified_corpus(self):
        from build_semantic_index import build_semantic_index
        from query_rag_index import _load_semantic_resources
        from retrieval.semantic_index import SemanticIndexUnavailable

        index_source_pages(self.root, "specs/primary.html", {1: "Controller reset behavior"})
        output = self.root / "semantic"
        config = {"model_type": "local_hash", "dimension": 16, "index_path": str(output)}
        (self.root / "config" / "retrieval_config.json").write_text(
            json.dumps({"semantic_retrieval": config}), encoding="utf-8",
        )
        build_semantic_index(repo_root=self.root, output_path=output, db_path=self.database, config=config)
        args = argparse.Namespace(semantic_index=str(output), model_path=None, db_path=str(self.database))
        self.assertIsNotNone(_load_semantic_resources(self.root, args, {}))
        index_source_pages(self.root, "specs/supplement.html", {1: "Additional reset condition"})
        with self.assertRaisesRegex(SemanticIndexUnavailable, "stale"):
            _load_semantic_resources(self.root, args, {})


if __name__ == "__main__":
    unittest.main()
