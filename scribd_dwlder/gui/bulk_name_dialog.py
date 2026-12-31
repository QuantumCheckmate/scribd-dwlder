"""Review proposed output names before applying them to selected queue rows."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from tkinter import simpledialog, ttk

from ..gui_state import QueueTask
from ..i18n import t
from .queue_actions import BulkNamePreviewRow, preview_bulk_names


class BulkNameDialog(simpledialog.Dialog):
    """Modal review of eligible selected rows supplied in canonical queue order.

    The dialog makes its own snapshot and never edits the queue. After closing,
    result is the confirmed preview tuple, or None if the dialog was cancelled.
    """

    result: tuple[BulkNamePreviewRow, ...] | None

    def __init__(
        self,
        parent: tk.Misc,
        rows: Sequence[QueueTask],
        shared_folder: Path,
        *,
        initial_pattern: str = "",
    ) -> None:
        self._rows = tuple(replace(row) for row in rows)
        self._ids = tuple(row.id for row in self._rows)
        self._shared_folder = shared_folder
        self._initial_pattern = initial_pattern
        self._pattern_trace: str | None = None
        self._preview: tuple[BulkNamePreviewRow, ...] = ()
        self._by_id: dict[str, BulkNamePreviewRow] = {}
        self._can_apply = False
        super().__init__(parent, t("gui.bulk_name_title"))

    def body(self, master: tk.Misc) -> ttk.Entry:
        self._body = master
        panel = ttk.Frame(master, padding=(7, 6))
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text=t("gui.bulk_name_pattern")).pack(anchor="w")
        self.pattern = tk.StringVar(self, value=self._initial_pattern)
        entry = ttk.Entry(panel, textvariable=self.pattern, width=56)
        entry.pack(fill="x", pady=(3, 4))
        entry.selection_range(0, "end")
        examples = t("gui.bulk_name_examples", index="{index}", title="{title}", id="{id}")
        ttk.Label(panel, text=examples, wraplength=520, justify="left").pack(anchor="w", pady=(0, 8))

        table = ttk.Frame(panel)
        table.pack(fill="both", expand=True)
        columns = ("row", "filename", "notes")
        self.rows = ttk.Treeview(table, columns=columns, show="headings", height=7, selectmode="browse")
        for column, label, width in (
            ("row", "gui.bulk_name_row", 55),
            ("filename", "gui.bulk_name_filename", 245),
            ("notes", "gui.bulk_name_notes", 230),
        ):
            self.rows.heading(column, text=t(label))
            self.rows.column(column, width=width, minwidth=width, stretch=column == "filename")
        vertical = ttk.Scrollbar(table, orient="vertical", command=self.rows.yview)
        horizontal = ttk.Scrollbar(table, orient="horizontal", command=self.rows.xview)
        self.rows.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.rows.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        table.rowconfigure(0, weight=1)
        table.columnconfigure(0, weight=1)

        ttk.Label(panel, text=t("gui.bulk_name_path")).pack(anchor="w", pady=(6, 0))
        self.path = tk.StringVar(self)
        ttk.Entry(panel, textvariable=self.path, state="readonly").pack(fill="x", pady=(2, 4))
        self.row_notes = ttk.Label(panel, wraplength=520, justify="left")
        self.row_notes.pack(fill="x")
        self.rows.bind("<<TreeviewSelect>>", self._show_path)
        self.feedback = ttk.Label(panel, wraplength=520, justify="left")
        self.feedback.pack(fill="x", pady=(2, 4))
        ttk.Label(panel, text=t("gui.bulk_name_estimate_hint"), wraplength=520, justify="left").pack(
            anchor="w",
        )
        return entry

    def buttonbox(self) -> None:
        self._body.pack_configure(fill="both", expand=True)
        box = ttk.Frame(self, padding=(12, 0, 12, 10))
        self.confirm = ttk.Button(box, text=t("gui.bulk_name_apply"), command=self.ok)
        self.confirm.pack(side="left", padx=(0, 6))
        ttk.Button(box, text=t("gui.dialog_cancel"), command=self.cancel).pack(side="left")
        box.pack(anchor="e")
        # Enter in the editor only leaves the live preview on screen.
        self.confirm.bind("<Return>", self._confirm_from_keyboard)
        self.bind("<Escape>", self.cancel)
        from .help_context import add_dialog_help

        add_dialog_help(self, box, "names")
        self._pattern_trace = self.pattern.trace_add("write", self._refresh_preview)
        self._refresh_preview()

    def _confirm_from_keyboard(self, _event: tk.Event) -> str:
        self.confirm.invoke()
        return "break"

    def _refresh_preview(self, *_args: str) -> None:
        pattern = self.pattern.get()
        try:
            preview = preview_bulk_names(self._rows, self._ids, self._shared_folder, pattern)
        except ValueError:
            preview = ()
            message = t("gui.bulk_name_invalid_pattern")
            self._can_apply = False
        else:
            complete = not pattern.strip() or all(row.custom_name is not None for row in preview)
            self._can_apply = bool(preview) and complete
            if not preview:
                message = t("gui.bulk_name_empty")
            elif not complete:
                message = t("gui.bulk_name_unusable")
            else:
                message = t("gui.bulk_name_summary", count=len(preview))

        self._preview = preview
        self._update_rows()
        self.feedback.configure(text=message)
        self.confirm.state(["!disabled" if self._can_apply else "disabled"])

    def _update_rows(self) -> None:
        self._by_id = {str(row.task_id): row for row in self._preview}
        existing = set(self.rows.get_children())
        for item in existing - self._by_id.keys():
            self.rows.delete(item)
        for item, row in self._by_id.items():
            values = (f"#{row.task_id}", row.estimated_path.name, self._notes(row))
            if item in existing:
                self.rows.item(item, values=values)
            else:
                self.rows.insert("", "end", iid=item, values=values)
        if self._by_id and not self.rows.selection():
            first = next(iter(self._by_id))
            self.rows.selection_set(first)
            self.rows.focus(first)
        self._show_path()

    @staticmethod
    def _notes(row: BulkNamePreviewRow) -> str:
        notes = []
        if row.custom_name is None:
            notes.append(t("gui.bulk_name_default"))
        if row.title_is_fallback:
            notes.append(t("gui.bulk_name_title_fallback"))
        if row.duplicate_destination:
            notes.append(t("gui.bulk_name_duplicate"))
        return " · ".join(notes)

    def _show_path(self, _event: tk.Event | None = None) -> None:
        selection = self.rows.selection()
        row = self._by_id.get(selection[0]) if selection else None
        self.path.set(str(row.estimated_path) if row else "")
        self.row_notes.configure(text=self._notes(row) if row else "")

    def validate(self) -> bool:
        return self._can_apply

    def apply(self) -> None:
        self.result = self._preview

    def destroy(self) -> None:
        if self._pattern_trace is not None:
            self.pattern.trace_remove("write", self._pattern_trace)
            self._pattern_trace = None
        super().destroy()
