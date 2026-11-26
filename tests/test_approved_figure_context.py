import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from governed_descriptive_scope import project_shared_descriptive_uses
from workflow_routing import approved_figure_context, shared_document_descriptive_contributions


class ApprovedFigureContextTests(unittest.TestCase):
    def test_approved_images_follow_destination_sections_and_selected_ipos_block(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / "approved.png"
            Image.new("RGB", (32, 24), "white").save(image)
            caption = "Figure 12: Approved source caption"
            image_metadata = {
                "path": str(image), "sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
                "caption": caption, "source_file": "source.pdf", "source_page": 2,
                "verification_status": "MATCHED_CACHED_PAGE_PIXELS",
            }

            def projected_use(document, domain, role, *, block=""):
                source = {
                    "record_id": f"figure-{document}-{role}", "statement": caption,
                    "content_sha256": hashlib.sha256(caption.encode()).hexdigest(),
                    "evidence_scope": "shared", "evidence_kind": "descriptive",
                    "review_decision": "approved", "admission_state": "admitted",
                    "snapshot_id": "test-only", "source_file": "source.pdf", "source_revision": "1",
                    "domain": domain, "mapped_block": block, "publication_policy": "image_only",
                    "approved_uses_json": json.dumps([{
                        "use_id": f"{document}-{role}", "document": document, "block": block,
                        "domain": domain, "role": role, "start": 0, "end": len(caption),
                        "rationale": "Explicitly reviewed image destination.",
                    }]),
                    "figure_image": image_metadata,
                }
                return source

            for document, domain in (("DRS", "digital"), ("ARS", "analog")):
                projected = project_shared_descriptive_uses(
                    [projected_use(document, domain, "functions")], document=document, domain=domain,
                )
                sections = shared_document_descriptive_contributions(projected, document=document)
                self.assertTrue(sections["3.1"][0].startswith("![Figure 12:"))

            srs_record = projected_use("SRS", "system", "context")
            srs_records = project_shared_descriptive_uses([srs_record], document="SRS")
            from run_srs_gen_spec_agent import _write_srs_markdown

            output = root / "srs.md"
            project_root = Path(__file__).resolve().parents[1]
            with patch("run_srs_gen_spec_agent._structured_srs_low_power_records", return_value=[]):
                _write_srs_markdown(
                    output_path=output,
                    template_path=project_root / "templates" / "SRS_gen_AI_template_prompt.md",
                    source_spec="source.pdf", project_name="Synthetic", document_author="Reviewer",
                    requirements=[], srs_id_map={}, req_to_block={}, block_inventory_rows=[],
                    interface_rows=[], source_port_rows=[], interaction_rows=[],
                    connection_matrix_srs_ids={}, function_rows=[], descriptive_records=list(srs_records),
                    block_requirements={}, unmapped_requirements=[], user_specific_requirements=[],
                    non_block_context_rows=[], crosscheck_decision="PASS", missing_inputs=[], mode_rows=[],
                    approved_srs_source_ids=set(), snapshot_id="test-only",
                    contract_fingerprint="fixture", document_version="1.0",
                    catalog_entries=[], catalog_findings=[], overview_records=srs_records,
                )
            text = output.read_text(encoding="utf-8")
            section = text.split("### 3.4 ", 1)[1].split("### 3.5 ", 1)[0]
            self.assertIn("![Figure 12: Approved source caption]", section)
            self.assertIn("Source: source.pdf, PDF page 2", section)

            ipos_source = projected_use("IPOS", "digital", "context", block="Controller")
            selected = project_shared_descriptive_uses(
                [ipos_source], document="IPOS", block="Controller", domain="digital",
            )
            unselected = project_shared_descriptive_uses(
                [ipos_source], document="IPOS", block="Other", domain="digital",
            )
            self.assertEqual(len(selected), 1)
            self.assertEqual(unselected, ())
            self.assertTrue(approved_figure_context(selected[0])[0].startswith("![Figure 12:"))

    def test_approved_context_and_original_image_reach_markdown_and_docx(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / "original.png"
            Image.new("RGB", (32, 24), "white").save(image)
            original_bytes = image.read_bytes()
            statement = "Table 13: Original authored caption"
            record = {
                "record_id": "figure-context-test", "statement": statement,
                "content_sha256": hashlib.sha256(statement.encode()).hexdigest(),
                "evidence_scope": "shared", "evidence_kind": "descriptive",
                "review_decision": "approved", "admission_state": "admitted",
                "snapshot_id": "test-only", "source_file": "source.pdf", "source_revision": "1",
                "domain": "digital", "mapped_block": "",
                "publication_policy": "image_only",
                "approved_uses_json": json.dumps([{
                    "use_id": "test-use", "document": "DRS", "block": "", "domain": "digital",
                    "role": "context", "start": 0, "end": len(statement), "rationale": "Explicitly reviewed context.",
                }]),
                "figure_image": {
                    "path": str(image), "sha256": hashlib.sha256(original_bytes).hexdigest(),
                    "caption": "Table 13: Original authored caption",
                    "source_file": "source.pdf", "source_page": 2,
                    "verification_status": "MATCHED_CACHED_PAGE_PIXELS",
                },
            }
            projected = project_shared_descriptive_uses([record], document="DRS", domain="digital")
            parts = approved_figure_context(projected[0])
            self.assertTrue(parts[0].startswith("!["))
            self.assertIn("Table 13: Original authored caption", parts[0])
            self.assertNotIn("The cycle alternates", "\n".join(parts))
            sections = shared_document_descriptive_contributions(projected, document="DRS")
            markdown = root / "test.md"
            markdown.write_text("\n\n".join(text for values in sections.values() for text in values), encoding="utf-8")
            if shutil.which("pandoc"):
                docx = root / "test.docx"
                subprocess.run(["pandoc", str(markdown), "-o", str(docx)], check=True, capture_output=True)
                with zipfile.ZipFile(docx) as archive:
                    media = [name for name in archive.namelist() if name.startswith("word/media/")]
                    self.assertTrue(media)
                    self.assertIn(original_bytes, [archive.read(name) for name in media])
                    self.assertIn(b"Original authored caption", archive.read("word/document.xml"))
            self.assertEqual(project_shared_descriptive_uses([record], document="ARS", domain="analog"), ())
            image.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                approved_figure_context(projected[0])
            pending = dict(record, admission_state="candidate", review_decision="pending")
            with self.assertRaises(ValueError):
                project_shared_descriptive_uses([pending], document="DRS", domain="digital")

    def test_approved_legacy_prose_is_not_image_only_publication(self):
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "original.png"
            Image.new("RGB", (8, 8), "white").save(image)
            text = "An externally authored interpretation."
            record = {
                "record_id": "legacy", "statement": text, "content_sha256": hashlib.sha256(text.encode()).hexdigest(),
                "evidence_scope": "shared", "evidence_kind": "descriptive", "review_decision": "approved",
                "admission_state": "admitted", "snapshot_id": "test", "source_file": "source.pdf",
                "source_revision": "1", "domain": "digital", "mapped_block": "",
                "approved_uses_json": json.dumps([{
                    "use_id": "use", "document": "DRS", "block": "", "domain": "digital", "role": "context",
                    "start": 0, "end": len(text), "rationale": "Previously approved.",
                }]),
                "figure_image": {"path": str(image), "sha256": hashlib.sha256(image.read_bytes()).hexdigest(),
                                 "caption": "Figure 1: Source caption", "source_file": "source.pdf", "source_page": 1},
            }
            projected = project_shared_descriptive_uses([record], document="DRS")
            with self.assertRaisesRegex(ValueError, "Image-only publication"):
                approved_figure_context(projected[0])
