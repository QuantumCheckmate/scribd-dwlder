"""D09 offline journeys across the real scheduler, Tk, and local PDF worker."""

from __future__ import annotations

import json
import os
import queue
import subprocess
import sys
import threading
import time
from _tkinter import DONT_WAIT
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

import pymupdf
import pytest

from scribd_dwlder import core, i18n, pdf_sequence
from scribd_dwlder.gui import application as gui
from scribd_dwlder.gui import pdf_dialogs
from scribd_dwlder.gui.bulk_name_dialog import BulkNameDialog
from scribd_dwlder.gui.pdf_actions_dialog import PdfActionsDialog
from scribd_dwlder.gui.pdf_dialogs import MergeDialog, PageRangeDialog
from scribd_dwlder.gui.queue_transfer_dialog import QueueTransferDialog
from scribd_dwlder.gui_queue_transfer import decode_queue_transfer
from scribd_dwlder.models import CancelledError, DownloadError, DownloadResult
from scribd_dwlder.parsing import normalize_scribd_url
from scribd_dwlder.pdf_sequence import (
    PageExport,
    PartialOutputPolicy,
    PdfSequenceItem,
    run_pdf_sequence,
)


def _run_tk_case(case, directory):
    # Tk is created once per subprocess, including when reopening settings.
    result = subprocess.run(
        [sys.executable, "-c", "import faulthandler, runpy, sys; "
         "faulthandler.dump_traceback_later(45); "
         "runpy.run_path(sys.argv[1])[sys.argv[2]](sys.argv[3])",
         str(Path(__file__).resolve()), case, str(directory)],
        timeout=55,
    )
    if result.returncode == 77:
        pytest.skip("No Tk display")
    result.check_returncode()


def test_staged_failure_diagnostics_and_recovery_across_restart(tmp_path):
    _run_tk_case("_failed_run", tmp_path)
    _run_tk_case("_recover_run", tmp_path)


def test_confirmed_pdf_actions_before_staged_auto_start(tmp_path):
    _run_tk_case("_ordered_outputs", tmp_path)


def test_reopen_locate_export_and_merge_filtered_sources(tmp_path):
    _run_tk_case("_locate_export_merge", tmp_path)
    _run_tk_case("_verify_relinked_profile", tmp_path)


def _write_pdf(path, label):
    path.parent.mkdir(parents=True, exist_ok=True)
    with pymupdf.open() as pdf:
        for page, width in ((1, 360), (2, 420)):
            pdf.new_page(width=width, height=600).insert_text((54, 54), f"{label} page {page}")
        pdf[0].insert_link({
            "kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(50, 45, 160, 60),
            "page": 1, "to": pymupdf.Point(54, 54),
        })
        pdf.set_metadata({"title": label})
        pdf.set_toc([[1, f"{label} start", 1], [2, f"{label} details", 2]])
        pdf.save(path)


def _pdf_content(path):
    with pymupdf.open(path) as pdf:
        return [(page.get_text().strip(), int(page.rect.width)) for page in pdf]


def _pdf_links(path):
    with pymupdf.open(path) as pdf:
        return [(index, link["page"]) for index, page in enumerate(pdf)
                for link in page.get_links() if link["kind"] == pymupdf.LINK_GOTO]


def _pdf_outline(path):
    with pymupdf.open(path) as pdf:
        return pdf.get_toc()


def _pump_events(root):
    # A busy native event queue must not keep the waits from checking deadlines.
    for _ in range(64):
        if not root.tk.dooneevent(DONT_WAIT):
            break


@pytest.mark.parametrize("queue_exhausted", [True, False])
def test_journey_event_pump_returns_when_idle_or_busy(queue_exhausted):
    root = mock.Mock()
    if queue_exhausted:
        root.tk.dooneevent.side_effect = [1, 0]
    else:
        root.tk.dooneevent.return_value = 1
    _pump_events(root)
    assert root.tk.dooneevent.call_args_list == [mock.call(DONT_WAIT)] * (2 if queue_exhausted else 64)


def _wait(root, condition, description):
    deadline = time.monotonic() + 7
    while time.monotonic() < deadline:
        if condition():
            return
        _pump_events(root)
        time.sleep(0.005)
    assert condition(), description


def _saved_queue(settings):
    return json.loads(settings.read_text(encoding="utf-8")).get("queue", [])


