"""Bounded HTTP transfers, redirect validation, retries and byte accounting."""

from __future__ import annotations

import select
import socket
import threading
import time
from typing import Optional
from urllib.parse import urljoin

import requests
from curl_cffi import requests as cffi_requests
from urllib3 import connectionpool

from .htmlsafe import is_safe_scribd_url
from .i18n import t
from .models import (
    CancelledError,
    DownloadError,
    _check_cancel,
)

BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


SCRIBD_REFERER = "https://www.scribd.com/"


HTTP_CONNECT_TIMEOUT_LIMIT = 15.0


HTTP_READ_POLL_SECONDS = 1.0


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


def document_session():
    """Create one client per metadata request sequence, closed by the caller."""
    return cffi_requests.Session(impersonate="chrome")
