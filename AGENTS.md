# Working on this repository

## Start and hand off work

- Read [HANDOFF.md](HANDOFF.md), run `git status --short --branch` and `git rev-parse HEAD`, and inspect the relevant diff. Preserve other people's edits. Open the active plan and tracker when one exists. Files under `docs/archive/` describe completed work.
- Keep the handoff current when picking up work, changing direction, committing, encountering a blocker or finishing. Record the task, branch, base revision, affected files, checks and skips, release status and next step. Link any active plan and record durable evidence in its tracker. Keep machine-specific logs and private paths out of tracked docs.
- Give each editing agent separate files and ask for a short handoff with changes, checks and remaining risks. The coordinator maintains the shared handoff and tracker, reviews the combined diff and runs Tk suites serially.

## Make changes

- Follow [CONTRIBUTING.md](CONTRIBUTING.md) and the ownership rules in [ARCHITECTURE.md](ARCHITECTURE.md). Preserve Python 3.10 compatibility, lazy imports, public API signatures and CLI defaults unless the task explicitly changes them.
- Keep Tk operations and widget teardown on the Tk thread. Route worker results through the appropriate run or operation ID. Keep native PDF operations on the shared PDF worker. Preserve cancellation, source protection and atomic publication.
- Use stable queue IDs and canonical queue order for worker input. Check the scope of selected and queue-wide actions with filters active. Keep imported rows out of automatic starts. Test settings migration, conflict handling and privacy on isolated copies.
- Treat remote content and imported files as untrusted. Preserve redirect checks, HTML and CSS sanitization, offline rendering and resource limits. Keep personal links, browser profiles and downloaded documents out of commits.
- Update all four locale catalogs together for new UI text. Keep placeholders consistent. Document user-visible behavior in [README.md](README.md), ownership changes in the architecture guide and release-relevant fixes under [Unreleased](CHANGELOG.md#unreleased).

## Verify and deliver

- Use the [test map](CONTRIBUTING.md#test-map) for focused checks, add regression coverage for fixes and follow the [contributor checks](CONTRIBUTING.md#checks) before committing. Use temporary settings, generated PDFs and offline fixtures. Report which checks ran and which required a display, browser or other unavailable dependency.
- Review the final diff and run `git diff --check`. For documentation, verify commands, paths, heading links and any instructions shipped in the Windows ZIP. Stage only intended files and run `git diff --cached --check` before committing.
- Treat ignored files as potentially valuable. Before cleanup, check for worktrees, user data, unique builds and recovery archives. Verify replacements before removing duplicates and keep cleanup within the approved paths.
- Follow [the release guide](docs/RELEASING.md) for publication. Confirm the exact version and commit with the maintainer before tagging. Preserve published tags and assets.
