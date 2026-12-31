# Current handoff

## Help focus portability follow-up

The first 1.6.0 main package passed, while Linux and macOS fixtures exposed Help
focus restoration after close. Closing Help now explicitly restores focus to its
originating visible control. Keyboard fixtures process pending native focus
events before sending synthetic Escape and F1, including PDF review F1. The
focused Windows rerun and replacement main CI are pending. Existing public tags
remain unchanged.

## Public 1.6.0 release preparation

This checkpoint combines the offline Help implementation at `fd49d34ec1012002a2635c3ed382f8b5486793c4` with the corrected 1.5.1 release at `abb5e61e84b971e0ca64f35cd797e467b432e0fa`. The merge retains both Help coverage and the expanded layout checks. Release documentation now records the intended publication date. Prior Windows builds and upgrade checks are in the [tracker](docs/GUI_HELP_PROGRESS.md). The exact main Tests and Windows package runs remain pending before tagging.

## Public 1.5.1 release preparation

The maintainer authorized public checkpoint publication on December 31, 2026. This release follows the original 1.5.1 checkpoint at `be018a4122aa278ad13fd5606d4a51d6ec0033b8`. The first main Windows package workflow passed, but Linux CI found overflowing translated Activity actions and insufficient queue space. Download controls now share a wrapping row, Activity export actions wrap or move below the header, and the existing display regressions include the pending-only and partially masked copy controls. Release documentation is updated. See the [active tracker](docs/GUI_HELP_PROGRESS.md) for publication evidence. Full prior Windows candidate checks passed. All six corrected Windows display checks, Ruff and mypy passed. Exact main CI remains pending before tagging. Existing published tags and assets are preserved.

## Current state

The corrected Linux job passed the control bounds checks. With persistent scope
and file-preservation hints, Romanian shows five complete rows and French shows
four at 96 DPI and 1000 by 688. The fixture requires three complete rows in every
tested size and scale and six in a tall 1000 by 1000 window at 96 DPI. Selection
visibility, focus, button bounds and label widths remain enforced.

This documentation refresh on `main` is based on `ded6c232c597577def6f8ea182825512a5a2b69d`. No application code, version, published assets or historical records changed.

- Project documentation includes [agent guidance](AGENTS.md), the [user guide](README.md), [architecture](ARCHITECTURE.md), [contributor checks](CONTRIBUTING.md), the [changelog](CHANGELOG.md), this handoff and the [release guide](docs/RELEASING.md).
- The Windows [quick start](packaging/windows/README-Windows.txt), [release notes](packaging/windows/RELEASE_NOTES.md) and [notice index](packaging/windows/THIRD_PARTY_NOTICES.md) were updated in source.

## Releases and completed work

- Versions 1.4.0, 1.4.1 and 1.5.0 are public. The planned 1.3.2 checkpoint was folded into 1.4.0. The [1.5.0 release](https://github.com/QuantumCheckmate/scribd-dwlder/releases/tag/v1.5.0) was published on December 30, 2026 from `857f4cf442f58392aa8e9fda53dab3a96a00b654`.
- Two later fixes on `main` keep dialog cleanup on the Tk thread. They cover queue import widgets (`8b74ec4`) and PDF Actions callbacks and controls (`4e9cc75`). Both are [unreleased](CHANGELOG.md#unreleased). Preserve the published tag and assets.
- The [GUI plan](docs/archive/1.5.0/GUI_PLAN.md) is complete. The [archived tracker](docs/archive/1.5.0/GUI_PROGRESS.md) records the commits, benchmarks and workflow results. See [GUI acceptance](docs/archive/1.5.0/GUI_ACCEPTANCE.md) for manual verification limits and deferred ideas. The temporary GUI and release branches have been retired.
- Local build cleanup is complete. Recovery archives, release checkouts, settings and user files were preserved. The local cleanup report remains outside version control. Inspect ignored folders and registered worktrees before any future cleanup.

## Verification

- The last recorded GUI closeout checks on `a0e19c3454350e8df1e5c56bf44da7777d430ae9` passed all seven [main Tests jobs](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52840413999) and the [Windows package workflow](https://github.com/QuantumCheckmate/scribd-dwlder/actions/runs/52840414028).
- For this documentation pass, the offline Windows suite passed 753 tests and 149 subtests with Tk and Chromium required and no skips. The initial restricted run encountered Windows permissions errors. Ruff and both CLI version checks passed.
- Checked Markdown links and headings, PowerShell syntax, test module coverage in the contributor guide, Windows document packaging and the saved 1.5.0 archives. No new release was published.
- In a disposable copy, mypy 1.18.2 passed on all six configured modules. The extracted source distribution passed 753 tests and 149 subtests with Tk and Chromium required. Wheel installation, module locations and both installed CLI entry points passed.

## Next step

The [GUI clarity and help plan](docs/GUI_HELP_PLAN.md) is in implementation on `gui-clarity-help` from `bb0cff49dd2fa95b93e5b81d3c89fd44d3c3ffff`. See the [control inventory](docs/GUI_HELP_INVENTORY.md) and [progress tracker](docs/GUI_HELP_PROGRESS.md). H01 passed 43 focused checks. H02 passed 39 localization and queue filter checks. H03 covers recovery, cleanup, pause and staging. Continue with Activity and privacy in H04. No public release is authorized or published.

The 1.5.1 and 1.6.0 source checkpoints are prepared. H07–H11 added modeless Help, translated guides, the control reference, contextual F1 and short tips. The Tk Help fixture passed. Continue with terminology and localization in H13. Main CI, extracted Windows bundle checks and publication remain pending.

## Localization review complete

The [localization review](docs/LOCALIZATION_REVIEW.md) is on `main`, based on `bb0cff49dd2fa95b93e5b81d3c89fd44d3c3ffff`. It audits all four catalogs, GUI workflows, CLI and launcher messages. The audit changed the report and this handoff. No code, version, tag or published assets changed.

The focused offline run passed 132 tests and 32 subtests. A hard-link setup and two Windows Script Host subtests failed in the sandbox. The two affected tests passed on the unrestricted rerun, with four passing subtests. A separate non-GUI run passed 71 tests and 36 subtests. Verified CLI help and representative parser errors in every language. The report records the limits of the Tk, startup and editorial checks. No live downloads, browser integration or native-speaker sessions were performed.

The review recommends starting with queue scope, cleanup, privacy and PDF review. It also covers terminology, the mixed-language CLI error, dialog labels and numeric formatting. The report contains examples and acceptance checks.

## GUI clarity and help plan drafted

Planning is on `main` at `bb0cff49dd2fa95b93e5b81d3c89fd44d3c3ffff`. The localization report and its handoff changes were preserved. The plan proposes 1.5.1 for clearer controls, 1.6.0 for bundled Help and 1.6.1 for localization and final verification. Versions are provisional. No application code, catalog, test, tag or published asset changed.

The plan and tracker now use terminology research, editorial checks and offline fixtures without requiring reader recruitment or feedback collection. Candidate verification can proceed independently of public publication under the existing release procedure. Checked source references, repository paths, anchors, tracker step IDs and whitespace. Application tests and release workflows remain pending for implementation.
