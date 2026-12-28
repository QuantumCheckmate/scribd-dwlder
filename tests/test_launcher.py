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
import venv
from pathlib import Path
from unittest import mock

import run


class LauncherTests(unittest.TestCase):
    def test_gui_startup_does_not_load_download_or_pdf_libraries(self) -> None:
        subprocess.run(
            [sys.executable, "-c", (
                "import sys, run\n"
                "from scribd_dwlder import gui\n"
                "gui.main = lambda: None\n"
                "assert run.main() == 0\n"
                "heavy = {'scribd_dwlder.core', 'pymupdf', 'requests', 'curl_cffi', 'PIL'}\n"
                "assert not heavy.intersection(sys.modules), heavy.intersection(sys.modules)\n"
            )],
            check=True,
            timeout=30,
        )

    def test_vbs_probe_reports_interpreter_even_when_packages_are_missing(self) -> None:
        launcher = Path(__file__).parents[1] / "Scribd Downloader.vbs"
        probe = re.search(r'^checkCode = "([^"\n]+)"', launcher.read_text(), re.M)[1]
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "interpreter.txt"
            missing = subprocess.run(
                [sys.executable, "-S", "-c", probe, str(output)], capture_output=True, text=True,
            )
            self.assertNotEqual(missing.returncode, 0)
            self.assertIn("ModuleNotFoundError", missing.stderr)
            self.assertEqual(Path(output.read_text(encoding="utf-16")), Path(sys.executable))

    def test_unsupported_python_is_reported_before_gui_import(self) -> None:
        with (
            mock.patch.object(run.sys, "version_info", (3, 9, 18)),
            mock.patch.object(run, "_show_startup_error") as show,
            mock.patch.object(run, "_translate", return_value="unsupported") as translate,
        ):
            self.assertEqual(run.main(), 1)

        translate.assert_called_once_with("run.unsupported_python", version="3.9.18")
        show.assert_called_once_with("unsupported")

    def test_trial_start_returns_quietly_if_python_or_dependencies_are_missing(self) -> None:
        with mock.patch.object(run, "_show_startup_error") as show:
            with mock.patch.object(run.sys, "version_info", (3, 9, 18)):
                self.assertEqual(run.main(try_environment=True), 2)
            with mock.patch.object(run, "find_spec", return_value=None):
                self.assertEqual(run.main(try_environment=True), 2)
        show.assert_not_called()

    def test_trial_start_reports_a_gui_crash_only_once(self) -> None:
        with (
            mock.patch("scribd_dwlder.gui.main", side_effect=RuntimeError("GUI failed")),
            mock.patch.object(run, "_show_startup_error") as show,
        ):
            self.assertEqual(run.main(try_environment=True), 3)
        show.assert_called_once()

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
        with (
            mock.patch.object(
                run, "find_spec", side_effect=lambda name: None if name == "pymupdf" else True,
            ),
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

    @unittest.skipUnless(sys.platform == "win32", "requires Windows Script Host")
    def test_vbs_launches_pythonw_directly_or_uses_a_hidden_probe(self) -> None:
        for retry in (False, True):
            with self.subTest(retry=retry):
                self._check_vbs_launch(retry=retry)

    def _check_vbs_launch(self, *, retry: bool) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            installation = root / "Python d'essai é"
            venv.create(installation, with_pip=False)
            interpreter_dir = installation / "Scripts"
            # Provide discoverable packages without relying on the host installation.
            for name in ("curl_cffi", "pymupdf", "requests", "urllib3", "PIL"):
                (root / f"{name}.py").touch()
            (root / "sitecustomize.py").write_text(
                "import ctypes, sys\n"
                "from pathlib import Path\n"
                "if sys.argv[0] == '-c':\n"
                "    console = ctypes.windll.kernel32.GetConsoleWindow\n"
                "    console.restype = ctypes.c_void_p\n"
                "    is_visible = ctypes.windll.user32.IsWindowVisible\n"
                "    is_visible.argtypes = (ctypes.c_void_p,)\n"
                "    visible = is_visible(console())\n"
                "    Path('probe.txt').write_text(str(visible), encoding='utf-8')\n",
                encoding="utf-8",
            )
            marker = root / "launched.txt"
            (root / "run.py").write_text(
                "import os, sys\nfrom pathlib import Path\n"
                "from importlib.util import find_spec\n"
                "def _check_packages():\n"
                "    assert find_spec('pymupdf') is not None\n"
                "if __name__ == '__main__':\n"
                "    if '--try-environment' in sys.argv and os.getenv('TEST_RETRY') == '1':\n"
                "        sys.exit(2)\n"
                "    Path('launched.tmp').write_text(\n"
                "        f'{os.getpid()}\\n{os.getppid()}\\n{sys.executable}', encoding='utf-8')\n"
                "    Path('launched.tmp').rename('launched.txt')\n",
                encoding="utf-8",
            )
            launcher = root / "Scribd Downloader.vbs"
            shutil.copyfile(Path(__file__).parents[1] / launcher.name, launcher)
            environment = os.environ.copy()
            environment["PATH"] = str(interpreter_dir) + os.pathsep + environment["PATH"]
            environment["PYTHONPATH"] = str(root)
            environment["TEST_RETRY"] = str(int(retry))

            result = subprocess.run(
                ["wscript", "//b", str(launcher)],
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
            self.assertTrue(marker.exists(), "the launcher did not start run.py")
            pid, parent_pid, launched_interpreter = marker.read_text(encoding="utf-8").splitlines()
            # Windows venv executables can keep a redirector running until Python exits.
            from ctypes import WinDLL, wintypes

            kernel32 = WinDLL("kernel32")
            kernel32.OpenProcess.restype = wintypes.HANDLE
            kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
            kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
            for process_id in (pid, parent_pid):
                handle = kernel32.OpenProcess(0x00100000, False, int(process_id))  # SYNCHRONIZE
                if handle:
                    try:
                        self.assertEqual(kernel32.WaitForSingleObject(handle, 15000), 0)
                    finally:
                        kernel32.CloseHandle(handle)
            probe = root / "probe.txt"
            if retry:
                self.assertEqual(probe.read_text(encoding="utf-8"), "0")
            else:
                self.assertFalse(probe.exists(), "the direct launch should skip interpreter probes")
            expected = interpreter_dir / "pythonw.exe"
            # Windows may return a long path for the same file found via an 8.3 path.
            self.assertTrue(
                Path(launched_interpreter).samefile(expected),
                f"Expected {expected}, but launched {launched_interpreter}",
            )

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
