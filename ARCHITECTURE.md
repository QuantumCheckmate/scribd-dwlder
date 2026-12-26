# Scribd PDF Downloader Architecture

## Purpose

Scribd PDF Downloader is a local Python application with Tkinter GUI and command-line interfaces. It downloads publicly viewable Scribd page assets, renders text layers with an installed Chromium-based browser, and assembles image and text pages into a PDF. It also supports batches, queue persistence, PDF merging, and page-range export.

The application has no server, account database, telemetry service, or background web API. Normal operation stores data only in user-selected PDF destinations, the application settings file, temporary work directories, and a dedicated browser cache profile.

## Entry points and components

| Component | Role |
| --- | --- |
| `Scribd Downloader.vbs` | Windows launcher. Prefers the Python launcher and starts the GUI without a console. |
| `run.py` | GUI bootstrap, Python-version checks, dependency/Tkinter diagnostics, and startup error display. |
| `scribd_dwlder/__main__.py` | Runs the CLI through `python -m scribd_dwlder`. |
| `scribd_dwlder/cli.py` | Argument validation, localized terminal output, batch invocation, exit codes, and post-download PDF actions. |
| `scribd_dwlder/gui.py` | Tkinter view, queue model, run coordination, settings restoration, and asynchronous PDF actions. |
| `scribd_dwlder/models.py` | Plain exceptions, page/font/download options, jobs, results, and batch summaries without I/O behavior. |
| `scribd_dwlder/core.py` | URL handling, Scribd parsing, HTTP transfers, browser rendering, PDF assembly, batch scheduling, merging, and page export. |
| `scribd_dwlder/htmlsafe.py` | Allowlist sanitizing for page HTML, inline CSS, font CSS, and Scribd asset URLs. |
| `scribd_dwlder/settings.py` | Platform-specific settings location and atomic JSON persistence. |
| `scribd_dwlder/i18n.py`, `scribd_dwlder/locales/` | Runtime language selection, English fallback, and translated catalogs. |
| `scribd_dwlder/tempclean.py` | Best-effort cleanup with Windows read-only/DACL handling and reparse-point protection. |
| `pyproject.toml` | Setuptools packaging, console entry point, dependencies, and test configuration. |
| `packaging/windows/` | PyInstaller GUI/CLI specs, runtime notices, archive builder, and packaged-application smoke tests. |
| `tests/`, `.github/workflows/` | Network-free regression tests plus cross-platform CI and tested Windows release automation. |

## High-level data flow

```mermaid
flowchart TD
    VBS["VBScript / run.py"] --> GUI["Tkinter GUI"]
    WINDOWS["Packaged Windows GUI"] --> GUI
    WINDOWSCLI["Packaged Windows CLI"] --> CLI
    MODULE["python -m scribd_dwlder"] --> CLI["CLI"]
    INSTALLED["scribd-downloader"] --> CLI

    GUI --> SETTINGS["Atomic JSON settings and queue"]
    GUI --> BATCH["download_documents()"]
    CLI --> BATCH

    BATCH --> DOCUMENT["download_document()"]
    DOCUMENT --> METADATA["Fetch and parse document metadata"]
    METADATA --> PAGES["Fetch page JSONP, images, and fonts"]
    PAGES --> SAFE["Validate URLs and sanitize HTML/CSS"]
    SAFE --> IMAGE["Image-only pages"]
    SAFE --> TEXT["HTML/text pages"]
    TEXT --> BROWSER["Offline headless Chromium rendering"]
    IMAGE --> ASSEMBLE["PyMuPDF assembly"]
    BROWSER --> ASSEMBLE
    ASSEMBLE --> PUBLISH["Temporary-file transaction and no-clobber publication"]

    GUI --> PDFTOOLS["Merge / page-range export"]
    CLI --> PDFTOOLS
    PUBLISH --> PDFTOOLS
```

## Download pipeline

`download_document()` in `scribd_dwlder/core.py` owns one document's lifecycle:

1. Normalize and validate the Scribd URL.
2. Fetch the document page with `curl_cffi`, following redirects only to approved Scribd hosts.
3. Parse page dimensions, content URLs, font definitions, asset prefixes, and title metadata.
4. Fetch page bodies concurrently with retry and cancellation checks.
5. Reject missing, empty, challenge, or otherwise invalid page payloads instead of silently inserting blank pages.
6. Sanitize page markup and classify pages as image-only or HTML/text.
7. Fetch embedded font CSS and deduplicated images. Font rules retain embedded data fonts rather than remote resources.
8. Replace downloaded image references with local filenames and blank unresolved references so the renderer cannot fetch them.
9. Render HTML pages in bounded batches through Edge, Chrome, or Chromium.
10. Insert original image assets or rendered PDF pages in source order.
11. Save to an operation-owned temporary file and publish without overwriting a file created concurrently by another process.
12. Release output reservations, browser-profile locks, executors, and temporary resources.

`DownloadResult` reports the final path, title, page count, elapsed time, and page classification. `download_documents()` wraps independent document calls in `DownloadJob`, `BatchDownloadItem`, and `BatchDownloadSummary` values so one failure does not discard other results.

## Concurrency model

### GUI

