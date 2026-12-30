from __future__ import annotations

import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from threading import Event

import pytest

from scribd_dwlder import settings
from scribd_dwlder.gui.settings_autosave import (
    SettingsAutosave,
    SettingsSaveFailure,
    SettingsWriteRequest,
    write_settings,
)


class Scheduler:
    def __init__(self) -> None:
        self.pending: dict[str, Callable[[], None]] = {}
        self.delays: list[int] = []

    def schedule(self, delay: int, callback: Callable[[], None]) -> str:
        self.delays.append(delay)
        handle = str(len(self.delays))
        self.pending[handle] = callback
        return handle

    def cancel(self, handle: str) -> None:
        self.pending.pop(handle)

    def fire(self) -> None:
        (handle,) = tuple(self.pending)
        self.pending.pop(handle)()


class Harness:
    def __init__(self, revision: str = "before") -> None:
        self.payload = {"queue": [{"url": "first"}], "preferences": {"remember_queue": True}}
        self.captures = 0
        self.requests: list[SettingsWriteRequest] = []
        self.scheduler = Scheduler()
        self.coordinator = self.build(revision)

    def build(self, revision, *, collect=None, submit=None) -> SettingsAutosave:
        return SettingsAutosave(
            collect=collect or self.collect, submit=submit or self.requests.append,
            schedule=self.scheduler.schedule, cancel=self.scheduler.cancel,
            revision=revision, debounce_ms=75,
        )

    def collect(self) -> dict:
        self.captures += 1
        return self.payload


def test_debounce_captures_latest_generation_and_freezes_nested_data() -> None:
    app = Harness()
    coordinator = app.coordinator
    coordinator.mark_dirty()
    stale = app.scheduler.pending["1"]
    app.payload["queue"].append({"url": "second"})
    coordinator.mark_dirty()

    stale()
    assert app.captures == 0
    assert app.scheduler.delays == [75, 75]
    assert coordinator.dirty_generation == 2
    app.scheduler.fire()
    (request,) = app.requests
    assert (request.generation, request.expected_revision, request.scrub_queue) == (2, "before", False)
    app.payload["queue"][0]["url"] = "edited later"
    assert json.loads(request.payload)["queue"] == [{"url": "first"}, {"url": "second"}]
    with pytest.raises(FrozenInstanceError):
        setattr(request, "generation", 3)  # noqa: B010
    assert not coordinator.complete(replace(request), "stale")
    assert coordinator.complete(request, "saved")
    assert coordinator.revision == "saved"
    assert coordinator.dirty_generation is None
    assert coordinator.in_flight is None
    assert not app.scheduler.pending


@pytest.mark.parametrize("timer_already_expired", (False, True))
def test_success_serializes_writes_and_replays_only_latest_generation(timer_already_expired) -> None:
    app = Harness()
    coordinator = app.coordinator
    coordinator.mark_dirty()
    app.scheduler.fire()
    (first,) = app.requests

    app.payload["queue"].append({"url": "second"})
    coordinator.mark_dirty()
    app.payload["queue"].append({"url": "third"})
    coordinator.mark_dirty()
    if timer_already_expired:
        app.scheduler.fire()
    assert app.captures == 1
    assert coordinator.in_flight is first
    assert coordinator.complete(first, "after-first")
    if not timer_already_expired:
        assert app.requests == [first]
        app.scheduler.fire()

    assert app.captures == 2
    assert len(app.requests) == 2
    latest = app.requests[-1]
    assert latest.generation == 3
    assert latest.expected_revision == "after-first"
    assert json.loads(latest.payload)["queue"][-1] == {"url": "third"}
    assert not coordinator.complete(first, "old duplicate")
    assert coordinator.in_flight is latest
    assert coordinator.complete(latest, "after-third")
    assert coordinator.dirty_generation is None
    assert coordinator.revision == "after-third"


