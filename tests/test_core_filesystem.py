"""Filesystem transaction regressions for :mod:`scribd_dwlder.core`."""

from __future__ import annotations

import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

import pymupdf

from scribd_dwlder import core, filesystem, parsing, pdf, renderer


def _write_pdf(path: Path, page_count: int = 1) -> None:
    doc = pymupdf.open()
    try:
        for _ in range(page_count):
            doc.new_page(width=200, height=200)
        doc.save(str(path))
    finally:
        doc.close()


class CoreFilesystemTests(unittest.TestCase):
    def test_extract_accepts_source_at_legacy_part_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            output = root / "output.pdf"
            # This used to be deleted as output.pdf's predictable temp file.
            source = root / "output.pdf.part"
            _write_pdf(source, page_count=2)
            original = source.read_bytes()

            result = pdf.extract_pdf_pages(source, output, "2")

            self.assertEqual(result, output)
            self.assertEqual(source.read_bytes(), original)
            with pymupdf.open(output) as extracted:
                self.assertEqual(extracted.page_count, 1)

    def test_merge_rejects_output_aliasing_any_input(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            first = root / "first.pdf"
            second = root / "second.pdf"
            _write_pdf(first)
            _write_pdf(second)
            first_bytes = first.read_bytes()
            second_bytes = second.read_bytes()

            # Aliasing the last input verifies that every source is checked.
            with self.assertRaises(core.DownloadError):
                pdf.merge_pdfs([first, second], second)

            self.assertEqual(first.read_bytes(), first_bytes)
            self.assertEqual(second.read_bytes(), second_bytes)

    def test_merge_preserves_foreign_legacy_part(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            first = root / "first.pdf"
            second = root / "second.pdf"
            output = root / "merged.pdf"
            foreign_part = root / "merged.pdf.part"
            _write_pdf(first)
            _write_pdf(second)
            foreign_part.write_bytes(b"another operation's partial file")

            pdf.merge_pdfs([first, second], output)

            self.assertEqual(
                foreign_part.read_bytes(), b"another operation's partial file"
            )
            with pymupdf.open(output) as merged:
                self.assertEqual(merged.page_count, 2)

    def test_concurrent_direct_downloads_use_distinct_names(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            foreign_part = root / "Same title.pdf.part"
            foreign_part.write_bytes(b"keep me")
            both_assembling = threading.Barrier(2)
            template = root / "template.pdf"
            _write_pdf(template)
            content = template.read_bytes()

            def fake_fetch(url, doc_id, log, cancel, **kwargs):
                return "", url

            def fake_parse(html):
                page = core.Page(
                    num=1,
                    width=900,
                    height=1200,
                    orig_width=900,
                    orig_height=1200,
                    content_url="https://www.scribd.com/page/1",
                )
                return [page], {}, None, [], "Same title"

            def fake_assemble(path, pages, rendered, work_dir, title, cancel, progress, budget):
                both_assembling.wait(timeout=10)
                path.write_bytes(content)

            with (
                mock.patch.object(core, "_fetch_document_html", fake_fetch),
                mock.patch.object(parsing, "parse_document_html", fake_parse),
                mock.patch.object(renderer, "find_browser", return_value="mock-browser"),
                mock.patch.object(renderer, "_shared_browser_profile", return_value=root / "profile"),
                mock.patch.object(renderer, "_render_group", return_value={}),
                mock.patch.object(
                    core,
                    "_fetch_page_body",
                    return_value='<div class="newpage"><span>Page</span></div>',
                ),
                mock.patch.object(pdf, "_assemble_pdf", fake_assemble),
                ThreadPoolExecutor(max_workers=2) as executor,
            ):
                futures = [
                    executor.submit(
                        core.download_document,
                        "123",
                        root,
                        options=core.DownloadOptions(workers=1),
                    )
                    for _ in range(2)
                ]
                results = [future.result(timeout=15) for future in futures]

            self.assertEqual(
                {result.path.name for result in results},
                {"Same title.pdf", "Same title (2).pdf"},
            )
            self.assertEqual(foreign_part.read_bytes(), b"keep me")
            for result in results:
                with pymupdf.open(result.path) as downloaded:
                    self.assertEqual(downloaded.page_count, 1)
            owned_parts = [
                path
                for path in root.iterdir()
                if path.suffix == ".part" and path != foreign_part
            ]
            self.assertEqual(owned_parts, [])

    def test_download_late_collision_does_not_clobber_other_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            winner = root / "Collision.pdf"
            foreign_bytes = b"written by another process"

            def fake_fetch(url, doc_id, log, cancel, **kwargs):
                return "", url

            def fake_parse(html):
                page = core.Page(
                    num=1,
                    width=900,
                    height=1200,
                    orig_width=900,
                    orig_height=1200,
                    content_url="https://www.scribd.com/page/1",
                )
                return [page], {}, None, [], "Collision"

            def fake_assemble(path, pages, rendered, work_dir, title, cancel, progress, budget):
                _write_pdf(path)
                # Simulate another process winning the name after selection but
                # immediately before this operation publishes its completed PDF.
                winner.write_bytes(foreign_bytes)

            with (
                mock.patch.object(core, "_fetch_document_html", fake_fetch),
                mock.patch.object(parsing, "parse_document_html", fake_parse),
                mock.patch.object(renderer, "find_browser", return_value="mock-browser"),
                mock.patch.object(renderer, "_shared_browser_profile", return_value=root / "profile"),
                mock.patch.object(renderer, "_render_group", return_value={}),
                mock.patch.object(
                    core,
                    "_fetch_page_body",
                    return_value='<div class="newpage"><span>Page</span></div>',
                ),
                mock.patch.object(pdf, "_assemble_pdf", fake_assemble),
            ):
                result = core.download_document(
                    "123", root, options=core.DownloadOptions(workers=1)
                )

            self.assertEqual(winner.read_bytes(), foreign_bytes)
            self.assertEqual(
                result.path.resolve(),
                (root / "Collision (2).pdf").resolve(),
            )
            with pymupdf.open(result.path) as downloaded:
                self.assertEqual(downloaded.page_count, 1)


def test_unicode_filename_leaves_room_for_output_suffixes():
    name = filesystem.sanitize_filename("漢" * 120, "fallback")
    assert name == "漢" * 66
    assert len((name + " (5000).pdf").encode("utf-8")) < 255


if __name__ == "__main__":
    unittest.main()


def test_dangling_link_is_occupied_and_reservations_advance(tmp_path):
    import pytest
    link = tmp_path / "Title.pdf"
    try:
        link.symlink_to(tmp_path / "missing.pdf")
    except OSError:
        pytest.skip("No symlink support")
    reserved = set()
    for suffix in (2, 3):
        path = filesystem._unique_output_path(tmp_path, "Title", "123", reserved)
        try:
            assert path.name == f"Title ({suffix}).pdf"
        finally:
            filesystem._release_output_path(path)
    cancel = threading.Event()
    cancel.set()
    with pytest.raises(core.CancelledError):
        filesystem._unique_output_path(tmp_path, "Title", "123", reserved, cancel=cancel)
    assert link.is_symlink()
