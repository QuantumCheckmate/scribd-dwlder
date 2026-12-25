"""Command line interface for Scribd PDF Downloader."""

from __future__ import annotations

import argparse
import sys
import threading
import time

from . import __version__
from .core import (
    APP_NAME,
    CancelledError,
    DownloadError,
    DownloadJob,
    DownloadOptions,
    default_download_dir,
    download_document,
    download_documents,
)


class _ProgressPrinter:
    def __init__(self) -> None:
        self.last_percent = -1
        self.last_message = ""
        self.tty = bool(getattr(sys.stdout, "isatty", lambda: False)())
        self.last_time = 0.0

    def __call__(self, percent: float, message: str) -> None:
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
        if self.tty:
            sys.stdout.write("\n")
            sys.stdout.flush()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scribd-downloader",
        description="Download public Scribd documents as high-quality PDF files.",
    )
    parser.add_argument(
        "url",
        nargs="+",
        help=(
            "One or more Scribd document links (doc, document, read or embeds "
            "URL) or numeric ids. Multiple links are downloaded simultaneously."
        ),
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output folder for documents without their own destination (default: Downloads)",
    )
    parser.add_argument(
        "--dest",
        action="append",
        default=None,
        metavar="INDEX=PATH",
        help=(
            "Destination folder for the URL at 1-based INDEX, e.g. "
            "--dest 2=\"D:\\Books\". May be given multiple times. URLs without "
            "--dest use --output."
        ),
    )
    parser.add_argument(
        "--name",
        action="append",
        default=None,
        metavar="INDEX=NAME",
        help=(
            "Output PDF file name (without .pdf) for the URL at 1-based INDEX, "
            "e.g. --name 2=\"My Book\". With a single URL, INDEX may be omitted: "
            "--name \"My Book\". May be given multiple times; URLs without "
            "--name use the Scribd document title. Pass an empty value to use "
            "the default."
        ),
    )
    parser.add_argument(
        "--parallel",
        type=int,
        default=2,
        help="Documents downloaded at the same time (default: 2)",
    )
    parser.add_argument(
        "--browser",
        default=None,
        help="Path to Microsoft Edge / Google Chrome / Chromium executable",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=8,
        help="Concurrent page/image downloads per document (default: 8)",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=20,
        help="Pages per headless-browser render pass (default: 20)",
    )
    parser.add_argument(
        "--keep-temp",
        action="store_true",
        help="Keep temporary downloaded files (for debugging)",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Only show errors and the final result",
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
            raise DownloadError(
                f"Invalid --dest value: {spec}\nUse INDEX=PATH, e.g. --dest 2=\"D:\\Books\""
            )
        index_text, path_text = spec.split("=", 1)
        try:
            index = int(index_text.strip())
        except ValueError:
            raise DownloadError(
                f"Invalid --dest index in {spec!r}: expected a 1-based number."
            ) from None
        if index < 1 or index > url_count:
            raise DownloadError(
                f"--dest index {index} is out of range (1-{url_count})."
            )
        path_text = path_text.strip().strip('"')
        if not path_text:
            raise DownloadError(f"--dest {index}=... is missing a folder path.")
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
                        f"Invalid --name value: {spec}\n"
                        "Use INDEX=NAME, e.g. --name 2=\"My Book\""
                    ) from None
                index, name_text = 1, spec
            else:
                if index < 1 or index > url_count:
                    raise DownloadError(
                        f"--name index {index} is out of range (1-{url_count})."
                    )
        else:
            if url_count != 1:
                raise DownloadError(
                    f"Invalid --name value: {spec}\n"
                    "With several URLs use INDEX=NAME, e.g. --name 2=\"My Book\""
                )
            index, name_text = 1, spec
        names[index] = name_text.strip().strip('"').strip()
    return names


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(errors="replace")
        sys.stderr.reconfigure(errors="replace")
    except Exception:
        pass

    args = build_parser().parse_args(argv)
    output_dir = args.output or default_download_dir()
    options = DownloadOptions(
        workers=max(1, args.workers),
        batch_size=max(1, args.batch_size),
        browser_path=args.browser,
        keep_temp=args.keep_temp,
        max_parallel=max(1, args.parallel),
    )

    printer = _ProgressPrinter()
    log_line = (lambda _msg: None) if args.quiet else (lambda msg: print(msg, flush=True))

    try:
        names = _parse_names(args.name, len(args.url))
    except DownloadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    # Single document: keep the original, simple output style.
    if len(args.url) == 1 and not args.dest:
        cancel = threading.Event()
        try:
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
            print("Cancelled.", file=sys.stderr)
            return 130
        except CancelledError:
            printer.finish()
            print("Cancelled.", file=sys.stderr)
            return 130
        except DownloadError as exc:
            printer.finish()
            print(f"Error: {exc}", file=sys.stderr)
            return 1
        except Exception as exc:  # unexpected
            printer.finish()
            print(f"Unexpected error: {exc}", file=sys.stderr)
            return 2
        finally:
            if not args.quiet:
                printer.finish()

        size_mb = result.path.stat().st_size / (1024 * 1024)
        print(f"\nSaved: {result.path}")
        print(
            f"Pages: {result.page_count} "
            f"(text/rendered: {result.text_pages}, image-only: {result.image_pages})"
        )
        print(f"Size:  {size_mb:.1f} MB   Time: {result.elapsed:.1f}s")
        return 0

    # Multiple documents (or explicit per-document destinations).
    try:
        destinations = _parse_destinations(args.dest, len(args.url))
    except DownloadError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    jobs = [
        DownloadJob(url, destinations.get(i), names.get(i))
        for i, url in enumerate(args.url, 1)
    ]
    total = len(jobs)
    if not args.quiet:
        print(f"Downloading {total} documents ({options.max_parallel} at a time)…", flush=True)
        for i, job in enumerate(jobs, 1):
            target = job.output_dir or output_dir
            if job.output_name:
                print(
                    f"  [{i}] {job.url}  ->  {target}  "
                    f"[file name: {job.output_name}]",
                    flush=True,
                )
            else:
                print(f"  [{i}] {job.url}  ->  {target}", flush=True)

    def progress_cb(index: int, count: int, percent: float, _message: str) -> None:
        if args.quiet:
            return
        now = time.time()
        if printer.tty:
            if now - printer.last_time >= 0.08 or percent >= 100:
                printer.last_time = now
                line = f"[{percent:5.1f}%] {count} document(s) - doc {index} in progress"
                sys.stdout.write("\r" + line[:110].ljust(110))
                sys.stdout.flush()
        else:
            rounded = int(percent)
            if rounded != printer.last_percent or now - printer.last_time > 5.0:
                printer.last_percent = rounded
                printer.last_time = now
                print(f"[{percent:5.1f}%] {count} document(s)", flush=True)

    def log_cb(index: int, message: str) -> None:
        if args.quiet:
            return
        if printer.tty:
            sys.stdout.write("\r" + " " * 110 + "\r")
            sys.stdout.flush()
        print(f"[{index}] {message}", flush=True)

    def status_cb(index: int, message: str) -> None:
        if not args.quiet and printer.tty and message == "Done":
            pass

    cancel = threading.Event()
    try:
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
        print("Cancelled.", file=sys.stderr)
        return 130
    except DownloadError as exc:
        printer.finish()
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # unexpected
        printer.finish()
        print(f"Unexpected error: {exc}", file=sys.stderr)
        return 2
    finally:
        if not args.quiet:
            printer.finish()

    print(f"\nResults ({len(summary.succeeded)}/{total} saved):")
    for i, item in enumerate(summary.items, 1):
        if item.ok and item.result is not None:
            path = item.result.path
            try:
                size_mb = path.stat().st_size / (1024 * 1024)
            except OSError:
                size_mb = 0.0
            print(
                f"  [{i}] OK   {path}  "
                f"({item.result.page_count} pages, {size_mb:.1f} MB, "
                f"{item.result.elapsed:.1f}s)"
            )
        elif item.cancelled:
            print(f"  [{i}] CANCELLED  {item.url}")
        else:
            first_line = (item.error or "Unknown error").splitlines()[0]
            print(f"  [{i}] FAILED  {item.url}\n       {first_line}")
    print(f"Total time: {summary.elapsed:.1f}s")
    if summary.cancelled:
        return 130
    return 0 if summary.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
