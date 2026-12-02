import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT))

import run_stage1_requirements_gate1 as runner
from extract_requirements_ocr import _extract_full_html_text


class HtmlSourceExtractionTests(unittest.TestCase):
    def test_native_html_keeps_requirement_text_and_captions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "primary.html"
            source.write_text(
                '<section class="page"><style>.draft { display: none; }</style>'
                '<p>REQ100: The controller shall report status &amp; retain results.</p>'
                '<script>const discarded = "draft requirement";</script>'
                '<p>Table 1: Control parameters</p><p>Figure 1: Sorter architecture</p></section>',
                encoding="utf-8",
            )
            rows, pages, nonempty = _extract_full_html_text(source, root)
            self.assertEqual((pages, nonempty), (1, 1))
            self.assertEqual(rows[0][3], "text-extracted")
            lines = Path(rows[0][2]).read_text(encoding="utf-8").splitlines()
            self.assertEqual([line.strip() for line in lines if line.strip()], [
                "REQ100: The controller shall report status & retain results.",
                "Table 1: Control parameters",
                "Figure 1: Sorter architecture",
            ])


class CachedStage1RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / "config").mkdir()
        (self.root / "config/project_context.json").write_text(
            json.dumps({"source_spec_path": "specs/device.pdf"}), encoding="utf-8",
        )
        self.artifacts = self.root / "artifacts/stage1_requirements"
        (self.artifacts / "ocr_extracts").mkdir(parents=True)
        (self.artifacts / "taxonomy_crosscheck.md").write_text("Existing taxonomy", encoding="utf-8")
        (self.artifacts / "ocr_extracts/page.txt").write_text("Native cached text\n", encoding="utf-8")
        self.row = {"source_file": "specs/device.pdf", "page": "1",
                    "text_file": "artifacts/stage1_requirements/ocr_extracts/page.txt", "status": "text-extracted"}
        self.write_index([self.row])
        self.cached = {"status": "INDEXED", "source_sha256": "a" * 64,
                       "page_texts": ["Native cached text"], "issues": []}

    def write_index(self, rows):
        with (self.artifacts / "ocr_extracts/index.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(self.row))
            writer.writeheader()
            writer.writerows(rows)

    def test_valid_cached_inputs_are_read_only(self):
        index = self.artifacts / "ocr_extracts/index.csv"
        original = index.read_bytes()
        with patch("retrieval.source_context.retrieve_source_context", return_value=self.cached):
            runner._validate_cached_source_inputs(self.root)
        self.assertEqual(index.read_bytes(), original)

    def test_mixed_missing_duplicate_or_changed_pages_are_rejected(self):
        for rows, reason in (
            ([dict(self.row, source_file="specs/other.pdf")], "mixes source"),
            ([], "missing or duplicate"),
            ([self.row, self.row], "missing or duplicate"),
        ):
            with self.subTest(rows=rows), \
                    patch("retrieval.source_context.retrieve_source_context", return_value=self.cached):
                self.write_index(rows)
                with self.assertRaisesRegex(ValueError, reason):
                    runner._validate_cached_source_inputs(self.root)
        self.write_index([self.row])
        (self.artifacts / "ocr_extracts/page.txt").write_text("Changed text", encoding="utf-8")
        with patch("retrieval.source_context.retrieve_source_context", return_value=self.cached), \
                self.assertRaisesRegex(ValueError, "differs from cached"):
            runner._validate_cached_source_inputs(self.root)

    def test_cached_mode_never_launches_ocr_taxonomy_or_rag_producers(self):
        with patch.object(runner, "__file__", str(self.root / "scripts/runner.py")), \
                patch.object(sys, "argv", ["runner.py", "--cached-source-only"]), \
                patch.object(runner, "_validate_cached_source_inputs") as validate, \
                patch.object(runner, "run_background") as sync, \
                patch.object(runner, "_run", return_value=0) as run:
            sync.return_value.returncode = 0
            self.assertEqual(runner.main(), 0)
        validate.assert_called_once_with(self.root)
        launched = [call.args[1].args[0] for call in run.call_args_list]
        self.assertEqual(launched, [
            "scripts/generate_stage1_requirements.py",
            "scripts/crosscheck_stage1_requirements_rag.py",
            "scripts/run_requirements_coverage_crosscheck_agent.py",
            "scripts/validate_stage1_gate.py",
        ])


if __name__ == "__main__":
    unittest.main()
