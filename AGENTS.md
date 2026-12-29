# Working on this repository

- Follow [CONTRIBUTING.md](CONTRIBUTING.md) for development and tests. Follow [docs/RELEASING.md](docs/RELEASING.md) for release verification and publication.
- Start by reading [HANDOFF.md](HANDOFF.md), checking the branch and working tree, and opening the linked plan and progress record. Preserve changes from the user or other agents.
- Keep HANDOFF.md current when picking up a task, changing direction, committing, or discovering a blocker. Include the task, plan and tracker paths, branch and revision, in-progress files, verified tests, release status, and the next concrete step. Record durable evidence in the progress tracker.
- Count turns and tool calls for each main and delegated session. Before either count reaches 95, refresh the handoff and compact the context if the runtime supports it. Otherwise continue in a fresh delegated session when available, using the handoff as the starting point. Continue authorized work without asking the user to reissue it.
- Assign each editing agent its own files and scoped handoff note. The coordinating agent updates HANDOFF.md and the tracker. Keep Tk GUI suites serial. Review delegated changes before staging them.
