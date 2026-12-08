# Agent orchestrator kit

A setup for running several Claude Code sessions on one GitHub repository at once. One session,
the orchestrator, starts worker sessions (one per issue, PR stack or task, each in its own git
worktree), tracks them on a board, and routes every outward action (a push, a PR, a merge, a
comment) back to you for a go-ahead. To set it up, follow [SETUP.md](SETUP.md).

## How it works

- **You talk to one session.** You tell the orchestrator what to do; it writes a brief, starts a
  worker with `claude --bg`, and reports back with tagged messages: `DECISION` when you must
  answer, `BLOCKED`, `UPDATE`, `DONE`.
- **The board is the state.** `BOARD.md`, in a private state folder that is a local git
  repository, holds every worker in flight, every open decision and everything to check later.
  Only `board.py` edits it, and every edit is a commit, so a fresh orchestrator can pick up where
  the last one stopped.
- **Work is tied to GitHub.** Workers are named after their issue (`orc-12`), open PRs from their
  own branches, and report in PR text that a check script holds to a short, plain form. The
  sweep reads PR states, reviews and checks from GitHub and flags what differs from the board.
- **Every outward action is approved.** Workers ask before each push, PR, comment, merge or
  deletion, unless you pre-approved that step when you started them. Merges and deletions are
  always asked for.
- **Every push is reviewed first.** A fresh subagent that did not write the change reviews it
  before each push; a second vendor's model can review beside it.
- **Work survives restarts.** Workers write handoffs before going idle, and append every report to
  an inbox file, so nothing depends on a message arriving.

## When it is worth it

It pays off when you run three or more agent sessions on one repository over days, and lose track
of which one waits on you. For a single task in a single session it is overhead: use Claude Code
directly.

## Files

| File | What it is | Read by |
|---|---|---|
| [SETUP.md](SETUP.md) | step-by-step setup, the `LOCAL.md` values, what is left to you, what is not included | you, once |
| [CHARTER.md](CHARTER.md) | the orchestrator's rules: roles, approvals, the board, the sweep, clean-up | the orchestrator, at every start |
| [RULES.md](RULES.md) | the rules every worker follows | every worker, first |
| [BRIEF_TEMPLATE.md](BRIEF_TEMPLATE.md) | the brief each worker starts from | the orchestrator |
| [COMMANDS.md](COMMANDS.md) | the commands, in their tested form | the orchestrator |
| [TESTED.md](TESTED.md) | what testing showed about Claude Code and the tools, behind each command | whoever changes a command |
| [HANDOFFS.md](HANDOFFS.md) | how sessions leave notes for the next one | workers, the orchestrator |
| [REVIEW.md](REVIEW.md) | instructions for the reviewer before each push | review subagents |
| `board.py` | edits and commits the board, writes briefs, starts, wakes and retires workers, runs the sweep; `python3 board.py` lists every command | the orchestrator |
| `board_view.py` | a live, read-only view of the board for a terminal pane | you |
| `check_post.py` | checks a PR body, issue or comment before it is posted | workers, the orchestrator |
| `setup.sh` | creates the state folder, `LOCAL.md`, the board and the `/orchestrator` skill | you, once |
| `bin/orc` | optional: account switching from any folder | you |
| `tests/` | the tests: `python3 -I tests/test_board.py` and the others; no network, no Claude Code | you, after a change |

Personal settings and rules go in your `LOCAL.md`, never in the kit, so the kit stays shareable.

## Requirements

Linux, git 2.31+, Python 3.7+ (or 3.6 under a UTF-8 locale), the GitHub CLI signed in, and Claude Code with background sessions
(`claude --bg`, `claude agents`) and Remote Control. Tested with Claude Code 2.1.325 to 2.1.337.

## Licence

MIT: see `LICENSE`.
