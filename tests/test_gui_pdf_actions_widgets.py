"""Exercise D07 through Tk, the offline scheduler and the real PDF sequence."""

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
from scribd_dwlder.gui import pdf_actions_dialog as setup
from scribd_dwlder.models import CancelledError, DownloadError, DownloadResult
from scribd_dwlder.parsing import normalize_scribd_url
from scribd_dwlder.pdf_sequence import PageExport, PartialOutputPolicy, PdfSequenceItem


def _subprocess(case, directory, *args):
    # One Tcl/Tk root per process, as in the existing widget suite.
    result = subprocess.run(
        [sys.executable, "-c", "import faulthandler, runpy, sys; "
         "faulthandler.dump_traceback_later(45); "
         "runpy.run_path(sys.argv[1])[sys.argv[2]](*sys.argv[3:])",
         str(Path(__file__).resolve()), case, str(directory), *args],
        timeout=55,
    )
    if result.returncode == 77:
        pytest.skip("No Tk display")
    result.check_returncode()


def test_pdf_setup_scope_order_targets_and_staged_start(tmp_path):
    _subprocess("_check_confirmed_sequence", tmp_path)


@pytest.mark.parametrize("mode", ["export_only", "invalid_range", "skip_missing", "existing_target"])
def test_pdf_sequence_reports_outputs_and_errors(tmp_path, mode):
    _subprocess("_check_sequence_failure", tmp_path, mode)


@pytest.mark.parametrize("action", ["cancel", "close"])
def test_pdf_sequence_cancellation_revokes_staged_start(tmp_path, action):
    _subprocess("_check_sequence_cancel", tmp_path, action)


def _write_pdf(path, label):
    path.parent.mkdir(parents=True, exist_ok=True)
    with pymupdf.open() as document:
        for index, width in enumerate((360, 420), 1):
            page = document.new_page(width=width, height=600)
            page.insert_text((54, 54), f"{label} page {index}")
        document.save(path)


def _pdf_content(path):
    with pymupdf.open(path) as document:
        return [(page.get_text().strip(), int(page.rect.width)) for page in document]


class _Downloads:
    def __init__(self, outcomes):
        self.outcomes = outcomes
        self.gates = {number: threading.Event() for number in outcomes}
        self.started = queue.Queue()
        self.originals = {}

    def __call__(self, url, target, *, progress, cancel_event, **_kwargs):
        _, number = normalize_scribd_url(url)
        self.started.put(number)
        progress(35, "Creating fixture PDF")
        if not self.gates[number].wait(12):
            raise AssertionError(f"Fixture download {number} was not released")
        if cancel_event.is_set():
            raise CancelledError()
        label = self.outcomes[number]
        if isinstance(label, DownloadError):
            raise label
        path = Path(target) / f"{label}.pdf"
        _write_pdf(path, label)
        self.originals[path] = path.read_bytes()
        return DownloadResult(path, label, 2, 0.0, 2, 0)

    def release_all(self):
        for event in self.gates.values():
            event.set()


@contextmanager
def _gui(directory, downloads, records=(), *, theme="dark"):
    folder = Path(directory)
    config = folder / "settings.json"
    config.write_text(json.dumps({
        "language": "en", "theme": theme, "shared_folder": str(folder / "downloads"),
        "pin_input": True, "queue": list(records), "advanced": {"parallel": 1},
        "preferences": {"summary": "never", "remember_queue": True, "clipboard": False},
    }), encoding="utf-8")
    os.environ["SCRIBD_CONFIG_PATH"] = str(config)
    try:
        root = gui.tk.Tk()
    except gui.tk.TclError:
        if sys.platform == "win32" or os.getenv("SCRIBD_REQUIRE_TK"):
            raise
        sys.exit(77)
    callbacks = []
    root.report_callback_exception = lambda _kind, exc, _trace: callbacks.append(exc)
    try:
        with (mock.patch.object(core, "download_document", side_effect=downloads),
              mock.patch.object(gui.ScribdDownloaderGUI, "_prefill_from_clipboard"),
              mock.patch.object(gui.messagebox, "showerror") as errors,
              mock.patch.object(gui.messagebox, "showinfo"),
              mock.patch.object(gui.messagebox, "showwarning"),
              mock.patch.object(gui.messagebox, "askyesno", return_value=True)):
            app = gui.ScribdDownloaderGUI(root)
            root.geometry("1000x710+0+0")
            # Only startup layout must settle here. Full event pumping occurs
            # in the scenario waits. An unbounded startup drain can stall on Aqua.
            root.update_idletasks()
            try:
                yield app, root, config
                assert not callbacks, callbacks
                errors.assert_not_called()
            finally:
                app.cancel_event.set()
                downloads.release_all()
                if app.worker is not None:
                    app.worker.join(4)
                    assert not app.worker.is_alive(), "Offline download did not stop"
    finally:
        try:
            root.destroy()
        except gui.tk.TclError:
            pass


