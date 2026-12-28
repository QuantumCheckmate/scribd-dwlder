"""Offline contract for the scheduler's internal, one-based outcome stream."""

import threading

import pytest

from scribd_dwlder import batch
from scribd_dwlder.models import CancelledError, DownloadError, DownloadOptions, DownloadResult


def test_outcomes_precede_replacement_and_preserve_input_order(tmp_path):
    seen = []
    cancel_one = threading.Event()
    cancel_one.set()
    bad_folder = tmp_path / "file"
    bad_folder.touch()

    def download(url, folder, **kwargs):
        if url.endswith("123"):
            raise DownloadError("first failed")
        if url.endswith("456"):
            return DownloadResult(folder / "saved.pdf", "Saved", 3, 0.1, 3, 0)
        if url.endswith("789"):
            raise CancelledError()
        raise RuntimeError("unexpected")

    def starting(index, _message):
        if index == 3:
            assert any(i == 2 and item.error == "first failed" for i, item in seen)
        if index == 5:
            assert any(i == 3 and item.ok for i, item in seen)

    summary = batch.schedule(
        download, ["invalid", "123", "456", "678", "789", "890", ("999", str(bad_folder))],
        tmp_path, options=DownloadOptions(max_parallel=1), status=starting,
        item_cancel_events={4: cancel_one}, item_result=lambda i, item: seen.append((i, item)),
    )
    assert [i for i, _ in seen] == [1, 7, 2, 3, 4, 5, 6]
    assert [item for _, item in sorted(seen)] == summary.items
    assert [item.cancelled for item in summary.items] == [False, False, False, True, True, False, False]
    assert len(summary.failed) == 4


@pytest.mark.parametrize("jobs", [["bad", "invalid"], ["123", "456"]])
def test_outcomes_without_any_worker(tmp_path, jobs):
    seen = []
    stop = threading.Event()
    stop.set()
    summary = batch.schedule(
        lambda *_a, **_kw: pytest.fail("unexpected worker"), jobs, tmp_path,
        cancel_event=stop, item_result=lambda i, item: seen.append((i, item)),
    )
    assert seen == list(enumerate(summary.items, 1))
    assert all(item.cancelled or item.error for item in summary.items)


def test_shutdown_reports_late_results_and_unsubmitted_work_once(tmp_path):
    seen = []
    stop = threading.Event()
    barrier = threading.Barrier(2, timeout=5)

    def download(url, folder, **kwargs):
        barrier.wait()
        stop.set()
        if url.endswith("123"):
            raise CancelledError()
        return DownloadResult(folder / "saved.pdf", "Saved", 1, 0.1, 1, 0)

    summary = batch.schedule(
        download, ["123", "456", "789"], tmp_path, cancel_event=stop,
        item_result=lambda i, item: seen.append((i, item)),
    )
    assert summary.cancelled and summary.items[1].ok
    assert summary.items[0].cancelled and summary.items[2].cancelled
    assert sorted(seen) == list(enumerate(summary.items, 1))
