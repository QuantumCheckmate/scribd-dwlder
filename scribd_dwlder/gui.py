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
from dataclasses import dataclass
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from .core import (
    APP_NAME,
    BatchDownloadSummary,
    CancelledError,
    DownloadError,
    DownloadJob,
    DownloadOptions,
    default_download_dir,
    download_documents,
    extract_scribd_links,
    sanitize_filename,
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
        "tree_bg": "#0b1220",
        "tree_fg": "#e5e7eb",
        "tree_border": "#243044",
        "tree_heading_bg": "#172033",
        "tree_heading_fg": "#cbd5e1",
        "tree_select_bg": "#1d4ed8",
        "tree_select_fg": "#ffffff",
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
        "tree_bg": "#ffffff",
        "tree_fg": "#111827",
        "tree_border": "#dfe4ec",
        "tree_heading_bg": "#eef2f7",
        "tree_heading_fg": "#374151",
        "tree_select_bg": "#dbeafe",
        "tree_select_fg": "#111827",
    },
}
DEFAULT_THEME = "dark"
MAX_PARALLEL_DOWNLOADS = 2
RUNNABLE_STATUSES = ("Pending", "Failed", "Cancelled")
DEFAULT_NAME_LABEL = "Default (document title)"

if sys.platform.startswith("win"):
    FONT_FAMILY = "Segoe UI"
    MONO_FONT = "Consolas"
elif sys.platform == "darwin":
    FONT_FAMILY = "SF Pro Text"
    MONO_FONT = "Menlo"
else:
    FONT_FAMILY = "DejaVu Sans"
    MONO_FONT = "DejaVu Sans Mono"


