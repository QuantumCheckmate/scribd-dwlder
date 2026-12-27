"""Offline tests for the data models in :mod:`scribd_dwlder.models`."""

from __future__ import annotations

import dataclasses
import threading
from pathlib import Path
from unittest import mock

import pytest

import scribd_dwlder
from scribd_dwlder import batch, core, models

REEXPORTED_NAMES = (
    "DownloadError",
    "CancelledError",
    "FontDef",
    "Page",
    "DownloadOptions",
    "DownloadResult",
    "DownloadJob",
    "BatchDownloadItem",
    "BatchDownloadSummary",
)

# Field order is part of the contract: the downloader and the tests construct
# these models with positional arguments (for example ``DownloadJob(url, dir)``).
FIELD_ORDER = {
    models.FontDef: ("id", "short", "family", "fallback", "weight", "style"),
    models.Page: (
        "num",
        "width",
        "height",
        "orig_width",
        "orig_height",
        "content_url",
        "font_ids",
        "blur",
        "body_html",
        "image_urls",
        "local_images",
        "is_html",
    ),
    models.DownloadOptions: (
        "workers",
        "batch_size",
        "browser_path",
        "keep_temp",
        "retries",
        "timeout",
        "max_parallel",
        "render_timeout",
        "max_response_bytes",
        "max_document_bytes",
        "max_temp_bytes",
        "max_pages",
    ),
    models.DownloadResult: ("path", "title", "page_count", "elapsed", "text_pages", "image_pages"),
    models.DownloadJob: ("url", "output_dir", "output_name"),
    models.BatchDownloadItem: ("url", "output_dir", "result", "error", "cancelled"),
    models.BatchDownloadSummary: ("items", "elapsed", "cancelled"),
}


def _result(path: Path, title: str = "Document") -> models.DownloadResult:
    return models.DownloadResult(
        path=path,
        title=title,
        page_count=1,
        elapsed=0.0,
        text_pages=0,
        image_pages=1,
    )


def _item(url: str, **overrides) -> models.BatchDownloadItem:
    return models.BatchDownloadItem(url=url, output_dir="out", **overrides)


def _summary(
    items: list[models.BatchDownloadItem], cancelled: bool = False
) -> models.BatchDownloadSummary:
    return models.BatchDownloadSummary(items=items, elapsed=1.0, cancelled=cancelled)


def _page(number: int = 1) -> models.Page:
    return models.Page(
        num=number,
        width=612,
        height=792,
        orig_width=612,
        orig_height=792,
        content_url=None,
    )


# ---------------------------------------------------------------------------
# Location and compatibility
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("name", REEXPORTED_NAMES)
def test_core_reexports_the_objects_defined_in_models(name):
    # The CLI, the GUI and the tests import these names from ``core``.  They
    # must be the very same objects, so ``except core.DownloadError`` keeps
    # catching what the downloader raises.
    assert getattr(models, name).__module__ == models.__name__
    assert getattr(core, name) is getattr(models, name)


@pytest.mark.parametrize(
    "name",
    [
        "BatchDownloadItem",
        "BatchDownloadSummary",
        "CancelledError",
        "DownloadError",
        "DownloadJob",
        "DownloadOptions",
        "DownloadResult",
    ],
)
def test_public_package_exports_resolve_to_models(name):
    # ``scribd_dwlder.__init__`` resolves its public names through ``core``.
    assert name in scribd_dwlder.__all__
    assert getattr(scribd_dwlder, name) is getattr(models, name)


def test_exceptions_are_distinct_exception_types():
    assert issubclass(models.DownloadError, Exception)
    assert issubclass(models.CancelledError, Exception)
    # The batch runner handles cancellation before user-facing errors; one
    # must never be caught through the other.
    assert not issubclass(models.CancelledError, models.DownloadError)
    assert not issubclass(models.DownloadError, models.CancelledError)


# ---------------------------------------------------------------------------
# Defaults
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("model", list(FIELD_ORDER), ids=lambda model: model.__name__)
def test_field_order_keeps_positional_construction_stable(model):
    assert tuple(field.name for field in dataclasses.fields(model)) == FIELD_ORDER[model]


@pytest.mark.parametrize("model", [models.FontDef, models.DownloadResult])
def test_models_without_defaults_require_every_field(model):
    with pytest.raises(TypeError):
        model()


def test_font_def_key_joins_short_name_and_id():
    font = models.FontDef("12", "ff", "Family", "Arial", "bold", "italic")

    assert font.key == "ff12"


def test_page_defaults():
    page = _page()

    assert page.font_ids == []
    assert page.blur is False
    assert page.body_html == ""
    assert page.image_urls == []
    assert page.local_images == []
    assert page.is_html is False


def test_page_list_defaults_are_not_shared_between_instances():
    first, second = _page(1), _page(2)

    first.font_ids.append("1")
    first.image_urls.append("https://html.scribd.com/page-1.jpg")
    first.local_images.append("img_1.jpg")

    assert second.font_ids == []
    assert second.image_urls == []
    assert second.local_images == []


def test_download_options_defaults():
    assert models.DownloadOptions() == models.DownloadOptions(
        workers=8,
        batch_size=40,
        browser_path=None,
        keep_temp=False,
        retries=3,
        timeout=60,
        max_parallel=2,
        render_timeout=300,
        max_response_bytes=128 * 1024 * 1024,
        max_document_bytes=512 * 1024 * 1024,
        max_temp_bytes=1024 * 1024 * 1024,
        max_pages=5000,
    )


