"""Pure document identity, metadata, page markup and image classification."""

from __future__ import annotations

import html as html_mod
import json
import math
import re
from dataclasses import dataclass

from .htmlsafe import is_safe_scribd_url, sanitize_page_html
from .i18n import t
from .models import (
    DownloadError,
    FontDef,
    Page,
)

_SCRIBD_URL_RE = re.compile(
    r"(?:https?://)?((?:[\w-]+\.)*scribd\.com)(/(?:doc|document|read|embeds)/\d+[^\s?#]*)(?:[?#]\S*)?",
    re.IGNORECASE,
)


def normalize_scribd_url(text: str) -> tuple[str, str]:
    """Return ``(url, document_id)`` for a Scribd link or numeric id."""
    raw = (text or "").strip().strip("<>\"'")
    if not raw:
        raise DownloadError(t("url.empty"))

    if re.fullmatch(r"\d{3,}", raw):
        return f"https://www.scribd.com/document/{raw}", raw

    match = _SCRIBD_URL_RE.fullmatch(raw)
    if not match:
        raise DownloadError(t("url.invalid"))

    host = match.group(1).lower()
    if host == "scribd.com":
        host = "www.scribd.com"
    path = match.group(2)
    doc_id_match = re.search(r"/(?:doc|document|read|embeds)/(\d+)", path)
    if not doc_id_match:
        raise DownloadError(t("url.no_id"))
    doc_id = doc_id_match.group(1)
    return f"https://{host}{path}", doc_id


_SCRIBD_LINK_RE = re.compile(
    r"(?<![\w.-])(?:https?://)?(?:[\w-]+\.)*scribd\.com/(?:doc|document|read|embeds)/\d+[^\s<>\"']*",
    re.IGNORECASE,
)


def extract_scribd_links(text: str) -> list[str]:
    """Find all Scribd document links in pasted text.

    Accepts one or more links separated by whitespace/newlines and also bare
    numeric document ids (when a whole line is just the id).
    """
    return review_links(text).links


@dataclass
class LinkReview:
    links: list[str]
    duplicates: int
    rejected: list[str]


def review_links(
    text: str, existing: set[str] | None = None, *, allow_bare_ids: bool = True,
) -> LinkReview:
    """Count duplicate occurrences and retain lines without any recognized document."""
    seen = set(existing or ())
    review = LinkReview([], 0, [])
    for line in (text or "").splitlines():
        candidate = line.strip()
        if not candidate:
            continue
        if allow_bare_ids and re.fullmatch(r"\d{3,}", candidate):
            tokens = [candidate]
        else:
            tokens = [match.group(0).rstrip(").,;]}") for match in _SCRIBD_LINK_RE.finditer(line)]
        recognized = False
        for token in tokens:
            try:
                url, doc_id = normalize_scribd_url(token)
            except DownloadError:
                continue
            recognized = True
            if doc_id in seen:
                review.duplicates += 1
            else:
                seen.add(doc_id)
                review.links.append(url)
        if not recognized:
            review.rejected.append(line)
    return review


_ADD_PAGE_RE = re.compile(r"docManager\.addPage\(\s*\{(.*?)\}\s*\);", re.S)


_ADD_FONT_RE = re.compile(
    r"docManager\.addFont\(\s*(\d+)\s*,\s*[\"']([^\"']*)[\"']\s*,\s*"
    r"[\"']([^\"']*)[\"']\s*,\s*[\"']([^\"']*)[\"']\s*,\s*"
    r"[\"']([^\"']*)[\"']\s*,\s*[\"']([^\"']*)[\"']\s*\)",
    re.S,
)


_MAX_PAGE_DIMENSION = 100_000


_MAX_PAGE_NUMBER = 1_000_000


_MAX_FONT_ID_LENGTH = 64


def _parse_dimension(raw: str | None) -> int:
    """Return a bounded positive CSS pixel dimension, or zero if malformed."""
    try:
        value = float(raw or 0)
    except (TypeError, ValueError, OverflowError):
        return 0
    if not math.isfinite(value) or value <= 0 or value > _MAX_PAGE_DIMENSION:
        return 0
    return int(value)


