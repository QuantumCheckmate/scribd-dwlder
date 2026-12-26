from __future__ import annotations

import unittest

from scribd_dwlder.htmlsafe import (
    is_safe_scribd_url,
    sanitize_font_css,
    sanitize_page_html,
)


class HtmlSafetyTests(unittest.TestCase):
    def test_active_markup_and_all_event_handlers_are_removed(self) -> None:
        source = (
            '<div id="page1" onclick="run()"><script>alert(1)</script>'
            '<img src="https://html.scribd.com/a.jpg" onerror=alert(1)>'
            '<svg onload=alert(1)><circle></circle></svg>'
            '<iframe src="https://html.scribd.com/frame"></iframe>'
            '<meta http-equiv="refresh" content="0;url=https://evil.test">'
            '<span ONMOUSEOVER=evil()>safe text</span></div>'
        )

        cleaned = sanitize_page_html(source)

        self.assertIn('<div id="page1">', cleaned)
        self.assertIn('<img src="https://html.scribd.com/a.jpg">', cleaned)
        self.assertIn("safe text", cleaned)
        self.assertNotIn("script", cleaned.lower())
        self.assertNotIn("iframe", cleaned.lower())
        self.assertNotIn("svg", cleaned.lower())
        self.assertNotIn("meta", cleaned.lower())
        self.assertNotIn("onerror", cleaned.lower())
        self.assertNotIn("onclick", cleaned.lower())
        self.assertNotIn("onmouseover", cleaned.lower())

    def test_remote_css_and_dangerous_properties_are_removed(self) -> None:
        source = (
            '<div style="position:absolute;left:10px;background-color:#f0f0f0;'
            'background-image:url(https://evil.test/a);width:100px;'
            'behavior:url(x);top:20px">text</div>'
            '<style>@import "https://evil.test/x.css";</style>'
        )

        cleaned = sanitize_page_html(source)

        self.assertIn("position:absolute", cleaned)
        self.assertIn("left:10px", cleaned)
        self.assertIn("width:100px", cleaned)
        self.assertIn("top:20px", cleaned)
        self.assertIn("background-color:#f0f0f0", cleaned)
        self.assertNotIn("background-image", cleaned)
        self.assertNotIn("behavior", cleaned)
        self.assertNotIn("@import", cleaned)
        self.assertNotIn("evil.test", cleaned)

    def test_css_image_functions_cannot_load_local_or_remote_resources(self) -> None:
        resources = (
            "file:///C:/path/secret.png",
            "https://evil.test/secret.png",
            "//server/share/secret.png",
        )
        functions = ("image-set", "-webkit-image-set", "cross-fade", "image")
        for resource in resources:
            for function in functions:
                with self.subTest(resource=resource, function=function):
                    if function == "cross-fade":
                        value = f"{function}(#fff, '{resource}', 50%)"
                    else:
                        value = f"{function}('{resource}' 1x)"
                    cleaned = sanitize_page_html(
                        f'<li style="list-style:{value};color:red">Marker</li>'
                    )
                    self.assertIn("color:red", cleaned)
                    self.assertNotIn("list-style", cleaned)
                    self.assertNotIn(resource, cleaned)

        self.assertEqual(
            sanitize_page_html(
                '<ul style="list-style:none inside"><li>Safe</li></ul>'
            ),
            '<ul style="list-style:none inside"><li>Safe</li></ul>',
        )

    def test_navigation_and_embedded_active_content_are_not_retained(self) -> None:
        source = (
            '<a href="javascript:alert(1)">link text</a>'
            '<object data="file:///etc/passwd"></object>'
            '<form action="https://evil.test"><input value="secret"></form>'
        )

        cleaned = sanitize_page_html(source)

        self.assertEqual(cleaned, "<a>link text</a>")

    def test_text_entities_and_layout_markup_survive(self) -> None:
        source = (
            '<div class="newpage" style="width:600px;height:900px">'
            '<span style="font-family:Example;color:#fff">A &amp; B</span>'
            '<br><table><tr><td colspan="2">Cell</td></tr></table></div>'
        )

        cleaned = sanitize_page_html(source)

        self.assertIn("A &amp; B", cleaned)
        self.assertIn('colspan="2"', cleaned)
        self.assertIn("font-family:Example", cleaned)
        self.assertIn("width:600px", cleaned)

    def test_unexpected_image_hosts_and_schemes_are_dropped(self) -> None:
        source = (
            '<img src="https://evil.test/a.jpg">'
            '<img src="file:///etc/passwd">'
            '<img src="https://scribd.com@evil.test/a.jpg">'
            '<img src="data:image/svg+xml;base64,PHN2Zz4=">'
            '<img src="data:image/png;base64,iVBORw0KGgo=">'
        )

        cleaned = sanitize_page_html(source)

        self.assertEqual(
            cleaned,
            '<img><img><img><img><img src="data:image/png;base64,iVBORw0KGgo=">',
        )


