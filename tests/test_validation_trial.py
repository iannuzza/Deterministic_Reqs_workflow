import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from validation_trial import MARKER, find_validation_trial, prepare_trial


class ValidationTrialTests(unittest.TestCase):
    def test_trial_reuses_project_wide_RAG_pointer_outside_pilot_folder(self):
        from retrieval.index_store import prepare_index

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "config").mkdir()
            (root / "scripts").mkdir()
            (root / "scripts" / "workflow_gui.py").write_text("# fixture", encoding="utf-8")
            (root / "config" / "project_context.json").write_text(
                json.dumps({"project_name": "Example", "rag_db_path": "artifacts/rag/shared.sqlite"}),
                encoding="utf-8",
            )
            database = root / "artifacts" / "rag" / "shared.sqlite"
            connection = prepare_index(database)
            connection.close()
            pilot = root / "artifacts" / "validation" / "pilot" / "review.xlsx"
            pilot.parent.mkdir(parents=True)
            pilot.write_bytes(b"fixture")
            pilot.with_name("figure_retrieval_context.json").write_text(
                '{"schema_version":1,"rag_db_path":"artifacts/rag/shared.sqlite"}', encoding="utf-8",
            )
            trial = root / "artifacts" / "validation" / "trial"
            with patch("graphical_evidence_pilot.refresh_saved_figure_review", return_value={"eligible_record_ids": []}):
                prepare_trial(root, trial, pilot)
            pointer = json.loads((trial / "artifacts" / "stage1_specs" / "figure_retrieval_context.json").read_text(encoding="utf-8"))
            self.assertEqual((trial / pointer["rag_db_path"]).resolve(), (trial / "artifacts" / "rag" / "shared.sqlite").resolve())
            self.assertTrue((trial / pointer["rag_db_path"]).is_file())

    def test_official_gui_button_reopens_prepared_trial_without_copying(self):
        from workflow_gui import WorkflowGUI

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory).resolve()
            trial = source / "artifacts" / "validation" / "prepared"
            (trial / "scripts").mkdir(parents=True)
            (trial / "scripts" / "workflow_gui.py").write_text("# existing trial", encoding="utf-8")
            marker = trial / MARKER
            marker.parent.mkdir()
            marker.write_text(json.dumps({
                "source_root": str(source), "trial_root": str(trial),
                "status": "ready_for_isolated_review",
            }), encoding="utf-8")
            self.assertEqual(find_validation_trial(source), trial)
            original_marker = marker.read_bytes()
            gui = object.__new__(WorkflowGUI)
            gui.is_running = False
            gui.root = Mock()
            gui.append_log = Mock()
            gui._run_command_async = Mock()
            with patch("workflow_gui.REPO_ROOT", source), \
                    patch("workflow_gui.VALIDATION_MODE_PATH", source / MARKER), \
                    patch("workflow_gui.subprocess.Popen") as launch, \
                    patch("workflow_gui.filedialog.askopenfilename") as choose:
                gui._switch_validation_mode()
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[0][1], str(trial / "scripts" / "workflow_gui.py"))
            self.assertEqual(launch.call_args.kwargs["cwd"], trial)
            choose.assert_not_called()
            gui._run_command_async.assert_not_called()
            gui.root.iconify.assert_called_once()
            self.assertEqual(marker.read_bytes(), original_marker)

    def test_mode_switch_refuses_while_a_stage_is_running(self):
        from workflow_gui import WorkflowGUI

        gui = object.__new__(WorkflowGUI)
        gui.is_running = True
        gui.root = Mock()
        with patch("workflow_gui.messagebox.showwarning") as warn, \
                patch("workflow_gui.subprocess.Popen") as launch:
            gui._switch_validation_mode()
        warn.assert_called_once()
        launch.assert_not_called()

    def test_isolated_copy_preserves_source_and_reuses_existing_trial(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source"
            for name in ("config", "scripts", "data", "specs", "artifacts/stage1_specs"):
                (source / name).mkdir(parents=True, exist_ok=True)
            (source / "config" / "project_context.json").write_text(json.dumps({
                "project_name": "Example", "source_spec_path": "specs/source.pdf",
                "output_path": str(source / "artifacts" / "stage1_specs"),
                "governed_source_context": {"source_file": str(source / "specs" / "source.pdf")},
            }), encoding="utf-8")
            (source / "scripts" / "workflow_gui.py").write_text("print('fixture')", encoding="utf-8")
            (source / "specs" / "source.pdf").write_bytes(b"fixture")
            database = source / "data" / "test.sqlite"
            with sqlite3.connect(database) as db:
                db.execute("CREATE TABLE example(value TEXT)")
                db.execute("INSERT INTO example VALUES ('preserved')")
            db.close()
            pilot = source / "artifacts" / "validation" / "pilot" / "review.xlsx"
            pilot.parent.mkdir(parents=True)
            pilot.write_bytes(b"review fixture")
            trial = source / "artifacts" / "validation" / "trial"
            with patch("graphical_evidence_pilot.refresh_saved_figure_review", return_value={"eligible_record_ids": ["one"]}):
                result = prepare_trial(source, trial, pilot)
            self.assertEqual(result["status"], "ready_for_isolated_review")
            self.assertTrue((trial / MARKER).is_file())
            self.assertEqual((trial / "artifacts" / "stage1_specs" / "architecture_mapping_preview.xlsx").read_bytes(), pilot.read_bytes())
            copied = json.loads((trial / "config" / "project_context.json").read_text(encoding="utf-8"))
            self.assertEqual(copied["output_path"], str(trial / "artifacts" / "stage1_specs"))
            self.assertEqual(copied["governed_source_context"]["source_file"], str(source / "specs" / "source.pdf"))
            with sqlite3.connect(trial / "data" / "test.sqlite") as db:
                self.assertEqual(db.execute("SELECT value FROM example").fetchone()[0], "preserved")
            db.close()
            (trial / "scripts" / "workflow_gui.py").write_text("local edits", encoding="utf-8")
            self.assertEqual(prepare_trial(source, trial, pilot), result)
            self.assertEqual((trial / "scripts" / "workflow_gui.py").read_text(encoding="utf-8"), "local edits")
            self.assertEqual((source / "scripts" / "workflow_gui.py").read_text(encoding="utf-8"), "print('fixture')")
            self.assertTrue((trial / "Start_Validation_GUI.cmd").is_file())

    def test_refuses_official_or_existing_unmarked_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            pilot = root / "artifacts" / "validation" / "pilot" / "review.xlsx"
            pilot.parent.mkdir(parents=True)
            pilot.write_bytes(b"fixture")
            with self.assertRaises(ValueError):
                prepare_trial(root, root, pilot)
            with self.assertRaises(ValueError):
                prepare_trial(root, pilot.parent, pilot)
            existing = root / "artifacts" / "validation" / "existing"
            existing.mkdir()
            with self.assertRaises(ValueError):
                prepare_trial(root, existing, pilot)
