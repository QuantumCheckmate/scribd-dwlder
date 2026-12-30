"""Exercise the destination worker without importing the eager Tk package."""

from __future__ import annotations

import errno
import importlib.util
import sys
from dataclasses import FrozenInstanceError
from pathlib import Path
from stat import S_IFDIR, S_IFREG
from threading import Event
from types import SimpleNamespace

import pytest

from scribd_dwlder.models import CancelledError

# The gui package initializer eagerly imports the application. Load this
# standalone module without going through that initializer in headless tests.
_MODULE_PATH = Path(__file__).resolve().parents[1] / "scribd_dwlder/gui/destination_validation.py"
_SPEC = importlib.util.spec_from_file_location("_destination_validation_headless", _MODULE_PATH)
assert _SPEC is not None and _SPEC.loader is not None
validation = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = validation
_SPEC.loader.exec_module(validation)

DestinationFailure = validation.DestinationFailure
DestinationRequest = validation.DestinationRequest
DestinationRow = validation.DestinationRow
ValidatedDestinations = validation.ValidatedDestinations
validate_destinations = validation.validate_destinations
_OPERATIONS = ("expanduser", "mkdir", "resolve", "stat")


def test_creates_and_resolves_shared_and_custom_destinations_in_submission_order(tmp_path):
    shared = tmp_path / "shared"
    custom = tmp_path / "custom" / "child"
    request = DestinationRequest(str(shared), (
        DestinationRow(23, str(custom)), DestinationRow(8), DestinationRow(11, str(custom)),
    ))

    result = validate_destinations(request, cancel=Event())

    assert result == ValidatedDestinations(str(shared.resolve()), True, (
        DestinationRow(23, str(custom.resolve())),
        DestinationRow(8),
        DestinationRow(11, str(custom.resolve())),
    ))
    assert shared.is_dir() and custom.is_dir()
    assert request.rows[0].custom_dir == str(custom)
    for record, field in ((request, "shared_folder"), (request.rows[0], "custom_dir"),
                          (result, "shared_folder")):
        with pytest.raises(FrozenInstanceError):
            setattr(record, field, "changed")


def test_unused_shared_destination_is_not_created_or_validated(tmp_path):
    shared = tmp_path / "unused-file"
    shared.write_text("preserve", encoding="utf-8")
    custom = tmp_path / "custom"
    request = DestinationRequest(str(shared), (DestinationRow(42, str(custom)),))

    assert validate_destinations(request, cancel=Event()) == ValidatedDestinations(
        str(shared), False, (DestinationRow(42, str(custom.resolve())),),
    )
    assert shared.read_text(encoding="utf-8") == "preserve"
    assert custom.is_dir()


def test_shared_failure_precedes_custom_and_keeps_original_display_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "blocked").write_text("keep", encoding="utf-8")
    untouched = tmp_path / "untouched"
    request = DestinationRequest("./blocked", (DestinationRow(1, str(untouched)), DestinationRow(2)))

    result = validate_destinations(request, cancel=Event())

    assert isinstance(result, DestinationFailure)
    assert (result.key, result.path, result.task_id) == ("gui.shared_folder_error", "./blocked", None)
    assert result.error
    assert not untouched.exists()


def test_custom_checks_stop_at_first_failure(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "blocked").write_text("keep", encoding="utf-8")
    request = DestinationRequest("shared", (
        DestinationRow(12, "first"), DestinationRow(4, "./blocked"),
        DestinationRow(6, "last"), DestinationRow(9),
    ))

    result = validate_destinations(request, cancel=Event())

    assert isinstance(result, DestinationFailure)
    assert (result.key, result.path, result.task_id) == ("gui.custom_folder_error", "./blocked", 4)
    assert (tmp_path / "shared").is_dir() and (tmp_path / "first").is_dir()
    assert not (tmp_path / "last").exists()


