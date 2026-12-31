"""Configure post-download PDF actions without accessing source or output files."""

from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, simpledialog, ttk
from typing import Protocol, cast

from ..i18n import t
from ..pdf_sequence import PageExport, PartialOutputPolicy, PdfSequenceItem
from .themes import THEMES


class Translate(Protocol):
    def __call__(self, key: str, **values: object) -> str: ...


@dataclass(frozen=True)
class PdfActionSource:
    """A stable queue row and optional estimate for the new PDF's absolute path."""

    row_id: int
    label: str
    suggested_export_target: Path | None = None


@dataclass(frozen=True)
class PdfActionSelection:
    row_id: int
    export: PageExport | None = None


@dataclass(frozen=True)
class PdfActionsConfig:
    """Confirmed actions in processing order. Queue membership is unchanged."""

    selections: tuple[PdfActionSelection, ...]
    merge_target: Path | None
    policy: PartialOutputPolicy

    def to_sequence_items(self, saved_paths: Mapping[int, Path | None]) -> tuple[PdfSequenceItem, ...]:
        """Keep missing outputs in their original positions for the selected policy."""
        return tuple(
            PdfSequenceItem(saved_paths.get(row.row_id), row.export) for row in self.selections
        )


@dataclass
class _Draft:
    source: PdfActionSource
    included: bool = True
    pages: str = ""
    target: str = ""


class _ValidationError(ValueError):
    pass


def _valid_range_shape(spec: str) -> bool:
    """Check the PDF range syntax without expanding ranges or assuming a page count."""
    for token in spec.split(","):
        left, separator, right = (part.strip() for part in token.partition("-"))
        try:
            if not separator:
                if int(left) < 1:
                    return False
                continue
            if (not left and not right) or "-" in right:
                return False
            start = int(left) if left else 1
            end = int(right) if right else None
            if start < 1 or (end is not None and end < start):
                return False
        except ValueError:
            return False
    return True


def _path_key(path: Path) -> Path:
    # This preview intentionally avoids resolving symlinks or probing the disk.
    return Path(os.path.normcase(os.path.normpath(path)))


def _build_config(
    rows: list[_Draft],
    merge: bool,
    merge_text: str,
    policy: PartialOutputPolicy,
    protected_paths: tuple[Path, ...],
    translate: Translate,
) -> PdfActionsConfig:
    reserved = [_path_key(path) for path in protected_paths]

    def target_for(text: str, label: str) -> Path:
        path = Path(text.strip())
        if not path.is_absolute() or path.suffix.casefold() != ".pdf" or "\x00" in text:
            raise _ValidationError(translate("gui.d07.target_required", label=label))
        normalized = _path_key(path)
        if any(normalized.is_relative_to(other) or other.is_relative_to(normalized) for other in reserved):
            raise _ValidationError(translate("gui.d07.target_conflict", path=path))
        reserved.append(normalized)
        return path

    selections: list[PdfActionSelection] = []
    for row in rows:
        if not row.included:
            continue
        spec = row.pages.strip()
        export = None
        if spec:
            if not _valid_range_shape(spec):
                raise _ValidationError(translate("gui.d07.invalid_range", label=row.source.label))
            export = PageExport(spec, target_for(row.target, row.source.label))
        if merge or export is not None:
            selections.append(PdfActionSelection(row.source.row_id, export))

    if merge:
        if len(selections) < 2:
            raise _ValidationError(translate("merge.need_two"))
        merge_target = target_for(merge_text, translate("gui.d07.merge"))
    elif not selections:
        raise _ValidationError(translate("gui.d07.no_action"))
    else:
        merge_target = None

    return PdfActionsConfig(tuple(selections), merge_target, policy)


