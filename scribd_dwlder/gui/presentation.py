"""Pure queue presentation. Never change persistent records to fit a view."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

from ..gui_state import RUNNABLE_STATUSES, QueueTask
from ..i18n import t
from ..models import DownloadError
from ..parsing import normalize_scribd_url


def download_targets(
    tasks: list[QueueTask], selected: list[QueueTask] | None = None
) -> list[QueueTask]:
    """Preserve submission order even if the displayed selection is reordered."""
    if selected is None:
        return [task for task in tasks if task.status == "Pending"]
    ids = {task.id for task in selected}
    return [task for task in tasks if task.id in ids and task.status in RUNNABLE_STATUSES]


def document_label(task: QueueTask) -> tuple[str, str]:
    try:
        url, number = normalize_scribd_url(task.url)
    except DownloadError:
        # Older saved queues may have unrecognized links. Leave them editable.
        url, number = "", ""
    if task.status == "Done" and task.result_path:
        return task.result_path.name, number
    if task.custom_name:
        return f"{task.custom_name}.pdf", number
    if not number:
        return task.url, ""
    path = urlsplit(url).path.split("/", 3)
    slug = unquote(path[3].split("/")[0]) if len(path) == 4 else ""
    slug = re.sub(r"[-_\s\x00-\x1f]+", " ", slug).strip()
    return slug or t("gui.document_id", id=number), number


def folder_label(task: QueueTask) -> str:
    if task.status == "Done" and task.result_path:
        folder = str(task.result_path.parent)
    elif task.custom_dir:
        folder = task.custom_dir
    else:
        return t("gui.shared_short")
    return folder.replace("\\", "/").rstrip("/").split("/")[-1] or folder


def shorten(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    tail = max(1, limit // 3)
    return value[:limit - tail - 1] + "…" + value[-tail:]


@dataclass
class QueueView:
    name_limit: int = 40
    folder_limit: int = 22

    def values(self, task: QueueTask, cancelling: bool = False) -> tuple:
        name, number = document_label(task)
        if cancelling and task.status in ("Pending", "Running"):
            stage = t("gui.cancelling")
        elif task.status == "Running":
            stage = task.message or t("gui.status_running")
        elif task.status == "Pending":
            stage = t("gui.queued")
        else:
            stage = t("gui.status_" + task.status.lower())
        progress = {"Pending": 0, "Done": 100}.get(task.status, task.progress)
        return (
            task.id, shorten(name, self.name_limit), number,
            shorten(folder_label(task), self.folder_limit), stage, f"{progress:.0f}%",
        )
