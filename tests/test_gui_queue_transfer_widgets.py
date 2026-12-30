"""Offline D06 integration cases with one real Tk root per child process."""

from __future__ import annotations

import gc
import json
import os
import queue
import subprocess
import sys
import threading
import time
import weakref
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

import pytest

from scribd_dwlder import i18n, settings
from scribd_dwlder.gui import application as gui
from scribd_dwlder.gui.queue_transfer_dialog import QueueTransferDialog
from scribd_dwlder.gui.settings_autosave import SettingsSaveFailure, write_settings
from scribd_dwlder.gui_queue_transfer import decode_queue_transfer, encode_queue_transfer
from scribd_dwlder.gui_state import BatchDoneEvent, ItemResultEvent, QueueTask
from scribd_dwlder.models import BatchDownloadItem, BatchDownloadSummary, DownloadResult
from scribd_dwlder.parsing import normalize_scribd_url

CHILD = (
    "import faulthandler, runpy, sys; "
    "faulthandler.dump_traceback_later(40); "
    "runpy.run_path(sys.argv[1])[sys.argv[2]](*sys.argv[3:])"
)


@pytest.mark.parametrize("choice", ["shared", "imported", "cancel"])
def test_import_review_uses_explicit_folder_choice(tmp_path, choice):
    _run_tk_case(tmp_path, "_check_import_review", choice)


@pytest.mark.parametrize("contents", ["empty", "all-conflicts"])
def test_import_review_without_eligible_rows_cannot_append(tmp_path, contents):
    _run_tk_case(tmp_path, "_check_no_eligible_rows", contents)


@pytest.mark.parametrize("timing", ["before-completion", "during-review"])
def test_import_never_joins_opted_in_next_batch(tmp_path, timing):
    _run_tk_case(tmp_path, "_check_manual_import_during_batch", timing)


def test_transfer_errors_and_export_preserve_canonical_order(tmp_path):
    _run_tk_case(tmp_path, "_check_transfer_errors_and_export")


def test_closed_transfer_review_does_not_need_cyclic_collection(tmp_path):
    _run_tk_case(tmp_path, "_check_transfer_review_lifetime")


def test_autosave_coalesces_rapid_edits_and_replays_item_outcomes(tmp_path):
    _run_tk_case(tmp_path, "_check_autosave_edits_and_outcomes")


def test_autosave_conflict_keeps_newest_queue_until_interactive_resolution(tmp_path):
    _run_tk_case(tmp_path, "_check_autosave_conflict")


def test_autosave_write_failure_is_reported_without_modal(tmp_path):
    _run_tk_case(tmp_path, "_check_autosave_write_failure")


def test_exit_waits_for_autosave_and_writes_latest_queue(tmp_path):
    _run_tk_case(tmp_path, "_check_exit_midwrite")


@pytest.mark.parametrize("method", ["checkbox", "clear-history"])
def test_disabling_retention_waits_and_scrubs_primary_and_backup(tmp_path, method):
    _run_tk_case(tmp_path, "_check_disable_retention", method)


def test_exit_waits_for_history_clear_conflict_prompt(tmp_path):
    _run_tk_case(tmp_path, "_check_close_inside_history_prompt")


def test_retention_change_survives_a_failed_older_autosave(tmp_path):
    _run_tk_case(tmp_path, "_check_privacy_after_failed_autosave")


def _run_tk_case(directory, case, *args):
    result = subprocess.run(
        [sys.executable, "-c", CHILD, str(Path(__file__).resolve()), case, str(directory), *args],
        timeout=50,
    )
    if result.returncode == 77:
        pytest.skip("No Tk display")
    result.check_returncode()


