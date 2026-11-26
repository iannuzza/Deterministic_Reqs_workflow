"""Shared launch flags for non-interactive workflow commands."""

from contextlib import contextmanager
from pathlib import Path
import re
import subprocess
import sys
from uuid import uuid4


def background_creation_flags() -> int:
    """Hide Windows console allocation without changing output or process ownership."""
    return subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


def _background_options(options):
    if sys.platform == "win32":
        options["creationflags"] = options.get("creationflags", 0) | background_creation_flags()
        if not options.get("capture_output"):
            options.setdefault("stdout", sys.stdout)
            options.setdefault("stderr", sys.stderr)
        if options.get("input") is None:
            options.setdefault("stdin", subprocess.DEVNULL)
    return options


@contextmanager
def _isolated_gui_desktop():
    import ctypes
    from ctypes import wintypes

    api = ctypes.WinDLL("user32", use_last_error=True)
    api.CreateDesktopW.argtypes = [
        wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
    ]
    api.CreateDesktopW.restype = wintypes.HANDLE
    api.CloseDesktop.argtypes = [wintypes.HANDLE]
    api.CloseDesktop.restype = wintypes.BOOL
    desktop_name = "workflow-tests-" + uuid4().hex
    desktop = api.CreateDesktopW(desktop_name, None, None, 0, 0x01FF, None)
    if not desktop:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield desktop_name
    finally:
        if not api.CloseDesktop(desktop):
            raise ctypes.WinError(ctypes.get_last_error())


