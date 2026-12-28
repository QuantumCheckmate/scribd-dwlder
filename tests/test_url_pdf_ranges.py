"""Offline tests for URL, filename, PDF, and page-range helpers."""

import pymupdf
import pytest

from scribd_dwlder.core import (
    DownloadError,
    extract_pdf_pages,
    extract_scribd_links,
    normalize_scribd_url,
    parse_page_ranges,
    sanitize_filename,
)


@pytest.mark.parametrize(
    ("raw", "expected_url", "document_id"),
    [
        ("123456", "https://www.scribd.com/document/123456", "123456"),
        (
            "  <https://SCRIBD.COM/doc/204300289/My-Title>  ",
            "https://www.scribd.com/doc/204300289/My-Title",
            "204300289",
        ),
        (
            "http://ro.scribd.com/document/490121379/Title?secret=x#page=2",
            "https://ro.scribd.com/document/490121379/Title",
            "490121379",
        ),
        (
            "www.scribd.com/read/123456/title",
            "https://www.scribd.com/read/123456/title",
            "123456",
        ),
        (
            "https://www.scribd.com/embeds/987654/content",
            "https://www.scribd.com/embeds/987654/content",
            "987654",
        ),
    ],
)
def test_normalize_scribd_url(raw, expected_url, document_id):
    assert normalize_scribd_url(raw) == (expected_url, document_id)


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "not a Scribd link",
        "https://example.com/document/123456",
        "https://www.scribd.com/presentation/123456/title",
        "https://notscribd.com/document/123456/title",
        "https://scribd.com.evil.example/document/123456/title",
        "https://evil.example/?next=https://www.scribd.com/document/123456",
    ],
)
def test_normalize_scribd_url_rejects_invalid_or_lookalike_urls(raw):
    with pytest.raises(DownloadError):
        normalize_scribd_url(raw)


def test_review_links_tracks_duplicates_rejected_lines_and_prose():
    from scribd_dwlder.parsing import review_links

    existing = {"123"}
    draft = review_links(
        "123\n456\nNext (https://ro.scribd.com/doc/456/title), www.scribd.com/doc/789.\n"
        "bad link\n\n 123 456\nhttps://scribd.com/doc/oops", existing,
    )
    assert draft.links == ["https://www.scribd.com/document/456", "https://www.scribd.com/doc/789"]
    assert draft.duplicates == 2
    assert draft.rejected == ["bad link", " 123 456", "https://scribd.com/doc/oops"]
    assert existing == {"123"}


def test_extract_scribd_links_normalizes_orders_and_deduplicates():
    text = """First: (https://www.scribd.com/doc/111111/First),
https://ro.scribd.com/document/222222/Second?secret=x#top
222222
Not a bare id: 333333
444444
Duplicate: https://www.scribd.com/document/111111/Another-title
"""
    assert extract_scribd_links(text) == [
        "https://www.scribd.com/doc/111111/First",
        "https://ro.scribd.com/document/222222/Second",
        "https://www.scribd.com/document/444444",
    ]


def test_mixed_ids_and_links_preserve_first_seen_order():
    assert extract_scribd_links("123\nwww.scribd.com/doc/456\n789\nwww.scribd.com/doc/123") == [
        "https://www.scribd.com/document/123",
        "https://www.scribd.com/doc/456",
        "https://www.scribd.com/document/789",
    ]


def test_extract_scribd_links_accepts_multiple_links_on_one_line():
    text = (
        "https://www.scribd.com/doc/111111/One "
        "www.scribd.com/embeds/222222/content;"
    )
    assert extract_scribd_links(text) == [
        "https://www.scribd.com/doc/111111/One",
        "https://www.scribd.com/embeds/222222/content",
    ]


@pytest.mark.parametrize(
    "text",
    [
        "",
        None,
        "The number 123456 is not a whole-line document id.",
        "https://example.com/document/123456/title",
        "https://notscribd.com/document/123456/title",
        "https://scribd.com.evil.example/document/123456/title",
    ],
)
def test_extract_scribd_links_ignores_invalid_input(text):
    assert extract_scribd_links(text) == []


