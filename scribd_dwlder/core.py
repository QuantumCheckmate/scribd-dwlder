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

import os
import shutil
import signal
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

from . import assets, filesystem, network, parsing, pdf
from .assets import download_image as download_image
from .assets import fetch_font_css as fetch_font_css
from .assets import rewrite_images as rewrite_images
from .filesystem import default_download_dir as default_download_dir
from .filesystem import sanitize_filename as sanitize_filename
from .htmlsafe import sanitize_page_html as sanitize_page_html
from .i18n import t

# The data models and exceptions live in scribd_dwlder.models.  The redundant
# ``as`` aliases mark them as intentional re-exports so the CLI, the GUI and
# the tests can keep importing these names from this module.
from .models import BatchDownloadItem as BatchDownloadItem
from .models import BatchDownloadSummary as BatchDownloadSummary
from .models import CancelledError as CancelledError
from .models import DownloadError as DownloadError
from .models import DownloadJob as DownloadJob
from .models import DownloadOptions as DownloadOptions
from .models import DownloadResult as DownloadResult
from .models import FontDef as FontDef
from .models import LogCallback as LogCallback
from .models import APP_NAME as APP_NAME
from .models import Page as Page
from .models import ProgressCallback as ProgressCallback
from .models import _check_cancel
from .network import BROWSER_USER_AGENT as BROWSER_USER_AGENT
from .network import HTTP_CONNECT_TIMEOUT_LIMIT as HTTP_CONNECT_TIMEOUT_LIMIT
from .network import HTTP_READ_POLL_SECONDS as HTTP_READ_POLL_SECONDS
from .network import SCRIBD_REFERER as SCRIBD_REFERER
from .parsing import decode_jsonp as decode_jsonp
from .parsing import extract_image_urls as extract_image_urls
from .parsing import extract_scribd_links as extract_scribd_links
from .parsing import normalize_image_url as normalize_image_url
from .parsing import normalize_scribd_url as normalize_scribd_url
from .parsing import parse_document_html as parse_document_html
from .pdf import export_pages_auto as export_pages_auto
from .pdf import extract_pdf_pages as extract_pdf_pages
from .pdf import merge_pdfs as merge_pdfs
from .pdf import parse_page_ranges as parse_page_ranges
from .tempclean import rmtree_force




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


def _fetch_document_html(
    url: str,
    doc_id: str,
    log: LogCallback,
    cancel: threading.Event,
    *,
    retries: int = 3,
    timeout: int = 60,
    max_bytes: int = 128 * 1024 * 1024,
    budget: network._ByteBudget | None = None,
) -> tuple[str, str]:
    """Fetch the main Scribd document page with browser impersonation."""
    session = network.document_session()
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
                    response = network._cffi_get(session, candidate, cancel, timeout=timeout)
                    data = network._read_response_bytes(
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
                    network._sleep_cancel(0.8 * attempt, cancel)
            # If the locale-specific host failed, try the canonical www URL next.
            if candidate_index + 1 < len(candidates):
                log(t("fetch.retry_main"))
    finally:
        session.close()

    raise DownloadError(
        t("fetch.failed", error=last_error or t("fetch.unknown_error"))
    )


def _fetch_page_body(
    page: Page,
    cancel: threading.Event,
    retries: int,
    timeout: int,
    max_bytes: int = 128 * 1024 * 1024,
    budget: network._ByteBudget | None = None,
) -> str:
    if not page.content_url:
        raise DownloadError(t("page.missing_url", page=page.num))
    last_error = ""
    for attempt in range(1, max(1, retries) + 1):
        _check_cancel(cancel)
        try:
            response = network._http_get(
                page.content_url, cancel, timeout=timeout
            )
            data = network._read_response_bytes(response, cancel, max_bytes, budget=budget)
            if response.status_code == 200:
                # Scribd JSONP is UTF-8; don't let requests guess latin-1.
                text = data.decode("utf-8", errors="replace")
                html = parsing.decode_jsonp(text)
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
            network._sleep_cancel(min(0.6 * (2 ** (attempt - 1)), 4.0), cancel)
    raise DownloadError(
        t("page.failed", page=page.num, error=last_error)
    )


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


def _render_group(
    group: list[Page],
    tag: str,
    temp_dir: Path,
    browser: str,
    profile_dir: Path,
    cancel: threading.Event,
    options: DownloadOptions,
    temp_budget: network._ByteBudget | None = None,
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
        count = pdf._pdf_page_count(pdf_path)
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
    response_budget = network._ByteBudget(options.max_document_bytes, "doc.response_budget")
    temp_budget = network._ByteBudget(options.max_temp_bytes, "doc.temp_budget")

    url, doc_id = parsing.normalize_scribd_url(url_text)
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

    pages, fonts, asset_prefix, font_hosts, title = parsing.parse_document_html(html)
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
            parsing._prepare_page_body(page.body_html, page)
            assets._validate_inline_images(page.body_html)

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
        used_font_ids = assets.font_ids(html_pages)
        font_css = ""
        if used_font_ids:
            progress(23.0, t("doc.fonts_progress", count=len(used_font_ids)))
            log(t("doc.fonts_log", count=len(used_font_ids)))
            font_css = assets.fetch_font_css(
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
        font_rules = assets._build_font_rules(used_font_ids, fonts)
        font_file_contents = ((font_css + "\n" + font_rules).strip() + "\n").encode("utf-8")
        temp_budget.charge(len(font_file_contents))
        (temp_dir / "fonts.css").write_bytes(font_file_contents)

        # ---- 3. Images ---------------------------------------------------
        all_image_urls = assets.image_sources(pages)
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
                return assets.download_image(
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

        assets.bind_images(pages, downloaded)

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
        final_path = filesystem._unique_output_path(
            out_dir, title, doc_id, reserved_names, output_name=output_name, cancel=cancel
        )
        part_path = filesystem._create_sibling_temp(final_path)
        progress(94.0, t("doc.assembling_progress"))
        try:
            pdf._assemble_pdf(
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
            while not filesystem._publish_download_no_replace(part_path, final_path):
                # Another process may have selected the same name while this
                # download was running.  Keep its file and take the next suffix.
                filesystem._release_output_path(final_path)
                final_path = None
                _check_cancel(cancel)
                final_path = filesystem._unique_output_path(
                    out_dir, title, doc_id, reserved_names, output_name=output_name, cancel=cancel
                )
        finally:
            filesystem._cleanup_owned_temp(part_path)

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
        filesystem._cleanup_owned_temp(part_path)
        if final_path is not None:
            filesystem._release_output_path(final_path)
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
        os.fspath(output_dir) if output_dir is not None else filesystem.default_download_dir()
    )
    resolved_default: Optional[Path] = None
    try:
        resolved_default = filesystem._check_output_dir(default_dir_text)
    except DownloadError:
        resolved_default = None

    for index, job in enumerate(normalized_jobs, 1):
        try:
            url, _doc_id = parsing.normalize_scribd_url(job.url)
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
                target = filesystem._check_output_dir(target_text)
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
