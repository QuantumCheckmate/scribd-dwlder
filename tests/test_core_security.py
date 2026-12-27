from __future__ import annotations

import tempfile
import threading
import unittest
from unittest import mock

from scribd_dwlder import assets, core, network, parsing, renderer


class CoreAssetSecurityTests(unittest.TestCase):
    def test_initial_unsafe_url_is_rejected_before_http(self) -> None:
        session = mock.Mock()
        with mock.patch.object(network, "_http", return_value=session):
            with self.assertRaises(core.DownloadError):
                network._http_get(
                    "https://127.0.0.1/private",
                    threading.Event(),
                    timeout=1,
                )
        session.get.assert_not_called()

    def test_redirect_to_unexpected_host_is_not_followed(self) -> None:
        response = mock.Mock()
        response.status_code = 302
        response.headers = {"location": "https://127.0.0.1/private"}
        session = mock.Mock()
        session.get.return_value = response
        with mock.patch.object(network, "_http", return_value=session):
            with self.assertRaises(core.DownloadError):
                network._http_get(
                    "https://html.scribd.com/start",
                    threading.Event(),
                    timeout=1,
                )

        session.get.assert_called_once()
        response.close.assert_called_once()

    def test_safe_redirect_is_followed_without_library_redirects(self) -> None:
        redirect = mock.Mock()
        redirect.status_code = 302
        redirect.headers = {"location": "/next"}
        final = mock.Mock()
        final.status_code = 200
        final.headers = {}
        session = mock.Mock()
        session.get.side_effect = [redirect, final]
        with mock.patch.object(network, "_http", return_value=session):
            result = network._http_get(
                "https://html.scribd.com/start",
                threading.Event(),
                timeout=1,
            )

        self.assertIs(result, final)
        self.assertEqual(session.get.call_count, 2)
        self.assertEqual(
            session.get.call_args_list[1].args[0],
            "https://html.scribd.com/next",
        )
        for call in session.get.call_args_list:
            self.assertFalse(call.kwargs["allow_redirects"])

    def test_document_parser_rejects_unexpected_content_host(self) -> None:
        source = (
            'docManager.addPage({pageNum:1,contentUrl:"https://evil.test/page",'
            'origWidth:100,origHeight:200,fonts:[],blur:false});'
        )
        with self.assertRaises(core.DownloadError):
            parsing.parse_document_html(source)

    def test_document_parser_filters_unexpected_font_hosts(self) -> None:
        source = (
            'docManager.assetPrefix="assets";'
            'fontAggregatorHosts=["https://evil.test",'
            '"https://html.scribdassets.com"];'
        )
        *_, hosts, _title = parsing.parse_document_html(source)
        self.assertEqual(hosts, ["https://html.scribdassets.com"])

    def test_pathological_numeric_metadata_falls_back_safely(self) -> None:
        huge = "9" * 400
        source = (
            "docManager.addPage({pageNum:1,"
            'contentUrl:"https://www.scribd.com/page/1",'
            f"origWidth:{huge},origHeight:1200,fonts:[{huge}]}});"
            f"docManager.addPage({{pageNum:{huge},origWidth:100,origHeight:200}});"
        )
        pages, _fonts, _prefix, _hosts, _title = parsing.parse_document_html(source)
        self.assertEqual(len(pages), 1)
        self.assertEqual((pages[0].width, pages[0].height), (0, 1200))
        self.assertEqual(pages[0].font_ids, [])

        page = pages[0]
        parsing._prepare_page_body(
            f'<div class="newpage" style="width:{huge}px;height:1200px">'
            "<span>Text</span></div>",
            page,
        )
        self.assertEqual(page.height, 1200)
        self.assertGreater(page.width, 0)
        self.assertLessEqual(page.width, parsing._MAX_PAGE_DIMENSION)

    def test_avif_is_not_negotiated_or_mislabeled_as_jpeg(self) -> None:
        avif = b"\x00\x00\x00\x18ftypavif" + b"\0" * 80
        response = mock.Mock(status_code=200, headers={"content-type": "image/avif"})
        response._scribd_deadline = None
        response.iter_content.return_value = iter([avif])
        with (
            tempfile.TemporaryDirectory() as temp_dir,
            mock.patch.object(network, "_http_get", return_value=response) as get,
        ):
            with self.assertRaisesRegex(core.DownloadError, "AVIF"):
                assets.download_image(
                    "https://html.scribd.com/image.jpg",
                    core.Path(temp_dir),
                    threading.Event(),
                    retries=1,
                )
        self.assertNotIn("avif", get.call_args.kwargs["headers"]["Accept"].lower())
        response.close.assert_called()

    def test_unresolved_images_cannot_remain_remote_or_relative(self) -> None:
        body = (
            '<img src="https://html.scribd.com/missing.jpg">'
            '<img src="../../secret.txt">'
            '<img src="data:image/png;base64,iVBORw0KGgo=">'
        )
        rewritten = assets.rewrite_images(body, {})
        self.assertIn('src=""', rewritten)
        self.assertNotIn("missing.jpg", rewritten)
        self.assertNotIn("secret.txt", rewritten)
        self.assertIn("data:image/png", rewritten)

    def test_batch_html_has_offline_csp(self) -> None:
        page = core.Page(1, 100, 200, 100, 200, None, body_html="<span>Text</span>")
        rendered = renderer._build_batch_html([page], 100, 200)
        self.assertIn("Content-Security-Policy", rendered)
        self.assertIn("default-src 'none'", rendered)
        self.assertIn("script-src 'none'", rendered)
        self.assertIn("connect-src 'none'", rendered)

    def test_font_rule_values_cannot_inject_css(self) -> None:
        fonts = {
            "1": core.FontDef(
                id="1",
                short="f",
                family="ff1;body{display:none}",
                fallback="Arial;color:red;behavior:url(x)",
                weight="normal;color:red",
                style="italic;background:url(x)",
            )
        }
        rules = assets._build_font_rules({"1"}, fonts)
        self.assertNotIn("display:none", rules)
        self.assertNotIn("behavior", rules)
        self.assertNotIn("background", rules)
        self.assertIn("font-weight: normal", rules)
        self.assertIn("font-style: normal", rules)


