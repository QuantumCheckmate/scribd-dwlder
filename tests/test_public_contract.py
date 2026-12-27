"""Public API baseline taken at 1.2.3, independent of private module layout."""

import inspect
import subprocess
import sys
import threading
from dataclasses import asdict

import scribd_dwlder as package
from scribd_dwlder import cli, core, gui, models
from scribd_dwlder.pdfworker import pdf_worker

EXPORTS = [
    "APP_NAME",
    "BatchDownloadItem",
    "BatchDownloadSummary",
    "CancelledError",
    "DownloadError",
    "DownloadJob",
    "DownloadOptions",
    "DownloadResult",
    "download_document",
    "download_documents",
    "find_browser",
    "normalize_scribd_url",
]
SIGNATURES = {
    "decode_jsonp": "(text)",
    "default_download_dir": "()",
    "download_document": "(url_text, output_dir, options=None, progress=None, log=None, "
    "cancel_event=None, reserved_names=None, output_name=None)",
    "download_documents": "(jobs, output_dir=None, options=None, progress=None, log=None, "
    "status=None, item_progress=None, cancel_event=None, "
    "pause_event=None, item_cancel_events=None)",
    "download_image": "(url, temp_dir, cancel, retries=3, timeout=60, max_bytes=134217728, "
    "budget=None, temp_budget=None)",
    "export_pages_auto": "(source, page_spec, reserved)",
    "extract_image_urls": "(body_html)",
    "extract_pdf_pages": "(source, output_path, page_spec, title=None)",
    "extract_scribd_links": "(text)",
    "fetch_font_css": "(used_ids, fonts, prefix, hosts, cancel, log, retries=3, timeout=60, "
    "max_bytes=134217728, budget=None)",
    "find_browser": "(explicit=None)",
    "merge_pdfs": "(paths, output_path, title=None)",
    "normalize_image_url": "(raw, base_url='https://www.scribd.com/')",
    "normalize_scribd_url": "(text)",
    "parse_document_html": "(html)",
    "parse_page_ranges": "(spec, page_count)",
    "rewrite_images": "(body_html, downloaded)",
    "sanitize_filename": "(title, fallback)",
}
DEFAULTS = {
    "batch_size": 40,
    "browser_path": None,
    "keep_temp": False,
    "max_document_bytes": 536870912,
    "max_pages": 5000,
    "max_parallel": 2,
    "max_response_bytes": 134217728,
    "max_temp_bytes": 1073741824,
    "render_timeout": 300,
    "retries": 3,
    "timeout": 60,
    "workers": 8,
}
FLAGS = [
    "--batch-size",
    "--browser",
    "--dest",
    "--help",
    "--keep-temp",
    "--lang",
    "--merge",
    "--name",
    "--output",
    "--pages",
    "--parallel",
    "--quiet",
    "--version",
    "--workers",
    "-h",
    "-l",
    "-o",
]


def test_entry_points_and_defaults():
    assert package.__all__ == EXPORTS
    for name in EXPORTS:
        assert getattr(package, name) is getattr(core, name)
        if hasattr(models, name):
            assert getattr(core, name) is getattr(models, name)
    assert callable(gui.main) and callable(gui.ScribdDownloaderGUI)
    assert asdict(core.DownloadOptions()) == DEFAULTS
    assert sorted(s for a in cli.build_parser()._actions for s in a.option_strings) == FLAGS
    for name, expected in SIGNATURES.items():
        signature = inspect.signature(getattr(core, name))
        bare = signature.replace(
            parameters=[
                p.replace(annotation=inspect.Parameter.empty) for p in signature.parameters.values()
            ],
            return_annotation=inspect.Signature.empty,
        )
        assert str(bare) == expected, name


def test_lightweight_imports():
    subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, scribd_dwlder as p; "
            "assert 'scribd_dwlder.core' not in sys.modules; "
            "from scribd_dwlder import cli; assert 'tkinter' not in sys.modules",
        ],
        check=True,
        timeout=30,
    )


def test_nested_worker_returns_on_the_same_thread():
    identity = pdf_worker(threading.get_ident)

    @pdf_worker
    def nested():
        return identity(), threading.get_ident()

    inner, outer = nested()
    assert inner == outer != threading.get_ident()


def test_batch_adapter_preserves_order_and_indices(tmp_path, monkeypatch):
    indices = set()

    def single(url, destination, **kwargs):
        kwargs["progress"](20, "running")
        return core.DownloadResult(destination / "sample.pdf", url, 1, 0.0, 1, 0)

    monkeypatch.setattr(core, "download_document", single)
    summary = core.download_documents(
        ["456", "123"], tmp_path, item_progress=lambda index, *_: indices.add(index)
    )
    assert [item.url.rsplit("/", 1)[-1] for item in summary.succeeded] == ["456", "123"]
    assert indices == {1, 2}
