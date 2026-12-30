from __future__ import annotations

import threading
from pathlib import Path

import pymupdf
import pytest

from scribd_dwlder import pdf
from scribd_dwlder import pdf_sequence as sequence
from scribd_dwlder.models import DownloadError
from scribd_dwlder.pdf_sequence import (
    PageExport,
    PartialOutputPolicy,
    PdfSequenceItem,
    PdfTargetConflict,
    run_pdf_sequence,
)


@pytest.fixture
def sources(tmp_path: Path) -> tuple[Path, Path, Path]:
    paths = tuple(tmp_path / f"{name}.pdf" for name in ("alpha", "beta", "gamma"))
    for path, pages in zip(paths, (3, 1, 2), strict=True):
        with pymupdf.open() as document:
            for number in range(1, pages + 1):
                document.new_page().insert_text((20, 40), f"{path.stem} {number}")
            document.set_metadata({"title": path.stem})
            document.save(path)
    return paths[0], paths[1], paths[2]


def page_text(path: Path) -> list[str]:
    with pymupdf.open(path) as document:
        return [page.get_text().strip() for page in document]


def assert_no_staging(tmp_path: Path) -> None:
    assert not list(tmp_path.rglob(".scribd-*"))


def test_exports_then_merges_in_confirmed_order(tmp_path, sources):
    alpha, beta, gamma = sources
    original = [path.read_bytes() for path in sources]
    selection = tmp_path / "extracts" / "selected.pdf"
    joined = tmp_path / "final.pdf"

    result = run_pdf_sequence(
        (PdfSequenceItem(gamma, PageExport("2", selection)), PdfSequenceItem(beta),
         PdfSequenceItem(alpha)),
        merge_target=joined,
    )

    assert result.exports == ((0, selection),)
    assert result.merged == joined and not result.failures and not result.cancelled
    assert page_text(selection) == ["gamma 2"]
    assert page_text(joined) == ["gamma 2", "beta 1", "alpha 1", "alpha 2", "alpha 3"]
    with pymupdf.open(joined) as document:
        assert document.metadata["title"] == "final"
        assert document.get_toc() == [[1, "gamma", 1], [1, "beta", 2], [1, "alpha", 3]]
    assert [path.read_bytes() for path in sources] == original
    assert_no_staging(tmp_path)


def test_export_only_ignores_rows_with_no_action(tmp_path, sources):
    alpha, _, _ = sources
    target = tmp_path / "selected.pdf"

    result = run_pdf_sequence((PdfSequenceItem(None), PdfSequenceItem(alpha, PageExport("2", target))))

    assert result.exports == ((1, target),) and page_text(target) == ["alpha 2"]
    assert result.merged is None and not result.failures and not result.cancelled


@pytest.mark.parametrize("problem", ["missing", "unsaved", "short", "invalid"])
@pytest.mark.parametrize("skip", [False, True])
def test_only_explicit_partial_policy_skips_failed_rows(tmp_path, sources, problem, skip):
    alpha, beta, gamma = sources
    selection, rejected, joined = (tmp_path / name for name in ("ok.pdf", "bad.pdf", "final.pdf"))
    failing_source = beta
    if problem == "missing":
        beta.unlink()
    elif problem == "unsaved":
        failing_source = None
    elif problem == "invalid":
        beta.write_bytes(b"invalid PDF")
    items = (
        PdfSequenceItem(alpha, PageExport("3,1", selection)),
        PdfSequenceItem(failing_source, PageExport("2", rejected)),
        PdfSequenceItem(gamma),
    )
    options = {"policy": PartialOutputPolicy.SKIP_FAILED} if skip else {}

    result = run_pdf_sequence(items, merge_target=joined, **options)

    assert len(result.failures) == 1 and not result.cancelled
    assert (result.failures[0].index, result.failures[0].target) == (1, rejected)
    assert not rejected.exists()
    if skip:
        assert result.exports == ((0, selection),) and result.merged == joined
        assert page_text(joined) == ["alpha 3", "alpha 1", "gamma 1", "gamma 2"]
    else:
        assert not result.exports and result.merged is None
        assert not selection.exists() and not joined.exists()
    assert_no_staging(tmp_path)


def test_partial_policy_does_not_publish_a_one_input_merge(tmp_path, sources):
    alpha, _, _ = sources
    selection, joined = tmp_path / "selection.pdf", tmp_path / "final.pdf"

    result = run_pdf_sequence(
        (PdfSequenceItem(alpha, PageExport("1", selection)), PdfSequenceItem(None)),
        merge_target=joined, policy=PartialOutputPolicy.SKIP_FAILED,
    )

    assert result.exports == ((0, selection),) and page_text(selection) == ["alpha 1"]
    assert result.merged is None and not joined.exists()
    assert [(failure.index, failure.target) for failure in result.failures] == [
        (1, None), (None, joined),
    ]


