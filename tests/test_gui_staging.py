"""Headless queue staging and next-batch policy tests."""

import pytest

from scribd_dwlder.gui_staging import QueueStaging
from scribd_dwlder.gui_state import BatchOutcome, QueueState


def test_staging_appends_in_order_and_locks_the_whole_run():
    queue = QueueState()
    running = queue.add("101", custom_name="Current output")
    assigned = queue.add("102")
    waiting = queue.add("103")
    run_ids = [running.id, assigned.id]
    staging = QueueStaging(queue)
    staging.begin_run(8, run_ids)
    running.status = "Running"

    result = staging.append_text("201\n202")
    first, second = result.added
    assert queue.tasks == [running, assigned, waiting, first, second]
    assert queue.task_by_id[second.id] is second
    assert first.status == second.status == "Pending"
    assert staging.staged_ids == {first.id, second.id}
    assert staging.is_staged(first.id)
    assert not staging.is_staged(waiting.id)
    assert run_ids == [running.id, assigned.id]

    # Membership stays frozen even if the controller updates its list or a
    # row finishes before the rest of the run.
    run_ids.clear()
    running.status = "Done"
    assert staging.locked_ids == {running.id, assigned.id}
    selection = [second.id, assigned.id, waiting.id, running.id, 9999]
    editable = staging.editable_pending(selection)
    assert editable == (waiting, second)
    editable[-1].custom_name = "Next output"
    assert running.custom_name == "Current output"
    assert assigned.custom_name is None
    assert queue.task_by_id[second.id].custom_name == "Next output"
    outcome = BatchOutcome.from_tasks(2, (running, assigned))
    assert outcome.total == 2


def test_paste_and_import_report_duplicates_across_current_and_staged_rows():
    queue = QueueState()
    current = queue.add("https://www.scribd.com/doc/101/Current")
    queue.add("102").status = "Done"
    staging = QueueStaging(queue)
    staging.begin_run(1, [current.id])

    paste = staging.append_text("101\n102\n201\nhttps://ro.scribd.com/read/201/A\nBad line")
    assert paste.duplicates == 3
    assert paste.rejected == ("Bad line",)
    assert [row.url for row in paste.added] == ["https://www.scribd.com/document/201"]

    imported = staging.append_entries([
        ("201", "ignore", "duplicate staged row"),
        ("https://ro.scribd.com/document/101/Duplicate", None, None),
        ("202", "approved folder", "First name"),
        ("https://scribd.com/read/202/Duplicate", None, "Second name"),
        ("invalid", None, None),
        ("203", None, None),
    ])
    assert imported.duplicates == 3
    assert imported.rejected == ("invalid",)
    first, second = imported.added
    assert (first.custom_dir, first.custom_name) == ("approved folder", "First name")
    assert queue.tasks[-3:] == [*paste.added, first, second]
    assert staging.staged_ids == {row.id for row in queue.tasks[-3:]}


def test_idle_additions_and_relaunch_use_existing_queue_records():
    queue = QueueState()
    staging = QueueStaging(queue)
    ignored = staging.append_text("101", allow_bare_ids=False)
    assert ignored.rejected == ("101",)
    (current,) = staging.append_text("101").added
    (imported_idle,) = staging.append_entries([("102", None, None)]).added
    assert not staging.staged_ids
    staging.begin_run(3, [current.id])
    current.status = "Running"
    (staged,) = staging.append_entries([("201", "approved folder", "Next name")]).added
    assert staging.set_auto_start(3, True)

    restored = QueueState()
    for record in queue.to_records():
        restored.restore_record(record)
    restarted = QueueStaging(restored)
    assert [(row.id, row.status) for row in restored.tasks] == [
        (current.id, "Pending"), (imported_idle.id, "Pending"), (staged.id, "Pending"),
    ]
    assert restored.tasks[-1].custom_dir == "approved folder"
    assert restored.tasks[-1].custom_name == "Next name"
    assert not restarted.locked_ids
    assert not restarted.staged_ids
    assert restarted.take_auto_start(3) == ()


@pytest.fixture
def active_queue():
    queue = QueueState()
    current = queue.add("101")
    waiting = queue.add("102")
    staging = QueueStaging(queue)
    staging.begin_run(11, [current.id])
    first, second, third = staging.append_text("201\n202\n203").added
    return queue, staging, waiting, first, second, third


@pytest.mark.parametrize(
    ("opted_in", "completed", "paused", "closing"),
    [(False, True, False, False), (True, False, False, False),
     (True, True, True, False), (True, True, False, True)],
    ids=["default", "cancelled-or-failed", "paused", "closing"],
)
def test_staged_rows_wait_after_a_close_cancel_failure_pause_or_no_consent(
    active_queue, opted_in, completed, paused, closing,
):
    queue, staging, _waiting, first, second, third = active_queue
    if opted_in:
        assert staging.set_auto_start(11, True)
    assert staging.finish_run(11, completed=completed, paused=paused, closing=closing)
    assert staging.take_auto_start(11) == ()
    assert not staging.staged_ids and not staging.locked_ids
    assert queue.tasks[-3:] == [first, second, third]
    assert all(row.status == "Pending" for row in queue.tasks[-3:])


