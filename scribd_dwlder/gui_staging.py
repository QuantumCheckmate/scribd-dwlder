"""Display-independent preparation of a next batch in the canonical GUI queue."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from .gui_state import QueueState, QueueTask
from .models import DownloadError
from .parsing import normalize_scribd_url, review_links

PendingFields = tuple[str, str | None, str | None]


@dataclass(frozen=True)
class StagingResult:
    added: tuple[QueueTask, ...]
    duplicates: int
    rejected: tuple[str, ...]


class QueueStaging:
    """Track the active group and one-shot next-start consent on the UI thread.

    The queue owns all rows. Staging marks and consent are session-only. Call
    the lifecycle methods at the same run boundaries as the controller's
    run ID and task IDs. Worker inputs still need their usual independent snapshot.
    """

    def __init__(self, queue: QueueState) -> None:
        self.queue = queue
        self._run_id: int | None = None
        self._locked_ids: frozenset[int] = frozenset()
        self._staged: dict[int, QueueTask] = {}
        self._manual_only: set[int] = set()
        self._auto_start = False
        self._next_run_id: int | None = None
        self._next_rows: dict[int, QueueTask] = {}

    @property
    def locked_ids(self) -> frozenset[int]:
        """All rows assigned to the active run, regardless of their current status."""
        return self._locked_ids

    def is_staged(self, task_id: int) -> bool:
        row = self._staged.get(task_id)
        return row is not None and self.queue.task_by_id.get(task_id) is row

    @property
    def staged_ids(self) -> frozenset[int]:
        return frozenset(task_id for task_id in self._staged if self.is_staged(task_id))

    @property
    def auto_start_enabled(self) -> bool:
        """Whether the user opted in for the currently active run."""
        return self._auto_start

    @property
    def pending_auto_start_run_id(self) -> int | None:
        """The finished run whose consent is waiting to be consumed, if any."""
        return self._next_run_id

    def editable_pending(self, task_ids: Iterable[int]) -> tuple[QueueTask, ...]:
        """Return selected Pending rows outside the active run in queue order."""
        ids = set(task_ids).difference(self._locked_ids)
        return tuple(row for row in self.queue.tasks if row.id in ids and row.status == "Pending")

    def begin_run(self, run_id: int, run_task_ids: Iterable[int]) -> None:
        """Freeze membership after the caller validates and snapshots the worker inputs."""
        if self._run_id is not None:
            raise RuntimeError("A download run is already active")
        locked = frozenset(run_task_ids)
        if not locked or not locked.issubset(self.queue.task_by_id):
            raise ValueError("The run must reference existing queue rows")
        self._clear_next_start()
        self._run_id = run_id
        self._locked_ids = locked
        self._auto_start = False

    def append_text(self, text: str, *, allow_bare_ids: bool = True) -> StagingResult:
        """Apply pasted or loaded text using the existing draft parsing rules."""
        review = review_links(text, self.queue.document_ids(), allow_bare_ids=allow_bare_ids)
        rows = tuple(self._add(url, None, None) for url in review.links)
        return StagingResult(rows, review.duplicates, tuple(review.rejected))

    def add_reviewed_url(self, url: str) -> QueueTask:
        """Add a link from a fresh draft review on the same UI thread."""
        return self._add(url, None, None)

    def append_entries(self, entries: Iterable[PendingFields]) -> StagingResult:
        """Apply confirmed import fields and recheck IDs against the current queue.

        The caller owns filename validation and consent for imported directories.
        URLs are normalized here. The first new occurrence of a document wins.
        Transferred rows always need a manual start, including when staged.
        """
        seen = self.queue.document_ids()
        rows: list[QueueTask] = []
        duplicates = 0
        rejected: list[str] = []
        for value, custom_dir, custom_name in entries:
            try:
                url, document_id = normalize_scribd_url(value)
            except DownloadError:
                rejected.append(value)
                continue
            if document_id in seen:
                duplicates += 1
                continue
            seen.add(document_id)
            row = self._add(url, custom_dir, custom_name)
            if self._run_id is not None:
                self._manual_only.add(row.id)
            rows.append(row)
        return StagingResult(tuple(rows), duplicates, tuple(rejected))

    def _add(self, url: str, custom_dir: str | None, custom_name: str | None) -> QueueTask:
        row = self.queue.add(url, custom_dir, custom_name)
        if self._run_id is not None:
            self._staged[row.id] = row
        return row

    def set_auto_start(self, run_id: int, enabled: bool) -> bool:
        """Set explicit consent for this active run. Ignore stale UI callbacks."""
        if run_id != self._run_id:
            return False
        self._auto_start = enabled
        return True

    def discard_auto_start(self, run_id: int) -> None:
        """Revoke consent on cancellation, close or a failed follow-up operation."""
        if run_id == self._run_id:
            self._auto_start = False
        if run_id == self._next_run_id:
            self._clear_next_start()

    def finish_run(
        self, run_id: int, *, completed: bool, paused: bool = False, closing: bool = False,
    ) -> bool:
        """Clear active marks and retain consent only after a clean, unpaused finish.

        Pass completed=False for cancellations (including partial cancellation)
        and failures. Pass closing=True while close confirmation is in progress.
        Give completion actions first chance to run before taking a next start.
        """
        if run_id != self._run_id:
            return False
        if self._auto_start and completed and not (paused or closing):
            self._next_rows = {
                row.id: row for row in self._pending_rows(self._staged)
                if row.id not in self._manual_only
            }
            if self._next_rows:
                self._next_run_id = run_id
        self._run_id = None
        self._locked_ids = frozenset()
        self._staged.clear()
        self._manual_only.clear()
        self._auto_start = False
        return True

    def take_auto_start(
        self, run_id: int, *, output_pending: bool = False, blocked: bool = False,
    ) -> tuple[QueueTask, ...]:
        """Consume consent once and return the currently eligible rows in queue order.

        Pending output defers consumption. A blocker such as shutdown takes
        precedence and revokes consent. Include output reviews and queued PDF
        work in output_pending. Recheck these conditions when the output ends.
        """
        if run_id != self._next_run_id:
            return ()
        if blocked:
            self._clear_next_start()
            return ()
        if output_pending:
            return ()
        rows = self._pending_rows(self._next_rows)
        self._clear_next_start()
        return rows

    def _pending_rows(self, candidates: dict[int, QueueTask]) -> tuple[QueueTask, ...]:
        return tuple(
            row for row in self.queue.tasks if candidates.get(row.id) is row and row.status == "Pending"
        )

    def _clear_next_start(self) -> None:
        self._next_run_id = None
        self._next_rows.clear()
