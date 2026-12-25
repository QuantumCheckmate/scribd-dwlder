# Contributing

## Development setup

Python 3.10 or newer is required. Install the package and development tools in a virtual environment:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
```

On Linux/macOS, activate the environment with `source .venv/bin/activate` and install the system Tcl/Tk package if the GUI is needed. See [ARCHITECTURE.md](ARCHITECTURE.md) for component and trust-boundary details.

## Checks

Run all automated checks before committing:

```powershell
python -m pytest
python -m ruff check .
```

The test suite must remain deterministic and network-free. Use temporary directories, recorded HTML/JSONP fixtures, fake HTTP responses, and mocked browser processes. Do not make live Scribd downloads a prerequisite for CI.

## Change guidelines

- Keep each commit focused on one behavioral or structural improvement.
- Add a regression test for every bug fix.
- Preserve Python 3.10 compatibility and the public core APIs used by the CLI and GUI.
- Keep Tk widget access on the Tk thread. Worker communication must include the appropriate run or operation ID.
- Treat all downloaded HTML, CSS, URLs, and images as untrusted input.
- Never introduce predictable shared temporary filenames or delete files not created by the current operation.
- Update all four locale catalogs when adding a user-facing message. Tests enforce key and placeholder parity.
- Update `README.md`, `ARCHITECTURE.md`, or both when behavior or architecture changes.

## Manual verification

Some behavior cannot be covered reliably by offline CI. When changing rendering, browser lifecycle, or Tk interactions, also check as applicable:

- GUI startup with `python run.py` and `Scribd Downloader.vbs`.
- Cancel/retry, close while busy, pause/resume, and per-document cancellation.
- Text selection, page order, page dimensions, images, transparency, and PDF bookmarks.
- Edge and Chromium process cleanup after success, failure, timeout, and cancellation.
- A legally downloadable public Scribd fixture, without committing copyrighted output or personal browser data.
