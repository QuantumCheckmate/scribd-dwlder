from __future__ import annotations

import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import pymupdf
from PIL import Image

from scribd_dwlder import assets, core, network, parsing
from scribd_dwlder import pdf as pdf_tools


def _page(number: int = 1) -> core.Page:
    return core.Page(
        num=number,
        width=900,
        height=1200,
        orig_width=900,
        orig_height=1200,
        content_url=f"https://www.scribd.com/page/{number}",
    )


def _write_pdf(path: Path, page_count: int, title: str | None = None) -> None:
    document = pymupdf.open()
    try:
        for number in range(1, page_count + 1):
            document.new_page(width=200, height=300).insert_text(
                (20, 40), f"{title or path.stem} page {number}"
            )
        if title:
            document.set_metadata({"title": title})
        document.save(str(path))
    finally:
        document.close()


def _write_empty_pdf(path: Path) -> None:
    """Write a syntactically valid PDF with an empty page tree."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [] /Count 0 >>",
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for number, contents in enumerate(objects, 1):
        offsets.append(len(output))
        output.extend(f"{number} 0 obj\n".encode())
        output.extend(contents + b"\nendobj\n")
    xref_offset = len(output)
    output.extend(f"xref\n0 {len(offsets)}\n".encode())
    output.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.extend(f"{offset:010d} 00000 n \n".encode())
    output.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode()
    )
    path.write_bytes(output)


class ImageClassificationTests(unittest.TestCase):
    def test_only_unpositioned_full_page_single_image_bypasses_browser(self) -> None:
        body = (
            '<div class="newpage" style="width:900px;height:1200px">'
            '<div class="image_layer"><img class="absimg" '
            'src="https://html.scribd.com/page.jpg" '
            'style="left:0;top:0;width:900px;height:1200px"></div></div>'
        )
        page = _page()
        parsing._prepare_page_body(body, page)
        self.assertFalse(page.is_html)
        self.assertTrue(page.image_urls)

    def test_cropped_or_mismatched_single_images_use_html_layout(self) -> None:
        for style in (
            "left:-100px;top:0;width:900px;height:1200px",
            "left:0;top:20px;width:900px;height:1200px",
            "left:0;top:0;width:400px;height:1200px",
            "left:0;top:0;transform:scale(2)",
        ):
            with self.subTest(style=style):
                body = (
                    '<div class="newpage"><img '
                    f'src="https://html.scribd.com/page.jpg" style="{style}"></div>'
                )
                page = _page()
                parsing._prepare_page_body(body, page)
                self.assertTrue(page.is_html)

    def test_plain_text_and_inline_images_are_not_treated_as_direct_images(self) -> None:
        for body in (
            '<div class="newpage">Visible text</div>',
            '<div class="newpage"><img src="data:image/png;base64,iVBORw0KGgo="></div>',
        ):
            with self.subTest(body=body):
                page = _page()
                parsing._prepare_page_body(body, page)
                self.assertTrue(page.is_html)

    def test_image_with_caption_ambiguous_size_or_visual_styling_uses_browser(self) -> None:
        image = '<img src="https://html.scribd.com/page.jpg"'
        for body in (
            f'<p>Caption</p>{image} width="900" height="1200">',
            f'{image}>',
            f'{image} style="width:50%;height:1200px">',
            f'{image} width="900" height="1200" style="opacity:.5">',
            f'<div style="display:none">{image} width="900" height="1200"></div>',
            f'{image} style="width:1..2px;height:1200px">',
        ):
            with self.subTest(body=body):
                page = _page()
                parsing._prepare_page_body(body, page)
                self.assertTrue(page.is_html)


class FontFallbackTests(unittest.TestCase):
    def test_secondary_font_host_is_tried_after_primary_failure(self) -> None:
        fonts = {
            "1": core.FontDef(
                id="1", short="f", family="ff1", fallback="Arial",
                weight="normal", style="normal",
            )
        }
        with mock.patch.object(
            assets,
            "_fetch_font_group",
            side_effect=["", "@font-face{font-family:ff1;}"],
        ) as fetch_group:
            result = assets.fetch_font_css(
                {"1"},
                fonts,
                "assets",
                ["https://html.scribdassets.com", "https://html.scribd.com"],
                threading.Event(),
                lambda _message: None,
                retries=1,
                timeout=1,
            )

        self.assertEqual(result, "@font-face{font-family:ff1;}")
        self.assertEqual(fetch_group.call_count, 2)
        self.assertEqual(
            [call.args[2] for call in fetch_group.call_args_list],
            ["https://html.scribdassets.com", "https://html.scribd.com"],
        )

    def test_first_working_font_host_stops_fallback(self) -> None:
        fonts = {
            "1": core.FontDef(
                id="1", short="f", family="ff1", fallback="Arial",
                weight="normal", style="normal",
            )
        }
        with mock.patch.object(
            assets, "_fetch_font_group", return_value="@font-face{font-family:ff1;}"
        ) as fetch_group:
            assets.fetch_font_css(
                {"1"}, fonts, "assets",
                ["https://html.scribdassets.com", "https://html.scribd.com"],
                threading.Event(), lambda _message: None,
            )
        fetch_group.assert_called_once()


class PdfFidelityTests(unittest.TestCase):
    def test_bulk_assembly_preserves_order_and_dimensions_across_scans(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "batch.pdf"
            _write_pdf(source, 3, "Example")
            pages = [_page(i) for i in range(1, 5)]
            pages[1].width = 200
            Image.new("RGB", (40, 60), "red").save(root / "scan.jpg")
            pages[2].local_images = ["scan.jpg"]
            rendered = {1: (source, 0), 2: (source, 1), 4: (source, 2)}
            pdf_tools._assemble_pdf(root / "out.pdf", pages, rendered, root, "Test",
                               threading.Event(), lambda *_: None)
            with pymupdf.open(root / "out.pdf") as pdf:
                self.assertEqual([p.get_text().strip() for p in pdf],
                                 ["Example page 1", "Example page 2", "", "Example page 3"])
                self.assertEqual(pdf[1].rect.width, 150)
                self.assertTrue(pdf[2].get_images())

    def test_export_preserves_links_and_bookmarks_to_retained_pages(self) -> None:
        with TemporaryDirectory() as folder:
            source, output = (Path(folder) / name for name in ("source.pdf", "export.pdf"))
            with pymupdf.open() as pdf:
                for _ in range(3):
                    pdf.new_page()
                for offset, target in enumerate((1, 2)):
                    pdf[0].insert_link({
                        "kind": pymupdf.LINK_GOTO, "page": target, "to": pymupdf.Point(0, 0),
                        "from": pymupdf.Rect(10, 10 + 20 * offset, 60, 20 + 20 * offset),
                    })
                pdf.set_toc([[1, "Omitted", 2], [2, "Retained", 3]])
                pdf.save(source)
            pdf_tools.extract_pdf_pages(source, output, "3,1,3")
            with pymupdf.open(output) as pdf:
                self.assertEqual(pdf.page_count, 3)
                self.assertEqual([link["page"] for link in pdf[1].get_links()], [0])
                self.assertEqual(pdf.get_toc(), [[1, "Retained", 1]])

    def test_transparent_fallback_image_is_composited_over_white(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "alpha.png"
            Image.new("RGBA", (20, 20), (255, 0, 0, 0)).save(source)
            output = root / "result.pdf"
            page = _page()
            page.local_images = [source.name]
            original_insert = pymupdf.Page.insert_image
            calls = 0

            def fail_first_insert(instance, *args, **kwargs):
                nonlocal calls
                calls += 1
                if calls == 1:
                    raise ValueError("simulated unsupported image")
                return original_insert(instance, *args, **kwargs)

            with mock.patch.object(
                pymupdf.Page, "insert_image", autospec=True, side_effect=fail_first_insert
            ):
                pdf_tools._assemble_pdf(
                    output,
                    [page],
                    {},
                    root,
                    "Transparent image",
                    threading.Event(),
                    lambda *_args: None,
                )

            self.assertGreaterEqual(calls, 2)
            with Image.open(root / "converted_1.png") as converted:
                self.assertEqual(converted.mode, "RGB")
                self.assertEqual(converted.getpixel((0, 0)), (255, 255, 255))
            with pymupdf.open(output) as document:
                self.assertEqual(document.page_count, 1)

    def test_empty_merge_inputs_do_not_create_invalid_bookmarks(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            first = root / "first.pdf"
            empty = root / "empty.pdf"
            second = root / "second.pdf"
            output = root / "merged.pdf"
            _write_pdf(first, 1, "First")
            _write_empty_pdf(empty)
            _write_pdf(second, 2, "Second")

            pdf_tools.merge_pdfs([first, empty, second], output)

            with pymupdf.open(output) as merged:
                self.assertEqual(merged.page_count, 3)
                self.assertEqual(
                    merged.get_toc(simple=True),
                    [[1, "First", 1], [1, "Second", 2]],
                )

    def test_merge_of_only_empty_pdfs_fails_without_output(self) -> None:
        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            first = root / "first.pdf"
            second = root / "second.pdf"
            output = root / "merged.pdf"
            _write_empty_pdf(first)
            _write_empty_pdf(second)

            with self.assertRaises(core.DownloadError):
                pdf_tools.merge_pdfs([first, second], output)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()


def test_raster_validation_and_second_candidate(tmp_path):
    import io

    import pytest

    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "blue").save(buf, "JPEG")
    valid = buf.getvalue()
    invalid = b"<html>unavailable</html>" * 6
    for data in (invalid, valid[:-20]):
        with pytest.raises(ValueError):
            assets._image_ext_from_bytes(data, "image/jpeg", "scan.jpg")
    with pytest.raises(core.DownloadError):
        assets._validate_inline_images('<img src="data:image/png;base64,AAAA">')
    url = "https://html.scribd.com/images/test.jpg"
    def response(data):
        r = mock.Mock(raw=None, status_code=200, headers={})
        r.iter_content.return_value = [data]
        return r
    with mock.patch.object(network, "_http_get", side_effect=[response(invalid), response(valid)]) as get:
        name = assets.download_image(url, tmp_path, threading.Event(), retries=1)
    assert get.call_count == 2
    assert (tmp_path / name).read_bytes() == valid
    (tmp_path / name).write_bytes(invalid)
    with mock.patch.object(network, "_http_get", side_effect=lambda *a, **kw: response(invalid)):
        with pytest.raises(core.DownloadError):
            assets.download_image(url, tmp_path, threading.Event(), retries=1)


def test_exact_geometry_declarations():
    page = _page()
    parsing._prepare_page_body('<div class="newpage" style="max-width:5px;Width:800px;'
                            'width:400.5px!important;width:20px;line-height:3px;'
                            'height:200px;height:300px;height:50%">text</div>', page)
    assert (page.width, page.height) == (400, 300)


def test_real_split_font_fallback_retries_only_missing_keys():
    fonts = {n: core.FontDef(n, "f", "ff" + n, "Arial", "normal", "normal") for n in "12"}
    for partial in (False, True):
        urls, warnings = [], []
        def get(url, *args, urls=urls, partial=partial, **kwargs):
            urls.append(url)
            keys = url.split("/")[-3]
            ok = "backup" in url or (partial and keys == "f1")
            response = mock.Mock(raw=None, status_code=200 if ok else 404)
            response.iter_content.return_value = [
                ("@font-face{font-family:f" + key + ";src:url(data:font/ttf;base64,AA==)}").encode()
                for key in keys.split(",")
            ]
            return response
        with mock.patch.object(network, "_http_get", side_effect=get):
            css = assets.fetch_font_css(set(fonts), fonts, "p", ["primary", "backup"],
                                      threading.Event(), warnings.append, retries=1)
        assert css.count("@font-face") == 2 and not warnings
        assert urls[-1].split("/")[-3] == ("f2" if partial else "f1,f2")


def test_interrupted_post_actions_preserve_target(tmp_path):
    import pytest
    first, second, target = [tmp_path / name for name in ("a.pdf", "b.pdf", "out.pdf")]
    _write_pdf(first, 1)
    _write_pdf(second, 1)
    target.write_bytes(b"existing")
    for action in [lambda: pdf_tools.extract_pdf_pages(first, target, "1"),
                   lambda: pdf_tools.merge_pdfs([first, second], target)]:
        with mock.patch.object(pdf_tools, "check_pdf_cancel", side_effect=core.CancelledError()), pytest.raises(core.CancelledError):
            action()
        assert target.read_bytes() == b"existing"
        assert not list(tmp_path.glob("*.part"))


def test_rotated_export_retains_visible_links_and_mixed_destinations(tmp_path):
    import pytest
    src, dst = tmp_path / "marked.pdf", tmp_path / "export.pdf"
    for rotation in (0, 90, 180, 270):
        with pymupdf.open() as doc:
            for i in range(3):
                page = doc.new_page(width=400 + 50*i, height=520 + 80*i)
                page.set_cropbox(pymupdf.Rect(16 + i, 30, 376 + 50*i, 476 + 80*i))
            for i, extra in enumerate(({"kind": pymupdf.LINK_GOTO, "page": 2,
                                             "to": pymupdf.Point(100, 220)},
                                       {"kind": pymupdf.LINK_URI, "uri": "https://example.org/"},
                                       {"kind": pymupdf.LINK_GOTO, "page": 1,
                                            "to": pymupdf.Point(10, 40)})):
                rect = pymupdf.Rect(30, 40 + 60*i, 95, 70 + 60*i)
                doc[0].draw_rect(rect, fill=(1, 0, 0))
                doc[0].insert_link({"from": rect, **extra})
            doc[0].set_rotation(rotation)
            doc[2].set_rotation((rotation + 90) % 360)
            doc.save(src)
        with pymupdf.open(src) as doc:
            expected = doc[0].get_links()
        for spec, index, target in (("1-3", 0, 2), ("3,1,3", 1, 0)):
            pdf_tools.extract_pdf_pages(src, dst, spec)
            with pymupdf.open(dst) as doc:
                page = doc[index]
                links = page.get_links()
                assert len(links) == (3 if index == 0 else 2)
                for actual, old in zip(links, expected, strict=False):
                    assert tuple(actual["from"]) == pytest.approx(tuple(old["from"]), abs=0.1)
                    assert page.rect.contains(actual["from"])
                assert links[0]["page"] == target
                assert tuple(links[0]["to"]) == pytest.approx(tuple(expected[0]["to"]), abs=0.1)
                assert links[1]["uri"] == "https://example.org/"


def test_merge_promotes_bookmarks_across_skipped_ancestors(tmp_path):
    a, empty, b, merged = [tmp_path / name for name in ("a.pdf", "e.pdf", "b.pdf", "out.pdf")]
    with pymupdf.open() as doc:
        doc.new_page()
        doc.new_page()
        doc.set_toc([[1, " ", 1], [2, "First", 2], [3, "  ", 1], [4, " ", 1],
                     [5, "Child", 1], [2, "Sibling", 2], [1, "Remote", -1],
                     [2, "Promoted", 1]])
        doc.save(a)
    _write_empty_pdf(empty)
    with pymupdf.open() as doc:
        doc.new_page()
        doc.set_toc([[i, str(i), 1] for i in range(1, 12)])
        doc.save(b)
    inputs = [a, empty, b]
    original = [p.read_bytes() for p in inputs]
    pdf_tools.merge_pdfs(inputs, merged)
    with pymupdf.open(merged) as doc:
        assert doc.get_toc() == [
            [1, "a", 1], [2, "First", 2], [3, "Child", 1], [2, "Sibling", 2],
            [2, "Promoted", 1], [1, "b", 3],
            *[[min(i + 1, 9), str(i), 3] for i in range(1, 12)],
        ]
    assert [p.read_bytes() for p in inputs] == original


def test_reviewed_merge_rechecks_sources_and_protects_skipped_paths(tmp_path):
    import pytest

    from scribd_dwlder.gui.merge_model import MergeCandidate, inspect_merge_selection

    a, b, alias, skipped, output = (tmp_path / name for name in (
        "a.pdf", "b.pdf", "alias.pdf", "skipped.pdf", "output.pdf",
    ))
    _write_pdf(a, 1, "First")
    _write_pdf(b, 1, "Second")
    alias.hardlink_to(a)
    skipped.write_bytes(b"Skip this invalid PDF")
    review = inspect_merge_selection(tuple(MergeCandidate(i, p.name, p, "Done")
                                          for i, p in enumerate((a, alias, b, skipped))))
    paths = tuple(source.path for source in review.sources)
    assert paths == (a, b)
    assert [reason for _, reason in review.skipped] == ["gui.merge_skip_duplicate", "gui.merge_skip_invalid"]
    with pytest.raises(core.DownloadError):
        pdf_tools.merge_reviewed_pdfs(paths, skipped, review.protected_paths)
    assert skipped.read_bytes() == b"Skip this invalid PDF"
    output.write_bytes(b"Previous output")
    b.unlink()
    _write_empty_pdf(b)
    with pytest.raises(core.DownloadError):
        pdf_tools.merge_reviewed_pdfs(paths, output, review.protected_paths)
    assert output.read_bytes() == b"Previous output"
    assert set(tmp_path.iterdir()) == {a, alias, b, skipped, output}
