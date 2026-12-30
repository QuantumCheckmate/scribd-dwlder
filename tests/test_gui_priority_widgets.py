"""Offline D04 integration checks with one real Tk root per subprocess."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from _tkinter import DONT_WAIT
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

import pytest

from scribd_dwlder import i18n
from scribd_dwlder.gui import application as gui
from scribd_dwlder.gui.bulk_name_dialog import BulkNameDialog
from scribd_dwlder.gui_state import QueueTask


@pytest.mark.parametrize("case", ["_check_priority", "_check_bulk_names"])
def test_queue_priority_widgets(tmp_path, case):
    result = subprocess.run(
        [sys.executable, "-c", "import faulthandler, runpy, sys; "
         "faulthandler.dump_traceback_later(50); "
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
    shared = folder / "output"
    settings.write_text(
        json.dumps({"language": "en", "shared_folder": str(shared)}), encoding="utf-8",
    )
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
        root.geometry("1000x690+0+0")
        root.update()
        yield app, root, shared, settings
    finally:
        root.destroy()


def _add_rows(app, root, *rows):
    for row in rows:
        app.queue_state.add_task(row)
        app._insert_task_row(row)
    app._update_queue_controls()
    root.update()


def _menu_command(menu, label):
    return next(
        index for index in range(menu.index("end") + 1)
        if menu.type(index) == "command" and menu.entrycget(index, "label") == label
    )


def _wait_for_saved_order(app, root):
    autosave = app._settings_autosave
    deadline = time.monotonic() + 7
    while autosave.failure is None and (autosave.in_flight is not None or autosave.dirty_generation is not None):
        if time.monotonic() >= deadline:
            pytest.fail("Queue priority autosave did not settle")
        for _ in range(64):
            if not root.tk.dooneevent(DONT_WAIT):
                break
        time.sleep(0.005)
    assert autosave.failure is None, autosave.failure


def _check_priority(directory):
    with _offline_app(directory) as (app, root, _, settings):
        # Use a title term that cannot collide with pytest's numbered path.
        rows = (
            QueueTask(40, "93140"),
            QueueTask(20, "https://scribd.com/doc/81120/Fixture-Visible"),
            QueueTask(70, "93170"),
            QueueTask(10, "https://scribd.com/doc/81110/Fixture-Visible"),
            QueueTask(60, "https://scribd.com/doc/81160/Fixture-Visible"),
            QueueTask(90, "https://scribd.com/doc/81190/Fixture-Visible", status="Cancelled"),
            QueueTask(50, "93150", status="Failed"),
        )
        _add_rows(app, root, *rows)
        tree = app.tree
        tree.selection_set("70", "10", "90", "20")
        tree.focus("10")
        app.queue_search_var.set("fixture visible")
        root.update()
        assert tree.get_children() == ("20", "10", "60", "90")
        assert set(tree.selection()) == {"20", "10", "90"}

        # Display order is deliberately different from canonical order.
        tree.move("10", "", 0)
        for move, expected in (
            ("up", [20, 40, 10, 70, 60, 90, 50]),
            ("down", [40, 20, 70, 10, 60, 90, 50]),
            ("top", [20, 10, 40, 70, 60, 90, 50]),
        ):
            menu = app._populate_tree_menu()
            command = _menu_command(menu, i18n.t(f"gui.queue_move_{move}"))
            assert menu.entrycget(command, "state") == "normal"
            menu.invoke(command)
            root.update()
            assert [row.id for row in app.tasks] == expected
            assert tree.get_children() == ("20", "10", "60", "90")
            assert set(tree.selection()) == {"20", "10", "90"}
            assert tree.focus() == "10"
            assert all(app.task_by_id[row.id] is row for row in rows)

        app.queue_search_var.set("")
        root.update()
        assert tree.get_children() == ("20", "10", "40", "70", "60", "90", "50")
        assert set(tree.selection()) == {"20", "10", "90"}
        _wait_for_saved_order(app, root)
        saved = json.loads(settings.read_text(encoding="utf-8"))
        assert [row["id"] for row in saved["queue"]] == [20, 10, 40, 70, 60, 90, 50]

        app.queue_search_var.set("fixture visible")
        root.update()
        with mock.patch.object(app, "_worker") as worker:
            app.start_download(queued_only=True)
            deadline = time.monotonic() + 5
            while app.worker is None and time.monotonic() < deadline:
                app._dispatch_events()
                time.sleep(0.005)
            assert app.worker is not None
            app.worker.join(timeout=5)
            assert not app.worker.is_alive()
            worker.assert_called_once()
            assert [item[0] for item in worker.call_args.args[0]] == [20, 10, 40, 70, 60]
            assert list(app.run_task_ids) == [20, 10, 40, 70, 60]
            # Pending rows already assigned to a run cannot be moved.
            app._move_selected("down")
            assert [row.id for row in app.tasks] == [20, 10, 40, 70, 60, 90, 50]


def _check_bulk_names(directory):
    with _offline_app(directory) as (app, root, shared, _):
        shared.mkdir(exist_ok=True)
        existing = shared / "Duplicate.pdf"
        existing.write_bytes(b"existing output")
        first = QueueTask(12, "https://scribd.com/doc/81230/%C3%89tude-%E6%BC%A2", custom_name="Before A")
        # Queue search includes output folders. Keep pytest's numbered path out of this row.
        hidden = QueueTask(32, "92919", custom_dir="hidden-output", custom_name="Hidden")
        second = QueueTask(5, "81550", custom_name="Before B")
        other = QueueTask(19, "81777", custom_name="Unselected")
        _add_rows(app, root, first, hidden, second, other)
        app.tree.selection_set("5", "32", "12")
        app.queue_search_var.set("81")
        root.update()
        assert set(app.tree.selection()) == {"12", "5"}
        assert app.tree.get_children() == ("12", "5", "19")
        app.tree.move("5", "", 0)

        def exercise(dialog):
            assert dialog.rows.get_children() == ("12", "5")
            assert dialog.bind("<Return>") == ""
            dialog.pattern.set("{unknown}")
            assert dialog.confirm.instate(["disabled"])
            assert dialog.feedback.cget("text") == i18n.t("gui.bulk_name_invalid_pattern")
            assert not dialog.rows.get_children()
            dialog.pattern.set("...")
            assert dialog.confirm.instate(["disabled"])
            assert dialog.feedback.cget("text") == i18n.t("gui.bulk_name_unusable")
            dialog.pattern.set("Duplicate")
            assert dialog.confirm.instate(["!disabled"])
            for iid in ("12", "5"):
                assert dialog.rows.set(iid, "filename") == "Duplicate.pdf"
                assert i18n.t("gui.bulk_name_duplicate") in dialog.rows.set(iid, "notes")
            assert i18n.t("gui.bulk_name_title_fallback") in dialog.rows.set("5", "notes")
            dialog.rows.selection_set("5")
            dialog.rows.event_generate("<<TreeviewSelect>>")
            assert Path(dialog.path.get()) == existing
            assert [first.custom_name, second.custom_name] == ["Before A", "Before B"]

        seen = []
        issues = []
        original_buttonbox = BulkNameDialog.buttonbox

        def buttonbox(dialog):
            original_buttonbox(dialog)

            def operate():
                # Wait for the modal loop to take its grab before closing.
                if dialog.grab_current() != dialog:
                    dialog.after(10, operate)
                    return
                try:
                    seen.append(dialog)
                    match len(seen):
                        case 1:
                            exercise(dialog)
                            dialog.cancel()
                        case 2:
                            dialog.pattern.set("{index} {title} {id}")
                            assert dialog.rows.set("12", "filename") == "1 Étude 漢 81230.pdf"
                            assert dialog.rows.set("5", "filename") == "2 scribd-document-81550 81550.pdf"
                            assert dialog.confirm.instate(["!disabled"])
                            dialog.confirm.invoke()
                        case 3:
                            dialog.pattern.set("")
                            assert i18n.t("gui.bulk_name_default") in dialog.rows.set("12", "notes")
                            assert dialog.confirm.instate(["!disabled"])
                            dialog.confirm.invoke()
                        case _:
                            pytest.fail("Unexpected bulk name dialog")
                except (Exception, pytest.fail.Exception) as exc:
                    issues.append(exc)
                    dialog.cancel()

            dialog.after(10, operate)

        def open_preview(expected_visits):
            app._preview_bulk_names()
            if issues:
                raise issues[0]
            assert len(seen) == expected_visits

        with mock.patch.object(BulkNameDialog, "buttonbox", buttonbox):
            original = app.queue_state.to_records()
            open_preview(1)
            assert seen[-1].result is None
            assert app.queue_state.to_records() == original
            open_preview(2)
            assert [row.task_id for row in seen[-1].result] == [12, 5]
            assert first.custom_name == "1 Étude 漢 81230"
            assert second.custom_name == "2 scribd-document-81550 81550"
            assert set(app.tree.selection()) == {"12", "5"}
            open_preview(3)
            assert all(row.custom_name is None for row in seen[-1].result)
            assert first.custom_name is second.custom_name is None

        assert hidden.custom_name == "Hidden" and other.custom_name == "Unselected"
        assert [row.id for row in app.tasks] == [12, 32, 5, 19]
        assert list(shared.iterdir()) == [existing]
        assert existing.read_bytes() == b"existing output"
