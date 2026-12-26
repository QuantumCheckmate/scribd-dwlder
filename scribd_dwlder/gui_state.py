"""Display-independent state and worker events for the Tkinter GUI."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Iterable

if TYPE_CHECKING:
    from .core import BatchDownloadSummary


TASK_STATUSES = ("Pending", "Running", "Done", "Failed", "Cancelled")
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
                    "page_count": task.page_count if status == "Done" else 0,
                    "size_mb": round(task.size_mb, 2)
                    if status == "Done"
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
class LogEvent(BatchEvent):
    message: str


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
class PdfOperationEvent:
    """Base class for events emitted by one asynchronous PDF operation."""

    operation_id: int
    operation: str


@dataclass(frozen=True)
class PdfOperationDoneEvent(PdfOperationEvent):
    result: Path
    context: dict[str, Any]


@dataclass(frozen=True)
class PdfOperationErrorEvent(PdfOperationEvent):
    message: str
    details: str | None


BatchWorkerEvent = (
    ItemProgressEvent
    | ItemStatusEvent
    | LogEvent
    | BatchProgressEvent
    | BatchDoneEvent
    | BatchCancelledEvent
    | BatchErrorEvent
)
PdfWorkerEvent = PdfOperationDoneEvent | PdfOperationErrorEvent
WorkerEvent = BatchWorkerEvent | PdfWorkerEvent