def _title_from_html(html: str) -> str:
    match = re.search(r'"title"\s*:\s*"((?:[^"\\]|\\.)*)"', html)
    if match:
        try:
            title = json.loads('"' + match.group(1) + '"')
            if isinstance(title, str) and title.strip():
                return html_mod.unescape(title).strip()
        except Exception:
            pass

    for pattern in (
        r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:title["\']',
        r"<title[^>]*>(.*?)</title>",
    ):
        match = re.search(pattern, html, re.I | re.S)
        if match:
            title = html_mod.unescape(re.sub(r"\s+", " ", match.group(1))).strip()
            if title:
                return title
    return ""


def parse_document_html(
    html: str,
) -> tuple[list[Page], dict[str, FontDef], str | None, list[str], str]:
    """Extract pages, fonts, asset prefix, font hosts and title."""
    pages: dict[int, Page] = {}
    for match in _ADD_PAGE_RE.finditer(html):
        block = match.group(1)

        def grab(pattern: str, default: str | None = None, *, block: str = block) -> str | None:
            found = re.search(pattern, block, re.S)
            return found.group(1) if found else default

        num_s = grab(r"pageNum\s*:\s*(\d+)")
        if not num_s:
            continue

        content_url = grab(r'contentUrl\s*:\s*["\']([^"\']+)["\']')
        if content_url:
            content_url = content_url.replace("\\/", "/")
            if content_url.startswith("//"):
                content_url = "https:" + content_url
            elif content_url.startswith("/"):
                content_url = "https://www.scribd.com" + content_url
            if not is_safe_scribd_url(content_url):
                raise DownloadError(t("fetch.unsafe_url", url=content_url))

        fonts_raw = grab(r"fonts\s*:\s*\[([^\]]*)\]", "") or ""
        font_ids = [
            value
            for value in re.findall(r"\d+", fonts_raw)
            if len(value) <= _MAX_FONT_ID_LENGTH
        ]
        blur = grab(r"blur\s*:\s*(true|false)", "false") == "true"
        orig_w = _parse_dimension(grab(r"origWidth\s*:\s*([\d.]+)", "0"))
        orig_h = _parse_dimension(grab(r"origHeight\s*:\s*([\d.]+)", "0"))

        if len(num_s) > len(str(_MAX_PAGE_NUMBER)):
            continue
        num = int(num_s)
        if not 1 <= num <= _MAX_PAGE_NUMBER:
            continue
        record = Page(
            num=num,
            width=orig_w,
            height=orig_h,
            orig_width=orig_w,
            orig_height=orig_h,
            content_url=content_url,
            font_ids=font_ids,
            blur=blur,
        )

        if num in pages and pages[num] != record:
            raise DownloadError(t("doc.conflicting_page", page=num))
        pages[num] = record

    # Only a count scoped to the document manager describes this document.
    for expected, actual in enumerate(sorted(pages), 1):
        if expected != actual:
            raise DownloadError(t("doc.missing_page", page=expected))
    count = re.search(r"\bdocManager\.(?:pageCount|totalPages)\s*=\s*(\d{1,7})\s*;", html)
    if count and int(count[1]) > len(pages):
        raise DownloadError(t("doc.missing_page", page=len(pages) + 1))

    fonts: dict[str, FontDef] = {}
    for match in _ADD_FONT_RE.finditer(html):
        fid, short, family, fallback, weight, style = match.groups()
        fonts[fid] = FontDef(
            id=fid,
            short=short,
            family=family or f"ff{fid}",
            fallback=fallback or "Arial, sans-serif",
            weight=weight or "normal",
            style=style or "normal",
        )

    prefix_match = re.search(
        r'docManager\.assetPrefix\s*=\s*["\']([^"\']+)["\']', html
    )
    asset_prefix = prefix_match.group(1) if prefix_match else None

    hosts_match = re.search(r"fontAggregatorHosts\s*=\s*\[([^\]]*)\]", html)
    font_hosts = (
        re.findall(r'["\']([^"\']+)["\']', hosts_match.group(1))
        if hosts_match
        else []
    )
    font_hosts = [host for host in font_hosts if is_safe_scribd_url(host)]
    if not font_hosts:
        font_hosts = ["https://html.scribdassets.com"]

    return (
        sorted(pages.values(), key=lambda p: p.num),
        fonts,
        asset_prefix,
        font_hosts,
        _title_from_html(html),
    )


def decode_jsonp(text: str) -> str | None:
    """Decode a Scribd page JSONP response into HTML."""
    stripped = (text or "").strip()
    if not stripped:
        return None
    if stripped.startswith("<"):
        return stripped

    match = re.search(r"callback\s*\((.*)\)\s*;?\s*$", stripped, re.S)
    payload = match.group(1).strip() if match else stripped
    try:
        data = json.loads(payload)
    except Exception:
        return None

    if isinstance(data, list):
        decoded = "".join(part for part in data if isinstance(part, str))
        return decoded if decoded.strip() else None
    if isinstance(data, str):
        return data if data.strip() else None
    return None


_IMG_TAG_RE = re.compile(r"<img\b[^>]*>", re.I)


_ATTR_ORIG_RE = re.compile(r'(?<![\w-])orig\s*=\s*(?:"([^"]*)"|\'([^\']*)\')', re.I)


_ATTR_SRC_RE = re.compile(r'(?<![\w-])src\s*=\s*(?:"([^"]*)"|\'([^\']*)\')', re.I)


def _img_source(tag: str) -> str:
    for pattern in (_ATTR_ORIG_RE, _ATTR_SRC_RE):
        match = pattern.search(tag)
        if match:
            return (match.group(1) or match.group(2) or "").strip()
    return ""


def normalize_image_url(raw: str, base_url: str = "https://www.scribd.com/") -> str:
    url = html_mod.unescape((raw or "").strip())
    if not url:
        return ""
    if url.startswith("//"):
        url = "https:" + url
    elif url.startswith("http://"):
        url = "https://" + url[7:]
    elif url.startswith("/"):
        url = base_url.rstrip("/") + url
    elif not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", url):
        url = base_url.rstrip("/") + "/" + url
    # html.scribd.com serves the full-quality JPEGs; html.scribdassets.com
    # serves smaller WebP versions under the same path.  Always prefer the
    # full-quality host (download_image falls back to the other host).
    if (
        url.startswith("https://html.scribdassets.com/")
        and "/images/" in url
    ):
        url = "https://html.scribd.com/" + url[len("https://html.scribdassets.com/"):]
    return url if is_safe_scribd_url(url) else ""


def extract_image_urls(body_html: str) -> list[str]:
    urls: dict[str, None] = {}
    for match in _IMG_TAG_RE.finditer(body_html):
        src = _img_source(match.group(0))
        if not src or src.lower().startswith("data:"):
            continue
        url = normalize_image_url(src)
        if url:
            urls[url] = None
    return list(urls)


_NEWPAGE_OPEN_RE = re.compile(r"<div\b[^>]*\bclass\s*=\s*[\"'][^\"']*\bnewpage\b[^>]*>", re.I)


def _page_dimensions(style: str) -> dict[str, int]:
    sizes = {}
    important = set()
    for part in style.lower().split(";"):
        name, _, value = part.partition(":")
        name = name.strip()
        if name not in {"width", "height"}:
            continue
        match = re.fullmatch(r"(\d+(?:\.\d+)?)px\s*(!\s*important)?", value.strip())
        if match and (match[2] or name not in important):
            size = _parse_dimension(match[1])
            if size:
                sizes[name] = size
                if match[2]:
                    important.add(name)
    return sizes


def _sanitize_page_html(body: str) -> str:
    return sanitize_page_html(body)


def _page_has_visible_content(body: str) -> bool:
    text = html_mod.unescape(re.sub(r"<[^>]+>", "", body))
    if text.strip():
        return True
    return any(
        _img_source(match.group(0))
        for match in _IMG_TAG_RE.finditer(body)
    )


def _is_full_page_image(body: str, page: Page) -> bool:
    """Whether a single image can be embedded without discarding CSS layout."""
    if html_mod.unescape(re.sub(r"<[^>]+>", "", body)).strip():
        return False

    dimensions = {"width": page.width, "height": page.height}

    def matches_dimension(value: str, expected: int, unit: str) -> bool:
        match = re.fullmatch(r"(\d+(?:\.\d+)?)" + unit, value)
        return bool(match and abs(float(match[1]) - expected) <= 1)

    images = 0
    for tag in re.findall(r"<[^>]+>", body):
        if re.fullmatch(r"</(?:div|span)>", tag):
            continue
        name = re.match(r"<(div|span|img)\b", tag)
        if not name:
            return False
        is_image = name[1] == "img"
        attrs = dict(re.findall(r'\s([a-z]+)="([^"]*)"', tag))
        style = {}
        for part in attrs.get("style", "").split(";"):
            prop, separator, value = part.partition(":")
            if separator:
                style[prop.strip()] = value.strip()
        for prop, value in style.items():
            if prop in dimensions and matches_dimension(value, dimensions[prop], "px"):
                continue
            if prop in {"left", "top"} and value in {"0", "0px", "0%"}:
                continue
            if prop == "position" and value in {"absolute", "relative"}:
                continue
            return False
        if is_image:
            images += 1
            for prop, expected in dimensions.items():
                if prop not in style and not matches_dimension(attrs.get(prop, ""), expected, ""):
                    return False
    return images == 1


def _prepare_page_body(body: str, page: Page) -> None:
    body = _sanitize_page_html(body)
    if not body or not _page_has_visible_content(body):
        raise DownloadError(t("page.empty", page=page.num))

    if page.width <= 0:
        page.width = page.orig_width or 900
    if page.height <= 0:
        page.height = page.orig_height or 1200
    open_tag = _NEWPAGE_OPEN_RE.search(body)
    if open_tag:
        tag = open_tag.group(0)
        wm = re.search(r"style\s*=\s*[\"']([^\"']*)[\"']", tag, re.I)
        style = wm.group(1) if wm else ""
        dimensions = _page_dimensions(style)
        page.width = dimensions.get("width", page.width)
        page.height = dimensions.get("height", page.height)
    else:
        body = (
            f'<div class="newpage" id="page{page.num}" '
            f'style="width: {page.width}px; height:{page.height}px">{body}</div>'
        )

    page.body_html = body
    page.image_urls = extract_image_urls(body)
    has_text = ("text_layer" in body) or bool(page.font_ids)
    img_tag_count = len(_IMG_TAG_RE.findall(body))
    direct_image = (
        not has_text
        and img_tag_count == 1
        and bool(page.image_urls)
        and _is_full_page_image(body, page)
    )
    page.is_html = not direct_image