def _pump_events(root):
    # Bound native event processing so a busy Aqua event queue cannot prevent
    # the scenario from detecting failure or reaching its deadline.
    for _ in range(64):
        if not root.tk.dooneevent(DONT_WAIT):
            break


def _wait(app, root, predicate, description):
    deadline = time.monotonic() + 8
    while not predicate() and not app._destroyed and time.monotonic() < deadline:
        _pump_events(root)
        time.sleep(0.005)
    assert predicate(), description


def _next_download(app, root, downloads, expected):
    _wait(app, root, lambda: not downloads.started.empty(), f"No download started for {expected}")
    assert downloads.started.get_nowait() == expected


def _add(app, root, *ids):
    app.links_text.insert("end", "\n".join(ids))
    # This fixture inserts text programmatically. Deliver its draft update
    # before invoking Add, even when Aqua still has startup events queued.
    app._draft_changed(None)
    assert app.add_btn.instate(["!disabled"])
    app.add_btn.invoke()
    _pump_events(root)


@contextmanager
def _drive_modal(exercise):
    original = setup.PdfActionsDialog.buttonbox
    handled, errors = 0, []

    def operate(dialog, deadline):
        nonlocal handled
        if dialog.grab_current() is not dialog and time.monotonic() < deadline:
            dialog.after(10, operate, dialog, deadline)
            return
        handled += 1
        try:
            assert dialog.grab_current() is dialog, "PDF actions dialog never became modal"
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

    with mock.patch.object(setup.PdfActionsDialog, "buttonbox", buttonbox):
        yield
    if errors:
        raise errors[0]
    assert handled == 1, "Expected one PDF actions dialog"


def _select_source(dialog, row_id):
    dialog._tree.selection_set(str(row_id))
    dialog._tree.event_generate("<<TreeviewSelect>>", when="now")
    assert dialog._editing == row_id


def _invoke_control(widget, caption):
    for child in widget.winfo_children():
        if "text" in child.keys() and child.cget("text") == caption and hasattr(child, "invoke"):
            child.invoke()
            return True
        if _invoke_control(child, caption):
            return True
    return False


class _SequenceGate:
    """Observe the controller's worker submission before calling the real backend."""

    def __init__(self):
        self.entered = threading.Event()
        self.release = threading.Event()
        self.finished = threading.Event()
        self.backend = pdf_sequence.run_pdf_sequence
        self.calls = []

    def __call__(self, items, **options):
        self.calls.append((items, options, threading.get_ident()))
        self.entered.set()
        try:
            if not self.release.wait(12):
                raise AssertionError("PDF sequence was not released")
            return self.backend(items, **options)
        finally:
            self.finished.set()

    @contextmanager
    def install(self):
        with mock.patch.object(pdf_sequence, "run_pdf_sequence", self):
            try:
                yield self
            finally:
                self.release.set()
                if self.entered.is_set():
                    assert self.finished.wait(7), "Offline PDF sequence did not stop"


def _assert_saved_originals(downloads):
    assert downloads.originals
    for path, original in downloads.originals.items():
        assert path.read_bytes() == original


