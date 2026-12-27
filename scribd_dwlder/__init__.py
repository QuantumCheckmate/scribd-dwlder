"""Scribd PDF Downloader.

A small, user-friendly tool that turns public Scribd documents into
high-quality PDF files (real text where Scribd provides a text layer,
full-resolution page images otherwise).
"""

from __future__ import annotations

import importlib

__version__ = "1.2.1"

_EXPORTS = {
    "APP_NAME": ".core",
    "BatchDownloadItem": ".core",
    "BatchDownloadSummary": ".core",
    "CancelledError": ".core",
    "DownloadError": ".core",
    "DownloadJob": ".core",
    "DownloadOptions": ".core",
    "DownloadResult": ".core",
    "download_document": ".core",
    "download_documents": ".core",
    "find_browser": ".core",
    "normalize_scribd_url": ".core",
}

__all__ = [
    "APP_NAME",
    "BatchDownloadItem",
    "BatchDownloadSummary",
    "CancelledError",
    "DownloadError",
    "DownloadJob",
    "DownloadOptions",
    "DownloadResult",
    "download_document",
    "download_documents",
    "find_browser",
    "normalize_scribd_url",
]


def __getattr__(name: str):
    """Import core exports lazily so lightweight helpers (i18n, startup
    errors) work even when an optional third-party package is missing."""
    module_name = _EXPORTS.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module = importlib.import_module(module_name, __name__)
    value = getattr(module, name)
    globals()[name] = value
    return value
