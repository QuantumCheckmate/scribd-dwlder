from __future__ import annotations

import threading
import unittest
from unittest import mock

from scribd_dwlder import core


class CoreAssetSecurityTests(unittest.TestCase):
    def test_initial_unsafe_url_is_rejected_before_http(self) -> None:
        session = mock.Mock()
        with mock.patch.object(core, "_http", return_value=session):
            with self.assertRaises(core.DownloadError):
                core._http_get(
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
        with mock.patch.object(core, "_http", return_value=session):
            with self.assertRaises(core.DownloadError):
                core._http_get(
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
        with mock.patch.object(core, "_http", return_value=session):
            result = core._http_get(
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
            core.parse_document_html(source)

    def test_document_parser_filters_unexpected_font_hosts(self) -> None:
        source = (
            'docManager.assetPrefix="assets";'
            'fontAggregatorHosts=["https://evil.test",'
            '"https://html.scribdassets.com"];'
        )
        *_, hosts, _title = core.parse_document_html(source)
        self.assertEqual(hosts, ["https://html.scribdassets.com"])

    def test_unresolved_images_cannot_remain_remote_or_relative(self) -> None:
        body = (
            '<img src="https://html.scribd.com/missing.jpg">'
            '<img src="../../secret.txt">'
            '<img src="data:image/png;base64,iVBORw0KGgo=">'
        )
        rewritten = core.rewrite_images(body, {})
        self.assertIn('src=""', rewritten)
        self.assertNotIn("missing.jpg", rewritten)
        self.assertNotIn("secret.txt", rewritten)
        self.assertIn("data:image/png", rewritten)

    def test_batch_html_has_offline_csp(self) -> None:
        page = core.Page(1, 100, 200, 100, 200, None, body_html="<span>Text</span>")
        rendered = core._build_batch_html([page], 100, 200)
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
        rules = core._build_font_rules({"1"}, fonts)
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
                self.assertIsNone(core.decode_jsonp(source))

    def test_empty_sanitized_page_is_rejected(self) -> None:
        for source in ("", "<script>alert(1)</script>", "<div>&nbsp;</div>"):
            with self.subTest(source=source):
                with self.assertRaises(core.DownloadError):
                    core._prepare_page_body(source, self.page())

    def test_text_and_real_images_are_valid_page_content(self) -> None:
        for source in (
            '<div class="newpage"><span>Text</span></div>',
            '<div class="newpage"><img src="https://html.scribd.com/a.jpg"></div>',
            '<div class="newpage"><img src="data:image/png;base64,iVBORw0KGgo="></div>',
        ):
            with self.subTest(source=source):
                page = self.page()
                core._prepare_page_body(source, page)
                self.assertTrue(page.body_html)

    def test_full_html_error_document_is_not_accepted_as_page_body(self) -> None:
        response = mock.Mock()
        response.status_code = 200
        response.content = b"<html><body>Access denied</body></html>"
        response.iter_content.return_value = iter([response.content])
        with mock.patch.object(core, "_http_get", return_value=response):
            with self.assertRaises(core.DownloadError):
                core._fetch_page_body(self.page(), threading.Event(), 1, 1)


if __name__ == "__main__":
    unittest.main()
