"""Core downloader and PDF builder for Scribd PDF Downloader.

How it works
------------
1. The Scribd document page is fetched with a browser-impersonating HTTP
   client.  The page contains one ``docManager.addPage({...})`` block per
   page (dimensions, fonts used, URL of the page body), font definitions
   (``docManager.addFont``) and the font aggregator host.
2. Every page body is a JSONP file containing the HTML that Scribd uses to
   display the page: an image layer (full quality JPEGs on html.scribd.com)
   and/or a text layer (absolutely positioned spans rendered with embedded
   web fonts).
3. Image-only pages are put straight into the PDF (original JPEG bytes,
   no recompression).  Pages with a text layer are rendered to PDF by a
   headless Chromium browser (Edge/Chrome) so the text stays real,
   selectable and crisp, then assembled with the scanned pages.
"""

from __future__ import annotations

import base64
import io
import hashlib
import html as html_mod
import json
import math
import os
import re
import shutil
import signal
import select
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from concurrent.futures import (
    FIRST_COMPLETED,
    ThreadPoolExecutor,
    wait,
)
from pathlib import Path
from typing import Callable, Optional, Sequence
from urllib.parse import urljoin

import pymupdf
import requests
from urllib3 import connectionpool
from curl_cffi import requests as cffi_requests

from .htmlsafe import (
    is_safe_scribd_url,
    sanitize_font_css,
    sanitize_page_html,
)
from .i18n import t
# The data models and exceptions live in scribd_dwlder.models.  The redundant
# ``as`` aliases mark them as intentional re-exports so the CLI, the GUI and
# the tests can keep importing these names from this module.
from .models import (
    BatchDownloadItem as BatchDownloadItem,
    BatchDownloadSummary as BatchDownloadSummary,
    CancelledError as CancelledError,
    DownloadError as DownloadError,
    DownloadJob as DownloadJob,
    DownloadOptions as DownloadOptions,
    DownloadResult as DownloadResult,
    FontDef as FontDef,
    Page as Page,
)
from .pdfworker import check_pdf_cancel, pdf_worker
from .tempclean import rmtree_force

APP_NAME = "Scribd PDF Downloader"
BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
SCRIBD_REFERER = "https://www.scribd.com/"
HTTP_CONNECT_TIMEOUT_LIMIT = 15.0
HTTP_READ_POLL_SECONDS = 1.0

ProgressCallback = Callable[[float, str], None]
LogCallback = Callable[[str], None]


class _CombinedCancel:
    """Cancel view that is signalled by any of several events."""

    def __init__(self, *events: threading.Event) -> None:
        self._events = events

    def is_set(self) -> bool:
        return any(event.is_set() for event in self._events)

    def set(self) -> None:
        for event in self._events:
            event.set()


def _noop(*_args, **_kwargs) -> None:
    pass


# ---------------------------------------------------------------------------
# URL handling
# ---------------------------------------------------------------------------

_SCRIBD_URL_RE = re.compile(
    r"(?:https?://)?((?:[\w-]+\.)*scribd\.com)(/(?:doc|document|read|embeds)/\d+[^\s?#]*)(?:[?#]\S*)?",
    re.IGNORECASE,
)


def normalize_scribd_url(text: str) -> tuple[str, str]:
    """Return ``(url, document_id)`` for a Scribd link or numeric id."""
    raw = (text or "").strip().strip("<>\"'")
    if not raw:
        raise DownloadError(t("url.empty"))

    if re.fullmatch(r"\d{3,}", raw):
        return f"https://www.scribd.com/document/{raw}", raw

    match = _SCRIBD_URL_RE.fullmatch(raw)
    if not match:
        raise DownloadError(t("url.invalid"))

    host = match.group(1).lower()
    if host == "scribd.com":
        host = "www.scribd.com"
    path = match.group(2)
    doc_id_match = re.search(r"/(?:doc|document|read|embeds)/(\d+)", path)
    if not doc_id_match:
        raise DownloadError(t("url.no_id"))
    doc_id = doc_id_match.group(1)
    return f"https://{host}{path}", doc_id


_SCRIBD_LINK_RE = re.compile(
    r"(?<![\w.-])(?:https?://)?(?:[\w-]+\.)*scribd\.com/(?:doc|document|read|embeds)/\d+[^\s<>\"']*",
    re.IGNORECASE,
)


def extract_scribd_links(text: str) -> list[str]:
    """Find all Scribd document links in pasted text.

    Accepts one or more links separated by whitespace/newlines and also bare
    numeric document ids (when a whole line is just the id).
    """
    raw = text or ""
    found: list[str] = []
    seen_ids: set[str] = set()
    for line in raw.splitlines():
        candidate = line.strip()
        if re.fullmatch(r"\d{3,}", candidate):
            if candidate not in seen_ids:
                seen_ids.add(candidate)
                found.append(f"https://www.scribd.com/document/{candidate}")
            continue
        for match in _SCRIBD_LINK_RE.finditer(line):
            try:
                url, doc_id = normalize_scribd_url(match.group(0).rstrip(").,;]}"))
            except DownloadError:
                continue
            if doc_id not in seen_ids:
                seen_ids.add(doc_id)
                found.append(url)
    return found


