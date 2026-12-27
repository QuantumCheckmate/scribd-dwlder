# Contributing

## Development setup

Python 3.10 or newer is required. Install the package and development tools in a virtual environment:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev,typing]"
```

On Linux/macOS, activate the environment with `source .venv/bin/activate` and install the system Tcl/Tk package if the GUI is needed. See [ARCHITECTURE.md](ARCHITECTURE.md) for component and trust-boundary details.

## Checks

Run all automated checks before committing:

```powershell
python -m pytest
python -m ruff check .
python -m mypy
python packaging/check_distributions.py
python -m coverage run -m pytest
python -m coverage report
```

The separate typing extra checks models, scheduling, public orchestration,
settings, GUI state and PDF worker calls against Python 3.10. Mypy follows local
imports but leaves third-party stubs outside the initial scope so platform-specific
native packages do not change the result. Extend the files list as modules are
typed. Keep checker dependencies out of the Windows release lock and bundles.

Both CI workflows run the same Ruff command. In addition to syntax and unused
names it checks import order, risky patterns such as late-bound loop variables,
built-in shadowing, comprehensions and Python 3.10 syntax. Review automatic
changes before committing. The launcher's interpreter diagnostic is intentional.

The test suite must remain deterministic and network-free. Use temporary directories, recorded HTML/JSONP fixtures, fake HTTP responses, and mocked browser processes. Do not make live Scribd downloads a prerequisite for CI. `tests/test_browser_integration.py` is the exception to browser mocking: it uses a local Chromium executable and static fixtures without external requests. Set `SCRIBD_REQUIRED_BROWSER=1` in release jobs so a missing browser fails rather than skips that coverage.

Ubuntu 3.12 runs the display-free suite with branch coverage and reports missing
lines and branches. The initial floor is 58% rounded to the nearest whole percent
(coverage.py precision 0), observed in Actions runs 52165501844, 52166054518 and
52166499571 with 14 conditional skips each. Review the skip list separately.
Raise the floor after repeatable improvement on this same job. Required Linux
Tk and Windows browser checks run separately and cannot be replaced by skips.

For real widget coverage, run `python -m pytest tests/test_gui_widgets.py` with
a display. These tests isolate settings and suppress clipboard access. On
headless Linux a virtual display can be supplied with `xvfb-run -a`.

## Test map

| Area | Focused tests under tests/ |
|---|---|
| Imports, commands and defaults | test_public_contract.py, test_cli.py, test_launcher.py, test_models.py |
| Download and storage | test_core_lifecycle.py, test_network_limits.py, test_core_filesystem.py, test_tempclean.py |
| Parsing and rendering | test_htmlsafe.py, test_core_security.py, test_browser_integration.py |
| PDF | test_pdfworker.py, test_pdf_fidelity.py, test_url_pdf_ranges.py |
| GUI | test_gui_state.py, test_gui_reliability.py, test_gui_widgets.py, test_i18n.py, test_settings.py |
| Packages | test_distribution.py, test_windows_packaging.py |

The distribution check compares the archive inventories, runs the extracted
suite and imports the installed wheel outside the checkout. The temporary
environment shares runtime dependencies and verifies each application module's
location. The Windows workflow also starts both themes and validates a generated
scan and text PDF in the build folder and again after unpacking the ZIP.

## Change guidelines

- Keep each commit focused on one behavioral or structural improvement.
- Add a regression test for every bug fix.
- Preserve Python 3.10 compatibility and the public core APIs used by the CLI and GUI.
- Keep Tk widget access on the Tk thread. Worker communication must include the appropriate run or operation ID.
- Treat all downloaded HTML, CSS, URLs, and images as untrusted input.
- Never introduce predictable shared temporary filenames or delete files not created by the current operation.
- Update all four locale catalogs when adding a user-facing message. Tests enforce key and placeholder parity.
- Update `README.md`, `ARCHITECTURE.md`, or both when behavior or architecture changes.

## Windows distribution

The source checkout remains the canonical runtime. Windows binaries are generated
with PyInstaller on 64-bit Windows; they do not add a second application
implementation. Use a clean environment and the constrained packaging tools:

```powershell
python -m pip install --require-hashes -r packaging/windows/requirements-release.lock
python -m pip install --no-deps -e ".[dev,packaging]"
python packaging/windows/build.py
python packaging/windows/smoke_test.py
python packaging/windows/validate_release.py --directory dist/windows
```

The builder creates a folder-based GUI distribution and a companion single-file
CLI under `dist/windows/`, collects runtime license texts, writes build
metadata, and creates a ZIP plus a detached SHA-256 checksum. The smoke test
launches both packaged executables with isolated AppData paths and verifies a
real GUI window, clean shutdown, and settings persistence without network access.
Build and smoke-test output is ignored by Git. Release dependencies are locked with hashes and native notice provenance is hash-checked; regenerate `requirements-release.lock` with pip-tools after a reviewed dependency update. Do not fetch native notices during a release build—review and commit updates to `packaging/windows/notices/` and `sources.json`.

To publish, update the application version and changelog, merge the tested source
to `main`, and push an annotated `vMAJOR.MINOR.PATCH` tag. The Windows workflow
builds and tests the exact tag, publishes the tested ZIP and checksum, and
rejects any tag that does not match the application version. GitHub also supplies
corresponding source archives with the release. Executables are not code-signed;
do not describe unknown-publisher warnings as an installation error.

## Manual verification

Some behavior cannot be covered reliably by offline CI. When changing rendering, browser lifecycle, or Tk interactions, also check as applicable:

- GUI startup with `python run.py` and `Scribd Downloader.vbs`.
- Cancel/retry, close while busy, pause/resume, and per-document cancellation.
- Text selection, page order, page dimensions, images, transparency, and PDF bookmarks.
- Edge and Chromium process cleanup after success, failure, timeout, and cancellation.
- A legally downloadable public Scribd fixture, without committing copyrighted output or personal browser data.
