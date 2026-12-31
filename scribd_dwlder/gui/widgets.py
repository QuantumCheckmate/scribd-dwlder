"""Responsive workspace, controls, labels, keyboard focus and scrolling."""

from __future__ import annotations

import sys
import tkinter as tk
from collections import Counter
from tkinter import ttk

from ..gui_state import QueueTask
from ..i18n import LANGUAGES, format_percent, t
from ..models import APP_NAME
from ..settings import SUMMARY_MODES
from .activity import ActivityEntry, ActivityFilter
from .help_context import register
from .layout import bind_text_traversal, fit_table, flow_controls, stack_if_needed, wrap_controls
from .presentation import QUEUE_FILTERS, matches_queue_filter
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
        self.input_toggle_btn.configure(text=self._input_toggle_text())
        self.input_pin.configure(text=t("gui.input_pin"))
        self.language_label.configure(text=t("gui.language"))
        self.links_heading_label.configure(text=t("gui.links_heading"))
        self.load_links_btn.configure(text=t("gui.load_links"))
        self.clear_draft_btn.configure(text=t("gui.clear_draft"))
        self.paste_btn.configure(text=t("gui.paste"))
        self.add_btn.configure(text=t("gui.add_queue"))
        self.links_hint_label.configure(text=t("gui.links_hint"))
        self.shared_folder_label.configure(text=t("gui.shared_folder"))
        self.browse_btn.configure(text=t("gui.change"))
        self.set_folder_btn.configure(text=t("gui.set_folder"))
        self.folder_menu.entryconfigure(0, label=t("gui.set_folder"))
        self.folder_menu.entryconfigure(1, label=t("gui.use_shared"))
        self.set_name_btn.configure(text=t("gui.set_name"))
        self.name_menu.entryconfigure(0, label=t("gui.set_name"))
        self.name_menu.entryconfigure(1, label=t("gui.default_name"))
        self.name_menu.entryconfigure(2, label=t("gui.bulk_name_title"))
        self.remove_btn.configure(text=t("gui.remove"))
        self.queue_search_label.configure(text=t("gui.queue_search"))
        self.queue_filter_label.configure(text=t("gui.queue_filter_status"))
        self.clear_queue_filter_btn.configure(text=t("gui.queue_filter_clear"))
        self.queue_transfer_btn.configure(text=t("gui.transfer_menu"))
        self.queue_transfer_menu.entryconfigure(0, label=t("gui.transfer_import"))
        self.queue_transfer_menu.entryconfigure(1, label=t("gui.transfer_export"))
        self.queue_filter.configure(values=tuple(t(f"gui.queue_filter_{mode}") for mode in QUEUE_FILTERS))
        self.queue_filter.current(QUEUE_FILTERS.index(self._queue_filter_mode))
        self.tree.heading("link", text=t("gui.col_link"))
        self.tree.heading("folder", text=t("gui.col_folder"))
        self.tree.heading("document_id", text=t("gui.col_id"))
        self.tree.heading("status", text=t("gui.col_status"))
        self.tree.heading("progress", text=t("gui.col_progress"))
        fit_table(self.tree, self.style)
        self.cancel_btn.configure(text=t("gui.cancel"))
        self.pdf_actions_btn.configure(text=t("gui.d07.button"))
        self.pause_btn.configure(
            text=t("gui.resume") if self.paused else t("gui.pause")
        )
        self.remove_finished_btn.configure(text=t("gui.remove_finished"))
        self.cleanup_help_label.configure(text=t("gui.cleanup_before"))
        self.stage_help_label.configure(text=t("gui.stage_help"))
        self.copy_log_btn.configure(text=t("gui.copy_log"))
        self.save_log_btn.configure(text=t("gui.save_log"))
        self.redact_log_btn.configure(text=t("gui.activity_redacted_copy"))
        self.activity_export_help.configure(text=t("gui.activity_export_help"))
        self.activity_errors_check.configure(text=t("gui.activity_errors_only"))
        self.activity_selected_check.configure(text=t("gui.activity_selected"))
        self.activity_follow_check.configure(text=t("gui.activity_follow"))
        self._update_activity_runs(translate=True)
        if not self._activity_last:
            self.activity_preview.configure(text=t("gui.activity_empty"))
        self.sound_check.configure(text=t("gui.completion_sound"))
        self.flash_check.configure(text=t("gui.completion_flash"))
        self.open_when_finished_check.configure(text=t("gui.open_when_finished"))
        self.clipboard_check.configure(text=t("gui.clipboard_suggestions"))
        self.remember_queue_check.configure(text=t("gui.remember_queue"))
        self.clear_history_btn.configure(text=t("gui.clear_history"))
        self.retry_queue_privacy_btn.configure(text=t("gui.queue_privacy_retry"))
        self.quiet_completion_btn.configure(text=t("gui.quiet_completion"))
        self.privacy_help_label.configure(text=t("gui.privacy_help"))
        self.summary_label.configure(text=t("gui.batch_summary"))
        self.accept_clipboard_btn.configure(text=t("gui.clipboard_use_links"))
        self.dismiss_clipboard_btn.configure(text=t("gui.dismiss"))
        self._translate_summary_preference()
        self._update_clipboard_suggestion()
        self.advanced_toggle_btn.configure(text=self._advanced_toggle_text())
        self.help_btn.configure(text=t("help.label"))
        self.advanced_parallel_label.configure(text=t("gui.advanced_parallel"))
        self.advanced_workers_label.configure(text=t("gui.advanced_workers"))
        self.advanced_batch_label.configure(text=t("gui.advanced_batch"))
        self.advanced_browser_label.configure(text=t("gui.advanced_browser"))
        self.advanced_browse_btn.configure(text=t("gui.browse"))
        self.advanced_keep_temp_check.configure(
            text=t("gui.advanced_keep_temp")
        )
        self.performance_note.configure(text=t("gui.performance_note"))
        self.balanced_btn.configure(text=t("gui.performance_balanced"))
        self.low_memory_btn.configure(text=t("gui.performance_low_memory"))
        self.reset_performance_btn.configure(text=t("gui.performance_reset"))
        self.auto_browser_btn.configure(text=t("gui.browser_use_automatic"))
        self.test_browser_btn.configure(text=t("gui.browser_test"))
        self.troubleshooting_toggle_btn.configure(text=self._troubleshooting_caption())
        self.reset_troubleshooting_btn.configure(text=t("gui.troubleshooting_reset"))
        self.troubleshooting_note.configure(text=t("gui.troubleshooting_note"))
        self._update_browser_display()
        self.open_pdf_btn.configure(text=t("gui.open_pdf"))
        self.export_pages_btn.configure(text=t("gui.export_pages"))
        self.open_folder_btn.configure(text=t("gui.open_folder"))
        self.merge_btn.configure(text=t("gui.merge_selected"))
        self.details_btn.configure(text=t("gui.details"))
        self.activity_toggle_btn.configure(text=self._activity_caption())
        self.theme_check.configure(text=t("gui.theme_dark"))
        self._update_status()
        self._show_processed(float(self.progress["value"]))
        for task in self.tasks:
            self._refresh_task_row(task)
        self.root.after_idle(self._arrange_workspace)
        self._update_queue_controls()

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
        outer.grid_rowconfigure(2, weight=1)  # all spare height belongs to the queue

        # Brand header, language selector, and theme toggle.
        header = ttk.Frame(outer)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        header.grid_columnconfigure(0, weight=1)
        palette = self._palette()
        self.title_label = self._make_label(
            header, APP_NAME, "title", font=(FONT_FAMILY, 13, "bold"), anchor="w",
        )
        self.title_label.grid(row=0, column=0, sticky="ew")
        controls = ttk.Frame(header)
        controls.grid(row=0, column=1, sticky="e")
        lang_row = ttk.Frame(controls)
        lang_row.pack(side="left")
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
        self.theme_var = tk.StringVar(value=self.theme_name)
        self.theme_check = tk.Checkbutton(
            controls, text=t("gui.theme_dark"), variable=self.theme_var,
            onvalue="dark", offvalue="light", command=lambda: self.set_theme(self.theme_var.get()),
            font=(FONT_FAMILY, 9, "bold"), takefocus=True, highlightthickness=2, cursor="hand2",
        )
        self.theme_check.pack(side="left", padx=12)
        self.theme_check.bind("<Return>", self._theme_return)
        self._themed.append((self.theme_check, "checkbutton", "header"))

        self.advanced_toggle_btn = ttk.Button(
            controls, text=self._advanced_toggle_text(), command=commands._toggle_advanced,
        )
        self.advanced_toggle_btn.pack(side="left")
        self.help_btn = ttk.Button(controls, text=t("help.label"), command=commands._open_help)
        self.help_btn.pack(side="left", padx=(6, 0))

        # The destination stays visible when the editor is folded away.
        source_card, source = self._make_card(outer, padding=(10, 6))
        source_card.grid(row=1, column=0, sticky="ew")
        source.grid_columnconfigure(0, weight=1)
        out_row = self._card_frame(source)
        out_row.grid(row=0, column=0, sticky="ew")
        out_row.grid_columnconfigure(2, weight=1)
        self.input_visible = True
        self.input_toggle_btn = ttk.Button(
            out_row, text=self._input_toggle_text(), command=self._toggle_input,
        )
        self.input_toggle_btn.grid(row=0, column=0, padx=(0, 10))
        self.shared_folder_label = self._make_label(
            out_row, t("gui.shared_folder"), "card_heading", font=(FONT_FAMILY, 9, "bold"),
        )
        self.shared_folder_label.grid(row=0, column=1, padx=(0, 8))
        self.shared_entry = ttk.Entry(
            out_row, textvariable=self.shared_folder_var, font=(FONT_FAMILY, 10), width=10,
        )
        self.shared_entry.grid(row=0, column=2, sticky="ew")
        self.browse_btn = ttk.Button(
            out_row, text=t("gui.change"), command=commands._browse_shared_folder
        )
        self.browse_btn.grid(row=0, column=3, padx=(8, 0))

        self.input_panel = self._card_frame(source)
        self.input_panel.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        self.input_panel.grid_columnconfigure(0, weight=1)
        links_header = self._card_frame(self.input_panel)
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
        self.input_pin = tk.Checkbutton(
            links_header, text=t("gui.input_pin"), variable=self.pin_input_var,
            font=(FONT_FAMILY, 9), bd=0, cursor="hand2",
        )
        self._themed.append((self.input_pin, "checkbutton", "card"))
        self.input_pin.grid(row=0, column=1, padx=(0, 10))
        self.clear_draft_btn.grid(row=0, column=2, padx=(0, 6))
        self.load_links_btn.grid(row=0, column=3, sticky="e")

        links_row = self._card_frame(self.input_panel)
        links_row.grid(row=1, column=0, sticky="ew", pady=(8, 5))
        links_row.grid_columnconfigure(0, weight=1)
        self.links_text = tk.Text(
            links_row,
            height=3,
            width=1,
            wrap="char",
            font=(FONT_FAMILY, 10),
            bg=palette["entry_bg"],
            fg=palette["entry_fg"],
            insertbackground=palette["entry_fg"],
            selectbackground=palette["accent"],
            selectforeground=palette["accent_fg"],
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=palette["entry_border"],
            highlightcolor=palette["accent"],
            padx=10,
            pady=8,
            undo=True,
        )
        self.links_text.grid(row=0, column=0, sticky="nsew")
        self.links_scroll = ttk.Scrollbar(links_row, command=self.links_text.yview)
        self.links_scroll.grid(row=0, column=1, sticky="ns")
        self.links_text.configure(yscrollcommand=self.links_scroll.set)
        self.links_text.bind("<Control-Return>", self._on_links_ctrl_enter)
        self.links_text.bind("<<Modified>>", self._draft_changed)
        links_btns = self._card_frame(links_row)
        links_btns.grid(row=0, column=2, sticky="n", padx=(10, 0))
        self.paste_btn = ttk.Button(
            links_btns, text=t("gui.paste"), command=commands._paste_links
        )
        self.paste_btn.pack(fill="x")
        self.add_btn = ttk.Button(
            links_btns,
            text=t("gui.add_queue"),
            command=commands._add_links_clicked,
        )
        self.add_btn.pack(fill="x", pady=(7, 0))
        self.links_hint_label = self._make_label(
            self.input_panel,
            t("gui.links_hint"),
            "card_muted",
            font=(FONT_FAMILY, 9),
            justify="left",
            wraplength=700,
        )
        self.links_hint_label.grid(row=2, column=0, sticky="ew")

        completion_opts = self._card_frame(source)
        completion_opts.grid(row=2, column=0, sticky="ew", pady=(4, 0))
        check_style = {
            "font": (FONT_FAMILY, 9),
            "bd": 0,
            "highlightthickness": 0,
            "cursor": "hand2",
        }
        self.clipboard_suggestion_frame = self._card_frame(source)
        self.clipboard_suggestion_frame.grid(row=3, column=0, sticky="ew", pady=(5, 0))
        self.clipboard_suggestion_label = self._make_label(self.clipboard_suggestion_frame, "", "card_muted")
        self.accept_clipboard_btn = ttk.Button(self.clipboard_suggestion_frame, command=self._accept_clipboard_suggestion)
        self.dismiss_clipboard_btn = ttk.Button(self.clipboard_suggestion_frame, command=self._dismiss_clipboard_suggestion)
        self.clipboard_suggestion_frame.grid_remove()

        def preference(parent, variable, command=None):
            check = tk.Checkbutton(parent, variable=variable, command=command, **check_style)
            self._themed.append((check, "checkbutton", "card"))
            return check

        self.sound_check = preference(completion_opts, self.sound_var)
        self.flash_check = preference(completion_opts, self.flash_var)
        if not sys.platform.startswith("win"):
            self.flash_check.configure(state="disabled")
        self.open_when_finished_check = preference(completion_opts, self.open_when_finished_var)
        self.quiet_completion_btn = ttk.Button(completion_opts, command=self._quiet_completion)
        summary_group = self._card_frame(completion_opts)
        self.summary_label = self._make_label(summary_group, "", "card_muted")
        self.summary_label.pack(side="left", padx=(0, 5))
        self.summary_combo = ttk.Combobox(
            summary_group, textvariable=self.summary_display_var, state="readonly", width=14,
        )
        self.summary_combo.pack(side="left")
        self.summary_combo.bind("<<ComboboxSelected>>", self._select_summary_preference)
        completion_controls = (
            self.sound_check, self.flash_check, self.open_when_finished_check,
            summary_group, self.quiet_completion_btn,
        )

        # Queue editing tools and the document table.
        queue_card, queue_body = self._make_card(outer, padding=(10, 6))
        queue_card.grid(row=2, column=0, sticky="nsew", pady=(6, 0))
        queue_body.grid_columnconfigure(0, weight=1)
        queue_body.grid_rowconfigure(5, weight=1)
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
        self.remove_finished_btn = ttk.Button(
            queue_cleanup,
            text=t("gui.remove_finished"),
            command=commands._remove_finished,
        )
        self.remove_finished_btn.pack(side="left", padx=(6, 0))
        self.clear_btn = ttk.Button(
            queue_cleanup,
            text=t("gui.clear"),
            style="Danger.TButton",
            command=commands._clear_tasks,
        )
        self.clear_btn.pack(side="left", padx=(6, 0))
        self.undo_cleanup_btn = ttk.Button(queue_cleanup, command=commands._undo_removal)
        self.cleanup_help_label = self._make_label(
            queue_header, t("gui.cleanup_before"), "card_muted", justify="left", anchor="w",
            font=(FONT_FAMILY, 9),
        )
        self.cleanup_help_label.grid(row=2, column=0, columnspan=2, sticky="w")

        maintenance_tools = self.maintenance_tools = self._card_frame(queue_body)
        maintenance_tools.grid(row=1, column=0, sticky="ew", pady=5)
        self.retry_failed_btn = ttk.Button(
            maintenance_tools,
            text=t("gui.retry_failed"),
            command=commands._retry_failed,
        )
        self.restart_cancelled_btn = ttk.Button(
            maintenance_tools,
            text=t("gui.restart_cancelled"),
            command=commands._restart_cancelled,
        )
        stage_frame = self.stage_frame = self._card_frame(queue_body)
        stage_frame.grid(row=4, column=0, sticky="ew", pady=(0, 4))
        stage_controls = self._card_frame(stage_frame)
        stage_controls.pack(fill="x")
        self.stage_count_label = self._make_label(stage_controls, "", "card_muted")
        self.stage_auto_start_var = tk.BooleanVar(value=False)
        self.stage_auto_start_check = ttk.Checkbutton(
            stage_controls, variable=self.stage_auto_start_var, command=commands._set_stage_auto_start,
        )
        self.stage_help_label = self._make_label(
            stage_frame, t("gui.stage_help"), "card_muted", anchor="w", justify="left",
            font=(FONT_FAMILY, 9),
        )
        self.stage_help_label.pack(fill="x")
        stage_frame.grid_remove()

        self.advanced_frame = self._card_frame(queue_body)
        self.advanced_frame.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        adv_top = self._card_frame(self.advanced_frame)
        adv_top.pack(fill="x")
        small_label_font = (FONT_FAMILY, 9)
        performance_groups = []
        self._performance_labels = {}
        for key, variable, high in (("parallel", self.parallel_var, 8), ("workers", self.workers_var, 32),
                                    ("batch", self.batch_size_var, 100)):
            group = self._card_frame(adv_top)
            performance_groups.append(group)
            label = self._make_label(
                group, t("gui.advanced_" + key), "card_muted", font=small_label_font,
            )
            label.pack(side="left")
            entry = ttk.Spinbox(group, from_=1, to=high, increment=1,
                                textvariable=variable, width=4, font=small_label_font)
            entry.pack(side="left", padx=(5, 0))
            setattr(self, f"advanced_{key}_label", label)
            setattr(self, f"advanced_{key}_entry", entry)
            self._performance_labels["batch_size" if key == "batch" else key] = (label, key)
        self.balanced_btn = ttk.Button(adv_top, command=self._set_performance_defaults)
        self.low_memory_btn = ttk.Button(adv_top, command=self._set_low_memory)
        self.reset_performance_btn = ttk.Button(adv_top, command=self._reset_performance_edits)
        performance_groups.extend((self.balanced_btn, self.low_memory_btn, self.reset_performance_btn))
        self.performance_note = self._make_label(self.advanced_frame, "", "card_muted", anchor="w", justify="left")
        self.performance_note.pack(fill="x", pady=(3, 0))
        adv_bottom = self._card_frame(self.advanced_frame)
        adv_bottom.pack(fill="x", pady=(7, 0))
        adv_bottom.columnconfigure(1, weight=1)
        self.advanced_browser_label = self._make_label(
            adv_bottom,
            t("gui.advanced_browser"),
            "card_muted",
            font=small_label_font,
        )
        self.advanced_browser_label.grid(row=0, column=0, sticky="w")
        self.advanced_browser_entry = ttk.Entry(
            adv_bottom, textvariable=self.browser_var, font=small_label_font, width=8
        )
        self.advanced_browser_entry.grid(row=0, column=1, sticky="ew", padx=(5, 6))
        self.advanced_browse_btn = ttk.Button(
            adv_bottom,
            text=t("gui.browse"),
            command=commands._browse_advanced_browser,
        )
        self.advanced_browse_btn.grid(row=0, column=2)
        self.advanced_keep_temp_check = tk.Checkbutton(
            adv_bottom, text=t("gui.advanced_keep_temp"), **check_style
        )
        self._themed.append(
            (self.advanced_keep_temp_check, "checkbutton", "card")
        )
        self.advanced_keep_temp_check.configure(variable=self.keep_temp_var)
        self.advanced_keep_temp_check.grid(row=1, column=0, columnspan=3, sticky="w")
        browser_tools = self._card_frame(adv_bottom)
        browser_tools.grid(row=2, column=0, columnspan=3, sticky="ew", pady=(4, 0))
        self.auto_browser_btn = ttk.Button(browser_tools, command=lambda: self.browser_var.set(""))
        self.test_browser_btn = ttk.Button(browser_tools, command=self._test_browser_render)
        self.auto_browser_btn.pack(side="left", padx=(0, 8))
        self.test_browser_btn.pack(side="left")
        self.detected_browser_label = self._make_label(adv_bottom, "", "card_muted", justify="left", anchor="w")
        self.detected_browser_label.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(3, 0))
        self.troubleshooting_toggle_btn = ttk.Button(self.advanced_frame, command=self._toggle_troubleshooting)
        self.troubleshooting_toggle_btn.pack(anchor="w", pady=(5, 0))
        self.troubleshooting_frame = self._card_frame(self.advanced_frame)
        troubleshooting_row = self._card_frame(self.troubleshooting_frame)
        troubleshooting_row.pack(fill="x")
        troubleshooting_controls = []
        for key, variable in (("retries", self.retries_var), ("timeout", self.timeout_var),
                              ("render_timeout", self.render_timeout_var)):
            group = self._card_frame(troubleshooting_row)
            troubleshooting_controls.append(group)
            label = self._make_label(group, "", "card_muted", font=small_label_font)
            label.pack(side="left", padx=(0, 5))
            entry = ttk.Entry(group, textvariable=variable, width=7, font=small_label_font)
            entry.pack(side="left")
            self._performance_labels[key] = (label, key)
        self.reset_troubleshooting_btn = ttk.Button(troubleshooting_row, command=self._reset_troubleshooting)
        troubleshooting_controls.append(self.reset_troubleshooting_btn)
        self.troubleshooting_note = self._make_label(self.troubleshooting_frame, "", "card_muted",
                                                    justify="left", anchor="w")
        self.troubleshooting_note.pack(fill="x", pady=(3, 0))
        privacy = self._card_frame(self.advanced_frame)
        privacy.pack(fill="x", pady=(5, 0))
        privacy_controls = self._card_frame(privacy)
        privacy_controls.pack(fill="x")
        self.clipboard_check = preference(privacy_controls, self.clipboard_var, self._change_clipboard_preference)
        self.remember_queue_check = preference(privacy_controls, self.remember_queue_var)
        self.clear_history_btn = ttk.Button(privacy_controls, command=self._clear_saved_history)
        self.privacy_help_label = self._make_label(privacy, "", "card_muted", justify="left", anchor="w")
        self.privacy_help_label.pack(fill="x", pady=(3, 0))
        self._queue_privacy_frame = self._card_frame(privacy)
        self._queue_privacy_label = self._make_label(
            self._queue_privacy_frame, "", "card_muted", justify="left", anchor="w",
        )
        self._queue_privacy_label.pack(fill="x")
        self.retry_queue_privacy_btn = ttk.Button(self._queue_privacy_frame, command=self._retry_queue_privacy)
        self._queue_privacy_display = None
        self.advanced_frame.grid_remove()

        queue_filter_bar = self._card_frame(queue_body)
        queue_filter_bar.grid(row=3, column=0, sticky="ew", pady=(0, 4))
        search_group = self._card_frame(queue_filter_bar)
        self.queue_search_label = self._make_label(search_group, "", "card_muted")
        self.queue_search_label.pack(side="left", padx=(0, 5))
        self.queue_search_var = tk.StringVar()
        self.queue_search_entry = ttk.Entry(search_group, textvariable=self.queue_search_var, width=19)
        self.queue_search_entry.pack(side="left")
        filter_group = self._card_frame(queue_filter_bar)
        self.queue_filter_label = self._make_label(filter_group, "", "card_muted")
        self.queue_filter_label.pack(side="left", padx=(0, 5))
        self.queue_filter = ttk.Combobox(filter_group, state="readonly", width=14)
        self.queue_filter.pack(side="left")
        self.queue_filter.bind("<<ComboboxSelected>>", self._select_queue_filter)
        self._queue_filter_mode = "all"
        self._queue_visible_ids: set[str] = set()
        self.clear_queue_filter_btn = ttk.Button(queue_filter_bar, command=self._clear_queue_filter)
        self.queue_visible_label = self._make_label(queue_filter_bar, "", "card_muted")
        self.queue_transfer_btn = ttk.Menubutton(queue_filter_bar, takefocus=True)
        self.queue_transfer_menu = tk.Menu(self.queue_transfer_btn, tearoff=0)
        self.queue_transfer_menu.add_command(command=commands._import_queue)
        self.queue_transfer_menu.add_command(command=commands._export_queue)
        self.queue_transfer_btn.configure(menu=self.queue_transfer_menu)
        queue_filter_controls = (
            search_group, filter_group, self.clear_queue_filter_btn, self.queue_visible_label,
            self.queue_transfer_btn,
        )
        self.queue_search_entry.bind("<Escape>", self._clear_queue_filter)
        self.root.bind("<Control-f>", self._focus_queue_search, add="+")
        if sys.platform == "darwin":
            self.root.bind("<Command-f>", self._focus_queue_search, add="+")

        queue_frame = tk.Frame(
            queue_body,
            bg=palette["tree_bg"],
            highlightbackground=palette["tree_border"],
            highlightthickness=1,
        )
        self._themed.append((queue_frame, "queue_frame", ""))
        queue_frame.grid(row=5, column=0, sticky="nsew")
        queue_frame.grid_rowconfigure(0, weight=1)
        queue_frame.grid_columnconfigure(0, weight=1)
        self.tree = ttk.Treeview(
            queue_frame,
            columns=("num", "link", "document_id", "folder", "status", "progress"),
            show="headings",
            selectmode="extended",
            height=3,
            style="Queue.Treeview",
        )
        self.tree.heading("num", text="#")
        self.tree.heading("link", text=t("gui.col_link"))
        self.tree.heading("folder", text=t("gui.col_folder"))
        self.tree.heading("document_id", text=t("gui.col_id"))
        self.tree.heading("status", text=t("gui.col_status"))
        self.tree.heading("progress", text=t("gui.col_progress"))
        self.tree_scroll = ttk.Scrollbar(
            queue_frame, orient="vertical", command=self.tree.yview
        )
        self.tree.configure(yscrollcommand=self.tree_scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew", padx=(1, 0), pady=1)
        self.tree_scroll.grid(row=0, column=1, sticky="ns", pady=1)
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._on_tree_select())
        self.queue_search_var.trace_add("write", self._refresh_queue_filter)
        self.tree.bind("<Configure>", self._queue_resized)
        self.tree.bind("<Double-1>", self._on_tree_double_click)
        self.tree.bind("<Delete>", lambda _e: self._remove_selected())
        self.tree.bind("<Control-z>", commands._undo_removal)
        self.input_toggle_btn.bind("<Control-z>", commands._undo_removal)
        self.tree.bind("<Return>", self._activate_selected)
        self.tree.bind("<space>", self._toggle_row_selection)
        self.tree.bind("<F2>", self._rename_selected)
        self.tree.bind("<Shift-F10>", self._on_tree_menu_key)
        # Tk on Windows names the physical context-menu key VK_APPS.
        self.tree.bind("<App>" if sys.platform == "win32" else "<Menu>", self._on_tree_menu_key)
        self.tree.bind("<FocusIn>", self._focus_row)
        self.tree_menu = tk.Menu(self.root, tearoff=0)
        self.tree.bind("<Button-3>", self._on_tree_right_click)
        if sys.platform == "darwin":
            self.tree.bind("<Button-2>", self._on_tree_right_click)

        # Download controls, overall progress, and current status.
        transfer_card, transfer = self._make_card(dock, padding=(12, 8))
        transfer_card.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        transfer.grid_columnconfigure(0, weight=1)
        action_row = self._card_frame(transfer)
        action_row.grid(row=0, column=0, sticky="ew")
        self.download_btn = tk.Button(
            action_row,
            text=t("gui.download_pending"),
            command=commands.start_download,
            bg=palette["accent"],
            fg=palette["accent_fg"],
            activebackground=palette["accent_hover"],
            activeforeground=palette["accent_fg"],
            disabledforeground=palette["accent_disabled_fg"],
            relief="flat",
            bd=0,
            highlightthickness=2,
            padx=24,
            pady=9,
            font=(FONT_FAMILY, 10, "bold"),
            cursor="hand2",
        )
        self._themed.append((self.download_btn, "download", ""))
        self.download_btn.grid(row=0, column=0, sticky="w")
        self.download_btn.bind("<Enter>", lambda _e: self._hover_download(True))
        self.download_btn.bind("<Leave>", lambda _e: self._hover_download(False))
        self.pdf_actions_btn = ttk.Button(action_row, command=commands._download_with_pdf_actions)
        self.pdf_actions_btn.grid(row=0, column=1, sticky="w", padx=(6, 0))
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
            t("gui.processed", percent=format_percent(0)),
            "card_percent",
            font=(FONT_FAMILY, 10, "bold"),
        )
        self.percent_label.grid(row=0, column=1, sticky="e", padx=(10, 0))

        self.queued_only_btn = ttk.Button(
            action_row, command=lambda: commands.start_download(queued_only=True)
        )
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
        self.batch_outcome_frame = self._card_frame(transfer)
        self.batch_outcome_frame.grid(row=4, column=0, sticky="ew", pady=(5, 0))
        self.batch_outcome_frame.grid_columnconfigure(0, weight=1)
        self.batch_outcome_label = self._make_label(
            self.batch_outcome_frame, "", "card_status", anchor="w", justify="left",
        )
        self.batch_outcome_label.grid(row=0, column=0, sticky="ew")
        self.batch_outcome_actions = self._card_frame(self.batch_outcome_frame)
        self.batch_outcome_actions.grid(row=1, column=0, sticky="ew")
        self.batch_outcome_buttons = []
        self._rendered_outcome = None
        for key in ("gui.open_pdf", "gui.show_folders", "gui.review_failures"):
            button = ttk.Menubutton(self.batch_outcome_actions, takefocus=True)
            menu = tk.Menu(button, tearoff=False)
            button.configure(menu=menu)
            self.batch_outcome_buttons.append((key, button, menu))
        self.batch_outcome_frame.grid_remove()
        self.start_help_label = self._make_label(
            transfer, "", "card_muted", anchor="w", justify="left", font=(FONT_FAMILY, 9),
        )
        self.start_help_label.grid(row=5, column=0, sticky="ew", pady=(3, 0))

        def wrap_transfer(event):
            for label in (self.status_label, self.start_help_label):
                label.configure(wraplength=max(200, event.width - 32), justify="left")

        transfer.bind("<Configure>", wrap_transfer)

        # The dock keeps Activity reachable even if a tall editor needs scrolling.
        activity_card, activity = self._make_card(dock, padding=(8, 4))
        activity_card.grid(row=0, column=0, sticky="ew")
        activity.grid_columnconfigure(0, weight=1)
        self.activity_visible = self._saved_settings.get("activity_visible") is True
        height = self._saved_settings.get("activity_height")
        self.activity_height = max(64, min(height, 480)) if type(height) is int else 140
        activity_header = self._card_frame(activity)
        activity_header.grid(row=0, column=0, sticky="ew")
        activity_header.grid_columnconfigure(1, weight=1)
        self.activity_toggle_btn = ttk.Button(
            activity_header, text=self._activity_caption(), command=self._toggle_activity,
        )
        self.activity_toggle_btn.grid(row=0, column=0, sticky="w")
        self.activity_preview = self._make_label(
            activity_header, "", "card_muted", font=(FONT_FAMILY, 9), width=1, anchor="w",
        )
        self.activity_preview.grid(row=0, column=1, sticky="ew", padx=10)
        self.activity_preview.bind("<Button-1>", self._begin_activity_resize)
        self.activity_preview.bind("<B1-Motion>", self._drag_activity)
        for key, delta in (("<Up>", 24), ("<Down>", -24)):
            self.activity_toggle_btn.bind(key, lambda e, d=delta: self._resize_activity(d))
        log_btns = self._card_frame(activity_header)
        log_btns.grid(row=0, column=2, sticky="e")
        self.copy_log_btn = ttk.Button(
            log_btns, text=t("gui.copy_log"), command=commands._copy_log
        )
        self.redact_log_btn = ttk.Button(log_btns, command=lambda: commands._copy_log(redacted=True))
        self.save_log_btn = ttk.Button(
            log_btns, text=t("gui.save_log"), command=commands._save_log
        )
        self.activity_filters = self._card_frame(activity)
        self.activity_filters.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        self.activity_run_combo = ttk.Combobox(self.activity_filters, state="readonly", width=16)
        self.activity_run_combo.bind("<<ComboboxSelected>>", self._apply_activity_filter)
        self.activity_errors_var = tk.BooleanVar(value=False)
        self.activity_selected_var = tk.BooleanVar(value=False)
        self.activity_follow_var = tk.BooleanVar(value=True)
        self.activity_errors_check = ttk.Checkbutton(
            self.activity_filters, variable=self.activity_errors_var, command=self._apply_activity_filter,
        )
        self.activity_selected_check = ttk.Checkbutton(
            self.activity_filters, variable=self.activity_selected_var, command=self._apply_activity_filter,
        )
        self.activity_follow_check = ttk.Checkbutton(
            self.activity_filters, variable=self.activity_follow_var, command=self._follow_activity,
        )
        activity_filter_controls = (self.activity_run_combo, self.activity_errors_check,
                                    self.activity_selected_check, self.activity_follow_check)
        self._activity_runs = ()
        self._activity_filter = ActivityFilter()
        self._activity_last = None
        log_frame = tk.Frame(
            activity,
            bg=palette["log_bg"],
            highlightbackground=palette["log_border"],
            highlightthickness=1,
        )
        self._themed.append((log_frame, "log_frame", ""))
        self.activity_body = log_frame
        log_frame.grid(row=2, column=0, sticky="ew", pady=(4, 0))
        log_frame.grid_propagate(False)
        log_frame.grid_rowconfigure(0, weight=1)
        log_frame.grid_columnconfigure(0, weight=1)
        self.log_text = tk.Text(
            log_frame,
            height=1, width=1,
            state="disabled",
            wrap="word",
            font=(MONO_FONT, 9),
            bg=palette["log_bg"],
            fg=palette["text"],
            insertbackground=palette["text"],
            selectbackground=palette["accent"],
            selectforeground=palette["accent_fg"],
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
        self.log_text.configure(takefocus=True)
        for editor in (self.links_text, self.log_text):
            bind_text_traversal(editor)
        self.log_text.grid(row=0, column=0, sticky="nsew")
        self.log_scroll.grid(row=0, column=1, sticky="ns")
        self.activity_export_help = self._make_label(
            activity, t("gui.activity_export_help"), "card_muted", justify="left", anchor="w",
            font=(FONT_FAMILY, 9),
        )
        self.activity_export_help.grid(row=3, column=0, sticky="ew", pady=(4, 0))

        # Keep one contextual action strip distinct from queue-wide commands.
        footer = self.selection_bar = ttk.Frame(dock)
        footer.grid(row=2, column=0, sticky="ew", pady=(5, 0))
        self.selection_label = self._make_label(footer, "", "muted", font=(FONT_FAMILY, 9))
        self.details_btn = ttk.Button(footer, command=commands._show_details)
        self.open_pdf_btn = ttk.Button(footer, command=commands._open_pdf)
        self.export_pages_btn = ttk.Button(footer, command=commands._export_pages)
        self.open_folder_btn = ttk.Button(footer, command=commands._open_folder)
        self.merge_btn = ttk.Button(footer, command=commands._merge_selected)
        self.download_selected_btn = ttk.Button(footer, command=commands.start_selected_download)
        self.remove_btn = ttk.Button(
            footer, style="Danger.TButton", command=commands._remove_selected,
        )
        self.cancel_selected_btn = ttk.Button(
            footer, style="Danger.TButton", command=commands._cancel_selected_downloads,
        )
        self.set_folder_btn, self.folder_menu = self._editor_menu(
            footer, commands._set_selected_folder, commands._use_shared_folder,
        )
        self.set_name_btn, self.name_menu = self._editor_menu(
            footer, commands._set_selected_name, commands._default_selected_name,
        )
        self.name_menu.add_command(command=commands._preview_bulk_names)
        self._selection_controls = ()
        footer.bind("<Configure>", self._arrange_selection)
        self._fixed_controls = (activity_header, transfer_card, footer)
        register("interface", controls)
        register("downloads", source)
        register("names", out_row, self.set_name_btn, self.set_folder_btn)
        register("actions", queue_body, self.remove_btn)
        register("transfer", self.queue_transfer_btn)
        register("settings", self.advanced_toggle_btn, self.advanced_frame)
        register("activity", activity, completion_opts, privacy, self.clipboard_check)
        register("runs", transfer, stage_frame, self.download_selected_btn, self.cancel_selected_btn)
        register("review", self.pdf_actions_btn, self.export_pages_btn, self.merge_btn)
        register("recovery", self.details_btn, self.open_pdf_btn, self.open_folder_btn)
        register("home", self.help_btn)
        self._layout_activity()

        def arrange(_event=None):
            self._layout_activity()
            width = view.winfo_width()
            if width <= 1:
                return
            # Measure the dock independently from the scrollable workspace.
            # Longer translations can require a second row for log actions.
            log_controls = (self.copy_log_btn, self.redact_log_btn, self.save_log_btn)
            log_width = sum(button.winfo_reqwidth() for button in log_controls) + 16
            dock_width = max(1, self.root.winfo_width() - 44)
            stacked = self.activity_toggle_btn.winfo_reqwidth() + log_width + 24 > dock_width
            log_btns.grid_configure(row=int(stacked), column=0 if stacked else 2,
                                    columnspan=3 if stacked else 1, sticky="ew")
            available = min(dock_width, log_width)
            log_btns.configure(width=available)
            flow_controls(log_btns, log_controls, available)
            body_width = width - 46  # Outer padding and the two card edges.
            stack_if_needed(self.title_label, controls, width - 24)
            stack_if_needed(self.queue_label, queue_cleanup, body_width)
            flow_controls(maintenance_tools, (self.retry_failed_btn, self.restart_cancelled_btn), body_width)
            flow_controls(stage_controls, (self.stage_count_label, self.stage_auto_start_check), body_width)
            self.stage_help_label.configure(wraplength=max(200, body_width - 8))
            self.cleanup_help_label.configure(wraplength=max(200, body_width - 8))
            flow_controls(queue_filter_bar, queue_filter_controls, body_width, gap=8)
            flow_controls(adv_top, performance_groups, body_width, gap=12)
            self.performance_note.configure(wraplength=max(200, body_width - 10))
            self.detected_browser_label.configure(wraplength=max(200, body_width - 10))
            flow_controls(troubleshooting_row, troubleshooting_controls, body_width)
            self.troubleshooting_note.configure(wraplength=max(200, body_width - 10))
            flow_controls(self.activity_filters, activity_filter_controls, width - 24)
            self.activity_export_help.configure(wraplength=max(200, width - 36))
            flow_controls(completion_opts, completion_controls, body_width, gap=10)
            flow_controls(self.clipboard_suggestion_frame,
                          (self.clipboard_suggestion_label, self.accept_clipboard_btn, self.dismiss_clipboard_btn),
                          body_width)
            flow_controls(privacy_controls, (self.clipboard_check, self.remember_queue_check, self.clear_history_btn),
                          body_width)
            self.privacy_help_label.configure(wraplength=max(200, body_width - 10))
            self._queue_privacy_label.configure(wraplength=max(200, body_width - 10))
            self.batch_outcome_label.configure(wraplength=max(200, body_width - 24))
            wrap_controls(self._visible_outcome_buttons(), body_width - 24)
            self.links_hint_label.configure(wraplength=max(200, body_width - 8))
            # Treeview reports its previously expanded width as a request on
            # some Tk builds. A supported client width can always reflow.
            full_width = width if self.root.winfo_width() >= MIN_WINDOW_WIDTH else max(
                width, outer.winfo_reqwidth()
            )
            full_height = max(view.winfo_height(), outer.winfo_reqheight())
            view.itemconfigure(item, width=full_width, height=full_height)
            view.configure(scrollregion=(0, 0, full_width, full_height))
            if full_width > width:
                sideways.grid()
            else:
                sideways.grid_remove()
            flow_controls(action_row, (self.download_btn, self.queued_only_btn, self.pdf_actions_btn,
                                       self.cancel_btn, self.pause_btn),
                          width - 26)
            if self.tasks:
                self._queue_resized(_event)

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
        # Recalculate the scroll region after Tk has reflowed a header or
        # settings group. The outer canvas window can retain its old height.
        for group in (header, source, queue_header, queue_filter_bar, self.advanced_frame):
            group.bind("<Configure>", self._schedule_layout)
        self.root.bind("<FocusIn>", self._reveal_focus, add="+")
        self._append_log_key("gui.ready_log", tag="muted")

    def _schedule_layout(self, _event=None):
        if getattr(self, "_layout_pending", False):
            return
        self._layout_pending = True

        def refresh():
            self._layout_pending = False
            self._arrange_workspace()

        self.root.after_idle(refresh)

    def _editor_menu(self, parent, edit, reset):
        button = ttk.Menubutton(parent, takefocus=True)
        menu = tk.Menu(button, tearoff=0)
        menu.add_command(command=edit)
        menu.add_command(command=reset)
        button.configure(menu=menu)
        return button, menu

    def _translate_summary_preference(self) -> None:
        values = [t("gui.summary_" + mode) for mode in SUMMARY_MODES]
        self.summary_combo.configure(values=values, width=max(map(len, values)) + 2)
        self.summary_combo.current(SUMMARY_MODES.index(self.summary_var.get()))

    def _select_summary_preference(self, _event=None) -> None:
        index = self.summary_combo.current()
        if index >= 0:
            self.summary_var.set(SUMMARY_MODES[index])

    def _update_clipboard_suggestion(self) -> None:
        if self._clipboard_suggestion:
            self.clipboard_suggestion_label.configure(text=t(
                "gui.clipboard_suggestion", count=len(self._clipboard_suggestion),
            ))
            self.clipboard_suggestion_frame.grid()
        else:
            self.clipboard_suggestion_frame.grid_remove()
        self._schedule_layout()

    def _visible_outcome_buttons(self):
        return [button for _, button, menu in self.batch_outcome_buttons
                if menu.index("end") is not None]

    def _update_batch_outcome(self) -> None:
        if not hasattr(self, "batch_outcome_frame"):
            return
        outcome = self._batch_outcome
        if outcome is None:
            if self._rendered_outcome is not None:
                self._rendered_outcome = None
                self.batch_outcome_frame.grid_remove()
                self.batch_outcome_label.configure(text="")
                for _, _, menu in self.batch_outcome_buttons:
                    menu.delete(0, "end")
            return
        failures = tuple((task.id, task.url) for task in self._batch_rows(list(outcome.failed))
                         if task.status == "Failed")
        render_key = (outcome, failures, self.language)
        if render_key == self._rendered_outcome:
            return
        self._rendered_outcome = render_key
        self.batch_outcome_label.configure(text=outcome.caption())
        self.batch_outcome_frame.grid()
        for key, button, menu in self.batch_outcome_buttons:
            button.configure(text=t(key))
            menu.delete(0, "end")
            button.grid_remove()
        pdf_menu, folder_menu, failure_menu = (item[2] for item in self.batch_outcome_buttons)
        for task_id, path in outcome.saved:
            pdf_menu.add_command(label=f"#{task_id} · {path.name}",
                                 command=lambda path=path: self._open_saved_path(path))
        for folder, count in Counter(path.parent for _, path in outcome.saved).items():
            folder_menu.add_command(label=f"{folder} ({count})",
                                    command=lambda folder=folder: self._open_outcome_folder(folder))
        for task_id, url in failures:
            failure_menu.add_command(label=f"#{task_id} · {url}",
                                     command=lambda task_id=task_id: self._review_outcome_failure(task_id))
        wrap_controls(self._visible_outcome_buttons(), max(200, self.root.winfo_width() - 70))

    def _arrange_selection(self, _event=None) -> None:
        bar = self.selection_bar
        width = max(1, bar.winfo_width() if bar.winfo_width() > 1 else self.root.winfo_width() - 24)
        rows = [[]]
        used = 0
        for widget in self._selection_controls:
            size = widget.winfo_reqwidth() + 5
            if used and used + size > width:
                rows.append([])
                used = 0
            rows[-1].append(widget)
            used += size
        # Move controls in place. Reparenting via pack(in_=...) during a
        # native resize can leave buttons unmapped and disrupt keyboard focus.
        for widget in bar.place_slaves():
            if widget not in self._selection_controls:
                widget.place_forget()
        y = 1
        for row in rows:
            height = max((widget.winfo_reqheight() for widget in row), default=0)
            x = 0
            for widget in row:
                widget.place(x=x, y=y + (height - widget.winfo_reqheight()) // 2)
                x += widget.winfo_reqwidth() + 5
            y += height + 2
        if bar.winfo_reqheight() != y:
            bar.configure(height=y)

    def _theme_return(self, _event):
        self.theme_check.invoke()
        return "break"

    def _toggle_row_selection(self, _event):
        iid = self.tree.focus()
        if iid:
            self.tree.selection_toggle(iid)
        return "break"

    def _focus_row(self, _event=None):
        selected = self.tree.selection()
        current = self.tree.focus()
        if selected and current not in selected:
            self.tree.focus(selected[0])
        elif not current and self.tree.get_children():
            self.tree.focus(self.tree.get_children()[0])
        self.root.after_idle(self._show_queue)

    def _reveal_focus(self, event) -> None:
        widget = event.widget
        if widget is self.tree:
            # The table can be taller than the viewport. Reveal the focused
            # row after its geometry settles instead of scrolling the whole table.
            self.root.after_idle(self._show_queue)
            return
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

    def _queue_resized(self, _event) -> None:
        if self.tasks and self.root.focus_get() in (None, self.root, self.tree):
            self.root.after_idle(self._show_queue)

    def _show_queue(self) -> None:
        view = self.workspace_view
        selection = self.tree.selection()
        active = self.tree.focus()
        target = active if active in selection else next(iter(selection), active)
        if target:
            self.tree.see(target)
        bounds = self.tree.bbox(target) if target else ()
        # Canvas scrolling and native window coordinates can settle on different
        # frames. Compute the row's canvas position from the layout itself.
        child = self.tree
        start = -view.canvasy(0)
        while child.master is not view:
            start += child.winfo_y()
            child = child.master
        bottom = start + (bounds[1] + bounds[3] if bounds else 80)
        end = view.winfo_height()
        if bottom > end or start < 0:
            shift = max(start, bottom - end + 2) if start < 0 else bottom - end + 2
            view.yview_moveto((view.canvasy(0) + shift) / max(1, view.bbox("all")[3]))

    def _activity_caption(self) -> str:
        return t("gui.activity") + (" ▾" if self.activity_visible else " ▸")

    def _layout_activity(self) -> None:
        if self.activity_visible:
            limit = self._activity_limit()
            self.activity_body.configure(height=min(self.activity_height, limit))
            self.activity_filters.grid()
            self.activity_body.grid()
            self.activity_export_help.grid()
            self.activity_preview.configure(cursor="sb_v_double_arrow")
        else:
            self.activity_filters.grid_remove()
            self.activity_body.grid_remove()
            self.activity_export_help.grid_remove()
            self.activity_preview.configure(cursor="hand2")

    def _toggle_activity(self) -> None:
        self.activity_visible = not self.activity_visible
        self.activity_toggle_btn.configure(text=self._activity_caption())
        self._layout_activity()

    def _begin_activity_resize(self, event) -> None:
        if not self.activity_visible:
            self._toggle_activity()
        self._drag_origin = event.y_root
        self._drag_height = int(self.activity_body.cget("height"))

    def _drag_activity(self, event) -> None:
        self._set_activity_height(self._drag_height + self._drag_origin - event.y_root)

    def _resize_activity(self, delta: int) -> str:
        if not self.activity_visible:
            self._toggle_activity()
        self._set_activity_height(int(self.activity_body.cget("height")) + delta)
        return "break"

    def _activity_limit(self) -> int:
        # Leave room for at least a heading and a selected row on short screens.
        height = self.root.winfo_height()
        available = height - sum(widget.winfo_reqheight() for widget in self._fixed_controls)
        available -= self.activity_filters.winfo_reqheight() + 4
        return max(64, min(480, height // 3, available - 164))

    def _set_activity_height(self, height: int) -> None:
        self.activity_height = max(64, min(self._activity_limit(), height))
        self._layout_activity()

    def _update_activity_runs(self, *, translate=False) -> bool:
        runs = self._activity_history.run_ids()
        if not translate and runs == self._activity_runs:
            return False
        self._activity_runs = runs
        current = self._activity_filter.run_id
        self.activity_run_combo.configure(values=(t("gui.activity_all_runs"), *(
            t("gui.activity_run", run=run) for run in runs
        )))
        self.activity_run_combo.current(runs.index(current) + 1 if current in runs else 0)
        return current is not None and current not in runs

    def _apply_activity_filter(self, _event=None) -> None:
        index = self.activity_run_combo.current()
        selected_only = self.activity_selected_var.get()
        ids = self.tree.selection() if selected_only else ()
        filters = ActivityFilter(
            run_id=self._activity_runs[index - 1] if index > 0 else None,
            errors_only=self.activity_errors_var.get(),
            selected_only=selected_only,
            task_id=int(ids[0]) if len(ids) == 1 else None,
        )
        if filters != self._activity_filter:
            self._activity_filter = filters
            self._render_log_entries()

    def _follow_activity(self) -> None:
        if self.activity_follow_var.get():
            self.log_text.see("end")

    def _activity_preview(self) -> None:
        entry = self._activity_last
        text = entry.message.partition("\n")[0] if entry else t("gui.activity_empty")
        self.activity_preview.configure(text=text[:250])

    def _insert_log_entry(self, entry: ActivityEntry) -> None:
        self.log_text.insert("end", entry.line(), (entry.severity,) if entry.severity else ())
        self._activity_last = entry

    def _append_log(
        self, message: str, tag: str | None = None, *, run_id: int | None = None, task_id: int | None = None,
    ) -> None:
        was_empty = not self._activity_history.entries
        entry, evicted = self._activity_history.append(str(message), tag, run_id=run_id, task_id=task_id)
        if was_empty:
            self._update_activity_export_buttons()
        if self._update_activity_runs():
            self._apply_activity_filter()
            return
        matches = self._activity_filter.matches
        removed = [old for old in evicted if matches(old)]
        visible = matches(entry)
        if not (visible or removed):
            return
        log = self.log_text
        follow = self.activity_follow_var.get() and (not self.activity_visible or log.yview()[1] == 1.0)
        log.configure(state="normal")
        if removed:
            if not follow:
                log.mark_set("activity_top", "@0,0")
            lines = sum(old.message.count("\n") + 1 for old in removed)
            log.delete("1.0", f"1.0 + {lines} lines")
            if self._activity_last in removed:
                self._activity_last = None
        if visible:
            self._insert_log_entry(entry)
        if follow:
            log.see("end")
        elif removed:
            log.yview("activity_top")
            log.mark_unset("activity_top")
        log.configure(state="disabled")
        self._activity_preview()

    def _append_log_key(
        self, key: str, tag: str | None = None, *, run_id: int | None = None,
        task_id: int | None = None, **kwargs,
    ) -> None:
        self._append_log(t(key, **kwargs), tag, run_id=run_id, task_id=task_id)

    def _append_log_factory(self, factory, tag: str | None = None, *, run_id: int | None = None) -> None:
        self._append_log(factory(), tag, run_id=run_id)

    def _render_log_entries(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self._activity_last = None
        for entry in self._activity_history.entries:
            if self._activity_filter.matches(entry):
                self._insert_log_entry(entry)
        self._activity_preview()
        if self.activity_follow_var.get():
            self.log_text.see("end")
        else:
            self.log_text.yview_moveto(0)
        self.log_text.configure(state="disabled")

    def _clear_log(self) -> None:
        self._activity_history.clear()
        self._update_activity_export_buttons()
        if self._update_activity_runs():
            self._apply_activity_filter()
        else:
            self._render_log_entries()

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
        self.percent_label.configure(text=t("gui.processed", percent=format_percent(percent)))

    def _set_progress(self, percent: float, message: str) -> None:
        self._show_processed(percent)
        self._set_status_text(message)

    def _input_toggle_text(self) -> str:
        return t("gui.input_toggle") + (" ▾" if self.input_visible else " ▸")

    def _toggle_input(self) -> None:
        self._set_input_visible(not self.input_visible, focus=True)

    def _set_input_visible(self, visible: bool, *, focus: bool = False) -> None:
        self.input_visible = visible
        if visible:
            self.input_panel.grid()
            if focus:
                self.workspace_view.yview_moveto(0)
                self.links_text.focus_set()
        else:
            self.input_panel.grid_remove()
            # Finish reflow before positioning the queue against the shorter editor.
            self.root.update_idletasks()
            self.workspace_view.yview_moveto(0)
            if focus:
                self.tree.focus_set()
                self.root.after_idle(self._show_queue)
        self.input_toggle_btn.configure(text=self._input_toggle_text())
        self.root.after_idle(self._arrange_workspace)

    def _advanced_toggle_text(self) -> str:
        arrow = " ▾" if self.advanced_visible else " ▸"
        return t("gui.advanced") + arrow

    def _troubleshooting_caption(self) -> str:
        invalid = any(key in self._performance_errors() for key in ("retries", "timeout", "render_timeout"))
        mark = " (!)" if invalid else ""
        return t("gui.troubleshooting") + mark + (" ▾" if self.troubleshooting_visible else " ▸")

    def _toggle_troubleshooting(self) -> None:
        self.troubleshooting_visible = not self.troubleshooting_visible
        if self.troubleshooting_visible:
            self.troubleshooting_frame.pack(after=self.troubleshooting_toggle_btn, fill="x", pady=(4, 0))
        else:
            self.troubleshooting_frame.pack_forget()
        self.troubleshooting_toggle_btn.configure(text=self._troubleshooting_caption())
        self._schedule_layout()

    def _toggle_advanced(self) -> None:
        self.advanced_visible = not self.advanced_visible
        if self.advanced_visible:
            self.advanced_frame.grid()
            self._detect_browser()
        else:
            self.advanced_frame.grid_remove()
        self.advanced_toggle_btn.configure(text=self._advanced_toggle_text())
        self.root.update_idletasks()
        self._arrange_workspace()
        self.root.after_idle(self._show_queue)

    def _insert_task_row(self, task: QueueTask, index: int | str = "end") -> None:
        iid = str(task.id)
        self.tree.insert(
            "", index, iid=iid, values=self._queue_row_values(task),
            tags=(task.status.lower(),),
        )
        if not hasattr(self, "_queue_visible_ids"):
            return
        if self._matches_queue_view(task):
            self._queue_visible_ids.add(iid)
        else:
            self.tree.detach(iid)

    def _queue_filter_active(self) -> bool:
        return hasattr(self, "queue_search_var") and (
            self._queue_filter_mode != "all" or bool(self.queue_search_var.get().strip())
        )

    def _matches_queue_view(self, task: QueueTask) -> bool:
        if not self._queue_filter_active():
            return True
        return matches_queue_filter(
            task, self.queue_search_var.get().strip(), self._queue_filter_mode, self._shared_folder_text(),
        )

    def _focus_queue_search(self, _event=None):
        self.queue_search_entry.focus_set()
        self.queue_search_entry.selection_range(0, "end")
        return "break"

    def _select_queue_filter(self, _event=None):
        index = self.queue_filter.current()
        if index >= 0:
            self._set_queue_filter(QUEUE_FILTERS[index])

    def _set_queue_filter(self, mode: str) -> None:
        self._queue_filter_mode = mode
        self.queue_filter.current(QUEUE_FILTERS.index(mode))
        self._refresh_queue_filter()

    def _clear_queue_filter(self, _event=None):
        self._queue_filter_mode = "all"
        self.queue_filter.current(0)
        self.queue_search_var.set("")
        return "break"

    def _forget_hidden_queue_rows(self, hidden: set[str]) -> None:
        if not hidden:
            return
        selected = tuple(iid for iid in self.tree.selection() if iid in hidden)
        if selected:
            self.tree.selection_remove(*selected)
        if self.tree.focus() in hidden:
            self.tree.focus("")
        if self.details and str(self.details.task.id) in hidden:
            self.details.close(return_focus=False)

    def _sync_queue_view(self) -> None:
        visible = tuple(str(task.id) for task in self.tasks
                        if self._matches_queue_view(task) and self.tree.exists(str(task.id)))
        visible_ids = set(visible)
        self._forget_hidden_queue_rows(self._queue_visible_ids - visible_ids)
        self.tree.set_children("", *visible)
        self._queue_visible_ids = visible_ids

    def _refresh_queue_filter(self, *_args) -> None:
        self._sync_queue_view()
        self._on_tree_select()

    def _queue_caption(self, key: str) -> str:
        if self._queue_filter_active():
            return t("gui.queue_wide_" + key.removeprefix("gui."))
        return t(key)

    def _refresh_task_row(self, task: QueueTask) -> None:
        iid = str(task.id)
        if not hasattr(self, "tree") or not self.tree.exists(iid):
            return
        request = self.item_cancel_events.get(task.id)
        cancelling = request is not None and (request.is_set() or self.cancel_event.is_set())
        self.tree.item(
            iid, values=self._queue_row_values(task, cancelling),
            tags=(task.status.lower(),),
        )
        if self._queue_filter_active():
            visible = iid in self._queue_visible_ids
            matches = self._matches_queue_view(task)
            if visible and not matches:
                self._forget_hidden_queue_rows({iid})
                self.tree.detach(iid)
                self._queue_visible_ids.remove(iid)
            elif matches and not visible:
                index = 0
                for row in self.tasks:
                    if row.id == task.id:
                        break
                    index += str(row.id) in self._queue_visible_ids
                self.tree.move(iid, "", index)
                self._queue_visible_ids.add(iid)
            if visible != matches:
                self._update_queue_visible_count()
                self._on_tree_select()
        if self.details and self.details.task is task:
            self.details.refresh()

    def _queue_row_values(self, task: QueueTask, cancelling=False) -> tuple:
        values = self.queue_view.values(task, cancelling)
        staging = getattr(self, "queue_staging", None)
        if staging and staging.is_staged(task.id):
            return (*values[:4], t("gui.stage_next_batch"), values[5])
        return values

    def _draft_changed(self, _event) -> None:
        if self.links_text.edit_modified():
            self.links_text.edit_modified(False)
            self._update_start_controls()

    def _update_start_controls(self) -> None:
        idle = not (self.busy or self._pdf_operation_busy or self._closing
                    or self._configuring_pdf_actions or self._batch_completing)
        valid = not self._performance_errors()
        pending = len(self._download_targets())
        review = self._draft_review()
        new = len(review.links)
        draft = bool(new or review.duplicates or review.rejected)
        count = pending + new if new or not draft else 0
        caption = self._queue_caption("gui.add_download" if draft else "gui.download_pending")
        self.download_btn.configure(
            text=f"{caption} ({count})", state="normal" if idle and valid and count else "disabled"
        )
        self.pdf_actions_btn.state(["!disabled" if idle and valid and pending else "disabled"])
        self._style_download_button()
        if draft and pending and idle and valid:
            self.queued_only_btn.configure(text=f"{self._queue_caption('gui.queued_only')} ({pending})")
            self.queued_only_btn.grid()
        else:
            self.queued_only_btn.grid_remove()
        help_keys = []
        if self.busy and not self._destination_launch and not self.cancel_event.is_set():
            help_keys.append("gui.pause_help")
        elif not idle:
            help_keys.append("gui.start_blocked_busy")
        elif not valid:
            help_keys.append("gui.performance_invalid")
        elif draft and not new:
            help_keys.append("gui.start_blocked_draft")
        elif draft:
            help_keys.append("gui.start_scope_draft")
        elif not pending:
            help_keys.append("gui.start_blocked_empty")
        elif self._selected_tasks() and not self._download_targets(selected=True):
            help_keys.append("gui.start_blocked_selection")
        if self._queue_filter_active() and idle:
            help_keys.append("gui.start_scope_filtered")
        self.start_help_label.configure(text=" ".join(t(key) for key in help_keys))
        if help_keys:
            self.start_help_label.grid()
        else:
            self.start_help_label.grid_remove()
        self.links_hint_label.configure(text=t(
            "gui.draft_preview", new=new, pending=pending,
            duplicates=review.duplicates, rejected=len(review.rejected),
        ) if draft else t("gui.links_hint"))
        can_edit_draft = not self._pdf_operation_busy and not self._closing
        self.add_btn.state(["!disabled" if can_edit_draft and draft else "disabled"])
        self.clear_draft_btn.state(["!disabled" if can_edit_draft and draft else "disabled"])
        self.paste_btn.configure(default="active" if idle and not draft and not pending else "normal")

    def _update_browser_display(self) -> None:
        self.detected_browser_label.configure(text=t(self._browser_status_key, path=self._browser_status_path))
        available = self._browser_status_key == "gui.browser_detected" and not (self.busy or self._pdf_operation_busy)
        self.test_browser_btn.state(["!disabled" if available else "disabled"])

    def _update_queue_visible_count(self) -> None:
        self.queue_visible_label.configure(text=t(
            "gui.queue_filter_count", visible=len(self._queue_visible_ids), total=len(self.tasks),
        ))
        self.clear_queue_filter_btn.state(["!disabled" if self._queue_filter_active() else "disabled"])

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
        self._update_queue_visible_count()

        selected = self._selected_tasks()
        editable = self._editable_selected_tasks()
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
        errors = self._performance_errors()
        for key, (label, suffix) in self._performance_labels.items():
            text = t("gui.advanced_" + suffix)
            if key in errors:
                low, high = errors[key]
                text += " · " + (t("gui.troubleshooting_integer") if high == 2**31 - 1 else
                                 t("gui.performance_range", low=low, high=high))
            label.configure(text=text, fg=self._palette()["danger" if key in errors else "text_muted"])
        self.troubleshooting_toggle_btn.configure(text=self._troubleshooting_caption())
        self._update_browser_display()
        failed = sum(task.status == "Failed" for task in self.tasks)
        cancelled = sum(task.status == "Cancelled" for task in self.tasks)
        self.retry_failed_btn.configure(text=f"{self._queue_caption('gui.retry_failed')} ({failed})")
        self.restart_cancelled_btn.configure(text=f"{self._queue_caption('gui.restart_cancelled')} ({cancelled})")
        self.remove_finished_btn.configure(text=self._queue_caption("gui.remove_finished"))
        self.clear_btn.configure(text=self._queue_caption("gui.clear"))
        if failed or cancelled:
            self.maintenance_tools.grid()
        else:
            self.maintenance_tools.grid_remove()
        count = len(self._cancellable_tasks(selected))
        self.cancel_selected_btn.configure(text=f"{t('gui.cancel_selected')} ({count})")
        set_enabled(self.cancel_selected_btn, count > 0)
        self.selection_label.configure(text=t("gui.selected_count", count=len(selected)))
        set_enabled(self.details_btn, len(selected) == 1)
        self._update_start_controls()
        self._update_staging_controls()
        set_enabled(self.paste_btn, not self._pdf_operation_busy and not self._closing)
        set_enabled(self.load_links_btn, not self._pdf_operation_busy and not self._closing)
        set_enabled(self.browse_btn, idle)
        set_enabled(self.download_selected_btn, idle and not errors and has_runnable)
        can_edit = not self._pdf_operation_busy and not self._closing
        set_enabled(self.set_folder_btn, can_edit and has_editable)
        self.folder_menu.entryconfigure(1, state="normal" if can_edit and has_custom else "disabled")
        set_enabled(self.set_name_btn, can_edit and has_editable)
        self.name_menu.entryconfigure(1, state="normal" if can_edit and has_custom_name else "disabled")
        set_enabled(self.remove_btn, idle and has_selection)
        set_enabled(self.clear_btn, idle and total > 0)
        if self._last_removal:
            self.undo_cleanup_btn.configure(text=t("gui.undo_cleanup", count=len(self._last_removal.rows)))
            self.undo_cleanup_btn.pack(side="left", padx=(6, 0))
            set_enabled(self.undo_cleanup_btn, idle)
        else:
            self.undo_cleanup_btn.pack_forget()
        set_enabled(self.retry_failed_btn, idle and not errors and failed > 0)
        set_enabled(self.restart_cancelled_btn, idle and not errors and cancelled > 0)
        set_enabled(self.remove_finished_btn, idle and finished > 0)
        set_enabled(self.accept_clipboard_btn, idle)
        clearing_history = self._history_clear_pending or self._history_clear_active
        set_enabled(self.clear_history_btn, idle and not clearing_history)
        self.remember_queue_check.configure(state="disabled" if clearing_history or self._closing else "normal")
        self._update_queue_privacy()
        set_enabled(self.queue_transfer_btn, can_edit)
        self.queue_transfer_menu.entryconfigure(1, state="normal" if can_edit and total else "disabled")
        pdf_cancel = self._pdf_sequence_cancel
        self.cancel_btn.configure(text=t("gui.d07.cancel_button" if pdf_cancel is not None else "gui.cancel"))
        set_enabled(self.cancel_btn, (self.busy and not self.cancel_event.is_set())
                    or (pdf_cancel is not None and not pdf_cancel.is_set()))
        self._update_batch_outcome()
        self._update_footer_buttons()
        self._schedule_layout()

    def _update_queue_privacy(self) -> None:
        key = self._queue_privacy_status_key()
        text = t(key) if key else ""
        retry = key in ("gui.queue_privacy_conflict", "gui.queue_privacy_failed")
        enabled = not (self.busy or self._pdf_operation_busy or self._closing
                       or self._history_clear_pending or self._history_clear_active)
        display = (text, retry, enabled)
        if display == self._queue_privacy_display:
            return
        self._queue_privacy_display = display
        if text:
            self._queue_privacy_label.configure(text=text)
            self._queue_privacy_frame.pack(fill="x", pady=(3, 0))
        else:
            self._queue_privacy_frame.pack_forget()
        if retry:
            self.retry_queue_privacy_btn.pack(anchor="w", pady=(3, 0))
            self.retry_queue_privacy_btn.configure(state="normal" if enabled else "disabled")
        else:
            self.retry_queue_privacy_btn.pack_forget()
        self._schedule_layout()

    def _update_activity_export_buttons(self) -> None:
        state = "!disabled" if self._activity_history.entries else "disabled"
        for widget in (self.copy_log_btn, self.redact_log_btn, self.save_log_btn):
            widget.state([state])

    def _update_staging_controls(self) -> None:
        self.stage_count_label.configure(text=t("gui.stage_count", count=len(self.queue_staging.staged_ids)))
        self.stage_auto_start_check.configure(text=t("gui.stage_auto_start"))
        self.stage_auto_start_var.set(self.queue_staging.auto_start_enabled)
        available = self.busy and not (self.cancel_event.is_set() or self._closing)
        self.stage_auto_start_check.state(["!disabled" if available else "disabled"])
        if self.busy:
            self.stage_frame.grid()
        else:
            self.stage_frame.grid_remove()

    def _update_footer_buttons(self) -> None:
        if not hasattr(self, "open_pdf_btn"):
            return
        selected = self._selected_tasks()
        if selected:
            has_pdf = len(selected) == 1 and selected[0].status == "Done" and selected[0].result_path
        elif self._queue_filter_active():
            has_pdf = False
        else:
            saved = [task.result_path for task in reversed(self.tasks)
                     if task.status == "Done" and task.result_path]
            if self.last_pdf not in saved or not self.last_pdf.is_file():
                self.last_pdf = next((path for path in saved if path.is_file()), None)
            has_pdf = self.last_pdf is not None
        self.open_pdf_btn.state(["!disabled" if has_pdf else "disabled"])
        if not hasattr(self, "selection_bar"):
            return
        self._refresh_details()
        can_export = not self.busy and not self._pdf_operation_busy
        self.export_pages_btn.state(["!disabled" if can_export else "disabled"])
        merge_count = self._merge_selection_count(selected)
        self.merge_btn.configure(text=f"{t('gui.merge_short')} ({merge_count})")
        can_merge = not self.busy and not self._pdf_operation_busy and merge_count >= 2
        self.merge_btn.state(["!disabled" if can_merge else "disabled"])
        folder_available = len(selected) <= 1 and not (selected and selected[0].status == "Missing")
        self.open_folder_btn.configure(text=t(
            "gui.open_shared_folder" if self._queue_filter_active() and not selected else "gui.open_folder"
        ))
        self.open_folder_btn.state(["!disabled" if folder_available else "disabled"])
        controls = [self.selection_label]
        if len(selected) == 1:
            controls.append(self.details_btn)
        if self._editable_selected_tasks():
            if not self.busy and self._download_targets(selected=True):
                controls.append(self.download_selected_btn)
            controls.extend((self.set_folder_btn, self.set_name_btn))
        if has_pdf:
            controls.append(self.open_pdf_btn)
            if selected:
                controls.append(self.export_pages_btn)
        if folder_available:
            controls.append(self.open_folder_btn)
        if merge_count >= 2:
            controls.append(self.merge_btn)
        if selected:
            controls.append(self.cancel_selected_btn if self.busy else self.remove_btn)
        self._selection_controls = tuple(controls)
        self._arrange_selection()

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        if busy:
            self.shared_entry.state(["disabled"])
            self.cancel_btn.state(["!disabled"])
            self.pause_btn.state(["disabled" if self._destination_launch else "!disabled"])
            self.pause_btn.configure(text=t("gui.pause"))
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
