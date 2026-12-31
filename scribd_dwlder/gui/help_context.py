"""Route F1 from a widget or display help inside an existing modal dialog."""

from tkinter import ttk

from ..i18n import t
from .help_topics import paragraphs


def register(topic, *widgets):
    for widget in widgets:
        widget.help_topic = topic


def topic_for(widget):
    while widget is not None:
        topic = getattr(widget, "help_topic", None)
        if topic:
            return topic
        widget = widget.master
    return "home"


def bind_window_help(window, handler, topic):
    """Use the main F1 binding from a separate modeless window."""
    register(topic, window)
    window.bind("<F1>", handler)


def add_dialog_help(dialog, buttons, topic, *, grid_column=None, translate=t, key=None):
    """Add a disclosure to the dialog without changing its grab or focus."""
    panel = ttk.Frame(dialog, padding=(12, 3, 12, 8))
    label = ttk.Label(panel, wraplength=440, justify="left")
    label.pack(fill="x")
    visible = False

    def display(show):
        nonlocal visible
        if show:
            label.configure(text=translate(key) if key else paragraphs(topic, translate)[0])
            panel.pack(fill="x")
        else:
            panel.pack_forget()
        visible = show
        button.configure(text=translate("help.hide" if visible else "help.label"))

    def show(_event):
        display(True)
        return "break"

    button = ttk.Button(buttons, text=translate("help.label"), command=lambda: display(not visible))
    if grid_column is None:
        button.pack(side="left", padx=4)
    else:
        button.grid(row=0, column=grid_column, padx=(6, 0))
    dialog.bind("<F1>", show)
