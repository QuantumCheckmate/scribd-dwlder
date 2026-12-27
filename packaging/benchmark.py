"""Offline comparison. Run with a checkout path and optional repetition count."""

import io
import json
import os
import statistics
import sys
import tempfile
import threading
import time
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import psutil
import pymupdf
from PIL import Image


def noop(*args, **kwargs):
    pass


def run(root, repeats):
    os.chdir(root)
    sys.path.insert(0, str(root))
    from scribd_dwlder import core, gui, gui_state, pdfworker

    assert Path(core.__file__).resolve().parent.parent == root
    network = getattr(core, "network", core)
    renderer = getattr(core, "renderer", core)
    pdf = getattr(core, "pdf", core)
    browser = os.environ.get("BENCHMARK_BROWSER")
    scans_only = os.environ.get("BENCHMARK_SCANS_ONLY") == "1"
    if not scans_only:
        assert core.find_browser(browser)
    reuse = os.environ.get("BENCHMARK_REUSE_PROFILE") == "1"
    browser_print = renderer._run_browser_print

    def print_page(html, output, executable, profile_dir, *args, **kwargs):
        if not reuse:
            profile_dir = Path(tempfile.mkdtemp(dir=profile_dir))
        return browser_print(html, output, executable, profile_dir, *args, **kwargs)

    samples = defaultdict(list)
    process = psutil.Process()
    ids = range(10000, 15000)
    paste = "\n".join(f"{i}\nref https://www.scribd.com/doc/{i}" for i in ids)
    records = [{"id": i, "url": str(i), "status": "Running"} for i in ids]
    picture = io.BytesIO()
    Image.new("RGB", (400, 300), "blue").save(picture, "JPEG")
    scan = '<img width="400" height="300" src="https://www.scribd.com/scan.jpg">'
    assemble = pdf._assemble_pdf.__wrapped__
    native_threads = set()

    @pdfworker.pdf_worker
    def measured_assembly(*args, **kwargs):
        native_threads.add(threading.get_ident())
        return assemble(*args, **kwargs)

    def measure(name, start, *extra):
        elapsed = (time.perf_counter() - start) * 1000
        samples[name].append((elapsed, *extra))

    def document(folder, label, count, copies, profile):
        folder.mkdir()
        bodies = {}
        metadata = []
        calls = []
        sizes = []
        for i in range(1, count + 1):
            width, height = (400, 300) if i % 2 else (320, 240)
            body = scan if copies > 1 else (
                f'<div class="newpage" style="width:{width}px;height:{height}px">'
                f'Marker {i}</div>'
            )
            bodies[str(i)] = f"window.page_callback({json.dumps([body])});".encode()
            metadata.append(f'docManager.addPage({{pageNum:{i}, origWidth:400, origHeight:300, '
                            f'contentUrl:"https://www.scribd.com/{i}"}});')

        def get(url, *args, **kwargs):
            key = url.rsplit("/", 1)[-1]
            calls.append(key)
            data = picture.getvalue() if key == "scan.jpg" else bodies[key]
            return SimpleNamespace(status_code=200, headers={}, close=noop, iter_content=lambda **kw: [data])

        def cleanup(path):
            sizes.append(sum(p.stat().st_size for p in path.rglob("*") if p.is_file()))
            return remove(path)

        remove = core.rmtree_force
        with (
            patch.object(core, "_fetch_document_html", return_value=("".join(metadata), "")),
            patch.object(network, "_http_get", get),
            patch.object(renderer, "_shared_browser_profile", return_value=profile),
            patch.object(renderer, "_run_browser_print", wraps=print_page) as launch,
            patch.object(pdf, "_assemble_pdf", measured_assembly),
            patch.object(core, "rmtree_force", cleanup),
        ):
            start = time.perf_counter()
            summary = core.download_documents([str(123 + i) for i in range(copies)], folder,
                                              core.DownloadOptions(browser_path=browser))
            measure(label, start, sum(sizes), len(calls), launch.call_count)
        assert summary.ok, summary.failed
        assert len(native_threads) == 1 and len(sizes) == copies
        assert len(calls) == count * copies + (copies if copies > 1 else 0)
        assert calls.count("scan.jpg") == (copies if copies > 1 else 0)
        assert launch.call_count == (0 if copies > 1 else (count + 39) // 40)
        assert len(list(folder.iterdir())) == copies
        for item in summary.items:
            with pymupdf.open(item.result.path) as doc:
                assert len(doc) == count
                for i, page in enumerate(doc, 1):
                    dims = (300, 225) if copies > 1 or i % 2 else (240, 180)
                    assert (round(page.rect.width), round(page.rect.height)) == dims
                    if copies > 1:
                        assert page.get_pixmap().pixel(100, 100)[2] > 220
                        assert page.get_images()[0][2:4] == (400, 300)
                    else:
                        assert page.get_text().strip() == f"Marker {i}"
        assert not process.children(recursive=True)

    @contextmanager
    def workspace():
        profiles = Path(__file__).resolve().parents[1] / ".test-profiles"
        profiles.mkdir(exist_ok=True)
        path = Path(tempfile.mkdtemp(dir=profiles))
        try:
            yield path
        finally:
            for _ in range(12):
                core.rmtree_force(path)
                if not path.exists():
                    break
                time.sleep(0.25)
            else:
                raise RuntimeError(f"Profile cleanup failed at {path}")

    for trial in range(repeats):
        for _ in range(3):
            start = time.perf_counter()
            links = core.extract_scribd_links(paste)
            measure("paste", start)
            assert [int(url.rsplit("/", 1)[1]) for url in links] == list(ids)
            app = gui.ScribdDownloaderGUI.__new__(gui.ScribdDownloaderGUI)
            app.tree = SimpleNamespace(insert=noop)
            app.queue_state = gui_state.QueueState()
            app._append_log_key = app._set_status_key = app._refresh_task_row = noop
            app._task_dest_display = app._task_filename_display = noop
            start = time.perf_counter()
            restored = app._restore_queue(records)
            measure("restore", start)
            assert restored == len(records) and all(t.status == "Pending" for t in app.tasks)
        with workspace() as folder:
            cancel = threading.Event()
            stamp = []

            def stop(*args, event=cancel, times=stamp):
                if not times:
                    times.append(time.perf_counter())
                    event.set()

            with patch.object(core, "_fetch_document_html", side_effect=core.CancelledError):
                result = core.download_documents(["123", "124"], folder, progress=stop,
                                                 cancel_event=cancel)
            assert result.cancelled and len(result.cancelled_items) == 2
            measure("cancel", stamp[0])
            profile = folder / "profile"
            document(folder / "scans", "2 x 20 scans", 20, 2, profile)
            if scans_only:
                continue
            document(folder / "cold", "40 cold", 40, 1, profile)
            for n in (39, 40, 41):
                kind = "warm" if reuse else "fresh"
                document(folder / str(n), f"{n} {kind}", n, 1, profile)
            print("Completed trial", trial + 1, flush=True)
    print("Median ms, temporary bytes, asset requests, browser launches")
    for label, rows in samples.items():
        print(label, [round(statistics.median(col), 3) for col in zip(*rows, strict=True)])
    print("Peak Python working set in bytes", process.memory_info().peak_wset)
    print("Native assembly threads", len(native_threads))


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(), int(sys.argv[2]) if len(sys.argv) > 2 else 3)
