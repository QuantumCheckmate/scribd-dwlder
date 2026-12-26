"""Real local Chromium rendering tests with no external network access."""

from __future__ import annotations

import os
import tempfile
import threading
import unittest
from pathlib import Path

import pymupdf
from PIL import Image

from scribd_dwlder import core


class BrowserIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.browser = core.find_browser()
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
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "fonts.css").write_text("", encoding="utf-8")
            page = self._page(
                '<div class="newpage" style="width:400px;height:300px">'
                '<span style="font-size:24px">Offline browser integration</span></div>'
            )
            rendered = core._render_group(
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

    def test_real_browser_cannot_embed_local_css_image(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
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
            rendered = core._render_group(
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
