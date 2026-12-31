"""Review a decoded queue transfer and return a decision without starting work."""

from __future__ import annotations

import tkinter as tk
from collections.abc import Iterable
from dataclasses import dataclass
from tkinter import font, simpledialog, ttk
from typing import cast

from ..gui_queue_transfer import QueueTransferRow
from ..i18n import t


@dataclass(frozen=True)
class QueueTransferImport:
    """Confirmed new rows in file order and the user's folder choice."""

    rows: tuple[QueueTransferRow, ...]
    use_imported_directories: bool = False

    def pending_fields(self) -> tuple[tuple[str, str | None, str | None], ...]:
        """Return task inputs. The caller must recheck conflicts before appending."""
        return tuple(
            row.entry.pending_fields(use_imported_directory=self.use_imported_directories)
            for row in self.rows
        )


class QueueTransferDialog(simpledialog.Dialog):
    """Review the output of preview_queue_transfer on the Tk main thread.

    The selected row supplies details only. Confirmation returns all eligible
    rows, and cancellation returns None. The caller owns queue mutation and
    must keep imported rows out of automatic starts.
    """

    result: QueueTransferImport | None

    def __init__(
        self, parent: tk.Misc, rows: Iterable[QueueTransferRow], shared_folder: str,
    ) -> None:
        self._rows = tuple(sorted(rows, key=lambda row: row.row_number))
        self._by_item = {str(row.row_number): row for row in self._rows}
        self._eligible = tuple(row for row in self._rows if row.conflict is None)
        self._has_overrides = any(row.entry.custom_dir is not None for row in self._eligible)
        self._shared_folder = shared_folder
        super().__init__(parent, t("gui.transfer_review_title"))

    def body(self, master: tk.Misc) -> ttk.Treeview:
        self._body = cast(tk.Frame, master)  # simpledialog creates this frame.
        panel = ttk.Frame(master, padding=(8, 6))
        panel.pack(fill="both", expand=True)
        ttk.Label(panel, text=t("gui.transfer_review_hint"), wraplength=580, justify="left").pack(
            anchor="w", pady=(0, 8),
        )
        table_frame = ttk.Frame(panel)
        table_frame.pack(fill="both", expand=True)
        columns = (
            ("row", "gui.transfer_review_row", 58, False),
            ("id", "gui.col_id", 105, True),
            ("name", "gui.transfer_review_name", 115, True),
            ("folder", "gui.transfer_review_imported_folder", 167, True),
            ("status", "gui.col_status", 158, True),
        )
        self.table = ttk.Treeview(
            table_frame, columns=tuple(key for key, *_ in columns),
            show="headings", height=7, selectmode="browse", takefocus=True,
        )
        style = ttk.Style(self.table)
        heading_font = font.Font(root=self.table, font=style.lookup("Treeview.Heading", "font"))
        body_font = font.Font(root=self.table, font=style.lookup("Treeview", "font"))
        statuses = {
            None: t("gui.transfer_review_ready"),
            "existing": t("gui.transfer_review_existing"),
            "duplicate": t("gui.transfer_review_duplicate"),
        }
        for key, label, width, stretch in columns:
            caption = t(label)
            width = max(width, heading_font.measure(caption) + 20)
            if key == "status":
                width = max(width, max(map(body_font.measure, statuses.values())) + 12)
            self.table.heading(key, text=caption)
            self.table.column(key, width=width, minwidth=width, stretch=stretch)
        vertical = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        horizontal = ttk.Scrollbar(table_frame, orient="horizontal", command=self.table.xview)
        self.table.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.table.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        table_frame.rowconfigure(0, weight=1)
        table_frame.columnconfigure(0, weight=1)
        for item, row in self._by_item.items():
            self.table.insert("", "end", iid=item, values=(
                row.row_number, self._short(row.entry.document_id),
                self._short(row.entry.custom_name) if row.entry.custom_name else t("gui.default_name"),
                self._short(row.entry.custom_dir) if row.entry.custom_dir else t("gui.shared_short"),
                self._status(row),
            ))

        details = ttk.Frame(panel, padding=(0, 8, 0, 6))
        details.pack(fill="x")
        details.columnconfigure(1, weight=1)
        self._url = self._readonly(details, 0, "gui.transfer_review_link")
        self._filename = self._readonly(details, 1, "gui.transfer_review_name")
        self._imported = self._readonly(details, 2, "gui.transfer_review_imported_folder")
        self._shared = self._readonly(details, 3, "gui.shared_folder", self._shared_folder)
        self._destination = self._readonly(details, 4, "gui.transfer_review_destination")

        self._use_imported = tk.BooleanVar(self, value=False)
        self.use_imported = ttk.Checkbutton(
            panel, text=t("gui.transfer_review_use_imported"), variable=self._use_imported,
            command=self._show_selected,
        )
        self.use_imported.pack(anchor="w")
        if self._has_overrides:
            ttk.Label(
                panel, text=t("gui.transfer_review_path_warning"), wraplength=580, justify="left",
            ).pack(anchor="w", pady=(2, 0))
        else:
            self.use_imported.state(["disabled"])

        self.table.bind("<<TreeviewSelect>>", self._show_selected)
        if self._by_item:
            first = next(iter(self._by_item))
            self.table.selection_set(first)
            self.table.focus(first)
        self._show_selected()
        return self.table

    def buttonbox(self) -> None:
        self._body.pack_configure(fill="both", expand=True)
        box = ttk.Frame(self, padding=(12, 0, 12, 10))
        box.pack(fill="x")
        summary = t(
            "gui.transfer_review_counts", added=len(self._eligible),
            skipped=len(self._rows) - len(self._eligible),
        ) if self._rows else t("gui.transfer_review_empty")
        box.columnconfigure(0, weight=1)
        ttk.Label(box, text=summary).grid(row=0, column=0, sticky="w")
        self.confirm = ttk.Button(box, text=t("gui.add_queue"), command=self.ok)
        self.confirm.grid(row=0, column=1, padx=6)
        cancel = ttk.Button(box, text=t("gui.dialog_cancel"), command=self.cancel)
        cancel.grid(row=0, column=2)
        if not self._eligible:
            self.confirm.state(["disabled"])
        self.confirm.bind("<Return>", self._confirm_from_keyboard)
        cancel.bind("<Return>", self.cancel)
        self.bind("<Escape>", self.cancel)
        from .help_context import add_dialog_help

        add_dialog_help(self, box, "transfer", grid_column=3)

    def _readonly(self, parent: ttk.Frame, row: int, key: str, value: str = "") -> tk.StringVar:
        ttk.Label(parent, text=t(key)).grid(row=row, column=0, sticky="w", padx=(0, 8))
        variable = tk.StringVar(self, value=value)
        ttk.Entry(parent, textvariable=variable, state="readonly", width=24, takefocus=True).grid(
            row=row, column=1, sticky="ew", pady=1,
        )
        return variable

    @staticmethod
    def _short(value: str) -> str:
        return value if len(value) <= 80 else f"{value[:40]}…{value[-39:]}"

    @staticmethod
    def _status(row: QueueTransferRow) -> str:
        if row.conflict == "existing":
            return t("gui.transfer_review_existing")
        if row.conflict == "duplicate":
            return t("gui.transfer_review_duplicate")
        return t("gui.transfer_review_ready")

    def _show_selected(self, _event: tk.Event | None = None) -> None:
        selected = self.table.selection()
        row = self._by_item.get(selected[0]) if selected else None
        if row is None:
            for field in (self._url, self._filename, self._imported, self._destination):
                field.set("")
            return
        self._url.set(row.entry.url)
        self._filename.set(row.entry.custom_name or t("gui.default_name"))
        self._imported.set(row.entry.custom_dir or t("gui.transfer_review_no_override"))
        if row.conflict is not None:
            self._destination.set(self._status(row))
        else:
            _url, folder, _name = row.entry.pending_fields(
                use_imported_directory=self._use_imported.get(),
            )
            self._destination.set(folder or self._shared_folder)

    def _confirm_from_keyboard(self, _event: tk.Event) -> str:
        self.confirm.invoke()
        return "break"

    def validate(self) -> bool:
        return bool(self._eligible)

    def apply(self) -> None:
        self.result = QueueTransferImport(
            self._eligible, use_imported_directories=self._has_overrides and self._use_imported.get(),
        )

    def destroy(self) -> None:
        super().destroy()
        # Child widgets retain their master even after Tcl destroys them.
        # Drop the reverse references while still on the Tk thread.
        for name in ("_body", "table", "use_imported", "confirm"):
            self.__dict__.pop(name, None)
