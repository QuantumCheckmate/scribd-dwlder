# GUI clarity and help progress

[Development plan](GUI_HELP_PLAN.md) · [Localization review](LOCALIZATION_REVIEW.md) · [Release procedure](RELEASING.md)

Planning began on December 31, 2026 on `main` at `bb0cff49dd2fa95b93e5b81d3c89fd44d3c3ffff`. The reviewed release baseline is 1.5.0. The implementation is on `gui-clarity-help`.

## Implementation

Record the verified commit and supporting evidence after each step. Use the same ID as the plan and note any follow-up commit separately.

| Step | Deliverable | State | Verified commit |
| --- | --- | --- | --- |
| H01 | Baseline, plan and [control inventory](GUI_HELP_INVENTORY.md) | Verified locally | `d09844f` |
| H02 | Download scope and unavailable-action hints | Verified locally | `7e9a43c` |
| H03 | Queue cleanup, pause and recovery | Verified locally | 4c51652 |
| H04 | Activity masking, retention and history | Verified locally | 1791638 |
| H05 | PDF Actions and output wording | Verified locally | 0139ee9 |
| H06 | Prepare and verify 1.5.1 | Public and verified | `f8ec51e` |
| H07 | Offline Help window and navigation | Verified locally | 5372303 |
| H08 | Download, queue and PDF guides | Verified locally | b28ba9d |
| H09 | Control and shortcut reference | Verified locally | ebcf88b |
| H10 | F1 and modal dialog help | Verified locally | 8735a8c |
| H11 | Hover and keyboard tips | Verified locally | aa6a79a |
| H12 | Prepare and verify 1.6.0 | Public and verified | `70e6b3e` |
| H13 | Cross-language terminology | Verified locally | 0bb3ceb |
| H14 | CLI validation and dialog buttons | Verified locally | 81a0ca5 |
| H15 | Count agreement | Verified locally | `607f480` |
| H16 | Localized numbers and size units | Verified locally | `f8373aa` |
| H17 | Audit localized Help against control behavior | Verified locally | `3111a46` |
| H18 | Prepare and verify 1.6.1 | Public and verified | `7faa28b` |

## Public checkpoints

All three checkpoints are public. Publication was authorized on December 31,
2026. Dates in this record use UTC. The 1.6.1 tag includes all earlier checkpoint
changes and the Help typography, responsive layout and focus fixes. Published
tags and assets were preserved.