class CorePageValidationTests(unittest.TestCase):
    def page(self, content_url="https://www.scribd.com/page/1") -> core.Page:
        return core.Page(1, 100, 200, 100, 200, content_url)

    def test_missing_content_url_fails_loudly(self) -> None:
        with self.assertRaises(core.DownloadError):
            core._fetch_page_body(self.page(None), threading.Event(), 1, 1)

    def test_empty_jsonp_values_are_rejected(self) -> None:
        for source in ("callback([]);", 'callback("");', 'callback([" "]);'):
            with self.subTest(source=source):
                self.assertIsNone(parsing.decode_jsonp(source))

    def test_empty_sanitized_page_is_rejected(self) -> None:
        for source in ("", "<script>alert(1)</script>", "<div>&nbsp;</div>"):
            with self.subTest(source=source):
                with self.assertRaises(core.DownloadError):
                    parsing._prepare_page_body(source, self.page())

    def test_text_and_real_images_are_valid_page_content(self) -> None:
        for source in (
            '<div class="newpage"><span>Text</span></div>',
            '<div class="newpage"><img src="https://html.scribd.com/a.jpg"></div>',
            '<div class="newpage"><img src="data:image/png;base64,iVBORw0KGgo="></div>',
        ):
            with self.subTest(source=source):
                page = self.page()
                parsing._prepare_page_body(source, page)
                self.assertTrue(page.body_html)

    def test_full_html_error_document_is_not_accepted_as_page_body(self) -> None:
        response = mock.Mock()
        response.status_code = 200
        response.content = b"<html><body>Access denied</body></html>"
        response.iter_content.return_value = iter([response.content])
        with mock.patch.object(network, "_http_get", return_value=response):
            with self.assertRaises(core.DownloadError):
                core._fetch_page_body(self.page(), threading.Event(), 1, 1)


if __name__ == "__main__":
    unittest.main()
