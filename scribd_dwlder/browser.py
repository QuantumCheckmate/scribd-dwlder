"""Lightweight discovery of installed Chromium browsers."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from .i18n import t
from .models import DownloadError


def _browser_candidates(explicit: str | None = None):
    if explicit:
        yield Path(explicit).expanduser()
    for env_name in ("SCRIBD_BROWSER", "CHROME_PATH", "BROWSER_PATH"):
        value = os.environ.get(env_name)
        if value:
            yield Path(value).expanduser()

    if sys.platform.startswith("win"):
        pf = os.environ.get("ProgramFiles", r"C:\Program Files")
        pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        local = os.environ.get("LOCALAPPDATA", "")
        rels = [
            r"Microsoft\Edge\Application\msedge.exe",
            r"Google\Chrome\Application\chrome.exe",
            r"Chromium\Application\chrome.exe",
            r"BraveSoftware\Brave-Browser\Application\brave.exe",
        ]
        for base in (pf86, pf, local):
            if not base:
                continue
            for rel in rels:
                yield Path(base) / rel
        for exe in ("msedge", "chrome", "chromium", "brave"):
            found = shutil.which(exe)
            if found:
                yield Path(found)
    elif sys.platform == "darwin":
        for path in (
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
        ):
            yield Path(path)
    else:
        for exe in (
            "google-chrome",
            "google-chrome-stable",
            "chromium",
            "chromium-browser",
            "microsoft-edge",
            "microsoft-edge-stable",
            "brave-browser",
            "chrome",
        ):
            found = shutil.which(exe)
            if found:
                yield Path(found)


def find_browser(explicit: str | None = None) -> str | None:
    """Locate a Chromium-based browser (Edge, Chrome, Chromium, Brave)."""
    if explicit:
        path = Path(explicit).expanduser()
        if path.is_file():
            return str(path)
        raise DownloadError(t("browser.not_found", path=path))
    seen: set[str] = set()
    for candidate in _browser_candidates():
        try:
            key = str(candidate).lower()
            if key in seen:
                continue
            seen.add(key)
            if candidate.is_file():
                return str(candidate)
        except OSError:
            continue
    return None
