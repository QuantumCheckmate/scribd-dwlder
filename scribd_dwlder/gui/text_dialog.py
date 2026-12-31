"""Localized editor for a single line of app-owned input."""

from tkinter import simpledialog, ttk

from ..i18n import t


class TextDialog(simpledialog.Dialog):
    def __init__(self, parent, title, prompt, initialvalue):
        self.prompt = prompt
        self.initialvalue = initialvalue
        super().__init__(parent, title)

    def body(self, master):
        ttk.Label(master, text=self.prompt, justify="left", wraplength=420).pack(anchor="w")
        self.entry = ttk.Entry(master, width=54)
        self.entry.pack(fill="x", pady=(6, 0))
        self.entry.insert(0, self.initialvalue)
        self.entry.selection_range(0, "end")
        return self.entry

    def buttonbox(self):
        box = ttk.Frame(self, padding=6)
        box.pack()
        ttk.Button(box, text=t("gui.dialog_ok"), command=self.ok).pack(side="left", padx=4)
        ttk.Button(box, text=t("gui.dialog_cancel"), command=self.cancel).pack(side="left", padx=4)
        self.bind("<Return>", self.ok)
        self.bind("<Escape>", self.cancel)
        from .help_context import add_dialog_help

        add_dialog_help(self, box, "names", key="help.editors.body")

    def apply(self):
        self.result = self.entry.get()

    def destroy(self):
        super().destroy()
        self.__dict__.pop("entry", None)


def ask_text(title, prompt, *, initialvalue, parent):
    return TextDialog(parent, title, prompt, initialvalue).result
