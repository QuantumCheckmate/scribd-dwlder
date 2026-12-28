"""GUI launcher for Scribd PDF Downloader (double-click friendly)."""

from __future__ import annotations

import os
import sys
import traceback
from importlib.util import find_spec


def _translate(key: str, **kwargs) -> str:
    try:
        from scribd_dwlder.i18n import normalize_language, set_language, t

        raw = os.environ.get("SCRIBD_LANG", "").strip()
        if raw:
            try:
                set_language(normalize_language(raw))
            except ValueError:
                pass
        return t(key, **kwargs)
    except Exception:
        fallback = {
            "run.missing_package": (
                "A required package is missing: {name}\n\n"
                "Python interpreter:\n    {python}\n\n"
                "Open a terminal in this folder and run:\n"
                "    \"{python}\" -m pip install -r requirements.txt\n\n"
                "Then start the app again."
            ),
            "run.missing_tkinter": (
                "Tkinter (Tcl/Tk) is required for the graphical interface but "
                "is not installed.\n\nOn Windows, repair Python and enable "
                "'tcl/tk and IDLE'. On Linux, install your distribution's "
                "python3-tk package. Then start the app again."
            ),
            "run.unsupported_python": (
                "Python 3.10 or newer is required.\n\nCurrent version: {version}"
            ),
            "run.start_failed": (
                "Could not start Scribd PDF Downloader:\n\n{details}"
            ),
            "run.crashed": (
                "Scribd PDF Downloader stopped unexpectedly:\n\n{details}"
            ),
        }
        return fallback.get(key, key).format(**kwargs)


def _show_native_windows_error(message: str) -> bool:
    """Show an error without Tkinter, including from a pythonw process."""
    if os.name != "nt":
        return False
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(
            None, str(message), "Scribd PDF Downloader", 0x10
        )
        return True
    except Exception:
        return False


def _show_startup_error(message: str) -> None:
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        try:
            messagebox.showerror("Scribd PDF Downloader", message)
        finally:
            root.destroy()
        return
    except Exception:
        if _show_native_windows_error(message):
            return
    try:
        print(message, file=sys.stderr)
    except Exception:
        pass


def _check_packages() -> None:
    """Keep startup diagnostics without loading the download and PDF libraries."""
    for name in ("curl_cffi", "pymupdf", "requests", "urllib3", "PIL"):
        if find_spec(name) is None:
            raise ModuleNotFoundError(f"No module named '{name}'", name=name)


def main(*, try_environment: bool = False) -> int:
    # The VBS launcher retries interpreter selection if its first Python cannot
    # run the app. A distinct exit code avoids showing an error dialog twice.
    error_shown = 3 if try_environment else 1
    if sys.version_info < (3, 10):
        if try_environment:
            return 2
        version = ".".join(str(part) for part in sys.version_info[:3])
        _show_startup_error(
            _translate("run.unsupported_python", version=version)
        )
        return 1
    try:
        from scribd_dwlder.gui import main as gui_main

        _check_packages()
    except ModuleNotFoundError as exc:
        if try_environment:
            return 2
        key = (
            "run.missing_tkinter"
            if exc.name in {"tkinter", "_tkinter"}
            else "run.missing_package"
        )
        _show_startup_error(
            _translate(key, name=exc.name, python=sys.executable)
        )
        return error_shown
    except Exception:
        _show_startup_error(
            _translate("run.start_failed", details=traceback.format_exc())
        )
        return error_shown

    try:
        gui_main()
    except Exception:
        _show_startup_error(_translate("run.crashed", details=traceback.format_exc()))
        return error_shown
    return 0


if __name__ == "__main__":
    raise SystemExit(main(try_environment=sys.argv[1:] == ["--try-environment"]))
