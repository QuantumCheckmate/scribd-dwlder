"""Tkinter GUI for Scribd PDF Downloader."""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog

from .. import settings as settings_store
from ..core import (
    APP_NAME,
    DownloadOptions,
    default_download_dir,
    extract_pdf_pages,
    extract_scribd_links,
    merge_pdfs,
    sanitize_filename,
)
from ..gui_state import (
    RUNNABLE_STATUSES,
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
from .controller import QueueController
from .themes import DEFAULT_THEME, THEMES, ThemeMixin
from .widgets import DEFAULT_WINDOW_HEIGHT, DEFAULT_WINDOW_WIDTH, WidgetMixin

MAX_PARALLEL_DOWNLOADS = 2
MAX_PARALLEL_LIMIT = 8
DEFAULT_WORKERS = 8
DEFAULT_BATCH_SIZE = DownloadOptions.batch_size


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
        self._closing = False
        self._confirming_close = False
        self._finishing_close = False
        self._destroyed = False
        self._pdf_operation_busy = False
        self._pdf_operation_id = 0

        self.queue_state = QueueState()
        self.run_task_ids: list[int] = []
        self.item_cancel_events: dict[int, threading.Event] = {}

        self.theme_name = DEFAULT_THEME
        self._log_entries: list[tuple[str, object, tuple[str, ...]]] = []
        self._status_spec = lambda: t("gui.ready_status")

        self._saved_settings, self._settings_revision = (
            settings_store.load_settings_with_revision()
        )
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
        self.notify_finished_var = tk.BooleanVar(
            value=bool(self._saved_settings.get("notify_finished", False))
        )
        self.open_when_finished_var = tk.BooleanVar(
            value=bool(self._saved_settings.get("open_when_finished", False))
        )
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
        self.run_parallel = MAX_PARALLEL_DOWNLOADS

        self._configure_window()
        self._build_ui(commands=self)
        self._apply_theme()
        self._retranslate()
        self.shared_folder_var.trace_add("write", self._on_shared_folder_changed)
        self._restore_queue(self._saved_settings.get("queue"))
        if self.tasks:
            self.root.after_idle(self._show_queue)
        self._prefill_from_clipboard()
        self._update_queue_controls()
        self._update_footer_buttons()
        self._poll_after_id = self.root.after(80, self._poll_queue)

    def set_language(self, language: str) -> None:
        """Switch the interface language and retranslate all visible text."""
        code = normalize_language(language)
        changed = code != self.language
        self.language = set_ui_language(code)
        self.language_var.set(LANGUAGES[self.language])
        self._retranslate()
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
        return "break"

    def _shared_folder_text(self) -> str:
        return self.shared_folder_var.get().strip() or default_download_dir()

    def _on_shared_folder_changed(self, *_args) -> None:
        if not hasattr(self, "tree"):
            return
        for task in self.tasks:
            if not task.custom_dir:
                self._refresh_task_row(task)

    def _prefill_from_clipboard(self) -> None:
        try:
            clip = self.root.clipboard_get().strip()
        except Exception:
            return
        links = extract_scribd_links(clip)
        if links:
            self.links_text.delete("1.0", "end")
            self.links_text.insert("1.0", "\n".join(links))
            if len(links) == 1:
                self._append_log_key("gui.clipboard_pasted_one", tag="muted")
            else:
                self._append_log_key(
                    "gui.clipboard_pasted_many", tag="muted", count=len(links)
                )

    def _paste_links(self) -> None:
        try:
            clip = self.root.clipboard_get().strip()
        except Exception:
            clip = ""
        if not clip:
            return
        current = self.links_text.get("1.0", "end").strip()
        self.links_text.delete("1.0", "end")
        self.links_text.insert("1.0", (current + "\n" + clip).strip() if current else clip)
        self.links_text.focus_set()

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
        parallel = _clamp_int(
            self.parallel_var.get(),
            MAX_PARALLEL_DOWNLOADS,
            1,
            MAX_PARALLEL_LIMIT,
        )
        workers = _clamp_int(
            self.workers_var.get(), DEFAULT_WORKERS, 1, 32
        )
        batch_size = _clamp_int(
            self.batch_size_var.get(), DEFAULT_BATCH_SIZE, 1, 100
        )
        self.parallel_var.set(str(parallel))
        self.workers_var.set(str(workers))
        self.batch_size_var.set(str(batch_size))
        browser = self.browser_var.get().strip()
        if browser:
            browser = os.path.expanduser(browser)
        return DownloadOptions(
            workers=workers,
            batch_size=batch_size,
            browser_path=browser or None,
            keep_temp=bool(self.keep_temp_var.get()),
            max_parallel=parallel,
        )

    def _load_links(self) -> None:
        if self.busy or self._pdf_operation_busy:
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
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8-sig", errors="replace") as fh:
                text = fh.read()
        except OSError as exc:
            messagebox.showerror(
                APP_NAME,
                t("gui.file_read_error", path=path, error=exc),
                parent=self.root,
            )
            return
        links = list(dict.fromkeys(extract_scribd_links(text)))
        name = os.path.basename(path)
        if not links:
            messagebox.showwarning(
                APP_NAME,
                t("gui.file_no_links", name=name),
                parent=self.root,
            )
            return
        current = self.links_text.get("1.0", "end").strip()
        loaded = "\n".join(links)
        self.links_text.delete("1.0", "end")
        self.links_text.insert(
            "1.0", (current + "\n" + loaded).strip() if current else loaded
        )
        self.links_text.focus_set()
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

    def _on_tree_select(self) -> None:
        self._update_queue_controls()
        self._update_footer_buttons()

    def _on_tree_double_click(self, event):
        if self.busy or self._pdf_operation_busy:
            return "break"
        iid = self.tree.identify_row(event.y)
        if not iid:
            return "break"
        try:
            task = self.task_by_id.get(int(iid))
        except ValueError:
            return "break"
        if task is None:
            return "break"
        if task.status == "Done" and task.result_path:
            if task.result_path.is_file():
                try:
                    _open_path(task.result_path)
                except Exception as exc:
                    messagebox.showerror(
                        APP_NAME,
                        t("gui.open_pdf_error", error=exc),
                        parent=self.root,
                    )
            else:
                self._show_missing_pdf(task.result_path)
        else:
            self.tree.selection_set(iid)
            self.tree.focus(iid)
            self._set_selected_folder()
        return "break"

    def _on_tree_right_click(self, event):
        iid = self.tree.identify_row(event.y)
        if not iid:
            return "break"
        if iid not in self.tree.selection():
            self.tree.selection_set(iid)
        self.tree.focus(iid)
        self._update_queue_controls()
        menu = self._populate_tree_menu()
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            try:
                menu.grab_release()
            except tk.TclError:
                pass
        return "break"

    def _populate_tree_menu(self) -> tk.Menu:
        menu = self.tree_menu
        menu.delete(0, "end")
        selected = self._selected_tasks()
        editable = self._editable_selected_tasks()
        runnable = [task for task in editable if task.status in RUNNABLE_STATUSES]
        idle = not self.busy and not self._pdf_operation_busy
        if self.busy:
            cancellable = [
                task
                for task in selected
                if task.id in self.item_cancel_events
                and task.status in ("Pending", "Running")
                and not self.cancel_event.is_set()
            ]
            cancel_label = (
                t("gui.cancel_this_document")
                if len(selected) == 1
                else t("gui.cancel_selected")
            )
            menu.add_command(
                label=cancel_label,
                command=self._cancel_selected_downloads,
                state="normal" if cancellable else "disabled",
            )
            menu.add_separator()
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
        menu.add_separator()
        menu.add_command(
            label=t("gui.set_folder"),
            command=self._set_selected_folder,
            state="normal" if idle and editable else "disabled",
        )
        menu.add_command(
            label=t("gui.use_shared"),
            command=self._use_shared_folder,
            state=(
                "normal"
                if idle and any(task.custom_dir for task in editable)
                else "disabled"
            ),
        )
        menu.add_command(
            label=t("gui.set_name"),
            command=self._set_selected_name,
            state="normal" if idle and editable else "disabled",
        )
        menu.add_command(
            label=t("gui.default_name"),
            command=self._default_selected_name,
            state=(
                "normal"
                if idle and any(task.custom_name for task in editable)
                else "disabled"
            ),
        )
        menu.add_separator()
        menu.add_command(
            label=t("gui.remove"),
            command=self._remove_selected,
            state="normal" if idle and selected else "disabled",
        )
        menu.add_separator()
        retryable = any(
            task.status in ("Failed", "Cancelled") for task in self.tasks
        )
        has_done = any(task.status == "Done" for task in self.tasks)
        menu.add_command(
            label=t("gui.retry_failed"),
            command=self._retry_failed,
            state="normal" if idle and retryable else "disabled",
        )
        menu.add_command(
            label=t("gui.remove_finished"),
            command=self._remove_finished,
            state="normal" if idle and has_done else "disabled",
        )
        done_pdfs = self._selected_done_pdfs()
        menu.add_separator()
        menu.add_command(
            label=t("gui.export_pages"),
            command=self._export_pages,
            state="normal" if idle and len(done_pdfs) == 1 else "disabled",
        )
        menu.add_command(
            label=t("gui.merge_selected"),
            command=self._merge_selected,
            state="normal" if idle and len(done_pdfs) >= 2 else "disabled",
        )
        return menu

    def _set_selected_folder(self) -> None:
        if self.busy or self._pdf_operation_busy:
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
        if not folder:
            return
        folder = str(Path(folder))
        shared_norm = os.path.normcase(os.path.abspath(self._shared_folder_text()))
        chosen_norm = os.path.normcase(os.path.abspath(folder))
        follows_shared = chosen_norm == shared_norm
        for task in selected:
            task.custom_dir = None if follows_shared else folder
            self._refresh_task_row(task)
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
        if self.busy or self._pdf_operation_busy:
            return
        selected = [
            task for task in self._editable_selected_tasks() if task.custom_dir
        ]
        for task in selected:
            task.custom_dir = None
            self._refresh_task_row(task)
        if selected:
            self._append_log_key(
                "gui.folder_follow_shared",
                tag="muted",
                count=len(selected),
                folder=self._shared_folder_text(),
            )
        self._update_queue_controls()

    def _set_selected_name(self) -> None:
        if self.busy or self._pdf_operation_busy:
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
        entered = simpledialog.askstring(
            t("gui.name_dialog_title"),
            prompt,
            initialvalue=initial,
            parent=self.root,
        )
        if entered is None:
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
        if self.busy or self._pdf_operation_busy:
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
        if len(custom) == 1:
            self._append_log_key(
                "gui.name_reset_one", tag="muted", id=custom[0].id
            )
        else:
            self._append_log_key(
                "gui.name_reset_many", tag="muted", count=len(custom)
            )
        self._update_queue_controls()

    def _copy_log(self) -> None:
        text = self.log_text.get("1.0", "end").strip()
        if not text:
            return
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
        self._append_log_key("gui.log_copied", tag="muted")

    def _save_log(self) -> None:
        text = self.log_text.get("1.0", "end").strip()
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

    def _show_missing_pdf(self, path: Path) -> None:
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
                self._flash_taskbar()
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

    def _after_batch_complete(self, run_tasks: list[QueueTask]) -> None:
        if self.notify_finished_var.get():
            self._play_completion_alert()
        if not self.open_when_finished_var.get():
            return
        folder: Path | None = None
        for task in reversed(run_tasks):
            if (
                task.status == "Done"
                and task.result_path
                and task.result_path.parent.is_dir()
            ):
                folder = task.result_path.parent
                break
        if folder is None:
            folder = Path(self._shared_folder_text()).expanduser()
        try:
            folder.mkdir(parents=True, exist_ok=True)
            _open_path(folder)
        except Exception as exc:
            self._append_log_key(
                "gui.open_folder_error", tag="error", error=exc
            )

    def _merge_selected(self) -> None:
        if self.busy or self._pdf_operation_busy:
            return
        missing = self._first_missing_selected_pdf()
        if missing is not None:
            self._show_missing_pdf(missing)
            return
        paths = self._selected_done_pdfs()
        if len(paths) < 2:
            messagebox.showwarning(
                APP_NAME,
                t("gui.merge_need_two"),
                parent=self.root,
            )
            return
        chosen = filedialog.asksaveasfilename(
            parent=self.root,
            title=t("gui.merge_selected"),
            initialdir=str(paths[0].parent),
            initialfile=t("gui.merge_default_name"),
            defaultextension=".pdf",
            filetypes=[
                (t("gui.filetype_pdf"), "*.pdf"),
                (t("gui.filetype_all"), "*.*"),
            ],
        )
        if not chosen:
            return
        self._start_pdf_operation(
            "merge",
            lambda: merge_pdfs(paths, chosen),
            {"count": len(paths)},
        )

    def _export_pages(self) -> None:
        if self.busy or self._pdf_operation_busy:
            return
        missing = self._first_missing_selected_pdf()
        if missing is not None:
            self._show_missing_pdf(missing)
            return
        paths = self._selected_done_pdfs()
        if len(paths) != 1:
            return
        source = paths[0]
        spec = simpledialog.askstring(
            t("gui.pages_dialog_title"),
            t("gui.pages_prompt"),
            initialvalue="1-",
            parent=self.root,
        )
        if spec is None or not spec.strip():
            return
        spec = spec.strip()
        chosen = filedialog.asksaveasfilename(
            parent=self.root,
            title=t("gui.export_pages"),
            initialdir=str(source.parent),
            initialfile=t("pages.export_name", stem=source.stem),
            defaultextension=".pdf",
            filetypes=[
                (t("gui.filetype_pdf"), "*.pdf"),
                (t("gui.filetype_all"), "*.*"),
            ],
        )
        if not chosen:
            return
        self._start_pdf_operation(
            "pages",
            lambda: extract_pdf_pages(source, chosen, spec),
            {"spec": spec},
        )

    def _open_pdf(self) -> None:
        target: Path | None = None
        selected = self._selected_tasks()
        if selected:
            target = next(
                (
                    task.result_path
                    for task in selected
                    if task.status == "Done" and task.result_path is not None
                ),
                None,
            )
        else:
            target = self.last_pdf
        if target is not None:
            if not target.is_file():
                self._show_missing_pdf(target)
                return
            try:
                _open_path(target)
            except Exception as exc:
                messagebox.showerror(
                    APP_NAME,
                    t("gui.open_pdf_error", error=exc),
                    parent=self.root,
                )

    def _open_folder(self) -> None:
        target_file: Path | None = None
        folder: Path | None = None
        selected = self._selected_tasks()
        if selected:
            task = selected[0]
            if task.status == "Done" and task.result_path:
                folder = task.result_path.parent
                if task.result_path.is_file():
                    target_file = task.result_path
            else:
                folder = Path(task.custom_dir or self._shared_folder_text()).expanduser()
        elif self.last_pdf and self.last_pdf.exists():
            target_file = self.last_pdf
            folder = target_file.parent
        else:
            folder = Path(self._shared_folder_text()).expanduser()

        if target_file is not None and sys.platform.startswith("win"):
            try:
                subprocess.Popen(["explorer", f"/select,{target_file}"])
                return
            except Exception:
                pass
        try:
            assert folder is not None
            folder.mkdir(parents=True, exist_ok=True)
            _open_path(folder)
        except Exception as exc:
            messagebox.showerror(
                APP_NAME,
                t("gui.open_folder_error", error=exc),
                parent=self.root,
            )

    def _collect_settings(self) -> dict:
        try:
            width = int(self.root.winfo_width())
            height = int(self.root.winfo_height())
        except tk.TclError:
            width, height = DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT
        if width < 200 or height < 200:
            width, height = DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT
        queue_items = self.queue_state.to_records()
        return {
            "version": 1,
            "language": self.language,
            "theme": self.theme_name,
            "shared_folder": self._shared_folder_text(),
            "window": {"width": width, "height": height},
            "next_task_id": self._next_task_id,
            "queue": queue_items,
            "notify_finished": bool(self.notify_finished_var.get()),
            "open_when_finished": bool(self.open_when_finished_var.get()),
            "advanced": {
                "parallel": _clamp_int(
                    self.parallel_var.get(),
                    MAX_PARALLEL_DOWNLOADS,
                    1,
                    MAX_PARALLEL_LIMIT,
                ),
                "workers": _clamp_int(
                    self.workers_var.get(), DEFAULT_WORKERS, 1, 32
                ),
                "batch_size": _clamp_int(
                    self.batch_size_var.get(), DEFAULT_BATCH_SIZE, 1, 100
                ),
                "browser_path": self.browser_var.get().strip(),
                "keep_temp": bool(self.keep_temp_var.get()),
            },
        }

    def _save_settings(self) -> bool:
        error: str | None = None
        payload = self._collect_settings()
        try:
            try:
                saved = settings_store.save_settings(
                    payload,
                    expected_revision=getattr(self, "_settings_revision", None),
                )
            except settings_store.SettingsConflictError:
                if not messagebox.askyesno(
                    APP_NAME,
                    t("gui.settings_conflict"),
                    parent=self.root,
                ):
                    return False
                saved = settings_store.save_settings(payload)
            if not saved:
                error = t("gui.settings_save_failed")
        except Exception as exc:
            error = str(exc) or exc.__class__.__name__
        if error is None:
            return True
        messagebox.showerror(
            APP_NAME,
            t("gui.settings_save_error", error=error),
            parent=self.root,
        )
        return False

    def _poll_queue(self) -> None:
        try:
            self._dispatch_events()
        finally:
            self._poll_after_id = None
            try:
                if self.root.winfo_exists():
                    self._poll_after_id = self.root.after(80, self._poll_queue)
            except (tk.TclError, AttributeError):
                pass

    def _finish_pending_close(self) -> None:
        if (not self._closing or self.busy or self._pdf_operation_busy
                or getattr(self, "_finishing_close", False)):
            return
        self._finishing_close = True
        try:
            if not self._save_settings():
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
            self.root.destroy()
        finally:
            self._finishing_close = False

    def _on_close(self) -> None:
        if (self._closing or getattr(self, "_confirming_close", False)
                or getattr(self, "_destroyed", False)):
            return
        if self.busy:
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
        if self.busy:
            self.cancel_download()
        self._finish_pending_close()


def main() -> None:
    _enable_dpi_awareness()
    root = tk.Tk()
    ScribdDownloaderGUI(root)
    root.mainloop()
