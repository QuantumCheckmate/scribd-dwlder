"""Queue operations, worker adapters and typed event dispatch on the Tk thread."""

from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
import traceback
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox
from typing import TYPE_CHECKING

from ..gui_state import (
    BatchCancelledEvent,
    BatchDoneEvent,
    BatchErrorEvent,
    BatchEvent,
    BatchOutcome,
    BatchProgressEvent,
    DestinationCheckedEvent,
    ItemProgressEvent,
    ItemResultEvent,
    ItemStatusEvent,
    LogEvent,
    PdfOperationDoneEvent,
    PdfOperationErrorEvent,
    PdfOperationEvent,
    QueueState,
    QueueTask,
)
from ..i18n import t
from ..models import (
    APP_NAME,
    BatchDownloadItem,
    BatchDownloadSummary,
    CancelledError,
    DownloadError,
    DownloadJob,
    DownloadOptions,
)
from ..parsing import LinkReview, review_links
from .destination_validation import (
    DestinationFailure,
    DestinationRequest,
    DestinationRow,
    validate_destinations,
)
from .merge_model import MergeCandidate, MergePreview, inspect_merge_selection
from .pdf_dialogs import MergeDialog, PageRangeDialog
from .presentation import document_label, download_targets

if TYPE_CHECKING:
    from ..pdf_sequence import PdfSequenceResult
    from .pdf_actions_dialog import PdfActionsConfig


@dataclass(frozen=True)
class DestinationLaunch:
    run_id: int
    request: DestinationRequest
    items: tuple[tuple[int, str, str | None], ...]
    options: DownloadOptions
    pdf_actions: PdfActionsConfig | None


