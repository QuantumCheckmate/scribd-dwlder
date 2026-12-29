"""Platform font families, palettes and Tk style updates."""

from __future__ import annotations

import sys
import tkinter as tk

from ..i18n import t

THEMES = {
    "dark": {
        "bg": "#0b1220",
        "surface": "#121e31",
        "surface_alt": "#18263c",
        "border": "#263751",
        "title": "#f8fafc",
        "text": "#dbe5f1",
        "heading": "#edf2f7",
        "text_muted": "#8fa3bd",
        "accent": "#5b8def",
        "accent_hover": "#76a3f7",
        "accent_disabled": "#263c63",
        "accent_disabled_fg": "#8fa9cf",
        "success": "#43d7a0",
        "danger": "#fb8491",
        "entry_bg": "#0d1829",
        "entry_disabled_bg": "#111b2b",
        "entry_fg": "#edf4ff",
        "entry_disabled_fg": "#647690",
        "entry_border": "#2b3b53",
        "button_bg": "#1b2a40",
        "button_hover": "#263955",
        "button_fg": "#e3ebf7",
        "button_border": "#30435f",
        "button_disabled_bg": "#152238",
        "button_disabled_fg": "#63748d",
        "progress_trough": "#26354a",
        "log_bg": "#0d1829",
        "log_border": "#2b3b53",
        "scrollbar_bg": "#30435f",
        "scrollbar_hover": "#435a78",
        "scrollbar_trough": "#0d1829",
        "scrollbar_fg": "#b7c6da",
        "toggle_off": "#435a78",
        "toggle_knob": "#ffffff",
        "tree_bg": "#0d1829",
        "tree_fg": "#dbe5f1",
        "tree_border": "#2b3b53",
        "tree_heading_bg": "#18263c",
        "tree_heading_fg": "#b7c6da",
        "tree_select_bg": "#234d85",
        "tree_select_fg": "#ffffff",
    },
    "light": {
        "bg": "#f3f6fb",
        "surface": "#ffffff",
        "surface_alt": "#f7f9fc",
        "border": "#dfe6f0",
        "title": "#142038",
        "text": "#27364a",
        "heading": "#17233a",
        "text_muted": "#64748b",
        "accent": "#356fe5",
        "accent_hover": "#285ec9",
        "accent_disabled": "#b9cef5",
        "accent_disabled_fg": "#f0f5ff",
        "success": "#087f5b",
        "danger": "#c0364b",
        "entry_bg": "#fbfcfe",
        "entry_disabled_bg": "#eef2f7",
        "entry_fg": "#17233a",
        "entry_disabled_fg": "#94a3b8",
        "entry_border": "#d3ddea",
        "button_bg": "#f8fafc",
        "button_hover": "#eaf0f8",
        "button_fg": "#27364a",
        "button_border": "#d3ddea",
        "button_disabled_bg": "#f1f4f8",
        "button_disabled_fg": "#9aa8ba",
        "progress_trough": "#e2e8f1",
        "log_bg": "#fbfcfe",
        "log_border": "#d9e2ee",
        "scrollbar_bg": "#cbd5e3",
        "scrollbar_hover": "#a9b8cb",
        "scrollbar_trough": "#f1f4f8",
        "scrollbar_fg": "#52657e",
        "toggle_off": "#b9c5d5",
        "toggle_knob": "#ffffff",
        "tree_bg": "#fbfcfe",
        "tree_fg": "#27364a",
        "tree_border": "#d9e2ee",
        "tree_heading_bg": "#f0f4f9",
        "tree_heading_fg": "#52657e",
        "tree_select_bg": "#dfeaff",
        "tree_select_fg": "#17233a",
    },
}
DEFAULT_THEME = "dark"
if sys.platform.startswith("win"):
    FONT_FAMILY = "Segoe UI"
    MONO_FONT = "Consolas"
elif sys.platform == "darwin":
    FONT_FAMILY = "SF Pro Text"
    MONO_FONT = "Menlo"
else:
    FONT_FAMILY = "DejaVu Sans"
    MONO_FONT = "DejaVu Sans Mono"




