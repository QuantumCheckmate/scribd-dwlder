from __future__ import annotations

import builtins
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import run


class LauncherTests(unittest.TestCase):
    def test_vbs_probe_requires_runtime_imports(self) -> None:
        launcher = Path(__file__).parents[1] / "Scribd Downloader.vbs"
        probe = re.search(r'^checkCode = "([^"\n]+)"', launcher.read_text(), re.M)[1]
        installed = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True)
        if installed.returncode == 0:
            self.assertEqual(Path(installed.stdout.strip()), Path(sys.executable))
        missing = subprocess.run(
            [sys.executable, "-S", "-c", probe], capture_output=True, text=True,
        )
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("ModuleNotFoundError", missing.stderr)
        self.assertEqual(Path(missing.stdout.strip()), Path(sys.executable))

    def test_unsupported_python_is_reported_before_gui_import(self) -> None:
        with (
            mock.patch.object(run.sys, "version_info", (3, 9, 18)),
            mock.patch.object(run, "_show_startup_error") as show,
            mock.patch.object(run, "_translate", return_value="unsupported") as translate,
        ):
            self.assertEqual(run.main(), 1)

        translate.assert_called_once_with("run.unsupported_python", version="3.9.18")
        show.assert_called_once_with("unsupported")

    def test_missing_tkinter_has_specific_installation_message(self) -> None:
        original_import = builtins.__import__

        def fake_import(name, *args, **kwargs):
            if name == "scribd_dwlder.gui":
                raise ModuleNotFoundError("No module named 'tkinter'", name="tkinter")
            return original_import(name, *args, **kwargs)

        with (
            mock.patch("builtins.__import__", side_effect=fake_import),
            mock.patch.object(run, "_show_startup_error") as show,
            mock.patch.object(run, "_translate", return_value="install tk") as translate,
        ):
            self.assertEqual(run.main(), 1)

        translate.assert_called_once_with(
            "run.missing_tkinter",
            name="tkinter",
            python=sys.executable,
        )
        show.assert_called_once_with("install tk")

    def test_other_missing_packages_keep_requirements_instructions(self) -> None:
        original_import = builtins.__import__

        def fake_import(name, *args, **kwargs):
            if name == "scribd_dwlder.gui":
                raise ModuleNotFoundError("No module named 'pymupdf'", name="pymupdf")
            return original_import(name, *args, **kwargs)

        with (
            mock.patch("builtins.__import__", side_effect=fake_import),
            mock.patch.object(run, "_show_startup_error"),
            mock.patch.object(run, "_translate", return_value="install package") as translate,
        ):
            self.assertEqual(run.main(), 1)

        translate.assert_called_once_with(
            "run.missing_package",
            name="pymupdf",
            python=sys.executable,
        )

    def test_missing_package_error_uses_the_active_interpreter(self) -> None:
        message = run._translate(
            "run.missing_package",
            name="curl_cffi",
            python=r"C:\Python312\python.exe",
        )

        self.assertIn(r"C:\Python312\python.exe", message)
        self.assertIn("-m pip install -r requirements.txt", message)

    @unittest.skipUnless(sys.platform.startswith("win"), "requires cscript on Windows")
    def test_vbs_launches_sibling_of_health_checked_interpreter(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            interpreter_dir = root / "mixed installation"
            interpreter_dir.mkdir()
            fake_console = interpreter_dir / "python.exe"
            fake_windowless = interpreter_dir / "pythonw.exe"
            os.link(sys.executable, fake_console)
            os.link(Path(sys.executable).with_name("pythonw.exe"), fake_windowless)
            (interpreter_dir / "python.cmd").write_text(
                f"@echo off\r\necho {fake_console}\r\nexit /b 0\r\n",
                encoding="ascii",
            )
            marker = root / "launched.txt"
            (root / "run.py").write_text(
                "import os\nfrom pathlib import Path\n"
                f"Path({str(marker)!r}).write_text(str(os.getpid()), encoding='utf-8')\n",
                encoding="utf-8",
            )
            launcher = root / "Scribd Downloader.vbs"
            shutil.copyfile(Path(__file__).parents[1] / launcher.name, launcher)
            environment = os.environ.copy()
            environment["PATH"] = str(interpreter_dir) + os.pathsep + environment["PATH"]

            result = subprocess.run(
                ["cscript", "//nologo", str(launcher)],
                cwd=root,
                env=environment,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            deadline = time.monotonic() + 15
            while not marker.exists() and time.monotonic() < deadline:
                time.sleep(0.1)
            pid = int(marker.read_text(encoding="utf-8"))
            import ctypes

            kernel32 = ctypes.windll.kernel32
            handle = kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
            if handle:
                self.assertEqual(kernel32.WaitForSingleObject(handle, 15000), 0)
                kernel32.CloseHandle(handle)

    def test_tk_failure_uses_native_windows_fallback_before_stderr(self) -> None:
        with (
            mock.patch.dict(sys.modules, {"tkinter": None, "tkinter.messagebox": None}),
            mock.patch.object(run, "_show_native_windows_error", return_value=True) as native,
            mock.patch("builtins.print") as print_mock,
        ):
            run._show_startup_error("problem")

        native.assert_called_once_with("problem")
        print_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()


def test_gui_package_module_calls_public_entry_point(monkeypatch):
    import runpy

    from scribd_dwlder import gui

    calls = []
    monkeypatch.setattr(gui, "main", lambda: calls.append(True))
    runpy.run_module("scribd_dwlder.gui", run_name="__main__")
    assert calls == [True]
