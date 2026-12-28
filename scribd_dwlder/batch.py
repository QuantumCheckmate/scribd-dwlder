"""Bounded scheduling, cancellation, progress accounting and ordered outcomes."""

from __future__ import annotations

import os
import threading
import time
import traceback
from collections.abc import Callable, Sequence
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

from . import filesystem, parsing
from .i18n import t
from .models import (
    BatchDownloadItem,
    BatchDownloadSummary,
    BatchProgress,
    Cancellation,
    CancelledError,
    DocumentOperation,
    DownloadError,
    DownloadJob,
    DownloadOptions,
    ItemMessage,
    ItemProgress,
    JobInput,
)


class _CombinedCancel:
    """Cancel view that is signalled by any of several events."""

    def __init__(self, *events: Cancellation) -> None:
        self._events = events

    def is_set(self) -> bool:
        return any(event.is_set() for event in self._events)

    def set(self) -> None:
        for event in self._events:
            event.set()


def _noop(*_args, **_kwargs) -> None:
    pass


def _coerce_jobs(
    jobs: Sequence[JobInput],
) -> list[DownloadJob]:
    result: list[DownloadJob] = []
    for job in jobs:
        if isinstance(job, DownloadJob):
            result.append(job)
        elif isinstance(job, str):
            result.append(DownloadJob(job))
        elif len(job) >= 3:
            url, out, name = job[0], job[1], job[2]  # type: ignore[misc]
            result.append(DownloadJob(url, out, name))
        else:
            url, out = job  # type: ignore[misc]
            result.append(DownloadJob(url, out))
    return result