def _check_confirmed_sequence(directory):
    folder = Path(directory)
    old = folder / "already-saved.pdf"
    _write_pdf(old, "Existing")
    old_contents = old.read_bytes()
    records = [
        {"id": 40, "url": "https://www.scribd.com/document/73041/Alpha"},
        {"id": 5, "url": "https://www.scribd.com/document/73044/Existing",
         "status": "Done", "result_path": str(old), "page_count": 2},
        {"id": 12, "url": "https://www.scribd.com/document/73042/Beta",
         "custom_dir": str(folder / "custom")},
        {"id": 29, "url": "https://www.scribd.com/document/73043/Gamma"},
    ]
    downloads = _Downloads({"73041": "Alpha", "73042": "Beta", "73043": "Gamma", "73045": "Staged"})
    export, merged = folder / "beta-extract.pdf", folder / "joined.pdf"
    with _gui(directory, downloads, records, theme="light") as (app, root, _settings):
        alpha, existing, beta, gamma = app.tasks
        app.queue_search_var.set("beta")
        app.tree.selection_set(str(beta.id))
        app.links_text.insert("end", "73046")
        _pump_events(root)
        assert app.tree.get_children() == ("12",)
        assert app.pdf_actions_btn.instate(["!disabled"])
        assert app.pdf_actions_btn.cget("text") == i18n.t("gui.d07.button")

        def cancel_setup(dialog):
            assert dialog._scope.cget("text") == i18n.t("gui.d07.disclaimer")
            _select_source(dialog, beta.id)
            dialog._tree.focus_force()
            dialog.update_idletasks()
            focus = dialog.focus_get()
            dialog._tree.event_generate("<F1>")
            assert dialog.grab_current() is dialog
            assert dialog.focus_get() is focus
            assert _invoke_control(dialog, i18n.t("help.hide"))
            assert dialog._tree.get_children() == ("40", "12", "29")
            assert dialog._confirm.instate(["disabled"])
            assert dialog._policy.get() == PartialOutputPolicy.STOP.value
            assert str(dialog.cget("background")) == str(root.cget("background"))
            assert _invoke_control(dialog, i18n.t("gui.dialog_cancel"))

        before = app.queue_state.to_records()
        with _drive_modal(cancel_setup):
            app.pdf_actions_btn.invoke()
        assert app.queue_state.to_records() == before
        assert not app.busy and downloads.started.empty()
        assert app.links_text.get("1.0", "end-1c") == "73046"
        assert not export.exists() and not merged.exists()

        def confirm_setup(dialog):
            assert dialog._tree.get_children() == ("40", "12", "29")
            assert Path(dialog._merge_path.get()) == folder / "downloads" / "merged-batch.pdf"
            _select_source(dialog, beta.id)
            suggested = Path(dialog._target.get())
            assert suggested.parent == folder / "custom" and suggested.suffix == ".pdf"
            dialog._pages.set("2-1")
            assert dialog._confirm.instate(["disabled"])
            assert dialog._feedback.cget("text") == i18n.t("gui.d07.invalid_range", label="Beta")
            dialog._pages.set("2")
            dialog._target_browse.invoke()
            assert Path(dialog._target.get()) == export
            dialog._up.invoke()
            assert dialog._tree.get_children() == ("12", "40", "29")
            _select_source(dialog, gamma.id)
            dialog._include_check.invoke()
            assert _invoke_control(dialog, i18n.t("gui.d07.merge"))
            dialog._merge_path.set(str(old))
            assert dialog._confirm.instate(["disabled"])
            assert dialog._feedback.cget("text") == i18n.t("gui.d07.target_conflict", path=old)
            dialog._merge_browse.invoke()
            assert Path(dialog._merge_path.get()) == merged
            beta_values = dialog._tree.item("12", "values")
            assert str(beta_values[0]) == "1" and beta_values[-1] == str(export)
            assert str(dialog._tree.item("40", "values")[0]) == "2"
            assert dialog._tree.item("29", "values")[2] == i18n.t("gui.d07.excluded")
            assert dialog._confirm.instate(["!disabled"])
            dialog._confirm.invoke()

        with (_SequenceGate().install() as sequence,
              mock.patch.object(setup.filedialog, "asksaveasfilename", side_effect=[str(export), str(merged)]) as save):
            with _drive_modal(confirm_setup):
                app.pdf_actions_btn.invoke()
            assert save.call_count == 2
            assert save.call_args_list[0].kwargs["initialdir"] == str(folder / "custom")
            assert app.run_task_ids == [40, 12, 29]
            assert app.links_text.get("1.0", "end-1c") == "73046"
            _next_download(app, root, downloads, "73041")
            assert not sequence.entered.is_set()
            app.links_text.delete("1.0", "end")
            _add(app, root, "73045")
            staged = app.tasks[-1]
            assert app.queue_staging.staged_ids == {staged.id}
            app.stage_auto_start_check.invoke()
            assert app.queue_staging.auto_start_enabled
            run_id = app._run_id

            downloads.gates["73041"].set()
            _next_download(app, root, downloads, "73042")
            downloads.gates["73042"].set()
            _next_download(app, root, downloads, "73043")
            assert not sequence.entered.is_set()
            downloads.gates["73043"].set()
            _wait(app, root, sequence.entered.is_set, "PDF worker never started")
            assert not app.busy and app._pdf_operation_busy
            assert app.queue_staging.pending_auto_start_run_id == run_id
            assert downloads.started.empty() and not export.exists() and not merged.exists()
            assert app.pdf_actions_btn.instate(["disabled"])
            items, options, worker_thread = sequence.calls[0]
            assert worker_thread != threading.get_ident()
            assert items == (PdfSequenceItem(beta.result_path, PageExport("2", export)),
                             PdfSequenceItem(alpha.result_path))
            assert options["merge_target"] == merged and options["policy"] is PartialOutputPolicy.STOP
            assert set(options["protected_paths"]) == {alpha.result_path, beta.result_path, gamma.result_path, old}
            assert not options["cancel"].is_set()
            before_outputs = app.queue_state.to_records()[:4]
            sequence.release.set()
            _next_download(app, root, downloads, "73045")
            assert not app._pdf_operation_busy and app._run_id == run_id + 1
            assert app.run_task_ids == [staged.id]
            assert len(sequence.calls) == 1
            assert app.queue_state.to_records()[:4] == before_outputs
            assert app.tasks[1] is existing and existing.result_path == old
            assert _pdf_content(export) == [("Beta page 2", 420)]
            assert _pdf_content(merged) == [("Beta page 2", 420), ("Alpha page 1", 360), ("Alpha page 2", 420)]

            result = app._pdf_result_dialog
            with (mock.patch.object(gui, "_open_path") as opened,
                  mock.patch.object(app, "_show_folder") as revealed):
                result.open_btn.invoke()
                result.reveal_btn.invoke()
                opened.assert_called_once_with(merged)
                revealed.assert_called_once_with(folder, merged)
            result.close_btn.invoke()
            downloads.gates["73045"].set()
            _wait(app, root, lambda: not app.busy, "Staged job did not finish")
            assert staged.status == "Done" and downloads.started.empty()
            assert len(sequence.calls) == 1
        _assert_saved_originals(downloads)
        assert old.read_bytes() == old_contents


