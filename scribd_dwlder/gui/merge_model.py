"""Read a snapshot of the selected queue rows for merge review."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..filesystem import _paths_alias
from ..models import DownloadError


@dataclass(frozen=True)
class MergeCandidate:
    row_id: int
    label: str
    path: Path | None
    status: str


@dataclass(frozen=True)
class MergeSource:
    row_id: int
    path: Path
    bookmark: str


@dataclass(frozen=True)
class MergePreview:
    sources: tuple[MergeSource, ...]
    skipped: tuple[tuple[MergeCandidate, str], ...]
    protected_paths: tuple[Path, ...]


def inspect_merge_selection(candidates: tuple[MergeCandidate, ...]) -> MergePreview:
    from ..pdf import inspect_merge_source

    sources: list[MergeSource] = []
    skipped = []
    for candidate in candidates:
        path = candidate.path
        if candidate.status == "Missing" or (candidate.status == "Done" and path and not path.is_file()):
            reason = "gui.merge_skip_missing"
        elif candidate.status != "Done" or path is None:
            reason = "gui.merge_skip_unsaved"
        elif any(_paths_alias(path, source.path) for source in sources):
            reason = "gui.merge_skip_duplicate"
        else:
            try:
                bookmark = inspect_merge_source(path)
            except (DownloadError, OSError, RuntimeError, ValueError):
                reason = "gui.merge_skip_invalid"
            else:
                sources.append(MergeSource(candidate.row_id, path, bookmark))
                continue
        skipped.append((candidate, reason))
    return MergePreview(
        tuple(sources), tuple(skipped), tuple(row.path for row in candidates if row.path is not None),
    )
