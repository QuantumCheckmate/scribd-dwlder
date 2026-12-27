# Scribd PDF Downloader development plan

Baseline **1.2.1** at **c7b0f55** on main. This is a proposed sequence of commits. All checkboxes start open. The numbers describe order, not existing Git commits. A checkpoint means a maintainer can publish after verification. Nothing in this plan creates a tag or a release.

## How to use this plan

Start with C01. Make one independently testable change per numbered commit, using the heading as its suggested subject. Work in order unless the dependency map permits a separate branch. Keep test fixtures in the same commit as the behavior they protect. First demonstrate the failure on the parent locally, then commit the fix with a passing regression. Use the release checklist at the end for each version.

| Milestone | Commits | Outcome | Publish when |
|---|---|---|---|
| 1.2.2 | C01–C12 | Preserve document contents, saved queues and output files | All three high-priority cases and M1–M5 pass, including real rendering and interruption tests |
| 1.2.3 | C13–C22 | Correct GUI, navigation, export and merge behavior | All 13 findings have passing regressions and the packaged application can produce a PDF offline |
| 1.3.0 | C23–C41 | Separate responsibilities while preserving public behavior | Compatibility, distribution, performance and platform checks pass after the moves |

The extra patch release separates urgent correctness work from layout and navigation changes. If C13–C22 are ready before the first tag, combine the patch releases, omit C12, and use the next unused patch version in C22. Never reuse a published version. Keep the structural work separate even if the two patches ship together.

### Evidence and coverage of the review

The original Windows run used Python 3.12.10. All 369 tests and 135 subtests passed with Windows filesystem link support. Ruff, the wheel, extracted source distribution, installed CLI and real local browser checks passed. The initial sandboxed coverage run reported 69% with two permission failures and one skip. Measure again on a fully passing run before setting any threshold. Live Scribd compatibility, a fresh frozen build, Linux and macOS were unverified in that review.

File positions below refer to the baseline. Search by symbol after moving code. The descriptions distinguish observations from proposed changes.

| ID | Observed behavior | Baseline location | Commit |
|---|---|---|---|
| H1 | HTML accepted as an image produced a broken-image icon in a successful PDF | core.py 773–808, 854–862 | C03 |
| H2 | Page records 1 and 3 became a two-page success. Duplicate numbers overwrite earlier records | core.py 257–341, 2092–2096 | C02 |
| H3 | A 2 px border was read as page width. The result was 1.5 × 225 pt with no visible text | core.py 924–926, 989–999 | C04 |
| M1 | A 1.25 s wait for headers hit a 1 s timeout despite a 5 s budget | core.py 518–552 | C05 |
| M2 | Failure of two fonts returned a newline and skipped the next host | core.py 1072–1084, 1114–1123 | C06 |
| M3 | A successful Windows save of 14,629 records loaded as an empty queue | settings.py 57–72, 167–179 | C07 |
| M4 | A dangling link repeatedly won selection of the same unavailable name | core.py 1755–1789, 2379–2385 | C08 |
| M5 | A simulated interrupt let a PDF worker recreate a cleaned-up partial file | pdfworker.py 19–30, core.py 2364–2436, cli.py 63–82 | C09–C10 |
| M6 | The queue disappeared at 1000 × 688. Advanced grew the window to 940 px | gui.py 861–897, 899–906, 1607–1630 | C14–C15 |
| M7 | A link moved off the page after exporting a 90° rotated PDF | core.py 2552–2584 | C16 |
| M8 | Completion during the close prompt could leave the window permanently closing | gui.py 2832–2906, 3539–3573 | C13 |
| L1 | Adding ID 123 and its localized URL separately created duplicate rows | gui.py 1781–1795, 1913–1936 | C18 |
| L2 | A blank parent bookmark left a child at an invalid hierarchy level | core.py 2629–2657 | C17 |

One additional CLI case reproduced during the review is tracked in C19. It is separate from the 13 numbered findings. C20–C21 and the 1.3.0 tooling work address verification gaps and maintainability recommendations.

### Dependencies and rules for every commit

- C02–C08 can branch from C01. C10 builds on C09. C11 integrates C02–C10. C13–C19 can start on the stabilized download code, with C15 after C14. C21 uses C20. C23 freezes the public behavior of the shipped patch before code moves begin.
- Preserve Python 3.10 syntax and the public package and core imports. Keep the CLI, GUI, module entry point, installed command, VBS launcher and both Windows executables working. Do not change the settings schema or CLI defaults during extraction.
- Keep all Tk calls on the main thread. Preserve run and operation IDs, per-item cancellation, bounded submission, pause semantics and single-threaded PyMuPDF access. Every task that can still touch a temporary file must finish before cleanup.
- Keep host and redirect checks, HTML and font filtering, offline rendering policy, response and temporary budgets, browser profile locks and process cleanup in force. Preserve user-selected destination semantics, source alias checks and no-overwrite publication for downloads.
- For new messages, change English, Romanian, French and German together. Check placeholder parity and actual formatting. Update README.md for observable behavior and ARCHITECTURE.md for changed ownership or lifecycle rules in the same commit.
- Use generated fixtures, fake transports, isolated configuration, temporary directories and loopback servers. Keep live content, browser profiles, real settings, generated PDFs and build outputs out of Git. Follow CONTRIBUTING.md for the full pre-commit checks listed below.

## Milestone A · 1.2.2 · Download and persistence reliability

### [x] C01 · test · Establish a repeatable offline review baseline

1. Record the exact Git revision, OS, Python, browser and installed dependency versions in the validation notes. Run the complete suite and branch coverage with hard links and junctions available. Separate unsupported-platform skips from failures.
2. Consolidate small reusable fixture builders for metadata, page JSONP, valid raster bytes and PDFs with page markers. Extend the existing tests where possible. Keep browser and Tk setup optional outside their integration tests.
3. Add a green control using consecutive pages, an authentic generated scan, a selectable caption and a pre-existing output. Check the saved path, order, text, dimensions and original bytes. Capture baseline runtime, browser launch count and temporary storage for C39.

**Done when** the clean checkout passes and a developer can reproduce the mixed fixture without contacting Scribd. Preserve the baseline results with the change review.

### [x] C02 · fix · Reject incomplete or conflicting page metadata [H2]

