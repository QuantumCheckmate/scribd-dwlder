"""Data models and exceptions for Scribd PDF Downloader.

These are the plain containers and exception types shared by the downloader
(:mod:`scribd_dwlder.core`), the CLI and the GUI.  They do no network,
rendering or file-system work on their own.  :mod:`scribd_dwlder.core`
re-exports every name defined here, so existing
``from scribd_dwlder.core import ...`` imports keep working.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, TypeAlias

APP_NAME = "Scribd PDF Downloader"
ProgressCallback = Callable[[float, str], None]
LogCallback = Callable[[str], None]


BatchProgress: TypeAlias = Callable[[int, int, float, str], None]
ItemMessage: TypeAlias = Callable[[int, str], None]
ItemProgress: TypeAlias = Callable[[int, float, str], None]
RenderMap: TypeAlias = dict[int, tuple[Path, int]]


class Cancellation(Protocol):
    def is_set(self) -> bool: ...
    def set(self) -> None: ...


class DownloadError(Exception):
    """An error that can be shown directly to the user."""


class CancelledError(Exception):
    """Raised internally when the user cancels a download."""


@dataclass
class FontDef:
    id: str
    short: str
    family: str
    fallback: str
    weight: str
    style: str

    @property
    def key(self) -> str:
        return f"{self.short}{self.id}"


@dataclass
class Page:
    num: int
    width: int
    height: int
    orig_width: int
    orig_height: int
    content_url: str | None
    font_ids: list[str] = field(default_factory=list)
    blur: bool = False
    body_html: str = ""
    image_urls: list[str] = field(default_factory=list)
    local_images: list[str] = field(default_factory=list)
    is_html: bool = False


@dataclass
class DownloadOptions:
    workers: int = 8
    batch_size: int = 40
    browser_path: str | None = None
    keep_temp: bool = False
    retries: int = 3
    timeout: int = 60
    # Number of documents downloaded simultaneously by download_documents().
    max_parallel: int = 2
    # Maximum time for one headless-browser print operation.
    render_timeout: int = 300
    # Maximum decompressed size allowed for one document/page/image/font asset.
    max_response_bytes: int = 128 * 1024 * 1024
    # Aggregate retained response bytes and temporary assets for one document.
    max_document_bytes: int = 512 * 1024 * 1024
    max_temp_bytes: int = 1024 * 1024 * 1024
    max_pages: int = 5000

    def __post_init__(self) -> None:
        for name in (
            "workers",
            "batch_size",
            "retries",
            "timeout",
            "max_parallel",
            "render_timeout",
            "max_response_bytes",
            "max_document_bytes",
            "max_temp_bytes",
            "max_pages",
        ):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ValueError(f"{name} must be a positive integer")
        if self.browser_path is not None and not isinstance(self.browser_path, str):
            raise ValueError("browser_path must be a string or None")
        if not isinstance(self.keep_temp, bool):
            raise ValueError("keep_temp must be a boolean")


@dataclass
class DownloadResult:
    path: Path
    title: str
    page_count: int
    elapsed: float
    text_pages: int
    image_pages: int


@dataclass
class DownloadJob:
    """One document in a multi-document download request.

    ``output_dir`` may be ``None`` to use the shared target directory passed
    to :func:`download_documents`.  ``output_name`` overrides the default file
    name (the document title); ``None`` or an empty value uses the default.
    """

    url: str
    output_dir: str | os.PathLike | None = None
    output_name: str | None = None


@dataclass
class BatchDownloadItem:
    """Outcome of one document submitted to :func:`download_documents`."""

    url: str
    output_dir: str
    result: DownloadResult | None = None
    error: str | None = None
    cancelled: bool = False

    @property
    def ok(self) -> bool:
        return self.result is not None


@dataclass
class BatchDownloadSummary:
    items: list[BatchDownloadItem]
    elapsed: float
    cancelled: bool = False

    @property
    def succeeded(self) -> list[BatchDownloadItem]:
        return [item for item in self.items if item.ok]

    @property
    def failed(self) -> list[BatchDownloadItem]:
        return [
            item for item in self.items
            if not item.ok and not item.cancelled
        ]

    @property
    def cancelled_items(self) -> list[BatchDownloadItem]:
        return [item for item in self.items if item.cancelled]

    @property
    def ok(self) -> bool:
        return not self.failed and not self.cancelled and not self.cancelled_items


JobInput: TypeAlias = (
    DownloadJob | str | tuple[str, str | os.PathLike[str] | None]
    | tuple[str, str | os.PathLike[str] | None, str | None]
)


class DocumentOperation(Protocol):
    def __call__(
        self, url: str, target: Path, /, *, options: DownloadOptions,
        progress: ProgressCallback, log: LogCallback, cancel_event: Cancellation,
        reserved_names: set[str], output_name: str | None,
    ) -> DownloadResult: ...


def _check_cancel(cancel: Cancellation) -> None:
    if cancel.is_set():
        raise CancelledError()
