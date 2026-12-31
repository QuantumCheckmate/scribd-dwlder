"""Offline D05 workflow tests with one real Tk root per child process."""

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

import pymupdf
import pytest

from scribd_dwlder import i18n
from scribd_dwlder.gui import application as gui
from scribd_dwlder.gui_state import BatchCancelledEvent, BatchDoneEvent
from scribd_dwlder.models import BatchDownloadItem, BatchDownloadSummary, DownloadResult

CHILD = (
    "import faulthandler, runpy, sys; "
    "faulthandler.dump_traceback_later(45); "
    "runpy.run_path(sys.argv[1])[sys.argv[2]](*sys.argv[3:])"
)


def _run_tk_case(directory, case, *args):
    result = subprocess.run(
        [sys.executable, "-c", CHILD, str(Path(__file__).resolve()), case, str(directory), *args],
        timeout=55,
    )
    if result.returncode == 77:
        pytest.skip("No Tk display")
    result.check_returncode()


def test_stage_links_and_edit_only_unlocked_rows(tmp_path):
    _run_tk_case(tmp_path, "_check_stage_and_edit")


@pytest.mark.parametrize("outcome", ["failed", "cancelled", "item-cancelled", "paused"])
def test_staging_needs_a_clean_unpaused_finish(tmp_path, outcome):
    _run_tk_case(tmp_path, "_check_no_auto_start", outcome)


def test_opted_in_staging_waits_for_nested_summary(tmp_path):
    _run_tk_case(tmp_path, "_check_summary_modal")


def test_opted_in_staging_waits_for_pending_pdf_work(tmp_path):
    _run_tk_case(tmp_path, "_check_pending_output")


def test_staged_rows_survive_cancel_and_close_without_auto_start(tmp_path):
    _run_tk_case(tmp_path, "_check_close")
    _run_tk_case(tmp_path, "_check_relaunch")


@contextmanager
def _offline_app(directory):
    folder = Path(directory)
    settings = folder / "settings.json"
    if not settings.exists():
        settings.write_text(json.dumps({
            "language": "en", "shared_folder": str(folder), "pin_input": True,
        }), encoding="utf-8")
    os.environ["SCRIBD_CONFIG_PATH"] = str(settings)
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)

    submissions = queue.Queue()
    callback_errors = []
    root.report_callback_exception = lambda _kind, error, _trace: callback_errors.append(error)

    def capture(_app, items, _folder, _options, cancel, pause, _item_events, run_id):
        # Keep the real worker launch and Tk event dispatch. The test controls
        # progress and terminal events without a network connection.
        submissions.put((run_id, tuple(items), cancel, pause))

    try:
        with (
            mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"),
            mock.patch.object(gui.ScribdDownloaderGUI, "_worker", autospec=True, side_effect=capture),
            mock.patch.object(gui, "_open_path"),
            mock.patch.object(gui.messagebox, "askyesno", return_value=True),
            mock.patch.object(gui.messagebox, "showwarning"),
            mock.patch.object(gui.messagebox, "showinfo"),
            mock.patch.object(gui.messagebox, "showerror"),
        ):
            app = gui.ScribdDownloaderGUI(root)
            root.geometry("1000x700+0+0")
            app.summary_var.set("never")
            app.sound_var.set(False)
            app.flash_var.set(False)
            app.open_when_finished_var.set(False)
            root.update()
            yield app, root, submissions, settings
            assert not callback_errors, callback_errors
    finally:
        try:
            root.destroy()
        except gui.tk.TclError:
            pass


def _widgets(root):
    for widget in root.winfo_children():
        yield widget
        yield from _widgets(widget)


def _opt_in(app, root):
    options = [
        widget for widget in _widgets(root)
        if widget.winfo_class() in {"TCheckbutton", "Checkbutton"}
        and str(widget.cget("variable")) == str(app.stage_auto_start_var)
    ]
    assert len(options) == 1
    assert not app.stage_auto_start_var.get()
    assert options[0].winfo_viewable()
    options[0].invoke()
    assert app.stage_auto_start_var.get()
    assert app.queue_staging.auto_start_enabled


def _add_draft(app, root, text):
    assert str(app.links_text.cget("state")) == "normal"
    app.links_text.insert("end", text)
    root.update()
    assert app.add_btn.instate(["!disabled"])
    app.add_btn.invoke()
    root.update()


def _begin(app, root, submissions, *, keep_waiting=False):
    _add_draft(app, root, "101\n102\n103" if keep_waiting else "101\n102")
    if keep_waiting:
        app.tree.selection_set(*(str(row.id) for row in app.tasks[:2]))
        app._on_tree_select()
        app.download_selected_btn.invoke()
    else:
        app.download_btn.invoke()
    run_id, items, cancel, pause = _wait_for_submission(root, submissions)
    assert app.busy
    assert tuple(app.run_task_ids) == tuple(item[0] for item in items)
    assert app.queue_staging.locked_ids == set(app.run_task_ids)
    return run_id, items, cancel, pause