1. In parse_document_html, collect page records before the dictionary can discard conflicts. Compare normalized dimensions, content URL, fonts and blur state. Coalesce identical repeats and reject conflicting records for the same page number.
2. Sort valid records. Check the supported one-based sequence for a missing first or interior page. Use a reliable declared total when present to detect a missing tail. Do not infer a missing final page solely from the highest number seen. Confirm numbering assumptions against supported fixtures before enabling stricter checks.
3. Keep numeric bounds and max_pages. Detect gaps through adjacent comparisons without allocating an array sized by the largest page number. Raise a localized DownloadError before page requests, browser startup or output reservation. Limit the list of missing numbers in the message.
4. Cover 1,3, a missing first page, a declared missing tail, out-of-order complete input, equivalent repeats, conflicting repeats, invalid numbers, no pages, and the exact page limit. Keep valid blurred previews in order. Test a batch where only one document is incomplete.

**Done when** input 1,3 cannot produce a successful two-page result. A valid out-of-order fixture yields the correct sequence and unrelated jobs finish.

### [x] C03 · fix · Verify raster assets before accepting them [H1]

1. Replace the extension fallback in _image_ext_from_bytes and the length-only acceptance in download_image with a content check. Identify supported formats from actual bytes, validate dimensions and image integrity with the existing image library, and handle unsupported or undecodable data explicitly. Do not rely on MIME type, suffix or a 64-byte cutoff.
2. Verify both the direct scan and browser-rendered paths. Use bounded decoding appropriate to the supported formats. Preserve original JPEG bytes, alpha handling, WebP conversion and explicit AVIF behavior. Apply the same acceptance rule to reused local assets and to inline raster data before rendering.
3. Let a bad response try the remaining permitted candidate within the existing retry limits. Keep cancellation, disallowed URLs and exhausted budgets terminal. Charge transferred bytes on failed attempts and account for temporary files once. Never reuse a partially written image.
4. In test_pdf_fidelity.py and test_browser_integration.py cover a 200 HTML response longer than 64 bytes, a misleading JPEG header, truncated data, a valid small image, a working second candidate, and complete failure. Include a mixed page whose caption alone would make the PDF look plausible.

**Done when** invalid required images prevent publication, a valid alternate image is visible at the expected location, and the direct scan retains its original quality. Check actual image dimensions or rendered pixels, since a broken-image icon can itself appear in the PDF image list.

### [x] C04 · fix · Read exact page width and height declarations [H3]

1. Read the sanitized newpage wrapper's style attribute as declarations. Match width and height by exact property name, with case and whitespace normalized. Preserve the last applicable valid declaration and respect supported priority rules. Handle unsupported units by retaining bounded metadata dimensions.
2. Ignore border-width, min-width, max-width, line-height and related properties when selecting physical page dimensions. Apply fallback dimensions before constructing a synthetic wrapper. Share parsing with the direct-image classifier where semantics agree.
3. Test conflicting property order, mixed case, repeated declarations, decimal pixels, malformed values, missing wrappers and missing metadata. Include mixed page sizes in one browser pass to exercise cropping.

**Done when** the real browser fixture with a 2 px border and a 400 × 300 px page produces a 300 × 225 pt PDF within the existing rounding tolerance, with the expected text visible and selectable.

### [x] C05 · fix · Separate response-header timeouts from body polling [M1]

1. Let _http_get wait for response headers within the remaining transfer budget. Retain the connect ceiling. Apply the short polling interval only after response headers arrive, where a poll can safely resume.
2. Preserve a single monotonic deadline across redirects and body reads. Ensure a stalled header wait can be interrupted within a documented bound, and that no background request outlives cleanup. Keep response closure, decompression, incomplete-body detection and connection reuse covered.
3. Extend test_network_limits.py with a loopback endpoint delaying headers by 1.25 s under a 5 s budget. Add cases for an expired deadline, cancellation during headers, slow headers after a redirect and a pause between body chunks. Use events to coordinate phases and generous timing margins.

**Done when** the delayed success needs one request, stalled requests stop within the agreed bound, and existing gzip, retry, cancellation and connection reuse tests still pass.

### [x] C06 · fix · Retry unresolved font groups on alternate hosts [M2]

1. Filter empty results before joining recursively split CSS. Track which requested font keys were resolved so partial success cannot suppress fallback for missing keys. Use the sanitized rules to identify usable families where available.
2. Retry only unresolved keys on the next allowed host. Preserve stable ordering, deduplication, the 60-key chunk limit, cancellation and shared budgets. Emit final fallback warnings once per unresolved font after all hosts are exhausted.
3. Exercise the real recursive _fetch_font_group with a fake HTTP layer. The existing single-font test mocks this helper and misses the newline case. Cover two failures yielding whitespace, one success plus one failure, sanitized-empty CSS, all hosts failing, and a fully successful first host.

**Done when** the backup host supplies missing fonts, working fonts are retained once, and the logs distinguish successful recovery from true fallback.

### [x] C07 · fix · Measure and write the same settings bytes [M3]

1. Serialize JSON once, encode UTF-8 once, check the exact byte length against MAX_SETTINGS_BYTES and write those same bytes in binary mode. Preserve atomic replacement, file and directory synchronization, locking, revision checks and the previous-file backup.
2. In test_settings.py generate records through QueueState.to_records. Test sizes one byte below, exactly at and one byte above 4 MiB, with Unicode and many newlines. Verify actual file size, byte-for-byte contents, returned revision and round-trip record count on Windows and POSIX.
3. Treat an existing oversized settings file as potentially recoverable. Keep the normal read bound and the existing conflict prompt. Explain how to preserve a copy and check the backup before overwriting an unreadable file. Ensure rejecting an oversized save leaves the old file, backup and open GUI intact.

**Done when** the previously observed 4,099,662-byte payload remains within the limit on disk, without expanding to 4,275,213 bytes. A successful save must reload with the same queue.

### [x] C08 · fix · Advance the output suffix after every collision [M4]

