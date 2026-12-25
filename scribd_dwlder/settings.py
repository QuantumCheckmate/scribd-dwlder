"""Persistent GUI settings (language, theme, folder, window and queue)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

APP_DIR_NAME = "ScribdPDFDownloader"
SETTINGS_FILENAME = "settings.json"


def settings_path() -> Path:
    """Return the JSON settings path.

    ``SCRIBD_CONFIG_PATH`` can override the location (useful for tests and
    portable installs).
    """
    override = os.environ.get("SCRIBD_CONFIG_PATH", "").strip()
    if override:
        return Path(override).expanduser()
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA")
        if base:
            return Path(base) / APP_DIR_NAME / SETTINGS_FILENAME
        return (
            Path.home()
            / "AppData"
            / "Roaming"
            / APP_DIR_NAME
            / SETTINGS_FILENAME
        )
    if sys.platform == "darwin":
        return (
            Path.home()
            / "Library"
            / "Application Support"
            / APP_DIR_NAME
            / SETTINGS_FILENAME
        )
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base) if base else Path.home() / ".config"
    return root / "scribd-pdf-downloader" / SETTINGS_FILENAME


def load_settings() -> dict[str, Any]:
    """Load saved settings, returning ``{}`` when missing or unreadable."""
    try:
        with open(settings_path(), "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def save_settings(data: dict[str, Any]) -> bool:
    """Atomically write settings as UTF-8 JSON; return success."""
    path = settings_path()
    temp_name: str | None = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(
            prefix=path.name + ".",
            suffix=".tmp",
            dir=str(path.parent),
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, ensure_ascii=False)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(temp_name, path)
            temp_name = None
        finally:
            if temp_name is not None:
                try:
                    os.unlink(temp_name)
                except OSError:
                    pass
        return True
    except (OSError, ValueError, TypeError):
        return False
