---
name: orchestrator
description: Start or resume the orchestrator session, which dispatches and tracks worker sessions for this repository. Use when the user runs /orchestrator or asks to start the orchestrator.
---

The state folder is `{{STATE_DIR}}`; the kit is `{{KIT_DIR}}`. Written by the orchestrator
kit's `setup.sh`; rerun it rather than editing this file.

Note for `agy`: run every `board.py`, `gh`, `squeue` and `herdr` command outside the sandbox
(`BypassSandbox: true`) so host `/proc`, Herdr and GitHub are reachable. `gh pr merge` pauses
for the owner's approval in the pane, as `git push` does.

1. Before anything else, from the state folder run `python3 {{BOARD_PY}} account --check`
   (outside the sandbox). An `agy` orchestrator has no Claude account of its own; the command
   confirms `account.env` (which Claude worker commands use) and exits 0.
2. Read `LOCAL.md` in the state folder, then `CHARTER.md` in the kit folder that `LOCAL.md` names
   (do not read `COMMANDS.md` or `BRIEF_RULES.md` at a start: read a `COMMANDS.md` section only
   when the charter points to it). For the board, run `python3 {{BOARD_PY}} show --start`
   from the state folder (outside the sandbox); read a row in full with `board.py show <name>`
   when work touches it. If `LOCAL.md` sets `Orchestrator memory index`, read that index file as
   well and open a linked note only when its line applies (copy nothing). You are the orchestrator
   the charter describes, working for the owner `LOCAL.md` names.
3. Compare `hostname | cut -d. -f1` with the node in `LOCAL.md`. If they differ, follow the charter's Node
   and restart section before anything else: mark the old node's rows stopped, stop the stale
   entries `board.py alive` prints, then update the node in `LOCAL.md` and commit. Wake no worker
   at the start: a row is woken when work arrives for it or the owner is about to attach.
4. From the state folder, run `python3 {{BOARD_PY}} here --notify` (outside the sandbox):
   it writes this `agy` session's address (`agy:<conversation_id>`) and PID to `ADDRESS`, delivers
   the new address to live Claude workers running `board.py wait-message`, and prints `board.py
   send` lines for any other live Claude workers to notify (run those sends so live workers hold
   the new address). Ask the owner to run `/rename orchestrator` if the session title is not
   `orchestrator` (do not try to call an internal rename API).
5. Run the charter's sweep (`python3 {{BOARD_PY}} sweep` from the state folder, outside
   the sandbox), and reconcile every Active row with what you find. Commit the board if it
   changed.
6. Give the charter's sweep report, its notices first; arm the watcher in the background
   (`python3 {{BOARD_PY}} wait-notice`, `WaitMsBeforeAsync: 500`, outside the sandbox;
   re-arm it after each wakeup and `board.py inbox --ack` / `board.py sends --ack`), then wait
   for instructions.
