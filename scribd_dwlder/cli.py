"""Command line interface for Scribd PDF Downloader."""

from __future__ import annotations

import argparse
import sys
import threading
import time
from pathlib import Path

from . import __version__
from .core import (
    APP_NAME,
    CancelledError,
    DownloadError,
    DownloadOptions,
    default_download_dir,
    download_document,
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
    parser.add_argument("url", help="Scribd document link (doc, document, read or embeds URL) or numeric id")
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output folder (default: Downloads)",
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
        help="Concurrent downloads (default: 8)",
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
    )

    printer = _ProgressPrinter()
    log = (lambda _msg: None) if args.quiet else (lambda msg: print(msg, flush=True))
    progress = (lambda _p, _m: None) if args.quiet else printer

    cancel = threading.Event()
    try:
        result = download_document(
            args.url,
            output_dir,
            options=options,
            progress=progress,
            log=log,
            cancel_event=cancel,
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


if __name__ == "__main__":
    raise SystemExit(main())
