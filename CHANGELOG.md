# Changelog

All notable changes to this project are documented in this file. The format is
based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [1.6.1] - 2026-12-31

### Fixed

- The Help window uses a larger proportional font, clearer headings and more
  space between wrapped lines.

- Aligned queue and PDF terminology across English, Romanian, French and
  German. Localized numeric option errors and the app's filename and link
  editor buttons.
- Improved count labels and localized decimal and percent displays. Binary
  file sizes use MiB, or Mio in French. Input formats and stored values are
  unchanged.
- Expanded the localized Help reference for conditional controls and corrected
  its descriptions of queue shortcuts and browser settings. Help text scrolls
  by keyboard, and F1 works inside text editors and on PDF results.

### Upgrade and rollback

Close the app, back up its settings, and keep the previous installation.
Extract 1.6.1 separately. Existing settings, queues and PDFs need no conversion.
To roll back, close 1.6.1 and restore the earlier settings copy before opening
the previous version. Interrupted downloads start over when you restart them.

## [1.6.0] - 2026-12-31

### Added

- Offline Help in all four languages, with task guides and a control reference.
- Contextual F1, inline help in review dialogs and tips on hover or keyboard focus.

### Fixed

- Closing Help explicitly returns keyboard focus to its originating control.

## [1.5.1] - 2026-12-31

### Changed

- Download buttons explain their scope, including entries hidden by filters.
- Queue cleanup says which entries it removes and that saved PDFs stay on disk.
  File recovery, retries, pause and the one-time next-batch start use clearer labels and hints.
- Activity explains which log entries it copies and the limits of partial masking.
  Queue privacy controls distinguish saved history from the current session.
- PDF reviews explain download scope, original file preservation, page extraction
  and merge inputs before starting work.

### Fixed

- Translated Activity export buttons wrap inside narrow windows, and download
  controls share available rows to preserve queue space.
- Closing the queue import review now releases its child widgets on the Tk
  thread, preventing later cleanup on a background thread.
- Closing PDF Actions now removes its Tcl variable callbacks before destroying
  the controls and releases the remaining widget and variable references on
  the Tk thread.

### Upgrade and rollback

Close the app and back up its settings before upgrading from 1.5.0. Keep the
previous installation and extract the new bundle separately. To roll back,
close the app and restore the earlier settings copy before opening 1.5.0.

## [1.5.0] - 2026-12-30

### Added

- Search the queue by title, document ID, file or folder. Filter by status,
  move pending rows, and preview filename patterns before applying them.
- Prepare a second batch while downloads run. Start it manually or opt in to
  one automatic start after a clean finish.
- Export and review queue lists with links, names and folders. Imported rows
  always require a manual start.
- Review actual page ranges and merge order for saved PDFs. Set up optional
  page exports and a merge before a download batch, with a choice of what
  to do if a source fails. Full originals are kept.

### Changed

- The GUI saves queue changes during the session and checks for concurrent
  settings changes. Restart restores the queue. A running document goes back
  to Pending and starts from the beginning when requested.
- Download folder checks run in the background. Cancel during the check to
  return to the queue without starting the batch.
- The CLI keeps its flags and defaults. Standalone PDF export and merge keep
  their separate result actions.

### Upgrade and rollback

1. Close the app, back up the settings file and keep the previous installation.
   Existing PDFs need no conversion.
2. Extract the full Windows ZIP into a new folder or update the source
   checkout. Open the app and check the restored queue, paths and preferences.
3. To roll back, close 1.5.0 and restore the pre-upgrade settings copy before
   opening 1.4.1. Keep the current settings copy if you plan to return to 1.5.0.
   Copies and queue transfers can contain private document links and paths.

## [1.4.1] - 2026-12-29

### Added

- Repair a failed row in Details and retry it without rebuilding the queue.
- Locate a moved PDF or explicitly download it again. Undo the most recent
  queue cleanup during the same session.
- Choose independent completion alerts, clipboard suggestions, queue retention,
  performance presets, and request and rendering limits in Settings.
- Filter recent Activity by run, errors, or a selected row. Copy or save the
  retained log, or copy a version with common URLs and paths masked.

### Changed

- The latest batch result stays visible with actions for its files, folders, and
  failures. Summary dialogs are off by default. Automatic folder opening applies
  only after a batch saves to one folder and was never cancelled as a whole.
- CLI and Python API defaults stay the same. During shutdown an active PDF
  operation can finish without opening its usual completion dialog.

### Upgrade and rollback

1. Close the app. Keep the previous installation and copy the settings file.
   Existing PDFs need no conversion.
2. Extract the entire Windows archive into a new folder, or update the source
   checkout. Check the restored queue and completion preferences.
3. To roll back, close 1.4.1 and restore the settings copy before opening an
   earlier installation. Older versions can interpret a Missing row as Pending.
   Saving in 1.3.1 discards the newer privacy, diagnostics, and layout settings.

## [1.4.0] - 2026-12-29

### Added

