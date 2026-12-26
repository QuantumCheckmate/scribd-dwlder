"""Persistent GUI settings (language, theme, folder, window and queue)."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any

APP_DIR_NAME = "ScribdPDFDownloader"
SETTINGS_FILENAME = "settings.json"
MAX_SETTINGS_BYTES = 4 * 1024 * 1024


def settings_path() -> Path:
    """Return the JSON settings path.

    ``SCRIBD_CONFIG_PATH`` can override the location (useful for tests and
    portable installs).
    """
    override = os.environ.get("SCRIBD_CONFIG_PATH", "").strip()
    if override:
        return Path(override).expanduser()
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA")
        if base:
            return Path(base) / APP_DIR_NAME / SETTINGS_FILENAME
        return (
            Path.home()
            / "AppData"
            / "Roaming"
            / APP_DIR_NAME
            / SETTINGS_FILENAME
        )
    if sys.platform == "darwin":
        return (
            Path.home()
            / "Library"
            / "Application Support"
            / APP_DIR_NAME
            / SETTINGS_FILENAME
        )
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base) if base else Path.home() / ".config"
    return root / "scribd-pdf-downloader" / SETTINGS_FILENAME


class SettingsConflictError(RuntimeError):
    """The settings file changed after the caller loaded its revision."""


def _read_settings(path: Path) -> tuple[dict[str, Any], str, bool]:
    try:
        with open(path, "rb") as fh:
            raw = fh.read(MAX_SETTINGS_BYTES + 1)
            revision = hashlib.sha256(raw)
            for block in iter(lambda: fh.read(1024 * 1024), b""):
                revision.update(block)
    except OSError:
        return {}, "", False
    try:
        if len(raw) > MAX_SETTINGS_BYTES:
            return {}, revision.hexdigest(), False
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, TypeError, RecursionError):
        return {}, revision.hexdigest(), False
    return (data if isinstance(data, dict) else {}), revision.hexdigest(), True


def load_settings() -> dict[str, Any]:
    """Load saved settings, returning ``{}`` when missing or unreadable."""
    return _read_settings(settings_path())[0]


def load_settings_with_revision() -> tuple[dict[str, Any], str]:
    """Load settings and the revision used for optimistic concurrency checks."""
    data, revision, _valid = _read_settings(settings_path())
    return data, revision


@contextmanager
def _settings_lock(path: Path):
    lock_path = path.with_name(path.name + ".lock")
    with open(lock_path, "a+b") as handle:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"\0")
            handle.flush()
        handle.seek(0)
        if sys.platform.startswith("win"):
            import msvcrt

            msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            try:
                handle.seek(0)
                if sys.platform.startswith("win"):
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass


def _backup_existing_settings(path: Path) -> None:
    """Best-effort atomic backup of the last settings file."""
    if not path.is_file():
        return
    backup = path.with_name(path.name + ".bak")
    fd, temporary = tempfile.mkstemp(
        prefix=backup.name + ".", suffix=".tmp", dir=str(path.parent)
    )
    temp_path = Path(temporary)
    try:
        with open(path, "rb") as source, os.fdopen(fd, "wb") as target:
            shutil.copyfileobj(source, target)
            target.flush()
            os.fsync(target.fileno())
        os.replace(temp_path, backup)
    finally:
        try:
            temp_path.unlink()
        except OSError:
            pass


def _fsync_directory(path: Path) -> None:
    if os.name != "posix":
        return
    try:
        descriptor = os.open(path, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
    except OSError:
        # Directory fsync is not available on every supported filesystem.
        pass


def save_settings(
    data: dict[str, Any], *, expected_revision: str | None = None
) -> bool:
    """Atomically write settings, optionally rejecting a stale revision."""
    path = settings_path()
    temp_name: str | None = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with _settings_lock(path):
            if expected_revision is not None:
                _current, current_revision, valid = _read_settings(path)
                if current_revision != expected_revision or (path.exists() and not valid):
                    raise SettingsConflictError(
                        "Settings changed or are unreadable in another application instance"
                    )
            serialized = json.dumps(data, indent=2, ensure_ascii=False)
            if len(serialized.encode("utf-8")) > MAX_SETTINGS_BYTES:
                raise ValueError("Settings exceed the supported file-size limit")
            fd, temp_name = tempfile.mkstemp(
                prefix=path.name + ".",
                suffix=".tmp",
                dir=str(path.parent),
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as fh:
                    fh.write(serialized)
                    fh.flush()
                    os.fsync(fh.fileno())
                try:
                    _backup_existing_settings(path)
                except OSError:
                    pass
                os.replace(temp_name, path)
                temp_name = None
                _fsync_directory(path.parent)
            finally:
                if temp_name is not None:
                    try:
                        os.unlink(temp_name)
                    except OSError:
                        pass
            return True
    except (OSError, ValueError, TypeError):
        return False