@pytest.mark.parametrize(
    "name",
    (
        "workers",
        "batch_size",
        "retries",
        "timeout",
        "max_parallel",
        "render_timeout",
        "max_response_bytes",
        "max_document_bytes",
        "max_temp_bytes",
        "max_pages",
    ),
)
@pytest.mark.parametrize("value", (0, -1, 1.5, "2", True))
def test_download_options_rejects_invalid_positive_integers(name, value):
    with pytest.raises(ValueError, match=name):
        models.DownloadOptions(**{name: value})


def test_download_options_validates_browser_and_boolean_fields():
    with pytest.raises(ValueError, match="browser_path"):
        models.DownloadOptions(browser_path=object())
    with pytest.raises(ValueError, match="keep_temp"):
        models.DownloadOptions(keep_temp=1)


def test_download_job_defaults_to_the_shared_directory_and_title_file_name():
    job = models.DownloadJob("123")

    assert job == models.DownloadJob(url="123", output_dir=None, output_name=None)
    assert job.output_dir is None
    assert job.output_name is None


def test_batch_item_defaults():
    item = models.BatchDownloadItem("123", "out")

    assert item == models.BatchDownloadItem(
        url="123", output_dir="out", result=None, error=None, cancelled=False
    )
    assert item.result is None
    assert item.error is None
    assert item.cancelled is False


# ---------------------------------------------------------------------------
# Batch outcome classification
# ---------------------------------------------------------------------------


def test_batch_item_ok_means_a_result_was_produced():
    assert _item("1", result=_result(Path("one.pdf"))).ok is True
    assert _item("2", error="boom").ok is False
    assert _item("3", cancelled=True).ok is False
    assert _item("4").ok is False


@pytest.mark.parametrize(
    ("items", "batch_cancelled", "expected"),
    [
        ([], False, True),
        ([_item("ok", result=_result(Path("ok.pdf")))], False, True),
        ([_item("failed", error="boom")], False, False),
        # No result, no error and not cancelled still counts as not finished.
        ([_item("unfinished")], False, False),
        # One individually cancelled document makes the batch not ok even though
        # the batch itself was never cancelled.
        ([_item("cancelled", cancelled=True)], False, False),
        # The global cancel flag alone is enough for the batch not to be ok.
        ([_item("ok", result=_result(Path("ok.pdf")))], True, False),
        ([_item("done", result=_result(Path("ok.pdf")), cancelled=True)], False, False),
    ],
    ids=[
        "empty-batch",
        "all-succeeded",
        "failed-item",
        "unfinished-item",
        "per-item-cancellation",
        "global-cancel-flag",
        "cancelled-item-with-result",
    ],
)
def test_summary_ok_truth_table(items, batch_cancelled, expected):
    assert _summary(items, cancelled=batch_cancelled).ok is expected


def test_summary_partitions_items_keeping_submission_order():
    first = _item("1", result=_result(Path("one.pdf")))
    cancelled = _item("2", cancelled=True)
    failed = _item("3", error="boom")
    unfinished = _item("4")
    last = _item("5", result=_result(Path("five.pdf")))
    summary = _summary([first, cancelled, failed, unfinished, last])

    assert summary.succeeded == [first, last]
    assert summary.failed == [failed, unfinished]
    assert summary.cancelled_items == [cancelled]
    # The properties hand back the original objects.
    assert summary.succeeded[0] is first
    assert summary.failed[1] is unfinished
    assert summary.cancelled_items[0] is cancelled
    assert summary.ok is False


def test_core_summary_treats_per_item_cancellation_as_not_ok(tmp_path: Path):
    # A batch produced by ``core`` must be built from these model classes and
    # classify an individually cancelled document as neither a failure nor a
    # success of the batch as a whole.
    cancel_first = threading.Event()
    cancel_first.set()

    def download_one(url, output_dir, **kwargs):
        return _result(Path(output_dir) / "second.pdf")

    with mock.patch.object(core, "download_document", download_one):
        summary = core.download_documents(
            ["111", "222"],
            tmp_path,
            options=models.DownloadOptions(max_parallel=1),
            item_cancel_events={1: cancel_first},
        )

    assert isinstance(summary, models.BatchDownloadSummary)
    assert all(isinstance(item, models.BatchDownloadItem) for item in summary.items)
    assert summary.cancelled is False
    assert [item.cancelled for item in summary.items] == [True, False]
    assert summary.failed == []
    assert len(summary.succeeded) == 1
    assert len(summary.cancelled_items) == 1
    assert summary.ok is False


# ---------------------------------------------------------------------------
# DownloadJob coercion
# ---------------------------------------------------------------------------


def test_coerce_jobs_keeps_instances_and_wraps_urls_and_tuples(tmp_path: Path):
    existing = models.DownloadJob("111", tmp_path, "named")
    jobs = [existing, "222", ("333", tmp_path), ("444", tmp_path, "custom"), ("555", None)]

    coerced = batch._coerce_jobs(jobs)

    assert coerced is not jobs
    assert coerced == [
        existing,
        models.DownloadJob("222"),
        models.DownloadJob("333", tmp_path),
        models.DownloadJob("444", tmp_path, "custom"),
        models.DownloadJob("555", None),
    ]
    assert coerced[0] is existing
    assert coerced[1].output_dir is None
    assert coerced[1].output_name is None
    assert coerced[2].output_dir == tmp_path
    assert coerced[2].output_name is None
    assert coerced[3].output_dir == tmp_path
    assert coerced[3].output_name == "custom"
    assert coerced[4].output_dir is None
