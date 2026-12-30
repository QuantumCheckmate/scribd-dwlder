# GUI review for Scribd PDF Downloader

**Windows desktop · v1.3.1 · commit 063abbc · December 28, 2026**

## Verdict

The app handles a single document well and already has most of the tools a frequent batch user needs. Its strongest design decision is that the same queue serves as a work list, a record of completed downloads and a starting point for PDF operations. Its weakest point is that the queue gets very little room and sometimes shows an outdated account of what is happening.

**Keep the one-window workflow. Make the queue the largest part of the window once work exists.** First fix which documents start and when their results appear. Then make each row easy to identify, inspect and act on. These changes fit the existing Tk application.

| Priority | What to change | What a user gains | Relative effort |
|---|---|---|---|
| 1 | Report each document's outcome immediately | Open an early success, understand a failure, cancel only live work | Medium, scheduler and GUI |
| 2 | Show exactly what will run and preserve rejected input | Avoid restarting intentional cancellations or overlooking a bad link | Small to medium |
| 3 | Give the queue more space and a selected-row details view | Identify similar documents, inspect paths and recover from errors without searching the log | Medium |
| 4 | Show actions appropriate to the selection | Find Export pages and Cancel selected, preview merge order, undo queue cleanup | Small for visibility, medium for undo and ordering |
| 5 | Improve settings and completion behavior | Fewer surprises on slow systems and unattended batches | Small to medium |

Effort estimates reflect which parts of the app would change. Priorities reflect observed behavior and likely consequences. This was an expert review without usage analytics or user interviews.

## What works well

| Area | Strength worth preserving |
|---|---|
| First download | Paste a link and press **Download All**. The default Downloads folder, automatic document title and browser discovery make a basic run possible without opening settings. |
| Import | Paste, text-file import, Ctrl+Enter, numeric IDs on separate lines and duplicate detection by document ID cover several workflows. Different URL formats for the same ID do not create extra work. |
| Batch control | Multi-selection, per-item destinations and names, resets to defaults, selection-only download, pause scheduling, individual cancellation and retry work together. One failed document need not stop the rest. |
| Visual structure | Dark navy surfaces, consistent spacing and a blue primary action establish a clear hierarchy. Explicit status words accompany the colors. Transfer controls stay fixed while content scrolls. |
| Continuity | The app remembers the queue, output overrides, preferences, language and window size. It warns about conflicting settings changes and save failures. Closing during a download asks for confirmation and waits for cancellation. |
| Results | Open PDF, reveal the saved file in Windows Explorer, merge with bookmarks and export ranges bring common follow-up work into one window. Background workers keep the Tk event loop available. |
| Localization and support | Two themes, four live languages, timestamped Activity, copy and save log actions, and real-widget tests give the project a strong base for incremental improvements. |

## 1. What fits on screen

The links card and preferences remain prominent even after input has been cleared. The queue has a heading and two groups of controls before the first document. Activity shares the scrolling area, while the bottom dock always reserves space for both download and PDF actions.

### Measured Windows layout

The measurements below use ten synthetic rows, English, dark theme and approximately 96 DPI. Dimensions refer to the client area. Counts include only complete rows. “After reveal” means the app has scrolled to bring the queue into view. Advanced was closed except in its own column.

| Client area | At top | After reveal | After opening Advanced | Activity text area visible after reveal |
|---|---:|---:|---:|---:|
| 840 × 560 | 0 | 2 | 2 | 0 px |
| 1000 × 688 | 0 | 2 | 2 | 0 px |
| 1280 × 800 | 3 | 3 | 2 | 0 px |
| 1000 × 1000 | 3 | 3 | 3 | 98 px |

At **1000 × 688**, the selected third row was partly obscured by the dock. The first two rows showed the same long URL prefix and a cut-off destination. Scrolling back to language and theme controls moved the queue out of sight. At 840 × 560 only about 90% of the English workspace width fit. These controls remain reachable by scrolling, but checking a failure while tracking other items takes unnecessary navigation.

### Proposed layout

Use the expanded input for the empty state. Show an example link and the hint “One numeric ID per line · Ctrl+Enter to add”. Once input is accepted and there is no draft to fix, collapse it to a reversible **Add links** row. Keep the destination visible. Let users pin input open.