@dataclass
class QueueTask:
    id: int
    url: str
    custom_dir: str | None = None
    custom_name: str | None = None
    status: str = "Pending"
    progress: float = 0.0
    message: str = ""
    result_path: Path | None = None
    error: str | None = None
    page_count: int = 0
    size_mb: float = 0.0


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

        self.tasks: list[QueueTask] = []
        self.task_by_id: dict[int, QueueTask] = {}
        self._next_task_id = 1
        self.run_task_ids: list[int] = []

        self.theme_name = DEFAULT_THEME
        self._themed: list[tuple[tk.Widget, str, str]] = []

        self.shared_folder_var = tk.StringVar(value=default_download_dir())

        self._configure_window()
        self._build_ui()
        self._apply_theme()
        self.shared_folder_var.trace_add("write", self._on_shared_folder_changed)
        self._prefill_from_clipboard()
        self._update_queue_controls()
        self._update_footer_buttons()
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

    def _style_links_text(self) -> None:
        palette = self._palette()
        bg = palette["entry_disabled_bg"] if self.busy else palette["entry_bg"]
        fg = palette["entry_disabled_fg"] if self.busy else palette["entry_fg"]
        self.links_text.configure(
            bg=bg,
            fg=fg,
            insertbackground=fg,
            selectbackground=palette["accent"],
            selectforeground="#ffffff",
            highlightbackground=palette["entry_border"],
            highlightcolor=palette["accent"],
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

        style.configure(
            "Queue.Treeview",
            background=palette["tree_bg"],
            fieldbackground=palette["tree_bg"],
            foreground=palette["tree_fg"],
            bordercolor=palette["tree_border"],
            lightcolor=palette["tree_border"],
            darkcolor=palette["tree_border"],
            borderwidth=0,
            relief="flat",
            rowheight=26,
            font=(FONT_FAMILY, 9),
        )
        style.map(
            "Queue.Treeview",
            background=[("selected", palette["tree_select_bg"])],
            foreground=[("selected", palette["tree_select_fg"])],
        )
        style.configure(
            "Queue.Treeview.Heading",
            background=palette["tree_heading_bg"],
            foreground=palette["tree_heading_fg"],
            bordercolor=palette["tree_border"],
            lightcolor=palette["tree_border"],
            darkcolor=palette["tree_border"],
            relief="flat",
            borderwidth=0,
            padding=(6, 5),
            font=(FONT_FAMILY, 9, "bold"),
        )
        style.map(
            "Queue.Treeview.Heading",
            background=[("active", palette["tree_heading_bg"])],
            foreground=[("active", palette["tree_heading_fg"])],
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
                elif kind == "queue_frame":
                    widget.configure(
                        bg=palette["tree_bg"],
                        highlightbackground=palette["tree_border"],
                        highlightcolor=palette["tree_border"],
                    )
                elif kind == "links_text":
                    bg = (
                        palette["entry_disabled_bg"]
                        if self.busy
                        else palette["entry_bg"]
                    )
                    fg = (
                        palette["entry_disabled_fg"]
                        if self.busy
                        else palette["entry_fg"]
                    )
                    widget.configure(
                        bg=bg,
                        fg=fg,
                        insertbackground=fg,
                        selectbackground=palette["accent"],
                        selectforeground="#ffffff",
                        highlightbackground=palette["entry_border"],
                        highlightcolor=palette["accent"],
                    )
            except tk.TclError:
                continue

        self.log_text.tag_configure("muted", foreground=palette["text_muted"])
        self.log_text.tag_configure("success", foreground=palette["success"])
        self.log_text.tag_configure("error", foreground=palette["danger"])

        self.tree.tag_configure("done", foreground=palette["success"])
        self.tree.tag_configure("failed", foreground=palette["danger"])
        self.tree.tag_configure("cancelled", foreground=palette["text_muted"])
        self.tree.tag_configure("running", foreground=palette["accent"])
        self.tree.tag_configure("pending", foreground=palette["tree_fg"])

        self._style_links_text()
        self._style_download_button()
        self._draw_theme_toggle()

    # ------------------------------------------------------------------ UI
    def _configure_window(self) -> None:
        self.root.title(APP_NAME)
        self.root.configure(bg=self._palette()["bg"])
        self.root.minsize(760, 650)
        try:
            dpi = float(self.root.winfo_fpixels("1i"))
            if dpi > 0:
                self.root.tk.call("tk", "scaling", dpi / 72.0)
        except Exception:
            pass

        self.style = ttk.Style(self.root)
        # "clam" exposes the styling options used by both palettes.
        self.style.theme_use("clam")

        width, height = 920, 770
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 3)
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=(24, 18, 24, 16))
        outer.grid(row=0, column=0, sticky="nsew")
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(0, weight=1)
        outer.grid_columnconfigure(0, weight=1)
        outer.grid_rowconfigure(7, weight=3)   # download queue
        outer.grid_rowconfigure(12, weight=2)  # activity log

        # Header with theme toggle
        header = ttk.Frame(outer)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 12))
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
            "Paste one or more Scribd links and save them as high-quality PDFs.",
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

        # Document links input
        self._make_label(
            outer,
            "Document links (one or more)",
            "heading",
            font=(FONT_FAMILY, 10, "bold"),
        ).grid(row=1, column=0, sticky="w")
        links_row = ttk.Frame(outer)
        links_row.grid(row=2, column=0, sticky="ew", pady=(5, 3))
        links_row.grid_columnconfigure(0, weight=1)
        p = self._palette()
        self.links_text = tk.Text(
            links_row,
            height=3,
            wrap="none",
            font=(FONT_FAMILY, 10),
            bg=p["entry_bg"],
            fg=p["entry_fg"],
            insertbackground=p["entry_fg"],
            selectbackground=p["accent"],
            selectforeground="#ffffff",
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=p["entry_border"],
            highlightcolor=p["accent"],
            padx=7,
            pady=5,
            undo=True,
        )
        self._themed.append((self.links_text, "links_text", ""))
        self.links_text.grid(row=0, column=0, sticky="ew")
        self.links_text.bind("<Control-Return>", self._on_links_ctrl_enter)
        links_btns = ttk.Frame(links_row)
        links_btns.grid(row=0, column=1, sticky="n", padx=(8, 0))
        self.paste_btn = ttk.Button(
            links_btns, text="Paste", width=16, command=self._paste_links
        )
        self.paste_btn.pack(fill="x")
        self.add_btn = ttk.Button(
            links_btns, text="Add to queue", width=16, command=self._add_links_clicked
        )
        self.add_btn.pack(fill="x", pady=(6, 0))
        self._make_label(
            outer,
            "Paste multiple links at once (one per line or separated by spaces). "
            "Each queued item can use the shared folder or its own folder.",
            "muted",
            font=(FONT_FAMILY, 9),
        ).grid(row=3, column=0, sticky="w")

        # Shared output folder
        self._make_label(
            outer,
            "Shared save folder",
            "heading",
            font=(FONT_FAMILY, 10, "bold"),
        ).grid(row=4, column=0, sticky="w", pady=(10, 0))
        out_row = ttk.Frame(outer)
        out_row.grid(row=5, column=0, sticky="ew", pady=(4, 0))
        out_row.grid_columnconfigure(0, weight=1)
        self.shared_entry = ttk.Entry(
            out_row, textvariable=self.shared_folder_var, font=(FONT_FAMILY, 10)
        )
        self.shared_entry.grid(row=0, column=0, sticky="ew", ipady=2)
        self.browse_btn = ttk.Button(
            out_row, text="Browse…", width=10, command=self._browse_shared_folder
        )
        self.browse_btn.grid(row=0, column=1, padx=(8, 0))

        # Queue header + queue buttons
        queue_header = ttk.Frame(outer)
        queue_header.grid(row=6, column=0, sticky="ew", pady=(12, 5))
        queue_header.grid_columnconfigure(0, weight=1)
        self.queue_label = self._make_label(
            queue_header,
            "Download queue (0)",
            "heading",
            font=(FONT_FAMILY, 10, "bold"),
        )
        self.queue_label.grid(row=0, column=0, sticky="w")
        queue_btns = ttk.Frame(queue_header)
        queue_btns.grid(row=0, column=1, sticky="e")
        self.set_folder_btn = ttk.Button(
            queue_btns,
            text="Set folder…",
            width=11,
            command=self._set_selected_folder,
        )
        self.set_folder_btn.pack(side="left")
        self.use_shared_btn = ttk.Button(
            queue_btns,
            text="Use shared",
            width=10,
            command=self._use_shared_folder,
        )
        self.use_shared_btn.pack(side="left", padx=(5, 0))
        self.set_name_btn = ttk.Button(
            queue_btns,
            text="Set name…",
            width=11,
            command=self._set_selected_name,
        )
        self.set_name_btn.pack(side="left", padx=(5, 0))
        self.default_name_btn = ttk.Button(
            queue_btns,
            text="Default name",
            width=12,
            command=self._default_selected_name,
        )
        self.default_name_btn.pack(side="left", padx=(5, 0))
        self.remove_btn = ttk.Button(
            queue_btns, text="Remove", width=7, command=self._remove_selected
        )
        self.remove_btn.pack(side="left", padx=(5, 0))
        self.clear_btn = ttk.Button(
            queue_btns, text="Clear", width=6, command=self._clear_tasks
        )
        self.clear_btn.pack(side="left", padx=(5, 0))

        # Queue tree
        p = self._palette()
        queue_frame = tk.Frame(
            outer,
            bg=p["tree_bg"],
            highlightbackground=p["tree_border"],
            highlightthickness=1,
        )
        self._themed.append((queue_frame, "queue_frame", ""))
        queue_frame.grid(row=7, column=0, sticky="nsew")
        queue_frame.grid_rowconfigure(0, weight=1)
        queue_frame.grid_columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(
            queue_frame,
            columns=("num", "link", "folder", "filename", "status", "progress"),
            show="headings",
            selectmode="extended",
            height=5,
            style="Queue.Treeview",
        )
        self.tree.heading("num", text="#")
        self.tree.heading("link", text="Document link")
        self.tree.heading("folder", text="Destination")
        self.tree.heading("filename", text="File name")
        self.tree.heading("status", text="Status")
        self.tree.heading("progress", text="Progress")
        self.tree.column("num", width=34, minwidth=30, stretch=False, anchor="center")
        self.tree.column("link", width=240, minwidth=130, stretch=True, anchor="w")
        self.tree.column("folder", width=190, minwidth=100, stretch=True, anchor="w")
        self.tree.column("filename", width=150, minwidth=110, stretch=True, anchor="w")
        self.tree.column("status", width=140, minwidth=110, stretch=False, anchor="w")
        self.tree.column("progress", width=62, minwidth=54, stretch=False, anchor="center")
        self.tree_scroll = ttk.Scrollbar(
            queue_frame, orient="vertical", command=self.tree.yview
        )
        self.tree.configure(yscrollcommand=self.tree_scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        self.tree_scroll.grid(row=0, column=1, sticky="ns")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._on_tree_select())
        self.tree.bind("<Double-1>", self._on_tree_double_click)
        self.tree.bind("<Delete>", lambda _e: self._remove_selected())

        # Action row
        action_row = ttk.Frame(outer)
        action_row.grid(row=8, column=0, sticky="ew", pady=(12, 8))
        action_row.grid_columnconfigure(2, weight=1)
        palette = self._palette()
        self.download_btn = tk.Button(
            action_row,
            text="Download All",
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
        self.download_btn.bind("<Enter>", lambda _e: self._hover_download(True))
        self.download_btn.bind("<Leave>", lambda _e: self._hover_download(False))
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

        # Overall progress + status
        self.progress = ttk.Progressbar(
            outer, mode="determinate", maximum=100.0, value=0.0
        )
        self.progress.grid(row=9, column=0, sticky="ew")
        self.status_label = self._make_label(
            outer,
            "Ready — paste links above, add them to the queue and click Download All.",
            "status",
            font=(FONT_FAMILY, 10),
            anchor="w",
        )
        self.status_label.grid(row=10, column=0, sticky="ew", pady=(6, 10))

        # Activity log
        self._make_label(
            outer,
            "Activity",
            "heading",
            font=(FONT_FAMILY, 10, "bold"),
        ).grid(row=11, column=0, sticky="w", pady=(0, 5))
        p = self._palette()
        log_frame = tk.Frame(
            outer,
            bg=p["log_bg"],
            highlightbackground=p["log_border"],
            highlightthickness=1,
        )
        self._themed.append((log_frame, "log_frame", ""))
        log_frame.grid(row=12, column=0, sticky="nsew")
        log_frame.grid_rowconfigure(0, weight=1)
        log_frame.grid_columnconfigure(0, weight=1)
        self.log_text = tk.Text(
            log_frame,
            height=5,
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
        footer.grid(row=13, column=0, sticky="ew", pady=(10, 0))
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
            "Double-click a finished item to open it. Use Set name… or Set folder… for queued items.",
            "muted",
            font=(FONT_FAMILY, 9),
        ).grid(row=0, column=3, sticky="e")

        self._append_log(
            "Ready. Paste one or more Scribd links above, then click Add to queue.",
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

    def _shared_folder_text(self) -> str:
        return self.shared_folder_var.get().strip() or default_download_dir()

    def _on_shared_folder_changed(self, *_args) -> None:
        if not hasattr(self, "tree"):
            return
        for task in self.tasks:
            if not task.custom_dir:
                self._refresh_task_row(task)

    def _prefill_from_clipboard(self) -> None:
        try:
            clip = self.root.clipboard_get().strip()
        except Exception:
            return
        links = extract_scribd_links(clip)
        if links:
            self.links_text.delete("1.0", "end")
            self.links_text.insert("1.0", "\n".join(links))
            label = "link" if len(links) == 1 else "links"
            self._append_log(
                f"Pasted {len(links)} Scribd {label} from the clipboard.", "muted"
            )

    def _paste_links(self) -> None:
        try:
            clip = self.root.clipboard_get().strip()
        except Exception:
            clip = ""
        if not clip:
            return
        current = self.links_text.get("1.0", "end").strip()
        self.links_text.delete("1.0", "end")
        self.links_text.insert("1.0", (current + "\n" + clip).strip() if current else clip)
        self.links_text.focus_set()

    def _browse_shared_folder(self) -> None:
        initial = self._shared_folder_text()
        folder = filedialog.askdirectory(
            parent=self.root,
            initialdir=initial,
            title="Choose the shared folder for PDFs",
        )
        if folder:
            self.shared_folder_var.set(folder)

    def _on_links_ctrl_enter(self, _event=None):
        self._add_links_clicked()
        return "break"

    # -------------------------------------------------------------- queue
    def _task_dest_display(self, task: QueueTask) -> str:
        if task.status == "Done" and task.result_path is not None:
            return str(task.result_path.parent)
        if task.custom_dir:
            return f"[custom] {task.custom_dir}"
        return self._shared_folder_text()

    def _task_filename_display(self, task: QueueTask) -> str:
        if task.status == "Done" and task.result_path is not None:
            return task.result_path.name
        if task.custom_name:
            return f"{task.custom_name}.pdf"
        return DEFAULT_NAME_LABEL

    def _task_tag(self, task: QueueTask) -> str:
        if task.status == "Done":
            return "done"
        if task.status == "Failed":
            return "failed"
        if task.status == "Cancelled":
            return "cancelled"
        if task.status == "Running":
            return "running"
        return "pending"

    def _refresh_task_row(self, task: QueueTask) -> None:
        if not hasattr(self, "tree"):
            return
        iid = str(task.id)
        if not self.tree.exists(iid):
            return
        if task.status == "Pending":
            status_text = "Queued"
            progress_text = "0%"
        elif task.status == "Running":
            status_text = task.message or "Downloading…"
            progress_text = f"{task.progress:.0f}%"
        elif task.status == "Done":
            status_text = "Done"
            progress_text = "100%"
        else:
            status_text = task.status
            progress_text = f"{task.progress:.0f}%"
        self.tree.item(
            iid,
            values=(
                task.id,
                task.url,
                self._task_dest_display(task),
                self._task_filename_display(task),
                status_text,
                progress_text,
            ),
            tags=(self._task_tag(task),),
        )

    def _add_links_from_box(self, clear: bool = True, silent: bool = False) -> int:
        text = self.links_text.get("1.0", "end").strip()
        if not text:
            return 0
        links = extract_scribd_links(text)
        if not links:
            if not silent:
                messagebox.showwarning(
                    "No Scribd links found",
                    "No Scribd document links were found in the text.\n\n"
                    "Paste links such as:\n"
                    "https://www.scribd.com/doc/204300289/Title\n"
                    "or\n"
                    "https://ro.scribd.com/document/490121379/Title",
                    parent=self.root,
                )
            return 0
        existing = {task.url for task in self.tasks}
        added = 0
        shared = self._shared_folder_text()
        for url in links:
            if url in existing:
                self._append_log(f"Skipped duplicate link: {url}", "muted")
                continue
            task = QueueTask(id=self._next_task_id, url=url)
            self._next_task_id += 1
            self.tasks.append(task)
            self.task_by_id[task.id] = task
            existing.add(url)
            iid = str(task.id)
            self.tree.insert(
                "",
                "end",
                iid=iid,
                values=(
                    task.id,
                    task.url,
                    shared,
                    DEFAULT_NAME_LABEL,
                    "Queued",
                    "0%",
                ),
                tags=("pending",),
            )
            added += 1
        if clear and added:
            self.links_text.delete("1.0", "end")
        if added:
            self._update_queue_controls()
            self._update_footer_buttons()
            label = "document" if added == 1 else "documents"
            self._append_log(f"Added {added} {label} to the queue.")
            self.status_label.configure(
                text=f"{len(self.tasks)} item(s) in the queue — click Download All to start."
            )
        return added

    def _add_links_clicked(self) -> None:
        if self.busy:
            return
        if not self.links_text.get("1.0", "end").strip():
            messagebox.showinfo(
                APP_NAME,
                "Paste one or more Scribd links into the box first.",
                parent=self.root,
            )
            self.links_text.focus_set()
            return
        self._add_links_from_box(clear=True, silent=False)

    def _selected_tasks(self) -> list[QueueTask]:
        selected: list[QueueTask] = []
        try:
            for iid in self.tree.selection():
                try:
                    task = self.task_by_id.get(int(iid))
                except ValueError:
                    task = None
                if task is not None:
                    selected.append(task)
        except tk.TclError:
            pass
        return selected

    def _editable_selected_tasks(self) -> list[QueueTask]:
        """Selected tasks whose output settings can still affect a download."""
        return [t for t in self._selected_tasks() if t.status != "Done"]

    def _on_tree_select(self) -> None:
        self._update_queue_controls()
        self._update_footer_buttons()

    def _on_tree_double_click(self, event):
        if self.busy:
            return "break"
        iid = self.tree.identify_row(event.y)
        if not iid:
            return "break"
        try:
            task = self.task_by_id.get(int(iid))
        except ValueError:
            return "break"
        if task is None:
            return "break"
        if task.status == "Done" and task.result_path and task.result_path.is_file():
            try:
                _open_path(task.result_path)
            except Exception as exc:
                messagebox.showerror(
                    APP_NAME, f"Could not open the PDF:\n{exc}", parent=self.root
                )
        else:
            self.tree.selection_set(iid)
            self.tree.focus(iid)
            self._set_selected_folder()
        return "break"

    def _set_selected_folder(self) -> None:
        if self.busy:
            return
        selected = self._selected_tasks()
        if not selected:
            return
        initial = selected[0].custom_dir or self._shared_folder_text()
        folder = filedialog.askdirectory(
            parent=self.root,
            initialdir=initial,
            title=(
                "Choose a folder for the selected document(s)"
                if len(selected) > 1
                else "Choose a folder for this document"
            ),
        )
        if not folder:
            return
        folder = str(Path(folder))
        shared_norm = os.path.normcase(os.path.abspath(self._shared_folder_text()))
        chosen_norm = os.path.normcase(os.path.abspath(folder))
        follows_shared = chosen_norm == shared_norm
        for task in selected:
            task.custom_dir = None if follows_shared else folder
            self._refresh_task_row(task)
        count = len(selected)
        if follows_shared:
            self._append_log(
                f"{count} item(s) now follow the shared folder: {self._shared_folder_text()}",
                "muted",
            )
        else:
            self._append_log(f"Destination for {count} item(s) set to: {folder}", "muted")
        self._update_queue_controls()

    def _use_shared_folder(self) -> None:
        if self.busy:
            return
        selected = [t for t in self._selected_tasks() if t.custom_dir]
        for task in selected:
            task.custom_dir = None
            self._refresh_task_row(task)
        if selected:
            self._append_log(
                f"{len(selected)} item(s) now follow the shared folder: {self._shared_folder_text()}",
                "muted",
            )
        self._update_queue_controls()

    def _set_selected_name(self) -> None:
        if self.busy:
            return
        selected = self._editable_selected_tasks()
        if not selected:
            return
        if len(selected) == 1:
            initial = selected[0].custom_name or ""
            prompt = (
                f"File name for document #{selected[0].id} (without .pdf):\n"
                "Leave empty to use the default (the document title)."
            )
        else:
            initial = ""
            prompt = (
                f"File name for the {len(selected)} selected documents "
                "(without .pdf):\n"
                "Leave empty to use the default (the document title).\n"
                "If two documents share a folder and name, a number is added."
            )
        entered = simpledialog.askstring(
            "Output file name",
            prompt,
            initialvalue=initial,
            parent=self.root,
        )
        if entered is None:
            return
        name = entered.strip()
        if not name:
            self._apply_default_name(selected)
            return

        cleaned = sanitize_filename(name, "")
        if not cleaned:
            messagebox.showwarning(
                APP_NAME,
                "That file name has no usable characters.\n\n"
                "Please enter a valid file name.",
                parent=self.root,
            )
            return

        for task in selected:
            task.custom_name = cleaned
            self._refresh_task_row(task)
        if len(selected) == 1:
            message = (
                f"Output name for #{selected[0].id} set to: {cleaned}.pdf"
            )
        else:
            message = (
                f"Output name for {len(selected)} items set to: {cleaned}.pdf"
            )
        self._append_log(message)
        self._update_queue_controls()

    def _default_selected_name(self) -> None:
        if self.busy:
            return
        selected = self._editable_selected_tasks()
        if selected:
            self._apply_default_name(selected)

    def _apply_default_name(self, tasks: list[QueueTask]) -> None:
        custom = [task for task in tasks if task.custom_name]
        if not custom:
            return
        for task in custom:
            task.custom_name = None
            self._refresh_task_row(task)
        if len(custom) == 1:
            message = (
                f"Output name reset to default (document title) for #{custom[0].id}."
            )
        else:
            message = (
                f"Output name reset to default (document title) "
                f"for {len(custom)} items."
            )
        self._append_log(message, "muted")
        self._update_queue_controls()

    def _remove_selected(self) -> None:
        if self.busy:
            return
        selected = self._selected_tasks()
        if not selected:
            return
        for task in selected:
            self.task_by_id.pop(task.id, None)
            if self.tree.exists(str(task.id)):
                self.tree.delete(str(task.id))
        selected_ids = {t.id for t in selected}
        self.tasks = [t for t in self.tasks if t.id not in selected_ids]
        self._update_queue_controls()
        self._update_footer_buttons()
        self._append_log(f"Removed {len(selected)} item(s) from the queue.", "muted")

    def _clear_tasks(self) -> None:
        if self.busy:
            return
        count = len(self.tasks)
        if not count:
            return
        self.tasks.clear()
        self.task_by_id.clear()
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        self._update_queue_controls()
        self._update_footer_buttons()
        self._append_log(f"Cleared {count} item(s) from the queue.", "muted")
        self.status_label.configure(text="Queue cleared.")

    def _update_queue_controls(self) -> None:
        if not hasattr(self, "tree"):
            return
        total = len(self.tasks)
        finished = sum(1 for t in self.tasks if t.status == "Done")
        text = f"Download queue ({total})"
        if total and finished:
            text = f"Download queue ({total}, {finished} done)"
        self.queue_label.configure(text=text)

        selected = self._selected_tasks()
        editable = [t for t in selected if t.status != "Done"]
        has_selection = bool(selected)
        has_editable = bool(editable)
        has_custom = any(t.custom_dir for t in selected)
        has_custom_name = any(t.custom_name for t in editable)

        def set_enabled(widget, enabled: bool) -> None:
            if enabled:
                widget.state(["!disabled"])
            else:
                widget.state(["disabled"])

        idle = not self.busy
        set_enabled(self.add_btn, idle)
        set_enabled(self.paste_btn, idle)
        set_enabled(self.browse_btn, idle)
        set_enabled(self.set_folder_btn, idle and has_selection)
        set_enabled(self.use_shared_btn, idle and has_custom)
        set_enabled(self.set_name_btn, idle and has_editable)
        set_enabled(self.default_name_btn, idle and has_custom_name)
        set_enabled(self.remove_btn, idle and has_selection)
        set_enabled(self.clear_btn, idle and total > 0)

    def _update_footer_buttons(self) -> None:
        if not hasattr(self, "open_pdf_btn"):
            return
        has_pdf = bool(self.last_pdf and self.last_pdf.is_file())
        if not has_pdf:
            for task in self.tasks:
                if (
                    task.status == "Done"
                    and task.result_path
                    and task.result_path.is_file()
                ):
                    has_pdf = True
                    break
        if has_pdf:
            self.open_pdf_btn.state(["!disabled"])
        else:
            self.open_pdf_btn.state(["disabled"])

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        if busy:
            self.shared_entry.state(["disabled"])
            self.cancel_btn.state(["!disabled"])
            self.links_text.configure(state="disabled")
        else:
            self.shared_entry.state(["!disabled"])
            self.cancel_btn.state(["disabled"])
            self.links_text.configure(state="normal")
        self._style_links_text()
        self._style_download_button()
        self._update_queue_controls()

    # ----------------------------------------------------------- download
    def start_download(self) -> None:
        if self.busy:
            return
        box_text = self.links_text.get("1.0", "end").strip()
        if box_text:
            added = self._add_links_from_box(clear=True, silent=False)
            if added == 0 and not any(
                t.status in RUNNABLE_STATUSES for t in self.tasks
            ):
                return

        runnable = [t for t in self.tasks if t.status in RUNNABLE_STATUSES]
        if not runnable:
            if self.tasks:
                messagebox.showinfo(
                    APP_NAME,
                    "All documents in the queue are already downloaded.\n\n"
                    "Add more links or remove finished items to download them again.",
                    parent=self.root,
                )
            else:
                messagebox.showinfo(
                    APP_NAME,
                    "Add at least one Scribd link first.",
                    parent=self.root,
                )
                self.links_text.focus_set()
            return

        shared_text = self._shared_folder_text()
        shared_dir = Path(shared_text).expanduser()
        try:
            shared_dir.mkdir(parents=True, exist_ok=True)
            shared_dir = shared_dir.resolve()
        except OSError as exc:
            messagebox.showerror(
                APP_NAME,
                f"Could not create the shared output folder:\n{shared_dir}\n\n{exc}",
                parent=self.root,
            )
            return
        if not shared_dir.is_dir():
            messagebox.showerror(
                APP_NAME,
                f"The shared output path is not a folder:\n{shared_dir}",
                parent=self.root,
            )
            return
        self.shared_folder_var.set(str(shared_dir))

        # Validate/create every custom destination for the runnable tasks.
        for task in runnable:
            if task.custom_dir:
                custom = Path(task.custom_dir).expanduser()
                try:
                    custom.mkdir(parents=True, exist_ok=True)
                    custom = custom.resolve()
                except OSError as exc:
                    messagebox.showerror(
                        APP_NAME,
                        f"Could not use the folder for document #{task.id}:\n"
                        f"{custom}\n\n{exc}",
                        parent=self.root,
                    )
                    return
                if not custom.is_dir():
                    messagebox.showerror(
                        APP_NAME,
                        f"The destination for document #{task.id} is not a folder:\n{custom}",
                        parent=self.root,
                    )
                    return
                task.custom_dir = str(custom)

        for task in runnable:
            task.status = "Pending"
            task.progress = 0.0
            task.message = ""
            task.error = None
            task.result_path = None
            task.page_count = 0
            task.size_mb = 0.0
            self._refresh_task_row(task)

        self.cancel_event = threading.Event()
        self.run_task_ids = [t.id for t in runnable]
        items = [
            (t.id, t.url, t.custom_dir, t.custom_name) for t in runnable
        ]

        self._set_busy(True)
        self._clear_log()
        self._set_progress(0.0, f"Preparing {len(runnable)} document(s)…")
        self._append_log(
            f"Starting {len(runnable)} download(s) to {shared_dir} "
            f"(up to {MAX_PARALLEL_DOWNLOADS} at a time)…"
        )
        options = DownloadOptions(max_parallel=MAX_PARALLEL_DOWNLOADS)
        worker = threading.Thread(
            target=self._worker,
            args=(items, str(shared_dir), options, self.cancel_event),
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
        self._append_log("Cancelling all downloads…", "muted")

    def _worker(
        self,
        items: list[tuple[int, str, str | None, str | None]],
        shared_folder: str,
        options: DownloadOptions,
        cancel: threading.Event,
    ) -> None:
        index_to_task = {
            i: tid
            for i, (tid, _url, _custom, _name) in enumerate(items, 1)
        }
        jobs = [
            DownloadJob(url, custom, name)
            for _tid, url, custom, name in items
        ]

        def item_progress(index: int, percent: float, message: str) -> None:
            self.queue.put(
                ("item_progress", index_to_task[index], float(percent), str(message))
            )

        def item_status(index: int, message: str) -> None:
            self.queue.put(("item_status", index_to_task[index], str(message)))

        def log(index: int, message: str) -> None:
            self.queue.put(("log", f"[{index_to_task[index]}] {message}"))

        def progress(index: int, total: int, overall: float, message: str) -> None:
            self.queue.put(
                ("batch_progress", float(overall), int(index), int(total), str(message))
            )

        try:
            summary = download_documents(
                jobs,
                shared_folder,
                options=options,
                progress=progress,
                item_progress=item_progress,
                log=log,
                status=item_status,
                cancel_event=cancel,
            )
            self.queue.put(("batch_done", summary))
        except CancelledError:
            self.queue.put(("batch_cancelled",))
        except DownloadError as exc:
            self.queue.put(("batch_error", str(exc), None))
        except Exception as exc:  # unexpected bug / environment error
            self.queue.put(
                ("batch_error", f"Unexpected error: {exc}", traceback.format_exc())
            )

    def _poll_queue(self) -> None:
        try:
            while True:
                item = self.queue.get_nowait()
                kind = item[0]
                if kind == "item_progress":
                    self._handle_item_progress(item[1], item[2], item[3])
                elif kind == "item_status":
                    self._handle_item_status(item[1], item[2])
                elif kind == "log":
                    self._append_log(item[1])
                elif kind == "batch_progress":
                    self._handle_batch_progress(item[1])
                elif kind == "batch_done":
                    self._handle_batch_done(item[1])
                elif kind == "batch_cancelled":
                    self._handle_batch_cancelled()
                elif kind == "batch_error":
                    self._handle_batch_error(item[1], item[2])
        except queue.Empty:
            pass
        try:
            self.root.after(80, self._poll_queue)
        except tk.TclError:
            pass

    def _handle_item_status(self, task_id: int, message: str) -> None:
        task = self.task_by_id.get(task_id)
        if task is None:
            return
        if task.status in ("Pending", "Running"):
            task.status = "Running"
            task.message = message
            self._refresh_task_row(task)

    def _handle_item_progress(
        self, task_id: int, percent: float, message: str
    ) -> None:
        task = self.task_by_id.get(task_id)
        if task is None:
            return
        if task.status in ("Pending", "Running"):
            task.status = "Running"
            task.progress = max(0.0, min(100.0, percent))
            task.message = message
            self._refresh_task_row(task)

    def _handle_batch_progress(self, overall: float) -> None:
        overall = max(0.0, min(100.0, overall))
        self.progress["value"] = overall
        self.percent_label.configure(text=f"{overall:.0f}%")
        if self.busy:
            self.status_label.configure(
                text=(
                    f"Downloading {len(self.run_task_ids)} document(s)… "
                    f"up to {MAX_PARALLEL_DOWNLOADS} at a time"
                )
            )

    def _finalize_running_tasks(self) -> None:
        self.run_task_ids = []
        self.worker = None

    def _handle_batch_done(self, summary: BatchDownloadSummary) -> None:
        run_ids = list(self.run_task_ids)
        self._finalize_running_tasks()
        self._set_busy(False)

        run_tasks: list[QueueTask] = []
        for index, (task_id, item) in enumerate(zip(run_ids, summary.items), 1):
            task = self.task_by_id.get(task_id)
            if task is None:
                continue
            run_tasks.append(task)
            if item.ok and item.result is not None:
                path = Path(item.result.path)
                task.status = "Done"
                task.progress = 100.0
                task.message = "Done"
                task.result_path = path
                task.error = None
                task.page_count = item.result.page_count
                try:
                    task.size_mb = path.stat().st_size / (1024 * 1024)
                except OSError:
                    task.size_mb = 0.0
                self.last_pdf = path
                self._refresh_task_row(task)
                self._append_log(
                    f"[{task.id}] Saved: {path}  "
                    f"({task.page_count} pages, {task.size_mb:.1f} MB, "
                    f"{item.result.elapsed:.0f}s)",
                    "success",
                )
            elif item.cancelled:
                task.status = "Cancelled"
                task.message = "Cancelled"
                task.error = None
                self._refresh_task_row(task)
                self._append_log(f"[{task.id}] Cancelled.", "muted")
            else:
                task.status = "Failed"
                task.message = "Failed"
                task.error = item.error or "Unknown error"
                self._refresh_task_row(task)
                err_text = task.error.strip()
                self._append_log(f"[{task.id}] Failed: {err_text}", "error")

        succeeded = len(summary.succeeded)
        failed = len(summary.failed)
        cancelled = len(summary.cancelled_items)
        total_run = len(run_ids)

        self._update_queue_controls()
        self._update_footer_buttons()

        if summary.cancelled or cancelled:
            saved_note = f" — {succeeded} of {total_run} saved before cancelling" if succeeded else ""
            self.status_label.configure(text=f"Cancelled{saved_note}")
            self._append_log(
                f"Cancelled: {succeeded} saved, {cancelled} cancelled, {failed} failed.",
                "muted",
            )
            return

        self.progress["value"] = 100.0
        self.percent_label.configure(text="100%")
        summary_text = f"Finished — {succeeded} of {total_run} saved"
        if failed:
            summary_text += f", {failed} failed"
        self.status_label.configure(text=summary_text)
        self._append_log(summary_text + ".", "success" if not failed else "error")

        if failed:
            lines = []
            for task in run_tasks:
                if task.status == "Failed":
                    first_line = (task.error or "Unknown error").strip().splitlines()[0]
                    lines.append(f"#{task.id}: {first_line}")
            detail = "\n".join(lines[:6])
            if len(lines) > 6:
                detail += f"\n… and {len(lines) - 6} more (see Activity)"
            messagebox.showwarning(
                "Downloads finished with errors",
                f"Saved: {succeeded}\nFailed: {failed}\n\n{detail}",
                parent=self.root,
            )
            return

        saved_tasks = [t for t in run_tasks if t.status == "Done"]
        if not saved_tasks:
            return
        if len(saved_tasks) == 1:
            task = saved_tasks[0]
            messagebox.showinfo(
                "Download complete",
                f"Your PDF is ready:\n\n{task.result_path}\n\n"
                f"{task.page_count} pages · {task.size_mb:.1f} MB",
                parent=self.root,
            )
        else:
            listed = "\n".join(str(t.result_path) for t in saved_tasks[:8])
            if len(saved_tasks) > 8:
                listed += f"\n… and {len(saved_tasks) - 8} more"
            messagebox.showinfo(
                "Downloads complete",
                f"Saved {len(saved_tasks)} PDFs:\n\n{listed}",
                parent=self.root,
            )

    def _handle_batch_cancelled(self) -> None:
        run_ids = list(self.run_task_ids)
        self._finalize_running_tasks()
        for task_id in run_ids:
            task = self.task_by_id.get(task_id)
            if task is not None and task.status not in ("Done", "Failed", "Cancelled"):
                task.status = "Cancelled"
                task.message = "Cancelled"
                self._refresh_task_row(task)
        self._set_busy(False)
        self._append_log("Download cancelled. No incomplete PDF was kept.", "error")
        self.status_label.configure(text="Cancelled")
        self._update_queue_controls()
        self._update_footer_buttons()

    def _handle_batch_error(self, message: str, details: str | None) -> None:
        run_ids = list(self.run_task_ids)
        self._finalize_running_tasks()
        for task_id in run_ids:
            task = self.task_by_id.get(task_id)
            if task is not None and task.status not in ("Done", "Failed"):
                task.status = "Failed"
                task.message = "Failed"
                task.error = message
                self._refresh_task_row(task)
        self._set_busy(False)
        self.status_label.configure(text="Download failed")
        self._append_log(f"Error: {message}", "error")
        if details:
            self._append_log(details.strip(), "muted")
        self._update_queue_controls()
        self._update_footer_buttons()
        messagebox.showerror("Download failed", message, parent=self.root)

    # ------------------------------------------------------------- footer
    def _open_pdf(self) -> None:
        target: Path | None = None
        selected = self._selected_tasks()
        if selected:
            task = selected[0]
            if task.status == "Done" and task.result_path:
                target = task.result_path
        if target is None:
            target = self.last_pdf
        if target and target.is_file():
            try:
                _open_path(target)
            except Exception as exc:
                messagebox.showerror(
                    APP_NAME, f"Could not open the PDF:\n{exc}", parent=self.root
                )

    def _open_folder(self) -> None:
        target_file: Path | None = None
        folder: Path | None = None
        selected = self._selected_tasks()
        if selected:
            task = selected[0]
            if task.status == "Done" and task.result_path and task.result_path.exists():
                target_file = task.result_path
                folder = target_file.parent
            else:
                folder = Path(task.custom_dir or self._shared_folder_text()).expanduser()
        elif self.last_pdf and self.last_pdf.exists():
            target_file = self.last_pdf
            folder = target_file.parent
        else:
            folder = Path(self._shared_folder_text()).expanduser()

        if target_file is not None and sys.platform.startswith("win"):
            try:
                subprocess.Popen(["explorer", f"/select,{target_file}"])
                return
            except Exception:
                pass
        try:
            assert folder is not None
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
                "Downloads are still in progress.\n\nCancel them and exit?",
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
