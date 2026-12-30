# GUI acceptance for 1.5.0

The [review](GUI_REVIEW.md) evaluated the Windows GUI at 1.3.1. The [plan](GUI_PLAN.md) and [progress tracker](GUI_PROGRESS.md) map the work to individual commits, tests and releases.

| Review area | Changes and acceptance evidence |
|---|---|
| First use and download scope | A05–A06 and B02 preserve paste, text import, duplicate detection and Ctrl+Enter. A clean add can fold the input, while rejected lines remain editable. Queued-only, selected and draft-inclusive starts have separate scope. C05 adds optional clipboard suggestions and explicit Paste for bare IDs. D05–D06 cover staging and import without automatically starting imported rows. |
| Live results and cancellation | A02–A04 and A07 apply terminal results per row on Tk, distinguish retry from restart, and report processed work and outcomes. D05 and D07 test pause, cancellation, shutdown, PDF work and optional staged start. |
| Workspace and row actions | B01–B04 lead with document identity, prioritize the queue, keep the destination and start controls visible, and show details and scoped commands. D03–D04 separate selection and display order from canonical queue order. Hidden rows cannot join selected operations, and bulk name previews do not reserve destinations. |
| Layout, localization and keyboard | B05–B08 add contrast, textual stages, translated layout, visible focus and keyboard actions. English/dark at 96 DPI showed four complete rows at 840 × 560 and nine at 1000 × 688, up from two at both sizes. The real Tk matrix checks four locales, two themes, three scales and four window sizes, including the PDF Actions button. |
| Recovery, privacy and Activity | C01–C05 cover persisted errors, in-place retry, missing-file recovery, undo without touching PDFs, and nonblocking outcomes. Settings separate notifications from history and clipboard permissions. C08 preserves historical text through language changes and adds bounded log filters and redacted copy. Review redacted text before sharing. |
| Settings and troubleshooting | C06–C07 add validated performance settings, measured presets, browser detection and a local render check, and configurable retries and timeouts with units. Runs snapshot these choices. The API and CLI retain their defaults. C09 and D06 cover migration, backups, conflicts and disabled retention. |
| PDF tools and fidelity | D01–D02 review ranges, order, skipped sources and bookmarks. D07 confirms optional exports and merge after full downloads, keeps originals and defaults to stopping if a source fails. Generated fixtures cover repeated pages, page text and widths, nested outlines, internal links, source protection and result paths. Offline browser and frozen checks cover scans and text. Separate fidelity fixtures cover cropped or positioned content and transparent image fallback. |
| Frequent batches and slow storage | D05–D09 cover next-batch staging, concurrent settings writes, portable lists, and isolated folder validation. Combined journeys check failure repair, relink, filtered merge and the order of PDF actions versus staged start. At 5 ms simulated filesystem latency, worst launch callbacks fell from about 256 ms to 8–18 ms. The tracker has the 500- and 1,000-row results. |
| Compatibility and rollback | The 1.5.0 commit passed the hosted Python matrix, wheel and source distribution, installed CLI and frozen Windows checks. A synthetic profile moved from the public 1.4.1 bundle to 1.5.0, rolled back with its original settings copy, and reopened in 1.5.0. The source run.py, VBS and frozen GUI launch paths passed. |

## Verification limits

- Native popup navigation, keyboard interaction with OS file pickers, and screen-reader announcements, names and focus were not observed. Automated Open and Reveal tests check the dispatched path. The native PDF viewer and Explorer interactions were outside those checks.
- The PDF cases check generated or offline fixtures. Visual inspection of representative real documents and an entire frozen batch driven by hand remain unverified. No live Scribd download was used.
- The macOS staged-start journey failed once on D09a and passed on the branch, main and tag for 1.5.0. The failed run logged Tk finalizer warnings. The cause of the missed start deadline is unconfirmed.
- Median source startup was slower on the candidate in one Windows sample. The ranges overlapped for all three launch modes. The benchmark measures the time until the first visible window. Working set can count shared pages.

## Deferred ideas

The plan keeps the system PDF viewer. It defers metadata fetching on paste, an exact ETA, and a toolkit rewrite pending evidence of need. Restoring or transferring a queue preserves work to start again. Continuing an interrupted document at an exact page needs a separate integrity and recovery design.