def _write_fixture_pdf(path):
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((72, 72), "Offline staging fixture")
        pdf.save(path)


def _finish(app, directory, run, outcome="saved"):
    run_id, items, _cancel, _pause = run
    if outcome == "cancelled":
        app.queue.put(BatchCancelledEvent(run_id))
    else:
        results = []
        for index, (task_id, url, _folder, _name) in enumerate(items):
            if index == 0 and outcome == "failed":
                results.append(BatchDownloadItem(url, str(directory), error="fixture failure"))
            elif index == 0 and outcome == "item-cancelled":
                results.append(BatchDownloadItem(url, str(directory), cancelled=True))
            else:
                path = Path(directory) / f"fixture-{task_id}.pdf"
                _write_fixture_pdf(path)
                result = DownloadResult(path, "Fixture", 1, 0.0, 1, 0)
                results.append(BatchDownloadItem(url, str(directory), result=result))
        app.queue.put(BatchDoneEvent(run_id, BatchDownloadSummary(results, elapsed=0.0)))
    app._dispatch_events()


def _wait_for_submission(root, submissions):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        root.update()
        try:
            return submissions.get_nowait()
        except queue.Empty:
            time.sleep(0.01)
    raise AssertionError("The download worker never started")


def _observe_nested_modal(app, root, submissions, observed):
    dialog = gui.tk.Toplevel(root)
    dialog.transient(root)

    def close_modal():
        observed.append((app.busy, submissions.empty()))
        dialog.destroy()

    root.after(150, close_modal)
    root.wait_window(dialog)


def _check_stage_and_edit(directory):
    with _offline_app(directory) as (app, root, submissions, _settings):
        run = _begin(app, root, submissions)
        active_ids = tuple(app.run_task_ids)
        prior_progress = float(app.progress["value"])

        # Paste and plain-text import feed the draft and keep duplicate checks
        # against both groups of rows in the one canonical queue.
        with mock.patch.object(root, "clipboard_get", return_value="101\n201\n201\nbad draft"):
            app.paste_btn.invoke()
        root.update()
        assert app.add_btn.instate(["!disabled"])
        app.add_btn.invoke()
        root.update()
        assert app.links_text.get("1.0", "end-1c") == "bad draft"
        feedback = app.status_label.cget("text") + "\n" + app._activity_history.text()
        assert any(
            i18n.t(key, added=1, duplicates=2, rejected=1) in feedback
            for key in ("gui.stage_import_summary", "gui.import_summary")
        )
        imported = Path(directory) / "links.txt"
        imported.write_text("https://www.scribd.com/read/201/Repeat\n202", encoding="utf-8")
        with mock.patch.object(gui.filedialog, "askopenfilename", return_value=str(imported)):
            app.load_links_btn.invoke()
        root.update()
        assert app.add_btn.instate(["!disabled"])
        app.add_btn.invoke()
        root.update()

        assert [row.url.rsplit("/", 1)[-1] for row in app.tasks] == ["101", "102", "201", "202"]
        staged = app.tasks[2:]
        assert app.queue_staging.staged_ids == {row.id for row in staged}
        assert tuple(app.run_task_ids) == active_ids
        assert len(app.item_cancel_events) == len(active_ids)
        assert float(app.progress["value"]) == prior_progress
        marker = i18n.t("gui.stage_next_batch")
        assert all(marker in app.tree.set(str(row.id), "status") for row in staged)
        assert all(marker not in app.tree.set(str(task_id), "status") for task_id in active_ids)
        count = i18n.t("gui.stage_count", count=2)
        assert app.stage_help_label.winfo_viewable()
        assert app.stage_help_label.cget("text") == i18n.t("gui.stage_help")
        assert any(
            widget.winfo_viewable() and widget.cget("text") == count
            for widget in _widgets(root) if "text" in widget.keys()
        )

        # The second assigned row can still look Pending while it is locked.
        app.tree.selection_set(str(active_ids[-1]), str(staged[-1].id))
        app._on_tree_select()
        assert app.set_name_btn.instate(["!disabled"])
        with mock.patch.object(gui.simpledialog, "askstring", return_value="Next name"):
            app.name_menu.invoke(0)
        assert staged[-1].custom_name == "Next name"
        assert all(app.task_by_id[task_id].custom_name is None for task_id in active_ids)

        _finish(app, directory, run)
        root.update()
        assert not app.busy and submissions.empty()
        assert app._batch_outcome.total == len(active_ids)
        assert all(row.status == "Pending" for row in staged)
        assert not app.queue_staging.staged_ids


