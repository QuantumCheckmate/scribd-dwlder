"""Deterministic lifecycle regressions for :mod:`scribd_dwlder.core`."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

import pytest

from scribd_dwlder import assets, batch, core, filesystem, network, parsing, pdf, renderer


def _page(number: int) -> core.Page:
    return core.Page(
        num=number,
        width=900,
        height=1200,
        orig_width=900,
        orig_height=1200,
        content_url=f"https://www.scribd.com/page/{number}",
    )


def _result(path: Path, title: str = "Document") -> core.DownloadResult:
    return core.DownloadResult(
        path=path,
        title=title,
        page_count=1,
        elapsed=0.0,
        text_pages=0,
        image_pages=1,
    )


def _fetch_html(url, doc_id, log, cancel, **kwargs):
    return "", url


def _parse_pages(pages):
    def parse(html):
        return pages, {}, None, [], "Document"

    return parse


def test_cancelled_page_pool_waits_and_cancels_queued_network(tmp_path):
    cancel = threading.Event()
    worker_started = threading.Event()
    release_worker = threading.Event()
    network_calls = []
    events = []

    def fetch_page(page, item_cancel, retries, timeout, max_bytes, budget=None):
        # A queued future can win the race with cancel_futures; it must still
        # observe cancellation before doing network work.
        core._check_cancel(item_cancel)
        network_calls.append(page.num)
        worker_started.set()
        assert release_worker.wait(timeout=5)
        events.append("worker-finished")
        return '<div class="newpage"><span>Page</span></div>'

    real_rmtree = core.rmtree_force

    def tracked_rmtree(path):
        events.append("temp-cleanup")
        return real_rmtree(path)

    patches = (
        mock.patch.object(core, "_fetch_document_html", _fetch_html),
        mock.patch.object(parsing, "parse_document_html", _parse_pages([_page(1), _page(2)])),
        mock.patch.object(core, "_fetch_page_body", fetch_page),
        mock.patch.object(core, "rmtree_force", tracked_rmtree),
    )
    for patcher in patches:
        patcher.start()
    try:
        with ThreadPoolExecutor(max_workers=1) as runner:
            running = runner.submit(
                core.download_document,
                "123",
                tmp_path,
                options=core.DownloadOptions(workers=1),
                cancel_event=cancel,
            )
            assert worker_started.wait(timeout=5)
            cancel.set()
            # The running worker deliberately ignores cancellation until told to
            # finish.  The download must not clean up or return before then.
            assert not running.done()
            release_worker.set()
            with pytest.raises(core.CancelledError):
                running.result(timeout=5)
    finally:
        release_worker.set()
        for patcher in reversed(patches):
            patcher.stop()

    assert network_calls == [1]
    assert events.index("worker-finished") < events.index("temp-cleanup")


def test_cancelled_image_pool_waits_and_cancels_queued_network(tmp_path):
    cancel = threading.Event()
    worker_started = threading.Event()
    release_worker = threading.Event()
    network_calls = []
    events = []

    def fetch_page(page, item_cancel, retries, timeout, max_bytes, budget=None):
        return (
            '<div class="newpage"><img '
            f'src="https://html.scribd.com/image-{page.num}.jpg"></div>'
        )

    def fetch_image(url, temp_dir, item_cancel, retries, timeout, max_bytes, **_budgets):
        core._check_cancel(item_cancel)
        network_calls.append(url)
        worker_started.set()
        assert release_worker.wait(timeout=5)
        events.append("worker-finished")
        return "image.jpg"

    real_rmtree = core.rmtree_force

    def tracked_rmtree(path):
        events.append("temp-cleanup")
        return real_rmtree(path)

    with (
        mock.patch.object(core, "_fetch_document_html", _fetch_html),
        mock.patch.object(parsing, "parse_document_html", _parse_pages([_page(1), _page(2)])),
        mock.patch.object(core, "_fetch_page_body", fetch_page),
        mock.patch.object(assets, "download_image", fetch_image),
        mock.patch.object(core, "rmtree_force", tracked_rmtree),
        ThreadPoolExecutor(max_workers=1) as runner,
    ):
        running = runner.submit(
            core.download_document,
            "123",
            tmp_path,
            options=core.DownloadOptions(workers=1),
            cancel_event=cancel,
        )
        assert worker_started.wait(timeout=5)
        cancel.set()
        assert not running.done()
        release_worker.set()
        with pytest.raises(core.CancelledError):
            running.result(timeout=5)

    assert len(network_calls) == 1
    assert events.index("worker-finished") < events.index("temp-cleanup")


def test_global_batch_cancel_waits_for_late_callbacks_and_output(tmp_path):
    cancel = threading.Event()
    worker_started = threading.Event()
    release_worker = threading.Event()
    started_items = []
    callbacks = []
    events = []

    def download_one(url, output_dir, **kwargs):
        # Do not let a queued worker begin user-visible work after global cancel.
        core._check_cancel(kwargs["cancel_event"])
        index = 1 if "/111" in url else 2
        started_items.append(index)
        worker_started.set()
        assert release_worker.wait(timeout=5)
        kwargs["progress"](75.0, "finishing")
        events.append("output-finished")
        raise core.CancelledError()

    def item_progress(index, percent, message):
        callbacks.append((index, "item"))

    def overall_progress(index, total, percent, message):
        callbacks.append((index, "overall"))

    with (
        mock.patch.object(core, "download_document", download_one),
        ThreadPoolExecutor(max_workers=1) as runner,
    ):
        running = runner.submit(
            core.download_documents,
            ["111", "222"],
            tmp_path,
            options=core.DownloadOptions(max_parallel=1),
            progress=overall_progress,
            item_progress=item_progress,
            cancel_event=cancel,
        )
        assert worker_started.wait(timeout=5)
        cancel.set()
        assert not running.done()
        release_worker.set()
        summary = running.result(timeout=5)

    assert started_items == [1]
    assert summary.cancelled
    assert not summary.ok
    assert len(summary.cancelled_items) == 2
    assert events == ["output-finished"]
    assert (1, "item") in callbacks
    assert (1, "overall") in callbacks
    # All worker callbacks and output happened before the terminal return; no
    # executor thread remains that can mutate these lists afterwards.
    callback_snapshot = list(callbacks)
    event_snapshot = list(events)
    assert callbacks == callback_snapshot
    assert events == event_snapshot


def test_two_sequential_successes_have_fixed_fifty_then_hundred_progress(tmp_path):
    overall = []

    def download_one(url, output_dir, **kwargs):
        return _result(Path(output_dir) / (url.rsplit("/", 1)[-1] + ".pdf"))

    with mock.patch.object(core, "download_document", download_one):
        summary = core.download_documents(
            ["111", "222"],
            tmp_path,
            options=core.DownloadOptions(max_parallel=1),
            progress=lambda index, total, percent, message: overall.append(
                (index, percent, message)
            ),
        )

    done = [(index, percent) for index, percent, message in overall if message == core.t("batch.done")]
    assert done == [(1, 50.0), (2, 100.0)]
    assert summary.ok


def test_invalid_failed_and_cancelled_items_count_as_terminal(tmp_path):
    overall = []

    def download_one(url, output_dir, **kwargs):
        if "/222" in url:
            raise core.DownloadError("failed")
        return _result(Path(output_dir) / "ok.pdf")

    with mock.patch.object(core, "download_document", download_one):
        summary = core.download_documents(
            ["not-a-url", "222", "333"],
            tmp_path,
            options=core.DownloadOptions(max_parallel=1),
            progress=lambda index, total, percent, message: overall.append(percent),
        )

    assert overall[0] == pytest.approx(200.0 / 3.0)
    assert overall[-1] == 100.0
    assert len(summary.failed) == 2  # the invalid item and the download failure
    assert not summary.ok


def test_per_item_cancellation_does_not_cancel_batch_but_marks_summary_not_ok(tmp_path):
    item_cancel = threading.Event()
    worker_started = threading.Event()
    release_worker = threading.Event()
    overall = []
    completed = []

    def download_one(url, output_dir, **kwargs):
        if "/111" in url:
            kwargs["progress"](10.0, "working")
            worker_started.set()
            assert release_worker.wait(timeout=5)
            core._check_cancel(kwargs["cancel_event"])
        completed.append(url)
        return _result(Path(output_dir) / "one.pdf")

    with mock.patch.object(core, "download_document", download_one):
        with ThreadPoolExecutor(max_workers=1) as runner:
            running = runner.submit(
                core.download_documents,
                ["111", "222"],
                tmp_path,
                options=core.DownloadOptions(max_parallel=1),
                progress=lambda index, total, percent, message: overall.append(percent),
                item_cancel_events={1: item_cancel},
            )
            assert worker_started.wait(timeout=5)
            item_cancel.set()
            release_worker.set()
            summary = running.result(timeout=5)

    assert not summary.cancelled
    assert not summary.ok
    assert len(summary.cancelled_items) == 1
    assert len(summary.succeeded) == 1
    assert not summary.failed
    assert any("/222" in url for url in completed)
    assert 50.0 in overall
    assert overall[-1] == 100.0


def test_bounded_results_limit_queued_submission():
    submitted = []
    with ThreadPoolExecutor(max_workers=1) as executor:
        results = core._bounded_results(
            executor,
            range(5),
            lambda item: submitted.append(item) or item * 2,
            max_pending=2,
        )
        assert next(results) == (0, 0)
        assert len(submitted) <= 2
        assert sorted(results) == [(1, 2), (2, 4), (3, 6), (4, 8)]
    assert submitted == [0, 1, 2, 3, 4]


def test_document_response_budget_is_thread_safe():
    budget = network._ByteBudget(10, "doc.response_budget")
    barrier = threading.Barrier(2)
    outcomes = []

    def charge():
        barrier.wait(timeout=5)
        try:
            budget.charge(6)
            outcomes.append("charged")
        except core.DownloadError:
            outcomes.append("rejected")

    threads = [threading.Thread(target=charge) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=5)
    assert sorted(outcomes) == ["charged", "rejected"]
    assert budget.used == 6
    with pytest.raises(core.DownloadError):
        network._ByteBudget(10, "doc.temp_budget").enforce_total(11)


def test_document_page_and_response_limits_fail_before_rendering(tmp_path):
    two_pages = [_page(1), _page(2)]
    with (
        mock.patch.object(core, "_fetch_document_html", _fetch_html),
        mock.patch.object(parsing, "parse_document_html", _parse_pages(two_pages)),
        pytest.raises(core.DownloadError, match="limit"),
    ):
        core.download_document(
            "123", tmp_path, options=core.DownloadOptions(max_pages=1)
        )

    def over_budget_page(*_args, budget=None, **_kwargs):
        budget.charge(100)
        return "<span>Too much</span>"

    with (
        mock.patch.object(core, "_fetch_document_html", _fetch_html),
        mock.patch.object(parsing, "parse_document_html", _parse_pages([_page(1)])),
        mock.patch.object(core, "_fetch_page_body", side_effect=over_budget_page),
        pytest.raises(core.DownloadError, match="downloaded-data"),
    ):
        core.download_document(
            "123", tmp_path, options=core.DownloadOptions(max_document_bytes=1)
        )


def test_document_options_reach_main_fetch_and_render_timeout(tmp_path):
    seen = {}

    def fetch_with_options(url, doc_id, log, cancel, **kwargs):
        seen.update(kwargs)
        return "", url

    with (
        mock.patch.object(core, "_fetch_document_html", fetch_with_options),
        pytest.raises(core.DownloadError),
    ):
        core.download_document(
            "123",
            tmp_path,
            options=core.DownloadOptions(retries=7, timeout=9, render_timeout=17),
        )
    assert isinstance(seen.pop("budget"), network._ByteBudget)
    assert seen == {
        "retries": 7,
        "timeout": 9,
        "max_bytes": 128 * 1024 * 1024,
    }

    page = _page(1)
    page.body_html = '<div class="newpage"><span>Page</span></div>'
    with (
        mock.patch.object(renderer, "_run_browser_print", return_value=(1, "failure")) as run_browser,
        pytest.raises(core.DownloadError),
    ):
        renderer._render_group(
            [page],
            "test",
            tmp_path,
            "browser",
            tmp_path / "profile",
            threading.Event(),
            core.DownloadOptions(render_timeout=17),
        )
    assert run_browser.call_args.kwargs["timeout"] == 17


def test_render_split_discards_parent_files_and_reclaims_budget(tmp_path):
    pages = [_page(1), _page(2)]
    budget = network._ByteBudget(100_000, "doc.temp_budget")

    def print_batch(html, pdf, *_args, **_kwargs):
        pdf.write_bytes(b"0" * 600)
        return 0, ""

    with (
        mock.patch.object(renderer, "_run_browser_print", side_effect=print_batch),
        mock.patch.object(pdf, "_pdf_page_count", return_value=1),
    ):
        rendered = renderer._render_group(
            pages, "batch", tmp_path, "browser", tmp_path / "profile", threading.Event(),
            core.DownloadOptions(), budget,
        )

    assert len(rendered) == 2
    assert not (tmp_path / "render_batch.pdf").exists()
    assert not (tmp_path / "render_batch.html").exists()
    assert budget.used == sum(path.stat().st_size for path in tmp_path.iterdir())


def test_main_fetch_uses_configured_attempt_count_and_timeout():
    response = mock.Mock(status_code=500, text="", url="https://www.scribd.com/document/123")
    response.iter_content.return_value = iter([b""])
    session = mock.Mock()
    with (
        mock.patch.object(network.cffi_requests, "Session", return_value=session),
        mock.patch.object(network, "_cffi_get", return_value=response) as get,
        mock.patch.object(network, "_sleep_cancel"),
        pytest.raises(core.DownloadError),
    ):
        core._fetch_document_html(
            "https://www.scribd.com/document/123",
            "123",
            lambda message: None,
            threading.Event(),
            retries=2,
            timeout=9,
        )
    assert get.call_count == 2
    assert all(call.kwargs["timeout"] == 9 for call in get.call_args_list)
    session.close.assert_called_once_with()


def test_browser_stderr_uses_bounded_temp_file_not_pipe(tmp_path):
    process = mock.Mock()
    process.poll.return_value = 0
    process.wait.return_value = 0
    process.returncode = 0
    process.pid = 1234
    popen_kwargs = {}

    def popen(cmd, **kwargs):
        popen_kwargs.update(kwargs)
        # Larger than a typical OS pipe buffer.  A PIPE implementation could
        # deadlock here because nobody drains it until after process exit.
        kwargs["stderr"].write(b"x" * 70000 + b"browser-tail")
        return process

    with (
        mock.patch.object(renderer.subprocess, "Popen", popen),
        mock.patch.object(renderer, "_attach_kill_job", return_value=None, create=True),
    ):
        returncode, stderr = renderer._run_browser_print(
            tmp_path / "input.html",
            tmp_path / "output.pdf",
            "browser",
            tmp_path / "profile",
            threading.Event(),
            timeout=1,
        )

    assert returncode == 0
    assert popen_kwargs["stderr"] is not renderer.subprocess.PIPE
    assert "text" not in popen_kwargs
    assert len(stderr.encode("utf-8")) == 65536
    assert stderr.endswith("browser-tail")


def test_posix_browser_cancel_kills_process_group_and_reaps(tmp_path):
    process = mock.Mock()
    process.poll.return_value = None
    process.wait.return_value = 0
    process.pid = 4321
    popen_kwargs = {}

    def popen(cmd, **kwargs):
        popen_kwargs.update(kwargs)
        return process

    cancel = threading.Event()
    cancel.set()
    with (
        mock.patch.object(renderer.os, "name", "posix"),
        mock.patch.object(renderer.os, "killpg", create=True) as killpg,
        mock.patch.object(renderer.signal, "SIGKILL", 9, create=True),
        mock.patch.object(renderer.subprocess, "Popen", popen),
        pytest.raises(core.CancelledError),
    ):
        renderer._run_browser_print(
            tmp_path / "input.html",
            tmp_path / "output.pdf",
            "browser",
            tmp_path / "profile",
            cancel,
            timeout=10,
        )

    assert popen_kwargs["start_new_session"] is True
    killpg.assert_called_once_with(4321, 9)
    process.kill.assert_called_once_with()
    process.wait.assert_called_once_with(timeout=5)


def test_metadata_requires_consistent_consecutive_pages(tmp_path):
    def page(n, width=300):
        return f"docManager.addPage({{pageNum:{n},origWidth:{width},blur:true}});"

    complete = page(2) + page(1) + page(2)
    parsed = parsing.parse_document_html(complete)[0]
    assert [(p.num, p.blur) for p in parsed] == [(1, True), (2, True)]
    for html in [page(2), page(1) + page(3), page(1) + page(1, 301),
                 complete + "docManager.pageCount = 3;"]:
        with mock.patch.object(core, "_fetch_document_html", return_value=(html, "")), \
             mock.patch.object(core, "_fetch_page_body") as fetch, \
             pytest.raises(core.DownloadError):
            core.download_document("123", tmp_path)
        fetch.assert_not_called()
    assert not list(tmp_path.iterdir())


def test_profile_contention_releases_owned_directories(tmp_path, monkeypatch):
    shared = tmp_path / "shared"
    monkeypatch.setattr(renderer, "_shared_browser_profile", lambda: shared)
    with renderer.profile_lease() as first:
        assert first == shared
        with pytest.raises(RuntimeError), renderer.profile_lease() as second:
            assert second != shared and second.is_dir()
            raise RuntimeError("aborted print")
        assert not second.exists() and shared.is_dir()
    with renderer.profile_lease() as again:
        assert again == shared


def test_scheduler_ignores_late_item_callbacks(tmp_path):
    from scribd_dwlder import batch

    reports = []
    delayed = []

    def download(url, destination, **kwargs):
        delayed.append(kwargs["progress"])
        return _result(destination / "out.pdf")

    result = batch.schedule(download, ["123"], tmp_path, progress=lambda *args: reports.append(args))
    assert result.ok and reports[-1][2] == 100
    before = reports.copy()
    delayed[0](2, "late")
    assert reports == before


def test_combined_cancel_observes_one_and_signals_both():
    first, second = threading.Event(), threading.Event()
    view = batch._CombinedCancel(first, second)
    assert not view.is_set()
    second.set()
    assert view.is_set() and not first.is_set()
    view.set()
    assert first.is_set() and second.is_set()


def test_render_split_retains_debug_files_and_charges_both_attempts(tmp_path):
    budget = network._ByteBudget(100_000, "doc.temp_budget")

    def print_batch(html, destination, *_args, **_kwargs):
        destination.write_bytes(b"0" * 600)
        return 0, ""

    with (
        mock.patch.object(renderer, "_run_browser_print", side_effect=print_batch) as printer,
        mock.patch.object(pdf, "_pdf_page_count", side_effect=[1, 1, 0]),
        pytest.raises(core.DownloadError),
    ):
        renderer._render_group(
            [_page(1), _page(2)], "split", tmp_path, "browser", tmp_path / "profile",
            threading.Event(), core.DownloadOptions(keep_temp=True), budget,
        )
    assert printer.call_count == 3
    assert len(list(tmp_path.glob("*.pdf"))) == 3
    assert budget.used == sum(path.stat().st_size for path in tmp_path.iterdir())


def test_publication_link_failure_preserves_owned_and_existing_data(tmp_path):
    part, target = tmp_path / "owned.part", tmp_path / "existing.pdf"
    part.write_bytes(b"new")
    target.write_bytes(b"old")
    with (
        mock.patch.object(filesystem.os, "link", side_effect=OSError("no links")),
        mock.patch.object(filesystem.os, "rename", side_effect=FileExistsError),
    ):
        if filesystem.os.name == "nt":
            assert not filesystem._publish_download_no_replace(part, target)
        else:
            with pytest.raises(OSError, match="no links"):
                filesystem._publish_download_no_replace(part, target)
    assert part.read_bytes() == b"new" and target.read_bytes() == b"old"


def test_transport_failure_after_cancellation_resets_pending_request():
    cancel = threading.Event()

    def abort(*args, **kwargs):
        cancel.set()
        raise OSError("interrupted")

    with mock.patch.object(network, "_http") as session, pytest.raises(core.CancelledError):
        session.return_value.get.side_effect = abort
        network._http_get("https://www.scribd.com/123", cancel, timeout=10)
    assert network._thread_local.pending is None