@pytest.mark.parametrize("failure", (SettingsSaveFailure("conflict"), SettingsSaveFailure("write")))
def test_failure_preserves_latest_dirty_generation_and_last_revision(failure) -> None:
    app = Harness()
    coordinator = app.coordinator
    coordinator.mark_dirty()
    app.scheduler.fire()
    coordinator.mark_dirty()
    assert coordinator.complete(app.requests[0], failure)
    assert coordinator.failure == failure
    assert coordinator.revision == "before"
    assert coordinator.dirty_generation == 2
    assert not app.scheduler.pending
    app.payload["queue"].append({"url": "newest"})
    coordinator.mark_dirty()
    assert coordinator.dirty_generation == 3
    assert not app.scheduler.pending

    coordinator.retry()
    if failure.reason == "conflict":
        assert not app.scheduler.pending
        checkpoint = coordinator.begin_sync()
        assert checkpoint is not None
        assert (checkpoint.generation, checkpoint.expected_revision) == (3, "before")
        assert not coordinator.finish_sync(checkpoint, revision=None)
        assert coordinator.failure == failure
        assert coordinator.dirty_generation == 3
    else:
        app.scheduler.fire()
        assert json.loads(app.requests[-1].payload)["queue"][-1] == {"url": "newest"}
        assert coordinator.complete(app.requests[-1], "after-retry")
        assert coordinator.dirty_generation is None


def test_exit_waits_for_write_and_flushes_latest_via_sync_save() -> None:
    app = Harness()
    coordinator = app.coordinator
    coordinator.mark_dirty()
    app.scheduler.fire()
    coordinator.mark_dirty()
    pending = next(iter(app.scheduler.pending.values()))
    assert coordinator.begin_sync() is None
    assert not app.scheduler.pending
    pending()
    assert coordinator.complete(app.requests[0], "background")
    assert len(app.requests) == 1
    checkpoint = coordinator.begin_sync()
    assert checkpoint is not None
    assert checkpoint.expected_revision == "background"
    assert checkpoint.generation == 2
    assert coordinator.finish_sync(checkpoint, revision="exit save", closing=True)
    assert coordinator.closed
    coordinator.mark_dirty()
    coordinator.retry()
    assert not app.scheduler.pending
    assert coordinator.dirty_generation is None
    with pytest.raises(RuntimeError):
        coordinator.begin_sync()


def test_exit_flushes_edit_from_nested_prompt_before_closing() -> None:
    app = Harness()
    coordinator = app.coordinator
    checkpoint = coordinator.begin_sync()
    assert checkpoint is not None
    coordinator.mark_dirty()
    assert not coordinator.finish_sync(checkpoint, revision="interactive", closing=True)
    assert not coordinator.closed
    assert not app.scheduler.pending
    assert coordinator.dirty_generation == 1
    next_checkpoint = coordinator.begin_sync()
    assert next_checkpoint is not None
    assert next_checkpoint.expected_revision == "interactive"
    with pytest.raises(RuntimeError):
        coordinator.finish_sync(checkpoint, revision="stale")
    assert coordinator.finish_sync(next_checkpoint, revision="updated", closing=True)


def test_failed_clean_sync_save_remains_dirty_and_can_be_retried() -> None:
    app = Harness()
    coordinator = app.coordinator
    checkpoint = coordinator.begin_sync()
    assert checkpoint is not None
    assert not coordinator.finish_sync(checkpoint, revision=None, closing=True)
    assert coordinator.failure == SettingsSaveFailure("sync")
    assert coordinator.dirty_generation == 1
    assert not coordinator.closed
    assert not app.scheduler.pending
    second = coordinator.begin_sync()
    assert second is not None
    assert coordinator.finish_sync(second, revision="retried")
    assert coordinator.failure is None
    assert coordinator.revision == "retried"


def test_manual_save_schedules_edits_that_arrive_during_save() -> None:
    app = Harness()
    coordinator = app.coordinator
    coordinator.cancel_sync()
    checkpoint = coordinator.begin_sync()
    assert checkpoint is not None
    app.payload["queue"].append({"url": "nested edit"})
    coordinator.mark_dirty()
    assert not app.scheduler.pending
    assert not coordinator.finish_sync(checkpoint, revision="manual save")
    app.scheduler.fire()
    (request,) = app.requests
    assert request.expected_revision == "manual save"
    assert json.loads(request.payload)["queue"][-1] == {"url": "nested edit"}


