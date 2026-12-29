"""Bounded, session-only records for the Activity panel."""

from __future__ import annotations

import re
import time
from collections import deque
from dataclasses import dataclass

MAX_ENTRIES = 1500
MAX_CHARS = 512 * 1024
MAX_ENTRY_CHARS = 16 * 1024


@dataclass(frozen=True)
class ActivityEntry:
    stamp: str
    message: str
    severity: str | None = None
    run_id: int | None = None
    task_id: int | None = None

    def line(self) -> str:
        return f"[{self.stamp}] {self.message}\n"


@dataclass(frozen=True)
class ActivityFilter:
    run_id: int | None = None
    errors_only: bool = False
    selected_only: bool = False
    task_id: int | None = None

    def matches(self, entry: ActivityEntry) -> bool:
        return (
            (self.run_id is None or self.run_id == entry.run_id)
            and (not self.errors_only or entry.severity == "error")
            and (not self.selected_only or self.task_id is not None and self.task_id == entry.task_id)
        )


class ActivityHistory:
    def __init__(self) -> None:
        self.entries: deque[ActivityEntry] = deque()
        self._chars = 0
        self._runs: dict[int, int] = {}

    def append(
        self, message: str, severity: str | None = None, *,
        run_id: int | None = None, task_id: int | None = None,
    ) -> tuple[ActivityEntry, list[ActivityEntry]]:
        if len(message) > MAX_ENTRY_CHARS:
            half = (MAX_ENTRY_CHARS - 3) // 2
            # Retain complete lines so truncation never splits a URL or path.
            head = message[:half].rpartition("\n")[0]
            tail = message[-half:].partition("\n")[2]
            message = "\n".join(part for part in (head, "…", tail) if part)
        entry = ActivityEntry(time.strftime("%H:%M:%S"), message, severity, run_id, task_id)
        self.entries.append(entry)
        self._chars += len(message)
        if run_id is not None:
            self._runs[run_id] = self._runs.get(run_id, 0) + 1
        evicted = []
        while len(self.entries) > MAX_ENTRIES or self._chars > MAX_CHARS:
            old = self.entries.popleft()
            evicted.append(old)
            self._chars -= len(old.message)
            if old.run_id is not None:
                self._runs[old.run_id] -= 1
                if self._runs[old.run_id] == 0:
                    del self._runs[old.run_id]
        return entry, evicted

    def run_ids(self) -> tuple[int, ...]:
        return tuple(sorted(self._runs, reverse=True))

    def clear(self) -> None:
        self.entries.clear()
        self._runs.clear()
        self._chars = 0

    def text(self) -> str:
        return "".join(entry.line() for entry in self.entries)


# Replace full URLs before matching paths. The unquoted path form can consume
# the rest of a line, since spaces can belong to a folder or file name.
_URL = re.compile(
    r'''(?i)\b(?:https?://|file:/+|(?:[\w-]+\.)?scribd\.com/)[^\s<>"'“”‘’]+'''
)
_PATH_START = r"(?:[A-Z]:[\\/]|\\\\|\.{1,2}\\|(?:~|\.{1,2})?/)(?=[^\s])"
_QUOTED_PATH = re.compile(
    rf"""(?i)(?P<quote>[\"'])(?:{_PATH_START})(?:(?!(?P=quote))[^\r\n])*(?P=quote)"""
)
_PATH = re.compile(rf"""(?i)(?<![\w/]){_PATH_START}[^\r\n]*""")


def redact_activity(text: str) -> str:
    """Remove common link and path forms before a user reviews a support copy."""
    text = _URL.sub("[redacted URL]", text)
    text = _QUOTED_PATH.sub("[redacted path]", text)
    return _PATH.sub("[redacted path]", text)
