"""Chromium discovery, profile leases, batch printing and process cleanup."""

from __future__ import annotations

from contextlib import contextmanager
from .tempclean import rmtree_force

import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Optional

from . import network, pdf
from .i18n import t
from .models import (
    CancelledError,
    DownloadError,
    DownloadOptions,
    Page,
    _check_cancel,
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


@contextmanager
def profile_lease():
    """Reuse the persistent profile exclusively or own a disposable sibling."""
    shared = _shared_browser_profile()
    lock = _ProfileLock(shared)
    if lock.acquire():
        try:
            yield shared
        finally:
            lock.release()
    else:
        private = Path(tempfile.mkdtemp(prefix="browser-profile-", dir=shared.parent))
        try:
            yield private
        finally:
            rmtree_force(private)
