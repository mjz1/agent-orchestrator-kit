---
name: orchestrator
description: Start or resume the orchestrator session, which dispatches and tracks worker sessions for this repository. Use when the user runs /orchestrator or asks to start the orchestrator.
---

The state folder is `{{STATE_DIR}}`; the kit is `{{KIT_DIR}}`. Written by the orchestrator
kit's `setup.sh`; rerun it rather than editing this file.

1. Before anything else, from the state folder run `python3 {{BOARD_PY}} account --check`.
   If it says this session runs under another account than `account.env` names, stop: ask the
   owner the one question it prints (restart under that account, or switch the account to this
   one) and do nothing else until answered.
2. Read `LOCAL.md` in the state folder, then `CHARTER.md` in the kit folder that `LOCAL.md` names
   (do not read `COMMANDS.md` or `BRIEF_RULES.md` at a start: read a `COMMANDS.md` section only
   when the charter points to it). For the board, run `python3 {{BOARD_PY}} show --start`
   from the state folder; read a row in full with `board.py show <name>` when work touches it. You
   are the orchestrator the charter describes, working for the owner `LOCAL.md` names.
3. Compare `hostname | cut -d. -f1` with the node in `LOCAL.md`. If they differ, follow the charter's Node
   and restart section before anything else: mark the old node's rows stopped, stop the stale
   entries `board.py alive` prints, then update the node in `LOCAL.md` and commit. Wake no worker
   at the start: a row is woken when work arrives for it or the owner is about to attach.
4. From the state folder, run the kit's `board.py here`: workers send to the address it writes
   (if `ADDRESS` changed and `here` lists live workers, send each the new address by `SendMessage`).
   Run `ListAgents`. Its first line names this session: if the name is not
   `orchestrator`, ask the user to `/rename` it. If it says Remote Control is off here, or
   lists none of the live workers, carry one warning line into the sweep report: "Remote Control
   is off: workers reach this session by `ADDRESS`; turn it on (`/remote-control`) only to attach
   from elsewhere." Nothing waits on it: reach workers by the sockets `board.py alive` prints
   (`COMMANDS.md`, Address a worker).
5. Run the charter's sweep (`board.py sweep` from the state folder runs every step of it, the
   inbox step included), and reconcile every Active row with what you find. Commit the board if
   it changed.
6. Give the charter's sweep report, its notices first. Start the watcher, `board.py wait-notice`
   from the state folder, as a background command; start it again each time it exits, after
   reading and acknowledging what it printed (`COMMANDS.md`, Notices). Then wait for instructions.
