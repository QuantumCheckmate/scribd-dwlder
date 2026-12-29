"""Tests for persistent settings."""

import json
import os
import subprocess
import sys
import time
from io import BytesIO
from pathlib import Path

import pytest

from scribd_dwlder import settings


@pytest.fixture
def config_path(tmp_path, monkeypatch):
    path = tmp_path / "nested" / "settings.json"
    monkeypatch.setenv("SCRIBD_CONFIG_PATH", str(path))
    return path


def test_override_path_is_trimmed(tmp_path, monkeypatch):
    path = tmp_path / "custom.json"
    monkeypatch.setenv("SCRIBD_CONFIG_PATH", f"  {path}  ")
    assert settings.settings_path() == path


def test_load_returns_defaults_for_missing_file(config_path):
    assert settings.load_settings() == {}


def test_completion_preferences_migrate_and_validate():
    preferences = settings.CompletionPreferences
    assert preferences.from_settings({}) == preferences()
    assert preferences.from_settings({"notify_finished": True, "open_when_finished": True}) == (
        preferences(sound=True, flash=True, open_folder=True)
    )
    assert preferences.from_settings({"notify_finished": "false", "preferences": []}) == preferences()
    assert preferences.from_settings({
        "notify_finished": True, "open_when_finished": 1,
        "preferences": {"sound": False, "flash": "false", "clipboard": False,
                        "summary": [], "remember_queue": 0},
    }) == preferences(flash=True, clipboard=False)


def test_scrub_queue_from_current_settings_and_previous_copy(config_path):
    assert settings.save_settings({"queue": ["old link"], "next_task_id": 99, "theme": "light"})
    assert settings.save_settings({"queue": [], "theme": "dark"}, scrub_queue=True)
    backup = config_path.with_name(config_path.name + ".bak")
    assert json.loads(backup.read_text(encoding="utf-8")) == {"theme": "light"}
    assert settings.load_settings() == {"queue": [], "theme": "dark"}
    config_path.unlink()
    backup.write_text('{"queue": ["older link"], "theme": "dark"}', encoding="utf-8")
    assert settings.save_settings({"queue": []}, scrub_queue=True)
    assert json.loads(backup.read_text(encoding="utf-8")) == {"theme": "dark"}


@pytest.mark.parametrize("contents", ["not json", "[]", "null", '"text"', "42"])
def test_load_returns_defaults_for_invalid_or_non_object_json(config_path, contents):
    config_path.parent.mkdir(parents=True)
    config_path.write_text(contents, encoding="utf-8")
    assert settings.load_settings() == {}


def test_load_returns_defaults_for_deep_or_oversized_json(config_path):
    config_path.parent.mkdir(parents=True)
    config_path.write_text("[" * 2000 + "]" * 2000, encoding="utf-8")
    assert settings.load_settings() == {}

    config_path.write_bytes(b" " * (settings.MAX_SETTINGS_BYTES + 1))
    assert settings.load_settings() == {}


def test_load_returns_defaults_when_file_cannot_be_read(config_path, monkeypatch):
    def fail_open(*args, **kwargs):
        raise OSError("unreadable")

    monkeypatch.setattr("builtins.open", fail_open)
    assert settings.load_settings() == {}


def test_oversized_settings_read_stops_at_the_limit(config_path, monkeypatch):
    reads = []

    class TrackingFile(BytesIO):
        def read(self, amount=-1):
            reads.append(amount)
            return super().read(amount)

    monkeypatch.setattr(settings, "MAX_SETTINGS_BYTES", 16)
    monkeypatch.setattr("builtins.open", lambda *_: TrackingFile(b"x" * 100))
    assert settings.load_settings() == {}
    assert reads == [17]

def test_save_creates_parents_and_round_trips_unicode(config_path):
    data = {"language": "ro", "title": "Carte și manual", "queue": [1, 2]}
    assert settings.save_settings(data) is True
    assert settings.load_settings() == data
    assert "Carte și manual" in config_path.read_text(encoding="utf-8")
    assert json.loads(config_path.read_text(encoding="utf-8")) == data


