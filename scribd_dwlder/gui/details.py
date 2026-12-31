"""A single modeless, keyboard-accessible inspector for a stable queue row."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from ..i18n import t
from ..models import APP_NAME, DownloadError
from . import text_dialog
from .help_context import bind_window_help
from .layout import bind_text_traversal
from .presentation import document_label
from .themes import FONT_FAMILY


class DetailsWindow:
    def __init__(self, app, task):
        self.app = app
        self.task = task
        self.window = window = tk.Toplevel(app.root)
        window.transient(app.root)
        window.protocol("WM_DELETE_WINDOW", self.close)
        window.bind("<Escape>", self.close)
        bind_window_help(window, app._on_help_key, "recovery")
        panel = ttk.Frame(window, padding=12)
        panel.pack(fill="both", expand=True)
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(0, weight=1)
        self.text = tk.Text(
            panel, width=54, height=11, wrap="word", font=(FONT_FAMILY, 10),
            padx=10, pady=8, spacing3=3, takefocus=True,
        )
        self.text.grid(row=0, column=0, sticky="nsew")
        bind_text_traversal(self.text)
        scrollbar = ttk.Scrollbar(panel, command=self.text.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.text.configure(yscrollcommand=scrollbar.set)
        actions = ttk.Frame(panel)
        actions.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        self.buttons = {}
        actions.columnconfigure((0, 1), weight=1)
        for key, command in (
            ("copy_link", lambda: self._copy(task.url)),
            ("copy_path", lambda: self._copy(str(task.result_path)) if task.result_path else None),
            ("reveal", self._reveal),
            ("open_pdf", lambda: app._open_task_pdf(task)),
            ("copy_failure", lambda: self._copy(task.error or "")),
            ("edit_link", self._edit_link),
            ("repair_folder", self._change_folder),
            ("retry_one", self._retry),
            ("locate_pdf", self._locate),
            ("download_again", self._download_again),
            ("close_details", self.close),
        ):
            self.buttons[key] = ttk.Button(actions, command=command)
        self.refresh()
        self.text.focus_set()

    def _copy(self, value):
        try:
            self.window.clipboard_clear()
            self.window.clipboard_append(value)
        except tk.TclError as exc:
            messagebox.showerror(APP_NAME, t("gui.copy_error", error=exc), parent=self.window)

    def _can_repair(self):
        return (self.app.task_by_id.get(self.task.id) is self.task
                and self.task.status == "Failed" and not self.app._closing
                and not (getattr(self.app, "_destination_launch", None) and self.task.id in self.app.run_task_ids)
                and self.task.id not in self.app.item_cancel_events)

    def _edit_link(self):
        if not self._can_repair():
            return
        value = text_dialog.ask_text(
            t("gui.edit_link"), t("gui.repair_prompt"), initialvalue=self.task.url, parent=self.window,
        )
        if value is None or not self._can_repair():
            return
        try:
            self.app.queue_state.correct_failed_link(self.task, value)
        except DownloadError as exc:
            messagebox.showerror(APP_NAME, str(exc), parent=self.window)
            return
        self.app._refresh_task_row(self.task)
        self.app._queue_state_changed()
        self.app._update_queue_controls()

    def _change_folder(self):
        if not self._can_repair():
            return
        folder = filedialog.askdirectory(
            parent=self.window, title=t("gui.folder_title_one"),
            initialdir=self.task.custom_dir or self.app._shared_folder_text(),
        )
        if folder and self._can_repair():
            self.task.progress = 0.0
            self.app._apply_folder([self.task], folder)

    def _retry(self):
        if self._can_repair() and not self.app.busy and not self.app._pdf_operation_busy:
            self.text.focus_set()
            self.app._start_tasks([self.task])

    def _can_recover(self):
        return (self.task.status == "Missing" and self.app.task_by_id.get(self.task.id) is self.task
                and not self.app._closing and not self.app.busy and not self.app._pdf_operation_busy)

    def _locate(self):
        if not self._can_recover():
            return
        path = self.task.result_path
        chosen = filedialog.askopenfilename(
            parent=self.window, title=t("gui.locate_pdf"),
            initialdir=str(path.parent) if path else self.task.custom_dir or self.app._shared_folder_text(),
            initialfile=path.name if path else "", filetypes=[(t("gui.filetype_pdf"), "*.pdf")],
        )
        if chosen and self._can_recover():
            self.text.focus_set()
            self.app._locate_pdf(self.task, Path(chosen))

    def _download_again(self):
        if self._can_recover():
            self.text.focus_set()
            self.app._start_tasks([self.task])

    def _reveal(self):
        path = self.task.result_path
        if path and path.is_file():
            self.app._show_folder(path.parent, path)
        elif path:
            self.app._show_missing_pdf(path)

    def refresh(self):
        task = self.task
        app = self.app
        if app.task_by_id.get(task.id) is not task:
            self.close(return_focus=False)
            return
        self.window.title(f"{t('gui.details')} · #{task.id}")
        palette = app._palette()
        self.text.configure(
            bg=palette["entry_bg"], fg=palette["entry_fg"],
            inactiveselectbackground=palette["tree_select_bg"],
            selectbackground=palette["tree_select_bg"], selectforeground=palette["tree_select_fg"],
        )
        for key, button in self.buttons.items():
            button.configure(text=t("gui." + key))
        path = task.result_path
        failed = task.status == "Failed"
        visible = ["copy_link"]
        if failed:
            visible.extend(("copy_failure", "edit_link", "repair_folder", "retry_one"))
        elif task.status == "Missing":
            if path:
                visible.append("copy_path")
            visible.extend(("locate_pdf", "download_again"))
        elif path:
            visible.extend(("copy_path", "reveal", "open_pdf"))
        visible.append("close_details")
        for key, button in self.buttons.items():
            if key in visible:
                i = visible.index(key)
                button.grid(row=i // 2, column=i % 2, padx=3, pady=3, sticky="ew")
            else:
                button.grid_remove()
        self.buttons["copy_path"].state(["!disabled" if path else "disabled"])
        for key in ("open_pdf", "reveal"):
            self.buttons[key].state(["!disabled" if path and task.status == "Done" else "disabled"])
        for key in ("locate_pdf", "download_again"):
            self.buttons[key].state(["!disabled" if self._can_recover() else "disabled"])
        self.buttons["copy_failure"].state(["!disabled" if task.error else "disabled"])
        for key in ("edit_link", "repair_folder"):
            self.buttons[key].state(["!disabled" if self._can_repair() else "disabled"])
        can_retry = self._can_repair() and not app.busy and not app._pdf_operation_busy
        self.buttons["retry_one"].state(["!disabled" if can_retry else "disabled"])
        name, number = document_label(task)
        directory = str(path.parent) if path else task.custom_dir or app._shared_folder_text()
        stage = app.tree.set(str(task.id), "status")
        progress = app.tree.set(str(task.id), "progress")
        lines = [
            name, f"{t('gui.col_id')} · {number or '—'}", task.url,
            f"{t('gui.col_folder')} · {directory}", f"PDF · {path or '—'}",
            f"{t('gui.col_status')} · {stage}  {progress}",
        ]
        reason = task.error or task.message
        if failed:
            lines.append(t("gui.last_error", reason=task.error or t("gui.unknown_error")))
            lines.append(t("gui.retry_hint"))
        elif task.status == "Missing":
            lines.insert(0, t("gui.locate_hint"))
        elif reason and reason not in (stage, task.status):
            lines.append(reason)
        if path:
            lines.append(t("gui.file_stats", pages=task.page_count, size=task.size_mb))
        content = "\n".join(lines)
        if content != self.text.get("1.0", "end-1c"):
            # Preserve a selected URL or path and the reader's scroll position
            # while the status lines below it change.
            scroll = self.text.yview()[0]
            selection = self.text.tag_ranges("sel")
            selected = self.text.get(*selection) if selection else None
            self.text.configure(state="normal")
            self.text.delete("1.0", "end")
            self.text.insert("1.0", content)
            self.text.configure(state="disabled")
            if selection and self.text.get(*selection) == selected:
                self.text.tag_add("sel", *selection)
            self.text.yview_moveto(scroll)

    def close(self, _event=None, *, return_focus=True):
        self.app.details = None
        self.window.destroy()
        if return_focus:
            self.app.tree.focus_set()
        return "break"
