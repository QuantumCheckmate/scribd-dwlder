"""Run the application's PyMuPDF work on one dedicated thread."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from functools import wraps
from threading import local
from typing import Callable, ParamSpec, TypeVar

_P = ParamSpec("_P")
_T = TypeVar("_T")
_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="scribd-pdf")
_state = local()


def pdf_worker(function: Callable[_P, _T]) -> Callable[_P, _T]:
    """Keep native PDF operations on one thread while callers wait for results."""
    @wraps(function)
    def run(*args: _P.args, **kwargs: _P.kwargs) -> _T:
        if getattr(_state, "active", False):
            return function(*args, **kwargs)

        def invoke() -> _T:
            _state.active = True
            try:
                return function(*args, **kwargs)
            finally:
                _state.active = False

        return _worker.submit(invoke).result()

    return run
