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
from tkinter import filedialog, messagebox, ttk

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

THEMES = {
    "dark": {
        "bg": "#0f172a",
        "title": "#f8fafc",
        "text": "#e5e7eb",
        "heading": "#cbd5e1",
        "text_muted": "#94a3b8",
        "accent": "#3b82f6",
        "accent_hover": "#2563eb",
        "accent_disabled": "#1e3a8a",
        "accent_disabled_fg": "#bfdbfe",
        "success": "#34d399",
        "danger": "#f87171",
        "entry_bg": "#111c31",
        "entry_disabled_bg": "#0b1220",
        "entry_fg": "#f8fafc",
        "entry_disabled_fg": "#64748b",
        "entry_border": "#334155",
        "button_bg": "#1e293b",
        "button_hover": "#334155",
        "button_fg": "#e2e8f0",
        "button_border": "#334155",
        "button_disabled_bg": "#172033",
        "button_disabled_fg": "#64748b",
        "progress_trough": "#1e293b",
        "log_bg": "#0b1220",
        "log_border": "#243044",
        "scrollbar_bg": "#334155",
        "scrollbar_hover": "#475569",
        "scrollbar_trough": "#0b1220",
        "scrollbar_fg": "#cbd5e1",
        "toggle_off": "#475569",
        "toggle_knob": "#ffffff",
    },
    "light": {
        "bg": "#f3f5f9",
        "title": "#111827",
        "text": "#111827",
        "heading": "#374151",
        "text_muted": "#6b7280",
        "accent": "#2563eb",
        "accent_hover": "#1d4ed8",
        "accent_disabled": "#93c5fd",
        "accent_disabled_fg": "#e0e7ff",
        "success": "#047857",
        "danger": "#b91c1c",
        "entry_bg": "#ffffff",
        "entry_disabled_bg": "#eef1f6",
        "entry_fg": "#111827",
        "entry_disabled_fg": "#9ca3af",
        "entry_border": "#cbd5e1",
        "button_bg": "#ffffff",
        "button_hover": "#eef2f7",
        "button_fg": "#1f2937",
        "button_border": "#cbd5e1",
        "button_disabled_bg": "#f1f5f9",
        "button_disabled_fg": "#9ca3af",
        "progress_trough": "#dbe2ec",
        "log_bg": "#ffffff",
        "log_border": "#dfe4ec",
        "scrollbar_bg": "#cbd5e1",
        "scrollbar_hover": "#94a3b8",
        "scrollbar_trough": "#eef1f6",
        "scrollbar_fg": "#475569",
        "toggle_off": "#cbd5e1",
        "toggle_knob": "#ffffff",
    },
}
DEFAULT_THEME = "dark"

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

        self.theme_name = DEFAULT_THEME
        self._themed: list[tuple[tk.Widget, str, str]] = []

        self.url_var = tk.StringVar()
        self.output_var = tk.StringVar(value=default_download_dir())

        self._configure_window()
        self._build_ui()
        self._apply_theme()
        self._prefill_from_clipboard()
        self.root.after(80, self._poll_queue)

    # ---------------------------------------------------------------- theme
    def _palette(self) -> dict[str, str]:
        return THEMES[self.theme_name]

    def _label_colors(self, role: str) -> tuple[str, str]:
        palette = self._palette()
        mapping = {
            "title": ("bg", "title"),
            "text": ("bg", "text"),
            "muted": ("bg", "text_muted"),
            "heading": ("bg", "heading"),
            "status": ("bg", "heading"),
            "percent": ("bg", "accent"),
        }
        bg_key, fg_key = mapping.get(role, ("bg", "text"))
        return palette[bg_key], palette[fg_key]

    def _make_label(
        self, parent: tk.Misc, text: str, role: str = "text", **kwargs
    ) -> tk.Label:
        bg, fg = self._label_colors(role)
        label = tk.Label(parent, text=text, bg=bg, fg=fg, **kwargs)
        self._themed.append((label, "label", role))
        return label

    def set_theme(self, name: str) -> None:
        """Switch between the built-in ``dark`` and ``light`` themes."""
        if name not in THEMES:
            raise ValueError(f"Unknown theme: {name}")
        if name != self.theme_name:
            self.theme_name = name
            self._apply_theme()

    def _toggle_theme(self, _event=None):
        self.set_theme("light" if self.theme_name == "dark" else "dark")
        return "break"

    def _draw_theme_toggle(self) -> None:
        palette = self._palette()
        canvas = self.theme_canvas
        canvas.delete("all")
        canvas.configure(bg=palette["bg"])

        is_dark = self.theme_name == "dark"
        track = palette["accent"] if is_dark else palette["toggle_off"]
        knob = palette["toggle_knob"]

        # Pill-shaped track (x: 1..45, y: 3..21) with a circular knob.
        canvas.create_oval(1, 3, 19, 21, fill=track, outline=track)
        canvas.create_oval(27, 3, 45, 21, fill=track, outline=track)
        canvas.create_rectangle(10, 3, 36, 21, fill=track, outline=track)
        knob_x = 34 if is_dark else 12
        canvas.create_oval(
            knob_x - 7, 5, knob_x + 7, 19, fill=knob, outline=knob
        )

    def _style_download_button(self) -> None:
        palette = self._palette()
        if self.busy:
            self.download_btn.configure(
                bg=palette["accent_disabled"],
                fg="#ffffff",
                activebackground=palette["accent_disabled"],
                activeforeground="#ffffff",
                disabledforeground=palette["accent_disabled_fg"],
                cursor="arrow",
            )
        else:
            self.download_btn.configure(
                bg=palette["accent"],
                fg="#ffffff",
                activebackground=palette["accent_hover"],
                activeforeground="#ffffff",
                disabledforeground=palette["accent_disabled_fg"],
                cursor="hand2",
            )

    def _apply_theme(self) -> None:
        palette = self._palette()
        self.root.configure(bg=palette["bg"])

        style = self.style
        style.configure("TFrame", background=palette["bg"])

        style.configure(
            "TButton",
            font=(FONT_FAMILY, 10),
            padding=(10, 4),
            background=palette["button_bg"],
            foreground=palette["button_fg"],
            bordercolor=palette["button_border"],
            lightcolor=palette["button_border"],
            darkcolor=palette["button_border"],
            focuscolor=palette["accent"],
            relief="flat",
            borderwidth=1,
        )
        style.map(
            "TButton",
            background=[
                ("disabled", palette["button_disabled_bg"]),
                ("pressed", palette["button_hover"]),
                ("active", palette["button_hover"]),
            ],
            foreground=[("disabled", palette["button_disabled_fg"])],
            bordercolor=[
                ("disabled", palette["button_border"]),
                ("focus", palette["accent"]),
                ("active", palette["button_border"]),
            ],
            lightcolor=[
                ("disabled", palette["button_border"]),
                ("active", palette["button_border"]),
            ],
            darkcolor=[
                ("disabled", palette["button_border"]),
                ("active", palette["button_border"]),
            ],
        )

        style.configure(
            "TEntry",
            padding=(6, 4),
            fieldbackground=palette["entry_bg"],
            foreground=palette["entry_fg"],
            insertcolor=palette["entry_fg"],
            bordercolor=palette["entry_border"],
            lightcolor=palette["entry_border"],
            darkcolor=palette["entry_border"],
            selectbackground=palette["accent"],
            selectforeground="#ffffff",
            relief="flat",
            borderwidth=1,
        )
        style.map(
            "TEntry",
            fieldbackground=[
                ("disabled", palette["entry_disabled_bg"]),
                ("readonly", palette["entry_disabled_bg"]),
            ],
            foreground=[("disabled", palette["entry_disabled_fg"])],
            insertcolor=[("disabled", palette["entry_disabled_fg"])],
            bordercolor=[("focus", palette["accent"])],
            lightcolor=[("focus", palette["accent"])],
            darkcolor=[("focus", palette["accent"])],
        )

        style.configure(
            "Horizontal.TProgressbar",
            troughcolor=palette["progress_trough"],
            background=palette["accent"],
            bordercolor=palette["progress_trough"],
            lightcolor=palette["accent"],
            darkcolor=palette["accent"],
            thickness=10,
            borderwidth=0,
        )

        style.configure(
            "Vertical.TScrollbar",
            background=palette["scrollbar_bg"],
            troughcolor=palette["scrollbar_trough"],
            bordercolor=palette["scrollbar_trough"],
            arrowcolor=palette["scrollbar_fg"],
            darkcolor=palette["scrollbar_bg"],
            lightcolor=palette["scrollbar_bg"],
            relief="flat",
            width=11,
            arrowsize=12,
        )
        style.map(
            "Vertical.TScrollbar",
            background=[
                ("pressed", palette["scrollbar_hover"]),
                ("active", palette["scrollbar_hover"]),
            ],
            darkcolor=[
                ("pressed", palette["scrollbar_hover"]),
                ("active", palette["scrollbar_hover"]),
            ],
            lightcolor=[
                ("pressed", palette["scrollbar_hover"]),
                ("active", palette["scrollbar_hover"]),
            ],
            arrowcolor=[("active", palette["text"])],
        )

        for widget, kind, role in self._themed:
            try:
                if not widget.winfo_exists():
                    continue
                if kind == "label":
                    bg, fg = self._label_colors(role)
                    widget.configure(bg=bg, fg=fg)
                elif kind == "log_frame":
                    widget.configure(
                        bg=palette["log_bg"],
                        highlightbackground=palette["log_border"],
                        highlightcolor=palette["log_border"],
                    )
                elif kind == "log_text":
                    widget.configure(
                        bg=palette["log_bg"],
                        fg=palette["text"],
                        insertbackground=palette["text"],
                        selectbackground=palette["accent"],
                        selectforeground="#ffffff",
                    )
            except tk.TclError:
                continue

        self.log_text.tag_configure("muted", foreground=palette["text_muted"])
        self.log_text.tag_configure("success", foreground=palette["success"])
        self.log_text.tag_configure("error", foreground=palette["danger"])

        self._style_download_button()
        self._draw_theme_toggle()

    # ------------------------------------------------------------------ UI
    def _configure_window(self) -> None:
        self.root.title(APP_NAME)
        self.root.configure(bg=self._palette()["bg"])
        self.root.minsize(720, 600)
        try:
            dpi = float(self.root.winfo_fpixels("1i"))
            if dpi > 0:
                self.root.tk.call("tk", "scaling", dpi / 72.0)
        except Exception:
            pass

        self.style = ttk.Style(self.root)
        # "clam" exposes the styling options used by both palettes.
        self.style.theme_use("clam")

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
        outer.grid_rowconfigure(10, weight=1)

        # Header with theme toggle
        header = ttk.Frame(outer)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        header.grid_columnconfigure(0, weight=1)
        title_col = ttk.Frame(header)
        title_col.grid(row=0, column=0, sticky="w")
        self._make_label(
            title_col,
            "Scribd PDF Downloader",
            "title",
            font=(FONT_FAMILY, 20, "bold"),
        ).pack(anchor="w")
        self._make_label(
            title_col,
            "Paste a Scribd document link and save it as a high-quality PDF.",
            "muted",
            font=(FONT_FAMILY, 10),
        ).pack(anchor="w", pady=(2, 0))

        toggle = ttk.Frame(header)
        toggle.grid(row=0, column=1, sticky="ne", pady=(4, 0))
        self.theme_canvas = tk.Canvas(
            toggle,
            width=46,
            height=24,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
            takefocus=1,
        )
        self.theme_canvas.pack(side="left")
        self.theme_label = self._make_label(
            toggle,
            "Dark theme",
            "text",
            font=(FONT_FAMILY, 10, "bold"),
            cursor="hand2",
        )
        self.theme_label.pack(side="left", padx=(8, 0))
        self.theme_canvas.bind("<Button-1>", self._toggle_theme)
        self.theme_canvas.bind("<space>", self._toggle_theme)
        self.theme_canvas.bind("<Return>", self._toggle_theme)
        self.theme_label.bind("<Button-1>", self._toggle_theme)

        # URL
        self._make_label(
            outer,
            "Document link",
            "heading",
            font=(FONT_FAMILY, 10, "bold"),
        ).grid(row=1, column=0, sticky="w")
        url_row = ttk.Frame(outer)
        url_row.grid(row=2, column=0, sticky="ew", pady=(5, 3))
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
        self._make_label(
            outer,
            "Works with www.scribd.com/doc/…, ro.scribd.com/document/… and other Scribd links.",
            "muted",
            font=(FONT_FAMILY, 9),
        ).grid(row=3, column=0, sticky="w")

        # Output folder
        self._make_label(
            outer,
            "Save to folder",
            "heading",
            font=(FONT_FAMILY, 10, "bold"),
        ).grid(row=4, column=0, sticky="w", pady=(14, 0))
        out_row = ttk.Frame(outer)
        out_row.grid(row=5, column=0, sticky="ew", pady=(5, 0))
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
        action_row.grid(row=6, column=0, sticky="ew", pady=(18, 10))
        action_row.grid_columnconfigure(2, weight=1)
        palette = self._palette()
        self.download_btn = tk.Button(
            action_row,
            text="Download PDF",
            command=self.start_download,
            bg=palette["accent"],
            fg="white",
            activebackground=palette["accent_hover"],
            activeforeground="white",
            disabledforeground=palette["accent_disabled_fg"],
            relief="flat",
            bd=0,
            padx=22,
            pady=8,
            font=(FONT_FAMILY, 10, "bold"),
            cursor="hand2",
        )
        self._themed.append((self.download_btn, "download", ""))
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
        self.percent_label = self._make_label(
            action_row,
            "0%",
            "percent",
            font=(FONT_FAMILY, 11, "bold"),
        )
        self.percent_label.grid(row=0, column=3, sticky="e")

        # Progress + status
        self.progress = ttk.Progressbar(
            outer, mode="determinate", maximum=100.0, value=0.0
        )
        self.progress.grid(row=7, column=0, sticky="ew")
        self.status_label = self._make_label(
            outer,
            "Ready — paste a link to begin.",
            "status",
            font=(FONT_FAMILY, 10),
            anchor="w",
        )
        self.status_label.grid(row=8, column=0, sticky="ew", pady=(6, 12))

        # Activity log
        self._make_label(
            outer,
            "Activity",
            "heading",
            font=(FONT_FAMILY, 10, "bold"),
        ).grid(row=9, column=0, sticky="w", pady=(0, 5))
        p = self._palette()
        log_frame = tk.Frame(
            outer,
            bg=p["log_bg"],
            highlightbackground=p["log_border"],
            highlightthickness=1,
        )
        self._themed.append((log_frame, "log_frame", ""))
        log_frame.grid(row=10, column=0, sticky="nsew")
        log_frame.grid_rowconfigure(0, weight=1)
        log_frame.grid_columnconfigure(0, weight=1)
        self.log_text = tk.Text(
            log_frame,
            height=8,
            state="disabled",
            wrap="word",
            font=(MONO_FONT, 9),
            bg=p["log_bg"],
            fg=p["text"],
            insertbackground=p["text"],
            selectbackground=p["accent"],
            selectforeground="#ffffff",
            relief="flat",
            bd=0,
            highlightthickness=0,
            padx=8,
            pady=6,
            cursor="arrow",
        )
        self._themed.append((self.log_text, "log_text", ""))
        self.log_scroll = ttk.Scrollbar(
            log_frame, orient="vertical", command=self.log_text.yview
        )
        self.log_text.configure(yscrollcommand=self.log_scroll.set)
        self.log_text.grid(row=0, column=0, sticky="nsew")
        self.log_scroll.grid(row=0, column=1, sticky="ns")

        # Footer
        footer = ttk.Frame(outer)
        footer.grid(row=11, column=0, sticky="ew", pady=(12, 0))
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
        self._make_label(
            footer,
            "Text pages are rendered with your installed Edge/Chrome.",
            "muted",
            font=(FONT_FAMILY, 9),
        ).grid(row=0, column=3, sticky="e")

        self._append_log(
            "Ready. Paste a Scribd link above, choose a folder and click Download PDF.",
            "muted",
        )

    # ------------------------------------------------------------ helpers
    def _hover_download(self, entering: bool) -> None:
        if self.busy:
            return
        palette = self._palette()
        self.download_btn.configure(
            bg=palette["accent_hover"] if entering else palette["accent"]
        )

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
        else:
            self.url_entry.state(["!disabled"])
            self.paste_btn.state(["!disabled"])
            self.output_entry.state(["!disabled"])
            self.browse_btn.state(["!disabled"])
            self.cancel_btn.state(["disabled"])
        self._style_download_button()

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
