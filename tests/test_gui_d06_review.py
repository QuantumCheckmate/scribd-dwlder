"""D06 integration regressions without creating a Tk root."""

from __future__ import annotations

import queue
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scribd_dwlder import settings
from scribd_dwlder.gui import application as gui
from scribd_dwlder.gui.queue_transfer_dialog import QueueTransferImport
from scribd_dwlder.gui.settings_autosave import (
    SettingsAutosave,
    SettingsSaveFailure,
    write_settings,
)
from scribd_dwlder.gui_queue_transfer import decode_queue_transfer, encode_queue_transfer
from scribd_dwlder.gui_staging import QueueStaging
from scribd_dwlder.gui_state import QueueState, QueueTask


@pytest.fixture
def app(monkeypatch, tmp_path):
    monkeypatch.setenv("SCRIBD_CONFIG_PATH", str(tmp_path / "settings.json"))
    instance = gui.ScribdDownloaderGUI.__new__(gui.ScribdDownloaderGUI)
    instance.queue_state = QueueState()
    instance.queue_staging = QueueStaging(instance.queue_state)
    instance.root = SimpleNamespace(winfo_width=lambda: 1000, winfo_height=lambda: 688)
    instance._closing = instance._destroyed = instance._pdf_operation_busy = instance.busy = False
    instance._history_clear_pending = instance._history_clear_active = False
    instance._queue_scrub_saved = True
    instance._autosave_error_key = None
    instance._report_queue_transfer_error = Mock()
    instance._append_log_key = Mock()
    instance._set_status_key = Mock()
    instance._update_queue_controls = Mock()
    instance._update_queue_privacy = Mock()
    instance._insert_task_row = Mock()
    instance._queue_state_changed = Mock()
    instance._shared_folder_text = lambda: str(tmp_path)
    instance.remember_queue_var = Mock()
    instance.remember_queue_var.get.return_value = True
    instance.language = "en"
    instance.theme_name = "dark"
    instance.activity_visible = False
    instance.activity_height = 120
    instance._valid_performance = {}
    for name in ("pin_input", "sound", "flash", "open_when_finished", "clipboard", "keep_temp"):
        setattr(instance, name + "_var", SimpleNamespace(get=lambda: False))
    instance.summary_var = SimpleNamespace(get=lambda: "never")
    instance.browser_var = SimpleNamespace(get=lambda: "")
    return instance


@pytest.mark.parametrize("suffix", ["", ".bak", ".lock", "-alias"])
def test_export_rejects_profile_targets_before_writing(app, monkeypatch, tmp_path, suffix):
    app.queue_state.add("123")
    config = settings.settings_path()
    config.write_bytes(b"settings stay intact")
    target = config.with_name(config.name + suffix)
    if suffix == "-alias":
        try:
            target.hardlink_to(config)
        except OSError as exc:
            pytest.skip(f"Hard links unavailable ({exc})")
    elif suffix:
        target.write_bytes(b"profile companion stays intact")
    before = {path: path.read_bytes() for path in tmp_path.iterdir()}
    monkeypatch.setattr(gui.filedialog, "asksaveasfilename", lambda **_: str(target))
    make_temp = Mock(side_effect=AssertionError("must reject before staging"))
    monkeypatch.setattr(gui, "_create_sibling_temp", make_temp)

    app._export_queue()

    assert {path: path.read_bytes() for path in tmp_path.iterdir()} == before
    make_temp.assert_not_called()
    assert str(app._report_queue_transfer_error.call_args.args[0]) == gui.t("gui.transfer_error_settings_target")


def test_export_can_replace_a_normal_transfer(app, monkeypatch, tmp_path):
    app.queue_state.add("123")
    target = tmp_path / "queue.json"
    target.write_bytes(b"old transfer")
    monkeypatch.setattr(gui.filedialog, "asksaveasfilename", lambda **_: str(target))

    app._export_queue()

    assert [row.document_id for row in decode_queue_transfer(target.read_bytes())] == ["123"]
    app._report_queue_transfer_error.assert_not_called()


