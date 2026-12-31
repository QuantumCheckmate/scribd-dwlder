"""Tkinter GUI for Scribd PDF Downloader."""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, messagebox

from .. import settings as settings_store
from ..browser import find_browser
from ..filesystem import (
    _cleanup_owned_temp,
    _create_sibling_temp,
    _paths_alias,
    default_download_dir,
    sanitize_filename,
)
from ..gui_queue_transfer import (
    MAX_QUEUE_TRANSFER_BYTES,
    QueueTransferError,
    decode_queue_transfer,
    encode_queue_transfer,
    preview_queue_transfer,
)
from ..gui_staging import QueueStaging
from ..gui_state import (
    BatchOutcome,
    QueueRemoval,
    QueueState,
    QueueTask,
    WorkerEvent,
)
from ..i18n import (
    DEFAULT_LANGUAGE,
    LANGUAGES,
    normalize_language,
    t,
)
from ..i18n import set_language as set_ui_language
from ..models import APP_NAME, DownloadError, DownloadOptions
from ..parsing import extract_scribd_links, review_links
from . import text_dialog
from .activity import ActivityHistory, redact_activity
from .bulk_name_dialog import BulkNameDialog
from .controller import DestinationLaunch, QueueController
from .details import DetailsWindow
from .presentation import QueueView, document_label
from .queue_actions import QueueMove, reorder_queue
from .queue_transfer_dialog import QueueTransferDialog
from .settings_autosave import (
    SettingsAutosave,
    SettingsSaveFailure,
    SettingsWriteOutcome,
    SettingsWriteRequest,
)
from .settings_autosave import write_settings as write_settings_snapshot
from .themes import DEFAULT_THEME, THEMES, ThemeMixin
from .widgets import DEFAULT_WINDOW_HEIGHT, DEFAULT_WINDOW_WIDTH, WidgetMixin

MAX_PARALLEL_DOWNLOADS = 2
MAX_PARALLEL_LIMIT = 8
DEFAULT_WORKERS = 8
DEFAULT_BATCH_SIZE = DownloadOptions.batch_size
PERFORMANCE_FIELDS = {
    "parallel": ("parallel_var", MAX_PARALLEL_DOWNLOADS, 1, MAX_PARALLEL_LIMIT),
    "workers": ("workers_var", DEFAULT_WORKERS, 1, 32),
    "batch_size": ("batch_size_var", DEFAULT_BATCH_SIZE, 1, 100),
}
TROUBLESHOOTING_FIELDS = {
    "retries": ("retries_var", DownloadOptions.retries, 1, 2**31 - 1),
    "timeout": ("timeout_var", DownloadOptions.timeout, 1, 2**31 - 1),
    "render_timeout": ("render_timeout_var", DownloadOptions.render_timeout, 1, 2**31 - 1),
}
BATCH_FIELDS = {**PERFORMANCE_FIELDS, **TROUBLESHOOTING_FIELDS}


def _clamp_int(raw, default: int, low: int, high: int) -> int:
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        value = default
    return max(low, min(high, value))

def _enable_dpi_awareness() -> None:
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def _open_path(path: Path) -> None:
    if sys.platform.startswith("win"):
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


