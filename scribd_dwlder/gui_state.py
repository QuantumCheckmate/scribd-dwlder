"""Display-independent state and worker events for the Tkinter GUI."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .filesystem import sanitize_filename
from .i18n import t
from .models import DownloadError
from .parsing import normalize_scribd_url

if TYPE_CHECKING:
    from .gui.destination_validation import DestinationFailure, ValidatedDestinations
    from .gui.merge_model import MergePreview
    from .models import BatchDownloadItem, BatchDownloadSummary
    from .pdf_sequence import PdfSequenceResult


TASK_STATUSES = ("Pending", "Running", "Done", "Failed", "Cancelled", "Missing")
RUNNABLE_STATUSES = ("Pending", "Failed", "Cancelled")


@dataclass
class QueueTask:
    id: int
    url: str
    custom_dir: str | None = None
    custom_name: str | None = None
    status: str = "Pending"
    progress: float = 0.0
    message: str = ""
    result_path: Path | None = None
    error: str | None = None
    page_count: int = 0
    size_mb: float = 0.0


@dataclass(frozen=True)
class QueueRemoval:
    """One session-only cleanup, independent of later queue edits."""

    rows: tuple[tuple[int, QueueTask], ...]
    selection: tuple[int, ...]
    focus: int | None


@dataclass(frozen=True)
class BatchOutcome:
    """Snapshot the latest transfer independently of queue selection or edits."""

    total: int
    saved: tuple[tuple[int, Path], ...]
    failed: tuple[int, ...]
    cancelled: int

    @classmethod
    def from_tasks(cls, total: int, tasks: Iterable[QueueTask]) -> BatchOutcome:
        rows = tuple(tasks)
        return cls(
            total,
            tuple((row.id, row.result_path) for row in rows
                  if row.status == "Done" and row.result_path is not None),
            tuple(row.id for row in rows if row.status == "Failed"),
            sum(row.status == "Cancelled" for row in rows),
        )

    def caption(self) -> str:
        text = t("gui.finished_status", saved=len(self.saved), total=self.total)
        if self.failed:
            text += t("gui.finished_failed_part", failed=len(self.failed))
        if self.cancelled:
            text += t("gui.finished_cancelled_part", cancelled=self.cancelled)
        return text


@dataclass
class QueueState:
    """Own the download queue independently of its tree-view representation."""

    tasks: list[QueueTask] = field(default_factory=list)
    task_by_id: dict[int, QueueTask] = field(default_factory=dict)
    next_task_id: int = 1

    def add(
        self,
        url: str,
        custom_dir: str | None = None,
        custom_name: str | None = None,
    ) -> QueueTask:
        task = QueueTask(
            id=self.next_task_id,
            url=url,
            custom_dir=custom_dir,
            custom_name=custom_name,
        )
        self.add_task(task)
        return task

    def add_task(self, task: QueueTask) -> None:
        """Add a new or restored task while preserving ID uniqueness."""
        if task.id <= 0:
            raise ValueError("Queue task IDs must be positive")
        if task.id in self.task_by_id:
            raise ValueError(f"Duplicate queue task ID: {task.id}")
        self.tasks.append(task)
        self.task_by_id[task.id] = task
        self.next_task_id = max(self.next_task_id, task.id + 1)

    def remove(self, task_ids: Iterable[int]) -> list[QueueTask]:
        """Remove tasks in queue order and return the removed objects."""
        ids = set(task_ids)
        if not ids:
            return []
        removed = [task for task in self.tasks if task.id in ids]
        self.tasks[:] = [task for task in self.tasks if task.id not in ids]
        for task_id in ids:
            self.task_by_id.pop(task_id, None)
        return removed

    def clear(self) -> list[QueueTask]:
        removed = list(self.tasks)
        self.tasks.clear()
        self.task_by_id.clear()
        return removed

    def remove_with_undo(
        self, task_ids: Iterable[int], selection: tuple[int, ...], focus: int | None,
    ) -> QueueRemoval:
        ids = set(task_ids)
        rows = tuple((i, replace(task)) for i, task in enumerate(self.tasks) if task.id in ids)
        self.remove(ids)
        return QueueRemoval(rows, selection, focus)

    def restore_removal(self, removal: QueueRemoval) -> dict[int, QueueTask]:
        """Keep later additions, even when they refer to the same document."""
        restored = {}
        for index, original in removal.rows:
            task = replace(original)
            if task.id in self.task_by_id:
                # Ordinary additions use monotonic IDs. An imported record may
                # have reused an ID since cleanup, so keep both rows distinct.
                task.id = self.next_task_id
                self.next_task_id += 1
            if task.status == "Done":
                try:
                    if not task.result_path or not task.result_path.is_file():
                        task.status = "Missing"
                except (OSError, ValueError):
                    task.status = "Missing"
                if task.status == "Missing":
                    task.message = ""
            self.tasks.insert(index, task)
            restored[original.id] = task
        self.rebuild_index()
        return restored

    def rebuild_index(self) -> None:
        """Rebuild compatibility indexes after replacing the task list."""
        rebuilt: dict[int, QueueTask] = {}
        for task in self.tasks:
            if task.id <= 0:
                raise ValueError("Queue task IDs must be positive")
            if task.id in rebuilt:
                raise ValueError(f"Duplicate queue task ID: {task.id}")
            rebuilt[task.id] = task
        self.task_by_id = rebuilt
        highest_id = max(rebuilt, default=0)
        self.next_task_id = max(self.next_task_id, highest_id + 1)

    def document_ids(
        self, *, exclude: QueueTask | None = None, tasks: Iterable[QueueTask] | None = None,
    ) -> set[str]:
        ids = set()
        for task in self.tasks if tasks is None else tasks:
            if task is exclude:
                continue
            try:
                ids.add(normalize_scribd_url(task.url)[1])
            except DownloadError:
                continue
        return ids

    def correct_failed_link(self, task: QueueTask, value: str) -> None:
        """Update the next attempt while retaining the previous failure for review."""
        if self.task_by_id.get(task.id) is not task or task.status != "Failed":
            raise ValueError("Expected a failed queue item")
        url, number = normalize_scribd_url(value)
        if number in self.document_ids(exclude=task):
            raise DownloadError(t("gui.repair_duplicate", id=number))
        task.url = url
        task.progress = 0.0
        task.message = ""

    def restore_record(self, record: object) -> QueueTask | None:
        """Restore an independent saved row, including historical duplicates."""
        if not isinstance(record, dict):
            return None
        url = record.get("url")
        if not isinstance(url, str) or not url.strip():
            return None
        url = url.strip()
        try:
            task_id = int(record.get("id", 0))
        except (TypeError, ValueError):
            task_id = 0
        if task_id <= 0 or task_id in self.task_by_id:
            task_id = self.next_task_id
        while task_id in self.task_by_id:
            task_id += 1
        if task_id >= self.next_task_id:
            self.next_task_id = task_id + 1

        status = record.get("status")
        if status not in TASK_STATUSES:
            status = "Pending"
        if status == "Running":
            status = "Pending"

        custom_dir = record.get("custom_dir")
        custom_dir = (
            custom_dir.strip()
            if isinstance(custom_dir, str) and custom_dir.strip()
            else None
        )
        custom_name = record.get("custom_name")
        custom_name = (
            sanitize_filename(custom_name.strip(), "")
            if isinstance(custom_name, str) and custom_name.strip()
            else None
        ) or None

        progress = 0.0
        if status in ("Failed", "Cancelled"):
            try:
                progress = max(0.0, min(100.0, float(record.get("progress", 0.0))))
            except (TypeError, ValueError):
                progress = 0.0
        error = None
        result_path: Path | None = None
        page_count = 0
        size_mb = 0.0
        if status in ("Done", "Missing"):
            raw_path = record.get("result_path")
            path = Path(raw_path) if isinstance(raw_path, str) and raw_path.strip() else None
            try:
                if path is not None:
                    path = path.expanduser()
                if path is None or not path.is_file():
                    status = "Missing"
            except (OSError, ValueError, RuntimeError):
                status = "Missing"
            result_path = path
            if path is not None:
                try:
                    page_count = max(0, int(record.get("page_count", 0)))
                except (TypeError, ValueError):
                    page_count = 0
                try:
                    size_mb = max(0.0, float(record.get("size_mb", 0.0)))
                except (TypeError, ValueError):
                    size_mb = 0.0
                if status == "Done" and size_mb == 0.0:
                    try:
                        size_mb = path.stat().st_size / (1024 * 1024)
                    except OSError:
                        size_mb = 0.0
        elif status == "Failed":
            raw_error = record.get("error")
            error = (
                str(raw_error)
                if isinstance(raw_error, str) and raw_error.strip()
                else t("gui.unknown_error")
            )

        task = QueueTask(
            id=task_id,
            url=url,
            custom_dir=custom_dir,
            custom_name=custom_name,
            status=status,
            progress=progress,
            message=status if status in ("Done", "Failed", "Cancelled") else "",
            result_path=result_path,
            error=error,
            page_count=page_count,
            size_mb=size_mb,
        )
        self.add_task(task)
        return task

    def to_records(self) -> list[dict[str, Any]]:
        """Serialize tasks using the settings schema used by the GUI."""
        records: list[dict[str, Any]] = []
        for task in self.tasks:
            status = "Pending" if task.status == "Running" else task.status
            records.append(
                {
                    "id": task.id,
                    "url": task.url,
                    "custom_dir": task.custom_dir,
                    "custom_name": task.custom_name,
                    "status": status,
                    "progress": round(float(task.progress), 1)
                    if status in ("Failed", "Cancelled")
                    else 0.0,
                    "result_path": str(task.result_path)
                    if task.result_path is not None
                    else None,
                    "error": task.error if status == "Failed" else None,
                    "page_count": task.page_count if status in ("Done", "Missing") else 0,
                    "size_mb": round(task.size_mb, 2)
                    if status in ("Done", "Missing")
                    else 0.0,
                }
            )
        return records


@dataclass(frozen=True)
class BatchEvent:
    """Base class for events emitted by one batch download run."""

    run_id: int


@dataclass(frozen=True)
class ItemProgressEvent(BatchEvent):
    task_id: int
    percent: float
    message: str


@dataclass(frozen=True)
class ItemStatusEvent(BatchEvent):
    task_id: int
    message: str


@dataclass(frozen=True)
class ItemResultEvent(BatchEvent):
    task_id: int
    item: BatchDownloadItem


@dataclass(frozen=True)
class LogEvent(BatchEvent):
    message: str
    task_id: int | None = None


@dataclass(frozen=True)
class BatchProgressEvent(BatchEvent):
    overall: float
    index: int
    total: int
    message: str


@dataclass(frozen=True)
class BatchDoneEvent(BatchEvent):
    summary: BatchDownloadSummary


@dataclass(frozen=True)
class BatchCancelledEvent(BatchEvent):
    pass


@dataclass(frozen=True)
class BatchErrorEvent(BatchEvent):
    message: str
    details: str | None


@dataclass(frozen=True)
class DestinationCheckedEvent(BatchEvent):
    result: ValidatedDestinations | DestinationFailure


@dataclass(frozen=True)
class PdfOperationEvent:
    """Base class for events emitted by one asynchronous PDF operation."""

    operation_id: int
    operation: str


@dataclass(frozen=True)
class PdfOperationDoneEvent(PdfOperationEvent):
    result: Path | MergePreview | PdfSequenceResult
    context: dict[str, int | str]


@dataclass(frozen=True)
class PdfOperationErrorEvent(PdfOperationEvent):
    message: str
    details: str | None
    sources: tuple[Path, ...] = ()


BatchWorkerEvent = (
    ItemProgressEvent
    | ItemStatusEvent
    | ItemResultEvent
    | LogEvent
    | BatchProgressEvent
    | BatchDoneEvent
    | BatchCancelledEvent
    | BatchErrorEvent
    | DestinationCheckedEvent
)
PdfWorkerEvent = PdfOperationDoneEvent | PdfOperationErrorEvent
WorkerEvent = BatchWorkerEvent | PdfWorkerEvent