def test_save_atomically_replaces_existing_file(config_path, monkeypatch):
    config_path.parent.mkdir(parents=True)
    config_path.write_text('{"old": true}', encoding="utf-8")
    real_replace = settings.os.replace
    observed = {}

    def recording_replace(source, destination):
        temporary = Path(source)
        if Path(destination) == config_path:
            observed["temporary"] = temporary
            observed["json"] = json.loads(temporary.read_text(encoding="utf-8"))
            assert temporary.parent == config_path.parent
            assert temporary != config_path
        real_replace(source, destination)

    monkeypatch.setattr(settings.os, "replace", recording_replace)
    data = {"new": "value"}
    assert settings.save_settings(data) is True
    assert observed["json"] == data
    assert not observed["temporary"].exists()
    assert list(config_path.parent.glob("*.tmp")) == []
    assert json.loads(config_path.read_text(encoding="utf-8")) == data


def test_stale_revision_is_rejected_without_overwriting_newer_settings(config_path):
    _loaded, revision = settings.load_settings_with_revision()
    assert settings.save_settings({"instance": "first"}) is True
    with pytest.raises(settings.SettingsConflictError):
        settings.save_settings(
            {"instance": "stale"}, expected_revision=revision
        )
    assert settings.load_settings() == {"instance": "first"}

    _current, current_revision = settings.load_settings_with_revision()
    assert settings.save_settings(
        {"instance": "second"}, expected_revision=current_revision
    ) is True
    assert settings.load_settings() == {"instance": "second"}


def test_simultaneous_processes_cannot_both_commit_one_settings_revision(config_path):
    assert settings.save_settings({"instance": "original"})
    script = """
import os
import time
from pathlib import Path
from scribd_dwlder import settings

name = os.environ['SCRIBD_TEST_WRITER']
folder = settings.settings_path().parent
_, revision = settings.load_settings_with_revision()
(folder / (name + '.ready')).touch()
deadline = time.monotonic() + 15
while not (folder / 'start').exists():
    if time.monotonic() > deadline:
        raise RuntimeError('Timed out waiting for the other settings writer')
    time.sleep(0.01)
try:
    assert settings.save_settings({'instance': name}, expected_revision=revision)
except settings.SettingsConflictError:
    print('conflict')
else:
    print('saved')
"""
    children = {}
    try:
        for name in ("first", "second"):
            children[name] = subprocess.Popen(
                [sys.executable, "-c", script], text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                env={**os.environ, "SCRIBD_TEST_WRITER": name},
            )
        deadline = time.monotonic() + 15
        while not all((config_path.parent / f"{name}.ready").exists() for name in children):
            assert not any(child.poll() is not None for child in children.values())
            assert time.monotonic() < deadline
            time.sleep(0.01)
        (config_path.parent / "start").touch()
        outcomes = {}
        for name, child in children.items():
            stdout, stderr = child.communicate(timeout=20)
            assert child.returncode == 0, stderr
            outcomes[name] = stdout.strip()
        assert sorted(outcomes.values()) == ["conflict", "saved"]
        assert outcomes[settings.load_settings()["instance"]] == "saved"
        backup = config_path.with_suffix(".json.bak")
        assert json.loads(backup.read_bytes()) == {"instance": "original"}
        assert not list(config_path.parent.glob("*.tmp"))
    finally:
        for child in children.values():
            if child.poll() is None:
                child.kill()
            child.communicate(timeout=10)


def test_oversized_write_is_rejected_without_replacing_existing_file(config_path):
    config_path.parent.mkdir(parents=True)
    config_path.write_text('{"old": true}', encoding="utf-8")
    assert settings.save_settings({"queue": "x" * settings.MAX_SETTINGS_BYTES}) is False
    assert config_path.read_text(encoding="utf-8") == '{"old": true}'


def test_unreadable_existing_file_is_not_silently_replaced_by_defaults(config_path):
    config_path.parent.mkdir(parents=True)
    original = b" " * (settings.MAX_SETTINGS_BYTES + 1)
    config_path.write_bytes(original)
    loaded, revision = settings.load_settings_with_revision()
    assert loaded == {}
    with pytest.raises(settings.SettingsConflictError):
        settings.save_settings({"queue": []}, expected_revision=revision)
    assert config_path.read_bytes() == original


def test_save_preserves_previous_file_as_atomic_backup(config_path):
    config_path.parent.mkdir(parents=True)
    config_path.write_text('{"old": true}', encoding="utf-8")
    assert settings.save_settings({"new": True}) is True
    backup = config_path.with_name(config_path.name + ".bak")
    assert json.loads(backup.read_text(encoding="utf-8")) == {"old": True}
    assert list(config_path.parent.glob("*.tmp")) == []