_RESERVED_WINDOWS_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
_INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def sanitize_filename(title: str, fallback: str) -> str:
    """Turn a document title into a safe file name (without extension)."""
    name = html_mod.unescape(title or "").strip()
    name = re.sub(r"(?i)\.pdf\s*$", "", name)
    name = _INVALID_FILENAME_CHARS.sub(" ", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    if not name:
        name = fallback
    if name.split(".")[0].upper() in _RESERVED_WINDOWS_NAMES:
        name = "_" + name
    if len(name) > 120:
        name = name[:120].rstrip(" .")
    # Leave room for collision and temporary suffixes on byte-limited filesystems.
    name = name.encode("utf-8")[:200].decode("utf-8", errors="ignore").rstrip(" .")
    return name or fallback


def default_download_dir() -> str:
    """Best default output folder for this machine."""
    home = Path.home()
    for candidate in (home / "Downloads", home / "Documents"):
        try:
            if candidate.is_dir():
                return str(candidate)
        except OSError:
            pass
    return str(home)


# ---------------------------------------------------------------------------
# Document page parsing
# ---------------------------------------------------------------------------

_ADD_PAGE_RE = re.compile(r"docManager\.addPage\(\s*\{(.*?)\}\s*\);", re.S)
_ADD_FONT_RE = re.compile(
    r"docManager\.addFont\(\s*(\d+)\s*,\s*[\"']([^\"']*)[\"']\s*,\s*"
    r"[\"']([^\"']*)[\"']\s*,\s*[\"']([^\"']*)[\"']\s*,\s*"
    r"[\"']([^\"']*)[\"']\s*,\s*[\"']([^\"']*)[\"']\s*\)",
    re.S,
)
_MAX_PAGE_DIMENSION = 100_000
_MAX_PAGE_NUMBER = 1_000_000
_MAX_FONT_ID_LENGTH = 64


def _parse_dimension(raw: Optional[str]) -> int:
    """Return a bounded positive CSS pixel dimension, or zero if malformed."""
    try:
        value = float(raw or 0)
    except (TypeError, ValueError, OverflowError):
        return 0
    if not math.isfinite(value) or value <= 0 or value > _MAX_PAGE_DIMENSION:
        return 0
    return int(value)


def _title_from_html(html: str) -> str:
    match = re.search(r'"title"\s*:\s*"((?:[^"\\]|\\.)*)"', html)
    if match:
        try:
            title = json.loads('"' + match.group(1) + '"')
            if isinstance(title, str) and title.strip():
                return html_mod.unescape(title).strip()
        except Exception:
            pass

    for pattern in (
        r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:title["\']',
        r"<title[^>]*>(.*?)</title>",
    ):
        match = re.search(pattern, html, re.I | re.S)
        if match:
            title = html_mod.unescape(re.sub(r"\s+", " ", match.group(1))).strip()
            if title:
                return title
    return ""


def parse_document_html(
    html: str,
) -> tuple[list[Page], dict[str, FontDef], Optional[str], list[str], str]:
    """Extract pages, fonts, asset prefix, font hosts and title."""
    pages: dict[int, Page] = {}
    for match in _ADD_PAGE_RE.finditer(html):
        block = match.group(1)

        def grab(pattern: str, default: Optional[str] = None) -> Optional[str]:
            found = re.search(pattern, block, re.S)
            return found.group(1) if found else default

        num_s = grab(r"pageNum\s*:\s*(\d+)")
        if not num_s:
            continue

        content_url = grab(r'contentUrl\s*:\s*["\']([^"\']+)["\']')
        if content_url:
            content_url = content_url.replace("\\/", "/")
            if content_url.startswith("//"):
                content_url = "https:" + content_url
            elif content_url.startswith("/"):
                content_url = "https://www.scribd.com" + content_url
            _require_safe_asset_url(content_url)

        fonts_raw = grab(r"fonts\s*:\s*\[([^\]]*)\]", "") or ""
        font_ids = [
            value
            for value in re.findall(r"\d+", fonts_raw)
            if len(value) <= _MAX_FONT_ID_LENGTH
        ]
        blur = grab(r"blur\s*:\s*(true|false)", "false") == "true"
        orig_w = _parse_dimension(grab(r"origWidth\s*:\s*([\d.]+)", "0"))
        orig_h = _parse_dimension(grab(r"origHeight\s*:\s*([\d.]+)", "0"))

        if len(num_s) > len(str(_MAX_PAGE_NUMBER)):
            continue
        num = int(num_s)
        if not 1 <= num <= _MAX_PAGE_NUMBER:
            continue
        record = Page(
            num=num,
            width=orig_w,
            height=orig_h,
            orig_width=orig_w,
            orig_height=orig_h,
            content_url=content_url,
            font_ids=font_ids,
            blur=blur,
        )

        if num in pages and pages[num] != record:
            raise DownloadError(t("doc.conflicting_page", page=num))
        pages[num] = record

    # Only a count scoped to the document manager describes this document.
    for expected, actual in enumerate(sorted(pages), 1):
        if expected != actual:
            raise DownloadError(t("doc.missing_page", page=expected))
    count = re.search(r"\bdocManager\.(?:pageCount|totalPages)\s*=\s*(\d{1,7})\s*;", html)
    if count and int(count[1]) > len(pages):
        raise DownloadError(t("doc.missing_page", page=len(pages) + 1))

    fonts: dict[str, FontDef] = {}
    for match in _ADD_FONT_RE.finditer(html):
        fid, short, family, fallback, weight, style = match.groups()
        fonts[fid] = FontDef(
            id=fid,
            short=short,
            family=family or f"ff{fid}",
            fallback=fallback or "Arial, sans-serif",
            weight=weight or "normal",
            style=style or "normal",
        )

    prefix_match = re.search(
        r'docManager\.assetPrefix\s*=\s*["\']([^"\']+)["\']', html
    )
    asset_prefix = prefix_match.group(1) if prefix_match else None

    hosts_match = re.search(r"fontAggregatorHosts\s*=\s*\[([^\]]*)\]", html)
    font_hosts = (
        re.findall(r'["\']([^"\']+)["\']', hosts_match.group(1))
        if hosts_match
        else []
    )
    font_hosts = [host for host in font_hosts if is_safe_scribd_url(host)]
    if not font_hosts:
        font_hosts = ["https://html.scribdassets.com"]

    return (
        sorted(pages.values(), key=lambda p: p.num),
        fonts,
        asset_prefix,
        font_hosts,
        _title_from_html(html),
    )


# ---------------------------------------------------------------------------
# HTTP helpers
# ---------------------------------------------------------------------------

_thread_local = threading.local()


class _HeaderWatch:
    """Interrupt header reads on the connection owned by this worker."""

    def getresponse(self):
        pending = getattr(_thread_local, "pending", None)
        if pending is None or self.sock is None:
            return super().getresponse()
        cancel, deadline = pending
        sock = self.sock
        # On Windows shutdown alone may not wake a blocked socket poll.
        while not getattr(sock, "pending", lambda: 0)():
            if cancel.is_set() or time.monotonic() >= deadline:
                self.close()
                _check_cancel(cancel)
                raise TimeoutError("Header deadline exceeded")
            if select.select([sock], [], [], 0.1)[0]:
                break
        stop = threading.Event()

        def watch():
            while not stop.wait(0.1):
                if cancel.is_set() or time.monotonic() >= deadline:
                    try:
                        sock.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                    return

        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        try:
            return super().getresponse()
        finally:
            stop.set()
            watcher.join()


class _HTTPPool(connectionpool.HTTPConnectionPool):
    class ConnectionCls(_HeaderWatch, connectionpool.HTTPConnectionPool.ConnectionCls):
        pass


class _HTTPSPool(connectionpool.HTTPSConnectionPool):
    class ConnectionCls(_HeaderWatch, connectionpool.HTTPSConnectionPool.ConnectionCls):
        pass


class _AssetAdapter(requests.adapters.HTTPAdapter):
    def init_poolmanager(self, *args, **kwargs):
        super().init_poolmanager(*args, **kwargs)
        self.poolmanager.pool_classes_by_scheme = {"http": _HTTPPool, "https": _HTTPSPool}


class _ManualRedirectSession(requests.Session):
    def resolve_redirects(self, *args, **kwargs):
        # Requests prepares Response.next even with allow_redirects=False.
        # That preparation drains the redirect body before returning it.
        # The downloader handles every redirect itself and closes it unread.
        return iter(())


def _http() -> requests.Session:
    """A per-thread requests session with browser-like headers."""
    session = getattr(_thread_local, "session", None)
    if session is None:
        session = _ManualRedirectSession()
        for scheme in ("http://", "https://"):
            session.mount(scheme, _AssetAdapter())
        session.headers.update(
            {
                "User-Agent": BROWSER_USER_AGENT,
                "Referer": SCRIBD_REFERER,
                "Accept-Language": "en-US,en;q=0.9",
            }
        )
        _thread_local.session = session
    return session


def _check_cancel(cancel: threading.Event) -> None:
    if cancel.is_set():
        raise CancelledError()


def _require_safe_asset_url(url: str) -> None:
    if not is_safe_scribd_url(url):
        raise DownloadError(t("fetch.unsafe_url", url=url))


def _iter_response_content(response):
    """Yield decoded chunks while treating socket reads as deadline polls."""
    raw = getattr(response, "raw", None)
    http_response = getattr(raw, "_fp", None)
    decode = getattr(raw, "_decode", None)
    init_decoder = getattr(raw, "_init_decoder", None)
    if http_response is None or decode is None or init_decoder is None:
        yield from response.iter_content(chunk_size=64 * 1024)
        return

    try:
        socket_io = http_response.fp.raw
        if not isinstance(socket_io._sock, socket.socket):
            raise AttributeError("not a concrete socket")
        socket_io._sock.settimeout(HTTP_READ_POLL_SECONDS)
    except (AttributeError, OSError):
        yield from response.iter_content(chunk_size=64 * 1024)
        return

    # Calling http.client directly bypasses urllib3's decoder initialization.
    init_decoder()
    while True:
        try:
            data = http_response.read1(64 * 1024)
        except TimeoutError:
            # socket.SocketIO remembers a timeout and otherwise rejects future
            # reads. Reset that transient flag without releasing the response.
            socket_io._timeout_occurred = False
            yield b""
            continue
        if not data:
            if http_response.length:
                raise requests.ConnectionError("Incomplete HTTP response body")
            tail = decode(b"", True, True)
            if tail:
                yield tail
            # We consumed the complete body outside urllib3's normal read loop.
            # Return the live connection before Response.close() discards it.
            raw.release_conn()
            return
        decoded = decode(data, True, False)
        if decoded:
            yield decoded


def _interrupt_response_transport(response) -> None:
    """Abort a blocked requests socket; close portable responses as fallback."""
    try:
        # requests -> urllib3 -> http.client -> buffered socket. The connection
        # object may already be detached, but this owned socket remains present.
        sock = response.raw._fp.fp.raw._sock
        sock.shutdown(socket.SHUT_RDWR)
        sock.close()
    except Exception:
        pass
    try:
        response.close()
    except Exception:
        pass


def _read_response_bytes(
    response, cancel: threading.Event, max_bytes: int, budget: _ByteBudget | None = None
) -> bytes:
    """Read and close a streamed response with bounded memory and deadlines."""
    raw_deadline = getattr(response, "_scribd_deadline", None)
    deadline = raw_deadline if isinstance(raw_deadline, (int, float)) else None
    chunks: list[bytes] = []
    total = 0
    stop_watcher = threading.Event()

    def interrupt_blocked_read() -> None:
        while not stop_watcher.is_set():
            remaining = 0.1 if deadline is None else deadline - time.monotonic()
            if cancel.is_set() or remaining <= 0:
                _interrupt_response_transport(response)
                return
            stop_watcher.wait(min(0.1, remaining))

    watcher = threading.Thread(target=interrupt_blocked_read, daemon=True)
    watcher.start()
    try:
        limit = int(max_bytes)
        if limit < 1:
            raise ValueError("max_bytes must be positive")
        for chunk in _iter_response_content(response):
            _check_cancel(cancel)
            if deadline is not None and time.monotonic() > deadline:
                raise requests.Timeout("Response exceeded its total time limit")
            if not chunk:
                continue
            total += len(chunk)
            if total > limit:
                raise DownloadError(
                    t("fetch.too_large", limit=max(1, limit // (1024 * 1024)))
                )
            if budget is not None:
                budget.charge(len(chunk))
            chunks.append(chunk)
        _check_cancel(cancel)
        if deadline is not None and time.monotonic() > deadline:
            raise requests.Timeout("Response exceeded its total time limit")
        return b"".join(chunks)
    except BaseException:
        if cancel.is_set():
            raise CancelledError() from None
        if deadline is not None and time.monotonic() > deadline:
            raise requests.Timeout("Response exceeded its total time limit") from None
        raise
    finally:
        stop_watcher.set()
        watcher.join(timeout=1)
        response.close()


def _redirect_target(response, current_url: str) -> Optional[str]:
    if response.status_code not in {301, 302, 303, 307, 308}:
        return None
    location = response.headers.get("location", "").strip()
    if not location:
        raise DownloadError(t("page.http", status=response.status_code))
    target = urljoin(current_url, location)
    _require_safe_asset_url(target)
    return target


def _remaining_transfer_time(deadline: float) -> float:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise requests.Timeout("Response exceeded its total time limit")
    return remaining


def _http_get(
    url: str,
    cancel: threading.Event,
    *,
    timeout: int,
    headers: Optional[dict[str, str]] = None,
):
    """GET an asset without ever following a redirect to an untrusted host."""
    current = url
    deadline = time.monotonic() + timeout
    for _ in range(6):
        _check_cancel(cancel)
        _require_safe_asset_url(current)
        remaining = _remaining_transfer_time(deadline)
        _thread_local.pending = (cancel, deadline)
        try:
            response = _http().get(
                current,
                timeout=(min(remaining, HTTP_CONNECT_TIMEOUT_LIMIT), remaining),
                headers=headers,
                allow_redirects=False,
                stream=True,
            )
        except Exception:
            _check_cancel(cancel)
            _remaining_transfer_time(deadline)
            raise
        finally:
            _thread_local.pending = None
        response._scribd_deadline = deadline
        try:
            target = _redirect_target(response, current)
        except BaseException:
            response.close()
            raise
        if target is None:
            return response
        response.close()
        current = target
    raise requests.TooManyRedirects(f"Too many redirects for {url}")


def _cffi_get(session, url: str, cancel: threading.Event, *, timeout: int):
    """curl_cffi equivalent of :func:`_http_get` for document pages."""
    current = url
    deadline = time.monotonic() + timeout
    for _ in range(6):
        _check_cancel(cancel)
        _require_safe_asset_url(current)
        response = session.get(
            current, timeout=_remaining_transfer_time(deadline), allow_redirects=False, stream=True
        )
        response._scribd_deadline = deadline
        try:
            target = _redirect_target(response, current)
        except BaseException:
            response.close()
            raise
        if target is None:
            return response
        response.close()
        current = target
    raise requests.TooManyRedirects(f"Too many redirects for {url}")


def _sleep_cancel(seconds: float, cancel: threading.Event) -> None:
    deadline = time.monotonic() + seconds
    while True:
        _check_cancel(cancel)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return
        time.sleep(min(0.15, remaining))


def _fetch_document_html(
    url: str,
    doc_id: str,
    log: LogCallback,
    cancel: threading.Event,
    *,
    retries: int = 3,
    timeout: int = 60,
    max_bytes: int = 128 * 1024 * 1024,
    budget: _ByteBudget | None = None,
) -> tuple[str, str]:
    """Fetch the main Scribd document page with browser impersonation."""
    session = cffi_requests.Session(impersonate="chrome")
    candidates = [url]
    canonical = f"https://www.scribd.com/document/{doc_id}"
    if canonical not in candidates:
        candidates.append(canonical)

    last_error = ""
    attempt_count = max(1, retries)
    try:
        for candidate_index, candidate in enumerate(candidates):
            for attempt in range(1, attempt_count + 1):
                _check_cancel(cancel)
                try:
                    response = _cffi_get(session, candidate, cancel, timeout=timeout)
                    data = _read_response_bytes(
                        response, cancel, max_bytes, budget=budget
                    )
                    text = data.decode("utf-8", errors="replace")
                    if (
                        response.status_code == 200
                        and "docManager.addPage" in text
                    ):
                        return text, str(response.url)
                    if response.status_code == 200:
                        head = text[:6000]
                        if "Client Challenge" in head or "_fs-ch-" in head:
                            last_error = t("fetch.challenge")
                        else:
                            last_error = t("fetch.no_data")
                    else:
                        last_error = t("fetch.http", status=response.status_code)
                except CancelledError:
                    raise
                except DownloadError:
                    raise
                except Exception as exc:  # network / TLS errors
                    last_error = t("fetch.network", error=exc)
                if attempt < attempt_count:
                    _sleep_cancel(0.8 * attempt, cancel)
            # If the locale-specific host failed, try the canonical www URL next.
            if candidate_index + 1 < len(candidates):
                log(t("fetch.retry_main"))
    finally:
        session.close()

    raise DownloadError(
        t("fetch.failed", error=last_error or t("fetch.unknown_error"))
    )


def decode_jsonp(text: str) -> Optional[str]:
    """Decode a Scribd page JSONP response into HTML."""
    stripped = (text or "").strip()
    if not stripped:
        return None
    if stripped.startswith("<"):
        return stripped

    match = re.search(r"callback\s*\((.*)\)\s*;?\s*$", stripped, re.S)
    payload = match.group(1).strip() if match else stripped
    try:
        data = json.loads(payload)
    except Exception:
        return None

    if isinstance(data, list):
        decoded = "".join(part for part in data if isinstance(part, str))
        return decoded if decoded.strip() else None
    if isinstance(data, str):
        return data if data.strip() else None
    return None


def _fetch_page_body(
    page: Page,
    cancel: threading.Event,
    retries: int,
    timeout: int,
    max_bytes: int = 128 * 1024 * 1024,
    budget: _ByteBudget | None = None,
) -> str:
    if not page.content_url:
        raise DownloadError(t("page.missing_url", page=page.num))
    last_error = ""
    for attempt in range(1, max(1, retries) + 1):
        _check_cancel(cancel)
        try:
            response = _http_get(
                page.content_url, cancel, timeout=timeout
            )
            data = _read_response_bytes(response, cancel, max_bytes, budget=budget)
            if response.status_code == 200:
                # Scribd JSONP is UTF-8; don't let requests guess latin-1.
                text = data.decode("utf-8", errors="replace")
                html = decode_jsonp(text)
                if html is not None:
                    head = html[:10000].lower()
                    challenge = "client challenge" in head or "_fs-ch-" in head
                    full_document = "<html" in head or "<!doctype" in head
                    if not challenge and not (full_document and "newpage" not in head):
                        return html
                last_error = t("page.unexpected_data")
            else:
                response.close()
                last_error = t("page.http", status=response.status_code)
                if response.status_code in (401, 403, 404, 410):
                    break
        except CancelledError:
            raise
        except DownloadError:
            raise
        except Exception as exc:
            last_error = str(exc)
        if attempt < retries:
            _sleep_cancel(min(0.6 * (2 ** (attempt - 1)), 4.0), cancel)
    raise DownloadError(
        t("page.failed", page=page.num, error=last_error)
    )


# ---------------------------------------------------------------------------
# Image extraction / downloading
# ---------------------------------------------------------------------------

_IMG_TAG_RE = re.compile(r"<img\b[^>]*>", re.I)
_ATTR_ORIG_RE = re.compile(r'(?<![\w-])orig\s*=\s*(?:"([^"]*)"|\'([^\']*)\')', re.I)
_ATTR_SRC_RE = re.compile(r'(?<![\w-])src\s*=\s*(?:"([^"]*)"|\'([^\']*)\')', re.I)
_ALLOWED_IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}


def _img_source(tag: str) -> str:
    for pattern in (_ATTR_ORIG_RE, _ATTR_SRC_RE):
        match = pattern.search(tag)
        if match:
            return (match.group(1) or match.group(2) or "").strip()
    return ""


def normalize_image_url(raw: str, base_url: str = "https://www.scribd.com/") -> str:
    url = html_mod.unescape((raw or "").strip())
    if not url:
        return ""
    if url.startswith("//"):
        url = "https:" + url
    elif url.startswith("http://"):
        url = "https://" + url[7:]
    elif url.startswith("/"):
        url = base_url.rstrip("/") + url
    elif not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", url):
        url = base_url.rstrip("/") + "/" + url
    # html.scribd.com serves the full-quality JPEGs; html.scribdassets.com
    # serves smaller WebP versions under the same path.  Always prefer the
    # full-quality host (download_image falls back to the other host).
    if (
        url.startswith("https://html.scribdassets.com/")
        and "/images/" in url
    ):
        url = "https://html.scribd.com/" + url[len("https://html.scribdassets.com/"):]
    return url if is_safe_scribd_url(url) else ""


def extract_image_urls(body_html: str) -> list[str]:
    urls: list[str] = []
    for match in _IMG_TAG_RE.finditer(body_html):
        src = _img_source(match.group(0))
        if not src or src.lower().startswith("data:"):
            continue
        url = normalize_image_url(src)
        if url and url not in urls:
            urls.append(url)
    return urls


def _image_ext_from_bytes(data: bytes, content_type: str, url: str) -> str:
    media_type = (content_type or "").split(";")[0].strip().lower()
    avif_signature = (
        len(data) >= 16
        and data[4:8] == b"ftyp"
        and (
            data[8:12] in {b"avif", b"avis"}
            or b"avif" in data[16:64]
            or b"avis" in data[16:64]
        )
    )
    if media_type == "image/avif" or avif_signature:
        raise DownloadError(t("image.unsupported_format", format="AVIF"))
    from PIL import Image

    extensions = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "GIF": ".gif", "BMP": ".bmp"}
    try:
        with Image.open(io.BytesIO(data), formats=list(extensions)) as image:
            if image.width * image.height > 64_000_000:
                raise ValueError("Image exceeds the pixel limit")
            extension = extensions[image.format]
            image.verify()
        # verify() alone does not decode truncated JPEG scan data.
        with Image.open(io.BytesIO(data), formats=list(extensions)) as image:
            image.load()
        return extension
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise ValueError(t("image.invalid")) from exc


def _validate_inline_images(body: str) -> None:
    for match in _IMG_TAG_RE.finditer(body):
        src = _img_source(match[0])
        if src.lower().startswith("data:"):
            try:
                payload = "".join(src.partition(",")[2].split())
                _image_ext_from_bytes(base64.b64decode(payload, validate=True), "", "")
            except ValueError as exc:
                raise DownloadError(t("image.invalid")) from exc


def _image_candidates(url: str) -> list[str]:
    candidates = [url]
    if "://html.scribd.com/" in url:
        candidates.append(url.replace("://html.scribd.com/", "://html.scribdassets.com/"))
    elif "://html.scribdassets.com/" in url:
        candidates.append(url.replace("://html.scribdassets.com/", "://html.scribd.com/"))
    return candidates


def download_image(
    url: str,
    temp_dir: Path,
    cancel: threading.Event,
    retries: int = 3,
    timeout: int = 60,
    max_bytes: int = 128 * 1024 * 1024,
    budget: _ByteBudget | None = None,
    temp_budget: _ByteBudget | None = None,
) -> str:
    """Download one image and return its local file name inside temp_dir."""
    _require_safe_asset_url(url)
    base = "img_" + hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]
    for ext in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"):
        existing = temp_dir / (base + ext)
        if existing.is_file():
            try:
                if _image_ext_from_bytes(existing.read_bytes(), "", url) == ext:
                    return existing.name
            except ValueError:
                pass

    last_error = ""
    for candidate in _image_candidates(url):
        for attempt in range(1, max(1, retries) + 1):
            _check_cancel(cancel)
            try:
                response = _http_get(
                    candidate,
                    cancel,
                    timeout=timeout,
                    headers={
                        "Accept": "image/jpeg,image/png,image/webp,image/gif,image/bmp"
                    },
                )
                data = _read_response_bytes(
                    response, cancel, max_bytes, budget=budget
                )
                if response.status_code == 200:
                    ext = _image_ext_from_bytes(
                        data, response.headers.get("content-type", ""), candidate
                    )
                    dest = temp_dir / (base + ext)
                    if temp_budget is not None:
                        temp_budget.charge(len(data))
                    dest.write_bytes(data)
                    return dest.name
                if response.status_code != 200:
                    response.close()
                last_error = t("page.http", status=response.status_code)
                if response.status_code in (401, 403, 404, 410):
                    break
            except CancelledError:
                raise
            except DownloadError:
                raise
            except Exception as exc:
                last_error = str(exc)
            if attempt < retries:
                _sleep_cancel(min(0.5 * (2 ** (attempt - 1)), 3.0), cancel)
    raise DownloadError(
        t("image.failed", error=last_error or t("fetch.unknown_error"))
    )


def _set_img_local(tag: str, local_name: str) -> str:
    """Point an <img> tag at a local file, replacing orig/src attributes."""
    tag = re.sub(
        r"\s+orig\s*=\s*(?:\"[^\"]*\"|'[^']*')", "", tag, count=1, flags=re.I
    )
    if re.search(r"\ssrc\s*=", tag, re.I):
        tag = re.sub(
            r"(\ssrc\s*=\s*)(?:\"[^\"]*\"|'[^']*')",
            lambda m: f'{m.group(1)}"{local_name}"',
            tag,
            count=1,
            flags=re.I,
        )
    else:
        tag = re.sub(
            r"\s*(/?>)\s*$",
            lambda m: f' src="{local_name}"{m.group(1)}',
            tag,
            count=1,
        )
    return tag


def rewrite_images(body_html: str, downloaded: dict[str, str]) -> str:
    """Replace remote image URLs with local files for offline rendering."""

    def repl(match: re.Match) -> str:
        tag = match.group(0)
        src = _img_source(tag)
        if not src or src.lower().startswith("data:"):
            return tag
        url = normalize_image_url(src)
        local = downloaded.get(url)
        # Never leave a remote or relative resource for the local-file browser.
        return _set_img_local(tag, local or "")

    return _IMG_TAG_RE.sub(repl, body_html)


# ---------------------------------------------------------------------------
# Page HTML preparation
# ---------------------------------------------------------------------------

_NEWPAGE_OPEN_RE = re.compile(r"<div\b[^>]*\bclass\s*=\s*[\"'][^\"']*\bnewpage\b[^>]*>", re.I)


def _page_dimensions(style: str) -> dict[str, int]:
    sizes = {}
    important = set()
    for part in style.lower().split(";"):
        name, _, value = part.partition(":")
        name = name.strip()
        if name not in {"width", "height"}:
            continue
        match = re.fullmatch(r"(\d+(?:\.\d+)?)px\s*(!\s*important)?", value.strip())
        if match and (match[2] or name not in important):
            size = _parse_dimension(match[1])
            if size:
                sizes[name] = size
                if match[2]:
                    important.add(name)
    return sizes


def _sanitize_page_html(body: str) -> str:
    return sanitize_page_html(body)


def _page_has_visible_content(body: str) -> bool:
    text = html_mod.unescape(re.sub(r"<[^>]+>", "", body))
    if text.strip():
        return True
    return any(
        _img_source(match.group(0))
        for match in _IMG_TAG_RE.finditer(body)
    )


def _is_full_page_image(body: str, page: Page) -> bool:
    """Whether a single image can be embedded without discarding CSS layout."""
    if html_mod.unescape(re.sub(r"<[^>]+>", "", body)).strip():
        return False

    dimensions = {"width": page.width, "height": page.height}

    def matches_dimension(value: str, expected: int, unit: str) -> bool:
        match = re.fullmatch(r"(\d+(?:\.\d+)?)" + unit, value)
        return bool(match and abs(float(match[1]) - expected) <= 1)

    images = 0
    for tag in re.findall(r"<[^>]+>", body):
        if re.fullmatch(r"</(?:div|span)>", tag):
            continue
        name = re.match(r"<(div|span|img)\b", tag)
        if not name:
            return False
        is_image = name[1] == "img"
        attrs = dict(re.findall(r'\s([a-z]+)="([^"]*)"', tag))
        style = {}
        for part in attrs.get("style", "").split(";"):
            prop, separator, value = part.partition(":")
            if separator:
                style[prop.strip()] = value.strip()
        for prop, value in style.items():
            if prop in dimensions and matches_dimension(value, dimensions[prop], "px"):
                continue
            if prop in {"left", "top"} and value in {"0", "0px", "0%"}:
                continue
            if prop == "position" and value in {"absolute", "relative"}:
                continue
            return False
        if is_image:
            images += 1
            for prop, expected in dimensions.items():
                if prop not in style and not matches_dimension(attrs.get(prop, ""), expected, ""):
                    return False
    return images == 1


def _prepare_page_body(body: str, page: Page) -> None:
    body = _sanitize_page_html(body)
    if not body or not _page_has_visible_content(body):
        raise DownloadError(t("page.empty", page=page.num))

    if page.width <= 0:
        page.width = page.orig_width or 900
    if page.height <= 0:
        page.height = page.orig_height or 1200
    open_tag = _NEWPAGE_OPEN_RE.search(body)
    if open_tag:
        tag = open_tag.group(0)
        wm = re.search(r"style\s*=\s*[\"']([^\"']*)[\"']", tag, re.I)
        style = wm.group(1) if wm else ""
        dimensions = _page_dimensions(style)
        page.width = dimensions.get("width", page.width)
        page.height = dimensions.get("height", page.height)
    else:
        body = (
            f'<div class="newpage" id="page{page.num}" '
            f'style="width: {page.width}px; height:{page.height}px">{body}</div>'
        )

    page.body_html = body
    page.image_urls = extract_image_urls(body)
    has_text = ("text_layer" in body) or bool(page.font_ids)
    img_tag_count = len(_IMG_TAG_RE.findall(body))
    direct_image = (
        not has_text
        and img_tag_count == 1
        and bool(page.image_urls)
        and _is_full_page_image(body, page)
    )
    page.is_html = not direct_image


# ---------------------------------------------------------------------------
# Fonts and CSS used by the headless browser renderer
# ---------------------------------------------------------------------------

def _fetch_font_group(
    keys: list[str],
    prefix: str,
    host: str,
    cancel: threading.Event,
    log: LogCallback,
    retries: int,
    timeout: int,
    max_bytes: int = 128 * 1024 * 1024,
    budget: _ByteBudget | None = None,
) -> str:
    url = f"{host.rstrip('/')}/{prefix}/{','.join(keys)}/12/ttfs.css"
    for attempt in range(1, max(1, retries) + 1):
        _check_cancel(cancel)
        try:
            response = _http_get(
                url,
                cancel,
                timeout=timeout,
                headers={"Referer": SCRIBD_REFERER},
            )
            if response.status_code == 200:
                data = _read_response_bytes(
                    response, cancel, max_bytes, budget=budget
                )
                css = sanitize_font_css(data.decode("utf-8", errors="replace"))
                if css.strip():
                    return css
            else:
                response.close()
            if response.status_code in (400, 404, 414):
                break
        except CancelledError:
            raise
        except DownloadError:
            raise
        except Exception:
            pass
        if attempt < retries:
            _sleep_cancel(min(0.6 * (2 ** (attempt - 1)), 4.0), cancel)

    if len(keys) > 1:
        mid = len(keys) // 2
        pieces = (
            _fetch_font_group(group, prefix, host, cancel, log, retries, timeout, max_bytes, budget)
            for group in (keys[:mid], keys[mid:])
        )
        return "\n".join(piece for piece in pieces if piece.strip())
    return ""


def fetch_font_css(
    used_ids: set[str],
    fonts: dict[str, FontDef],
    prefix: Optional[str],
    hosts: list[str],
    cancel: threading.Event,
    log: LogCallback,
    retries: int = 3,
    timeout: int = 60,
    max_bytes: int = 128 * 1024 * 1024,
    budget: _ByteBudget | None = None,
) -> str:
    """Download @font-face CSS (base64 fonts) for all used font ids."""
    if not used_ids or not prefix or not hosts:
        return ""
    families: dict[str, str] = {}
    for fid in sorted(used_ids, key=lambda x: (not x.isdigit(), int(x) if x.isdigit() else 0, x)):
        font = fonts.get(fid)
        if font:
            families[font.key] = font.family.casefold()
    keys = list(families)
    if not keys:
        return ""

    chunk_size = 60
    parts: list[str] = []
    for start in range(0, len(keys), chunk_size):
        chunk = keys[start:start + chunk_size]
        for host in hosts:
            css = _fetch_font_group(
                chunk, prefix, host, cancel, log, retries, timeout, max_bytes, budget
            )
            if not css.strip():
                continue
            resolved = set()
            for rule in re.findall(r"@font-face\s*\{[^{}]*\}", css, re.I):
                match = re.search(r"font-family\s*:\s*([^;}]+)", rule, re.I)
                if match:
                    family = match[1].strip(" \t\r\n'\"").casefold()
                    if family in {families[key] for key in chunk}:
                        resolved.add(family)
                        parts.append(rule)
            chunk = [key for key in chunk if families[key] not in resolved]
            if not chunk:
                break
        for key in chunk:
            log(t("font.warning", font=key, error=t("page.unexpected_data")))
    return "\n".join(dict.fromkeys(parts))


def _safe_font_family(value: str, fallback: str) -> str:
    family = re.sub(r"[^a-zA-Z0-9_-]", "", value or "")
    return family or fallback


def _safe_font_fallback(value: str) -> str:
    value = re.sub(r"[\\;{}<>@]", "", value or "")
    if re.search(r"url\s*\(|expression\s*\(|javascript\s*:", value, re.I):
        return "Arial, sans-serif"
    return value.strip() or "Arial, sans-serif"


def _build_font_rules(used_ids: set[str], fonts: dict[str, FontDef]) -> str:
    rules: list[str] = []
    for fid in sorted(used_ids, key=lambda x: (not x.isdigit(), int(x) if x.isdigit() else 0, x)):
        font = fonts.get(fid)
        if not font:
            continue
        family = _safe_font_family(font.family, f"ff{fid}")
        fallback = _safe_font_fallback(font.fallback)
        weight = (font.weight or "normal").strip().lower()
        if weight not in {"normal", "bold", "bolder", "lighter"} and not re.fullmatch(
            r"[1-9]00", weight
        ):
            weight = "normal"
        style = (font.style or "normal").strip().lower()
        if style not in {"normal", "italic", "oblique"}:
            style = "normal"
        rules.append(
            f".{family}, .{family} span {{ font-family: {family}, {fallback}; "
            f"font-weight: {weight}; font-style: {style}; }}"
        )
    return "\n".join(rules)


def _build_base_css() -> str:
    rules = [
        "html, body { margin: 0; padding: 0; background: #fff; }",
        "* { -webkit-print-color-adjust: exact; print-color-adjust: exact; }",
        ".pw { overflow: hidden; position: relative; background: #fff; "
        "break-after: page; page-break-after: always; contain: strict; }",
        ".pw:last-child { break-after: auto; page-break-after: auto; }",
        ".pw > .newpage { position: absolute !important; left: 0 !important; top: 0 !important; }",
        ".newpage { white-space: nowrap; position: relative; top: 0; left: 0; "
        "text-rendering: auto; color: #000; overflow: hidden; }",
        ".image_layer { width: 0; height: 0; position: absolute; top: 0; left: 0; z-index: 1; }",
        ".image_layer .absimg { position: absolute; pointer-events: none; border: none; "
        "left: 0; -webkit-user-drag: none; }",
        ".image_layer .absimg::selection { background-color: transparent; }",
        ".link_layer, .text_layer { width: 0; height: 0; position: absolute; top: 0; left: 0; }",
        ".text_layer { transform: scale(.2); transform-origin: top left; z-index: 2; }",
        ".text_layer div, .text_layer span { white-space: nowrap; padding: 0; margin: 0; "
        "border: none; line-height: 1; }",
        ".text_layer span { height: 1px; }",
        ".text_layer span.a, .text_layer span.g { position: absolute; border: none; left: 0; }",
        ".text_layer span.w { white-space: nowrap; padding: 0; margin: 0; border: none; "
        "height: 1px; line-height: 1; display: inline-block; }",
        ".text_layer a.ll { position: absolute; display: block; color: inherit; "
        "text-decoration: none; }",
        ".text_layer span.l { white-space: nowrap; padding: 0; border: none; height: 1px; "
        "line-height: 1; display: inline; margin: 0; }",
        ".text_layer span.l1 { white-space: nowrap; padding: 0; border: none; height: 1px; "
        "line-height: 1; display: inline; margin: 0 0 0 -1px; }",
        ".text_layer span.extracted_term_highlight { cursor: pointer; }",
    ]
    for i in range(2, 65):
        rules.append(
            f".text_layer span.l{i} {{ white-space: nowrap; padding: 0; border: none; "
            f"height: 1px; line-height: 1; display: inline; margin: 0 0 0 -{i}px; }}"
        )
    for i in range(1, 65):
        rules.append(
            f".text_layer span.w{i} {{ white-space: nowrap; padding: 0; margin: 0; "
            f"border: none; height: 1px; line-height: 1; display: inline-block; "
            f"width: {i}px; }}"
        )
    return "\n".join(rules)


# ---------------------------------------------------------------------------
# Browser detection / headless rendering
# ---------------------------------------------------------------------------

def _browser_candidates(explicit: Optional[str] = None):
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


def find_browser(explicit: Optional[str] = None) -> Optional[str]:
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


if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class _JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _IO_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_uint64),
            ("WriteOperationCount", ctypes.c_uint64),
            ("OtherOperationCount", ctypes.c_uint64),
            ("ReadTransferCount", ctypes.c_uint64),
            ("WriteTransferCount", ctypes.c_uint64),
            ("OtherTransferCount", ctypes.c_uint64),
        ]

    class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _JOBOBJECT_BASIC_LIMIT_INFORMATION),
            ("IoInfo", _IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    class _JOBOBJECT_BASIC_ACCOUNTING_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("TotalUserTime", ctypes.c_int64),
            ("TotalKernelTime", ctypes.c_int64),
            ("ThisPeriodTotalUserTime", ctypes.c_int64),
            ("ThisPeriodTotalKernelTime", ctypes.c_int64),
            ("TotalPageFaultCount", wintypes.DWORD),
            ("TotalProcesses", wintypes.DWORD),
            ("ActiveProcesses", wintypes.DWORD),
            ("TotalTerminatedProcesses", wintypes.DWORD),
        ]

    _k32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    _k32.CreateJobObjectW.restype = wintypes.HANDLE
    _k32.SetInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    _k32.SetInformationJobObject.restype = wintypes.BOOL
    _k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    _k32.AssignProcessToJobObject.restype = wintypes.BOOL
    _k32.QueryInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    _k32.QueryInformationJobObject.restype = wintypes.BOOL
    _k32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _k32.TerminateJobObject.restype = wintypes.BOOL
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _k32.CloseHandle.restype = wintypes.BOOL

    def _attach_kill_job(proc: subprocess.Popen):
        """Put the browser process in a job so helper processes can be
        awaited (and killed) together with it."""
        job = None
        try:
            job = _k32.CreateJobObjectW(None, None)
            if not job:
                return None
            info = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
            info.BasicLimitInformation.LimitFlags = 0x2000  # KILL_ON_JOB_CLOSE
            if not _k32.SetInformationJobObject(
                job, 9, ctypes.byref(info), ctypes.sizeof(info)
            ):
                _k32.CloseHandle(job)
                return None
            if not _k32.AssignProcessToJobObject(
                job, wintypes.HANDLE(int(proc._handle))  # type: ignore[attr-defined]
            ):
                # The current process may itself be in a job; fall back.
                _k32.CloseHandle(job)
                return None
            return job
        except Exception:
            if job:
                try:
                    _k32.CloseHandle(job)
                except Exception:
                    pass
            return None

    def _job_active_processes(job) -> int:
        try:
            info = _JOBOBJECT_BASIC_ACCOUNTING_INFORMATION()
            if not _k32.QueryInformationJobObject(
                job, 1, ctypes.byref(info), ctypes.sizeof(info), None
            ):
                return 0
            return int(info.ActiveProcesses)
        except Exception:
            return 0

    def _wait_job_exit(job, timeout: float = 4.0) -> None:
        if not job:
            return
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline and _job_active_processes(job) > 0:
            time.sleep(0.05)

    def _close_job(job, terminate: bool = False) -> None:
        if not job:
            return
        try:
            if terminate:
                _k32.TerminateJobObject(job, 1)
            else:
                _k32.CloseHandle(job)  # kills any remaining helpers
        except Exception:
            pass