def test_cancel_pending_barrier_resumes_scheduling() -> None:
    app = Harness()
    coordinator = app.coordinator
    coordinator.mark_dirty()
    app.scheduler.fire()
    coordinator.mark_dirty()
    assert coordinator.begin_sync() is None
    coordinator.cancel_sync()
    assert coordinator.complete(app.requests[0], "first passed")
    app.scheduler.fire()
    assert app.requests[-1].expected_revision == "first passed"
    assert coordinator.complete(app.requests[-1], "second passed")
    checkpoint = coordinator.begin_sync()
    assert checkpoint is not None
    with pytest.raises(RuntimeError):
        coordinator.cancel_sync()
    with pytest.raises(RuntimeError):
        coordinator.begin_sync()
    assert coordinator.finish_sync(checkpoint, revision="confirmed")


def test_snapshot_and_submit_failures_leave_edit_available_for_sync() -> None:
    app = Harness()

    def bad_collect() -> dict:
        raise RuntimeError("collector failed")

    def bad_submit(_request: SettingsWriteRequest) -> None:
        raise RuntimeError("submission failed")

    cases = [
        (app.build("old", collect=bad_collect), SettingsSaveFailure("snapshot")),
        (app.build("old", collect=lambda: {"number": float("nan")}), SettingsSaveFailure("snapshot")),
        (app.build("old", submit=bad_submit), SettingsSaveFailure("submit")),
    ]
    for coordinator, failure in cases:
        coordinator.mark_dirty()
        app.scheduler.fire()
        assert coordinator.failure == failure
        assert coordinator.in_flight is None
        assert coordinator.dirty_generation == 1
        checkpoint = coordinator.begin_sync()
        assert checkpoint is not None
        assert coordinator.finish_sync(checkpoint, revision="manual")
    assert not app.requests


def test_oversized_payload_never_reaches_worker(monkeypatch) -> None:
    app = Harness()
    monkeypatch.setattr(settings, "MAX_SETTINGS_BYTES", 15)
    app.coordinator.mark_dirty()
    app.scheduler.fire()
    assert not app.requests
    assert app.coordinator.failure == SettingsSaveFailure("too_large")
    assert app.coordinator.dirty_generation == 1


def test_smaller_generation_recovers_from_oversized_snapshot(monkeypatch) -> None:
    app = Harness()
    app.payload = {"queue": ["large" * 40]}
    monkeypatch.setattr(settings, "MAX_SETTINGS_BYTES", 100)
    app.coordinator.mark_dirty()
    app.scheduler.fire()
    assert app.coordinator.failure == SettingsSaveFailure("too_large")

    app.payload = {"queue": []}
    app.coordinator.mark_dirty()
    app.scheduler.fire()

    request, = app.requests
    assert request.expected_revision == "before"
    assert json.loads(request.payload) == app.payload


def test_scheduler_failure_does_not_leave_a_phantom_timer() -> None:
    app = Harness()
    rejected = []

    def schedule(delay, callback):
        if not rejected:
            rejected.append(callback)
            raise RuntimeError("could not schedule")
        return app.scheduler.schedule(delay, callback)

    coordinator = SettingsAutosave(
        collect=app.collect, schedule=schedule, cancel=app.scheduler.cancel,
        submit=app.requests.append, revision="old",
    )
    coordinator.mark_dirty()
    assert coordinator.failure == SettingsSaveFailure("schedule")
    assert coordinator.dirty_generation == 1
    coordinator.retry()
    rejected[0]()
    assert not app.requests
    app.scheduler.fire()
    assert len(app.requests) == 1


@pytest.fixture
def settings_file(tmp_path, monkeypatch) -> Path:
    path = tmp_path / "settings.json"
    monkeypatch.setenv("SCRIBD_CONFIG_PATH", str(path))
    return path


def test_two_instances_conflict_without_overwriting_and_prompt_can_reconcile(settings_file) -> None:
    saving = Harness(revision="")
    other = Harness(revision="")
    other.payload["queue"].append({"url": "other"})
    for app in (saving, other):
        app.coordinator.mark_dirty()
        app.scheduler.fire()

    (first,) = saving.requests
    (second,) = other.requests
    assert saving.coordinator.complete(first, write_settings(first))
    assert other.coordinator.complete(second, write_settings(second))
    assert other.coordinator.failure == SettingsSaveFailure("conflict")
    assert json.loads(settings_file.read_bytes()) == saving.payload

    checkpoint = other.coordinator.begin_sync()
    assert checkpoint is not None
    assert checkpoint.expected_revision == ""
    # Simulate the user accepting the current interactive overwrite prompt.
    assert settings.save_settings(other.payload)
    assert other.coordinator.finish_sync(checkpoint, revision=settings.settings_revision(other.payload))
    payload, revision = settings.load_settings_with_revision()
    assert payload == other.payload
    assert revision == other.coordinator.revision