def _wait_for_autosave(app, root, description):
    autosave = app._settings_autosave
    _wait(root, lambda: autosave.failure is not None or (
        autosave.in_flight is None and autosave.dirty_generation is None
    ), description)
    assert autosave.failure is None, (description, autosave.failure)


class _SyntheticDownloads:
    def __init__(self, labels):
        self.labels = labels
        self.gates = {number: threading.Event() for number in labels}
        self.started = queue.Queue()
        self.errors = []

    def next_started(self, root, document_id):
        # Destination validation can dispatch the download only after Tk
        # receives a worker result. Keep pumping while waiting for the start.
        _wait(root, lambda: not self.started.empty(), f"Document {document_id} did not start")
        return self.started.get_nowait()

    def __call__(self, url, target, *, output_name, progress, cancel_event, **_options):
        _, number = normalize_scribd_url(url)
        if number not in self.labels:
            self.errors.append(number)
            raise AssertionError(f"Unexpected synthetic document {number}")
        self.started.put((number, output_name))
        progress(31, "Preparing synthetic pages")
        if not self.gates[number].wait(12):
            raise AssertionError(f"Synthetic download {number} was never released")
        if cancel_event.is_set():
            raise CancelledError()
        label = self.labels[number]
        if isinstance(label, Exception):
            raise label
        path = Path(target) / f"{output_name or label}.pdf"
        _write_pdf(path, label)
        return DownloadResult(path, label, 2, 0.0, 2, 0)


def _stop_synthetic_downloads(app, root, downloads):
    def launch_pending():
        return getattr(app, "_destination_launch", None) is not None

    try:
        if not app._destroyed and app.worker is None and launch_pending():
            _wait(root, lambda: app.worker is not None or not launch_pending(),
                  "Destination validation did not settle during fixture cleanup")
    finally:
        if not app._destroyed and launch_pending():
            app.cancel_download()
        app.cancel_event.set()
        for gate in downloads.gates.values():
            gate.set()
        worker = app.worker
        if worker is not None:
            worker.join(4)
            assert not worker.is_alive(), "Synthetic scheduler did not stop"


@contextmanager
def _offline_gui(directory, downloads):
    folder = Path(directory)
    settings = folder / "settings.json"
    if not settings.exists():
        settings.write_text(json.dumps({
            "language": "en", "shared_folder": str(folder / "sources"), "pin_input": True,
            "advanced": {"parallel": 1},
            "preferences": {"sound": False, "flash": False, "open_folder": False,
                            "summary": "never", "clipboard": False, "remember_queue": True},
        }), encoding="utf-8")
    os.environ["SCRIBD_CONFIG_PATH"] = str(settings)
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    callbacks = []
    root.report_callback_exception = lambda _kind, error, _trace: callbacks.append(error)
    try:
        with (
            mock.patch.object(core, "download_document", side_effect=downloads),
            mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"),
            mock.patch.object(gui.messagebox, "showerror") as errors,
            mock.patch.object(gui.messagebox, "showwarning"),
            mock.patch.object(gui.messagebox, "showinfo"),
            mock.patch.object(gui.messagebox, "askyesno", return_value=True),
        ):
            app = gui.ScribdDownloaderGUI(root)
            root.geometry("1000x710+0+0")
            root.update_idletasks()
            try:
                yield app, root, settings
                assert not callbacks, callbacks
                assert not downloads.errors, downloads.errors
                errors.assert_not_called()
            finally:
                _stop_synthetic_downloads(app, root, downloads)
    finally:
        try:
            root.destroy()
        except gui.tk.TclError:
            pass


def _add(app, root, text):
    app.links_text.insert("end", text)
    # Sync the fixture's programmatic insert before using the Add button.
    app._draft_changed(None)
    assert app.add_btn.instate(["!disabled"])
    app.add_btn.invoke()
    _pump_events(root)


def _select(app, root, *rows):
    app.tree.selection_set(*(str(row.id) for row in rows))
    app._on_tree_select()
    _pump_events(root)