This sketch shows a proposed running state with a failed row selected. Counts and names are illustrative.

~~~text
 Scribd PDF Downloader                              English ▾   Settings
 + Add links       Save to   Downloads / Reading              Change…

 Queue  8       All 8    Active 2    Failed 1    Saved 3      Search…
 ─────────────────────────────────────────────────────────────────────
 Document                         Destination       Status     Progress
 Mechanics · 123456780            Shared            Saved          100%
 Engineering Mathematics          Shared            Failed          34%
 Lab manual                       Physics           Rendering       71%
 Solutions                        Shared            Fetching        26%
 Thermodynamics                   Shared            Queued           —
 Optics                           Shared            Queued           —
 …
 ─────────────────────────────────────────────────────────────────────
 Engineering Mathematics · Could not write to the destination folder
 View details     Copy error     Change folder for retry…

 3 saved · 1 failed · 2 active · 2 queued      Pause queue   Cancel all
 Activity ▸   Last event · Lab manual is rendering
~~~

**Suggested targets.** At 1000 × 688 and 96 DPI, aim for six complete rows with input and Activity collapsed. At minimum size, keep the selected row fully visible and primary actions reachable without horizontal scrolling. Give the table the remaining height. Let Activity expand with a draggable divider and remember its size. Keep the latest error and an Activity button visible when the panel is closed.

### Make the table easier to scan

- **Document first.** Show a custom name, readable URL slug or “Document 123456780”. Retain the ID. Once known, use the actual title or saved filename. A slug is only a hint. No metadata request is needed on paste.
- **Shorten repeated information.** Display “Shared” or the last folder name. Put the full selectable link, directory and PDF path in Details with **Copy link**, **Copy path** and **Reveal file**. Use ellipses and preserve the distinguishing end of a path.
- **Keep status scannable.** Limit the column to short stages with a percentage or small bar. Put longer messages in Details. Keep document names neutral and apply color to the status alongside text. This helps when selection highlighting replaces row colors.
- **Move actions to where they apply.** Show a selection count and one short action strip. Put resets inside the folder and name editors. Move **Remove finished** and **Clear queue** to a queue menu, away from **Remove selected**. Retain right-click shortcuts.

## 2. Behavior that can surprise users

### A. A finished document can still be treated as running

In an offline test the actual scheduler ran three simulated documents one at a time. The first failed at 25%, the second succeeded and the third started. At that moment the controller held these values.

| Document | Actual outcome | Row text | GUI state |
|---|---|---|---|
| 1 | Failed | Looking for pages · 25% | Running, no stored error yet |
| 2 | Saved | Done · 100% | Running, no result path yet |
| 3 | Started | Starting… · 0% | Running |

The log had the first error, but the first row still displayed its old stage. The second could not be opened through the normal selected-PDF action. Both still met the context menu's test for cancellation. The full batch summary eventually corrects the rows. A long final document can make this delay significant.

**Fix first.** Emit a structured result when each item finishes, carrying the run ID, row ID and outcome. Update path, error, page count and size on the Tk thread, retire the cancellation action and refresh counts. Keep the final summary for reconciliation and notification. Deduplicate logs and ignore late progress. Avoid interpreting a translated “Done” message or 100% as proof of success.

The overall percentage gives each document equal weight and counts terminal outcomes as processed. A batch can reach 100% with failures. Label it **Batch processed** and show saved, failed, cancelled, active and waiting counts alongside it. “3 of 5 saved · 2 failed” answers the user's real question.

### B. The scope of a command is hard to predict

