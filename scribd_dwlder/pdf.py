"""Native PDF assembly, page selection, navigation and merging."""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path

import pymupdf

from . import filesystem, network
from .i18n import t
from .models import (
    APP_NAME,
    Cancellation,
    CancelledError,
    DownloadError,
    Page,
    ProgressCallback,
    RenderMap,
    _check_cancel,
)
from .pdfworker import check_pdf_cancel, pdf_worker


@pdf_worker
def inspect_saved_pdf(path: Path) -> tuple[int, int]:
    """Validate a user-selected replacement on the serialized PDF thread."""
    try:
        if path.suffix.lower() != ".pdf" or not path.is_file():
            raise ValueError
        before = path.stat()
        with pymupdf.open(path) as document:
            if not document.is_pdf or document.needs_pass or document.page_count < 1:
                raise ValueError
            pages = document.page_count
            document.load_page(0)
        after = path.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError
        return pages, after.st_size
    except (OSError, ValueError, RuntimeError) as exc:
        raise DownloadError(t("gui.invalid_pdf")) from exc


@pdf_worker
def _pdf_page_count(path: Path) -> int:
    with pymupdf.open(path) as rendered:
        return rendered.page_count


def _merge_bookmark(document, path: Path) -> str:
    title = (document.metadata or {}).get("title")
    return title.strip() if isinstance(title, str) and title.strip() else path.stem


@pdf_worker
def inspect_merge_source(path: Path) -> str:
    """Read the same document bookmark used by the merge writer."""
    with pymupdf.open(str(path)) as document:
        if not document.is_pdf or document.needs_pass or document.page_count < 1:
            raise DownloadError(t("gui.invalid_pdf"))
        return _merge_bookmark(document, path)


@pdf_worker
def _assemble_pdf(
    final_path: Path,
    pages: list[Page],
    rendered: RenderMap,
    temp_dir: Path,
    title: str,
    cancel: Cancellation,
    progress: ProgressCallback,
    temp_budget: network._ByteBudget | None = None,
) -> None:
    doc = pymupdf.open()
    copied_through = 0
    total = len(pages)
    try:
        for done, page_info in enumerate(pages, 1):
            _check_cancel(cancel)
            check_pdf_cancel()
            width_pt = round(page_info.width * 0.75, 2)
            height_pt = round(page_info.height * 0.75, 2)

            if page_info.num in rendered:
                pdf_path, index = rendered[page_info.num]
                if done > copied_through:
                    # One native call per contiguous run preserves shared fonts.
                    # A direct scan or a different browser batch ends the run.
                    copied_through = done
                    while copied_through < min(total, done + 63):
                        following = rendered.get(pages[copied_through].num)
                        if following != (pdf_path, index + copied_through - done + 1):
                            break
                        copied_through += 1
                    with pymupdf.open(pdf_path) as source:
                        doc.insert_pdf(source, from_page=index, to_page=index + copied_through - done)
                page = doc[done - 1]
                # The rendered page is max-size for its batch with the real
                # page content anchored top-left.  Shrink the MediaBox to the
                # exact page size (keeps text/fonts/images untouched).
                # set_mediabox expects raw PDF coordinates (origin bottom-left),
                # so keep the upper part of the page: y in [H - crop_h, H].
                box = page.mediabox
                # Chromium rounds physical paper sizes. Keep the requested
                # dimensions for sub-point differences, anchored at the top.
                crop_w = width_pt if width_pt <= box.width + 1 else box.width
                crop_h = height_pt if height_pt <= box.height + 1 else box.height
                page.set_mediabox(
                    pymupdf.Rect(0, box.height - crop_h, crop_w, box.height)
                )
            else:
                page = doc.new_page(width=width_pt, height=height_pt)
                if page_info.local_images:
                    image_path = temp_dir / page_info.local_images[0]
                    try:
                        page.insert_image(
                            page.rect, filename=str(image_path), keep_proportion=False
                        )
                    except Exception as exc:
                        # MuPDF cannot read WebP; convert it with Pillow if the
                        # full-quality JPEG host was unavailable.
                        try:
                            from PIL import Image, ImageOps

                            converted = temp_dir / f"converted_{page_info.num}.png"
                            with Image.open(image_path) as img:
                                img = ImageOps.exif_transpose(img)
                                if img.mode in {"RGBA", "LA"} or "transparency" in img.info:
                                    rgba = img.convert("RGBA")
                                    background = Image.new("RGBA", rgba.size, "white")
                                    background.alpha_composite(rgba)
                                    img = background.convert("RGB")
                                else:
                                    img = img.convert("RGB")
                                img.save(converted, "PNG")
                            if temp_budget is not None:
                                temp_budget.charge(converted.stat().st_size)
                            page.insert_image(
                                page.rect,
                                filename=str(converted),
                                keep_proportion=False,
                            )
                        except DownloadError:
                            raise
                        except Exception:
                            raise DownloadError(
                                t("image.add_failed", page=page_info.num, error=exc)
                            ) from exc

            if done % 10 == 0 or done == total:
                progress(
                    94.0 + 5.0 * done / max(1, total),
                    t("assemble.progress", done=done, total=total),
                )

        doc.set_metadata(
            {
                "title": title,
                "author": "",
                "subject": "",
                "keywords": "",
                "creator": APP_NAME,
                "producer": "PyMuPDF",
            }
        )
        progress(99.0, t("assemble.saving"))
        _check_cancel(cancel)
        check_pdf_cancel()
        doc.save(str(final_path), garbage=3, deflate=True)
    finally:
        try:
            doc.close()
        except Exception:
            pass