@contextmanager
def _drive_dialog(dialog_type, exercise):
    """Drive an actual modal after its constructor takes the Tk grab."""
    original = dialog_type.buttonbox
    handled, errors = 0, []

    def operate(dialog, deadline):
        nonlocal handled
        if dialog.grab_current() is not dialog and time.monotonic() < deadline:
            dialog.after(10, operate, dialog, deadline)
            return
        handled += 1
        try:
            assert dialog.grab_current() is dialog, "Review dialog did not become modal"
            exercise(dialog)
        except Exception as exc:
            errors.append(exc)
        finally:
            if dialog.winfo_exists():
                dialog.cancel()

    def buttonbox(dialog):
        original(dialog)
        # Pass the dialog as an argument so the polling closure cannot retain it.
        dialog.after(10, operate, dialog, time.monotonic() + 4)

    with mock.patch.object(dialog_type, "buttonbox", buttonbox):
        yield
    if errors:
        raise errors[0]
    assert handled == 1, f"Expected one {dialog_type.__name__}"


def _confirm_bulk_name(app, pattern):
    observed = []

    def exercise(dialog):
        dialog.pattern.set(pattern)
        assert dialog.confirm.instate(["!disabled"])
        observed.extend(dialog.rows.get_children())
        dialog.confirm.invoke()

    with _drive_dialog(BulkNameDialog, exercise):
        app._preview_bulk_names()
    return observed


FAILURE_URL = "https://scribd.com/document/82010/Offline-Private-Fixture"
FAILURE_PATH = "/synthetic diagnostics/Private Report.pdf"
FAILURE = f'Synthetic fetch failed for {FAILURE_URL}\nDestination "{FAILURE_PATH}"'


def _failed_run(directory):
    downloads = _SyntheticDownloads({"82010": DownloadError(FAILURE)})
    with _offline_gui(directory, downloads) as (app, root, settings):
        _add(app, root, FAILURE_URL)
        failed = app.tasks[0]
        app.download_btn.invoke()
        assert downloads.next_started(root, "82010") == ("82010", None)
        _add(app, root, "82010\nhttps://scribd.com/doc/82020/Waiting-Atlas\n82030")
        waiting, hidden = app.tasks[1:]
        assert app.queue_staging.staged_ids == {waiting.id, hidden.id}
        assert app.run_task_ids == [failed.id]
        assert i18n.t("gui.stage_import_summary", added=2, duplicates=1, rejected=0) in (
            app._activity_history.text()
        )

        _select(app, root, waiting, hidden)
        app.queue_search_var.set("atlas")
        _pump_events(root)
        assert app.tree.get_children() == (str(waiting.id),)
        assert app.tree.selection() == (str(waiting.id),)
        assert _confirm_bulk_name(app, "{index} {title} {id}") == [str(waiting.id)]
        assert waiting.custom_name == "1 Waiting Atlas 82020" and hidden.custom_name is None
        app.stage_auto_start_check.invoke()
        assert app.queue_staging.auto_start_enabled
        _wait_for_autosave(app, root, "The staged name was not autosaved during the active run")
        assert any(
            row["id"] == waiting.id and row["custom_name"] == waiting.custom_name
            for row in _saved_queue(settings)
        )
        assert app.busy and downloads.started.empty()

        downloads.gates["82010"].set()
        _wait(root, lambda: not app.busy, "Failed run never settled")
        assert (failed.status, waiting.status, hidden.status) == ("Failed", "Pending", "Pending")
        assert app._batch_outcome.failed == (failed.id,) and app._batch_outcome.total == 1
        assert downloads.started.empty()
        assert app.tree.get_children() == (str(waiting.id),)

        app._review_outcome_failure(failed.id)
        assert app.details.task is failed
        assert FAILURE in app.details.text.get("1.0", "end")
        assert not app.queue_search_var.get()
        if not app.activity_visible:
            app.activity_toggle_btn.invoke()
        app.activity_errors_check.invoke()
        app.activity_selected_check.invoke()
        log = app.log_text.get("1.0", "end")
        assert "Synthetic fetch failed" in log and "Waiting Atlas" not in log
        with (mock.patch.object(root, "clipboard_clear"),
              mock.patch.object(root, "clipboard_append") as copied):
            app.redact_log_btn.invoke()
            copied.assert_called_once()
        support_copy = copied.call_args.args[0]
        assert "Synthetic fetch failed" in support_copy
        assert "Offline-Private-Fixture" not in support_copy and "Private Report.pdf" not in support_copy
        assert "[redacted URL]" in support_copy and "[redacted path]" in support_copy
        app.details.close()
        app._on_close()
        _wait(root, lambda: app._destroyed, "Close did not flush the queue")
        records = _saved_queue(settings)
        assert [row["id"] for row in records] == [failed.id, waiting.id, hidden.id]
        assert records[0]["error"] == FAILURE
        assert records[1]["custom_name"] == waiting.custom_name


