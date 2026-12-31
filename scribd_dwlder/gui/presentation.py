"""Pure queue presentation. Never change persistent records to fit a view."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

from ..gui_state import RUNNABLE_STATUSES, QueueTask
from ..i18n import format_percent, t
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
    if task.status in ("Done", "Missing") and task.result_path:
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
    if task.status in ("Done", "Missing") and task.result_path:
        folder = str(task.result_path.parent)
    elif task.custom_dir:
        folder = task.custom_dir
    else:
        return t("gui.shared_short")
    return folder.replace("\\", "/").rstrip("/").split("/")[-1] or folder


QUEUE_FILTERS = ("all", "failed", "cancelled", "active", "saved")


def matches_queue_filter(task: QueueTask, query: str, mode: str, shared_folder: str) -> bool:
    if mode != "all" and task.status != {
        "failed": "Failed", "cancelled": "Cancelled", "active": "Running", "saved": "Done",
    }[mode]:
        return False
    if not query:
        return True
    name, number = document_label(task)
    path = task.result_path
    # Keep the document title searchable after the display switches to its filename.
    try:
        url_title = unquote(urlsplit(task.url).path).replace("-", " ").replace("_", " ")
    except ValueError:
        url_title = ""
    folder = str(path.parent) if path else task.custom_dir or shared_folder
    terms = " ".join((name, number, url_title, path.name if path else "", folder)).casefold()
    return all(word in terms for word in query.casefold().split())


def shorten(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    tail = max(1, limit // 3)
    return value[:limit - tail - 1] + "…" + value[-tail:]


# Lower bounds used by the document and PDF workers. These are presentation
# hints only. Completion, failure and cancellation always come from events.
RUNNING_STAGES = (
    (99, "gui.stage_save"),
    (94, "gui.stage_build"),
    (58, "gui.stage_render"),
    (27, "gui.stage_images"),
    (23, "gui.stage_fonts"),
    (4, "gui.stage_pages"),
    (0, "gui.status_running"),
)


def stage_label(task: QueueTask, cancelling: bool = False) -> str:
    if cancelling and task.status in ("Pending", "Running"):
        return t("gui.cancelling")
    if task.status == "Running":
        for minimum, key in RUNNING_STAGES:
            if task.progress >= minimum:
                return t(key)
        return t("gui.status_running")
    if task.status == "Pending":
        return t("gui.queued")
    return t("gui.status_" + task.status.lower())


@dataclass
class QueueView:
    name_limit: int = 40
    folder_limit: int = 22

    def values(self, task: QueueTask, cancelling: bool = False) -> tuple:
        name, number = document_label(task)
        stage = stage_label(task, cancelling)
        progress = {"Pending": 0, "Done": 100}.get(task.status, task.progress)
        return (
            task.id, shorten(name, self.name_limit), number,
            shorten(folder_label(task), self.folder_limit), stage,
            "—" if task.status == "Missing" else format_percent(progress),
        )
