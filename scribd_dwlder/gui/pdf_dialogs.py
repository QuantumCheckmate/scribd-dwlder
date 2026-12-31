"""Page export preview and actions for a completed PDF operation."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import filedialog, simpledialog, ttk

from ..filesystem import _reject_source_aliases
from ..i18n import t
from ..models import DownloadError


class PageRangeDialog(simpledialog.Dialog):
    def __init__(self, parent, source, page_count):
        self.source = source
        self.page_count = page_count
        super().__init__(parent, t("gui.pages_dialog_title"))

    def body(self, master):
        ttk.Label(master, text=self.source.name, wraplength=380).pack(anchor="w")
        ttk.Label(master, text=t("gui.pages_source_count", count=self.page_count)).pack(anchor="w")
        ttk.Label(master, text=t("gui.pages_prompt"), wraplength=380).pack(anchor="w", pady=(8, 0))
        self.spec = tk.StringVar(self, value="1-")
        entry = ttk.Entry(master, textvariable=self.spec, width=36)
        entry.pack(fill="x", pady=(4, 4))
        self.feedback = ttk.Label(master, wraplength=380)
        self.feedback.pack(fill="x")
        entry.selection_range(0, "end")
        return entry

    def buttonbox(self):
        box = ttk.Frame(self, padding=(5, 0, 5, 5))
        self.save = ttk.Button(box, text=t("gui.pages_save"), command=self.ok)
        self.save.pack(side="left", padx=4)
        ttk.Button(box, text=t("gui.dialog_cancel"), command=self.cancel).pack(side="left", padx=4)
        box.pack()
        self.bind("<Return>", self.ok)
        self.bind("<Escape>", self.cancel)
        self.spec.trace_add("write", self.validate)
        from .help_context import add_dialog_help

        add_dialog_help(self, box, "pdf")
        self.validate()

    def validate(self, *_args):
        from ..pdf import parse_page_ranges

        try:
            count = len(parse_page_ranges(self.spec.get(), self.page_count))
        except DownloadError as exc:
            self.feedback.configure(text=str(exc))
            self.save.state(["disabled"])
            return False
        self.feedback.configure(text=t("gui.pages_selection_count", count=count))
        self.save.state(["!disabled"])
        return True

    def apply(self):
        self.result = self.spec.get().strip()


class PdfResultDialog:
    def __init__(self, parent, title, body, *, open_result, reveal_result, help_handler=None):
        self.window = window = tk.Toplevel(parent)
        window.title(title)
        window.transient(parent)
        window.bind("<Escape>", lambda _event: self.close())
        if help_handler is not None:
            from .help_context import bind_window_help

            bind_window_help(window, help_handler, "review")
        panel = ttk.Frame(window, padding=12)
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text=body, wraplength=420, justify="left").pack(anchor="w")
        actions = ttk.Frame(panel)
        actions.pack(anchor="w", pady=(10, 0))
        self.open_btn = ttk.Button(actions, text=t("gui.open_result"), command=open_result)
        self.open_btn.pack(side="left", padx=(0, 4))
        self.reveal_btn = ttk.Button(actions, text=t("gui.reveal_result"), command=reveal_result)
        self.reveal_btn.pack(side="left", padx=(0, 4))
        self.close_btn = ttk.Button(actions, text=t("gui.close_details"), command=self.close)
        self.close_btn.pack(side="left")
        self.close_btn.focus_set()

    def close(self):
        if self.window.winfo_exists():
            self.window.destroy()


class MergeDialog(simpledialog.Dialog):
    def __init__(self, parent, preview):
        self.preview = preview
        self.sources = list(preview.sources)
        self.destination = None
        super().__init__(parent, t("gui.merge_selected"))

    def body(self, master):
        ttk.Label(master, text=t("gui.merge_order_hint"), wraplength=460).pack(anchor="w")
        self.rows = self._table(master, ("file", "bookmark"), ("gui.merge_source", "gui.merge_bookmark"), 6)
        order = ttk.Frame(master)
        order.pack(fill="x", pady=(4, 6))
        self.up = ttk.Button(order, text=t("gui.merge_move_up"), command=lambda: self._move(-1))
        self.down = ttk.Button(order, text=t("gui.merge_move_down"), command=lambda: self._move(1))
        self.up.pack(side="left", padx=(0, 5))
        self.down.pack(side="left")
        self.detail = ttk.Label(master, wraplength=460, justify="left")
        self.detail.pack(anchor="w")
        self.rows.bind("<<TreeviewSelect>>", self._update_order)
        for source in self.sources:
            self.rows.insert("", "end", iid=str(source.row_id), values=(source.path.name, source.bookmark))
        if self.sources:
            self.rows.selection_set(str(self.sources[0].row_id))
            self.rows.focus(str(self.sources[0].row_id))
        if self.preview.skipped:
            container = ttk.LabelFrame(master, text=t("gui.merge_skipped", count=len(self.preview.skipped)))
            container.pack(fill="both", expand=True, pady=(6, 0))
            skipped = self._table(container, ("row", "reason"), ("gui.merge_source", "gui.merge_skip_reason"), 3)
            for row, reason in self.preview.skipped:
                skipped.insert("", "end", values=(f"#{row.row_id} {row.label}", t(reason)))
        self.feedback = ttk.Label(master, wraplength=460, justify="left")
        self.feedback.pack(fill="x", pady=(6, 0))
        self._update_order()
        return self.rows

    @staticmethod
    def _table(parent, columns, labels, height):
        panel = ttk.Frame(parent)
        panel.pack(fill="both", expand=True)
        table = ttk.Treeview(panel, columns=columns, show="headings", height=height, selectmode="browse")
        for column, label in zip(columns, labels, strict=True):
            table.heading(column, text=t(label))
            table.column(column, width=230, minwidth=90)
        scrollbar = ttk.Scrollbar(panel, command=table.yview)
        table.configure(yscrollcommand=scrollbar.set)
        table.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        return table

    def buttonbox(self):
        box = ttk.Frame(self, padding=(5, 0, 5, 5))
        self.browse = ttk.Button(box, text=t("gui.pages_save"), command=self._choose_destination)
        self.browse.pack(side="left", padx=4)
        self.save = ttk.Button(box, text=t("gui.merge_write"), command=self.ok)
        self.save.pack(side="left", padx=4)
        ttk.Button(box, text=t("gui.dialog_cancel"), command=self.cancel).pack(side="left", padx=4)
        box.pack()
        self.bind("<Escape>", self.cancel)
        self.browse.state(["!disabled" if len(self.sources) >= 2 else "disabled"])
        from .help_context import add_dialog_help

        add_dialog_help(self, box, "review", key="gui.merge_order_hint")
        self._update_destination()

    def _selected_index(self):
        selected = self.rows.selection()
        return self.rows.index(selected[0]) if selected else -1

    def _update_order(self, _event=None):
        index = self._selected_index()
        self.up.state(["!disabled" if index > 0 else "disabled"])
        self.down.state(["!disabled" if 0 <= index < len(self.sources) - 1 else "disabled"])
        source = self.sources[index] if index >= 0 else None
        self.detail.configure(text=(f"{source.path}\n{t('gui.merge_bookmark')} · {source.bookmark}" if source else ""))

    def _move(self, delta):
        index = self._selected_index()
        target = index + delta
        if index < 0 or not 0 <= target < len(self.sources):
            return
        source = self.sources.pop(index)
        self.sources.insert(target, source)
        self.rows.move(str(source.row_id), "", target)
        self.rows.see(str(source.row_id))
        self._update_order()

    def _update_destination(self, error=None):
        self.save.state(["!disabled" if self.destination is not None else "disabled"])
        if len(self.sources) < 2:
            text = t("gui.merge_need_two")
        else:
            text = t("gui.merge_destination", path=self.destination or t("gui.merge_no_destination"))
        self.feedback.configure(text=f"{text}\n{error}" if error else text)

    def _choose_destination(self):
        if len(self.sources) < 2:
            return
        chosen = filedialog.asksaveasfilename(
            parent=self, title=t("gui.merge_selected"), initialdir=str(self.sources[0].path.parent),
            initialfile=t("gui.merge_default_name"), defaultextension=".pdf",
            filetypes=[(t("gui.filetype_pdf"), "*.pdf"), (t("gui.filetype_all"), "*.*")],
        )
        if not chosen or not self.winfo_exists():
            return
        target = Path(chosen)
        try:
            _reject_source_aliases(target, self.preview.protected_paths)
        except DownloadError as exc:
            self.destination = None
            self._update_destination(str(exc))
        else:
            self.destination = target
            self._update_destination()
            self.save.focus_set()

    def validate(self):
        return self.destination is not None and len(self.sources) >= 2

    def apply(self):
        self.result = (tuple(source.path for source in self.sources), self.destination)