- Inspect a document's full link, status, error and saved path in Details.
  Use Shift+F10 or Menu for row actions, F2 to name an output and Enter to
  open a saved file. Tab moves out of the link editor.

### Changed

- Download queued starts pending documents. Add & download includes new links
  with a live count. Use Download Selected, Retry failed or Restart cancelled
  to explicitly restart previous attempts. CLI and Python defaults are unchanged.
- Batch processed measures the share of work accounted for. The current run
  shows saved, failed, cancelled, active and waiting counts, including while paused.
- The queue grows with the window. Pin the link editor open, resize Activity
  or collapse either panel. Row actions follow the selection. Translated
  controls wrap at larger display scales and the primary button has higher
  contrast in the dark theme.

### Fixed

- Open a completed PDF or inspect a failed row while other documents are still
  running. Cancellation requests remain visible until the worker responds.
- Keep unmatched lines from pasted and imported text, count duplicates and
  prevent unusable drafts from starting unrelated queued downloads.

### Upgrade and rollback

1. Close the app and back up your settings file. Keep the previous installation.
2. Extract the full ZIP into a new folder or update the source checkout. Existing queues and PDFs need no conversion. Review failed and cancelled rows separately before restarting them.
3. To roll back, close 1.4.0 and reopen 1.3.1. Saving in 1.3.1 drops the editor pin and Activity preferences. Restore the backup if needed. The older Download action can restart failed and cancelled rows.

## [1.3.1] - 2026-12-28

### Changed

- Open the Windows GUI faster by skipping the separate Python check on a normal launch and loading download and PDF libraries on first use.

### Fixed

- Hide the console window during Python checks when opening the GUI from the Windows VBScript launcher.

### Upgrade and rollback

1. Close the app and keep a copy of your settings file and previous installation.
2. Extract the complete Windows ZIP into a new folder, or update your source checkout and reopen the VBScript launcher. Existing settings, queues and PDFs need no conversion.
3. To roll back, close 1.3.1 and reopen v1.3.0. Restore the settings copy if needed.

## [1.3.0] - 2026-12-27

### Changed

- Existing commands, Python 3.10 support, download defaults, queue format and output naming are unchanged. The GUI still starts through run.py, the VBS launcher or python -m scribd_dwlder.gui.
- Windows package checks now verify both themes, the native notice files and offline PDF output. Unknown nested libraries fail packaging.

### Internal changes

- Keep the public scribd_dwlder, scribd_dwlder.core and scribd_dwlder.gui entry points. Private helpers moved into modules for parsing, transfers, assets, rendering, storage, PDF operations and scheduling. The GUI separates controls, themes and worker events from window lifetime.
- Check public call signatures, callback types, branch coverage, installed imports and generated PDFs during development.

### Upgrade and rollback

1. Finish active work and close the app. Copy settings.json and keep the previous installation. Existing PDFs need no conversion.
2. Extract the complete Windows ZIP into a new folder or install the new source package in a separate environment. Start it and check the saved queue, language and destinations. No settings migration is required.
3. To roll back, close 1.3.0 and reopen v1.2.3. Use the saved settings copy if needed. Set SCRIBD_CONFIG_PATH to a copy to test recovery without touching current settings.

Windows may retain browser cache files after profile reuse. Automated checks use generated documents. Live site compatibility remains unverified.

## [1.2.3] - 2026-12-27

### Fixed

- Keep queue actions accessible on short displays and preserve completed work when closing during a download.
- Match new GUI links by document ID. Existing duplicate rows keep their names and destinations.
- Preserve rotated and cropped PDF links and promote surviving bookmarks when a parent is omitted. PyMuPDF 1.24.14 or newer is required.
- Reserve the requested merge filename before naming page exports. Automatic exports receive unique names. An explicit merge replaces an existing non-source destination only after success.
- Verify scan and searchable text output in both the built and extracted Windows applications.

## [1.2.2] - 2026-12-27

### Fixed

- Reject gaps and conflicting page records. Detect missing trailing pages when the source declares a reliable total.
- Validate downloaded and inline images before saving. A required image that cannot be decoded or exceeds 64 million pixels stops the download if alternatives fail.
- Preserve page dimensions with styled borders, retry missing font families on alternate hosts and report unresolved fonts.
- Allow normal response header latency while retaining cancellation and transfer deadlines.
- Write Windows queue settings within the same 4 MiB limit used when restoring them. Advance filename suffixes after repeated collisions.
- Wait for native PDF work before cleanup. Interrupted CLI PDF actions now return exit code 130.

## [1.2.1] - 2026-12-27

### Fixed

- Decode compressed page and asset responses before parsing and byte accounting.
  Reject incomplete responses, avoid reading intermediate redirect bodies, and
  share the transfer deadline across redirects.
- Protect original downloads when combining `--pages` with `--merge`. Page
  exports preserve navigation to retained pages.
- Keep captions and styled images in browser layout, and compensate for
  sub-point browser rounding when matching scanned and rendered pages.
- Serialize application PyMuPDF calls on a dedicated worker. Network requests
  and independent browser jobs remain parallel.