def parse_page_ranges(spec: str, page_count: int) -> list[int]:
    """Parse a page specification like ``1-3,5,8-`` into 0-based indices."""
    raw = (spec or "").strip()
    if not raw:
        raise DownloadError(t("pages.empty"))
    count = int(page_count)
    selected: list[int] = []
    for part in raw.split(","):
        token = part.strip()
        if not token:
            raise DownloadError(t("pages.bad_range", range=token, spec=raw))
        if "-" in token:
            left, _sep, right = token.partition("-")
            if "-" in right:
                raise DownloadError(t("pages.bad_range", range=token, spec=raw))
            left = left.strip()
            right = right.strip()
            if not left and not right:
                raise DownloadError(t("pages.bad_range", range=token, spec=raw))
            try:
                start = int(left) if left else 1
                end = int(right) if right else count
            except ValueError:
                raise DownloadError(
                    t("pages.bad_range", range=token, spec=raw)
                ) from None
            if start < 1 or end < 1 or start > count or end > count:
                bad_page = max(start, end)
                if bad_page > count:
                    raise DownloadError(
                        t("pages.out_of_range", page=bad_page, count=count)
                    )
                raise DownloadError(
                    t("pages.bad_range", range=token, spec=raw)
                )
            if start > end:
                raise DownloadError(
                    t("pages.bad_range", range=token, spec=raw)
                )
            selected.extend(range(start, end + 1))
        else:
            try:
                page = int(token)
            except ValueError:
                raise DownloadError(
                    t("pages.bad_range", range=token, spec=raw)
                ) from None
            if page < 1 or page > count:
                raise DownloadError(
                    t("pages.out_of_range", page=page, count=count)
                )
            selected.append(page)
    if not selected:
        raise DownloadError(t("pages.empty"))
    return [page - 1 for page in selected]


@pdf_worker
def extract_pdf_pages(
    source: str | os.PathLike,
    output_path: str | os.PathLike,
    page_spec: str,
    title: str | None = None,
) -> Path:
    """Export to an explicitly chosen destination, replacing an existing non-source."""
    return _export_pages(source, output_path, page_spec, title)


def export_pages_auto(source: Path, page_spec: str, reserved: Sequence[Path]) -> Path:
    """Choose and atomically claim a localized name for an automatic export."""
    target = source.with_name(t("pages.export_name", stem=source.stem))
    return _export_pages(source, target, page_spec, None, reserved)


@pdf_worker
def _export_pages(source, output_path, page_spec, title, reserved=None) -> Path:
    source_path = Path(source)
    out_path = Path(output_path)
    part_path: Path | None = None

    try:
        if not source_path.is_file():
            raise DownloadError(t("pages.missing", path=source_path))
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if reserved is None:
            filesystem._reject_source_aliases(out_path, [source_path])
        part_path = filesystem._create_sibling_temp(out_path)
        filesystem._reject_source_aliases(part_path, [source_path])
        with pymupdf.open(str(source_path)) as source_doc:
            indices = parse_page_ranges(page_spec, source_doc.page_count)
            output_doc = pymupdf.open()
            try:
                _copy_selected_pages(source_doc, output_doc, indices)
                metadata = dict(source_doc.metadata or {})
                metadata["title"] = (
                    title
                    or metadata.get("title")
                    or source_path.stem
                )
                output_doc.set_metadata(metadata)
                output_doc.save(str(part_path), garbage=3, deflate=True)
            finally:
                output_doc.close()
        check_pdf_cancel()
        if reserved is None:
            filesystem.publish_replacement(part_path, out_path, [source_path])
        else:
            base = out_path
            number = 1
            while True:
                check_pdf_cancel()
                if (not os.path.lexists(out_path)
                        and not any(filesystem._paths_alias(out_path, p) for p in reserved)
                        and filesystem._publish_download_no_replace(part_path, out_path)):
                    break
                number += 1
                out_path = base.with_name(f"{base.stem} ({number}){base.suffix}")
    except (DownloadError, CancelledError):
        raise
    except Exception as exc:
        raise DownloadError(t("pages.failed", error=exc)) from exc
    finally:
        filesystem._cleanup_owned_temp(part_path)
    return out_path


