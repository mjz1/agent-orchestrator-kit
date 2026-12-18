# Agent orchestrator kit

Run several coding agents on your GitHub repositories at once from one manager session (the
*orchestrator*) that coordinates their work and keeps every outward action behind your approval.

- **One conversation for parallel work.** Assign several issues or PRs across one or more
  repositories without juggling terminal tabs or losing track of which agent is waiting on you.
- **Control over every outward action.** Nothing is pushed, posted to GitHub, merged, or deleted
  without your go-ahead — pushes and posts can be pre-approved when you assign a task; merges and
  deletions are always asked for.
- **Fresh review before code leaves your machine.** A separate, read-only agent checks every diff
  before it is pushed — using a second coding-agent tool (such as Claude Code, `agy`, or Copilot)
  if you have one installed.
- **Work survives restarts and account limits.** Task state and handoff notes stay on disk, so you
  can restart or switch accounts without losing what is in flight.

## What gets installed

- **The kit** (outside your repository, default `~/agent-orchestrator-kit`): scripts and rule
  templates, kept separate so you can update with `git pull`.
- **Private state and handoffs** (default `.orchestrator/` in your repository): your settings
  (`LOCAL.md`) and task board (`BOARD.md`) in `.orchestrator/state/` (a local-only git repository,
  never pushed), and handoff notes in `.orchestrator/handoffs/`.
- **The `/orchestrator` command** (skill files in `.claude/skills/orchestrator/` and
  `.agents/skills/orchestrator/`): starts or resumes the orchestrator in Claude Code or Antigravity
  (`agy`).
- **Setup never touches** your repository's tracked files, branches, `.gitignore`, or GitHub
  settings. Everything setup writes inside your checkout is hidden via `.git/info/exclude` so
  `git status` stays clean. Once running, workers create their own branches and git worktrees and
  push only with your go-ahead.

## Install