class ScribdDownloaderGUI(QueueController, WidgetMixin, ThemeMixin):
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.queue: queue.Queue[WorkerEvent] = queue.Queue()
        self.worker: threading.Thread | None = None
        self.cancel_event = threading.Event()
        self.pause_event = threading.Event()
        self.paused = False
        self.last_pdf: Path | None = None
        self.busy = False
        self._run_id = 0
        self._destination_launch: DestinationLaunch | None = None
        self._closing = False
        self._confirming_close = False
        self._finishing_close = False
        self._destroyed = False
        self._batch_completing = False
        self._pdf_operation_busy = False
        self._pdf_operation_id = 0
        self._pdf_sequence_cancel: threading.Event | None = None
        self._configured_pdf_run = None
        self._configuring_pdf_actions = False

        self.queue_state = QueueState()
        self.queue_staging = QueueStaging(self.queue_state)
        self._last_removal: QueueRemoval | None = None
        self._batch_outcome: BatchOutcome | None = None
        self.queue_view = QueueView()
        self.details: DetailsWindow | None = None
        self.run_task_ids: list[int] = []
        self.item_cancel_events: dict[int, threading.Event] = {}

        self.theme_name = DEFAULT_THEME
        self._activity_history = ActivityHistory()
        self._status_spec = lambda: t("gui.ready_status")

        self._saved_settings, self._settings_revision = (
            settings_store.load_settings_with_revision()
        )
        self._settings_results: queue.SimpleQueue[tuple[SettingsWriteRequest, SettingsWriteOutcome]] = (
            queue.SimpleQueue()
        )
        self._settings_autosave = SettingsAutosave(
            collect=self._collect_settings, schedule=root.after, cancel=root.after_cancel,
            submit=self._submit_settings_snapshot, revision=self._settings_revision,
        )
        self._history_clear_pending = False
        self._history_clear_active = False
        self._queue_scrub_saved = True
        self._autosave_error_key: str | None = None
        saved_theme = self._saved_settings.get("theme")
        self.theme_name = (
            saved_theme if isinstance(saved_theme, str) and saved_theme in THEMES else DEFAULT_THEME
        )
        saved_language = DEFAULT_LANGUAGE
        try:
            saved_language = normalize_language(
                str(self._saved_settings.get("language") or DEFAULT_LANGUAGE)
            )
        except ValueError:
            pass
        self.language = set_ui_language(saved_language)
        self._language_codes = {
            name: code for code, name in LANGUAGES.items()
        }
        self._themed: list[tuple[tk.Widget, str, str]] = []
        saved_shared = self._saved_settings.get("shared_folder")
        if not isinstance(saved_shared, str) or not saved_shared.strip():
            saved_shared = default_download_dir()

        self.shared_folder_var = tk.StringVar(value=saved_shared.strip())
        self.language_var = tk.StringVar(value=LANGUAGES[self.language])
        preferences = settings_store.CompletionPreferences.from_settings(self._saved_settings)
        self.sound_var = tk.BooleanVar(value=preferences.sound)
        self.flash_var = tk.BooleanVar(value=preferences.flash)
        self.open_when_finished_var = tk.BooleanVar(value=preferences.open_folder)
        self.summary_var = tk.StringVar(value=preferences.summary)
        self.summary_display_var = tk.StringVar()
        self.clipboard_var = tk.BooleanVar(value=preferences.clipboard)
        self.remember_queue_var = tk.BooleanVar(value=preferences.remember_queue)
        self._clipboard_suggestion: tuple[str, ...] = ()
        saved_advanced = self._saved_settings.get("advanced")
        if not isinstance(saved_advanced, dict):
            saved_advanced = {}
        self.parallel_var = tk.StringVar(
            value=str(
                _clamp_int(
                    saved_advanced.get("parallel"),
                    MAX_PARALLEL_DOWNLOADS,
                    1,
                    MAX_PARALLEL_LIMIT,
                )
            )
        )
        self.workers_var = tk.StringVar(
            value=str(
                _clamp_int(
                    saved_advanced.get("workers"),
                    DEFAULT_WORKERS,
                    1,
                    32,
                )
            )
        )
        self.batch_size_var = tk.StringVar(
            value=str(
                _clamp_int(
                    saved_advanced.get("batch_size"),
                    DEFAULT_BATCH_SIZE,
                    1,
                    100,
                )
            )
        )
        saved_browser = saved_advanced.get("browser_path")
        self.browser_var = tk.StringVar(
            value=saved_browser.strip()
            if isinstance(saved_browser, str)
            else ""
        )
        self.keep_temp_var = tk.BooleanVar(
            value=bool(saved_advanced.get("keep_temp", False))
        )
        self.advanced_visible = False
        self.troubleshooting_visible = False
        for key, (name, default, low, high) in TROUBLESHOOTING_FIELDS.items():
            raw = saved_advanced.get(key)
            try:
                value = int(str(raw).strip())
            except ValueError:
                value = default
            setattr(self, name, tk.StringVar(value=str(value if low <= value <= high else default)))
        self._valid_performance = {key: int(getattr(self, name).get())
                                   for key, (name, *_limits) in BATCH_FIELDS.items()}
        self._saved_performance = self._valid_performance.copy()
        self._browser_status_key = "gui.browser_automatic"
        self._browser_status_path = ""
        self.pin_input_var = tk.BooleanVar(value=self._saved_settings.get("pin_input") is True)

        self._configure_window()
        self._build_ui(commands=self)
        from .help_tips import HelpTips

        self._help_tips = HelpTips(self.root, self._palette)
        for widget, name in (
            (self.queued_only_btn, "pending"), (self.remove_finished_btn, "cleanup"),
            (self.pdf_actions_btn, "pdf"), (self.redact_log_btn, "masking"),
            (self.advanced_toggle_btn, "workers"),
        ):
            self._help_tips.attach(widget, name)
        self.root.bind("<F1>", self._on_help_key, add="+")
        for name, *_limits in BATCH_FIELDS.values():
            getattr(self, name).trace_add("write", self._performance_changed)
        self.browser_var.trace_add("write", self._browser_edited)
        self.shared_folder_var.trace_add("write", self._shared_folder_changed)
        self.remember_queue_var.trace_add("write", self._queue_retention_changed)
        self._apply_theme()
        self._retranslate()
        if self.remember_queue_var.get():
            self._restore_queue(self._saved_settings.get("queue"))
            next_id = self._saved_settings.get("next_task_id")
            if type(next_id) is int:
                self._next_task_id = max(self._next_task_id, next_id)
        self._prefill_from_clipboard()
        if self.tasks and not self.pin_input_var.get() and not self.links_text.get("1.0", "end-1c"):
            self._set_input_visible(False)
            self.root.after_idle(self._show_queue)
        self._update_queue_controls()
        self._update_footer_buttons()
        self._poll_after_id = self.root.after(80, self._poll_queue)

    def set_language(self, language: str) -> None:
        """Switch the interface language and retranslate all visible text."""
        code = normalize_language(language)
        changed = code != self.language
        self._help_tips.dismiss()
        self.language = set_ui_language(code)
        self.language_var.set(LANGUAGES[self.language])
        self._retranslate()
        window = getattr(self, "_help_window", None)
        if window is not None and window.winfo_exists():
            window.show(window.topic)
        if changed:
            self._append_log_key(
                "gui.language_changed_log",
                language=LANGUAGES[self.language],
                tag="muted",
            )

    def _on_language_selected(self, _event=None):
        code = self._language_codes.get(self.language_var.get())
        if code is not None:
            self.set_language(code)

    def _open_help(self, topic="home", origin=None):
        from .help_window import HelpWindow

        self._help_tips.dismiss()
        window = getattr(self, "_help_window", None)
        if window is None or not window.winfo_exists():
            window = self._help_window = HelpWindow(self.root, origin or self.help_btn, self._palette())
        elif origin is not None:
            window.origin = origin
        window.show(topic)
        window.deiconify()
        window.lift()
        window.navigation.focus_set()

    def _on_help_key(self, event):
        from .help_context import topic_for

        origin = event.widget
        grab = self.root.grab_current()
        if grab is None or grab is self.root:
            self._open_help(topic_for(origin), origin)
        return "break"

    def _shared_folder_text(self) -> str:
        return self.shared_folder_var.get().strip() or default_download_dir()

    def _shared_folder_changed(self, *_args) -> None:
        if self.queue_search_var.get().strip():
            self._refresh_queue_filter()
        self._refresh_details()
        self._queue_state_changed()

    def _prefill_from_clipboard(self) -> None:
        if not self.clipboard_var.get():
            return
        try:
            clip = self.root.clipboard_get()
        except Exception:
            return
        review = review_links(clip, self.queue_state.document_ids(), allow_bare_ids=False)
        self._clipboard_suggestion = tuple(review.links)
        self._update_clipboard_suggestion()

    def _dismiss_clipboard_suggestion(self) -> None:
        self._clipboard_suggestion = ()
        self._update_clipboard_suggestion()

    def _accept_clipboard_suggestion(self) -> None:
        if self.busy or not self._clipboard_suggestion:
            return
        text = "\n".join(self._clipboard_suggestion)
        self._dismiss_clipboard_suggestion()
        self._append_draft(text)

    def _change_clipboard_preference(self) -> None:
        if not self.clipboard_var.get():
            self._dismiss_clipboard_suggestion()

    def _quiet_completion(self) -> None:
        for variable in (self.sound_var, self.flash_var, self.open_when_finished_var):
            variable.set(False)
        self.summary_var.set("never")
        self._translate_summary_preference()

    def _clear_saved_history(self) -> None:
        if (self.busy or self._pdf_operation_busy or self._closing or self._destroyed
                or self._history_clear_pending or self._history_clear_active):
            return
        if not messagebox.askyesno(APP_NAME, t("gui.clear_history_confirm"), parent=self.root):
            return
        if self.busy or self._pdf_operation_busy or self._closing or self._destroyed:
            return
        self._history_clear_pending = True
        if self._settings_autosave.in_flight is not None:
            self._settings_autosave.begin_sync()
        self._finish_clear_saved_history()
        if not self._destroyed:
            self._update_queue_controls()

    def _finish_clear_saved_history(self) -> None:
        if not self._history_clear_pending or self._settings_autosave.in_flight is not None:
            return
        self._history_clear_pending = False
        self._history_clear_active = True
        try:
            previous = self.remember_queue_var.get()
            self.remember_queue_var.set(False)
            if self._save_settings():
                self._clear_log()
                self._last_removal = None
                self._batch_outcome = None
                self._set_status_key("gui.history_cleared")
            else:
                self.remember_queue_var.set(previous)
        finally:
            self._history_clear_active = False
            self._update_queue_controls()
            self._finish_pending_close()

    def _import_queue(self) -> None:
        if self._pdf_operation_busy or self._closing:
            return
        chosen = filedialog.askopenfilename(
            parent=self.root, title=t("gui.transfer_import"),
            filetypes=[(t("gui.transfer_filetype"), "*.json")],
        )
        if not chosen or self._destroyed or self._closing:
            return
        try:
            with open(chosen, "rb") as source:
                entries = decode_queue_transfer(source.read(MAX_QUEUE_TRANSFER_BYTES + 1))
        except (OSError, QueueTransferError) as exc:
            self._report_queue_transfer_error(exc)
            return
        rows = preview_queue_transfer(entries, existing_document_ids=self.queue_state.document_ids())
        review = QueueTransferDialog(self.root, rows, self._shared_folder_text()).result
        if not review or self._destroyed or self._closing:
            return
        fields = review.pending_fields()
        if self.remember_queue_var.get():
            # Use the same append rules as the live queue without allocating
            # live IDs or changing active-run membership before the size check.
            proposed = QueueState(list(self.tasks), self.task_by_id.copy(), self._next_task_id)
            preview = QueueStaging(proposed).append_entries(fields)
            if preview.added and len(settings_store._serialize_settings(
                self._collect_settings(queue_state=proposed),
            )) > settings_store.MAX_SETTINGS_BYTES:
                self._report_queue_transfer_error(DownloadError(t("gui.transfer_error_settings_size")))
                return
        imported = self.queue_staging.append_entries(fields)
        for row in imported.added:
            self._insert_task_row(row)
        count = len(imported.added)
        self._append_log_key("gui.transfer_imported", count=count, skipped=len(rows) - count)
        self._queue_state_changed()
        self._update_queue_controls()

    def _report_queue_transfer_error(self, error: Exception) -> None:
        if isinstance(error, QueueTransferError):
            detail = t("gui.transfer_error_" + error.code)
            if error.row_number is not None:
                detail = t("gui.transfer_error_row", row=error.row_number, error=detail)
        else:
            detail = str(error)
        messagebox.showerror(APP_NAME, t("gui.transfer_error", error=detail), parent=self.root)

    def _export_queue(self) -> None:
        if self._pdf_operation_busy or self._closing or not self.tasks:
            return
        try:
            data = encode_queue_transfer(self.tasks)
        except QueueTransferError as exc:
            self._report_queue_transfer_error(exc)
            return
        count = len(self.tasks)
        chosen = filedialog.asksaveasfilename(
            parent=self.root, title=t("gui.transfer_export"), initialfile="queue.json",
            defaultextension=".json", filetypes=[(t("gui.transfer_filetype"), "*.json")],
        )
        if not chosen or self._destroyed or self._closing:
            return
        target = Path(chosen)
        config = settings_store.settings_path()
        protected = (config, *(config.with_name(config.name + suffix) for suffix in (".bak", ".lock")))

        def check_target() -> None:
            if any(_paths_alias(target, path) for path in protected):
                raise DownloadError(t("gui.transfer_error_settings_target"))

        part = None
        try:
            check_target()
            part = _create_sibling_temp(target)
            with part.open("wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            check_target()
            os.replace(part, target)
        except (DownloadError, OSError) as exc:
            self._report_queue_transfer_error(exc)
            return
        finally:
            _cleanup_owned_temp(part)
        self._append_log_key("gui.transfer_exported", count=count, path=target)

    def _paste_links(self) -> None:
        try:
            clip = self.root.clipboard_get()
        except Exception:
            clip = ""
        if not clip.strip():
            return
        self._append_draft(clip)

    def _append_draft(self, text: str) -> None:
        # Preserve existing draft text and keep the insertion undoable as a unit.
        current = self.links_text.get("1.0", "end-1c")
        separator = "\n" if current and not current.endswith("\n") else ""
        self.links_text.edit_separator()
        self.links_text.insert("end", separator + text.rstrip("\r\n"))
        self.links_text.edit_separator()
        self.links_text.see("end")
        self._set_input_visible(True, focus=True)

    def _browse_advanced_browser(self) -> None:
        current = self.browser_var.get().strip()
        initial_dir = ""
        if current:
            try:
                expanded = Path(current).expanduser()
                if expanded.parent.is_dir():
                    initial_dir = str(expanded.parent)
            except OSError:
                initial_dir = ""
        kwargs = {
            "parent": self.root,
            "title": t("gui.advanced_browser_title"),
        }
        if initial_dir:
            kwargs["initialdir"] = initial_dir
        path = filedialog.askopenfilename(**kwargs)
        if path:
            self.browser_var.set(str(Path(path)))

    def _advanced_options(self) -> DownloadOptions:
        if self._performance_errors():
            raise ValueError(t("gui.performance_invalid"))
        browser = self.browser_var.get().strip()
        if browser:
            browser = os.path.expanduser(browser)
        return DownloadOptions(
            workers=self._valid_performance["workers"],
            batch_size=self._valid_performance["batch_size"],
            browser_path=browser or None,
            keep_temp=bool(self.keep_temp_var.get()),
            max_parallel=self._valid_performance["parallel"],
            retries=self._valid_performance["retries"],
            timeout=self._valid_performance["timeout"],
            render_timeout=self._valid_performance["render_timeout"],
        )

    def _performance_errors(self) -> dict[str, tuple[int, int]]:
        errors = {}
        for key, (name, _default, low, high) in BATCH_FIELDS.items():
            try:
                value = int(getattr(self, name).get().strip())
            except ValueError:
                value = 0
            if not low <= value <= high:
                errors[key] = (low, high)
            else:
                self._valid_performance[key] = value
        return errors

    def _performance_changed(self, *_args) -> None:
        self._update_queue_controls()

    def _reset_troubleshooting(self) -> None:
        for name, default, *_limits in TROUBLESHOOTING_FIELDS.values():
            getattr(self, name).set(str(default))

    def _set_performance_defaults(self) -> None:
        for name, default, *_limits in PERFORMANCE_FIELDS.values():
            getattr(self, name).set(str(default))

    def _set_low_memory(self) -> None:
        for variable, value in ((self.parallel_var, "1"), (self.workers_var, "4"), (self.batch_size_var, "20")):
            variable.set(value)

    def _reset_performance_edits(self) -> None:
        for key, (name, *_limits) in PERFORMANCE_FIELDS.items():
            getattr(self, name).set(str(self._saved_performance[key]))

    def _browser_edited(self, *_args) -> None:
        if self.advanced_visible:
            self._detect_browser()

    def _detect_browser(self) -> None:
        raw = self.browser_var.get().strip()
        try:
            path = find_browser(raw or None)
            if path is not None:
                path = str(Path(path).absolute())
        except (DownloadError, ValueError, OSError, RuntimeError):
            path = None
        self._browser_status_key = "gui.browser_detected" if path else (
            "gui.browser_invalid_path" if raw else "gui.browser_missing"
        )
        self._browser_status_path = path or raw
        self._update_browser_display()

    def _test_browser_render(self) -> None:
        if self.busy or self._pdf_operation_busy:
            return
        self._detect_browser()
        if self._browser_status_key != "gui.browser_detected":
            return
        browser = self._browser_status_path

        def render() -> Path:
            from ..renderer import check_local_render

            check_local_render(browser)
            return Path(browser)

        self._start_pdf_operation("browser_check", render, {})

    def _load_links(self) -> None:
        if self._pdf_operation_busy or self._closing:
            return
        path = filedialog.askopenfilename(
            parent=self.root,
            title=t("gui.load_links_title"),
            initialdir=self._shared_folder_text(),
            filetypes=[
                (t("gui.filetype_text"), "*.txt"),
                (t("gui.filetype_all"), "*.*"),
            ],
        )
        if not path or self._destroyed or self._pdf_operation_busy or self._closing:
            return
        try:
            with open(path, encoding="utf-8-sig", errors="replace") as fh:
                text = fh.read()
        except OSError as exc:
            messagebox.showerror(
                APP_NAME,
                t("gui.file_read_error", path=path, error=exc),
                parent=self.root,
            )
            return
        links = extract_scribd_links(text)
        name = os.path.basename(path)
        if not links:
            messagebox.showwarning(
                APP_NAME,
                t("gui.file_no_links", name=name),
                parent=self.root,
            )
            if not text.strip():
                return
        self._append_draft(text)
        self._append_log_key(
            "gui.links_loaded_log", tag="muted", count=len(links), name=name
        )
        self._update_queue_controls()

    def _browse_shared_folder(self) -> None:
        initial = self._shared_folder_text()
        folder = filedialog.askdirectory(
            parent=self.root,
            initialdir=initial,
            title=t("gui.folder_title_shared"),
        )
        if folder:
            self.shared_folder_var.set(folder)

    def _on_links_ctrl_enter(self, _event=None):
        self._add_links_clicked()
        return "break"

    def _set_stage_auto_start(self) -> None:
        if self.busy and not (self._closing or self.cancel_event.is_set()):
            self.queue_staging.set_auto_start(self._run_id, self.stage_auto_start_var.get())
        self._update_staging_controls()

    def _try_staged_start(self) -> None:
        staging = self.queue_staging
        run_id = staging.pending_auto_start_run_id
        if run_id is None:
            return
        rows = staging.take_auto_start(
            run_id, output_pending=self._pdf_operation_busy or self._batch_completing,
            blocked=self._closing or self._confirming_close or self._destroyed or self.busy,
        )
        if rows:
            self._start_tasks(list(rows))

    def _download_with_pdf_actions(self) -> None:
        if (self.busy or self._pdf_operation_busy or self._closing
                or self._batch_completing or self._configuring_pdf_actions or self._performance_errors()):
            return
        targets = self._download_targets()
        if not targets:
            return

        from .pdf_actions_dialog import PdfActionSource, configure_pdf_actions

        shared = Path(self._shared_folder_text()).expanduser().absolute()
        sources = []
        for row in targets:
            label, number = document_label(row)
            folder = Path(row.custom_dir).expanduser().absolute() if row.custom_dir else shared
            stem = sanitize_filename(Path(label).stem, number or str(row.id))[:80]
            sources.append(PdfActionSource(row.id, label, folder / f"{stem}-{row.id}-pages.pdf"))
        protected = tuple(row.result_path for row in self.tasks if row.result_path is not None)
        inputs = tuple((row.id, row.url, row.custom_dir, row.custom_name) for row in targets)
        shared_text = self._shared_folder_text()
        self._configuring_pdf_actions = True
        self._update_start_controls()
        try:
            config = configure_pdf_actions(
                self.root, tuple(sources), suggested_merge_target=shared / "merged-batch.pdf",
                protected_paths=protected,
            )
        finally:
            self._configuring_pdf_actions = False
            if not self._destroyed:
                self._update_start_controls()
        if config is None or self._closing or self._destroyed:
            return
        current = tuple((row.id, row.url, row.custom_dir, row.custom_name) for row in self._download_targets())
        if inputs != current or shared_text != self._shared_folder_text():
            self._set_status_key("gui.d07.queue_changed")
            return
        self._start_tasks(targets, pdf_actions=config)

    def _on_tree_select(self) -> None:
        self._update_queue_controls()
        self._apply_activity_filter()

    def _refresh_details(self) -> None:
        if self.details:
            self.details.refresh()

    def _show_details(self) -> None:
        selected = self._selected_tasks()
        if len(selected) != 1:
            return
        if self.details:
            self.details.close()
        self.details = DetailsWindow(self, selected[0])

    def _on_tree_double_click(self, event):
        iid = self.tree.identify_row(event.y)
        if iid:
            self.tree.selection_set(iid)
            self.tree.focus(iid)
            self._activate_selected()
        return "break"

    def _select_focused_row(self):
        if not self.tree.selection() and self.tree.focus() in self._queue_visible_ids:
            self.tree.selection_set(self.tree.focus())

    def _activate_selected(self, _event=None):
        self._select_focused_row()
        selected = self._selected_tasks()
        if len(selected) == 1 and not self._pdf_operation_busy:
            task = selected[0]
            if task.status == "Done" and task.result_path:
                self._open_task_pdf(task)
            elif task.status in ("Failed", "Missing"):
                self._show_details()
            elif not self.busy:
                self._set_selected_folder()
            else:
                self._show_details()
        return "break"

    def _rename_selected(self, _event):
        self._select_focused_row()
        self._set_selected_name()
        return "break"

    def _on_tree_menu_key(self, _event):
        self._select_focused_row()
        selected = self.tree.selection()
        if selected:
            iid = self.tree.focus() if self.tree.focus() in selected else selected[0]
            self.tree.focus(iid)
            self._show_queue()
            self.root.update_idletasks()
            bounds = self.tree.bbox(iid)
            if bounds:
                x, y, _, height = bounds
                self._popup_row_menu(self.tree.winfo_rootx() + x + 12,
                                     self.tree.winfo_rooty() + y + height, keyboard=True)
        return "break"

    def _on_tree_right_click(self, event):
        iid = self.tree.identify_row(event.y)
        if iid:
            if iid not in self.tree.selection():
                self.tree.selection_set(iid)
            self.tree.focus(iid)
            self._popup_row_menu(event.x_root, event.y_root)
        return "break"

    def _popup_row_menu(self, x, y, *, keyboard=False):
        self.tree.focus_set()
        self._update_queue_controls()
        menu = self._populate_tree_menu()
        first = None
        if keyboard:
            first = next((i for i in range(menu.index("end") + 1)
                          if menu.type(i) == "command" and menu.entrycget(i, "state") == "normal"), None)
            if first is None:
                return
        menu.tk_popup(x, y, first)

    def _populate_tree_menu(self) -> tk.Menu:
        menu = self.tree_menu
        menu.delete(0, "end")
        selected = self._selected_tasks()
        editable = self._editable_selected_tasks()
        runnable = self._download_targets(selected=True)
        idle = not self.busy and not self._pdf_operation_busy
        can_edit = not self._pdf_operation_busy and not self._closing
        if self.busy:
            cancellable = self._cancellable_tasks(selected)
            cancel_label = (
                t("gui.cancel_this_document")
                if len(selected) == 1
                else f"{t('gui.cancel_selected')} ({len(cancellable)})"
            )
            menu.add_command(
                label=cancel_label,
                command=self._cancel_selected_downloads,
                state="normal" if cancellable else "disabled",
            )
            menu.add_separator()
        menu.add_command(
            label=t("gui.details"), command=self._show_details,
            state="normal" if len(selected) == 1 else "disabled",
        )
        download_label = (
            t("gui.download_this_document")
            if len(selected) == 1
            else t("gui.download_selected")
        )
        menu.add_command(
            label=download_label,
            command=self.start_selected_download,
            state="normal" if idle and runnable else "disabled",
        )
        self._add_priority_commands(menu, selected)
        menu.add_separator()
        menu.add_command(
            label=t("gui.set_folder"),
            command=self._set_selected_folder,
            state="normal" if can_edit and editable else "disabled",
        )
        menu.add_command(
            label=t("gui.use_shared"),
            command=self._use_shared_folder,
            state=(
                "normal"
                if can_edit and any(task.custom_dir for task in editable)
                else "disabled"
            ),
        )
        menu.add_command(
            label=t("gui.set_name"), accelerator="F2",
            command=self._set_selected_name,
            state="normal" if can_edit and editable else "disabled",
        )
        menu.add_command(
            label=t("gui.default_name"),
            command=self._default_selected_name,
            state=(
                "normal"
                if can_edit and any(task.custom_name for task in editable)
                else "disabled"
            ),
        )
        menu.add_command(
            label=t("gui.bulk_name_title"), command=self._preview_bulk_names,
            state="normal" if can_edit and editable else "disabled",
        )
        menu.add_separator()
        menu.add_command(
            label=t("gui.remove"), accelerator="Delete",
            command=self._remove_selected,
            state="normal" if idle and selected else "disabled",
        )
        menu.add_separator()
        done_pdfs = self._selected_done_pdfs()
        menu.add_command(
            label=t("gui.export_pages"),
            command=self._export_pages,
            state="normal" if idle and len(selected) == len(done_pdfs) == 1 else "disabled",
        )
        menu.add_command(
            label=t("gui.merge_selected"),
            command=self._merge_selected,
            state="normal" if idle and self._merge_selection_count(selected) >= 2 else "disabled",
        )
        return menu

    def _add_priority_commands(self, menu: tk.Menu, selected: list[QueueTask]) -> None:
        ids = [row.id for row in selected]
        moves: tuple[QueueMove, ...] = ("up", "down", "top")
        for move in moves:
            changed = self._queue_move_order(ids, move) != self.tasks
            menu.add_command(
                label=t(f"gui.queue_move_{move}"), command=lambda move=move: self._move_selected(move),
                state="normal" if changed else "disabled",
            )

    def _queue_move_order(self, ids: list[int], move: QueueMove) -> list[QueueTask]:
        if self._closing or self._pdf_operation_busy or not ids:
            return self.tasks
        return reorder_queue(self.tasks, ids, move, locked_ids=self.run_task_ids)

    def _move_selected(self, move: QueueMove) -> None:
        order = self._queue_move_order([row.id for row in self._selected_tasks()], move)
        if order == self.tasks:
            return
        self.tasks[:] = order
        self._queue_state_changed()
        self._refresh_queue_filter()
        self._show_queue()

    def _preview_bulk_names(self) -> None:
        if self._closing or self._pdf_operation_busy:
            return
        selected = {row.id for row in self._editable_selected_tasks()}
        if not selected:
            return
        rows = [row for row in self.tasks if row.id in selected]
        original = {row.id: (row, replace(row)) for row in rows}
        folder = self._shared_folder_text()
        result = BulkNameDialog(self.root, rows, Path(folder)).result
        if self._destroyed or self._closing or self._pdf_operation_busy or not result:
            return
        # A native dialog runs a nested Tk loop. Apply only to the reviewed
        # records while their inputs, selection and destination remain current.
        changed = any(
            self.task_by_id.get(iid) is not row or row != snapshot or str(iid) not in self._queue_visible_ids
            for iid, (row, snapshot) in original.items()
        )
        if changed or folder != self._shared_folder_text() or selected != {
            row.id for row in self._editable_selected_tasks()
        }:
            return
        for item in result:
            row = original[item.task_id][0]
            row.custom_name = item.custom_name
            self._refresh_task_row(row)
        self._queue_state_changed()
        self._append_log_key("gui.bulk_name_applied_log", count=len(result))
        self._set_status_key("gui.bulk_name_applied_log", count=len(result))
        self._update_queue_controls()
        self.tree.focus_set()

    def _set_selected_folder(self) -> None:
        if self._pdf_operation_busy or self._closing:
            return
        selected = self._editable_selected_tasks()
        if not selected:
            return
        initial = selected[0].custom_dir or self._shared_folder_text()
        folder = filedialog.askdirectory(
            parent=self.root,
            initialdir=initial,
            title=(
                t("gui.folder_title_many")
                if len(selected) > 1
                else t("gui.folder_title_one")
            ),
        )
        if not folder or self._destroyed or self._closing:
            return
        self.tree.focus_set()
        current = {row.id for row in self._editable_selected_tasks()}
        selected = [row for row in selected if row.id in current]
        if selected:
            self._apply_folder(selected, folder)

    def _apply_folder(self, selected: list[QueueTask], folder: str) -> None:
        folder = str(Path(folder))
        shared_norm = os.path.normcase(os.path.abspath(self._shared_folder_text()))
        chosen_norm = os.path.normcase(os.path.abspath(folder))
        follows_shared = chosen_norm == shared_norm
        for task in selected:
            task.custom_dir = None if follows_shared else folder
            self._refresh_task_row(task)
        self._queue_state_changed()
        count = len(selected)
        if follows_shared:
            self._append_log_key(
                "gui.folder_follow_shared",
                tag="muted",
                count=count,
                folder=self._shared_folder_text(),
            )
        else:
            self._append_log_key(
                "gui.folder_set", tag="muted", count=count, folder=folder
            )
        self._update_queue_controls()

    def _use_shared_folder(self) -> None:
        if self._pdf_operation_busy or self._closing:
            return
        selected = [
            task for task in self._editable_selected_tasks() if task.custom_dir
        ]
        for task in selected:
            task.custom_dir = None
            self._refresh_task_row(task)
        if selected:
            self._queue_state_changed()
            self._append_log_key(
                "gui.folder_follow_shared",
                tag="muted",
                count=len(selected),
                folder=self._shared_folder_text(),
            )
        self._update_queue_controls()

    def _set_selected_name(self) -> None:
        if self._pdf_operation_busy or self._closing:
            return
        selected = self._editable_selected_tasks()
        if not selected:
            return
        if len(selected) == 1:
            initial = selected[0].custom_name or ""
            prompt = t("gui.name_prompt_one", id=selected[0].id)
        else:
            initial = ""
            prompt = t("gui.name_prompt_many", count=len(selected))
        entered = text_dialog.ask_text(
            t("gui.name_dialog_title"),
            prompt,
            initialvalue=initial,
            parent=self.root,
        )
        if entered is None or self._destroyed or self._closing:
            return
        self.tree.focus_set()
        current = {row.id for row in self._editable_selected_tasks()}
        selected = [row for row in selected if row.id in current]
        if not selected:
            return
        name = entered.strip()
        if not name:
            self._apply_default_name(selected)
            return

        cleaned = sanitize_filename(name, "")
        if not cleaned:
            messagebox.showwarning(
                APP_NAME,
                t("gui.name_invalid"),
                parent=self.root,
            )
            return

        for task in selected:
            task.custom_name = cleaned
            self._refresh_task_row(task)
        self._queue_state_changed()
        if len(selected) == 1:
            self._append_log_key(
                "gui.name_set_one", id=selected[0].id, name=cleaned
            )
        else:
            self._append_log_key(
                "gui.name_set_many", count=len(selected), name=cleaned
            )
        self._update_queue_controls()

    def _default_selected_name(self) -> None:
        if self._pdf_operation_busy or self._closing:
            return
        selected = self._editable_selected_tasks()
        if selected:
            self._apply_default_name(selected)

    def _apply_default_name(self, tasks: list[QueueTask]) -> None:
        custom = [task for task in tasks if task.custom_name]
        if not custom:
            return
        for task in custom:
            task.custom_name = None
            self._refresh_task_row(task)
        self._queue_state_changed()
        if len(custom) == 1:
            self._append_log_key(
                "gui.name_reset_one", tag="muted", id=custom[0].id
            )
        else:
            self._append_log_key(
                "gui.name_reset_many", tag="muted", count=len(custom)
            )
        self._update_queue_controls()

    def _copy_log(self, *, redacted: bool = False) -> None:
        text = self._activity_history.text().strip()
        if not text:
            return
        if redacted:
            text = redact_activity(text)
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(text)
            self.root.update_idletasks()
        except tk.TclError as exc:
            messagebox.showerror(
                APP_NAME,
                t("gui.log_copy_error", error=exc),
                parent=self.root,
            )
            return
        key = "gui.activity_redacted_copied" if redacted else "gui.log_copied"
        self._append_log_key(key, tag="muted")

    def _save_log(self) -> None:
        text = self._activity_history.text().strip()
        if not text:
            return
        initial_dir = self._shared_folder_text()
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title=t("gui.save_log_title"),
            initialdir=initial_dir,
            initialfile="scribd-downloader-log.txt",
            defaultextension=".txt",
            filetypes=[
                (t("gui.filetype_text"), "*.txt"),
                (t("gui.filetype_all"), "*.*"),
            ],
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text + "\n")
        except OSError as exc:
            messagebox.showerror(
                APP_NAME,
                t("gui.log_save_error", path=path, error=exc),
                parent=self.root,
            )
            return
        self._append_log_key("gui.log_saved", tag="muted", path=path)

    def _mark_missing_pdf(self, path: Path) -> None:
        if self.last_pdf == path:
            self.last_pdf = None
        for task in self.tasks:
            if task.status == "Done" and task.result_path == path:
                task.status = "Missing"
                task.message = ""
                self._refresh_task_row(task)
                self._queue_state_changed()

    def _show_missing_pdf(self, path: Path) -> None:
        self._mark_missing_pdf(path)
        self._update_queue_controls()
        messagebox.showerror(
            APP_NAME,
            t("gui.pdf_missing", path=path),
            parent=self.root,
        )
        self._update_footer_buttons()

    def _play_completion_alert(self) -> None:
        try:
            if sys.platform.startswith("win"):
                try:
                    import winsound

                    winsound.MessageBeep(winsound.MB_ICONASTERISK)
                except Exception:
                    self.root.bell()
            else:
                self.root.bell()
        except Exception:
            pass

    def _flash_taskbar(self) -> None:
        if not sys.platform.startswith("win"):
            return
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            hwnd = user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()

            class FLASHWINFO(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.UINT),
                    ("hwnd", wintypes.HWND),
                    ("dwFlags", wintypes.DWORD),
                    ("uCount", wintypes.UINT),
                    ("dwTimeout", wintypes.DWORD),
                ]

            info = FLASHWINFO(
                ctypes.sizeof(FLASHWINFO),
                hwnd,
                0x00000003 | 0x0000000C,  # FLASHW_ALL | FLASHW_TIMERNOFG
                5,
                0,
            )
            user32.FlashWindowEx(ctypes.byref(info))
        except Exception:
            pass

    def _after_batch_complete(self, outcome: BatchOutcome, *, interrupted: bool) -> None:
        if not interrupted and (outcome.saved or outcome.failed):
            if self.sound_var.get():
                self._play_completion_alert()
            if self.flash_var.get():
                self._flash_taskbar()
            folders = {path.parent for _, path in outcome.saved}
            if self.open_when_finished_var.get() and len(folders) == 1:
                self._open_outcome_folder(next(iter(folders)))
        mode = self.summary_var.get()
        if mode == "always" or (mode == "errors" and outcome.failed):
            show = messagebox.showwarning if outcome.failed else messagebox.showinfo
            show(t("gui.batch_summary"), outcome.caption(), parent=self.root)

    def _open_outcome_folder(self, folder: Path) -> None:
        try:
            if not folder.is_dir():
                raise FileNotFoundError(folder)
            _open_path(folder)
        except Exception as exc:
            self._set_status_key("gui.open_folder_error", error=exc)
            self._append_log_key(
                "gui.open_folder_error", tag="error", error=exc
            )

    def _review_outcome_failure(self, task_id: int) -> None:
        task = self.task_by_id.get(task_id)
        iid = str(task_id)
        if task is None or task.status != "Failed" or not self.tree.exists(iid):
            return
        if iid not in self._queue_visible_ids:
            self._clear_queue_filter()
        self.tree.selection_set(iid)
        self.tree.focus(iid)
        self.tree.see(iid)
        self._show_details()

    def _open_pdf(self) -> None:
        selected = self._selected_tasks()
        if len(selected) == 1:
            self._open_task_pdf(selected[0])
        elif not selected and self.last_pdf and not self._queue_filter_active():
            self._open_saved_path(self.last_pdf)

    def _open_task_pdf(self, task: QueueTask) -> None:
        if task.status == "Done" and task.result_path:
            self._open_saved_path(task.result_path)

    def _show_pdf_result(self, title: str, body: str, target: Path) -> None:
        from .pdf_dialogs import PdfResultDialog

        previous = getattr(self, "_pdf_result_dialog", None)
        if previous is not None:
            previous.close()

        def reveal() -> None:
            if target.is_file():
                self._show_folder(target.parent, target)
            else:
                self._show_missing_pdf(target)

        self._pdf_result_dialog = PdfResultDialog(
            self.root, title, body, open_result=lambda: self._open_saved_path(target),
            reveal_result=reveal, help_handler=self._on_help_key,
        )

    def _open_saved_path(self, target: Path) -> None:
        if not target.is_file():
            self._show_missing_pdf(target)
            return
        try:
            _open_path(target)
        except Exception as exc:
            if not target.is_file():
                self._show_missing_pdf(target)
                return
            messagebox.showerror(
                APP_NAME,
                t("gui.open_pdf_error", error=exc),
                parent=self.root,
            )

    def _open_folder(self) -> None:
        target_file: Path | None = None
        folder: Path | None = None
        selected = self._selected_tasks()
        if len(selected) > 1:
            return
        if selected:
            task = selected[0]
            if task.status == "Done" and task.result_path:
                folder = task.result_path.parent
                if not task.result_path.is_file():
                    self._show_missing_pdf(task.result_path)
                    return
                target_file = task.result_path
            elif task.status == "Missing":
                self._show_details()
                return
            else:
                folder = Path(task.custom_dir or self._shared_folder_text()).expanduser()
        elif not self._queue_filter_active() and self.last_pdf and self.last_pdf.exists():
            target_file = self.last_pdf
            folder = target_file.parent
        else:
            folder = Path(self._shared_folder_text()).expanduser()

        self._show_folder(folder, target_file)

    def _show_folder(self, folder: Path, target_file: Path | None = None) -> None:
        if target_file is not None and sys.platform.startswith("win"):
            try:
                subprocess.Popen(["explorer", f"/select,{target_file}"])
                return
            except Exception:
                pass
        try:
            folder.mkdir(parents=True, exist_ok=True)
            _open_path(folder)
        except Exception as exc:
            messagebox.showerror(
                APP_NAME,
                t("gui.open_folder_error", error=exc),
                parent=self.root,
            )

    def _collect_settings(self, *, queue_state: QueueState | None = None) -> dict:
        try:
            width = int(self.root.winfo_width())
            height = int(self.root.winfo_height())
        except tk.TclError:
            width, height = DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT
        if width < 200 or height < 200:
            width, height = DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT
        remember = self.remember_queue_var.get()
        state = self.queue_state if queue_state is None else queue_state
        return {
            "version": 1,
            "language": self.language,
            "theme": self.theme_name,
            "shared_folder": self._shared_folder_text(),
            "window": {"width": width, "height": height},
            "next_task_id": state.next_task_id if remember else 1,
            "pin_input": self.pin_input_var.get(),
            "activity_visible": self.activity_visible,
            "activity_height": self.activity_height,
            "queue": state.to_records() if remember else [],
            "notify_finished": self.sound_var.get() and self.flash_var.get(),
            "open_when_finished": bool(self.open_when_finished_var.get()),
            "preferences": {
                "sound": self.sound_var.get(), "flash": self.flash_var.get(),
                "open_folder": self.open_when_finished_var.get(), "summary": self.summary_var.get(),
                "remember_queue": remember, "clipboard": self.clipboard_var.get(),
            },
            "advanced": {
                **self._valid_performance,
                "browser_path": self.browser_var.get().strip(),
                "keep_temp": bool(self.keep_temp_var.get()),
            },
        }

    def _queue_state_changed(self, *_args) -> None:
        autosave = getattr(self, "_settings_autosave", None)
        if autosave is not None and not self._destroyed:
            autosave.mark_dirty()

    def _queue_retention_changed(self, *_args) -> None:
        self._queue_scrub_saved = False
        self._queue_state_changed()
        if not self.remember_queue_var.get():
            self._settings_autosave.retry()
        self._update_queue_privacy()

    def _queue_privacy_status_key(self) -> str | None:
        if self.remember_queue_var.get():
            return None
        autosave = self._settings_autosave
        if autosave.failure is not None:
            if autosave.failure.reason == "conflict":
                return "gui.queue_privacy_conflict"
            return "gui.queue_privacy_failed"
        if not self._queue_scrub_saved:
            return "gui.queue_privacy_pending"
        return None

    def _retry_queue_privacy(self) -> None:
        if (self.busy or self._pdf_operation_busy or self._closing or self._destroyed
                or self._history_clear_active or self._history_clear_pending
                or self.remember_queue_var.get() or self._settings_autosave.failure is None
                or self._settings_autosave.in_flight is not None):
            return
        # Use the same close fence and overwrite-consent flow as Clear history.
        # A retry only updates the files and leaves session Activity intact.
        self._history_clear_active = True
        try:
            self._update_queue_controls()
            self._save_settings()
        finally:
            self._history_clear_active = False
            self._update_queue_controls()
            self._finish_pending_close()

    def _submit_settings_snapshot(self, request: SettingsWriteRequest) -> None:
        results = self._settings_results

        def save() -> None:
            results.put((request, write_settings_snapshot(request)))

        threading.Thread(target=save, name="queue-settings-save", daemon=True).start()

    def _poll_settings_snapshots(self) -> None:
        autosave = getattr(self, "_settings_autosave", None)
        if autosave is None:
            return
        while True:
            try:
                request, outcome = self._settings_results.get_nowait()
            except queue.Empty:
                break
            if autosave.complete(request, outcome):
                self._settings_revision = autosave.revision
                if isinstance(outcome, str):
                    self._queue_scrub_saved = request.scrub_queue
                if (isinstance(outcome, SettingsSaveFailure) and not request.scrub_queue
                        and not self.remember_queue_var.get()):
                    # A failed older write must not block a pending privacy save.
                    # Revision conflicts still require an explicit overwrite.
                    autosave.retry()
        error = autosave.failure
        key = None
        if error is not None:
            key = self._queue_privacy_status_key() or (
                "gui.autosave_conflict" if error.reason == "conflict" else "gui.autosave_error"
            )
        if key is not None and key != self._autosave_error_key:
            self._append_log_key(key, tag="error")
            self._set_status_key(key)
        self._autosave_error_key = key
        self._update_queue_privacy()
        self._finish_clear_saved_history()
        if self._closing:
            self._finish_pending_close()

    def _save_settings(self, *, on_exit: bool = False) -> bool:
        autosave = getattr(self, "_settings_autosave", None)
        if autosave is None:
            return self._write_settings_now()
        checkpoint = autosave.begin_sync()
        if checkpoint is None:
            # Exit and explicit history clearing wait for the current save.
            if not self._closing and not self._history_clear_pending:
                autosave.cancel_sync()
            return False
        self._settings_revision = checkpoint.expected_revision
        saved = False
        try:
            saved = self._write_settings_now()
        finally:
            clean = autosave.finish_sync(
                checkpoint, revision=self._settings_revision if saved else None, closing=on_exit,
            )
        if saved and on_exit and not clean:
            return self._save_settings(on_exit=True)
        return saved

    def _write_settings_now(self) -> bool:
        error: str | None = None
        payload = self._collect_settings()
        privacy = {"scrub_queue": True} if payload.get("preferences", {}).get("remember_queue") is False else {}
        try:
            try:
                saved = settings_store.save_settings(
                    payload,
                    expected_revision=getattr(self, "_settings_revision", None),
                    **privacy,
                )
            except settings_store.SettingsConflictError:
                if not messagebox.askyesno(
                    APP_NAME,
                    t("gui.settings_conflict"),
                    parent=self.root,
                ):
                    return False
                saved = settings_store.save_settings(payload, **privacy)
            if not saved:
                error = t("gui.settings_save_failed")
        except Exception as exc:
            error = str(exc) or exc.__class__.__name__
        if error is None:
            self._settings_revision = settings_store.settings_revision(payload)
            self._queue_scrub_saved = bool(privacy)
            return True
        messagebox.showerror(
            APP_NAME,
            t("gui.settings_save_error", error=error),
            parent=self.root,
        )
        return False

    def _poll_destinations_soon(self) -> None:
        # A local folder check often completes before the periodic worker poll.
        # Only shorten an existing timer. A poll already dispatching events
        # will schedule the next one when it returns from any nested dialogs.
        if self._poll_after_id is not None:
            self.root.after_cancel(self._poll_after_id)
            self._poll_after_id = self.root.after(15, self._poll_queue)

    def _poll_queue(self) -> None:
        """Only the window owns the timer, including after nested modal loops."""
        if getattr(self, "_destroyed", False):
            return
        self._poll_after_id = None
        try:
            self._dispatch_events()
            if not getattr(self, "_destroyed", False):
                self._poll_settings_snapshots()
        finally:
            try:
                if not getattr(self, "_destroyed", False) and self.root.winfo_exists():
                    interval = 15 if getattr(self, "_destination_launch", None) else 80
                    self._poll_after_id = self.root.after(interval, self._poll_queue)
            except (tk.TclError, AttributeError):
                pass

    def _finish_pending_close(self) -> None:
        if (not self._closing or self.busy or self._pdf_operation_busy
                or getattr(self, "_finishing_close", False)
                or getattr(self, "_history_clear_active", False)):
            return
        autosave = getattr(self, "_settings_autosave", None)
        if autosave is not None and autosave.in_flight is not None:
            autosave.begin_sync()
            return
        self._finishing_close = True
        try:
            if not self._save_settings(on_exit=True):
                self._closing = False
                return
            try:
                if self._poll_after_id is not None:
                    self.root.after_cancel(self._poll_after_id)
            except tk.TclError:
                pass
            self._poll_after_id = None
            self._closing = False
            self._destroyed = True
            tips = getattr(self, "_help_tips", None)
            if tips is not None:
                tips.dismiss()
            self.root.destroy()
        finally:
            self._finishing_close = False

    def _on_close(self) -> None:
        if (self._closing or getattr(self, "_confirming_close", False)
                or getattr(self, "_destroyed", False)):
            return
        if self.busy and getattr(self, "_destination_launch", None) is None:
            # Tk runs a nested event loop during the modal dialog.
            run_id = self._run_id
            self._confirming_close = True
            try:
                confirmed = messagebox.askyesno(
                    APP_NAME, t("gui.close_confirm"), parent=self.root,
                )
            finally:
                self._confirming_close = False
            if not confirmed or self._closing or run_id != self._run_id:
                return
        self._closing = True
        if self.busy or getattr(self, "_pdf_sequence_cancel", None) is not None:
            self.cancel_download()
        self._finish_pending_close()


def main() -> None:
    _enable_dpi_awareness()
    root = tk.Tk()
    ScribdDownloaderGUI(root)
    root.mainloop()