def _check_no_auto_start(directory, outcome):
    with _offline_app(directory) as (app, root, submissions, _settings):
        run = _begin(app, root, submissions)
        _add_draft(app, root, "201")
        _opt_in(app, root)
        if outcome == "paused":
            app.pause_btn.invoke()
            assert app.paused and run[3].is_set()
            assert i18n.t("gui.pause_help") in app.start_help_label.cget("text")
        if outcome == "cancelled":
            app.cancel_btn.invoke()
            assert run[2].is_set()
        if outcome == "item-cancelled":
            current = app.run_task_ids[0]
            app.tree.selection_set(str(current))
            app._on_tree_select()
            app.cancel_selected_btn.invoke()
            assert app.item_cancel_events[current].is_set()
        _finish(app, directory, run, outcome)
        root.update()
        assert not app.busy and submissions.empty()
        assert app.tasks[-1].status == "Pending"
        assert not app.queue_staging.staged_ids
        assert not app.stage_auto_start_var.get()


def _check_summary_modal(directory):
    with _offline_app(directory) as (app, root, submissions, _settings):
        run = _begin(app, root, submissions, keep_waiting=True)
        waiting = app.tasks[-1]
        assert waiting.status == "Pending" and waiting.id not in app.run_task_ids
        _add_draft(app, root, "201\n202")
        staged_ids = tuple(row.id for row in app.tasks[3:])
        _opt_in(app, root)
        app.summary_var.set("always")
        observed = []

        def show_summary(*_args, **_kwargs):
            _observe_nested_modal(app, root, submissions, observed)

        with mock.patch.object(gui.messagebox, "showinfo", side_effect=show_summary):
            _finish(app, directory, run)
        assert observed == [(False, True)]
        next_run = _wait_for_submission(root, submissions)
        assert next_run[0] != run[0]
        assert tuple(item[0] for item in next_run[1]) == staged_ids
        assert waiting.status == "Pending"
        assert not app.stage_auto_start_var.get()
        _add_draft(app, root, "203")
        app.summary_var.set("never")
        _finish(app, directory, next_run)
        root.update()
        assert not app.busy and submissions.empty()
        assert app.tasks[-1].status == "Pending"


def _check_pending_output(directory):
    with _offline_app(directory) as (app, root, submissions, _settings):
        run = _begin(app, root, submissions)
        _add_draft(app, root, "201")
        _opt_in(app, root)
        release = threading.Event()
        output = Path(directory) / "fixture-output.pdf"
        observed = []

        def write_output():
            assert release.wait(5)
            _write_fixture_pdf(output)
            return output

        def complete(_outcome, *, interrupted):
            if not interrupted:
                app._start_pdf_operation("pages", write_output, {"spec": "1"})

        def present_output(_title, _body, result):
            assert result == output
            _observe_nested_modal(app, root, submissions, observed)

        try:
            with (
                mock.patch.object(app, "_after_batch_complete", side_effect=complete),
                mock.patch.object(app, "_show_pdf_result", side_effect=present_output),
            ):
                _finish(app, directory, run)
                root.update()
                assert app._pdf_operation_busy and not app.busy and submissions.empty()
                release.set()
                next_run = _wait_for_submission(root, submissions)
                assert not app._pdf_operation_busy
                assert next_run[1][0][0] == app.tasks[-1].id
                assert observed == [(False, True)]
        finally:
            release.set()
        _finish(app, directory, next_run)


def _check_close(directory):
    with _offline_app(directory) as (app, root, submissions, settings):
        run = _begin(app, root, submissions)
        _add_draft(app, root, "201\n202")
        _opt_in(app, root)
        staged_ids = [row.id for row in app.tasks[2:]]
        app._on_close()
        assert app._closing and not app._destroyed and run[2].is_set()
        _finish(app, directory, run, "cancelled")
        # A debounced save may already be in flight. The Tk poll must consume
        # its completion before close can persist the cancelled and staged rows.
        deadline = time.monotonic() + 5
        while app._closing and not app._destroyed and time.monotonic() < deadline:
            root.update()
            if not app._destroyed:
                time.sleep(0.01)
        assert app._destroyed and submissions.empty()
        records = json.loads(settings.read_text(encoding="utf-8"))["queue"]
        assert [row["id"] for row in records[2:]] == staged_ids
        assert [row["status"] for row in records] == ["Cancelled", "Cancelled", "Pending", "Pending"]


def _check_relaunch(directory):
    with _offline_app(directory) as (app, root, submissions, settings):
        root.update()
        assert not app.busy and submissions.empty()
        assert not app.stage_auto_start_var.get()
        assert not app.queue_staging.staged_ids
        records = json.loads(settings.read_text(encoding="utf-8"))["queue"]
        assert [row.id for row in app.tasks] == [row["id"] for row in records]
        assert [row.status for row in app.tasks] == ["Cancelled", "Cancelled", "Pending", "Pending"]