def _recover_run(directory):
    downloads = _SyntheticDownloads({"82011": "Recovered"})
    with _offline_gui(directory, downloads) as (app, root, settings):
        failed, waiting, hidden = app.tasks
        ids = [row.id for row in app.tasks]
        assert [row.status for row in app.tasks] == ["Failed", "Pending", "Pending"]
        assert failed.error == FAILURE and waiting.custom_name == "1 Waiting Atlas 82020"
        assert not app.busy and not app.stage_auto_start_var.get() and downloads.started.empty()
        app.queue_search_var.set("82010")
        _select(app, root, failed)
        app._show_details()
        assert app.details.task is failed
        # Preserve inspector focus across repair. The visible ID changes.
        app.queue_search_var.set("")
        with mock.patch.object(gui.simpledialog, "askstring", return_value="82011"):
            app.details.buttons["edit_link"].invoke()
        assert failed.url.endswith("/82011") and failed.error == FAILURE
        app.details.buttons["retry_one"].invoke()
        assert downloads.next_started(root, "82011") == ("82011", None)
        downloads.gates["82011"].set()
        _wait(root, lambda: not app.busy, "Retried document never settled")
        assert failed.status == "Done" and failed.error is None
        assert _pdf_content(failed.result_path) == [("Recovered page 1", 360), ("Recovered page 2", 420)]
        assert waiting.status == hidden.status == "Pending" and downloads.started.empty()
        app._on_close()
        _wait(root, lambda: app._destroyed, "Recovered queue did not flush")
        records = _saved_queue(settings)
        assert [row["id"] for row in records] == ids
        assert records[0]["result_path"] == str(failed.result_path)


