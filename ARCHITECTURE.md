# Scribd PDF Downloader Architecture

## Purpose

Scribd PDF Downloader is a local Python application with Tkinter GUI and command-line interfaces. It downloads publicly viewable Scribd page assets, renders text layers with an installed Chromium-based browser, and assembles image and text pages into a PDF. It also supports batches, queue persistence, PDF merging, and page-range export.

The application has no server, account database, telemetry service, or background web API. Normal operation stores data only in user-selected PDF destinations, the application settings file, temporary work directories, and a dedicated browser cache profile.

## Entry points and components

| Component | Role |
| --- | --- |
| `Scribd Downloader.vbs` | Starts the GUI with the first PATH installation's `pythonw.exe` when available. Falls back to checking `python` and `py -3`. |
| `run.py` | GUI bootstrap, Python-version checks, dependency/Tkinter diagnostics, and startup error display. |
| `scribd_dwlder/__main__.py` | Runs the CLI through `python -m scribd_dwlder`. |
| `scribd_dwlder/cli.py` | Argument validation, localized terminal output, batch invocation, exit codes, and post-download PDF actions. |
| gui/application.py | Window lifetime, preferences, dialogs, polling timer and final close. |
| gui/widgets.py and gui/themes.py | Responsive layout, commands, palettes, platform fonts and translated labels. |
| gui/layout.py | Measures translated table headings, stages and row heights using the active Tk fonts. Groups controls by their requested widths. |
| gui/details.py | One modeless inspector bound to a task and its stable queue ID. Failed rows can be corrected after their worker result arrives. The last error and failed state remain until explicit retry. Dialogs recheck identity after nested event loops. |
| gui/presentation.py | Pure queue labels, shortening and download eligibility in model order. Shared rows use a translated label so typing a destination never repaints the queue. |
| Queue keyboard actions | Bound to the table so text fields keep editing keys. Enter and double-click share one action. Focus can move independently of selection after removal. |
| gui/controller.py and gui_state.py | Queue actions, typed worker events, saved records and terminal reconciliation. Workers load the download and PDF libraries on demand. |
| `scribd_dwlder/models.py` | Plain exceptions, page/font/download options, jobs, results, and batch summaries without I/O behavior. |
| `scribd_dwlder/pdfworker.py` | Single dedicated thread for application PyMuPDF work, including page counts, assembly, merge and extraction. |
| core.py | Public compatibility imports and one document context for preparation, assets, rendering and publication. |
| batch.py | Bounded scheduling, combined cancellation and ordered summaries. |
| network.py and parsing.py | Transfer deadlines and budgets, then deterministic metadata and page parsing. |
| assets.py and renderer.py | Image and font resolution, profile leases and Chromium rendering. |
| pdf.py and filesystem.py | Serialized native work and atomic output transactions. |
| `scribd_dwlder/htmlsafe.py` | Allowlist sanitizing for page HTML, inline CSS, font CSS, and Scribd asset URLs. |
| `scribd_dwlder/settings.py` | Platform-specific settings location and atomic JSON persistence. |
| `scribd_dwlder/i18n.py`, `scribd_dwlder/locales/` | Runtime language selection, English fallback, and translated catalogs. |
| `scribd_dwlder/tempclean.py` | Best-effort cleanup with Windows read-only/DACL handling and reparse-point protection. |
| `pyproject.toml` | Setuptools packaging, console entry point, dependencies, and test configuration. |
| `packaging/windows/` | PyInstaller GUI/CLI specs, runtime notices, archive builder, and packaged-application smoke tests. |
| `tests/`, `.github/workflows/` | Network-free regression tests plus cross-platform CI and tested Windows release automation. |

The link editor keeps one Text widget for the session so folding it preserves undo. Only the `pin_input` preference is saved for this panel. Startup opens the editor for an empty queue, a pinned editor or a clipboard suggestion.

Activity and transfer controls share a fixed dock. The queue absorbs spare vertical space. The log remembers a requested height between 64 and 480 pixels, bounded on screen by a third of the current client height. A short viewport retains workspace scrolling for overflow.

Activity retains timestamped text, severity, and optional run and stable row IDs in memory on the Tk thread. It evicts the oldest records at the entry or character limit and shortens long entries at line boundaries. The view filters the retained records. Incremental updates preserve the reading position when the reader scrolls away from the bottom. Full exports ignore the view filters. The redacted copy applies best-effort masking to the exported text.

The selection bar wraps eligible commands using their requested widths. Opening requires a single selected row or the last valid saved PDF when no row is selected. The inspector retains its own command targets across selection changes.

## High-level data flow

