"""Display-independent queue priority and bulk filename previews."""

from __future__ import annotations

import os
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal
from urllib.parse import unquote, urlsplit

from ..filesystem import sanitize_filename
from ..gui_state import QueueTask
from ..models import DownloadError
from ..parsing import normalize_scribd_url

QueueMove = Literal["up", "down", "top"]


def reorder_queue(
    tasks: Sequence[QueueTask],
    selected_ids: Iterable[int],
    move: QueueMove,
    *,
    locked_ids: Iterable[int] = (),
) -> list[QueueTask]:
    """Move selected Pending rows in canonical order without mutating the inputs.

    Non-Pending rows and any rows already assigned to a worker stay in their
    original slots. A step swaps each selected block with one adjacent row
    among the movable slots. Pass the complete canonical queue, even when
    the view is filtered. Selection stays with the original row IDs.
    """
    if move not in ("up", "down", "top"):
        raise ValueError(f"Unknown queue move: {move}")

    selected = set(selected_ids)
    locked = set(locked_ids)
    result = list(tasks)
    slots = [i for i, task in enumerate(result) if task.status == "Pending" and task.id not in locked]
    movable = [result[i] for i in slots]

    if move == "top":
        movable = [task for task in movable if task.id in selected] + [
            task for task in movable if task.id not in selected
        ]
    else:
        step = -1 if move == "up" else 1
        indices = range(1, len(movable)) if step == -1 else range(len(movable) - 2, -1, -1)
        for i in indices:
            neighbor = i + step
            if movable[i].id in selected and movable[neighbor].id not in selected:
                movable[i], movable[neighbor] = movable[neighbor], movable[i]

    for i, task in zip(slots, movable, strict=True):
        result[i] = task
    return result


@dataclass(frozen=True)
class BulkNamePreviewRow:
    """One proposed output. The worker still chooses and reserves the actual path."""

    task_id: int
    index: int
    document_id: str | None
    custom_name: str | None
    estimated_path: Path
    title_is_fallback: bool
    duplicate_destination: bool = False


_NAME_PART = re.compile(r"\{\{|\}\}|\{(?:index|title|id)\}|[^{}]+")


def _name_parts(pattern: str) -> tuple[str, ...]:
    parts = tuple(_NAME_PART.findall(pattern))
    if "".join(parts) != pattern:
        raise ValueError("Use {index}, {title}, or {id}, with doubled braces for literal braces")
    return parts


def _name_source(task: QueueTask) -> tuple[str | None, str]:
    try:
        url, doc_id = normalize_scribd_url(task.url)
    except DownloadError:
        return None, ""
    path = urlsplit(url).path.split("/", 3)
    slug = unquote(path[3].split("/")[0]) if len(path) == 4 else ""
    title = re.sub(r"[-_\s\x00-\x1f]+", " ", slug).strip()
    return doc_id, sanitize_filename(title, "")


def _destination_key(path: Path) -> str:
    return os.path.normcase(os.path.normpath(path))


def preview_bulk_names(
    tasks: Sequence[QueueTask],
    selected_ids: Iterable[int],
    shared_folder: Path,
    pattern: str,
) -> tuple[BulkNamePreviewRow, ...]:
    """Expand names in canonical selection order. Indices start at one.

    A blank or unusable rendered name leaves default naming active. Titles use
    the URL slug if present and otherwise the document-ID fallback. An unrecognized link has
    an empty {id} and uses its stable queue ID only for the fallback filename.
    Callers provide eligible selected IDs. For duplicate hints, pass folders
    in a consistent form. Files, symlinks and reservations are left to the worker.
    """
    parts = _name_parts(pattern.strip())
    selected = set(selected_ids)
    rows = []
    for index, task in enumerate((task for task in tasks if task.id in selected), start=1):
        doc_id, title = _name_source(task)
        default_name = title or f"scribd-document-{doc_id or task.id}"
        values = {
            "{index}": str(index), "{title}": default_name, "{id}": doc_id or "",
            "{{": "{", "}}": "}",
        }
        expanded = "".join(values.get(part, part) for part in parts)
        custom_name = sanitize_filename(expanded, "") or None
        # The reservation code sanitizes custom names again when work starts.
        estimate = sanitize_filename(custom_name or "", default_name)
        folder = Path(task.custom_dir) if task.custom_dir else shared_folder
        rows.append(BulkNamePreviewRow(
            task.id, index, doc_id, custom_name, folder / f"{estimate}.pdf", not title,
        ))

    counts = Counter(_destination_key(row.estimated_path) for row in rows)
    return tuple(
        replace(row, duplicate_destination=True)
        if counts[_destination_key(row.estimated_path)] > 1 else row
        for row in rows
    )