class ThemeMixin:
    def _palette(self) -> dict[str, str]:
        return THEMES[self.theme_name]

    def _label_colors(self, role: str) -> tuple[str, str]:
        palette = self._palette()
        mapping = {
            "title": ("bg", "title"),
            "text": ("bg", "text"),
            "muted": ("bg", "text_muted"),
            "heading": ("bg", "heading"),
            "status": ("bg", "heading"),
            "percent": ("bg", "accent"),
            "card_text": ("surface", "text"),
            "card_muted": ("surface", "text_muted"),
            "card_heading": ("surface", "heading"),
            "card_status": ("surface", "heading"),
            "card_percent": ("surface", "accent"),
        }
        bg_key, fg_key = mapping.get(role, ("bg", "text"))
        return palette[bg_key], palette[fg_key]

    def set_theme(self, name: str) -> None:
        """Switch between the built-in ``dark`` and ``light`` themes."""
        if name not in THEMES:
            raise ValueError(f"Unknown theme: {name}")
        if name != self.theme_name:
            self.theme_name = name
            self._apply_theme()
            self._refresh_details()

    def _toggle_theme(self, _event=None):
        self.set_theme("light" if self.theme_name == "dark" else "dark")
        return "break"

    def _draw_theme_toggle(self) -> None:
        palette = self._palette()
        canvas = self.theme_canvas
        canvas.delete("all")
        canvas.configure(bg=palette["bg"])

        is_dark = self.theme_name == "dark"
        track = palette["accent"] if is_dark else palette["toggle_off"]
        knob = palette["toggle_knob"]

        # Pill-shaped track (x: 1..45, y: 3..21) with a circular knob.
        canvas.create_oval(1, 3, 19, 21, fill=track, outline=track)
        canvas.create_oval(27, 3, 45, 21, fill=track, outline=track)
        canvas.create_rectangle(10, 3, 36, 21, fill=track, outline=track)
        knob_x = 34 if is_dark else 12
        canvas.create_oval(
            knob_x - 7, 5, knob_x + 7, 19, fill=knob, outline=knob
        )

    def _style_download_button(self) -> None:
        palette = self._palette()
        if str(self.download_btn.cget("state")) == "disabled":
            self.download_btn.configure(
                bg=palette["accent_disabled"],
                fg="#ffffff",
                activebackground=palette["accent_disabled"],
                activeforeground="#ffffff",
                disabledforeground=palette["accent_disabled_fg"],
                cursor="arrow",
            )
        else:
            self.download_btn.configure(
                bg=palette["accent"],
                fg="#ffffff",
                activebackground=palette["accent_hover"],
                activeforeground="#ffffff",
                disabledforeground=palette["accent_disabled_fg"],
                cursor="hand2",
            )

    def _style_links_text(self) -> None:
        palette = self._palette()
        bg = palette["entry_disabled_bg"] if self.busy else palette["entry_bg"]
        fg = palette["entry_disabled_fg"] if self.busy else palette["entry_fg"]
        self.links_text.configure(
            bg=bg,
            fg=fg,
            insertbackground=fg,
            selectbackground=palette["accent"],
            selectforeground="#ffffff",
            highlightbackground=palette["entry_border"],
            highlightcolor=palette["accent"],
        )

    def _apply_theme(self) -> None:
        palette = self._palette()
        self.root.configure(bg=palette["bg"])

        style = self.style
        style.configure("TFrame", background=palette["bg"])
        style.configure("Card.TFrame", background=palette["surface"])

        style.configure(
            "TButton",
            font=(FONT_FAMILY, 9),
            padding=(11, 6),
            background=palette["button_bg"],
            foreground=palette["button_fg"],
            bordercolor=palette["button_border"],
            lightcolor=palette["button_border"],
            darkcolor=palette["button_border"],
            focuscolor=palette["accent"],
            relief="flat",
            borderwidth=1,
        )
        style.map(
            "TButton",
            background=[
                ("disabled", palette["button_disabled_bg"]),
                ("pressed", palette["button_hover"]),
                ("active", palette["button_hover"]),
            ],
            foreground=[("disabled", palette["button_disabled_fg"])],
            bordercolor=[
                ("disabled", palette["button_border"]),
                ("focus", palette["accent"]),
                ("active", palette["button_border"]),
            ],
            lightcolor=[
                ("disabled", palette["button_border"]),
                ("active", palette["button_border"]),
            ],
            darkcolor=[
                ("disabled", palette["button_border"]),
                ("active", palette["button_border"]),
            ],
        )

        style.configure("TMenubutton", **style.configure("TButton"), arrowcolor=palette["text"])
        style.map("TMenubutton", **style.map("TButton"))
        style.configure(
            "Danger.TButton",
            foreground=palette["danger"],
        )
        style.map(
            "Danger.TButton",
            background=[
                ("disabled", palette["button_disabled_bg"]),
                ("pressed", palette["button_hover"]),
                ("active", palette["button_hover"]),
            ],
            foreground=[
                ("disabled", palette["button_disabled_fg"]),
                ("active", palette["danger"]),
            ],
            bordercolor=[
                ("disabled", palette["button_border"]),
                ("focus", palette["danger"]),
                ("active", palette["danger"]),
            ],
        )

        style.configure(
            "TEntry",
            padding=(8, 6),
            fieldbackground=palette["entry_bg"],
            foreground=palette["entry_fg"],
            insertcolor=palette["entry_fg"],
            bordercolor=palette["entry_border"],
            lightcolor=palette["entry_border"],
            darkcolor=palette["entry_border"],
            selectbackground=palette["accent"],
            selectforeground="#ffffff",
            relief="flat",
            borderwidth=1,
        )
        style.map(
            "TEntry",
            fieldbackground=[
                ("disabled", palette["entry_disabled_bg"]),
                ("readonly", palette["entry_disabled_bg"]),
            ],
            foreground=[("disabled", palette["entry_disabled_fg"])],
            insertcolor=[("disabled", palette["entry_disabled_fg"])],
            bordercolor=[("focus", palette["accent"])],
            lightcolor=[("focus", palette["accent"])],
            darkcolor=[("focus", palette["accent"])],
        )

        style.configure(
            "TCombobox",
            font=(FONT_FAMILY, 10),
            padding=(7, 5),
            arrowsize=12,
            fieldbackground=palette["entry_bg"],
            background=palette["button_bg"],
            foreground=palette["entry_fg"],
            arrowcolor=palette["text"],
            bordercolor=palette["entry_border"],
            lightcolor=palette["entry_border"],
            darkcolor=palette["entry_border"],
            selectbackground=palette["entry_bg"],
            selectforeground=palette["entry_fg"],
            relief="flat",
            borderwidth=1,
        )
        style.map(
            "TCombobox",
            fieldbackground=[
                ("readonly", palette["entry_bg"]),
                ("disabled", palette["entry_disabled_bg"]),
            ],
            foreground=[
                ("readonly", palette["entry_fg"]),
                ("disabled", palette["entry_disabled_fg"]),
            ],
            selectbackground=[("readonly", palette["entry_bg"])],
            selectforeground=[("readonly", palette["entry_fg"])],
            background=[("active", palette["button_hover"])],
            arrowcolor=[("active", palette["accent"])],
            bordercolor=[("focus", palette["accent"])],
            lightcolor=[("focus", palette["accent"])],
            darkcolor=[("focus", palette["accent"])],
        )
        for option, value in (
            ("background", palette["tree_bg"]),
            ("foreground", palette["tree_fg"]),
            ("selectbackground", palette["accent"]),
            ("selectforeground", "#ffffff"),
        ):
            self.root.option_add(f"*TCombobox*Listbox.{option}", value)
        self.root.option_add(
            "*TCombobox*Listbox.font", (FONT_FAMILY, 10)
        )

        style.configure(
            "Horizontal.TProgressbar",
            troughcolor=palette["progress_trough"],
            background=palette["accent"],
            bordercolor=palette["progress_trough"],
            lightcolor=palette["accent"],
            darkcolor=palette["accent"],
            thickness=6,
            borderwidth=0,
        )

        style.configure(
            "Vertical.TScrollbar",
            background=palette["scrollbar_bg"],
            troughcolor=palette["scrollbar_trough"],
            bordercolor=palette["scrollbar_trough"],
            arrowcolor=palette["scrollbar_fg"],
            darkcolor=palette["scrollbar_bg"],
            lightcolor=palette["scrollbar_bg"],
            relief="flat",
            width=11,
            arrowsize=12,
        )
        style.map(
            "Vertical.TScrollbar",
            background=[
                ("pressed", palette["scrollbar_hover"]),
                ("active", palette["scrollbar_hover"]),
            ],
            darkcolor=[
                ("pressed", palette["scrollbar_hover"]),
                ("active", palette["scrollbar_hover"]),
            ],
            lightcolor=[
                ("pressed", palette["scrollbar_hover"]),
                ("active", palette["scrollbar_hover"]),
            ],
            arrowcolor=[("active", palette["text"])],
        )

        style.configure(
            "Queue.Treeview",
            background=palette["tree_bg"],
            fieldbackground=palette["tree_bg"],
            foreground=palette["tree_fg"],
            bordercolor=palette["tree_border"],
            lightcolor=palette["tree_border"],
            darkcolor=palette["tree_border"],
            borderwidth=0,
            relief="flat",
            rowheight=30,
            font=(FONT_FAMILY, 9),
        )
        style.map(
            "Queue.Treeview",
            background=[("selected", palette["tree_select_bg"])],
            foreground=[("selected", palette["tree_select_fg"])],
        )
        style.configure(
            "Queue.Treeview.Heading",
            background=palette["tree_heading_bg"],
            foreground=palette["tree_heading_fg"],
            bordercolor=palette["tree_border"],
            lightcolor=palette["tree_border"],
            darkcolor=palette["tree_border"],
            relief="flat",
            borderwidth=0,
            padding=(8, 7),
            font=(FONT_FAMILY, 9, "bold"),
        )
        style.map(
            "Queue.Treeview.Heading",
            background=[("active", palette["tree_heading_bg"])],
            foreground=[("active", palette["tree_heading_fg"])],
        )

        for widget, kind, role in self._themed:
            try:
                if not widget.winfo_exists():
                    continue
                if kind == "label":
                    bg, fg = self._label_colors(role)
                    widget.configure(bg=bg, fg=fg)
                elif kind == "checkbutton":
                    background = (
                        palette["surface"] if role == "card" else palette["bg"]
                    )
                    widget.configure(
                        bg=background,
                        fg=palette["text"],
                        activebackground=background,
                        activeforeground=palette["heading"],
                        selectcolor=palette["entry_bg"],
                        disabledforeground=palette["text_muted"],
                    )
                elif kind == "card":
                    widget.configure(
                        bg=palette["surface"],
                        highlightbackground=palette["border"],
                        highlightcolor=palette["border"],
                    )
                elif kind == "log_frame":
                    widget.configure(
                        bg=palette["log_bg"],
                        highlightbackground=palette["log_border"],
                        highlightcolor=palette["log_border"],
                    )
                elif kind == "log_text":
                    widget.configure(
                        bg=palette["log_bg"],
                        fg=palette["text"],
                        insertbackground=palette["text"],
                        selectbackground=palette["accent"],
                        selectforeground="#ffffff",
                    )
                elif kind == "queue_frame":
                    widget.configure(
                        bg=palette["tree_bg"],
                        highlightbackground=palette["tree_border"],
                        highlightcolor=palette["tree_border"],
                    )
                elif kind == "links_text":
                    bg = (
                        palette["entry_disabled_bg"]
                        if self.busy
                        else palette["entry_bg"]
                    )
                    fg = (
                        palette["entry_disabled_fg"]
                        if self.busy
                        else palette["entry_fg"]
                    )
                    widget.configure(
                        bg=bg,
                        fg=fg,
                        insertbackground=fg,
                        selectbackground=palette["accent"],
                        selectforeground="#ffffff",
                        highlightbackground=palette["entry_border"],
                        highlightcolor=palette["accent"],
                    )
            except tk.TclError:
                continue

        self.log_text.tag_configure("muted", foreground=palette["text_muted"])
        self.log_text.tag_configure("success", foreground=palette["success"])
        self.log_text.tag_configure("error", foreground=palette["danger"])

        self.tree.tag_configure("done", foreground=palette["success"])
        self.tree.tag_configure("failed", foreground=palette["danger"])
        self.tree.tag_configure("cancelled", foreground=palette["text_muted"])
        self.tree.tag_configure("running", foreground=palette["accent"])
        self.tree.tag_configure("pending", foreground=palette["tree_fg"])

        self._style_links_text()
        self._style_download_button()
        for menu in (self.tree_menu, self.folder_menu, self.name_menu):
            menu.configure(
                bg=palette["entry_bg"],
                fg=palette["entry_fg"],
                activebackground=palette["accent"],
                activeforeground="#ffffff",
                disabledforeground=palette["entry_disabled_fg"],
                selectcolor=palette["entry_fg"],
                relief="flat",
                borderwidth=1,
            )
        if hasattr(self, "theme_label"):
            self.theme_label.configure(
                text=t(
                    "gui.theme_dark"
                    if self.theme_name == "dark"
                    else "gui.theme_light"
                )
            )
        self._draw_theme_toggle()

    def _hover_download(self, entering: bool) -> None:
        if str(self.download_btn.cget("state")) == "disabled":
            return
        palette = self._palette()
        self.download_btn.configure(
            bg=palette["accent_hover"] if entering else palette["accent"]
        )