def test_directory_sync_is_best_effort(tmp_path, monkeypatch):
    monkeypatch.setattr(settings.os, "name", "posix")
    monkeypatch.setattr(settings.os, "open", lambda *_args: 123)
    monkeypatch.setattr(settings.os, "fsync", lambda _fd: None)
    close = []
    monkeypatch.setattr(settings.os, "close", close.append)
    settings._fsync_directory(tmp_path)
    assert close == [123]

    monkeypatch.setattr(settings.os, "open", lambda *_args: (_ for _ in ()).throw(OSError()))
    settings._fsync_directory(tmp_path)


def test_failed_replace_preserves_old_file_and_removes_temporary_file(
    config_path, monkeypatch
):
    config_path.parent.mkdir(parents=True)
    original = '{"old": true}\n'
    config_path.write_text(original, encoding="utf-8")

    def fail_replace(_source, _destination):
        raise OSError("replacement failed")

    monkeypatch.setattr(settings.os, "replace", fail_replace)
    assert settings.save_settings({"new": True}) is False
    assert config_path.read_text(encoding="utf-8") == original
    assert list(config_path.parent.glob("*.tmp")) == []


def test_serialization_failure_leaves_no_complete_or_temporary_file(config_path):
    assert settings.save_settings({"not_json": {1, 2}}) is False
    assert not config_path.exists()
    assert list(config_path.parent.glob("*.tmp")) == []


def test_save_returns_false_when_parent_cannot_be_created(tmp_path, monkeypatch):
    parent = tmp_path / "not-a-directory"
    parent.write_text("file", encoding="utf-8")
    monkeypatch.setenv("SCRIBD_CONFIG_PATH", str(parent / "settings.json"))
    assert settings.save_settings({"key": "value"}) is False


def test_windows_default_path_prefers_appdata(tmp_path, monkeypatch):
    monkeypatch.delenv("SCRIBD_CONFIG_PATH", raising=False)
    monkeypatch.setattr(settings.sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    assert settings.settings_path() == (
        tmp_path / "roaming" / settings.APP_DIR_NAME / settings.SETTINGS_FILENAME
    )


def test_windows_default_path_uses_local_appdata_as_fallback(tmp_path, monkeypatch):
    monkeypatch.delenv("SCRIBD_CONFIG_PATH", raising=False)
    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.setattr(settings.sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    assert settings.settings_path() == (
        tmp_path / "local" / settings.APP_DIR_NAME / settings.SETTINGS_FILENAME
    )


def test_macos_default_path(tmp_path, monkeypatch):
    monkeypatch.delenv("SCRIBD_CONFIG_PATH", raising=False)
    monkeypatch.setattr(settings.sys, "platform", "darwin")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    assert settings.settings_path() == (
        tmp_path
        / "Library"
        / "Application Support"
        / settings.APP_DIR_NAME
        / settings.SETTINGS_FILENAME
    )


def test_linux_default_path_honors_xdg_config_home(tmp_path, monkeypatch):
    monkeypatch.delenv("SCRIBD_CONFIG_PATH", raising=False)
    monkeypatch.setattr(settings.sys, "platform", "linux")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    assert settings.settings_path() == (
        tmp_path / "xdg" / "scribd-pdf-downloader" / settings.SETTINGS_FILENAME
    )


def test_large_windows_queue_round_trip_and_exact_limit(config_path):
    import hashlib

    from scribd_dwlder.gui_state import QueueState

    queue = QueueState()
    for number in range(14629):
        queue.add(f"https://www.scribd.com/document/{number + 10000}")
    data = {"queue": queue.to_records(), "padding": "ș"}
    encoded = json.dumps(data, ensure_ascii=False, indent=2).encode()
    data["padding"] += "x" * (settings.MAX_SETTINGS_BYTES - len(encoded) - 1)
    for offset in [-1, 0, 1]:
        assert settings.save_settings(data) == (offset <= 0)
        actual = config_path.read_bytes()
        assert len(actual) == settings.MAX_SETTINGS_BYTES + min(0, offset)
        saved, revision = settings.load_settings_with_revision()
        assert revision == hashlib.sha256(actual).hexdigest()
        assert len(saved["queue"]) == 14629
        if offset <= 0:
            assert saved == data
        data["padding"] += "x"
