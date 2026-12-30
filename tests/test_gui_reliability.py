from __future__ import annotations

import queue
import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from scribd_dwlder import gui_state
from scribd_dwlder.core import DownloadError, DownloadOptions
from scribd_dwlder.gui import application as gui
from scribd_dwlder.gui import controller
from scribd_dwlder.gui.destination_validation import DestinationFailure
from scribd_dwlder.gui_staging import QueueStaging
from scribd_dwlder.models import BatchDownloadItem, BatchDownloadSummary, DownloadResult


class Variable:
    def __init__(self, value: str) -> None:
        self.value = value
        self.set = mock.Mock(side_effect=self._set)

    def _set(self, value: str) -> None:
        self.value = value

    def get(self) -> str:
        return self.value


class ThreadHarness:
    created: list[ThreadHarness] = []

    def __init__(self, *args, **kwargs) -> None:
        self.args = args
        self.kwargs = kwargs
        self.target = kwargs.get("target")
        self.start = mock.Mock()
        type(self).created.append(self)

    def run_target(self):
        return self.target(*self.kwargs.get("args", ()), **self.kwargs.get("kwargs", {}))


class GuiReliabilityTests(unittest.TestCase):
    def setUp(self) -> None:
        ThreadHarness.created.clear()
        self.root = mock.Mock()
        self.root.winfo_exists.return_value = True
        self.root.after.return_value = "next-poll"

    def make_gui(self) -> gui.ScribdDownloaderGUI:
        app = gui.ScribdDownloaderGUI.__new__(gui.ScribdDownloaderGUI)
        app.root = self.root
        app.queue = queue.Queue()
        app.busy = False
        app._pdf_operation_busy = False
        app._pdf_operation_id = 0
        app._run_id = 0
        app.queue_view = gui.QueueView()
        app.run_task_ids = []
        app.progress = {}
        app.percent_label = mock.Mock()
        app.item_cancel_events = {}
        app._closing = False
        app._poll_after_id = "old-poll"
        app.sound_var = Variable(False)
        app.flash_var = Variable(False)
        app.summary_var = Variable("never")
        app.open_when_finished_var = Variable(False)
        app.status_label = mock.Mock()
        return app

    def test_progress_clamps_and_late_updates_leave_terminal_rows_untouched(self):
        app = self.make_gui()
        task = gui_state.QueueTask(1, "123")
        app.task_by_id = {1: task}
        app._refresh_task_row = mock.Mock()
        app._handle_item_status(1, "started")
        self.assertEqual(task.status, "Running")
        app._handle_item_progress(1, -5, "begin")
        self.assertEqual(task.progress, 0)
        app._handle_item_progress(1, 101, "end")
        self.assertEqual(task.progress, 100)
        task.status = "Done"
        for key in (1, 99):
            app._handle_item_status(key, "late")
            app._handle_item_progress(key, 30, "late")
        self.assertEqual((task.status, task.message, task.progress), ("Done", "end", 100))
        self.assertEqual(app._refresh_task_row.call_count, 3)

    def test_terminal_close_cannot_reschedule_or_dispatch_again(self):
        app = self.make_gui()
        app._destroyed = False
        app._dispatch_events = mock.Mock(side_effect=lambda: setattr(app, "_destroyed", True))
        app._poll_queue()
        app._poll_queue()
        app._dispatch_events.assert_called_once()
        self.root.after.assert_not_called()
        self.assertIsNone(app._poll_after_id)

    def test_retry_and_restart_are_disjoint_and_explicit(self):
        app = self.make_gui()
        app.tasks = [gui_state.QueueTask(i, str(i), status=status) for i, status in
                     enumerate(("Pending", "Failed", "Done", "Cancelled", "Failed"), 1)]
        app._start_tasks = mock.Mock()
        app._retry_failed()
        app._start_tasks.assert_called_once_with([app.tasks[1], app.tasks[4]])
        app._restart_cancelled()
        app._start_tasks.assert_called_with([app.tasks[3]])
        app._selected_tasks = mock.Mock(return_value=app.tasks[1:4])
        app.start_selected_download()
        app._start_tasks.assert_called_with([app.tasks[1], app.tasks[3]])
        app.busy = True
        app._retry_failed()
        app._restart_cancelled()
        self.assertEqual(app._start_tasks.call_count, 3)

    def test_requested_cancellation_waits_for_result_and_allows_late_success(self):
        app = self.make_gui()
        app.busy = True
        app.cancel_event = threading.Event()
        app.tasks = [gui_state.QueueTask(i, str(i), status=status) for i, status in
                     enumerate(("Running", "Pending", "Pending", "Done"), 1)]
        app.item_cancel_events = {i: threading.Event() for i in (1, 2)}
        app._selected_tasks = mock.Mock(return_value=app.tasks)
        app._refresh_task_row = app._update_queue_controls = mock.Mock()
        app._append_log_key = mock.Mock()
        app._cancel_selected_downloads()
        self.assertTrue(all(event.is_set() for event in app.item_cancel_events.values()))
        self.assertEqual(app._cancellable_tasks(app.tasks), [])
        self.assertEqual([task.status for task in app.tasks],
                         ["Running", "Pending", "Pending", "Done"])
        app._append_log_key.assert_not_called()
        result = DownloadResult(Path("saved.pdf"), "Saved", 1, 0.1, 1, 0)
        app._handle_item_result(1, BatchDownloadItem("123", ".", result=result))
        app._handle_item_result(2, BatchDownloadItem("234", ".", cancelled=True))
        self.assertEqual([task.status for task in app.tasks],
                         ["Done", "Cancelled", "Pending", "Done"])

    def test_live_results_before_last_job_and_no_duplicate_summary(self):
        app = self.make_gui()
        app.busy = True
        app.paused = False
        app.cancel_event = threading.Event()
        app.run_task_ids = [41, 56, 80]
        app.item_cancel_events = {i: threading.Event() for i in app.run_task_ids}
        app.tasks = [gui_state.QueueTask(i, str(i * 10)) for i in app.run_task_ids]
        app.tree = mock.Mock()
        app.tree.selection.return_value = ("56",)
        app.tree.identify_row.return_value = "56"
        app.progress = {}
        app.status_label = app.percent_label = mock.Mock()
        app._refresh_task_row = app._update_queue_controls = mock.Mock()
        app._update_footer_buttons = app._set_status_key = mock.Mock()
        app._append_log_key = mock.Mock()
        app._append_log = app._append_log_factory = mock.Mock()
        app._after_batch_complete = mock.Mock()
        app._set_busy = mock.Mock(side_effect=lambda value: setattr(app, "busy", value))
        third_started = threading.Event()
        release = threading.Event()

        def download(url, folder, **kwargs):
            if url.endswith("410"):
                kwargs["progress"](25, "Looking for pages")
                raise DownloadError("Sample error")
            if url.endswith("800"):
                third_started.set()
                if not release.wait(10):
                    raise DownloadError("timed out waiting for test")
            path = folder / (url.split("/")[-1] + ".pdf")
            path.write_bytes(b"fixture")
            return DownloadResult(path, "Sample", 4, 1.0, 4, 0)

        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch("scribd_dwlder.core.download_document", side_effect=download),
            mock.patch.object(gui, "_open_path") as opened,
            mock.patch.object(gui.messagebox, "showwarning") as warning,
        ):
            worker = threading.Thread(target=app._worker, args=(
                [(t.id, t.url, None, None) for t in app.tasks], folder,
                DownloadOptions(max_parallel=1), app.cancel_event, threading.Event(),
                dict(app.item_cancel_events), app._run_id,
            ))
            worker.start()
            try:
                self.assertTrue(third_started.wait(10))
                app._dispatch_events()
                failed, saved, running = app.tasks
                self.assertEqual((failed.status, failed.error), ("Failed", "Sample error"))
                self.assertEqual((saved.status, saved.page_count), ("Done", 4))
                self.assertGreater(saved.size_mb, 0)
                self.assertEqual(running.status, "Running")
                self.assertEqual(list(app.item_cancel_events), [80])
                self.assertTrue(app.busy)
                warning.assert_not_called()
                app._open_pdf()
                app._on_tree_double_click(mock.Mock(y=5))
                # Windows TEMP may use an 8.3 alias while the worker resolves the folder.
                self.assertEqual(opened.call_count, 2)
                for call in opened.call_args_list:
                    self.assertTrue(call.args[0].samefile(Path(folder) / "560.pdf"))
                late = BatchDownloadItem("bad", folder, error="stale")
                app.queue.put(gui_state.ItemResultEvent(-1, 80, late))
                app.queue.put(gui_state.ItemResultEvent(0, 56, late))
                app.queue.put(gui_state.ItemProgressEvent(0, 56, 23, "late"))
                app._dispatch_events()
                self.assertEqual((saved.status, running.status), ("Done", "Running"))
            finally:
                release.set()
                worker.join(10)
            self.assertFalse(worker.is_alive())
            app._dispatch_events()
            warning.assert_not_called()
            self.assertEqual(app._batch_outcome.failed, (41,))
            self.assertEqual([task_id for task_id, _ in app._batch_outcome.saved], [56, 80])
            self.assertFalse(app.busy)
            self.assertEqual(app.tasks[2].status, "Done")
            logged = [call.args[0] for call in app._append_log_key.call_args_list]
            self.assertEqual(logged.count("gui.saved_log"), 2)
            self.assertEqual(logged.count("gui.failed_log"), 1)

    def test_summary_recovers_a_missed_result_after_cancel_request(self):
        app = self.make_gui()
        app.tasks = [gui_state.QueueTask(41, "123", status="Cancelled")]
        app.run_task_ids = [41]
        app.item_cancel_events = {41: threading.Event()}
        app.item_cancel_events[41].set()
        app._set_busy = app._refresh_task_row = mock.Mock()
        app._update_queue_controls = app._update_footer_buttons = mock.Mock()
        app.status_label = app._append_log_key = mock.Mock()
        app._append_log_factory = mock.Mock()
        result = DownloadResult(Path("saved.pdf"), "Saved", 1, 0.1, 1, 0)
        item = BatchDownloadItem("123", ".", result=result)
        app._handle_batch_done(BatchDownloadSummary([item], 0.1, cancelled=True))
        self.assertEqual(app.progress["value"], 100)
        self.assertEqual(app.tasks[0].status, "Done")
        self.assertEqual(app.last_pdf, result.path)
        self.assertEqual(app.item_cancel_events, {})

    def test_worker_tags_every_batch_event_with_run_id(self) -> None:
        app = self.make_gui()
        summary = object()

        def download(_operation, _jobs, _folder, **kwargs):
            kwargs["item_progress"](1, 25.0, "working")
            kwargs["status"](1, "working")
            kwargs["log"](1, "log line")
            kwargs["progress"](1, 1, 25.0, "working")
            kwargs["item_result"](1, BatchDownloadItem("123", "output", error="sample"))
            return summary

        with mock.patch("scribd_dwlder.batch.schedule", side_effect=download):
            app._worker(
                [(41, "https://www.scribd.com/document/123", None, None)],
                str(Path("output")),
                DownloadOptions(),
                threading.Event(),
                threading.Event(),
                {},
                7,
            )

        events = []
        while not app.queue.empty():
            events.append(app.queue.get_nowait())
        self.assertEqual(
            [type(event) for event in events],
            [
                gui_state.ItemProgressEvent,
                gui_state.ItemStatusEvent,
                gui_state.LogEvent,
                gui_state.BatchProgressEvent,
                gui_state.ItemResultEvent,
                gui_state.BatchDoneEvent,
            ],
        )
        self.assertTrue(all(event.run_id == 7 for event in events))
        self.assertIs(events[-1].summary, summary)

    def test_poll_ignores_stale_events_and_survives_bad_event(self) -> None:
        app = self.make_gui()
        app.busy = True
        app._run_id = 2
        app._handle_item_status = mock.Mock()
        app._handle_item_progress = mock.Mock(side_effect=ValueError("bad event"))
        app._append_log = mock.Mock()
        app._append_log_key = mock.Mock()
        app.queue.put(
            gui_state.ItemStatusEvent(run_id=1, task_id=41, message="stale")
        )
        app.queue.put(
            gui_state.ItemProgressEvent(
                run_id=2, task_id=41, percent=10.0, message="current"
            )
        )
        app.queue.put(gui_state.LogEvent(run_id=2, message="still processed", task_id=41))

        app._poll_queue()

        app._handle_item_status.assert_not_called()
        app._handle_item_progress.assert_called_once_with(41, 10.0, "current")
        app._append_log.assert_any_call("still processed", run_id=2, task_id=41)
        app._append_log_key.assert_called_once()
        self.root.after.assert_called_once_with(80, app._poll_queue)

    def test_terminal_handler_failure_does_not_leave_gui_busy(self) -> None:
        app = self.make_gui()
        app.busy = True
        app._run_id = 2
        task = gui_state.QueueTask(id=41, url="one", status="Running")
        app.task_by_id = {41: task}
        app.run_task_ids = [41]
        # The real handler finalizes the run before it reads the summary.
        app._refresh_task_row = mock.Mock()
        app._set_status_text = mock.Mock()
        app._set_busy = mock.Mock(side_effect=lambda value: setattr(app, "busy", value))
        app._update_queue_controls = mock.Mock()
        app._update_footer_buttons = mock.Mock()
        summary = mock.Mock()
        type(summary).items = mock.PropertyMock(side_effect=ValueError("terminal failure"))
        app.queue.put(gui_state.BatchDoneEvent(run_id=2, summary=summary))

        app._poll_queue()

        self.assertFalse(app.busy)
        self.assertEqual(task.status, "Failed")
        self.assertIn("terminal failure", task.error)
        self.root.after.assert_called_once_with(80, app._poll_queue)

    def test_poll_does_not_reschedule_after_root_is_destroyed(self) -> None:
        app = self.make_gui()
        self.root.winfo_exists.return_value = False

        app._poll_queue()

        self.root.after.assert_not_called()
        self.assertIsNone(app._poll_after_id)

    def test_close_during_nested_dialog(self):
        for outcome in ("done", "error", "cancelled", "new", "decline", "pdf", "conflict"):
            with self.subTest(outcome=outcome):
                self.root.reset_mock()
                app = self.make_gui()
                app.busy = True
                app.run_task_ids = []
                app.cancel_download = mock.Mock()
                app._save_settings = mock.Mock(return_value=outcome != "conflict")

                def finish(*args, app=app):
                    app.busy = False

                app._handle_batch_done = app._handle_batch_error = finish
                app._handle_batch_cancelled = finish

                def dialog(*args, app=app, outcome=outcome, **kwargs):
                    app._on_close()
                    app.queue.put(gui_state.BatchCancelledEvent(run_id=-1))
                    app.queue.put({
                        "error": gui_state.BatchErrorEvent(run_id=0, message="failed", details=None),
                        "cancelled": gui_state.BatchCancelledEvent(run_id=0),
                    }.get(outcome, gui_state.BatchDoneEvent(run_id=0, summary=None)))
                    app._poll_queue()
                    if outcome == "new":
                        app._run_id += 1
                        app.busy = True
                    app._pdf_operation_busy = outcome == "pdf"
                    return outcome != "decline"

                with mock.patch.object(gui.messagebox, "askyesno", side_effect=dialog):
                    app._on_close()
                app.cancel_download.assert_not_called()
                if outcome == "pdf":
                    self.root.destroy.assert_not_called()
                    app._pdf_operation_busy = False
                    app._finish_pending_close()
                if outcome in ("new", "decline", "conflict"):
                    self.root.destroy.assert_not_called()
                else:
                    app._on_close()
                    self.root.destroy.assert_called_once_with()
                    app._save_settings.assert_called_once_with(on_exit=True)
                self.assertFalse(app._closing)

    def test_busy_close_cancels_and_waits_for_terminal_completion(self) -> None:
        app = self.make_gui()
        app.busy = True
        app.cancel_download = mock.Mock()
        app._save_settings = mock.Mock(return_value=True)

        with mock.patch.object(gui.messagebox, "askyesno", return_value=True):
            app._on_close()

        self.assertTrue(app._closing)
        app.cancel_download.assert_called_once_with()
        app._save_settings.assert_not_called()
        self.root.after_cancel.assert_not_called()
        self.root.destroy.assert_not_called()

        app._finish_pending_close()
        app._save_settings.assert_not_called()
        app.busy = False
        app._finish_pending_close()
        app._save_settings.assert_called_once_with(on_exit=True)
        self.root.after_cancel.assert_called_once_with("old-poll")
        self.root.destroy.assert_called_once_with()

    def test_close_can_be_aborted_when_settings_save_fails(self) -> None:
        app = self.make_gui()
        app._save_settings = mock.Mock(return_value=False)

        app._on_close()

        self.assertFalse(app._closing)
        self.root.after_cancel.assert_not_called()
        self.root.destroy.assert_not_called()

    def test_settings_save_false_and_exceptions_are_surfaced(self) -> None:
        app = self.make_gui()
        app._collect_settings = mock.Mock(return_value={"queue": []})
        cases = (
            (False, None),
            (None, OSError("disk full")),
        )
        for result, exception in cases:
            with self.subTest(result=result, exception=exception):
                with (
                    mock.patch.object(
                        gui.settings_store,
                        "save_settings",
                        return_value=result,
                        side_effect=exception,
                    ),
                    mock.patch.object(gui.messagebox, "showerror") as showerror,
                ):
                    self.assertFalse(app._save_settings())
                showerror.assert_called_once()
                self.assertNotEqual(showerror.call_args.args[1], "gui.settings_save_error")

    def test_settings_conflict_requires_explicit_overwrite_choice(self) -> None:
        app = self.make_gui()
        app._collect_settings = mock.Mock(return_value={"queue": []})
        app._settings_revision = "stale"
        conflict = gui.settings_store.SettingsConflictError("changed")

        with (
            mock.patch.object(
                gui.settings_store,
                "save_settings",
                side_effect=[conflict, True],
            ) as save,
            mock.patch.object(gui.messagebox, "askyesno", return_value=True),
        ):
            self.assertTrue(app._save_settings())
        self.assertEqual(save.call_count, 2)
        self.assertNotIn("expected_revision", save.call_args_list[-1].kwargs)

        with (
            mock.patch.object(
                gui.settings_store, "save_settings", side_effect=conflict
            ) as save,
            mock.patch.object(gui.messagebox, "askyesno", return_value=False),
        ):
            self.assertFalse(app._save_settings())
        save.assert_called_once()

    def test_document_identity_blocks_pastes_without_erasing_history(self):
        app = self.make_gui()
        app.tasks = []
        app.tree = mock.Mock()
        app.links_text = mock.Mock()
        app.shared_folder_var = Variable("output")
        app._refresh_task_row = app._set_status_key = mock.Mock()
        app._update_queue_controls = app._update_footer_buttons = mock.Mock()
        app._append_log_key = mock.Mock()
        records = [{"url": "123", "status": "Failed", "error": "reason", "custom_name": "A"},
                   {"url": "bad legacy record"}, {"url": "123", "custom_dir": "historical"}]
        self.assertEqual(app._restore_queue(records), 3)
        history = app.queue_state.to_records()
        app.links_text.get.return_value = "https://ro.scribd.com/doc/123/title"
        self.assertEqual(app._add_links_from_box(), 0)
        app.links_text.get.return_value = ("https://scribd.com/document/456/title\n123\n"
                                           "https://scribd.com/doc/789/title\n456")
        self.assertEqual(app._add_links_from_box(), 2)
        self.assertEqual(app.queue_state.to_records()[:3], history)
        app.queue_state.remove([1])
        app.links_text.get.return_value = "https://www.scribd.com/document/123"
        self.assertEqual(app._add_links_from_box(), 0)
        app.queue_state.remove([3])
        self.assertEqual(app._add_links_from_box(), 1)

    def test_restore_queue_does_not_truncate_after_500_items(self) -> None:
        app = self.make_gui()
        app.tasks = []
        app.task_by_id = {}
        app._next_task_id = 1
        app.tree = mock.Mock()
        app.shared_folder_var = Variable("output")
        app.last_pdf = None
        app._refresh_task_row = mock.Mock()
        app._append_log_key = mock.Mock()
        app._set_status_key = mock.Mock()
        records = [
            {"id": index, "url": f"https://www.scribd.com/document/{1000 + index}"}
            for index in range(1, 502)
        ]

        restored = app._restore_queue(records)

        self.assertEqual(restored, 501)
        self.assertEqual(len(app.tasks), 501)
        self.assertEqual(app.tasks[-1].id, 501)
        self.assertEqual(app.tree.insert.call_count, 501)

    def make_destination_gui(self, shared_folder, *tasks):
        app = self.make_gui()
        app.tasks = list(tasks)
        app.queue_staging = QueueStaging(app.queue_state)
        app._destination_launch = None
        app.shared_folder_var = Variable(str(shared_folder))
        app._set_busy = mock.Mock(side_effect=lambda busy: setattr(app, "busy", busy))
        app._advanced_options = mock.Mock(return_value=DownloadOptions(max_parallel=1))
        app._refresh_task_row = mock.Mock()
        app._show_processed = mock.Mock()
        app._set_status_key = mock.Mock()
        app._append_log_key = mock.Mock()
        app._queue_state_changed = mock.Mock()
        return app

    def test_custom_only_run_does_not_validate_shared_folder(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            shared = Path(temp_dir) / "missing" / "shared"
            task = gui_state.QueueTask(
                id=1,
                url="https://www.scribd.com/document/123",
                custom_dir=temp_dir,
            )
            app = self.make_destination_gui(shared, task)

            with mock.patch.object(controller.threading, "Thread", ThreadHarness):
                app._start_tasks([task])
                app._start_tasks([task])
                self.assertEqual(len(ThreadHarness.created), 1)
                check = ThreadHarness.created[0]
                check.start.assert_called_once_with()
                check.run_target()
                checked = app.queue.get_nowait()
                self.assertIsInstance(checked, gui_state.DestinationCheckedEvent)
                self.assertEqual(checked.run_id, app._run_id)
                self.assertEqual(len(ThreadHarness.created), 1)
                app.queue.put(checked)
                app.queue.put(checked)
                app._dispatch_events()

            app.shared_folder_var.set.assert_not_called()
            self.assertEqual(app._run_id, 1)
            self.assertIsNone(app._destination_launch)
            self.assertEqual(len(ThreadHarness.created), 2)
            worker = ThreadHarness.created[1]
            worker.start.assert_called_once_with()
            items, folder, *_rest, run_id = worker.kwargs["args"]
            self.assertEqual(items, [(task.id, task.url, str(Path(temp_dir).resolve()), None)])
            self.assertEqual((folder, run_id), (str(shared), app._run_id))
            self.assertFalse(shared.parent.exists())
            app._queue_state_changed.assert_called_once_with()

    def test_cancelled_destination_result_cannot_mutate_or_start_a_new_run(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            failed = gui_state.QueueTask(42, "123", status="Failed", progress=46, error="retry me")
            pending = gui_state.QueueTask(3, "456", custom_name="queued")
            app = self.make_destination_gui(folder / "old", failed, pending)
            before = [replace(task) for task in app.tasks]

            with (mock.patch.object(controller.threading, "Thread", ThreadHarness),
                  mock.patch.object(controller.messagebox, "showerror") as error):
                app._start_tasks(app.tasks)
                old_run = app._run_id
                old_cancel = app.cancel_event
                ThreadHarness.created[0].run_target()
                stale_result = app.queue.get_nowait()
                self.assertIsInstance(stale_result, gui_state.DestinationCheckedEvent)
                self.assertEqual(app.tasks, before)
                self.assertEqual(app.queue_staging.locked_ids, {42, 3})
                app.cancel_download()
                self.assertTrue(old_cancel.is_set())
                self.assertFalse(app.busy)
                self.assertIsNone(app._destination_launch)
                self.assertFalse(app.queue_staging.locked_ids)
                self.assertEqual(app.tasks, before)

                app.shared_folder_var.set(str(folder / "next"))
                app._start_tasks(app.tasks)
                current = app._destination_launch
                self.assertGreater(app._run_id, old_run)
                app.queue.put(stale_result)
                app.queue.put(gui_state.DestinationCheckedEvent(
                    old_run, DestinationFailure("gui.shared_folder_error", str(folder / "old"), None, "stale"),
                ))
                app.queue.put(gui_state.ItemProgressEvent(app._run_id, 42, 99, "before download"))
                app._dispatch_events()
                self.assertIs(app._destination_launch, current)
                self.assertTrue(app.busy)
                self.assertEqual(app.tasks, before)
                self.assertEqual(app.shared_folder_var.get(), str(folder / "next"))
                self.assertEqual(len(ThreadHarness.created), 2)
                app._queue_state_changed.assert_not_called()
                error.assert_not_called()

                ThreadHarness.created[1].run_target()
                app._dispatch_events()
            self.assertIsNone(app._destination_launch)
            self.assertEqual(len(ThreadHarness.created), 3)
            self.assertEqual(ThreadHarness.created[-1].kwargs["args"][-1], app._run_id)
            self.assertEqual((failed.status, failed.progress, failed.error), ("Pending", 0, None))

    def test_destination_failure_clears_busy_without_applying_partial_validation(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            folder = Path(temp_dir)
            blocked = folder / "file-not-folder"
            blocked.write_text("untouched", encoding="utf-8")
            raw_shared = folder / "staging" / ".." / "shared"
            first = gui_state.QueueTask(9, "123", status="Cancelled", progress=35)
            failed = gui_state.QueueTask(4, "456", custom_dir=str(blocked), status="Failed", error="keep")
            app = self.make_destination_gui(raw_shared, first, failed)
            before = [replace(task) for task in app.tasks]

            with (mock.patch.object(controller.threading, "Thread", ThreadHarness),
                  mock.patch.object(controller.messagebox, "showerror") as error):
                app._start_tasks(app.tasks)
                ThreadHarness.created[0].run_target()
                app._dispatch_events()

            self.assertFalse(app.busy)
            self.assertIsNone(app._destination_launch)
            self.assertFalse(app.run_task_ids)
            self.assertFalse(app.queue_staging.locked_ids)
            self.assertEqual(len(ThreadHarness.created), 1)
            self.assertEqual(app.tasks, before)
            app.shared_folder_var.set.assert_not_called()
            app._queue_state_changed.assert_not_called()
            self.assertEqual(blocked.read_text(encoding="utf-8"), "untouched")
            error.assert_called_once()
            self.assertIn(str(blocked), error.call_args.args[1])
            self.assertEqual(app._set_status_key.call_args.args[0], "gui.custom_folder_error")
            self.assertEqual(app._set_status_key.call_args.kwargs["id"], failed.id)

    def test_close_waits_for_async_pdf_operation(self) -> None:
        app = self.make_gui()
        app._pdf_operation_busy = True
        app._save_settings = mock.Mock(return_value=True)

        app._on_close()

        self.assertTrue(app._closing)
        app._save_settings.assert_not_called()
        app._finish_pending_close()
        app._save_settings.assert_not_called()
        app._pdf_operation_busy = False
        app._finish_pending_close()
        app._save_settings.assert_called_once_with(on_exit=True)
        self.root.destroy.assert_called_once_with()

    def test_pdf_terminal_event_finishes_pending_close(self) -> None:
        app = self.make_gui()
        app._closing = True
        app._pdf_operation_busy = True
        app._pdf_operation_id = 3
        app._handle_pdf_operation_done = mock.Mock()
        app._finish_pending_close = mock.Mock()
        app.queue.put(
            gui_state.PdfOperationDoneEvent(
                operation_id=3,
                operation="merge",
                result=Path("merged.pdf"),
                context={"count": 2},
            )
        )

        app._poll_queue()

        app._handle_pdf_operation_done.assert_called_once()
        app._finish_pending_close.assert_called_once_with()

    def test_batch_error_preserves_cancelled_tasks(self) -> None:
        app = self.make_gui()
        cancelled = gui_state.QueueTask(id=1, url="one", status="Cancelled", message="Cancelled")
        running = gui_state.QueueTask(id=2, url="two", status="Running")
        app.task_by_id = {1: cancelled, 2: running}
        app.run_task_ids = [1, 2]
        app.item_cancel_events = {}
        app.worker = object()
        app._refresh_task_row = mock.Mock()
        app._set_busy = mock.Mock()
        app._set_status_key = mock.Mock()
        app._append_log_key = mock.Mock()
        app._append_log = mock.Mock()
        app._append_log_factory = mock.Mock()
        app._update_queue_controls = mock.Mock()
        app._update_footer_buttons = mock.Mock()

        with mock.patch.object(gui.messagebox, "showerror") as error:
            app._handle_batch_error("batch failed", None)
            error.assert_not_called()

        self.assertEqual(cancelled.status, "Cancelled")
        self.assertIsNone(cancelled.error)
        self.assertEqual(running.status, "Failed")
        self.assertEqual(running.error, "batch failed")

    def test_batch_completion_alert_and_folder_policy(self) -> None:
        app = self.make_gui()
        app.sound_var = Variable(True)
        app.open_when_finished_var = Variable(True)
        app._play_completion_alert = mock.Mock()
        app._append_log_key = mock.Mock()
        with tempfile.TemporaryDirectory() as scratch:
            folder = Path(scratch)
            missing = folder / "never-create"
            pdf = folder / "one.pdf"
            pdf.write_bytes(b"fixture")
            app._shared_folder_text = mock.Mock(return_value=str(missing))
            events = mock.Mock()
            events.attach_mock(app._play_completion_alert, "alert")
            with mock.patch.object(gui, "_open_path") as opened:
                events.attach_mock(opened, "open")
                app._after_batch_complete(gui_state.BatchOutcome(1, ((1, pdf),), (), 0), interrupted=False)
                self.assertEqual(events.mock_calls, [mock.call.alert(), mock.call.open(folder)])
                events.reset_mock()
                app._after_batch_complete(
                    gui_state.BatchOutcome(2, ((1, pdf), (2, missing / "two.pdf")), (), 0),
                    interrupted=False,
                )
                app._after_batch_complete(gui_state.BatchOutcome(1, (), (1,), 0), interrupted=False)
                app._after_batch_complete(gui_state.BatchOutcome(1, (), (), 1), interrupted=True)
                self.assertEqual(events.mock_calls, [mock.call.alert(), mock.call.alert()])
                opened.side_effect = OSError("Explorer failed")
                app._open_outcome_folder(folder)
                self.assertIn("Explorer failed", app.status_label.configure.call_args.kwargs["text"])
                app._append_log_key.assert_called_once()
                self.assertFalse(missing.exists())

    def test_completion_during_close_skips_external_actions(self) -> None:
        app = self.make_gui()
        app._closing = True
        app._append_log_factory = mock.Mock()
        app._update_queue_controls = mock.Mock()
        app._after_batch_complete = mock.Mock()
        app._finish_pending_close = mock.Mock()
        app._complete_batch([1], [gui_state.QueueTask(1, "123", status="Cancelled")], interrupted=True)
        self.assertEqual(app._batch_outcome.cancelled, 1)
        app._after_batch_complete.assert_not_called()
        app._finish_pending_close.assert_called_once_with()

    def test_completion_summary_modes_order_alerts_before_dialogs(self) -> None:
        app = self.make_gui()
        app.sound_var = Variable(True)
        app.flash_var = Variable(True)
        events = mock.Mock()
        app._play_completion_alert = events.sound
        app._flash_taskbar = events.flash
        failed = gui_state.BatchOutcome(1, (), (7,), 0)
        saved = gui_state.BatchOutcome(1, ((7, Path("a.pdf")),), (), 0)
        with mock.patch.object(gui.messagebox, "showwarning", events.warning), mock.patch.object(
            gui.messagebox, "showinfo", events.info
        ):
            for mode, outcome, dialog in (
                ("never", failed, None), ("errors", saved, None), ("errors", failed, "warning"),
                ("always", saved, "info"), ("always", failed, "warning"),
            ):
                with self.subTest(mode=mode, dialog=dialog):
                    events.reset_mock()
                    app.summary_var.set(mode)
                    app._after_batch_complete(outcome, interrupted=False)
                    self.assertEqual([call[0] for call in events.mock_calls],
                                     ["sound", "flash", *([dialog] if dialog else [])])

    def test_cancelling_status_is_not_replaced_by_progress(self) -> None:
        app = self.make_gui()
        app.busy = True
        app.paused = False
        app.cancel_event = threading.Event()
        app.cancel_event.set()
        app.progress = {}
        app.percent_label = mock.Mock()
        app._set_status_key = mock.Mock()
        app.run_task_ids = [1]

        app._handle_batch_progress(50.0)

        self.assertEqual(app.progress["value"], 50.0)
        app._set_status_key.assert_not_called()

    def test_missing_completed_pdf_is_reported_without_opening(self) -> None:
        app = self.make_gui()
        missing = Path("definitely-missing.pdf")
        task = gui_state.QueueTask(id=1, url="one", status="Done", result_path=missing)
        app.tasks = [task]
        app._refresh_task_row = mock.Mock()
        app._selected_tasks = mock.Mock(return_value=[task])
        app.last_pdf = missing
        app._update_footer_buttons = mock.Mock()

        with (
            mock.patch.object(gui, "_open_path") as open_path,
            mock.patch.object(gui.messagebox, "showerror") as showerror,
        ):
            app._open_pdf()

        open_path.assert_not_called()
        showerror.assert_called_once()
        self.assertIn(str(missing), showerror.call_args.args[1])
        self.assertEqual(task.status, "Missing")
        self.assertIsNone(app.last_pdf)
        app._update_footer_buttons.assert_called_once_with()

    def test_source_removed_during_export_marks_original_row(self) -> None:
        app = self.make_gui()
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source.pdf"
            source.write_bytes(b"fixture")
            task = gui_state.QueueTask(5, "123", status="Done", result_path=source)
            other = gui_state.QueueTask(9, "456")
            app.tasks = [task, other]
            app.last_pdf = source
            app._refresh_task_row = app._update_queue_controls = mock.Mock()
            app._set_status_key = app._set_status_text = app._append_log = mock.Mock()
            app._selected_tasks = mock.Mock(return_value=[task])
            app.tree = mock.Mock()
            app._destroyed = False
            with mock.patch.object(controller, "PageRangeDialog", return_value=mock.Mock(result="1")), \
                    mock.patch.object(gui.filedialog, "asksaveasfilename", return_value=str(Path(temp) / "out.pdf")), \
                    mock.patch.object(controller.threading, "Thread", ThreadHarness):
                app._choose_pages(source, 1)
            app._selected_tasks.return_value = [other]
            source.unlink()
            ThreadHarness.created[-1].target()
            event = app.queue.get_nowait()
            with mock.patch.object(gui.messagebox, "showerror") as error:
                app._handle_pdf_operation_error(
                    event.operation_id, event.operation, event.message, event.details, event.sources,
                )
            self.assertEqual(error.call_args.args[1], gui.t("gui.source_missing", path=source))
            self.assertEqual((task.status, task.result_path, other.status), ("Missing", source, "Pending"))
            self.assertFalse((Path(temp) / "out.pdf").exists())

    def test_pending_selection_does_not_open_or_enable_previous_pdf(self) -> None:
        app = self.make_gui()
        pending = gui_state.QueueTask(id=1, url="pending", status="Pending")
        app._selected_tasks = mock.Mock(return_value=[pending])
        app.last_pdf = Path("previous.pdf")
        app.open_pdf_btn = mock.Mock()
        app._selected_done_pdfs = mock.Mock(return_value=[])

        with mock.patch.object(gui, "_open_path") as open_path:
            app._open_pdf()
            app._update_footer_buttons()

        open_path.assert_not_called()
        app.open_pdf_btn.state.assert_called_with(["disabled"])

    def test_pdf_operations_run_in_worker_and_return_events(self) -> None:
        for operation in ("merge", "pages"):
            with self.subTest(operation=operation):
                app = self.make_gui()
                app._set_status_key = mock.Mock()
                app._update_queue_controls = mock.Mock()
                result = Path(f"{operation}.pdf")
                function = mock.Mock(return_value=result)
                with mock.patch.object(controller.threading, "Thread", ThreadHarness):
                    app._start_pdf_operation(operation, function, {"spec": "1"})
                function.assert_not_called()
                worker = ThreadHarness.created[-1]
                worker.start.assert_called_once_with()
                self.assertTrue(app._pdf_operation_busy)

                worker.target()

                function.assert_called_once_with()
                event = app.queue.get_nowait()
                self.assertIsInstance(event, gui_state.PdfOperationDoneEvent)
                self.assertEqual(event.operation_id, 1)
                self.assertEqual(event.operation, operation)
                self.assertEqual(event.result, result)

    def test_pdf_operation_errors_are_returned_asynchronously(self) -> None:
        app = self.make_gui()
        app._set_status_key = mock.Mock()
        app._update_queue_controls = mock.Mock()
        function = mock.Mock(side_effect=DownloadError("cannot merge"))
        with mock.patch.object(controller.threading, "Thread", ThreadHarness):
            app._start_pdf_operation("merge", function, {"count": 2})
        ThreadHarness.created[-1].target()

        event = app.queue.get_nowait()
        self.assertEqual(
            event,
            gui_state.PdfOperationErrorEvent(
                operation_id=1,
                operation="merge",
                message="cannot merge",
                details=None,
            ),
        )
        self.assertTrue(app._pdf_operation_busy)

    def test_pdf_operation_completion_reenables_actions(self) -> None:
        app = self.make_gui()
        app._pdf_operation_busy = True
        app._pdf_operation_id = 1
        app._update_queue_controls = mock.Mock()
        app._append_log_key = mock.Mock()
        app._set_status_key = mock.Mock()

        with mock.patch.object(app, "_show_pdf_result") as show_result:
            app._handle_pdf_operation_done(1, "merge", Path("merged.pdf"), {"count": 2})

        self.assertFalse(app._pdf_operation_busy)
        app._update_queue_controls.assert_called_once_with()
        show_result.assert_called_once_with(
            gui.t("gui.merged_title"), gui.t("gui.merged_body", path=Path("merged.pdf")), Path("merged.pdf"),
        )


if __name__ == "__main__":
    unittest.main()