1. In _unique_output_path treat occupied directory entries, including broken symlinks, as unavailable. Use a per-operation set for the whole publication loop when the caller supplied no batch set. Preserve the caller's shared set even when it starts empty.
2. Advance the suffix on every failed create-if-absent attempt. Check cancellation while scanning and retrying. Release only the current operation's reservation. Keep hard-link publication and the Windows no-replace fallback. Propagate other I/O errors clearly.
3. Exercise direct and batch calls with dangling links, simultaneous writers, existing suffixes, a simulated repeated collision and cancellation. Use bounded test timeouts and a mocked collision on platforms without link support. Check that no original, link or foreign partial is touched.

**Done when** a blocked base name yields the next available suffix, active reservations are released after failures, and cancellation ends the retry loop promptly.

### [x] C09 · fix · Wait for native PDF work before releasing files [M5]

1. Retain the submitted future in pdfworker.py. On interruption cancel work that is still queued. If already running, signal cooperative cancellation where available and wait for the native operation to stop touching its files before re-raising the original interruption. Preserve the inline path for nested calls on the PDF worker.
2. Check cancellation before long assembly stages, immediately before save and before final publication. Keep temporary files, output reservations and profile ownership valid until the worker has finished. Never terminate a thread inside native PDF code.
3. Use events to hold a real save at a known point, interrupt the waiting caller, then release it. Cover work queued behind a different document and a nested worker call. Verify no late writes, callbacks, leaked reservations or accidental removal of another operation's files.

**Done when** the cancellation test cannot recreate a .scribd-*.part file after cleanup, and a subsequent PDF job succeeds on the same worker.

### [x] C10 · fix · Apply consistent CLI interruption semantics to PDF actions [M5]

1. Trace the single-document, batch, --pages and --merge paths through cli.main. Ensure the cancellation handler remains appropriate during post-processing. Restore the previous signal handler and finish terminal output exactly once on every exit path.
2. Give export and merge a cancellation check before replacing a destination. Preserve a previously published file if the interrupt comes after publication. Do not start later actions after cancellation. Keep public call signatures compatible and avoid changing GUI close behavior for ongoing PDF tools.
3. Extend test_cli.py with an interrupt while waiting on assembly, during export and during merge. Exercise quiet and interactive output. Add a subprocess signal test where the OS supports reliable delivery and a deterministic event-based equivalent elsewhere.

**Done when** interruption returns 130 without a traceback, no worker writes after the CLI returns, and an existing destination survives cancellation before replacement.

### [x] C11 · test · Verify the entire corrected download pipeline

1. Combine generated metadata, compressed page responses, validated images, an embedded test font that can be redistributed, and real offline Chromium. Use a private temporary browser profile. Include text, a scan, a mixed page, a page with a styled border and different physical sizes in one document.
2. Read the result after the worker finishes. Check one output per page, order, dimensions, selectable text, visible raster content, expected page classification and metadata. Run again with a smaller browser batch to prove equivalent results across browser passes.
3. Inject a missing page, invalid required image and an interrupt in separate runs. Assert no false success, expected localized diagnostics, no partial destination, and a valid sibling document in the same batch. Confirm temporary cleanup in normal mode and documented retention with --keep-temp.

**Done when** all high-priority failures are caught by end-to-end checks, including the two that previously produced plausible-looking but incorrect files.

### [x] C12 · release · Prepare 1.2.2 and run checkpoint A

1. Update the package version, CHANGELOG.md and packaging/windows/RELEASE_NOTES.md together. Document stricter handling of incomplete documents, invalid assets, fonts, timing, queue size and interruption. Clarify that an unknown page count limits detection of trailing omissions.
2. Complete the common release checklist. Manually verify one authorized mixed document and one image-only fixture, a large Windows queue round trip and cancellation during save. Inspect cleanup after both successful and failed rendering.
3. After the reviewed commit reaches main and all checks pass, use the annotated-tag procedure for **v1.2.2**. Record the exact SHA, workflow run, asset names and checksums. Postpone tagging if any downloaded fixture is silently incomplete.

## Milestone B · 1.2.3 · GUI and PDF tools

### [x] C13 · fix · Reconcile GUI state when a close prompt returns [M8]

1. Remember the run ID before opening the confirmation dialog. Tk can deliver worker events during a modal prompt. On return, inspect the current run, busy flags and pending-close state again. Cancel only the intended active run.
2. If completion already happened, finish the close immediately. If a PDF operation is outstanding, defer until its terminal event. Make saving and destruction idempotent across handler and polling paths. Leave the window usable after declining confirmation or a failed save.
3. In test_gui_reliability.py simulate success, failure and cancellation during askyesno, a stale event, a second close, an active PDF operation and a settings conflict. Cover a real terminal handler failing after it clears run IDs. Preserve enough state to recover affected tasks.

**Done when** each confirmed close saves and destroys at most once. No idle window is stranded with _closing set, and a different run cannot be cancelled by an old dialog.

### [x] C14 · fix · Keep queue actions reachable on short screens [M6]

1. Calculate the usable window area once for startup, saved geometry and the Advanced toggle. Clamp both size and position, including the title bar and taskbar allowance. Avoid enforcing 940 px as a lower bound on a 768 px screen.
2. Reserve room for the table heading and at least one selectable row. Let the activity panel collapse or scroll. Wrap or stack tool rows when labels do not fit. Provide a scrollable container if essential controls still exceed the available area. Preserve selection, keyboard focus and access to cancel and pause.
3. Test resizing with Advanced open and closed, both themes and restored geometry from a larger screen. Verify that opening Advanced cannot move the footer off-screen.

**Done when** at 1000 × 688 a user can select a row, change its destination, start a download, cancel it and reach the activity log without enlarging the desktop.

### [x] C15 · test · Exercise real Tk geometry, scaling and localization [M6]

1. Expand test_gui_widgets.py using isolated settings and suppressed clipboard access. Map the window on an available test display, allow layout to settle and measure the visible row rectangle and control bounds. A widget existing in the object tree does not prove it can be used.
2. Cover short, normal and wide windows, the four languages, both themes and the Advanced panel. Use representative combinations in CI and a manual Windows pass at 100%, 125% and 150% display scaling. Verify focus traversal and the activity scrollbar.
3. Run at least one required real-widget job on Windows and one Linux virtual-display job. Keep display-free tests available on headless hosts and explicitly report skips.

**Done when** CI fails for a hidden queue or unreachable essential action in the short-window fixture. Record tested dimensions and scaling in the release evidence.

