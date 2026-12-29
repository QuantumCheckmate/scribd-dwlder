from __future__ import annotations

import unittest
from pathlib import Path

from scribd_dwlder.gui_state import (
    BatchCancelledEvent,
    BatchDoneEvent,
    BatchErrorEvent,
    BatchProgressEvent,
    ItemProgressEvent,
    ItemStatusEvent,
    LogEvent,
    PdfOperationDoneEvent,
    PdfOperationErrorEvent,
    QueueState,
    QueueTask,
)


class QueueStateTests(unittest.TestCase):
    def test_corrected_failure_survives_restart_without_joining_pending_work(self):
        from scribd_dwlder.gui.presentation import download_targets
        from scribd_dwlder.models import DownloadError

        state = QueueState()
        pending = state.add("https://fr.scribd.com/doc/887")
        failed = state.add("bad saved link", "archive", "Chapter")
        failed.status, failed.error, failed.progress = "Failed", "last attempt", 76
        before = state.to_records()
        for bad in ("", "two words", "887", "https://de.scribd.com/document/887"):
            with self.assertRaises(DownloadError):
                state.correct_failed_link(failed, bad)
            self.assertEqual(state.to_records(), before)
        with self.assertRaises(ValueError):
            state.correct_failed_link(pending, "123")
        state.correct_failed_link(failed, "303")
        self.assertEqual(download_targets(state.tasks), [pending])
        restored = QueueState()
        for record in state.to_records():
            restored.restore_record(record)
        self.assertEqual(state.to_records(), restored.to_records())
        self.assertEqual(restored.tasks[1].progress, 0)
        self.assertEqual(restored.tasks[1].error, "last attempt")
        self.assertEqual(restored.tasks[1].url, "https://www.scribd.com/document/303")

    def test_add_remove_and_clear_keep_indexes_consistent(self) -> None:
        state = QueueState()
        first = state.add("one")
        second = state.add("two", custom_dir="output", custom_name="named")
        restored = QueueTask(id=10, url="ten")

        state.add_task(restored)

        self.assertEqual((first.id, second.id), (1, 2))
        self.assertEqual(state.next_task_id, 11)
        self.assertIs(state.task_by_id[10], restored)
        self.assertEqual(second.custom_dir, "output")
        self.assertEqual(second.custom_name, "named")

        removed = state.remove([first.id, 999])

        self.assertEqual(removed, [first])
        self.assertEqual(state.tasks, [second, restored])
        self.assertNotIn(first.id, state.task_by_id)
        self.assertEqual(state.next_task_id, 11)

        self.assertEqual(state.clear(), [second, restored])
        self.assertEqual(state.tasks, [])
        self.assertEqual(state.task_by_id, {})
        self.assertEqual(state.next_task_id, 11)

    def test_add_task_rejects_invalid_or_duplicate_ids(self) -> None:
        state = QueueState()
        state.add_task(QueueTask(id=1, url="one"))

        with self.assertRaises(ValueError):
            state.add_task(QueueTask(id=1, url="duplicate"))
        with self.assertRaises(ValueError):
            state.add_task(QueueTask(id=0, url="invalid"))

        self.assertEqual([task.url for task in state.tasks], ["one"])

    def test_rebuild_index_rejects_invalid_ids_without_partial_mutation(self) -> None:
        state = QueueState()
        original = state.add("original")
        original_index = state.task_by_id.copy()
        original_next = state.next_task_id

        for tasks in (
            [QueueTask(id=2, url="two"), QueueTask(id=2, url="duplicate")],
            [QueueTask(id=0, url="invalid")],
        ):
            with self.subTest(tasks=tasks):
                state.tasks = tasks
                with self.assertRaises(ValueError):
                    state.rebuild_index()
                self.assertEqual(state.task_by_id, original_index)
                self.assertEqual(state.next_task_id, original_next)
                self.assertIs(state.task_by_id[original.id], original)

        state.tasks = [QueueTask(id=8, url="eight")]
        state.rebuild_index()
        self.assertEqual(state.next_task_id, 9)
        self.assertEqual(state.task_by_id[8].url, "eight")

    def test_queue_record_serialization_preserves_settings_schema(self) -> None:
        state = QueueState()
        state.add_task(
            QueueTask(
                id=1,
                url="running",
                status="Running",
                progress=42.0,
                result_path=Path("ignored.pdf"),
                error="ignored",
                page_count=8,
                size_mb=2.0,
            )
        )
        state.add_task(
            QueueTask(
                id=2,
                url="failed",
                custom_dir="custom output",
                custom_name="custom name",
                status="Failed",
                progress=37.26,
                error="failed cleanly",
            )
        )
        state.add_task(
            QueueTask(
                id=3,
                url="done",
                status="Done",
                progress=100.0,
                result_path=Path("saved.pdf"),
                page_count=12,
                size_mb=3.456,
            )
        )

        self.assertEqual(
            state.to_records(),
            [
                {
                    "id": 1,
                    "url": "running",
                    "custom_dir": None,
                    "custom_name": None,
                    "status": "Pending",
                    "progress": 0.0,
                    "result_path": "ignored.pdf",
                    "error": None,
                    "page_count": 0,
                    "size_mb": 0.0,
                },
                {
                    "id": 2,
                    "url": "failed",
                    "custom_dir": "custom output",
                    "custom_name": "custom name",
                    "status": "Failed",
                    "progress": 37.3,
                    "result_path": None,
                    "error": "failed cleanly",
                    "page_count": 0,
                    "size_mb": 0.0,
                },
                {
                    "id": 3,
                    "url": "done",
                    "custom_dir": None,
                    "custom_name": None,
                    "status": "Done",
                    "progress": 0.0,
                    "result_path": "saved.pdf",
                    "error": None,
                    "page_count": 12,
                    "size_mb": 3.46,
                },
            ],
        )


