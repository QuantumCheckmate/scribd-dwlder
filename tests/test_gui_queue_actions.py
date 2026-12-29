from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from scribd_dwlder.filesystem import _release_output_path, _unique_output_path, sanitize_filename
from scribd_dwlder.gui.presentation import download_targets
from scribd_dwlder.gui.queue_actions import preview_bulk_names, reorder_queue
from scribd_dwlder.gui_state import QueueState, QueueTask


def _ids(tasks):
    return [task.id for task in tasks]


@pytest.mark.parametrize(
    ("move", "expected"),
    [
        ("up", [2, 3, 1, 5, 4, 7, 6, 8]),
        ("down", [1, 4, 2, 3, 6, 5, 8, 7]),
        ("top", [2, 3, 5, 7, 1, 4, 6, 8]),
    ],
)
def test_reorder_selected_blocks_in_canonical_order(move, expected):
    tasks = [QueueTask(i, str(100 + i)) for i in range(1, 9)]
    selected = (7, 3, 2, 5, 3, 900)

    reordered = reorder_queue(tasks, iter(selected), move)

    assert _ids(reordered) == expected
    assert _ids(tasks) == list(range(1, 9))
    assert _ids(task for task in reordered if task.id in selected) == [2, 3, 5, 7]
    assert _ids(task for task in reordered if task.id not in selected) == [1, 4, 6, 8]
    assert all(task is tasks[task.id - 1] for task in reordered)


@pytest.mark.parametrize(
    ("move", "selected"), [("up", [1, 2]), ("down", [2, 3]), ("top", [1, 2]), ("top", [77])],
)
def test_reorder_at_boundary_or_with_no_matching_selection_keeps_order(move, selected):
    tasks = [QueueTask(i, str(100 + i)) for i in range(1, 4)]
    assert reorder_queue(tasks, selected, move) == tasks


def test_move_treats_held_slots_as_fixed_even_between_selected_rows():
    tasks = [QueueTask(i, str(100 + i)) for i in range(1, 6)]
    tasks[3].status = "Done"
    assert _ids(reorder_queue(tasks, [5, 3], "up", locked_ids=[2])) == [3, 2, 5, 4, 1]


def test_only_pending_and_unlocked_rows_move_and_new_order_round_trips():
    state = QueueState()
    for i, status in enumerate(
        ("Pending", "Running", "Pending", "Done", "Missing", "Failed", "Cancelled", "Pending"),
        start=1,
    ):
        state.add_task(QueueTask(i, str(100 + i), status=status))
    locked = (3,)
    ordered = reorder_queue(state.tasks, [8, 7, 6, 5, 4, 3, 2], "top", locked_ids=locked)
    state.tasks[:] = ordered

    assert _ids(ordered) == [8, 2, 3, 4, 5, 6, 7, 1]
    assert _ids(download_targets(state.tasks)) == [8, 3, 1]
    assert all(state.task_by_id[task.id] is task for task in state.tasks)
    restored = QueueState()
    for record in state.to_records():
        restored.restore_record(record)
    assert _ids(restored.tasks) == _ids(state.tasks)


def test_preview_uses_canonical_selection_order_and_the_url_title(tmp_path):
    tasks = [
        QueueTask(11, "https://scribd.com/document/903/Caf%C3%A9-%E6%BC%A2", custom_name="Old"),
        QueueTask(12, "908"),
        QueueTask(13, "987", custom_dir=str(tmp_path / "another")),
    ]

    first, second = preview_bulk_names(tasks, [13, 11, 13], tmp_path, "{index} {title} ({id}).PDF")

    assert (first.task_id, first.index, first.document_id) == (11, 1, "903")
    assert first.custom_name == "1 Café 漢 (903)"
    assert first.estimated_path == tmp_path / "1 Café 漢 (903).pdf"
    assert not first.title_is_fallback
    assert (second.task_id, second.index, second.document_id) == (13, 2, "987")
    assert second.custom_name == "2 scribd-document-987 (987)"
    assert second.estimated_path == tmp_path / "another" / "2 scribd-document-987 (987).pdf"
    assert second.title_is_fallback
    assert tasks[0].custom_name == "Old"
    assert tasks[2].custom_name is None


@pytest.mark.parametrize("pattern", ["", "   ", "...", '<> / : " ? *', "{id}"])
def test_preview_handles_unrecognized_links_and_default_names(tmp_path, pattern):
    task = QueueTask(21, "legacy link", custom_name="Old")
    (row,) = preview_bulk_names([task], [21], tmp_path, pattern)
    assert row.document_id is None
    assert row.custom_name is None
    assert row.estimated_path == tmp_path / "scribd-document-21.pdf"
    assert row.title_is_fallback


def test_blank_preview_preserves_default_naming_for_known_links(tmp_path):
    tasks = [QueueTask(1, "901"), QueueTask(2, "https://scribd.com/doc/902/Example-Title")]
    first, second = preview_bulk_names(tasks, [1, 2], tmp_path, "")
    assert first.custom_name is second.custom_name is None
    assert first.estimated_path.name == "scribd-document-901.pdf"
    assert second.estimated_path.name == "Example Title.pdf"


@pytest.mark.parametrize(
    "pattern", ["{other}", "{title", "index}", "{}", "{index:02}", "{title!r}", "{id[0]}", "{id.x}"],
)
def test_preview_rejects_malformed_or_unsupported_tokens(tmp_path, pattern):
    with pytest.raises(ValueError, match=r"Use {index}"):
        preview_bulk_names([], [], tmp_path, pattern)


def test_preview_supports_literal_braces_and_does_not_expand_tokens_in_titles(tmp_path):
    task = QueueTask(1, "https://scribd.com/doc/901/%7Bid%7D")
    (row,) = preview_bulk_names([task], [1], tmp_path, "{{{index}}} {title}")
    assert row.custom_name == "{1} {id}"


@pytest.mark.parametrize("pattern", ["NUL.pdf", "a/b: c?", "漢" * 120])
def test_preview_uses_output_name_sanitization(tmp_path, pattern):
    (row,) = preview_bulk_names([QueueTask(1, "901")], [1], tmp_path, pattern)
    assert row.custom_name == sanitize_filename(pattern, "")
    assert row.estimated_path == tmp_path / f"{row.custom_name}.pdf"


def test_preview_marks_duplicate_estimates_and_leaves_live_reservation_to_worker(tmp_path):
    saved = tmp_path / "Count.pdf"
    saved.write_bytes(b"existing output")
    tasks = [
        QueueTask(1, "901"),
        QueueTask(2, "902", custom_dir=str(tmp_path / "unused" / "..")),
        QueueTask(3, "903", custom_dir=str(tmp_path / "different")),
    ]

    rows = preview_bulk_names(tasks, [1, 2, 3], tmp_path, "Count")

    assert [row.duplicate_destination for row in rows] == [True, True, False]
    assert rows[0].estimated_path == saved
    assert list(tmp_path.iterdir()) == [saved]
    barrier = Barrier(2)

    def reserve(row):
        path = _unique_output_path(tmp_path, "Actual title", "901", output_name=row.custom_name)
        try:
            barrier.wait(timeout=5)
            return path
        finally:
            _release_output_path(path)

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert set(pool.map(reserve, rows[:2])) == {
            tmp_path / "Count (2).pdf", tmp_path / "Count (3).pdf",
        }
    assert saved.read_bytes() == b"existing output"
