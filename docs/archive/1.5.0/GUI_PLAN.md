# Desktop GUI implementation plan

[Review](GUI_REVIEW.md) · [Progress and evidence](GUI_PROGRESS.md) · [Contributor checks](../../../CONTRIBUTING.md) · [Release procedure](../../RELEASING.md)

Baseline **1.3.1** at **063abbc**. Keep the existing one-window Tk application and the quick single-document path. The ordered sequence below contains 36 proposed commits. Use the ID in each commit subject. Work in order, and split a step with a letter suffix if independent fixes or reversions need separate evidence. The progress record is authoritative for completion.

| Stage | Work | Proposed checkpoint | Exit condition |
|---|---|---|---|
| A01–A08 | Live results and predictable commands | 1.3.2 folded into 1.4.0 after A06 | A user can trust a single run, see results early and retry without restarting cancellations. |
| B01–B08 | Queue layout and keyboard access | [1.4.0 review candidate with A](GUI_PROGRESS.md#release-review) | The table owns the spare space. Small windows, long translations and keyboard-only operation work. |
| C01–C09 | Recovery, diagnostics and settings | 1.4.1 | Recover a failed or moved file and finish an unattended download with useful feedback. |
| D01–D09 | PDF and batch workflows | 1.5.0 | Review order and filenames, prepare more work and keep a recoverable queue. |
| E01–E02 | Verification and retirement | Closeout | Prove upgrade, compatibility and packaging. Preserve the evidence and remove redundant local output. |

Versions are planning labels only. A checkpoint can stay on the working branch. Reassess numbering against published versions and compatibility before a release. No automatic version bump, tag, publication or replacement of existing assets.

## How to execute a commit

1. Fetch origin, compare the working branch **gui-improvements** with its upstream and review incoming main changes. Start from the prior verified step. Preserve unrelated work. Resolve divergence explicitly without force pushes.
2. Reproduce the issue offline or add an acceptance fixture first. Implement one change and its tests together. Keep Python 3.10 syntax, lazy GUI imports, public API signatures, CLI flags and defaults. Avoid releasing partially wired settings.
3. For every visible change update English, Romanian, French and German with matching placeholders, check actual text fit and update the README. Describe new ownership, persistence and concurrency rules in ARCHITECTURE.md. Never call Tk from a worker. Preserve run and PDF operation IDs, serialized PDF work, size limits, source protection and clean shutdown.
4. Run focused checks and the [contributor checks](../../../CONTRIBUTING.md#checks) with temporary configuration, fake transports and generated files. Use the test map below. Record failures, skips and fixes, update the tracker, inspect the staged diff and run git diff --cached --check. Stage only named files.
5. Commit with the listed subject, push tested groups to origin/gui-improvements and compare the remote SHA with the intended local tip. Record hashes in the next update to avoid self-references. Inspect the Tests workflow on the exact SHA. A push alone does not establish CI success. Keep tracking-only follow-ups separate if needed.

### Verification map

| Stage | Focused suites in tests/ and additional verification |
|---|---|
| A | test_core_lifecycle, test_public_contract, test_cli, test_gui_reliability, test_gui_widgets, test_url_pdf_ranges, test_i18n. Gate a fake worker with events rather than sleeps. |
| B | test_gui_state, test_gui_widgets, test_i18n and test_launcher. Use isolated Tcl interpreters per DPI. Verify on Windows and Linux Xvfb. |
| C | test_settings, test_gui_state, test_gui_reliability, test_gui_widgets, test_models, test_network_limits and local browser fixtures. Use copies for upgrade and rollback. |
| D | test_pdfworker, test_pdf_fidelity, test_url_pdf_ranges, test_core_filesystem, test_gui_reliability and test_settings. Inspect generated PDFs and repeat timings. |
| E | test_distribution, test_windows_packaging, test_launcher, all checks below and manual smoke tests. |

~~~powershell
python -m pytest -q
python -m ruff check .
python -m mypy
python packaging/check_distributions.py
python -m coverage run -m pytest -q
python -m coverage report --fail-under=58
git diff --cached --check
~~~

### Checkpoint procedure

- Review regressions and skips, game out rollback on a copy of old settings and keep all launcher paths functioning. Record exact source, OS, Python, measured outcomes, limitations and workflow links in progress. CI's Ubuntu coverage floor and the Windows local measurement are distinct.
- Branch pushes run Tests. The Windows package workflow runs on a PR targeting main, manual dispatch or main push. For a proposed release follow [RELEASING.md](../../RELEASING.md) on a clean main revision with both workflows passing. Verify real Tk and local browser, the two frozen executables, both themes, offline scans and text, extracted ZIP, matching metadata and checksum. Do not reuse the user's dist/windows folder for a release build.
- If a check fails, reproduce it locally, add a regression, correct it and repeat on the new SHA. For an unsafe change revert its focused commit, preserve queue and PDF data and mark dependent steps blocked. Never retag a published release.

### Coverage of the review

| Review area | Work |
|---|---|
| Existing strengths, startup and compatibility | A01, A08, B08, C09, D09, E01 |
| Screen space, table and actions | B01–B04, B08, D03 |
| Live outcomes, progress and command scope | A02–A07 |
| Drafts, clipboard and text import | A05–A06, B02, C05 |
| Recovery, cleanup, notifications and logs | C01–C05, C08–C09, D06 |
| Accessibility, language and contrast | B05–B08, C08 |
| Performance controls, troubleshooting and diagnostics | C06–C08, D08 |
| PDF tools and frequent batch workflows | D01–D07 |
| Rollout, housekeeping and retention | E01–E02 |

Keep the review's deferrals explicit. Revisit an embedded viewer only if opening external PDFs proves insufficient. Require evidence of demand and a privacy review before fetching metadata on paste. Measure prediction error across document types before adding ETA. Consider a toolkit change only for a documented limitation. Page-level resumption requires its own integrity and recovery design.

## A · Live results and predictable commands

### A01 · docs · Establish the review baseline and working agreement

1. Commit the review, this ordered plan and a separate progress record. Fetch the tracked source and record OS, Python and exact revision.
2. Run the offline suite, real Tk checks, lint, type checking, coverage and distribution checks. Separate sandbox restrictions from regressions.
3. **Verify.** Check relative links and plan-to-tracker IDs. Compare the working branch with GitHub after pushing.

### A02 · feat · Deliver a result for every scheduled document

1. Add a keyword-only result callback to the internal batch scheduler. Leave the public core signature, defaults, ordered return and CLI unchanged.
2. Report validation failures, completed futures, requested cancellation and shutdown reconciliation once each, outside locks. Deliver completed work before submitting replacements.
3. **Verify.** Use generated jobs with early errors, a gated job, success, pending cancellation and global stop. Verify indices, ordering, exactly-once delivery and public contract.

### A03 · fix · Apply each result on the Tk thread as soon as it arrives

1. Have the GUI worker subscribe to A02. Map one-based job numbers to stable row IDs. Add a typed event with run and row identity. Keep heavy imports deferred.
2. Share one outcome handler with the final summary. Save path, size, page count and reason, refresh controls and counts, retire cancellation, allow opening saved rows during a run. Ignore late events and reconcile missed outcomes without logging twice.
3. **Verify.** Block the third task. Before releasing it, inspect the first failure and open the second success. Replay a result, progress from an older run and the final summary. Check normal and deferred shutdown.

### A04 · fix · Separate queue-wide retry from cancelled work

1. Limit Retry failed to failures and expose Restart cancelled separately. Keep selection-based retry explicit. Show eligible counts and distinguish row actions from queue actions.
2. Label Pause queue and Cancel all, keep Resume, expose Cancel selected with its count. Mark requests as cancelling until confirmed. Retain an actual success if cancellation loses the race.
3. **Verify.** Run mixed pending, failed, done and cancelled selections. Pause with work in flight. Verify no new starts until resume and no stopped row revived by Retry failed.

### A05 · fix · Preview input and preserve rejected drafts

1. Add structured recognition in parsing.py while keeping extract_scribd_links compatible. Count in-paste and existing-ID duplicates, preserve unmatched lines, ignore surrounding prose and explain numeric IDs.
2. Share recognition between Paste, Ctrl+Enter and text import. Show added, skipped and review counts. Retain rejected text with an explicit dismissal. Keep single-link entry fast.
3. **Verify.** Test locale aliases, bare IDs on separate lines, UTF-8 BOM files, multiline prose, repeated links, punctuation, all-invalid and mixed drafts. No live metadata requests.

### A06 · fix · Make download scope explicit before starting

1. Derive captions and targets from one eligibility function. Default the main action to pending rows and valid drafts. Offer explicit inclusion of errors and cancellations. Show Add & download and counts as appropriate.
2. Stop after invalid input. Offer Download queued only without consuming drafts. Keep Download selected independent. Disable an empty start, preserve duplicate handling and make Paste obvious in an empty queue.
3. **Verify.** Intercept starts for every combination of draft, selected and queue status. A warning cannot launch old work. An accepted single link takes one action.

### A07 · feat · Show processed work and live outcome counts

1. Use run IDs to count saved, failed, cancelled, active and waiting items separately from queue totals. Refresh on state changes. Keep localized phase text and show how many are finishing while paused.
2. Call the percentage Batch processed. Keep equal document weights. Preserve cancelling and paused messages over progress. Clearly separate a completed run from its success rate.
3. **Verify.** Test 100% with errors, partial selections, a cancelled batch, two finishing while paused, progress bounds and zero remaining work.

### A08 · test · Verify the reliability checkpoint

1. Add an offline end-to-end Tk fixture for A02–A07 with isolated settings and deterministic barriers. Exercise late events, double starts, mixed selection, retry and close.
2. Review README, architecture, change notes and translations. Compare startup and public CLI/API behavior with A01. Run the checkpoint procedure.
3. **Verify.** All A cases pass on the pushed revision. If a patch candidate would include incompatible command defaults, hold those for the minor release and document the split.

## B · Queue layout and keyboard access

### B01 · refactor · Separate queue presentation from task identity

1. Extract display and eligibility helpers from widgets.py. Store view state separately from QueueState and preserve stable IDs and original ordering.
2. Show a custom name, readable slug or Document ID first, then actual title or filename when available. Show Shared or a short folder, preserve IDs and ellipsize long paths at a useful boundary.
3. **Verify.** Test URL-only, localized, encoded, duplicate-looking and very long names. No network or filesystem work to render pending rows. Existing record restoration stays valid.

### B02 · feat · Collapse input after successful intake

1. Keep header, language, theme and Settings compact. Offer Add links, a visible destination and Change. Expand on demand, on draft errors and for first use.
2. Add a scrollbar, recognition count, example, numeric-ID hint, Ctrl+Enter hint and pin-open preference. Collapse only after acceptance without rejected text. Reopen without losing undo or draft.
3. **Verify.** Compare empty, pinned, restored, pasted, loaded and partially accepted states. Focus returns to an appropriate visible control.

### B03 · feat · Allocate space to the queue and resize Activity

1. Replace competing scrolling regions with a flexible table and collapsible Activity divider. Keep transfer controls fixed. Remember divider size with bounds on restore.
2. Show latest event or error when collapsed, include a direct Activity action and preserve the selected row on resize, keyboard focus and Advanced toggles.
3. **Verify.** Measure six full rows at 1000 × 688 and 96 DPI with both panels collapsed. No partly obscured selection or horizontal scrolling to primary controls at 840 × 560.

### B04 · feat · Make row details and selection actions visible

1. Add a keyboard-reachable Details view with selectable URL, directory, full path, ID, status message, pages and size. Provide Copy link, Copy path, Reveal file and Open PDF.
2. Offer one contextual strip with counts. Move reset controls into the folder and name editors. Keep shortcuts, separate Remove selected from Clear queue and Remove finished. Avoid silently opening the first of multiple files.
3. **Verify.** Verify mixed and empty selections, missing paths, text copying and stale last-file fallback. Confirm that two saved and three pending rows expose Merge 2 and Download 3.

### B05 · style · Improve contrast and stage readability

1. Use dark navy on dark-theme blue for normal and hovered primary actions. Check menu, log and input selections in both themes. Keep visible focus borders.
2. Use neutral document names, short localized stage text plus optional symbols and a compact percentage. Keep verbose messages in Details. Never infer state by parsing translations.
3. **Verify.** Compute contrast from palettes and check selected, hover, disabled and focus states. Inspect both themes and a monochrome view. Preserve readable stage words with color removed.

### B06 · fix · Reflow translated labels at different scales

1. Measure fonts and headings, replace brittle fixed button widths, shorten localized labels where needed and wrap groups. Calculate row heights from actual metrics.
2. Keep the compact header, tray, footer and advanced controls reachable. Give table columns sensible minimums and let Details carry full values.
3. **Verify.** Exercise German Merge and Browse, French and Romanian labels at 96, 120 and 144 DPI. Assert requested text plus padding fits, not just widget bounds.

### B07 · feat · Support complete keyboard workflows

1. Provide Shift+F10/Menu, Enter for the primary row action, F2 for filename and visible focus on theme switching. Preserve Ctrl+Enter, Delete and multiline editing.
2. Fix Tab traversal, text editing conflicts and focus return after dialogs, filtering and destructive actions. Verify accessible names, state and focus with a screen reader where available.
3. **Verify.** Finish an export, rename, change theme, cancel an item and return to the table without a mouse. Record manual accessibility gaps explicitly.

### B08 · test · Check the workspace across language and display settings

1. Extend isolated real Tk tests across all four locales, both themes, three display scales and 840 × 560, 1000 × 688, 1280 × 800 and 1000 × 1000.
2. Measure complete visible rows, active control bounds, focus, restored position and actual text fit. Compare with the review table. Keep Linux Xvfb coverage.
3. **Verify.** Run source and Windows candidate smoke checks. Save compact measurements, update usage docs and follow the checkpoint procedure.

## C · Recovery, diagnostics and settings

### C01 · feat · Repair failures in place

1. Show the stored error after restart and make a failed-row double-click open Details. Add Copy error, Edit link, Change folder and Retry this item.
2. Keep ID, position and overrides on correction. Reject duplicates and reset stale progress. While busy stage corrections for the next attempt without changing an active worker.
3. **Verify.** Test invalid and duplicate replacements, restored errors, clipboard failure, correction and retry while another document runs.

### C02 · fix · Distinguish missing files from runnable jobs

1. Introduce a persisted Missing state and retain the original path on restore or open failure. Offer Locate and Download again.
2. Check the chosen PDF and refresh metadata. Preserve name and folder overrides, prevent accidental scheduling and show a clear explanation when a source disappears during export.
3. **Verify.** Move a PDF between launches, relink it, remove it during a run and intentionally download again. Confirm missing sources never join ordinary downloads.

### C03 · feat · Undo queue cleanup

1. Capture removed records, positions, selection and overrides for one undo operation. Cover Remove, Delete, Remove finished and Clear queue.
2. Explain that saved PDFs are unchanged. Rebuild indexes, restore stable IDs and handle conflicting additions without losing either item. Invalidate undo safely on a new destructive edit or session end.
3. **Verify.** Undo non-contiguous removal and full clear on mixed states. Compare records and bytes on disk. Verify selection and next-ID allocation.

### C04 · fix · Notify without blocking completion

1. Replace routine modal summaries with a persistent in-window outcome, Open PDF, Show folders and Review failures. Play opted-in alerts before any dialog.
2. Open a folder automatically only for an unambiguous successful destination. List counts per folder for multiple destinations. Avoid creating a fallback directory after total failure.
3. **Verify.** Record alert, folder and dialog call order. Test one, multiple, zero successes, full cancellation, shutdown and failures opening Explorer.

### C05 · feat · Migrate notification and privacy preferences

1. Add separate sound and flash, quiet preset, open-folder behavior and always, errors-only or never modal summaries. Map old coupled preferences and document platform differences.
2. Add startup clipboard suggestions with source and dismissal. Require explicit Paste for bare numbers. Offer Remember queue and Clear history separately from PDF deletion. Explain retained temp files and backup retention.
3. **Verify.** Round-trip old, missing and invalid settings, turn off retention, check persisted payloads and backup behavior. No clipboard read when disabled. Verify queued items survive notification changes.

### C06 · feat · Validate performance settings and detect browsers

1. Replace free text with validated spinboxes for parallel documents 1–8, workers 1–32 and pages per pass 1–100. Show inline errors and Applies to next batch.
2. Add Reset and Balanced 2/8/40. Benchmark Low memory 1/4/20 before enabling it. Explain concurrency. Show detected browser, full path, Reset to automatic and a distinct optional local rendering check.
3. **Verify.** Test bad input, pasted values, reset and edits during a run. Measure time and peak memory on the same mixed fixture. Missing browsers must allow validated image-only work.

### C07 · feat · Expose troubleshooting options with units

1. Bind maximum attempts, request timeout and render timeout to existing DownloadOptions. Default to 3 attempts, 60 s and 300 s. Explain requests versus restarting documents.
2. Validate positive integers on edit and load. Persist preferences and snapshot them per run. Preserve budget limits, CLI defaults and per-item cancellation.
3. **Verify.** Use fake transports and browser processes to assert attempts and deadlines. Test malformed legacy settings and confirm no mid-run mutation.

### C08 · feat · Keep Activity useful across runs and language changes

1. Store bounded recent entries with run and row identity, timestamp, severity and the text shown when produced. Translate live controls and current status on switch. Keep previous log text stable.
2. Add Errors only, Selected document, Follow latest and previous-run selection. Stop jumping to the bottom while scrolled up. Preserve Copy and Save full log and add a redacted copy for support.
3. **Verify.** Test history eviction, long traces, selected filtering, language changes and follow behavior. Redact document URLs, IDs in links and Windows and POSIX paths. Document remaining disclosure risks.

### C09 · test · Exercise recovery and settings upgrades

1. Add cross-session scenarios for A through C, including missing output, retry, old settings, disabled history and simultaneous writers.
2. Review diagnostics and defaults, restore from the previous backup in a test profile and check packaged settings migrations.
3. **Verify.** Record behavior differences when rolling back to 1.3.1. Verify normal close, nested prompts, PDF completion and settings-write failure. Run the checkpoint procedure.

## D · PDF and batch workflows

### D01 · feat · Preview page ranges and expose result actions

1. Add Export pages beside a single saved file. Replace the string prompt with filename, actual page count, examples and live range validation using parse_page_ranges.
2. Prevent invalid Save choices, revalidate on write and show Open result and Reveal result for export and merge separately from source selection.
3. **Verify.** On 12 pages, 1-3,5,8- yields 9 and 13 is invalid. Test reordered and repeated pages, aliases, missing PDFs, asynchronous errors and close while busy.

### D02 · feat · Review merge order and bookmarks

1. List eligible unique sources and skipped rows, default to queue order and provide Move up/down within the merge dialog. Show destination and bookmark names.
2. Keep display sorting separate from the source order. Preserve nested bookmarks, page geometry, internal links and source protection.
3. **Verify.** Merge reversed sources with nested bookmarks. Verify text, outlines, duplicate paths and invalid output handling. Cancellation before Save leaves files and queue untouched.

### D03 · feat · Filter and search without hidden actions

1. Add Ctrl+F and title, document ID, filename and folder search with separate Failed, Cancelled, Active and Saved filters. Show visible and total counts.
2. Keep a stable model independent of Treeview order. Clear or disclose hidden selection, label queue-wide and view actions explicitly and define behavior when status changes during filtering.
3. **Verify.** Filter a mixed queue while a run finishes. Ensure hidden rows cannot be removed or merged accidentally and clearing the view restores canonical order.

### D04 · feat · Prioritize documents and preview bulk names

1. Add Move up, Move down and Move to top to the actual queue. Preserve selection and relative order. Restrict scheduling changes to work yet to start.
2. Preview {index}, {title} and {id} tokens with examples, fallback names and a clear distinction between estimates and reserved paths. Keep default naming and collision protection.
3. **Verify.** Reopen a reordered queue, merge after filtering, test unavailable titles, Unicode, invalid tokens, duplicate destinations and existing output files under parallel requests.

### D05 · feat · Prepare the next batch while work runs

1. Allow paste, import and edits in a separate waiting list while keeping current job inputs immutable. Show staging counts and duplicate feedback.
2. Provide explicit automatic-start opt-in. Do not change active progress totals. Define precedence for cancellation, pause, shutdown and pending output actions.
3. **Verify.** Append during a run, cancel, close and relaunch. Test duplicate IDs across lists and verify no automatic start unless explicitly chosen.

### D06 · feat · Persist queue changes safely and transfer lists

1. Debounce queue snapshots after edits and item outcomes. Serialize writes, update expected revisions and flush before exit. Preserve conflict prompts, backups, size limits and retention options.
2. Add bounded versioned import/export for links, directories, names and order. Preview conflicts and untrusted paths before applying. Never autostart an imported queue. Describe restart versus resume.
3. **Verify.** Interrupt a write, use two instances, restore partial runs, reject malformed imports and over-limit saves, and test migrations and disabled history with synthetic profiles.

### D07 · feat · Offer optional PDF actions after download

1. Let users export a range per source and optionally merge outputs in confirmed order. Make clear that full downloads happen first. Reuse the CLI sequence and existing PDF worker.
2. Preview target names, retain originals, default to stopping on missing sources and require explicit partial-output policy. Sequence with D05 and deferred close.
3. **Verify.** Test export then merge, invalid ranges on a shorter source, partial failures, conflicting targets and cancellation. Open the right final result without changing source records.

### D08 · perf · Measure large queues and slow storage

1. Profile 500 and 1000 rows with status changes, shared-folder typing, language changes, selection, log filtering and slow storage. Record timings and worst event-loop gaps against A01 where comparable.
2. Use evidence to debounce folder refresh, cache file checks or move blocking destination work to a worker with run identity. Keep final filesystem validation authoritative.
3. **Verify.** Repeat fixtures and compare results. Reject stale checks and verify close, cancellation and slow-path errors. Record measurements even if no optimization is justified.

### D09 · test · Verify combined batch workflows

1. Run full user journeys with isolated settings and generated PDFs. Exercise staging, recovery, diagnostics, search, bulk names, ordered export and merge.
2. Compare CLI behavior, frozen and source startup, memory, output fidelity and persisted configuration. Update docs, limitations and rollback notes.
3. **Verify.** Run checkpoint procedure on the integrated tip. Resolve red checks before release consideration.

## E · Verification and retirement

### E01 · docs · Consolidate acceptance and release evidence

1. Cross-check every report section against shipped changes and deferred decisions. Summarize manual accessibility, geometry, PDF and performance evidence with tested revisions.
2. Review version, changelog and Windows notes. Keep checkpoints internal unless publishing is approved. Record only observed results.
3. **Verify.** Run source, distribution and Windows smoke checks on the release candidate. If published, verify the tag, public ZIP and digest following RELEASING.md.

### E02 · chore · Archive completed work and retire redundant output

1. Move finished review, plan and tracker together to docs/archive/<actual-version>/ with git mv. Repair incoming and relative links, preserve older archives and keep active guides current.
2. Apply the local retention procedure, record counts, sizes, exceptions and restore instructions outside private data. Keep executable builds and test profiles out of Git.
3. **Verify.** Validate links and archive checksums, rerun distribution and smoke checks as applicable, inspect Git status and verify the pushed branch. Leave active or unmatched items intact.

## Local retention procedure for E02

1. Inventory tracked, untracked and ignored paths separately. Check git worktree list, open processes, nested repositories, junctions, symlinks, unpublished edits and user documents. Reject any target that resolves outside the known project root. Never run a blanket git clean or delete a parent containing mixed data.
2. Treat dist/local-archive and its RESTORE.md as recovery material. Keep old release ZIPs and corresponding checksums together. Verify hashes and readability before consolidating. Preserve unique local builds, diagnostics and source overlays. Do not replace a local copy based on a filename match.
3. Keep active tool environments, the last known-good package and any unpublished work. Prune only identified, inactive, reproducible outputs with literal verified paths. Remove superseded caches and duplicate extracted bundles after checking recovery. Avoid archiving regenerated caches. Keep personal profiles, real settings, user PDFs and unrelated folders untouched.
4. Record before and after size, retained archive locations and a restore test. For future runs reuse one ignored benchmark directory, isolated test profiles and disposable release worktrees. Keep only compact evidence in Git. Confirm the archived plan and original review still link to their sources.
