"""Allowlist sanitizing for untrusted Scribd page markup.

The downloader only needs layout, text, and image markup. Active content,
navigation, forms, and remote CSS are deliberately outside that contract.
"""

from __future__ import annotations

import html
import re
from html.parser import HTMLParser
from urllib.parse import urlsplit


_ALLOWED_TAGS = {
    "a", "article", "b", "big", "blockquote", "br", "caption", "center",
    "cite", "code", "col", "colgroup", "dd", "div", "dl", "dt", "em",
    "font", "footer", "h1", "h2", "h3", "h4", "h5", "h6", "header",
    "hr", "i", "img", "li", "main", "mark", "ol", "p", "pre", "q",
    "rp", "rt", "ruby", "s", "section", "small", "span", "strike",
    "strong", "sub", "sup", "table", "tbody", "td", "tfoot", "th",
    "thead", "tr", "u", "ul", "wbr",
}
_VOID_TAGS = {"br", "col", "hr", "img", "wbr"}
_DROP_VOID_TAGS = {"base", "embed", "frame", "input", "link", "meta"}
_DROP_CONTENT_TAGS = {
    "audio", "base", "button", "canvas", "embed", "form", "frame",
    "frameset", "iframe", "input", "link", "math", "meta", "noscript",
    "object", "script", "select", "style", "svg", "template", "textarea",
    "video",
}
_GENERIC_ATTRIBUTES = {"class", "id", "style", "title", "dir", "lang"}
_TAG_ATTRIBUTES = {
    "a": {"name"},
    "col": {"span", "width"},
    "colgroup": {"span", "width"},
    "font": {"color", "face", "size"},
    "img": {"alt", "height", "orig", "src", "width"},
    "ol": {"reversed", "start", "type"},
    "q": {"cite"},
    "td": {"colspan", "headers", "rowspan"},
    "th": {"colspan", "headers", "rowspan", "scope"},
}
# Only passive layout/typography properties are retained. In particular,
# background-image, content, behavior, and custom properties are not allowed.
_ALLOWED_CSS_PROPERTIES = {
    "azimuth", "background-color", "border", "border-bottom", "border-bottom-color",
    "border-bottom-left-radius", "border-bottom-right-radius",
    "border-bottom-style", "border-bottom-width", "border-collapse",
    "border-color", "border-left", "border-left-color", "border-left-style",
    "border-left-width", "border-radius", "border-right",
    "border-right-color", "border-right-style", "border-right-width",
    "border-spacing", "border-style", "border-top", "border-top-color",
    "border-top-left-radius", "border-top-right-radius", "border-top-style",
    "border-top-width", "border-width", "bottom", "box-decoration-break",
    "box-sizing", "break-after", "break-before", "break-inside", "caption-side",
    "clear", "clip", "color", "column-count", "column-gap", "column-width",
    "columns", "cursor", "direction", "display", "empty-cells", "float",
    "font", "font-family", "font-feature-settings", "font-kerning",
    "font-size", "font-stretch", "font-style", "font-variant",
    "font-variant-caps", "font-weight", "height", "hyphens", "left",
    "letter-spacing", "line-height", "list-style", "list-style-position",
    "list-style-type", "margin", "margin-bottom", "margin-left",
    "margin-right", "margin-top", "max-height", "max-width", "min-height",
    "min-width", "opacity", "orphans", "outline", "outline-color",
    "outline-offset", "outline-style", "outline-width", "overflow",
    "overflow-wrap", "overflow-x", "overflow-y", "padding", "padding-bottom",
    "padding-left", "padding-right", "padding-top", "page-break-after",
    "page-break-before", "page-break-inside", "position", "quotes", "right",
    "table-layout", "tab-size", "text-align", "text-align-last",
    "text-decoration", "text-decoration-color", "text-decoration-line",
    "text-decoration-style", "text-indent", "text-justify", "text-overflow",
    "text-rendering", "text-shadow", "text-transform", "top", "transform",
    "transform-origin", "unicode-bidi", "vertical-align", "visibility",
    "white-space", "widows", "width", "word-break", "word-spacing",
    "word-wrap", "writing-mode", "z-index",
}
_UNSAFE_CSS_VALUE = re.compile(
    r"(?:url\s*\(|expression\s*\(|javascript\s*:|@import|"
    r"(?<![\w-])(?:-webkit-)?image-set\s*\(|"
    r"(?<![\w-])cross-fade\s*\(|(?<![\w-])image\s*\(|\\|[<>])",
    re.I,
)
_DATA_IMAGE = re.compile(
    r"^data:image/(?:png|jpe?g|gif|webp|bmp);base64,[a-z0-9+/=\s]+$", re.I
)
_ALLOWED_HOST_SUFFIXES = ("scribd.com", "scribdassets.com")


def _allowed_host(hostname: str | None) -> bool:
    host = (hostname or "").rstrip(".").lower()
    return any(host == suffix or host.endswith("." + suffix) for suffix in _ALLOWED_HOST_SUFFIXES)


