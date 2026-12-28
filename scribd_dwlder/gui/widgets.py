"""Responsive workspace, controls, labels, keyboard focus and scrolling."""

from __future__ import annotations

import sys
import time
import tkinter as tk
from tkinter import ttk

from ..gui_state import QueueTask
from ..i18n import LANGUAGES, t
from ..models import APP_NAME
from .themes import FONT_FAMILY, MONO_FONT

MIN_WINDOW_WIDTH = 840
MIN_WINDOW_HEIGHT = 560
DEFAULT_WINDOW_WIDTH = 1000
DEFAULT_WINDOW_HEIGHT = 1000




class WidgetMixin:
    def _make_card(
        self, parent: tk.Misc, padding=(18, 16)
    ) -> tuple[tk.Frame, ttk.Frame]:
        """Create a bordered section with a consistently themed interior."""
        palette = self._palette()
        card = tk.Frame(
            parent,
            bg=palette["surface"],
            bd=0,
            highlightthickness=1,
            highlightbackground=palette["border"],
            highlightcolor=palette["border"],
        )
        self._themed.append((card, "card", ""))
        body = ttk.Frame(card, style="Card.TFrame", padding=padding)
        body.pack(fill="both", expand=True)
        return card, body

    def _card_frame(self, parent: tk.Misc, **kwargs) -> ttk.Frame:
        return ttk.Frame(parent, style="Card.TFrame", **kwargs)

    def _make_label(
        self, parent: tk.Misc, text: str, role: str = "text", **kwargs
    ) -> tk.Label:
        bg, fg = self._label_colors(role)
        label = tk.Label(parent, text=text, bg=bg, fg=fg, **kwargs)
        self._themed.append((label, "label", role))
        return label

    def _retranslate(self) -> None:
        if not hasattr(self, "tree"):
            return
        self.title_label.configure(text=t("gui.subtitle"))
        self.language_label.configure(text=t("gui.language"))
        self.links_heading_label.configure(text=t("gui.links_heading"))
        self.load_links_btn.configure(text=t("gui.load_links"))
        self.clear_draft_btn.configure(text=t("gui.clear_draft"))
        self.paste_btn.configure(text=t("gui.paste"))
        self.add_btn.configure(text=t("gui.add_queue"))
        self.links_hint_label.configure(text=t("gui.links_hint"))
        self.shared_folder_label.configure(text=t("gui.shared_folder"))
        self.browse_btn.configure(text=t("gui.browse"))
        self.set_folder_btn.configure(text=t("gui.set_folder"))
        self.use_shared_btn.configure(text=t("gui.use_shared"))
        self.set_name_btn.configure(text=t("gui.set_name"))
        self.default_name_btn.configure(text=t("gui.default_name"))
        self.remove_btn.configure(text=t("gui.remove"))
        self.clear_btn.configure(text=t("gui.clear"))
        self.tree.heading("link", text=t("gui.col_link"))
        self.tree.heading("folder", text=t("gui.col_folder"))
        self.tree.heading("filename", text=t("gui.col_filename"))
        self.tree.heading("status", text=t("gui.col_status"))
        self.tree.heading("progress", text=t("gui.col_progress"))
        self.cancel_btn.configure(text=t("gui.cancel"))
        self.pause_btn.configure(
            text=t("gui.resume") if self.paused else t("gui.pause")
        )
        self.remove_finished_btn.configure(text=t("gui.remove_finished"))
        self.copy_log_btn.configure(text=t("gui.copy_log"))
        self.save_log_btn.configure(text=t("gui.save_log"))
        self.notify_finished_check.configure(text=t("gui.notify_finished"))
        self.open_when_finished_check.configure(text=t("gui.open_when_finished"))
        self.advanced_toggle_btn.configure(text=self._advanced_toggle_text())
        self.advanced_parallel_label.configure(text=t("gui.advanced_parallel"))
        self.advanced_workers_label.configure(text=t("gui.advanced_workers"))
        self.advanced_batch_label.configure(text=t("gui.advanced_batch"))
        self.advanced_browser_label.configure(text=t("gui.advanced_browser"))
        self.advanced_browse_btn.configure(text=t("gui.browse"))
        self.advanced_keep_temp_check.configure(
            text=t("gui.advanced_keep_temp")
        )
        self.open_pdf_btn.configure(text=t("gui.open_pdf"))
        self.open_folder_btn.configure(text=t("gui.open_folder"))
        self.merge_btn.configure(text=t("gui.merge_selected"))
        self.footer_hint_label.configure(text=t("gui.footer_hint"))
        self.activity_label.configure(text=t("gui.activity"))
        self.theme_label.configure(
            text=t(
                "gui.theme_dark"
                if self.theme_name == "dark"
                else "gui.theme_light"
            )
        )
        self._update_status()
        self._show_processed(float(self.progress["value"]))
        for task in self.tasks:
            self._refresh_task_row(task)
        self._render_log_entries()
        self.root.after_idle(self._arrange_workspace)
        self._update_queue_controls()
        self._update_footer_buttons()

    def _configure_window(self) -> None:
        self.root.title(APP_NAME)
        self.root.configure(bg=self._palette()["bg"])
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        available_w = max(1, screen_w - 40)
        available_h = max(1, screen_h - 80)
        min_width = min(MIN_WINDOW_WIDTH, available_w)
        min_height = min(MIN_WINDOW_HEIGHT, available_h)
        self.root.minsize(min_width, min_height)
        try:
            dpi = float(self.root.winfo_fpixels("1i"))
            if dpi > 0:
                self.root.tk.call("tk", "scaling", dpi / 72.0)
        except Exception:
            pass

        self.style = ttk.Style(self.root)
        # "clam" exposes the styling options used by both palettes.
        self.style.theme_use("clam")

        width, height = DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT
        window = self._saved_settings.get("window")
        if isinstance(window, dict):
            try:
                saved_w = int(window.get("width", width))
                saved_h = int(window.get("height", height))
            except (TypeError, ValueError):
                saved_w = saved_h = 0
            if saved_w > 0 and saved_h > 0:
                width, height = saved_w, saved_h
        width = min(max(width, min_width), available_w)
        height = min(max(height, min_height), available_h)
        x = max(0, (screen_w - width) // 2)
        y = max(0, (available_h - height) // 3)
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self, commands) -> None:
        # Keep transfer and PDF actions stationary while the workspace scrolls.
        self.root.grid_rowconfigure(0, weight=1)
        self.root.grid_columnconfigure(0, weight=1)
        view = self.workspace_view = tk.Canvas(self.root, highlightthickness=0, bd=0)
        view.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(self.root, command=view.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        sideways = ttk.Scrollbar(self.root, orient="horizontal", command=view.xview)
        sideways.grid(row=1, column=0, sticky="ew")
        sideways.grid_remove()
        view.configure(yscrollcommand=scroll.set, xscrollcommand=sideways.set)
        outer = ttk.Frame(view, padding=(12, 10))
        item = view.create_window(0, 0, window=outer, anchor="nw")
        dock = ttk.Frame(self.root, padding=(12, 0, 12, 8))
        dock.grid(row=2, column=0, columnspan=2, sticky="ew")
        dock.grid_columnconfigure(0, weight=1)
        outer.grid_columnconfigure(0, weight=1)
        outer.grid_rowconfigure(2, weight=3)  # download queue
        outer.grid_rowconfigure(4, weight=2)  # activity log

        # Brand header, language selector, and theme toggle.
        header = ttk.Frame(outer)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        header.grid_columnconfigure(0, weight=1)
        brand = ttk.Frame(header)
        brand.grid(row=0, column=0, sticky="w")
        palette = self._palette()
        self.brand_icon = tk.Label(
            brand,
            text="S",
            width=2,
            bg=palette["accent"],
            fg="#ffffff",
            font=(FONT_FAMILY, 18, "bold"),
            padx=3,
            pady=3,
        )
        self._themed.append((self.brand_icon, "brand_icon", ""))
        self.brand_icon.pack(side="left")
        title_col = ttk.Frame(brand)
        title_col.pack(side="left", padx=(14, 0))
        self._make_label(
            title_col,
            APP_NAME,
            "title",
            font=(FONT_FAMILY, 21, "bold"),
        ).pack(anchor="w")
        self.title_label = self._make_label(
            title_col,
            t("gui.subtitle"),
            "muted",
            font=(FONT_FAMILY, 10),
        )
        self.title_label.pack(anchor="w", pady=(3, 0))

        controls = ttk.Frame(header)
        controls.grid(row=0, column=1, sticky="ne", padx=(20, 0))
        lang_row = ttk.Frame(controls)
        lang_row.pack(anchor="e")
        self.language_label = self._make_label(
            lang_row,
            t("gui.language"),
            "muted",
            font=(FONT_FAMILY, 9),
        )
        self.language_label.pack(side="left", padx=(0, 8))
        self.language_combo = ttk.Combobox(
            lang_row,
            textvariable=self.language_var,
            values=list(LANGUAGES.values()),
            state="readonly",
            width=10,
            font=(FONT_FAMILY, 9),
        )
        self.language_combo.pack(side="left")
        self.language_combo.bind("<<ComboboxSelected>>", self._on_language_selected)
        toggle = ttk.Frame(controls)
        toggle.pack(anchor="e", pady=(8, 0))
        self.theme_canvas = tk.Canvas(
            toggle,
            width=46,
            height=24,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
            takefocus=1,
        )
        self.theme_canvas.pack(side="left")
        self.theme_label = self._make_label(
            toggle,
            t("gui.theme_dark" if self.theme_name == "dark" else "gui.theme_light"),
            "text",
            font=(FONT_FAMILY, 9, "bold"),
            cursor="hand2",
        )
        self.theme_label.pack(side="left", padx=(8, 0))
        self.theme_canvas.bind("<Button-1>", self._toggle_theme)
        self.theme_canvas.bind("<space>", self._toggle_theme)
        self.theme_canvas.bind("<Return>", self._toggle_theme)
        self.theme_label.bind("<Button-1>", self._toggle_theme)

        # Source links, shared destination, and completion preferences.
        source_card, source = self._make_card(outer)
        source_card.grid(row=1, column=0, sticky="ew")
        source.grid_columnconfigure(0, weight=1)
        links_header = self._card_frame(source)
        links_header.grid(row=0, column=0, sticky="ew")
        links_header.grid_columnconfigure(0, weight=1)
        self.links_heading_label = self._make_label(
            links_header,
            t("gui.links_heading"),
            "card_heading",
            font=(FONT_FAMILY, 11, "bold"),
        )
        self.links_heading_label.grid(row=0, column=0, sticky="w")
        self.load_links_btn = ttk.Button(
            links_header,
            text=t("gui.load_links"),
            command=commands._load_links,
        )
        self.clear_draft_btn = ttk.Button(
            links_header, text=t("gui.clear_draft"), command=commands._clear_draft
        )
        self.clear_draft_btn.grid(row=0, column=1, padx=(0, 6))
        self.load_links_btn.grid(row=0, column=2, sticky="e")

        links_row = self._card_frame(source)
        links_row.grid(row=1, column=0, sticky="ew", pady=(8, 5))
        links_row.grid_columnconfigure(0, weight=1)
        self.links_text = tk.Text(
            links_row,
            height=2,
            wrap="none",
            font=(FONT_FAMILY, 10),
            bg=palette["entry_bg"],
            fg=palette["entry_fg"],
            insertbackground=palette["entry_fg"],
            selectbackground=palette["accent"],
            selectforeground="#ffffff",
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=palette["entry_border"],
            highlightcolor=palette["accent"],
            padx=10,
            pady=8,
            undo=True,
        )
        self._themed.append((self.links_text, "links_text", ""))
        self.links_text.grid(row=0, column=0, sticky="ew")
        self.links_text.bind("<Control-Return>", self._on_links_ctrl_enter)
        self.links_text.bind("<<Modified>>", self._draft_changed)
        links_btns = self._card_frame(links_row)
        links_btns.grid(row=0, column=1, sticky="n", padx=(10, 0))
        self.paste_btn = ttk.Button(
            links_btns, text=t("gui.paste"), width=15, command=commands._paste_links
        )
        self.paste_btn.pack(fill="x")
        self.add_btn = ttk.Button(
            links_btns,
            text=t("gui.add_queue"),
            width=15,
            command=commands._add_links_clicked,
        )
        self.add_btn.pack(fill="x", pady=(7, 0))
        self.links_hint_label = self._make_label(
            source,
            t("gui.links_hint"),
            "card_muted",
            font=(FONT_FAMILY, 9),
            justify="left",
            wraplength=700,
        )
        self.links_hint_label.grid(row=2, column=0, sticky="ew")
        source.bind(
            "<Configure>",
            lambda event: self.links_hint_label.configure(
                wraplength=max(200, event.width)
            ),
        )

        self.shared_folder_label = self._make_label(
            source,
            t("gui.shared_folder"),
            "card_heading",
            font=(FONT_FAMILY, 9, "bold"),
        )
        self.shared_folder_label.grid(row=3, column=0, sticky="w", pady=(12, 0))
        out_row = self._card_frame(source)
        out_row.grid(row=4, column=0, sticky="ew", pady=(5, 0))
        out_row.grid_columnconfigure(0, weight=1)
        self.shared_entry = ttk.Entry(
            out_row, textvariable=self.shared_folder_var, font=(FONT_FAMILY, 10)
        )
        self.shared_entry.grid(row=0, column=0, sticky="ew")
        self.browse_btn = ttk.Button(
            out_row, text=t("gui.browse"), width=10, command=commands._browse_shared_folder
        )
        self.browse_btn.grid(row=0, column=1, padx=(8, 0))

        completion_opts = self._card_frame(source)
        completion_opts.grid(row=5, column=0, sticky="w", pady=(10, 0))
        check_style = {
            "variable": self.notify_finished_var,
            "font": (FONT_FAMILY, 9),
            "bd": 0,
            "highlightthickness": 0,
            "cursor": "hand2",
        }
        self.notify_finished_check = tk.Checkbutton(
            completion_opts, text=t("gui.notify_finished"), **check_style
        )
        self._themed.append((self.notify_finished_check, "checkbutton", "card"))
        self.notify_finished_check.pack(side="left")
        open_style = dict(check_style)
        open_style["variable"] = self.open_when_finished_var
        self.open_when_finished_check = tk.Checkbutton(
            completion_opts, text=t("gui.open_when_finished"), **open_style
        )
        self._themed.append((self.open_when_finished_check, "checkbutton", "card"))
        self.open_when_finished_check.pack(side="left", padx=(18, 0))

        # Queue editing tools and the document table.
        queue_card, queue_body = self._make_card(outer, padding=(16, 14))
        queue_card.grid(row=2, column=0, sticky="nsew", pady=(12, 0))
        queue_body.grid_columnconfigure(0, weight=1)
        queue_body.grid_rowconfigure(3, weight=1)
        queue_header = self._card_frame(queue_body)
        queue_header.grid(row=0, column=0, sticky="ew")
        queue_header.grid_columnconfigure(0, weight=1)
        self.queue_label = self._make_label(
            queue_header,
            t("gui.queue_title", total=0),
            "card_heading",
            font=(FONT_FAMILY, 11, "bold"),
        )
        self.queue_label.grid(row=0, column=0, sticky="w")
        queue_cleanup = self._card_frame(queue_header)
        queue_cleanup.grid(row=0, column=1, sticky="e")
        self.remove_btn = ttk.Button(
            queue_cleanup,
            text=t("gui.remove"),
            width=7,
            style="Danger.TButton",
            command=commands._remove_selected,
        )
        self.remove_btn.pack(side="left")
        self.cancel_selected_btn = ttk.Button(
            queue_cleanup, style="Danger.TButton", command=commands._cancel_selected_downloads
        )
        self.remove_finished_btn = ttk.Button(
            queue_cleanup,
            text=t("gui.remove_finished"),
            command=commands._remove_finished,
        )
        self.remove_finished_btn.pack(side="left", padx=(6, 0))
        self.clear_btn = ttk.Button(
            queue_cleanup,
            text=t("gui.clear"),
            width=6,
            style="Danger.TButton",
            command=commands._clear_tasks,
        )
        self.clear_btn.pack(side="left", padx=(6, 0))

        tools_row = self._card_frame(queue_body)
        tools_row.grid(row=1, column=0, sticky="ew", pady=(10, 10))
        tools_row.grid_columnconfigure(0, weight=1)
        selection_tools = self._card_frame(tools_row)
        selection_tools.grid(row=0, column=0, sticky="w")
        self.set_folder_btn = ttk.Button(
            selection_tools,
            text=t("gui.set_folder"),
            width=11,
            command=commands._set_selected_folder,
        )
        self.set_folder_btn.pack(side="left")
        self.use_shared_btn = ttk.Button(
            selection_tools,
            text=t("gui.use_shared"),
            width=10,
            command=commands._use_shared_folder,
        )
        self.use_shared_btn.pack(side="left", padx=(6, 0))
        self.set_name_btn = ttk.Button(
            selection_tools,
            text=t("gui.set_name"),
            width=11,
            command=commands._set_selected_name,
        )
        self.set_name_btn.pack(side="left", padx=(6, 0))
        self.default_name_btn = ttk.Button(
            selection_tools,
            text=t("gui.default_name"),
            width=12,
            command=commands._default_selected_name,
        )
        self.default_name_btn.pack(side="left", padx=(6, 0))

        maintenance_tools = self._card_frame(tools_row)
        maintenance_tools.grid(row=0, column=1, sticky="e", padx=(12, 0))
        self.retry_failed_btn = ttk.Button(
            maintenance_tools,
            text=t("gui.retry_failed"),
            command=commands._retry_failed,
        )
        self.retry_failed_btn.pack(side="left")
        self.restart_cancelled_btn = ttk.Button(
            maintenance_tools,
            text=t("gui.restart_cancelled"),
            command=commands._restart_cancelled,
        )
        self.restart_cancelled_btn.pack(side="left", padx=(6, 0))
        self.advanced_toggle_btn = ttk.Button(
            maintenance_tools,
            text=self._advanced_toggle_text(),
            command=commands._toggle_advanced,
        )
        self.advanced_toggle_btn.pack(side="left", padx=(6, 0))

        self.advanced_frame = self._card_frame(queue_body)
        self.advanced_frame.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        adv_top = self._card_frame(self.advanced_frame)
        adv_top.pack(fill="x")
        small_label_font = (FONT_FAMILY, 9)
        self.advanced_parallel_label = self._make_label(
            adv_top,
            t("gui.advanced_parallel"),
            "card_muted",
            font=small_label_font,
        )
        self.advanced_parallel_label.pack(side="left")
        self.advanced_parallel_entry = ttk.Entry(
            adv_top, textvariable=self.parallel_var, width=5, font=small_label_font
        )
        self.advanced_parallel_entry.pack(side="left", padx=(5, 14))
        self.advanced_workers_label = self._make_label(
            adv_top,
            t("gui.advanced_workers"),
            "card_muted",
            font=small_label_font,
        )
        self.advanced_workers_label.pack(side="left")
        self.advanced_workers_entry = ttk.Entry(
            adv_top, textvariable=self.workers_var, width=5, font=small_label_font
        )
        self.advanced_workers_entry.pack(side="left", padx=(5, 14))
        self.advanced_batch_label = self._make_label(
            adv_top,
            t("gui.advanced_batch"),
            "card_muted",
            font=small_label_font,
        )
        self.advanced_batch_label.pack(side="left")
        self.advanced_batch_entry = ttk.Entry(
            adv_top, textvariable=self.batch_size_var, width=5, font=small_label_font
        )
        self.advanced_batch_entry.pack(side="left", padx=(5, 0))
        adv_bottom = self._card_frame(self.advanced_frame)
        adv_bottom.pack(fill="x", pady=(7, 0))
        self.advanced_browser_label = self._make_label(
            adv_bottom,
            t("gui.advanced_browser"),
            "card_muted",
            font=small_label_font,
        )
        self.advanced_browser_label.pack(side="left")
        self.advanced_browser_entry = ttk.Entry(
            adv_bottom, textvariable=self.browser_var, font=small_label_font
        )
        self.advanced_browser_entry.pack(
            side="left", fill="x", expand=True, padx=(5, 6)
        )
        self.advanced_browse_btn = ttk.Button(
            adv_bottom,
            text=t("gui.browse"),
            command=commands._browse_advanced_browser,
        )
        self.advanced_browse_btn.pack(side="left")
        self.advanced_keep_temp_check = tk.Checkbutton(
            adv_bottom, text=t("gui.advanced_keep_temp"), **check_style
        )
        self._themed.append(
            (self.advanced_keep_temp_check, "checkbutton", "card")
        )
        self.advanced_keep_temp_check.configure(variable=self.keep_temp_var)
        self.advanced_keep_temp_check.pack(side="left", padx=(12, 0))
        self.advanced_frame.grid_remove()

        queue_frame = tk.Frame(
            queue_body,
            bg=palette["tree_bg"],
            highlightbackground=palette["tree_border"],
            highlightthickness=1,
        )
        self._themed.append((queue_frame, "queue_frame", ""))
        queue_frame.grid(row=3, column=0, sticky="nsew")
        queue_frame.grid_rowconfigure(0, weight=1)
        queue_frame.grid_columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(
            queue_frame,
            columns=("num", "link", "folder", "filename", "status", "progress"),
            show="headings",
            selectmode="extended",
            height=3,
            style="Queue.Treeview",
        )
        self.tree.heading("num", text="#")
        self.tree.heading("link", text=t("gui.col_link"))
        self.tree.heading("folder", text=t("gui.col_folder"))
        self.tree.heading("filename", text=t("gui.col_filename"))
        self.tree.heading("status", text=t("gui.col_status"))
        self.tree.heading("progress", text=t("gui.col_progress"))
        self.tree.column("num", width=38, minwidth=32, stretch=False, anchor="center")
        self.tree.column("link", width=250, minwidth=130, stretch=True, anchor="w")
        self.tree.column("folder", width=195, minwidth=100, stretch=True, anchor="w")
        self.tree.column("filename", width=155, minwidth=110, stretch=True, anchor="w")
        self.tree.column("status", width=130, minwidth=105, stretch=False, anchor="w")
        self.tree.column("progress", width=70, minwidth=58, stretch=False, anchor="center")
        self.tree_scroll = ttk.Scrollbar(
            queue_frame, orient="vertical", command=self.tree.yview
        )
        self.tree.configure(yscrollcommand=self.tree_scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew", padx=(1, 0), pady=1)
        self.tree_scroll.grid(row=0, column=1, sticky="ns", pady=1)
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._on_tree_select())
        self.tree.bind("<Double-1>", self._on_tree_double_click)
        self.tree.bind("<Delete>", lambda _e: self._remove_selected())
        self.tree_menu = tk.Menu(self.root, tearoff=0)
        self.tree.bind("<Button-3>", self._on_tree_right_click)
        if sys.platform == "darwin":
            self.tree.bind("<Button-2>", self._on_tree_right_click)

        # Download controls, overall progress, and current status.
        transfer_card, transfer = self._make_card(dock, padding=(12, 8))
        transfer_card.grid(row=0, column=0, sticky="ew", pady=(4, 0))
        transfer.grid_columnconfigure(0, weight=1)
        action_row = self._card_frame(transfer)
        action_row.grid(row=0, column=0, sticky="ew")
        action_row.grid_columnconfigure(4, weight=1)
        self.download_btn = tk.Button(
            action_row,
            text=t("gui.download_pending"),
            command=commands.start_download,
            bg=palette["accent"],
            fg="#ffffff",
            activebackground=palette["accent_hover"],
            activeforeground="#ffffff",
            disabledforeground=palette["accent_disabled_fg"],
            relief="flat",
            bd=0,
            padx=24,
            pady=9,
            font=(FONT_FAMILY, 10, "bold"),
            cursor="hand2",
        )
        self._themed.append((self.download_btn, "download", ""))
        self.download_btn.grid(row=0, column=0, sticky="w")
        self.download_btn.bind("<Enter>", lambda _e: self._hover_download(True))
        self.download_btn.bind("<Leave>", lambda _e: self._hover_download(False))
        self.download_selected_btn = ttk.Button(
            action_row,
            text=t("gui.download_selected"),
            command=commands.start_selected_download,
        )
        self.download_selected_btn.grid(row=0, column=1, padx=(10, 0), sticky="w")
        self.download_selected_btn.state(["disabled"])
        self.cancel_btn = ttk.Button(
            action_row,
            text=t("gui.cancel"),
            command=commands.cancel_download,
        )
        self.cancel_btn.grid(row=0, column=2, padx=(16, 0))
        self.cancel_btn.state(["disabled"])
        self.pause_btn = ttk.Button(
            action_row,
            text=t("gui.pause"),
            command=commands.toggle_pause,
        )
        self.pause_btn.grid(row=0, column=3, padx=(6, 0))
        self.pause_btn.state(["disabled"])
        meter = self._card_frame(transfer)
        meter.grid(row=2, column=0, sticky="ew", pady=(4, 0))
        meter.grid_columnconfigure(0, weight=1)
        self.percent_label = self._make_label(
            meter,
            t("gui.processed", percent=0),
            "card_percent",
            font=(FONT_FAMILY, 10, "bold"),
        )
        self.percent_label.grid(row=0, column=1, sticky="e", padx=(10, 0))

        self.queued_only_btn = ttk.Button(
            transfer, command=lambda: commands.start_download(queued_only=True)
        )
        self.queued_only_btn.grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.progress = ttk.Progressbar(
            meter, mode="determinate", maximum=100.0, value=0.0
        )
        self.progress.grid(row=0, column=0, sticky="ew")
        self.status_label = self._make_label(
            transfer,
            self._status_spec(),
            "card_status",
            font=(FONT_FAMILY, 9),
            anchor="w",
        )
        self.status_label.grid(row=3, column=0, sticky="ew", pady=(4, 0))
        transfer.bind("<Configure>", lambda event: self.status_label.configure(
            wraplength=max(200, event.width - 32), justify="left"
        ))

        # Activity log.
        activity_card, activity = self._make_card(outer, padding=(14, 12))
        activity_card.grid(row=4, column=0, sticky="nsew", pady=(12, 0))
        activity.grid_columnconfigure(0, weight=1)
        activity.grid_rowconfigure(1, weight=1, minsize=90)
        activity_header = self._card_frame(activity)
        activity_header.grid(row=0, column=0, sticky="ew", pady=(0, 9))
        activity_header.grid_columnconfigure(0, weight=1)
        self.activity_label = self._make_label(
            activity_header,
            t("gui.activity"),
            "card_heading",
            font=(FONT_FAMILY, 11, "bold"),
        )
        self.activity_label.grid(row=0, column=0, sticky="w")
        log_btns = self._card_frame(activity_header)
        log_btns.grid(row=0, column=1, sticky="e")
        self.copy_log_btn = ttk.Button(
            log_btns, text=t("gui.copy_log"), command=commands._copy_log
        )
        self.copy_log_btn.pack(side="left")
        self.save_log_btn = ttk.Button(
            log_btns, text=t("gui.save_log"), command=commands._save_log
        )
        self.save_log_btn.pack(side="left", padx=(6, 0))
        log_frame = tk.Frame(
            activity,
            bg=palette["log_bg"],
            highlightbackground=palette["log_border"],
            highlightthickness=1,
        )
        self._themed.append((log_frame, "log_frame", ""))
        log_frame.grid(row=1, column=0, sticky="nsew")
        log_frame.grid_rowconfigure(0, weight=1)
        log_frame.grid_columnconfigure(0, weight=1)
        self.log_text = tk.Text(
            log_frame,
            height=4,
            state="disabled",
            wrap="word",
            font=(MONO_FONT, 9),
            bg=palette["log_bg"],
            fg=palette["text"],
            insertbackground=palette["text"],
            selectbackground=palette["accent"],
            selectforeground="#ffffff",
            relief="flat",
            bd=0,
            highlightthickness=0,
            padx=10,
            pady=8,
            cursor="arrow",
            spacing1=2,
            spacing3=2,
        )
        self._themed.append((self.log_text, "log_text", ""))
        self.log_scroll = ttk.Scrollbar(
            log_frame, orient="vertical", command=self.log_text.yview
        )
        self.log_text.configure(yscrollcommand=self.log_scroll.set)
        self.log_text.grid(row=0, column=0, sticky="nsew")
        self.log_scroll.grid(row=0, column=1, sticky="ns")

        # Finished-PDF actions and usage hint.
        footer = ttk.Frame(dock)
        footer.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        footer.grid_columnconfigure(2, weight=1)
        self.open_pdf_btn = ttk.Button(
            footer, text=t("gui.open_pdf"), width=12, command=commands._open_pdf
        )
        self.open_pdf_btn.grid(row=0, column=0, sticky="w")
        self.open_pdf_btn.state(["disabled"])
        self.open_folder_btn = ttk.Button(
            footer, text=t("gui.open_folder"), width=13, command=commands._open_folder
        )
        self.open_folder_btn.grid(row=0, column=1, padx=(8, 0), sticky="w")
        self.merge_btn = ttk.Button(
            footer,
            text=t("gui.merge_selected"),
            width=22,
            command=commands._merge_selected,
        )
        self.merge_btn.grid(row=0, column=2, padx=(8, 0), sticky="w")
        self.merge_btn.state(["disabled"])
        self.footer_hint_label = self._make_label(
            footer,
            t("gui.footer_hint"),
            "muted",
            font=(FONT_FAMILY, 9),
        )
        self.footer_hint_label.grid(row=0, column=3, sticky="e")

        def arrange(_event=None):
            width = view.winfo_width()
            needed = selection_tools.winfo_reqwidth() + maintenance_tools.winfo_reqwidth() + 84
            stacked = needed > width
            if int(maintenance_tools.grid_info()["row"]) != int(stacked):
                maintenance_tools.grid_configure(
                    row=int(stacked), column=int(not stacked), sticky="w" if stacked else "e",
                    padx=0 if stacked else (12, 0), pady=(5, 0) if stacked else 0,
                )
            full_width = max(width, outer.winfo_reqwidth())
            full_height = max(view.winfo_height(), outer.winfo_reqheight())
            view.itemconfigure(item, width=full_width, height=full_height)
            view.configure(scrollregion=(0, 0, full_width, full_height))
            if full_width > width:
                sideways.grid()
            else:
                sideways.grid_remove()
            buttons = (self.download_btn, self.download_selected_btn, self.cancel_btn,
                       self.pause_btn)
            wrap = sum(b.winfo_reqwidth() for b in buttons) + 100 > width
            for i, button in enumerate(buttons[2:4]):
                if int(button.grid_info()["row"]) != int(wrap):
                    button.grid_configure(row=int(wrap), column=i if wrap else i + 2)
            if footer.winfo_reqwidth() > width and self.footer_hint_label.winfo_manager():
                self.footer_hint_label.grid_remove()
            elif (not self.footer_hint_label.winfo_manager()
                  and footer.winfo_reqwidth() + self.footer_hint_label.winfo_reqwidth() + 24 < width):
                self.footer_hint_label.grid()
            if self.tasks and _event and _event.widget is view:
                self.root.after_idle(self._show_queue)

        def scroll_workspace(event):
            if isinstance(event.widget, (tk.Text, ttk.Treeview, ttk.Combobox)):
                return
            direction = -1 if event.num == 4 or (event.num != 5 and event.delta > 0) else 1
            view.yview_scroll(direction, "units")

        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.root.bind(sequence, scroll_workspace, add="+")
        self._arrange_workspace = arrange
        view.bind("<Configure>", arrange)
        outer.bind("<Configure>", arrange)
        self.root.bind("<FocusIn>", self._reveal_focus, add="+")
        self._append_log_key("gui.ready_log", tag="muted")

    def _reveal_focus(self, event) -> None:
        widget = event.widget
        view = self.workspace_view
        if not str(widget).startswith(str(view) + "."):
            return
        for axis in ("x", "y"):
            origin = getattr(widget, "winfo_root" + axis)() - getattr(view, "winfo_root" + axis)()
            size = "width" if axis == "x" else "height"
            end = origin + getattr(widget, "winfo_" + size)()
            limit = getattr(view, "winfo_" + size)()
            delta = origin if origin < 0 else max(0, end - limit)
            if delta:
                full = view.bbox("all")[2 if axis == "x" else 3]
                shift = getattr(view, "canvas" + axis)(0)
                getattr(view, axis + "view_moveto")((shift + delta) / max(1, full))

    def _show_queue(self) -> None:
        view = self.workspace_view
        start = self.tree.winfo_rooty() - view.winfo_rooty()
        if start < 0 or start + 80 > view.winfo_height():
            offset = view.canvasy(0) + start - view.winfo_height() + 110
            view.yview_moveto(max(0, offset) / max(1, view.bbox("all")[3]))

    def _insert_log_line(
        self, stamp: str, message: str, tag: str | None = None
    ) -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert(
            "end", f"[{stamp}] {message}\n", (tag,) if tag else ()
        )
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _append_log(self, message: str, tag: str | None = None) -> None:
        stamp = time.strftime("%H:%M:%S")
        tags = (tag,) if tag else ()
        self._log_entries.append((stamp, str(message), tags))
        self._insert_log_line(stamp, str(message), tag)

    def _append_log_key(
        self, key: str, tag: str | None = None, **kwargs
    ) -> None:
        self._append_log_factory(lambda: t(key, **kwargs), tag=tag)

    def _append_log_factory(self, factory, tag: str | None = None) -> None:
        stamp = time.strftime("%H:%M:%S")
        tags = (tag,) if tag else ()
        self._log_entries.append((stamp, factory, tags))
        self._insert_log_line(stamp, factory(), tag)

    def _render_log_entries(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        for stamp, item, tags in self._log_entries:
            message = item() if callable(item) else str(item)
            self.log_text.insert(
                "end", f"[{stamp}] {message}\n", tags
            )
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def _clear_log(self) -> None:
        self._log_entries.clear()
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def _set_status_text(self, text: str) -> None:
        self._status_spec = lambda: text
        self.status_label.configure(text=text)

    def _set_status_key(self, key: str, **kwargs) -> None:
        self._status_spec = lambda: t(key, **kwargs)
        self.status_label.configure(text=self._status_spec())

    def _update_status(self) -> None:
        try:
            self.status_label.configure(text=self._status_spec())
        except tk.TclError:
            pass

    def _show_processed(self, percent: float) -> None:
        percent = max(0.0, min(100.0, float(percent)))
        self.progress["value"] = percent
        self.percent_label.configure(text=t("gui.processed", percent=round(percent)))

    def _set_progress(self, percent: float, message: str) -> None:
        self._show_processed(percent)
        self._set_status_text(message)

    def _advanced_toggle_text(self) -> str:
        arrow = " ▾" if self.advanced_visible else " ▸"
        return t("gui.advanced") + arrow

    def _toggle_advanced(self) -> None:
        self.advanced_visible = not self.advanced_visible
        if self.advanced_visible:
            self.advanced_frame.grid()
        else:
            self.advanced_frame.grid_remove()
        self.advanced_toggle_btn.configure(text=self._advanced_toggle_text())
        self.root.update_idletasks()
        self._arrange_workspace()
        self.root.after_idle(self._show_queue)

    def _task_dest_display(self, task: QueueTask) -> str:
        if task.status == "Done" and task.result_path is not None:
            return str(task.result_path.parent)
        if task.custom_dir:
            return t("gui.custom_folder", path=task.custom_dir)
        return self._shared_folder_text()

    def _task_filename_display(self, task: QueueTask) -> str:
        if task.status == "Done" and task.result_path is not None:
            return task.result_path.name
        if task.custom_name:
            return f"{task.custom_name}.pdf"
        return t("gui.default_name_label")

    def _task_tag(self, task: QueueTask) -> str:
        if task.status == "Done":
            return "done"
        if task.status == "Failed":
            return "failed"
        if task.status == "Cancelled":
            return "cancelled"
        if task.status == "Running":
            return "running"
        return "pending"

    def _refresh_task_row(self, task: QueueTask) -> None:
        if not hasattr(self, "tree"):
            return
        iid = str(task.id)
        if not self.tree.exists(iid):
            return
        if task.status == "Pending":
            status_text = t("gui.queued")
            progress_text = "0%"
        elif task.status == "Running":
            status_text = task.message or t("gui.status_running")
            progress_text = f"{task.progress:.0f}%"
        elif task.status == "Done":
            status_text = t("gui.status_done")
            progress_text = "100%"
        elif task.status == "Failed":
            status_text = t("gui.status_failed")
            progress_text = f"{task.progress:.0f}%"
        elif task.status == "Cancelled":
            status_text = t("gui.status_cancelled")
            progress_text = f"{task.progress:.0f}%"
        else:
            status_text = task.status
            progress_text = f"{task.progress:.0f}%"
        request = self.item_cancel_events.get(task.id)
        if (request is not None and task.status in ("Pending", "Running")
                and (request.is_set() or self.cancel_event.is_set())):
            status_text = t("gui.cancelling")
        self.tree.item(
            iid,
            values=(
                task.id,
                task.url,
                self._task_dest_display(task),
                self._task_filename_display(task),
                status_text,
                progress_text,
            ),
            tags=(self._task_tag(task),),
        )

    def _draft_changed(self, _event) -> None:
        if self.links_text.edit_modified():
            self.links_text.edit_modified(False)
            self._update_start_controls()

    def _update_start_controls(self) -> None:
        idle = not self.busy and not self._pdf_operation_busy
        pending = len(self._download_targets())
        review = self._draft_review()
        new = len(review.links)
        draft = bool(new or review.duplicates or review.rejected)
        count = pending + new if new or not draft else 0
        caption = t("gui.add_download" if draft else "gui.download_pending")
        self.download_btn.configure(
            text=f"{caption} ({count})", state="normal" if idle and count else "disabled"
        )
        self._style_download_button()
        if draft and pending and idle:
            self.queued_only_btn.configure(text=f"{t('gui.queued_only')} ({pending})")
            self.queued_only_btn.grid()
        else:
            self.queued_only_btn.grid_remove()
        self.links_hint_label.configure(text=t(
            "gui.draft_preview", new=new, pending=pending,
            duplicates=review.duplicates, rejected=len(review.rejected),
        ) if draft else t("gui.links_hint"))
        self.add_btn.state(["!disabled" if idle and draft else "disabled"])
        self.clear_draft_btn.state(["!disabled" if idle and draft else "disabled"])
        self.paste_btn.configure(default="active" if idle and not draft and not pending else "normal")

    def _update_queue_controls(self) -> None:
        if not hasattr(self, "tree"):
            return
        total = len(self.tasks)
        finished = sum(1 for task in self.tasks if task.status == "Done")
        if total and finished:
            text = t("gui.queue_title_done", total=total, finished=finished)
        else:
            text = t("gui.queue_title", total=total)
        self.queue_label.configure(text=text)

        selected = self._selected_tasks()
        editable = [t for t in selected if t.status != "Done"]
        runnable = self._download_targets(selected=True)
        self.download_selected_btn.configure(text=f"{t('gui.download_selected')} ({len(runnable)})")
        has_selection = bool(selected)
        has_editable = bool(editable)
        has_runnable = bool(runnable)
        has_custom = any(t.custom_dir for t in editable)
        has_custom_name = any(t.custom_name for t in editable)

        def set_enabled(widget, enabled: bool) -> None:
            if enabled:
                widget.state(["!disabled"])
            else:
                widget.state(["disabled"])

        idle = not self.busy and not self._pdf_operation_busy
        failed = sum(task.status == "Failed" for task in self.tasks)
        cancelled = sum(task.status == "Cancelled" for task in self.tasks)
        self.retry_failed_btn.configure(text=f"{t('gui.retry_failed')} ({failed})")
        self.restart_cancelled_btn.configure(text=f"{t('gui.restart_cancelled')} ({cancelled})")
        if self.busy:
            self.remove_btn.pack_forget()
            count = len(self._cancellable_tasks(selected))
            self.cancel_selected_btn.configure(text=f"{t('gui.cancel_selected')} ({count})")
            self.cancel_selected_btn.pack(side="left", before=self.remove_finished_btn)
            set_enabled(self.cancel_selected_btn, count > 0)
        else:
            self.cancel_selected_btn.pack_forget()
            self.remove_btn.pack(side="left", before=self.remove_finished_btn)
        self._update_start_controls()
        set_enabled(self.paste_btn, idle)
        set_enabled(self.load_links_btn, idle)
        set_enabled(self.browse_btn, idle)
        set_enabled(self.download_selected_btn, idle and has_runnable)
        set_enabled(self.set_folder_btn, idle and has_editable)
        set_enabled(self.use_shared_btn, idle and has_custom)
        set_enabled(self.set_name_btn, idle and has_editable)
        set_enabled(self.default_name_btn, idle and has_custom_name)
        set_enabled(self.remove_btn, idle and has_selection)
        set_enabled(self.clear_btn, idle and total > 0)
        set_enabled(self.retry_failed_btn, idle and failed > 0)
        set_enabled(self.restart_cancelled_btn, idle and cancelled > 0)
        set_enabled(self.remove_finished_btn, idle and finished > 0)
        has_log = bool(self._log_entries)
        set_enabled(self.copy_log_btn, has_log)
        set_enabled(self.save_log_btn, has_log)
        self._update_footer_buttons()

    def _update_footer_buttons(self) -> None:
        if not hasattr(self, "open_pdf_btn"):
            return
        selected = self._selected_tasks()
        if selected:
            has_pdf = any(
                task.status == "Done" and task.result_path is not None
                for task in selected
            )
        else:
            has_pdf = bool(self.last_pdf and self.last_pdf.is_file())
            if not has_pdf:
                self.last_pdf = None
                for task in reversed(self.tasks):
                    if (
                        task.status == "Done"
                        and task.result_path
                        and task.result_path.is_file()
                    ):
                        self.last_pdf = task.result_path
                        has_pdf = True
                        break
        if has_pdf:
            self.open_pdf_btn.state(["!disabled"])
        else:
            self.open_pdf_btn.state(["disabled"])
        if hasattr(self, "merge_btn"):
            if (
                not self.busy
                and not self._pdf_operation_busy
                and len(self._selected_done_pdfs()) >= 2
            ):
                self.merge_btn.state(["!disabled"])
            else:
                self.merge_btn.state(["disabled"])

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        if busy:
            self.shared_entry.state(["disabled"])
            self.cancel_btn.state(["!disabled"])
            self.pause_btn.state(["!disabled"])
            self.pause_btn.configure(text=t("gui.pause"))
            self.links_text.configure(state="disabled")
        else:
            self.shared_entry.state(["!disabled"])
            self.cancel_btn.state(["disabled"])
            self.pause_btn.state(["disabled"])
            self.pause_btn.configure(text=t("gui.pause"))
            self.paused = False
            self.pause_event.clear()
            self.links_text.configure(state="normal")
        self._style_links_text()
        self._style_download_button()
        self._update_queue_controls()