@contextmanager
def _offline_app(directory, *, records=()):
    folder = Path(directory)
    config = folder / "settings.json"
    initial = {
        "language": "en", "shared_folder": str(folder), "pin_input": True,
        "preferences": {"clipboard": False, "remember_queue": True, "summary": "never"},
        "queue": [{"id": index, "url": url} for index, url in enumerate(records, 1)],
    }
    config.write_text(json.dumps(initial), encoding="utf-8")
    os.environ["SCRIBD_CONFIG_PATH"] = str(config)
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)

    submissions = queue.Queue()
    callback_errors = []
    root.report_callback_exception = lambda _kind, error, _trace: callback_errors.append(error)

    def capture(_app, items, _folder, _options, _cancel, _pause, _item_events, run_id):
        submissions.put((run_id, tuple(items)))

    try:
        with (
            mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"),
            mock.patch.object(gui.ScribdDownloaderGUI, "_worker", autospec=True, side_effect=capture),
            mock.patch.object(gui, "_open_path"),
            mock.patch.object(gui.messagebox, "askyesno", return_value=True),
            mock.patch.object(gui.messagebox, "showerror"),
            mock.patch.object(gui.messagebox, "showwarning"),
            mock.patch.object(gui.messagebox, "showinfo"),
        ):
            app = gui.ScribdDownloaderGUI(root)
            root.geometry("1000x700+0+0")
            root.update()
            yield app, root, submissions, config
            assert not callback_errors, callback_errors
    finally:
        try:
            root.destroy()
        except gui.tk.TclError:
            pass


def _wait(root, predicate, description, *, timeout=6):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        root.update()
        time.sleep(0.01)
    assert predicate(), description


def _choose_transfer(app, root, source, interact):
    """Drive the real modal after it has mapped and acquired its grab."""
    errors = []
    handled = 0
    deadline = time.monotonic() + 4

    def inspect_review():
        nonlocal handled
        dialog = next((w for w in root.winfo_children() if isinstance(w, QueueTransferDialog)), None)
        if dialog is None or root.grab_current() is not dialog:
            if time.monotonic() < deadline:
                root.after(15, inspect_review)
                return
            errors.append(AssertionError("Import review never became modal"))
            if dialog is not None:
                dialog.cancel()
            return
        # The polling callback references itself. Do not let that cycle retain
        # a destroyed Tk dialog for collection by a subsequent worker thread.
        handled += 1
        try:
            interact(dialog)
        except Exception as exc:
            errors.append(exc)
        finally:
            if dialog.winfo_exists():
                dialog.cancel()

    root.after(15, inspect_review)
    with mock.patch.object(gui.filedialog, "askopenfilename", return_value=str(source)) as choose:
        assert app.queue_transfer_menu.entrycget(0, "label") == i18n.t("gui.transfer_import")
        app.queue_transfer_menu.invoke(0)
    choose.assert_called_once()
    if errors:
        raise errors[0]
    assert handled == 1, "Native path selection did not lead to a real transfer review"


def _transfer_file(folder, *rows):
    path = folder / "transfer.json"
    path.write_bytes(encode_queue_transfer(rows))
    return path


def _ids(rows):
    return [normalize_scribd_url(row.url)[1] for row in rows]


def _read(path):
    return json.loads(path.read_bytes())


