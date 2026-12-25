# Scribd PDF Downloader

A simple GUI (and command-line) tool that saves public Scribd documents as
high-quality PDF files.

- Works with `https://www.scribd.com/doc/…`, `https://www.scribd.com/document/…`
  and locale links such as `https://ro.scribd.com/document/…`.
- Text-based pages are rendered with your installed Microsoft Edge or Google
  Chrome, so text stays sharp and selectable and embedded fonts are preserved.
- Scanned/image-only pages are placed directly into the PDF at full quality
  (no screenshotting, no recompression).
- Mixed documents (scans with a text layer, photo pages, tables, white text on
  dark images, etc.) are supported.

## Requirements

- Python 3.10+ (tested with Python 3.12 on Windows)
- [curl_cffi](https://pypi.org/project/curl-cffi/), [PyMuPDF](https://pypi.org/project/PyMuPDF/), `requests` and `Pillow`
- Microsoft Edge or Google Chrome (preinstalled on Windows) for documents with
  a text layer. Image-only documents do not need a browser.

Install the Python packages:

```powershell
pip install -r requirements.txt
```

## Using the GUI

Double-click **`Scribd Downloader.vbs`** (it launches the GUI without any
console window) or run:

```powershell
pythonw run.py
```

If you prefer to use `python run.py` from a terminal, that works too and shows
startup errors in the terminal.

1. Paste a Scribd link into **Document link** (or press **Paste**).
2. Choose where the PDF should be saved (defaults to your Downloads folder).
3. Click **Download PDF**.
4. When it finishes, use **Open PDF** or **Open Folder**.

The GUI uses a dark theme by default. Use the **Dark theme** switch in the
top-right corner to toggle between dark and light appearance at any time,
including while a download is running.

Progress, page counts and errors are shown in the Activity panel. A download
can be cancelled at any time; incomplete PDFs are removed.

## Using the command line

```powershell
# simple
python -m scribd_dwlder "https://www.scribd.com/doc/204300289/Title"

# choose an output folder
python -m scribd_dwlder "https://ro.scribd.com/document/490121379/Title" -o "D:\Books"

# options
python -m scribd_dwlder --help
```

Useful options: `--browser PATH` (choose Edge/Chrome explicitly), `--workers N`
(concurrent downloads, default 8), `--batch-size N` (pages per browser render
pass, default 20), `--keep-temp` (keep temporary files for debugging), `--quiet`.

## Troubleshooting

- **"Scribd returned a bot challenge page"** – wait a moment and try again;
  Scribd occasionally rate-limits requests.
- **Browser not found** – install Edge or Chrome, or set the
  `SCRIBD_BROWSER` environment variable to the full path of
  `msedge.exe` / `chrome.exe` (or pass `--browser`).
- **Private / removed document** – the tool only works with publicly viewable
  Scribd documents. Pages that Scribd itself shows as blurred previews are
  reproduced as Scribd provides them.
- **Output file name** – the document title is used and made safe for Windows.
  If a file with that name already exists, ` (2)`, ` (3)`, … is appended instead
  of overwriting it.

## Notes

- Rendering reuses a browser profile under
  `%LOCALAPPDATA%\ScribdPDFDownloader\` (Linux/macOS: user cache directory), so
  repeated downloads are fast. It contains no personal browsing data.
- Only download documents you have the right to save.
