# Current handoff

## Public checkpoint publication in progress

The maintainer requested GitHub synchronization and public publication of the three GUI Help checkpoints on December 31, 2026, including the Help readability follow-up in the latest release. Work continues on `gui-clarity-help` from `1126cd0f992606e5d11ed3035d1ffea1804d162c`. The intended public versions are 1.5.1, 1.6.0 and 1.6.1. Existing published tags and assets and local candidate builds will be preserved.

GitHub was fetched successfully. The six readability files were the only initial edits. Release preparation also updates the Windows release notes, translated control layout and existing display coverage. The [active tracker](docs/GUI_HELP_PROGRESS.md) records the original main CI failures, corrected layout and the revised density checks for persistent guidance and wider fonts. The full Windows suite passed 792 tests and 185 subtests. All seven focused typography and display checks, Ruff and mypy passed. Corrected checkpoint CI, public tags, downloaded bundle checks and the fresh 1.6.1 package remain pending. Existing published tags and assets are preserved.

## Help readability follow-up

The 1.6.0 main package passed. Linux and macOS CI exposed focus restoration after
closing Help. The release follow-up explicitly restores focus and lets keyboard
fixtures process native focus events before synthetic keys. These changes require
an updated 1.6.1 build after the focused rerun.

The Help reader on `gui-clarity-help` now uses the app's platform font at 12 points, 15-point bold headings and extra space between wrapped lines. This follow-up is based on `1126cd0f992606e5d11ed3035d1ffea1804d162c`. It updates the Help window, the offline Tk fixture, the README and the Unreleased changelog without changing the translations.

The Windows Help fixture passed in all four languages and both themes. Tests affected by sandbox restrictions passed on an unrestricted rerun. See the [GUI Help tracker](docs/GUI_HELP_PROGRESS.md#help-readability-follow-up) for the test counts and limits. The changes are committed for 1.6.1. Earlier local Windows candidates predate this change and remain preserved. The new package must be verified against the final release revision.

## GUI clarity and Help implementation

H01–H18 are implemented on `gui-clarity-help` from `bb0cff49dd2fa95b93e5b81d3c89fd44d3c3ffff`. See the [plan](docs/GUI_HELP_PLAN.md), [control inventory](docs/GUI_HELP_INVENTORY.md) and [progress tracker](docs/GUI_HELP_PROGRESS.md) for the affected app, locale, Help, documentation and test changes. The three checkpoints are unpublished.

The 1.5.1 checkpoint (`be018a4`) clarifies queue, privacy, recovery and PDF actions. The 1.6.0 checkpoint (`fd49d34`) adds offline Help, F1 and contextual tips. The 1.6.1 checkpoint (`da5996d`) improves terminology, number formatting and Help coverage. All three Windows x64 ZIPs were validated and smoke-tested. Both extracted 1.6.x GUIs passed the keyboard Help check in all four locales. The 1.5.0 to 1.6.1 upgrade and rollback passed on isolated settings.

The Windows Python 3.12.10 suite and the extracted 1.6.1 source distribution each passed 792 tests and 185 subtests with Tk and Chromium required. Ruff, mypy and the installed wheel checks passed. The tracker distinguishes source fixtures from frozen package checks and records the remaining accessibility and platform gaps.

Publication remains pending. When a checkpoint is reviewed on main, record the passing Tests and Windows package workflows for that exact commit. The [release guide](docs/RELEASING.md#publish-an-approved-tag) requires maintainer approval for the version and commit before tagging. Preserve the published 1.5.0 tag and assets and all local candidate builds.

## Baseline documentation refresh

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

## Localization review complete

The [localization review](docs/LOCALIZATION_REVIEW.md) is on `main`, based on `bb0cff49dd2fa95b93e5b81d3c89fd44d3c3ffff`. It audits all four catalogs, GUI workflows, CLI and launcher messages. The audit changed the report and this handoff. No code, version, tag or published assets changed.

The focused offline run passed 132 tests and 32 subtests. A hard-link setup and two Windows Script Host subtests failed in the sandbox. The two affected tests passed on the unrestricted rerun, with four passing subtests. A separate non-GUI run passed 71 tests and 36 subtests. Verified CLI help and representative parser errors in every language. The report records the limits of the Tk, startup and editorial checks. No live downloads, browser integration or native-speaker sessions were performed.

The review recommends starting with queue scope, cleanup, privacy and PDF review. It also covers terminology, the mixed-language CLI error, dialog labels and numeric formatting. The report contains examples and acceptance checks.

## GUI clarity and help plan drafted

Planning is on `main` at `bb0cff49dd2fa95b93e5b81d3c89fd44d3c3ffff`. The localization report and its handoff changes were preserved. The plan proposes 1.5.1 for clearer controls, 1.6.0 for bundled Help and 1.6.1 for localization and final verification. Versions are provisional. No application code, catalog, test, tag or published asset changed.

The plan and tracker now use terminology research, editorial checks and offline fixtures without requiring reader recruitment or feedback collection. Candidate verification can proceed independently of public publication under the existing release procedure. Checked source references, repository paths, anchors, tracker step IDs and whitespace. Application tests and release workflows remain pending for implementation.