class _ProbePath:
    """A controllable filesystem call trace, including failed and blocked calls."""

    def __init__(self, text, trace, *, signal_after=None, fail_at=None,
                 error=None, is_directory=True, resolved=None):
        self.text = text
        self.trace = trace
        self.signal_after = signal_after
        self.fail_at = fail_at
        self.error = error
        self.is_directory = is_directory
        self.resolved = resolved

    def __str__(self):
        return self.text

    def _record(self, operation):
        self.trace.append((self.text, operation))
        if self.signal_after and self.signal_after[0] == operation:
            self.signal_after[1].set()
        if self.fail_at == operation:
            raise self.error

    def expanduser(self):
        self._record("expanduser")
        return self

    def mkdir(self, *, parents, exist_ok):
        assert parents and exist_ok
        self._record("mkdir")

    def resolve(self, *, strict):
        assert strict
        self._record("resolve")
        return self.resolved if self.resolved is not None else self

    def stat(self):
        self._record("stat")
        return SimpleNamespace(st_mode=S_IFDIR if self.is_directory else S_IFREG)


@pytest.mark.parametrize(("custom_dir", "key", "row_id"), [
    (None, "gui.shared_not_folder", None), ("./custom", "gui.custom_not_folder", 10),
])
def test_not_folder_has_distinct_key_and_original_path(monkeypatch, custom_dir, key, row_id):
    trace = []
    monkeypatch.setattr(validation, "Path", lambda path: _ProbePath(path, trace, is_directory=False))
    request = DestinationRequest("./shared", (DestinationRow(10, custom_dir),))
    path = custom_dir or request.shared_folder

    assert validate_destinations(request, cancel=Event()) == DestinationFailure(key, path, row_id)
    assert trace[-4:] == [(path, step) for step in _OPERATIONS]


@pytest.mark.parametrize(("step", "error"), [
    ("expanduser", RuntimeError("No user home")),
    ("mkdir", ValueError("Bad path")),
    ("mkdir", OSError(errno.ENOSPC, "Storage full")),
    ("resolve", RuntimeError("Symlink loop")),
    ("resolve", OSError(errno.ELOOP, "Reparse loop")),
    ("stat", PermissionError(errno.EACCES, "Denied")),
    ("stat", OSError(errno.EIO, "Storage offline")),
    ("stat", FileNotFoundError(errno.ENOENT, "Destination removed")),
])
def test_path_errors_are_returned_as_immutable_display_data(monkeypatch, step, error):
    trace = []
    monkeypatch.setattr(validation, "Path", lambda path: _ProbePath(
        path, trace, fail_at=step, error=error,
    ))
    request = DestinationRequest("~/original", (DestinationRow(5),))

    failure = validate_destinations(request, cancel=Event())

    assert failure == DestinationFailure("gui.shared_folder_error", "~/original", None, str(error))
    with pytest.raises(FrozenInstanceError):
        failure.path = "different"


def test_shared_and_custom_aliases_can_resolve_to_the_same_destination(monkeypatch):
    trace = []
    canonical = _ProbePath("canonical", trace)
    monkeypatch.setattr(validation, "Path", lambda path: _ProbePath(
        path, trace, resolved=canonical,
    ))
    request = DestinationRequest("shared-alias", (
        DestinationRow(3, "custom-alias"), DestinationRow(2), DestinationRow(1, "custom-alias"),
    ))

    assert validate_destinations(request, cancel=Event()) == ValidatedDestinations(
        "canonical", True, (DestinationRow(3, "canonical"), DestinationRow(2),
                            DestinationRow(1, "canonical")),
    )
    assert trace == [
        ("canonical" if step == "stat" else path, step)
        for path in ("shared-alias", "custom-alias", "custom-alias")
        for step in _OPERATIONS
    ]


def test_existing_directory_symlink_resolves_to_its_target(tmp_path):
    target = tmp_path / "target"
    target.mkdir()
    alias = tmp_path / "alias"
    try:
        alias.symlink_to(target, target_is_directory=True)
    except OSError as exc:
        if getattr(exc, "winerror", None) == 1314:
            pytest.skip("Windows does not grant permission to create directory symlinks")
        raise
    request = DestinationRequest(str(alias), (DestinationRow(1), DestinationRow(2, str(target))))

    assert validate_destinations(request, cancel=Event()) == ValidatedDestinations(
        str(target.resolve()), True, (DestinationRow(1), DestinationRow(2, str(target.resolve()))),
    )


