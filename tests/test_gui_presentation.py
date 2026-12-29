"""Queue labels must be pure and independent of display order."""

from pathlib import Path
from unittest import mock

from scribd_dwlder.gui.presentation import QueueView, download_targets
from scribd_dwlder.gui_state import QueueState, QueueTask
from scribd_dwlder.i18n import t


def test_display_names_and_ids_need_no_filesystem_or_network():
    row_values = QueueView().values
    task = QueueTask(11, "https://fr.scribd.com/doc/123/Th%C3%A9orie-des_jeux?source=x")
    with mock.patch.object(Path, "stat", side_effect=AssertionError):
        assert row_values(task)[:4] == (11, "Théorie des jeux", "123", t("gui.shared_short"))
        task.url = "123"
        assert row_values(task)[1] == t("gui.document_id", id="123")
        task.url = "https://ro.scribd.com/document/123/%0Ahello%09world"
        assert row_values(task)[1] == "hello world"
        task.custom_name = "Draft"
        task.custom_dir = r"C:\Private\Projects\Economics"
        assert row_values(task)[1:4] == ("Draft.pdf", "123", "Economics")
        task.status = "Done"
        task.result_path = Path("actual") / "Draft (2).pdf"
        assert row_values(task)[1:4] == ("Draft (2).pdf", "123", "actual")
        task.url = "https://[invalid"
        assert row_values(task)[1:4] == ("Draft (2).pdf", "", "actual")


def test_long_names_keep_distinguishing_ends_and_do_not_mutate_history():
    state = QueueState()
    first = state.add("https://scribd.com/doc/123/Intro", custom_name="A" * 120 + " Vol 1")
    second = state.add("https://scribd.com/doc/456/Intro", custom_name="A" * 120 + " Vol 2")
    second.custom_dir = "/tmp/" + "X" * 80 + "2026"
    before = state.to_records()
    view = QueueView()
    assert view.values(first)[1].endswith("Vol 1.pdf")
    assert view.values(second)[1].endswith("Vol 2.pdf")
    assert "…" in view.values(second)[1]
    assert view.values(second)[3].endswith("2026")
    assert view.values(first)[2] != view.values(second)[2]
    assert state.to_records() == before
    assert download_targets(state.tasks, [second, first]) == state.tasks
    assert download_targets(state.tasks, []) == []
    assert view.values(QueueTask(17, "legacy text"))[1] == "legacy text"