def _copy_selected_pages(source, output, indices: list[int]) -> None:
    first_copy: dict[int, int] = {}
    for destination, index in enumerate(indices):
        check_pdf_cancel()
        first_copy.setdefault(index, destination)
        output.insert_pdf(
            source, from_page=index, to_page=index, links=False,
            final=destination == len(indices) - 1,
        )
    # A rotated page's transformation_matrix can omit the crop origin.
    # Insert in unrotated output space, then restore the display rotations.
    rotations = [page.rotation for page in output]
    for number, rotation in enumerate(rotations):
        if rotation:
            output[number].set_rotation(0)
    for destination, index in enumerate(indices):
        for link in source[index].get_links():
            link.pop("xref", None)
            link.pop("id", None)
            link["from"] = link["from"] * source[index].derotation_matrix
            if link["kind"] == pymupdf.LINK_GOTO:
                target = first_copy.get(link["page"])
                if target is None:
                    continue
                if isinstance(link.get("to"), pymupdf.Point):
                    link["to"] = link["to"] * source[link["page"]].derotation_matrix
                link["page"] = target
            elif link["kind"] not in {pymupdf.LINK_URI, pymupdf.LINK_GOTOR, pymupdf.LINK_LAUNCH, pymupdf.LINK_NAMED}:
                continue
            output[destination].insert_link(link)
    for number, rotation in enumerate(rotations):
        if rotation:
            output[number].set_rotation(rotation)

    toc = []
    kept_levels: list[int] = []
    for level, title, page, details in source.get_toc(simple=False):
        while kept_levels and kept_levels[-1] >= level:
            kept_levels.pop()
        target = first_copy.get(page - 1)
        if target is not None:
            kept_levels.append(level)
            details = {**details, "page": target}
            toc.append([len(kept_levels), title, target + 1, details])
    if toc:
        output.set_toc(toc)


@pdf_worker
def merge_pdfs(
    paths: Sequence[str | os.PathLike],
    output_path: str | os.PathLike,
    title: str | None = None,
) -> Path:
    """Merge PDF files in order, adding a bookmark for each document."""
    return _merge_pdfs(paths, output_path, title)


@pdf_worker
def merge_reviewed_pdfs(
    paths: tuple[Path, ...], output: Path, protected_paths: tuple[Path, ...],
) -> Path:
    return _merge_pdfs(paths, output, None, protected_paths=protected_paths, require_all=True)


def _merge_pdfs(paths, output_path, title, *, protected_paths=(), require_all=False) -> Path:
    sources = [Path(path) for path in paths]
    protected = (*sources, *protected_paths)
    if len(sources) < 2:
        raise DownloadError(t("merge.need_two"))
    for source_path in sources:
        if not source_path.is_file():
            raise DownloadError(t("merge.missing", path=source_path))

    out_path = Path(output_path)
    part_path: Path | None = None

    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        filesystem._reject_source_aliases(out_path, protected)
        part_path = filesystem._create_sibling_temp(out_path)
        filesystem._reject_source_aliases(out_path, protected, part_path)
        merged = pymupdf.open()
        try:
            toc: list[list[object]] = []
            offset = 0
            for source_path in sources:
                check_pdf_cancel()
                with pymupdf.open(str(source_path)) as source_doc:
                    source_page_count = source_doc.page_count
                    if require_all and (not source_doc.is_pdf or source_doc.needs_pass or source_page_count < 1):
                        raise DownloadError(t("merge.invalid_source", path=source_path))
                    if source_page_count == 0:
                        continue
                    start_page = offset + 1
                    merged.insert_pdf(source_doc)
                    offset += source_page_count
                    toc.append([1, _merge_bookmark(source_doc, source_path), start_page])
                    try:
                        source_toc = source_doc.get_toc(simple=True)
                    except Exception:
                        source_toc = []
                    ancestors: list[int] = []
                    for entry in source_toc:
                        try:
                            level, entry_title, page = entry
                            depth = int(level)
                        except (TypeError, ValueError, OverflowError):
                            continue
                        while ancestors and ancestors[-1] >= depth:
                            ancestors.pop()
                        if depth < 1 or not isinstance(entry_title, str) or not entry_title.strip():
                            continue
                        try:
                            page_number = int(page)
                        except (TypeError, ValueError, OverflowError):
                            continue
                        # Non-local and missing destinations have no merged page.
                        if not 1 <= page_number <= source_page_count:
                            continue
                        toc.append([min(9, len(ancestors) + 2), entry_title.strip(),
                                    start_page + page_number - 1])
                        ancestors.append(depth)
            if merged.page_count == 0:
                raise DownloadError(t("merge.empty"))
            merged.set_metadata({"title": title or out_path.stem})
            if toc:
                merged.set_toc(toc)
            merged.save(str(part_path), garbage=3, deflate=True)
        finally:
            merged.close()
        check_pdf_cancel()
        filesystem.publish_replacement(part_path, out_path, protected)
    except (DownloadError, CancelledError):
        raise
    except Exception as exc:
        raise DownloadError(t("merge.failed", error=exc)) from exc
    finally:
        filesystem._cleanup_owned_temp(part_path)
    return out_path