| Existing behavior | Recommended behavior |
|---|---|
| **Retry failed** requested both the failed and deliberately cancelled row in the test queue. Its context-menu version acts on the whole queue. | **Retry failed (1)** targets failures only. Offer **Restart cancelled (1)** separately. Put queue-wide actions in the queue menu. |
| **Download All** adds valid drafts and runs pending, failed and cancelled rows. **Download Selected** ignores the draft and skips ineligible rows. | Show counts before starting. With a valid draft, offer **Add & download** with a breakdown. For a populated queue, default to queued work and make inclusion of failures and cancellations explicit. Preserve the one-click path for a single new link. |
| With unfinished rows already queued, an invalid-only draft produced a warning and then requested a start for the existing rows. | Stop after the warning. Offer **Download queued only** and keep the draft available for correction. |
| A paste containing a new ID, an invalid line and a repeated ID added one row and emptied the input. Already-queued duplicates are logged, but duplicates within a paste are collapsed earlier. | Show “1 added · 1 duplicate · 1 line to review”. Keep unrecognized lines or offer **Review skipped text**. Count during parsing, including file import. Avoid treating every word of surrounding prose as an error. |
| Startup can prefill links from the clipboard, including a standalone number of at least three digits. | Offer **Suggest links from clipboard on startup** with a visible source indicator and dismissal. Prefer explicit Paste for bare numbers. Remember the preference. |
| **Pause** lets active downloads finish. **Cancel** stops the batch, while cancellation of just the selection is in the row menu. | Label the controls **Pause queue**, **Cancel all** and **Cancel selected (n)**. While paused show “2 finishing · 6 waiting”. Keep a cancellation request visibly pending until confirmed. |

### C. Recovery depends too heavily on Activity

Failed rows say “Failed”. Double-clicking one opens a folder chooser, even for a mistyped URL. The error is stored across sessions, but the old Activity log is unavailable after restart and a new batch clears the current log. A restored failure can keep its reason internally while giving the user no obvious way to read it.

**Make failure details persistent and actionable.** Show the reason, source and destination on selection. Double-click a failed row to open Details. Offer **Edit link**, **Change folder**, **Copy error** and **Retry this item** as appropriate. Preserve row order and overrides when correcting a link, check for duplicate IDs and reset stale progress. During a batch, stage edits for a later retry without changing the running job.

If a saved PDF disappears during the session, opening it reports a missing file. On restart the same record becomes pending. Show **File missing** with **Locate…** and **Download again** so a moved PDF does not silently rejoin the next batch. For removal, support one-level **Undo** that restores order and overrides. Say “Removed from queue. Saved PDFs are unchanged.”

### D. A completion dialog delays the completion actions

On an ordinary successful or failed batch, the modal summary runs before sound, taskbar flashing and automatic folder opening. Someone who relies on an alert may need to dismiss the dialog before hearing it. With multiple destinations, automatic opening picks a single successful folder in reverse queue order. It can fall back to the shared folder even when nothing was saved.

**Recommended default.** Immediately show an in-window result with **Open PDF**, **Show folders** and **Review failures** as applicable. Trigger opted-in alerts when results arrive. Offer a preference for modal summaries on errors only, always or never. Open a folder automatically only when at least one file was saved and the destination is unambiguous. Otherwise present a short list of output folders and counts.

## 3. Which options are worth adding

### Put these beside the work

| Selection or context | Primary actions | Why it matters |
|---|---|---|
| Empty queue | Paste, Load links, Add & download | Avoid a wall of disabled actions. Expand the two-line input on demand, add a scrollbar and show a recognized-link count. |
| Queued items | Download selected (n), Edit output, Remove | Let users preview changes across a selection and reset either field independently. |
| Active items | Cancel selected (n), Show activity for selection | Prevent accidental batch cancellation. Keep Pause queue and Cancel all visually separate. |
| Failed item | View error, Edit link, Retry | Solve the problem where it occurred. |
| One saved PDF | Open, Reveal, Export pages… | Export currently lives only in the row menu. Show pages and size in Details using existing values. |
| Multiple saved PDFs | Merge (n)… with up/down ordering | Merging follows queue order. Preview the actual inputs, skipped rows, bookmark names and order before choosing a target. Sorting the table should never silently reorder the output. |
| Mixed selection | Display eligible counts on each action | If 5 rows include 2 saved PDFs and 3 queued items, say **Merge 2 PDFs** and **Download 3**. Avoid ambiguous first-file behavior for Open. |

**Page export deserves a better dialog.** Show the source filename, total pages, a range example and a live count. On a 12-page document, “1-3,5,8-” selects 9 pages. Use the existing range parser to flag “13” before the Save dialog. Revalidate against the actual PDF when writing. After a merge or export, show **Open result** and **Reveal result**. Currently the message reports the output path while Open PDF can still target an original.

### Put these in Settings or Advanced