def _check_import_review(directory, choice):
    with _offline_app(directory, records=("555",)) as (app, root, submissions, config):
        folder = config.parent
        imported = str(folder / "Untrusted" / ("long-name-" * 12))
        source = _transfer_file(
            folder, QueueTask(71, "901", imported, "Survey"),
            QueueTask(72, "https://www.scribd.com/read/555", imported, "Already here"),
            QueueTask(73, "https://fr.scribd.com/document/901/Repeat"),
            QueueTask(74, "200"),
        )

        def interact(dialog):
            assert dialog.table.get_children() == ("1", "2", "3", "4")
            assert [dialog.table.set(str(index), "id") for index in range(1, 5)] == [
                "901", "555", "901", "200",
            ]
            assert dialog.table.set("2", "status") == i18n.t("gui.transfer_review_existing")
            assert dialog.table.set("3", "status") == i18n.t("gui.transfer_review_duplicate")
            assert dialog._imported.get() == imported
            assert dialog._destination.get() == str(folder)
            assert dialog.use_imported.instate(["!selected"])
            if choice == "imported":
                dialog.use_imported.invoke()
                assert dialog.use_imported.instate(["selected"])
                assert dialog._destination.get() == imported
            dialog.table.selection_set("2")  # Selection controls details, not the import scope.
            dialog._show_selected()
            assert dialog._destination.get() == i18n.t("gui.transfer_review_existing")
            if choice != "cancel":
                assert dialog.confirm.instate(["!disabled"])
                dialog.confirm.invoke()

        original_stat = Path.stat
        original_mkdir = Path.mkdir
        original_resolve = Path.resolve

        def guarded_stat(path, *args, **kwargs):
            assert str(path) != imported, "The untrusted directory was probed during import"
            return original_stat(path, *args, **kwargs)

        def guarded_mkdir(path, *args, **kwargs):
            assert str(path) != imported, "The untrusted directory was created during import"
            return original_mkdir(path, *args, **kwargs)

        def guarded_resolve(path, *args, **kwargs):
            assert str(path) != imported, "The untrusted directory was resolved during import"
            return original_resolve(path, *args, **kwargs)

        with (
            mock.patch.object(Path, "stat", guarded_stat),
            mock.patch.object(Path, "mkdir", guarded_mkdir),
            mock.patch.object(Path, "resolve", guarded_resolve),
        ):
            _choose_transfer(app, root, source, interact)
        root.update()
        assert not app.busy and submissions.empty()
        gui.messagebox.showerror.assert_not_called()
        if choice == "cancel":
            assert _ids(app.tasks) == ["555"]
        else:
            assert _ids(app.tasks) == ["555", "901", "200"]
            assert [task.id for task in app.tasks] == [1, 2, 3]
            assert all(task.status == "Pending" for task in app.tasks)
            assert app.tasks[1].custom_dir == (imported if choice == "imported" else None)
            assert app.tasks[1].custom_name == "Survey"
            assert app.tasks[2].custom_dir is None


def _check_no_eligible_rows(directory, contents):
    with _offline_app(directory, records=("710",)) as (app, root, submissions, config):
        rows = [QueueTask(10, "710", str(config.parent / "Untrusted"))] if contents == "all-conflicts" else []
        source = _transfer_file(config.parent, *rows)

        def interact(dialog):
            assert len(dialog.table.get_children()) == len(rows)
            assert dialog.confirm.instate(["disabled"])
            assert dialog.use_imported.instate(["disabled", "!selected"])
            dialog.confirm.invoke()
            assert dialog.winfo_exists()

        _choose_transfer(app, root, source, interact)
        assert _ids(app.tasks) == ["710"]
        assert not app.busy and submissions.empty()
        gui.messagebox.showerror.assert_not_called()


def _check_transfer_review_lifetime(directory):
    with _offline_app(directory) as (app, root, _submissions, config):
        source = _transfer_file(config.parent, QueueTask(10, "710"))
        references = []

        def confirm(dialog):
            references.append(weakref.ref(dialog))
            dialog.confirm.invoke()

        # Keep automatic GC out of the test so only reference release on the
        # Tk thread can retire the dialog before the next worker starts.
        gc.disable()
        try:
            _choose_transfer(app, root, source, confirm)
            assert len(references) == 1 and references[0]() is None
            assert _ids(app.tasks) == ["710"]
        finally:
            gc.enable()


def _add_draft(app, text):
    app.links_text.insert("end", text)
    assert app._add_links_from_box() == len(text.splitlines())


def _submission(root, submissions):
    _wait(root, lambda: not submissions.empty(), "No download worker started")
    return submissions.get_nowait()


