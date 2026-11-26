import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf
from openpyxl import Workbook
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import graphical_evidence_pilot as pilot
from retrieval.source_context import retrieve_source_context
from retrieval.source_evidence import cache_pdf_source, cached_figure_image, verify_cached_figure


class FigureSourceCacheTests(unittest.TestCase):
    def pending_image_fixture(self, directory):
        root = Path(directory)
        (root / "config").mkdir()
        database = root / "rag.sqlite"
        (root / "config" / "project_context.json").write_text(
            json.dumps({"rag_db_path": str(database)}), encoding="utf-8",
        )
        source = root / "source.pdf"
        with pymupdf.open() as document:
            page = document.new_page(width=200, height=160)
            page.draw_rect((25, 30, 180, 110), color=(0.2, 0.3, 0.5))
            page.insert_text((30, 140), "Figure 1: Example")
            document.save(source)
        cached = cache_pdf_source(database, source, "source.pdf")
        selected_source = pilot.SourcePDF(source, "source.pdf", "source", "revision", "primary", source.name)
        row = pilot._candidate(
            selected_source, cached["sha256"], 1, "FIG-crop-test", "Figure 1", "diagram",
            (20.13, 30.27, 195.91, 150.19), "Description", "additional_evidence",
            '{"caption":"Figure 1: Example"}', "The figure shows a unit.", [], "", "", [], "description",
        )
        book = root / "artifacts" / "validation" / "review.xlsx"
        book.parent.mkdir(parents=True)
        workbook = Workbook()
        workbook.active.title = "Approved Block Choices"
        workbook.active.append(["approved_block choices"])
        workbook.active.append(["System"])
        workbook.save(book)
        workbook.close()
        return root, database, selected_source, row, book

    def test_fractional_region_renderer_and_verifier_use_identical_RAG_pixels(self):
        with tempfile.TemporaryDirectory() as directory:
            root, database, source, row, book = self.pending_image_fixture(directory)
            with patch("retrieval.source_evidence.pymupdf.open", side_effect=AssertionError("PDF rerender")):
                pilot._render_figure_images(source, [row], book.parent, database=database)
                image = pilot.reviewed_image_path(book, row)
                verify_cached_figure(
                    database, row["source_file"], row["source_sha256"], 1,
                    json.loads(row["region_bbox_pdf_points"]), image,
                )
                previous = image.read_bytes()
                pilot._render_figure_images(source, [row], book.parent, database=database)
                self.assertEqual(image.read_bytes(), previous)
                with self.assertRaisesRegex(ValueError, "revision/page is not"):
                    cached_figure_image(database, row["source_file"], "f" * 64, 1, [1, 1, 10, 10])
                with self.assertRaisesRegex(ValueError, "outside"):
                    cached_figure_image(database, row["source_file"], row["source_sha256"], 1, [500, 500, 600, 600])

    def test_explicit_pending_repair_preserves_workbook_and_keeps_strict_pixel_check(self):
        with tempfile.TemporaryDirectory() as directory:
            root, database, source, row, book = self.pending_image_fixture(directory)
            pilot._render_figure_images(source, [row], book.parent, database=database)
            pilot._write_review_sheet(book, [row])
            image = pilot.reviewed_image_path(book, row)
            with Image.open(image) as stored:
                altered = stored.convert("RGB")
            altered.putpixel((0, 0), (12, 34, 56))
            altered.save(image)
            wrong_image = image.read_bytes()
            workbook_bytes = book.read_bytes()
            with patch("retrieval.source_evidence.pymupdf.open", side_effect=AssertionError("PDF fallback")):
                with self.assertRaisesRegex(ValueError, "differs from"):
                    verify_cached_figure(
                        database, row["source_file"], row["source_sha256"], 1,
                        json.loads(row["region_bbox_pdf_points"]), image,
                    )
                result = pilot.repair_pending_figure_image(root, book, row["candidate_id"], "reviewer")
                verify_cached_figure(
                    database, row["source_file"], row["source_sha256"], 1,
                    json.loads(row["region_bbox_pdf_points"]), image,
                )
            self.assertEqual(result["status"], "repaired")
            self.assertEqual(Path(result["backup"]).read_bytes(), wrong_image)
            self.assertEqual(
                Path(result["backup"]).name, row["figure_id"] + "-" + result["previous_image_sha256"][:16] + ".png",
            )
            self.assertEqual(book.read_bytes(), workbook_bytes)
            self.assertFalse(result["workbook_changed"])
            self.assertEqual(result["approvals_granted"], 0)
            self.assertEqual(
                pilot.repair_pending_figure_image(root, book, row["candidate_id"], "reviewer")["status"],
                "already_verified",
            )

    def test_image_creation_never_silently_overwrites_a_mismatch(self):
        with tempfile.TemporaryDirectory() as directory:
            root, database, source, row, book = self.pending_image_fixture(directory)
            pilot._render_figure_images(source, [row], book.parent, database=database)
            image = pilot.reviewed_image_path(book, row)
            Image.new("RGB", (10, 10), "black").save(image)
            before = image.read_bytes()
            with self.assertRaisesRegex(ValueError, "differs from"):
                pilot._render_figure_images(source, [row], book.parent, database=database)
            self.assertEqual(image.read_bytes(), before)

    def test_repair_rejects_reviewed_alias_and_open_workbook(self):
        with tempfile.TemporaryDirectory() as directory:
            root, database, source, row, book = self.pending_image_fixture(directory)
            pilot._render_figure_images(source, [row], book.parent, database=database)
            alias = dict(row, candidate_id="FIGCAND-reviewed", translation_review_decision="approved",
                         translation_reviewer="Human reviewer")
            pilot._write_review_sheet(book, [row, alias])
            image = pilot.reviewed_image_path(book, row)
            before = image.read_bytes()
            with self.assertRaisesRegex(ValueError, "reviewed or interpreted"):
                pilot.repair_pending_figure_image(root, book, row["candidate_id"], "reviewer")
            self.assertEqual(image.read_bytes(), before)
            lock = book.with_name("~$" + book.name)
            lock.touch()
            with self.assertRaisesRegex(ValueError, "Save and close"):
                pilot.repair_pending_figure_image(root, book, row["candidate_id"], "reviewer")

    def test_repair_rejects_different_source_revision_sharing_an_image_link(self):
        with tempfile.TemporaryDirectory() as directory:
            root, database, source, row, book = self.pending_image_fixture(directory)
            pilot._render_figure_images(source, [row], book.parent, database=database)
            alias = dict(row, candidate_id="FIGCAND-other-revision", source_sha256="f" * 64)
            pilot._write_review_sheet(book, [row, alias])
            with self.assertRaisesRegex(ValueError, "different source/revision/figure region"):
                pilot.repair_pending_figure_image(root, book, row["candidate_id"], "reviewer")

    def test_primary_and_supplementary_imports_populate_the_same_cache_automatically(self):
        from extract_requirements_ocr import _extract_full_pdf_text
        from ingest_source_spec import stage_source

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "specs").mkdir()
            (root / "config").mkdir()
            (root / "config" / "project_context.json").write_text(json.dumps({
                "project_name": "Example", "rag_db_path": "artifacts/rag/source.sqlite",
            }), encoding="utf-8")
            (root / "config" / "domain_vocabulary.json").write_text("{}", encoding="utf-8")
            for name in ("primary", "supplement"):
                with pymupdf.open() as document:
                    page = document.new_page()
                    page.insert_text((40, 60), f"[REQ_{name.upper()}_001] REQUIREMENT:")
                    page.insert_text((40, 100), "The controller shall preserve its output until reset. [END]")
                    document.save(root / "specs" / (name + ".pdf"))
            extracts = root / "artifacts" / "stage1_requirements" / "ocr_extracts"
            extracts.mkdir(parents=True)
            rows, pages, nonempty = _extract_full_pdf_text(root / "specs" / "primary.pdf", extracts, root)
            self.assertEqual((len(rows), pages, nonempty), (1, 1, 1))
            (extracts.parent / "requirements_summary.csv").write_text(
                "id,requirement_statement\nREQ_PRIMARY_001,The controller shall preserve its output until reset.\n",
                encoding="utf-8",
            )
            ingestion = stage_source(root, root / "specs" / "supplement.pdf", "1")
            self.assertTrue((ingestion / "normalized_requirements.csv").is_file())
            with patch("retrieval.source_evidence.pymupdf.open", side_effect=AssertionError("PDF reread")):
                _extract_full_pdf_text(root / "specs" / "primary.pdf", extracts, root)
                self.assertEqual(stage_source(root, root / "specs" / "supplement.pdf", "1"), ingestion)
            connection = sqlite3.connect(root / "artifacts" / "rag" / "source.sqlite")
            try:
                self.assertEqual(
                    {row[0] for row in connection.execute("SELECT source_file FROM source_evidence_heads")},
                    {"specs/primary.pdf", "specs/supplement.pdf"},
                )
            finally:
                connection.close()

    def test_one_ingestion_then_references_use_only_the_RAG_database(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "specs").mkdir()
            (root / "config").mkdir()
            database = root / "rag.sqlite"
            (root / "config" / "project_context.json").write_text(json.dumps({
                "project_name": "Example", "rag_db_path": str(database),
            }), encoding="utf-8")
            source = root / "specs" / "source.pdf"
            with pymupdf.open() as document:
                page = document.new_page()
                page.insert_text((40, 60), "5.1. Controller")
                page.insert_text((40, 100), "[REQ_OWNER_001] Requirement:")
                page.insert_text((40, 130), "The controller shall coordinate the illustrated procedure.")
                page = document.new_page()
                page.draw_rect((40, 150, 300, 240))
                page.insert_text((40, 300), "Figure 1: Example Diagram")
                page.insert_text((40, 340), "[END]")
                page.insert_text((40, 400), "5.2. Other block")
                page.insert_text((40, 440), "[REQ_OTHER_002] Requirement:")
                page.insert_text((40, 470), "Another block shall perform a different operation. [END]")
                document.save(source)
            original_bytes = source.read_bytes()
            result = cache_pdf_source(database, source, "specs/source.pdf")
            self.assertTrue(result["pdf_parsed"])
            with pymupdf.open(source) as document:
                image = root / "figure.png"
                document[1].get_pixmap(
                    matrix=pymupdf.Matrix(1.5, 1.5), clip=pymupdf.Rect(40, 150, 300, 240), alpha=False,
                ).save(image)
            workbook_path = root / "review.xlsx"
            workbook = Workbook()
            choices = workbook.active
            choices.title = "Approved Block Choices"
            choices.append(["approved_block choices"])
            choices.append(["System"])
            choices.append(["Unit One"])
            mapping = workbook.create_sheet("Architecture Mapping Review")
            mapping.append(["requirement_id", "review_decision", "approved_block"])
            mapping.append(["REQ_OWNER_001", "approved", "Unit One"])
            mapping.append(["REQ_OTHER_002", "approved", "System"])
            workbook.save(workbook_path)
            workbook.close()
            row = pilot._candidate(
                pilot.SourcePDF(source, "specs/source.pdf", "source", "revision", "primary", source.name),
                result["sha256"], 2, "FIG-example", "Figure 1", "diagram", (0, 0, 400, 400),
                "Description", "additional_evidence", '{"caption":"Figure 1: Example Diagram"}',
                "Existing description.", [], "", "", [], "description",
            )
            with patch("retrieval.source_evidence.pymupdf.open", side_effect=AssertionError("PDF reread")), \
                    patch.object(Path, "read_bytes", side_effect=AssertionError("Source file reread")):
                repeated = cache_pdf_source(database, source, "specs/source.pdf")
                self.assertFalse(repeated["pdf_parsed"])
                refs = pilot.collect_figure_mapping_references(root, workbook_path, [row])
                verify_cached_figure(database, "specs/source.pdf", result["sha256"], 2, [40, 150, 300, 240], image)
            self.assertEqual(len(refs), 1)
            reference = refs[0]
            self.assertFalse(reference["pdf_files_read"])
            self.assertEqual(reference["section"], "5.1. Controller")
            self.assertEqual(reference["containing_records"][0]["id"], "REQ_OWNER_001")
            self.assertEqual(reference["mapped_target_references"][0]["node"], "Unit One")
            self.assertNotIn("REQ_OTHER_002", reference["section_record_ids"])
            self.assertIn("RAG source excerpt", reference["reference_text"])
            self.assertNotIn("\f", reference["reference_text"])
            self.assertEqual(row["requirement_scope_node"], "")
            connection = sqlite3.connect(database)
            try:
                self.assertEqual(connection.execute("SELECT pdf_bytes FROM source_evidence_revisions").fetchone()[0], original_bytes)
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM source_evidence_pages").fetchone()[0], 2)
                image, vectors = connection.execute(
                    "SELECT page_png,vector_json FROM source_evidence_pages WHERE page=2",
                ).fetchone()
                self.assertTrue(image.startswith(b"\x89PNG"))
                self.assertIn('"re"', vectors)
                self.assertEqual(connection.execute(
                    "SELECT COUNT(*) FROM source_evidence_text_fts WHERE source_evidence_text_fts MATCH 'Controller'",
                ).fetchone()[0], 1)
            finally:
                connection.close()

    def test_missing_source_and_wrong_revision_have_no_PDF_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "config").mkdir()
            database = root / "rag.sqlite"
            (root / "config" / "project_context.json").write_text(
                json.dumps({"rag_db_path": str(database)}), encoding="utf-8",
            )
            source = root / "source.pdf"
            with pymupdf.open() as document:
                page = document.new_page()
                page.insert_text((40, 60), "5.1. Example")
                document.save(source)
            cache_pdf_source(database, source, "source.pdf")
            with patch("retrieval.source_evidence.pymupdf.open", side_effect=AssertionError("PDF reread")):
                absent = retrieve_source_context(root, "absent.pdf")
                wrong = retrieve_source_context(root, "source.pdf", source_sha256="0" * 64)
            self.assertNotEqual(absent["status"], "INDEXED")
            self.assertEqual(wrong["status"], "NOT_CHECKED")
            self.assertIn("no PDF fallback", wrong["issues"][0])


if __name__ == "__main__":
    unittest.main()
