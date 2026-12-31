"""Short, noninteractive tips owned by the main Tk window."""

import tkinter as tk

from ..i18n import t
from .help_topics import TIPS


class HelpTips:
    def __init__(self, root, palette):
        self.root = root
        self.palette = palette
        self.target = None
        self.timer = None
        self.window = None

    def attach(self, widget, name):
        key = TIPS[name]
        for event in ("<Enter>", "<FocusIn>"):
            widget.bind(event, lambda _event: self.schedule(widget, key), add="+")
        for event in ("<Leave>", "<FocusOut>", "<Unmap>", "<Destroy>", "<ButtonPress>"):
            widget.bind(event, lambda _event: self.dismiss(widget), add="+")
        widget.bind("<Escape>", lambda _event: self.escape(widget), add="+")

    def schedule(self, widget, key):
        self.dismiss()
        self.target = widget
        self.timer = self.root.after(550, self._show, widget, key)

    def dismiss(self, widget=None):
        if widget is not None and self.target is not widget:
            return
        if self.timer is not None:
            self.root.after_cancel(self.timer)
            self.timer = None
        if self.window is not None:
            self.window.destroy()
            self.window = None
        self.target = None

    def escape(self, widget):
        if self.target is widget:
            self.dismiss(widget)
            return "break"
        return None

    def _show(self, widget, key):
        self.timer = None
        if self.target is not widget or not widget.winfo_viewable() or self.root.grab_current() is not None:
            self.target = None
            return
        palette = self.palette()
        tip = self.window = tk.Toplevel(self.root, takefocus=False)
        tip.withdraw()
        tip.overrideredirect(True)
        sw, sh = tip.winfo_screenwidth(), tip.winfo_screenheight()
        label = tk.Label(tip, text=t(key), bg=palette["surface"], fg=palette["text"],
                         justify="left", wraplength=max(120, min(340, sw - 36)), padx=8, pady=5,
                         relief="solid", borderwidth=1)
        label.pack()
        tip.update_idletasks()
        width, height = label.winfo_reqwidth(), label.winfo_reqheight()
        x = min(max(0, widget.winfo_rootx()), max(0, sw - width))
        y = widget.winfo_rooty() + widget.winfo_height() + 4
        if y + height > sh - 8:
            y = max(0, widget.winfo_rooty() - height - 4)
        tip.geometry(f"+{x}+{y}")
        tip.deiconify()
        tip.lift()
