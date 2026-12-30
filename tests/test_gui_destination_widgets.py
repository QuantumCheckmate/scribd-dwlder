"""Offline destination preflight checks with one Tk root per child process."""

from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

import pytest

from scribd_dwlder.gui import application as gui
from scribd_dwlder.gui_state import BatchCancelledEvent


def _run_tk_case(case, folder):
    result = subprocess.run(
        [sys.executable, "-c", "import faulthandler, runpy, sys; "
         "faulthandler.dump_traceback_later(35); "
         "runpy.run_path(sys.argv[1])[sys.argv[2]](sys.argv[3])",
         str(Path(__file__).resolve()), case, str(folder)],
        timeout=45,
    )
    if result.returncode == 77:
        pytest.skip("No Tk display")
    result.check_returncode()


def test_destination_preflight_freezes_inputs_and_applies_canonical_paths(tmp_path):
    _run_tk_case("_check_snapshot", tmp_path)


def test_close_saves_original_queue_while_destination_io_is_blocked(tmp_path):
    _run_tk_case("_check_close", tmp_path)


@contextmanager
def _blocked_mkdir(path):
    entered, release, finished = threading.Event(), threading.Event(), threading.Event()
    owner = threading.get_ident()
    mkdir = Path.mkdir

    def gated(actual, *args, **kwargs):
        if actual != path:
            return mkdir(actual, *args, **kwargs)
        assert threading.get_ident() != owner, "Destination mkdir ran on the Tk thread"
        entered.set()
        try:
            assert release.wait(12), "Destination mkdir was never released"
            return mkdir(actual, *args, **kwargs)
        finally:
            finished.set()

    with mock.patch.object(Path, "mkdir", gated):
        try:
            yield entered, release, finished
        finally:
            release.set()
            if entered.is_set():
                assert finished.wait(5), "Destination mkdir did not finish"


@contextmanager
def _offline_app(folder, shared, records):
    config = folder / "settings.json"
    config.write_text(json.dumps({
        "language": "en", "shared_folder": str(shared), "queue": records, "pin_input": True,
        "advanced": {"parallel": 1},
        "preferences": {"clipboard": False, "remember_queue": True, "summary": "never"},
    }), encoding="utf-8")
    os.environ["SCRIBD_CONFIG_PATH"] = str(config)
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    submissions = queue.Queue()
    errors = []
    root.report_callback_exception = lambda _kind, exc, _trace: errors.append(exc)

    def capture(_app, items, destination, options, cancel, _pause, _item_events, run_id):
        submissions.put((tuple(items), destination, options, cancel, run_id))

    try:
        with (mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"),
              mock.patch.object(gui.ScribdDownloaderGUI, "_worker", autospec=True, side_effect=capture),
              mock.patch.object(gui.messagebox, "showerror") as dialog_error,
              mock.patch.object(gui.messagebox, "askyesno", return_value=True) as confirm):
            app = gui.ScribdDownloaderGUI(root)
            root.geometry("1000x700+0+0")
            root.update()
            yield app, root, submissions, config, confirm
            assert not errors, errors
            dialog_error.assert_not_called()
    finally:
        try:
            root.destroy()
        except gui.tk.TclError:
            pass


def _wait(app, root, condition, description):
    deadline = time.monotonic() + 7
    while not condition() and not app._destroyed and time.monotonic() < deadline:
        root.update()
        time.sleep(0.005)
    assert condition(), description


def _check_snapshot(directory):
    folder = Path(directory)
    shared = folder / "branch" / ".." / "shared"
    custom = folder / "other" / ".." / "custom"
    records = [
        {"id": 23, "url": "https://www.scribd.com/document/81031/First", "custom_dir": str(custom),
         "custom_name": "Custom"},
        {"id": 7, "url": "https://www.scribd.com/document/81032/Second"},
    ]
    with _offline_app(folder, shared, records) as (app, root, submissions, _config, _confirm):
        with _blocked_mkdir(shared) as (entered, release, finished):
            app.tree.move("7", "", 0)
            app.download_btn.invoke()
            run_id, cancel = app._run_id, app.cancel_event
            _wait(app, root, entered.is_set, "Destination worker never entered mkdir")
            assert app.busy and app._destination_launch is not None
            assert app.run_task_ids == [23, 7] and app.queue_staging.locked_ids == {23, 7}
            assert app.shared_entry.instate(["disabled"]) and app.pause_btn.instate(["disabled"])
            assert app.cancel_btn.instate(["!disabled"]) and submissions.empty()
            assert app.tasks[0].custom_dir == str(custom)
            assert app.shared_folder_var.get() == str(shared)

            # Simulate an edit from another callback while the widget itself is disabled.
            app.shared_folder_var.set(str(folder / "changed-after-launch"))
            app.parallel_var.set("2")
            app.links_text.insert("end", "81033")
            root.update()
            app.add_btn.invoke()
            root.update()
            staged = app.tasks[-1]
            assert app.queue_staging.staged_ids == {staged.id}
            assert app.run_task_ids == [23, 7] and not finished.is_set()
            assert submissions.empty()

            release.set()
            _wait(app, root, lambda: not submissions.empty(), "Validated request did not start the worker")
            items, destination, options, worker_cancel, worker_run = submissions.get_nowait()
            assert items == ((23, records[0]["url"], str(custom.resolve()), "Custom"),
                             (7, records[1]["url"], None, None))
            assert destination == str(shared.resolve()) and options.max_parallel == 1
            assert worker_cancel is cancel and worker_run == run_id
            assert app.shared_folder_var.get() == destination and app.tasks[0].custom_dir == items[0][2]
            assert app._destination_launch is None and app.pause_btn.instate(["!disabled"])
            assert not (folder / "changed-after-launch").exists()
            app.queue.put(BatchCancelledEvent(run_id))
            _wait(app, root, lambda: not app.busy, "Fixture batch did not settle")
            assert staged.status == "Pending" and submissions.empty()


def _check_close(directory):
    folder = Path(directory)
    shared = folder / "shared"
    records = [
        {"id": 9, "url": "https://www.scribd.com/document/81111/Retry", "status": "Failed",
         "progress": 39, "error": "Previous attempt failed", "custom_name": "Saved name"},
        {"id": 16, "url": "https://www.scribd.com/document/81112/Waiting"},
    ]
    with _offline_app(folder, shared, records) as (app, root, submissions, config, confirm):
        original = app.queue_state.to_records()
        with _blocked_mkdir(shared) as (entered, release, finished):
            app.retry_failed_btn.invoke()
            preflight_cancel = app.cancel_event
            _wait(app, root, entered.is_set, "Retry preflight never entered mkdir")
            assert app.run_task_ids == [9] and app.queue_state.to_records() == original
            app._on_close()
            _wait(app, root, lambda: app._destroyed, "Close waited for the blocked storage call")
            assert not release.is_set() and not finished.is_set()
            assert preflight_cancel.is_set() and app._destination_launch is None
            assert not app.busy and submissions.empty()
            assert json.loads(config.read_text(encoding="utf-8"))["queue"] == original
            confirm.assert_not_called()
