"""Entry point for the packaged Windows command-line executable."""

import sys
import tempfile
import threading
from pathlib import Path

from scribd_dwlder import pdf, renderer
from scribd_dwlder.cli import main


def offline_pdf() -> bytes:
    """Exercise the frozen native stack without accepting any user input."""
    from PIL import Image

    from scribd_dwlder import core

    browser = renderer.find_browser()
    if not browser:
        raise RuntimeError("Offline PDF check requires a Chromium browser")
    with tempfile.TemporaryDirectory(prefix="scribd_smoke_") as temp:
        root = Path(temp)
        cancel = threading.Event()
        (root / "fonts.css").write_text("", encoding="utf-8")
        scan = core.Page(1, 320, 240, 320, 240, None)
        scan.local_images = ["scan.png"]
        Image.new("RGB", (320, 240), "blue").save(root / "scan.png")
        page = core.Page(2, 400, 300, 400, 300, None)
        page.body_html = core.sanitize_page_html(
            '<div class="newpage" style="width:400px;height:300px">Offline PDF marker</div>'
        )
        rendered = renderer._render_group([page], "smoke", root, browser, root / "profile",
                                      cancel, core.DownloadOptions(render_timeout=60))
        result = root / "fixture.pdf"
        pdf._assemble_pdf(result, [scan, page], rendered, root, "Offline", cancel, lambda *_: None)
        return result.read_bytes()


if __name__ == "__main__":
    if sys.argv[1:] == ["--offline-pdf-smoke"]:
        sys.stdout.buffer.write(offline_pdf())
    else:
        raise SystemExit(main())