def _check_sequence_failure(directory, mode):
    folder = Path(directory)
    outcomes = {"73101": "One", "73102": "Two", "73103": "Three"}
    if mode == "skip_missing":
        outcomes["73102"] = DownloadError("Fixture unavailable")
    downloads = _Downloads(outcomes)
    downloads.release_all()
    export, merge = folder / "export.pdf", folder / "merge.pdf"
    if mode == "existing_target":
        _write_pdf(export, "Protected target")
        original_target = export.read_bytes()
    with _gui(directory, downloads) as (app, root, _settings):
        _add(app, root, *outcomes)
        first, second, third = app.tasks
        policy = PartialOutputPolicy.SKIP_FAILED if mode == "skip_missing" else PartialOutputPolicy.STOP
        pages = "3" if mode == "invalid_range" else "2"
        selections = (setup.PdfActionSelection(first.id, PageExport(pages, export)),)
        if mode != "export_only":
            selections += (setup.PdfActionSelection(second.id), setup.PdfActionSelection(third.id))
        config = setup.PdfActionsConfig(selections, None if mode == "export_only" else merge, policy)
        real_sequence = pdf_sequence.run_pdf_sequence
        with (mock.patch.object(setup, "configure_pdf_actions", return_value=config),
              mock.patch.object(pdf_sequence, "run_pdf_sequence", wraps=real_sequence) as worker):
            app.pdf_actions_btn.invoke()
            _wait(app, root, lambda: bool(worker.call_count) and not (app.busy or app._pdf_operation_busy),
                  "PDF worker did not report its result")
        worker.assert_called_once()
        items = worker.call_args.args[0]
        if mode == "export_only":
            assert items == (PdfSequenceItem(first.result_path, PageExport("2", export)),)
            assert all(row.status == "Done" for row in app.tasks)
            assert app.status_label.cget("text") == i18n.t("gui.d07.finished")
            assert _pdf_content(export) == [("One page 2", 420)] and not merge.exists()
            with mock.patch.object(gui, "_open_path") as opened:
                app._pdf_result_dialog.open_btn.invoke()
                opened.assert_called_once_with(export)
            _assert_saved_originals(downloads)
            return
        assert [item.source for item in items] == [first.result_path, second.result_path, third.result_path]
        assert app.status_label.cget("text") == i18n.t("gui.d07.finished_errors")
        activity = app._activity_history.text()
        if mode == "skip_missing":
            assert second.status == "Failed" and items[1].source is None
            assert _pdf_content(export) == [("One page 2", 420)]
            assert _pdf_content(merge) == [("One page 2", 420), ("Three page 1", 360), ("Three page 2", 420)]
            assert i18n.t("gui.d07.source_failure", position=2, error=i18n.t("gui.merge_skip_unsaved")) in activity
            with mock.patch.object(gui, "_open_path") as opened:
                app._pdf_result_dialog.open_btn.invoke()
                opened.assert_called_once_with(merge)
        else:
            assert not merge.exists() and getattr(app, "_pdf_result_dialog", None) is None
            if mode == "invalid_range":
                assert not export.exists()
                assert i18n.t("pages.out_of_range", page=3, count=2) in activity
            else:
                assert export.read_bytes() == original_target
                assert i18n.t("gui.d07.result_target_exists", path=export) in activity
        _assert_saved_originals(downloads)