- Tk widgets are owned by the Tk main thread.
- One outer worker thread invokes the core batch API.
- Core callbacks place events on a `queue.Queue`; the Tk thread polls it every 80 ms.
- Every batch has a monotonically increasing run ID. Events from old runs are discarded.
- Global cancellation, per-item cancellation, and pause use `threading.Event` objects.
- Closing during a run or asynchronous PDF operation keeps polling active and defers settings persistence/window destruction until the terminal event.
- PDF merge and page export use separate operation IDs and background threads so large files do not block Tk painting and input.

### Core

- The batch executor bounds the number of active documents (`max_parallel`, default 2).
- Each document uses bounded executors for page bodies and images (`workers`, default 8).
- Queued futures are cancelled on shutdown, and running futures are joined before temporary state is cleaned or a terminal summary is returned.
- Browser rendering is sequential within a document and uses bounded page batches.
- A shared browser-profile lock prevents profile conflicts. Contended downloads use private fallback profiles.
- Windows browser processes are managed with Job Objects. POSIX processes use an isolated process session/group for timeout and cancellation cleanup.

## Rendering trust boundary

Scribd responses are treated as untrusted input even when transported over HTTPS.

The rendering boundary includes:

- Full-input Scribd URL validation and lookalike-host rejection.
- HTTP/HTTPS asset allowlists for Scribd and Scribd Assets hosts.
- Manual redirect handling so every target is validated before a request is made.
- Streamed response bodies with a default 128 MiB decompressed per-asset limit,
  cancellation checks between chunks, total transfer deadlines, and deterministic
  response closure. The limit is configurable through `DownloadOptions`.
- Parser-based HTML element/attribute allowlists rather than regex-only script removal.
- Removal of event handlers, active elements, navigation, forms, and unsafe CSS properties.
- Font CSS restricted to `@font-face` rules with embedded data resources.
- Local-only image references after asset download.
- A restrictive Content Security Policy with scripts, objects, frames, connections, and default resource loading disabled.
- No `--allow-file-access-from-files` browser privilege.
- Temporary files created beside their destination with exclusive, unpredictable names.

## PDF output transactions

Downloads, merge, and page export use operation-owned sibling temporary files. Cleanup only removes the temporary file created by that operation; legacy `.pdf.part` files are never assumed to be owned.

Source/output alias checks use resolved paths and `samefile()` where available. Merge and extraction reject an output that aliases any source.

Download publication uses an atomic create-if-absent hard link where supported, with Windows no-replace rename as a fallback. If another process wins the selected name, the downloader chooses the next numeric suffix instead of overwriting it. Merge and extraction intentionally replace an existing, non-source destination selected by the caller only after successful completion.

## Settings and localization

`settings.py` stores GUI preferences and queue entries in JSON. Writes use a same-directory temporary file, UTF-8 encoding, flush/fsync, and atomic replacement. Load failures fall back to defaults. The GUI checks and reports write failures rather than silently discarding state.

The application supports English, Romanian, French, and German. Locale catalogs are tested for exact key and placeholder parity. Core messages are translated at production time; GUI-generated persistent status/log specifications can be re-evaluated after a language change.

## External dependencies

- `curl_cffi`: browser-impersonating document-page requests.
- `requests`: page, image, and font HTTP requests with per-thread sessions.
- `PyMuPDF`: PDF assembly, page insertion, metadata, TOC handling, merging, and export.
- `Pillow`: fallback conversion for image formats PyMuPDF cannot insert directly.
- Tkinter/Tcl-Tk: GUI and normal startup dialogs.
- Edge, Chrome, or Chromium: selectable-text page rendering.

## Windows distribution

`packaging/windows/build.py` freezes the existing entry points with PyInstaller:
`run.py` becomes a folder-based, windowless GUI executable and `cli_entry.py`
becomes a console CLI executable in the same release folder. No separate frozen
application logic is maintained. Native runtime files, Tcl/Tk data, certificate
data, and `curl_cffi` libraries are collected by the PyInstaller hooks/specs.

The release ZIP has one top-level program folder and includes documentation,
build provenance, the AGPL license, third-party notices, and available runtime
license texts. A detached SHA-256 file accompanies it. Settings, browser
profiles, temporary files, and PDF output continue to use the same user and
temporary directories as the source workflow; none is redirected into the
program folder.

Windows CI builds on AMD64 Python, runs the ordinary offline tests and Ruff,
launches both frozen applications with isolated AppData paths, verifies the GUI
window and clean settings-writing shutdown, and validates the archive hash.
Only matching `vMAJOR.MINOR.PATCH` tags can publish the tested artifact to
GitHub Releases. Corresponding source archives are attached by GitHub.

## Testing strategy

The normal test suite is fully offline and uses fixtures, temporary directories, fake transports, mocked processes, and display-free GUI harnesses. Coverage includes:

- URL, page-range, filename, and localization validation.
- Settings round trips and atomic failure behavior.
- Source aliases, foreign partial files, and concurrent destination collisions.
- Active HTML/CSS, unsafe redirects, and empty/challenge pages.
- Cancellation quiescence, progress accounting, and browser process behavior.
- GUI run isolation, deferred close, persistence failures, queue restoration, and asynchronous PDF operations.
- Recursive cleanup and symlink/reparse-point handling.
- Packaging and console startup smoke checks.

Live Scribd compatibility and visual PDF fidelity still require a separate manual test with documents the user has the right to download; external services are not part of deterministic CI.