def _locate_export_merge(directory):
    folder = Path(directory)
    old = folder / "old" / "Report.pdf"
    moved = folder / "archive" / old.name
    companion = folder / "Companion.pdf"
    unrelated = folder / "Hidden.pdf"
    for path, label in ((old, "Report"), (companion, "Companion"), (unrelated, "Hidden")):
        _write_pdf(path, label)
    moved.parent.mkdir()
    old.rename(moved)
    settings = folder / "settings.json"
    settings.write_text(json.dumps({
        "language": "en", "shared_folder": str(folder), "next_task_id": 70,
        "preferences": {"remember_queue": True, "clipboard": False},
        "queue": [
            {"id": task_id, "url": url, "status": "Done", "result_path": str(path), "page_count": 1}
            for task_id, url, path in (
                (40, "https://www.scribd.com/doc/82310/Project-Report", old),
                (12, "https://www.scribd.com/doc/82320/Project-Companion", companion),
                (25, "https://www.scribd.com/doc/82330/Other", unrelated),
            )
        ],
    }), encoding="utf-8")

    downloads = _SyntheticDownloads({})
    exported, merged = folder / "exported.pdf", folder / "combined.pdf"
    originals = {path: path.read_bytes() for path in (moved, companion, unrelated)}
    with _offline_gui(directory, downloads) as (app, root, profile):
        report, support, hidden = app.tasks
        assert report.status == "Missing" and report.result_path == old
        assert app._download_targets() == []
        _select(app, root, report)
        assert app._selected_tasks() == [report]
        assert not app.busy and not app._pdf_operation_busy
        # Export is omitted from the selection controls for a missing source.
        # Its widget state separately tracks whether an operation is active.
        assert app.export_pages_btn not in app._selection_controls
        app._show_details()

        with mock.patch.object(gui.filedialog, "askopenfilename", return_value=str(moved)) as locate:
            assert app.details.buttons["locate_pdf"].instate(["!disabled"])
            app.details.buttons["locate_pdf"].invoke()
            locate.assert_called_once()
        _wait(root, lambda: report.status == "Done" and not app._pdf_operation_busy,
              "Located source never became available")
        assert (report.id, report.result_path, report.page_count) == (40, moved, 2)
        _wait_for_autosave(app, root, "The relink was not autosaved while the app was open")
        assert _saved_queue(profile)[0]["result_path"] == str(moved)
        app.details.close()
        queue_before_outputs = app.queue_state.to_records()

        def review_pages(dialog):
            assert dialog.source == moved and dialog.page_count == 2
            dialog.spec.set("3")
            assert dialog.save.instate(["disabled"])
            dialog.spec.set("2,1,2")
            assert dialog.feedback.cget("text") == i18n.t("gui.pages_selection_count", count=3)
            dialog.save.invoke()

        _select(app, root, report)
        with (
            _drive_dialog(PageRangeDialog, review_pages),
            mock.patch.object(gui.filedialog, "asksaveasfilename", return_value=str(exported)) as save,
        ):
            assert app._selected_tasks() == [report]
            assert app.export_pages_btn in app._selection_controls
            assert app.export_pages_btn.instate(["!disabled"])
            app.export_pages_btn.invoke()
            _wait(root, lambda: not app._pdf_operation_busy and exported.is_file(),
                  "Page export did not finish")
            save.assert_called_once()
        assert _pdf_content(exported) == [("Report page 2", 420), ("Report page 1", 360), ("Report page 2", 420)]
        assert _pdf_links(exported) == [(1, 0)]
        assert app.queue_state.to_records() == queue_before_outputs

        _select(app, root, report, support, hidden)
        app.queue_search_var.set("project")
        _pump_events(root)
        assert app.tree.get_children() == ("40", "12")
        assert set(app.tree.selection()) == {"40", "12"}
        app.tree.move("12", "", 0)

        def review_merge(dialog):
            assert [(item.row_id, item.path, item.bookmark) for item in dialog.sources] == [
                (40, moved, "Report"), (12, companion, "Companion"),
            ]
            assert not dialog.preview.skipped
            dialog.down.invoke()
            assert dialog.rows.get_children() == ("12", "40")
            dialog.browse.invoke()
            assert dialog.save.instate(["disabled"]), "An original source was accepted as the target"
            dialog.browse.invoke()
            assert dialog.save.instate(["!disabled"])
            dialog.save.invoke()

        with (
            _drive_dialog(MergeDialog, review_merge),
            mock.patch.object(pdf_dialogs.filedialog, "asksaveasfilename", side_effect=[str(moved), str(merged)]) as save,
        ):
            assert app.merge_btn.instate(["!disabled"])
            app.merge_btn.invoke()
            _wait(root, lambda: not app._pdf_operation_busy and merged.is_file(), "Merge did not finish")
            assert save.call_count == 2
        assert _pdf_content(merged) == _pdf_content(companion) + _pdf_content(moved)
        assert _pdf_links(merged) == [(0, 1), (2, 3)]
        assert _pdf_outline(merged) == [
            [1, "Companion", 1], [2, "Companion start", 1], [3, "Companion details", 2],
            [1, "Report", 3], [2, "Report start", 3], [3, "Report details", 4],
        ]
        assert all(path.read_bytes() == previous for path, previous in originals.items())
        assert app.queue_state.to_records() == queue_before_outputs
        assert downloads.started.empty()
        app._on_close()
        _wait(root, lambda: app._destroyed, "Close did not flush the relinked profile")
        assert [row["id"] for row in _saved_queue(profile)] == [40, 12, 25]
        assert _saved_queue(profile)[0]["result_path"] == str(moved)


def _verify_relinked_profile(directory):
    downloads = _SyntheticDownloads({})
    with _offline_gui(directory, downloads) as (app, root, settings):
        assert [row.id for row in app.tasks] == [40, 12, 25]
        assert all(row.status == "Done" for row in app.tasks)
        assert app.tasks[0].result_path == Path(directory) / "archive" / "Report.pdf"
        assert app.tasks[0].page_count == 2
        assert app._next_task_id == 70
        assert not app.busy and downloads.started.empty()
        assert _saved_queue(settings)[0]["result_path"] == str(app.tasks[0].result_path)
        app._on_close()
        _wait(root, lambda: app._destroyed, "Reopened profile did not close")


