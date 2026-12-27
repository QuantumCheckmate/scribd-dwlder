from __future__ import annotations

import queue
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from scribd_dwlder import gui_state
from scribd_dwlder.core import DownloadError, DownloadOptions
from scribd_dwlder.gui import application as gui
from scribd_dwlder.gui import controller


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
        app._closing = False
        app._poll_after_id = "old-poll"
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

    def test_worker_tags_every_batch_event_with_run_id(self) -> None:
        app = self.make_gui()
        summary = object()

        def download(_jobs, _folder, **kwargs):
            kwargs["item_progress"](1, 25.0, "working")
            kwargs["status"](1, "working")
            kwargs["log"](1, "log line")
            kwargs["progress"](1, 1, 25.0, "working")
            return summary

        with mock.patch.object(controller, "download_documents", side_effect=download):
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
                gui_state.BatchDoneEvent,
            ],
        )
        self.assertTrue(all(event.run_id == 7 for event in events))
        self.assertIs(events[-1].summary, summary)

    def test_poll_ignores_stale_events_and_survives_bad_event(self) -> None:
        app = self.make_gui()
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
        app.queue.put(gui_state.LogEvent(run_id=2, message="still processed"))

        app._poll_queue()

        app._handle_item_status.assert_not_called()
        app._handle_item_progress.assert_called_once_with(41, 10.0, "current")
        app._append_log.assert_any_call("still processed")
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
                    app._save_settings.assert_called_once_with()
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
        app._save_settings.assert_called_once_with()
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

    def test_custom_only_run_does_not_validate_shared_folder(self) -> None:
        app = self.make_gui()
        with tempfile.TemporaryDirectory() as temp_dir:
            task = gui_state.QueueTask(
                id=1,
                url="https://www.scribd.com/document/123",
                custom_dir=temp_dir,
            )
            app.shared_folder_var = Variable(str(Path(temp_dir) / "missing" / "shared"))
            app._refresh_task_row = mock.Mock()
            app._set_busy = mock.Mock()
            app._clear_log = mock.Mock()
            app._advanced_options = mock.Mock(
                return_value=DownloadOptions(max_parallel=1)
            )
            app._set_progress = mock.Mock()
            app._set_status_key = mock.Mock()
            app._append_log_key = mock.Mock()

            with mock.patch.object(controller.threading, "Thread", ThreadHarness):
                app._start_tasks([task])
                app._start_tasks([task])

            app.shared_folder_var.set.assert_not_called()
            self.assertEqual(app._run_id, 2)
            self.assertEqual(len(ThreadHarness.created), 2)
            self.assertEqual(ThreadHarness.created[0].kwargs["args"][-1], 1)
            self.assertEqual(ThreadHarness.created[1].kwargs["args"][-1], 2)
            self.assertTrue(
                all(not Path(worker.kwargs["args"][1]).exists() for worker in ThreadHarness.created)
            )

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
        app._save_settings.assert_called_once_with()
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
        app._update_queue_controls = mock.Mock()
        app._update_footer_buttons = mock.Mock()

        with mock.patch.object(gui.messagebox, "showerror"):
            app._handle_batch_error("batch failed", None)

        self.assertEqual(cancelled.status, "Cancelled")
        self.assertIsNone(cancelled.error)
        self.assertEqual(running.status, "Failed")
        self.assertEqual(running.error, "batch failed")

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
        app.run_parallel = 1

        app._handle_batch_progress(50.0)

        self.assertEqual(app.progress["value"], 50.0)
        app._set_status_key.assert_not_called()

    def test_missing_completed_pdf_is_reported_without_opening(self) -> None:
        app = self.make_gui()
        missing = Path("definitely-missing.pdf")
        task = gui_state.QueueTask(id=1, url="one", status="Done", result_path=missing)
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
        app._update_footer_buttons.assert_called_once_with()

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

        with mock.patch.object(gui.messagebox, "showinfo") as showinfo:
            app._handle_pdf_operation_done(1, "merge", Path("merged.pdf"), {"count": 2})

        self.assertFalse(app._pdf_operation_busy)
        app._update_queue_controls.assert_called_once_with()
        showinfo.assert_called_once()


if __name__ == "__main__":
    unittest.main()