def test_auto_start_defers_for_output_and_rechecks_canonical_order_and_membership(active_queue):
    queue, staging, _waiting, first, second, third = active_queue
    assert not staging.auto_start_enabled
    assert staging.set_auto_start(11, True)
    assert staging.auto_start_enabled
    assert staging.finish_run(11, completed=True)
    assert not staging.auto_start_enabled
    assert staging.take_auto_start(11, output_pending=True) == ()
    assert staging.pending_auto_start_run_id == 11
    assert staging.take_auto_start(99) == ()
    assert staging.take_auto_start(11, output_pending=True) == ()

    # The queue can change before the caller services the deferred start.
    queue.tasks.remove(third)
    queue.tasks.insert(0, third)
    second.status = "Cancelled"
    staging.append_text("204")
    assert staging.take_auto_start(11) == (third, first)
    assert staging.pending_auto_start_run_id is None
    assert staging.take_auto_start(11) == ()


def test_structured_queue_transfers_require_a_manual_start(active_queue):
    queue, staging, _waiting, first, second, third = active_queue
    (imported,) = staging.append_entries([("204", None, None)]).added
    assert staging.is_staged(imported.id)
    assert staging.set_auto_start(11, True)
    assert staging.finish_run(11, completed=True)
    assert staging.take_auto_start(11) == (first, second, third)
    assert imported.status == "Pending" and queue.tasks[-1] is imported


def test_consent_with_no_eligible_rows_does_not_create_a_deferred_start():
    queue = QueueState()
    current = queue.add("101")
    staging = QueueStaging(queue)
    staging.begin_run(1, [current.id])
    staging.append_entries([("201", None, None)])
    assert staging.set_auto_start(1, True)
    assert staging.finish_run(1, completed=True)
    assert staging.pending_auto_start_run_id is None
    assert staging.take_auto_start(1) == ()


def test_deleted_or_replaced_rows_do_not_inherit_a_staged_mark_or_consent(active_queue):
    queue, staging, _waiting, first, second, third = active_queue
    queue.remove([first.id])
    replacement = queue.restore_record({"id": first.id, "url": "301"})
    assert replacement is not None and replacement.id == first.id
    assert not staging.is_staged(replacement.id)
    assert staging.staged_ids == {second.id, third.id}
    assert staging.set_auto_start(11, True)
    assert staging.finish_run(11, completed=True)
    queue.remove([second.id])
    queue.restore_record({"id": second.id, "url": "302"})
    assert staging.take_auto_start(11) == (third,)


@pytest.mark.parametrize("revocation", ["uncheck", "cancel", "close", "output-error", "manual-run"])
def test_revocation_or_a_manual_start_takes_precedence(active_queue, revocation):
    queue, staging, waiting, *_rows = active_queue
    assert staging.set_auto_start(11, True)
    if revocation == "uncheck":
        assert staging.set_auto_start(11, False)
    if revocation == "cancel":
        staging.discard_auto_start(11)
    assert staging.finish_run(11, completed=True)
    if revocation == "close":
        assert staging.take_auto_start(11, output_pending=True, blocked=True) == ()
    if revocation == "output-error":
        staging.discard_auto_start(11)
    if revocation == "manual-run":
        staging.begin_run(12, [waiting.id])
        (later,) = staging.append_text("401").added
        assert staging.finish_run(12, completed=True)
        assert staging.take_auto_start(12) == ()
        assert queue.tasks[-1] is later
    assert staging.take_auto_start(11) == ()


def test_stale_lifecycle_calls_do_not_change_active_run(active_queue):
    _queue, staging, waiting, first, second, third = active_queue
    assert not staging.set_auto_start(10, True)
    assert not staging.finish_run(10, completed=True)
    with pytest.raises(RuntimeError, match="already active"):
        staging.begin_run(12, [waiting.id])
    assert staging.set_auto_start(11, True)
    staging.discard_auto_start(10)
    assert staging.finish_run(11, completed=True)
    assert not staging.finish_run(11, completed=False)
    assert staging.take_auto_start(11) == (first, second, third)


@pytest.mark.parametrize("bad_ids", [[], [20], [1, 20]])
def test_begin_run_rejects_an_empty_or_unknown_group(bad_ids):
    queue = QueueState()
    existing = queue.add("101")
    staging = QueueStaging(queue)
    with pytest.raises(ValueError, match="existing queue rows"):
        staging.begin_run(1, bad_ids)
    assert not staging.locked_ids
    staging.begin_run(1, [existing.id])
    assert staging.locked_ids == {existing.id}