| Version | Release revision | Passing main workflows | Passing tag workflows |
| --- | --- | --- | --- |
| [1.5.1](https://github.com/QuantumCheckmate/scribd-dwlder/releases/tag/v1.5.1) | `f8ec51e6362c7c24cd516ac6ebf5c6cdceec069a` | [Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/53038156796) · [Windows](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/53038156800) | [Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/53039409336) · [Windows publication](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/53039409326) |
| [1.6.0](https://github.com/QuantumCheckmate/scribd-dwlder/releases/tag/v1.6.0) | `70e6b3e6a75677343b9e67ae30ca215fd6ad6f36` | [Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/53040019901) · [Windows](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/53040020072) | [Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/53045223113) · [Windows publication](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/53045223177) |
| [1.6.1](https://github.com/QuantumCheckmate/scribd-dwlder/releases/tag/v1.6.1) | `7faa28bbdb7c0888cf74a529783d92d6ec7fbc3c` | [Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/53045235155) · [Windows](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/53045235199) | [Tests](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/53046548969) · [Windows publication](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/53046549000) |

All releases are public and non-prerelease, with the Windows x64 ZIP and its
detached checksum. GitHub's Latest endpoint returned v1.6.1 after the older
checkpoint publications finished. Public download verification passed for all
three releases, including SHA-256, GitHub asset digests and sizes, ZIP CRC and
layout, BUILD-INFO version and exact revision, and the frozen CLI version.
Each extracted public bundle also passed the serial smoke test for offline CLI
validation, generated scan and browser PDF output, both GUI themes, clean
shutdown, settings migration, backup and disabled queue retention. The public
1.6.1 executable additionally contains the proportional font configuration,
12-point body, 15-point headings and extra wrapped-line spacing.

| Version | Published at UTC | Public Windows ZIP SHA-256 |
| --- | --- | --- |
| 1.5.1 | 2026-12-31 21:21:46 | `8f9b0886b8ea208f68994287c9d9334f712aa3db5efe410bd9b58bb6043ddae6` |
| 1.6.0 | 2026-12-31 22:07:38 | `4e5f5000c7e3d2c74aa3a6e9e0723286ec4d2d12d6a4f6bf5e252918a211ed8d` |
| 1.6.1 | 2026-12-31 22:19:01 | `7ef507005b03eabbe865e7b6e51227e148f530acd9e1a1fcbf7596b62e41e47e` |

### Final exact-source checks

- Windows Python 3.12.10 at the exact 1.6.1 release revision passed 792 tests
  and 185 subtests with Tk and Chromium required and no skips. Ruff, mypy for
  all six configured modules and both CLI version checks passed.
- The clean source distribution independently passed 792 tests and 185 subtests
  with Tk and Chromium required and no skips. Wheel installation, installed
  module locations and both installed CLI entry points passed.
- A fresh local Windows build from that revision passed archive validation for
  v1.6.1, plus the build-folder and extracted ZIP smoke tests. The separate
  public download was verified and smoke-tested as recorded above.
- Both main and tag Tests workflows passed all seven jobs for every checkpoint.
  The first 1.6.0 main Tests attempt timed out in the Linux Chromium rendering
  check. Retrying its failed job passed. No application change was needed for
  that timeout, and no public assets were replaced.
- Original 1.5.1 CI exposed translated Activity buttons outside the Linux window
  and reduced queue space. The final layout wraps Activity export actions and
  puts pending-only downloads in the common action row. At 96 DPI and 1000 by
  688, Romanian with DejaVu Sans shows five complete rows and French shows four.
  The fixture requires at least three rows in all tested sizes and scales and
  six in a tall 1000 by 1000 window at 96 DPI. Selection visibility, focus,
  button bounds, label widths and theme checks remain enforced.
- Help focus restoration failed in earlier Linux and macOS candidates. The final
  reader explicitly restores focus to its originating visible control, and the
  keyboard fixtures process native focus events before synthetic keys. Final
  main and tag runs passed on Windows, Linux and macOS.
- Limits remain for screen-reader output, independent native-speaker usability,
  separate visual typography review and manual Linux and macOS desktop checks.
  Frozen-package smoke checks cover the scenarios listed above. The earlier
  source-only queue and PDF journeys have not all been repeated end to end in
  the frozen app. No live document downloads were used. Windows binaries remain
  unsigned, as disclosed in the public release notes.

### Original candidate checks

These entries describe the preserved pre-publication candidates. The final
revisions and public verification above supersede their pending release status.

- Built all three Windows x64 packages with hash-pinned release dependencies. Ran `packaging/windows/validate_release.py` with each version tag and source revision to verify the archive and detached checksum. Ran `packaging/windows/smoke_test.py` in all three build folders and again against each extracted ZIP. All checks passed. The smoke test covered the frozen CLI, generated PDF output with offline Chromium, GUI startup and clean shutdown in both themes, settings migration, backup, and disabled queue retention.
- In both extracted 1.6.x builds, tested English, Romanian, French and German on Windows with isolated settings. F1 opened the localized Help reader. Keyboard navigation switched to another topic and Escape closed the reader and returned focus. Checked the rendered topic after navigation and verified that each GUI executable bundles all four Help modules and all four locale catalogs. The OCR check could not confirm the initial Romanian heading. The 1.6.1 source Tk fixtures rendered every topic in all four languages.
- Rehearsed upgrade and rollback with the saved 1.5.0 ZIP and the extracted 1.6.1 ZIP. Both opened and saved the disposable settings copy. The saved row, its PDF bytes, Romanian language, theme and next queue ID survived the round trip. An interrupted row was restored to Pending.
- For 1.6.1, Ruff and mypy passed. The extracted source distribution passed 792 tests and 185 subtests with Tk and Chromium required. The wheel installed in isolation and passed the package import and both installed CLI entry-point checks.
- On Windows with Python 3.12.10, ran `python -m pytest -q --tb=short` with `SCRIBD_REQUIRE_TK=1` and `SCRIBD_REQUIRED_BROWSER=1` from the archived checkpoint sources. The 1.5.1 restricted run encountered Edge process and profile-cleanup errors. The full unrestricted 1.5.1 rerun passed 753 tests and 149 subtests with no skips.
- The unrestricted 1.6.0 full run passed 757 tests and 149 subtests. One check failed when the queue lost keyboard focus during the 120 DPI display fixture. A restricted retry saw focus losses at 96 and 120 DPI, at different points in the fixture. The unrestricted focused rerun passed all three display checks and the offline Help check. The earlier full run still records one failure.
- Filtered downloads, cleanup and Undo, Activity masking, PDF review, Help while busy and modal F1 were exercised by source fixtures. Those workflows have not been repeated end to end inside the frozen packages. Screen-reader output and Linux and macOS desktop behavior remain unverified. Main workflow runs, tag workflow runs and public download verification were pending at that stage and are complete above.

## Help readability follow-up

The entries below record development-stage checks. Final exact-source and public
package verification is recorded under [Public checkpoints](#public-checkpoints).

- Release CI exposed Help focus restoration on Linux and macOS. Closing Help now
  explicitly focuses the originating visible control. Synthetic keyboard fixtures
  process native focus events before Escape and F1, including PDF review Help.
  Replacement main CI and a focused Windows rerun verify this follow-up.
- On `gui-clarity-help` from `1126cd0f992606e5d11ed3035d1ffea1804d162c`, the Help reader uses the platform's proportional UI font at 12 points, with 15-point bold headings and extra space between wrapped lines. The Help text and main window are unchanged.
- On Windows with Python 3.12.10, the focused offline Tk fixture passed. It checked the typography, topic navigation in English, Romanian, French and German, keyboard scrolling in a compact window in each language, theme switching and focus return.
- The restricted full suite with Tk and Chromium required reported 782 passing tests, 181 passing subtests, nine failures and three skips. An unrestricted rerun covering the affected Chromium, Windows Script Host, hard-link and junction cases passed 60 tests and four subtests with no skips.
- Ruff, both CLI version checks and `git diff --check` passed. Mypy was unavailable in the active Python environment. No distribution rebuild, separate visual review or macOS and Linux desktop checks were performed for this follow-up. Those original Windows candidates were unpublished and predated this change. The final public 1.6.1 build includes it.

- During release preparation, the full Windows suite with Tk and Chromium required
  passed 792 tests and 185 subtests. Ruff and mypy passed. The layout corrections
  identified by checkpoint CI receive a separate focused rerun after this suite.
- The final typography and layout rerun passed all seven selected Tk tests on
  Windows, covering every Help topic and locale, both themes and the existing
  96, 120 and 144 DPI layout scenarios.

## Evidence and decisions

- The [localization review](LOCALIZATION_REVIEW.md#verification-and-limits) contains the earlier catalog, CLI and Tk evidence. It predates these changes and does not verify the proposed help features.
- Record new test results with commit, command, OS and Python version. For fixture checks, record the locale, state, wording shown, expected behavior and observed result. Record unavailable platforms and assistive technology separately. Use synthetic inputs and omit personal links and paths.
- The plan revision replaces participant sessions and feedback collection with [terminology research](GUI_HELP_PLAN.md#terminology-research) and [workflow checks](GUI_HELP_PLAN.md#workflow-acceptance-checks). The first terminology decisions are supported by Adobe, PDF24 and Microsoft documentation. Use Unicode CLDR for plural and number formatting work. Record any additional sources and chosen wording per locale and key.
- No application change, test rerun or public release was performed during planning.
- H01 baseline on `gui-clarity-help` from `bb0cff49dd2fa95b93e5b81d3c89fd44d3c3ffff`. Python 3.12.10 on Windows passed 43 tests across localization, queue presentation and real Tk queue filtering. The three proposed release tags were absent locally. No remote release action was taken.
- H03 Windows Tk and localization checks passed after correcting the download control wrap at 144 DPI and updating two expected captions. The cleanup and staging fixtures checked file preservation and translated hints.
- H04 Windows Python 3.12 passed 94 tests across localization, Activity, autosave and real Tk widgets. Three display matrix checks were deferred to the checkpoint. The filtered log fixture verified both clipboard paths and saved text. The privacy fixture checked both the settings file and backup.
- H05 Windows Python 3.12 passed 111 catalog, Tk and PDF sequence tests. The confirmed review covered hidden pending rows, draft text, ranges, excluded rows, order and preserved originals. The unrestricted run included the hard-link destination conflict test.
- H06 both CLI entry points reported 1.5.1. All three DPI display matrix checks passed across the four languages and both themes. H07 passed four Tk checks, including translated header fit, modeless navigation, Escape and focus return.
- H08 passed 41 catalog and real Tk Help checks. Navigation and cross-links open the expected topics. The guides use the queue and generated PDF behavior verified in H02–H05.
- H09 groups controls by surface and uses live catalog labels in the reference. All 41 catalog and Help checks passed. The final audit will compare individual controls with their handlers.
- H10 passed the catalog, reference, keyboard, queue transfer and PDF checks. The PDF Actions fixture verified that F1 leaves the grab and focus in the review. The corrected fixture passed on rerun after using the review table as the keyboard target.
- H11 passed the real Tk Help fixture with simulated hover, keyboard focus, Escape and language-change cancellation.
- H13 uses the PDF terminology sources in the plan for merge and extraction controls. CLI help follows the local folder resolver and browser discovery, including Brave. The Windows catalog, CLI and presentation run passed 64 tests and 34 subtests.
- H14 passed 77 tests and 68 subtests for catalog parity, localized argparse output and GUI workflows. The hard-link case passed in H13 on an unrestricted run. A separate real Tk fixture confirmed that both text dialog buttons render in each language and that confirm and cancel preserve their return values.
- H15 uses count labels for Details, queue cleanup, font and image progress and CLI results. This avoids mechanical plurals and Romanian agreement problems. Catalog and Tk Details checks passed 69 tests, including counts at 0, 1, 2, 19, 20, 21 and 101.
- H16 uses decimal commas in Romanian, French and German. Percent signs in these languages and units in fixed-point displays use spacing that keeps the quantity together. Binary sizes use MiB, or Mio in French, with 1,048,576 bytes per unit. Fixed-point fields are formatted individually so paths, links and other interpolated values keep their original text. Windows Python 3.12.10 passed 204 tests and 70 subtests across catalogs, CLI, presentation, page ranges, Activity and real Tk layouts. The successful rerun was outside the sandbox for the hard-link fixture.
- H17 compared the grouped reference with the control inventory and handlers. The audit found missing conditional captions and explanations for Undo, queue import, batch menus, privacy retry and the text editors. In particular, queue export includes filtered-out rows, Escape in queue search clears both filters, and resetting the browser to automatic clears the override. The reference and F1 routes now document these behaviors. The term choices follow the localized PDF and desktop references in the plan.
- The focused fixtures rendered every Help topic in all four languages, scrolled the reader by keyboard, opened Help while busy without touching the draft, and checked that F1 kept the text editor's focus, grab and input. The full Windows Python 3.12.10 run with Tk and Chromium required passed 792 tests and 185 subtests. The existing fixtures cover the actual queue, PDF, privacy and recovery actions. Linux and macOS desktop behavior, screen-reader output and independent native-speaker usability were not verified.