def test_import_capacity_uses_combined_retained_records_and_confirmed_paths(app, monkeypatch, tmp_path):
    active = app.queue_state.add("123", custom_name="existing")
    app.queue_staging.begin_run(1, [active.id])
    assert app.queue_staging.set_auto_start(1, True)
    target = tmp_path / "transfer.json"
    directory = str(tmp_path / ("long-directory-" * 40))
    target.write_bytes(encode_queue_transfer([QueueTask(4, "234", custom_dir=directory)]))
    monkeypatch.setattr(gui.filedialog, "askopenfilename", lambda **_: str(target))
    profile_bytes = len(settings._serialize_settings(app._collect_settings()))
    monkeypatch.setattr(settings, "MAX_SETTINGS_BYTES", profile_bytes + 400)
    use_folder = True

    def confirm(_root, rows, _shared):
        return SimpleNamespace(result=QueueTransferImport(rows, use_imported_directories=use_folder))

    monkeypatch.setattr(gui, "QueueTransferDialog", confirm)

    app._import_queue()

    assert app.tasks == [active] and app._next_task_id == 2
    assert app.queue_staging.locked_ids == {active.id} and not app.queue_staging.staged_ids
    app._insert_task_row.assert_not_called()
    app._queue_state_changed.assert_not_called()
    assert str(app._report_queue_transfer_error.call_args.args[0]) == gui.t("gui.transfer_error_settings_size")

    use_folder = False
    app._import_queue()

    assert len(app.tasks) == 2 and app.tasks[-1].id == 2 and app.tasks[-1].custom_dir is None
    assert app.queue_staging.finish_run(1, completed=True)
    assert not app.queue_staging.take_auto_start(1)


@pytest.mark.parametrize("reason", ["conflict", "write"])
def test_privacy_retry_preserves_conflict_consent_and_session_history(app, monkeypatch, reason):
    app.queue_state.add("123")
    assert settings.save_settings(app._collect_settings())
    config = settings.settings_path()
    revision = settings.load_settings_with_revision()[1]
    if reason == "conflict":
        assert settings.save_settings({**app._collect_settings(), "theme": "light"}, expected_revision=revision)
    before = config.read_bytes()
    timers, requests = [], []
    app._settings_results = queue.SimpleQueue()
    app._settings_autosave = SettingsAutosave(
        collect=app._collect_settings, schedule=lambda _ms, callback: (timers.append(callback) or "timer"),
        cancel=lambda _timer: timers.clear(), submit=requests.append, revision=revision,
    )
    app._queue_state_changed = lambda: app._settings_autosave.mark_dirty()
    app.remember_queue_var.get.return_value = False
    app._clear_log = Mock()
    app._queue_retention_changed()
    assert app._queue_privacy_status_key() == "gui.queue_privacy_pending"
    timers.pop()()
    request, = requests
    failure = write_settings(request) if reason == "conflict" else SettingsSaveFailure("write")
    assert failure == SettingsSaveFailure(reason)
    app._settings_results.put((request, failure))
    app._poll_settings_snapshots()
    key = "gui.queue_privacy_conflict" if reason == "conflict" else "gui.queue_privacy_failed"
    assert app._queue_privacy_status_key() == key
    app._set_status_key.assert_called_with(key)
    assert config.read_bytes() == before
    confirm = Mock(side_effect=[False, True])
    monkeypatch.setattr(gui.messagebox, "askyesno", confirm)
    if reason == "conflict":
        app._retry_queue_privacy()
        assert config.read_bytes() == before
        assert app._queue_privacy_status_key() == key
        confirm.assert_called_once()

    app._retry_queue_privacy()

    assert settings.load_settings()["queue"] == []
    assert b'"queue"' not in Path(str(config) + ".bak").read_bytes()
    assert app._queue_privacy_status_key() is None
    assert confirm.call_count == (2 if reason == "conflict" else 0)
    app._clear_log.assert_not_called()
    assert len(app.tasks) == 1
