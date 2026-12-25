"""GUI launcher for Scribd PDF Downloader (double-click friendly)."""

from __future__ import annotations

import sys
import traceback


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
        _show_startup_error(
            f"A required package is missing: {exc.name}\n\n"
            "Open a terminal in this folder and run:\n"
            "    pip install -r requirements.txt\n\n"
            "Then start the app again."
        )
        return 1
    except Exception:
        _show_startup_error(
            "Could not start Scribd PDF Downloader:\n\n" + traceback.format_exc()
        )
        return 1

    try:
        gui_main()
    except Exception:
        _show_startup_error(
            "Scribd PDF Downloader stopped unexpectedly:\n\n" + traceback.format_exc()
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
