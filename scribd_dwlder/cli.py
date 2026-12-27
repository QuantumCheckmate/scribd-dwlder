"""Command line interface for Scribd PDF Downloader."""

from __future__ import annotations

import argparse
import signal
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from . import __version__
from .i18n import (
    DEFAULT_LANGUAGE,
    LANGUAGES,
    normalize_language,
    set_language,
    t,
)
from .locales import en as _en_locale
from .core import (
    APP_NAME,
    CancelledError,
    DownloadError,
    DownloadJob,
    DownloadOptions,
    _reject_source_aliases,
    default_download_dir,
    download_document,
    download_documents,
    extract_pdf_pages,
    merge_pdfs,
)


_ARGPARSE_SOURCE_KEYS = {
    value: key
    for key, value in _en_locale.TRANSLATIONS.items()
    if key.startswith("ap.")
}
_ORIGINAL_ARGPARSE_GETTEXT = argparse._


def _argparse_gettext(message: str) -> str:
    key = _ARGPARSE_SOURCE_KEYS.get(message)
    if key is None:
        return _ORIGINAL_ARGPARSE_GETTEXT(message)
    return t(key)


def _parse_args(argv: list[str]) -> argparse.Namespace:
    """Parse with localized argparse messages without leaking a global patch."""
    previous_gettext = argparse._
    argparse._ = _argparse_gettext
    try:
        return build_parser().parse_args(argv)
    finally:
        argparse._ = previous_gettext


@contextmanager
def _cancel_on_sigint(cancel: threading.Event) -> Iterator[None]:
    """Cancel active work before SIGINT unwinds its executors."""

    def handle_sigint(_signum: int, _frame: object) -> None:
        cancel.set()
        raise KeyboardInterrupt

    try:
        previous_handler = signal.getsignal(signal.SIGINT)
        signal.signal(signal.SIGINT, handle_sigint)
    except ValueError:
        # Signal handlers can only be installed from the main thread.
        yield
        return

    try:
        yield
    finally:
        signal.signal(signal.SIGINT, previous_handler)


class _ProgressPrinter:
    def __init__(self, *, enabled: bool = True) -> None:
        self.last_percent = -1
        self.last_message = ""
        self.tty = bool(getattr(sys.stdout, "isatty", lambda: False)())
        self.last_time = 0.0
        self.lock = threading.Lock()
        self.enabled = enabled
        self.finished = False

    def __call__(self, percent: float, message: str) -> None:
        with self.lock:
            if not self.enabled:
                return
            now = time.time()
            rounded = int(percent)
            if self.tty:
                line = f"[{percent:5.1f}%] {message}"
                sys.stdout.write("\r" + line[:110].ljust(110))
                sys.stdout.flush()
            elif rounded != self.last_percent and (
                rounded - self.last_percent >= 1 or now - self.last_time > 2.0
            ):
                print(f"[{percent:5.1f}%] {message}", flush=True)
            self.last_percent = rounded
            self.last_message = message
            self.last_time = now

    def finish(self) -> None:
        with self.lock:
            if self.finished:
                return
            self.finished = True
            if self.enabled and self.tty:
                sys.stdout.write("\n")
                sys.stdout.flush()