### [x] C16 · fix · Preserve link placement on rotated PDF exports [M7]

1. Build a small source PDF with visibly marked link rectangles, an internal destination at a known point and an external URI. Use different source and target page sizes, rotation and crop origins. Include 0°, 90°, 180° and 270°.
2. In _copy_selected_pages convert the source link rectangle to the coordinate space expected by insertion. Handle internal target coordinates independently with the destination page's transform. Keep URI and other supported link types intact. Protect existing first-copy mapping, removal of omitted targets and bookmark promotion.
3. Reopen the exported PDF. Compare visible rectangles, point destinations and page indices to the marked fixture with a small point tolerance. Test unchanged order, 3,1,3, omitted pages and mixed rotations. Check the supported PyMuPDF versions before applying a transform unconditionally.

**Done when** every retained link overlays its original visible marker and opens the correct retained target. The 90° regression must remain inside the page bounds.

### [x] C17 · fix · Repair bookmark hierarchy after filtering [L2]

1. While nesting each source's table of contents below its document bookmark, track retained ancestors. Promote children of omitted parents to the nearest retained ancestor. Reset the stack for every source and keep the existing depth limit consistent for siblings.
2. Preserve document titles, filename fallbacks, page offsets and empty-source behavior. Decide explicitly how entries without a valid local target are handled. Do not silently discard an entire valid table because one entry is malformed.
3. Test a whitespace-only parent with a valid child, multiple missing ancestors, a later sibling, deep levels, a second document and an empty PDF. Reopen the merged file and assert the exact hierarchy, labels and destinations.

**Done when** the fixture that raised “bad hierarchy level in row 1” merges successfully, every document has its expected top-level bookmark, and source bytes are unchanged.

### [x] C18 · fix · Deduplicate GUI additions by document ID [L1]

1. Derive a stable identity through normalize_scribd_url for every valid queue record. Share the rule across paste, clipboard prefill, file import, Add to queue, Download All and restored queue lookups. Keep the first accepted URL and queue position. Avoid repeated scans for large pastes.
2. Preserve existing completed downloads, custom paths, names, errors and retry state. For older settings containing multiple records for one ID, retain distinct historical records and block new duplicates. Do not silently erase history. Keep invalid legacy entries removable. Removing the last copy permits adding that ID again.
3. Test separate additions of 123, a localized /doc/123/title and a /document/123 URL, same-paste duplicates, nonadjacent IDs, restored data, removed items and different document IDs with the same title. Keep deliberate repeated CLI jobs possible.

**Done when** GUI additions behave consistently across input methods, duplicate feedback explains the skipped item and a second paste does not alter the original row.

### [x] C19 · fix · Reserve the requested merge name before automatic exports

1. Reproduce the additional CLI case with 1.pdf and 2.pdf, --pages 1 and a requested merge path of 1 (pages).pdf. The current CLI writes both extracts and then rejects the merge because the first export occupies its own requested destination.
2. In _apply_output_actions validate the merge path against every original first. Plan generated names around that destination, originals, prior exports and existing files using normalized path and alias checks. Choose the next localized numeric suffix when needed. Keep user-selected replacement semantics separate from automatically generated export names.
3. Handle late name collisions without overwriting a file created by another process. Test relative and absolute names, case folding on Windows, equivalent paths, hard links, pre-existing exports, all four localized suffixes and partial batch success. Preserve URL order and the existing failure exit codes.

**Done when** the example yields two distinct extracts plus the merged file in the requested location, both original files are unchanged, and the CLI reports only paths actually written.

### [x] C20 · test · Exercise PDF creation inside the frozen Windows application

1. Extend packaging/windows/smoke_test.py beyond startup, --version, help and invalid arguments. Generate a tiny licensed or synthetic scan and text fixture in an isolated location. Exercise the actual packaged entry point with an offline self-test path that uses the normal rendering and assembly functions and accepts no remote fixture addresses.
2. Prefer a narrowly scoped diagnostic that generates its own fixed fixture and writes only to an operation-owned temporary directory. Keep ordinary user arguments, host restrictions and installed application startup unchanged. If a separate test harness is used, demonstrate that it loads the same frozen modules and native libraries as the release binary.
3. Have the independent smoke runner inspect the PDF for page count, ordering, known text, non-placeholder image dimensions and expected page size. Check GUI startup, settings write and clean exit with isolated AppData. Retain useful failure diagnostics without shipping the test output or personal state.

**Done when** a missing frozen rendering dependency causes a clear failure even when --version and GUI startup still work.

### [x] C21 · ci · Run the frozen PDF checks before and after ZIP extraction

1. Run C20 against both the built program directory and the extracted archive in windows-release.yml. Require a real supported browser for this job. Preserve detached checksum, CRC, revision, file layout, embedded Python and native inventory checks.
2. Keep publish dependent on the successful build. Test a deliberately incomplete fixture bundle in a packaging unit test. Confirm the job fails before upload or publication. Account for the extra smoke-test runtime within the workflow timeout.
3. Keep action revisions pinned. If tooling or a dependency changes, regenerate the appropriate lock in a clean environment, inspect the diff and validate native notice hashes. Avoid a runtime dependency upgrade in this commit unless required by the smoke runner.

**Done when** a main-branch build verifies both copies without publishing, and failed offline PDF generation prevents a release candidate from being uploaded as tested.

### [ ] C22 · release · Prepare 1.2.3 and run checkpoint B

1. Update the version, changelog and Windows release notes. Document the compact layout, document identity rule, treatment of historical duplicates, rotated links, promoted bookmarks and export naming. Explain the behavior of existing explicit merge destinations.
2. Perform one upgrade using a copy of 1.2.1 settings and another using 1.2.2 settings. Verify queue restoration, selected download, retry, per-item cancellation, change of language, close during completion, merge, export and reopen. Check a short display with Advanced expanded.
3. Run the common release checklist and tag **v1.2.3** only when the 13-item table and the C19 scenario are covered by passing tests. If the patches were combined, use the agreed patch number consistently and carry over all C12 checks.

## Milestone C · 1.3.0 · Architecture and engineering quality

The reviewed core.py contained 3,063 lines and gui.py contained 3,584. The 627-line CLI already has a reasonable boundary. Keep settings.py, models.py, gui_state.py, tempclean.py, htmlsafe.py, pdfworker.py and i18n.py focused. Use reduced coupling, clear resource ownership and testability to decide when a move is complete. File length alone is not a success criterion.

