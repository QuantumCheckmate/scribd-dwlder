"""Coordinate debounced settings writes without invoking Tk from a worker."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from .. import settings

SettingsPayload = dict[str, Any]
FailureReason = Literal["conflict", "write", "snapshot", "too_large", "schedule", "submit", "sync"]


@dataclass(frozen=True)
class SettingsWriteRequest:
    generation: int
    payload: bytes
    expected_revision: str
    scrub_queue: bool


@dataclass(frozen=True)
class SettingsSaveFailure:
    reason: FailureReason


SettingsWriteOutcome = str | SettingsSaveFailure


def write_settings(request: SettingsWriteRequest) -> SettingsWriteOutcome:
    """Worker entry point. Return the saved revision or a noninteractive failure."""
    try:
        payload = json.loads(request.payload)
        revision = settings.settings_revision(payload)
        if settings.save_settings(
            payload, expected_revision=request.expected_revision, scrub_queue=request.scrub_queue,
        ):
            return revision
    except settings.SettingsConflictError:
        return SettingsSaveFailure("conflict")
    except Exception:
        # A failed worker must still deliver a result so exit can settle.
        return SettingsSaveFailure("write")
    return SettingsSaveFailure("write")


@dataclass(frozen=True)
class SettingsSyncCheckpoint:
    generation: int
    expected_revision: str


class SettingsAutosave:
    """Own debounce, revision and write ordering on the GUI thread.

    Use Tk's after/after_cancel (or matching adapters) for delayed scheduling.
    Cancel should tolerate an already retired timer. Submit must accept the
    request for background work or raise without accepting it.
    Marshal its result back to this thread and call complete with the original
    request. Only write_settings is intended to run on the worker thread.

    Mark edits after updating the live model. The dirty generation is retained
    until it is saved, even if capture or writing fails. The collector must
    continue to represent the current settings while a write is pending.
    """

    def __init__(
        self,
        *,
        collect: Callable[[], SettingsPayload],
        schedule: Callable[[int, Callable[[], None]], str],
        cancel: Callable[[str], None],
        submit: Callable[[SettingsWriteRequest], None],
        revision: str,
        debounce_ms: int = 350,
    ) -> None:
        self._collect = collect
        self._schedule = schedule
        self._cancel = cancel
        self._submit = submit
        self._revision = revision
        self._debounce_ms = debounce_ms
        self._generation = 0
        self._saved_generation = 0
        self._timer_token: object | None = None
        self._timer_handle: str | None = None
        self._in_flight: SettingsWriteRequest | None = None
        self._failure: SettingsSaveFailure | None = None
        self._sync_pending = False
        self._checkpoint: SettingsSyncCheckpoint | None = None
        self._closed = False

    @property
    def revision(self) -> str:
        return self._revision

    @property
    def dirty_generation(self) -> int | None:
        return self._generation if self._generation != self._saved_generation else None

    @property
    def in_flight(self) -> SettingsWriteRequest | None:
        return self._in_flight

    @property
    def failure(self) -> SettingsSaveFailure | None:
        return self._failure

    @property
    def closed(self) -> bool:
        return self._closed

    def mark_dirty(self) -> None:
        """Mark the current model changed and reset the debounce deadline."""
        if self._closed:
            return
        self._generation += 1
        if self._failure == SettingsSaveFailure("too_large"):
            # A newer snapshot can fit after edits remove records or data.
            self._failure = None
        self._cancel_timer()
        self._arm_timer()

    def retry(self) -> None:
        """Retry a non-conflict failure explicitly with a fresh snapshot."""
        if self._failure is None or self._failure.reason == "conflict":
            return
        self._failure = None
        self._arm_timer()

    def complete(self, request: SettingsWriteRequest, outcome: SettingsWriteOutcome) -> bool:
        """Accept the current completion and ignore duplicate or stale results."""
        if request is not self._in_flight:
            return False
        self._in_flight = None
        if isinstance(outcome, SettingsSaveFailure):
            self._failure = outcome
            self._cancel_timer()
        else:
            self._revision = outcome
            self._saved_generation = request.generation
            if self._timer_token is None:
                self._try_submit()
        return True

    def begin_sync(self) -> SettingsSyncCheckpoint | None:
        """Fence autosaves before the existing interactive save or privacy scrub.

        A None result means a write is still in flight. Keep pumping the GUI
        completion queue and call begin_sync again after complete. Do not run
        the synchronous save until a checkpoint is available. The caller owns
        any conflict prompt and should set its revision from the checkpoint.
        """
        if self._closed or self._checkpoint is not None:
            raise RuntimeError("The settings autosave cannot begin another synchronous save")
        self._sync_pending = True
        self._cancel_timer()
        if self._in_flight is not None:
            return None
        self._checkpoint = SettingsSyncCheckpoint(self._generation, self._revision)
        return self._checkpoint

    def cancel_sync(self) -> None:
        """Abort a pending barrier before interactive saving starts."""
        if self._checkpoint is not None:
            raise RuntimeError("Finish the active synchronous save before releasing the barrier")
        if self._sync_pending:
            self._sync_pending = False
            self._arm_timer()

    def finish_sync(
        self,
        checkpoint: SettingsSyncCheckpoint,
        *,
        revision: str | None,
        closing: bool = False,
    ) -> bool:
        """Reconcile the synchronous save. Return True once all edits are saved.

        Pass the revision from _save_settings() on success and None on failure
        or a declined overwrite. For exit, destroy Tk only on a True result.
        If a nested prompt produced a newer edit, the exit barrier remains in
        place and another begin_sync/finish_sync can flush that generation.
        """
        if checkpoint is not self._checkpoint:
            raise RuntimeError("The settings save checkpoint is no longer active")
        self._checkpoint = None
        self._sync_pending = False
        if revision is None:
            if self.dirty_generation is None:
                self._generation += 1
            if self._failure is None:
                self._failure = SettingsSaveFailure("sync")
            return False

        self._revision = revision
        self._saved_generation = checkpoint.generation
        self._failure = None
        clean = self.dirty_generation is None
        if closing:
            self._closed = clean
            self._sync_pending = not clean
        else:
            self._arm_timer()
        return clean

    def _can_save(self) -> bool:
        return (
            self.dirty_generation is not None and self._failure is None
            and not self._sync_pending and not self._closed
        )

    def _cancel_timer(self) -> None:
        handle = self._timer_handle
        self._timer_token = self._timer_handle = None
        if handle is not None:
            self._cancel(handle)

    def _arm_timer(self) -> None:
        if not self._can_save() or self._timer_token is not None:
            return
        token = object()
        self._timer_token = token
        try:
            self._timer_handle = self._schedule(self._debounce_ms, lambda: self._timer_expired(token))
        except Exception:
            self._timer_token = None
            self._failure = SettingsSaveFailure("schedule")

    def _timer_expired(self, token: object) -> None:
        if token is self._timer_token:
            self._timer_token = self._timer_handle = None
            self._try_submit()

    def _try_submit(self) -> None:
        if not self._can_save() or self._in_flight is not None:
            return
        generation = self._generation
        try:
            payload = self._collect()
            preferences = payload.get("preferences")
            scrub = isinstance(preferences, dict) and preferences.get("remember_queue") is False
            if scrub:
                # Keep even an inconsistent collector from writing queue data
                # to the primary file while the store scrubs the backup.
                payload = {**payload, "queue": [], "next_task_id": 1}
            data = json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False).encode("utf-8")
        except Exception:
            self._failure = SettingsSaveFailure("snapshot")
            return
        if len(data) > settings.MAX_SETTINGS_BYTES:
            self._failure = SettingsSaveFailure("too_large")
            return

        request = SettingsWriteRequest(generation, data, self._revision, scrub)
        self._in_flight = request
        try:
            self._submit(request)
        except Exception:
            self._in_flight = None
            self._failure = SettingsSaveFailure("submit")