@pytest.mark.parametrize(
    ("title", "fallback", "expected"),
    [
        ("  A &amp; B  ", "fallback", "A & B"),
        ("Report.PDF  ", "fallback", "Report"),
        ('  bad<>:"/\\|?*name  ', "fallback", "bad name"),
        ("one\n two\tthree", "fallback", "one two three"),
        ("  ...  ", "fallback", "fallback"),
        ("\x00\x01", "document-123", "document-123"),
        ("CON", "fallback", "_CON"),
        ("com1.report", "fallback", "_com1.report"),
        ("COM10", "fallback", "COM10"),
        ("  .hidden.  ", "fallback", "hidden"),
        ("Café Și manual", "fallback", "Café Și manual"),
    ],
)
def test_sanitize_filename(title, fallback, expected):
    assert sanitize_filename(title, fallback) == expected


def test_sanitize_filename_limits_length_and_trims_truncation():
    result = sanitize_filename("x" * 119 + " . " + "tail", "fallback")
    assert len(result) <= 120
    assert result == result.rstrip(" .")
    assert result


def test_sanitize_filename_applies_reserved_name_rule_to_fallback():
    assert sanitize_filename("...", "NUL") == "_NUL"


@pytest.mark.parametrize(
    ("spec", "page_count", "expected"),
    [
        ("1", 5, [0]),
        ("1-3,5,8-", 10, [0, 1, 2, 4, 7, 8, 9]),
        ("-3", 5, [0, 1, 2]),
        (" 2 - 4 , 1 ", 5, [1, 2, 3, 0]),
        ("3,1-2,3", 3, [2, 0, 1, 2]),
        ("5-5", 5, [4]),
    ],
)
def test_parse_page_ranges_returns_zero_based_indices(spec, page_count, expected):
    assert parse_page_ranges(spec, page_count) == expected


@pytest.mark.parametrize(
    "spec",
    [
        "", "   ", ",", "1,,2", ",1", "1,", "-", "1-2-3",
        "3-1", "0", "6", "1-6", "7-", "1.5", "one", "1;a",
    ],
)
def test_parse_page_ranges_rejects_empty_malformed_or_out_of_bounds_specs(spec):
    with pytest.raises(DownloadError):
        parse_page_ranges(spec, 5)


def make_pdf(path, page_count=5):
    document = pymupdf.open()
    try:
        for number in range(1, page_count + 1):
            page = document.new_page()
            page.insert_text((72, 72), f"Page {number}")
        document.set_metadata({"title": "Source title", "author": "Test author"})
        document.save(str(path))
    finally:
        document.close()


def test_extract_pdf_pages_preserves_selection_order_and_metadata(tmp_path):
    source = tmp_path / "source.pdf"
    output = tmp_path / "nested" / "selected.pdf"
    make_pdf(source)
    result = extract_pdf_pages(source, output, "4,1-2,4")
    assert result == output
    assert output.is_file()
    assert not output.with_name(output.name + ".part").exists()
    with pymupdf.open(str(output)) as exported:
        assert [page.get_text().strip() for page in exported] == [
            "Page 4", "Page 1", "Page 2", "Page 4"
        ]
        assert exported.metadata["title"] == "Source title"
        assert exported.metadata["author"] == "Test author"


def test_extract_pdf_pages_honors_title_override(tmp_path):
    source = tmp_path / "source.pdf"
    output = tmp_path / "selected.pdf"
    make_pdf(source, page_count=2)
    extract_pdf_pages(source, output, "2", title="Selected pages")
    with pymupdf.open(str(output)) as exported:
        assert exported.page_count == 1
        assert exported.metadata["title"] == "Selected pages"


def test_invalid_export_preserves_existing_output_and_cleans_part_file(tmp_path):
    source = tmp_path / "source.pdf"
    output = tmp_path / "selected.pdf"
    make_pdf(source)
    output.write_bytes(b"existing output")
    with pytest.raises(DownloadError):
        extract_pdf_pages(source, output, "99")
    assert output.read_bytes() == b"existing output"
    assert not output.with_name(output.name + ".part").exists()


def test_extract_pdf_pages_rejects_missing_source(tmp_path):
    with pytest.raises(DownloadError):
        extract_pdf_pages(tmp_path / "missing.pdf", tmp_path / "out.pdf", "1")


def test_large_mixed_paste_keeps_first_spelling_and_order():
    ids = range(6000, 1000, -1)
    lines = [f"Read https://scribd.com/doc/{n}/Title.\n{n}\nhttps://scribd.com/read/{n}" for n in ids]
    assert extract_scribd_links("\n".join(lines)) == [
        f"https://www.scribd.com/doc/{n}/Title" for n in ids
    ]
