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
