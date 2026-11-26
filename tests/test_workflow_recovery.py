import ast
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import workflow_cli


class WorkflowRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.lock = workflow_cli._acquire_lock(self.root)
        self.pid = workflow_cli.read_workflow_lock(self.root)["pid"]
        self.data = self.root / "review.xlsx"
        self.data.write_bytes(b"Preserve human review decisions")
        self.dead = {"alive": False, "children": 0, "command": None, "created": None}
        self.owner = {
            "alive": True, "children": 1,
            "command": f'python "{self.root / "scripts" / "workflow_cli.py"}" run --stage 2',
            "created": (datetime.now(timezone.utc) - timedelta(seconds=10)).isoformat(),
            "owner_sid": "current-user", "current_sid": "current-user",
        }

    def tearDown(self):
        self.temporary.cleanup()

    def test_stale_lock_clear_preserves_review_and_audit_history(self):
        with patch.object(workflow_cli, "_workflow_process_state", return_value=self.dead), \
                patch.object(workflow_cli, "terminate_workflow_process_tree") as stop:
            result = workflow_cli.recover_workflow_lock(self.root)
        self.assertEqual(result["action"], "cleared_stale_lock")
        self.assertFalse(self.lock.exists())
        self.assertEqual(self.data.read_bytes(), b"Preserve human review decisions")
        stop.assert_not_called()

    def test_live_owner_requires_confirmation_and_expected_pid(self):
        with patch.object(workflow_cli, "_workflow_process_state", return_value=self.owner), \
                patch.object(workflow_cli, "terminate_workflow_process_tree") as stop:
            with self.assertRaisesRegex(RuntimeError, "confirmation"):
                workflow_cli.recover_workflow_lock(self.root)
            with self.assertRaisesRegex(RuntimeError, "confirmation"):
                workflow_cli.recover_workflow_lock(self.root, stop_owner=True)
        self.assertTrue(self.lock.exists())
        stop.assert_not_called()

    def test_confirmed_project_owner_tree_is_stopped_before_lock_clear(self):
        with patch.object(workflow_cli, "_workflow_process_state", side_effect=[self.owner, self.dead]), \
                patch.object(workflow_cli, "terminate_workflow_process_tree") as stop:
            result = workflow_cli.recover_workflow_lock(self.root, stop_owner=True, expected_pid=self.pid)
        stop.assert_called_once_with(self.pid, expected_created=self.owner["created"])
        self.assertEqual(result["action"], "stopped_owner_and_cleared_lock")
        self.assertFalse(self.lock.exists())

    def test_unrelated_process_and_reused_pid_are_never_stopped(self):
        for owner in (
            dict(self.owner, command="python unrelated.py"),
            dict(self.owner, created=(datetime.now(timezone.utc) + timedelta(seconds=2)).isoformat()),
            dict(self.owner, owner_sid="another-user"),
        ):
            with self.subTest(owner=owner), \
                    patch.object(workflow_cli, "_workflow_process_state", return_value=owner), \
                    patch.object(workflow_cli, "terminate_workflow_process_tree") as stop:
                with self.assertRaises(RuntimeError):
                    workflow_cli.recover_workflow_lock(self.root, stop_owner=True, expected_pid=self.pid)
                stop.assert_not_called()
                self.assertTrue(self.lock.exists())

    def test_remaining_children_or_changed_lock_prevent_clear(self):
        with patch.object(workflow_cli, "_workflow_process_state", return_value=dict(self.dead, children=1)):
            with self.assertRaisesRegex(RuntimeError, "children"):
                workflow_cli.recover_workflow_lock(self.root)
        changed = "pid=98765 started=2026-11-06 12:00:00\n"
        with patch.object(workflow_cli, "_workflow_process_state", side_effect=[self.owner, self.dead]), \
                patch.object(workflow_cli, "terminate_workflow_process_tree", side_effect=lambda *a, **kw: self.lock.write_text(changed)):
            with self.assertRaisesRegex(RuntimeError, "changed"):
                workflow_cli.recover_workflow_lock(self.root, stop_owner=True, expected_pid=self.pid)
        self.assertEqual(self.lock.read_text(), changed)

    def test_cli_recovery_and_gui_button_are_wired(self):
        args = workflow_cli.build_parser().parse_args(["recover", "--expected-pid", "123"])
        self.assertEqual(args.command, "recover")
        self.assertEqual(args.expected_pid, 123)
        tree = ast.parse((ROOT / "scripts" / "workflow_gui.py").read_text(encoding="utf-8-sig"))
        buttons = [node for node in ast.walk(tree) if isinstance(node, ast.Call)
                   and any(k.arg == "text" and isinstance(k.value, ast.Constant)
                           and k.value.value == "Recover Workflow" for k in node.keywords)]
        self.assertEqual(len(buttons), 1)
        self.assertTrue(any(k.arg == "command" and isinstance(k.value, ast.Attribute)
                            and k.value.attr == "recover_workflow" for k in buttons[0].keywords))
