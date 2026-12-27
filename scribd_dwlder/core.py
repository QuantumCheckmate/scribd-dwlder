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
from concurrent.futures import (
    FIRST_COMPLETED,
    ThreadPoolExecutor,
    wait,
)
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Sequence

from . import assets, batch, filesystem, network, parsing, pdf, renderer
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


@dataclass(frozen=True)
class _DocumentContext:
    options: DownloadOptions
    cancel: threading.Event
    progress: ProgressCallback
    log: LogCallback
    response_budget: network._ByteBudget
    temp_budget: network._ByteBudget
    temp_dir: Path


def _prepare_pages(ctx: _DocumentContext, pages: list[Page]) -> tuple[list[Page], list[Page]]:
    options, cancel, progress = ctx.options, ctx.cancel, ctx.progress
    response_budget, log = ctx.response_budget, ctx.log
    total = len(pages)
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

    return html_pages, image_pages


def _resolve_assets(ctx: _DocumentContext, pages: list[Page], html_pages: list[Page],
                    fonts: dict[str, FontDef], asset_prefix: str | None, font_hosts: list[str]) -> None:
    options, cancel, progress, log = ctx.options, ctx.cancel, ctx.progress, ctx.log
    response_budget, temp_budget, temp_dir = ctx.response_budget, ctx.temp_budget, ctx.temp_dir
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

    assets.bind_images(pages, downloaded)



def _render_pages(ctx: _DocumentContext, html_pages: list[Page], browser: str | None
                  ) -> dict[int, tuple[Path, int]]:
    options, cancel, progress, log = ctx.options, ctx.cancel, ctx.progress, ctx.log
    temp_budget, temp_dir = ctx.temp_budget, ctx.temp_dir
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
            for batch_index, group in enumerate(batches, 1):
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
                    group,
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
                rendered_pages += len(group)
                progress(
                    58.0 + 34.0 * rendered_pages / len(html_pages),
                    t(
                        "doc.rendering_progress",
                        done=rendered_pages,
                        total=len(html_pages),
                    ),
                )
        log(t("doc.rendered_log", count=len(rendered)))

    return rendered


def _assemble_and_publish(ctx: _DocumentContext, pages: list[Page],
                          rendered: dict[int, tuple[Path, int]], out_dir: Path,
                          title: str, doc_id: str, reserved_names: set[str] | None,
                          output_name: str | None) -> Path:
    cancel, progress, temp_budget, temp_dir = ctx.cancel, ctx.progress, ctx.temp_budget, ctx.temp_dir
    final_path: Path | None = None
    part_path: Path | None = None
    try:
        # ---- 5. Assemble the final PDF -----------------------------------
        _check_cancel(cancel)
        if reserved_names is None:
            reserved_names = set()
        final_path = filesystem._unique_output_path(
            out_dir, title, doc_id, reserved_names, output_name=output_name, cancel=cancel
        )
        part_path = filesystem._create_sibling_temp(final_path)
        progress(94.0, t("doc.assembling_progress"))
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
        return final_path
    finally:
        filesystem._cleanup_owned_temp(part_path)
        if final_path is not None:
            filesystem._release_output_path(final_path)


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
    progress = progress or batch._noop
    log = log or batch._noop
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

    out_dir = filesystem._check_output_dir(output_dir)
    temp_dir = Path(tempfile.mkdtemp(prefix="scribd_dl_"))
    ctx = _DocumentContext(options, cancel, progress, log, response_budget, temp_budget, temp_dir)
    try:
        html_pages, image_pages = _prepare_pages(ctx, pages)
        _resolve_assets(ctx, pages, html_pages, fonts, asset_prefix, font_hosts)
        rendered = _render_pages(ctx, html_pages, browser)
        final_path = _assemble_and_publish(
            ctx, pages, rendered, out_dir, title, doc_id, reserved_names, output_name
        )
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
    return batch.schedule(
        download_document, jobs, output_dir, options, progress, log, status,
        item_progress, cancel_event, pause_event, item_cancel_events,
    )