def _check_sequence_cancel(directory, action):
    folder = Path(directory)
    output = folder / "export.pdf"
    downloads = _Downloads({"73201": "Original", "73202": "Waiting"})
    with _gui(directory, downloads) as (app, root, settings):
        _add(app, root, "73201")
        first = app.tasks[0]
        config = setup.PdfActionsConfig((setup.PdfActionSelection(first.id, PageExport("1", output)),),
                                       None, PartialOutputPolicy.STOP)
        with (_SequenceGate().install() as sequence,
              mock.patch.object(setup, "configure_pdf_actions", return_value=config)):
            app.pdf_actions_btn.invoke()
            _next_download(app, root, downloads, "73201")
            _add(app, root, "73202")
            waiting = app.tasks[-1]
            app.stage_auto_start_check.invoke()
            assert app.queue_staging.auto_start_enabled
            run_id = app._run_id
            downloads.gates["73201"].set()
            _wait(app, root, sequence.entered.is_set, "PDF worker did not reach its cancellation gate")
            assert app.queue_staging.pending_auto_start_run_id == run_id
            cancel = sequence.calls[0][1]["cancel"]
            if action == "close":
                app._on_close()
                assert app._closing and not app._destroyed and root.winfo_exists()
            else:
                assert app.cancel_btn.instate(["!disabled"])
                assert app.cancel_btn.cget("text") == i18n.t("gui.d07.cancel_button")
                app.cancel_btn.invoke()
                assert app.cancel_btn.instate(["disabled"])
            assert cancel.is_set()
            assert app._pdf_operation_busy, "Cancellation must wait for worker acknowledgement"
            assert app.queue_staging.pending_auto_start_run_id is None
            assert downloads.started.empty()
            sequence.release.set()
            if action == "close":
                _wait(app, root, lambda: app._destroyed, "Window did not close after the worker settled")
                saved = json.loads(settings.read_text(encoding="utf-8"))["queue"]
                assert [(row["id"], row["status"]) for row in saved] == [(first.id, "Done"), (waiting.id, "Pending")]
                assert saved[0]["result_path"] == str(first.result_path)
            else:
                _wait(app, root, lambda: not app._pdf_operation_busy, "Cancellation did not settle")
                assert app.status_label.cget("text") == i18n.t("gui.d07.cancelled")
                assert app.pdf_actions_btn.instate(["!disabled"])
                assert not app._destroyed
            assert waiting.status == "Pending" and app._run_id == run_id
            assert len(sequence.calls) == 1 and downloads.started.empty()
            assert not output.exists() and getattr(app, "_pdf_result_dialog", None) is None
        _assert_saved_originals(downloads)