class QueueController:
    def _ensure_queue_state(self) -> QueueState:
        """Support lightweight test harnesses that bypass ``__init__``."""
        state = getattr(self, "queue_state", None)
        if state is None:
            state = QueueState()
            self.queue_state = state
        return state

    @property
    def tasks(self) -> list[QueueTask]:
        return self._ensure_queue_state().tasks

    @tasks.setter
    def tasks(self, tasks: list[QueueTask]) -> None:
        state = self._ensure_queue_state()
        state.tasks = tasks
        state.rebuild_index()

    @property
    def task_by_id(self) -> dict[int, QueueTask]:
        return self._ensure_queue_state().task_by_id

    @task_by_id.setter
    def task_by_id(self, task_by_id: dict[int, QueueTask]) -> None:
        self._ensure_queue_state().task_by_id = task_by_id

    @property
    def _next_task_id(self) -> int:
        return self._ensure_queue_state().next_task_id

    @_next_task_id.setter
    def _next_task_id(self, next_task_id: int) -> None:
        self._ensure_queue_state().next_task_id = next_task_id

    def _restore_queue(self, saved_queue) -> int:
        if not isinstance(saved_queue, list):
            return 0
        restored = 0
        for record in saved_queue:
            task = self.queue_state.restore_record(record)
            if task is None:
                continue
            self._insert_task_row(task)
            restored += 1

        if restored:
            for task in reversed(self.tasks):
                if (
                    task.status == "Done"
                    and task.result_path
                    and task.result_path.is_file()
                ):
                    self.last_pdf = task.result_path
                    break
            self._append_log_key("gui.restored_log", tag="muted", count=restored)
            self._set_status_key("gui.queue_count_status", count=len(self.tasks))
        return restored

    def _draft_review(self) -> LinkReview:
        text = self.links_text.get("1.0", "end-1c")
        return review_links(text, self.queue_state.document_ids() if text.strip() else None)

    def _add_links_from_box(self, clear: bool = True, silent: bool = False) -> int:
        text = self.links_text.get("1.0", "end-1c")
        if not text.strip():
            return 0
        review = self._draft_review()
        if not review.links and not review.duplicates:
            if hasattr(self, "input_panel"):
                self._set_input_visible(True, focus=True)
            if not silent:
                messagebox.showwarning(
                    t("gui.no_links_title"), t("gui.no_links_message"), parent=self.root,
                )
            return 0
        return self._accept_draft(review, clear)

    def _accept_draft(self, review: LinkReview, clear: bool) -> int:
        staging = getattr(self, "queue_staging", None)
        for url in review.links:
            task = staging.add_reviewed_url(url) if staging else self.queue_state.add(url)
            self._insert_task_row(task)
        added = len(review.links)
        if clear:
            self.links_text.edit_separator()
            self.links_text.delete("1.0", "end")
            if review.rejected:
                self.links_text.insert("1.0", "\n".join(review.rejected))
                self.links_text.focus_set()
            self.links_text.edit_separator()
        counts = {"added": added, "duplicates": review.duplicates, "rejected": len(review.rejected)}
        key = "gui.stage_import_summary" if self.busy else "gui.import_summary"
        if added:
            self._queue_state_changed()
        self._append_log_key(key, **counts)
        if not self.busy:
            self._set_status_key(key, **counts)
        self._update_queue_controls()
        if clear and hasattr(self, "input_panel"):
            if review.rejected:
                self._set_input_visible(True, focus=True)
            elif added and not self.pin_input_var.get():
                self._set_input_visible(False, focus=True)
        return added

    def _clear_draft(self) -> None:
        if self._pdf_operation_busy or getattr(self, "_closing", False):
            return
        self.links_text.edit_separator()
        self.links_text.delete("1.0", "end")
        self.links_text.edit_separator()
        self.links_text.focus_set()

    def _add_links_clicked(self) -> None:
        if self._pdf_operation_busy or getattr(self, "_closing", False):
            return
        if not self.links_text.get("1.0", "end").strip():
            messagebox.showinfo(
                APP_NAME,
                t("gui.links_empty"),
                parent=self.root,
            )
            self.links_text.focus_set()
            return
        self._add_links_from_box(clear=True, silent=False)

    def _selected_tasks(self) -> list[QueueTask]:
        selected: list[QueueTask] = []
        visible = getattr(self, "_queue_visible_ids", None)
        try:
            for iid in self.tree.selection():
                if visible is not None and iid not in visible:
                    continue
                try:
                    task = self.task_by_id.get(int(iid))
                except ValueError:
                    task = None
                if task is not None:
                    selected.append(task)
        except tk.TclError:
            pass
        return selected

    def _editable_selected_tasks(self) -> list[QueueTask]:
        """Selected tasks whose output settings can still affect a download."""
        selected = self._selected_tasks()
        if self.busy:
            locked = set(self.run_task_ids)
            return [row for row in selected if row.status == "Pending" and row.id not in locked]
        return [row for row in selected if row.status != "Done"]

    def _cancellable_tasks(self, selected: list[QueueTask]) -> list[QueueTask]:
        if not self.busy or self.cancel_event.is_set() or getattr(self, "_destination_launch", None):
            return []
        return [
            task for task in selected
            if task.id in self.item_cancel_events
            and not self.item_cancel_events[task.id].is_set()
            and task.status in ("Pending", "Running")
        ]

    def _cancel_selected_downloads(self) -> None:
        for task in self._cancellable_tasks(self._selected_tasks()):
            self.item_cancel_events[task.id].set()
            self._refresh_task_row(task)
        self._update_queue_controls()

    def _remove_selected(self) -> None:
        self._remove_rows(self._selected_tasks(), "gui.removed_items")

    def _remove_rows(self, tasks: list[QueueTask], log_key: str) -> None:
        if self.busy or self._pdf_operation_busy or not tasks:
            return
        focus = self.tree.focus()
        removal = self.queue_state.remove_with_undo(
            (task.id for task in tasks), tuple(map(int, self.tree.selection())),
            int(focus) if focus else None,
        )
        self._last_removal = removal
        if any(task.result_path == self.last_pdf for task in tasks):
            self.last_pdf = None
        self.tree.delete(*(str(task.id) for task in tasks if self.tree.exists(str(task.id))))
        self._queue_visible_ids.difference_update(str(task.id) for task in tasks)
        self._queue_state_changed()
        self._update_queue_controls()
        self._append_log_key(log_key, tag="muted", count=len(tasks))
        self._set_status_key("gui.cleanup_hint", count=len(tasks))
        self._focus_after_removal(removal.rows[0][0])

    def _undo_removal(self, _event=None):
        removal = self._last_removal
        if not removal or self.busy or self._pdf_operation_busy or self._closing:
            return "break"
        self._last_removal = None
        existing = self.queue_state.document_ids()
        restored = self.queue_state.restore_removal(removal)
        for position, original in removal.rows:
            self._insert_task_row(restored[original.id], position)
        if self._queue_filter_active():
            self._sync_queue_view()

        def row_id(old_id: int) -> str:
            return str(restored[old_id].id if old_id in restored else old_id)

        selected = [iid for key in removal.selection if (iid := row_id(key)) in self._queue_visible_ids]
        self.tree.selection_set(*selected)
        target = row_id(removal.focus) if removal.focus else None
        if not target:
            target = selected[0] if selected else str(next(iter(restored.values())).id)
        self.tree.focus(target if target in self._queue_visible_ids else "")
        self.tree.focus_set()
        self._focus_row()
        self._queue_state_changed()
        self._update_queue_controls()
        repeated = existing.intersection(self.queue_state.document_ids(tasks=restored.values()))
        key = "gui.undo_duplicates" if repeated else "gui.undo_restored"
        self._set_status_key(key, count=len(restored))
        self._append_log_key(key, tag="muted", count=len(restored))
        return "break"

    def _focus_after_removal(self, position=0):
        remaining = self.tree.get_children()
        if remaining:
            if not self.tree.selection():
                self.tree.focus(remaining[min(position, len(remaining) - 1)])
            self.tree.focus_set()
            self._focus_row()
        else:
            self.input_toggle_btn.focus_set()

    def _clear_tasks(self) -> None:
        self._remove_rows(list(self.tasks), "gui.cleared_items")

    def _retry_failed(self) -> None:
        self._restart_by_status("Failed")

    def _restart_cancelled(self) -> None:
        self._restart_by_status("Cancelled")

    def _restart_by_status(self, status: str) -> None:
        if self.busy or self._pdf_operation_busy:
            return
        targets = [task for task in self.tasks if task.status == status]
        if targets:
            self._start_tasks(targets)

    def _remove_finished(self) -> None:
        done = [task for task in self.tasks if task.status == "Done"]
        self._remove_rows(done, "gui.removed_finished_log")

    def _first_missing_selected_pdf(self) -> Path | None:
        for task in self._selected_tasks():
            path = task.result_path
            if task.status == "Done" and path is not None and not path.is_file():
                return path
        return None

    def _selected_done_pdfs(self) -> list[Path]:
        paths: list[Path] = []
        seen: set[str] = set()
        for task in self._selected_tasks():
            path = task.result_path
            if (
                task.status != "Done"
                or path is None
                or not path.is_file()
            ):
                continue
            key = os.path.normcase(str(path))
            if key in seen:
                continue
            seen.add(key)
            paths.append(path)
        return paths

    @staticmethod
    def _merge_selection_count(selected: list[QueueTask]) -> int:
        # Existence and aliases are checked on the worker so the review can
        # explain why individual rows were skipped.
        return sum(row.status in ("Done", "Missing") and row.result_path is not None for row in selected)

    def _download_targets(self, *, selected: bool = False) -> list[QueueTask]:
        return download_targets(self.tasks, self._selected_tasks() if selected else None)

    def start_download(self, *, queued_only: bool = False) -> None:
        if self.busy or self._pdf_operation_busy or getattr(self, "_batch_completing", False):
            return
        if hasattr(self, "_valid_performance") and self._performance_errors():
            self._set_status_key("gui.performance_invalid")
            return
        if not queued_only and self.links_text.get("1.0", "end-1c").strip():
            # Never let an invalid or duplicate-only draft launch unrelated rows.
            review = self._draft_review()
            if not review.links:
                if hasattr(self, "input_panel"):
                    self._set_input_visible(True, focus=True)
                self.links_text.focus_set()
                if not review.duplicates:
                    messagebox.showwarning(
                        t("gui.no_links_title"), t("gui.no_links_message"), parent=self.root
                    )
                return
            self._accept_draft(review, clear=True)
        targets = self._download_targets()
        if targets:
            self._start_tasks(targets)
        else:
            self.links_text.focus_set()

    def start_selected_download(self) -> None:
        if self.busy or self._pdf_operation_busy or getattr(self, "_batch_completing", False):
            return
        runnable = self._download_targets(selected=True)
        if not runnable:
            messagebox.showinfo(
                APP_NAME,
                t("gui.no_runnable_selected"),
                parent=self.root,
            )
            return
        self._start_tasks(runnable)

    def _start_tasks(self, runnable: list[QueueTask], *, pdf_actions: PdfActionsConfig | None = None) -> None:
        if (self.busy or self._pdf_operation_busy or getattr(self, "_closing", False)
                or getattr(self, "_batch_completing", False) or getattr(self, "_configuring_pdf_actions", False)):
            return
        try:
            options = self._advanced_options()
        except ValueError:
            self._set_status_key("gui.performance_invalid")
            return
        if not runnable:
            return
        request = DestinationRequest(
            self._shared_folder_text(), tuple(DestinationRow(task.id, task.custom_dir) for task in runnable),
        )
        self.cancel_event = threading.Event()
        self.pause_event = threading.Event()
        self.paused = False
        self._run_id += 1
        run_id = self._run_id
        self.run_task_ids = [task.id for task in runnable]
        self.item_cancel_events = {}
        self.worker = None
        self._destination_launch = DestinationLaunch(
            run_id, request, tuple((task.id, task.url, task.custom_name) for task in runnable), options, pdf_actions,
        )
        staging = getattr(self, "queue_staging", None)
        if staging:
            staging.begin_run(run_id, self.run_task_ids)
        self._set_busy(True)
        self._show_processed(0)
        self._set_status_key("gui.d08.checking_destinations")
        try:
            threading.Thread(
                target=self._check_destinations, args=(run_id, request, self.cancel_event), daemon=True,
            ).start()
        except RuntimeError as exc:
            self._handle_destinations_checked(DestinationCheckedEvent(
                run_id, DestinationFailure("gui.worker_unexpected", "", None, str(exc)),
            ))
        else:
            self._poll_destinations_soon()

    def _check_destinations(self, run_id: int, request: DestinationRequest, cancel: threading.Event) -> None:
        try:
            result = validate_destinations(request, cancel=cancel)
        except CancelledError:
            return
        except Exception as exc:
            result = DestinationFailure("gui.worker_unexpected", "", None, str(exc))
        if not cancel.is_set():
            self.queue.put(DestinationCheckedEvent(run_id, result))

    def _end_destination_launch(self) -> None:
        """Unlock the queue without recording an outcome for work that never began."""
        self._destination_launch = None
        self.run_task_ids = []
        staging = getattr(self, "queue_staging", None)
        staged_ids = staging.staged_ids if staging else ()
        if staging:
            staging.finish_run(self._run_id, completed=False)
        for task in self._batch_rows(list(staged_ids)):
            self._refresh_task_row(task)
        self._set_busy(False)
        self._show_processed(0)
        self._set_status_key("gui.ready_status")

    def _handle_destinations_checked(self, event: DestinationCheckedEvent) -> None:
        launch = getattr(self, "_destination_launch", None)
        if launch is None or event.run_id != launch.run_id or self.cancel_event.is_set():
            return
        result = event.result
        if isinstance(result, DestinationFailure):
            self._end_destination_launch()
            self._set_status_key(result.key, path=result.path, id=result.task_id, error=result.error)
            self._append_log_key(
                result.key, tag="error", run_id=launch.run_id, task_id=result.task_id,
                path=result.path, id=result.task_id, error=result.error,
            )
            if not self._closing:
                messagebox.showerror(
                    APP_NAME, t(result.key, path=result.path, id=result.task_id, error=result.error), parent=self.root,
                )
            return
        if tuple(row.task_id for row in result.rows) != tuple(item[0] for item in launch.items):
            raise RuntimeError("Folder check returned a different batch")
        if result.shared_folder_used:
            self.shared_folder_var.set(result.shared_folder)
        items = []
        for row, (task_id, url, name) in zip(result.rows, launch.items, strict=True):
            task = self.task_by_id[task_id]
            task.custom_dir = row.custom_dir
            task.status = "Pending"
            task.progress = 0.0
            task.message = ""
            task.error = None
            task.result_path = None
            task.page_count = 0
            task.size_mb = 0.0
            self._refresh_task_row(task)
            items.append((task_id, url, row.custom_dir, name))
        self._queue_state_changed()
        self._destination_launch = None
        run_id = launch.run_id
        self._configured_pdf_run = (run_id, launch.pdf_actions) if launch.pdf_actions is not None else None
        self.item_cancel_events = {task_id: threading.Event() for task_id in self.run_task_ids}
        self._set_busy(True)
        shared_dir = result.shared_folder
        options = launch.options
        count = len(items)
        parallel = options.max_parallel
        self._set_status_key("gui.preparing", count=count)
        self._append_log_key(
            "gui.starting_log",
            run_id=run_id,
            count=count,
            folder=shared_dir,
            parallel=parallel,
        )
        try:
            self.worker = threading.Thread(
                target=self._worker,
                args=(items, shared_dir, options, self.cancel_event, self.pause_event,
                      dict(self.item_cancel_events), run_id),
                daemon=True,
            )
            self.worker.start()
        except RuntimeError as exc:
            self._handle_batch_error(t("gui.worker_unexpected", error=exc), None)

    def cancel_download(self) -> None:
        if getattr(self, "_destination_launch", None) is not None:
            self.cancel_event.set()
            self._end_destination_launch()
            self._set_status_key("gui.d08.destination_check_cancelled")
            self._append_log_key("gui.d08.destination_check_cancelled", tag="muted", run_id=self._run_id)
            return
        if not self.busy:
            cancel_pdf = getattr(self, "_pdf_sequence_cancel", None)
            if cancel_pdf is not None:
                cancel_pdf.set()
                self.queue_staging.discard_auto_start(self._run_id)
                self._set_status_key("gui.d07.cancelling")
                self._update_queue_controls()
            return
        self.cancel_event.set()
        staging = getattr(self, "queue_staging", None)
        if staging:
            staging.discard_auto_start(self._run_id)
        self.paused = False
        self.pause_event.clear()
        self.cancel_btn.state(["disabled"])
        self.pause_btn.state(["disabled"])
        self.pause_btn.configure(text=t("gui.pause"))
        self._refresh_run_counts()
        self._append_log_key("gui.cancelling_log", tag="muted", run_id=self._run_id)
        for task_id in self.item_cancel_events:
            self._refresh_task_row(self.task_by_id[task_id])
        self._update_queue_controls()

    def toggle_pause(self) -> None:
        if not self.busy or self.cancel_event.is_set() or getattr(self, "_destination_launch", None):
            return
        if not self.paused:
            self.paused = True
            self.pause_event.set()
            self.pause_btn.configure(text=t("gui.resume"))
            self._append_log_key("gui.paused_log", tag="muted", run_id=self._run_id)
        else:
            self.paused = False
            self.pause_event.clear()
            self.pause_btn.configure(text=t("gui.pause"))
            self._append_log_key("gui.resumed_log", tag="muted", run_id=self._run_id)
        self._refresh_run_counts()

    def _worker(
        self,
        items: list[tuple[int, str, str | None, str | None]],
        shared_folder: str,
        options: DownloadOptions,
        cancel: threading.Event,
        pause: threading.Event,
        item_events: dict[int, threading.Event],
        run_id: int,
    ) -> None:
        index_to_task = {
            i: tid
            for i, (tid, _url, _custom, _name) in enumerate(items, 1)
        }
        item_cancel_events = {
            i: item_events[tid]
            for i, (tid, _url, _custom, _name) in enumerate(items, 1)
            if tid in item_events
        }
        jobs = [
            DownloadJob(url, custom, name)
            for _tid, url, custom, name in items
        ]

        def item_progress(index: int, percent: float, message: str) -> None:
            self.queue.put(
                ItemProgressEvent(
                    run_id=run_id,
                    task_id=index_to_task[index],
                    percent=float(percent),
                    message=str(message),
                )
            )

        def item_status(index: int, message: str) -> None:
            self.queue.put(
                ItemStatusEvent(
                    run_id=run_id,
                    task_id=index_to_task[index],
                    message=str(message),
                )
            )

        def item_result(index: int, item: BatchDownloadItem) -> None:
            self.queue.put(ItemResultEvent(run_id, index_to_task[index], item))

        def log(index: int, message: str) -> None:
            self.queue.put(
                LogEvent(
                    run_id=run_id,
                    message=f"[{index_to_task[index]}] {message}",
                    task_id=index_to_task[index],
                )
            )

        def progress(index: int, total: int, overall: float, message: str) -> None:
            self.queue.put(
                BatchProgressEvent(
                    run_id=run_id,
                    overall=float(overall),
                    index=int(index),
                    total=int(total),
                    message=str(message),
                )
            )

        try:
            # Load the network and PDF libraries on the worker, outside Tk startup.
            from ..batch import schedule
            from ..core import download_document

            summary = schedule(
                download_document,
                jobs,
                shared_folder,
                options=options,
                progress=progress,
                item_progress=item_progress,
                log=log,
                status=item_status,
                cancel_event=cancel,
                pause_event=pause,
                item_cancel_events=item_cancel_events,
                item_result=item_result,
            )
            self.queue.put(BatchDoneEvent(run_id=run_id, summary=summary))
        except CancelledError:
            self.queue.put(BatchCancelledEvent(run_id=run_id))
        except DownloadError as exc:
            self.queue.put(
                BatchErrorEvent(run_id=run_id, message=str(exc), details=None)
            )
        except Exception as exc:  # unexpected bug / environment error
            self.queue.put(
                BatchErrorEvent(
                    run_id=run_id,
                    message=t("gui.worker_unexpected", error=exc),
                    details=traceback.format_exc(),
                )
            )

    def _dispatch_events(self) -> None:
        terminal_event_types = (
            BatchDoneEvent,
            BatchCancelledEvent,
            BatchErrorEvent,
        )
        while True:
            try:
                event = self.queue.get_nowait()
            except queue.Empty:
                break
            terminal = False
            pdf_terminal = False
            try:
                if isinstance(event, BatchEvent):
                    if event.run_id != self._run_id or not self.busy:
                        continue
                    if isinstance(event, DestinationCheckedEvent):
                        self._handle_destinations_checked(event)
                        continue
                    if getattr(self, "_destination_launch", None) is not None:
                        continue
                    terminal = isinstance(event, terminal_event_types)
                    if terminal:
                        run_ids = list(self.run_task_ids)
                    if isinstance(event, ItemProgressEvent):
                        self._handle_item_progress(
                            event.task_id, event.percent, event.message
                        )
                    elif isinstance(event, ItemStatusEvent):
                        self._handle_item_status(event.task_id, event.message)
                    elif isinstance(event, ItemResultEvent):
                        self._handle_item_result(event.task_id, event.item)
                    elif isinstance(event, LogEvent):
                        self._append_log(event.message, run_id=event.run_id, task_id=event.task_id)
                    elif isinstance(event, BatchProgressEvent):
                        self._handle_batch_progress(event.overall)
                    elif isinstance(event, BatchDoneEvent):
                        self._handle_batch_done(event.summary)
                    elif isinstance(event, BatchCancelledEvent):
                        self._handle_batch_cancelled()
                    elif isinstance(event, BatchErrorEvent):
                        self._handle_batch_error(event.message, event.details)
                elif isinstance(event, PdfOperationEvent):
                    pdf_terminal = True
                    if isinstance(event, PdfOperationDoneEvent):
                        self._handle_pdf_operation_done(
                            event.operation_id,
                            event.operation,
                            event.result,
                            event.context,
                        )
                    elif isinstance(event, PdfOperationErrorEvent):
                        self._handle_pdf_operation_error(
                            event.operation_id,
                            event.operation,
                            event.message,
                            event.details,
                            event.sources,
                        )
            except Exception as exc:
                try:
                    run_id = event.run_id if isinstance(event, BatchEvent) else None
                    task_id = getattr(event, "task_id", None)
                    self._append_log_key(
                        "gui.worker_unexpected", tag="error", run_id=run_id, task_id=task_id, error=exc
                    )
                    self._append_log(traceback.format_exc(), "error", run_id=run_id, task_id=task_id)
                except Exception:
                    pass
                if isinstance(event, DestinationCheckedEvent) and getattr(self, "_destination_launch", None):
                    self._end_destination_launch()
                    self._set_status_key("gui.worker_unexpected", error=exc)
                elif terminal:
                    self._recover_failed_terminal_event(exc, run_ids)
                elif pdf_terminal and self._pdf_operation_busy:
                    self._pdf_operation_busy = False
                    if event.operation == "sequence":
                        self._pdf_sequence_cancel = None
                        self.queue_staging.discard_auto_start(self._run_id)
                    self._update_queue_controls()
                    self._update_footer_buttons()
            finally:
                if terminal or pdf_terminal:
                    self._finish_pending_close()
                    if getattr(self, "queue_staging", None):
                        self._try_staged_start()
    def _recover_failed_terminal_event(self, error: Exception, run_ids: list[int]) -> None:
        """Consume a broken terminal event without leaving the UI busy."""
        message = t("gui.worker_unexpected", error=error)
        self._configured_pdf_run = None
        staging = getattr(self, "queue_staging", None)
        if staging:
            staging.discard_auto_start(self._run_id)
            staging.finish_run(self._run_id, completed=False)
        self._finalize_running_tasks()
        self._set_busy(False)
        for task_id in run_ids:
            task = self.task_by_id.get(task_id)
            if task is not None and task.status in ("Pending", "Running"):
                task.status = "Failed"
                task.message = "Failed"
                task.error = message
                self._refresh_task_row(task)
        self._set_status_text(message)
        self._update_queue_controls()
        self._update_footer_buttons()

    def _handle_item_status(self, task_id: int, message: str) -> None:
        task = self.task_by_id.get(task_id)
        if task is None:
            return
        if task.status in ("Pending", "Running"):
            started = task.status == "Pending"
            task.status = "Running"
            task.message = message
            self._refresh_task_row(task)
            if started:
                self._refresh_run_counts()

    def _handle_item_progress(
        self, task_id: int, percent: float, message: str
    ) -> None:
        task = self.task_by_id.get(task_id)
        if task is None:
            return
        if task.status in ("Pending", "Running"):
            task.progress = max(0.0, min(100.0, percent))
            self._handle_item_status(task_id, message)

    def _refresh_run_counts(self) -> None:
        if not self.busy or not self.run_task_ids:
            return
        statuses = Counter(self.task_by_id[key].status for key in self.run_task_ids)
        key = "gui.run_paused" if self.paused else "gui.run_counts"
        if self.cancel_event.is_set():
            key = "gui.run_cancelling"
        self._set_status_key(
            key, saved=statuses["Done"] + statuses["Missing"], failed=statuses["Failed"],
            cancelled=statuses["Cancelled"], active=statuses["Running"],
            waiting=statuses["Pending"],
        )

    def _handle_batch_progress(self, overall: float) -> None:
        self._show_processed(overall)

    def _finalize_running_tasks(self) -> None:
        self.run_task_ids = []
        self.item_cancel_events = {}
        self.worker = None

    def _handle_item_result(self, task_id: int, item: BatchDownloadItem) -> None:
        # The cancellation map contains exactly the unresolved jobs in this run.
        if task_id not in self.item_cancel_events:
            return
        task = self.task_by_id.get(task_id)
        if task is None:
            return
        self._apply_item_result(task, item)
        self.item_cancel_events.pop(task_id, None)
        self._refresh_run_counts()
        self._update_queue_controls()

    def _apply_item_result(self, task: QueueTask, item: BatchDownloadItem) -> None:
        if item.ok and item.result is not None:
            path = Path(item.result.path)
            task.status = "Done"
            task.progress = 100.0
            task.message = "Done"
            task.result_path = path
            task.error = None
            task.page_count = item.result.page_count
            try:
                task.size_mb = path.stat().st_size / (1024 * 1024)
            except OSError:
                task.size_mb = 0.0
            self.last_pdf = path
            self._refresh_task_row(task)
            self._append_log_key(
                "gui.saved_log",
                tag="success",
                run_id=self._run_id,
                task_id=task.id,
                id=task.id,
                path=path,
                pages=task.page_count,
                size=task.size_mb,
                elapsed=item.result.elapsed,
            )
        elif item.cancelled:
            already_cancelled = task.status == "Cancelled"
            task.status = "Cancelled"
            task.message = "Cancelled"
            task.error = None
            self._refresh_task_row(task)
            if not already_cancelled:
                self._append_log_key(
                    "gui.cancelled_log", tag="muted", run_id=self._run_id, task_id=task.id, id=task.id,
                )
        else:
            task.status = "Failed"
            task.message = "Failed"
            task.error = item.error or t("gui.unknown_error")
            self._refresh_task_row(task)
            err_text = task.error.strip()
            self._append_log_key(
                "gui.failed_log", tag="error", run_id=self._run_id, task_id=task.id, id=task.id, error=err_text,
            )
        self._queue_state_changed()

    def _handle_batch_done(self, summary: BatchDownloadSummary) -> None:
        run_ids = list(self.run_task_ids)
        unresolved = set(self.item_cancel_events)
        self._finalize_running_tasks()

        run_tasks: list[QueueTask] = []
        for task_id, item in zip(run_ids, summary.items, strict=False):
            task = self.task_by_id.get(task_id)
            if task is None:
                continue
            run_tasks.append(task)
            if task_id in unresolved:
                self._apply_item_result(task, item)

        self._complete_batch(run_ids, run_tasks, interrupted=summary.cancelled)

    def _complete_batch(
        self, run_ids: list[int], run_tasks: list[QueueTask], *, interrupted: bool = False,
    ) -> None:
        outcome = self._batch_outcome = BatchOutcome.from_tasks(len(run_ids), run_tasks)
        self._queue_state_changed()
        staging = getattr(self, "queue_staging", None)
        if staging:
            staged = staging.staged_ids
            staging.finish_run(
                self._run_id,
                completed=(not interrupted and not self.cancel_event.is_set()
                           and len(outcome.saved) == outcome.total),
                paused=self.paused, closing=self._closing or getattr(self, "_confirming_close", False),
            )
            for task in self._batch_rows(list(staged)):
                self._refresh_task_row(task)
        if self.busy:
            self._set_busy(False)
        self._show_processed(100)
        self._set_status_key("gui.ready_status")
        tag = "error" if outcome.failed else ("muted" if interrupted or outcome.cancelled else "success")
        self._append_log_factory(outcome.caption, tag=tag, run_id=self._run_id)
        self._update_queue_controls()
        self._batch_completing = True
        pdf_run = getattr(self, "_configured_pdf_run", None)
        try:
            if not self._closing and not getattr(self, "_confirming_close", False):
                self._after_batch_complete(outcome, interrupted=interrupted)
                if (pdf_run is not None and pdf_run[0] == self._run_id and not interrupted
                        and not self.cancel_event.is_set() and not (self._closing or self._destroyed)):
                    self._run_batch_pdf_actions(pdf_run[0], pdf_run[1], outcome)
        finally:
            self._configured_pdf_run = None
            self._batch_completing = False
        self._finish_pending_close()
        if staging:
            self._try_staged_start()

    def _batch_rows(self, ids: list[int]) -> list[QueueTask]:
        return [self.task_by_id[task_id] for task_id in ids if task_id in self.task_by_id]

    def _handle_batch_cancelled(self) -> None:
        run_ids = list(self.run_task_ids)
        self._finalize_running_tasks()
        tasks = self._batch_rows(run_ids)
        for task in tasks:
            if task.status in ("Pending", "Running"):
                task.status = "Cancelled"
                task.message = "Cancelled"
                self._refresh_task_row(task)
        self._complete_batch(run_ids, tasks, interrupted=True)

    def _handle_batch_error(self, message: str, details: str | None) -> None:
        run_ids = list(self.run_task_ids)
        self._finalize_running_tasks()
        tasks = self._batch_rows(run_ids)
        for task in tasks:
            if task.status in ("Pending", "Running"):
                task.status = "Failed"
                task.message = "Failed"
                task.error = message
                self._refresh_task_row(task)
        self._append_log_key("gui.error_log", tag="error", run_id=self._run_id, error=message)
        if details:
            self._append_log(details.strip(), "error", run_id=self._run_id)
        self._complete_batch(run_ids, tasks)

    def _locate_pdf(self, task: QueueTask, path: Path) -> None:
        context: dict[str, int | str] = {"task_id": task.id}

        def inspect() -> Path:
            from ..pdf import inspect_saved_pdf

            context["pages"], context["bytes"] = inspect_saved_pdf(path)
            return path

        self._start_pdf_operation("locate", inspect, context)

    def _run_batch_pdf_actions(self, run_id: int, config: PdfActionsConfig, outcome: BatchOutcome) -> None:
        from ..pdf_sequence import run_pdf_sequence

        if self._pdf_operation_busy:
            self._append_log_key("gui.d07.worker_busy", tag="error", run_id=run_id)
            self.queue_staging.discard_auto_start(run_id)
            return
        cancel = self._pdf_sequence_cancel = threading.Event()
        items = config.to_sequence_items(dict(outcome.saved))
        protected = tuple({row.result_path for row in self.tasks if row.result_path is not None})

        def run() -> PdfSequenceResult:
            return run_pdf_sequence(
                items, merge_target=config.merge_target, protected_paths=protected,
                policy=config.policy, cancel=cancel,
            )

        self._start_pdf_operation("sequence", run, {"run_id": run_id})

    def _finish_batch_pdf_actions(self, result: PdfSequenceResult, run_id: int) -> None:
        from ..pdf_sequence import PdfTargetConflict

        self._pdf_sequence_cancel = None
        for _index, path in result.exports:
            self._append_log_key("gui.d07.output", tag="success", run_id=run_id, path=path)
        if result.merged is not None:
            self._append_log_key("gui.d07.output", tag="success", run_id=run_id, path=result.merged)
        for failure in result.failures:
            error = failure.error
            if isinstance(error, PdfTargetConflict):
                detail = (t("gui.d07.result_target_exists", path=error.target) if error.reserved is None else
                          t("gui.d07.result_target_overlap", path=error.target, reserved=error.reserved))
            else:
                detail = str(error)
            if failure.index is not None:
                detail = t("gui.d07.source_failure", position=failure.index + 1, error=detail)
            self._append_log(detail, "error", run_id=run_id)
        if result.cancelled or result.failures:
            self.queue_staging.discard_auto_start(run_id)
        key = "gui.d07.cancelled" if result.cancelled else (
            "gui.d07.finished_errors" if result.failures else "gui.d07.finished"
        )
        self._set_status_key(key)
        self._append_log_key(key, tag="error" if result.failures else "muted", run_id=run_id)
        self._update_queue_controls()
        final = result.merged or (result.exports[-1][1] if result.exports else None)
        if final is not None and not self._closing:
            self._show_pdf_result(t("gui.d07.title"), f"{t(key)}\n\n{final}", final)

    def _start_pdf_operation(
        self, operation: str, function, context: dict[str, int | str], *, sources: tuple[Path, ...] = (),
    ) -> None:
        if (self.busy or self._pdf_operation_busy or getattr(self, "_closing", False)
                or (operation != "sequence" and getattr(self, "_configured_pdf_run", None) is not None)):
            return
        self._pdf_operation_busy = True
        self._pdf_operation_id += 1
        operation_id = self._pdf_operation_id
        self._set_status_key({
            "merge": "gui.merging_status", "pages": "gui.exporting_pages_status",
            "locate": "gui.checking_pdf", "page_preview": "gui.checking_pdf",
            "merge_preview": "gui.merge_checking",
            "browser_check": "gui.browser_checking",
            "sequence": "gui.d07.running",
        }[operation])
        self._update_queue_controls()

        def run() -> None:
            try:
                result = function()
            except DownloadError as exc:
                self.queue.put(
                    PdfOperationErrorEvent(
                        operation_id=operation_id,
                        operation=operation,
                        sources=sources,
                        message=str(exc),
                        details=None,
                    )
                )
            except Exception as exc:
                key = {"merge": "gui.merge_error", "pages": "gui.pages_error",
                       "page_preview": "gui.invalid_pdf", "merge_preview": "gui.merge_error",
                       "locate": "gui.invalid_pdf", "browser_check": "gui.browser_check_error",
                       "sequence": "gui.d07.error"}[operation]
                self.queue.put(
                    PdfOperationErrorEvent(
                        operation_id=operation_id,
                        operation=operation,
                        sources=sources,
                        message=t(key, error=exc),
                        details=traceback.format_exc(),
                    )
                )
            else:
                self.queue.put(
                    PdfOperationDoneEvent(
                        operation_id=operation_id,
                        operation=operation,
                        result=result,
                        context=context,
                    )
                )

        threading.Thread(target=run, daemon=True).start()

    def _handle_pdf_operation_done(
        self,
        operation_id: int,
        operation: str,
        result: Path | MergePreview | PdfSequenceResult,
        context: dict[str, int | str],
    ) -> None:
        if operation_id != self._pdf_operation_id or not self._pdf_operation_busy:
            return
        self._pdf_operation_busy = False
        if not isinstance(result, (Path, MergePreview)):
            self._finish_batch_pdf_actions(result, int(context["run_id"]))
            return
        if isinstance(result, MergePreview):
            self._set_status_key("gui.ready_status")
            self._update_queue_controls()
            if not self._closing:
                self._choose_merge(result)
            return
        result = Path(result)
        if operation == "browser_check":
            self._set_status_key("gui.browser_check_ok", path=result)
            self._append_log_key("gui.browser_check_ok", tag="success", path=result)
            self._update_queue_controls()
            return
        if operation == "locate":
            task = self.task_by_id.get(int(context["task_id"]))
            if task is not None and task.status == "Missing" and result.is_file():
                task.result_path = self.last_pdf = result
                task.page_count = int(context["pages"])
                task.size_mb = int(context["bytes"]) / (1024 * 1024)
                task.progress = 100.0
                task.status = task.message = "Done"
                self._refresh_task_row(task)
                self._queue_state_changed()
                self._set_status_key("gui.located_pdf", path=result)
                self._append_log_key("gui.located_pdf", tag="success", task_id=task.id, path=result)
            else:
                self._set_status_key("gui.pdf_missing", path=result)
            self._update_queue_controls()
            return
        self._update_queue_controls()
        if operation == "page_preview":
            self._set_status_key("gui.ready_status")
            if not self._closing:
                self._choose_pages(result, int(context["pages"]))
            return
        if operation == "merge":
            self._append_log_key(
                "gui.merged_log",
                tag="muted",
                count=context["count"],
                path=result,
            )
            self._set_status_key("gui.merged_title")
            if not self._closing:
                self._show_pdf_result(
                    t("gui.merged_title"),
                    t("gui.merged_body", path=result),
                    result,
                )
        else:
            self._append_log_key(
                "gui.pages_exported_log",
                tag="muted",
                spec=context["spec"],
                path=result,
            )
            self._set_status_key("gui.pages_exported_title")
            if not self._closing:
                self._show_pdf_result(
                    t("gui.pages_exported_title"),
                    t("gui.pages_exported_body", path=result),
                    result,
                )

    def _handle_pdf_operation_error(
        self,
        operation_id: int,
        operation: str,
        message: str,
        details: str | None,
        sources: tuple[Path, ...] = (),
    ) -> None:
        if operation_id != self._pdf_operation_id or not self._pdf_operation_busy:
            return
        staging = getattr(self, "queue_staging", None)
        if staging:
            staging.discard_auto_start(self._run_id)
        self._pdf_operation_busy = False
        if operation == "sequence":
            self._pdf_sequence_cancel = None
        missing = [path for path in sources if not path.is_file()]
        if missing:
            for path in missing:
                self._mark_missing_pdf(path)
            message = t("gui.source_missing", path=missing[0])
        self._update_queue_controls()
        self._append_log(message, "error")
        if details:
            self._append_log(details.strip(), "error")
        self._set_status_text(message)
        if not self._closing and operation != "browser_check":
            messagebox.showerror(APP_NAME, message, parent=self.root)


    def _merge_selected(self) -> None:
        if self._closing or self.busy or self._pdf_operation_busy:
            return
        selected = {row.id for row in self._selected_tasks()}
        if len(selected) < 2:
            return
        candidates = tuple(
            MergeCandidate(row.id, document_label(row)[0], row.result_path, row.status)
            for row in self.tasks if row.id in selected
        )
        self._start_pdf_operation("merge_preview", lambda: inspect_merge_selection(candidates), {})

    def _choose_merge(self, preview: MergePreview) -> None:
        result = MergeDialog(self.root, preview).result
        if self._destroyed or self._closing:
            return
        self.tree.focus_set()
        if result is None:
            return
        paths, chosen = result

        def merge() -> Path:
            from ..pdf import merge_reviewed_pdfs

            return merge_reviewed_pdfs(paths, chosen, preview.protected_paths)

        self._start_pdf_operation("merge", merge, {"count": len(paths)}, sources=paths)


    def _export_pages(self) -> None:
        if self._closing or self.busy or self._pdf_operation_busy or len(self._selected_tasks()) != 1:
            return
        missing = self._first_missing_selected_pdf()
        if missing is not None:
            self._show_missing_pdf(missing)
            return
        paths = self._selected_done_pdfs()
        if len(paths) != 1:
            return
        source = paths[0]
        context: dict[str, int | str] = {}

        def inspect() -> Path:
            from ..pdf import inspect_saved_pdf

            context["pages"], _ = inspect_saved_pdf(source)
            return source

        self._start_pdf_operation("page_preview", inspect, context, sources=(source,))

    def _choose_pages(self, source: Path, page_count: int) -> None:
        spec = PageRangeDialog(self.root, source, page_count).result
        if self._destroyed or self._closing:
            return
        self.tree.focus_set()
        if not spec:
            return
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
        if self._destroyed or self._closing:
            return
        self.tree.focus_set()
        if not chosen:
            return

        def export() -> Path:
            from ..pdf import extract_pdf_pages

            return extract_pdf_pages(source, chosen, spec)

        self._start_pdf_operation("pages", export, {"spec": spec}, sources=(source,))
