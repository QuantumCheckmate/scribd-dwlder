"""A single modeless, keyboard-accessible inspector for a stable queue row."""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from ..i18n import t
from ..models import APP_NAME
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
        panel = ttk.Frame(window, padding=12)
        panel.pack(fill="both", expand=True)
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(0, weight=1)
        self.text = tk.Text(
            panel, width=58, height=15, wrap="word", font=(FONT_FAMILY, 10),
            padx=10, pady=8, spacing3=3, takefocus=True,
        )
        self.text.grid(row=0, column=0, sticky="nsew")
        self.text.bind("<Tab>", lambda e: self._focus(self.text.tk_focusNext()))
        self.text.bind("<Shift-Tab>", lambda e: self._focus(self.text.tk_focusPrev()))
        scrollbar = ttk.Scrollbar(panel, command=self.text.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.text.configure(yscrollcommand=scrollbar.set)
        actions = ttk.Frame(panel)
        actions.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        self.buttons = {}
        for i, (key, command) in enumerate((
            ("copy_link", lambda: self._copy(task.url)),
            ("copy_path", lambda: self._copy(str(task.result_path)) if task.result_path else None),
            ("reveal", self._reveal),
            ("open_pdf", lambda: app._open_task_pdf(task)),
            ("close_details", self.close),
        )):
            button = self.buttons[key] = ttk.Button(actions, command=command)
            button.grid(row=i // 3, column=i % 3, padx=3, pady=3, sticky="ew")
            actions.columnconfigure(i % 3, weight=1)
        self.refresh()
        self.text.focus_set()

    @staticmethod
    def _focus(widget):
        widget.focus_set()
        return "break"

    def _copy(self, value):
        try:
            self.window.clipboard_clear()
            self.window.clipboard_append(value)
        except tk.TclError as exc:
            messagebox.showerror(APP_NAME, t("gui.copy_error", error=exc), parent=self.window)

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
        for key in ("open_pdf", "reveal", "copy_path"):
            self.buttons[key].state(["!disabled" if path else "disabled"])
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
        if reason and reason not in (stage, task.status):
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
