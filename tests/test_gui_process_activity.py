import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from workflow_gui import WorkflowGUI


class GuiProcessActivityTests(unittest.TestCase):
    def test_clockwise_animation_and_elapsed_without_log_output(self):
        for code, stopped, status in (
            (0, False, "Completed"), (3, False, "Failed"),
            (None, False, "Failed"), (1, True, "Stopped"),
        ):
            with self.subTest(code=code, stopped=stopped):
                gui = object.__new__(WorkflowGUI)
                gui.root = MagicMock()
                gui.root.after.return_value = "activity-timer"
                gui.process_activity_var = MagicMock()
                gui.process_activity_canvas = MagicMock()
                gui.diagram_canvas = MagicMock()
                gui.diagram_canvas.coords.return_value = [0, 0, 112, 64]
                gui.stage_rects = {"5": 1}
                gui.active_stage = "5"
                full_canvas = MagicMock()
                full_canvas.coords.return_value = [0, 0, 112, 80]
                gui.workflow_diagram_renderer = SimpleNamespace(
                    canvas=full_canvas, node_items={"stage5": (1, 2), "stage3": (3, 4)},
                )
                with patch("workflow_gui.time.monotonic", return_value=100):
                    gui._start_process_activity("DRS generation")
                first_angle = gui.process_activity_canvas.create_arc.call_args.kwargs["start"]
                self.assertEqual(first_angle, 330)
                with patch("workflow_gui.time.monotonic", return_value=162):
                    gui._tick_process_activity()
                    angle = gui.process_activity_canvas.create_arc.call_args.kwargs["start"]
                    self.assertEqual((first_angle - angle) % 360, 30)
                    gui.process_activity_var.set.assert_called_with("Running: DRS generation | 01:02")
                    for canvas in (gui.diagram_canvas, full_canvas):
                        self.assertEqual(canvas.create_arc.call_args.kwargs["start"], angle)
                        self.assertEqual(canvas.create_arc.call_count, 2)
                    gui._process_activity_stopped = stopped
                    gui._finish_process_activity(code)
                gui.process_activity_var.set.assert_called_with(f"{status}: DRS generation | 01:02")
                gui.root.after_cancel.assert_called_with("activity-timer")
                ticks = gui.root.after.call_count
                gui._tick_process_activity()
                self.assertEqual(gui.root.after.call_count, ticks)

    def test_command_without_stage_animates_header_only(self):
        gui = object.__new__(WorkflowGUI)
        gui.root = MagicMock()
        gui.active_stage = None
        gui.process_activity_canvas = MagicMock()
        full_canvas = MagicMock()
        gui.workflow_diagram_renderer = SimpleNamespace(canvas=full_canvas, node_items={"stage3": (1, 2)})
        gui._start_process_activity("Preflight")
        gui.process_activity_canvas.create_arc.assert_called_once()
        full_canvas.create_arc.assert_not_called()
        gui._finish_process_activity(0)
