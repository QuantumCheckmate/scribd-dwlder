"""Measure translated controls with the fonts provided by the active Tk display."""

from __future__ import annotations

from tkinter import font

from ..i18n import format_percent, t
from .presentation import RUNNING_STAGES


def bind_text_traversal(widget):
    """Use Tab to leave multiline fields. Return still edits the draft."""
    def traverse(event):
        target = widget.tk_focusPrev() if event.state & 1 else widget.tk_focusNext()
        target.focus_set()
        return "break"

    widget.bind("<Tab>", traverse)
    widget.bind("<Shift-Tab>", traverse)
    if widget.tk.call("tk", "windowingsystem") == "x11":
        widget.bind("<ISO_Left_Tab>", traverse)


def fit_table(tree, style):
    body = font.Font(root=tree, font=style.lookup("Queue.Treeview", "font"))
    heading = font.Font(root=tree, font=style.lookup("Queue.Treeview.Heading", "font"))
    linespace = body.metrics("linespace")
    style.configure("Queue.Treeview", rowheight=max(28, linespace + 12))
    stages = [t(key) for _, key in RUNNING_STAGES]
    stages.extend(t("gui." + key) for key in (
        "queued", "cancelling", "status_done", "status_failed", "status_cancelled", "status_missing",
    ))
    samples = {
        "num": "8888", "document_id": "8888888888", "link": "M" * 8,
        "folder": "M" * 6, "status": max(stages, key=body.measure), "progress": format_percent(100),
    }
    widths = {
        key: max(heading.measure(tree.heading(key, "text")) + 20, body.measure(sample) + 12)
        for key, sample in samples.items()
    }
    # Leave room for the workspace padding, table borders and both scrollbars.
    # Compact the two unambiguous headings first on wide-font displays.
    for key, short in (("progress", "%"), ("document_id", "ID")):
        if sum(widths.values()) > 735:
            tree.heading(key, text=short)
            widths[key] = max(heading.measure(short) + 20, body.measure(samples[key]) + 12)
    for key, width in widths.items():
        tree.column(key, width=width, minwidth=width, stretch=key in ("link", "folder"),
                    anchor="center" if key in ("num", "progress") else "w")


def wrap_controls(controls, available, gap=8):
    """Flow independent groups in reading order. Each group keeps its own label."""
    x = row = column = 0
    for widget in controls:
        size = widget.winfo_reqwidth()
        if x and x + size > available:
            row += 1
            x = column = 0
        info = widget.grid_info()
        if not info or (int(info["row"]), int(info["column"])) != (row, column):
            widget.grid(row=row, column=column, sticky="w", padx=(gap if column else 0, 0),
                        pady=(4 if row else 0, 0))
        column += 1
        x += size + gap


def stack_if_needed(left, right, available):
    stacked = left.winfo_reqwidth() + right.winfo_reqwidth() + 8 > available
    if int(right.grid_info()["row"]) != int(stacked):
        right.grid_configure(row=int(stacked), column=int(not stacked),
                             sticky="w" if stacked else "e", pady=(3 if stacked else 0, 0))


def flow_controls(frame, controls, available, gap=8):
    """Wrap rows independently when controls have different widths."""
    x = y = height = 0
    for widget in controls:
        width = widget.winfo_reqwidth()
        if x and x + width > available:
            y += height + 4
            x = height = 0
        widget.place(x=x, y=y)
        x += width + gap
        height = max(height, widget.winfo_reqheight())
    frame.configure(height=max(1, y + height))
