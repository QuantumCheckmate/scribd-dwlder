# Current handoff

## Public GUI Help checkpoints completed

The maintainer authorized GitHub synchronization and public releases 1.5.1,
1.6.0 and 1.6.1, then explicitly requested completion of 1.6.1. All three are
public and verified. GitHub identifies [v1.6.1](https://github.com/QuantumCheckmate/scribd-dwlder/releases/tag/v1.6.1)
as Latest. It was published on December 31, 2026 at 22:19:01 UTC from
`7faa28bbdb7c0888cf74a529783d92d6ec7fbc3c`.
Publication completed on January 1, 2027 in the local timezone.

Work resumed on `gui-clarity-help` at that revision with a clean tree. Earlier
implementation began from `bb0cff49dd2fa95b93e5b81d3c89fd44d3c3ffff`, and the
readability follow-up began from `1126cd0f992606e5d11ed3035d1ffea1804d162c`.
The published tag includes the full checkpoint history and all application fixes.
This closeout changes only this handoff and the progress tracker. No application
code or public asset changed after tagging.

The [progress tracker](docs/GUI_HELP_PROGRESS.md#public-checkpoints) records each
exact release revision, passing main and tag workflows, publication time, public
Windows SHA-256, downloaded bundle checks and remaining limits. The
[development plan](docs/GUI_HELP_PLAN.md) steps H01–H18 are complete. The
[control inventory](docs/GUI_HELP_INVENTORY.md) and
[localization review](docs/LOCALIZATION_REVIEW.md) retain the design evidence.

## Delivered behavior

- Version 1.5.1 clarifies download scope, queue cleanup, recovery, Activity
  masking, privacy and PDF actions. Translated Activity controls wrap within
  narrow windows. Queue import and PDF Actions cleanup stays on the Tk thread.
- Version 1.6.0 adds offline Help in all four languages, contextual F1, review
  dialog explanations and tips on hover or keyboard focus. Closing Help returns
  focus to its originating visible control.
- Version 1.6.1 aligns terminology and number formatting, translates CLI numeric
  errors and editor buttons, expands Help coverage and improves keyboard access.
  The Help reader uses the platform proportional font with 12-point body text,
  15-point bold headings and extra space between wrapped lines.

## Verification and limits

- Both main and tag Tests workflows passed all seven jobs for every checkpoint.
  The corresponding Windows package and publication workflows passed too.
- Exact-source Windows Python 3.12.10 tests passed 792 tests and 185 subtests
  with Tk and Chromium required and no skips. The extracted source distribution
  independently passed the same counts. Ruff, mypy, both CLI entry points,
  wheel installation and installed module checks passed.
- The fresh local 1.6.1 Windows build passed archive validation and smoke tests
  before and after ZIP extraction. All three separately downloaded public
  bundles passed checksum, GitHub digest, CRC, layout, version and source-revision
  verification, plus serial frozen GUI, CLI, offline PDF and settings smoke tests.
  The public 1.6.1 executable contains the new Help typography.
- The initial 1.6.0 Linux Chromium timeout passed on a failed-job retry.
  Earlier layout and Help focus failures were corrected before the final tags.
- Windows binaries remain unsigned. Screen-reader output, independent
  native-speaker usability, separate visual typography review and manual Linux
  and macOS desktop verification remain unverified. Some queue and PDF journeys
  have source-fixture coverage without complete frozen-app repetition. No live
  document downloads were used for these checks.

## Preservation and next step

Published tags and assets remain unchanged. Existing ignored build candidates,
source clones, recovery archives, user data and the registered 1.5.0 worktree
were preserved. Inspect them before any future cleanup. Keep machine-specific
logs and personal paths out of tracked documentation.

No publication work or maintainer decision remains pending. Continue future work
from synchronized main and follow the [release guide](docs/RELEASING.md) for new
versions. Earlier GUI work is recorded under [docs/archive/1.5.0](docs/archive/1.5.0/GUI_PROGRESS.md).
