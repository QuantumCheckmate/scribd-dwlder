"""Real local Chromium rendering tests with no external network access."""

from __future__ import annotations

import gzip
import json
import os
import tempfile
import threading
import time
import unittest
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import pymupdf
from PIL import Image

from scribd_dwlder import core, network, renderer

# Original single-glyph TTF. U+0058 is a solid triangle on a 1000-unit grid.
_FONT = (
    "AAEAAAAKAIAAAwAgT1MvMkFPQfQAAAEoAAAAYGNtYXAADACrAAABkAAAADRnbHlmGK0tqwAAAcwAAAAYaGVhZDAc"
    "X/IAAACsAAAANmhoZWEFegHEAAAA5AAAACRobXR4AooAMgAAAYgAAAAGbG9jYQAMAAAAAAHEAAAABm1heHAABAAF"
    "AAABCAAAACBuYW1lDR1qjAAAAeQAAACQcG9zdNrbzuIAAAJ0AAAALwABAAAAAQAAsTSFMF8PPPUAAwPoAAAAAOdX"
    "DisAAAAA51cOKwAyAAACJgK8AAAAAwACAAAAAAAAAAEAAAMg/zgAAAJYADIAMgImAAEAAAAAAAAAAAAAAAAAAAAB"
    "AAEAAAACAAMAAQAAAAAAAgAAAAAAAAAAAAAAAAAAAAAAAwJYAZAABQAEAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAAABAAAAAAAAAAAAAAAAPz8/PwAAAFgAWAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAgAAACWAAy"
    "ADIAAAAAAAIAAAADAAAAFAADAAEAAAAUAAQAIAAAAAQABAABAAAAWP//AAAAWP///6kAAQAAAAAAAAAAAAwAAAAB"
    "ADIAAAImArwAAgAAMxMTMvr6Arz9RAAAAAYATgABAAAAAAABAA8AAAABAAAAAAACAAcADwABAAAAAAAGAA8AAAAD"
    "AAEECQABAB4AFgADAAEECQACAA4ANAADAAEECQAGAB4AFk9mZmxpbmVUcmlhbmdsZVJlZ3VsYXIATwBmAGYAbABp"
    "AG4AZQBUAHIAaQBhAG4AZwBsAGUAUgBlAGcAdQBsAGEAcgACAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
    "AAIAAAECCHRyaWFuZ2xlAA=="
)


@contextmanager
def browser_workspace():
    profiles = Path(".test-profiles").resolve()
    profiles.mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(dir=profiles))
    try:
        yield root
    finally:
        for _ in range(12):
            core.rmtree_force(root)
            if not root.exists():
                break
            time.sleep(0.25)
        else:
            raise AssertionError(f"Browser profile still in use at {root}")


class BrowserIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.browser = renderer.find_browser()
        if not self.browser:
            if os.environ.get("SCRIBD_REQUIRED_BROWSER") == "1":
                self.fail("A Chromium browser is required for release rendering tests.")
            self.skipTest("No local Chromium browser is installed")

    def _page(self, body: str, number: int = 1) -> core.Page:
        page = core.Page(
            num=number,
            width=400,
            height=300,
            orig_width=400,
            orig_height=300,
            content_url=None,
        )
        page.body_html = core.sanitize_page_html(body)
        return page

    def test_real_browser_renders_text_to_pdf(self) -> None:
        with browser_workspace() as root:
            (root / "fonts.css").write_text("", encoding="utf-8")
            page = self._page(
                '<div class="newpage" style="width:400px;height:300px">'
                '<span style="font-size:24px">Offline browser integration</span></div>'
            )
            rendered = renderer._render_group(
                [page],
                "integration",
                root,
                self.browser,
                root / "profile",
                threading.Event(),
                core.DownloadOptions(render_timeout=60),
            )
            pdf_path, index = rendered[1]
            with pymupdf.open(pdf_path) as document:
                self.assertEqual(document.page_count, 1)
                self.assertIn("Offline browser integration", document[index].get_text())

    def test_local_render_check_uses_disposable_profile(self) -> None:
        with browser_workspace() as root:
            observed = []
            original = renderer.tempfile.mkdtemp

            def create(*, prefix):
                path = original(prefix=prefix, dir=root)
                observed.append(Path(path))
                return path

            with mock.patch.object(renderer.tempfile, "mkdtemp", side_effect=create):
                renderer.check_local_render(self.browser)
            self.assertEqual(len(observed), 1)
            self.assertFalse(observed[0].exists())

    def test_mixed_document_pipeline_with_real_browser_and_compressed_pages(self) -> None:
        with browser_workspace() as root:
            image = root / "scan.jpg"
            Image.new("RGB", (400, 300), "blue").save(image)
            page = '<img width="400" height="300" src="https://www.scribd.com/scan.jpg">'
            bodies = [page, '<div class="newpage" style="border-width:2px;width:400px;'
                      'line-height:8px;height:300px">' + page +
                      '<p style="position:absolute;top:5px">Math caption</p></div>']

            bodies.append('<div class="newpage" style="width:320px;height:240px">Last marker<span class="ff1">X</span></div>')

            class Handler(BaseHTTPRequestHandler):
                def do_GET(self):
                    if self.path == "/scan.jpg":
                        data = image.read_bytes()
                    elif self.path.endswith("/ttfs.css"):
                        data = ("@font-face{font-family:ff1;src:url(data:font/ttf;base64,"
                                + _FONT + ")}").encode()
                    else:
                        body = bodies[int(self.path[1:]) - 1]
                        data = f"window.page_callback({json.dumps([body])});".encode()
                    data = gzip.compress(data)
                    self.send_response(200)
                    self.send_header("Content-Encoding", "gzip")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)

                def log_message(self, *_args):
                    pass

            metadata = ''.join(
                f'docManager.addPage({{pageNum:{number}, origWidth:400, origHeight:300, '
                f'contentUrl:"https://www.scribd.com/{number}"}});'
                for number in (1, 2, 3)
            )
            metadata += ('docManager.assetPrefix="offline";'
                         'fontAggregatorHosts=["https://www.scribd.com"];'
                         'docManager.addFont(1,"f","ff1","Arial","normal","normal");')
            original = network._http_get
            print_pdf = renderer._run_browser_print

            def isolated_print(html, pdf, browser, profile, *args, **kwargs):
                # Use a fresh Edge cache for each pass. Reopening a cache in
                # AppContainer can leave files inaccessible to the test user.
                return print_pdf(html, pdf, browser, Path(tempfile.mkdtemp(dir=profile)), *args, **kwargs)

            existing = root / "scribd-document-123.pdf"
            existing.write_bytes(b"previous output")
            with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
                def local_get(url, *args, **kwargs):
                    endpoint = f"http://127.0.0.1:{server.server_port}"
                    return original(url.replace("https://www.scribd.com", endpoint), *args, **kwargs)

                worker = threading.Thread(target=server.serve_forever, daemon=True)
                worker.start()
                try:
                    with (
                        mock.patch.object(core, "_fetch_document_html", return_value=(metadata, "")),
                        mock.patch.object(renderer, "_shared_browser_profile", return_value=root / "profile"),
                        mock.patch.object(network, "_http_get", side_effect=local_get),
                        mock.patch.object(renderer, "_run_browser_print", side_effect=isolated_print),
                        mock.patch.object(network, "_require_safe_asset_url"),
                    ):
                        for batch_size in (1, 40):
                            options = core.DownloadOptions(retries=1, batch_size=batch_size)
                            result = core.download_document("123", root, options)
                            with pymupdf.open(result.path) as pdf:
                                self.assertEqual(pdf.page_count, 3)
                                self.assertEqual(pdf.metadata["title"], result.title)
                                self.assertIn("OfflineTriangle", str(pdf[2].get_fonts()))
                                self.assertIn("Last marker", pdf[2].get_text())
                                self.assertAlmostEqual(pdf[2].rect.width, 240)
                                self.assertAlmostEqual(pdf[2].rect.height, 180)
                                pixel = pdf[1].get_pixmap().pixel(150, 150)
                                self.assertGreater(pixel[2], 220)
                                self.assertLess(pixel[0], 50)
                        with mock.patch.object(core, "_fetch_document_html", side_effect=[
                            (metadata + "docManager.pageCount=4;", ""),
                            (metadata[:metadata.index(";") + 1], ""),
                        ]):
                            summary = core.download_documents(["777", "778"], root,
                                                              core.DownloadOptions(max_parallel=1))
                            self.assertEqual(len(summary.failed), 1)
                            self.assertIn("4", summary.failed[0].error)
                            self.assertFalse((root / "scribd-document-777.pdf").exists())
                            with pymupdf.open(summary.succeeded[0].result.path) as scan:
                                self.assertEqual(scan.page_count, 1)
                                self.assertTrue(scan[0].get_images())
                        retained = root / "retained"
                        retained.mkdir()
                        with mock.patch.object(core.tempfile, "mkdtemp", return_value=str(retained)):
                            with self.assertRaises(KeyboardInterrupt):
                                def interrupt(percent, message):
                                    if percent >= 23:
                                        raise KeyboardInterrupt
                                core.download_document("779", root,
                                                       core.DownloadOptions(keep_temp=True), interrupt)
                        self.assertTrue(retained.exists())
                        self.assertFalse((root / "scribd-document-779.pdf").exists())
                        image.write_bytes(b"<html>unavailable</html>" * 10)
                        with self.assertRaises(core.DownloadError):
                            core.download_document("456", root, options)
                        self.assertFalse((root / "scribd-document-456.pdf").exists())
                        self.assertFalse(list(root.glob("*.part")))
                finally:
                    server.shutdown()
                    worker.join(timeout=2)
            self.assertEqual(existing.read_bytes(), b"previous output")
            self.assertEqual(result.path.name, "scribd-document-123 (3).pdf")
            self.assertEqual((result.page_count, result.image_pages, result.text_pages), (3, 1, 2))
            with pymupdf.open(result.path) as document:
                self.assertEqual(document[0].get_images()[0][2:4], (400, 300))
                self.assertEqual(document[0].get_text(), "")
                self.assertAlmostEqual(document[0].rect.width, 300)
                self.assertAlmostEqual(document[0].rect.height, 225)
                self.assertIn("Math caption", document[1].get_text())
                self.assertAlmostEqual(document[1].rect.width, document[0].rect.width, places=3)
                self.assertAlmostEqual(document[1].rect.height, document[0].rect.height, places=3)

    def test_real_browser_cannot_embed_local_css_image(self) -> None:
        with browser_workspace() as root:
            secret = root / "secret.png"
            Image.new("RGB", (32, 32), (255, 0, 0)).save(secret)
            (root / "fonts.css").write_text("", encoding="utf-8")
            body = (
                '<div class="newpage" style="width:400px;height:300px">'
                f'<li style="list-style:image-set(\'file:///{secret.as_posix()}\' 1x)">'
                "Visible marker</li></div>"
            )
            page = self._page(body)
            self.assertNotIn("image-set", page.body_html)
            rendered = renderer._render_group(
                [page],
                "canary",
                root,
                self.browser,
                root / "profile",
                threading.Event(),
                core.DownloadOptions(render_timeout=60),
            )
            pdf_path, index = rendered[1]
            with pymupdf.open(pdf_path) as document:
                self.assertIn("Visible marker", document[index].get_text())
                self.assertEqual(document[index].get_images(full=True), [])


if __name__ == "__main__":
    unittest.main()