def _create_process_on_desktop(desktop_name, application, command_line, process_attributes,
                               thread_attributes, inherit_handles, creationflags, environment,
                               cwd, startupinfo):
    import ctypes
    from ctypes import wintypes

    class StartupInfo(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD), ("lpReserved", wintypes.LPWSTR),
            ("lpDesktop", wintypes.LPWSTR), ("lpTitle", wintypes.LPWSTR),
            ("dwX", wintypes.DWORD), ("dwY", wintypes.DWORD),
            ("dwXSize", wintypes.DWORD), ("dwYSize", wintypes.DWORD),
            ("dwXCountChars", wintypes.DWORD), ("dwYCountChars", wintypes.DWORD),
            ("dwFillAttribute", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
            ("wShowWindow", wintypes.WORD), ("cbReserved2", wintypes.WORD),
            ("lpReserved2", wintypes.LPVOID), ("hStdInput", wintypes.HANDLE),
            ("hStdOutput", wintypes.HANDLE), ("hStdError", wintypes.HANDLE),
        ]

    class StartupInfoEx(ctypes.Structure):
        _fields_ = [("StartupInfo", StartupInfo), ("lpAttributeList", wintypes.LPVOID)]

    class ProcessInfo(ctypes.Structure):
        _fields_ = [
            ("hProcess", wintypes.HANDLE), ("hThread", wintypes.HANDLE),
            ("dwProcessId", wintypes.DWORD), ("dwThreadId", wintypes.DWORD),
        ]

    if process_attributes is not None or thread_attributes is not None or environment is not None:
        raise ValueError("Isolated test children must inherit the launcher's environment and security")
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.CreateProcessW.argtypes = [
        wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.LPVOID, wintypes.LPVOID,
        wintypes.BOOL, wintypes.DWORD, wintypes.LPVOID, wintypes.LPCWSTR,
        ctypes.POINTER(StartupInfoEx), ctypes.POINTER(ProcessInfo),
    ]
    api.CreateProcessW.restype = wintypes.BOOL
    api.InitializeProcThreadAttributeList.argtypes = [
        wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.c_size_t),
    ]
    api.InitializeProcThreadAttributeList.restype = wintypes.BOOL
    api.UpdateProcThreadAttribute.argtypes = [
        wintypes.LPVOID, wintypes.DWORD, ctypes.c_size_t, wintypes.LPVOID,
        ctypes.c_size_t, wintypes.LPVOID, wintypes.LPVOID,
    ]
    api.UpdateProcThreadAttribute.restype = wintypes.BOOL
    api.DeleteProcThreadAttributeList.argtypes = [wintypes.LPVOID]
    api.DeleteProcThreadAttributeList.restype = None
    native = StartupInfoEx()
    native.StartupInfo.cb = ctypes.sizeof(StartupInfo)
    native.StartupInfo.lpDesktop = desktop_name
    for field in ("dwFlags", "wShowWindow", "hStdInput", "hStdOutput", "hStdError"):
        setattr(native.StartupInfo, field, getattr(startupinfo, field))
    attributes = startupinfo.lpAttributeList or {}
    if set(attributes) - {"handle_list"}:
        raise ValueError("Unsupported isolated test process attributes")
    handles = attributes.get("handle_list") or []
    attribute_buffer = None
    try:
        if handles:
            size = ctypes.c_size_t()
            api.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(size))
            if not size.value:
                raise ctypes.WinError(ctypes.get_last_error())
            buffer = ctypes.create_string_buffer(size.value)
            if not api.InitializeProcThreadAttributeList(buffer, 1, 0, ctypes.byref(size)):
                raise ctypes.WinError(ctypes.get_last_error())
            attribute_buffer = buffer
            handle_array = (wintypes.HANDLE * len(handles))(*handles)
            if not api.UpdateProcThreadAttribute(
                buffer, 0, 0x00020002, handle_array, ctypes.sizeof(handle_array), None, None,
            ):
                raise ctypes.WinError(ctypes.get_last_error())
            native.lpAttributeList = ctypes.cast(buffer, wintypes.LPVOID)
            native.StartupInfo.cb = ctypes.sizeof(StartupInfoEx)
            creationflags |= 0x00080000
        process = ProcessInfo()
        if not api.CreateProcessW(
            application, ctypes.create_unicode_buffer(command_line), None, None,
            inherit_handles, creationflags, None, cwd, ctypes.byref(native), ctypes.byref(process),
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        return process.hProcess, process.hThread, process.dwProcessId, process.dwThreadId
    finally:
        if attribute_buffer is not None:
            api.DeleteProcThreadAttributeList(attribute_buffer)


def _filter_destroyed_theme_warning(output: str) -> str:
    warning = re.compile(
        r'(?m)^can.t invoke "event" command: application has been destroyed\r?\n'
        r'[ \t]+while executing\r?\n'
        r'"event generate \$w <<ThemeChanged>>"\r?\n'
        r'[ \t]+\(procedure "ttk::ThemeChanged" line 6\)\r?\n'
        r'[ \t]+invoked from within\r?\n'
        r'"ttk::ThemeChanged"\r?\n?'
    )
    return warning.sub("", output)


def _run_isolated_gui_command(command):
    with _isolated_gui_desktop() as desktop_name:
        native_create_process = subprocess._winapi.CreateProcess
        subprocess._winapi.CreateProcess = lambda *arguments: _create_process_on_desktop(desktop_name, *arguments)
        try:
            result = run_background(
                command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True,
            )
            output = _filter_destroyed_theme_warning(result.stdout or "")
            if output:
                sys.stdout.write(output)
                sys.stdout.flush()
            return result.returncode
        finally:
            subprocess._winapi.CreateProcess = native_create_process


def run_background(command, *, isolate_gui=False, **options):
    options = _background_options(options)
    if isolate_gui and sys.platform == "win32":
        if isinstance(command, (str, bytes)) or options.get("shell"):
            raise ValueError("GUI isolation requires an explicit command argument list")
        command = [sys.executable, "-B", str(Path(__file__).resolve()), "--isolated-gui", *command]
    return subprocess.run(command, **options)


def popen_background(command, **options):
    return subprocess.Popen(command, **_background_options(options))


if __name__ == "__main__":
    if sys.platform != "win32" or len(sys.argv) < 3 or sys.argv[1] != "--isolated-gui":
        raise SystemExit("Usage: process_launch.py --isolated-gui <command> [arguments]")
    raise SystemExit(_run_isolated_gui_command(sys.argv[2:]))