class FontCssSafetyTests(unittest.TestCase):
    def test_only_embedded_font_face_rules_survive(self) -> None:
        embedded = (
            "@font-face{font-family:ff1;src:"
            "url(data:font/ttf;base64,AAECAwQ=) format('truetype');}"
        )
        source = (
            "@import url(https://evil.test/font.css);"
            "@font-face{font-family:bad;src:url(https://evil.test/font.woff2);}"
            "@font-face{font-family:bad2;src:url(file:///etc/passwd);}"
            "@font-face{font-family:bad3;src:url(data:image/svg+xml;base64,PHN2Zz4=);}"
            "body{background:url(https://evil.test/a);}" + embedded
        )

        self.assertEqual(sanitize_font_css(source), embedded)

    def test_font_rules_without_any_resource_are_dropped(self) -> None:
        self.assertEqual(sanitize_font_css("@font-face{font-family:test;}"), "")

    def test_escaped_secondary_font_sources_are_rejected(self) -> None:
        embedded = "url(data:font/ttf;base64,AA==)"
        unsafe_sources = (
            r"u\72l(file:///C:/Windows/Fonts/arial.ttf)",
            r"u\72l(https://evil.test/font.ttf)",
            "local(Arial)",
            "url(file:///etc/passwd)",
        )
        for source in unsafe_sources:
            with self.subTest(source=source):
                rule = (
                    "@font-face{font-family:x;src:"
                    f"{embedded},{source};}}"
                )
                self.assertEqual(sanitize_font_css(rule), "")

    def test_multiple_embedded_font_sources_remain_valid(self) -> None:
        rule = (
            "@font-face{font-family:x;src:"
            "url(data:font/woff2;base64,AAEC) format('woff2'),"
            "url(data:font/ttf;base64,AwQ=) format('truetype');}"
        )
        self.assertEqual(sanitize_font_css(rule), rule)


class UrlSafetyTests(unittest.TestCase):
    def test_expected_scribd_asset_urls_are_accepted(self) -> None:
        for url in (
            "https://html.scribd.com/a.jpg",
            "http://html.scribdassets.com/a.jpg",
            "//html.scribd.com/a.jpg",
            "https://ro.scribd.com/pages/1.jsonp",
            "images/page.jpg",
        ):
            with self.subTest(url=url):
                self.assertTrue(is_safe_scribd_url(url, allow_relative=True))

    def test_arbitrary_network_local_and_credentialed_urls_are_rejected(self) -> None:
        for url in (
            "https://evil.test/a.jpg",
            "https://127.0.0.1/private",
            "file:///C:/Windows/win.ini",
            "javascript:alert(1)",
            "https://scribd.com@evil.test/a.jpg",
            "https://html.scribd.com:444/a.jpg",
            "https://html.scribd.com:bad/a.jpg",
            "http://[::1",
            "https://[html.scribd.com]/",
            "https://html.scribd.com＠evil.test/",
            "",
        ):
            with self.subTest(url=url):
                self.assertFalse(is_safe_scribd_url(url, allow_relative=True))


if __name__ == "__main__":
    unittest.main()
