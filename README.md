# Agent orchestrator kit

Run several coding agents on your GitHub repositories at once from one manager session (the
*orchestrator*) that tracks their work and asks before anything leaves your machine.

- **One place for parallel work.** Assign several issues or PRs across one or more repositories
  instead of juggling terminal tabs.
- **Approval on every outward action.** Nothing is pushed, commented, merged, or deleted without
  your go-ahead (pushes and posts can be pre-approved per task; merges and deletions always ask).
- **Fresh review before every push.** A separate, read-only agent reviews every diff before it
  reaches GitHub, across tools if you have more than one installed.
- **Survives restarts and account limits.** Task board and handoff notes live on disk, so a fresh
  session picks up where the last one stopped.

## Install

Requires Linux, `git` 2.31+ (with global `user.name` and `user.email`), Python 3.7+, signed-in
`gh`, and Claude Code (or the Antigravity CLI `agy` inside Herdr, a terminal multiplexer).

Open Claude Code or `agy` in your repository and paste:

```text
Install the agent orchestrator kit for this repository:
https://github.com/mjz1/agent-orchestrator-kit.git
Clone it outside this repo (default ~/agent-orchestrator-kit)
if it is not already there, read its SETUP.md, and walk me
through the guided install and configuration.
```

Your agent clones the kit outside the repo, checks prerequisites, walks you through the settings,
runs `setup.sh`, and stops with the command to start your orchestrator. `setup.sh` adds
`.orchestrator/` (a local-only `state/` git repo and `handoffs/`) and `/orchestrator` skills, all
hidden via `.git/info/exclude`; it never touches your repository's tracked files, branches,
`.gitignore`, or GitHub settings (workers later create their own branches and worktrees).

## Docs

- [SETUP.md](SETUP.md) — manual setup, guided install steps, and every `LOCAL.md` setting
- [REFERENCE.md](REFERENCE.md) — how it works, optional features, file map, and requirements

MIT licence — see [LICENSE](LICENSE).
