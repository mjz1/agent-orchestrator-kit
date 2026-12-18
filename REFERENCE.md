# Reference

Detailed architecture, optional features, file map, and version requirements for the agent
orchestrator kit. For a quick overview and install prompt, see [README.md](README.md); for
step-by-step setup and every `LOCAL.md` setting, see [SETUP.md](SETUP.md).

## How it works

- **One manager, isolated workers.** The orchestrator (Claude Code by default, or Antigravity
  `agy`) writes each brief, starts workers (`board.py launch` — Claude Code background sessions,
  plus optional `agy` and GitHub Copilot `copilot` workers in Herdr panes, each in its own git
  worktree), and hears back via tagged reports (`DECISION`, `BLOCKED`, `UPDATE`, `DONE`) and a
  background watcher (`board.py wait-notice`).
- **Git-backed board state.** `BOARD.md`, inside `.orchestrator/state/` (a local-only git repo,
  never pushed), holds every active worker, open decision, and watched item. Only `board.py` edits
  it, committing every change so a fresh orchestrator picks up where the last one stopped. Workers
  write handoff notes in their worktree before going idle (the orchestrator places them in
  `.orchestrator/handoffs/`) and append reports to an inbox file.
- **Tied to GitHub.** Workers are named after their issue (`orc-12`), open PRs from their own
  branches, and draft PR text that `check_post.py` holds to a short, plain form.
- **Pre-push reviews.** Fresh, read-only reviews run through `bin/review`
  (`--vendor claude|agy|copilot`) from a clean folder outside git before each push, logging
  per-run usage to `<state>/review-usage.jsonl` (`RULES.md`, Pre-push reviews).
- **Updating and adding repositories.** Clone this kit once (`git clone`, not a copied template;
  fork on GitHub if you maintain your own changes). To update later, or after editing `LOCAL.md`'s
  `## Repos` table, run `git -C <kit> pull` and rerun `<kit>/setup.sh --state <state folder>` from
  any folder: it refreshes the `/orchestrator` skills and `.git/info/exclude` entries across every
  listed checkout while leaving `LOCAL.md`, `BOARD.md`, and handoffs untouched.

## When it is worth it

It pays off when you run three or more agent sessions across issues or repositories over days and
lose track of which one is waiting on you. For a single task in a single session it is overhead:
run your agent CLI directly.

## Optional features

- **Moving brief rules out of `LOCAL.md`.** `board.py brief` reads `{owner_rules}` from
  `BRIEF_RULES.md` in the state folder when present, else from `LOCAL.md`'s `- Briefs also carry`
  bullets. Keeping worker rules in `BRIEF_RULES.md` leaves them out of the orchestrator's start
  context (`board.py check` warns if leftover `- Briefs also carry` bullets remain in `LOCAL.md`
  beside `BRIEF_RULES.md`, and `- strict MCP config: on` drops Claude MCP startup overhead). With a
  `## Repos` table, rules under a `## Default repo only` heading in `BRIEF_RULES.md` apply only to
  the default repository and are omitted for rows in other repositories.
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
| [README.md](README.md) | quick overview and one-prompt install | you, first |
| [SETUP.md](SETUP.md) | guided agent install, step-by-step setup, every `LOCAL.md` setting, what is left to you, what is not included | you or your agent, once |
| [REFERENCE.md](REFERENCE.md) | architecture, optional features, file map, and requirements (this file) | you, on demand |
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