def test_repeated_custom_destination_reports_later_resolved_storage_error(monkeypatch):
    trace = []
    alias = "./custom-alias"
    error = OSError(errno.EIO, "Storage disconnected")
    targets = iter((
        _ProbePath("canonical", trace),
        _ProbePath("canonical", trace, fail_at="stat", error=error),
    ))

    def make_path(path):
        resolved = next(targets) if path == alias else None
        return _ProbePath(path, trace, resolved=resolved)

    monkeypatch.setattr(validation, "Path", make_path)
    request = DestinationRequest("unused", (
        DestinationRow(10, alias), DestinationRow(4, alias), DestinationRow(99, "later"),
    ))

    assert validate_destinations(request, cancel=Event()) == DestinationFailure(
        "gui.custom_folder_error", alias, 4, str(error),
    )
    assert trace == [("unused", "expanduser")] + [
        ("canonical" if step == "stat" else alias, step) for step in _OPERATIONS
    ] * 2


def test_precancelled_request_does_not_touch_a_path(monkeypatch):
    trace = []
    monkeypatch.setattr(validation, "Path", lambda path: _ProbePath(path, trace))
    cancel = Event()
    cancel.set()
    with pytest.raises(CancelledError):
        validate_destinations(DestinationRequest("shared", (DestinationRow(5),)), cancel=cancel)
    assert trace == []


@pytest.mark.parametrize("step", _OPERATIONS)
@pytest.mark.parametrize("fails", (False, True))
def test_cancellation_after_io_prevents_following_checks_even_on_error(monkeypatch, step, fails):
    trace = []
    cancel = Event()
    monkeypatch.setattr(validation, "Path", lambda path: _ProbePath(
        path, trace, signal_after=(step, cancel), fail_at=step if fails else None,
        error=OSError("Storage unavailable"),
    ))
    request = DestinationRequest("shared", (DestinationRow(5, "custom"), DestinationRow(7)))

    with pytest.raises(CancelledError):
        validate_destinations(request, cancel=cancel)

    assert trace == [("shared", op) for op in _OPERATIONS[:_OPERATIONS.index(step) + 1]]


@pytest.mark.parametrize("step", _OPERATIONS[1:])
def test_cancellation_before_io_does_not_start_that_operation(monkeypatch, step):
    trace = []
    cancel = Event()

    class CancelOnCheck:
        def is_set(self):
            # Each completed call gets a post-check and the next call gets a
            # separate pre-check. Set cancellation on that second check.
            completed = _OPERATIONS[_OPERATIONS.index(step) - 1]
            if trace and trace[-1][1] == completed:
                self.checks += 1
                if self.checks == 2:
                    cancel.set()
            return cancel.is_set()

        def set(self):
            cancel.set()

        checks = 0

    monkeypatch.setattr(validation, "Path", lambda path: _ProbePath(path, trace))
    request = DestinationRequest("shared", (DestinationRow(5),))
    with pytest.raises(CancelledError):
        validate_destinations(request, cancel=CancelOnCheck())
    assert trace == [("shared", op) for op in _OPERATIONS[:_OPERATIONS.index(step)]]


def test_cancel_during_custom_folder_skips_remaining_rows(monkeypatch):
    cancel = Event()
    trace = []
    monkeypatch.setattr(validation, "Path", lambda path: _ProbePath(
        path, trace, signal_after=("mkdir", cancel) if path == "first" else None,
    ))
    request = DestinationRequest("unused", (DestinationRow(9, "first"), DestinationRow(7, "later")))

    with pytest.raises(CancelledError):
        validate_destinations(request, cancel=cancel)

    assert trace == [("unused", "expanduser"), ("first", "expanduser"), ("first", "mkdir")]


def test_cancellation_after_real_creation_keeps_that_folder_and_skips_later_rows(tmp_path, monkeypatch):
    cancel = Event()
    first, later = tmp_path / "first", tmp_path / "later"
    mkdir = Path.mkdir

    def mkdir_then_cancel(path, *args, **kwargs):
        mkdir(path, *args, **kwargs)
        if path == first:
            cancel.set()

    monkeypatch.setattr(Path, "mkdir", mkdir_then_cancel)
    request = DestinationRequest(str(tmp_path / "unused"), (
        DestinationRow(1, str(first)), DestinationRow(2, str(later)),
    ))

    with pytest.raises(CancelledError):
        validate_destinations(request, cancel=cancel)
    assert first.is_dir()
    assert not later.exists()