def _finish_original(app, run, folder):
    run_id, items = run
    (task_id, url, output, _name), = items
    # Only a worker result event is needed. Tk never opens this fixture.
    path = folder / f"offline-{task_id}.pdf"
    path.write_bytes(b"Offline result fixture")
    item = BatchDownloadItem(url, output, result=DownloadResult(path, "Fixture", 1, 0, 1, 0))
    app.queue.put(BatchDoneEvent(run_id, BatchDownloadSummary([item], elapsed=0.0)))


def _check_manual_import_during_batch(directory, timing):
    with _offline_app(directory) as (app, root, submissions, config):
        _add_draft(app, "111")
        app.download_btn.invoke()
        first = _submission(root, submissions)
        _add_draft(app, "222")
        app.stage_auto_start_var.set(True)
        app._set_stage_auto_start()
        assert app.queue_staging.auto_start_enabled
        staged = app.tasks[-1]
        source = _transfer_file(config.parent, QueueTask(9, "333"), QueueTask(10, "222"))

        def interact(dialog):
            assert dialog.table.set("2", "status") == i18n.t("gui.transfer_review_existing")
            if timing == "during-review":
                _finish_original(app, first, config.parent)
                _wait(root, lambda: app._run_id != first[0] or not app.busy, "Run did not finish during review")
            dialog.confirm.invoke()

        _choose_transfer(app, root, source, interact)
        imported = app.tasks[-1]
        assert _ids(app.tasks) == ["111", "222", "333"]
        if timing == "before-completion":
            assert app.queue_staging.is_staged(imported.id)
            _finish_original(app, first, config.parent)
        next_batch = _submission(root, submissions)
        assert next_batch[0] != first[0]
        assert [item[0] for item in next_batch[1]] == [staged.id]
        assert imported.status == "Pending"
        assert imported.id not in app.run_task_ids


def _check_transfer_errors_and_export(directory):
    with _offline_app(directory, records=("901", "200")) as (app, root, submissions, config):
        source = config.parent / "broken.json"
        source.write_bytes(b'{"rows": [')
        with mock.patch.object(gui.filedialog, "askopenfilename", return_value=str(source)):
            app._import_queue()
        gui.messagebox.showerror.assert_called_once()
        assert gui.messagebox.showerror.call_args.args[1] == i18n.t(
            "gui.transfer_error", error=i18n.t("gui.transfer_error_invalid_json"),
        )
        assert _ids(app.tasks) == ["901", "200"]
        assert not any(isinstance(w, QueueTransferDialog) for w in root.winfo_children())

        target = config.parent / "export.json"
        first, second = app.tasks
        first.custom_name = "Survey"
        second.custom_dir = str(config.parent / "Folder")
        app.queue_search_var.set("200")
        root.update()
        assert app.tree.get_children() == (str(second.id),)
        with mock.patch.object(gui.filedialog, "asksaveasfilename", return_value=str(target)):
            assert app.queue_transfer_btn.cget("text") == i18n.t("gui.transfer_menu")
            assert app.queue_transfer_menu.entrycget(1, "label") == i18n.t("gui.transfer_export")
            app.queue_transfer_menu.invoke(1)
        rows = decode_queue_transfer(target.read_bytes())
        assert _ids(rows) == ["901", "200"]
        assert rows[0].custom_name == first.custom_name and rows[1].custom_dir == second.custom_dir
        assert not app.busy and submissions.empty()


class _WriteGate:
    """Hold the first real autosave before disk I/O until the test releases it."""

    def __init__(self):
        self.requests = queue.Queue()
        self.release = threading.Event()
        self.finished = threading.Event()
        self.owner = threading.get_ident()

    def __call__(self, request):
        assert threading.get_ident() != self.owner, "Autosave ran on the Tk thread"
        first = not self.finished.is_set()
        self.requests.put(request)
        if not first:
            return write_settings(request)
        try:
            assert self.release.wait(12), "Timed out waiting to release the settings worker"
            return write_settings(request)
        finally:
            self.finished.set()