### Target package layout

~~~text
scribd_dwlder/
    __init__.py       Lazy public exports and version
    __main__.py       Module entry point
    cli.py            Arguments, terminal output, exit codes and post-actions
    core.py           Stable public interface and single-document orchestration
    batch.py          Scheduling, progress, pause and cancellation
    models.py         Shared value objects and exceptions
    network.py        HTTP clients, redirects, retries, deadlines and byte accounting
    parsing.py        Document identity, metadata, JSONP and page classification
    htmlsafe.py       Passive HTML, CSS, fonts and asset URL policy
    assets.py         Validated image and font acquisition and local rewriting
    renderer.py       Browser discovery, profiles, processes, HTML batches and splitting
    pdf.py            Counts, assembly, image fallback, merge, export and navigation
    pdfworker.py      Dedicated native worker, waiting and interruption
    filesystem.py     Naming, reservations, aliases and publication transactions
    tempclean.py      Platform-specific temporary cleanup
    gui_state.py      Queue records and typed events without Tk dependencies
    gui/
        __init__.py   Compatible GUI imports and main entry point
        __main__.py   Preserve python -m scribd_dwlder.gui
        application.py  Window lifecycle, wiring and preference collection
        controller.py   Queue actions, scheduling adapters and event handling
        widgets.py      Accessible controls, window geometry and layout
        themes.py       Palettes, fonts and theme styles
    settings.py       Atomic storage and revision checks
    i18n.py           Language selection and translation
    locales/          English, Romanian, French and German catalogs
~~~

### Dependency and ownership decisions

- The CLI and GUI use public operations and shared model types. Lower modules do not import the GUI, CLI or orchestration layer. Keep module imports lightweight enough for launcher diagnostics when dependencies are unavailable.
- Avoid a core/batch import cycle. Let the public batch wrapper supply its single-document callable to the scheduler. Supply narrow callbacks for progress and logging. Avoid a general-purpose service registry or a new framework.
- Each document owns its workspace, limits and output transaction. The batch owns scheduling, item events and shared naming coordination. The renderer owns browser processes and profile leases. The PDF worker owns native calls. The GUI controller mediates events while the Tk thread owns widgets.
- Keep public functions, documented re-exports, exception types, job ordering, optional parameters and return values stable. Move private mocks to the module that looks up each dependency. Do not maintain two implementations simply to preserve private patch paths.
- For every extraction, first identify callers, move code with its low-level tests, update imports and mocks, then rerun the public integration cases. Avoid mixing behavioral fixes and large formatting changes into a move. If a regression appears, revert the affected extraction independently and add a reproducer before retrying.

### [ ] C23 · test · Freeze public behavior and define module boundaries

1. Inventory package-level exports, supported core imports, function signatures, option defaults, exception identities, callbacks, CLI flags, exit codes, GUI launcher imports and settings records. Use the patched version as the reference.
2. Add compatibility tests for direct imports, lazy loading, nested PDF work, callback indices, ordering, one-URL and batch execution, old settings and the four language catalogs. Capture test doubles at genuine ownership boundaries.
3. Document the proposed dependency direction and resource lifetimes in ARCHITECTURE.md. Include the cancellation path from the UI through scheduling to publication.

**Done when** the behavior tests run against the still-unmoved code and catch a deliberately changed public signature or missing entry point during local verification.

### [ ] C24 · refactor · Centralize filesystem transactions

1. Move default directory lookup, filename sanitization, destination validation, normalization, reservations, source aliases, sibling temporary creation and publication to filesystem.py. Keep the existing lock and reservation set unique across direct and batch calls.
2. Expose distinct operations for automatic no-overwrite publication and intentional replacement of a chosen non-source path. Centralize ownership and cleanup, including exceptions before assembly. Keep platform-specific recursive deletion in tempclean.py.
3. Run test_core_filesystem.py, test_tempclean.py and the CLI collision cases. Include reserved Windows names, UTF-8 truncation, long suffixes, disconnected targets, hard links, dangling links, concurrent writers and untouched legacy .part files.

**Done when** download, export and merge share ownership rules, retain their different publication policies and release every reservation on failure.

### [ ] C25 · refactor · Isolate network transports and transfer budgets

1. Move thread-local Requests sessions, the document client, redirect handling, stream decoding, deadline calculation, cancellation watchdogs, retry timing and aggregate byte accounting into network.py. Keep source-specific metadata interpretation outside the transport.
2. Isolate any use of private response or socket internals behind one adapter with a tested fallback. Preserve separate connection and transfer limits, validation on every redirect, decoded-byte charging, close-on-error and reuse of fully consumed connections.
3. Test fake and real loopback responses, redirects, delayed headers, paused streams, compression, truncation, cancellation, exhausted budgets and retry counts. Verify no watchdog remains active after completion.

**Done when** no other module needs to inspect a raw socket or client-internal decoder, and the M1 regression stays green.

### [ ] C26 · refactor · Separate document parsing from I/O

1. Move URL normalization, ordered link extraction, document IDs, metadata and title parsing, JSONP decoding, page dimensions, visible-content checks and scan classification to parsing.py. Reuse htmlsafe.py for filtering. Define one direction for image-reference helpers to avoid a parsing/assets cycle.
2. Keep the parser deterministic. It accepts strings and model values and returns prepared values or controlled errors. Preserve relative URL handling, page bounds, font identifier limits, challenge detection and blur metadata.
3. Run URL, HTML, H2, H3 and image-classification tests without a network client or browser. Add a large mixed paste regression that protects first-seen order and avoids repeated scanning.

**Done when** page classification and document identity can be tested without a filesystem workspace or a downloader session.

### [ ] C27 · refactor · Give image and font acquisition one owner

1. Move candidate selection, raster validation, image fetches, font requests, host fallback, generated font rules, deduplication and local reference rewriting into assets.py. Keep the normalized source identity independent of the local filename.
2. Pass explicit transport, workspace, budget and cancellation dependencies. Preserve the stable ordering of distinct URLs and font keys. Return resolved assets and warnings with no live response objects. Keep the fixed renderer stylesheet with the renderer.
3. Re-run H1 and M2 plus inline assets, repeated references across pages, unresolved resources, transparency and unsupported formats. Verify one successful fetch per identical resource and correct accounting after retry.