Requires Linux, `git` (with global `user.name` and `user.email`), Python 3.7+, signed-in `gh`, and
Claude Code (or `agy` inside Herdr, a terminal multiplexer); see [Requirements](#requirements). Open
Claude Code or `agy` inside your repository and paste:

```text
Install the agent orchestrator kit (https://github.com/mjz1/agent-orchestrator-kit.git) for this repository. Clone it outside this repo (default ~/agent-orchestrator-kit) if it is not already there, read its SETUP.md, and walk me through the guided install and configuration.
```

Your agent checks what is installed, walks you through each choice (your name, repositories, agent
tools, reviews, and accounts), runs `setup.sh`, and stops with the terminal command to start your
orchestrator.

Prefer manual setup or want the full reference? Follow [SETUP.md](SETUP.md), or read on below:
[How it works](#how-it-works), [When it is worth it](#when-it-is-worth-it),
[Optional features](#optional-features), [Files](#files), and [Requirements](#requirements).

## How it works

- **You talk to one session.** The orchestrator (Claude Code by default, or Antigravity `agy`)
  writes a brief, starts each worker (`board.py launch` — Claude Code background sessions, plus
  optional `agy` and GitHub Copilot `copilot` workers in Herdr panes, each in its own git
  worktree), and hears back through tagged reports (`DECISION` when you must answer, `BLOCKED`,
  `UPDATE`, `DONE`) and a background watcher (`board.py wait-notice`).
- **The board is the state.** `BOARD.md`, in `.orchestrator/state/`, holds every worker in flight,
  every open decision and everything to check later. Only `board.py` edits it, and every edit is a
  commit, so a fresh orchestrator picks up where the last one stopped.
- **Work is tied to GitHub.** Workers are named after their issue (`orc-12`), open PRs from their
  own branches, and draft PR text that `check_post.py` holds to a short, plain form. An optional
  `## Repos` table in `LOCAL.md` lets one board track several repositories (`alpha#45`).
- **Pre-push review plumbing.** Reviews run via `bin/review` (`--vendor claude|agy|copilot`) from a
  clean folder outside git, logging per-run usage to `<state>/review-usage.jsonl` (`RULES.md`,
  Pre-push reviews).
- **Handoffs, account switching, and usage tracking.** Workers write handoffs before going idle and
  append reports to an inbox file. With multiple Claude accounts, `orc switch` moves the setup
  cleanly when one account runs out of usage, and `usage.py` populates an optional multi-vendor
  usage footer in `board_view.py`.
- **Updating and adding repositories.** Clone this repository once (`git clone`, not a copied
  template; fork on GitHub if you maintain your own kit changes). To update later, or after adding
  repositories to `LOCAL.md`'s `## Repos` table, run `git -C <kit> pull` and rerun `<kit>/setup.sh
  --state <state folder>` from any folder: it refreshes the `/orchestrator` start skills and
  `.git/info/exclude` entries across every listed checkout while leaving `LOCAL.md`, `BOARD.md`,
  and your handoffs untouched.

## When it is worth it

It pays off when you run three or more agent sessions across issues or repositories over days, and
lose track of which one waits on you. For a single task in a single session it is overhead: run
your agent CLI directly.

## Optional features

- **Moving brief rules out of `LOCAL.md`.** `board.py
  brief` reads `{owner_rules}` from `BRIEF_RULES.md` in the state folder when that file exists,
  else from `LOCAL.md`'s `- Briefs also carry` bullets. Keeping worker rules in `BRIEF_RULES.md`
  leaves them out of the orchestrator's start context (`board.py check` warns if leftover
  `- Briefs also carry` bullets remain in `LOCAL.md` beside `BRIEF_RULES.md`, and `- strict MCP
  config: on` drops Claude MCP startup overhead). With a `## Repos` table, rules under a
  `## Default repo only` heading in `BRIEF_RULES.md` apply only to the default repository and are
  omitted for rows in other repositories.
- **Several repositories and a separate orchestrator folder.** Add a `## Repos` table (default
  repository first) and optional `- GitHub organization: <org>` to `LOCAL.md` to reference issues
  and PRs across repositories (`<repo>#N`), and pass `setup.sh --orchestrator-dir <folder>` (setting
  `- Orchestrator folder:`) when the orchestrator starts in a parent folder above several checkouts.
- **Orchestrator in `agy`.** Run `board.py start --agent agy` (or `orc start --agent agy`, or set
  `- Orchestrator vendor: agy`) to take the orchestrator's seat in `agy` (`--mode accept-edits` by
  default; `.agents/skills/orchestrator/SKILL.md`). Exit one seat before starting the other;
  `board.py here --notify` writes `agy:<conversation_id>` to `ADDRESS` and notifies live workers.
- **Account usage footer (`usage.py`).** `board_view.py` renders a persistent footer of `5h`, `wk`
  and optional `mo` (Copilot monthly credits) % used and reset countdowns (`LOW` at `>= 85%`, plus
  `no data` and stale ages) whenever `usage.json` or `usage-accounts.json` sits beside `BOARD.md`.
  Register accounts with `python3 <kit>/usage.py install --state <state> --config-dir <dir> --name
  <label> --vendor claude|agy|copilot` (`status`, `poll` and `undo` manage them). Claude and `agy`
  wrap `statusLine` passively; Copilot leaves `~/.copilot/settings.json` untouched and reads
  `session-state/*/events.jsonl` passively by event timestamp; interactive `board_view.py` refreshes
  stale (`>= 30m` or `no data`) Claude (`/usage`) and Copilot (`account.getQuota`) accounts in the
  background at zero token/credit cost (`--no-poll` or `"poll": false` disables polling).
- **Out of usage: switch the Claude account.** When a Claude account runs out of usage, run from a
  plain terminal on `LOCAL.md`'s node: `orc status`, `orc switch NAME --dry-run`, `orc switch NAME`,
  `/exit` the old Claude orchestrator, and `orc start` (`COMMANDS.md`, Switch the account).

## Files

| File | What it is | Read by |
|---|---|---|
| [SETUP.md](SETUP.md) | guided agent install, step-by-step setup, every `LOCAL.md` setting, what is left to you, what is not included | you or your agent, once |
| [CHARTER.md](CHARTER.md) | the orchestrator's rules: roles, approvals, the board, the sweep, clean-up | the orchestrator, at every start |
| [RULES.md](RULES.md) | the rules every worker follows, including the `bin/review` pre-push recipe | every worker, first |
| [BRIEF_TEMPLATE.md](BRIEF_TEMPLATE.md) | the brief each worker starts from | the orchestrator |
| [COMMANDS.md](COMMANDS.md) | the commands, in their tested form (read on demand by section) | the orchestrator |
| [TESTED.md](TESTED.md) | what testing showed about Claude Code, Herdr, `agy` and `copilot` | whoever changes a command |
| [HANDOFFS.md](HANDOFFS.md) | how sessions leave notes for the next one | workers, the orchestrator |
| [REVIEW.md](REVIEW.md) | default review instructions and `Verdict:` format for `bin/review` | review runs |
| `AGY_WORKER.md`, `COPILOT_WORKER.md` | rules staged as `WORKER.md` for `agy` and `copilot` workers | `agy` and `copilot` workers |
| `board.py` | edits and commits the board, writes briefs, starts/wakes/messages/stops/retires workers, runs the sweep and `wait-notice` watcher | the orchestrator |
| `board_view.py` | live 16-colour terminal board viewer (`PROMPTS OPEN`, `MESSAGES` via `herdr_workers.read_sends` for pending / `queued (unread)` / unacked failed sends, clickable section folding, click any row for detail + URLs, multi-repo links, `copilot` filter, `usage.json` footer) | you |
| `vendors.py`, `herdr_workers.py`, `agy.py`, `copilot.py` | model-cell vendor parser, shared Herdr-pane worker plumbing, and `agy`/`copilot` adapters | `board.py` |
| `bin/kit-mailbox-hook`, `mailbox_hook.py` | hook-backed mid-turn mailbox (`orch/` + `acks/` and peer channel; `agy`, `copilot`, and Claude via `<runtime_state>/claude-hooks/<name>.json`) | workers |
| `usage.py`, `bin/usage-status` | passive `statusLine`/`events.jsonl` usage writers, zero-spend `poll`, `install`, `undo` and `status` | `statusLine`, `board_view.py`, you |
| `check_post.py` | checks a PR body, issue or comment before it is posted | workers, the orchestrator |
| `setup.sh`, `BOARD.template.md`, `skill/SKILL.template.md`, `skill/SKILL.agy.template.md` | creates the state folder, `LOCAL.md`, the board and the Claude/`agy` `/orchestrator` skills | you, once |
| `bin/review` | one-shot read-only reviewer (`--vendor claude\|agy\|copilot`) from a folder outside git, with `<state>/review-usage.jsonl` logging | workers |
| `bin/orc` | account switching and orchestrator startup from any folder | you |
| `bin/agy-report`, `bin/agy-status`, `bin/agy-here`, `bin/copilot-guard` | staged worker report/peer-message script, `agy` status writer, folder-trust helper, and Copilot `preToolUse` guard | workers, `board.py` |
| `skill/add-vendor/SKILL.md` | developer guide for integrating a new agent CLI vendor into the kit | kit workers |
| `tests/` | offline unit tests (`python3 -m unittest discover tests`, including `tests/test_mailbox.py`; no network or live CLIs) | you, after a change |

Personal settings and rules go in your `LOCAL.md` or `BRIEF_RULES.md`, never in the kit, so the
kit stays shareable.

## Requirements

Linux, git 2.31+ (with global `user.name` and `user.email`), Python 3.7+ (or 3.6 under a UTF-8
locale), the GitHub CLI (`gh`) signed in, and either Claude Code with background sessions
(`claude --bg`, `claude agents`) and Remote Control (default; tested with Claude Code 2.1.325 to
2.1.351) or Antigravity CLI (`agy` 1.5.24 to 1.5.32) inside Herdr 0.9.5+ (a terminal multiplexer).
Adding Herdr 0.9.5+ (required for `agy` and `copilot` workers, optional for Claude), `agy`, or
GitHub Copilot CLI (`copilot` 1.0.127 to 1.0.128) alongside Claude Code enables multi-vendor
workers and cross-vendor reviews.

## Licence

MIT: see `LICENSE`.