def _kill_process_tree(proc: subprocess.Popen, job=None) -> None:
    if os.name == "posix":
        # The browser is started with start_new_session=True, making its PID
        # the process-group ID.  Kill helpers as well as the main process; never
        # wait for a helper-held stderr descriptor to reach EOF.
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (AttributeError, OSError):
            pass
        try:
            proc.kill()
        except Exception:
            pass
        try:
            proc.wait(timeout=5)
        except Exception:
            # SIGKILL should make this prompt.  A final wait ensures the direct
            # child is reaped rather than leaving a zombie after cancellation.
            try:
                proc.wait(timeout=1)
            except Exception:
                pass
        return

    try:
        if os.name == "nt":
            if job:
                _close_job(job, terminate=True)
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
    except Exception:
        pass
    try:
        proc.kill()
    except Exception:
        pass
    try:
        proc.wait(timeout=5)
    except Exception:
        pass
    if os.name == "nt" and job:
        try:
            _k32.CloseHandle(job)
        except Exception:
            pass


class _ProfileLock:
    """Non-blocking OS lock for the shared browser profile directory.

    If another instance of the app is rendering at the same time, the lock
    cannot be acquired and that run falls back to a private temp profile.
    """

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self._fh = None
        self.acquired = False

    def acquire(self) -> bool:
        fh = None
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            lock_path = self.directory.parent / (self.directory.name + ".lock")
            fh = open(lock_path, "a+b")
            fh.seek(0, os.SEEK_END)
            if fh.tell() == 0:
                fh.write(b"\0")
                fh.flush()
            fh.seek(0)
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._fh = fh
            self.acquired = True
        except Exception:
            try:
                if fh is not None:
                    fh.close()
            except Exception:
                pass
            self._fh = None
            self.acquired = False
        return self.acquired

    def release(self) -> None:
        fh = self._fh
        self._fh = None
        if fh is not None:
            try:
                fh.seek(0)
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except Exception:
                pass
            try:
                fh.close()
            except Exception:
                pass
        self.acquired = False