def _ordered_outputs(directory):
    """Confirm PDF actions and keep staged and transferred rows outside that run."""
    folder = Path(directory)
    downloads = _SyntheticDownloads({"82110": "Alpha", "82120": "Beta", "82130": "Next"})
    output_gate = threading.Event()
    output_started = threading.Event()
    merged = folder / "ordered.pdf"
    exported = folder / "beta-pages.pdf"
    incoming = folder / "incoming.json"
    incoming.write_text(json.dumps({
        "format": "scribd-dwlder-queue", "version": 1,
        "rows": [{"url": "82130"}, {"url": "82140", "custom_dir": str(folder / "unapproved")}],
    }), encoding="utf-8")
    with _offline_gui(directory, downloads) as (app, root, settings):
        _add(app, root, "82110\n82120")
        alpha, beta = app.tasks
        _select(app, root, beta)
        app._move_selected("top")
        assert app.tasks == [beta, alpha]
        app.links_text.insert("end", "82130")
        app._draft_changed(None)

        def confirm_actions(dialog):
            assert dialog._tree.get_children() == (str(beta.id), str(alpha.id))
            assert dialog._tree.selection() == (str(beta.id),)
            assert not dialog._merge.get()
            assert dialog._policy.get() == PartialOutputPolicy.STOP.value
            assert dialog._confirm.instate(["disabled"])
            dialog._pages.set("2,1,2")
            dialog._target.set(str(exported))
            # Confirm a PDF order different from the download order.
            dialog._down.invoke()
            assert dialog._tree.get_children() == (str(alpha.id), str(beta.id))
            dialog._merge.set(True)
            dialog._merge_path.set(str(merged))
            assert dialog._confirm.instate(["!disabled"])
            dialog._confirm.invoke()

        def gated_sequence(*args, **kwargs):
            output_started.set()
            assert output_gate.wait(12), "The PDF worker was never released"
            result = run_pdf_sequence(*args, **kwargs)
            assert result.merged == merged and not result.failures and not result.cancelled
            return result

        with mock.patch.object(pdf_sequence, "run_pdf_sequence", side_effect=gated_sequence) as sequence:
            try:
                with _drive_dialog(PdfActionsDialog, confirm_actions):
                    assert app.pdf_actions_btn.instate(["!disabled"])
                    app.pdf_actions_btn.invoke()
                assert downloads.next_started(root, "82120") == ("82120", None)
                assert app.tasks == [beta, alpha]
                assert app.links_text.get("1.0", "end-1c") == "82130"
                assert app.add_btn.instate(["!disabled"])
                app.add_btn.invoke()
                _pump_events(root)
                next_row = app.tasks[-1]
                app.stage_auto_start_check.invoke()
                assert app.queue_staging.auto_start_enabled and app.run_task_ids == [beta.id, alpha.id]

                def confirm_transfer(dialog):
                    assert dialog.table.get_children() == ("1", "2")
                    assert dialog.table.set("1", "status") == i18n.t("gui.transfer_review_existing")
                    assert dialog.table.set("2", "id") == "82140"
                    assert dialog.use_imported.instate(["!selected"])
                    dialog.confirm.invoke()

                with (
                    mock.patch.object(gui.filedialog, "askopenfilename", return_value=str(incoming)),
                    _drive_dialog(QueueTransferDialog, confirm_transfer),
                ):
                    assert app.queue_transfer_btn.instate(["!disabled"])
                    app.queue_transfer_menu.invoke(0)
                imported = app.tasks[-1]
                assert imported.url.endswith("/82140") and imported.custom_dir is None
                assert app.queue_staging.staged_ids == {next_row.id, imported.id}

                downloads.gates["82120"].set()
                assert downloads.next_started(root, "82110") == ("82110", None)
                sequence.assert_not_called()
                downloads.gates["82110"].set()
                _wait(root, output_started.is_set, "Post-download PDF operation never started")
                assert app._pdf_operation_busy and not app.busy
                assert app.queue_transfer_btn.instate(["disabled"])
                assert next_row.status == "Pending" and downloads.started.empty()
                assert not merged.exists() and not exported.exists()
                assert [task_id for task_id, _path in app._batch_outcome.saved] == [beta.id, alpha.id]
                paths = dict(app._batch_outcome.saved)
                args, kwargs = sequence.call_args
                assert args == ((
                    PdfSequenceItem(paths[alpha.id]),
                    PdfSequenceItem(paths[beta.id], PageExport("2,1,2", exported)),
                ),)
                assert kwargs["merge_target"] == merged and kwargs["policy"] is PartialOutputPolicy.STOP
                assert set(kwargs["protected_paths"]) >= set(paths.values())
                records_before_pdf = app.queue_state.to_records()[:2]
                sources_before_pdf = {path: path.read_bytes() for path in paths.values()}
            finally:
                output_gate.set()

            assert downloads.next_started(root, "82130") == ("82130", None)
            assert app.busy and app.run_task_ids == [next_row.id]
            assert not app._pdf_operation_busy
            sequence.assert_called_once()
            assert _pdf_content(exported) == [("Beta page 2", 420), ("Beta page 1", 360), ("Beta page 2", 420)]
            assert _pdf_content(merged) == [("Alpha page 1", 360), ("Alpha page 2", 420)] + _pdf_content(exported)
            assert _pdf_links(merged) == [(0, 1), (3, 2)]
            assert app.queue_state.to_records()[:2] == records_before_pdf
            assert all(path.read_bytes() == value for path, value in sources_before_pdf.items())
            with (mock.patch.object(gui, "_open_path") as opened,
                  mock.patch.object(app, "_show_folder") as revealed):
                app._pdf_result_dialog.open_btn.invoke()
                app._pdf_result_dialog.reveal_btn.invoke()
                opened.assert_called_once_with(merged)
                revealed.assert_called_once_with(merged.parent, merged)
            downloads.gates["82130"].set()
            _wait(root, lambda: not app.busy, "Staged download never settled")
            assert next_row.status == "Done" and downloads.started.empty()
            assert imported.status == "Pending" and not (folder / "unapproved").exists()
            outgoing = folder / "outgoing.json"
            app.queue_search_var.set("82140")
            with mock.patch.object(gui.filedialog, "asksaveasfilename", return_value=str(outgoing)):
                app._export_queue()
            assert [entry.document_id for entry in decode_queue_transfer(outgoing.read_bytes())] == [
                "82120", "82110", "82130", "82140",
            ]
            app._on_close()
            _wait(root, lambda: app._destroyed, "Close did not flush the staged and imported rows")
            records = _saved_queue(settings)
            assert [row["id"] for row in records] == [beta.id, alpha.id, next_row.id, imported.id]
            assert [row["status"] for row in records] == ["Done", "Done", "Done", "Pending"]
            assert records[-1]["custom_dir"] is None