def test_injected_failed_replace_keeps_previous_settings_and_latest_edit(settings_file, monkeypatch) -> None:
    assert settings.save_settings({"queue": ["previous"]})
    previous = settings_file.read_bytes()
    _, revision = settings.load_settings_with_revision()
    app = Harness(revision=revision)
    app.coordinator.mark_dirty()
    app.scheduler.fire()
    replace_path = settings.os.replace

    def fail_primary_file(source, target):
        if target == settings_file:
            raise OSError("interrupted before publication")
        return replace_path(source, target)

    app.coordinator.mark_dirty()
    with monkeypatch.context() as isolated:
        isolated.setattr(settings.os, "replace", fail_primary_file)
        (request,) = app.requests
        assert app.coordinator.complete(request, write_settings(request))
    assert app.coordinator.failure == SettingsSaveFailure("write")
    assert app.coordinator.dirty_generation == 2
    assert app.coordinator.revision == revision
    assert settings_file.read_bytes() == previous
    assert list(settings_file.parent.glob("*.tmp")) == []


def test_history_scrub_fences_in_flight_write_and_removes_queue_from_backup(settings_file) -> None:
    app = Harness(revision="")
    coordinator = app.coordinator
    coordinator.mark_dirty()
    app.scheduler.fire()
    (old_write,) = app.requests
    started, release = Event(), Event()

    def run_old_write() -> str | SettingsSaveFailure:
        started.set()
        assert release.wait(5)
        return write_settings(old_write)

    with ThreadPoolExecutor(1) as worker:
        completion = worker.submit(run_old_write)
        try:
            assert started.wait(5)
            coordinator.mark_dirty()
            assert coordinator.begin_sync() is None
        finally:
            release.set()
        # Even after the worker returns, Tk must accept completion first.
        outcome = completion.result(timeout=5)
        assert coordinator.begin_sync() is None
        assert coordinator.complete(old_write, outcome)
    assert json.loads(settings_file.read_bytes())["queue"]
    checkpoint = coordinator.begin_sync()
    assert checkpoint is not None
    private = {"queue": [], "next_task_id": 1, "preferences": {"remember_queue": False}}
    assert settings.save_settings(private, expected_revision=checkpoint.expected_revision, scrub_queue=True)
    assert coordinator.finish_sync(checkpoint, revision=settings.settings_revision(private))
    assert not coordinator.complete(old_write, "stale old result")
    assert len(app.requests) == 1
    assert json.loads(settings_file.read_bytes()) == private
    backup = json.loads(settings_file.with_suffix(".json.bak").read_bytes())
    assert "queue" not in backup and "next_task_id" not in backup


def test_retention_off_background_snapshot_scrubs_both_files(settings_file) -> None:
    existing = {"queue": [{"url": "old secret"}], "next_task_id": 98}
    assert settings.save_settings(existing)
    app = Harness(revision=settings.settings_revision(existing))
    app.payload["preferences"]["remember_queue"] = False
    app.payload["next_task_id"] = 25
    app.coordinator.mark_dirty()
    app.scheduler.fire()
    (request,) = app.requests
    assert request.scrub_queue
    assert app.payload["queue"] and app.payload["next_task_id"] == 25
    assert app.coordinator.complete(request, write_settings(request))
    assert app.coordinator.failure is None
    primary = json.loads(settings_file.read_bytes())
    assert primary["queue"] == [] and primary["next_task_id"] == 1
    assert "queue" not in json.loads(settings_file.with_suffix(".json.bak").read_bytes())


def test_worker_reports_exception_without_leaking_exception_text(monkeypatch) -> None:
    def broken_save(*_args, **_kwargs):
        raise RuntimeError("private local path")

    monkeypatch.setattr(settings, "save_settings", broken_save)
    request = SettingsWriteRequest(1, b"{}", "", False)
    assert write_settings(request) == SettingsSaveFailure("write")