class PdfActionsDialog(simpledialog.Dialog):
    """Modal editor whose result is a PdfActionsConfig or None on cancel."""

    result: PdfActionsConfig | None

    def __init__(
        self,
        parent: tk.Misc,
        sources: tuple[PdfActionSource, ...],
        *,
        suggested_merge_target: Path | None = None,
        protected_paths: tuple[Path, ...] = (),
        translate: Translate = t,
    ) -> None:
        ids = [source.row_id for source in sources]
        if len(set(ids)) != len(ids):
            raise ValueError("PDF action source row IDs must be unique")
        self._rows = [
            _Draft(source, target=str(source.suggested_export_target or "")) for source in sources
        ]
        self._by_id = {row.source.row_id: row for row in self._rows}
        self._protected_paths = protected_paths
        self._suggested_merge_target = suggested_merge_target
        self._translate = translate
        self._editing: int | None = None
        self._loading = False
        self._validated: PdfActionsConfig | None = None
        self._write_traces: list[tuple[tk.Variable, str]] = []
        super().__init__(parent, translate("gui.d07.title"))

    def _apply_dialog_theme(self, master: tk.Frame) -> str:
        """Use the current application's palette without changing global widget styles."""
        window = self.parent.winfo_toplevel()
        background = str(window.cget("background"))
        for name, palette in THEMES.items():
            if background != palette["bg"]:
                continue
            self.configure(background=background)
            master.configure(background=background)
            prefix = f"PdfActions{name.title()}."
            style = ttk.Style(self)
            colors = {"background": background, "foreground": palette["text"]}
            for kind in ("TLabel", "TLabelframe.Label", "TCheckbutton", "TRadiobutton"):
                style.configure(prefix + kind, **colors)
            style.configure(prefix + "TLabelframe", background=background, bordercolor=palette["border"])
            for kind in ("TCheckbutton", "TRadiobutton"):
                style.configure(prefix + kind, focuscolor=palette["accent"],
                                indicatorbackground=palette["entry_bg"])
                style.map(
                    prefix + kind, background=[("active", background)],
                    foreground=[("disabled", palette["text_muted"]), ("active", palette["heading"])],
                    indicatorbackground=[("selected", palette["accent"])],
                )
            return prefix
        return ""

    def body(self, master: tk.Misc) -> ttk.Treeview:
        tr = self._translate
        self._container = cast(tk.Frame, master)
        prefix = self._apply_dialog_theme(self._container)
        label_style = prefix + "TLabel"
        group_style = prefix + "TLabelframe"
        check_style = prefix + "TCheckbutton"
        master.columnconfigure(0, weight=1)
        master.rowconfigure(1, weight=1)
        self._scope = ttk.Label(
            master, text=tr("gui.d07.disclaimer"), style=label_style, wraplength=610, justify="left",
        )
        self._scope.grid(
            row=0, column=0, sticky="ew", pady=(3, 8),
        )

        table = ttk.Frame(master)
        table.grid(row=1, column=0, sticky="nsew")
        table.columnconfigure(0, weight=1)
        table.rowconfigure(0, weight=1)
        self._tree = ttk.Treeview(
            table, columns=("order", "source", "action", "target"), show="headings", height=5,
            selectmode="browse", style="Queue.Treeview" if prefix else "Treeview",
        )
        for column, key, width, minimum in (
            ("order", None, 40, 35), ("source", "gui.merge_source", 185, 110),
            ("action", "gui.d07.action_column", 150, 100),
            ("target", "gui.d07.target_column", 245, 125),
        ):
            self._tree.heading(column, text=tr(key) if key else "#")
            self._tree.column(column, width=width, minwidth=minimum, stretch=column != "order")
        vertical = ttk.Scrollbar(table, orient="vertical", command=self._tree.yview)
        horizontal = ttk.Scrollbar(table, orient="horizontal", command=self._tree.xview)
        self._tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self._tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        for row in self._rows:
            self._tree.insert("", "end", iid=str(row.source.row_id))

        order = ttk.Frame(master)
        order.grid(row=2, column=0, sticky="w", pady=(4, 2))
        self._up = ttk.Button(order, text=tr("gui.merge_move_up"), command=lambda: self._move(-1))
        self._down = ttk.Button(order, text=tr("gui.merge_move_down"), command=lambda: self._move(1))
        self._up.pack(side="left", padx=(0, 5))
        self._down.pack(side="left")
        self._tree.bind("<<TreeviewSelect>>", self._select)
        self._tree.bind("<Alt-Up>", lambda _event: self._move(-1))
        self._tree.bind("<Alt-Down>", lambda _event: self._move(1))

        editor = ttk.LabelFrame(master, text=tr("gui.d07.source_options"), style=group_style, padding=6)
        editor.grid(row=3, column=0, sticky="ew", pady=4)
        editor.columnconfigure(1, weight=1)
        self._included = tk.BooleanVar(self, value=False)
        self._pages = tk.StringVar(self)
        self._target = tk.StringVar(self)
        self._include_check = ttk.Checkbutton(
            editor, text=tr("gui.d07.include"), style=check_style, variable=self._included, command=self._edit,
        )
        self._include_check.grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(editor, text=tr("gui.d07.range"), style=label_style).grid(
            row=1, column=0, sticky="w", padx=(0, 6),
        )
        self._range_entry = ttk.Entry(editor, textvariable=self._pages, width=24)
        self._range_entry.grid(row=1, column=1, sticky="ew", pady=2)
        ttk.Label(editor, text=tr("gui.d07.range_hint"), style=label_style, wraplength=610, justify="left").grid(
            row=2, column=0, columnspan=3, sticky="ew", pady=(0, 3),
        )
        ttk.Label(editor, text=tr("gui.d07.export_target"), style=label_style).grid(
            row=3, column=0, sticky="w", padx=(0, 6),
        )
        self._target_entry, self._target_browse = self._target_controls(editor, 3, self._target)

        output = ttk.Frame(master)
        output.grid(row=4, column=0, sticky="ew", pady=(3, 0))
        output.columnconfigure(1, weight=1)
        self._merge = tk.BooleanVar(self, value=False)
        self._merge_path = tk.StringVar(self, value=str(self._suggested_merge_target or ""))
        ttk.Checkbutton(
            output, text=tr("gui.d07.merge"), style=check_style, variable=self._merge, command=self._refresh,
        ).grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(output, text=tr("gui.d07.merge_target"), style=label_style).grid(
            row=1, column=0, sticky="w", padx=(0, 6),
        )
        self._merge_entry, self._merge_browse = self._target_controls(output, 1, self._merge_path)

        policies = ttk.LabelFrame(master, text=tr("gui.d07.policy"), style=group_style, padding=6)
        policies.grid(row=5, column=0, sticky="ew", pady=(7, 0))
        self._policy = tk.StringVar(self, value=PartialOutputPolicy.STOP.value)
        for policy, key in (
            (PartialOutputPolicy.STOP, "gui.d07.policy_stop"),
            (PartialOutputPolicy.SKIP_FAILED, "gui.d07.policy_skip"),
        ):
            ttk.Radiobutton(
                policies, text=tr(key), style=prefix + "TRadiobutton", variable=self._policy,
                value=policy.value, command=self._refresh,
            ).pack(anchor="w")
        ttk.Label(policies, text=tr("gui.d07.policy_hint"), style=label_style,
                  wraplength=610, justify="left").pack(anchor="w")
        self._feedback = ttk.Label(master, style=label_style, wraplength=610, justify="left")
        self._feedback.grid(row=6, column=0, sticky="ew", pady=(5, 0))

        for variable, callback in (
            (self._pages, self._edit), (self._target, self._edit), (self._merge_path, self._refresh),
        ):
            self._write_traces.append((variable, variable.trace_add("write", callback)))
        if self._rows:
            first = str(self._rows[0].source.row_id)
            self._tree.selection_set(first)
            self._tree.focus(first)
        self._select()
        return self._tree

    def buttonbox(self) -> None:
        self._container.pack_configure(fill="both", expand=True)
        box = ttk.Frame(self, padding=(6, 0, 6, 6))
        box.pack(fill="x")
        self._confirm = ttk.Button(box, text=self._translate("gui.d07.confirm"), command=self.ok)
        self._confirm.pack(side="right", padx=(5, 0))
        cancel = ttk.Button(box, text=self._translate("gui.dialog_cancel"), command=self.cancel)
        cancel.pack(side="right")
        self._confirm.bind("<Return>", lambda _event: self._confirm.invoke())
        cancel.bind("<Return>", self.cancel)
        self.bind("<Escape>", self.cancel)
        from .help_context import add_dialog_help

        add_dialog_help(self, box, "review", translate=self._translate, key="gui.d07.range_hint")
        self._refresh()

    def _target_controls(self, parent: tk.Misc, row: int, variable: tk.StringVar):
        entry = ttk.Entry(parent, textvariable=variable)
        entry.grid(row=row, column=1, sticky="ew", pady=2)
        browse = ttk.Button(parent, text=self._translate("gui.pages_save"), command=lambda: self._browse(variable))
        browse.grid(row=row, column=2, sticky="w", padx=(5, 0))
        return entry, browse

    def _browse(self, variable: tk.StringVar) -> None:
        path = Path(variable.get().strip())
        initial = {"initialdir": str(path.parent), "initialfile": path.name} if path.is_absolute() else {}
        chosen = filedialog.asksaveasfilename(
            parent=self, title=self._translate("gui.d07.target_column"),
            defaultextension=".pdf", confirmoverwrite=False,
            filetypes=[(self._translate("gui.filetype_pdf"), "*.pdf")],
            **initial,
        )
        if chosen and self.winfo_exists():
            variable.set(chosen)

    def _select(self, _event=None) -> None:
        selected = self._tree.selection()
        self._editing = int(selected[0]) if selected else None
        row = self._by_id.get(self._editing) if self._editing is not None else None
        self._loading = True
        try:
            self._included.set(row.included if row else False)
            self._pages.set(row.pages if row else "")
            self._target.set(row.target if row else "")
        finally:
            self._loading = False
        self._refresh()

    def _edit(self, *_args) -> None:
        if self._loading or self._editing is None:
            return
        row = self._by_id[self._editing]
        row.included = self._included.get()
        row.pages = self._pages.get()
        row.target = self._target.get()
        self._refresh()

    def _move(self, delta: int) -> str:
        if self._editing is not None:
            iid = str(self._editing)
            old = self._tree.index(iid)
            new = old + delta
            if 0 <= new < len(self._rows):
                self._rows.insert(new, self._rows.pop(old))
                self._tree.move(iid, "", new)
                self._tree.see(iid)
                self._refresh()
        return "break"

    @staticmethod
    def _enable(widget: ttk.Widget, enabled: bool) -> None:
        widget.state(["!disabled" if enabled else "disabled"])

    def _refresh(self, *_args) -> None:
        tr = self._translate
        merge = self._merge.get()
        included_count = 0
        for row in self._rows:
            position: int | str
            if row.included and (row.pages.strip() or merge):
                included_count += 1
                position = included_count
                if row.pages.strip():
                    action = tr("gui.d07.export_range", range=row.pages.strip())
                    target = row.target.strip() or tr("gui.d07.choose_target")
                else:
                    action, target = tr("gui.d07.use_original"), ""
            else:
                position = ""
                action = tr("gui.d07.no_row_action" if row.included else "gui.d07.excluded")
                target = ""
            self._tree.item(str(row.source.row_id), values=(position, row.source.label, action, target))

        editing = self._editing is not None
        index = self._tree.index(str(self._editing)) if editing else -1
        self._enable(self._up, index > 0)
        self._enable(self._down, 0 <= index < len(self._rows) - 1)
        self._enable(self._include_check, editing)
        self._enable(self._range_entry, editing and self._included.get())
        has_export = editing and self._included.get() and bool(self._pages.get().strip())
        self._enable(self._target_entry, has_export)
        self._enable(self._target_browse, has_export)
        self._enable(self._merge_entry, merge)
        self._enable(self._merge_browse, merge)
        self.validate()

    def validate(self) -> bool:
        try:
            self._validated = _build_config(
                self._rows, self._merge.get(), self._merge_path.get(),
                PartialOutputPolicy(self._policy.get()), self._protected_paths, self._translate,
            )
        except _ValidationError as exc:
            self._validated = None
            self._feedback.configure(text=str(exc))
        else:
            self._feedback.configure(text=self._translate("gui.d07.review_ready"))
        valid = self._validated is not None
        if hasattr(self, "_confirm"):
            self._enable(self._confirm, valid)
        return valid

    def apply(self) -> None:
        self.result = self._validated

    def destroy(self) -> None:
        # Variable traces are registered on the interpreter and survive widget destruction.
        for variable, trace in self._write_traces:
            variable.trace_remove("write", trace)
        self._write_traces.clear()
        super().destroy()

        # Retained widgets point back to this dialog through their masters.
        # Release those references and the variables on the Tk thread.
        for name in (
            "_container", "_scope", "_tree", "_up", "_down", "_include_check", "_range_entry", "_target_entry",
            "_target_browse", "_merge_entry", "_merge_browse", "_feedback", "_confirm",
            "_included", "_pages", "_target", "_merge", "_merge_path", "_policy",
        ):
            self.__dict__.pop(name, None)


def configure_pdf_actions(
    parent: tk.Misc,
    sources: tuple[PdfActionSource, ...],
    *,
    suggested_merge_target: Path | None = None,
    protected_paths: tuple[Path, ...] = (),
    translate: Translate = t,
) -> PdfActionsConfig | None:
    """Review in queue order on the Tk thread and return None on cancel.

    Destination estimates and protected paths are checked lexically here. The
    worker must validate the actual downloaded PDFs and filesystem aliases.
    """
    dialog = PdfActionsDialog(
        parent, sources, suggested_merge_target=suggested_merge_target,
        protected_paths=protected_paths, translate=translate,
    )
    return dialog.result
