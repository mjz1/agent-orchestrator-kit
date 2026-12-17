# Board

Every worker session in flight. Edited only by `orchestrator`, through `board.py`, and committed
after every change. Rules: `CHARTER.md` in the kit (path in `LOCAL.md`).

A row holds the present only; history, reasons and the owner's words go in the worker's log,
`log/<worker>.md`, through `board.py note`. A finished row moves to `DONE.md` (`board.py done`).

- **Cells**: one line each, at most 120 characters as written (`{now}` counts as 5).
- **State** starts with one of: running, idle, blocked, waiting-review, waiting-merge, stopped.
- **Kind**: the kind of worker, how its result reaches the owner (`result: attach`,
  `result: files` or `result: post`) and what was pre-approved.
- **Waits on** and **Next action**: one thing each.
- **PRs owned**: each PR this worker answers for, as `#70 <state> head <sha>` plus whichever
  holds: `approved`, `changes requested`, `failing`, and each requested reviewer's login, bare or
  as `review <login>` (for example `#70 open head abc1234 reviewer1`; a merged or closed PR needs
  only its state). A bare word counts as a login when GitHub requests it or it reviewed the PR;
  `review <login>` always counts. `board.py sync` compares these words with GitHub. It checks
  reviewers only for a PR that names some, so leave reviewers out when they do not fit;
  `board.py pr` shows them.
- **Repos**: a bare `#N` is the default repo, the first in `LOCAL.md`'s Repos table; `alpha#N`
  names another repo in that table. A row working in another repo has a Repo cell (`repo=alpha`);
  the column appears with the first such row.

## Waiting on owner

Next decision number: D1

| # | Session | Question | Asked |
|---|---|---|---|

## Active

| Session | Kind | Model / effort | Worktree / branch | Issues / PRs | Handoff | State | Waits on | In contact with | Jobs (ID, output) | Next action | Session id | PRs owned |
|---|---|---|---|---|---|---|---|---|---|---|---|---|

## Watching

Things to check at every sweep that no session is working on.

| Item | Condition | Action when met | Added |
|---|---|---|---|
