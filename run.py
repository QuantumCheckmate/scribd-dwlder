"""GUI launcher for Scribd PDF Downloader (double-click friendly)."""

from __future__ import annotations

import os
import sys
import traceback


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
                "Open a terminal in this folder and run:\n"
                "    pip install -r requirements.txt\n\n"
                "Then start the app again."
            ),
            "run.start_failed": (
                "Could not start Scribd PDF Downloader:\n\n{details}"
            ),
            "run.crashed": (
                "Scribd PDF Downloader stopped unexpectedly:\n\n{details}"
            ),
        }
        return fallback.get(key, key).format(**kwargs)


def _show_startup_error(message: str) -> None:
    try:
        import tkinter as tk
        from tkinter import messagebox

        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Scribd PDF Downloader", message)
        root.destroy()
    except Exception:
        try:
            print(message, file=sys.stderr)
        except Exception:
            pass


def main() -> int:
    try:
        from scribd_dwlder.gui import main as gui_main
    except ModuleNotFoundError as exc:
        _show_startup_error(_translate("run.missing_package", name=exc.name))
        return 1
    except Exception:
        _show_startup_error(
            _translate("run.start_failed", details=traceback.format_exc())
        )
        return 1

    try:
        gui_main()
    except Exception:
        _show_startup_error(_translate("run.crashed", details=traceback.format_exc()))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