| Option | Recommendation | Existing support or additional work |
|---|---|---|
| Performance presets | **Balanced** uses current defaults of 2 parallel documents, 8 workers per document and 40 pages per browser pass. Trial **Low memory** with 1, 4 and 20. Offer **Custom** and **Reset defaults**. | Existing settings. Benchmark the proposed low-memory values before shipping. Explain that parallelism multiplies resource demand. |
| Validated numeric controls | Use spinboxes with the existing limits of 1–8 documents, 1–32 workers and 1–100 pages per pass. Show inline validation and “Applies to next batch”. | Current free-text fields silently clamp or substitute defaults. Advanced stays editable during a run. |
| Browser detection | Show **Automatic · Edge found** or a clear missing-browser message, full path and **Reset to automatic**. Distinguish finding a file from successfully testing rendering. | Reuse browser discovery. A true render test needs a separate local sample. Image-only work may succeed without a browser. |
| Network and rendering | Expose **Maximum attempts** (3), **Request timeout** (60 s) and **Browser render timeout** (300 s) in a troubleshooting section. Explain the difference between a request attempt and restarting a whole document. | Existing download options, new GUI controls and persistence. Keep protective size limits out of the main screen. |
| Completion | Separate sound, taskbar flash, folder behavior and summary preference. Offer a quiet preset. | Sound and flash are currently coupled. Preserve old preferences when migrating. |
| Privacy and diagnostics | Clipboard suggestions, remember queue, clear history, copy a log with paths and document links redacted. Explain where retained temporary files go. | New preferences and redaction. Keep full local log export available and make clearing history distinct from deleting PDFs. |

### Add next for frequent batch users

1. **Search and status filters.** Search by title, ID, filename or folder. Include Failed and Cancelled as separate filters. Show “12 of 84 visible”. Clear hidden selections or show their count before any action. Define whether a command applies to the view, the selection or the queue.
2. **Queue ordering and bulk filenames.** Provide Move up/down and Move to top. Try a template such as `{index} - {title} [{id}]` with a preview and fallbacks. The app already adds numbered suffixes to avoid collisions. Preserve that protection. A preview should distinguish estimated names from paths reserved at save time.
3. **Add to next batch.** Let users prepare links while a run is active. Stage them separately, keep the active progress denominator stable and require an explicit choice to start the next batch automatically.
4. **Safer recovery after interruption.** Save queue changes after a short idle period and after item outcomes. Preserve the existing backup and conflict checks. Offer queue export/import with destinations and names. Explain that restoring unfinished work restarts the document. True page-level resume is a larger feature.
5. **Activity controls.** Add Errors only, Selected document and Follow latest. Stop forcing the view to the bottom while someone is reading. Keep a bounded previous-run history in memory, with deliberate export for longer retention.
6. **Optional after-download PDF actions.** The CLI already applies a range to several PDFs and can merge the exported files. Offer that workflow as a batch option with an explicit order, destination and policy for failed sources. Say “Export after download” so users understand the full document is fetched first. Retain originals by default.

**Defer** an embedded PDF viewer, an unconditional metadata fetch for every pasted link, an exact ETA, and a toolkit rewrite. The existing system viewer covers reading. A time estimate based on equal document weights can be misleading when page counts and rendering work vary. Validate demand for these before taking on their cost.

## 4. Visual polish, accessibility and localization

| Finding | Action |
|---|---|
| White **Download All** text on the dark theme's blue measures **3.23∶1** normally and **2.51∶1** on hover. The light theme's normal combination measures **4.61∶1**. | Use dark navy #0B1220 on the existing dark-theme button for **5.80∶1** normally and **7.45∶1** on hover, or darken the fill and keep white. Check selected text in links, logs and menus that reuse these colors. Ratios are calculated from palette values. |
| A bright primary action remains enabled while idle even when the draft and queue are both empty, or only completed rows exist. | Lead with Paste in the empty state. Enable the download action for runnable work or a recognized draft. Point to the input when no link is usable. |
| Fixed button widths do not accommodate every translation. The German merge label measured about 202 px against a 160 px button including padding. The French label measured about 170 px. At 1000 px width, only about 91% of the German workspace fit. | Size controls to translated text and reflow groups. Use short localized labels such as **Merge…** beside a selection count. Check heading text, button content and focus rings in addition to widget bounds. Scale the fixed 30 px row height using actual font metrics. |
| Ctrl+Enter, Delete, keyboard theme switching and focus reveal are useful. The theme switch is custom drawn with no focus border. Row-menu actions are bound to mouse buttons. | Use a labeled native toggle or add a visible focus ring and verify accessible state. Add Shift+F10/Menu for row actions, Enter for the primary row action, F2 for a filename and Ctrl+F for search. Test focus return after dialogs, Tab navigation out of multiline input and a full keyboard-only export. |
| Language changes retranslate some app-generated history. Plain worker strings retain their original language. The README describes all existing history as unchanged. | Choose a consistent history policy and document it. Keep translated short stages separate from technical messages. Ensure every new label and shortcut hint ships in all four languages. |