@pytest.mark.parametrize("policy", list(PartialOutputPolicy))
@pytest.mark.parametrize("problem", ["missing", "unreadable"])
def test_original_lost_after_preflight_is_reported_at_its_row(
    tmp_path, sources, monkeypatch, policy, problem,
):
    alpha, beta, gamma = sources
    selection, joined = tmp_path / "selection.pdf", tmp_path / "final.pdf"
    export = pdf.extract_pdf_pages

    def export_then_change_original(source, output_path, page_spec):
        result = export(source, output_path, page_spec)
        if problem == "missing":
            beta.unlink()
        else:
            beta.write_bytes(b"no longer a readable PDF")
        return result

    monkeypatch.setattr(pdf, "extract_pdf_pages", export_then_change_original)
    result = run_pdf_sequence(
        (PdfSequenceItem(beta), PdfSequenceItem(gamma),
         PdfSequenceItem(alpha, PageExport("2", selection))),
        merge_target=joined, policy=policy,
    )

    assert result.exports == ((2, selection),)
    assert not result.cancelled
    assert [(failure.index, failure.target) for failure in result.failures] == [(0, None)]
    if policy is PartialOutputPolicy.SKIP_FAILED:
        assert result.merged == joined
        assert page_text(joined) == ["gamma 1", "gamma 2", "alpha 2"]
    else:
        assert result.merged is None and not joined.exists()
    assert page_text(selection) == ["alpha 2"]
    assert_no_staging(tmp_path)


def test_lost_export_is_reported_without_using_its_original(tmp_path, sources, monkeypatch):
    alpha, beta, gamma = sources
    first, second, joined = (tmp_path / name for name in ("first.pdf", "second.pdf", "final.pdf"))
    export = pdf.extract_pdf_pages

    def export_then_remove_first(source, output_path, page_spec):
        result = export(source, output_path, page_spec)
        if source == beta:
            first.unlink()
        return result

    monkeypatch.setattr(pdf, "extract_pdf_pages", export_then_remove_first)
    result = run_pdf_sequence(
        (PdfSequenceItem(alpha, PageExport("2", first)),
         PdfSequenceItem(beta, PageExport("1", second)), PdfSequenceItem(gamma)),
        merge_target=joined, policy=PartialOutputPolicy.SKIP_FAILED,
    )

    assert result.exports == ((0, first), (1, second))  # Both were published.
    assert [(failure.index, failure.target) for failure in result.failures] == [(0, first)]
    assert result.merged == joined and not result.cancelled
    assert page_text(joined) == ["beta 1", "gamma 1", "gamma 2"]
    assert not first.exists()
    assert_no_staging(tmp_path)


@pytest.mark.parametrize("conflict", ["source", "hardlink", "reserved", "existing", "same", "nested"])
def test_target_conflict_aborts_before_writing(tmp_path, sources, conflict):
    alpha, beta, gamma = sources
    first_target = tmp_path / "selection.pdf"
    merge_target = tmp_path / "final.pdf"
    reserved = tmp_path / "reserved.pdf"
    if conflict == "source":
        merge_target = gamma
    elif conflict == "hardlink":
        try:
            merge_target.hardlink_to(gamma)
        except OSError as exc:
            pytest.skip(f"Hard links unavailable ({exc})")
    elif conflict == "reserved":
        merge_target = reserved
    elif conflict == "existing":
        merge_target.write_bytes(b"keep this")
    elif conflict == "same":
        merge_target = first_target
    else:
        merge_target = first_target / "final.pdf"
    before = {path: path.read_bytes() for path in tmp_path.iterdir()}

    result = run_pdf_sequence(
        (PdfSequenceItem(alpha, PageExport("1", first_target)), PdfSequenceItem(beta)),
        merge_target=merge_target, protected_paths=(gamma, reserved),
        policy=PartialOutputPolicy.SKIP_FAILED,
    )

    assert not result.exports and result.merged is None
    assert len(result.failures) == 1 and result.failures[0].target == merge_target
    assert isinstance(result.failures[0].error, PdfTargetConflict)
    assert {path: path.read_bytes() for path in tmp_path.iterdir()} == before


def test_target_conflict_from_a_late_writer_is_fatal_and_keeps_prior_exports(
    tmp_path, sources, monkeypatch,
):
    alpha, beta, gamma = sources
    selection, joined = tmp_path / "selection.pdf", tmp_path / "final.pdf"
    original = sequence._publish_download_no_replace

    def publish(staged, target):
        if target == joined:
            target.write_bytes(b"another writer won")
        return original(staged, target)

    monkeypatch.setattr(sequence, "_publish_download_no_replace", publish)
    result = run_pdf_sequence(
        (PdfSequenceItem(alpha, PageExport("1", selection)), PdfSequenceItem(beta),
         PdfSequenceItem(gamma)), merge_target=joined, policy=PartialOutputPolicy.SKIP_FAILED,
    )

    assert result.exports == ((0, selection),) and result.merged is None
    assert isinstance(result.failures[0].error, PdfTargetConflict)
    assert joined.read_bytes() == b"another writer won"
    assert_no_staging(tmp_path)


