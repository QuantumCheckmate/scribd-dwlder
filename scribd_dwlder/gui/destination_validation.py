"""Filesystem checks for an immutable snapshot of a proposed download run."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from stat import S_ISDIR
from typing import TypeVar

from scribd_dwlder.models import Cancellation, _check_cancel


@dataclass(frozen=True)
class DestinationRow:
    task_id: int
    custom_dir: str | None = None


@dataclass(frozen=True)
class DestinationRequest:
    shared_folder: str
    rows: tuple[DestinationRow, ...]


@dataclass(frozen=True)
class ValidatedDestinations:
    shared_folder: str
    shared_folder_used: bool
    rows: tuple[DestinationRow, ...]


@dataclass(frozen=True)
class DestinationFailure:
    key: str
    path: str
    task_id: int | None
    error: str | None = None


_T = TypeVar("_T")


def _step(cancel: Cancellation, operation: Callable[[], _T]) -> _T:
    _check_cancel(cancel)
    try:
        return operation()
    finally:
        _check_cancel(cancel)


def _prepare_folder(
    path_text: str, task_id: int | None, cancel: Cancellation, *, required: bool = True,
) -> str | DestinationFailure:
    scope = "shared" if task_id is None else "custom"
    try:
        path = _step(cancel, lambda: Path(path_text).expanduser())
        if required:
            _step(cancel, lambda: path.mkdir(parents=True, exist_ok=True))
            path = _step(cancel, lambda: path.resolve(strict=True))
            # Path.is_dir() can suppress storage errors. Read the mode directly
            # so an inaccessible path keeps its error details.
            if not S_ISDIR(_step(cancel, path.stat).st_mode):
                return DestinationFailure(f"gui.{scope}_not_folder", path_text, task_id)
    except (OSError, RuntimeError, ValueError) as exc:
        # Malformed paths, failed home expansion, and symlink loops can also
        # fail before pathlib reports an OS error.
        return DestinationFailure(f"gui.{scope}_folder_error", path_text, task_id, str(exc))
    return str(path)


def validate_destinations(
    request: DestinationRequest, *, cancel: Cancellation,
) -> ValidatedDestinations | DestinationFailure:
    """Prepare shared and custom folders in the controller's existing order.

    A shared destination is created and resolved only if a row uses it. Custom
    destinations are checked in request order, including repeated destinations.
    Success returns canonical paths for the destinations actually used. Failure
    returns the first localized message key with the original path and optional
    row ID and error text.

    Cancellation raises the project's CancelledError between filesystem calls.
    Filesystem calls already in progress can finish and folders already created
    remain. The caller owns applying the result and discarding stale runs.
    """
    _check_cancel(cancel)
    shared_used = any(not row.custom_dir for row in request.rows)
    shared = _prepare_folder(request.shared_folder, None, cancel, required=shared_used)
    if isinstance(shared, DestinationFailure):
        return shared

    rows = []
    for row in request.rows:
        _check_cancel(cancel)
        if not row.custom_dir:
            rows.append(row)
            continue
        custom = _prepare_folder(row.custom_dir, row.task_id, cancel)
        if isinstance(custom, DestinationFailure):
            return custom
        rows.append(DestinationRow(row.task_id, custom))
    _check_cancel(cancel)
    return ValidatedDestinations(shared, shared_used, tuple(rows))
