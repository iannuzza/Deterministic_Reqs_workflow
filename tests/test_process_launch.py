import ast
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from process_launch import (
    _filter_destroyed_theme_warning, _run_isolated_gui_command,
    background_creation_flags, run_background,
)
import workflow_cli


class ProcessLaunchTests(unittest.TestCase):
    def test_isolated_gui_filter_removes_only_exact_destroyed_theme_traceback(self):
        warning = (
            'can\'t invoke "event" command: application has been destroyed\n'
            '    while executing\n'
            '"event generate $w <<ThemeChanged>>"\n'
            '    (procedure "ttk::ThemeChanged" line 6)\n'
            '    invoked from within\n'
            '"ttk::ThemeChanged"\n'
        )
        output = "....\n" + warning + "ERROR: unrelated failure\nFAILED (errors=1)\n"
        filtered = _filter_destroyed_theme_warning(output)
        self.assertNotIn("ThemeChanged", filtered)
        self.assertIn("....\n", filtered)
        self.assertIn("ERROR: unrelated failure\nFAILED (errors=1)", filtered)

    def test_windows_background_commands_do_not_allocate_a_console(self):
        with patch("process_launch.sys.platform", "win32"), \
                patch("process_launch.subprocess.CREATE_NO_WINDOW", 0x08000000, create=True):
            self.assertEqual(background_creation_flags(), 0x08000000)

    def test_non_windows_launch_flags_remain_zero(self):
        with patch("process_launch.sys.platform", "linux"):
            self.assertEqual(background_creation_flags(), 0)

    def test_cli_child_launch_preserves_exit_code_and_inherited_output(self):
        with patch.object(workflow_cli.subprocess, "run") as run:
            run.return_value.returncode = 7
            result = workflow_cli._run_python_cmd(ROOT, ["child.py", "--option"], False)
        self.assertEqual(result, 7)
        options = {"cwd": ROOT}
        if sys.platform == "win32":
            options.update(creationflags=background_creation_flags(), stdin=subprocess.DEVNULL,
                           stdout=sys.stdout, stderr=sys.stderr)
        run.assert_called_once_with([sys.executable, "child.py", "--option"], **options)

    def test_captured_output_and_input_remain_managed_by_subprocess(self):
        with patch("process_launch.subprocess.run") as run:
            run_background(["tool"], capture_output=True, text=True, input="payload", check=True)
        options = {"capture_output": True, "text": True, "input": "payload", "check": True}
        if sys.platform == "win32":
            options["creationflags"] = background_creation_flags()
        run.assert_called_once_with(["tool"], **options)

    def test_preflight_isolates_gui_tests_without_skipping_them(self):
        with patch.object(workflow_cli, "_run_python_cmd", return_value=7) as run, \
                patch.object(workflow_cli, "_log_manifest") as log:
            self.assertEqual(workflow_cli._run_retrieval_tests(ROOT, False), 7)
        run.assert_called_once_with(
            ROOT, ["-m", "unittest", *workflow_cli.RETRIEVAL_TESTS], False,
            isolate_gui=True,
        )
        self.assertIn("tests.test_gui_process_activity", workflow_cli.RETRIEVAL_TESTS)
        self.assertEqual(log.call_args.args[1]["exit_code"], 7)

    def test_cli_forwards_gui_isolation_to_the_shared_launcher(self):
        with patch.object(workflow_cli, "run_background") as run:
            run.return_value.returncode = 7
            self.assertEqual(workflow_cli._run_python_cmd(ROOT, ["child.py"], False, isolate_gui=True), 7)
        run.assert_called_once_with([sys.executable, "child.py"], cwd=ROOT, isolate_gui=True)
        with patch.object(workflow_cli, "run_background") as run:
            self.assertEqual(workflow_cli._run_python_cmd(ROOT, ["child.py"], True, isolate_gui=True), 0)
        run.assert_not_called()

    @unittest.skipUnless(sys.platform == "win32", "Windows desktop isolation")
    def test_gui_desktop_failure_never_falls_back_to_visible_launch(self):
        from unittest.mock import MagicMock

        api = MagicMock()
        api.GetThreadDesktop.return_value = 42
        api.CreateDesktopW.return_value = None
        with patch("ctypes.WinDLL", return_value=api), \
                patch("ctypes.get_last_error", return_value=5), \
                patch("process_launch.subprocess.run") as run:
            with self.assertRaises(OSError):
                _run_isolated_gui_command(["tool"])
        run.assert_not_called()
        api.CloseDesktop.assert_not_called()

    @unittest.skipUnless(sys.platform == "win32", "Windows desktop isolation")
    def test_gui_desktop_is_closed_on_launch_failure_and_native_launcher_is_restored(self):
        from unittest.mock import MagicMock

        api = MagicMock()
        api.CreateDesktopW.return_value = 123
        api.CloseDesktop.return_value = True
        original_create_process = subprocess._winapi.CreateProcess
        with patch("ctypes.WinDLL", return_value=api), \
                patch("process_launch.subprocess.run", side_effect=OSError("launch failed")) as run:
            with self.assertRaisesRegex(OSError, "launch failed"):
                _run_isolated_gui_command(["tool"])
        api.CloseDesktop.assert_called_once_with(123)
        self.assertIs(subprocess._winapi.CreateProcess, original_create_process)
        self.assertEqual(run.call_args.kwargs["stdin"], subprocess.DEVNULL)
        self.assertEqual(run.call_args.kwargs["stdout"], subprocess.PIPE)
        self.assertEqual(run.call_args.kwargs["stderr"], subprocess.STDOUT)
        self.assertTrue(run.call_args.kwargs["text"])
        api.SwitchDesktop.assert_not_called()

    def test_all_internal_command_launches_explicitly_hide_background_consoles(self):
        missing = []

        def inspect(node, path, owner=""):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                owner = node.name
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "subprocess"
                and node.func.attr in {"run", "Popen"}
            ):
                if path.name == "workflow_gui.py" and owner == "_open_pdf_in_acrobat":
                    self.assertFalse(any(keyword.arg == "creationflags" for keyword in node.keywords))
                elif path.name != "process_launch.py":
                    missing.append(f"{path.name}:{node.lineno} ({owner})")
            for child in ast.iter_child_nodes(node):
                inspect(child, path, owner)

        for path in sorted((ROOT / "scripts").glob("*.py")):
            inspect(ast.parse(path.read_text(encoding="utf-8-sig")), path)
        self.assertEqual(missing, [], "Background launches bypassing the shared launch owner: " + ", ".join(missing))

    @unittest.skipUnless(sys.platform == "win32", "Windows console-allocation check")
    def test_native_nested_children_have_no_console_and_keep_logs_and_failure(self):
        script = (
            "import ctypes, subprocess, sys; "
            "from process_launch import run_background; "
            "print('parent-console=' + str(ctypes.windll.kernel32.GetConsoleWindow()), flush=True); "
            "code = \"import ctypes, sys; "
            "print('child-console=' + str(ctypes.windll.kernel32.GetConsoleWindow())); "
            "print('child-error', file=sys.stderr); sys.exit(7)\"; "
            "sys.exit(run_background([sys.executable, '-c', code]).returncode)"
        )
        result = subprocess.run(
            [sys.executable, "-c", script],
            cwd=ROOT / "scripts",
            capture_output=True,
            text=True,
            timeout=15,
            creationflags=background_creation_flags(),
        )
        self.assertEqual(result.returncode, 7, result.stderr)
        self.assertIn("parent-console=0", result.stdout)
        self.assertIn("child-console=0", result.stdout)
        self.assertIn("child-error", result.stderr)

    @unittest.skipUnless(sys.platform == "win32", "Windows native GUI desktop check")
    def test_native_gui_windows_and_nested_children_stay_on_a_non_displayed_desktop(self):
        desktop_query = (
            "import ctypes; from ctypes import wintypes; "
            "api = ctypes.WinDLL('user32', use_last_error=True); "
            "api.GetThreadDesktop.argtypes = [wintypes.DWORD]; "
            "api.GetThreadDesktop.restype = wintypes.HANDLE; "
            "api.GetUserObjectInformationW.argtypes = "
            "[wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD, "
            "ctypes.POINTER(wintypes.DWORD)]; "
            "desktop = api.GetThreadDesktop(ctypes.windll.kernel32.GetCurrentThreadId()); "
            "name = ctypes.create_unicode_buffer(256); size = wintypes.DWORD(); "
            "assert api.GetUserObjectInformationW(desktop, 2, name, ctypes.sizeof(name), "
            "ctypes.byref(size)); "
        )
        script = (
            desktop_query +
            "import sys, tkinter as tk; from process_launch import run_background; "
            "print('desktop=' + name.value, flush=True); "
            "assert name.value.startswith('workflow-tests-'), name.value; "
            "root = tk.Tk(); root.geometry('720x480+20+20'); root.update(); "
            "assert root.winfo_viewable(); assert root.winfo_width() == 720; "
            "print('mapped-gui=1', flush=True); "
            "result = run_background([sys.executable, '-c', " +
            repr(desktop_query + "print('nested-desktop=' + name.value)") + ", "
            "], capture_output=True, text=True, check=True); "
            "print(result.stdout, end='', flush=True); root.destroy(); "
            "print('isolated-error', file=sys.stderr); sys.exit(7)"
        )
        result = run_background(
            [sys.executable, "-B", "-c", script], cwd=ROOT / "scripts",
            isolate_gui=True, capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(result.returncode, 7, result.stderr)
        desktop_name = next(line.split("=", 1)[1] for line in result.stdout.splitlines()
                            if line.startswith("desktop="))
        self.assertTrue(desktop_name.startswith("workflow-tests-"), result.stdout)
        self.assertIn("nested-desktop=" + desktop_name, result.stdout)
        self.assertIn("mapped-gui=1", result.stdout)
        self.assertIn("isolated-error", result.stdout)


if __name__ == "__main__":
    unittest.main()