**Done when** browser-ready pages reference only accepted local or allowed inline resources and the original scan bytes remain available to assembly.

### [ ] C28 · refactor · Consolidate native PDF operations

1. Move page counting, contiguous insertion, media-box cropping, direct scans, fallback conversion, metadata, range parsing, link mapping, extraction and merging into pdf.py. Keep execution and interruption policy in pdfworker.py.
2. Pass paths, immutable values where useful and page indices across the worker boundary. Keep native documents and page handles within the worker. Use filesystem transactions from C24. Retain inexpensive pure range parsing without a worker round trip.
3. Run worker, filesystem, fidelity and page-range tests. Cover shared fonts across contiguous runs, scan boundaries, repeated indices, malformed ranges, empty documents, M5, M7 and L2. Verify closed handles permit immediate file cleanup on Windows.

**Done when** all application PyMuPDF calls execute on the dedicated worker and the public PDF helper imports still work.

### [ ] C29 · refactor · Encapsulate the Chromium lifecycle

1. Move browser discovery, HTML construction, base CSS, profile locking, private fallback profiles, platform process helpers, bounded log capture, printing and recursive batch splitting into renderer.py. Delegate page counts to pdf.py.
2. Define one lifecycle for a browser profile lease and one for each print attempt. Preserve Windows Job Objects, POSIX process groups, cancellation, timeouts, clean shutdown and cleanup of superseded batches. Keep the persistent profile separate from disposable files.
3. Use fake processes for exceptional paths and real offline Chromium for text, mixed layout, dimensions and local resource isolation. Test concurrent profile contention, page-count mismatch, recursive split, keep-temp and budget reconciliation.

**Done when** a failed print releases the lease and helper processes, scans need no browser, and two overlapping documents can render independently.

### [ ] C30 · refactor · Separate scheduling and progress from downloads

1. Move job coercion, validation, per-item cancellation, pause, bounded submission, summary ordering and progress aggregation into batch.py. Pass the single-document operation explicitly from core.py. Place a shared bounded iterator in a neutral helper only if both callers need it.
2. Keep callback computation thread-safe. Deliver callbacks outside internal locks, preserve 1-based job indices and terminal accounting, and prevent late events from changing a completed item. A paused batch must let active jobs finish and honor cancellation of queued jobs.
3. Exercise zero jobs, all-invalid jobs, mixed success, one bad folder, per-item cancellation, global cancellation, pause/resume, a late success and concurrent callbacks. Verify executor shutdown before summary delivery. Keep the two-job 50% then 100% regression.

**Done when** the scheduler is testable with a fake document callable, and results retain input order regardless of completion order.

### [ ] C31 · refactor · Reduce core to public orchestration

1. Leave the stable public API and readable sequence of stages in core.py. Pass a small per-document context for resources that have the same lifetime, including options, limits, callbacks, cancellation and workspace. Keep per-batch state separate.
2. Make stage transitions explicit from metadata through page preparation, assets, rendering, assembly, publication and cleanup. Avoid a new abstraction for every helper. Preserve defaults of 8 asset workers, 2 documents, 40 pages per browser pass, 5,000 pages, 128 MiB per response, 512 MiB per document and 1 GiB of temporary assets.
3. Remove obsolete helpers after checking all entry points and mocks. Run every C23 compatibility case, all lifecycle regressions and the end-to-end fixture. Update the architecture diagram to the implementation.

**Internal checkpoint** Build and validate a wheel and source distribution before changing the GUI package. Verify the installed command and public imports from outside the checkout. This checkpoint does not require a release tag.

### [ ] C32 · refactor · Convert the GUI module to a compatible package

1. Move gui.py to gui/application.py in one commit. Add gui/__init__.py and gui/__main__.py in the same change. Preserve ScribdDownloaderGUI, main and documented import paths. Update relative imports and tests that patch module globals.
2. Retain the top-level gui_state.py and its display-independent imports. Keep calls through run.py and the VBS launcher intact. Check setuptools discovery and the PyInstaller GUI spec with the new package name.
3. Test the source launcher, module invocation, missing Tk diagnostics, isolated settings, startup and clean shutdown. Confirm importing the CLI still works without Tk.

**Done when** the old gui.py file and new package never coexist in a shipped tree, and both installed and source entry points resolve correctly.

### [ ] C33 · refactor · Extract themes and responsive widgets

1. Move palettes, named fonts, style configuration and theme painting into gui/themes.py. Move widget construction, grid behavior, scrolling, sizing and accessibility bindings into gui/widgets.py. Keep localized widget labels refreshable.
2. Supply commands as explicit callbacks. Keep menu enablement, task state and file operations outside widget construction. Preserve keyboard interaction, row multi-selection, busy styling, focus, short-screen behavior and the language selector.
3. Run the real Tk matrix from C15 and verify dark/light switches while work is active. Check that toggling the theme or language leaves progress, selection, log order and advanced settings intact.

**Done when** constructing the view requires no network, PDF work or real clipboard access and the M6 regression stays green.

### [ ] C34 · refactor · Move queue and worker coordination into a controller

1. Move add, remove, retry, selected execution, per-item cancellation, pause, event dispatch and PDF-operation coordination into gui/controller.py. Put pure record transformations and identity lookups in gui_state.py. Keep the controller testable through a small view interface.
2. Route all background messages through typed events. Preserve run and operation IDs, stale-event filtering, terminal reconciliation, queue order and deferred close. Pass snapshots of user options to workers. Keep prompts and widget access on the Tk thread.
3. Exercise a real event sequence from add through completion and restore, interleaved stale messages, failed terminal handling, per-item cancellation, PDF errors and M8. Verify pending selection cannot open an unrelated previous file.

**Done when** the controller tests run without a display and widget tests cover the remaining bindings and main-thread interactions.

### [ ] C35 · refactor · Limit the application shell to lifecycle and settings