def is_safe_scribd_url(url: str, *, allow_relative: bool = False) -> bool:
    """Return whether *url* is an expected passive Scribd asset location."""
    value = html.unescape((url or "").strip())
    if not value or any(ord(char) < 32 for char in value):
        return False
    if _DATA_IMAGE.fullmatch(value):
        return True
    if value.startswith("//"):
        value = "https:" + value
    try:
        parsed = urlsplit(value)
        scheme = parsed.scheme
        if parsed.username or parsed.password:
            return False
        port = parsed.port
        hostname = parsed.hostname
    except ValueError:
        return False
    if not scheme:
        return allow_relative and not value.startswith(("\\", "../", "/../"))
    if scheme not in {"http", "https"}:
        return False
    # Scribd hosts are DNS names, never IP literals. Older Python releases can
    # accept a bracketed non-IP host and expose its text as a normal hostname.
    if "[" in parsed.netloc or "]" in parsed.netloc:
        return False
    if port not in {None, 80, 443}:
        return False
    return _allowed_host(hostname)


def _clean_css(style: str) -> str:
    declarations: list[str] = []
    for declaration in html.unescape(style).split(";"):
        name, separator, value = declaration.partition(":")
        prop = name.strip().lower()
        value = value.strip()
        if (
            not separator
            or prop not in _ALLOWED_CSS_PROPERTIES
            or not value
            or _UNSAFE_CSS_VALUE.search(value)
        ):
            continue
        declarations.append(f"{prop}:{value}")
    return ";".join(declarations)


def _clean_attributes(tag: str, attrs: list[tuple[str, str | None]]) -> str:
    allowed = _GENERIC_ATTRIBUTES | _TAG_ATTRIBUTES.get(tag, set())
    output: list[str] = []
    seen: set[str] = set()
    for raw_name, raw_value in attrs:
        name = raw_name.lower()
        if name in seen or name not in allowed or name.startswith("on"):
            continue
        seen.add(name)
        value = raw_value or ""
        if name == "style":
            value = _clean_css(value)
            if not value:
                continue
        elif name in {"src", "orig"}:
            if tag != "img" or not is_safe_scribd_url(value, allow_relative=True):
                continue
        elif name == "cite":
            # Citations are metadata only; do not retain navigation URLs.
            continue
        output.append(f' {name}="{html.escape(value, quote=True)}"')
    return "".join(output)


class _PageSanitizer(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.parts: list[str] = []
        self._suppressed: list[str] = []

    @property
    def suppressing(self) -> bool:
        return bool(self._suppressed)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if self.suppressing:
            if tag in _DROP_CONTENT_TAGS and tag not in (_VOID_TAGS | _DROP_VOID_TAGS):
                self._suppressed.append(tag)
            return
        if tag in _DROP_CONTENT_TAGS:
            if tag not in (_VOID_TAGS | _DROP_VOID_TAGS):
                self._suppressed.append(tag)
            return
        if tag not in _ALLOWED_TAGS:
            return
        self.parts.append(f"<{tag}{_clean_attributes(tag, attrs)}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if self.suppressing or tag in _DROP_CONTENT_TAGS or tag not in _ALLOWED_TAGS:
            return
        self.parts.append(f"<{tag}{_clean_attributes(tag, attrs)}>")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if self.suppressing:
            if tag == self._suppressed[-1]:
                self._suppressed.pop()
            return
        if tag in _ALLOWED_TAGS and tag not in _VOID_TAGS:
            self.parts.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if not self.suppressing:
            self.parts.append(html.escape(data, quote=False))

    def handle_entityref(self, name: str) -> None:
        if not self.suppressing:
            self.parts.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if not self.suppressing:
            self.parts.append(f"&#{name};")


def sanitize_page_html(body: str) -> str:
    """Return passive page markup suitable for offline browser rendering."""
    parser = _PageSanitizer()
    parser.feed(body or "")
    parser.close()
    return "".join(parser.parts).strip()


_FONT_FACE_RE = re.compile(r"@font-face\s*\{[^{}]*\}", re.I | re.S)
_CSS_URL_RE = re.compile(r"url\s*\(\s*([\"']?)(.*?)\1\s*\)", re.I | re.S)
_BASE64_DATA = re.compile(r"^[a-z0-9+/=\s]+$", re.I)


def _safe_data_font(url: str) -> bool:
    header, separator, payload = url.partition(",")
    media_type = header[5:].partition(";")[0].lower()
    return bool(
        url.lower().startswith("data:")
        and separator
        and header.lower().endswith(";base64")
        and not any(active in media_type for active in ("html", "svg", "xml", "javascript"))
        and _BASE64_DATA.fullmatch(payload)
    )


def sanitize_font_css(css: str) -> str:
    """Retain only font-face rules whose embedded resources are data URLs."""
    css = re.sub(r"/\*.*?\*/", "", css or "", flags=re.S)
    rules: list[str] = []
    for match in _FONT_FACE_RE.finditer(css):
        rule = match.group(0)
        if re.search(
            r"@import|expression\s*\(|javascript\s*:|behavior\s*:|"
            r"\\|(?<![\w-])local\s*\(",
            rule,
            re.I,
        ):
            continue
        resources = [item[1].strip() for item in _CSS_URL_RE.findall(rule)]
        if not resources or any(not _safe_data_font(url) for url in resources):
            continue
        # Every source must have been recognized as an embedded data URL.  Do
        # not let a second, obfuscated or scheme-bearing source ride along with
        # one valid font; Chromium normalizes CSS escapes before loading it.
        without_urls = _CSS_URL_RE.sub("", rule)
        if re.search(r"(?:https?|file|ftp)\s*:|url\s*\(", without_urls, re.I):
            continue
        rules.append(rule)
    return "\n".join(rules)
