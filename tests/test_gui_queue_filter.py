"""Offline regression coverage for the queue filter and its action boundaries."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

import pytest

from scribd_dwlder import i18n
from scribd_dwlder.gui import application as gui
from scribd_dwlder.gui_state import (
    BatchDoneEvent,
    ItemProgressEvent,
    ItemResultEvent,
    ItemStatusEvent,
    QueueTask,
)
from scribd_dwlder.models import BatchDownloadItem, BatchDownloadSummary, DownloadResult

MODES = ("all", "failed", "cancelled", "active", "saved")


@pytest.mark.parametrize("case", ["_check_search", "_check_actions", "_check_worker_events"])
def test_queue_filter(tmp_path, case):
    # Use one root per process, following the GUI widget suite on Windows.
    result = subprocess.run(
        [sys.executable, "-c", "import faulthandler, pathlib, runpy, sys; "
         "faulthandler.dump_traceback_later(50); "
         "sys.path.insert(0, str(pathlib.Path(sys.argv[1]).parent)); "
         "runpy.run_path(sys.argv[1])[sys.argv[2]](sys.argv[3])",
         str(Path(__file__).resolve()), case, str(tmp_path)],
        timeout=60,
    )
    if result.returncode == 77:
        pytest.skip("No Tk display")
    result.check_returncode()


@contextmanager
def _offline_app(directory):
    folder = Path(directory)
    settings = folder / "settings.json"
    settings.write_text(json.dumps({"language": "en", "shared_folder": str(folder)}),
                        encoding="utf-8")
    os.environ["SCRIBD_CONFIG_PATH"] = str(settings)
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    try:
        with mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"):
            app = gui.ScribdDownloaderGUI(root)
        root.geometry("1000x688+0+0")
        yield app, root, folder
    finally:
        root.destroy()


def _add_rows(app, root, *rows):
    for row in rows:
        app.queue_state.add_task(row)
        app._insert_task_row(row)
    app._update_queue_controls()
    root.update()


def _choose_status(app, root, mode):
    app.queue_filter.current(MODES.index(mode))
    app.queue_filter.event_generate("<<ComboboxSelected>>")
    root.update()


def _assert_visible(app, *ids):
    assert app.tree.get_children() == tuple(map(str, ids))
    assert app.queue_visible_label.cget("text") == i18n.t(
        "gui.queue_filter_count", visible=len(ids), total=len(app.tasks),
    )


def _check_search(directory):
    with _offline_app(directory) as (app, root, folder):
        _add_rows(
            app, root,
            QueueTask(20, "https://www.scribd.com/document/71240/Field-Notes",
                      status="Done", result_path=folder / "Archive" / "Survey-v2.pdf"),
            QueueTask(8, "https://www.scribd.com/document/98105/Soil-Notes",
                      custom_dir=str(folder / "Laboratory"), status="Failed"),
            QueueTask(17, "31561", status="Cancelled"),
            QueueTask(5, "48279", status="Running"),
            QueueTask(12, "23091"),
        )
        _assert_visible(app, 20, 8, 17, 5, 12)
        app.tree.focus_force()
        root.update()
        assert root.focus_get() is app.tree
        app.tree.event_generate("<Control-f>")
        root.update()
        search = root.focus_get()
        assert search is not None and str(search.cget("textvariable")) == str(app.queue_search_var)
        search.insert(0, "fIELD notes")
        root.update()
        _assert_visible(app, 20)

        for query, ids in (
            ("71240", (20,)), ("survey-V2.pdf", (20,)), ("ARCHIVE", (20,)),
            ("laboratory", (8,)), ("soil 98105", (8,)), ("notes", (20, 8)),
            ("notes 31561", ()),
        ):
            app.queue_search_var.set(query)
            root.update()
            _assert_visible(app, *ids)

        app.queue_search_var.set("notes")
        _choose_status(app, root, "failed")
        _assert_visible(app, 8)
        for language in i18n.LANGUAGES:
            app.set_language(language)
            root.update()
            assert tuple(app.queue_filter.cget("values")) == tuple(
                i18n.t(f"gui.queue_filter_{mode}") for mode in MODES
            )
            assert app.queue_filter.current() == MODES.index("failed")
            _assert_visible(app, 8)

        app.queue_search_var.set("")
        for mode, ids in (
            ("cancelled", (17,)), ("active", (5,)), ("saved", (20,)),
            ("all", (20, 8, 17, 5, 12)),
        ):
            _choose_status(app, root, mode)
            _assert_visible(app, *ids)


def _write_queue_pdf(path):
    # Same generated offline PDF fixture as the fidelity checks.
    from test_pdf_fidelity import _write_pdf

    _write_pdf(path, 1)
    return path


def _check_actions(directory):
    with _offline_app(directory) as (app, root, folder):
        hidden, first, second = (
            _write_queue_pdf(folder / name)
            for name in ("hidden.pdf", "visible-1.pdf", "visible-2.pdf")
        )
        _add_rows(app, root, QueueTask(40, "81900"),
                  QueueTask(20, "81901", status="Done", result_path=hidden),
                  QueueTask(15, "81902", status="Done", result_path=first),
                  QueueTask(99, "81903", status="Failed"),
                  QueueTask(10, "81904", status="Done", result_path=second))
        canonical = app.queue_state.to_records()
        tree = app.tree
        tree.selection_set("20", "15", "10")
        tree.focus("20")
        app.queue_search_var.set("visible")
        root.update()
        _assert_visible(app, 15, 10)
        assert tree.selection() == ("15", "10")
        assert tree.focus() != "20"
        assert app.clear_btn.cget("text") == i18n.t("gui.queue_wide_clear")
        assert app.remove_finished_btn.cget("text") == i18n.t("gui.queue_wide_remove_finished")

        # Reordering the view must leave the merge order in the queue's order.
        tree.move("10", "", 0)

        with mock.patch.object(app, "_start_pdf_operation") as start:
            assert app.merge_btn.instate(["!disabled"])
            app.merge_btn.invoke()
            start.assert_called_once()
            operation, inspect, *_ = start.call_args.args
            assert operation == "merge_preview"
            preview = inspect()
            assert [source.row_id for source in preview.sources] == [15, 10]
            assert preview.protected_paths == (first, second)
            start.reset_mock()
            app.queue_search_var.set("visible-1")
            root.update()
            assert tree.selection() == ("15",)
            assert app.merge_btn.instate(["disabled"])
            app._merge_selected()
            start.assert_not_called()
        assert app.queue_state.to_records() == canonical

        app.queue_search_var.set("")
        _assert_visible(app, 40, 20, 15, 99, 10)
        assert tree.selection() == ("15",)
        assert app.clear_btn.cget("text") == i18n.t("gui.clear")
        tree.move("10", "", 0)
        tree.selection_set("20", "99")
        tree.focus("20")
        _choose_status(app, root, "failed")
        _assert_visible(app, 99)
        app._append_draft("81905")
        app._update_start_controls()
        for language in i18n.LANGUAGES:
            app.set_language(language)
            root.update()
            assert i18n.t("gui.start_scope_draft") in app.start_help_label.cget("text")
            assert i18n.t("gui.start_scope_filtered") in app.start_help_label.cget("text")
            assert app.queued_only_btn.instate(["!disabled"])
        original_draft = app.links_text.get("1.0", "end-1c")
        with mock.patch.object(app, "_start_tasks") as start:
            app.queued_only_btn.invoke()
            assert [row.id for row in start.call_args.args[0]] == [40]
        assert app.links_text.get("1.0", "end-1c") == original_draft
        assert tree.selection() == ("99",)
        assert tree.focus() != "20"
        tree.focus_force()
        root.update()
        tree.event_generate("<Delete>")
        root.update()
        _assert_visible(app)
        assert app.queue_state.to_records() == [row for row in canonical if row["id"] != 99]
        assert all(path.is_file() for path in (hidden, first, second))
        _choose_status(app, root, "all")
        _assert_visible(app, 40, 20, 15, 10)
        assert not tree.selection()


def _check_worker_events(directory):
    with _offline_app(directory) as (app, root, folder):
        first = QueueTask(42, "10141")
        second = QueueTask(12, "10142")
        third = QueueTask(32, "10143")
        _add_rows(app, root, first, second, third)
        run_id = app._run_id = 1
        app.run_task_ids = [42, 12, 32]
        app.item_cancel_events = {key: threading.Event() for key in app.run_task_ids}
        app._set_busy(True)
        app._set_queue_filter("active")
        _assert_visible(app)

        def deliver(*events):
            for event in events:
                app.queue.put(event)
            app._dispatch_events()
            root.update()

        deliver(ItemStatusEvent(run_id, 12, "started"))
        _assert_visible(app, 12)
        deliver(ItemProgressEvent(run_id, 42, 35, "working"))
        _assert_visible(app, 42, 12)
        app.tree.selection_set("42", "12")
        app.tree.focus("42")

        path = _write_queue_pdf(folder / "completed.pdf")
        saved = BatchDownloadItem(first.url, directory,
                                  result=DownloadResult(path, "Complete", 1, 0.1, 1, 0))
        cancelled = BatchDownloadItem(second.url, directory, cancelled=True)
        failed = BatchDownloadItem(third.url, directory, error="offline fixture failure")
        deliver(ItemResultEvent(run_id, 42, saved))
        _assert_visible(app, 12)
        assert app.tree.selection() == ("12",) and app.tree.focus() != "42"

        _choose_status(app, root, "failed")
        _assert_visible(app)
        assert not app.tree.selection()
        deliver(BatchDoneEvent(run_id, BatchDownloadSummary([saved, cancelled, failed], 0.1)))
        _assert_visible(app, 32)
        assert not app.busy
        assert [row.status for row in app.tasks] == ["Done", "Cancelled", "Failed"]
        for mode, ids in (("cancelled", (12,)), ("saved", (42,)), ("all", (42, 12, 32))):
            _choose_status(app, root, mode)
            _assert_visible(app, *ids)
        assert not app.tree.selection()