- Check Python dependencies in the Windows launcher, bound UTF-8 filenames and
  settings reads, and handle malformed theme values at startup.
- Account for temporary files throughout rendering and discard superseded
  render batches unless temporary files were requested.

### Performance and verification

- Reuse complete HTTP connections, copy contiguous PDF pages together, and
  use 40 pages per browser pass by default. Existing GUI settings are retained.
- Parse mixed links and numeric IDs in input order with a single pass over lines.
- Add real widget, compressed HTTP, and mixed-document integration tests. Check
  release provenance and native inventory against each Windows archive.

## [1.2.0] - 2026-12-27

### Security

- Reject CSS image functions and escaped/secondary font sources that could load
  local files into rendered PDFs despite the passive-content allowlist.
- Treat malformed asset URLs and pathological remote page geometry as bounded,
  controlled input instead of leaking parser exceptions.

### Added

- Document-wide downloaded-data, temporary-storage, and page-count budgets,
  bounded executor submission, and strict validation for every download option.
- Real offline Chromium rendering tests, including a local-file canary, plus
  branch coverage and macOS/newer-Python CI smoke jobs.
- Versioned native-runtime notices, a hashed native-file inventory, release
  dependency hashes, and pinned GitHub Actions revisions.
- Self-contained wheel/sdist validation and release archive validation both
  before artifact upload and immediately before publication.
- Atomic settings backups and revision-based conflict detection between running
  application instances.

### Changed

- Response watchdogs now close blocked transfers on cancellation or total
  deadline expiry; AVIF is no longer negotiated without a supported decode path.
- CLI SIGINT handlers set cancellation before executor unwinding, and parallel
  terminal output is serialized and finalized exactly once.
- The VBScript launcher starts the sibling windowless interpreter of the exact
  Python environment that passed its dependency checks.
- Temporary cleanup rejects linked roots and has real read-only/symlink/junction
  integration coverage.
- Windows packages exclude unused optional native packages and include complete
  native notices, provenance, architecture documentation, and extracted-ZIP smoke
  tests. This release supersedes v1.1.0's incomplete native notice collection.

### Fixed

- Open PDF no longer opens an unrelated previous result for a pending selection;
  queue index rebuilding rejects duplicate IDs without partial mutation.
- Deeply nested or oversized settings files fall back safely instead of
  preventing GUI startup.
- Attached language options localize help correctly, and destination/name
  parsing and post-download action orchestration have direct regressions.

## [1.1.0] - 2026-12-26

### Added

- Windows x64 folder-based GUI distribution, companion CLI executable, license
  collection, SHA-256 checksums, packaged smoke tests, and tag-driven GitHub
  Release automation; the Python and VBScript workflows remain supported.
- GNU AGPL-3.0 licensing and corresponding-source/third-party notices.
- Installable `scribd-downloader` console command, packaging metadata, bounded
  dependency constraints, development tooling, and Windows/Ubuntu CI.
- Offline regression tests for parsing, persistence, PDF operations, HTML/CSS
  safety, redirects, resource limits, cancellation, browser lifecycle, and GUI
  run state.
- Architecture, contributor, development, and testing documentation.
- Typed GUI worker events and a display-independent queue model.
- Explicit errors for missing/empty page content, unsafe asset URLs, oversized
  responses, source/output aliases, and settings-write failures.

### Changed

- Cancellation now waits for worker and browser-process quiescence before
  returning or cleaning temporary state.
- Downloads, page export, and merges use operation-owned unpredictable temporary
  files; downloads publish without overwriting concurrent destination winners.
- Batch progress uses fixed terminal/active accounting, and per-item
  cancellation no longer counts as batch success.
- Page HTML, inline CSS, font CSS, image references, and every redirect target
  are validated against passive Scribd asset allowlists.
- Headless rendering uses a restrictive offline Content Security Policy and no
  special local-file access flag.
- Browser stderr uses bounded temporary files; POSIX timeout/cancellation kills
  the complete browser process group.
- HTTP responses are streamed with byte limits, cancellation checks, deadlines,
  and deterministic response closure.
- GUI close persists only after active work stops; PDF merge/export no longer
  blocks the Tk event loop.
- The GUI uses clearer section cards, refined light/dark palettes, grouped queue
  actions, responsive translated hints, and more readable progress and log areas.
- Full queues are restored, custom-only selections do not require a shared
  folder, and missing PDFs/settings failures are reported explicitly.
- CLI merge and numeric-option validation happens before expensive work;
  argparse localization is scoped and restored.
- Image fallback preserves transparency, positioned images retain HTML layout,
  empty PDFs do not create invalid bookmarks, and all font hosts are attempted.

### Fixed

- Lookalike/non-Scribd URLs, embedded unrelated URLs, and empty page-range
  segments are rejected.
- Windows recursive cleanup no longer follows symlinks or reparse points when
  changing permissions.
- GUI events from cancelled runs cannot mutate later runs, and one bad event no
  longer stops queue polling.
- Launcher errors for old Python and missing Tkinter are actionable, including
  under `pythonw`.