def _shared_browser_profile() -> Path:
    if sys.platform.startswith("win"):
        local = os.environ.get("LOCALAPPDATA")
        if local:
            return Path(local) / "ScribdPDFDownloader" / "browser-profile"
        return Path.home() / "AppData" / "Local" / "ScribdPDFDownloader" / "browser-profile"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "ScribdPDFDownloader" / "browser-profile"
    cache = os.environ.get("XDG_CACHE_HOME")
    root = Path(cache) if cache else Path.home() / ".cache"
    return root / "scribd-pdf-downloader" / "browser-profile"


def _run_browser_print(
    html_path: Path,
    pdf_path: Path,
    browser: str,
    profile_dir: Path,
    cancel: threading.Event,
    timeout: int = 300,
) -> tuple[int, str]:
    """Ask a headless Chromium browser to print an HTML file to PDF."""
    cmd = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--mute-audio",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-extensions",
        "--disable-background-networking",
        "--disable-component-update",
        "--disable-sync",
        "--disable-default-apps",
        "--metrics-recording-only",
        "--incognito",
        "--disable-cache",
        "--disable-application-cache",
        "--disk-cache-size=1",
        "--media-cache-size=1",
        f"--user-data-dir={profile_dir}",
        "--no-pdf-header-footer",
        f"--print-to-pdf={pdf_path}",
        "--virtual-time-budget=5000",
        "--run-all-compositor-stages-before-draw",
        html_path.resolve().as_uri(),
    ]
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
    # A file avoids both pipe deadlock and reads that wait for helper processes
    # holding stderr open.  Only a bounded tail is retained for diagnostics.
    with tempfile.TemporaryFile(prefix="scribd_browser_", suffix=".log") as stderr_file:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=stderr_file,
            creationflags=creationflags,
            start_new_session=os.name == "posix",
        )
        job = _attach_kill_job(proc) if os.name == "nt" else None
        deadline = time.monotonic() + timeout
        try:
            while proc.poll() is None:
                if cancel.is_set():
                    raise CancelledError()
                if time.monotonic() >= deadline:
                    raise DownloadError(t("render.timeout"))
                time.sleep(0.12)
        except BaseException:
            _kill_process_tree(proc, job)
            job = None
            raise

        # The browser's main process has exited.  Wait briefly for helper
        # processes in the Windows job to finish and release profile files.
        if os.name == "nt" and job:
            _wait_job_exit(job, timeout=4.0)
            # Closing the job (KILL_ON_JOB_CLOSE) terminates any stragglers.
            _close_job(job, terminate=False)
            job = None
        else:
            try:
                proc.wait(timeout=2)
            except Exception:
                pass

        stderr = ""
        try:
            stderr_file.flush()
            size = stderr_file.seek(0, os.SEEK_END)
            stderr_file.seek(max(0, size - 65536))
            stderr = stderr_file.read(65536).decode("utf-8", errors="replace")
        except Exception:
            pass
        return proc.returncode if proc.returncode is not None else -1, stderr or ""