```mermaid
flowchart TD
    VBS["VBScript / run.py"] --> GUI["Tkinter GUI"]
    WINDOWS["Packaged Windows GUI"] --> GUI
    WINDOWSCLI["Packaged Windows CLI"] --> CLI
    MODULE["python -m scribd_dwlder"] --> CLI["CLI"]
    INSTALLED["scribd-downloader"] --> CLI

    GUI --> VIEW["gui.widgets + gui.themes"]
    GUI --> STATE["gui_state.QueueState and typed events"]
    GUI --> SETTINGS["Atomic JSON settings and queue"]
    GUI --> CONTROLLER["Queue controller"] --> SCHEDULE
    CLI --> BATCH["download_documents()"]

    BATCH --> SCHEDULE["batch.schedule"] --> DOCUMENT["core.download_document"]
    DOCUMENT --> METADATA["network + parsing"]
    METADATA --> PAGES["Fetch page JSONP, images, and fonts"]
    PAGES --> SAFE["Validate URLs and sanitize HTML/CSS"]
    SAFE --> IMAGE["Image-only pages"]
    SAFE --> TEXT["HTML/text pages"]
    TEXT --> PROFILE["renderer profile lease"] --> BROWSER["Offline headless Chromium rendering"]
    IMAGE --> ASSEMBLE["PyMuPDF assembly"]
    BROWSER --> ASSEMBLE
    ASSEMBLE --> WORKER["pdfworker single thread"] --> PUBLISH["Temporary-file transaction and no-clobber publication"]

    GUI --> PDFTOOLS["Merge / page-range export"]
    CLI --> PDFTOOLS
    PDFTOOLS --> WORKER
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

- Tk widgets are owned by the Tk main thread. When a queue transfer or PDF
  Actions review closes, it releases references to its child widgets on that
  thread. PDF Actions also unregisters Tcl variable traces before destroying
  its controls. The caller receives a plain Python result.
- Running stage labels use progress milestones in core.py and pdf.py. Keep RUNNING_STAGES aligned with those percentages. Only task events determine outcomes. Worker text stays available in Details.
- Draft parsing is local. The GUI reviews input against a snapshot of queued
  document IDs and retains unmatched lines in the text editor. Only accepted
  normalized links become queue entries. The public link extractor returns
  the ordered list of unique links as before.
- Queue cleanup retains one in-memory snapshot of removed tasks, original
  positions, selection and focus. IDs remain monotonic. Undo rechecks saved
  paths and leaves later additions intact. Neither action writes to PDFs.
  Undo history is excluded from settings and replaced by the next cleanup.
- Search and status filters detach mismatched Treeview items and preserve
  canonical model order. Hidden rows lose selection and focus, and selected
  commands check visible IDs. Worker updates can change membership on the Tk
  thread. Queue-wide commands use model counts and remain available by scope.
- Priority commands reorder the model's pending rows and keep other rows in
  their slots. The display is rebuilt from stable IDs. The bulk naming dialog
  expands tokens from a selection snapshot and shows lexical path estimates.
  It checks the same records and destination before applying name overrides.
  The worker still owns collision checks and output reservations.
- A run locks its assigned row IDs and snapshots the inputs for the worker.
  New rows remain in the canonical queue with session-only staging marks.
  One-time start consent applies only to that run's staged rows. Cancellation,
  a failed or paused finish, and shutdown take precedence. Completion dialogs
  and serialized PDF operations finish before a staged start is taken.
- A destination worker checks the frozen folder inputs before launch. The Tk
  thread applies canonical paths only for the outstanding run ID, then starts
  the download worker. Cancellation or close retires that request without
  waiting for a blocked filesystem call. Per-destination validation and output
  reservation during the download remain authoritative.
- Missing is a persistent, non-runnable state. A missing file retains its last
  path and metadata until explicit recovery. Locate validates on the serialized
  PDF thread and returns page and byte counts with the task ID. PDF failures
  carry the source paths captured at launch, independent of later selection.
  A file disappearing after a successful save does not undo that run outcome.
- Start buttons and dispatch use the same queue-order eligibility check. A
  default run includes pending rows and accepted new links. Only explicit
  selection, retry or restart can schedule failed or cancelled rows. The
  queued-only and selection commands leave the draft intact.
- Run counts use the stable IDs in the current batch. Row transitions and
  pause or cancellation requests update the localized counts. Percentage
  events only update the meter. A terminal summary accounts for all jobs,
  and the dispatcher ignores later batch events once the worker is idle.
- One outer worker thread supplies the core document operation to the internal
  scheduler. Its result callback maps each job index to a stable queue row.
  The Tk thread applies each outcome once and retires the row's cancellation
  event. The ordered summary fills any missing results before notifying users.
- Core callbacks place events on a `queue.Queue`; the Tk thread polls it every 80 ms.
- Every batch has a monotonically increasing run ID. Events from old runs are discarded.
- Global cancellation, per-item cancellation, and pause use `threading.Event` objects.
- A cancellation request changes the displayed stage while the job remains
  unresolved. Only the scheduler's outcome confirms a cancellation or a save.
  Queue-wide retry and restart target failures and cancellations separately.
- Closing during a run or asynchronous PDF operation keeps polling active and defers settings persistence/window destruction until the terminal event.
- PDF merge and page export use separate operation IDs and background threads so large files do not block Tk painting and input. Export first inspects the selected file on the serialized PDF worker. Tk validates the range against that page count, then extraction validates it again against the reopened source before publication. Result actions capture the output path independently of the queue selection and are suppressed during shutdown.
- Merge review takes an immutable snapshot in queue order. The worker identifies aliases and reads bookmark titles on the serialized PDF thread. Reordering in the dialog changes only its local list. The writer rechecks source protection and keeps atomic output publication.
- Optional post-download PDF actions bind a confirmed order, ranges and targets
  to the download run and stable row IDs. The configured sequence sees actual
  saved paths after the terminal batch event. It shares the PDF worker and
  native export and merge primitives with the CLI. Its writer never replaces a
  destination and leaves the download records unchanged. A failure, cancellation
  or close revokes automatic start for that run's staged rows.

### Core

- The internal scheduler can report each final outcome to an optional observer
  on the scheduling thread. It sends a one-based index and the corresponding
  summary item outside the progress lock, including validation failures and
  cancelled work. Completion order may differ from the input-ordered summary.
  The public batch API retains its existing signature.
- The batch executor bounds the number of active documents (`max_parallel`, default 2).
- Each document uses bounded executors for page bodies and images (`workers`, default 8).
- Queued futures are cancelled on shutdown, and running futures are joined before temporary state is cleaned or a terminal summary is returned.
- Browser rendering is sequential within a document and uses bounded page batches (default 40). Separate documents can render concurrently. The PDF worker serializes native calls across all documents and copies contiguous runs of rendered pages together.
- A shared browser-profile lock prevents profile conflicts. Contended downloads use private fallback profiles.
- Windows browser processes are managed with Job Objects. POSIX processes use an isolated process session/group for timeout and cancellation cleanup.

## Rendering trust boundary

Scribd responses are treated as untrusted input even when transported over HTTPS.

The rendering boundary includes:

- Full-input Scribd URL validation and lookalike-host rejection.
- HTTP/HTTPS asset allowlists for Scribd and Scribd Assets hosts.
- Manual redirect handling so every target is validated before a request is made. The asset session skips Requests' automatic preparation of the next request, closes redirect responses unread and uses the remaining time for subsequent hops.
- Streamed response bodies with a default 128 MiB decompressed per-asset limit,
  cancellation checks, response-closing watchdogs for blocked reads, total transfer
  deadlines, and deterministic response closure. Limits are configurable through
  `DownloadOptions`.
- Per-document defaults of 512 MiB downloaded response data, 1 GiB temporary assets,
  and 5,000 pages. Page/image executor queues are bounded, byte accounting is
  thread-safe. HTML, font CSS and image downloads are charged before writing.
  Converted images and browser PDFs are checked after each file is created, so
  this is a working-directory budget with possible transient overshoot. Browser
  profiles, diagnostic streams and the destination PDF require separate space.
- Parser-based HTML element/attribute allowlists rather than regex-only script removal.
- Removal of event handlers, active elements, navigation, forms, unsafe CSS properties,
  and resource-bearing functions such as `image-set()`/`cross-fade()`.
- Font CSS restricted to `@font-face` rules whose every source is an embedded data
  resource; escapes, `local()`, secondary URLs, and obfuscated sources are rejected.
- Local-only image references after asset download.
- A restrictive Content Security Policy with scripts, objects, frames, connections, and default resource loading disabled.
- No `--allow-file-access-from-files` browser privilege.
- Temporary files created beside their destination with exclusive, unpredictable names.

## PDF output transactions

Downloads, merge, and page export use operation-owned sibling temporary files. Cleanup only removes the temporary file created by that operation; legacy `.pdf.part` files are never assumed to be owned.

Source/output alias checks use resolved paths and `samefile()` where available. Merge and extraction reject an output that aliases any source.

Download publication uses an atomic create-if-absent hard link where supported, with Windows no-replace rename as a fallback. If another process wins the selected name, the downloader chooses the next numeric suffix instead of overwriting it. Merge and extraction intentionally replace an existing, non-source destination selected by the caller only after successful completion.

The Tk thread snapshots the latest batch totals, saved paths and failed task IDs. Its summary and menus remain available through queue selection changes. Failure actions resolve the current row by ID. Folder actions open an existing destination and report launch errors in the window and Activity. Cancellation and deferred close suppress automatic folder opens.

## Settings and localization

Queue edits and terminal item events schedule a 350 ms debounce on the Tk
thread. A worker writes each immutable snapshot with its expected settings
revision. The Tk poll accepts the result and submits newer edits as needed.
Close and explicit history clearing fence any pending write before saving.

Queue transfer files carry ordered input records in a separate versioned JSON
format. Import validates the bounded file and previews conflicts and proposed
directories without probing those directories. New rows require a manual start.

`settings.py` stores GUI preferences and queue entries in JSON. Reads are size-bounded and tolerate malformed/deeply nested input. Writes use a same-directory temporary file, UTF-8 encoding, flush/fsync, atomic replacement, a best-effort directory fsync, and a `settings.json.bak` backup. A cross-process lock and optimistic revision check prevent one running instance from silently overwriting newer settings; the GUI requires an explicit overwrite choice.

The application supports English, Romanian, French, and German. Locale catalogs are tested for exact key and placeholder parity. Core messages and retained Activity entries keep the language used at production time. Live GUI status and controls are translated when the language changes.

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
build provenance, the AGPL license, Python distribution notices, versioned native
notices, and a SHA-256 inventory of every native executable/DLL/extension. Unused
optional native packages are excluded. A detached SHA-256 file accompanies the
ZIP, and the publish job repeats checksum, CRC, layout, metadata, and tag checks
after downloading the build artifact. It also verifies the checkout revision,
embedded Python runtime, native inventory membership, file sizes and hashes.
Settings, browser profiles, temporary files,
and PDF output continue to use the same user and temporary directories as the
source workflow; none is redirected into the program folder.

Windows CI builds on AMD64 Python, runs ordinary and real-browser offline tests
and Ruff, launches both frozen applications with isolated AppData paths, verifies
the GUI window and clean settings-writing shutdown, and repeats those checks on
an extracted release ZIP. The release uses hash-locked dependencies and
commit-pinned Actions. Only matching `vMAJOR.MINOR.PATCH` tags can publish the
tested artifact to GitHub Releases. Corresponding source archives are attached
by GitHub. General CI additionally validates wheel/sdist installations and adds
macOS/newer-Python smoke jobs and branch coverage.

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

Direct asset connections wait for headers within the remaining deadline. A watchdog checks cancellation every 100 ms during the header read. Connections managed by external proxy adapters retain the transport timeout. Body polling begins only after headers arrive.

## Compatibility and ownership during the 1.3 split

The 1.2.3 call shapes, lazy exports, exception identities, CLI flags and defaults
are recorded in tests/test_public_contract.py. The CLI returns 0 for success,
1 for operational errors, 2 for invalid arguments and 130 for interruption.
The browser integration suite exercises direct downloads. The batch adapter
supplies that operation to the scheduler. It reports 1-based indices and returns
items in input order. Worker threads deliver typed GUI events to the Tk thread.

The dependency direction is from the CLI and GUI to core, then to the scheduler
and document stages. Each document owns a workspace, asset executor, byte budgets
and output reservation. The renderer leases its profile until printing completes.
The shared PDF thread owns native handles. Per-item and global cancellation reach
workers through a combined event. They stop new submissions and are checked before
publication. Native operations finish or acknowledge interruption before cleanup.
Only the owning transaction removes its sibling temporary file. The Tk thread
reconciles terminal events before saving the queue and closing.

The GUI reads legacy notification booleans as fallback for separately validated preferences. Startup clipboard suggestions read only when enabled and extract document links without bare IDs. A privacy save omits queue records and also sanitizes the previous settings copy under the same lock. Clearing history applies that save immediately while retaining the working queue and PDFs. It also clears session Activity, batch results and cleanup undo.

Settings validates performance edits on the Tk thread and snapshots them before a download mutates queue rows or creates folders. Invalid edits leave the last valid value available for persistence. Browser discovery uses a lightweight module. An explicit local rendering test uses the GUI PDF operation dispatcher and a generated page in a disposable profile. It performs no document fetches and cleans up through the existing Chromium temporary-directory routine.

The same snapshot carries request attempts, request timeouts and the per-pass browser timeout. The GUI uses the model defaults for invalid persisted troubleshooting values. It makes no changes to the CLI, the local browser test deadline, the scheduler’s cancellation events or the response and temporary-file budgets.