1. Keep Tk initialization, DPI handling, view/controller assembly, preferences, event polling, dialogs and shutdown in application.py. Keep storage paths, revisions, locks and atomic writes in settings.py. Explicitly assign ownership of the polling timer and final close.
2. Test restoration of old settings, invalid themes, missing PDFs, failed or cancelled items, large queues, conflicting saves from two instances and user-declined overwrite. Preserve the last successful output and custom destinations when appropriate.
3. Verify the displayed language after restoration and document which GUI-generated messages are retranslated and which worker log lines retain their original text. Align the README and architecture description with the observed behavior.

**Done when** closing during work cannot lose queue changes, all four catalogs still format correctly, and the application shell contains no HTTP or PDF implementation.

### [ ] C36 · chore · Expand static checks in a separate change

1. Keep the existing E4, E7, E9 and F checks. Trial import sorting, bugbear, built-in shadowing, comprehensions and Python-upgrade rules against the Python 3.10 target. Review diagnostics before enabling individual groups. Separate mechanical changes from behavior fixes.
2. Resolve genuine errors, narrow any necessary exceptions to the affected lines or files and explain them. Preserve deliberate compatibility re-exports and PyInstaller conventions. Do not apply unreviewed bulk fixes to concurrency, signal or filesystem code.
3. Enable the selected checks in pyproject.toml and both CI paths. Add the corresponding local invocation and rationale to CONTRIBUTING.md. Keep formatting-only churn out of functional patches.

**Done when** the expanded Ruff configuration passes on a clean checkout, and linting requires no broad exclusion of application code.

### [ ] C37 · chore · Introduce gradual type checking at module boundaries

1. Choose one development-only type checker and document the command. Begin with models, queue state, settings, worker wrappers, scheduler callbacks and public return types. Type a minimal cancellation interface shared by threading.Event and the combined event view.
2. Define concrete types for render maps, job inputs, event payloads and progress callbacks. Narrow untyped dependencies at transport, Tk and native-library boundaries. Keep the Python 3.10 import path functional and avoid runtime dependencies solely for annotations.
3. Add a dedicated CI check. Review the dev extra, constraints and Windows lock together because the release workflow installs the dev extra. Keep checker binaries out of packaged applications. Extend coverage module by module as errors are resolved.

**Done when** mismatched callbacks or result types fail the focused check, while CLI and GUI startup still work with only runtime dependencies.

### [ ] C38 · ci · Turn coverage reports into a reproducible regression check

1. Compare fully passing coverage runs on the same CI platform and Python version. Capture branch detail and missing lines, especially the GUI controller, cancellation, storage failures, renderer splitting, transport fallback and publication exceptions.
2. Add meaningful missing branch cases before setting a floor. Derive the starting threshold from the repeatable passing baseline, document the rounding convention and raise it as coverage improves. Report conditional skips separately. Do not turn the original incomplete 69% run into a pass criterion.
3. Keep Windows and Ubuntu 3.10/3.12, macOS 3.12 and Ubuntu 3.14 checks from the reviewed matrix unless supported versions are deliberately revised. Keep real browser and widget jobs distinct from display-free unit tests.

**Done when** CI can identify which behavior lost coverage and a missing browser or display cannot silently satisfy a required integration job.

### [ ] C39 · perf · Compare the refactor against the patched baseline

1. Reuse C01 fixtures and rerun them on the last patch tag and the proposed 1.3.0 commit in the same environment. Include a large mixed paste, a restored queue, repeated assets, scans, text, mixed sizes, concurrent documents, and render groups of 39, 40 and 41 pages.
2. Record median elapsed time across repeated trials, peak memory, working-directory bytes, request counts, browser launches, PDF worker concurrency and cancellation latency. Distinguish cold and warm browser profiles. Compare page content and geometry before interpreting timing differences.
3. Keep deterministic assertions for queue bounds, one active native worker, deduplication, no leaked processes and no extra browser passes for identical inputs. Investigate repeatable slowdowns separately. Avoid flaky wall-clock limits on shared runners.

**Done when** the branch has a written before/after table, no unexplained resource or output regression and evidence for any proposed default change. Retain existing defaults unless a separate change is justified.

### [ ] C40 · build · Verify every distribution after the module moves

1. Check wheel and source archive membership for all extracted modules, GUI package files, locale catalogs, launchers, tests, notices and workflow sources where applicable. Confirm an install imports from its environment outside the source tree. Check module, console, GUI and VBS startup.
2. Build clean Windows x64 GUI and CLI artifacts. Check that dynamic imports and required native libraries are collected, the CLI still excludes Tk, and the GUI supports both themes. Repeat C20 against the build directory and an independently extracted ZIP.
3. Validate version, source revision, detached SHA-256, CRC, archive root, native file inventory, license texts and reviewed notice hashes. Verify package upgrades using copied settings and paths containing spaces and Unicode. Update the architecture diagram, packaging instructions and contributor test map.

**Done when** all shipped forms produce equivalent fixture results, unneeded development tools are absent and no source-tree path is required at runtime.

### [ ] C41 · release · Prepare 1.3.0 and run checkpoint C

1. Update the version, changelog and release notes. List observable changes and compatibility guarantees separately from internal module moves. Mention retained import paths and any intentional limitations. Include the migration and rollback instructions below.
2. Run the full common checklist against the exact candidate. Compare the public contract suite, C39 results and C40 artifact checks against the previous patch. Verify an upgrade and a return to the previous version with copied settings.
3. Publish **v1.3.0** through the existing annotated-tag workflow only after compatibility and platform evidence is recorded. If an extraction is still unstable, isolate or revert it before tagging. A module split alone does not justify shipping a regression.

## Common verification and release runbook

### Local checks for each commit

Run the focused tests named by the commit first. Then use the repository's full contributor checks in a development environment. The distribution check builds and installs in temporary environments, which can require access to build dependencies. The tests themselves should use offline fixtures.

~~~powershell
python -m pytest
python -m ruff check .
python packaging/check_distributions.py
python -m coverage run -m pytest
python -m coverage report
python -m scribd_dwlder --version
scribd-downloader --version
git diff --check
git status --short --branch
~~~

After C37 add the documented type-check command. Run the installed command from outside the checkout as well. Check the output version against the candidate. A successful source-tree invocation can mask a stale installation.

