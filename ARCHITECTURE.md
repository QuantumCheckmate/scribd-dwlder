# Scribd PDF Downloader Architecture

## Purpose

Scribd PDF Downloader is a local Python application with Tkinter GUI and command-line interfaces. It downloads publicly viewable Scribd page assets, renders text layers with an installed Chromium-based browser, and assembles image and text pages into a PDF. It also supports batches, queue persistence, PDF merging, and page-range export.

The application runs locally. It has no account database, server or telemetry service. The GUI keeps preferences, queue history and a backup in the user's settings directory. Users can also export queue lists and Activity logs. Those files may contain document links and local paths. Downloads use temporary workspaces, browser profiles and the chosen PDF destinations.

This guide follows the source tree. The 1.5.0 release introduced the batch and PDF workflows described here. The dialog teardown fixes on `main` came after the published tag. See the [user guide](README.md) for controls and the [test map](CONTRIBUTING.md#test-map) for regression coverage.

## Entry points and components

The launcher `run.py` and the VBScript live at the repository root. Short module paths such as `gui/controller.py` and `batch.py` are relative to `scribd_dwlder/`.

| Component | Role |
| --- | --- |
| `Scribd Downloader.vbs` | Starts the GUI with the first PATH installation's `pythonw.exe` when available. Falls back to checking `python` and `py -3`. |
| `run.py` | GUI bootstrap, Python-version checks, dependency/Tkinter diagnostics, and startup error display. |
| `scribd_dwlder/__main__.py` | Runs the CLI through `python -m scribd_dwlder`. |
| `scribd_dwlder/cli.py` | Argument validation, localized terminal output, batch invocation, exit codes, and post-download PDF actions. |
| `gui/__main__.py` and `gui/application.py` | `python -m scribd_dwlder.gui`, window lifetime, preferences, dialogs, the single polling timer and final close. |
| `gui/widgets.py`, `gui/themes.py` and `gui/layout.py` | Responsive controls, keyboard navigation, palettes and measurements using the active fonts and translated labels. |
| `gui/help_topics.py`, `gui/help_window.py`, `gui/help_context.py` and `gui/help_tips.py` | Bundled Help topics, a modeless reader, modal disclosures and tips. Widgets and timers stay on the Tk thread. |
| `gui_state.py` and `gui/controller.py` | Canonical queue, stable row IDs, typed events, worker adapters, run cancellation and final reconciliation. |
| `gui/presentation.py` and `gui/details.py` | Queue labels, filters, eligibility and a modeless inspector bound to one row ID. |
| `gui/queue_actions.py` and `gui/bulk_name_dialog.py` | Priority changes, filename expansion and review of estimated output paths. |
| `gui_staging.py` | Active row membership, changes to pending rows and one-time consent for the next batch. |
| `gui_queue_transfer.py` and `gui/queue_transfer_dialog.py` | Portable JSON encoding, validation, duplicate review and consent to use imported directories. |
| `gui/destination_validation.py` | Folder creation, resolution and error reporting for a frozen launch request. |
| `gui/settings_autosave.py` | Debounced snapshots, write generations, revision conflicts and coordination with synchronous saves. |
| `gui/activity.py` | Session log limits, filters and best-effort masking for copied diagnostics. |
| `gui/merge_model.py` and `gui/pdf_dialogs.py` | Merge candidates, source exclusions, page range review and result actions. |
| `gui/pdf_actions_dialog.py` and `pdf_sequence.py` | Confirmed per-row exports, optional merge order and handling of failed inputs after a download. |
| `scribd_dwlder/models.py` | Plain exceptions, page/font/download options, jobs, results, and batch summaries without I/O behavior. |
| `scribd_dwlder/pdfworker.py` | Single dedicated thread for application PyMuPDF work, including page counts, assembly, merge and extraction. |
| `core.py` | Public compatibility imports and one document context for preparation, assets, rendering and publication. |
| `batch.py` | Bounded scheduling, combined cancellation and ordered summaries. |
| `network.py` and `parsing.py` | Transfer deadlines and budgets, then deterministic metadata and page parsing. |
| `assets.py`, `browser.py` and `renderer.py` | Image and font resolution, browser discovery, profile leases and Chromium rendering. |
| `pdf.py` and `filesystem.py` | Serialized native work and atomic output transactions. |
| `scribd_dwlder/htmlsafe.py` | Allowlist sanitizing for page HTML, inline CSS, font CSS, and Scribd asset URLs. |
| `scribd_dwlder/settings.py` | Platform-specific settings location and atomic JSON persistence. |
| `scribd_dwlder/i18n.py`, `scribd_dwlder/locales/` | Runtime language selection, English fallback, and translated catalogs. |
| `scribd_dwlder/tempclean.py` | Best-effort cleanup with Windows read-only/DACL handling and reparse-point protection. |
| `pyproject.toml` | Setuptools packaging, console entry point, dependencies, and test configuration. |
| `packaging/windows/` | PyInstaller GUI/CLI specs, runtime notices, archive builder, and packaged-application smoke tests. |
| `tests/`, `.github/workflows/` | Network-free regression tests plus cross-platform CI and tested Windows release automation. |

### Workspace behavior

The link editor keeps one Text widget for the session so folding it preserves undo. Only the `pin_input` preference is saved for this panel. Startup opens the editor for an empty queue, a pinned editor or a clipboard suggestion. Table shortcuts are scoped to the queue so text fields keep their editing keys. Enter and double-click use the same action.

Activity and transfer controls share a fixed dock. The queue absorbs spare vertical space. The log remembers a requested height between 64 and 480 pixels, bounded on screen by a third of the current client height. A short viewport retains workspace scrolling for overflow.

Activity keeps timestamps, severity and optional run and row IDs on the Tk thread. It limits each entry to 16 Ki characters and evicts the oldest entries to stay within 1,500 entries and 512 Ki characters. Filters affect the view. Incremental updates preserve the reading position when the reader scrolls away from the bottom. Full exports include all retained records. Review masked copies before sharing them.

The selection bar wraps eligible commands using their requested widths. Opening requires a single selected row or the last valid saved PDF when no row is selected. The inspector retains its own command targets across selection changes. It rechecks row identity after nested dialogs. Correcting a failed row preserves its error until explicit retry.

## High-level data flow

```mermaid
flowchart TD
    VBS["VBScript, run.py or python -m scribd_dwlder.gui"] --> GUI["Tkinter GUI"]
    WINDOWS["Packaged Windows GUI"] --> GUI
    WINDOWSCLI["Packaged Windows CLI"] --> CLI
    MODULE["python -m scribd_dwlder"] --> CLI["CLI"]
    INSTALLED["scribd-downloader"] --> CLI

    GUI --> STATE["QueueState and staging"]
    STATE --> SAVE["Debounced settings snapshot"] --> SETTINGS["Settings JSON and backup"]
    STATE --> CONTROLLER["Queue controller"] --> CHECK["Destination worker"]
    CHECK -->|Current run approved by Tk| SCHEDULE
    CLI -->|Batch| BATCH["download_documents()"]
    CLI -->|Single input without destination override| DOCUMENT

    BATCH --> SCHEDULE["batch.schedule"] --> DOCUMENT["core.download_document"]
    DOCUMENT --> METADATA["network + parsing"]
    METADATA --> PAGES["Fetch and validate page JSONP"]
    PAGES --> SAFE["Sanitize markup and validate asset URLs"]
    SAFE --> ASSETS["Resolve images and embedded fonts"]
    ASSETS --> IMAGE["Image-only pages"]
    ASSETS --> TEXT["HTML/text pages"]
    TEXT --> PROFILE["renderer profile lease"] --> BROWSER["Offline headless Chromium rendering"]
    IMAGE --> ASSEMBLE["Page assembly request"]
    BROWSER --> ASSEMBLE
    ASSEMBLE --> WORKER["Serialized PDF worker"] --> PUBLISH["Atomic output publication"]

    GUI --> PDFTOOLS["Merge / page-range export"]
    CLI --> PDFTOOLS
    PDFTOOLS --> WORKER
    GUI -->|After batch completion| SEQUENCE["Confirmed PDF Actions"] --> WORKER
```

### GUI run lifecycle

The queue owns every row. A run captures its own membership, options and destinations. The table can filter or reorder eligible pending rows without changing the job indices used by a running worker.

```mermaid
flowchart TD
    INPUT["Reviewed links or queue transfer"] --> QUEUE["Pending rows in queue order"]
    QUEUE -->|Start| CHECK["Check folders for this run ID"]
    CHECK -->|Error or cancellation| IDLE["Return to queue"]
    CHECK -->|Validated| RUN["Schedule frozen jobs"]
    RUN -->|Each final result| TK["Update row and Activity on Tk"]
    TK --> SAVE["Schedule settings save"]
    RUN -->|Ordered summary| DONE["Reconcile results and show completion actions"]
    DONE -->|Configured and eligible| PDF["Export ranges then merge"]
    DONE -->|No PDF work| NEXT{"Clean finish and consent?"}
    PDF --> NEXT
    NEXT -->|No| IDLE
    NEXT -->|Yes| STAGED["Consume eligible staged rows once"]
    STAGED -->|Rows remain| CHECK
    STAGED -->|No rows| IDLE
```

Imported rows always require a manual start. Cancellation, shutdown, a paused finish or failed work prevents the automatic handoff. A blocked folder check may return after cancellation. Its retired run ID prevents it from launching a download.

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
9. Render HTML pages in bounded batches through Edge, Chrome, Chromium or Brave.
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
- Running stage labels use progress milestones in `core.py` and `pdf.py`. Keep `RUNNING_STAGES` in `gui/presentation.py` aligned with those percentages. Only task events determine outcomes. Worker text stays available in Details.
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
- Core callbacks place events on a `queue.Queue`. The window owns one polling timer, normally 80 ms and shortened to 15 ms while folder validation is pending. The same callback checks completed settings writes.
- Every batch has a monotonically increasing run ID. Events from old runs are discarded.
- Global cancellation, per-item cancellation, and pause use `threading.Event` objects.
- A cancellation request changes the displayed stage while the job remains
  unresolved. Only the scheduler's outcome confirms a cancellation or a save.
  Queue-wide retry and restart target failures and cancellations separately.
- During shutdown, the window continues polling until active downloads, PDF work and any in-flight autosave have finished. The final synchronous save must succeed before Tk is destroyed. A failed save leaves the window open.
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
- Direct asset connections wait for headers within the remaining deadline. A watchdog checks cancellation every 100 ms during the header read. External proxy adapters retain the transport timeout. Body polling begins after headers arrive.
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

| Operation | Destination behavior |
| --- | --- |
| Download or automatically named CLI page export | Claim a free name atomically. Try the next suffix if the chosen name becomes occupied. |
| Standalone GUI page export or merge, or an explicit CLI merge target | Protect the source files. An existing, unrelated destination can be replaced after a successful write. |
| GUI PDF Actions configured before a batch | Protect source paths and confirmed targets. Publish each output only if its destination is still free. A target conflict stops the sequence under either failure policy. |

Publication without replacement uses a hard link where supported, with a Windows no-replace rename fallback. For a configured sequence, `pdf_sequence.py` stages each output in a temporary directory under its destination parent. A later failure or cancellation leaves already published exports in place.

The default sequence policy checks all participating sources and ranges before writing. The optional skip policy can omit failed inputs and exports. A successful range export supplies that row's merge input. A failed export never substitutes the original. An included row without a range uses its original. Merging requires at least two usable files in the confirmed order.

The Tk thread snapshots the latest batch totals, saved paths and failed task IDs. Its summary and menus remain available through queue selection changes. Failure actions resolve the current row by ID. Folder actions open an existing destination and report launch errors in the window and Activity. Cancellation and deferred close suppress automatic folder opens.

## Settings and localization

### Session state and recovery

| Data | Lifetime and recovery |
| --- | --- |
| Preferences and remembered queue | Stored in `settings.json`, with a 4 MiB limit. `SCRIBD_CONFIG_PATH` can override the file location. A running row restores as Pending. A manual restart downloads the document from the beginning. |
| Missing PDF | The saved path and metadata remain available for Locate or an explicit new download. |
| Draft, selection, Activity, cleanup undo and automatic start consent | Session state. Restoring the queue cannot trigger an unattended batch. |
| Queue transfer | A versioned input list with URLs, optional names and folders. Imports create new row IDs. The file carries no settings, job outcomes or run IDs. |

Queue edits and terminal item events reset a 350 ms timer on the Tk thread.
When the timer expires, Tk serializes the current generation. A worker writes
the snapshot with its expected settings revision. Only one write can be in
flight. Tk accepts the result for that request and submits newer edits as
needed. Closing or clearing history waits for a pending write before the
final synchronous save.

Queue transfer version 1 accepts up to 10,000 rows and 4 MiB of JSON. The import dialog previews duplicates and proposed folders without probing the filesystem. On confirmation the application rechecks document IDs and, when queue history is enabled, checks that the proposed settings snapshot will fit. Export writes a sibling temporary file and checks for aliases of the settings file, backup and lock before replacement.

`settings.py` stores GUI preferences and queue entries in JSON. Reads are size-bounded and tolerate malformed/deeply nested input. Writes use a same-directory temporary file, UTF-8 encoding, flush/fsync, atomic replacement, a best-effort directory fsync, and a `settings.json.bak` backup. A cross-process lock and optimistic revision check prevent one running instance from silently overwriting newer settings; the GUI requires an explicit overwrite choice.

The GUI reads legacy notification booleans as fallbacks for individual preferences. Startup clipboard suggestions run only when enabled and ignore bare IDs. Disabling queue history omits queue records and sanitizes the previous settings copy under the same lock. Clearing history applies that save immediately while retaining the working queue and PDFs. It also clears session Activity, batch results and cleanup undo.

### Performance and language

Tk validates performance and troubleshooting edits before a run can change rows or create folders. The run snapshots concurrency, rendering batch size, request attempts, network timeout and the per-pass browser timeout. Invalid edits leave the last valid values available for persistence. Invalid stored troubleshooting values use model defaults. The local browser test renders a generated page in a disposable profile through the GUI PDF dispatcher. It uses its own deadline and makes no document requests.

The application supports English, Romanian, French and German. Locale catalogs are tested for exact key and placeholder parity. Core messages and retained Activity entries keep the language used at production time. Live GUI status and controls are translated when the language changes.

## External dependencies

- `curl_cffi` fetches the document page.
- `requests` and `urllib3` handle page, image and font requests with per-thread sessions and bounded waits.
- `PyMuPDF` handles assembly, page insertion, metadata, bookmarks, merging and export.
- `Pillow` converts images that PyMuPDF cannot insert directly.
- Tkinter and Tcl/Tk provide the GUI and startup dialogs.
- Edge, Chrome, Chromium or Brave renders selectable text. An explicit executable takes priority. Otherwise `browser.py` checks `SCRIBD_BROWSER`, `CHROME_PATH` and `BROWSER_PATH` before platform-specific candidates.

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

## Compatibility and ownership

`tests/test_public_contract.py` protects public call signatures, lazy exports, exception identities, CLI flags and defaults. The CLI returns 0 for success, 1 for expected operational or input errors, 2 for argument parser errors or unexpected download errors and 130 for interruption. See [CLI exports, merges and exit codes](README.md#cli-exports-merges-and-exit-codes).

The CLI calls `download_document()` directly for a single input without `--dest` and `download_documents()` otherwise. The GUI calls the internal scheduler with a per-item observer. Both use the same document operation. Each document owns its workspace, asset executor, byte budgets and output reservation. The renderer holds a profile lease through printing. The shared PDF thread owns native PDF handles. Combined cancellation signals stop new submissions and are checked before publication. Workers finish or acknowledge interruption before cleanup. Only the owning transaction removes its temporary file.

## Testing strategy

The offline suite uses fixtures, temporary directories, fake transports, mocked processes and display-independent GUI harnesses. Real Tk tests exercise widgets, modal dialogs, keyboard actions, translated layouts and multi-batch recovery. They run serially. Browser integration tests use local fixtures with an installed Chromium-based browser. See the [test map](CONTRIBUTING.md#test-map) for the suites covering each area.

- URL, page-range, filename, and localization validation.
- Settings round trips and atomic failure behavior.
- Source aliases, foreign partial files, and concurrent destination collisions.
- Active HTML/CSS, unsafe redirects, and empty/challenge pages.
- Cancellation quiescence, progress accounting, and browser process behavior.
- GUI run isolation, deferred close, persistence failures, queue restoration, and asynchronous PDF operations.
- Queue transfer conflicts, settings autosave, destination cancellation, priority changes and one-time staged starts.
- Page exports, merge order, bookmarks, target conflicts and partial PDF sequences.
- Recursive cleanup and symlink/reparse-point handling.
- Packaging and console startup smoke checks.

Live Scribd compatibility and visual PDF fidelity still require a separate manual test with documents the user has the right to download. Automated CI uses offline fixtures.
