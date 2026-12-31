"""A modeless Tk reader for the bundled guide."""

import tkinter as tk
from tkinter import font, ttk

from ..i18n import t
from . import help_topics
from .layout import bind_text_traversal


class HelpWindow(tk.Toplevel):
    def __init__(self, parent, origin, palette):
        super().__init__(parent)
        self.withdraw()
        self.transient(parent)
        self.origin = origin
        self.topic = "home"
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", self.close)
        self.bind("<F1>", lambda _event: "break")
        self.geometry(f"{min(700, self.winfo_screenwidth() - 32)}x"
                      f"{min(510, self.winfo_screenheight() - 72)}")
        frame = ttk.Frame(self, padding=12)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(2, weight=1)
        self.navigation_label = ttk.Label(frame)
        self.navigation_label.grid(row=0, column=0, sticky="w")
        self.navigation = ttk.Combobox(frame, state="readonly")
        self.navigation.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 8))
        self.navigation.bind("<<ComboboxSelected>>", self._select)
        self.text = tk.Text(frame, wrap="word", width=1, height=1, padx=10, pady=8, takefocus=True)
        self.text.grid(row=2, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.text.yview)
        scroll.grid(row=2, column=1, sticky="ns")
        self.text.configure(yscrollcommand=scroll.set)
        self.heading_font = font.Font(root=self, font="TkDefaultFont")
        self.heading_font.configure(weight="bold")
        self.text.tag_configure("heading", font=self.heading_font)
        bind_text_traversal(self.text)
        for key, how in (("Up", (-1, "units")), ("Down", (1, "units")),
                         ("Prior", (-1, "pages")), ("Next", (1, "pages"))):
            self.text.bind(f"<{key}>", lambda _event, args=how: self._scroll(*args))
        self.close_button = ttk.Button(frame, command=self.close)
        self.close_button.grid(row=4, column=0, columnspan=2, sticky="e", pady=(8, 0))
        self.related = ttk.Combobox(frame, state="readonly")
        self.related.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        self.related.bind("<<ComboboxSelected>>", self._select_related)
        self.apply_theme(palette)
        self.show("home")
        self.deiconify()

    def apply_theme(self, palette):
        self.text.configure(bg=palette["entry_bg"], fg=palette["text"],
                            selectbackground=palette["accent"], selectforeground=palette["accent_fg"])

    def _select(self, _event):
        index = self.navigation.current()
        if index >= 0:
            self.show(tuple(help_topics.TOPICS)[index])

    def _scroll(self, amount, units):
        self.text.yview_scroll(amount, units)
        return "break"

    def _select_related(self, _event):
        index = self.related.current()
        if index >= 0:
            self.show(help_topics.RELATED[self.topic][index])

    def show(self, topic):
        self.topic = topic
        self.title(t("help.label"))
        self.close_button.configure(text=t("gui.close_details"))
        self.navigation_label.configure(text=t("help.topics"))
        self.navigation.configure(values=[help_topics.title(key) for key in help_topics.TOPICS])
        self.navigation.current(tuple(help_topics.TOPICS).index(topic))
        self.related.configure(values=[help_topics.title(key) for key in help_topics.RELATED.get(topic, ())])
        self.related.set(t("help.related"))
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("end", help_topics.title(topic) + "\n\n", "heading")
        self.text.insert("end", "\n\n".join(help_topics.paragraphs(topic)))
        labels = help_topics.control_labels(topic)
        if labels:
            self.text.insert("end", "\n\n" + t("help.controls") + "\n", "heading")
            self.text.insert("end", " · ".join(labels))
        self.text.configure(state="disabled")
        self.text.yview_moveto(0)

    def close(self, _event=None):
        origin = self.origin
        self.destroy()
        if origin is not None and origin.winfo_exists() and origin.winfo_viewable():
            origin.focus_set()
        return "break"