## 5. Suggested implementation sequence and release checks

| Stage | Deliverable | Acceptance check |
|---|---|---|
| 1 · Trust | Per-document results, accurate counts, explicit retry and start scope, retained draft errors | Run a fast failure, a fast success and a slow third task. Before the third finishes, open the success, inspect the error and verify neither is cancellable. Retry failed must leave cancelled rows alone. An invalid draft must never implicitly launch old jobs. |
| 2 · Workspace | Compact input, expandable Activity, adaptive table and visible selection actions | Test 840 × 560, 1000 × 688 and 1280 × 800 at 100%, 125% and 150% in all languages and both themes. Verify selected rows, translated text and buttons without relying on the outer scrollbar. |
| 3 · Recovery | Details, edit link, undo, missing-file recovery, nonblocking completion | Relaunch with a failure and a moved PDF. Read the saved error, repair the URL and locate the moved file. Clear and undo a mixed queue. Check alerts before any dialog dismissal. |
| 4 · PDF and batch tools | Range preview, explicit merge order, search, filters and settings | Merge two selected PDFs in reverse order and verify bookmarks. Reject an invalid range before Save. Test mixed and hidden selections. Check settings migration, conflicts and restart. |

For larger queues, profile 500–1000 rows while typing a shared folder, changing language and receiving progress. The shared-folder trace refreshes affected rows on every keystroke. File checks on selection and destination creation before launch also run on the UI thread. Measure on slow storage before choosing between debouncing, caching and moving work to a worker. The review did not measure latency for those cases.

## Review scope and evidence

I ran the Windows Tk GUI from source against an isolated temporary settings file with clipboard prefill disabled and synthetic rows. I inspected the dark compact view, measured real widget positions and text widths in all four languages, intercepted start requests and tested the scheduler with simulated document outcomes. The focused suite passed **92 tests and 13 subtests**. The suite includes real Tk widgets and simulated DPI cases. It does not cover every combination in the proposed release matrix.

No live Scribd downloads, real browser rendering, assistive-technology testing, other operating systems or packaged executable checks were part of this review. The light-theme contrast findings come from the palette and widget tests. The layout sketch and targets are proposals. No application behavior was changed.

### Source map

| Area | Implementation |
|---|---|
| Layout, fixed dock, row values, control availability and scrolling | [widgets.py](../../../scribd_dwlder/gui/widgets.py) · [themes.py](../../../scribd_dwlder/gui/themes.py) |
| Clipboard, folder choices, row menu, alerts, output opening and settings | [application.py](../../../scribd_dwlder/gui/application.py) |
| Queue actions, worker events, batch completion, merge and export | [controller.py](../../../scribd_dwlder/gui/controller.py) · [gui_state.py](../../../scribd_dwlder/gui_state.py) · [batch.py](../../../scribd_dwlder/batch.py) |
| Link recognition, limits, output names and browser discovery | [parsing.py](../../../scribd_dwlder/parsing.py) · [models.py](../../../scribd_dwlder/models.py) · [filesystem.py](../../../scribd_dwlder/filesystem.py) · [renderer.py](../../../scribd_dwlder/renderer.py) |
| PDF ranges and command-line output actions | [pdf.py](../../../scribd_dwlder/pdf.py) · [cli.py](../../../scribd_dwlder/cli.py) |

Reproduce the focused regression suite from the repository root.

~~~powershell
python -m pytest -q tests/test_gui_widgets.py tests/test_gui_state.py tests/test_gui_reliability.py tests/test_i18n.py tests/test_settings.py
~~~