def _positive_int(value: str) -> int:
    """Argparse type for options that must be greater than zero."""
    try:
        number = int(value)
    except ValueError:
        number = 0
    if number <= 0:
        message = t("ap.invalid_type") % {
            "type": "positive integer",
            "value": value,
        }
        raise argparse.ArgumentTypeError(message)
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scribd-downloader",
        description=t("cli.description"),
    )
    parser.add_argument(
        "url",
        nargs="+",
        help=t("cli.url_help"),
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help=t("cli.output_help"),
    )
    parser.add_argument(
        "--dest",
        action="append",
        default=None,
        metavar="INDEX=PATH",
        help=t("cli.dest_help"),
    )
    parser.add_argument(
        "--name",
        action="append",
        default=None,
        metavar="INDEX=NAME",
        help=t("cli.name_help"),
    )
    parser.add_argument(
        "--parallel",
        type=_positive_int,
        default=2,
        help=t("cli.parallel_help"),
    )
    parser.add_argument(
        "--browser",
        default=None,
        help=t("cli.browser_help"),
    )
    parser.add_argument(
        "--workers",
        type=_positive_int,
        default=8,
        help=t("cli.workers_help"),
    )
    parser.add_argument(
        "--batch-size",
        type=_positive_int,
        default=DownloadOptions.batch_size,
        help=t("cli.batch_size_help", count=DownloadOptions.batch_size),
    )
    parser.add_argument(
        "--keep-temp",
        action="store_true",
        help=t("cli.keep_temp_help"),
    )
    parser.add_argument(
        "--merge",
        metavar="FILE",
        default=None,
        help=t("cli.merge_help"),
    )
    parser.add_argument(
        "--pages",
        metavar="RANGE",
        default=None,
        help=t("cli.pages_help"),
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help=t("cli.quiet_help"),
    )
    parser.add_argument(
        "-l",
        "--lang",
        choices=list(LANGUAGES),
        default=None,
        help=t("cli.lang_help"),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"{APP_NAME} {__version__}",
    )
    return parser


def _parse_destinations(
    specs: list[str] | None, url_count: int
) -> dict[int, str]:
    destinations: dict[int, str] = {}
    if not specs:
        return destinations
    for spec in specs:
        if "=" not in spec:
            raise DownloadError(t("cli.dest_invalid", spec=spec))
        index_text, path_text = spec.split("=", 1)
        try:
            index = int(index_text.strip())
        except ValueError:
            raise DownloadError(t("cli.dest_bad_index", spec=spec)) from None
        if index < 1 or index > url_count:
            raise DownloadError(
                t("cli.dest_out_of_range", index=index, count=url_count)
            )
        path_text = path_text.strip().strip('"')
        if not path_text:
            raise DownloadError(t("cli.dest_missing_path", index=index))
        destinations[index] = path_text
    return destinations


def _parse_names(specs: list[str] | None, url_count: int) -> dict[int, str]:
    names: dict[int, str] = {}
    if not specs:
        return names
    for spec in specs:
        if "=" in spec:
            index_text, name_text = spec.split("=", 1)
            try:
                index = int(index_text.strip())
            except ValueError:
                if url_count != 1:
                    raise DownloadError(
                        t("cli.name_invalid_multi", spec=spec)
                    ) from None
                index, name_text = 1, spec
            else:
                if index < 1 or index > url_count:
                    raise DownloadError(
                        t("cli.name_out_of_range", index=index, count=url_count)
                    )
        else:
            if url_count != 1:
                raise DownloadError(
                    t("cli.name_invalid_single", spec=spec)
                )
            index, name_text = 1, spec
        names[index] = name_text.strip().strip('"').strip()
    return names


def _pages_export_target(source: Path) -> Path:
    candidate = source.with_name(
        t("pages.export_name", stem=source.stem)
    )
    suffix = candidate.suffix or ".pdf"
    stem = candidate.stem
    counter = 2
    while candidate.exists():
        candidate = source.with_name(f"{stem} ({counter}){suffix}")
        counter += 1
    return candidate


def _apply_output_actions(
    paths: list[Path],
    merge_target: str | None,
    page_spec: str | None,
) -> int:
    """Run optional --pages / --merge actions after downloads finish."""
    if not merge_target and not page_spec:
        return 0

    try:
        with _cancel_on_sigint(threading.Event()):
            return _run_actions(paths, merge_target, page_spec)
    except (KeyboardInterrupt, CancelledError):
        print(t("cli.cancelled"), file=sys.stderr)
        return 130


