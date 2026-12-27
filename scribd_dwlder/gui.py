"""Tkinter GUI for Scribd PDF Downloader."""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from .i18n import (
    DEFAULT_LANGUAGE,
    LANGUAGES,
    normalize_language,
    set_language as set_ui_language,
    t,
)
from .core import (
    APP_NAME,
    BatchDownloadSummary,
    CancelledError,
    DownloadError,
    DownloadJob,
    DownloadOptions,
    default_download_dir,
    download_documents,
    extract_pdf_pages,
    extract_scribd_links,
    normalize_scribd_url,
    merge_pdfs,
    sanitize_filename,
)
from . import settings as settings_store
from .gui_state import (
    RUNNABLE_STATUSES,
    TASK_STATUSES,
    BatchCancelledEvent,
    BatchDoneEvent,
    BatchErrorEvent,
    BatchEvent,
    BatchProgressEvent,
    ItemProgressEvent,
    ItemStatusEvent,
    LogEvent,
    PdfOperationDoneEvent,
    PdfOperationErrorEvent,
    PdfOperationEvent,
    QueueState,
    QueueTask,
)

THEMES = {
    "dark": {
        "bg": "#0b1220",
        "surface": "#121e31",
        "surface_alt": "#18263c",
        "border": "#263751",
        "title": "#f8fafc",
        "text": "#dbe5f1",
        "heading": "#edf2f7",
        "text_muted": "#8fa3bd",
        "accent": "#5b8def",
        "accent_hover": "#76a3f7",
        "accent_disabled": "#263c63",
        "accent_disabled_fg": "#8fa9cf",
        "success": "#43d7a0",
        "danger": "#fb8491",
        "entry_bg": "#0d1829",
        "entry_disabled_bg": "#111b2b",
        "entry_fg": "#edf4ff",
        "entry_disabled_fg": "#647690",
        "entry_border": "#2b3b53",
        "button_bg": "#1b2a40",
        "button_hover": "#263955",
        "button_fg": "#e3ebf7",
        "button_border": "#30435f",
        "button_disabled_bg": "#152238",
        "button_disabled_fg": "#63748d",
        "progress_trough": "#26354a",
        "log_bg": "#0d1829",
        "log_border": "#2b3b53",
        "scrollbar_bg": "#30435f",
        "scrollbar_hover": "#435a78",
        "scrollbar_trough": "#0d1829",
        "scrollbar_fg": "#b7c6da",
        "toggle_off": "#435a78",
        "toggle_knob": "#ffffff",
        "tree_bg": "#0d1829",
        "tree_fg": "#dbe5f1",
        "tree_border": "#2b3b53",
        "tree_heading_bg": "#18263c",
        "tree_heading_fg": "#b7c6da",
        "tree_select_bg": "#234d85",
        "tree_select_fg": "#ffffff",
    },
    "light": {
        "bg": "#f3f6fb",
        "surface": "#ffffff",
        "surface_alt": "#f7f9fc",
        "border": "#dfe6f0",
        "title": "#142038",
        "text": "#27364a",
        "heading": "#17233a",
        "text_muted": "#64748b",
        "accent": "#356fe5",
        "accent_hover": "#285ec9",
        "accent_disabled": "#b9cef5",
        "accent_disabled_fg": "#f0f5ff",
        "success": "#087f5b",
        "danger": "#c0364b",
        "entry_bg": "#fbfcfe",
        "entry_disabled_bg": "#eef2f7",
        "entry_fg": "#17233a",
        "entry_disabled_fg": "#94a3b8",
        "entry_border": "#d3ddea",
        "button_bg": "#f8fafc",
        "button_hover": "#eaf0f8",
        "button_fg": "#27364a",
        "button_border": "#d3ddea",
        "button_disabled_bg": "#f1f4f8",
        "button_disabled_fg": "#9aa8ba",
        "progress_trough": "#e2e8f1",
        "log_bg": "#fbfcfe",
        "log_border": "#d9e2ee",
        "scrollbar_bg": "#cbd5e3",
        "scrollbar_hover": "#a9b8cb",
        "scrollbar_trough": "#f1f4f8",
        "scrollbar_fg": "#52657e",
        "toggle_off": "#b9c5d5",
        "toggle_knob": "#ffffff",
        "tree_bg": "#fbfcfe",
        "tree_fg": "#27364a",
        "tree_border": "#d9e2ee",
        "tree_heading_bg": "#f0f4f9",
        "tree_heading_fg": "#52657e",
        "tree_select_bg": "#dfeaff",
        "tree_select_fg": "#17233a",
    },
}
DEFAULT_THEME = "dark"
MAX_PARALLEL_DOWNLOADS = 2
MAX_PARALLEL_LIMIT = 8
DEFAULT_WORKERS = 8
DEFAULT_BATCH_SIZE = DownloadOptions.batch_size
DEFAULT_NAME_LABEL = "Default (document title)"
MIN_WINDOW_WIDTH = 840
MIN_WINDOW_HEIGHT = 560
DEFAULT_WINDOW_WIDTH = 1000
DEFAULT_WINDOW_HEIGHT = 1000


