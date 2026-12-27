"""Validated raster and font acquisition and local markup rewriting."""

from __future__ import annotations

import base64
import hashlib
import io
import re
import threading
from pathlib import Path
from typing import Optional

from . import network, parsing
from .htmlsafe import sanitize_font_css
from .i18n import t
from .models import (
    CancelledError,
    DownloadError,
    FontDef,
    LogCallback,
    Page,
    _check_cancel,
)


def _image_ext_from_bytes(data: bytes, content_type: str, url: str) -> str:
    media_type = (content_type or "").split(";")[0].strip().lower()
    avif_signature = (
        len(data) >= 16
        and data[4:8] == b"ftyp"
        and (
            data[8:12] in {b"avif", b"avis"}
            or b"avif" in data[16:64]
            or b"avis" in data[16:64]
        )
    )
    if media_type == "image/avif" or avif_signature:
        raise DownloadError(t("image.unsupported_format", format="AVIF"))
    from PIL import Image

    extensions = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp", "GIF": ".gif", "BMP": ".bmp"}
    try:
        with Image.open(io.BytesIO(data), formats=list(extensions)) as image:
            if image.width * image.height > 64_000_000:
                raise ValueError("Image exceeds the pixel limit")
            extension = extensions[image.format]
            image.verify()
        # verify() alone does not decode truncated JPEG scan data.
        with Image.open(io.BytesIO(data), formats=list(extensions)) as image:
            image.load()
        return extension
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise ValueError(t("image.invalid")) from exc


def _validate_inline_images(body: str) -> None:
    for match in parsing._IMG_TAG_RE.finditer(body):
        src = parsing._img_source(match[0])
        if src.lower().startswith("data:"):
            try:
                payload = "".join(src.partition(",")[2].split())
                _image_ext_from_bytes(base64.b64decode(payload, validate=True), "", "")
            except ValueError as exc:
                raise DownloadError(t("image.invalid")) from exc


def _image_candidates(url: str) -> list[str]:
    candidates = [url]
    if "://html.scribd.com/" in url:
        candidates.append(url.replace("://html.scribd.com/", "://html.scribdassets.com/"))
    elif "://html.scribdassets.com/" in url:
        candidates.append(url.replace("://html.scribdassets.com/", "://html.scribd.com/"))
    return candidates


def download_image(
    url: str,
    temp_dir: Path,
    cancel: threading.Event,
    retries: int = 3,
    timeout: int = 60,
    max_bytes: int = 128 * 1024 * 1024,
    budget: network._ByteBudget | None = None,
    temp_budget: network._ByteBudget | None = None,
) -> str:
    """Download one image and return its local file name inside temp_dir."""
    network._require_safe_asset_url(url)
    base = "img_" + hashlib.sha1(url.encode("utf-8")).hexdigest()[:16]
    for ext in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"):
        existing = temp_dir / (base + ext)
        if existing.is_file():
            try:
                if _image_ext_from_bytes(existing.read_bytes(), "", url) == ext:
                    return existing.name
            except ValueError:
                pass

    last_error = ""
    for candidate in _image_candidates(url):
        for attempt in range(1, max(1, retries) + 1):
            _check_cancel(cancel)
            try:
                response = network._http_get(
                    candidate,
                    cancel,
                    timeout=timeout,
                    headers={
                        "Accept": "image/jpeg,image/png,image/webp,image/gif,image/bmp"
                    },
                )
                data = network._read_response_bytes(
                    response, cancel, max_bytes, budget=budget
                )
                if response.status_code == 200:
                    ext = _image_ext_from_bytes(
                        data, response.headers.get("content-type", ""), candidate
                    )
                    dest = temp_dir / (base + ext)
                    if temp_budget is not None:
                        temp_budget.charge(len(data))
                    dest.write_bytes(data)
                    return dest.name
                if response.status_code != 200:
                    response.close()
                last_error = t("page.http", status=response.status_code)
                if response.status_code in (401, 403, 404, 410):
                    break
            except CancelledError:
                raise
            except DownloadError:
                raise
            except Exception as exc:
                last_error = str(exc)
            if attempt < retries:
                network._sleep_cancel(min(0.5 * (2 ** (attempt - 1)), 3.0), cancel)
    raise DownloadError(
        t("image.failed", error=last_error or t("fetch.unknown_error"))
    )


def _set_img_local(tag: str, local_name: str) -> str:
    """Point an <img> tag at a local file, replacing orig/src attributes."""
    tag = re.sub(
        r"\s+orig\s*=\s*(?:\"[^\"]*\"|'[^']*')", "", tag, count=1, flags=re.I
    )
    if re.search(r"\ssrc\s*=", tag, re.I):
        tag = re.sub(
            r"(\ssrc\s*=\s*)(?:\"[^\"]*\"|'[^']*')",
            lambda m: f'{m.group(1)}"{local_name}"',
            tag,
            count=1,
            flags=re.I,
        )
    else:
        tag = re.sub(
            r"\s*(/?>)\s*$",
            lambda m: f' src="{local_name}"{m.group(1)}',
            tag,
            count=1,
        )
    return tag


def rewrite_images(body_html: str, downloaded: dict[str, str]) -> str:
    """Replace remote image URLs with local files for offline rendering."""

    def repl(match: re.Match) -> str:
        tag = match.group(0)
        src = parsing._img_source(tag)
        if not src or src.lower().startswith("data:"):
            return tag
        url = parsing.normalize_image_url(src)
        local = downloaded.get(url)
        # Never leave a remote or relative resource for the local-file browser.
        return _set_img_local(tag, local or "")

    return parsing._IMG_TAG_RE.sub(repl, body_html)