def _run_actions(paths: list[Path], merge_target: str | None, page_spec: str | None) -> int:
    if merge_target and page_spec and len(paths) >= 2:
        try:
            _reject_source_aliases(Path(merge_target), paths)
        except DownloadError as exc:
            print(t("cli.error", message=exc), file=sys.stderr)
            return 1

    exported: list[Path] = []
    if page_spec:
        for source in paths:
            target = _pages_export_target(source)
            try:
                exported_path = extract_pdf_pages(source, target, page_spec)
            except DownloadError as exc:
                print(t("cli.error", message=exc), file=sys.stderr)
                return 1
            print(
                t("cli.pages_saved", spec=page_spec, path=exported_path),
                flush=True,
            )
            exported.append(exported_path)
    if merge_target:
        sources = exported if page_spec else list(paths)
        if len(sources) < 2:
            print(
                t("cli.error", message=t("merge.need_two")),
                file=sys.stderr,
            )
            return 1
        try:
            merged_path = merge_pdfs(sources, merge_target)
        except DownloadError as exc:
            print(t("cli.error", message=exc), file=sys.stderr)
            return 1
        print(
            t(
                "cli.merged",
                count=len(sources),
                path=merged_path,
            ),
            flush=True,
        )
    return 0


def _peek_language(argv: list[str]) -> str:
    """Find the last language option before argparse builds localized output."""
    language = DEFAULT_LANGUAGE
    long_options = {"--l", "--la", "--lan", "--lang"}
    for index, value in enumerate(argv):
        if value == "--":
            break
        candidate: str | None = None
        option, separator, attached = value.partition("=")
        if option in long_options:
            if separator:
                candidate = attached
            elif index + 1 < len(argv):
                candidate = argv[index + 1]
        elif value == "-l":
            if index + 1 < len(argv):
                candidate = argv[index + 1]
        elif value.startswith("-l") and not value.startswith("--"):
            candidate = value[2:].removeprefix("=")
        if candidate is not None:
            try:
                language = normalize_language(candidate)
            except ValueError:
                language = DEFAULT_LANGUAGE
    return language


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(errors="replace")
        sys.stderr.reconfigure(errors="replace")
    except Exception:
        pass

    raw_argv = list(sys.argv[1:] if argv is None else argv)
    set_language(_peek_language(raw_argv))
    args = _parse_args(raw_argv)
    set_language(args.lang or DEFAULT_LANGUAGE)
    if args.merge and len(args.url) < 2:
        print(t("cli.error", message=t("merge.need_two")), file=sys.stderr)
        return 1
    output_dir = args.output or default_download_dir()
    options = DownloadOptions(
        workers=args.workers,
        batch_size=args.batch_size,
        browser_path=args.browser,
        keep_temp=args.keep_temp,
        max_parallel=args.parallel,
    )

    printer = _ProgressPrinter(enabled=not args.quiet)
    log_line = (lambda _msg: None) if args.quiet else (lambda msg: print(msg, flush=True))

    try:
        names = _parse_names(args.name, len(args.url))
    except DownloadError as exc:
        print(t("cli.error", message=exc), file=sys.stderr)
        return 1

    # Single document: keep the original, simple output style.
    if len(args.url) == 1 and not args.dest:
        cancel = threading.Event()
        try:
            with _cancel_on_sigint(cancel):
                result = download_document(
                    args.url[0],
                    output_dir,
                    options=options,
                    progress=(lambda _p, _m: None) if args.quiet else printer,
                    log=log_line,
                    cancel_event=cancel,
                    output_name=names.get(1),
                )
        except KeyboardInterrupt:
            cancel.set()
            printer.finish()
            print(t("cli.cancelled"), file=sys.stderr)
            return 130
        except CancelledError:
            printer.finish()
            print(t("cli.cancelled"), file=sys.stderr)
            return 130
        except DownloadError as exc:
            printer.finish()
            print(t("cli.error", message=exc), file=sys.stderr)
            return 1
        except Exception as exc:  # unexpected
            printer.finish()
            print(t("cli.unexpected_error", message=exc), file=sys.stderr)
            return 2
        finally:
            if not args.quiet:
                printer.finish()

        try:
            size_mb = result.path.stat().st_size / (1024 * 1024)
        except OSError:
            size_mb = 0.0
        print(t("cli.saved", path=result.path))
        print(
            t(
                "cli.pages_line",
                pages=result.page_count,
                text=result.text_pages,
                images=result.image_pages,
            )
        )
        print(t("cli.size_line", size=size_mb, elapsed=result.elapsed))
        return _apply_output_actions(
            [result.path], args.merge, args.pages
        )

    # Multiple documents (or explicit per-document destinations).
    try:
        destinations = _parse_destinations(args.dest, len(args.url))
    except DownloadError as exc:
        print(t("cli.error", message=exc), file=sys.stderr)
        return 1

    jobs = [
        DownloadJob(url, destinations.get(i), names.get(i))
        for i, url in enumerate(args.url, 1)
    ]
    total = len(jobs)
    if not args.quiet:
        print(
            t(
                "cli.downloading_multi",
                total=total,
                parallel=options.max_parallel,
            ),
            flush=True,
        )
        for i, job in enumerate(jobs, 1):
            target = job.output_dir or output_dir
            if job.output_name:
                print(
                    t(
                        "cli.job_name",
                        index=i,
                        url=job.url,
                        target=target,
                        name=job.output_name,
                    ),
                    flush=True,
                )
            else:
                print(
                    t("cli.job_default", index=i, url=job.url, target=target),
                    flush=True,
                )

    def progress_cb(index: int, count: int, percent: float, _message: str) -> None:
        if args.quiet:
            return
        with printer.lock:
            now = time.time()
            if printer.tty:
                if now - printer.last_time >= 0.08 or percent >= 100:
                    printer.last_time = now
                    line = t(
                        "cli.progress_doc_tty",
                        percent=percent,
                        count=count,
                        index=index,
                    )
                    sys.stdout.write("\r" + line[:110].ljust(110))
                    sys.stdout.flush()
            else:
                rounded = int(percent)
                if rounded != printer.last_percent or now - printer.last_time > 5.0:
                    printer.last_percent = rounded
                    printer.last_time = now
                    print(
                        t("cli.progress_docs", percent=percent, count=count),
                        flush=True,
                    )

    def log_cb(index: int, message: str) -> None:
        if args.quiet:
            return
        with printer.lock:
            if printer.tty:
                sys.stdout.write("\r" + " " * 110 + "\r")
                sys.stdout.flush()
            print(f"[{index}] {message}", flush=True)

    def status_cb(index: int, message: str) -> None:
        if not args.quiet and printer.tty and message == t("batch.done"):
            pass

    cancel = threading.Event()
    try:
        with _cancel_on_sigint(cancel):
            summary = download_documents(
                jobs,
                output_dir,
                options=options,
                progress=progress_cb,
                log=log_cb,
                status=status_cb,
                cancel_event=cancel,
            )
    except KeyboardInterrupt:
        cancel.set()
        printer.finish()
        print(t("cli.cancelled"), file=sys.stderr)
        return 130
    except DownloadError as exc:
        printer.finish()
        print(t("cli.error", message=exc), file=sys.stderr)
        return 1
    except Exception as exc:  # unexpected
        printer.finish()
        print(t("cli.unexpected_error", message=exc), file=sys.stderr)
        return 2
    finally:
        if not args.quiet:
            printer.finish()

    print(
        t(
            "cli.results_header",
            saved=len(summary.succeeded),
            total=total,
        )
    )
    for i, item in enumerate(summary.items, 1):
        if item.ok and item.result is not None:
            path = item.result.path
            try:
                size_mb = path.stat().st_size / (1024 * 1024)
            except OSError:
                size_mb = 0.0
            print(
                t(
                    "cli.result_ok",
                    index=i,
                    path=path,
                    pages=item.result.page_count,
                    size=size_mb,
                    elapsed=item.result.elapsed,
                )
            )
        elif item.cancelled:
            print(t("cli.result_cancelled", index=i, url=item.url))
        else:
            first_line = (
                item.error or t("cli.unknown_error")
            ).splitlines()[0]
            print(
                t(
                    "cli.result_failed",
                    index=i,
                    url=item.url,
                    error=first_line,
                )
            )
    print(t("cli.total_time", elapsed=summary.elapsed))
    action_rc = 0
    successful_paths = [
        item.result.path
        for item in summary.succeeded
        if item.result is not None
    ]
    if not summary.cancelled and (successful_paths or args.merge):
        action_rc = _apply_output_actions(
            successful_paths,
            args.merge,
            args.pages,
        )
    if summary.cancelled or action_rc == 130:
        return 130
    return 0 if summary.ok and action_rc == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
