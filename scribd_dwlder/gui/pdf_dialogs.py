"""Page export preview and actions for a completed PDF operation."""

from __future__ import annotations

import tkinter as tk
from tkinter import simpledialog, ttk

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
    def __init__(self, parent, title, body, *, open_result, reveal_result):
        self.window = window = tk.Toplevel(parent)
        window.title(title)
        window.transient(parent)
        window.bind("<Escape>", lambda _event: self.close())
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
