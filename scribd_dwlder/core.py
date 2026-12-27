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

from . import assets, filesystem, network, parsing, pdf, renderer
from .assets import download_image as download_image
from .assets import fetch_font_css as fetch_font_css
from .assets import rewrite_images as rewrite_images
from .filesystem import default_download_dir as default_download_dir
from .filesystem import sanitize_filename as sanitize_filename
from .htmlsafe import sanitize_page_html as sanitize_page_html
from .i18n import t
from .models import APP_NAME as APP_NAME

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
from .renderer import find_browser as find_browser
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
        browser = renderer.find_browser(options.browser_path)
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
            browser = renderer.find_browser(options.browser_path)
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
            with renderer.profile_lease() as profile_dir:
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
                    rendered_map = renderer._render_group(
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