def schedule(
    download_document: DocumentOperation,
    jobs: Sequence[JobInput],
    output_dir: str | os.PathLike | None = None,
    options: DownloadOptions | None = None,
    progress: BatchProgress | None = None,
    log: ItemMessage | None = None,
    status: ItemMessage | None = None,
    item_progress: ItemProgress | None = None,
    cancel_event: threading.Event | None = None,
    pause_event: threading.Event | None = None,
    item_cancel_events: dict[int, threading.Event] | None = None,
    *,
    item_result: Callable[[int, BatchDownloadItem], None] | None = None,
) -> BatchDownloadSummary:
    """Publish final outcomes on the scheduling thread, then return them in input order.

    The optional internal observer receives the one-based job index and the
    same item used in the summary. It must treat the item as read-only.
    """
    publish = item_result or _noop
    options = options or DownloadOptions()
    progress = progress or _noop
    log = log or _noop
    status = status or _noop
    item_progress = item_progress or _noop
    cancel = cancel_event or threading.Event()
    item_cancels = item_cancel_events or {}
    started = time.monotonic()

    normalized_jobs = _coerce_jobs(jobs)
    total_jobs = len(normalized_jobs)
    if total_jobs == 0:
        raise DownloadError(t("batch.empty"))

    # Validate URLs and output folders before starting any worker.
    prepared: list[tuple[int, str, Path, str | None]] = []
    errors: dict[int, str] = {}
    default_dir_text = (
        os.fspath(output_dir) if output_dir is not None else filesystem.default_download_dir()
    )
    resolved_default: Path | None = None
    try:
        resolved_default = filesystem._check_output_dir(default_dir_text)
    except DownloadError:
        resolved_default = None

    for index, job in enumerate(normalized_jobs, 1):
        try:
            url, _doc_id = parsing.normalize_scribd_url(job.url)
        except DownloadError as exc:
            errors[index] = str(exc)
            status(index, t("batch.invalid_link"))
            continue
        target_text = (
            os.fspath(job.output_dir)
            if job.output_dir is not None
            else default_dir_text
        )
        try:
            if job.output_dir is None and resolved_default is not None:
                target = resolved_default
            else:
                target = filesystem._check_output_dir(target_text)
        except DownloadError as exc:
            errors[index] = str(exc)
            status(index, t("batch.invalid_folder"))
            continue
        prepared.append((index, url, target, job.output_name))

    items: dict[int, BatchDownloadItem] = {}
    for index, job in enumerate(normalized_jobs, 1):
        target_text = (
            os.fspath(job.output_dir)
            if job.output_dir is not None
            else default_dir_text
        )
        if index in errors:
            # If the URL itself is invalid the folder may still be valid; show
            # a useful path in the result.
            items[index] = BatchDownloadItem(
                url=job.url, output_dir=target_text, error=errors[index]
            )
            publish(index, items[index])
        else:
            items[index] = BatchDownloadItem(url=job.url, output_dir=target_text)
            if job.output_dir is None and resolved_default is not None:
                items[index].output_dir = str(resolved_default)

    if not prepared:
        summary = BatchDownloadSummary(
            items=[items[i] for i in range(1, total_jobs + 1)],
            elapsed=time.monotonic() - started,
            cancelled=False,
        )
        return summary

    percents: dict[int, float] = dict.fromkeys(range(1, total_jobs + 1), 0.0)
    terminal: set[int] = set(errors)
    active: set[int] = set()
    last_status: dict[int, str] = {}
    last_item_emit: dict[int, tuple[float, int]] = {}
    state_lock = threading.Lock()
    reserved_names: set[str] = set()
    last_progress_emit = [0.0, -1]  # [monotonic timestamp, overall int percent]

    def report_progress(
        index: int,
        percent: float,
        message: str,
        *,
        is_terminal: bool = False,
    ) -> None:
        now = time.monotonic()
        clamped = max(0.0, min(100.0, float(percent)))
        with state_lock:
            if index in terminal and not is_terminal:
                return
            percents[index] = clamped
            if is_terminal:
                active.discard(index)
                terminal.add(index)
            # Every item has one fixed share.  Terminal items count as complete;
            # only active items contribute a fractional in-progress share.
            overall = 100.0 * (
                len(terminal)
                + sum(percents[i] / 100.0 for i in active if i not in terminal)
            ) / total_jobs
            changed_status = bool(message) and last_status.get(index) != message
            if changed_status:
                last_status[index] = message
            overall_int = int(overall)
            emit_progress = (
                is_terminal
                or overall_int != last_progress_emit[1]
                or message == t("batch.done")
                or now - last_progress_emit[0] >= 0.15
            )
            if emit_progress:
                last_progress_emit[0] = now
                last_progress_emit[1] = overall_int
            prev_time, prev_int = last_item_emit.get(index, (-1.0, -1))
            emit_item = bool(message) and (
                message == t("batch.done")
                or int(clamped) != prev_int
                or now - prev_time >= 0.2
            )
            if emit_item:
                last_item_emit[index] = (now, int(clamped))
        if emit_item:
            item_progress(index, clamped, message)
        if changed_status:
            status(index, message)
        if emit_progress:
            progress(index, total_jobs, overall, message)

    def mark_active(index: int) -> None:
        with state_lock:
            if index not in terminal:
                active.add(index)

    def finish_progress(index: int, message: str | None = None) -> None:
        with state_lock:
            current = percents[index]
            status_message = (
                message if message is not None else last_status.get(index, "")
            )
        report_progress(index, current, status_message, is_terminal=True)

    def run_one(
        index: int,
        url: str,
        target: Path,
        output_name: str | None,
        item_cancel: Cancellation | None = None,
    ) -> BatchDownloadItem:
        if item_cancel is not None and item_cancel.is_set():
            finish_progress(index)
            return BatchDownloadItem(
                url=url, output_dir=str(target), cancelled=True
            )
        doc_cancel = (
            _CombinedCancel(cancel, item_cancel)
            if item_cancel is not None
            else cancel
        )
        try:
            def doc_progress(percent: float, message: str) -> None:
                report_progress(index, percent, message)

            def doc_log(message: str) -> None:
                log(index, message)

            result = download_document(
                url,
                target,
                options=options,
                progress=doc_progress,
                log=doc_log,
                cancel_event=doc_cancel,
                reserved_names=reserved_names,
                output_name=output_name,
            )
            report_progress(index, 100.0, t("batch.done"), is_terminal=True)
            return BatchDownloadItem(
                url=url, output_dir=str(target), result=result
            )
        except CancelledError:
            finish_progress(index)
            return BatchDownloadItem(url=url, output_dir=str(target), cancelled=True)
        except DownloadError as exc:
            finish_progress(index)
            log(index, t("batch.error_log", error=exc))
            return BatchDownloadItem(url=url, output_dir=str(target), error=str(exc))
        except Exception as exc:  # unexpected
            finish_progress(index)
            details = traceback.format_exc()
            log(index, t("batch.unexpected_log", error=exc, details=details))
            return BatchDownloadItem(
                url=url,
                output_dir=str(target),
                error=t("batch.unexpected_error", error=exc),
            )

    workers = max(1, min(int(options.max_parallel), len(prepared)))
    executor = ThreadPoolExecutor(max_workers=workers)
    futures: dict = {}
    next_pos = 0
    try:
        while next_pos < len(prepared) or futures:
            if cancel.is_set():
                break
            if pause_event is None or not pause_event.is_set():
                while len(futures) < workers and next_pos < len(prepared):
                    index, url, target, output_name = prepared[next_pos]
                    next_pos += 1
                    if cancel.is_set():
                        next_pos -= 1
                        break
                    item_event = item_cancels.get(index)
                    if item_event is not None and item_event.is_set():
                        finish_progress(index)
                        items[index] = BatchDownloadItem(
                            url=url,
                            output_dir=str(target),
                            cancelled=True,
                        )
                        publish(index, items[index])
                        continue
                    log(index, t("batch.starting_log", url=url))
                    status(index, t("batch.starting_status"))
                    mark_active(index)
                    future = executor.submit(
                        run_one,
                        index,
                        url,
                        target,
                        output_name,
                        item_event,
                    )
                    futures[future] = index
            if not futures:
                if cancel.is_set() or next_pos >= len(prepared):
                    break
                # Skip queued items that were cancelled individually while
                # paused.  If nothing else is waiting, the batch can finish
                # without needing a resume.
                remaining_live = False
                while next_pos < len(prepared):
                    index, url, target, _output_name = prepared[next_pos]
                    item_event = item_cancels.get(index)
                    if item_event is None or not item_event.is_set():
                        remaining_live = True
                        break
                    next_pos += 1
                    finish_progress(index)
                    items[index] = BatchDownloadItem(
                        url=url,
                        output_dir=str(target),
                        cancelled=True,
                    )
                    publish(index, items[index])
                if not remaining_live:
                    continue
                # Paused with no active download: wait for resume or cancel.
                time.sleep(0.05)
                continue
            done, _ = wait(
                futures.keys(),
                timeout=0.1,
                return_when=FIRST_COMPLETED,
            )
            for future in done:
                index = futures.pop(future)
                try:
                    items[index] = future.result()
                except Exception as exc:
                    finish_progress(index)
                    items[index] = BatchDownloadItem(
                        url=normalized_jobs[index - 1].url,
                        output_dir=items[index].output_dir,
                        error=t("batch.unexpected_error", error=exc),
                    )
                publish(index, items[index])
    finally:
        executor.shutdown(wait=True, cancel_futures=True)

    # On global cancellation the scheduling loop stops consuming results, but
    # shutdown above has nevertheless waited for every submitted worker.
    # Collect their outcomes before marking only unsubmitted/cancelled work.
    for future, index in futures.items():
        if future.cancelled():
            continue
        try:
            items[index] = future.result()
        except Exception as exc:
            finish_progress(index)
            items[index] = BatchDownloadItem(
                url=normalized_jobs[index - 1].url,
                output_dir=items[index].output_dir,
                error=t("batch.unexpected_error", error=exc),
            )
        publish(index, items[index])

    if cancel.is_set():
        for idx, item in items.items():
            if item.result is None and item.error is None and not item.cancelled:
                item.cancelled = True
                finish_progress(idx)
                publish(idx, item)

    summary = BatchDownloadSummary(
        items=[items[i] for i in range(1, total_jobs + 1)],
        elapsed=time.monotonic() - started,
        cancelled=cancel.is_set(),
    )
    return summary
