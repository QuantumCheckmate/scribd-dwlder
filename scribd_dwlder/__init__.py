"""Scribd PDF Downloader.

A small, user-friendly tool that turns public Scribd documents into
high-quality PDF files (real text where Scribd provides a text layer,
full-resolution page images otherwise).
"""

from .core import (
    APP_NAME,
    CancelledError,
    DownloadError,
    DownloadOptions,
    DownloadResult,
    download_document,
    find_browser,
    normalize_scribd_url,
)

__all__ = [
    "APP_NAME",
    "CancelledError",
    "DownloadError",
    "DownloadOptions",
    "DownloadResult",
    "download_document",
    "find_browser",
    "normalize_scribd_url",
]

__version__ = "1.0.0"
