from __future__ import annotations

import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

import requests

from scribd_dwlder import assets, core, network


class StreamResponse:
    status_code = 200
    headers: dict[str, str] = {}
    url = "https://html.scribd.com/page/1"

    def __init__(self, chunks):
        self._chunks = chunks
        self.closed = False

    def iter_content(self, chunk_size):
        for chunk in self._chunks:
            yield chunk

    def close(self):
        self.closed = True


class BlockingResponse(StreamResponse):
    def __init__(self):
        super().__init__([])
        self.close_event = threading.Event()
        self.started = threading.Event()

    def iter_content(self, chunk_size):
        self.started.set()
        if not self.close_event.wait(timeout=5):
            raise AssertionError("watchdog did not close the blocked response")
        raise requests.ConnectionError("response closed")

    def close(self):
        self.closed = True
        self.close_event.set()


class ResponseLimitTests(unittest.TestCase):
    def test_streamed_response_is_read_and_closed(self) -> None:
        response = StreamResponse([b"abc", b"def"])

        data = network._read_response_bytes(response, threading.Event(), 10)

        self.assertEqual(data, b"abcdef")
        self.assertTrue(response.closed)

    def test_oversized_response_is_rejected_and_closed(self) -> None:
        response = StreamResponse([b"123456", b"789012"])

        with self.assertRaises(core.DownloadError):
            network._read_response_bytes(response, threading.Event(), 10)

        self.assertTrue(response.closed)

    def test_cancellation_is_observed_between_chunks(self) -> None:
        cancel = threading.Event()

        def chunks():
            yield b"first"
            cancel.set()
            yield b"second"

        response = StreamResponse(chunks())
        with self.assertRaises(core.CancelledError):
            network._read_response_bytes(response, cancel, 100)
        self.assertTrue(response.closed)

    def test_cancellation_interrupts_a_blocked_read(self) -> None:
        response = BlockingResponse()
        cancel = threading.Event()
        cancel.set()
        started = time.monotonic()
        with self.assertRaises(core.CancelledError):
            network._read_response_bytes(response, cancel, 100)
        self.assertLess(time.monotonic() - started, 2)
        self.assertTrue(response.closed)

    def test_deadline_interrupts_a_blocked_read(self) -> None:
        response = BlockingResponse()
        response._scribd_deadline = time.monotonic() + 0.05
        started = time.monotonic()
        with self.assertRaises(requests.Timeout):
            network._read_response_bytes(response, threading.Event(), 100)
        self.assertLess(time.monotonic() - started, 2)
        self.assertTrue(response.closed)

    def test_total_response_deadline_is_enforced(self) -> None:
        response = StreamResponse([b"late"])
        response._scribd_deadline = time.monotonic() - 1

        with self.assertRaises(requests.Timeout):
            network._read_response_bytes(response, threading.Event(), 100)
        self.assertTrue(response.closed)

    def test_http_requests_are_streamed_with_deadline(self) -> None:
        response = StreamResponse([b"ok"])
        session = mock.Mock()
        session.get.return_value = response

        with mock.patch.object(network, "_http", return_value=session):
            returned = network._http_get(
                "https://html.scribd.com/start",
                threading.Event(),
                timeout=5,
            )

        self.assertIs(returned, response)
        self.assertTrue(session.get.call_args.kwargs["stream"])
        self.assertIsNotNone(response._scribd_deadline)

    def test_shared_document_budget_is_charged_while_streaming(self) -> None:
        response = StreamResponse([b"123456", b"789012"])
        budget = network._ByteBudget(10, "doc.response_budget")
        with self.assertRaises(core.DownloadError):
            network._read_response_bytes(response, threading.Event(), 100, budget=budget)
        self.assertEqual(budget.used, 6)
        self.assertTrue(response.closed)

    def test_font_group_uses_shared_budget_before_returning_css(self) -> None:
        response = StreamResponse(
            [b"@font-face{font-family:x;src:url(data:font/ttf;base64,AA==);}"]
        )
        response.status_code = 200
        budget = network._ByteBudget(5, "doc.response_budget")
        with mock.patch.object(network, "_http_get", return_value=response):
            with self.assertRaises(core.DownloadError):
                assets._fetch_font_group(
                    ["f1"],
                    "assets",
                    "https://html.scribdassets.com",
                    threading.Event(),
                    lambda _message: None,
                    retries=1,
                    timeout=1,
                    budget=budget,
                )
        self.assertEqual(budget.used, 0)

    def test_page_fetch_rejects_oversized_body(self) -> None:
        page = core.Page(
            num=1,
            width=100,
            height=200,
            orig_width=100,
            orig_height=200,
            content_url="https://www.scribd.com/page/1",
        )
        response = StreamResponse([b"x" * 20])
        with mock.patch.object(network, "_http_get", return_value=response):
            with self.assertRaises(core.DownloadError):
                core._fetch_page_body(
                    page, threading.Event(), retries=1, timeout=1, max_bytes=10
                )
        self.assertTrue(response.closed)

    def test_oversized_response_is_not_retried(self) -> None:
        page = core.Page(
            num=1,
            width=100,
            height=200,
            orig_width=100,
            orig_height=200,
            content_url="https://www.scribd.com/page/1",
        )
        first = StreamResponse([b"x" * 20])
        second = StreamResponse([b"unused"])
        with mock.patch.object(network, "_http_get", side_effect=[first, second]) as get:
            with self.assertRaises(core.DownloadError):
                core._fetch_page_body(
                    page, threading.Event(), retries=3, timeout=1, max_bytes=10
                )
        get.assert_called_once()
        self.assertTrue(first.closed)
        self.assertFalse(second.closed)

    def test_unsafe_asset_failure_is_not_retried(self) -> None:
        page = core.Page(
            num=1,
            width=100,
            height=200,
            orig_width=100,
            orig_height=200,
            content_url="https://www.scribd.com/page/1",
        )
        with mock.patch.object(
            network, "_http_get", side_effect=core.DownloadError("unsafe")
        ) as get:
            with self.assertRaises(core.DownloadError):
                core._fetch_page_body(
                    page, threading.Event(), retries=3, timeout=1
                )
        get.assert_called_once()

    def test_real_redirect_does_not_wait_for_its_response_body(self) -> None:
        received_final_request = threading.Event()

        class RedirectHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/initial":
                    self.send_response(302)
                    self.send_header("Location", "/final")
                    self.send_header("Content-Length", "1000000")
                    self.end_headers()
                    received_final_request.wait(4)
                else:
                    received_final_request.set()
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"ok")

            def log_message(self, *_args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), RedirectHandler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                cancel = threading.Event()
                with mock.patch.object(network, "_require_safe_asset_url"):
                    response = network._http_get(
                        f"http://127.0.0.1:{server.server_port}/initial", cancel, timeout=3
                    )
                self.assertEqual(network._read_response_bytes(response, cancel, 10), b"ok")
                self.assertTrue(received_final_request.is_set())
            finally:
                received_final_request.set()
                server.shutdown()
                thread.join(timeout=2)

    def test_real_stalled_socket_observes_deadline_and_cancellation(self) -> None:
        class StalledHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", "1000000")
                self.end_headers()
                self.wfile.write(b"first")
                self.wfile.flush()
                time.sleep(3)

            def log_message(self, *_args):
                pass

        for mode in ("deadline", "cancel"):
            with self.subTest(mode=mode):
                server = ThreadingHTTPServer(("127.0.0.1", 0), StalledHandler)
                server.daemon_threads = True
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                cancel = threading.Event()
                timeout = 0.2 if mode == "deadline" else 10
                started = time.monotonic()
                try:
                    with mock.patch.object(network, "_require_safe_asset_url"):
                        response = network._http_get(
                            f"http://127.0.0.1:{server.server_port}/",
                            cancel,
                            timeout=timeout,
                        )
                    if mode == "cancel":
                        threading.Timer(0.1, cancel.set).start()
                        expected = core.CancelledError
                    else:
                        expected = requests.Timeout
                    with self.assertRaises(expected):
                        network._read_response_bytes(response, cancel, 1000)
                    self.assertLess(time.monotonic() - started, 2.0)
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(timeout=2)

    def test_interim_socket_read_timeout_resumes_valid_response(self) -> None:
        class DrippedHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", "11")
                self.end_headers()
                self.wfile.write(b"first")
                self.wfile.flush()
                time.sleep(1.2)
                self.wfile.write(b"second")
                self.wfile.flush()

            def log_message(self, *_args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), DrippedHandler)
        server.daemon_threads = True
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with mock.patch.object(network, "_require_safe_asset_url"):
                response = network._http_get(
                    f"http://127.0.0.1:{server.server_port}/",
                    threading.Event(),
                    timeout=5,
                )
            data = network._read_response_bytes(response, threading.Event(), 1000)
            self.assertEqual(data, b"firstsecond")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_complete_responses_reuse_one_connection_and_truncation_fails(self) -> None:
        clients = []

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self):
                clients.append(self.client_address)
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                if self.path == "/partial":
                    self.wfile.write(b"x")
                    self.close_connection = True
                else:
                    self.wfile.write(b"ok")

            def log_message(self, *_args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                cancel = threading.Event()
                url = f"http://127.0.0.1:{server.server_port}"
                with mock.patch.object(network, "_require_safe_asset_url"):
                    for _ in range(2):
                        response = network._http_get(url, cancel, timeout=5)
                        self.assertEqual(network._read_response_bytes(response, cancel, 4), b"ok")
                    self.assertEqual(clients[0], clients[1])
                    response = network._http_get(url + "/partial", cancel, timeout=5)
                    with self.assertRaises(requests.ConnectionError):
                        network._read_response_bytes(response, cancel, 4)
            finally:
                server.shutdown()
                thread.join(timeout=2)

    def test_real_gzip_response_is_decoded_before_it_is_budgeted(self) -> None:
        import gzip

        body = b"callback([\"<p>Formula</p>\"]);" * 100
        compressed = gzip.compress(body)

        class GzipHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Content-Length", str(len(compressed)))
                self.end_headers()
                self.wfile.write(compressed)

            def log_message(self, *_args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), GzipHandler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                cancel = threading.Event()
                url = f"http://127.0.0.1:{server.server_port}/"
                with mock.patch.object(network, "_require_safe_asset_url"):
                    response = network._http_get(url, cancel, timeout=5)
                    self.assertEqual(network._read_response_bytes(response, cancel, len(body)), body)
                    response = network._http_get(url, cancel, timeout=5)
                    with self.assertRaises(core.DownloadError):
                        network._read_response_bytes(response, cancel, len(body) - 1)
            finally:
                server.shutdown()
                thread.join(timeout=2)

    def test_invalid_limit_is_rejected(self) -> None:
        response = StreamResponse([])
        with self.assertRaises(ValueError):
            network._read_response_bytes(response, threading.Event(), 0)
        self.assertTrue(response.closed)


if __name__ == "__main__":
    unittest.main()


def test_header_wait_is_distinct_from_body_polling():
    import pytest
    started = threading.Event()
    release = threading.Event()

    class SlowHeaders(BaseHTTPRequestHandler):
        def do_GET(self):
            started.set()
            if self.path == "/ok":
                time.sleep(1.25)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok")
            else:
                release.wait(6)

        def log_message(self, *_args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), SlowHeaders) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{server.server_port}"
            cancel = threading.Event()
            with mock.patch.object(network, "_require_safe_asset_url"):
                response = network._http_get(base + "/ok", cancel, timeout=5)
                assert network._read_response_bytes(response, cancel, 4) == b"ok"
                with pytest.raises(requests.Timeout):
                    network._http_get(base + "/stall", cancel, timeout=0.3)
                started.clear()
                def interrupt():
                    started.wait(1)
                    cancel.set()
                interrupter = threading.Thread(target=interrupt)
                interrupter.start()
                before = time.monotonic()
                with pytest.raises(core.CancelledError):
                    network._http_get(base + "/cancel", cancel, timeout=5)
                interrupter.join()
                assert time.monotonic() - before < 2
        finally:
            release.set()
            server.shutdown()
            thread.join()