def _clamp_int(raw, default: int, low: int, high: int) -> int:
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        value = default
    return max(low, min(high, value))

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
        self.pause_event = threading.Event()
        self.paused = False
        self.last_pdf: Path | None = None
        self.busy = False
        self._run_id = 0
        self._closing = False
        self._confirming_close = False
        self._finishing_close = False
        self._destroyed = False
        self._pdf_operation_busy = False
        self._pdf_operation_id = 0

        self.queue_state = QueueState()
        self.run_task_ids: list[int] = []
        self.item_cancel_events: dict[int, threading.Event] = {}

        self.theme_name = DEFAULT_THEME
        self._log_entries: list[tuple[str, object, tuple[str, ...]]] = []
        self._status_spec = lambda: t("gui.ready_status")

        self._saved_settings, self._settings_revision = (
            settings_store.load_settings_with_revision()
        )
        saved_theme = self._saved_settings.get("theme")
        self.theme_name = (
            saved_theme if isinstance(saved_theme, str) and saved_theme in THEMES else DEFAULT_THEME
        )
        saved_language = DEFAULT_LANGUAGE
        try:
            saved_language = normalize_language(
                str(self._saved_settings.get("language") or DEFAULT_LANGUAGE)
            )
        except ValueError:
            pass
        self.language = set_ui_language(saved_language)
        self._language_codes = {
            name: code for code, name in LANGUAGES.items()
        }
        self._themed: list[tuple[tk.Widget, str, str]] = []
        saved_shared = self._saved_settings.get("shared_folder")
        if not isinstance(saved_shared, str) or not saved_shared.strip():
            saved_shared = default_download_dir()

        self.shared_folder_var = tk.StringVar(value=saved_shared.strip())
        self.language_var = tk.StringVar(value=LANGUAGES[self.language])
        self.notify_finished_var = tk.BooleanVar(
            value=bool(self._saved_settings.get("notify_finished", False))
        )
        self.open_when_finished_var = tk.BooleanVar(
            value=bool(self._saved_settings.get("open_when_finished", False))
        )
        saved_advanced = self._saved_settings.get("advanced")
        if not isinstance(saved_advanced, dict):
            saved_advanced = {}
        self.parallel_var = tk.StringVar(
            value=str(
                _clamp_int(
                    saved_advanced.get("parallel"),
                    MAX_PARALLEL_DOWNLOADS,
                    1,
                    MAX_PARALLEL_LIMIT,
                )
            )
        )
        self.workers_var = tk.StringVar(
            value=str(
                _clamp_int(
                    saved_advanced.get("workers"),
                    DEFAULT_WORKERS,
                    1,
                    32,
                )
            )
        )
        self.batch_size_var = tk.StringVar(
            value=str(
                _clamp_int(
                    saved_advanced.get("batch_size"),
                    DEFAULT_BATCH_SIZE,
                    1,
                    100,
                )
            )
        )
        saved_browser = saved_advanced.get("browser_path")
        self.browser_var = tk.StringVar(
            value=saved_browser.strip()
            if isinstance(saved_browser, str)
            else ""
        )
        self.keep_temp_var = tk.BooleanVar(
            value=bool(saved_advanced.get("keep_temp", False))
        )
        self.advanced_visible = False
        self.run_parallel = MAX_PARALLEL_DOWNLOADS

        self._configure_window()
        self._build_ui()
        self._apply_theme()
        self._retranslate()
        self.shared_folder_var.trace_add("write", self._on_shared_folder_changed)
        self._restore_queue(self._saved_settings.get("queue"))
        if self.tasks:
            self.root.after_idle(self._show_queue)
        self._prefill_from_clipboard()
        self._update_queue_controls()
        self._update_footer_buttons()
        self._poll_after_id = self.root.after(80, self._poll_queue)

    def _ensure_queue_state(self) -> QueueState:
        """Support lightweight test harnesses that bypass ``__init__``."""
        state = getattr(self, "queue_state", None)
        if state is None:
            state = QueueState()
            self.queue_state = state
        return state

    @property
    def tasks(self) -> list[QueueTask]:
        return self._ensure_queue_state().tasks

    @tasks.setter
    def tasks(self, tasks: list[QueueTask]) -> None:
        state = self._ensure_queue_state()
        state.tasks = tasks
        state.rebuild_index()

    @property
    def task_by_id(self) -> dict[int, QueueTask]:
        return self._ensure_queue_state().task_by_id

    @task_by_id.setter
    def task_by_id(self, task_by_id: dict[int, QueueTask]) -> None:
        self._ensure_queue_state().task_by_id = task_by_id

    @property
    def _next_task_id(self) -> int:
        return self._ensure_queue_state().next_task_id

    @_next_task_id.setter
    def _next_task_id(self, next_task_id: int) -> None:
        self._ensure_queue_state().next_task_id = next_task_id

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
            "card_text": ("surface", "text"),
            "card_muted": ("surface", "text_muted"),
            "card_heading": ("surface", "heading"),
            "card_status": ("surface", "heading"),
            "card_percent": ("surface", "accent"),
        }
        bg_key, fg_key = mapping.get(role, ("bg", "text"))
        return palette[bg_key], palette[fg_key]

    def _make_card(
        self, parent: tk.Misc, padding=(18, 16)
    ) -> tuple[tk.Frame, ttk.Frame]:
        """Create a bordered section with a consistently themed interior."""
        palette = self._palette()
        card = tk.Frame(
            parent,
            bg=palette["surface"],
            bd=0,
            highlightthickness=1,
            highlightbackground=palette["border"],
            highlightcolor=palette["border"],
        )
        self._themed.append((card, "card", ""))
        body = ttk.Frame(card, style="Card.TFrame", padding=padding)
        body.pack(fill="both", expand=True)
        return card, body

    def _card_frame(self, parent: tk.Misc, **kwargs) -> ttk.Frame:
        return ttk.Frame(parent, style="Card.TFrame", **kwargs)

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

    def set_language(self, language: str) -> None:
        """Switch the interface language and retranslate all visible text."""
        code = normalize_language(language)
        changed = code != self.language
        self.language = set_ui_language(code)
        self.language_var.set(LANGUAGES[self.language])
        self._retranslate()
        if changed:
            self._append_log_key(
                "gui.language_changed_log",
                language=LANGUAGES[self.language],
                tag="muted",
            )

    def _on_language_selected(self, _event=None):
        code = self._language_codes.get(self.language_var.get())
        if code is not None:
            self.set_language(code)
        return "break"

    def _retranslate(self) -> None:
        if not hasattr(self, "tree"):
            return
        self.title_label.configure(text=t("gui.subtitle"))
        self.language_label.configure(text=t("gui.language"))
        self.links_heading_label.configure(text=t("gui.links_heading"))
        self.load_links_btn.configure(text=t("gui.load_links"))
        self.paste_btn.configure(text=t("gui.paste"))
        self.add_btn.configure(text=t("gui.add_queue"))
        self.links_hint_label.configure(text=t("gui.links_hint"))
        self.shared_folder_label.configure(text=t("gui.shared_folder"))
        self.browse_btn.configure(text=t("gui.browse"))
        self.set_folder_btn.configure(text=t("gui.set_folder"))
        self.use_shared_btn.configure(text=t("gui.use_shared"))
        self.set_name_btn.configure(text=t("gui.set_name"))
        self.default_name_btn.configure(text=t("gui.default_name"))
        self.remove_btn.configure(text=t("gui.remove"))
        self.clear_btn.configure(text=t("gui.clear"))
        self.tree.heading("link", text=t("gui.col_link"))
        self.tree.heading("folder", text=t("gui.col_folder"))
        self.tree.heading("filename", text=t("gui.col_filename"))
        self.tree.heading("status", text=t("gui.col_status"))
        self.tree.heading("progress", text=t("gui.col_progress"))
        self.download_btn.configure(text=t("gui.download_all"))
        self.download_selected_btn.configure(text=t("gui.download_selected"))
        self.cancel_btn.configure(text=t("gui.cancel"))
        self.pause_btn.configure(
            text=t("gui.resume") if self.paused else t("gui.pause")
        )
        self.retry_failed_btn.configure(text=t("gui.retry_failed"))
        self.remove_finished_btn.configure(text=t("gui.remove_finished"))
        self.copy_log_btn.configure(text=t("gui.copy_log"))
        self.save_log_btn.configure(text=t("gui.save_log"))
        self.notify_finished_check.configure(text=t("gui.notify_finished"))
        self.open_when_finished_check.configure(text=t("gui.open_when_finished"))
        self.advanced_toggle_btn.configure(text=self._advanced_toggle_text())
        self.advanced_parallel_label.configure(text=t("gui.advanced_parallel"))
        self.advanced_workers_label.configure(text=t("gui.advanced_workers"))
        self.advanced_batch_label.configure(text=t("gui.advanced_batch"))
        self.advanced_browser_label.configure(text=t("gui.advanced_browser"))
        self.advanced_browse_btn.configure(text=t("gui.browse"))
        self.advanced_keep_temp_check.configure(
            text=t("gui.advanced_keep_temp")
        )
        self.open_pdf_btn.configure(text=t("gui.open_pdf"))
        self.open_folder_btn.configure(text=t("gui.open_folder"))
        self.merge_btn.configure(text=t("gui.merge_selected"))
        self.footer_hint_label.configure(text=t("gui.footer_hint"))
        self.activity_label.configure(text=t("gui.activity"))
        self.theme_label.configure(
            text=t(
                "gui.theme_dark"
                if self.theme_name == "dark"
                else "gui.theme_light"
            )
        )
        self._update_status()
        for task in self.tasks:
            self._refresh_task_row(task)
        self._render_log_entries()
        self.root.after_idle(self._arrange_workspace)
        self._update_queue_controls()
        self._update_footer_buttons()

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
        style.configure("Card.TFrame", background=palette["surface"])

        style.configure(
            "TButton",
            font=(FONT_FAMILY, 9),
            padding=(11, 6),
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
            "Danger.TButton",
            foreground=palette["danger"],
        )
        style.map(
            "Danger.TButton",
            background=[
                ("disabled", palette["button_disabled_bg"]),
                ("pressed", palette["button_hover"]),
                ("active", palette["button_hover"]),
            ],
            foreground=[
                ("disabled", palette["button_disabled_fg"]),
                ("active", palette["danger"]),
            ],
            bordercolor=[
                ("disabled", palette["button_border"]),
                ("focus", palette["danger"]),
                ("active", palette["danger"]),
            ],
        )

        style.configure(
            "TEntry",
            padding=(8, 6),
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
            "TCombobox",
            font=(FONT_FAMILY, 10),
            padding=(7, 5),
            arrowsize=12,
            fieldbackground=palette["entry_bg"],
            background=palette["button_bg"],
            foreground=palette["entry_fg"],
            arrowcolor=palette["text"],
            bordercolor=palette["entry_border"],
            lightcolor=palette["entry_border"],
            darkcolor=palette["entry_border"],
            selectbackground=palette["entry_bg"],
            selectforeground=palette["entry_fg"],
            relief="flat",
            borderwidth=1,
        )
        style.map(
            "TCombobox",
            fieldbackground=[
                ("readonly", palette["entry_bg"]),
                ("disabled", palette["entry_disabled_bg"]),
            ],
            foreground=[
                ("readonly", palette["entry_fg"]),
                ("disabled", palette["entry_disabled_fg"]),
            ],
            selectbackground=[("readonly", palette["entry_bg"])],
            selectforeground=[("readonly", palette["entry_fg"])],
            background=[("active", palette["button_hover"])],
            arrowcolor=[("active", palette["accent"])],
            bordercolor=[("focus", palette["accent"])],
            lightcolor=[("focus", palette["accent"])],
            darkcolor=[("focus", palette["accent"])],
        )
        for option, value in (
            ("background", palette["tree_bg"]),
            ("foreground", palette["tree_fg"]),
            ("selectbackground", palette["accent"]),
            ("selectforeground", "#ffffff"),
        ):
            self.root.option_add(f"*TCombobox*Listbox.{option}", value)
        self.root.option_add(
            "*TCombobox*Listbox.font", (FONT_FAMILY, 10)
        )

        style.configure(
            "Horizontal.TProgressbar",
            troughcolor=palette["progress_trough"],
            background=palette["accent"],
            bordercolor=palette["progress_trough"],
            lightcolor=palette["accent"],
            darkcolor=palette["accent"],
            thickness=6,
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
            rowheight=30,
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
            padding=(8, 7),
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
                elif kind == "checkbutton":
                    background = (
                        palette["surface"] if role == "card" else palette["bg"]
                    )
                    widget.configure(
                        bg=background,
                        fg=palette["text"],
                        activebackground=background,
                        activeforeground=palette["heading"],
                        selectcolor=palette["entry_bg"],
                        disabledforeground=palette["text_muted"],
                    )
                elif kind == "card":
                    widget.configure(
                        bg=palette["surface"],
                        highlightbackground=palette["border"],
                        highlightcolor=palette["border"],
                    )
                elif kind == "brand_icon":
                    widget.configure(bg=palette["accent"], fg="#ffffff")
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
        if hasattr(self, "tree_menu"):
            self.tree_menu.configure(
                bg=palette["entry_bg"],
                fg=palette["entry_fg"],
                activebackground=palette["accent"],
                activeforeground="#ffffff",
                disabledforeground=palette["entry_disabled_fg"],
                selectcolor=palette["entry_fg"],
                relief="flat",
                borderwidth=1,
            )
        if hasattr(self, "theme_label"):
            self.theme_label.configure(
                text=t(
                    "gui.theme_dark"
                    if self.theme_name == "dark"
                    else "gui.theme_light"
                )
            )
        self._draw_theme_toggle()

    # ------------------------------------------------------------------ UI
    def _configure_window(self) -> None:
        self.root.title(APP_NAME)
        self.root.configure(bg=self._palette()["bg"])
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        available_w = max(1, screen_w - 40)
        available_h = max(1, screen_h - 80)
        min_width = min(MIN_WINDOW_WIDTH, available_w)
        min_height = min(MIN_WINDOW_HEIGHT, available_h)
        self.root.minsize(min_width, min_height)
        try:
            dpi = float(self.root.winfo_fpixels("1i"))
            if dpi > 0:
                self.root.tk.call("tk", "scaling", dpi / 72.0)
        except Exception:
            pass

        self.style = ttk.Style(self.root)
        # "clam" exposes the styling options used by both palettes.
        self.style.theme_use("clam")

        width, height = DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT
        window = self._saved_settings.get("window")
        if isinstance(window, dict):
            try:
                saved_w = int(window.get("width", width))
                saved_h = int(window.get("height", height))
            except (TypeError, ValueError):
                saved_w = saved_h = 0
            if saved_w > 0 and saved_h > 0:
                width, height = saved_w, saved_h
        width = min(max(width, min_width), available_w)
        height = min(max(height, min_height), available_h)
        x = max(0, (screen_w - width) // 2)
        y = max(0, (available_h - height) // 3)
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self) -> None:
        # Keep transfer and PDF actions stationary while the workspace scrolls.
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(0, weight=1)
        view = self.workspace_view = tk.Canvas(self.root, highlightthickness=0, bd=0)
        view.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(self.root, command=view.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        sideways = ttk.Scrollbar(self.root, orient="horizontal", command=view.xview)
        sideways.grid(row=1, column=0, sticky="ew")
        sideways.grid_remove()
        view.configure(yscrollcommand=scroll.set, xscrollcommand=sideways.set)
        outer = ttk.Frame(view, padding=(12, 10))
        item = view.create_window(0, 0, window=outer, anchor="nw")
        dock = ttk.Frame(self.root, padding=(12, 0, 12, 8))
        dock.grid(row=2, column=0, columnspan=2, sticky="ew")
        dock.grid_columnconfigure(0, weight=1)
        outer.grid_columnconfigure(0, weight=1)
        outer.grid_rowconfigure(2, weight=3)  # download queue
        outer.grid_rowconfigure(4, weight=2)  # activity log

        # Brand header, language selector, and theme toggle.
        header = ttk.Frame(outer)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        header.grid_columnconfigure(0, weight=1)
        brand = ttk.Frame(header)
        brand.grid(row=0, column=0, sticky="w")
        palette = self._palette()
        self.brand_icon = tk.Label(
            brand,
            text="S",
            width=2,
            bg=palette["accent"],
            fg="#ffffff",
            font=(FONT_FAMILY, 18, "bold"),
            padx=3,
            pady=3,
        )
        self._themed.append((self.brand_icon, "brand_icon", ""))
        self.brand_icon.pack(side="left")
        title_col = ttk.Frame(brand)
        title_col.pack(side="left", padx=(14, 0))
        self._make_label(
            title_col,
            APP_NAME,
            "title",
            font=(FONT_FAMILY, 21, "bold"),
        ).pack(anchor="w")
        self.title_label = self._make_label(
            title_col,
            t("gui.subtitle"),
            "muted",
            font=(FONT_FAMILY, 10),
        )
        self.title_label.pack(anchor="w", pady=(3, 0))

        controls = ttk.Frame(header)
        controls.grid(row=0, column=1, sticky="ne", padx=(20, 0))
        lang_row = ttk.Frame(controls)
        lang_row.pack(anchor="e")
        self.language_label = self._make_label(
            lang_row,
            t("gui.language"),
            "muted",
            font=(FONT_FAMILY, 9),
        )
        self.language_label.pack(side="left", padx=(0, 8))
        self.language_combo = ttk.Combobox(
            lang_row,
            textvariable=self.language_var,
            values=list(LANGUAGES.values()),
            state="readonly",
            width=10,
            font=(FONT_FAMILY, 9),
        )
        self.language_combo.pack(side="left")
        self.language_combo.bind("<<ComboboxSelected>>", self._on_language_selected)
        toggle = ttk.Frame(controls)
        toggle.pack(anchor="e", pady=(8, 0))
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
            t("gui.theme_dark" if self.theme_name == "dark" else "gui.theme_light"),
            "text",
            font=(FONT_FAMILY, 9, "bold"),
            cursor="hand2",
        )
        self.theme_label.pack(side="left", padx=(8, 0))
        self.theme_canvas.bind("<Button-1>", self._toggle_theme)
        self.theme_canvas.bind("<space>", self._toggle_theme)
        self.theme_canvas.bind("<Return>", self._toggle_theme)
        self.theme_label.bind("<Button-1>", self._toggle_theme)

        # Source links, shared destination, and completion preferences.
        source_card, source = self._make_card(outer)
        source_card.grid(row=1, column=0, sticky="ew")
        source.grid_columnconfigure(0, weight=1)
        links_header = self._card_frame(source)
        links_header.grid(row=0, column=0, sticky="ew")
        links_header.grid_columnconfigure(0, weight=1)
        self.links_heading_label = self._make_label(
            links_header,
            t("gui.links_heading"),
            "card_heading",
            font=(FONT_FAMILY, 11, "bold"),
        )
        self.links_heading_label.grid(row=0, column=0, sticky="w")
        self.load_links_btn = ttk.Button(
            links_header,
            text=t("gui.load_links"),
            command=self._load_links,
        )
        self.load_links_btn.grid(row=0, column=1, sticky="e")

        links_row = self._card_frame(source)
        links_row.grid(row=1, column=0, sticky="ew", pady=(8, 5))
        links_row.grid_columnconfigure(0, weight=1)
        self.links_text = tk.Text(
            links_row,
            height=2,
            wrap="none",
            font=(FONT_FAMILY, 10),
            bg=palette["entry_bg"],
            fg=palette["entry_fg"],
            insertbackground=palette["entry_fg"],
            selectbackground=palette["accent"],
            selectforeground="#ffffff",
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=palette["entry_border"],
            highlightcolor=palette["accent"],
            padx=10,
            pady=8,
            undo=True,
        )
        self._themed.append((self.links_text, "links_text", ""))
        self.links_text.grid(row=0, column=0, sticky="ew")
        self.links_text.bind("<Control-Return>", self._on_links_ctrl_enter)
        links_btns = self._card_frame(links_row)
        links_btns.grid(row=0, column=1, sticky="n", padx=(10, 0))
        self.paste_btn = ttk.Button(
            links_btns, text=t("gui.paste"), width=15, command=self._paste_links
        )
        self.paste_btn.pack(fill="x")
        self.add_btn = ttk.Button(
            links_btns,
            text=t("gui.add_queue"),
            width=15,
            command=self._add_links_clicked,
        )
        self.add_btn.pack(fill="x", pady=(7, 0))
        self.links_hint_label = self._make_label(
            source,
            t("gui.links_hint"),
            "card_muted",
            font=(FONT_FAMILY, 9),
            justify="left",
            wraplength=700,
        )
        self.links_hint_label.grid(row=2, column=0, sticky="ew")
        source.bind(
            "<Configure>",
            lambda event: self.links_hint_label.configure(
                wraplength=max(200, event.width)
            ),
        )

        self.shared_folder_label = self._make_label(
            source,
            t("gui.shared_folder"),
            "card_heading",
            font=(FONT_FAMILY, 9, "bold"),
        )
        self.shared_folder_label.grid(row=3, column=0, sticky="w", pady=(12, 0))
        out_row = self._card_frame(source)
        out_row.grid(row=4, column=0, sticky="ew", pady=(5, 0))
        out_row.grid_columnconfigure(0, weight=1)
        self.shared_entry = ttk.Entry(
            out_row, textvariable=self.shared_folder_var, font=(FONT_FAMILY, 10)
        )
        self.shared_entry.grid(row=0, column=0, sticky="ew")
        self.browse_btn = ttk.Button(
            out_row, text=t("gui.browse"), width=10, command=self._browse_shared_folder
        )
        self.browse_btn.grid(row=0, column=1, padx=(8, 0))

        completion_opts = self._card_frame(source)
        completion_opts.grid(row=5, column=0, sticky="w", pady=(10, 0))
        check_style = {
            "variable": self.notify_finished_var,
            "font": (FONT_FAMILY, 9),
            "bd": 0,
            "highlightthickness": 0,
            "cursor": "hand2",
        }
        self.notify_finished_check = tk.Checkbutton(
            completion_opts, text=t("gui.notify_finished"), **check_style
        )
        self._themed.append((self.notify_finished_check, "checkbutton", "card"))
        self.notify_finished_check.pack(side="left")
        open_style = dict(check_style)
        open_style["variable"] = self.open_when_finished_var
        self.open_when_finished_check = tk.Checkbutton(
            completion_opts, text=t("gui.open_when_finished"), **open_style
        )
        self._themed.append((self.open_when_finished_check, "checkbutton", "card"))
        self.open_when_finished_check.pack(side="left", padx=(18, 0))

        # Queue editing tools and the document table.
        queue_card, queue_body = self._make_card(outer, padding=(16, 14))
        queue_card.grid(row=2, column=0, sticky="nsew", pady=(12, 0))
        queue_body.grid_columnconfigure(0, weight=1)
        queue_body.grid_rowconfigure(3, weight=1)
        queue_header = self._card_frame(queue_body)
        queue_header.grid(row=0, column=0, sticky="ew")
        queue_header.grid_columnconfigure(0, weight=1)
        self.queue_label = self._make_label(
            queue_header,
            t("gui.queue_title", total=0),
            "card_heading",
            font=(FONT_FAMILY, 11, "bold"),
        )
        self.queue_label.grid(row=0, column=0, sticky="w")
        queue_cleanup = self._card_frame(queue_header)
        queue_cleanup.grid(row=0, column=1, sticky="e")
        self.remove_btn = ttk.Button(
            queue_cleanup,
            text=t("gui.remove"),
            width=7,
            style="Danger.TButton",
            command=self._remove_selected,
        )
        self.remove_btn.pack(side="left")
        self.clear_btn = ttk.Button(
            queue_cleanup,
            text=t("gui.clear"),
            width=6,
            style="Danger.TButton",
            command=self._clear_tasks,
        )
        self.clear_btn.pack(side="left", padx=(6, 0))

        tools_row = self._card_frame(queue_body)
        tools_row.grid(row=1, column=0, sticky="ew", pady=(10, 10))
        tools_row.grid_columnconfigure(0, weight=1)
        selection_tools = self._card_frame(tools_row)
        selection_tools.grid(row=0, column=0, sticky="w")
        self.set_folder_btn = ttk.Button(
            selection_tools,
            text=t("gui.set_folder"),
            width=11,
            command=self._set_selected_folder,
        )
        self.set_folder_btn.pack(side="left")
        self.use_shared_btn = ttk.Button(
            selection_tools,
            text=t("gui.use_shared"),
            width=10,
            command=self._use_shared_folder,
        )
        self.use_shared_btn.pack(side="left", padx=(6, 0))
        self.set_name_btn = ttk.Button(
            selection_tools,
            text=t("gui.set_name"),
            width=11,
            command=self._set_selected_name,
        )
        self.set_name_btn.pack(side="left", padx=(6, 0))
        self.default_name_btn = ttk.Button(
            selection_tools,
            text=t("gui.default_name"),
            width=12,
            command=self._default_selected_name,
        )
        self.default_name_btn.pack(side="left", padx=(6, 0))

        maintenance_tools = self._card_frame(tools_row)
        maintenance_tools.grid(row=0, column=1, sticky="e", padx=(12, 0))
        self.retry_failed_btn = ttk.Button(
            maintenance_tools,
            text=t("gui.retry_failed"),
            command=self._retry_failed,
        )
        self.retry_failed_btn.pack(side="left")
        self.remove_finished_btn = ttk.Button(
            maintenance_tools,
            text=t("gui.remove_finished"),
            command=self._remove_finished,
        )
        self.remove_finished_btn.pack(side="left", padx=(6, 0))
        self.advanced_toggle_btn = ttk.Button(
            maintenance_tools,
            text=self._advanced_toggle_text(),
            command=self._toggle_advanced,
        )
        self.advanced_toggle_btn.pack(side="left", padx=(6, 0))

        self.advanced_frame = self._card_frame(queue_body)
        self.advanced_frame.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        adv_top = self._card_frame(self.advanced_frame)
        adv_top.pack(fill="x")
        small_label_font = (FONT_FAMILY, 9)
        self.advanced_parallel_label = self._make_label(
            adv_top,
            t("gui.advanced_parallel"),
            "card_muted",
            font=small_label_font,
        )
        self.advanced_parallel_label.pack(side="left")
        self.advanced_parallel_entry = ttk.Entry(
            adv_top, textvariable=self.parallel_var, width=5, font=small_label_font
        )
        self.advanced_parallel_entry.pack(side="left", padx=(5, 14))
        self.advanced_workers_label = self._make_label(
            adv_top,
            t("gui.advanced_workers"),
            "card_muted",
            font=small_label_font,
        )
        self.advanced_workers_label.pack(side="left")
        self.advanced_workers_entry = ttk.Entry(
            adv_top, textvariable=self.workers_var, width=5, font=small_label_font
        )
        self.advanced_workers_entry.pack(side="left", padx=(5, 14))
        self.advanced_batch_label = self._make_label(
            adv_top,
            t("gui.advanced_batch"),
            "card_muted",
            font=small_label_font,
        )
        self.advanced_batch_label.pack(side="left")
        self.advanced_batch_entry = ttk.Entry(
            adv_top, textvariable=self.batch_size_var, width=5, font=small_label_font
        )
        self.advanced_batch_entry.pack(side="left", padx=(5, 0))
        adv_bottom = self._card_frame(self.advanced_frame)
        adv_bottom.pack(fill="x", pady=(7, 0))
        self.advanced_browser_label = self._make_label(
            adv_bottom,
            t("gui.advanced_browser"),
            "card_muted",
            font=small_label_font,
        )
        self.advanced_browser_label.pack(side="left")
        self.advanced_browser_entry = ttk.Entry(
            adv_bottom, textvariable=self.browser_var, font=small_label_font
        )
        self.advanced_browser_entry.pack(
            side="left", fill="x", expand=True, padx=(5, 6)
        )
        self.advanced_browse_btn = ttk.Button(
            adv_bottom,
            text=t("gui.browse"),
            command=self._browse_advanced_browser,
        )
        self.advanced_browse_btn.pack(side="left")
        self.advanced_keep_temp_check = tk.Checkbutton(
            adv_bottom, text=t("gui.advanced_keep_temp"), **check_style
        )
        self._themed.append(
            (self.advanced_keep_temp_check, "checkbutton", "card")
        )
        self.advanced_keep_temp_check.configure(variable=self.keep_temp_var)
        self.advanced_keep_temp_check.pack(side="left", padx=(12, 0))
        self.advanced_frame.grid_remove()

        queue_frame = tk.Frame(
            queue_body,
            bg=palette["tree_bg"],
            highlightbackground=palette["tree_border"],
            highlightthickness=1,
        )
        self._themed.append((queue_frame, "queue_frame", ""))
        queue_frame.grid(row=3, column=0, sticky="nsew")
        queue_frame.grid_rowconfigure(0, weight=1)
        queue_frame.grid_columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(
            queue_frame,
            columns=("num", "link", "folder", "filename", "status", "progress"),
            show="headings",
            selectmode="extended",
            height=3,
            style="Queue.Treeview",
        )
        self.tree.heading("num", text="#")
        self.tree.heading("link", text=t("gui.col_link"))
        self.tree.heading("folder", text=t("gui.col_folder"))
        self.tree.heading("filename", text=t("gui.col_filename"))
        self.tree.heading("status", text=t("gui.col_status"))
        self.tree.heading("progress", text=t("gui.col_progress"))
        self.tree.column("num", width=38, minwidth=32, stretch=False, anchor="center")
        self.tree.column("link", width=250, minwidth=130, stretch=True, anchor="w")
        self.tree.column("folder", width=195, minwidth=100, stretch=True, anchor="w")
        self.tree.column("filename", width=155, minwidth=110, stretch=True, anchor="w")
        self.tree.column("status", width=130, minwidth=105, stretch=False, anchor="w")
        self.tree.column("progress", width=70, minwidth=58, stretch=False, anchor="center")
        self.tree_scroll = ttk.Scrollbar(
            queue_frame, orient="vertical", command=self.tree.yview
        )
        self.tree.configure(yscrollcommand=self.tree_scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew", padx=(1, 0), pady=1)
        self.tree_scroll.grid(row=0, column=1, sticky="ns", pady=1)
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._on_tree_select())
        self.tree.bind("<Double-1>", self._on_tree_double_click)
        self.tree.bind("<Delete>", lambda _e: self._remove_selected())
        self.tree_menu = tk.Menu(self.root, tearoff=0)
        self.tree.bind("<Button-3>", self._on_tree_right_click)
        if sys.platform == "darwin":
            self.tree.bind("<Button-2>", self._on_tree_right_click)

        # Download controls, overall progress, and current status.
        transfer_card, transfer = self._make_card(dock, padding=(12, 8))
        transfer_card.grid(row=0, column=0, sticky="ew", pady=(4, 0))
        transfer.grid_columnconfigure(0, weight=1)
        action_row = self._card_frame(transfer)
        action_row.grid(row=0, column=0, sticky="ew")
        action_row.grid_columnconfigure(4, weight=1)
        self.download_btn = tk.Button(
            action_row,
            text=t("gui.download_all"),
            command=self.start_download,
            bg=palette["accent"],
            fg="#ffffff",
            activebackground=palette["accent_hover"],
            activeforeground="#ffffff",
            disabledforeground=palette["accent_disabled_fg"],
            relief="flat",
            bd=0,
            padx=24,
            pady=9,
            font=(FONT_FAMILY, 10, "bold"),
            cursor="hand2",
        )
        self._themed.append((self.download_btn, "download", ""))
        self.download_btn.grid(row=0, column=0, sticky="w")
        self.download_btn.bind("<Enter>", lambda _e: self._hover_download(True))
        self.download_btn.bind("<Leave>", lambda _e: self._hover_download(False))
        self.download_selected_btn = ttk.Button(
            action_row,
            text=t("gui.download_selected"),
            command=self.start_selected_download,
        )
        self.download_selected_btn.grid(row=0, column=1, padx=(10, 0), sticky="w")
        self.download_selected_btn.state(["disabled"])
        self.cancel_btn = ttk.Button(
            action_row,
            text=t("gui.cancel"),
            width=10,
            command=self.cancel_download,
        )
        self.cancel_btn.grid(row=0, column=2, padx=(16, 0))
        self.cancel_btn.state(["disabled"])
        self.pause_btn = ttk.Button(
            action_row,
            text=t("gui.pause"),
            width=10,
            command=self.toggle_pause,
        )
        self.pause_btn.grid(row=0, column=3, padx=(6, 0))
        self.pause_btn.state(["disabled"])
        self.percent_label = self._make_label(
            action_row,
            "0%",
            "card_percent",
            font=(FONT_FAMILY, 12, "bold"),
        )
        self.percent_label.grid(row=0, column=5, sticky="e")

        self.progress = ttk.Progressbar(
            transfer, mode="determinate", maximum=100.0, value=0.0
        )
        self.progress.grid(row=1, column=0, sticky="ew", pady=(12, 0))
        self.status_label = self._make_label(
            transfer,
            self._status_spec(),
            "card_status",
            font=(FONT_FAMILY, 9),
            anchor="w",
        )
        self.status_label.grid(row=2, column=0, sticky="ew", pady=(8, 0))

        # Activity log.
        activity_card, activity = self._make_card(outer, padding=(14, 12))
        activity_card.grid(row=4, column=0, sticky="nsew", pady=(12, 0))
        activity.grid_columnconfigure(0, weight=1)
        activity.grid_rowconfigure(1, weight=1, minsize=90)
        activity_header = self._card_frame(activity)
        activity_header.grid(row=0, column=0, sticky="ew", pady=(0, 9))
        activity_header.grid_columnconfigure(0, weight=1)
        self.activity_label = self._make_label(
            activity_header,
            t("gui.activity"),
            "card_heading",
            font=(FONT_FAMILY, 11, "bold"),
        )
        self.activity_label.grid(row=0, column=0, sticky="w")
        log_btns = self._card_frame(activity_header)
        log_btns.grid(row=0, column=1, sticky="e")
        self.copy_log_btn = ttk.Button(
            log_btns, text=t("gui.copy_log"), command=self._copy_log
        )
        self.copy_log_btn.pack(side="left")
        self.save_log_btn = ttk.Button(
            log_btns, text=t("gui.save_log"), command=self._save_log
        )
        self.save_log_btn.pack(side="left", padx=(6, 0))
        log_frame = tk.Frame(
            activity,
            bg=palette["log_bg"],
            highlightbackground=palette["log_border"],
            highlightthickness=1,
        )
        self._themed.append((log_frame, "log_frame", ""))
        log_frame.grid(row=1, column=0, sticky="nsew")
        log_frame.grid_rowconfigure(0, weight=1)
        log_frame.grid_columnconfigure(0, weight=1)
        self.log_text = tk.Text(
            log_frame,
            height=4,
            state="disabled",
            wrap="word",
            font=(MONO_FONT, 9),
            bg=palette["log_bg"],
            fg=palette["text"],
            insertbackground=palette["text"],
            selectbackground=palette["accent"],
            selectforeground="#ffffff",
            relief="flat",
            bd=0,
            highlightthickness=0,
            padx=10,
            pady=8,
            cursor="arrow",
            spacing1=2,
            spacing3=2,
        )
        self._themed.append((self.log_text, "log_text", ""))
        self.log_scroll = ttk.Scrollbar(
            log_frame, orient="vertical", command=self.log_text.yview
        )
        self.log_text.configure(yscrollcommand=self.log_scroll.set)
        self.log_text.grid(row=0, column=0, sticky="nsew")
        self.log_scroll.grid(row=0, column=1, sticky="ns")

        # Finished-PDF actions and usage hint.
        footer = ttk.Frame(dock)
        footer.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        footer.grid_columnconfigure(2, weight=1)
        self.open_pdf_btn = ttk.Button(
            footer, text=t("gui.open_pdf"), width=12, command=self._open_pdf
        )
        self.open_pdf_btn.grid(row=0, column=0, sticky="w")
        self.open_pdf_btn.state(["disabled"])
        self.open_folder_btn = ttk.Button(
            footer, text=t("gui.open_folder"), width=13, command=self._open_folder
        )
        self.open_folder_btn.grid(row=0, column=1, padx=(8, 0), sticky="w")
        self.merge_btn = ttk.Button(
            footer,
            text=t("gui.merge_selected"),
            width=22,
            command=self._merge_selected,
        )
        self.merge_btn.grid(row=0, column=2, padx=(8, 0), sticky="w")
        self.merge_btn.state(["disabled"])
        self.footer_hint_label = self._make_label(
            footer,
            t("gui.footer_hint"),
            "muted",
            font=(FONT_FAMILY, 9),
        )
        self.footer_hint_label.grid(row=0, column=3, sticky="e")

        def arrange(_event=None):
            width = view.winfo_width()
            needed = selection_tools.winfo_reqwidth() + maintenance_tools.winfo_reqwidth() + 84
            stacked = needed > width
            if int(maintenance_tools.grid_info()["row"]) != int(stacked):
                maintenance_tools.grid_configure(
                    row=int(stacked), column=int(not stacked), sticky="w" if stacked else "e",
                    padx=0 if stacked else (12, 0), pady=(5, 0) if stacked else 0,
                )
            full_width = max(width, outer.winfo_reqwidth())
            full_height = max(view.winfo_height(), outer.winfo_reqheight())
            view.itemconfigure(item, width=full_width, height=full_height)
            view.configure(scrollregion=(0, 0, full_width, full_height))
            if full_width > width:
                sideways.grid()
            else:
                sideways.grid_remove()
            buttons = (self.download_btn, self.download_selected_btn, self.cancel_btn,
                       self.pause_btn, self.percent_label)
            wrap = sum(b.winfo_reqwidth() for b in buttons) + 100 > width
            for i, button in enumerate(buttons[2:4]):
                if int(button.grid_info()["row"]) != int(wrap):
                    button.grid_configure(row=int(wrap), column=i if wrap else i + 2)
            if footer.winfo_reqwidth() > width and self.footer_hint_label.winfo_manager():
                self.footer_hint_label.grid_remove()
            elif (not self.footer_hint_label.winfo_manager()
                  and footer.winfo_reqwidth() + self.footer_hint_label.winfo_reqwidth() + 24 < width):
                self.footer_hint_label.grid()
            if self.tasks and _event and _event.widget is view:
                self.root.after_idle(self._show_queue)

        def scroll_workspace(event):
            if isinstance(event.widget, (tk.Text, ttk.Treeview, ttk.Combobox)):
                return
            direction = -1 if event.num == 4 or (event.num != 5 and event.delta > 0) else 1
            view.yview_scroll(direction, "units")

        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.root.bind(sequence, scroll_workspace, add="+")
        self._arrange_workspace = arrange
        view.bind("<Configure>", arrange)
        outer.bind("<Configure>", arrange)
        self.root.bind("<FocusIn>", self._reveal_focus, add="+")
        self._append_log_key("gui.ready_log", tag="muted")

    def _reveal_focus(self, event) -> None:
        widget = event.widget
        view = self.workspace_view
        if not str(widget).startswith(str(view) + "."):
            return
        for axis in ("x", "y"):
            origin = getattr(widget, "winfo_root" + axis)() - getattr(view, "winfo_root" + axis)()
            size = "width" if axis == "x" else "height"
            end = origin + getattr(widget, "winfo_" + size)()
            limit = getattr(view, "winfo_" + size)()
            delta = origin if origin < 0 else max(0, end - limit)
            if delta:
                full = view.bbox("all")[2 if axis == "x" else 3]
                shift = getattr(view, "canvas" + axis)(0)
                getattr(view, axis + "view_moveto")((shift + delta) / max(1, full))

    def _show_queue(self) -> None:
        view = self.workspace_view
        start = self.tree.winfo_rooty() - view.winfo_rooty()
        if start < 0 or start + 80 > view.winfo_height():
            offset = view.canvasy(0) + start - view.winfo_height() + 110
            view.yview_moveto(max(0, offset) / max(1, view.bbox("all")[3]))

    # ------------------------------------------------------------ helpers
    def _hover_download(self, entering: bool) -> None:
        if self.busy or self._pdf_operation_busy:
            return
        palette = self._palette()
        self.download_btn.configure(
            bg=palette["accent_hover"] if entering else palette["accent"]
        )

    def _insert_log_line(
        self, stamp: str, message: str, tag: str | None = None
    ) -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert(
            "end", f"[{stamp}] {message}\n", (tag,) if tag else ()
        )
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _append_log(self, message: str, tag: str | None = None) -> None:
        stamp = time.strftime("%H:%M:%S")
        tags = (tag,) if tag else ()
        self._log_entries.append((stamp, str(message), tags))
        self._insert_log_line(stamp, str(message), tag)

    def _append_log_key(
        self, key: str, tag: str | None = None, **kwargs
    ) -> None:
        self._append_log_factory(lambda: t(key, **kwargs), tag=tag)

    def _append_log_factory(self, factory, tag: str | None = None) -> None:
        stamp = time.strftime("%H:%M:%S")
        tags = (tag,) if tag else ()
        self._log_entries.append((stamp, factory, tags))
        self._insert_log_line(stamp, factory(), tag)

    def _render_log_entries(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        for stamp, item, tags in self._log_entries:
            message = item() if callable(item) else str(item)
            self.log_text.insert(
                "end", f"[{stamp}] {message}\n", tags
            )
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _clear_log(self) -> None:
        self._log_entries.clear()
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _set_status_text(self, text: str) -> None:
        self._status_spec = lambda: text
        self.status_label.configure(text=text)

    def _set_status_key(self, key: str, **kwargs) -> None:
        self._status_spec = lambda: t(key, **kwargs)
        self.status_label.configure(text=self._status_spec())

    def _update_status(self) -> None:
        try:
            self.status_label.configure(text=self._status_spec())
        except tk.TclError:
            pass

    def _set_progress(self, percent: float, message: str) -> None:
        percent = max(0.0, min(100.0, float(percent)))
        self.progress["value"] = percent
        self.percent_label.configure(text=f"{percent:.0f}%")
        self._set_status_text(message)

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
            if len(links) == 1:
                self._append_log_key("gui.clipboard_pasted_one", tag="muted")
            else:
                self._append_log_key(
                    "gui.clipboard_pasted_many", tag="muted", count=len(links)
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

    def _browse_advanced_browser(self) -> None:
        current = self.browser_var.get().strip()
        initial_dir = ""
        if current:
            try:
                expanded = Path(current).expanduser()
                if expanded.parent.is_dir():
                    initial_dir = str(expanded.parent)
            except OSError:
                initial_dir = ""
        kwargs = {
            "parent": self.root,
            "title": t("gui.advanced_browser_title"),
        }
        if initial_dir:
            kwargs["initialdir"] = initial_dir
        path = filedialog.askopenfilename(**kwargs)
        if path:
            self.browser_var.set(str(Path(path)))

    def _advanced_toggle_text(self) -> str:
        arrow = " ▾" if self.advanced_visible else " ▸"
        return t("gui.advanced") + arrow

    def _toggle_advanced(self) -> None:
        self.advanced_visible = not self.advanced_visible
        if self.advanced_visible:
            self.advanced_frame.grid()
        else:
            self.advanced_frame.grid_remove()
        self.advanced_toggle_btn.configure(text=self._advanced_toggle_text())
        self.root.update_idletasks()
        self._arrange_workspace()
        self.root.after_idle(self._show_queue)

    def _advanced_options(self) -> DownloadOptions:
        parallel = _clamp_int(
            self.parallel_var.get(),
            MAX_PARALLEL_DOWNLOADS,
            1,
            MAX_PARALLEL_LIMIT,
        )
        workers = _clamp_int(
            self.workers_var.get(), DEFAULT_WORKERS, 1, 32
        )
        batch_size = _clamp_int(
            self.batch_size_var.get(), DEFAULT_BATCH_SIZE, 1, 100
        )
        self.parallel_var.set(str(parallel))
        self.workers_var.set(str(workers))
        self.batch_size_var.set(str(batch_size))
        browser = self.browser_var.get().strip()
        if browser:
            browser = os.path.expanduser(browser)
        return DownloadOptions(
            workers=workers,
            batch_size=batch_size,
            browser_path=browser or None,
            keep_temp=bool(self.keep_temp_var.get()),
            max_parallel=parallel,
        )

    def _load_links(self) -> None:
        if self.busy or self._pdf_operation_busy:
            return
        path = filedialog.askopenfilename(
            parent=self.root,
            title=t("gui.load_links_title"),
            initialdir=self._shared_folder_text(),
            filetypes=[
                (t("gui.filetype_text"), "*.txt"),
                (t("gui.filetype_all"), "*.*"),
            ],
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
                text = fh.read()
        except OSError as exc:
            messagebox.showerror(
                APP_NAME,
                t("gui.file_read_error", path=path, error=exc),
                parent=self.root,
            )
            return
        links = list(dict.fromkeys(extract_scribd_links(text)))
        name = os.path.basename(path)
        if not links:
            messagebox.showwarning(
                APP_NAME,
                t("gui.file_no_links", name=name),
                parent=self.root,
            )
            return
        current = self.links_text.get("1.0", "end").strip()
        loaded = "\n".join(links)
        self.links_text.delete("1.0", "end")
        self.links_text.insert(
            "1.0", (current + "\n" + loaded).strip() if current else loaded
        )
        self.links_text.focus_set()
        self._append_log_key(
            "gui.links_loaded_log", tag="muted", count=len(links), name=name
        )
        self._update_queue_controls()

    def _browse_shared_folder(self) -> None:
        initial = self._shared_folder_text()
        folder = filedialog.askdirectory(
            parent=self.root,
            initialdir=initial,
            title=t("gui.folder_title_shared"),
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
            return t("gui.custom_folder", path=task.custom_dir)
        return self._shared_folder_text()

    def _task_filename_display(self, task: QueueTask) -> str:
        if task.status == "Done" and task.result_path is not None:
            return task.result_path.name
        if task.custom_name:
            return f"{task.custom_name}.pdf"
        return t("gui.default_name_label")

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
            status_text = t("gui.queued")
            progress_text = "0%"
        elif task.status == "Running":
            status_text = task.message or t("gui.status_running")
            progress_text = f"{task.progress:.0f}%"
        elif task.status == "Done":
            status_text = t("gui.status_done")
            progress_text = "100%"
        elif task.status == "Failed":
            status_text = t("gui.status_failed")
            progress_text = f"{task.progress:.0f}%"
        elif task.status == "Cancelled":
            status_text = t("gui.status_cancelled")
            progress_text = f"{task.progress:.0f}%"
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

    def _restore_queue(self, saved_queue) -> int:
        if not isinstance(saved_queue, list):
            return 0
        restored = 0
        for record in saved_queue:
            if not isinstance(record, dict):
                continue
            url = record.get("url")
            if not isinstance(url, str) or not url.strip():
                continue
            url = url.strip()
            try:
                task_id = int(record.get("id", 0))
            except (TypeError, ValueError):
                task_id = 0
            if task_id <= 0 or task_id in self.task_by_id:
                task_id = self._next_task_id
            while task_id in self.task_by_id:
                task_id += 1
            if task_id >= self._next_task_id:
                self._next_task_id = task_id + 1

            status = record.get("status")
            if status not in TASK_STATUSES:
                status = "Pending"
            if status == "Running":
                status = "Pending"

            custom_dir = record.get("custom_dir")
            custom_dir = (
                custom_dir.strip()
                if isinstance(custom_dir, str) and custom_dir.strip()
                else None
            )
            custom_name = record.get("custom_name")
            custom_name = (
                sanitize_filename(custom_name.strip(), "")
                if isinstance(custom_name, str) and custom_name.strip()
                else None
            ) or None

            progress = 0.0
            if status in ("Failed", "Cancelled"):
                try:
                    progress = max(0.0, min(100.0, float(record.get("progress", 0.0))))
                except (TypeError, ValueError):
                    progress = 0.0
            error = None
            result_path: Path | None = None
            page_count = 0
            size_mb = 0.0
            if status == "Done":
                raw_path = record.get("result_path")
                path = (
                    Path(raw_path).expanduser()
                    if isinstance(raw_path, str) and raw_path.strip()
                    else None
                )
                if path is not None and path.is_file():
                    result_path = path
                    try:
                        page_count = max(0, int(record.get("page_count", 0)))
                    except (TypeError, ValueError):
                        page_count = 0
                    try:
                        size_mb = max(0.0, float(record.get("size_mb", 0.0)))
                    except (TypeError, ValueError):
                        size_mb = 0.0
                    if size_mb == 0.0:
                        try:
                            size_mb = path.stat().st_size / (1024 * 1024)
                        except OSError:
                            size_mb = 0.0
                else:
                    status = "Pending"
            elif status == "Failed":
                raw_error = record.get("error")
                error = (
                    str(raw_error)
                    if isinstance(raw_error, str) and raw_error.strip()
                    else t("gui.unknown_error")
                )

            task = QueueTask(
                id=task_id,
                url=url,
                custom_dir=custom_dir,
                custom_name=custom_name,
                status=status,
                progress=progress,
                message=status if status in ("Done", "Failed", "Cancelled") else "",
                result_path=result_path,
                error=error,
                page_count=page_count,
                size_mb=size_mb,
            )
            self.queue_state.add_task(task)
            iid = str(task.id)
            self.tree.insert(
                "",
                "end",
                iid=iid,
                values=(
                    task.id,
                    task.url,
                    self._task_dest_display(task),
                    self._task_filename_display(task),
                    t("gui.queued"),
                    "0%",
                ),
                tags=("pending",),
            )
            self._refresh_task_row(task)
            restored += 1

        if restored:
            for task in reversed(self.tasks):
                if (
                    task.status == "Done"
                    and task.result_path
                    and task.result_path.is_file()
                ):
                    self.last_pdf = task.result_path
                    break
            self._append_log_key("gui.restored_log", tag="muted", count=restored)
            self._set_status_key("gui.queue_count_status", count=len(self.tasks))
        return restored

    def _add_links_from_box(self, clear: bool = True, silent: bool = False) -> int:
        text = self.links_text.get("1.0", "end").strip()
        if not text:
            return 0
        links = extract_scribd_links(text)
        if not links:
            if not silent:
                messagebox.showwarning(
                    t("gui.no_links_title"),
                    t("gui.no_links_message"),
                    parent=self.root,
                )
            return 0
        # Preserve all historical records. A new paste indexes the current
        # queue once, so removing the last copy automatically permits re-add.
        existing = set()
        for task in self.tasks:
            try:
                existing.add(normalize_scribd_url(task.url)[1])
            except DownloadError:
                continue
        added = 0
        shared = self._shared_folder_text()
        for url in links:
            document_id = normalize_scribd_url(url)[1]
            if document_id in existing:
                self._append_log_key(
                    "gui.skipped_duplicate", tag="muted", url=url
                )
                continue
            task = self.queue_state.add(url)
            existing.add(document_id)
            iid = str(task.id)
            self.tree.insert(
                "",
                "end",
                iid=iid,
                values=(
                    task.id,
                    task.url,
                    shared,
                    t("gui.default_name_label"),
                    t("gui.queued"),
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
            if added == 1:
                self._append_log_key("gui.added_one")
            else:
                self._append_log_key("gui.added_many", count=added)
            count = len(self.tasks)
            self._set_status_key("gui.queue_count_status", count=count)
            if hasattr(self, "workspace_view"):
                self.root.after_idle(self._show_queue)
        return added

    def _add_links_clicked(self) -> None:
        if self.busy or self._pdf_operation_busy:
            return
        if not self.links_text.get("1.0", "end").strip():
            messagebox.showinfo(
                APP_NAME,
                t("gui.links_empty"),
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
        if self.busy or self._pdf_operation_busy:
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
        if task.status == "Done" and task.result_path:
            if task.result_path.is_file():
                try:
                    _open_path(task.result_path)
                except Exception as exc:
                    messagebox.showerror(
                        APP_NAME,
                        t("gui.open_pdf_error", error=exc),
                        parent=self.root,
                    )
            else:
                self._show_missing_pdf(task.result_path)
        else:
            self.tree.selection_set(iid)
            self.tree.focus(iid)
            self._set_selected_folder()
        return "break"

    def _on_tree_right_click(self, event):
        iid = self.tree.identify_row(event.y)
        if not iid:
            return "break"
        if iid not in self.tree.selection():
            self.tree.selection_set(iid)
        self.tree.focus(iid)
        self._update_queue_controls()
        menu = self._populate_tree_menu()
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            try:
                menu.grab_release()
            except tk.TclError:
                pass
        return "break"

    def _populate_tree_menu(self) -> tk.Menu:
        menu = self.tree_menu
        menu.delete(0, "end")
        selected = self._selected_tasks()
        editable = self._editable_selected_tasks()
        runnable = [task for task in editable if task.status in RUNNABLE_STATUSES]
        idle = not self.busy and not self._pdf_operation_busy
        if self.busy:
            cancellable = [
                task
                for task in selected
                if task.id in self.item_cancel_events
                and task.status in ("Pending", "Running")
                and not self.cancel_event.is_set()
            ]
            cancel_label = (
                t("gui.cancel_this_document")
                if len(selected) == 1
                else t("gui.cancel_selected")
            )
            menu.add_command(
                label=cancel_label,
                command=self._cancel_selected_downloads,
                state="normal" if cancellable else "disabled",
            )
            menu.add_separator()
        download_label = (
            t("gui.download_this_document")
            if len(selected) == 1
            else t("gui.download_selected")
        )
        menu.add_command(
            label=download_label,
            command=self.start_selected_download,
            state="normal" if idle and runnable else "disabled",
        )
        menu.add_separator()
        menu.add_command(
            label=t("gui.set_folder"),
            command=self._set_selected_folder,
            state="normal" if idle and editable else "disabled",
        )
        menu.add_command(
            label=t("gui.use_shared"),
            command=self._use_shared_folder,
            state=(
                "normal"
                if idle and any(task.custom_dir for task in editable)
                else "disabled"
            ),
        )
        menu.add_command(
            label=t("gui.set_name"),
            command=self._set_selected_name,
            state="normal" if idle and editable else "disabled",
        )
        menu.add_command(
            label=t("gui.default_name"),
            command=self._default_selected_name,
            state=(
                "normal"
                if idle and any(task.custom_name for task in editable)
                else "disabled"
            ),
        )
        menu.add_separator()
        menu.add_command(
            label=t("gui.remove"),
            command=self._remove_selected,
            state="normal" if idle and selected else "disabled",
        )
        menu.add_separator()
        retryable = any(
            task.status in ("Failed", "Cancelled") for task in self.tasks
        )
        has_done = any(task.status == "Done" for task in self.tasks)
        menu.add_command(
            label=t("gui.retry_failed"),
            command=self._retry_failed,
            state="normal" if idle and retryable else "disabled",
        )
        menu.add_command(
            label=t("gui.remove_finished"),
            command=self._remove_finished,
            state="normal" if idle and has_done else "disabled",
        )
        done_pdfs = self._selected_done_pdfs()
        menu.add_separator()
        menu.add_command(
            label=t("gui.export_pages"),
            command=self._export_pages,
            state="normal" if idle and len(done_pdfs) == 1 else "disabled",
        )
        menu.add_command(
            label=t("gui.merge_selected"),
            command=self._merge_selected,
            state="normal" if idle and len(done_pdfs) >= 2 else "disabled",
        )
        return menu

    def _cancel_selected_downloads(self) -> None:
        if not self.busy or self.cancel_event.is_set():
            return
        targets = [
            task
            for task in self._selected_tasks()
            if task.id in self.item_cancel_events
            and task.status in ("Pending", "Running")
        ]
        if not targets:
            return
        for task in targets:
            event = self.item_cancel_events.get(task.id)
            if event is not None:
                event.set()
            task.status = "Cancelled"
            task.message = "Cancelled"
            task.error = None
            self._refresh_task_row(task)
            self._append_log_key(
                "gui.cancelled_log", tag="muted", id=task.id
            )
        self._update_queue_controls()
        self._update_footer_buttons()

    def _set_selected_folder(self) -> None:
        if self.busy or self._pdf_operation_busy:
            return
        selected = self._editable_selected_tasks()
        if not selected:
            return
        initial = selected[0].custom_dir or self._shared_folder_text()
        folder = filedialog.askdirectory(
            parent=self.root,
            initialdir=initial,
            title=(
                t("gui.folder_title_many")
                if len(selected) > 1
                else t("gui.folder_title_one")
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
            self._append_log_key(
                "gui.folder_follow_shared",
                tag="muted",
                count=count,
                folder=self._shared_folder_text(),
            )
        else:
            self._append_log_key(
                "gui.folder_set", tag="muted", count=count, folder=folder
            )
        self._update_queue_controls()

    def _use_shared_folder(self) -> None:
        if self.busy or self._pdf_operation_busy:
            return
        selected = [
            task for task in self._editable_selected_tasks() if task.custom_dir
        ]
        for task in selected:
            task.custom_dir = None
            self._refresh_task_row(task)
        if selected:
            self._append_log_key(
                "gui.folder_follow_shared",
                tag="muted",
                count=len(selected),
                folder=self._shared_folder_text(),
            )
        self._update_queue_controls()

    def _set_selected_name(self) -> None:
        if self.busy or self._pdf_operation_busy:
            return
        selected = self._editable_selected_tasks()
        if not selected:
            return
        if len(selected) == 1:
            initial = selected[0].custom_name or ""
            prompt = t("gui.name_prompt_one", id=selected[0].id)
        else:
            initial = ""
            prompt = t("gui.name_prompt_many", count=len(selected))
        entered = simpledialog.askstring(
            t("gui.name_dialog_title"),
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
                t("gui.name_invalid"),
                parent=self.root,
            )
            return

        for task in selected:
            task.custom_name = cleaned
            self._refresh_task_row(task)
        if len(selected) == 1:
            self._append_log_key(
                "gui.name_set_one", id=selected[0].id, name=cleaned
            )
        else:
            self._append_log_key(
                "gui.name_set_many", count=len(selected), name=cleaned
            )
        self._update_queue_controls()

    def _default_selected_name(self) -> None:
        if self.busy or self._pdf_operation_busy:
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
            self._append_log_key(
                "gui.name_reset_one", tag="muted", id=custom[0].id
            )
        else:
            self._append_log_key(
                "gui.name_reset_many", tag="muted", count=len(custom)
            )
        self._update_queue_controls()

    def _remove_selected(self) -> None:
        if self.busy or self._pdf_operation_busy:
            return
        selected = self._selected_tasks()
        if not selected:
            return
        self.queue_state.remove(task.id for task in selected)
        for task in selected:
            if self.tree.exists(str(task.id)):
                self.tree.delete(str(task.id))
        self._update_queue_controls()
        self._update_footer_buttons()
        self._append_log_key(
            "gui.removed_items", tag="muted", count=len(selected)
        )

    def _clear_tasks(self) -> None:
        if self.busy or self._pdf_operation_busy:
            return
        count = len(self.tasks)
        if not count:
            return
        self.queue_state.clear()
        for iid in self.tree.get_children():
            self.tree.delete(iid)
        self._update_queue_controls()
        self._update_footer_buttons()
        self._append_log_key("gui.cleared_items", tag="muted", count=count)
        self._set_status_key("gui.queue_cleared")

    def _retry_failed(self) -> None:
        if self.busy or self._pdf_operation_busy:
            return
        targets = [
            task
            for task in self.tasks
            if task.status in ("Failed", "Cancelled")
        ]
        if not targets:
            messagebox.showinfo(
                APP_NAME,
                t("gui.no_failed_info"),
                parent=self.root,
            )
            return
        self._start_tasks(targets)

    def _remove_finished(self) -> None:
        if self.busy or self._pdf_operation_busy:
            return
        done = [task for task in self.tasks if task.status == "Done"]
        if not done:
            return
        self.queue_state.remove(task.id for task in done)
        for task in done:
            if self.tree.exists(str(task.id)):
                self.tree.delete(str(task.id))
        if not any(task.status == "Done" for task in self.tasks):
            self.last_pdf = None
        self._update_queue_controls()
        self._update_footer_buttons()
        self._append_log_key(
            "gui.removed_finished_log", tag="muted", count=len(done)
        )
        if not self.tasks:
            self._set_status_key("gui.queue_cleared")

    def _copy_log(self) -> None:
        text = self.log_text.get("1.0", "end").strip()
        if not text:
            return
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.root.update_idletasks()
        except tk.TclError as exc:
            messagebox.showerror(
                APP_NAME,
                t("gui.log_copy_error", error=exc),
                parent=self.root,
            )
            return
        self._append_log_key("gui.log_copied", tag="muted")

    def _save_log(self) -> None:
        text = self.log_text.get("1.0", "end").strip()
        if not text:
            return
        initial_dir = self._shared_folder_text()
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title=t("gui.save_log_title"),
            initialdir=initial_dir,
            initialfile="scribd-downloader-log.txt",
            defaultextension=".txt",
            filetypes=[
                (t("gui.filetype_text"), "*.txt"),
                (t("gui.filetype_all"), "*.*"),
            ],
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text + "\n")
        except OSError as exc:
            messagebox.showerror(
                APP_NAME,
                t("gui.log_save_error", path=path, error=exc),
                parent=self.root,
            )
            return
        self._append_log_key("gui.log_saved", tag="muted", path=path)

    def _update_queue_controls(self) -> None:
        if not hasattr(self, "tree"):
            return
        total = len(self.tasks)
        finished = sum(1 for task in self.tasks if task.status == "Done")
        if total and finished:
            text = t("gui.queue_title_done", total=total, finished=finished)
        else:
            text = t("gui.queue_title", total=total)
        self.queue_label.configure(text=text)

        selected = self._selected_tasks()
        editable = [t for t in selected if t.status != "Done"]
        runnable = [t for t in editable if t.status in RUNNABLE_STATUSES]
        has_selection = bool(selected)
        has_editable = bool(editable)
        has_runnable = bool(runnable)
        has_custom = any(t.custom_dir for t in editable)
        has_custom_name = any(t.custom_name for t in editable)

        def set_enabled(widget, enabled: bool) -> None:
            if enabled:
                widget.state(["!disabled"])
            else:
                widget.state(["disabled"])

        idle = not self.busy and not self._pdf_operation_busy
        retryable = any(
            task.status in ("Failed", "Cancelled") for task in self.tasks
        )
        has_done = any(task.status == "Done" for task in self.tasks)
        self.download_btn.configure(state="normal" if idle else "disabled")
        set_enabled(self.add_btn, idle)
        set_enabled(self.paste_btn, idle)
        set_enabled(self.load_links_btn, idle)
        set_enabled(self.browse_btn, idle)
        set_enabled(self.download_selected_btn, idle and has_runnable)
        set_enabled(self.set_folder_btn, idle and has_editable)
        set_enabled(self.use_shared_btn, idle and has_custom)
        set_enabled(self.set_name_btn, idle and has_editable)
        set_enabled(self.default_name_btn, idle and has_custom_name)
        set_enabled(self.remove_btn, idle and has_selection)
        set_enabled(self.clear_btn, idle and total > 0)
        set_enabled(self.retry_failed_btn, idle and retryable)
        set_enabled(self.remove_finished_btn, idle and has_done)
        has_log = bool(self._log_entries)
        set_enabled(self.copy_log_btn, has_log)
        set_enabled(self.save_log_btn, has_log)
        self._update_footer_buttons()

    def _first_missing_selected_pdf(self) -> Path | None:
        for task in self._selected_tasks():
            path = task.result_path
            if task.status == "Done" and path is not None and not path.is_file():
                return path
        return None

    def _show_missing_pdf(self, path: Path) -> None:
        messagebox.showerror(
            APP_NAME,
            t("gui.pdf_missing", path=path),
            parent=self.root,
        )
        self._update_footer_buttons()

    def _selected_done_pdfs(self) -> list[Path]:
        paths: list[Path] = []
        seen: set[str] = set()
        for task in self._selected_tasks():
            path = task.result_path
            if (
                task.status != "Done"
                or path is None
                or not path.is_file()
            ):
                continue
            key = os.path.normcase(str(path))
            if key in seen:
                continue
            seen.add(key)
            paths.append(path)
        return paths

    def _update_footer_buttons(self) -> None:
        if not hasattr(self, "open_pdf_btn"):
            return
        selected = self._selected_tasks()
        if selected:
            has_pdf = any(
                task.status == "Done" and task.result_path is not None
                for task in selected
            )
        else:
            has_pdf = bool(self.last_pdf and self.last_pdf.is_file())
            if not has_pdf:
                self.last_pdf = None
                for task in reversed(self.tasks):
                    if (
                        task.status == "Done"
                        and task.result_path
                        and task.result_path.is_file()
                    ):
                        self.last_pdf = task.result_path
                        has_pdf = True
                        break
        if has_pdf:
            self.open_pdf_btn.state(["!disabled"])
        else:
            self.open_pdf_btn.state(["disabled"])
        if hasattr(self, "merge_btn"):
            if (
                not self.busy
                and not self._pdf_operation_busy
                and len(self._selected_done_pdfs()) >= 2
            ):
                self.merge_btn.state(["!disabled"])
            else:
                self.merge_btn.state(["disabled"])

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        if busy:
            self.shared_entry.state(["disabled"])
            self.cancel_btn.state(["!disabled"])
            self.pause_btn.state(["!disabled"])
            self.pause_btn.configure(text=t("gui.pause"))
            self.links_text.configure(state="disabled")
        else:
            self.shared_entry.state(["!disabled"])
            self.cancel_btn.state(["disabled"])
            self.pause_btn.state(["disabled"])
            self.pause_btn.configure(text=t("gui.pause"))
            self.paused = False
            self.pause_event.clear()
            self.links_text.configure(state="normal")
        self._style_links_text()
        self._style_download_button()
        self._update_queue_controls()

    # ----------------------------------------------------------- download
    def start_download(self) -> None:
        if self.busy or self._pdf_operation_busy:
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
                    t("gui.all_done_info"),
                    parent=self.root,
                )
            else:
                messagebox.showinfo(
                    APP_NAME,
                    t("gui.need_link_info"),
                    parent=self.root,
                )
                self.links_text.focus_set()
            return
        self._start_tasks(runnable)

    def start_selected_download(self) -> None:
        if self.busy or self._pdf_operation_busy:
            return
        selected_ids = {task.id for task in self._selected_tasks()}
        runnable = [
            task
            for task in self.tasks
            if task.id in selected_ids and task.status in RUNNABLE_STATUSES
        ]
        if not runnable:
            messagebox.showinfo(
                APP_NAME,
                t("gui.no_runnable_selected"),
                parent=self.root,
            )
            return
        self._start_tasks(runnable)

    def _start_tasks(self, runnable: list[QueueTask]) -> None:
        if self.busy or self._pdf_operation_busy:
            return
        shared_text = self._shared_folder_text()
        shared_dir = Path(shared_text).expanduser()
        if any(not task.custom_dir for task in runnable):
            try:
                shared_dir.mkdir(parents=True, exist_ok=True)
                shared_dir = shared_dir.resolve()
            except OSError as exc:
                messagebox.showerror(
                    APP_NAME,
                    t("gui.shared_folder_error", path=shared_dir, error=exc),
                    parent=self.root,
                )
                return
            if not shared_dir.is_dir():
                messagebox.showerror(
                    APP_NAME,
                    t("gui.shared_not_folder", path=shared_dir),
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
                        t(
                            "gui.custom_folder_error",
                            id=task.id,
                            path=custom,
                            error=exc,
                        ),
                        parent=self.root,
                    )
                    return
                if not custom.is_dir():
                    messagebox.showerror(
                        APP_NAME,
                        t("gui.custom_not_folder", id=task.id, path=custom),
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
        self.pause_event = threading.Event()
        self.paused = False
        self._run_id += 1
        run_id = self._run_id
        self.run_task_ids = [t.id for t in runnable]
        self.item_cancel_events = {
            t.id: threading.Event() for t in runnable
        }
        items = [
            (t.id, t.url, t.custom_dir, t.custom_name) for t in runnable
        ]

        self._set_busy(True)
        self._clear_log()
        count = len(runnable)
        options = self._advanced_options()
        parallel = options.max_parallel
        self.run_parallel = parallel
        self._set_progress(0.0, t("gui.preparing", count=count))
        self._set_status_key("gui.preparing", count=count)
        self._append_log_key(
            "gui.starting_log",
            count=count,
            folder=shared_dir,
            parallel=parallel,
        )
        worker = threading.Thread(
            target=self._worker,
            args=(
                items,
                str(shared_dir),
                options,
                self.cancel_event,
                self.pause_event,
                dict(self.item_cancel_events),
                run_id,
            ),
            daemon=True,
        )
        self.worker = worker
        worker.start()

    def cancel_download(self) -> None:
        if not self.busy:
            return
        self.cancel_event.set()
        self.paused = False
        self.pause_event.clear()
        self.cancel_btn.state(["disabled"])
        self.pause_btn.state(["disabled"])
        self.pause_btn.configure(text=t("gui.pause"))
        self._set_status_key("gui.cancelling")
        self._append_log_key("gui.cancelling_log", tag="muted")

    def toggle_pause(self) -> None:
        if not self.busy or self.cancel_event.is_set():
            return
        if not self.paused:
            self.paused = True
            self.pause_event.set()
            self.pause_btn.configure(text=t("gui.resume"))
            self._set_status_key("gui.paused_status")
            self._append_log_key("gui.paused_log", tag="muted")
        else:
            self.paused = False
            self.pause_event.clear()
            self.pause_btn.configure(text=t("gui.pause"))
            self._set_status_key(
                "gui.downloading_status",
                count=len(self.run_task_ids),
                parallel=self.run_parallel,
            )
            self._append_log_key("gui.resumed_log", tag="muted")

    def _worker(
        self,
        items: list[tuple[int, str, str | None, str | None]],
        shared_folder: str,
        options: DownloadOptions,
        cancel: threading.Event,
        pause: threading.Event,
        item_events: dict[int, threading.Event],
        run_id: int,
    ) -> None:
        index_to_task = {
            i: tid
            for i, (tid, _url, _custom, _name) in enumerate(items, 1)
        }
        item_cancel_events = {
            i: item_events[tid]
            for i, (tid, _url, _custom, _name) in enumerate(items, 1)
            if tid in item_events
        }
        jobs = [
            DownloadJob(url, custom, name)
            for _tid, url, custom, name in items
        ]

        def item_progress(index: int, percent: float, message: str) -> None:
            self.queue.put(
                ItemProgressEvent(
                    run_id=run_id,
                    task_id=index_to_task[index],
                    percent=float(percent),
                    message=str(message),
                )
            )

        def item_status(index: int, message: str) -> None:
            self.queue.put(
                ItemStatusEvent(
                    run_id=run_id,
                    task_id=index_to_task[index],
                    message=str(message),
                )
            )

        def log(index: int, message: str) -> None:
            self.queue.put(
                LogEvent(
                    run_id=run_id,
                    message=f"[{index_to_task[index]}] {message}",
                )
            )

        def progress(index: int, total: int, overall: float, message: str) -> None:
            self.queue.put(
                BatchProgressEvent(
                    run_id=run_id,
                    overall=float(overall),
                    index=int(index),
                    total=int(total),
                    message=str(message),
                )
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
                pause_event=pause,
                item_cancel_events=item_cancel_events,
            )
            self.queue.put(BatchDoneEvent(run_id=run_id, summary=summary))
        except CancelledError:
            self.queue.put(BatchCancelledEvent(run_id=run_id))
        except DownloadError as exc:
            self.queue.put(
                BatchErrorEvent(run_id=run_id, message=str(exc), details=None)
            )
        except Exception as exc:  # unexpected bug / environment error
            self.queue.put(
                BatchErrorEvent(
                    run_id=run_id,
                    message=t("gui.worker_unexpected", error=exc),
                    details=traceback.format_exc(),
                )
            )

    def _poll_queue(self) -> None:
        terminal_event_types = (
            BatchDoneEvent,
            BatchCancelledEvent,
            BatchErrorEvent,
        )
        try:
            while True:
                try:
                    event = self.queue.get_nowait()
                except queue.Empty:
                    break
                terminal = False
                pdf_terminal = False
                try:
                    if isinstance(event, BatchEvent):
                        if event.run_id != self._run_id:
                            continue
                        terminal = isinstance(event, terminal_event_types)
                        if terminal:
                            run_ids = list(self.run_task_ids)
                        if isinstance(event, ItemProgressEvent):
                            self._handle_item_progress(
                                event.task_id, event.percent, event.message
                            )
                        elif isinstance(event, ItemStatusEvent):
                            self._handle_item_status(event.task_id, event.message)
                        elif isinstance(event, LogEvent):
                            self._append_log(event.message)
                        elif isinstance(event, BatchProgressEvent):
                            self._handle_batch_progress(event.overall)
                        elif isinstance(event, BatchDoneEvent):
                            self._handle_batch_done(event.summary)
                        elif isinstance(event, BatchCancelledEvent):
                            self._handle_batch_cancelled()
                        elif isinstance(event, BatchErrorEvent):
                            self._handle_batch_error(event.message, event.details)
                    elif isinstance(event, PdfOperationEvent):
                        pdf_terminal = True
                        if isinstance(event, PdfOperationDoneEvent):
                            self._handle_pdf_operation_done(
                                event.operation_id,
                                event.operation,
                                event.result,
                                event.context,
                            )
                        elif isinstance(event, PdfOperationErrorEvent):
                            self._handle_pdf_operation_error(
                                event.operation_id,
                                event.operation,
                                event.message,
                                event.details,
                            )
                except Exception as exc:
                    try:
                        self._append_log_key(
                            "gui.worker_unexpected", tag="error", error=exc
                        )
                        self._append_log(traceback.format_exc(), "muted")
                    except Exception:
                        pass
                    if terminal:
                        self._recover_failed_terminal_event(exc, run_ids)
                    elif pdf_terminal and self._pdf_operation_busy:
                        self._pdf_operation_busy = False
                        self._update_queue_controls()
                        self._update_footer_buttons()
                finally:
                    if terminal or pdf_terminal:
                        self._finish_pending_close()
        finally:
            self._poll_after_id = None
            try:
                if self.root.winfo_exists():
                    self._poll_after_id = self.root.after(80, self._poll_queue)
            except (tk.TclError, AttributeError):
                pass

    def _recover_failed_terminal_event(self, error: Exception, run_ids: list[int]) -> None:
        """Consume a broken terminal event without leaving the UI busy."""
        message = t("gui.worker_unexpected", error=error)
        self._finalize_running_tasks()
        self._set_busy(False)
        for task_id in run_ids:
            task = self.task_by_id.get(task_id)
            if task is not None and task.status not in ("Done", "Failed", "Cancelled"):
                task.status = "Failed"
                task.message = "Failed"
                task.error = message
                self._refresh_task_row(task)
        self._set_status_text(message)
        self._update_queue_controls()
        self._update_footer_buttons()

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
        if self.busy and not self.paused and not self.cancel_event.is_set():
            self._set_status_key(
                "gui.downloading_status",
                count=len(self.run_task_ids),
                parallel=self.run_parallel,
            )

    def _finalize_running_tasks(self) -> None:
        self.run_task_ids = []
        self.item_cancel_events = {}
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
                self._append_log_key(
                    "gui.saved_log",
                    tag="success",
                    id=task.id,
                    path=path,
                    pages=task.page_count,
                    size=task.size_mb,
                    elapsed=item.result.elapsed,
                )
            elif item.cancelled:
                already_cancelled = task.status == "Cancelled"
                task.status = "Cancelled"
                task.message = "Cancelled"
                task.error = None
                self._refresh_task_row(task)
                if not already_cancelled:
                    self._append_log_key(
                        "gui.cancelled_log", tag="muted", id=task.id
                    )
            else:
                task.status = "Failed"
                task.message = "Failed"
                task.error = item.error or t("gui.unknown_error")
                self._refresh_task_row(task)
                err_text = task.error.strip()
                self._append_log_key(
                    "gui.failed_log", tag="error", id=task.id, error=err_text
                )

        succeeded = len(summary.succeeded)
        failed = len(summary.failed)
        cancelled = len(summary.cancelled_items)
        total_run = len(run_ids)

        self._update_queue_controls()
        self._update_footer_buttons()

        if summary.cancelled:
            if succeeded:
                self._status_spec = lambda: t(
                    "gui.cancelled_status_note",
                    saved=succeeded,
                    total=total_run,
                )
            else:
                self._status_spec = lambda: t("gui.cancelled_status")
            self.status_label.configure(text=self._status_spec())
            self._append_log_key(
                "gui.cancelled_summary_log",
                tag="muted",
                saved=succeeded,
                cancelled=cancelled,
                failed=failed,
            )
            self._finish_pending_close()
            return

        self.progress["value"] = 100.0
        self.percent_label.configure(text="100%")

        def finished_text() -> str:
            text = t("gui.finished_status", saved=succeeded, total=total_run)
            if failed:
                text += t("gui.finished_failed_part", failed=failed)
            if cancelled:
                text += t("gui.finished_cancelled_part", cancelled=cancelled)
            return text

        self._status_spec = finished_text
        summary_text = finished_text()
        self.status_label.configure(text=summary_text)
        self._append_log_factory(
            lambda: finished_text() + ".",
            tag="error" if failed else ("muted" if cancelled else "success"),
        )

        try:
            if failed:
                lines = []
                for task in run_tasks:
                    if task.status == "Failed":
                        first_line = (
                            (task.error or t("gui.unknown_error"))
                            .strip()
                            .splitlines()[0]
                        )
                        lines.append(f"#{task.id}: {first_line}")
                detail = "\n".join(lines[:6])
                if len(lines) > 6:
                    detail += t("gui.more_failures", count=len(lines) - 6)
                messagebox.showwarning(
                    t("gui.failed_dialog_title"),
                    t(
                        "gui.failed_dialog_body",
                        saved=succeeded,
                        failed=failed,
                        detail=detail,
                    ),
                    parent=self.root,
                )
            else:
                saved_tasks = [t for t in run_tasks if t.status == "Done"]
                if len(saved_tasks) == 1:
                    task = saved_tasks[0]
                    messagebox.showinfo(
                        t("gui.download_complete_title"),
                        t(
                            "gui.download_complete_body",
                            path=task.result_path,
                            pages=task.page_count,
                            size=task.size_mb,
                        ),
                        parent=self.root,
                    )
                elif saved_tasks:
                    listed = "\n".join(
                        str(t.result_path) for t in saved_tasks[:8]
                    )
                    if len(saved_tasks) > 8:
                        listed += t(
                            "gui.more_files", count=len(saved_tasks) - 8
                        )
                    messagebox.showinfo(
                        t("gui.downloads_complete_title"),
                        t(
                            "gui.downloads_complete_body",
                            count=len(saved_tasks),
                            listed=listed,
                        ),
                        parent=self.root,
                    )
        finally:
            self._after_batch_complete(run_tasks)
        self._finish_pending_close()

    def _play_completion_alert(self) -> None:
        try:
            if sys.platform.startswith("win"):
                try:
                    import winsound

                    winsound.MessageBeep(winsound.MB_ICONASTERISK)
                except Exception:
                    self.root.bell()
                self._flash_taskbar()
            else:
                self.root.bell()
        except Exception:
            pass

    def _flash_taskbar(self) -> None:
        if not sys.platform.startswith("win"):
            return
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            hwnd = user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()

            class FLASHWINFO(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.UINT),
                    ("hwnd", wintypes.HWND),
                    ("dwFlags", wintypes.DWORD),
                    ("uCount", wintypes.UINT),
                    ("dwTimeout", wintypes.DWORD),
                ]

            info = FLASHWINFO(
                ctypes.sizeof(FLASHWINFO),
                hwnd,
                0x00000003 | 0x0000000C,  # FLASHW_ALL | FLASHW_TIMERNOFG
                5,
                0,
            )
            user32.FlashWindowEx(ctypes.byref(info))
        except Exception:
            pass

    def _after_batch_complete(self, run_tasks: list[QueueTask]) -> None:
        if self.notify_finished_var.get():
            self._play_completion_alert()
        if not self.open_when_finished_var.get():
            return
        folder: Path | None = None
        for task in reversed(run_tasks):
            if (
                task.status == "Done"
                and task.result_path
                and task.result_path.parent.is_dir()
            ):
                folder = task.result_path.parent
                break
        if folder is None:
            folder = Path(self._shared_folder_text()).expanduser()
        try:
            folder.mkdir(parents=True, exist_ok=True)
            _open_path(folder)
        except Exception as exc:
            self._append_log_key(
                "gui.open_folder_error", tag="error", error=exc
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
        self._append_log_key("gui.cancel_no_partial_log", tag="error")
        self._set_status_key("gui.cancelled_status")
        self._update_queue_controls()
        self._update_footer_buttons()
        self._finish_pending_close()

    def _handle_batch_error(self, message: str, details: str | None) -> None:
        run_ids = list(self.run_task_ids)
        self._finalize_running_tasks()
        for task_id in run_ids:
            task = self.task_by_id.get(task_id)
            if task is not None and task.status not in (
                "Done",
                "Failed",
                "Cancelled",
            ):
                task.status = "Failed"
                task.message = "Failed"
                task.error = message
                self._refresh_task_row(task)
        self._set_busy(False)
        self._set_status_key("gui.download_failed_status")
        self._append_log_key("gui.error_log", tag="error", error=message)
        if details:
            self._append_log(details.strip(), "muted")
        self._update_queue_controls()
        self._update_footer_buttons()
        messagebox.showerror(
            t("gui.download_failed_status"), message, parent=self.root
        )
        self._finish_pending_close()

    def _start_pdf_operation(self, operation: str, function, context: dict) -> None:
        if self.busy or self._pdf_operation_busy:
            return
        self._pdf_operation_busy = True
        self._pdf_operation_id += 1
        operation_id = self._pdf_operation_id
        self._set_status_key(
            "gui.merging_status"
            if operation == "merge"
            else "gui.exporting_pages_status"
        )
        self._update_queue_controls()

        def run() -> None:
            try:
                result = function()
            except DownloadError as exc:
                self.queue.put(
                    PdfOperationErrorEvent(
                        operation_id=operation_id,
                        operation=operation,
                        message=str(exc),
                        details=None,
                    )
                )
            except Exception as exc:
                key = "gui.merge_error" if operation == "merge" else "gui.pages_error"
                self.queue.put(
                    PdfOperationErrorEvent(
                        operation_id=operation_id,
                        operation=operation,
                        message=t(key, error=exc),
                        details=traceback.format_exc(),
                    )
                )
            else:
                self.queue.put(
                    PdfOperationDoneEvent(
                        operation_id=operation_id,
                        operation=operation,
                        result=result,
                        context=context,
                    )
                )

        threading.Thread(target=run, daemon=True).start()

    def _handle_pdf_operation_done(
        self,
        operation_id: int,
        operation: str,
        result: Path,
        context: dict,
    ) -> None:
        if operation_id != self._pdf_operation_id or not self._pdf_operation_busy:
            return
        self._pdf_operation_busy = False
        result = Path(result)
        self._update_queue_controls()
        if operation == "merge":
            self._append_log_key(
                "gui.merged_log",
                tag="muted",
                count=context["count"],
                path=result,
            )
            self._set_status_key("gui.merged_title")
            messagebox.showinfo(
                t("gui.merged_title"),
                t("gui.merged_body", path=result),
                parent=self.root,
            )
        else:
            self._append_log_key(
                "gui.pages_exported_log",
                tag="muted",
                spec=context["spec"],
                path=result,
            )
            self._set_status_key("gui.pages_exported_title")
            messagebox.showinfo(
                t("gui.pages_exported_title"),
                t("gui.pages_exported_body", path=result),
                parent=self.root,
            )

    def _handle_pdf_operation_error(
        self,
        operation_id: int,
        operation: str,
        message: str,
        details: str | None,
    ) -> None:
        if operation_id != self._pdf_operation_id or not self._pdf_operation_busy:
            return
        self._pdf_operation_busy = False
        self._update_queue_controls()
        self._append_log(message, "error")
        if details:
            self._append_log(details.strip(), "muted")
        self._set_status_text(message)
        messagebox.showerror(APP_NAME, message, parent=self.root)

    def _merge_selected(self) -> None:
        if self.busy or self._pdf_operation_busy:
            return
        missing = self._first_missing_selected_pdf()
        if missing is not None:
            self._show_missing_pdf(missing)
            return
        paths = self._selected_done_pdfs()
        if len(paths) < 2:
            messagebox.showwarning(
                APP_NAME,
                t("gui.merge_need_two"),
                parent=self.root,
            )
            return
        chosen = filedialog.asksaveasfilename(
            parent=self.root,
            title=t("gui.merge_selected"),
            initialdir=str(paths[0].parent),
            initialfile=t("gui.merge_default_name"),
            defaultextension=".pdf",
            filetypes=[
                (t("gui.filetype_pdf"), "*.pdf"),
                (t("gui.filetype_all"), "*.*"),
            ],
        )
        if not chosen:
            return
        self._start_pdf_operation(
            "merge",
            lambda: merge_pdfs(paths, chosen),
            {"count": len(paths)},
        )

    def _export_pages(self) -> None:
        if self.busy or self._pdf_operation_busy:
            return
        missing = self._first_missing_selected_pdf()
        if missing is not None:
            self._show_missing_pdf(missing)
            return
        paths = self._selected_done_pdfs()
        if len(paths) != 1:
            return
        source = paths[0]
        spec = simpledialog.askstring(
            t("gui.pages_dialog_title"),
            t("gui.pages_prompt"),
            initialvalue="1-",
            parent=self.root,
        )
        if spec is None or not spec.strip():
            return
        spec = spec.strip()
        chosen = filedialog.asksaveasfilename(
            parent=self.root,
            title=t("gui.export_pages"),
            initialdir=str(source.parent),
            initialfile=t("pages.export_name", stem=source.stem),
            defaultextension=".pdf",
            filetypes=[
                (t("gui.filetype_pdf"), "*.pdf"),
                (t("gui.filetype_all"), "*.*"),
            ],
        )
        if not chosen:
            return
        self._start_pdf_operation(
            "pages",
            lambda: extract_pdf_pages(source, chosen, spec),
            {"spec": spec},
        )

    # ------------------------------------------------------------- footer
    def _open_pdf(self) -> None:
        target: Path | None = None
        selected = self._selected_tasks()
        if selected:
            target = next(
                (
                    task.result_path
                    for task in selected
                    if task.status == "Done" and task.result_path is not None
                ),
                None,
            )
        else:
            target = self.last_pdf
        if target is not None:
            if not target.is_file():
                self._show_missing_pdf(target)
                return
            try:
                _open_path(target)
            except Exception as exc:
                messagebox.showerror(
                    APP_NAME,
                    t("gui.open_pdf_error", error=exc),
                    parent=self.root,
                )

    def _open_folder(self) -> None:
        target_file: Path | None = None
        folder: Path | None = None
        selected = self._selected_tasks()
        if selected:
            task = selected[0]
            if task.status == "Done" and task.result_path:
                folder = task.result_path.parent
                if task.result_path.is_file():
                    target_file = task.result_path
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
                APP_NAME,
                t("gui.open_folder_error", error=exc),
                parent=self.root,
            )

    def _collect_settings(self) -> dict:
        try:
            width = int(self.root.winfo_width())
            height = int(self.root.winfo_height())
        except tk.TclError:
            width, height = DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT
        if width < 200 or height < 200:
            width, height = DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT
        queue_items = self.queue_state.to_records()
        return {
            "version": 1,
            "language": self.language,
            "theme": self.theme_name,
            "shared_folder": self._shared_folder_text(),
            "window": {"width": width, "height": height},
            "next_task_id": self._next_task_id,
            "queue": queue_items,
            "notify_finished": bool(self.notify_finished_var.get()),
            "open_when_finished": bool(self.open_when_finished_var.get()),
            "advanced": {
                "parallel": _clamp_int(
                    self.parallel_var.get(),
                    MAX_PARALLEL_DOWNLOADS,
                    1,
                    MAX_PARALLEL_LIMIT,
                ),
                "workers": _clamp_int(
                    self.workers_var.get(), DEFAULT_WORKERS, 1, 32
                ),
                "batch_size": _clamp_int(
                    self.batch_size_var.get(), DEFAULT_BATCH_SIZE, 1, 100
                ),
                "browser_path": self.browser_var.get().strip(),
                "keep_temp": bool(self.keep_temp_var.get()),
            },
        }

    def _save_settings(self) -> bool:
        error: str | None = None
        payload = self._collect_settings()
        try:
            try:
                saved = settings_store.save_settings(
                    payload,
                    expected_revision=getattr(self, "_settings_revision", None),
                )
            except settings_store.SettingsConflictError:
                if not messagebox.askyesno(
                    APP_NAME,
                    t("gui.settings_conflict"),
                    parent=self.root,
                ):
                    return False
                saved = settings_store.save_settings(payload)
            if not saved:
                error = t("gui.settings_save_failed")
        except Exception as exc:
            error = str(exc) or exc.__class__.__name__
        if error is None:
            return True
        messagebox.showerror(
            APP_NAME,
            t("gui.settings_save_error", error=error),
            parent=self.root,
        )
        return False

    def _finish_pending_close(self) -> None:
        if (not self._closing or self.busy or self._pdf_operation_busy
                or getattr(self, "_finishing_close", False)):
            return
        self._finishing_close = True
        try:
            if not self._save_settings():
                self._closing = False
                return
            try:
                if self._poll_after_id is not None:
                    self.root.after_cancel(self._poll_after_id)
            except tk.TclError:
                pass
            self._poll_after_id = None
            self._closing = False
            self._destroyed = True
            self.root.destroy()
        finally:
            self._finishing_close = False

    def _on_close(self) -> None:
        if (self._closing or getattr(self, "_confirming_close", False)
                or getattr(self, "_destroyed", False)):
            return
        if self.busy:
            # Tk runs a nested event loop during the modal dialog.
            run_id = self._run_id
            self._confirming_close = True
            try:
                confirmed = messagebox.askyesno(
                    APP_NAME, t("gui.close_confirm"), parent=self.root,
                )
            finally:
                self._confirming_close = False
            if not confirmed or self._closing or run_id != self._run_id:
                return
        self._closing = True
        if self.busy:
            self.cancel_download()
        self._finish_pending_close()


def main() -> None:
    _enable_dpi_awareness()
    root = tk.Tk()
    ScribdDownloaderGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
