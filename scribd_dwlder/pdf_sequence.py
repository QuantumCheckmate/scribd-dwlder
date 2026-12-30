"""Run confirmed post-download PDF actions on local files in caller-supplied order."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

from .filesystem import _paths_alias, _publish_download_no_replace
from .i18n import t
from .models import Cancellation, CancelledError, DownloadError, _check_cancel
from .pdfworker import check_pdf_cancel, pdf_worker


class PartialOutputPolicy(Enum):
    STOP = "stop"
    SKIP_FAILED = "skip_failed"


@dataclass(frozen=True)
class PageExport:
    pages: str
    target: Path


@dataclass(frozen=True)
class PdfSequenceItem:
    source: Path | None
    export: PageExport | None = None


class PdfTargetConflict(DownloadError):
    """A target exists or overlaps a reserved path. A caller can localize the details."""

    def __init__(self, target: Path, reserved: Path | None = None) -> None:
        self.target = target
        self.reserved = reserved
        super().__init__(target, reserved)


@dataclass(frozen=True)
class PdfSequenceFailure:
    index: int | None
    target: Path | None
    error: DownloadError | OSError


@dataclass(frozen=True)
class PdfSequenceResult:
    """Indices refer to the original zero-based item order.

    Exports record successful publication. The caller can check availability
    before opening a reported path if another process may have removed it.
    """

    exports: tuple[tuple[int, Path], ...] = ()
    merged: Path | None = None
    failures: tuple[PdfSequenceFailure, ...] = ()
    cancelled: bool = False


def _check_targets(
    targets: tuple[Path, ...], protected: tuple[Path, ...], check_cancel: Callable[[], None],
) -> None:
    if not targets:
        return
    resolved = {}
    for path in (*targets, *protected):
        check_cancel()
        try:
            resolved[path] = path.resolve()
        except RuntimeError as exc:
            # Python 3.10–3.12 report symlink loops as RuntimeError.
            raise OSError(str(exc)) from exc
    for index, target in enumerate(targets):
        check_cancel()
        for other in (*protected, *targets[:index]):
            check_cancel()
            if (
                _paths_alias(target, other)
                or resolved[other].is_relative_to(resolved[target])
                or resolved[target].is_relative_to(resolved[other])
            ):
                raise PdfTargetConflict(target, other)
        if os.path.lexists(target):
            raise PdfTargetConflict(target)


def _write_new_pdf(
    target: Path,
    write: Callable[[Path], Path],
    protected: tuple[Path, ...],
    check_cancel: Callable[[], None],
) -> None:
    check_cancel()
    _check_targets((target,), protected, check_cancel)
    target.parent.mkdir(parents=True, exist_ok=True)
    # Preserve the confirmed basename for the PDF writer's metadata defaults.
    with TemporaryDirectory(
        prefix=".scribd-sequence-", dir=target.parent, ignore_cleanup_errors=True,
    ) as folder:
        staged = write(Path(folder) / target.name)
        _check_targets((target,), protected, check_cancel)
        check_cancel()
        if not _publish_download_no_replace(staged, target):
            raise PdfTargetConflict(target)


@pdf_worker
def run_pdf_sequence(
    items: tuple[PdfSequenceItem, ...],
    *,
    merge_target: Path | None = None,
    protected_paths: tuple[Path, ...] = (),
    policy: PartialOutputPolicy = PartialOutputPolicy.STOP,
    cancel: Cancellation | None = None,
) -> PdfSequenceResult:
    """Export selected ranges, then merge the resulting PDFs in confirmed order.

    A row without a range contributes its original to the merge. A failed
    export never falls back to the original. Merge needs two successful inputs.
    STOP validates all participating sources and ranges before writing and stops
    at the first failure. SKIP_FAILED permits omitting failed preflight rows
    and failed exports. Inputs are checked again before merging, so a source
    lost during earlier exports follows the same policy. A merge write failure
    is reported for the whole merge.
    Target conflicts are fatal under either policy. Each output is published
    atomically without replacement. Published files survive later errors or
    cancellation and are reported. Cancellation is checked between operations
    and before publishing staged files. An active native PDF call may finish.
    """
    from .pdf import extract_pdf_pages, inspect_saved_pdf, merge_reviewed_pdfs, parse_page_ranges

    def check_cancel() -> None:
        check_pdf_cancel()
        if cancel is not None:
            _check_cancel(cancel)

    def inspect_source(source: Path) -> int:
        if not source.is_file():
            raise DownloadError(t("pages.missing", path=source))
        count, _size = inspect_saved_pdf(source)
        return count

    protected = (*protected_paths, *(item.source for item in items if item.source is not None))
    targets = tuple(item.export.target for item in items if item.export is not None)
    if merge_target is not None:
        targets += (merge_target,)

    exports: list[tuple[int, Path]] = []
    failures: list[PdfSequenceFailure] = []
    ready: list[tuple[int, Path, PageExport | None]] = []
    merge_candidates: list[tuple[int, Path, Path | None]] = []
    index: int | None = None
    target: Path | None = None
    merged: Path | None = None

    try:
        check_cancel()
        _check_targets(targets, protected, check_cancel)
        if merge_target is not None and len(items) < 2:
            target = merge_target
            raise DownloadError(t("merge.need_two"))
        for index, item in enumerate(items):
            if item.export is None and merge_target is None:
                continue
            check_cancel()
            target = item.export.target if item.export is not None else None
            source = item.source
            try:
                if source is None:
                    raise DownloadError(t("gui.merge_skip_unsaved"))
                count = inspect_source(source)
                if item.export is not None:
                    parse_page_ranges(item.export.pages, count)
            except (DownloadError, OSError) as exc:
                if policy is not PartialOutputPolicy.SKIP_FAILED:
                    raise
                failures.append(PdfSequenceFailure(index, target, exc))
            else:
                ready.append((index, source, item.export))

        for index, source, export in ready:
            check_cancel()
            if export is None:
                merge_candidates.append((index, source, None))
                continue
            target = export.target
            try:
                _write_new_pdf(
                    target,
                    partial(extract_pdf_pages, source, page_spec=export.pages),
                    (*protected, *(other for other in targets if other != target)),
                    check_cancel,
                )
            except PdfTargetConflict:
                raise
            except (DownloadError, OSError) as exc:
                if policy is not PartialOutputPolicy.SKIP_FAILED:
                    raise
                failures.append(PdfSequenceFailure(index, target, exc))
            else:
                exports.append((index, target))
                if merge_target is not None:
                    merge_candidates.append((index, target, target))

        if merge_target is not None:
            merge_inputs = []
            for index, source, target in merge_candidates:
                check_cancel()
                try:
                    inspect_source(source)
                except (DownloadError, OSError) as exc:
                    if policy is not PartialOutputPolicy.SKIP_FAILED:
                        raise
                    failures.append(PdfSequenceFailure(index, target, exc))
                else:
                    merge_inputs.append(source)

            index, target = None, merge_target
            check_cancel()
            if len(merge_inputs) < 2:
                raise DownloadError(t("merge.need_two"))
            _write_new_pdf(
                merge_target,
                lambda staged: merge_reviewed_pdfs(tuple(merge_inputs), staged, protected),
                (*protected, *(other for other in targets if other != merge_target)),
                check_cancel,
            )
            merged = merge_target
    except CancelledError:
        return PdfSequenceResult(tuple(exports), merged, tuple(failures), cancelled=True)
    except PdfTargetConflict as exc:
        failures.append(PdfSequenceFailure(index, exc.target, exc))
    except (DownloadError, OSError) as exc:
        failures.append(PdfSequenceFailure(index, target, exc))
    return PdfSequenceResult(tuple(exports), merged, tuple(failures))
