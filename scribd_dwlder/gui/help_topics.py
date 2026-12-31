"""Stable IDs and translation keys for the bundled desktop guide."""

from ..i18n import t

TOPICS = {
    "home": ("help.home",),
    "downloads": ("help.downloads.start", "help.downloads.folder", "gui.start_scope_draft"),
    "queue": ("help.queue.scope", "help.queue.batch", "help.queue.organize", "gui.start_blocked_selection"),
    "recovery": ("help.recovery.steps", "gui.locate_hint", "gui.start_blocked_busy"),
    "pdf": ("help.pdf.saved", "help.pdf.batch", "gui.d07.policy_hint"),
}

RELATED = {
    "home": ("downloads", "queue", "pdf"),
    "downloads": ("queue", "recovery", "pdf"),
    "queue": ("downloads", "recovery"),
    "recovery": ("downloads", "queue"),
    "pdf": ("downloads", "recovery"),
}


def title(topic: str, translate=t) -> str:
    return translate(f"help.{topic}.title")


def paragraphs(topic: str, translate=t) -> tuple[str, ...]:
    return tuple(translate(key) for key in TOPICS[topic])
