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


def _contrast(first, second):
    def luminance(color):
        channels = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
        linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        weights = (0.2126, 0.7152, 0.0722)
        return sum(c * weight for c, weight in zip(linear, weights, strict=True))

    low, high = sorted((luminance(first), luminance(second)))
    return (high + 0.05) / (low + 0.05)


def test_theme_contrast_for_text_and_focus():
    from scribd_dwlder.gui.themes import THEMES

    for name, palette in THEMES.items():
        for fg, bg in (
            ("accent_fg", "accent"), ("accent_fg", "accent_hover"),
            ("accent_disabled_fg", "accent_disabled"), ("tree_select_fg", "tree_select_bg"),
            ("tree_fg", "tree_bg"), ("tree_heading_fg", "tree_heading_bg"),
            ("button_fg", "button_hover"), ("button_disabled_fg", "button_disabled_bg"),
            ("entry_disabled_fg", "entry_disabled_bg"), ("entry_disabled_fg", "entry_bg"),
            ("text_muted", "bg"), ("text_muted", "surface"), ("accent", "surface"),
            ("danger", "button_hover"), ("success", "log_bg"), ("danger", "log_bg"),
        ):
            assert _contrast(palette[fg], palette[bg]) >= 4.5, (name, fg, bg)
        for bg in ("entry_bg", "button_bg", "button_hover", "surface", "bg"):
            assert _contrast(palette["accent"], palette[bg]) >= 3, (name, bg)


def test_short_stages_do_not_depend_on_worker_text_or_colors():
    from scribd_dwlder import i18n
    from scribd_dwlder.gui.presentation import RUNNING_STAGES
    from scribd_dwlder.gui_state import TASK_STATUSES

    task = QueueTask(1, "123", message="Failed " + "long message " * 30)
    view = QueueView()
    previous = i18n.get_language()
    try:
        for language in i18n.LANGUAGES:
            i18n.set_language(language)
            stages = set()
            for task.status in TASK_STATUSES:
                stages.add(view.values(task)[-2])
            assert len(stages) == len(TASK_STATUSES)
            task.status = "Running"
            for percent, key in RUNNING_STAGES:
                task.progress = percent
                suffix = "%" if language == "en" else "\u00a0%"
                assert view.values(task)[-2:] == (t(key), f"{percent}{suffix}")
                assert view.values(task, cancelling=True)[-2] == t("gui.cancelling")
            task.progress = 100
            assert view.values(task)[-2] != t("gui.status_done")
    finally:
        i18n.set_language(previous)