def test_gui_pdf_sequence_matches_cli_page_and_merge_order(tmp_path, monkeypatch):
    """Compare shared behavior using the CLI entry point and real PDF processing."""
    from scribd_dwlder import cli

    downloads = _SyntheticDownloads({"82110": "Alpha", "82120": "Beta"})
    for gate in downloads.gates.values():
        gate.set()
    monkeypatch.setattr(core, "download_document", downloads)
    cli_folder = tmp_path / "cli"
    cli_merged = tmp_path / "cli-merged.pdf"
    gui_merged = tmp_path / "gui-merged.pdf"
    language = i18n.get_language()
    try:
        assert cli.main([
            "82120", "82110", "--quiet", "--output", str(cli_folder),
            "--pages", "2,1,2", "--merge", str(cli_merged),
        ]) == 0
    finally:
        i18n.set_language(language)

    sources = (cli_folder / "Beta.pdf", cli_folder / "Alpha.pdf")
    originals = {source: source.read_bytes() for source in sources}
    result = run_pdf_sequence(tuple(
        PdfSequenceItem(path, PageExport("2,1,2", tmp_path / f"copy-{path.name}")) for path in sources
    ), merge_target=gui_merged, protected_paths=sources)
    assert result.merged == gui_merged and not result.failures
    expected = [(f"{label} page {page}", width) for label in ("Beta", "Alpha")
                for page, width in ((2, 420), (1, 360), (2, 420))]
    assert _pdf_content(gui_merged) == _pdf_content(cli_merged) == expected
    assert _pdf_links(gui_merged) == _pdf_links(cli_merged) == [(1, 0), (4, 3)]
    assert _pdf_outline(gui_merged) == _pdf_outline(cli_merged) == [
        [1, "Beta", 1], [2, "Beta start", 2], [3, "Beta details", 1],
        [1, "Alpha", 4], [2, "Alpha start", 5], [3, "Alpha details", 4],
    ]
    assert all(path.read_bytes() == value for path, value in originals.items())