def _fetch_font_group(
    keys: list[str],
    prefix: str,
    host: str,
    cancel: threading.Event,
    log: LogCallback,
    retries: int,
    timeout: int,
    max_bytes: int = 128 * 1024 * 1024,
    budget: network._ByteBudget | None = None,
) -> str:
    url = f"{host.rstrip('/')}/{prefix}/{','.join(keys)}/12/ttfs.css"
    for attempt in range(1, max(1, retries) + 1):
        _check_cancel(cancel)
        try:
            response = network._http_get(
                url,
                cancel,
                timeout=timeout,
                headers={"Referer": network.SCRIBD_REFERER},
            )
            if response.status_code == 200:
                data = network._read_response_bytes(
                    response, cancel, max_bytes, budget=budget
                )
                css = sanitize_font_css(data.decode("utf-8", errors="replace"))
                if css.strip():
                    return css
            else:
                response.close()
            if response.status_code in (400, 404, 414):
                break
        except CancelledError:
            raise
        except DownloadError:
            raise
        except Exception:
            pass
        if attempt < retries:
            network._sleep_cancel(min(0.6 * (2 ** (attempt - 1)), 4.0), cancel)

    if len(keys) > 1:
        mid = len(keys) // 2
        pieces = (
            _fetch_font_group(group, prefix, host, cancel, log, retries, timeout, max_bytes, budget)
            for group in (keys[:mid], keys[mid:])
        )
        return "\n".join(piece for piece in pieces if piece.strip())
    return ""


def fetch_font_css(
    used_ids: set[str],
    fonts: dict[str, FontDef],
    prefix: Optional[str],
    hosts: list[str],
    cancel: threading.Event,
    log: LogCallback,
    retries: int = 3,
    timeout: int = 60,
    max_bytes: int = 128 * 1024 * 1024,
    budget: network._ByteBudget | None = None,
) -> str:
    """Download @font-face CSS (base64 fonts) for all used font ids."""
    if not used_ids or not prefix or not hosts:
        return ""
    families: dict[str, str] = {}
    for fid in sorted(used_ids, key=lambda x: (not x.isdigit(), int(x) if x.isdigit() else 0, x)):
        font = fonts.get(fid)
        if font:
            families[font.key] = font.family.casefold()
    keys = list(families)
    if not keys:
        return ""

    chunk_size = 60
    parts: list[str] = []
    for start in range(0, len(keys), chunk_size):
        chunk = keys[start:start + chunk_size]
        for host in hosts:
            css = _fetch_font_group(
                chunk, prefix, host, cancel, log, retries, timeout, max_bytes, budget
            )
            if not css.strip():
                continue
            resolved = set()
            for rule in re.findall(r"@font-face\s*\{[^{}]*\}", css, re.I):
                match = re.search(r"font-family\s*:\s*([^;}]+)", rule, re.I)
                if match:
                    family = match[1].strip(" \t\r\n'\"").casefold()
                    if family in {families[key] for key in chunk}:
                        resolved.add(family)
                        parts.append(rule)
            chunk = [key for key in chunk if families[key] not in resolved]
            if not chunk:
                break
        for key in chunk:
            log(t("font.warning", font=key, error=t("page.unexpected_data")))
    return "\n".join(dict.fromkeys(parts))


def _safe_font_family(value: str, fallback: str) -> str:
    family = re.sub(r"[^a-zA-Z0-9_-]", "", value or "")
    return family or fallback


def _safe_font_fallback(value: str) -> str:
    value = re.sub(r"[\\;{}<>@]", "", value or "")
    if re.search(r"url\s*\(|expression\s*\(|javascript\s*:", value, re.I):
        return "Arial, sans-serif"
    return value.strip() or "Arial, sans-serif"


def _build_font_rules(used_ids: set[str], fonts: dict[str, FontDef]) -> str:
    rules: list[str] = []
    for fid in sorted(used_ids, key=lambda x: (not x.isdigit(), int(x) if x.isdigit() else 0, x)):
        font = fonts.get(fid)
        if not font:
            continue
        family = _safe_font_family(font.family, f"ff{fid}")
        fallback = _safe_font_fallback(font.fallback)
        weight = (font.weight or "normal").strip().lower()
        if weight not in {"normal", "bold", "bolder", "lighter"} and not re.fullmatch(
            r"[1-9]00", weight
        ):
            weight = "normal"
        style = (font.style or "normal").strip().lower()
        if style not in {"normal", "italic", "oblique"}:
            style = "normal"
        rules.append(
            f".{family}, .{family} span {{ font-family: {family}, {fallback}; "
            f"font-weight: {weight}; font-style: {style}; }}"
        )
    return "\n".join(rules)


def image_sources(pages: list[Page]) -> list[str]:
    """Preserve first occurrence even when tasks complete out of order."""
    return list(dict.fromkeys(url for page in pages for url in page.image_urls))


def font_ids(pages: list[Page]) -> set[str]:
    used = set()
    for page in pages:
        used.update(page.font_ids)
        used.update(re.findall(r"\bff(\d+)\b", page.body_html))
    return used


def bind_images(pages: list[Page], downloaded: dict[str, str]) -> None:
    for page in pages:
        page.local_images = [downloaded[u] for u in page.image_urls if u in downloaded]
        if page.is_html:
            page.body_html = rewrite_images(page.body_html, downloaded)