class WorkerEventTests(unittest.TestCase):
    def test_batch_events_carry_run_id_and_typed_payloads(self) -> None:
        summary = object()
        events = [
            ItemProgressEvent(
                run_id=7, task_id=41, percent=25.0, message="working"
            ),
            ItemStatusEvent(run_id=7, task_id=41, message="downloading"),
            LogEvent(run_id=7, message="[41] log line"),
            BatchProgressEvent(
                run_id=7,
                overall=25.0,
                index=1,
                total=4,
                message="working",
            ),
            BatchDoneEvent(run_id=7, summary=summary),
            BatchCancelledEvent(run_id=7),
            BatchErrorEvent(run_id=7, message="failed", details="traceback"),
        ]

        self.assertTrue(all(event.run_id == 7 for event in events))
        self.assertEqual(events[0].task_id, 41)
        self.assertEqual(events[0].percent, 25.0)
        self.assertEqual(events[3].total, 4)
        self.assertIs(events[4].summary, summary)
        self.assertEqual(events[6].details, "traceback")

    def test_pdf_events_carry_operation_id_and_result_or_error(self) -> None:
        result = Path("merged.pdf")
        context = {"count": 2}
        done = PdfOperationDoneEvent(
            operation_id=3,
            operation="merge",
            result=result,
            context=context,
        )
        error = PdfOperationErrorEvent(
            operation_id=4,
            operation="pages",
            message="cannot export",
            details=None,
        )

        self.assertEqual(done.operation_id, 3)
        self.assertEqual(done.result, result)
        self.assertIs(done.context, context)
        self.assertEqual(error.operation_id, 4)
        self.assertEqual(error.operation, "pages")
        self.assertEqual(error.message, "cannot export")


if __name__ == "__main__":
    unittest.main()


def test_undo_handles_reused_ids_and_changed_files(tmp_path):
    state = QueueState()
    saved = state.add("111", "custom", "name")
    saved.status = "Done"
    saved.result_path = tmp_path / "gone.pdf"
    state.add("222")
    removal = state.remove_with_undo([1], (1,), 1)
    saved.custom_name = "changed after removal"
    added = state.restore_record({"id": 1, "url": "333"})
    restored = state.restore_removal(removal)[1]
    assert restored.status == "Missing" and restored.result_path == saved.result_path
    assert restored.custom_dir == "custom" and restored.custom_name == "name"
    assert [task.id for task in state.tasks] == [3, 2, 1]
    assert state.task_by_id[1] is added and state.task_by_id[3] is restored
    assert state.add("444").id == 4


def test_restore_duplicate_history_and_rebuild_document_identity(tmp_path):
    from scribd_dwlder.gui_state import QueueState

    state = QueueState()
    record = {"id": 5, "url": "123", "status": "Running", "custom_name": "Book"}
    first = state.restore_record(record)
    second = state.restore_record(dict(record, url="https://scribd.com/doc/123", status="Done",
                                       result_path=str(tmp_path / "missing.pdf")))
    assert first.status == "Pending"
    second.page_count, second.size_mb = 21, 2.5
    record = state.to_records()[1]
    restored = QueueState().restore_record(record)
    assert restored.status == "Missing" and restored.result_path == second.result_path
    assert restored.page_count == 21 and restored.size_mb == 2.5
    assert second.status == "Missing" and second.result_path == tmp_path / "missing.pdf"
    assert first.id != second.id and state.document_ids() == {"123"}
    state.remove([first.id])
    assert state.document_ids() == {"123"}
    state.remove([second.id])
    assert not state.document_ids()
