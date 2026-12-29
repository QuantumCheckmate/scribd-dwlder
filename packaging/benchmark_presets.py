"""Compare GUI performance presets with generated scans and text pages offline."""

import io
import json
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import psutil
import pymupdf
from PIL import Image


def run(root: Path, repeats: int) -> None:
    sys.path.insert(0, str(root))
    from scribd_dwlder import core, network, renderer

    assert core.find_browser(), "A local Chromium browser is required"
    parent = psutil.Process()
    image = io.BytesIO()
    Image.new("RGB", (720, 960), (30, 90, 210)).save(image, "JPEG")
    bodies = {"scan.jpg": image.getvalue()}
    metadata = []
    for page in range(1, 49):
        metadata.append(f'docManager.addPage({{pageNum:{page}, origWidth:720, origHeight:960, '
                        f'contentUrl:"https://www.scribd.com/{page}"}});')
        markup = ('<img width="720" height="960" src="https://www.scribd.com/scan.jpg">'
                  if page % 2 else f'<div class="newpage" style="width:720px;height:960px">Marker {page}</div>')
        bodies[str(page)] = f"window.page_callback({json.dumps([markup])});".encode()

    def fetch(url, *_args, **_kwargs):
        data = bodies[url.rsplit("/", 1)[-1]]
        time.sleep(0.003)
        return SimpleNamespace(status_code=200, headers={}, close=lambda: None,
                               iter_content=lambda **_: [data])

    def sample(stop, peak):
        while not stop.is_set():
            total = 0
            for process in [parent, *parent.children(recursive=True)]:
                try:
                    total += process.memory_info().rss
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
            peak[0] = max(peak[0], total)
            stop.wait(0.05)

    presets = ((2, 8, 40), (1, 4, 20))
    results = {preset: [] for preset in presets}
    print("Summed process-tree RSS, samples every 50 ms", flush=True)
    for trial in range(repeats + 1):
        for parallel, workers, pages in (presets if trial % 2 == 0 else presets[::-1]):
            folder = Path(tempfile.mkdtemp(prefix="scribd-presets-"))
            try:
                options = core.DownloadOptions(max_parallel=parallel, workers=workers, batch_size=pages)
                stop, peak = threading.Event(), [0]
                monitor = threading.Thread(target=sample, args=(stop, peak))
                browser_print = renderer._run_browser_print

                def print_with_isolated_profile(
                    html, pdf, browser, _profile, *args, scratch=folder, render=browser_print, **kwargs,
                ):
                    path = Path(tempfile.mkdtemp(dir=scratch))
                    return render(html, pdf, browser, path, *args, **kwargs)

                with (patch.object(core, "_fetch_document_html", return_value=("".join(metadata), "")),
                      patch.object(network, "_http_get", side_effect=fetch),
                      patch.object(renderer, "_shared_browser_profile", return_value=folder / "lease"),
                      patch.object(renderer, "_run_browser_print", side_effect=print_with_isolated_profile)):
                    start = time.perf_counter()
                    monitor.start()
                    try:
                        summary = core.download_documents(["111", "222"], folder, options)
                    finally:
                        stop.set()
                        monitor.join()
                    elapsed = time.perf_counter() - start
                assert summary.ok, summary.failed
                for item in summary.succeeded:
                    with pymupdf.open(item.result.path) as pdf:
                        assert len(pdf) == 48
                        for number, page in enumerate(pdf, start=1):
                            if number % 2:
                                assert page.get_images()
                            else:
                                assert f"Marker {number}" in page.get_text()
                peak_mib = peak[0] / (1024 ** 2)
                print(trial, (parallel, workers, pages), round(elapsed, 2), round(peak_mib, 1), flush=True)
                if trial:
                    results[(parallel, workers, pages)].append((elapsed, peak_mib))
            finally:
                core.rmtree_force(folder)
    for preset, rows in results.items():
        print(preset, "median seconds/MiB", [round(statistics.median(col), 2) for col in zip(*rows, strict=True)])


if __name__ == "__main__":
    run(Path(__file__).resolve().parents[1], int(sys.argv[1]) if len(sys.argv) > 1 else 3)
