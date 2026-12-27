from concurrent.futures import ThreadPoolExecutor
from threading import get_ident

import pytest

from scribd_dwlder.pdfworker import pdf_worker


def test_concurrent_callers_share_one_worker_and_can_call_nested_operations():
    @pdf_worker
    def nested():
        return get_ident()

    @pdf_worker
    def operation():
        assert nested() == get_ident()
        return get_ident()

    def call():
        return get_ident(), operation()

    with ThreadPoolExecutor(max_workers=4) as callers:
        pairs = list(callers.map(lambda _: call(), range(16)))
    assert len({worker for _, worker in pairs}) == 1
    assert all(caller != worker for caller, worker in pairs)


def test_pdf_worker_propagates_exceptions_without_poisoning_future_work():
    @pdf_worker
    def operation(fail):
        if fail:
            raise ValueError("PDF error")
        return 42

    with pytest.raises(ValueError, match="PDF error"):
        operation(True)
    assert operation(False) == 42


def test_interrupted_wait_joins_real_save_before_cleanup(tmp_path, monkeypatch):
    import threading
    from concurrent.futures import Future

    import pymupdf

    path = tmp_path / "working.part"
    started = threading.Event()
    release = threading.Event()
    closed = threading.Event()
    original = Future.result

    @pdf_worker
    def save():
        with pymupdf.open() as doc:
            doc.new_page()
            started.set()
            assert release.wait(5)
            doc.save(path)
        closed.set()

    def interrupt_once(self, *args, **kwargs):
        if not release.is_set():
            assert started.wait(5)
            release.set()
            raise KeyboardInterrupt
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Future, "result", interrupt_once)
    with pytest.raises(KeyboardInterrupt):
        save()
    assert closed.is_set()
    path.unlink()
    assert pdf_worker(lambda: 42)() == 42
    assert not path.exists()
