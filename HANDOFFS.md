# Handoffs

A handoff is the note a session leaves so the next session can continue its work. Handoffs live
in the owner's handoffs folder (path in `LOCAL.md`, kept out of git), never in `/tmp`.

- `INDEX.md`: one row per handoff, in two tables, Active and Archived, newest first. An owner may
  add columns or tables; `board.py place` fills cells by header name and leaves other tables.
- `active/`: work still open. `archive/`: work finished, or a handoff replaced by a newer one.
- File name: `YYYY-MM-DD_<topic>.md`, the date it was written.

At the start of a session that continues earlier work, read `INDEX.md` first, then only the
handoff for that work. Do not read the whole folder.

When writing a handoff:
- Put it in `active/` and add a row to the Active table: file, topic, issues and PRs, date.
- If it replaces an older handoff on the same work, move the older file to `archive/` and move
  its row to the Archived table, with "replaced by" and the new file.
- List every job still running, with its PID or job ID and its output file, so the next session
  reads the result instead of re-running it.

A worker started by the orchestrator writes its handoff in its own worktree or job folder and
sends the orchestrator the path; the orchestrator does the placing, archiving and `INDEX.md`
edits above with `board.py place` and `board.py place --archive`.

When the work a handoff describes is finished (PRs merged, issues closed, nothing queued), move
the file to `archive/` and move its row, saying why. Check the state on GitHub before archiving.
State and next action live on the orchestrator's board, which links to the handoff.
