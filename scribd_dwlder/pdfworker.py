"""Run the application's PyMuPDF work on one dedicated thread."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from functools import wraps
from threading import Event, local
from typing import ParamSpec, TypeVar

from .models import CancelledError

_P = ParamSpec("_P")
_T = TypeVar("_T")
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="scribd-pdf")
_state = local()


def check_pdf_cancel() -> None:
    interrupted = getattr(_state, "interrupted", None)
    if interrupted is not None and interrupted.is_set():
        raise CancelledError()


def pdf_worker(function: Callable[_P, _T]) -> Callable[_P, _T]:
    """Keep native PDF operations on one thread while callers wait for results."""
    @wraps(function)
    def run(*args: _P.args, **kwargs: _P.kwargs) -> _T:
        if getattr(_state, "active", False):
            return function(*args, **kwargs)

        interrupted = Event()

        def invoke() -> _T:
            _state.interrupted = interrupted
            _state.active = True
            try:
                return function(*args, **kwargs)
            finally:
                _state.active = False
                del _state.interrupted

        future = _worker.submit(invoke)
        try:
            # Periodically return to Python so Windows can deliver Ctrl+C.
            while not future.done():
                try:
                    return future.result(timeout=0.1)
                except FutureTimeout:
                    continue
            return future.result()
        except KeyboardInterrupt:
            interrupted.set()
            future.cancel()
            # Never unwind the caller's workspace while native work owns it.
            while not future.done():
                try:
                    future.result(timeout=0.1)
                except (KeyboardInterrupt, Exception):
                    continue
            raise

    return run