@contextmanager
def _hold_first_write():
    gate = _WriteGate()
    with mock.patch.object(gui, "write_settings_snapshot", side_effect=gate) as writer:
        try:
            yield gate, writer
        finally:
            gate.release.set()
            if writer.called:
                assert gate.finished.wait(12), "Settings worker did not settle"


def _wait_for_request(root, gate):
    _wait(root, lambda: not gate.requests.empty(), "No background settings write was dispatched")
    return gate.requests.get_nowait()


def _autosave_idle(app):
    state = app._settings_autosave
    return state.in_flight is None and state.dirty_generation is None


def _check_autosave_edits_and_outcomes(directory):
    with (
        _offline_app(directory) as (app, root, submissions, config),
        _hold_first_write() as (gate, writer),
    ):
        original_revision = settings.load_settings_with_revision()[1]
        for value in ("101", "102", "103"):
            _add_draft(app, value)
        assert not writer.called
        assert _read(config)["queue"] == []
        first = _wait_for_request(root, gate)
        snapshot = json.loads(first.payload)
        assert [row["id"] for row in snapshot["queue"]] == [1, 2, 3]
        assert first.expected_revision == original_revision

        # A real outcome arrives while the first snapshot is still in flight.
        app.tree.selection_set(str(app.tasks[0].id))
        app._on_tree_select()
        app.download_selected_btn.invoke()
        run_id, items = _submission(root, submissions)
        (task_id, url, destination, _name), = items
        item = BatchDownloadItem(url, destination, error="Offline fixture failed")
        app.queue.put(ItemResultEvent(run_id, task_id, item))
        _wait(root, lambda: app.tasks[0].status == "Failed", "Item outcome did not reach Tk")
        assert app.busy
        assert writer.call_count == 1
        assert snapshot["queue"][0]["status"] == "Pending"

        gate.release.set()
        second = _wait_for_request(root, gate)
        assert second.expected_revision == settings.settings_revision(snapshot)
        _wait(root, lambda: _autosave_idle(app), "Newest settings snapshot did not settle")
        assert writer.call_count == 2
        record = _read(config)["queue"][0]
        assert (record["status"], record["error"]) == ("Failed", "Offline fixture failed")
        assert app._settings_revision == settings.load_settings_with_revision()[1]
        assert app.busy, "The item result should persist before the batch finishes"


def _check_autosave_conflict(directory):
    with _offline_app(directory) as (app, root, _submissions, config):
        external = {**_read(config), "theme": "light", "external_edit": True}
        config.write_text(json.dumps(external), encoding="utf-8")
        _add_draft(app, "301")
        coordinator = app._settings_autosave
        _wait(root, lambda: coordinator.failure == SettingsSaveFailure("conflict"), "Conflict was not reported")
        assert _read(config) == external
        assert coordinator.dirty_generation is not None
        assert i18n.t("gui.autosave_conflict") in app._activity_history.text()
        gui.messagebox.askyesno.assert_not_called()
        gui.messagebox.showerror.assert_not_called()

        _add_draft(app, "302")
        gui.messagebox.askyesno.return_value = False
        app._on_close()
        assert not app._destroyed and not app._closing
        assert coordinator.dirty_generation is not None
        assert _ids(app.tasks) == ["301", "302"]
        assert _read(config) == external
        assert gui.messagebox.askyesno.call_args.args[1] == i18n.t("gui.settings_conflict")

        gui.messagebox.askyesno.return_value = True
        app._on_close()
        assert app._destroyed
        assert [row["id"] for row in _read(config)["queue"]] == [1, 2]


def _check_autosave_write_failure(directory):
    with _offline_app(directory) as (app, root, _submissions, config):
        original = config.read_bytes()
        failure = SettingsSaveFailure("write")
        with mock.patch.object(gui, "write_settings_snapshot", return_value=failure) as writer:
            _add_draft(app, "411")
            coordinator = app._settings_autosave
            _wait(root, lambda: coordinator.failure == failure, "Save failure did not reach Tk")
            assert coordinator.dirty_generation is not None and coordinator.in_flight is None
            assert i18n.t("gui.autosave_error") in app._activity_history.text()
            assert config.read_bytes() == original
            writer.assert_called_once()
            gui.messagebox.askyesno.assert_not_called()
            gui.messagebox.showerror.assert_not_called()


