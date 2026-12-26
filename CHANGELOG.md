# Changelog

All notable changes to this project are documented in this file. The format is
based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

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