def _build_batch_html(batch: list[Page], max_w: int, max_h: int) -> str:
    wrappers = "".join(
        f'<div class="pw" style="width:{max_w}px;height:{max_h}px">{page.body_html}</div>'
        for page in batch
    )
    csp = (
        "default-src 'none'; script-src 'none'; object-src 'none'; "
        "frame-src 'none'; connect-src 'none'; base-uri 'none'; "
        "form-action 'none'; img-src data: file:; font-src data: file:; "
        "style-src 'unsafe-inline' file:"
    )
    head = (
        '<!doctype html><html><head><meta charset="utf-8">'
        f'<meta http-equiv="Content-Security-Policy" content="{csp}">'
        '<link rel="stylesheet" href="fonts.css">'
        f"<style>@page {{ size: {max_w}px {max_h}px; margin: 0; }}\n"
        f"{_BASE_CSS}</style></head><body>"
    )
    return head + wrappers + "</body></html>"


@pdf_worker
def _pdf_page_count(path: Path) -> int:
    with pymupdf.open(path) as rendered:
        return rendered.page_count


def _render_group(
    group: list[Page],
    tag: str,
    temp_dir: Path,
    browser: str,
    profile_dir: Path,
    cancel: threading.Event,
    options: DownloadOptions,
    temp_budget: _ByteBudget | None = None,
) -> dict[int, tuple[Path, int]]:
    """Render a group of pages in one browser pass; returns page -> (pdf, index).

    If the browser output does not contain exactly one PDF page per input
    page (rare), the group is split in halves recursively.
    """
    max_w = max(p.width for p in group)
    max_h = max(p.height for p in group)
    html_path = temp_dir / f"render_{tag}.html"
    pdf_path = temp_dir / f"render_{tag}.pdf"

    payload = _build_batch_html(group, max_w, max_h).encode("utf-8")
    if temp_budget is not None:
        temp_budget.charge(len(payload))
    html_path.write_bytes(payload)
    if pdf_path.exists():
        try:
            pdf_path.unlink()
        except OSError:
            pass

    rc, stderr = _run_browser_print(
        html_path,
        pdf_path,
        browser,
        profile_dir,
        cancel,
        timeout=options.render_timeout,
    )
    _check_cancel(cancel)

    if not pdf_path.is_file() or pdf_path.stat().st_size < 500:
        tail = "\n".join(stderr.strip().splitlines()[-4:])
        raise DownloadError(
            t("render.browser_failed", code=rc, tail=tail)
        )

    pdf_size = pdf_path.stat().st_size
    if temp_budget is not None:
        temp_budget.charge(pdf_size)
    try:
        count = _pdf_page_count(pdf_path)
    except Exception as exc:
        raise DownloadError(t("render.read_pdf", error=exc)) from exc

    if count == len(group):
        return {page.num: (pdf_path, idx) for idx, page in enumerate(group)}

    if len(group) > 1:
        if not options.keep_temp:
            pdf_path.unlink()
            html_path.unlink()
            if temp_budget is not None:
                temp_budget.release(pdf_size + len(payload))
        mid = len(group) // 2
        result = _render_group(
            group[:mid], tag + "a", temp_dir, browser, profile_dir, cancel, options, temp_budget
        )
        result.update(
            _render_group(
                group[mid:], tag + "b", temp_dir, browser, profile_dir, cancel, options, temp_budget
            )
        )
        return result

    raise DownloadError(
        t("render.page_count", page=group[0].num, count=count)
    )


# ---------------------------------------------------------------------------
# PDF assembly
# ---------------------------------------------------------------------------

_OUTPUT_NAME_LOCK = threading.Lock()
_ACTIVE_OUTPUT_NAMES: set[str] = set()


def _output_name_key(path: Path) -> str:
    return os.path.normcase(str(path))


def _release_output_path(path: Path) -> None:
    """Release this process's reservation for a download output path."""
    with _OUTPUT_NAME_LOCK:
        _ACTIVE_OUTPUT_NAMES.discard(_output_name_key(path))


def _unique_output_path(
    output_dir: Path,
    title: str,
    doc_id: str,
    reserved_names: Optional[set[str]] = None,
    output_name: Optional[str] = None,
    cancel: threading.Event | None = None,
) -> Path:
    """Pick a non-existing PDF path, reserving it for parallel downloads.

    By default the document title is used.  When ``output_name`` is given,
    that user-chosen name is sanitized and used instead.
    """
    if reserved_names is None:
        reserved_names = set()
    default_name = sanitize_filename(title, f"scribd-document-{doc_id}")
    if output_name is not None and str(output_name).strip():
        name = sanitize_filename(str(output_name), default_name)
    else:
        name = default_name
    with _OUTPUT_NAME_LOCK:
        candidate = output_dir / f"{name}.pdf"
        counter = 2
        while (
            os.path.lexists(candidate)
            or _output_name_key(candidate) in reserved_names
            or _output_name_key(candidate) in _ACTIVE_OUTPUT_NAMES
        ):
            if cancel is not None:
                _check_cancel(cancel)
            candidate = output_dir / f"{name} ({counter}).pdf"
            counter += 1
        key = _output_name_key(candidate)
        reserved_names.add(key)
        # Keep the reservation until the completed temporary PDF is published.
        # A shared set supplied by a batch cannot protect separate direct calls.
        _ACTIVE_OUTPUT_NAMES.add(key)
        return candidate


def _create_sibling_temp(output_path: Path) -> Path:
    """Exclusively create a unique temporary file beside ``output_path``."""
    fd, name = tempfile.mkstemp(
        dir=str(output_path.parent),
        prefix=".scribd-",
        suffix=".part",
    )
    os.close(fd)
    return Path(name)


def _cleanup_owned_temp(path: Optional[Path]) -> None:
    """Remove only a temporary path created by this operation."""
    if path is None:
        return
    try:
        path.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        pass


def _paths_alias(first: Path, second: Path) -> bool:
    """Return whether two paths name the same file, including hard links."""
    try:
        if os.path.normcase(str(first.resolve(strict=False))) == os.path.normcase(
            str(second.resolve(strict=False))
        ):
            return True
    except (OSError, RuntimeError):
        pass
    try:
        return first.samefile(second)
    except (OSError, ValueError):
        return False


def _reject_source_aliases(
    output_path: Path,
    sources: Sequence[Path],
    temp_path: Optional[Path] = None,
) -> None:
    """Do not let an output or its temporary file replace any source PDF."""
    targets = [output_path] if temp_path is None else [output_path, temp_path]
    if any(_paths_alias(source, target) for source in sources for target in targets):
        raise DownloadError(t("pdf.source_alias"))


def _publish_download_no_replace(temp_path: Path, final_path: Path) -> bool:
    """Atomically publish a complete download without clobbering a new file.

    A hard link gives an atomic create-if-absent operation on the same filesystem.
    Windows rename is a no-replace fallback for filesystems without hard links.
    ``False`` means another file won the destination name.
    """
    try:
        os.link(temp_path, final_path)
    except FileExistsError:
        return False
    except OSError:
        if os.name != "nt":
            raise
        try:
            os.rename(temp_path, final_path)
        except FileExistsError:
            return False
        return True
    try:
        temp_path.unlink()
    except OSError:
        # The complete final link already exists; cleanup remains best-effort.
        pass
    return True


@pdf_worker
def _assemble_pdf(
    final_path: Path,
    pages: list[Page],
    rendered: dict[int, tuple[Path, int]],
    temp_dir: Path,
    title: str,
    cancel: threading.Event,
    progress: ProgressCallback,
    temp_budget: _ByteBudget | None = None,
) -> None:
    doc = pymupdf.open()
    copied_through = 0
    total = len(pages)
    try:
        for done, page_info in enumerate(pages, 1):
            _check_cancel(cancel)
            check_pdf_cancel()
            width_pt = round(page_info.width * 0.75, 2)
            height_pt = round(page_info.height * 0.75, 2)

            if page_info.num in rendered:
                pdf_path, index = rendered[page_info.num]
                if done > copied_through:
                    # One native call per contiguous run preserves shared fonts.
                    # A direct scan or a different browser batch ends the run.
                    copied_through = done
                    while copied_through < min(total, done + 63):
                        following = rendered.get(pages[copied_through].num)
                        if following != (pdf_path, index + copied_through - done + 1):
                            break
                        copied_through += 1
                    with pymupdf.open(pdf_path) as source:
                        doc.insert_pdf(source, from_page=index, to_page=index + copied_through - done)
                page = doc[done - 1]
                # The rendered page is max-size for its batch with the real
                # page content anchored top-left.  Shrink the MediaBox to the
                # exact page size (keeps text/fonts/images untouched).
                # set_mediabox expects raw PDF coordinates (origin bottom-left),
                # so keep the upper part of the page: y in [H - crop_h, H].
                box = page.mediabox
                # Chromium rounds physical paper sizes. Keep the requested
                # dimensions for sub-point differences, anchored at the top.
                crop_w = width_pt if width_pt <= box.width + 1 else box.width
                crop_h = height_pt if height_pt <= box.height + 1 else box.height
                page.set_mediabox(
                    pymupdf.Rect(0, box.height - crop_h, crop_w, box.height)
                )
            else:
                page = doc.new_page(width=width_pt, height=height_pt)
                if page_info.local_images:
                    image_path = temp_dir / page_info.local_images[0]
                    try:
                        page.insert_image(
                            page.rect, filename=str(image_path), keep_proportion=False
                        )
                    except Exception as exc:
                        # MuPDF cannot read WebP; convert it with Pillow if the
                        # full-quality JPEG host was unavailable.
                        try:
                            from PIL import Image, ImageOps

                            converted = temp_dir / f"converted_{page_info.num}.png"
                            with Image.open(image_path) as img:
                                img = ImageOps.exif_transpose(img)
                                if img.mode in {"RGBA", "LA"} or "transparency" in img.info:
                                    rgba = img.convert("RGBA")
                                    background = Image.new("RGBA", rgba.size, "white")
                                    background.alpha_composite(rgba)
                                    img = background.convert("RGB")
                                else:
                                    img = img.convert("RGB")
                                img.save(converted, "PNG")
                            if temp_budget is not None:
                                temp_budget.charge(converted.stat().st_size)
                            page.insert_image(
                                page.rect,
                                filename=str(converted),
                                keep_proportion=False,
                            )
                        except DownloadError:
                            raise
                        except Exception:
                            raise DownloadError(
                                t("image.add_failed", page=page_info.num, error=exc)
                            ) from exc

            if done % 10 == 0 or done == total:
                progress(
                    94.0 + 5.0 * done / max(1, total),
                    t("assemble.progress", done=done, total=total),
                )

        doc.set_metadata(
            {
                "title": title,
                "author": "",
                "subject": "",
                "keywords": "",
                "creator": APP_NAME,
                "producer": "PyMuPDF",
            }
        )
        progress(99.0, t("assemble.saving"))
        _check_cancel(cancel)
        check_pdf_cancel()
        doc.save(str(final_path), garbage=3, deflate=True)
    finally:
        try:
            doc.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

