"""Tkinter GUI for Scribd PDF Downloader."""

from __future__ import annotations

import os
import queue
import re
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

from .core import (
    APP_NAME,
    CancelledError,
    DownloadError,
    DownloadOptions,
    DownloadResult,
    default_download_dir,
    download_document,
    normalize_scribd_url,
)

BG = "#f3f5f9"
CARD_BORDER = "#dfe4ec"
TEXT = "#111827"
TEXT_MUTED = "#6b7280"
ACCENT = "#2563eb"
ACCENT_HOVER = "#1d4ed8"
SUCCESS = "#047857"
DANGER = "#b91c1c"

if sys.platform.startswith("win"):
    FONT_FAMILY = "Segoe UI"
    MONO_FONT = "Consolas"
elif sys.platform == "darwin":
    FONT_FAMILY = "SF Pro Text"
    MONO_FONT = "Menlo"
else:
    FONT_FAMILY = "DejaVu Sans"
    MONO_FONT = "DejaVu Sans Mono"


def _enable_dpi_awareness() -> None:
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def _open_path(path: Path) -> None:
    if sys.platform.startswith("win"):
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


class ScribdDownloaderGUI:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.queue: queue.Queue = queue.Queue()
        self.worker: threading.Thread | None = None
        self.cancel_event = threading.Event()
        self.last_pdf: Path | None = None
        self.busy = False

        self.url_var = tk.StringVar()
        self.output_var = tk.StringVar(value=default_download_dir())

        self._configure_window()
        self._build_ui()
        self._prefill_from_clipboard()
        self.root.after(80, self._poll_queue)

    # ------------------------------------------------------------------ UI
    def _configure_window(self) -> None:
        self.root.title(APP_NAME)
        self.root.configure(bg=BG)
        self.root.minsize(720, 600)
        try:
            dpi = float(self.root.winfo_fpixels("1i"))
            if dpi > 0:
                self.root.tk.call("tk", "scaling", dpi / 72.0)
        except Exception:
            pass

        style = ttk.Style(self.root)
        for theme in ("vista", "clam", "default"):
            if theme in style.theme_names():
                style.theme_use(theme)
                break
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background="#ffffff")
        style.configure("TButton", font=(FONT_FAMILY, 10), padding=(10, 4))
        style.configure("TEntry", padding=(6, 4))
        style.configure("TProgressbar", thickness=10)

        width, height = 800, 670
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 3)
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=(24, 20, 24, 18))
        outer.grid(row=0, column=0, sticky="nsew")
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(0, weight=1)
        outer.grid_columnconfigure(0, weight=1)
        outer.grid_rowconfigure(11, weight=1)

        # Header
        tk.Label(
            outer,
            text="Scribd PDF Downloader",
            font=(FONT_FAMILY, 20, "bold"),
            bg=BG,
            fg=TEXT,
        ).grid(row=0, column=0, sticky="w")
        tk.Label(
            outer,
            text="Paste a Scribd document link and save it as a high-quality PDF.",
            font=(FONT_FAMILY, 10),
            bg=BG,
            fg=TEXT_MUTED,
        ).grid(row=1, column=0, sticky="w", pady=(2, 16))

        # URL
        tk.Label(
            outer,
            text="Document link",
            font=(FONT_FAMILY, 10, "bold"),
            bg=BG,
            fg="#374151",
        ).grid(row=2, column=0, sticky="w")
        url_row = ttk.Frame(outer)
        url_row.grid(row=3, column=0, sticky="ew", pady=(5, 3))
        url_row.grid_columnconfigure(0, weight=1)
        self.url_entry = ttk.Entry(
            url_row, textvariable=self.url_var, font=(FONT_FAMILY, 11)
        )
        self.url_entry.grid(row=0, column=0, sticky="ew", ipady=2)
        self.url_entry.bind("<Return>", lambda _e: self.start_download())
        self.paste_btn = ttk.Button(
            url_row, text="Paste", width=8, command=self._paste_url
        )
        self.paste_btn.grid(row=0, column=1, padx=(8, 0))
        tk.Label(
            outer,
            text="Works with www.scribd.com/doc/…, ro.scribd.com/document/… and other Scribd links.",
            font=(FONT_FAMILY, 9),
            bg=BG,
            fg=TEXT_MUTED,
        ).grid(row=4, column=0, sticky="w")

        # Output folder
        tk.Label(
            outer,
            text="Save to folder",
            font=(FONT_FAMILY, 10, "bold"),
            bg=BG,
            fg="#374151",
        ).grid(row=5, column=0, sticky="w", pady=(14, 0))
        out_row = ttk.Frame(outer)
        out_row.grid(row=6, column=0, sticky="ew", pady=(5, 0))
        out_row.grid_columnconfigure(0, weight=1)
        self.output_entry = ttk.Entry(
            out_row, textvariable=self.output_var, font=(FONT_FAMILY, 10)
        )
        self.output_entry.grid(row=0, column=0, sticky="ew", ipady=2)
        self.browse_btn = ttk.Button(
            out_row, text="Browse…", width=10, command=self._browse_folder
        )
        self.browse_btn.grid(row=0, column=1, padx=(8, 0))

        # Action row
        action_row = ttk.Frame(outer)
        action_row.grid(row=7, column=0, sticky="ew", pady=(18, 10))
        action_row.grid_columnconfigure(2, weight=1)
        self.download_btn = tk.Button(
            action_row,
            text="Download PDF",
            command=self.start_download,
            bg=ACCENT,
            fg="white",
            activebackground=ACCENT_HOVER,
            activeforeground="white",
            disabledforeground="#c7d2fe",
            relief="flat",
            bd=0,
            padx=22,
            pady=8,
            font=(FONT_FAMILY, 10, "bold"),
            cursor="hand2",
        )
        self.download_btn.grid(row=0, column=0, sticky="w")
        self.download_btn.bind(
            "<Enter>",
            lambda _e: self._hover_download(True),
        )
        self.download_btn.bind(
            "<Leave>",
            lambda _e: self._hover_download(False),
        )
        self.cancel_btn = ttk.Button(
            action_row, text="Cancel", width=10, command=self.cancel_download
        )
        self.cancel_btn.grid(row=0, column=1, padx=(10, 0))
        self.cancel_btn.state(["disabled"])
        self.percent_label = tk.Label(
            action_row,
            text="0%",
            font=(FONT_FAMILY, 11, "bold"),
            bg=BG,
            fg=ACCENT,
        )
        self.percent_label.grid(row=0, column=3, sticky="e")

        # Progress + status
        self.progress = ttk.Progressbar(
            outer, mode="determinate", maximum=100.0, value=0.0
        )
        self.progress.grid(row=8, column=0, sticky="ew")
        self.status_label = tk.Label(
            outer,
            text="Ready — paste a link to begin.",
            font=(FONT_FAMILY, 10),
            bg=BG,
            fg="#374151",
            anchor="w",
        )
        self.status_label.grid(row=9, column=0, sticky="ew", pady=(6, 12))

        # Activity log
        tk.Label(
            outer,
            text="Activity",
            font=(FONT_FAMILY, 10, "bold"),
            bg=BG,
            fg="#374151",
        ).grid(row=10, column=0, sticky="w", pady=(0, 5))
        log_frame = tk.Frame(
            outer,
            bg="#ffffff",
            highlightbackground=CARD_BORDER,
            highlightthickness=1,
        )
        log_frame.grid(row=11, column=0, sticky="nsew")
        log_frame.grid_rowconfigure(0, weight=1)
        log_frame.grid_columnconfigure(0, weight=1)
        self.log_text = scrolledtext.ScrolledText(
            log_frame,
            height=8,
            state="disabled",
            wrap="word",
            font=(MONO_FONT, 9),
            bg="#ffffff",
            fg=TEXT,
            relief="flat",
            bd=0,
            padx=8,
            pady=6,
            cursor="arrow",
        )
        self.log_text.grid(row=0, column=0, sticky="nsew")
        self.log_text.tag_configure("muted", foreground=TEXT_MUTED)
        self.log_text.tag_configure("success", foreground=SUCCESS)
        self.log_text.tag_configure("error", foreground=DANGER)

        # Footer
        footer = ttk.Frame(outer)
        footer.grid(row=12, column=0, sticky="ew", pady=(12, 0))
        footer.grid_columnconfigure(2, weight=1)
        self.open_pdf_btn = ttk.Button(
            footer, text="Open PDF", width=12, command=self._open_pdf
        )
        self.open_pdf_btn.grid(row=0, column=0, sticky="w")
        self.open_pdf_btn.state(["disabled"])
        self.open_folder_btn = ttk.Button(
            footer, text="Open Folder", width=13, command=self._open_folder
        )
        self.open_folder_btn.grid(row=0, column=1, padx=(8, 0), sticky="w")
        tk.Label(
            footer,
            text="Text pages are rendered with your installed Edge/Chrome.",
            font=(FONT_FAMILY, 9),
            bg=BG,
            fg=TEXT_MUTED,
        ).grid(row=0, column=3, sticky="e")

        self._append_log(
            "Ready. Paste a Scribd link above, choose a folder and click Download PDF.",
            "muted",
        )

    # ------------------------------------------------------------ helpers
    def _hover_download(self, entering: bool) -> None:
        if self.busy:
            return
        self.download_btn.configure(bg=ACCENT_HOVER if entering else ACCENT)

    def _append_log(self, message: str, tag: str | None = None) -> None:
        stamp = time.strftime("%H:%M:%S")
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"[{stamp}] {message}\n", (tag,) if tag else ())
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _set_progress(self, percent: float, message: str) -> None:
        percent = max(0.0, min(100.0, float(percent)))
        self.progress["value"] = percent
        self.percent_label.configure(text=f"{percent:.0f}%")
        self.status_label.configure(text=message)

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        if busy:
            self.url_entry.state(["disabled"])
            self.paste_btn.state(["disabled"])
            self.output_entry.state(["disabled"])
            self.browse_btn.state(["disabled"])
            self.cancel_btn.state(["!disabled"])
            self.download_btn.configure(
                state="disabled", bg="#93c5fd", cursor="arrow"
            )
        else:
            self.url_entry.state(["!disabled"])
            self.paste_btn.state(["!disabled"])
            self.output_entry.state(["!disabled"])
            self.browse_btn.state(["!disabled"])
            self.cancel_btn.state(["disabled"])
            self.download_btn.configure(
                state="normal", bg=ACCENT, cursor="hand2"
            )

    def _prefill_from_clipboard(self) -> None:
        try:
            clip = self.root.clipboard_get().strip()
        except Exception:
            return
        if re.search(
            r"(?:https?://)?(?:[\w-]+\.)*scribd\.com/(?:doc|document|read|embeds)/\d+",
            clip,
            re.I,
        ):
            match = re.search(
                r"(?:https?://)?(?:[\w-]+\.)*scribd\.com/(?:doc|document|read|embeds)/\d+[^\s]*",
                clip,
                re.I,
            )
            if match:
                self.url_var.set(match.group(0))
                self._append_log("Pasted a Scribd link from the clipboard.", "muted")

    def _paste_url(self) -> None:
        try:
            clip = self.root.clipboard_get().strip()
        except Exception:
            clip = ""
        if not clip:
            return
        match = re.search(
            r"(?:https?://)?(?:[\w-]+\.)*scribd\.com/(?:doc|document|read|embeds)/\d+[^\s]*",
            clip,
            re.I,
        )
        self.url_var.set(match.group(0) if match else clip)
        self.url_entry.focus_set()

    def _browse_folder(self) -> None:
        initial = self.output_var.get().strip() or default_download_dir()
        folder = filedialog.askdirectory(
            parent=self.root, initialdir=initial, title="Choose a folder for the PDF"
        )
        if folder:
            self.output_var.set(folder)

    # ----------------------------------------------------------- download
    def start_download(self) -> None:
        if self.busy:
            return
        url_text = self.url_var.get().strip()
        try:
            normalize_scribd_url(url_text)
        except DownloadError as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self.root)
            self.url_entry.focus_set()
            return

        out_text = self.output_var.get().strip() or default_download_dir()
        out_dir = Path(out_text).expanduser()
        try:
            out_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            messagebox.showerror(
                APP_NAME,
                f"Could not create the output folder:\n{out_dir}\n\n{exc}",
                parent=self.root,
            )
            return
        if not out_dir.is_dir():
            messagebox.showerror(
                APP_NAME,
                f"The output path is not a folder:\n{out_dir}",
                parent=self.root,
            )
            return
        self.output_var.set(str(out_dir))

        self.cancel_event = threading.Event()
        self.last_pdf = None
        self.open_pdf_btn.state(["disabled"])
        self._set_busy(True)
        self._clear_log()
        self._set_progress(0.0, "Starting download…")
        self._append_log(f"Starting download: {url_text}")

        options = DownloadOptions()
        worker = threading.Thread(
            target=self._worker,
            args=(url_text, out_dir, options, self.cancel_event),
            daemon=True,
        )
        self.worker = worker
        worker.start()

    def cancel_download(self) -> None:
        if not self.busy:
            return
        self.cancel_event.set()
        self.cancel_btn.state(["disabled"])
        self.status_label.configure(text="Cancelling…")
        self._append_log("Cancelling download…", "muted")

    def _worker(
        self,
        url: str,
        out_dir: Path,
        options: DownloadOptions,
        cancel: threading.Event,
    ) -> None:
        def progress(pct: float, msg: str) -> None:
            self.queue.put(("progress", pct, msg))

        def log(msg: str) -> None:
            self.queue.put(("log", msg))

        try:
            result = download_document(
                url,
                out_dir,
                options=options,
                progress=progress,
                log=log,
                cancel_event=cancel,
            )
            self.queue.put(("done", result))
        except CancelledError:
            self.queue.put(("cancelled",))
        except DownloadError as exc:
            self.queue.put(("error", str(exc), None))
        except Exception as exc:  # unexpected bug / environment error
            self.queue.put(("error", f"Unexpected error: {exc}", traceback.format_exc()))

    def _poll_queue(self) -> None:
        try:
            while True:
                item = self.queue.get_nowait()
                kind = item[0]
                if kind == "progress":
                    self._set_progress(item[1], item[2])
                elif kind == "log":
                    self._append_log(item[1])
                elif kind == "done":
                    self._handle_done(item[1])
                elif kind == "cancelled":
                    self._handle_cancelled()
                elif kind == "error":
                    self._handle_error(item[1], item[2])
        except queue.Empty:
            pass
        try:
            self.root.after(80, self._poll_queue)
        except tk.TclError:
            pass

    def _handle_done(self, result: DownloadResult) -> None:
        self.last_pdf = Path(result.path)
        self._set_busy(False)
        self._set_progress(100.0, f"Done — saved to {self.last_pdf.name}")
        try:
            size_mb = self.last_pdf.stat().st_size / (1024 * 1024)
        except OSError:
            size_mb = 0.0
        self._append_log(
            f"Saved: {self.last_pdf}  "
            f"({result.page_count} pages, {size_mb:.1f} MB, {result.elapsed:.0f}s)",
            "success",
        )
        self.open_pdf_btn.state(["!disabled"])
        messagebox.showinfo(
            "Download complete",
            f"Your PDF is ready:\n\n{self.last_pdf}\n\n"
            f"{result.title}\n{result.page_count} pages · {size_mb:.1f} MB",
            parent=self.root,
        )

    def _handle_cancelled(self) -> None:
        self._set_busy(False)
        self._set_progress(0.0, "Cancelled")
        self._append_log("Download cancelled. No incomplete PDF was kept.", "error")

    def _handle_error(self, message: str, details: str | None) -> None:
        self._set_busy(False)
        self._set_progress(0.0, "Download failed")
        self._append_log(f"Error: {message}", "error")
        if details:
            self._append_log(details.strip(), "muted")
        messagebox.showerror("Download failed", message, parent=self.root)

    # ------------------------------------------------------------- footer
    def _open_pdf(self) -> None:
        if self.last_pdf and self.last_pdf.is_file():
            try:
                _open_path(self.last_pdf)
            except Exception as exc:
                messagebox.showerror(
                    APP_NAME, f"Could not open the PDF:\n{exc}", parent=self.root
                )

    def _open_folder(self) -> None:
        if self.last_pdf and self.last_pdf.exists():
            folder = self.last_pdf.parent
            if sys.platform.startswith("win"):
                try:
                    subprocess.Popen(
                        ["explorer", f"/select,{self.last_pdf}"]
                    )
                    return
                except Exception:
                    pass
            try:
                _open_path(folder if folder.is_dir() else self.last_pdf)
            except Exception as exc:
                messagebox.showerror(
                    APP_NAME,
                    f"Could not open the folder:\n{exc}",
                    parent=self.root,
                )
            return
        folder_text = self.output_var.get().strip() or default_download_dir()
        folder = Path(folder_text).expanduser()
        try:
            folder.mkdir(parents=True, exist_ok=True)
            _open_path(folder)
        except Exception as exc:
            messagebox.showerror(
                APP_NAME, f"Could not open the folder:\n{exc}", parent=self.root
            )

    def _on_close(self) -> None:
        if self.busy:
            if not messagebox.askyesno(
                APP_NAME,
                "A download is still in progress.\n\nCancel it and exit?",
                parent=self.root,
            ):
                return
            self.cancel_event.set()
        self.root.destroy()


def main() -> None:
    _enable_dpi_awareness()
    root = tk.Tk()
    ScribdDownloaderGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
