import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch

import pymupdf
from PIL import Image
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

from retrieval.protocol_specifications import (
    export_protocol_page_view, import_protocol_specification, list_protocol_specifications,
    protocol_library_settings,     protocol_page_catalogue, protocol_page_evidence, protocol_reference,
    protocol_review_packet, propose_protocol_analysis, query_protocol_specifications, update_protocol_identity,
)
from retrieval.protocol_quality import protocol_readability_report


class ProtocolSpecificationsTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        (self.root / "config").mkdir()
        (self.root / "config" / "project_context.json").write_text(
            '{"project_name":"Example","rag_db_path":"project_rag.sqlite"}', encoding="utf-8",
        )
        (self.root / "config" / "domain_vocabulary.json").write_text("{}", encoding="utf-8")
        (self.root / "project_rag.sqlite").write_bytes(b"Protected existing project retrieval store")
        canonical = self.root / "data" / "canonical"
        canonical.mkdir(parents=True)
        (canonical / "canonical_store.sqlite").write_bytes(b"Protected canonical authority")

    def tearDown(self):
        self.temporary.cleanup()

    def pdf(self, name="protocol.pdf", word="Transferidentifier"):
        source = self.root / name
        image = BytesIO()
        Image.new("RGB", (80, 30), "lightblue").save(image, format="PNG")
        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((40, 50), "Example Bus Protocol\nSpecification EX-123\nIssue 1")
            page = document.new_page()
            page.insert_text((40, 50), "2. Signal Roles\n" + word + " master request and target response")
            page.insert_text((40, 120), "Figure 2-1 Transfer timing\nTable 2-1 Signal definitions")
            page.draw_rect((40, 150, 300, 240))
            page.insert_image(pymupdf.Rect(40, 300, 200, 360), stream=image.getvalue())
            document.save(source)
        return source

    def import_pdf(self, source=None, family="BUS_A", revision="1"):
        return import_protocol_specification(
            self.root, source or self.pdf(), family, actor="reviewer", variant="Full",
            specification_id="EX-123", revision=revision, title="Example protocol",
        )

    def test_import_caches_text_tables_figures_and_original_pixels_in_separate_library(self):
        source = self.pdf()
        before_source = source.read_bytes()
        project = (self.root / "project_rag.sqlite").read_bytes()
        canonical = (self.root / "data" / "canonical" / "canonical_store.sqlite").read_bytes()
        result = self.import_pdf(source)
        reference = result["reference"]
        self.assertEqual(result["status"], "imported")
        self.assertTrue(result["pdf_parsed"])
        self.assertEqual(reference["page_count"], 2)
        self.assertEqual(result["figure_captions"], 1)
        self.assertEqual(result["table_captions"], 1)
        settings = protocol_library_settings(self.root)
        self.assertEqual(settings["library_path"], self.root / "protocol_specifications")
        self.assertTrue((settings["library_path"] / "bus_a").is_dir())
        self.assertEqual(source.read_bytes(), before_source)
        self.assertEqual((self.root / reference["source_file"]).read_bytes(), before_source)
        self.assertEqual((self.root / "project_rag.sqlite").read_bytes(), project)
        self.assertEqual((self.root / "data" / "canonical" / "canonical_store.sqlite").read_bytes(), canonical)
        with patch("retrieval.source_evidence.pymupdf.open", side_effect=AssertionError("PDF reread")):
            evidence = protocol_page_evidence(self.root, reference["reference_id"], 2)
            self.assertTrue(evidence["page_png"].startswith(b"\x89PNG"))
            self.assertTrue(evidence["vectors"])
            self.assertTrue(any(block.get("type") == 1 for block in evidence["layout"]["blocks"]))
            packet = protocol_review_packet(self.root, reference["reference_id"])
            self.assertEqual(packet["protocol_semantics"]["status"], "NOT_CHECKED")
            self.assertEqual(packet["protocol_semantics"]["applicability"], "NOT_SELECTED")
            result = query_protocol_specifications(self.root, "BUS_A", reference["reference_id"], "Transferidentifier")
            self.assertTrue(result["results"])
            self.assertFalse(result["pdf_files_read"])

    def test_repeated_import_reuses_same_reference_and_does_not_parse_PDF_again(self):
        source = self.pdf()
        first = self.import_pdf(source)
        with patch("retrieval.source_evidence.pymupdf.open", side_effect=AssertionError("Repeated PDF parse")):
            second = self.import_pdf(source)
        self.assertEqual(second["status"], "reused")
        self.assertFalse(second["pdf_parsed"])
        self.assertEqual(second["reference"]["reference_id"], first["reference"]["reference_id"])
        self.assertEqual(len(list_protocol_specifications(self.root)), 1)

    def test_query_isolates_protocol_type_and_exact_immutable_document_revision(self):
        first = self.import_pdf(self.pdf("first.pdf", "Sharedtoken originalvalue"))
        second = self.import_pdf(self.pdf("second.pdf", "Sharedtoken secondvalue"), revision="2")
        third = self.import_pdf(self.pdf("third.pdf", "Sharedtoken thirdvalue"), family="BUS_B")
        for result in (first, second, third):
            reference = result["reference"]
            query = query_protocol_specifications(
                self.root, reference["protocol_type"], reference["reference_id"], "Sharedtoken",
            )
            self.assertTrue(query["results"])
            self.assertEqual(
                {row["source_sha256"] for row in query["results"]}, {reference["source_sha256"]},
            )
        with self.assertRaisesRegex(ValueError, "different protocol"):
            query_protocol_specifications(self.root, "BUS_B", first["reference"]["reference_id"], "Sharedtoken")
        with self.assertRaisesRegex(ValueError, "nonempty"):
            query_protocol_specifications(self.root, "BUS_A", first["reference"]["reference_id"], "---")

    def test_new_source_revision_preserves_old_reference_and_existing_cache(self):
        source = self.pdf(word="Oldrevisiontoken")
        first = self.import_pdf(source)
        source = self.pdf(word="Newrevisiontoken")
        second = self.import_pdf(source, revision="2")
        self.assertNotEqual(first["reference"]["reference_id"], second["reference"]["reference_id"])
        self.assertEqual(len(list_protocol_specifications(self.root)), 2)
        self.assertIn("Oldrevisiontoken", protocol_page_evidence(
            self.root, first["reference"]["reference_id"], 2,
        )["text"])
        self.assertIn("Newrevisiontoken", protocol_page_evidence(
            self.root, second["reference"]["reference_id"], 2,
        )["text"])

    def test_trial_and_standard_use_one_default_library_but_trial_can_opt_out(self):
        trial = self.root / "artifacts" / "validation" / "trial"
        (trial / "config").mkdir(parents=True)
        (trial / "config" / "validation_mode.json").write_text(json.dumps({
            "source_root": str(self.root), "trial_root": str(trial),
        }), encoding="utf-8")
        self.assertEqual(
            protocol_library_settings(trial)["database_path"],
            protocol_library_settings(self.root)["database_path"],
        )
        result = self.import_pdf()
        self.assertEqual(list_protocol_specifications(trial)[0]["reference_id"], result["reference"]["reference_id"])
        (trial / "config" / "protocol_specifications.json").write_text(
            '{"shared_with_source_project":false}', encoding="utf-8",
        )
        self.assertEqual(protocol_library_settings(trial)["library_path"], trial / "protocol_specifications")
        self.assertEqual(list_protocol_specifications(trial), [])

    def test_identity_declaration_does_not_parse_again_or_approve_applicability(self):
        result = import_protocol_specification(self.root, self.pdf(), "BUS_A", actor="reviewer")
        reference = result["reference"]
        self.assertEqual(reference["identity_status"], "unconfirmed")
        with patch("retrieval.source_evidence.pymupdf.open", side_effect=AssertionError("Identity PDF reread")):
            updated = update_protocol_identity(
                self.root, reference["reference_id"], actor="reviewer", variant="Variant A",
                specification_id="EX-123", revision="Issue 1", title="Example protocol",
            )
        self.assertEqual(updated["identity_status"], "declared")
        self.assertEqual(updated["source_sha256"], reference["source_sha256"])
        packet = protocol_review_packet(self.root, reference["reference_id"])
        self.assertEqual(packet["reference"]["revision"], "Issue 1")
        raw_packet = json.loads((self.root / updated["packet_file"]).read_text(encoding="utf-8"))
        self.assertEqual(raw_packet["reference"]["revision"], "Issue 1")
        self.assertEqual(packet["protocol_semantics"]["applicability"], "NOT_SELECTED")

    def test_failed_index_import_is_explicit_and_retry_uses_the_existing_native_cache(self):
        source = self.pdf()
        with patch("scripts.build_rag_index.index_source_pages", side_effect=ValueError("Example indexing failure")):
            with self.assertRaisesRegex(ValueError, "Example indexing failure"):
                self.import_pdf(source)
        failed = list_protocol_specifications(self.root)[0]
        self.assertEqual(failed["status"], "failed")
        self.assertIn("Example indexing failure", failed["error"])
        with self.assertRaisesRegex(ValueError, "incomplete"):
            protocol_reference(self.root, failed["reference_id"])
        with patch("retrieval.source_evidence.pymupdf.open", side_effect=AssertionError("Retry source parse")):
            completed = self.import_pdf(source)
        self.assertFalse(completed["pdf_parsed"])
        self.assertEqual(completed["reference"]["status"], "indexed")

    def test_page_export_is_exact_cached_pixels_and_never_uses_a_PDF_fallback(self):
        reference = self.import_pdf()["reference"]
        with patch("retrieval.source_evidence.pymupdf.open", side_effect=AssertionError("Page PDF reread")):
            page = protocol_page_evidence(self.root, reference["reference_id"], 2)
            path = export_protocol_page_view(self.root, reference["reference_id"], 2)
            self.assertEqual(path.read_bytes(), page["page_png"])
            path.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "differs from"):
                export_protocol_page_view(self.root, reference["reference_id"], 2)
            with self.assertRaisesRegex(ValueError, "not cached"):
                protocol_page_evidence(self.root, reference["reference_id"], 200)

    def test_immutable_stored_PDF_and_existing_identity_cannot_be_silently_overwritten(self):
        source = self.pdf()
        reference = self.import_pdf(source)["reference"]
        with self.assertRaisesRegex(ValueError, "update its declared identity"):
            self.import_pdf(source, revision="different")
        (self.root / reference["source_file"]).write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "refusing to overwrite"):
            self.import_pdf(source)

    def test_GUI_import_uses_shared_CLI_and_explicit_source_path(self):
        from workflow_gui import WorkflowGUI

        source = self.pdf()
        gui = object.__new__(WorkflowGUI)
        gui.is_running = False
        gui._show_error = Mock()
        gui._run_command_async = Mock()
        metadata = {"protocol_type": "BUS_A", "variant": "Full", "specification_id": "EX-123",
                    "revision": "1", "title": "Example"}
        callback = Mock()
        with patch("workflow_gui.REPO_ROOT", self.root), patch("workflow_gui.runtime_user_name", return_value="reviewer"):
            gui._start_protocol_specification_import(str(source), metadata, parent=Mock(), on_success=callback)
        command = gui._run_command_async.call_args.args[0]
        self.assertIn("manage_protocol_specifications.py", command[1])
        self.assertEqual(command[command.index("--source") + 1], str(source))
        self.assertEqual(command[command.index("--protocol-type") + 1], "BUS_A")
        self.assertNotIn("ingest_source_spec.py", command)
        gui._run_command_async.reset_mock()
        gui._start_protocol_specification_import(str(self.root), metadata, parent=Mock(), on_success=callback)
        gui._show_error.assert_called_once()
        gui._run_command_async.assert_not_called()

    def test_analysis_proposals_require_exact_RAG_spans_and_never_approve_applicability(self):
        reference = self.import_pdf()["reference"]
        page = protocol_page_evidence(self.root, reference["reference_id"], 2)
        proposal = {
            "source_sha256": reference["source_sha256"],
            "claims": [{
                "claim_id": "timing-one", "topic": "timing",
                "statement": "The example source shows a transfer-timing diagram.",
                "evidence": [{"page": 2, "start": 0, "end": len(page["text"]),
                              "text_sha256": hashlib.sha256(page["text"].encode("utf-8")).hexdigest(),
                              "page_png_sha256": hashlib.sha256(page["page_png"]).hexdigest()}],
            }],
        }
        with patch("retrieval.source_evidence.pymupdf.open", side_effect=AssertionError("Proposal PDF reread")):
            result = propose_protocol_analysis(self.root, reference["reference_id"], proposal, actor="reviewer")
        self.assertEqual(result["status"], "SOURCE_BOUND_REFERENCE_ANALYSIS")
        self.assertFalse(result["user_approval_required"])
        self.assertEqual(result["applicability"], "NOT_SELECTED")
        packet = protocol_review_packet(self.root, reference["reference_id"])
        self.assertEqual(packet["protocol_semantics"]["timing_diagrams"], "SOURCE_BOUND_REFERENCE_ANALYSIS")
        self.assertEqual(packet["protocol_semantics"]["signal_roles"], "NOT_CHECKED")
        proposal["claims"][0]["evidence"][0]["text_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "differs from"):
            propose_protocol_analysis(self.root, reference["reference_id"], proposal, actor="reviewer")
        proposal["claims"][0]["topic"] = "requirements"
        with self.assertRaisesRegex(ValueError, "review topic"):
            propose_protocol_analysis(self.root, reference["reference_id"], proposal, actor="reviewer")

    def test_GUI_has_editable_path_and_Browse_defaulting_to_local_protocol_folder(self):
        import tkinter as tk
        from tkinter import ttk
        from workflow_gui import WorkflowGUI

        root = tk.Tk()
        root.withdraw()
        gui = object.__new__(WorkflowGUI)
        gui.root = root
        gui.is_running = False
        gui._show_error = Mock()
        gui._run_command_async = Mock()
        gui.append_chat = Mock()
        source = self.pdf()

        def descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from descendants(child)

        try:
            with patch("workflow_gui.REPO_ROOT", self.root), \
                    patch("workflow_gui.filedialog.askopenfilename", return_value=str(source)) as chooser, \
                    patch("workflow_gui.runtime_user_name", return_value="reviewer"):
                gui._show_protocol_specifications_dialog()
                widgets = list(descendants(root))
                entries = [item for item in widgets if isinstance(item, ttk.Entry)]
                self.assertEqual(entries[0].get(), str(self.root / "protocol_specifications"))
                buttons = {str(item.cget("text")): item for item in widgets if isinstance(item, ttk.Button)}
                buttons["Browse..."].invoke()
                self.assertEqual(chooser.call_args.kwargs["initialdir"], str(self.root / "protocol_specifications"))
                self.assertEqual(entries[0].get(), str(source))
                buttons["Import Protocol Specification"].invoke()
                self.assertTrue(gui._run_command_async.called)
                self.assertIn("protocol_specifications", str(protocol_library_settings(self.root)["library_path"]))
        finally:
            root.destroy()

    def test_GUI_surfaces_protocol_query_failure_without_success_fallback(self):
        import tkinter as tk
        from tkinter import ttk
        from workflow_gui import WorkflowGUI

        reference = self.import_pdf()["reference"]
        root = tk.Tk()
        root.withdraw()
        gui = object.__new__(WorkflowGUI)
        gui.root = root
        gui.is_running = False
        gui._show_error = Mock()
        gui.append_chat = Mock()

        def descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from descendants(child)

        try:
            with patch("workflow_gui.REPO_ROOT", self.root), patch(
                "retrieval.protocol_specifications.query_protocol_specifications",
                side_effect=RuntimeError("Approved vocabulary is unavailable"),
            ):
                gui._show_protocol_specifications_dialog()
                widgets = list(descendants(root))
                tree = next(widget for widget in widgets if isinstance(widget, ttk.Treeview))
                tree.selection_set(reference["reference_id"])
                button = next(widget for widget in widgets if isinstance(widget, ttk.Button)
                              and widget.cget("text") == "Query RAG")
                button.invoke()
                gui._show_error.assert_called_once()
                self.assertIn("Approved vocabulary", gui._show_error.call_args.args[1])
        finally:
            root.destroy()

    def test_import_automatically_generates_diagnostic_Excel_without_approval(self):
        result = self.import_pdf()
        self.assertFalse(result["user_approval_required"])
        report = protocol_readability_report(self.root, result["reference"]["reference_id"])
        self.assertEqual(report["checked_pages"], 2)
        self.assertEqual(report["integrity_failures"], 0)
        self.assertFalse(report["user_approval_required"])
        self.assertFalse(report["requirements_extracted_or_created"])
        workbook = load_workbook(report["excel_report"], read_only=False)
        try:
            self.assertEqual(workbook.sheetnames, ["Summary", "Pages", "Images", "Gaps", "Source Inventory"])
            self.assertIsNotNone(workbook["Pages"].cell(3, 8).hyperlink)
            self.assertFalse(any("Approval" in name for name in workbook.sheetnames))
        finally:
            workbook.close()
        with patch("retrieval.source_evidence.pymupdf.open", side_effect=AssertionError("Diagnostics PDF reread")):
            self.assertEqual(
                protocol_readability_report(self.root, result["reference"]["reference_id"])["status"],
                report["status"],
            )

    def test_readability_flags_small_labels_and_low_resolution_as_risks_not_unreadable_pages(self):
        source = self.root / "small_labels.pdf"
        image = BytesIO()
        Image.new("RGB", (40, 20), "white").save(image, format="PNG")
        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((40, 50), "small_signal[3:0]", fontsize=4)
            page.insert_text((40, 100), "Figure 1-1 Timing")
            page.insert_image(pymupdf.Rect(40, 150, 500, 400), stream=image.getvalue())
            document.save(source)
        result = self.import_pdf(source)
        report = protocol_readability_report(self.root, result["reference"]["reference_id"])
        self.assertEqual(report["status"], "PASS_WITH_READABILITY_WARNINGS")
        self.assertEqual(report["integrity_failures"], 0)
        self.assertEqual(report["warning_pages"], [1])
        self.assertTrue(any("6 pt" in warning for warning in report["pages"][0]["warnings"]))
        self.assertTrue(any(item["status"] == "READABILITY_RISK" for item in report["images"]))
        self.assertTrue(all(item["kind"] != "INTEGRITY_ERROR" for item in report["gaps"]))

    def test_corrupt_cached_page_is_reported_as_integrity_failure_not_success(self):
        result = self.import_pdf()
        settings = protocol_library_settings(self.root)
        connection = sqlite3.connect(settings["database_path"])
        try:
            with connection:
                connection.execute(
                    "UPDATE source_evidence_pages SET page_png=? WHERE source_file=? AND page=2",
                    (b"not an image", result["reference"]["source_file"]),
                )
        finally:
            connection.close()
        with patch("retrieval.source_evidence.pymupdf.open", side_effect=AssertionError("No PDF fallback")):
            report = protocol_readability_report(self.root, result["reference"]["reference_id"], refresh=True)
        self.assertEqual(report["status"], "FAILED_INTEGRITY")
        self.assertGreater(report["integrity_failures"], 0)
        self.assertTrue(any(item["kind"] == "INTEGRITY_ERROR" for item in report["gaps"]))
        self.assertTrue(Path(report["excel_report"]).is_file())
        with self.assertRaisesRegex(ValueError, "integrity audit failed"):
            self.import_pdf(self.root / "protocol.pdf")

    def test_GUI_readability_button_opens_the_selected_references_Excel_diagnostics(self):
        import tkinter as tk
        from tkinter import ttk
        from workflow_gui import WorkflowGUI

        reference = self.import_pdf()["reference"]
        report = protocol_readability_report(self.root, reference["reference_id"])
        root = tk.Tk()
        root.withdraw()
        gui = object.__new__(WorkflowGUI)
        gui.root = root
        gui.is_running = False
        gui._show_error = Mock()
        gui.append_chat = Mock()

        def descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from descendants(child)

        try:
            with patch("workflow_gui.REPO_ROOT", self.root), patch("workflow_gui.os.startfile") as open_excel:
                gui._show_protocol_specifications_dialog()
                widgets = list(descendants(root))
                tree = next(widget for widget in widgets if isinstance(widget, ttk.Treeview))
                tree.selection_set(reference["reference_id"])
                button = next(widget for widget in widgets if isinstance(widget, ttk.Button)
                              and widget.cget("text") == "Open Excel Report")
                button.invoke()
                open_excel.assert_called_once_with(report["excel_report"])
                gui._show_error.assert_not_called()
        finally:
            root.destroy()

    def test_GUI_cached_page_opens_scrollable_reference_reader_not_external_image(self):
        import tkinter as tk
        from tkinter import ttk
        from workflow_gui import WorkflowGUI

        reference = self.import_pdf()["reference"]
        root = tk.Tk()
        root.withdraw()
        gui = object.__new__(WorkflowGUI)
        gui.root = root
        gui.is_running = False
        gui._show_error = Mock()
        gui.append_chat = Mock()

        def descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from descendants(child)

        try:
            with patch("workflow_gui.REPO_ROOT", self.root), \
                    patch("cached_document_viewer.CachedDocumentViewer") as reader, \
                    patch("workflow_gui.os.startfile") as external, \
                    patch("retrieval.source_evidence.pymupdf.open", side_effect=AssertionError("PDF reread")):
                catalogue = protocol_page_catalogue(self.root, reference["reference_id"])
                with Image.open(BytesIO(protocol_page_evidence(self.root, reference["reference_id"], 1)["page_png"])) as image:
                    self.assertEqual((catalogue[0]["pixel_width"], catalogue[0]["pixel_height"]), image.size)
                gui._show_protocol_specifications_dialog()
                widgets = list(descendants(root))
                tree = next(widget for widget in widgets if isinstance(widget, ttk.Treeview))
                tree.selection_set(reference["reference_id"])
                button = next(widget for widget in widgets if isinstance(widget, ttk.Button)
                              and widget.cget("text") == "View Cached Page Image")
                button.invoke()
                reader.assert_called_once()
                self.assertEqual(len(reader.call_args.kwargs["page_sizes"]), 2)
                self.assertEqual(reader.call_args.kwargs["initial_page"], 1)
                self.assertEqual(
                    reader.call_args.kwargs["load_page"](2),
                    protocol_page_evidence(self.root, reference["reference_id"], 2)["page_png"],
                )
                external.assert_not_called()
                gui._show_error.assert_not_called()
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