def _check_exit_midwrite(directory):
    with (
        _offline_app(directory) as (app, root, _submissions, config),
        _hold_first_write() as (gate, writer),
    ):
        _add_draft(app, "501")
        first = _wait_for_request(root, gate)
        _add_draft(app, "502")
        app._on_close()
        assert app._closing and not app._destroyed
        assert app._settings_autosave.in_flight is first
        assert root.winfo_exists()
        assert _read(config)["queue"] == []
        gate.release.set()
        _wait(root, lambda: app._destroyed, "Exit did not resume after the write settled")
        assert app._settings_autosave.closed
        assert [row["id"] for row in _read(config)["queue"]] == [1, 2]
        writer.assert_called_once()
        gui.messagebox.askyesno.assert_not_called()


def _check_disable_retention(directory, method):
    with (
        _offline_app(directory, records=("601",)) as (app, root, _submissions, config),
        _hold_first_write() as (gate, _writer),
    ):
        backup = config.with_suffix(".json.bak")
        backup.write_bytes(config.read_bytes())
        _add_draft(app, "602")
        old = _wait_for_request(root, gate)
        assert not old.scrub_queue and json.loads(old.payload)["queue"]
        if method == "clear-history":
            app.clear_history_btn.invoke()
        else:
            app.remember_queue_check.invoke()
            assert not app.remember_queue_var.get()
        assert app._settings_autosave.in_flight is old
        assert _read(config)["preferences"]["remember_queue"] is True

        gate.release.set()

        def settled_and_private():
            return _autosave_idle(app) and not _read(config)["preferences"]["remember_queue"]

        _wait(root, settled_and_private, "Retention change was not saved after the old write")
        assert not app.remember_queue_var.get()
        assert _ids(app.tasks) == ["601", "602"]
        assert _read(config).get("queue", []) == []
        assert "queue" not in _read(backup) and "next_task_id" not in _read(backup)
        assert not app.busy

        _add_draft(app, "603")
        _wait(root, lambda: _autosave_idle(app), "Post-scrub edit did not settle")
        assert _read(config).get("queue", []) == []
        assert "queue" not in _read(backup)


def _check_close_inside_history_prompt(directory):
    with _offline_app(directory, records=("710",)) as (app, _root, _submissions, config):
        config.write_text(json.dumps({**_read(config), "external_edit": True}), encoding="utf-8")

        def confirm(_title, body, **_kwargs):
            if body == i18n.t("gui.settings_conflict"):
                app._on_close()
                assert app._closing and not app._destroyed
            return True

        gui.messagebox.askyesno.side_effect = confirm
        app.clear_history_btn.invoke()
        assert app._destroyed
        assert gui.messagebox.askyesno.call_count == 2
        assert _read(config)["preferences"]["remember_queue"] is False
        assert _read(config)["queue"] == []
        assert "queue" not in _read(config.with_suffix(".json.bak"))


def _check_privacy_after_failed_autosave(directory):
    with _offline_app(directory, records=("720",)) as (app, root, _submissions, config):
        gate = _WriteGate()

        def write(request):
            if request.scrub_queue:
                return write_settings(request)
            gate.requests.put(request)
            assert gate.release.wait(12)
            return SettingsSaveFailure("write")

        with mock.patch.object(gui, "write_settings_snapshot", side_effect=write) as writer:
            _add_draft(app, "721")
            _wait_for_request(root, gate)
            app.remember_queue_check.invoke()
            gate.release.set()
            _wait(root, lambda: _autosave_idle(app), "Privacy save did not recover from the older failure")
            assert writer.call_count == 2
        assert _read(config)["queue"] == []
        assert "queue" not in _read(config.with_suffix(".json.bak"))
