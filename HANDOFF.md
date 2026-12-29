# Current handoff

- Task: complete the [GUI plan](docs/GUI_PLAN.md) in commit order and record tests, GitHub sync, and checkpoints in [GUI progress](docs/GUI_PROGRESS.md). Follow [CONTRIBUTING.md](CONTRIBUTING.md) and [the release guide](docs/RELEASING.md).
- Branch: gui-improvements. D03 at b752282b1534922fa6bde100ac260dac03e1558d is on GitHub. Windows source and extracted suites each passed 479 tests and 149 subtests with real Tk and Chromium. Ruff, mypy, wheel and installed CLI passed. Check the hosted D03 run. D04 priority and naming are integrated and passed 67 focused tests.
- Public releases: 1.4.0 and 1.4.1 are published. 1.4.1 is based on 1273f294149d7fc23e92c31f94ebce19f56078f6. Prepare a verified 1.5.0 checkpoint after D09. Follow the release guide's approval requirement before public tagging.
- Delegation: D04 priority and name dialog, D05 staging model, D06 transfer format and review dialog, D07 PDF sequence and setup dialog, and D08 benchmark. Keep later changes out of the D03 commit. Scoped agent notes and localization patches belong under build. Do not start multiple Tk suites concurrently.
- Next: run D04 contributor checks against its own snapshot, then push. Continue D05–D09, then E01–E02. Preserve release archives, PDF files and settings during closeout.