_BASE_CSS = _build_base_css()


def _shutdown_executor(executor: ThreadPoolExecutor) -> None:
    """Cancel queued work and wait for every running worker to finish."""
    executor.shutdown(wait=True, cancel_futures=True)


def _bounded_results(executor, items, function, max_pending: int):
    """Yield completed item results while keeping only bounded queued work."""
    iterator = iter(items)
    futures = {}
    exhausted = False

    def submit_one() -> bool:
        nonlocal exhausted
        try:
            item = next(iterator)
        except StopIteration:
            exhausted = True
            return False
        futures[executor.submit(function, item)] = item
        return True

    while not exhausted and len(futures) < max_pending:
        submit_one()
    while futures:
        completed, _pending = wait(futures, return_when=FIRST_COMPLETED)
        for future in completed:
            item = futures.pop(future)
            yield item, future.result()
            if not exhausted and len(futures) < max_pending:
                submit_one()


class _ByteBudget:
    """Thread-safe aggregate byte accounting for one document operation."""

    def __init__(self, limit: int, message_key: str) -> None:
        self.limit = limit
        self.message_key = message_key
        self.used = 0
        self._lock = threading.Lock()

    def charge(self, amount: int) -> None:
        if amount <= 0:
            return
        with self._lock:
            if self.used + amount > self.limit:
                limit_mb = max(1, (self.limit + 1024 * 1024 - 1) // (1024 * 1024))
                raise DownloadError(t(self.message_key, limit=limit_mb))
            self.used += amount

    def enforce_total(self, actual: int) -> None:
        """Reconcile accounting with real files after conversion/assembly."""
        with self._lock:
            if actual > self.limit:
                limit_mb = max(1, (self.limit + 1024 * 1024 - 1) // (1024 * 1024))
                raise DownloadError(t(self.message_key, limit=limit_mb))
            self.used = max(self.used, actual)

    def release(self, amount: int) -> None:
        with self._lock:
            self.used -= amount


def download_document(
    url_text: str,
    output_dir: str | os.PathLike,
    options: Optional[DownloadOptions] = None,
    progress: Optional[ProgressCallback] = None,
    log: Optional[LogCallback] = None,
    cancel_event: Optional[threading.Event] = None,
    reserved_names: Optional[set[str]] = None,
    output_name: Optional[str] = None,
) -> DownloadResult:
    """Download a Scribd document and save it as a PDF.

    Raises DownloadError (with a user-facing message) on failure and
    CancelledError when ``cancel_event`` is set.  ``reserved_names`` is an
    optional shared set used internally so parallel downloads never pick the
    same output file name.  ``output_name`` overrides the default file name
    (the document title); ``None`` or an empty value uses the default.
    """
    options = options or DownloadOptions()
    progress = progress or _noop
    log = log or _noop
    cancel = cancel_event or threading.Event()
    started = time.monotonic()
    response_budget = _ByteBudget(options.max_document_bytes, "doc.response_budget")
    temp_budget = _ByteBudget(options.max_temp_bytes, "doc.temp_budget")

    url, doc_id = normalize_scribd_url(url_text)
    log(t("doc.contacting_log", url=url))
    progress(1.0, t("doc.contacting_progress"))

    html, final_url = _fetch_document_html(
        url,
        doc_id,
        log,
        cancel,
        retries=options.retries,
        timeout=options.timeout,
        max_bytes=options.max_response_bytes,
        budget=response_budget,
    )
    if final_url and final_url != url:
        log(t("doc.loaded", url=final_url))

    pages, fonts, asset_prefix, font_hosts, title = parse_document_html(html)
    if not pages:
        raise DownloadError(t("doc.no_pages"))
    if len(pages) > options.max_pages:
        raise DownloadError(t("doc.too_many_pages", total=len(pages), limit=options.max_pages))
    if any(p.width <= 0 or p.height <= 0 for p in pages):
        # Fall back to the most common page size for malformed entries.
        sizes = [p for p in pages if p.width > 0 and p.height > 0]
        fallback_w = sizes[0].width if sizes else 900
        fallback_h = sizes[0].height if sizes else 1200
        for page in pages:
            if page.width <= 0:
                page.width = fallback_w
            if page.height <= 0:
                page.height = fallback_h

    title = (title or f"scribd-document-{doc_id}").strip()
    total = len(pages)
    log(t("doc.document_log", title=title, total=total))
    progress(3.0, t("doc.found", title=title, total=total))

    blurred = sum(1 for p in pages if p.blur)
    if blurred:
        log(t("doc.blurred_note", count=blurred))

    browser: Optional[str] = None
    if any(p.font_ids for p in pages):
        browser = find_browser(options.browser_path)
        if not browser:
            raise DownloadError(t("browser.missing"))
        log(t("doc.browser_log", browser=browser))

    out_dir = Path(output_dir).expanduser()
    try:
        out_dir = out_dir.resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise DownloadError(
            t("doc.output_error", path=out_dir, error=exc)
        ) from exc
    if not out_dir.is_dir():
        raise DownloadError(t("doc.output_not_folder", path=out_dir))

    temp_dir = Path(tempfile.mkdtemp(prefix="scribd_dl_"))
    final_path: Optional[Path] = None
    part_path: Optional[Path] = None
    executor: Optional[ThreadPoolExecutor] = None
    profile_lock: Optional[_ProfileLock] = None
    profile_dir: Optional[Path] = None

    try:
        # ---- 1. Page bodies (JSONP) -------------------------------------
        progress(4.0, t("doc.page_data_progress", done=0, total=total))
        executor = ThreadPoolExecutor(max_workers=max(1, options.workers))
        done = 0

        def fetch_page(page: Page) -> str:
            return _fetch_page_body(
                page,
                cancel,
                options.retries,
                options.timeout,
                options.max_response_bytes,
                budget=response_budget,
            )

        try:
            results = _bounded_results(
                executor, pages, fetch_page, max_pending=options.workers * 2
            )
            for page, body in results:
                _check_cancel(cancel)
                page.body_html = body
                done += 1
                progress(
                    4.0 + 18.0 * done / total,
                    t("doc.page_data_progress", done=done, total=total),
                )
        finally:
            _shutdown_executor(executor)
            executor = None

        if done != total:
            raise DownloadError(t("doc.page_data_missing"))

        for page in pages:
            _prepare_page_body(page.body_html, page)
            _validate_inline_images(page.body_html)

        html_pages = [p for p in pages if p.is_html]
        image_pages = [p for p in pages if not p.is_html]
        log(
            t(
                "doc.pages_summary",
                html=len(html_pages),
                images=len(image_pages),
            )
        )

        if not html_pages:
            browser = None  # no browser needed for pure scanned documents

        # ---- 2. Fonts ----------------------------------------------------
        used_font_ids: set[str] = set()
        for page in html_pages:
            used_font_ids.update(page.font_ids)
            used_font_ids.update(re.findall(r"\bff(\d+)\b", page.body_html))
        font_css = ""
        if used_font_ids:
            progress(23.0, t("doc.fonts_progress", count=len(used_font_ids)))
            log(t("doc.fonts_log", count=len(used_font_ids)))
            font_css = fetch_font_css(
                used_font_ids,
                fonts,
                asset_prefix,
                font_hosts,
                cancel,
                log,
                retries=options.retries,
                timeout=options.timeout,
                max_bytes=options.max_response_bytes,
                budget=response_budget,
            )
        font_rules = _build_font_rules(used_font_ids, fonts)
        font_file_contents = ((font_css + "\n" + font_rules).strip() + "\n").encode("utf-8")
        temp_budget.charge(len(font_file_contents))
        (temp_dir / "fonts.css").write_bytes(font_file_contents)

        # ---- 3. Images ---------------------------------------------------
        all_image_urls: list[str] = []
        seen_urls: set[str] = set()
        for page in pages:
            for image_url in page.image_urls:
                if image_url not in seen_urls:
                    seen_urls.add(image_url)
                    all_image_urls.append(image_url)

        downloaded: dict[str, str] = {}
        if all_image_urls:
            log(t("doc.images_log", count=len(all_image_urls)))
            progress(
                27.0,
                t("doc.images_progress", done=0, total=len(all_image_urls)),
            )
            executor = ThreadPoolExecutor(max_workers=max(1, options.workers))
            img_done = 0

            def fetch_image(image_url: str) -> str:
                return download_image(
                    image_url,
                    temp_dir,
                    cancel,
                    options.retries,
                    options.timeout,
                    options.max_response_bytes,
                    budget=response_budget,
                    temp_budget=temp_budget,
                )

            try:
                results = _bounded_results(
                    executor,
                    all_image_urls,
                    fetch_image,
                    max_pending=options.workers * 2,
                )
                for image_url, local_name in results:
                    _check_cancel(cancel)
                    downloaded[image_url] = local_name
                    img_done += 1
                    progress(
                        27.0 + 29.0 * img_done / len(all_image_urls),
                        t(
                            "doc.images_progress",
                            done=img_done,
                            total=len(all_image_urls),
                        ),
                    )
            finally:
                _shutdown_executor(executor)
                executor = None

        for page in pages:
            page.local_images = [
                downloaded[u] for u in page.image_urls if u in downloaded
            ]
            if page.is_html and downloaded:
                page.body_html = rewrite_images(page.body_html, downloaded)
            elif page.is_html and not page.image_urls:
                page.body_html = rewrite_images(page.body_html, {})

        # Make sure a browser exists if any page unexpectedly needs HTML.
        if html_pages and not browser:
            browser = find_browser(options.browser_path)
            if not browser:
                raise DownloadError(t("browser.missing"))

        # ---- 4. Render text/HTML pages -----------------------------------
        rendered: dict[int, tuple[Path, int]] = {}
        if html_pages and browser:
            batch_size = max(1, options.batch_size)
            batches = [
                html_pages[i:i + batch_size]
                for i in range(0, len(html_pages), batch_size)
            ]
            log(
                t(
                    "doc.rendering_log",
                    pages=len(html_pages),
                    browser=Path(browser).name,
                    batches=len(batches),
                )
            )
            # Use a persistent browser profile in the user's cache folder so
            # batches reuse warm caches and temporary folders stay tiny.
            # (Temporary folders can get restrictive AppContainer ACLs on
            # Windows, which would make cleanup fail.)  A lock lets parallel
            # app instances fall back to a private temp profile.
            shared_profile = _shared_browser_profile()
            profile_lock = _ProfileLock(shared_profile)
            if profile_lock.acquire():
                profile_dir = shared_profile
            else:
                # Another document / app instance is rendering right now; use
                # a private profile in the same cache folder instead of
                # fighting over the shared one.  Use a short unique suffix.
                profile_dir = shared_profile.parent / (
                    f"browser-profile-{os.getpid()}-{threading.get_ident()}-"
                    f"{int(time.time() * 1000)}"
                )
                profile_lock = None

            rendered_pages = 0
            for batch_index, batch in enumerate(batches, 1):
                _check_cancel(cancel)
                progress(
                    58.0 + 34.0 * rendered_pages / len(html_pages),
                    t(
                        "doc.rendering_batch",
                        batch=batch_index,
                        total=len(batches),
                    ),
                )
                rendered_map = _render_group(
                    batch,
                    f"b{batch_index:03d}",
                    temp_dir,
                    browser,
                    profile_dir,
                    cancel,
                    options,
                    temp_budget,
                )
                _check_cancel(cancel)
                rendered.update(rendered_map)
                rendered_pages += len(batch)
                progress(
                    58.0 + 34.0 * rendered_pages / len(html_pages),
                    t(
                        "doc.rendering_progress",
                        done=rendered_pages,
                        total=len(html_pages),
                    ),
                )
            log(t("doc.rendered_log", count=len(rendered)))

        # ---- 5. Assemble the final PDF -----------------------------------
        _check_cancel(cancel)
        if reserved_names is None:
            reserved_names = set()
        final_path = _unique_output_path(
            out_dir, title, doc_id, reserved_names, output_name=output_name, cancel=cancel
        )
        part_path = _create_sibling_temp(final_path)
        progress(94.0, t("doc.assembling_progress"))
        try:
            _assemble_pdf(
                part_path,
                pages,
                rendered,
                temp_dir,
                title,
                cancel,
                progress,
                temp_budget,
            )
            temp_budget.enforce_total(
                sum(path.stat().st_size for path in temp_dir.rglob("*") if path.is_file())
            )
            _check_cancel(cancel)
            while not _publish_download_no_replace(part_path, final_path):
                # Another process may have selected the same name while this
                # download was running.  Keep its file and take the next suffix.
                _release_output_path(final_path)
                final_path = None
                _check_cancel(cancel)
                final_path = _unique_output_path(
                    out_dir, title, doc_id, reserved_names, output_name=output_name, cancel=cancel
                )
        finally:
            _cleanup_owned_temp(part_path)

        elapsed = time.monotonic() - started
        try:
            size_mb = final_path.stat().st_size / (1024 * 1024)
            log(
                t(
                    "doc.saved_log",
                    name=final_path.name,
                    pages=total,
                    size=size_mb,
                    elapsed=elapsed,
                )
            )
        except OSError:
            pass
        progress(100.0, t("batch.done"))
        return DownloadResult(
            path=final_path,
            title=title,
            page_count=total,
            elapsed=elapsed,
            text_pages=len(html_pages) if rendered else 0,
            image_pages=len(image_pages),
        )

    finally:
        if executor is not None:
            _shutdown_executor(executor)
            executor = None
        _cleanup_owned_temp(part_path)
        if final_path is not None:
            _release_output_path(final_path)
        if profile_lock is not None:
            profile_lock.release()
        # Remove a private fallback profile if one was created.
        try:
            shared_parent = _shared_browser_profile().parent
            if (
                profile_dir is not None
                and profile_dir.parent == shared_parent
                and profile_dir != _shared_browser_profile()
            ):
                rmtree_force(profile_dir)
        except Exception:
            pass
        if options.keep_temp:
            log(t("doc.kept_temp", path=temp_dir))
        else:
            rmtree_force(temp_dir)
            if temp_dir.exists():
                # Give Windows/browser helper processes a moment to release
                # handles, then try once more.
                time.sleep(0.6)
                rmtree_force(temp_dir)
            if temp_dir.exists():
                log(t("doc.locked_files", path=temp_dir))


# ---------------------------------------------------------------------------
# PDF merge and page-range export
# ---------------------------------------------------------------------------


def parse_page_ranges(spec: str, page_count: int) -> list[int]:
    """Parse a page specification like ``1-3,5,8-`` into 0-based indices."""
    raw = (spec or "").strip()
    if not raw:
        raise DownloadError(t("pages.empty"))
    count = int(page_count)
    selected: list[int] = []
    for part in raw.split(","):
        token = part.strip()
        if not token:
            raise DownloadError(t("pages.bad_range", range=token, spec=raw))
        if "-" in token:
            left, _sep, right = token.partition("-")
            if "-" in right:
                raise DownloadError(t("pages.bad_range", range=token, spec=raw))
            left = left.strip()
            right = right.strip()
            if not left and not right:
                raise DownloadError(t("pages.bad_range", range=token, spec=raw))
            try:
                start = int(left) if left else 1
                end = int(right) if right else count
            except ValueError:
                raise DownloadError(
                    t("pages.bad_range", range=token, spec=raw)
                ) from None
            if start < 1 or end < 1 or start > count or end > count:
                bad_page = max(start, end)
                if bad_page > count:
                    raise DownloadError(
                        t("pages.out_of_range", page=bad_page, count=count)
                    )
                raise DownloadError(
                    t("pages.bad_range", range=token, spec=raw)
                )
            if start > end:
                raise DownloadError(
                    t("pages.bad_range", range=token, spec=raw)
                )
            selected.extend(range(start, end + 1))
        else:
            try:
                page = int(token)
            except ValueError:
                raise DownloadError(
                    t("pages.bad_range", range=token, spec=raw)
                ) from None
            if page < 1 or page > count:
                raise DownloadError(
                    t("pages.out_of_range", page=page, count=count)
                )
            selected.append(page)
    if not selected:
        raise DownloadError(t("pages.empty"))
    return [page - 1 for page in selected]


@pdf_worker
def extract_pdf_pages(
    source: str | os.PathLike,
    output_path: str | os.PathLike,
    page_spec: str,
    title: Optional[str] = None,
) -> Path:
    """Export to an explicitly chosen destination, replacing an existing non-source."""
    return _export_pages(source, output_path, page_spec, title)


def export_pages_auto(source: Path, page_spec: str, reserved: Sequence[Path]) -> Path:
    """Choose and atomically claim a localized name for an automatic export."""
    target = source.with_name(t("pages.export_name", stem=source.stem))
    return _export_pages(source, target, page_spec, None, reserved)


@pdf_worker
def _export_pages(source, output_path, page_spec, title, reserved=None) -> Path:
    source_path = Path(source)
    out_path = Path(output_path)
    part_path: Optional[Path] = None

    try:
        if not source_path.is_file():
            raise DownloadError(t("pages.missing", path=source_path))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if reserved is None:
            _reject_source_aliases(out_path, [source_path])
        part_path = _create_sibling_temp(out_path)
        _reject_source_aliases(part_path, [source_path])
        with pymupdf.open(str(source_path)) as source_doc:
            indices = parse_page_ranges(page_spec, source_doc.page_count)
            output_doc = pymupdf.open()
            try:
                _copy_selected_pages(source_doc, output_doc, indices)
                metadata = dict(source_doc.metadata or {})
                metadata["title"] = (
                    title
                    or metadata.get("title")
                    or source_path.stem
                )
                output_doc.set_metadata(metadata)
                output_doc.save(str(part_path), garbage=3, deflate=True)
            finally:
                output_doc.close()
        check_pdf_cancel()
        if reserved is None:
            _reject_source_aliases(out_path, [source_path])
            os.replace(part_path, out_path)
        else:
            base = out_path
            number = 1
            while True:
                check_pdf_cancel()
                if (not os.path.lexists(out_path)
                        and not any(_paths_alias(out_path, p) for p in reserved)
                        and _publish_download_no_replace(part_path, out_path)):
                    break
                number += 1
                out_path = base.with_name(f"{base.stem} ({number}){base.suffix}")
    except (DownloadError, CancelledError):
        raise
    except Exception as exc:
        raise DownloadError(t("pages.failed", error=exc)) from exc
    finally:
        _cleanup_owned_temp(part_path)
    return out_path


def _copy_selected_pages(source, output, indices: list[int]) -> None:
    first_copy: dict[int, int] = {}
    for destination, index in enumerate(indices):
        check_pdf_cancel()
        first_copy.setdefault(index, destination)
        output.insert_pdf(
            source, from_page=index, to_page=index, links=False,
            final=destination == len(indices) - 1,
        )
    # A rotated page's transformation_matrix can omit the crop origin.
    # Insert in unrotated output space, then restore the display rotations.
    rotations = [page.rotation for page in output]
    for number, rotation in enumerate(rotations):
        if rotation:
            output[number].set_rotation(0)
    for destination, index in enumerate(indices):
        for link in source[index].get_links():
            link.pop("xref", None)
            link.pop("id", None)
            link["from"] = link["from"] * source[index].derotation_matrix
            if link["kind"] == pymupdf.LINK_GOTO:
                target = first_copy.get(link["page"])
                if target is None:
                    continue
                if isinstance(link.get("to"), pymupdf.Point):
                    link["to"] = link["to"] * source[link["page"]].derotation_matrix
                link["page"] = target
            elif link["kind"] not in {pymupdf.LINK_URI, pymupdf.LINK_GOTOR, pymupdf.LINK_LAUNCH, pymupdf.LINK_NAMED}:
                continue
            output[destination].insert_link(link)
    for number, rotation in enumerate(rotations):
        if rotation:
            output[number].set_rotation(rotation)

    toc = []
    kept_levels: list[int] = []
    for level, title, page, details in source.get_toc(simple=False):
        while kept_levels and kept_levels[-1] >= level:
            kept_levels.pop()
        target = first_copy.get(page - 1)
        if target is not None:
            kept_levels.append(level)
            details = {**details, "page": target}
            toc.append([len(kept_levels), title, target + 1, details])
    if toc:
        output.set_toc(toc)


@pdf_worker
def merge_pdfs(
    paths: Sequence[str | os.PathLike],
    output_path: str | os.PathLike,
    title: Optional[str] = None,
) -> Path:
    """Merge PDF files in order, adding a bookmark for each document."""
    sources = [Path(path) for path in paths]
    if len(sources) < 2:
        raise DownloadError(t("merge.need_two"))
    for source_path in sources:
        if not source_path.is_file():
            raise DownloadError(t("merge.missing", path=source_path))

    out_path = Path(output_path)
    part_path: Optional[Path] = None

    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        _reject_source_aliases(out_path, sources)
        part_path = _create_sibling_temp(out_path)
        _reject_source_aliases(out_path, sources, part_path)
        merged = pymupdf.open()
        try:
            toc: list[list[object]] = []
            offset = 0
            for source_path in sources:
                check_pdf_cancel()
                with pymupdf.open(str(source_path)) as source_doc:
                    source_page_count = source_doc.page_count
                    if source_page_count == 0:
                        continue
                    start_page = offset + 1
                    merged.insert_pdf(source_doc)
                    offset += source_page_count
                    source_meta = dict(source_doc.metadata or {})
                    raw_title = source_meta.get("title")
                    doc_title = (
                        raw_title.strip()
                        if isinstance(raw_title, str) and raw_title.strip()
                        else source_path.stem
                    )
                    toc.append([1, doc_title, start_page])
                    try:
                        source_toc = source_doc.get_toc(simple=True)
                    except Exception:
                        source_toc = []
                    ancestors: list[int] = []
                    for entry in source_toc:
                        try:
                            level, entry_title, page = entry
                            depth = int(level)
                        except (TypeError, ValueError, OverflowError):
                            continue
                        while ancestors and ancestors[-1] >= depth:
                            ancestors.pop()
                        if depth < 1 or not isinstance(entry_title, str) or not entry_title.strip():
                            continue
                        try:
                            page_number = int(page)
                        except (TypeError, ValueError, OverflowError):
                            continue
                        # Non-local and missing destinations have no merged page.
                        if not 1 <= page_number <= source_page_count:
                            continue
                        toc.append([min(9, len(ancestors) + 2), entry_title.strip(),
                                    start_page + page_number - 1])
                        ancestors.append(depth)
            if merged.page_count == 0:
                raise DownloadError(t("merge.empty"))
            merged.set_metadata({"title": title or out_path.stem})
            if toc:
                merged.set_toc(toc)
            merged.save(str(part_path), garbage=3, deflate=True)
        finally:
            merged.close()
        check_pdf_cancel()
        os.replace(part_path, out_path)
    except (DownloadError, CancelledError):
        raise
    except Exception as exc:
        raise DownloadError(t("merge.failed", error=exc)) from exc
    finally:
        _cleanup_owned_temp(part_path)
    return out_path


# ---------------------------------------------------------------------------
# Multiple documents
# ---------------------------------------------------------------------------

def _coerce_jobs(
    jobs: Sequence[
        DownloadJob
        | str
        | tuple[str, Optional[str | os.PathLike]]
        | tuple[str, Optional[str | os.PathLike], Optional[str]]
    ],
) -> list[DownloadJob]:
    result: list[DownloadJob] = []
    for job in jobs:
        if isinstance(job, DownloadJob):
            result.append(job)
        elif isinstance(job, str):
            result.append(DownloadJob(job))
        elif len(job) >= 3:
            url, out, name = job[0], job[1], job[2]  # type: ignore[misc]
            result.append(DownloadJob(url, out, name))
        else:
            url, out = job  # type: ignore[misc]
            result.append(DownloadJob(url, out))
    return result


def _check_output_dir(output_dir: str | os.PathLike) -> Path:
    out_dir = Path(output_dir).expanduser()
    try:
        out_dir = out_dir.resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise DownloadError(
            t("doc.output_error", path=out_dir, error=exc)
        ) from exc
    if not out_dir.is_dir():
        raise DownloadError(t("doc.output_not_folder", path=out_dir))
    return out_dir


def download_documents(
    jobs: Sequence[
        DownloadJob
        | str
        | tuple[str, Optional[str | os.PathLike]]
        | tuple[str, Optional[str | os.PathLike], Optional[str]]
    ],
    output_dir: str | os.PathLike | None = None,
    options: Optional[DownloadOptions] = None,
    progress: Optional[Callable[[int, int, float, str], None]] = None,
    log: Optional[Callable[[int, str], None]] = None,
    status: Optional[Callable[[int, str], None]] = None,
    item_progress: Optional[Callable[[int, float, str], None]] = None,
    cancel_event: Optional[threading.Event] = None,
    pause_event: Optional[threading.Event] = None,
    item_cancel_events: Optional[dict[int, threading.Event]] = None,
) -> BatchDownloadSummary:
    """Download several Scribd documents at the same time.

    Each item is a :class:`DownloadJob` (or a URL / ``(url, output_dir)`` /
    ``(url, output_dir, output_name)`` tuple).  A job without its own
    ``output_dir`` is saved to the shared ``output_dir`` (default: Downloads).
    Different jobs may target different folders on the PC.  ``output_name``
    overrides the default PDF file name (the Scribd document title).

    Up to ``options.max_parallel`` documents are downloaded concurrently.
    Per-document errors are captured in the returned
    :class:`BatchDownloadSummary` instead of aborting the whole batch.

    Setting ``pause_event`` pauses scheduling: running documents finish, but
    no new documents are started until the event is cleared.  Setting an
    event in ``item_cancel_events`` (mapping a 1-based job index to a
    :class:`threading.Event`) cancels only that document while the rest of
    the batch continues.

    Callbacks are called from worker threads:

    - ``progress(index, total, percent, message)`` - overall batch progress
    - ``item_progress(index, percent, message)`` - per-document progress
    - ``log(index, message)`` - log line for document ``index`` (1-based)
    - ``status(index, message)`` - latest status line of document ``index``
    """
    options = options or DownloadOptions()
    progress = progress or _noop
    log = log or _noop
    status = status or _noop
    item_progress = item_progress or _noop
    cancel = cancel_event or threading.Event()
    item_cancels = item_cancel_events or {}
    started = time.monotonic()

    normalized_jobs = _coerce_jobs(jobs)
    total_jobs = len(normalized_jobs)
    if total_jobs == 0:
        raise DownloadError(t("batch.empty"))

    # Validate URLs and output folders before starting any worker.
    prepared: list[tuple[int, str, Path, Optional[str]]] = []
    errors: dict[int, str] = {}
    default_dir_text = (
        os.fspath(output_dir) if output_dir is not None else default_download_dir()
    )
    resolved_default: Optional[Path] = None
    try:
        resolved_default = _check_output_dir(default_dir_text)
    except DownloadError:
        resolved_default = None

    for index, job in enumerate(normalized_jobs, 1):
        try:
            url, _doc_id = normalize_scribd_url(job.url)
        except DownloadError as exc:
            errors[index] = str(exc)
            status(index, t("batch.invalid_link"))
            continue
        target_text = (
            os.fspath(job.output_dir)
            if job.output_dir is not None
            else default_dir_text
        )
        try:
            if job.output_dir is None and resolved_default is not None:
                target = resolved_default
            else:
                target = _check_output_dir(target_text)
        except DownloadError as exc:
            errors[index] = str(exc)
            status(index, t("batch.invalid_folder"))
            continue
        prepared.append((index, url, target, job.output_name))

    items: dict[int, BatchDownloadItem] = {}
    for index, job in enumerate(normalized_jobs, 1):
        target_text = (
            os.fspath(job.output_dir)
            if job.output_dir is not None
            else default_dir_text
        )
        if index in errors:
            # If the URL itself is invalid the folder may still be valid; show
            # a useful path in the result.
            items[index] = BatchDownloadItem(
                url=job.url, output_dir=target_text, error=errors[index]
            )
        else:
            items[index] = BatchDownloadItem(url=job.url, output_dir=target_text)
            if job.output_dir is None and resolved_default is not None:
                items[index].output_dir = str(resolved_default)

    if not prepared:
        summary = BatchDownloadSummary(
            items=[items[i] for i in range(1, total_jobs + 1)],
            elapsed=time.monotonic() - started,
            cancelled=False,
        )
        return summary

    percents: dict[int, float] = {i: 0.0 for i in range(1, total_jobs + 1)}
    terminal: set[int] = set(errors)
    active: set[int] = set()
    last_status: dict[int, str] = {}
    last_item_emit: dict[int, tuple[float, int]] = {}
    state_lock = threading.Lock()
    reserved_names: set[str] = set()
    last_progress_emit = [0.0, -1]  # [monotonic timestamp, overall int percent]

    def report_progress(
        index: int,
        percent: float,
        message: str,
        *,
        is_terminal: bool = False,
    ) -> None:
        now = time.monotonic()
        clamped = max(0.0, min(100.0, float(percent)))
        with state_lock:
            if index in terminal and not is_terminal:
                return
            percents[index] = clamped
            if is_terminal:
                active.discard(index)
                terminal.add(index)
            # Every item has one fixed share.  Terminal items count as complete;
            # only active items contribute a fractional in-progress share.
            overall = 100.0 * (
                len(terminal)
                + sum(percents[i] / 100.0 for i in active if i not in terminal)
            ) / total_jobs
            changed_status = bool(message) and last_status.get(index) != message
            if changed_status:
                last_status[index] = message
            overall_int = int(overall)
            emit_progress = (
                is_terminal
                or overall_int != last_progress_emit[1]
                or message == t("batch.done")
                or now - last_progress_emit[0] >= 0.15
            )
            if emit_progress:
                last_progress_emit[0] = now
                last_progress_emit[1] = overall_int
            prev_time, prev_int = last_item_emit.get(index, (-1.0, -1))
            emit_item = bool(message) and (
                message == t("batch.done")
                or int(clamped) != prev_int
                or now - prev_time >= 0.2
            )
            if emit_item:
                last_item_emit[index] = (now, int(clamped))
        if emit_item:
            item_progress(index, clamped, message)
        if changed_status:
            status(index, message)
        if emit_progress:
            progress(index, total_jobs, overall, message)

    def mark_active(index: int) -> None:
        with state_lock:
            if index not in terminal:
                active.add(index)

    def finish_progress(index: int, message: Optional[str] = None) -> None:
        with state_lock:
            current = percents[index]
            status_message = (
                message if message is not None else last_status.get(index, "")
            )
        report_progress(index, current, status_message, is_terminal=True)

    def run_one(
        index: int,
        url: str,
        target: Path,
        output_name: Optional[str],
        item_cancel: Optional[threading.Event] = None,
    ) -> BatchDownloadItem:
        if item_cancel is not None and item_cancel.is_set():
            finish_progress(index)
            return BatchDownloadItem(
                url=url, output_dir=str(target), cancelled=True
            )
        doc_cancel = (
            _CombinedCancel(cancel, item_cancel)
            if item_cancel is not None
            else cancel
        )
        try:
            def doc_progress(percent: float, message: str) -> None:
                report_progress(index, percent, message)

            def doc_log(message: str) -> None:
                log(index, message)

            result = download_document(
                url,
                target,
                options=options,
                progress=doc_progress,
                log=doc_log,
                cancel_event=doc_cancel,
                reserved_names=reserved_names,
                output_name=output_name,
            )
            report_progress(index, 100.0, t("batch.done"), is_terminal=True)
            return BatchDownloadItem(
                url=url, output_dir=str(target), result=result
            )
        except CancelledError:
            finish_progress(index)
            return BatchDownloadItem(url=url, output_dir=str(target), cancelled=True)
        except DownloadError as exc:
            finish_progress(index)
            log(index, t("batch.error_log", error=exc))
            return BatchDownloadItem(url=url, output_dir=str(target), error=str(exc))
        except Exception as exc:  # unexpected
            finish_progress(index)
            details = traceback.format_exc()
            log(index, t("batch.unexpected_log", error=exc, details=details))
            return BatchDownloadItem(
                url=url,
                output_dir=str(target),
                error=t("batch.unexpected_error", error=exc),
            )

    workers = max(1, min(int(options.max_parallel), len(prepared)))
    executor = ThreadPoolExecutor(max_workers=workers)
    futures: dict = {}
    next_pos = 0
    try:
        while next_pos < len(prepared) or futures:
            if cancel.is_set():
                break
            if pause_event is None or not pause_event.is_set():
                while len(futures) < workers and next_pos < len(prepared):
                    index, url, target, output_name = prepared[next_pos]
                    next_pos += 1
                    if cancel.is_set():
                        next_pos -= 1
                        break
                    item_event = item_cancels.get(index)
                    if item_event is not None and item_event.is_set():
                        finish_progress(index)
                        items[index] = BatchDownloadItem(
                            url=url,
                            output_dir=str(target),
                            cancelled=True,
                        )
                        continue
                    log(index, t("batch.starting_log", url=url))
                    status(index, t("batch.starting_status"))
                    mark_active(index)
                    future = executor.submit(
                        run_one,
                        index,
                        url,
                        target,
                        output_name,
                        item_event,
                    )
                    futures[future] = index
            if not futures:
                if cancel.is_set() or next_pos >= len(prepared):
                    break
                # Skip queued items that were cancelled individually while
                # paused.  If nothing else is waiting, the batch can finish
                # without needing a resume.
                remaining_live = False
                while next_pos < len(prepared):
                    index, url, target, _output_name = prepared[next_pos]
                    item_event = item_cancels.get(index)
                    if item_event is None or not item_event.is_set():
                        remaining_live = True
                        break
                    next_pos += 1
                    finish_progress(index)
                    items[index] = BatchDownloadItem(
                        url=url,
                        output_dir=str(target),
                        cancelled=True,
                    )
                if not remaining_live:
                    continue
                # Paused with no active download: wait for resume or cancel.
                time.sleep(0.05)
                continue
            done, _ = wait(
                futures.keys(),
                timeout=0.1,
                return_when=FIRST_COMPLETED,
            )
            for future in done:
                index = futures.pop(future)
                try:
                    items[index] = future.result()
                except Exception as exc:
                    finish_progress(index)
                    items[index] = BatchDownloadItem(
                        url=normalized_jobs[index - 1].url,
                        output_dir=items[index].output_dir,
                        error=t("batch.unexpected_error", error=exc),
                    )
    finally:
        _shutdown_executor(executor)

    # On global cancellation the scheduling loop stops consuming results, but
    # shutdown above has nevertheless waited for every submitted worker.
    # Collect their outcomes before marking only unsubmitted/cancelled work.
    for future, index in futures.items():
        if future.cancelled():
            continue
        try:
            items[index] = future.result()
        except Exception as exc:
            finish_progress(index)
            items[index] = BatchDownloadItem(
                url=normalized_jobs[index - 1].url,
                output_dir=items[index].output_dir,
                error=t("batch.unexpected_error", error=exc),
            )

    if cancel.is_set():
        for idx, item in items.items():
            if item.result is None and item.error is None and not item.cancelled:
                item.cancelled = True
                finish_progress(idx)

    summary = BatchDownloadSummary(
        items=[items[i] for i in range(1, total_jobs + 1)],
        elapsed=time.monotonic() - started,
        cancelled=cancel.is_set(),
    )
    return summary
