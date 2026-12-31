# Contributing

## Development setup

Use Python 3.10 or newer with Tcl/Tk support. Some tests import Tk even on
machines without a display. On Ubuntu, CI installs `python3-tk`, `xvfb` and
`xauth`. Install a Chromium-based browser such as Edge, Chrome, Chromium or Brave
for the offline rendering tests.

Run commands from the repository root. If you are reading the Windows bundle,
use the source revision in `BUILD-INFO.json` to find the matching checkout.
The source links below point to the main branch.

In PowerShell, create and activate a virtual environment with the Python
interpreter you want to test.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

On Linux or macOS, use `python3 -m venv .venv` and `source .venv/bin/activate`.
In either shell, install the editable package with both sets of developer tools.

```sh
python -m pip install --upgrade pip
python -m pip install -c constraints.txt -e ".[dev,typing]"
```

[pyproject.toml](https://github.com/QuantumCheckmate/scribd-dwlder/blob/main/pyproject.toml) defines the extras and tool settings.
`dev` provides pytest, coverage, Ruff and build. `typing` adds mypy. Keep
[constraints.txt](https://github.com/QuantumCheckmate/scribd-dwlder/blob/main/constraints.txt) aligned with the supported versions.
See [ARCHITECTURE.md](ARCHITECTURE.md) for component boundaries and data flow.

## Checks

Start with the [focused tests](#test-map) for your change. Before committing,
run these checks and review skips in the pytest summary. For branch coverage,
replace the plain pytest run with the [coverage step](#continuous-integration).

```sh
python -m ruff check .
python -m mypy
python -m pytest
python -m scribd_dwlder --version
scribd-downloader --version
python packaging/check_distributions.py
git diff --check
```

**Run Tk suites serially.** Use one pytest process at a time on a display.
Avoid parallel workers and overlapping GUI runs, including coverage runs and
`check_distributions.py`. That script runs pytest again from the extracted
source distribution. It also checks both archives, installs the wheel in a
temporary environment and verifies module locations and both CLI entry points
outside the checkout. The isolated build may need to fetch build dependencies.

Keep tests independent of external services. Use temporary directories,
isolated settings, recorded HTML or JSONP, fake responses and local fixtures.
Mock browser processes for unit tests. The integration tests use a disposable
browser profile and local content. The Windows packaging tests also exercise a
generated PDF when a browser is available.

### Continuous integration

The [Tests workflow](https://github.com/QuantumCheckmate/scribd-dwlder/blob/main/.github/workflows/tests.yml) runs on pushes, pull requests
and manual dispatch. Its six matrix jobs install `.[dev]` with constraints and
run Ruff, pytest, both CLI version checks and the distribution check.

| Runner | Python | Test environment |
|---|---|---|
| Windows | 3.10, 3.12 | Requires a working Tk display |
| Ubuntu | 3.10, 3.14 | No virtual display, so widget tests can skip |
| Ubuntu | 3.12 | Xvfb with required Tk and branch coverage |
| macOS | 3.12 | Standard pytest run |

A seventh job installs `.[typing]` on Ubuntu with Python 3.12 and runs mypy
against Python 3.10. Its configured scope covers `models.py`, `batch.py`,
`core.py`, `settings.py`, `gui_state.py` and `pdfworker.py`. Extend the mypy
`files` list as more modules gain type coverage. Both workflows run Ruff with
the Python 3.10 target. The `run.py` exception preserves its interpreter check.

To reproduce the Ubuntu 3.12 coverage step, run this block in a Linux shell.
The report includes branches in `scribd_dwlder` and enforces a 58% minimum
at whole-percent precision. A missing display fails this run.

```sh
SCRIBD_REQUIRE_TK=1 xvfb-run -a -s "-screen 0 1600x1200x24" python -m coverage run -m pytest
python -m coverage report --fail-under=58
```

## Test map

Pytest discovers these 39 files under [tests/](https://github.com/QuantumCheckmate/scribd-dwlder/tree/main/tests). The eight files in the
Tk rows create windows. Run them serially on a real or virtual display.

| Area | Test files |
|---|---|
| Public API, imports, models and defaults | `test_public_contract.py`, `test_models.py` |
| CLI arguments and GUI launchers | `test_cli.py`, `test_launcher.py` |
| Scheduling, cancellation and item results | `test_core_lifecycle.py`, `test_item_results.py` |
| Output collisions and temporary file cleanup | `test_core_filesystem.py`, `test_tempclean.py` |
| Host validation, redirects and response limits | `test_core_security.py`, `test_network_limits.py` |
| HTML and CSS sanitization, local browser rendering | `test_htmlsafe.py`, `test_browser_integration.py` |
| URLs, page ranges, PDF worker and rendering fidelity | `test_url_pdf_ranges.py`, `test_pdfworker.py`, `test_pdf_fidelity.py` |
| Export order, merge policy and PDF action setup | `test_pdf_sequence.py`, `test_gui_pdf_actions_dialog.py` |
| Activity history, redaction and translations | `test_activity.py`, `test_i18n.py` |
| Settings migration, privacy and autosave | `test_settings.py`, `test_gui_settings_autosave.py` |
| Queue state, worker events and display labels | `test_gui_state.py`, `test_gui_reliability.py`, `test_gui_presentation.py` |
| Queue order, bulk names and staging | `test_gui_queue_actions.py`, `test_gui_staging.py` |
| Queue transfer format, conflicts and profile protection | `test_gui_queue_transfer.py`, `test_gui_d06_review.py` |
| Destination validation | `test_gui_destination_validation.py` |
| Source archives and Windows packages | `test_distribution.py`, `test_windows_packaging.py` |
| Tk windows, preferences and destination checks | `test_gui_widgets.py`, `test_gui_destination_widgets.py` |
| Tk filters, priority and bulk names | `test_gui_queue_filter.py`, `test_gui_priority_widgets.py` |
| Tk import review, export and staged work | `test_gui_queue_transfer_widgets.py`, `test_gui_staging_widgets.py` |
| Tk PDF actions and batch recovery across restarts | `test_gui_pdf_actions_widgets.py`, `test_gui_batch_journeys.py` |

### Focused examples

For a change to page export or merge order, check the CLI, GUI PDF sequence
and dialog configuration without opening a window.

```sh
python -m pytest -q tests/test_cli.py tests/test_pdf_sequence.py tests/test_gui_pdf_actions_dialog.py
```

For a change to queue priority or autosave, run the related checks together
on a desktop. On headless Linux, use the Xvfb prefix from the coverage step.

```sh
python -m pytest -q tests/test_gui_priority_widgets.py tests/test_gui_settings_autosave.py
```

For rendering changes, set `SCRIBD_REQUIRED_BROWSER=1` to turn a missing
browser skip into a failure. This example uses a POSIX shell. The Windows
build below shows the PowerShell equivalent.

```sh
SCRIBD_REQUIRED_BROWSER=1 python -m pytest -q tests/test_browser_integration.py
```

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

PyInstaller bundles the GUI and a single-file CLI in the same folder.
**Preserve earlier builds before running the builder.** It deletes the existing
`dist/windows/ScribdPDFDownloader` folder and replaces files under `dist/windows`,
including the ZIP and checksum for the same version. Keep archives you need
outside the checkout. Use a clean, disposable checkout on Windows x64 with
64-bit Python 3.12, Tk, a desktop and a local Chromium-based browser.

The [Windows package workflow](https://github.com/QuantumCheckmate/scribd-dwlder/blob/main/.github/workflows/windows-release.yml) runs on
pushes to `main`, pull requests targeting `main`, `v*` tag pushes and manual
dispatch. **Use a branch for manual checks.** A run on a `v*` tag can publish
or replace public assets and release notes. Publication waits for the Windows
build only. Verify the independent Tests workflow on the same commit and follow
the [release guide](https://github.com/QuantumCheckmate/scribd-dwlder/blob/main/docs/RELEASING.md) before tagging.

For a local build, start a fresh PowerShell 7.4+ session at the checkout root.
Use a new virtual environment for the hashed release dependencies. Stop on any
error and keep the same shell for both blocks.

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
if (git status --porcelain) { throw 'Use a clean checkout' }
if (Test-Path -LiteralPath .venv) { throw 'Use a checkout without an existing environment' }
if (Test-Path -LiteralPath dist/windows) { throw 'Preserve previous builds and use a fresh checkout' }
$revision = git rev-parse HEAD
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install --require-hashes -r packaging/windows/requirements-release.lock
python -m pip install --no-deps -e ".[dev,packaging]"
python -m ruff check .
python -m pytest
$env:SCRIBD_REQUIRED_BROWSER = '1'
python -m pytest -q tests/test_browser_integration.py
python packaging/windows/build.py
python packaging/windows/smoke_test.py
python packaging/windows/validate_release.py --directory dist/windows --revision $revision
```

The validator checks the ZIP, detached SHA-256 checksum, version, source
revision, native inventory and notices. Tag builds also pass `--tag` to check
the version against the Git tag. After validation, extract the ZIP to a new
directory and repeat the smoke test on the copy users would receive.

```powershell
$metadata = Get-Content -Raw dist/windows/release-metadata.json | ConvertFrom-Json
$extract = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
Expand-Archive -LiteralPath (Join-Path dist/windows $metadata.archive) -DestinationPath $extract
python packaging/windows/smoke_test.py --bundle (Join-Path $extract 'ScribdPDFDownloader')
```

Each smoke run checks the packaged CLI, an offline PDF with a scan and a text
page, both GUI themes, clean shutdown, settings migration, backup and queue
privacy in isolated profiles. The executables are unsigned and Windows may
show an unknown-publisher warning.

For reviewed dependency updates, use the `pip-compile` command in the
[lock file](https://github.com/QuantumCheckmate/scribd-dwlder/blob/main/packaging/windows/requirements-release.lock). Keep typing tools
out of the release environment. Review and commit native notices and their
[source hashes](https://github.com/QuantumCheckmate/scribd-dwlder/blob/main/packaging/windows/notices/sources.json) together before building.

## Manual verification

For changes to rendering, browser cleanup or GUI interactions, record which
scenarios you checked and any limits of the test environment. Use a temporary
`SCRIBD_CONFIG_PATH` and copies of settings and PDFs.

- Launch `python run.py` and, on Windows, `Scribd Downloader.vbs`.
- Check keyboard navigation, language changes, queue order and recovery after restart.
- Pause, resume, cancel a single item, retry a failure and close while busy.
- Export pages and merge PDFs. Inspect page order, dimensions, selectable text, images, transparency, links and bookmarks.
- Check for leftover browser processes and temporary files after success, failure, timeout and cancellation.
- Keep live checks outside CI. Use only documents you have permission to download. Keep personal data, browser profiles and generated files out of Git.