| Change area | Focused tests under tests/ |
|---|---|
| Metadata, links and HTML | test_core_security.py, test_htmlsafe.py, test_url_pdf_ranges.py |
| Transfers, cancellation and ownership | test_network_limits.py, test_core_lifecycle.py, test_core_filesystem.py, test_tempclean.py |
| Rendering and PDF fidelity | test_browser_integration.py, test_pdf_fidelity.py, test_pdfworker.py, test_url_pdf_ranges.py |
| GUI and preferences | test_gui_state.py, test_gui_reliability.py, test_gui_widgets.py, test_settings.py |
| Public boundaries | test_cli.py, test_models.py, test_i18n.py, test_launcher.py |
| Distribution | test_distribution.py, test_windows_packaging.py, packaging/check_distributions.py |

### Release candidate checks

- [ ] Confirm all planned fixes for this checkpoint have a regression and a recorded result. Review the diff since the last published tag. Record known limitations and material skips.
- [ ] Confirm the version in scribd_dwlder/__init__.py matches the changelog heading, Windows release notes, versioned links, CLI output and intended tag. Keep the dynamic version in pyproject.toml sourced from the package.
- [ ] Confirm both the Tests and Windows package workflows passed for the exact main commit. The current publish job depends on its Windows build. It does not independently wait for the separate cross-platform Tests workflow. Check both before pushing the tag.
- [ ] On clean Windows x64 Python 3.12, use a separate build environment and disposable checkout. The builder replaces its previous generated bundle. Keep any previous release archive elsewhere. Run the following commands in that environment.

~~~powershell
python -m pip install --require-hashes -r packaging/windows/requirements-release.lock
python -m pip install --no-deps -e ".[dev,packaging]"
$env:SCRIBD_REQUIRED_BROWSER = '1'
python -m pytest -q tests/test_browser_integration.py
python -m pytest -q tests/test_gui_widgets.py
python packaging/windows/build.py
python packaging/windows/smoke_test.py
$revision = git rev-parse HEAD
$metadata = Get-Content -Raw dist/windows/release-metadata.json | ConvertFrom-Json
python packaging/windows/validate_release.py --directory dist/windows --tag $metadata.tag --revision $revision
~~~

- [ ] Stop on any failing command. Compare the generated tag to the intended version independently. Extract the ZIP into a fresh directory and repeat smoke_test.py with --bundle pointing at its ScribdPDFDownloader folder. Run the frozen PDF fixture once C20 is available.
- [ ] Verify actual startup through run.py, the VBS launcher and both packaged executables. Use isolated settings. Exercise pause, resume, selected cancellation, retry, close while busy, language change, persistence, merge and page export.
- [ ] Inspect representative pages visually for clipped content, order, searchable text, image fidelity, transparency, bookmarks and clickable links. Check browser cleanup after success, failure, timeout and cancellation. Inspect the destination directory for stray temporary files.
- [ ] Keep any live compatibility check outside automated CI. Use only a document the tester is authorized to download. If no suitable document is available, record the unverified scenario in the release decision. Do not retain personal or copyrighted material in the repository.

### Triggering GitHub publication

This is a future maintainer action. Pushing a matching version tag can publish immediately after its Windows checks. Ordinary pushes to main build a candidate. A manual run against a branch is suitable for additional verification. Avoid running against an existing release tag because the current publish logic can replace existing assets.

1. Fetch tags and the remote main branch. Check for a clean working tree, confirm the intended tag is unused locally and remotely, and compare the exact reviewed SHA with origin/main. Stop if any value differs or a check fails. Do not tag a moving branch by name.
2. Select the version for the current checkpoint. The example below uses the first patch version. Run the read-only checks first and inspect the results before executing the separate publication commands.

~~~powershell
git fetch origin --tags
git status --short --branch
$version = '1.2.2'
$tag = "v$version"
$revision = git rev-parse HEAD
git rev-parse origin/main
git tag --list $tag
git ls-remote --tags origin "refs/tags/$tag"
python -m scribd_dwlder --version
~~~

Both tag lookups should succeed with no matching entries. Ensure the checked-out revision matches the approved workflow runs and package version. Once the maintainer approves publication, create and push only the annotated tag.

~~~powershell
git tag -a $tag $revision -m "Scribd PDF Downloader $tag"
git show --no-patch $tag
git push origin "refs/tags/$tag"
~~~

3. Monitor the Windows package build, real Chromium run, packaged application tests, archive validation, extracted smoke test, artifact upload and publish job. Confirm the second validation uses the same revision. A successful artifact upload alone does not establish that the release is public.
4. Open the published release. Check the title, notes, exact Windows x64 ZIP and detached checksum filenames, and corresponding source archives. Download both published files to a fresh folder and compare Get-FileHash -Algorithm SHA256 output to the detached checksum. Confirm the extracted CLI reports the intended version. Keep the unsigned-executable notice accurate.
5. Record the release URL, tag, SHA, workflow run links, verified digest, smoke results and any remaining limitations. Close only the findings whose acceptance tests passed.

### Failure and recovery

- **Before tagging**, fix the failing commit or revert the smallest responsible change. Rerun affected tests and both workflows against the new SHA. Never substitute an untested local archive.
- **After a tag build fails**, determine whether publication happened before retrying. A retry on an existing tag may replace assets. Keep published tags immutable. Use a new patch version for changed code and obtain a separate decision before replacing a published binary.
- **After a bad release**, document the affected versions and symptoms, direct users to the last verified release and preserve local PDFs and settings. Back up settings before trying an older build. Test recovery with a copy and publish a corrective patch with a regression for the failure.
- **For the architecture work**, bisect by extraction commit using the public compatibility suite and offline fixture. Revert in reverse dependency order if needed. Keep the prior patch branch available for urgent fixes while the refactor is in progress.

### Evidence to record at each checkpoint

| Field | A · 1.2.2 | B · 1.2.3 | C · 1.3.0 |
|---|---|---|---|
| Candidate SHA and reviewed changes | Pending | Pending | Pending |
| Test totals, skips, Ruff and branch coverage | Pending | Pending | Pending |
| Platform matrix, real browser and Tk | Pending | Pending | Pending |
| Source, wheel, Windows folder and extracted ZIP | Pending | Pending | Pending |
| Manual checks and known limitations | Pending | Pending | Pending |
| Publication decision and workflow links | Pending | Pending | Pending |
| Verified tag, release URL and SHA-256 | Pending | Pending | Pending |
