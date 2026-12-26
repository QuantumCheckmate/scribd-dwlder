from __future__ import annotations

import builtins
import sys
import unittest
from unittest import mock

import run


class LauncherTests(unittest.TestCase):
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
