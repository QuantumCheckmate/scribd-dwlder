"""Activity storage and support-copy behavior without a display."""

import pytest

from scribd_dwlder.gui import activity
from scribd_dwlder.gui.activity import ActivityFilter, ActivityHistory, redact_activity


def test_history_evicts_by_count_and_character_limit(monkeypatch):
    monkeypatch.setattr(activity, "MAX_ENTRIES", 3)
    monkeypatch.setattr(activity, "MAX_CHARS", 25)
    history = ActivityHistory()
    first, _ = history.append("first", run_id=1, task_id=8)
    second, _ = history.append("second", run_id=2)
    history.append("third", run_id=2)
    _, evicted = history.append("fourth", run_id=3)
    assert evicted == [first]
    assert history.run_ids() == (3, 2)
    recent, evicted = history.append("new message", run_id=3)
    assert evicted == [second]
    assert "first" not in history.text() and recent.line() in history.text()
    history.clear()
    assert history.run_ids() == () and history.text() == ""


def test_trace_limit_keeps_complete_lines_and_error_context(monkeypatch):
    monkeypatch.setattr(activity, "MAX_ENTRY_CHARS", 80)
    history = ActivityHistory()
    entry, _ = history.append("Trace start\n" + "x" * 1000 + "\nError end", "error", run_id=2, task_id=7)
    other, _ = history.append("a different row", "error", run_id=2, task_id=9)
    assert entry.message == "Trace start\n…\nError end"
    visible = ActivityFilter(run_id=2, errors_only=True, selected_only=True, task_id=7)
    assert visible.matches(entry) and not visible.matches(other)
    assert not ActivityFilter(errors_only=True, selected_only=True).matches(entry)
    assert not ActivityFilter(run_id=1).matches(entry)


@pytest.mark.parametrize("payload,secret", [
    ("Loaded https://ro.scribd.com/document/9341934/Private?token=secret", "9341934"),
    ("Loaded www.scribd.com/read/9341934", "9341934"),
    ("Mirror https://example.test/somewhere/9341934", "9341934"),
    (r"Saved C:\Users\Private Person\Family account.pdf (3 pages)", "Private Person"),
    (r"Saved \\server\private share\file.pdf", "private share"),
    (r"Saved .\private share\file.pdf", "private share"),
    ("Stored D:/private files/example.pdf", "private files"),
    ('File "/home/Private Person/project.py", line 65', "Private Person"),
    ("Saved /tmp/private person/example.pdf", "private person"),
    ("Saved ~/private person/example.pdf", "private person"),
    ("Loaded file:///C:/Private%20Person/report.pdf", "Private%20Person"),
])
def test_redaction_covers_links_and_paths(payload, secret):
    result = redact_activity(payload + "\nThis line remains.")
    assert secret not in result
    assert "[redacted " in result and result.endswith("\nThis line remains.")