def test_dangling_target_symlink_is_not_replaced(tmp_path, sources):
    alpha, _, _ = sources
    target, missing = tmp_path / "export.pdf", tmp_path / "missing.pdf"
    try:
        target.symlink_to(missing)
    except OSError as exc:
        pytest.skip(f"Symbolic links unavailable ({exc})")

    result = run_pdf_sequence((PdfSequenceItem(alpha, PageExport("1", target)),))

    assert isinstance(result.failures[0].error, PdfTargetConflict)
    assert target.is_symlink() and not missing.exists()


@pytest.mark.parametrize("policy", list(PartialOutputPolicy))
def test_export_write_failure_retains_prior_exports_under_either_policy(
    tmp_path, sources, monkeypatch, policy,
):
    alpha, beta, gamma = sources
    first, second, joined = (tmp_path / name for name in ("first.pdf", "second.pdf", "final.pdf"))
    original = pdf.extract_pdf_pages

    def export(source, output_path, page_spec):
        if source == beta:
            raise DownloadError("write failed")
        return original(source, output_path, page_spec)

    monkeypatch.setattr(pdf, "extract_pdf_pages", export)
    result = run_pdf_sequence(
        (PdfSequenceItem(alpha, PageExport("1", first)),
         PdfSequenceItem(beta, PageExport("1", second)), PdfSequenceItem(gamma)),
        merge_target=joined, policy=policy,
    )

    assert result.exports == ((0, first),) and page_text(first) == ["alpha 1"]
    assert len(result.failures) == 1 and result.failures[0].index == 1
    assert not second.exists()
    if policy is PartialOutputPolicy.SKIP_FAILED:
        assert result.merged == joined
        assert page_text(joined) == ["alpha 1", "gamma 1", "gamma 2"]
    else:
        assert result.merged is None and not joined.exists()
    assert_no_staging(tmp_path)


@pytest.mark.parametrize("policy", list(PartialOutputPolicy))
def test_merge_write_failure_keeps_published_exports_and_cleans_staging(
    tmp_path, sources, monkeypatch, policy,
):
    alpha, beta, gamma = sources
    selection, joined = tmp_path / "selection.pdf", tmp_path / "final.pdf"
    originals = tuple(path.read_bytes() for path in sources)

    def fail_merge(_paths, staged, _protected):
        staged.write_bytes(b"unfinished merge")
        raise OSError("fixture write failure")

    monkeypatch.setattr(pdf, "merge_reviewed_pdfs", fail_merge)
    result = run_pdf_sequence(
        (PdfSequenceItem(alpha, PageExport("1", selection)), PdfSequenceItem(beta),
         PdfSequenceItem(gamma)), merge_target=joined, policy=policy,
    )

    assert result.exports == ((0, selection),) and page_text(selection) == ["alpha 1"]
    assert result.merged is None and not result.cancelled and not joined.exists()
    (failure,) = result.failures
    assert (failure.index, failure.target) == (None, joined)
    assert isinstance(failure.error, OSError)
    assert tuple(path.read_bytes() for path in sources) == originals
    assert_no_staging(tmp_path)


@pytest.mark.parametrize("stage", ["before_start", "export", "merge"])
def test_cancellation_does_not_publish_staged_files(tmp_path, sources, monkeypatch, stage):
    alpha, beta, gamma = sources
    first, second, joined = (tmp_path / name for name in ("first.pdf", "second.pdf", "final.pdf"))
    cancel = threading.Event()
    export = pdf.extract_pdf_pages
    merge = pdf.merge_reviewed_pdfs

    def export_then_cancel(source, output_path, page_spec):
        staged = export(source, output_path, page_spec)
        if source == beta:
            cancel.set()
        return staged

    def merge_then_cancel(paths, output, protected_paths):
        staged = merge(paths, output, protected_paths)
        cancel.set()
        return staged

    if stage == "before_start":
        cancel.set()
    elif stage == "export":
        monkeypatch.setattr(pdf, "extract_pdf_pages", export_then_cancel)
    else:
        monkeypatch.setattr(pdf, "merge_reviewed_pdfs", merge_then_cancel)

    result = run_pdf_sequence(
        (PdfSequenceItem(alpha, PageExport("1", first)),
         PdfSequenceItem(beta, PageExport("1", second)), PdfSequenceItem(gamma)),
        merge_target=joined, cancel=cancel,
    )

    assert result.cancelled and not result.failures
    assert result.merged is None and not joined.exists()
    expected = {"before_start": (), "export": ((0, first),), "merge": ((0, first), (1, second))}
    assert result.exports == expected[stage]
    assert first.exists() == (stage != "before_start")
    assert second.exists() == (stage == "merge")
    assert_no_staging(tmp_path)
