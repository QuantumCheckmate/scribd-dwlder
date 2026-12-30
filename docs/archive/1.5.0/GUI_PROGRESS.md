# GUI implementation progress

[Plan](GUI_PLAN.md) · [Original review](GUI_REVIEW.md) · [Release guide](../../RELEASING.md)

**Working branch** · gui-improvements started at 063abbca9ff1d33442a4f7f4a4b0db057e18ec38 (1.3.1). The D checkpoint is public.

**How to maintain this file** · Mark work done only after its listed checks. Add the commit ID in the next update. Use the evidence log for local runs, upstream verification, workflow results, limitations and changes to scope. A pending checkpoint is not a release.

## Release review

Checked December 30, 2026.

| Proposed version | Status | Evidence |
|---|---|---|
| 1.3.2 | Folded into 1.4.0 | A06 changed the default scope of Download. A08 reserved it for a minor version. |
| 1.4.0 | [Published December 29, 2026](https://github.com/QuantumCheckmate/scribd-dwlder/releases/tag/v1.4.0) | A+B at ee41c81. [Tag Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52513034415) and [Windows build and publication](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52513034375) passed. |
| 1.4.1 | [Published December 29, 2026](https://github.com/QuantumCheckmate/scribd-dwlder/releases/tag/v1.4.1) | C checkpoint at 1273f29. [Tag Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52584572470) and [Windows build and publication](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52584572448) passed. |
| 1.5.0 | [Published December 30, 2026](https://github.com/QuantumCheckmate/scribd-dwlder/releases/tag/v1.5.0) | D checkpoint at 857f4cf. [Tag Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52787285340) and [Windows build and publication](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52787285350) passed. |

- Review branch, main and annotated v1.4.0 tag all identify ee41c8148536d2144539f688d342c79550f891ca. Differences from B08a are version, changelog, release notes and tracker only. [Review Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52443835872), [review Windows build](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52443846362), [main Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52511831157) and [main Windows build](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52511831146) passed before tagging.
- Downloaded the public ZIP and detached checksum. Both the detached checksum and GitHub asset digest matched SHA-256 360a9d30e5b79bcb1d1e3dd058fd5f35930f4f2344875a153d7a159a70bdc151. The extracted BUILD-INFO identified the exact tag commit. Frozen CLI version, argument validation, offline scan and browser PDF, both GUI themes, clean shutdown and isolated settings passed. GitHub marked v1.4.0 as latest. The release notes include upgrade, rollback and the unsigned Windows warning.
- Clean hash-locked Windows x64 environment, Python 3.12.10. Both CLI versions, real Tk and browser required, Ruff, mypy, 77% coverage, 436 tests and 144 subtests in each of source and extracted suites. The isolated distribution build passed on retry after a DNS failure fetching setuptools. Wheel and CLI verified outside the checkout.
- Discarded the preliminary build labeled with the parent SHA. Rebuilt and verified the committed revision, notices, metadata, both GUI themes, clean close, settings, CLI and offline scan and text PDF in the build and extracted folders. Local review ZIP under dist/review-1.4.0 has SHA-256 c93d6b0b5db29f01dcadff9287c1ee9e730a79dae897bd51dcaac5cb8d1fca99. The independently built hosted artifact expires January 12, 2027 UTC. Native popup and screen reader behavior still need manual review.

- Retained the reviewed ZIP, detached checksum, metadata and Windows notes. Removed the clean disposable worktree and matching preliminary extraction after checking paths, file lists, reparse points, running processes, Git state and the retained digest. The two temporary trees contained 1,339,671,351 bytes.

### 1.4.1 publication

- Fast-forwarded main to 1273f294149d7fc23e92c31f94ebce19f56078f6. [Branch Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52580589829), [main Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52581936395) and [main Windows package](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52581936830) passed on that commit. The earlier [C09 macOS run](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52567991815) stalled in Tk while mapping the undo test window. The same test passed on the release branch, main and tag. The intermittent stall is still possible.
- A disposable checkout of the exact commit used the hash-locked Windows dependencies with Python 3.12.10. Both CLI versions, the source and extracted suites with real Tk and Chromium, Ruff, coverage, the wheel and installed CLI passed. The Windows build folder and extracted local ZIP passed frozen scan and browser PDF, clean GUI shutdown, both themes, settings migration, backup and disabled queue retention. The old dist/windows output was untouched.
- Published annotated v1.4.1 and verified both tag workflows, release notes, unsigned-executable warning, version and Windows assets. The public ZIP and detached checksum matched SHA-256 e665d10bc06b536ef0ccd7e6a79153bedf58ab358765f5ec84ed80eca28252a7. The extracted BUILD-INFO.json identified the tag commit. Frozen CLI, GUI, offline PDFs, settings migration, backup and disabled retention passed again on the public extraction. The verified public download is under build/public-1.4.1 pending closeout.
- PDF recovery and rollback limitations are documented under C09. Native popup and screen reader behavior still need manual review. No live service download was needed for these release checks.

## Implementation steps

| Step | Deliverable | State | Commit |
|---|---|---|---|
| A01 | Establish the review baseline and working agreement | Done | cfb52dc |
| A02 | Deliver a result for every scheduled document | Done | 21d67f9 |
| A03 | Apply each result on the Tk thread as soon as it arrives | Done | 8f4e5a5 |
| A04 | Separate queue-wide retry from cancelled work | Done | ed921b8 |
| A05 | Preview input and preserve rejected drafts | Done | 32e2e8b |
| A06 | Make download scope explicit before starting | Done | 59f975c |
| A07 | Show processed work and live outcome counts | Done | 0b3bba1 |
| A08 | Verify the reliability checkpoint | Done | 45e9782 |
| A08a | Isolate the Tk lifecycle fixture | Done | ec25e6e |
| B01 | Separate queue presentation from task identity | Done | e4a3133 |
| B02 | Collapse input after successful intake | Done | 10cec79 |
| B03 | Allocate space to the queue and resize Activity | Done | 64c00e5 |
| B04 | Make row details and selection actions visible | Done | a4ea1ff |
| B04a | Read the selection bar height on Python 3.10 | Done | a574180 |
| B05 | Improve contrast and stage readability | Done | 92a17c7 |
| B06 | Reflow translated labels at different scales | Done | 0bebf5f |
| B07 | Support complete keyboard workflows | Done | 66128ec |
| B08 | Check the workspace across language and display settings | Done | ed4a03f |
| B08a | Establish focus after mapping the Xvfb client | Done | 29972f5 |
| C01 | Repair failures in place | Done | 12013c8 |
| C02 | Distinguish missing files from runnable jobs | Done | d9f435b |
| C03 | Undo queue cleanup | Done | c931d37 |
| C04 | Notify without blocking completion | Done | 28660d2 |
| C05 | Migrate notification and privacy preferences | Done | 0e46074 |
| C06 | Validate performance settings and detect browsers | Done | d15bb6a |
| C07 | Expose troubleshooting options with units | Done | 4362014 |
| C08 | Keep Activity useful across runs and language changes | Done | 3e471fc |
| C09 | Exercise recovery and settings upgrades | Verified in published 1.4.1 | 8e8f347 |
| D01 | Preview page ranges and expose result actions | Synced and verified | e677cc0 |
| D02 | Review merge order and bookmarks | Synced and verified | af4c332 |
| D03 | Filter and search without hidden actions | Synced, Windows source and distribution verified | b752282 |
| D04 | Prioritize documents and preview bulk names | Synced, Windows source and distribution verified | 44aaea6 |
| D05 | Prepare the next batch while work runs | Done | d96b5a5 |
| D06 | Persist queue changes safely and transfer lists | Done | e92db60 |
| D07 | Offer optional PDF actions after download | Synced and verified on D06a | 7755224 |
| D08 | Measure large queues and slow storage | Synced, source and distribution verified | bb477fd |
| D09 | Verify combined batch workflows | Verified in the 1.5.0 candidate | 93bdeb8, af47651 |
| E01 | Consolidate acceptance and release evidence | [Accepted with recorded limits](GUI_ACCEPTANCE.md) | 857f4cf release source |
| E02 | Archive completed work and retire redundant output | Complete. Archive audit passed and both branches were synced and verified | 91d9b9b, a0e19c3 |
| E02a | Stabilize three offline Tk widget fixtures | Source, extracted and Ubuntu Xvfb checks passed | 420d45e |
| E02b | Stop holding the closed transfer dialog in the fixture callback | Local and hosted tests passed | 8d7a982 |

## Evidence log

### A01 · Baseline · December 28, 2026

- Fetched origin/main and tags, confirmed 063abbc and created gui-improvements. The only untracked file at intake was the original GUI review. Windows NT 10.0.26300, Python 3.12.10, Tk 8.6.
- Initial sandbox run blocked a hard link, a junction and Windows Script Host. Full Windows rerun passed 411 tests and 144 subtests. Ruff passed. Mypy 1.18.2 from the existing build/typecheck-tools passed all six configured modules. Coverage run with branch measurement passed at 73% on Windows. Data kept in ignored build/.coverage-gui.
- Distribution validation passed the extracted source suite (411 tests, 144 subtests), wheel contents, installed modules and CLI. See the review for the earlier 92-test focused run and layout measurements. No external document downloads.
- Inventory for E02, in MiB rounded. Local release-1.3.1-9d5f877 uses 1861, startup-verification 165, checkpoint-1.2.3 17, dist/windows 527 and dist/local-archive 110. The latter contains restore notes and two recovery archives. Size alone does not establish that output is redundant. No blanket deletion. Keep active records in docs until closeout.

### A02 · Scheduler results · December 28, 2026

- A01 pushed and matched the remote SHA. [Tests on cfb52dc](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52326766284) passed. All 36 tracker entries match the plan and relative links resolve.
- The four new cases failed before the callback existed. They now cover early failure, success before the next job, invalid destinations, cancelled work, shutdown and input order. 29 focused tests passed. Public API unchanged.
- Full and extracted Windows suites passed 415 tests and 144 subtests each. Ruff, mypy, 73% branch-inclusive coverage, wheel, installed modules and CLI passed.
- Retention dependency for E02 confirmed from RESTORE.md. The 1.0.0 ZIP under dist/windows is the base for a unique development overlay. Preserve that ZIP and the documented relative path along with both local archives.

### A03 · Live GUI outcomes · December 28, 2026

- Reproduced the original stale Running state before applying the GUI fix. The gated three-job regression now exposes the failure and opens the successful file by button and double-click before the final job finishes. It also checks late progress, duplicate results, old run IDs and single summary logging. A separate case exercises fallback after a missed result.
- The worker subscribes directly to the internal scheduler using the same core document operation as the CLI. All row changes remain on the Tk thread. Public signatures and the serialized queue are unchanged.
- 40 focused tests and 13 subtests passed. Full and extracted Windows suites each passed 417 tests and 144 subtests. Ruff, mypy, wheel and installed CLI passed. Branch-inclusive coverage reached 75%.

### A04 · Retry and cancellation · December 28, 2026

- [A03 CI](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52330782799) caught a Windows temporary path alias in the new test. The assertion now verifies both opens using file identity. The failure concerned the test comparison, not the opened file.
- Retry failed and Restart cancelled have independent eligibility and counts. Cancel selected appears while busy. All four translations and pause, resume, cancellation and late-save handling are covered. Download All retains its previous scope until A06.
- Local Windows full suite passed 419 tests and 144 subtests. Distribution validation, Ruff and mypy passed. Coverage reached 76%. Real Tk cases exercised counts, confirmed cancellation, late progress and re-enabling controls in each language.
- Early local housekeeping removed three redundant extracted 1.3.1 test bundles after verifying all 3,712 files against the corresponding checksummed ZIPs (700,428,262 bytes). The three ZIPs remain in the original build/release-1.3.1-9d5f877 subdirectories. Re-extract source/dist/windows into extracted, github-candidate into its extracted directory and public-a683f3aa into its unpacked directory as needed. Nested checkout, tool environments, older archives and personal data were preserved. E02 remains pending for final retirement.

### A05 · Draft review · December 28, 2026

- [A04 CI](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52337372068) passed. The remote branch matched ed921b8. No incoming main changes.
- Text import and explicit Paste preserve unfinished lines and spaces. The parser recognizes whole-line numeric IDs, handles surrounding prose and counts duplicates by document ID across the queue and draft. Tk tests include mixed and entirely invalid UTF-8 BOM files, Ctrl+Enter, Clear input and the translated summary.
- Full Windows suite passed 420 tests and 144 subtests. Ruff, mypy and distribution validation passed. One parallel coverage run saw an unmapped button in the French 120 DPI test. The standalone coverage rerun passed at 76%. Keep checking this case with isolated Tk runs.

### A06 · Start scope · December 28, 2026

- [A05 CI](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52351548789) passed on the verified remote revision. The initial Tk assertion reproduced an enabled empty start.
- Live preview and dispatch use pending rows plus new recognized links. An invalid or duplicate-only draft disables the main action. A mixed draft retains unmatched lines. Queued-only and selected actions leave all text untouched. Explicit selection can combine pending, failed and cancelled rows. Retry and restart remain separate queue commands.
- Real Tk assertions in all four languages covered mixed selection, counts and exact start arguments. 64 focused tests and 11 subtests passed. Full Windows and extracted suites each passed 420 tests and 144 subtests. Ruff, mypy, 76% coverage, distribution and installed CLI passed with separate runs.
- The GUI start default changed intentionally. Hold the combined GUI changes for a minor release. The CLI and Python defaults remain unchanged.

### A07 · Batch progress · December 28, 2026

- [A06 CI](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52353301947) passed. Verified the remote SHA. The original paused label failed the new two-finishing, one-waiting scenario.
- The meter now identifies processed work. Counts reflect transitions in this run alone. Percentage events preserve pause and cancellation messages. Terminal summaries include failed and cancelled outcomes and the idle dispatcher ignores stray progress. Removed obsolete status translations.
- 64 focused tests with 11 subtests passed. Full and extracted Windows runs each passed 420 tests and 144 subtests. Ruff, mypy, coverage at 76%, package and installed CLI checks passed. Real Tk assertions include a selection-only run, pause, zero remaining work, progress bounds and 100% with no successes.

### A08 · Reliability checkpoint · December 28, 2026

- The new real Tk fixture drives the scheduler through a mixed paste, double start, early error and saved PDF, pause, mixed cancellation, late events, retry and deferred close. The final settings contain exactly the four expected rows. No live downloads, desktop file opens or real clipboard access.
- Windows 3.12 full and extracted suites passed 421 tests and 144 subtests each. Ruff, mypy, branch-inclusive coverage at 78%, installed CLI, wheel and source checks passed. After a sandbox denial for a hard link, all 44 required-browser, Tk, launcher, public-contract and CLI checks plus 36 subtests passed outside the sandbox.
- Compared fresh source archives for cfb52dc and 0b3bba1. Median import through withdrawn Tk idle was 526 ms and 539 ms respectively, five alternating measurements after a warmup. One candidate sample reached 1580 ms. The sample is too noisy for a speed claim. Heavy libraries stayed unloaded. Public contract tests, models, CLI and core sources match A01. The baseline app opened and resaved a temporary copy of four queue states, theme, language and overrides unchanged.
- Keep the checkpoint on the working branch. The new GUI start scope warrants a minor release. No tag, frozen release build or publication at this checkpoint. Check the integrated Actions result before starting the next checkpoint.
- [A08 Windows 3.12](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52360340244/job/161950374379) failed during initialization of the second Tk root while reading ttk.tcl. The fixture now runs in its own Python process like the geometry cases. Windows and required Linux runs still fail on a Tk initialization error. All six local widget cases passed with the B01 edits present. The hosted failure did not reproduce locally and needs CI confirmation.

### B01 · Queue labels · December 29, 2026

- [A08a CI](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52414381500) passed all seven jobs, including both Windows versions, macOS and required Linux Tk. Confirmed the remote branch matched ec25e6e.
- Queue presentation now keeps task identity and canonical order independent of translated names, decoded slugs and shortened folders. Saved filenames take priority even for legacy links. Shared destinations no longer need a table refresh on every keystroke. D08 still needs measurements.
- Windows source and extracted runs each passed 423 tests and 144 subtests. Real widgets exercised column order, French labels, overrides, resets and restoration. Ruff, mypy, wheel, installed CLI and 78% coverage passed.

### B02 · Foldable input · December 29, 2026

- [B01 CI](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52415112594) passed all seven jobs on the verified remote revision.
- The compact header holds Settings, language and theme. Add links folds the editor without replacing its text widget. Clean additions fold it automatically unless pinned. The shared destination remains editable. Rejected text, clipboard suggestions and imported drafts stay visible.
- A German 144 DPI test caught premature scrolling on editor collapse. Finish geometry updates before revealing the table. Nine Tk cases passed, including restored and pinned editors, undo and mixed input. Windows source and extracted runs each passed 426 tests and 144 subtests. Ruff, mypy, 78% coverage, wheel and installed CLI passed.

### B03 · Queue and Activity · December 29, 2026

- [B02 CI](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52416018677) passed on the verified remote commit.
- Activity now lives above the fixed transfer controls. Its message doubles as a draggable divider. The keyboard and mouse paths share a bounded height. A restored height of 999999 is capped. The log stays accessible when the workspace overflows.
- At 96 DPI on Windows with English, dark theme and 20 rows, the collapsed layout showed seven complete rows at 1000 × 688, three at 840 × 560 and 17 at 1400 × 1000. The last selected row stayed visible. A German 144 DPI geometry failure led to calculating offsets within the canvas and following row geometry changes.
- Windows source and extracted runs each passed 426 tests and 144 subtests. Ruff, mypy, 78% coverage, wheel and installed CLI passed. The full display matrix remains scheduled for B08.

### B04 · Selection and Details · December 29, 2026

- [B03 CI](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52417417710) passed on the verified branch revision.
- One modeless Details window follows a stable task. It preserves selected text during status updates. The selection bar wraps available commands, counts eligible tasks and keeps removal separate from queue cleanup. Folder and name menus include resets.
- At 840 × 560, two generated PDFs plus three pending rows offered Merge… (2) and Download Selected (3). Tests covered copying, revealing, missing files, last-file fallback, selection changes and removal. External opens and clipboard writes were intercepted.
- An extracted French 120 DPI run caught an unmapped control during reflow. The bar now moves retained widgets in place. All ten Windows Tk tests and the full source and extracted suites passed after the fix (427 tests and 144 subtests per full run). Ruff, mypy, 77% coverage, wheel and installed CLI passed.

### B04a · Windows compatibility · December 29, 2026

- [B04 CI](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52420191006) passed six jobs. Windows Python 3.10 failed during initialization because a Tcl distance object from the new footer could not be converted directly to an integer. Use the numeric requested height instead.
- Checked the exact failing line in the hosted traceback. All ten local Tk scenarios passed on Windows Python 3.12 with the fix and the in-progress B05 styles. The dedicated Python 3.10 job is the compatibility check.

### B05 · Contrast and stage labels · December 29, 2026

- [B04a CI](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52421821990) passed all seven jobs, including Windows Python 3.10.
- Dark primary text on blue now measures 5.80∶1 normally and 7.45∶1 on hover. Light measures 4.61∶1 and 5.94∶1. Tests cover text, selected and disabled colors, focus and hover. A Tk probe revealed that unfocused entries inherited low-contrast selection colors from clam. Both focus states now have explicit colors.
- Tk 8.6 colors the entire row through tags. Document names stay neutral. Short translated running stages follow the existing progress milestones and the full message stays in Details. Only worker results establish final outcomes. With both palettes converted to grayscale, the 96 DPI fixture retained five distinct status words and percentages.
- Windows source under coverage and extracted runs each passed 429 tests and 144 subtests. Ruff, mypy, 77% coverage, wheel and installed CLI passed.

### B06 · Translated controls · December 29, 2026

- [B05 CI](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52422548256) passed all seven jobs. Main stayed at 063abbc.
- At 144 DPI the original German ID heading needed 135 px in 106 px, French Progress needed 120 px in 70 px and advanced settings could request 934 px in 781 px. The table now uses measured heading, stage and body fonts. A 25 px body line gets a 37 px row. Related settings wrap together and Browse has its own space.
- Tested all four languages at 96, 120 and 144 DPI in an 840 × 560 client. Measured headings, total column width, button text with padding, control bounds and a mixed selection with Merge. The workspace now ignores stale expanded table requests during supported resizes.
- Windows source and extracted runs each passed 432 tests and 144 subtests. Ruff, mypy, 77% coverage, wheel and installed CLI passed.

### B07 · Keyboard workflows · December 29, 2026

- [B06 CI](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52425702190) passed all seven jobs, including the Linux Xvfb layout checks.
- Enter shares the row double-click action. Shift+F10 and Menu open row actions. A Windows Tk probe reported keycode 93 as App, while Menu produced an unknown key. Bind App on Windows. The first test also exposed Space failing to select a focused neighbour. Space now toggles selection and repeated Delete leaves an unselected neighbour alone.
- A real Tk fixture exercised multiline editing, Tab both ways, Ctrl+Enter, F2, folder cancellation, both theme keys and state, PDF open, export, individual cancellation, cleanup and focus return. Verified page two text in the one-page export. Native menu display, dialogs and external opening were intercepted. No screen reader was active. Speech output and native popup navigation still need manual verification.
- Windows source under coverage and extracted runs passed 433 tests and 144 subtests each. Ruff, mypy, 77% coverage, installed CLI and wheel passed.

### B08 · Workspace checkpoint · December 29, 2026

- [B07 CI](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52427460400) passed all seven jobs after a macOS-only rerun on the same SHA. The first Details subprocess hit 60 seconds. The cause was not established. Real Tk subprocesses now emit a stack trace after 50 seconds without increasing the timeout.
- Windows Python 3.12.10 and Tk 8.6, ten restored pending rows, last row focused and selected, editor and Activity collapsed. All 96 combinations passed with Settings both open and closed. The test checks restored size, full selected row, focus, text measurements, control bounds, horizontal scrolling and capacity after closing Settings. At 144 DPI the first resize could keep 45 px of stale height from a wrapped header. Coalescing an idle layout after group geometry changes resolved it.

| Client | Review after reveal | 96 DPI English dark | 96 DPI with Settings | 120 DPI all locales | 144 DPI all locales |
|---|---:|---:|---:|---:|---:|
| 840 × 560 | 2 | 4 | 3 | 3 | 3 |
| 1000 × 688 | 2 | 9 | 5 | 5–6 | 3 |
| 1280 × 800 | 3 | 10 | 9 | 9 | 6 |
| 1000 × 1000 | 3 | 10 | 10 | 10 | 10 |

- Counts are complete rows, capped by the ten-row fixture. French showed three at 840 × 560 and 96 DPI. Both themes produced the same counts.
- Windows source under coverage and extracted suites with real Tk and local browser required each passed 436 tests and 144 subtests. Ruff, mypy, 77% coverage, CLI and wheel passed. An isolated rollback through 063abbc kept all four idle queue states, error, custom names, theme and language. Saving in 1.3.1 discarded pin and Activity preferences.
- Internal Windows candidate built from 66128ec in a temporary source archive. Verified ZIP digest, metadata, inventory, notices, CLI options, scan and browser PDF content, both GUI themes, isolated settings and clean close in both build and extracted folders. Removed temporary output. Repeat on the pushed checkpoint including the layout correction. No tag or publication.

### B08a · Display fixture focus · December 29, 2026

- [B08 CI](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52430605182) passed six jobs. Xvfb reported no focused widget after moving the first client at each DPI. Set focus after mapping each geometry. Still assert focus, selection and visible row before, during and after opening Settings. The full 96-case Windows matrix, Ruff and mypy passed with the fixture change.
- Repeated the internal Windows build and all smoke checks on ed4a03f. Both themes and the CLI passed from the build and the extracted ZIP. Revision and SHA-256 verified (5acca4463adf09fdda9abb860652145c6b03f314b86d2d32851d4baddbf29995). Removed the disposable candidate.

### C01 · Repair failures in place · December 29, 2026

- [B08a Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52432817692) passed all seven jobs, including the Linux display matrix. GitHub lists v1.3.1 as latest. A08 deferred the proposed 1.3.2 patch because A06 changed GUI download defaults. B08a marks the A+B checkpoint for 1.4.0. The previous smoke builds still carried the 1.3.1 version and were discarded.
- Enter or double-click a failure to inspect and copy its last error, correct the link or folder and retry just that document. Edits keep the row and previous error through restart. They never start work automatically. A retry waits for idle. Tests cover rejection of invalid or duplicate IDs, clipboard errors, changed selection, active work and button fit in four languages at 144 DPI.
- Windows source under coverage passed at 76%. The extracted suite passed 438 tests and 144 subtests. Ruff, mypy, wheel installation and CLI checks passed.

### C02 · Recover missing files · December 29, 2026

- [C01 Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52436702497) and the [release tracking update](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52446573546) passed. Work continues independently of the 1.4.0 review branch.
- Missing rows retain the last saved path, file information and overrides on restart or failed open. Ordinary downloads and Download selected exclude them. Details offers Locate PDF and Download again once idle. Validation runs on the existing PDF thread and checks file type, password, page count, first page and file changes during inspection. The user must verify document identity. Older versions can read this new state as pending.
- Tests moved a generated PDF, cancelled selection, rejected a corrupt file, linked the two-page replacement with a different row selected, removed it during another run and checked explicit restart. Removing the source during export marks the original row and explains recovery. Windows source and extracted suites each passed 440 tests and 144 subtests. Ruff, mypy, 76% coverage, wheel and CLI checks passed.

### C03 · Queue cleanup undo · December 29, 2026

- [C02 Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52448854139) passed all seven jobs.
- Undo and Ctrl+Z in the queue restore the most recent cleanup for the current session, including the removed positions, selection and focus. Later additions remain. Reused row IDs receive new IDs and skipped duplicates are reported. A saved PDF that disappeared returns as Missing. Cleanup and undo leave PDFs untouched. Ctrl+Z in the editor still undoes text edits.
- Tests cover all cleanup commands, noncontiguous selections, busy guards, translated controls at 144 DPI and unchanged file bytes. Windows source under coverage and extracted source each passed 442 tests and 144 subtests. Ruff, mypy, 76% coverage, wheel and installed CLI checks passed.

### C04 · Batch completion · December 29, 2026

- [C03 Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52512184386) passed. The branch SHA matched GitHub.
- The latest summary and its actions stay under the progress meter. Menus show PDFs, destination counts and failed rows independently of queue selection. Batch completion no longer needs a dialog. An opted-in alert precedes a single automatic folder open. Whole-batch cancellation and close suppress automatic actions. Folder launch errors stay visible in the status and Activity without creating directories.
- Tested saved, failed, cancelled and mixed outcomes, exact alert/open order, missing destinations, simulated Explorer failure, close suppression, keyboard-accessible menus and all four languages at 144 DPI. The initial mixed widget fixture exposed a stale test index after appending rows directly. Building the complete fixture through the queue setter fixed the test. Local source and extracted suites with real Tk and browser each passed 445 tests and 144 subtests. Ruff, mypy, 76% coverage, wheel and installed CLI checks passed.

### C05 · Notifications and privacy · December 29, 2026

- [C04 Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52518999184) passed and GitHub matched the local revision.
- Separate sound, Windows taskbar flash, single-folder auto-open and dialog mode. Quiet turns off all four. Settings migrate the legacy coupled alert to both toggles. The default dialog mode is Never. Alerts run before any opted-in dialog. Clipboard suggestions require explicit acceptance. Disabled suggestions never read the clipboard on launch and bare numbers are excluded from suggestions.
- Remember queue controls future settings saves. Clear history immediately disables retention, scrubs queue records from the previous settings copy, and clears Activity, the last batch summary and queue undo. The active queue and PDFs remain. Tested migration, malformed settings, old backup scrubbing, repeat saves, clipboard read counts, cancellation and modal order. Romanian controls exceeded the client width at 144 DPI on the first pass. Independent row wrapping fixed that and the full display matrix passed.
- Source and extracted package each passed 449 tests and 149 subtests with real Tk and browser. Ruff, mypy, 76% branch-inclusive coverage, wheel and installed CLI checks passed.

### C06 · Performance and browser · December 29, 2026

- [C05 Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52528019314) passed on the matched branch revision.
- Spinboxes enforce 1–8 parallel documents, 1–32 workers and 1–100 pages per pass. Invalid edits block download start and preserve the last valid settings for saving. Balanced restores 2/8/40. Reset to saved restores the launch values. Running batches keep their snapshot. Opening Settings detects the browser and displays the full path. An optional rendering check uses a generated page and disposable profile. Detection failures leave image-only downloads available.
- Compared two synthetic 48-page documents with alternating scans and selectable text, generated responses and real Chromium. Discarded one warmup per preset and alternated three measured trials. Balanced median was 2.06 s and 1,563.32 MiB. Low memory 1/4/20 was 5.75 s and 822.80 MiB, about 47% lower sampled peak. RSS sums process-tree working sets and can count shared pages twice. Added the optional preset based on this fixture. The benchmark verifies all 96 output pages on every run.
- Source and extracted package each passed 451 tests and 149 subtests with real Tk and browser. Tests include malformed edits, saved reset, batch snapshots, browser absence, generated PDFs and profile cleanup. Ruff, mypy, 76% branch-inclusive coverage, wheel and installed CLI checks passed.

### C07 · Request and render limits · December 29, 2026

- [C06 Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52537750928) passed six jobs. The macOS queue-undo subprocess stalled in Tk's event loop immediately after forcing native window focus. The undo test now uses the real Remove and Undo buttons and still verifies queue focus, selection and record restoration. The dedicated keyboard workflow remains separate.
- Settings → Troubleshooting exposes request attempts, request timeout in seconds and browser render timeout in seconds per pass. Defaults are 3, 60 and 300. Invalid edits block starting a batch. Malformed legacy values use defaults. Valid edits save independently and the running batch retains its own options snapshot. CLI defaults, cancellation and budgets are unchanged.
- Verified all four translations up to 144 DPI with Troubleshooting open, invalid values, defaults, persistence and snapshot isolation. The existing fake transport and browser tests check attempts, option propagation and deadlines. Windows source and extracted suites each passed 452 tests and 149 subtests with real Tk and Chromium. Ruff, mypy, 76% branch-inclusive coverage, sdist, wheel and installed CLI passed.

### C08 · Activity across runs · December 29, 2026

- [C07 Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52548345617) passed five jobs. The macOS undo fixture still stalled in a full Tk event drain after invoking Undo. The geometry checks now drain idle layout only after invoking the controls. Linux passed the Xvfb widget checks and failed the display-free coverage floor at 57%. The Ubuntu 3.12 coverage job now runs the suite under Xvfb, measuring the Tk scenarios it already required. The coverage floor is unchanged and the other Linux jobs still check headless behavior.
- Activity retains timestamped entries with run, row and severity across batches. Added errors-only, single selected document and previous-run filters. Language changes update live controls and keep the original messages. Scrolling up holds the reading position when new entries arrive. Re-enabling Follow latest jumps to the end.
- Kept full Copy and Save for retained history and added a redacted copy for common URLs and paths. It still needs review before sharing. History is session-only and limited to 1,500 entries and 524,288 characters. Truncation preserves complete trace lines where possible.
- Tests cover URL and path masking, trace shortening, both eviction limits, four languages at 144 DPI, selection changes, filters, unfiltered exports and scrolling through eviction. Windows source and extracted suites each passed 466 tests and 149 subtests. Ruff, mypy, 76% branch-inclusive coverage, sdist, wheel and installed CLI passed.

### C09 · Recovery checkpoint · December 29, 2026

- [C08 Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52558844767) passed all seven jobs on the matched remote revision. Ubuntu 3.12 ran real Tk under branch coverage. The macOS undo fixture passed with the idle-only layout checks.
- Reopened isolated profiles across four Tk processes. Verified a moved PDF, an explicit retry after correcting a failed link, migrated alerts and troubleshooting values, a retained recovery copy and disabled queue history. The regression caught a saved next row ID that was ignored on restart. Restoring it prevents reuse after removed rows. Two independent writers starting from the same revision produced one save and one conflict and kept the prior backup.
- Closing during a generated PDF export waits for its worker and suppresses the PDF completion dialog. A simulated settings replacement failure kept the window open, left the previous settings and source PDF intact, and allowed a second close. Exported page text and atomic cleanup were verified. Existing nested close prompts and batch cancellation passed.
- Ran the checksum-verified public 1.3.1 GUI on a separate copy of a C-stage profile. It kept language, theme, the saved PDF, regular queue states and a custom filename. It restored Missing as Pending without the prior output path. Saving discarded the newer completion, privacy, troubleshooting, pin and Activity settings. The backup retained the input profile. Restore the pre-rollback settings copy when returning to 1.4.1.
- Windows source and extracted suites each passed 469 tests and 149 subtests with real Tk and Chromium. Ruff, mypy, 76% branch-inclusive coverage, sdist, wheel and the installed CLI passed. The Windows smoke test now covers legacy migration and disabled retention. Repeat the frozen tests on the exact 1.4.1 release candidate.

### D01 · Page export preview and result actions · December 29, 2026

- [D01 Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52592733269) passed all seven jobs on the verified remote commit.
- Export pages is visible beside Open PDF for a single saved row. The serialized PDF worker inspects the source before Tk shows the filename, actual page count and live validation. The destination chooser stays unavailable for invalid ranges. The worker validates the range again when writing.
- Export and merge report their own output with Open result and Reveal result. These actions keep the source rows unchanged and follow the new file even after the selection changes. Closing during a write still waits for completion and suppresses the result dialog.
- Real Tk tests used a generated 12-page PDF with a stale recorded count. The preview showed nine pages for 1-3,5,8- and rejected 13. Output for 5,2,5 retained all three pages in order. Covered source aliases, a source replaced by a shorter PDF after preview, a removed source, cancellation, keyboard access and four translations.
- Windows source and extracted suites each passed 470 tests and 149 subtests with real Tk and Chromium. Ruff, mypy, 75% branch-inclusive coverage, sdist, wheel and the installed CLI passed. An initial source run lost window focus in the existing 120 DPI matrix. The first extracted run saw a control momentarily unmapped at 96 DPI. Both failures occurred on a pending row, outside the export path, and passed on retry without changes to the matrix.

### D02 · Merge review · December 29, 2026

- All seven [D02 Tests jobs](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52605722357) passed for af4c332fbb4c46a0c66b834c3322ba7e8968564b.
- Review starts in canonical queue order and shows source files, previewed bookmark names, skipped rows with reasons and the destination. Move up and Move down change the output order only. Save stays disabled until at least two readable PDFs and a destination are available.
- The worker inspects PDFs on the serialized thread and detects duplicate paths and hard links. The confirmed write protects all selected source paths, including skipped ones, and fails if an included PDF becomes unreadable. Public CLI and Python merge signatures and defaults are unchanged.
- Real Tk checks in all four languages verified cancellation before save, destination protection and merge independent of display order. The reversed PDF preserved text, geometry, nested bookmarks and internal links. Additional checks covered hard links, empty replacements, unchanged prior output and removal of temporary work on failure.
- Windows source and extracted suites each passed 472 tests and 149 subtests with real Tk and Chromium. Ruff, mypy, 74% branch-inclusive coverage, sdist, wheel and the installed CLI passed. One initial Windows workspace test reported an unmapped queued-only button. The full retry passed without changing that test.

### D03 · Queue search and filters

- Ctrl+F focuses the search. Search combines case-insensitive terms across document titles, IDs, filenames and folders. The four status filters narrow the same view. The shown and total counts update as worker events arrive.
- Hidden rows lose selection and focus. Selected commands check visible IDs, and merge follows canonical order even when the view is rearranged. Queue-wide actions show their scope while filtering. An explicit failure review from the batch summary clears the filter if necessary to reveal that row.
- Windows source and extracted suites each passed 479 tests and 149 subtests with real Tk and Chromium. Ruff, mypy, wheel and installed CLI checks passed. The initial sandbox run blocked hard links and Windows Script Host. The full rerun outside the sandbox passed, including those cases. GitHub branch tip verified at b752282b1534922fa6bde100ac260dac03e1558d.
- [D03 hosted Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52618916820) passed six jobs. Windows Python 3.10 clipped the selected queue row at 840 × 560 in the Romanian dark theme. D03a schedules row reveal after the layout changes and targets the focused row when the table receives focus.

### D04 · Queue priority and bulk output names

- Move up, Move down and Move to top reorder pending slots in canonical queue order while preserving selected IDs and focus. Filtered-out rows remain in the model, and rows assigned to the worker cannot be moved.
- The modal filename preview supports all three tokens and shows estimates, fallback titles, and duplicate paths. The existing one-row rename and default-name commands remain available. Applying a preview does not reserve a path or touch existing files.
- Focused Windows checks passed 67 tests, including the real Tk priority and modal name workflows and the four locale catalogs. Windows source and extracted suites each passed 510 tests and 149 subtests with real Tk and Chromium. Ruff, mypy, 72% branch-inclusive coverage, wheel and installed CLI passed. D04 is 44aaea66b5ddce5b3aa1dfe3a2d5d81c0f332ee6.
- All seven [D03a hosted Tests jobs](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52626533401) passed at 5f139ad205fc18d2dc2eed5d753f2202b0efaa70, including the Windows Python 3.10 layout case that failed at D03.

### D05 · Next-batch staging

- During an active download, paste or load a draft and add the accepted rows to the next batch. The view marks them and shows a count. Duplicate checks include both groups. Selected pending rows outside the active run can change names and folders, or move in the queue. Worker inputs and active totals are unchanged.
- Automatic start is an explicit, one-time choice. It applies only to rows staged by that run after a clean and unpaused finish. Cancellation, failed items and shutdown keep those rows pending. Completion dialogs and PDF operations take precedence. The choice and staging marks are session-only.
- Focused Windows checks passed 100 tests and 16 subtests with real Tk, generated PDFs and fake workers. Covered duplicate intake, locked pending rows, terminal outcomes, nested completion, PDF work and staged rows surviving restart.
- Source and extracted distribution suites on d96b5a5917a15587eab30e6e961d8ca8a5765968 each passed 538 tests and 149 subtests, with 72% branch-inclusive source coverage. Two existing Windows focus tests failed on the first extracted run and passed on retry. The installed wheel and CLI passed. The pushed branch revision matched, and all seven [hosted Tests jobs](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52636307046) passed.

### D06 · Queue autosave and transfer

- The first targeted run passed 121 tests, including real Tk, a held settings write, concurrent revision change, exit flushing, disabled retention, and manual-only import during staging. A follow-up covers a close request raised inside the history-clear conflict prompt.
- A clean staged snapshot passed 625 source tests, 149 subtests, Ruff, mypy, and 72% branch-inclusive coverage. The extracted run passed 624 tests and 149 subtests. The French workspace case at 120 DPI intermittently observed an unmapped Download button. Retest after reviewing that fixture and the D06 fixes for protected export targets, saved-history warnings, and settings capacity.
- Export rejects the settings, backup, lock, and aliases. Imports that would overfill remembered settings are rejected before adding rows. A later smaller snapshot can recover from a size failure. The privacy panel reports when history removal is pending or failed, offers Retry privacy save, and still requires consent to overwrite a conflicting revision.
- The final staged snapshot passed 634 tests and 149 subtests in each of the source and extracted suites. The workspace fixture waits for stable native mapping and keeps its visibility and selection assertions. Ruff, mypy, 73% branch-inclusive coverage, sdist, wheel, and the installed CLI passed.
- Pushed D06 and verified remote tip e92db60c565c7db136c9304492ca3d7e8b522595. [Hosted Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52655593002) were queued at verification.

### D07 · Optional PDF actions after download

- A real Tk run passed 79 focused tests across the PDF actions dialog, staging and workspace. The action keeps draft links untouched and reviews the queued scope. It captures per-source ranges, output order, destinations and the missing-source policy before downloads start. Full originals are kept and PDF actions use their actual saved paths after the batch settles.
- The GUI uses the serialized PDF worker and shares the PDF sequence and export and merge helpers with the CLI. The CLI keeps its automatic names and output and error semantics. The GUI adds confirmed destinations, protection against overwriting existing files, and an explicit skip policy.
- The Windows staged snapshot passed 708 tests and 149 subtests in each of the source and extracted suites, including the PDF Actions button in the display matrix. Ruff, mypy, 71% branch-inclusive source coverage, sdist, wheel, and the installed CLI passed.
- Pushed D07 and verified the full remote branch revision 77552246ba73292d688cab6fa4684e79181f6b72.

### D06a · Bound JSON nesting consistently across Python versions

- The D06 hosted run passed six jobs. Ubuntu Python 3.14 classified an excessively nested transfer as an invalid schema, while Python 3.12 rejected it during decoding. Queue transfer now limits nesting before decoding and ignores brackets within quoted strings. The transfer schema uses only three levels.
- Ruff and all 55 local transfer tests passed. All seven [hosted jobs](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52666127210) passed at 2079122d61fd4b9b1ca74eb04e509bdb514a3a25, including Python 3.14 and the D07 tests. The original [D07 run](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52664682663) also had a macOS fixture timeout in the initial full Tk event drain. The D08 snapshot uses an idle-only drain at that point.

### D08 · Large queues and slow storage

- The GUI takes a snapshot of the batch before checking shared and custom destinations in a background thread. The window remains usable, and cancelling a check or closing the window prevents a late result from starting any downloads. Existing queue history stays intact until the checks succeed. The download layer still validates the actual destination and owns final output reservation.
- Ran `python packaging/bench_gui_queue.py --baseline-ref cfb52dc --report build/bench-gui-queue-final.json` on Windows Python 3.12.10. Each fixture launched 24 rows with three measured trials after one warmup and 0 or 5 ms delay per fixture `Path.stat` and `Path.mkdir` call. The intermediate async run improved responsiveness but added a wait before the worker started. The final implementation uses strict folder resolution and a shorter poll interval during the check.

| Rows | Delay | Worst launch callback, before / A01 / D08 | Worst Tk gap, before / A01 / D08 | Median worker ready, before / A01 / D08 |
|---:|---:|---:|---:|---:|
| 500 | 0 ms | 19.62 / 25.60 / 23.48 ms | 56.39 / 25.73 / 44.06 ms | 17.84 / 16.90 / 48.55 ms |
| 500 | 5 ms | 256.67 / 242.35 / 8.21 ms | 256.78 / 242.50 / 29.86 ms | 245.80 / 241.62 / 177.49 ms |
| 1,000 | 0 ms | 27.18 / 55.76 / 6.95 ms | 52.43 / 55.92 / 48.83 ms | 13.39 / 26.91 / 36.65 ms |
| 1,000 | 5 ms | 256.00 / 258.59 / 18.01 ms | 256.18 / 259.03 / 36.21 ms | 237.46 / 251.28 / 194.05 ms |

- At 1,000 rows and 5 ms, median time until Tk became idle was 0.82 ms for unfiltered folder typing, 24.94 ms with a search active, 12.57 ms for selection, 7.64 ms for status, 21.40 ms for filtered status, 30.37 ms for search, 4.72 ms for Activity filtering and 103.75 ms for language changes. Language changes still repaint the queue. These measurements did not justify caching or delaying filter updates. The mock worker measures readiness without running a download.
- An early focused run passed 126 tests and 16 subtests. The later run passed 81 tests and 16 subtests, including worker isolation, stale results after cancellation, storage failure, close during blocked I/O and staging. The standalone validator passed 31 tests and covers a real directory symlink. Ruff and mypy passed. Full staged source and distribution verification follows.
- The first staged source run passed 745 tests and 149 subtests with 72% branch-inclusive coverage. The extracted run reported two Windows layout fixture failures at 96 DPI. One observed a queued-only button before it was mapped. The other observed a transient focus loss during the settings toggle. The affected checks now wait for native layout to settle and retain the same assertions.
- Both affected layout tests passed in the staged source rerun. The full extracted rerun passed 745 tests and 149 subtests with real Tk and Chromium. The sdist, wheel, installed modules and CLI passed.
- The full remote tip matched bb477fd1c9435b22fa6f0202d4aba1eae26fa0b4. Six of seven [D08 hosted jobs](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52766785785) passed. The macOS job stalled in a subsequent unbounded event drain in the PDF Actions fixture. D09 bounds the event pump so its waits can reach their deadlines.

### D09 · Combined batch journeys

- Four focused journeys passed with synthetic downloads and generated PDFs. The combined scenarios cover queue search, bulk names, duplicate staging, failure diagnostics and link repair after reopening, a moved PDF relink, repeat and ordered page export, reviewed merge and protected original files. The PDF Actions confirmation drives the real post-download worker and holds an opted-in staged batch until PDF completion. Imported rows still require a manual start.
- The CLI parity case verifies ordered page text and widths, internal links and nested bookmarks against the same generated documents. The settings checks assert canonical row order and stable IDs after restart, including the restored moved path and retained draft or queue decisions.
- Windows source and extracted suites each passed 749 tests and 149 subtests with real Tk and Chromium. Ruff, mypy, 72% branch-inclusive source coverage, sdist, wheel, and the installed CLI passed. The final fixture changes and the 1.5.0 frozen candidate are verified separately.
- After bounding the PDF Actions event pump, all 11 focused D09 journey and D07 integration tests passed with real Tk. Hosted cross-platform confirmation follows.
- The remote branch matched 93bdeb884dedd8f84eefab8d18b58782f6cb3ac5. Six of seven [D09 hosted jobs](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52776734607) passed. The macOS job finished without timing out. Six PDF Actions fixture cases failed at the initial Add button check before exercising PDF behavior. The fixture now processes its programmatic draft update before pressing Add.
- D09a passed all 11 focused Windows real-Tk tests and Ruff. The pushed branch matched af47651e3da40d89fec7bf1d1e3ff1cb18b82bf4. Both source CLI entry points report 1.5.0 with the separate candidate version edit applied.
- Six of seven [D09a hosted jobs](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52780744203) passed. The macOS PDF Actions cases passed. The combined staged-start journey failed once while waiting for the staged job to start. It passed on both hosted runs of the 1.5.0 candidate.

### 1.5.0 candidate and E01 acceptance

- The candidate is `857f4cf442f58392aa8e9fda53dab3a96a00b654`. All seven [branch Tests jobs](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52781313983) passed. Main was fast-forwarded to the same commit. All seven [main Tests jobs](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52783844923) passed, including macOS, Windows 3.10 and 3.12, Ubuntu Xvfb branch coverage, wheel and sdist verification, and the Python 3.10 API type job. The [main Windows package](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52783844750) passed the offline suite, required Chromium, both frozen smoke locations, archive validation and upload. Publishing was skipped as expected on main.
- A clean Windows x64 worktree and the hash-locked Python 3.12.10 environment passed 33 required Tk and Chromium tests, Ruff and mypy. Both CLI entry points reported 1.5.0. The build folder and freshly extracted ZIP passed offline scan and browser PDF checks, settings migration and retention checks, and clean real GUI launch and close in both themes. The local ZIP SHA-256 was `6af831e9004401a7ac1d192b136dc2cb85a90ed675d909cca2583fd558bb80b8`. The root `dist/windows` was untouched.
- On Windows 11 build 26300, a one-trial pilot and five measured launches per target after one warmup all passed. Each trial used synthetic settings and verified clean exit, row identity and order, preferences and restored status. The baseline was 1.4.1 at `1273f294149d7fc23e92c31f94ebce19f56078f6` and its verified public Windows bundle. Raw results are in local `build/d09-startup-results.json`.

| Launcher | Median time to visible window, 1.4.1 / 1.5.0 | Observed range, 1.4.1 / 1.5.0 | Median GUI peak working set, 1.4.1 / 1.5.0 |
|---|---:|---:|---:|
| Source `run.py` | 1.49 / 2.26 s | 0.62–2.61 / 1.53–4.39 s | 48.65 / 49.38 MiB |
| Source VBS | 2.98 / 2.21 s | 1.84–4.56 / 1.85–3.28 s | 48.54 / 49.29 MiB |
| Frozen GUI | 4.21 / 2.69 s | 2.39–4.56 / 1.66–3.99 s | 63.30 / 63.76 MiB |

- The source launcher was slower in this sample. Every pair had overlapping ranges, and the runs did not measure when the window became responsive. GUI peak working set rose by less than 1 MiB for each launcher. The measurements describe one Windows system and support no general startup speed claim.
- A separate frozen rehearsal saved a synthetic German light-theme profile in 1.4.1, opened and saved it in 1.5.0, restored the pre-upgrade copy for 1.4.1, then returned to 1.5.0 using its own copy. All four launches and closes passed. Settings bytes matched in this fixture, including stable queue IDs, Pending and Failed states, and the stored error. Real profiles were untouched.
- The maintainer approved public v1.5.0 from the exact candidate. The annotated remote tag resolves to that commit. All seven tag Tests jobs, Windows packaging and the publication job passed. The two Windows assets are public and the notes include the unsigned warning and the upgrade and rollback instructions.
- A fresh download of the Windows ZIP and sidecar matched both GitHub asset digests. The public ZIP SHA-256 was `150eddd5b0f470f163518622332d7dfd28b0a18c687df9b170744e50aa49ddee`. The extracted BUILD-INFO matched `857f4cf442f58392aa8e9fda53dab3a96a00b654`. Frozen CLI version and argument checks, offline scan and browser PDFs, both themes, clean shutdown, and settings migration and retention all passed on that extraction.
- Six of seven [E01 branch Tests jobs](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52794183508) passed. The Ubuntu 3.12 Xvfb recovery fixture could start and finish the mocked retry in a single event drain before the test could observe the worker. The closeout fixture now holds the offline result until the test captures the worker.
- See [GUI acceptance](GUI_ACCEPTANCE.md) for how the original findings were addressed, the accessibility and native interaction gaps, and the deferred product ideas.

### E02 · Documentation archive and local retention

- Moved the original review, plan, progress and acceptance together into this archive. Kept the active release and contributor guides in place and preserved the 1.3.0 archive.
- Rehearsed recovery against the retained ZIPs using per-file SHA-256, member CRCs, exact paths and release metadata. An on-disk legacy rehearsal restored the 1.0.0 base and applied the six-file overlay. All 1,281 files matched the merged manifest for revision `535557d6d8cfb62518354ef8c162f4633000835d`. The legacy restored runtime was outside the test. The local report and full manifests are under `build/e02-restore-rehearsal`.
- In a quiet window, rechecked worktrees, app processes, exclusive file access, reparse points, nested repository markers and exact contents. Ran a removal dry run before retiring only the six byte-matched extraction trees below.

| Removed local extraction | Files | Logical bytes |
|---|---:|---:|
| build/public-1.4.0/unpacked | 1,237 | 233,406,871 |
| build/public-1.4.1/unpacked | 1,237 | 233,460,280 |
| build/c09-rollback-1.3.1 | 1,237 | 233,371,758 |
| build/release-1.4.1-1273f29/build/extracted | 1,237 | 233,624,877 |
| build/release-1.4.1-1273f29/dist/windows/ScribdPDFDownloader | 1,237 | 233,624,877 |
| build/release-1.3.1-9d5f877/source/dist/windows/ScribdPDFDownloader | 1,238 | 233,685,882 |
| **Total** | **7,423** | **1,401,174,545** |

- The six target trees went from 1,401,174,545 logical bytes to zero. Drive free space rose from 53,330,718,720 to 54,748,360,704 bytes during removal. The two figures measure different things. Evidence logs and the exact retained ZIP mapping are in `build/e02-restore-rehearsal` and `build/E02-retention-inventory.md`.
- To recover a retired bundle, match the retained ZIP to its detached checksum, extract it into an empty folder and check its BUILD-INFO.json. The 1.0.0 base ZIP and checksum stay at their original `dist/windows` paths for `dist/local-archive/RESTORE.md`. Kept verified ZIPs and notes, 1.5.0 evidence, unique local builds, active environments, nested repositories and user data.
- The archive check passed for 39 Markdown links and anchors, 10 retained ZIPs and their applicable checksums. All six retired trees were absent.
- The first extracted suite passed 747 tests and 149 subtests and failed two widget fixtures. A folder name containing `81` matched the bulk-name search. The fixture now controls the hidden row's folder name, and the priority fixture uses a title search term independent of numbered temporary directories. The staged shutdown fixture now waits for Tk to handle any outstanding settings save. Existing selection, persistence and no-autostart assertions are preserved. The focused Windows run used a temporary path containing `811` and passed all 10 priority and staging tests. Ruff and mypy passed.
- The fixture-only revision `420d45ee345d2cbf346c09747a52b19a10a6b8b1` passed all 749 tests and 149 subtests in both Windows source and extracted suites with real Tk and Chromium required. Source coverage was 72%, including branches. The sdist, wheel inventory and installed CLI passed. The isolated build needed access to PyPI for setuptools. The source coverage run passed after rerunning with the Windows access needed for Chromium, hard links, junctions and Script Host.
- The [E02a Tests run](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52811307449) passed Ubuntu 3.12 Xvfb, including the recovery fixture. Six of seven jobs passed. The Windows 3.12 source suite passed, and its extracted suite failed the transfer-before-completion fixture while waiting for a staged start. The same trace recorded Tk finalizers on a worker thread. The fixture's polling callback held the destroyed review dialog in a reference cycle. It now records an integer count and keeps the staged and imported row assertions.
- All 16 transfer widget tests and Ruff passed after the E02b fixture change. The hosted log did not identify which objects produced the finalizer warnings. No application or release binary changes were made during closeout.
- The closeout commit `91d9b9b117279c9b91a05c72e06e8dd0b42c14af` matched `origin/gui-improvements`. All seven [hosted Tests jobs](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52817388819) passed on that revision, including the Windows 3.12 extracted suite and Ubuntu 3.12 Xvfb. The final local distribution check passed 749 tests and 149 subtests with real Tk and Chromium, the sdist and wheel inventories, and the installed CLI. The archive audit again passed 39 Markdown links and anchors and the 10 retained ZIPs.
- After maintainer confirmation, GitHub main fast-forwarded to `91d9b9b117279c9b91a05c72e06e8dd0b42c14af`. The [main Windows package](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52824421734) passed. The [main Tests run](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52824422174) passed five of seven jobs. Windows Python 3.12 failed the queue transfer case in the extracted suite, and macOS Python 3.12 failed the combined PDF Actions journey. Both timed out waiting for a staged download and logged Tk variable finalizers running off the Tk thread. The public v1.5.0 tag and assets remain unchanged.

### E02c–E02e · Close dialog resources before staged starts

- The queue transfer review releases child widget references during teardown on the Tk thread. A real Tk regression disables automatic cyclic collection and verifies that a confirmed review is released immediately and still imports the selected row.
- PDF Actions unregisters its three Tcl write traces and releases its controls and variables during teardown on the Tk thread. The regression verifies that traces are removed before the widgets are destroyed and that the plain Python result stays available.
- The combined journey driver and dedicated PDF Actions widget driver count opened dialogs and pass the current dialog into the timer callback. This keeps the dialog out of the polling closure while preserving the modal and staged-start assertions.
- All 58 focused Windows tests passed with real Tk. Ruff, mypy and the whitespace check passed. The Windows source and extracted suites each passed 751 tests and 149 subtests with Tk and Chromium required. Source coverage was 73%, including branches. The sdist, wheel, installed modules and installed CLI passed. The dedicated widget fixture edit followed both snapshots and passed all seven real Tk tests in its own run.
- The remote matched a68ea8dd7cd048fa4aaac691ecd5672a5ce3d5c7. Six of seven [branch Tests jobs](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52832724223) passed, including the Windows 3.12 extracted suite. The macOS PDF Actions journey passed. The separate recovery journey stalled inside Tk's event drain while waiting for the retry to start.

### E02f · Bound combined journey event processing

- The fixture uses a bounded pump for pending Tk events so its waits can check their deadlines on a busy native event queue. Initial layout only drains idle tasks, and programmatic draft inserts update the Add button before it is invoked. The recovery, modal and staged-start assertions stay in place.
- All 28 focused Windows cases passed with real Tk, including recovery, queue transfer and PDF Actions. Both pump regressions, Ruff and the whitespace check passed.
- The remote matched 1c15e220a672467db62d2f594df3619999af3e00, and all seven [branch Tests jobs](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52835000870) passed. GitHub and local main were fast-forwarded to the same revision. The [main Windows package](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52836619881) passed. [Main Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52836619944) passed six of seven jobs, including both staged-start journeys and Windows 3.12 extracted tests. The macOS priority fixture failed at its private synchronous save call. The published tag and both asset digests remained unchanged.

### E02g · Wait for normal priority autosave

- The priority fixture drives the real settings autosave until the current queue revision is saved, then checks persisted row order as before. An explicit synchronous save can return before writing when a background save is already active. This fixture checks for save failures and gives its event loop a bounded wait.
- All 27 focused Windows tests passed with real Tk across priority, autosave and the combined journeys. Ruff and the whitespace check passed.
- Revision `a0e19c3454350e8df1e5c56bf44da7777d430ae9` passed all seven [gui-improvements Tests jobs](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52838945914) and all seven [main Tests jobs](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52840413999). Both runs passed macOS and the Windows Python 3.12 extracted suite.
- The [main Windows package workflow](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52840414028) passed on the same revision, including the frozen GUI and CLI smoke tests and offline Chromium rendering after extraction. Publication was skipped as expected on a branch push.
- E02 is complete. This closeout records the verification and leaves the public v1.5.0 tag and assets unchanged. See [GUI acceptance](GUI_ACCEPTANCE.md) for the remaining verification limits and deferred ideas.
