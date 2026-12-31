"""Stable IDs and translation keys for the bundled desktop guide."""

from ..i18n import t

TOPICS = {"home": ("help.home",)}


def title(topic: str, translate=t) -> str:
    return translate(f"help.{topic}.title")


def paragraphs(topic: str, translate=t) -> tuple[str, ...]:
    return tuple(translate(key) for key in TOPICS[topic])
