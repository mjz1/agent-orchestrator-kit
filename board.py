#!/usr/bin/env python3
"""Edit the orchestrator's BOARD.md and commit it.

  board.py row SESSION col=value ...   set cells of an Active row (adds the row if new); a cell
                                       is one line of at most 120 characters as written ({now}
                                       counts as 5), and a refusal lists every cell too long,
                                       with its length. A Worktree cell's folder is its first
                                       backticked path (else the main checkout): a cell naming
                                       a worktree path (.claude/worktrees/..., or absolute)
                                       that is not that path is refused
  board.py note WORKER TEXT            append TEXT, stamped with the time, to log/WORKER.md
  board.py apply FILE                  run the changes in a JSON file, all in one commit or none
                                       (format below); checks every cell of every change first
  board.py done SESSION ISSUES OUTCOME [--force]
                                       move a row from Active to the top of DONE.md beside
                                       the board, dated today; refuses while its worktree
                                       exists or `claude agents --all` still lists its session
                                       (an agy row: while Herdr lists its worker, or cannot be
                                       asked; its launch record, status file and markers go)
  board.py retire SESSION --to DIR [--outcome TEXT] [--also SHORT_ID ...] [--owner-agreed]
                  [--close-workspace] [--dry-run]
                                       for closed-out work: refuses on commits on no remote,
                                       changed tracked files, a running session, (inside Herdr) a
                                       workspace open on the worktree (unless --close-workspace is
                                       passed and every pane of that linked-worktree workspace runs
                                       only its shell), or an entry of the report
                                       list in LOCAL.md ("- Report list:") naming a file inside
                                       the worktree; --also takes a session entry by its short
                                       id beside those it finds; moves every
                                       untracked and non-cache ignored path of the worktree into
                                       DIR (mv -n), `claude rm`s its session entries, removes the
                                       worktree (no --force), archives the row's handoff, then
                                       `done`. Deletes nothing itself; --dry-run prints the plan
  board.py archive-done [--write]      once, for a board made before DONE.md: move its Done
                                       table's rows, unchanged and in order, below the rows
                                       DONE.md already holds, and drop the table; checks that
                                       no row is lost; a dry run unless --write
  board.py ask SESSION QUESTION [--force]
                                       add a Waiting on owner row; prints its number: one past
                                       the highest open number, D1 when none is open.
                                       Refuses when a #N in the question is closed or merged
                                       on GitHub (one gh call; if gh fails or is slow, it warns
                                       and asks)
  board.py answer D4 [D5 ...] [--said WORDS]
                                       delete answered rows; with --said, append the question,
                                       the owner's words and the time to each worker's log
  board.py renumber [D7 D3 ...]        on the owner's word: the open decisions become D1..Dn, in
                                       the order given (every open number once) or else in the
                                       order asked; prints old -> new, logs it for each worker,
                                       and names other cells that cite an open number
  board.py watch ITEM CONDITION ACTION add or replace a Watching row (no session on it)
  board.py unwatch ITEM                delete a Watching row
  board.py show [--start | SESSION]    open decisions, each Active row's state, Watching rows.
                                       With --start: compact start view (open decisions in full,
                                       one short line per Active row cut to width, Watching by
                                       item only). With SESSION: one Active row in full (all
                                       columns untruncated) plus its open decisions. Other
                                       arguments exit with usage
  board.py check                       is everything in the state folder committed? Also the
                                       words read at a start (LOCAL.md, `show --start`,
                                       CHARTER.md), with a warning per limit passed and past
                                       9,500 in all (plus leftover "Briefs also carry" notes in
                                       LOCAL.md beside BRIEF_RULES.md)
  board.py alive                       each Active row: live or dead, and its socket address;
                                       an entry `claude agents` lists that no process holds,
                                       woken over 10 minutes ago, is stale, with its stop line
  board.py account                     the Claude account (config folder) account.env names, the
                                       earlier ones, this shell's, and each live row's
  board.py account --check             this session's account against account.env's: one line, and
                                       exit 1 with the owner's question when they differ (the
                                       start skill's first step)
  board.py account switch NAME-or-FOLDER [--stop] [--yes] [--dry-run]
                                       move every session to the account FOLDER (or the NAME
                                       LOCAL.md's '- Claude accounts:' line gives): refuses unless
                                       FOLDER is logged in and trusts the checkout (and the
                                       orchestrator folder, when apart), this is
                                       LOCAL.md's node, the state folder is committed, and every
                                       live worker is idle and listed (it is stopped, once
                                       agreed: a prompt, or --stop); then writes LOCAL.md, then account.env, and
                                       prints the orchestrator's restart line. Without a
                                       terminal, --yes is needed. Removes nothing
  board.py start [--agent claude|agy] [--mode accept-edits|auto] [--model M] [--effort E]
                 [--restarted] [--dry-run]
                                       start the orchestrator (Claude under account.env, or agy
                                       with fail-closed permissions and statusLine), in LOCAL.md's
                                       Orchestrator folder, else the checkout, with
                                       /orchestrator as its first prompt;
                                       passes --strict-mcp-config to Claude when LOCAL.md says
                                       "- strict MCP config: on"; refuses off LOCAL.md's node,
                                       while the ADDRESS process lives, and inside a Claude or
                                       agy session; --restarted (after a reboot or a move) skips
                                       the node and live-orchestrator checks
  board.py claude ARGS...              claude ARGS under account.env's account; for attach, stop,
                                       logs, respawn and rm ID, under the account that lists ID
                                       live (refused when its entry is settled), on LOCAL.md's node
  board.py context                     each Active row's context in tokens (its last turn) and
                                       minutes idle, marked past 400k (an agy row also keeps the
                                       percent of its window); then this orchestrator's
                                       own, found by the ADDRESS socket's process (then forward
                                       through each /clear, by the transcripts' derived-from
                                       links) or else the newest transcript of the orchestrator
                                       folder (it says which)
  board.py here [--notify]             write this session's address to ADDRESS beside the board
                                       (`uds:<sock>` for Claude; `agy:<conv>` + `agy pid:` for
                                       agy). When
                                       ADDRESS changes (or with --notify), lists live workers to
                                       notify; with --notify, delivers immediately to any Claude
                                       worker running `board.py wait-message`
  board.py resume [--message-file FILE]
                                       the node in LOCAL.md, this host, and a wake command for
                                       each Active row whose session is dead; the command sends
                                       FILE's text as the message. When a cache-keeping hook's
                                       lines ("cache-tax:") are in a session's transcript and its cache is cold
                                       (last turn over an hour old), a line says the first
                                       prompt will be dropped and what paying costs
  board.py brief NAME --from DRAFT [--out FILE] [--in DIR]
                                       a worker's brief: DRAFT with {owner_rules} (from
                                       BRIEF_RULES.md beside the board when present, else every
                                       LOCAL.md note that begins "Briefs also carry", word for
                                       word), {rules}, {address}, {inbox}, {handoff_rules},
                                       {name} and {owner_name} filled from LOCAL.md. {inbox} is
                                       INBOX_<row>.md in DIR or the row's worktree (for an agy or
                                       copilot row, only under <checkout>/.claude/worktrees/; an
                                       external worktree uses inbox/<row>.md here), else
                                       inbox/NAME.md here. {repo}, {repo_github} and
                                       {repo_checkout} are the row's repo (its Repo cell, else
                                       the default), {repo_rules} says whether BRIEF_RULES.md's
                                       "## Default repo only" rules apply; a row in another repo
                                       leaves those sections out. Prints it, or
                                       writes FILE (committed when in this folder; must be
                                       git-ignored when inside another git worktree)
  board.py launch NAME --brief FILE [--in DIR | -w] [--model M] [--effort E]
                  [--permission-mode P] [--row ROW] [--label L] [--keepwarm | --no-keepwarm]
                  [--wait SECONDS] [--dry-run]
                                       start a worker as COMMANDS.md, Start a worker: launch it,
                                       record the full id in ROW's (default: NAME's, or NAME
                                       without -N) Session id cell; with Keep Warm (--keepwarm, or
                                       LOCAL.md "- Keep Warm: yes") launch with "/keepwarm 8h" and
                                       wait for it; with HERDR_ENV=1 open the worktree's workspace
                                       (label L, default NAME) and attach it.
                                       Prints the socket and the one message to send, which
                                       names the brief; no stop, no resume. The row must exist.
                                       --dry-run prints the commands. With LOCAL.md
                                       "- strict MCP config: on", passes --strict-mcp-config.
                                       With LOCAL.md "- vendor in names: on", NAME ends in -cld
                                       (Claude), -agy (agy) or -cop (copilot) before any -N, on
                                       every launch path; --row naming a started row without a
                                       suffix lets that row's name, or its name-N, through without one
  board.py launch NAME --agent agy|copilot --brief FILE [--in DIR | -w] [--row ROW] [--label L]
                  [--wait SECONDS] [--dry-run]
                                       an agy or copilot worker (LOCAL.md "- agy workers: on" or
                                       "- copilot workers: on"; the row's Model cell
                                       `agy <model> [<effort>]` or `copilot <model> [<effort>]`),
                                       inside Herdr only: the worktree (-w makes it as Claude's -w
                                       does), the brief staged in it (`.agy-kit/` or `.copilot-kit/`),
                                       the CLI started in a pane of its workspace and named NAME in
                                       Herdr (`agy`: auto mode, optional `- agy remote control: on`,
                                       `- agy project:`, `- agy review project:`; `copilot`:
                                       `--allow-all-tools`, `--deny-tool shell(herdr)`, worker-scoped
                                       `--plugin-dir` guard, optional `- copilot allow all: on` and
                                       `- copilot sync session: on`), /rename NAME then the brief
                                       sent, the session/conversation id recorded (agy.py, copilot.py)
  board.py wake NAME [--message-file FILE] [--wait SECONDS] [--dry-run]
                                       wake a row's session as COMMANDS.md, Wake a worker: the
                                       line `resume` prints (FILE's text as the message, else
                                       one asking for a line back), then its transcript read
                                       for a turn or a prompt a hook dropped, and with
                                       HERDR_ENV=1 the session attached in its workspace (opened
                                       if none is) in a pane that runs only its shell. A live
                                       row is only attached. Sends nothing again: after a drop
                                       it prints the socket and the one message to send
                                       An agy or copilot row: started again in its workspace with
                                       the launch's flags (agy: statusLine/Remote Control refreshed,
                                       --conversation; copilot: guard plugin refreshed, --resume),
                                       then FILE's text (or a wake line) as its prompt
  board.py stop NAME [--interrupt] [--wait SECONDS]
                                       an agy or copilot worker: type /exit into its pane (refused
                                       while it works or a dialog is open there; --interrupt sends
                                       Esc first, which cancels a running turn and approves nothing,
                                       and refuses on a dialog: the owner's); woken with `wake`. Exits
                                       non-zero unless Herdr says the agent is gone (also
                                       when it was gone already: "already stopped"). From an agy
                                       orchestrator, also stops an idle Claude worker
  board.py send NAME (--file FILE | TEXT) [--wait SECONDS] [--via-wake]
                                       an agy or copilot worker: deliver via the hook-backed
                                       mailbox (`orch/` + `acks/`, typing only a fixed idle wake
                                       nudge when settled and queueing with exit 0 when busy or
                                       at a permission dialog; default --wait 3600, run in the
                                       background so it never holds the orchestrator's turn;
                                       pre-hook workers fall back to legacy PTY typing, refused
                                       while a dialog is open). Records pending/queued/delivered/
                                       failed outcome in the runtime worker-state folder
                                       (`board.py sweep`, `board.py sends`) and logs to
                                       log/ROW.md. For a Claude row from an agy orchestrator:
                                       delivers via the mailbox hook (`orch/` + `acks/`), queues
                                       on open dialogs, wakes idle `wait-message` with a non-peer
                                       nudge, or stops once idle and resumes via `wake` (pre-hook
                                       Claude workers keep `.kit-messages/` or stop-and-wake;
                                       Claude seats keep `SendMessage`). `--via-wake` bypasses
                                       mailbox and waiter delivery, refuses blocked workers, and
                                       forces stop-and-wake
  board.py sends [--ack (ID | WORKER | --all)]
                                       list unread notices, pending and unacknowledged failed/unsure
                                       sends and recent deliveries; --ack acknowledges them
  board.py wait-notice [--timeout SECONDS] [--inboxes | --no-inboxes]
                                       the watcher; run it in the background (no quiet exit unless --timeout; COMMANDS.md, Notices).
                                       Queues a notice once for a prompt open a minute, a running row
                                       idle 30 min with no report, a failed send, this session past
                                       400k, with a Herdr notification; exits 0 while any notice or
                                       failed send is unacknowledged, or (with --inboxes, or when
                                       ADDRESS is agy) a non-UPDATE inbox entry is unread
  board.py wait-message [--dir DIR] [--timeout SECONDS] [--mark-seen]
                                       for a Claude worker under an agy orchestrator: run in the
                                       background in the worktree to watch `.kit-messages/` (or
                                       DIR, default timeout 3600s). Exits 0 and prints any unseen
                                       `*.md` message files, recording them in `.seen.json`;
                                       does not count as unfinished work in `idle()` checks
  board.py inbox [--since "YYYY-MM-DD HH:MM" | --ack]
                                       worker inbox entries from that minute on (default: the
                                       minute of the last board commit); --ack prints entries
                                       unread since `inbox-seen.json` and advances the cursor
  board.py place WORKER FILE TOPIC ISSUES
                                       copy a worker's handoff to active/YYYY-MM-DD_TOPIC.md,
                                       add or update its INDEX.md row, set the row's Handoff
                                       cell; an older active handoff of the row is archived
  board.py place --archive NAME REASON move active/NAME and its INDEX.md row to the archive
  board.py sync                        for each PR in each Active row's PRs owned cell, gh's
                                       state beside what the cell says, both ways (reviewers
                                       only for a PR whose part of the cell names any), and a
                                       PR that waits on nobody; changes nothing
  board.py pr N [N ...]                one line per PR from one gh read: state, base, head, behind
                                       or clean, review decision, each reviewer's latest review
                                       and its commit, requested reviewers, failing checks; then
                                       a line for each PR whose bot review is not on the head.
                                       gh's hints are kept out. Facts only; changes nothing
  board.py reviews                     every open PR that requests a review from the owner (gh's
                                       login), with the owner's last review on it and whether
                                       the head moved since. Facts only; changes nothing
  board.py sweep [--since "YYYY-MM-DD HH:MM"]
                                       the charter's sweep in one read: ADDRESS against this
                                       session's socket, alive, context, the agents listing,
                                       inbox (from an hour before the last board commit, or
                                       --since), sync's differences, bot reviews not on a PR's
                                       head, review requests, squeue, each LOCAL.md map's
                                       frontier ("- #N [map]" lines), each Watching row as a
                                       checklist line with the #N it names read from GitHub, each
                                       open decision that names a closed or merged #N, and
                                       worktree handoffs not placed or newer than the placed
                                       copy. A source that fails is one line. Facts only
  board.py mergeable N [--bot LOGIN]   what to read before merging PR #N, from two gh reads: state,
                                       the review bot's latest review (LOCAL.md "- Review bot:",
                                       if any) and whether it approves the head or says
                                       a person must approve, each person's latest review, required
                                       checks, unresolved threads, behind or clean, the stack.
                                       Facts only; changes nothing
  board.py migrate [--write]           move each Active row's prose into its worker's log as the
                                       first entry and leave short cells (TODO where a cell must
                                       be refilled); checks that no row or decision is lost;
                                       a dry run unless --write

Columns: session kind model worktree issues handoff state waits contact jobs next id prs repo
(id is the worker's full session id; prs the PRs the row owns; repo a name from LOCAL.md's Repos
table, for a row in another repo: the table gains the Repo column only then). Refs: a bare #N is
the default repo (the Repos table's first row); alpha#N, or owner/name#N as in its GitHub cell,
names another, and a name not in the table is refused. Every value may contain {now},
filled with the time ("YYYY-MM-DD HH:MM"). apply's FILE is a JSON list, for example:

  [{"op": "row", "session": "orc-7", "state": "waiting-review", "prs": "#70 open head abc1234"},
   {"op": "note", "worker": "orc-7", "text": "Pushed abc1234 at {now}; review requested"},
   {"op": "ask", "session": "orc-7", "question": "Merge #70?"},
   {"op": "answer", "decisions": ["D4"], "said": "yes, merge it"},
   {"op": "watch", "item": "#70", "condition": "a review", "action": "tell the worker"},
   {"op": "unwatch", "item": "#69"},
   {"op": "done", "session": "orc-6", "issues": "#6, PR #60", "outcome": "merged"}]
  (done and ask also take "force": "yes")
 The board is BOARD.md in the current folder, or
--board PATH; LOCAL.md sits beside it and names the checkout (the Repos table's first row, else
"- Main checkout:"), the handoffs folder and, optionally, the folder `start` runs the
orchestrator in ("- Orchestrator folder:", else the checkout), and may name
the Claude config folder (the account) every `claude` call and printed command runs under:
account.env beside it ("CLAUDE_CONFIG_DIR=/abs/path", written from LOCAL.md's "- Claude config
folder:" line on the first run of a state folder made before it; passed as CLAUDE_CONFIG_DIR;
transcripts are read from its projects folder). A worker's log is log/WORKER.md beside the board. sync and ask run `gh` (or $BOARD_GH) from the checkout, naming each ref's repo when the Repos table gives its GitHub name.
alive and resume find live sessions in /proc (by the session's tasks folder, else by a process
running in the row's worktree), else in `claude agents --json`; sockets beside $CLAUDE_CODE_MESSAGING_SOCKET.
$BOARD_NOW ("YYYY-MM-DD HH:MM"), $BOARD_PROC, $BOARD_PROJECTS, $BOARD_CLAUDE, $BOARD_HERDR, $BOARD_GH and
$BOARD_SQUEUE stand in for the clock, /proc, the transcripts folder, `claude`, `herdr`, `gh` and `squeue`,
for tests. With HERDR_ENV=1, retire
asks `herdr worktree list` whether a Herdr workspace is open on the worktree. Refuses to write when BOARD.md, DONE.md or log/ has
uncommitted changes, so another writer's edit is never overwritten unseen.
"""
import calendar
import contextlib
import datetime
import errno
import fcntl
import hashlib
import io
import json
import math
import os
import pathlib
import re
import shlex
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time

# vendors.py sits beside this file; `python3 -I` leaves the script's folder off sys.path.
_KIT = os.path.dirname(os.path.realpath(__file__))
if _KIT not in sys.path:
    sys.path.insert(0, _KIT)
import vendors  # noqa: E402
import herdr_workers  # noqa: E402
import agy  # noqa: E402
import copilot  # noqa: E402

# Column key -> Active table header. Cells are found by header, so a board made before a column
# existed still reads; a write adds the missing column at the end.
HEADERS = {
    "session": "Session", "kind": "Kind", "model": "Model / effort",
    "worktree": "Worktree / branch", "issues": "Issues / PRs", "handoff": "Handoff",
    "state": "State", "waits": "Waits on", "contact": "In contact with",
    "jobs": "Jobs (ID, output)", "next": "Next action", "id": "Session id", "prs": "PRs owned",
    "repo": "Repo",
}
# Columns the Active table gains only when a row is given a value in them: a board whose rows all
# work in the default repo keeps the table it had before the Repos table existed.
OPTIONAL = {"repo"}
LIMIT = 120  # characters in a board cell; detail and history go to the worker's log
COLS = list(HEADERS)
FULL_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def now():
    """The clock, to the minute; $BOARD_NOW overrides it."""
    fixed = os.environ.get("BOARD_NOW")
    if fixed:
        return datetime.datetime.strptime(fixed, "%Y-%m-%d %H:%M")
    return datetime.datetime.now().replace(second=0, microsecond=0)


def today():
    return now().strftime("%Y-%m-%d")


def stamp():
    return now().strftime("%Y-%m-%d %H:%M")


def log_path(board, worker):
    return board.parent / "log" / f"{key(worker)}.md"


def append_log(board, worker, text, when=None):
    """Append one stamped line to the worker's log; return the path written."""
    path = log_path(board, worker)
    path.parent.mkdir(exist_ok=True)
    if not path.exists():
        path.write_text(f"# {key(worker)}\n\nOne line per event, oldest first.\n\n", encoding="utf-8")
    ts = time.strftime("%Y-%m-%d %H:%M", time.localtime(when)) if when is not None else stamp()
    text = agy.normalize_utf8_text(text)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(f"- {ts} {' '.join(text.split())}\n")
    return path


_COMMIT_LOCK_TLS = threading.local()


def _run_utf8(cmd, **kw):
    """Run subprocess CMD encoding string args as UTF-8 bytes (safe under Python 3.6 LC_ALL=C)
    and decoding captured stdout/stderr as UTF-8 with replacement."""
    bcmd = [a.encode("utf-8", "surrogateescape") if isinstance(a, str) else a for a in cmd]
    if isinstance(kw.get("cwd"), (str, pathlib.Path)):
        kw["cwd"] = agy._fs_path(kw["cwd"])
    kw.pop("universal_newlines", None)
    res = subprocess.run(bcmd, **kw)
    out = res.stdout.decode("utf-8", "replace") if isinstance(res.stdout, bytes) else res.stdout
    err = res.stderr.decode("utf-8", "replace") if isinstance(res.stderr, bytes) else res.stderr
    return subprocess.CompletedProcess(res.args, res.returncode, out, err)


def _read_only_account_folder(board):
    """Read the Claude account folder from account.env (else LOCAL.md, else env/default)
    without writing account.env, for read-only callers such as peer()."""
    acct_file = board.parent / ACCOUNT_FILE
    if acct_file.exists():
        try:
            folder = read_account_file(acct_file)
            if folder:
                return folder
        except (SystemExit, OSError):
            pass
    prose = local_value(board, "Claude config folder", "utf-8")
    if prose:
        return agy._fs_path(prose)
    return ACCOUNT["folder"] or os.environ.get("CLAUDE_CONFIG_DIR") or default_folder()


def _atomic_write_text(path, text):
    """Write TEXT to PATH atomically via a same-directory temp file and os.replace, preserving
    symlinks (writing through to the real target) and existing file permissions (never widening a
    0600 board to umask)."""
    path = pathlib.Path(agy._fs_path(path))
    target = pathlib.Path(os.path.realpath(str(path))) if (path.exists() or path.is_symlink()) else path
    orig_mode = None
    try:
        orig_mode = stat.S_IMODE(os.stat(str(target)).st_mode)
    except OSError:
        orig_mode = None
    tmp = target.with_name(f".{target.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(agy.normalize_utf8_text(text))
        if orig_mode is not None:
            os.chmod(str(tmp), orig_mode)
        else:
            # Apply default umask permissions for brand-new files.
            um = os.umask(0o022)
            os.umask(um)
            os.chmod(str(tmp), 0o666 & ~um)
        os.replace(str(tmp), str(target))
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def _board_git_info(board):
    """Discover BOARD's git repository layout. Returns:
    - {'status': 'git', 'common_dir': Path, 'toplevel': Path, 'is_own': bool} when inside a git repo
      (dedicated state repo, linked worktree, or subfolder of an enclosing repo);
    - {'status': 'none'} ONLY when BOARD's folder is genuinely outside any git repository;
    - {'status': 'error', 'error': str} on any git discovery error (timeout, ownership refusal,
      missing binary) so callers fail closed rather than treating an error as non-git."""
    root = board.parent.resolve()
    dot_git = root / ".git"
    git_dir = None
    if dot_git.is_dir():
        git_dir = dot_git
    elif dot_git.is_file():
        try:
            first = dot_git.read_text(encoding="utf-8", errors="replace").splitlines()[0].strip()
        except (OSError, IndexError) as e:
            return {"status": "error", "error": f"cannot read {dot_git}: {e}"}
        if first.startswith("gitdir:"):
            target = first[len("gitdir:"):].strip()
            cand = pathlib.Path(target)
            if not cand.is_absolute():
                cand = root / cand
            if cand.is_dir():
                git_dir = cand.resolve()
            else:
                return {"status": "error", "error": f"gitdir {cand} does not exist"}
        else:
            return {"status": "error", "error": f"unrecognized .git file at {dot_git}"}
    if git_dir is not None:
        common_dir = git_dir
        commondir = git_dir / "commondir"
        if commondir.is_file():
            try:
                rel = commondir.read_text(encoding="utf-8", errors="replace").strip()
            except OSError as e:
                return {"status": "error", "error": f"cannot read {commondir}: {e}"}
            if rel:
                cand = pathlib.Path(rel)
                if not cand.is_absolute():
                    cand = git_dir / cand
                if cand.is_dir():
                    common_dir = cand.resolve()
                else:
                    return {"status": "error", "error": f"commondir {cand} does not exist"}
        return {"status": "git", "common_dir": common_dir.resolve(), "toplevel": root, "is_own": True}
    # No .git directly beside BOARD.md: distinguish an enclosing parent repo from a non-git dir.
    try:
        res = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--git-common-dir", "--show-toplevel"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError) as e:
        return {"status": "error", "error": str(e) or type(e).__name__}
    if res.returncode != 0:
        err_low = (res.stderr or "").lower()
        if res.returncode == 128 and "not a git repository" in err_low:
            return {"status": "none"}
        return {"status": "error", "error": (res.stderr or f"git rev-parse exit {res.returncode}").strip()}
    parts = [l.strip() for l in res.stdout.splitlines() if l.strip()]
    if len(parts) < 2:
        return {"status": "error", "error": "git rev-parse returned incomplete output"}
    cpath = pathlib.Path(parts[0])
    if not cpath.is_absolute():
        cpath = (root / cpath).resolve()
    else:
        cpath = cpath.resolve()
    top = pathlib.Path(parts[1]).resolve()
    return {
        "status": "git",
        "common_dir": cpath,
        "toplevel": top,
        "is_own": os.path.realpath(str(top)) == os.path.realpath(str(root)),
    }


def _board_git_dir(board):
    info = _board_git_info(board)
    if info["status"] == "error":
        raise OSError(f"git discovery failed for {board.parent}: {info['error']}")
    return info["common_dir"] if info["status"] == "git" else None


@contextlib.contextmanager
def board_commit_lock(board):
    """Serialize state-folder git clean-checks and commits across board.py commands, background
    sends, and the watcher (`wait-notice`). Places the lockfile inside the git common dir when
    BOARD sits in a git repo (else in agy.sends_dir(), falling back to a per-UID temp file if that
    is unwritable). Re-entrant per thread; fails closed if flock() raises OSError."""
    git_dir = _board_git_dir(board)
    if git_dir is not None:
        lock_path = git_dir / "board-commit.lock"
    else:
        sdir = agy.sends_dir()
        try:
            sdir.mkdir(parents=True, exist_ok=True)
            lock_path = sdir / ".log-commit.lock"
        except OSError:
            tag = hashlib.sha256(os.path.realpath(str(board.parent.resolve())).encode("utf-8")).hexdigest()[:16]
            lock_path = pathlib.Path(tempfile.gettempdir()) / f"board-commit-{os.getuid()}-{tag}.lock"
    lock_key = os.path.realpath(str(lock_path))
    depths = getattr(_COMMIT_LOCK_TLS, "depths", None)
    if depths is None:
        depths = {}
        _COMMIT_LOCK_TLS.depths = depths
    depth = depths.get(lock_key, 0)
    if depth > 0:
        depths[lock_key] = depth + 1
        try:
            yield
        finally:
            depths[lock_key] -= 1
        return
    flags = os.O_CREAT | os.O_RDWR
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(str(lock_path), flags, 0o600)
    fh = os.fdopen(fd, "a+b")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
        depths[lock_key] = 1
        try:
            yield
        finally:
            depths.pop(lock_key, None)
    finally:
        try:
            fh.close()
        except OSError:
            pass


def board_status_porcelain(board, git, *paths, read_only=False):
    """Run `git status --porcelain` under board_commit_lock so a concurrent watcher or background
    send commit never produces a transient dirty read. With READ_ONLY (used by `board.py check`),
    falls back to an unlocked read if the lockfile cannot be opened on a read-only mount."""
    try:
        with board_commit_lock(board):
            return subprocess.check_output(git + ["status", "--porcelain"] + list(paths))
    except OSError:
        if not read_only:
            raise
        return subprocess.check_output(git + ["status", "--porcelain"] + list(paths))


NEXT_LINE = re.compile(r"Next decision number: D(\d+)(?: \((\d{4}-\d{2}-\d{2})\))?\s*$")


def open_numbers(lines):
    """The numbers of the open decisions, as ints, in table order."""
    lo, hi = section(lines, "Waiting on owner")
    nums = []
    for i in range(lo, hi):
        m = re.fullmatch(r"D(\d+)", cells(lines[i])[0])
        if m:
            nums.append(int(m.group(1)))
    return nums


def set_next_line(lines, num):
    n = next(i for i, l in enumerate(lines) if NEXT_LINE.match(l))
    lines[n] = f"Next decision number: D{num}"


def next_decision(lines):
    """Take the next decision number: one past the highest open number, or D1 when none is open.
    So a number is unique among open decisions, whatever day each was asked."""
    num = max(open_numbers(lines), default=0) + 1
    set_next_line(lines, num + 1)
    return f"D{num}"


OPEN_REF = re.compile(r"\bD(\d+)\b(?! of \d)")


def op_renumber(b, order):
    """Make the open decisions D1..Dn: in ORDER (every open number, once) or else in the order
    they were asked. Rewrites the numbers the open questions cite, logs old and new for each
    worker, prints the mapping, and names other cells that cite an open number (left as they
    are: a bare number there may be an answered decision)."""
    lo, hi = section(b.lines, "Waiting on owner")
    rows = [cells(b.lines[i]) for i in range(lo, hi)]
    olds = [r[0] for r in rows]
    if order:
        order = [o.upper() for o in order]
        if sorted(order) != sorted(olds):
            sys.exit(f"renumber needs every open decision once: {' '.join(olds) or 'none open'}.")
        rows.sort(key=lambda r: order.index(r[0]))
    else:
        rows.sort(key=lambda r: r[3] if len(r) > 3 else "")  # stable: table order breaks ties
    mapping = {r[0]: f"D{n}" for n, r in enumerate(rows, 1)}
    if all(k == v for k, v in mapping.items()) and [r[0] for r in rows] == olds:
        print("Already D1..Dn in that order; nothing renumbered.")
        return
    swap = lambda text: OPEN_REF.sub(lambda m: mapping.get(m.group(0), m.group(0)), text)
    new = [fmt([mapping[r[0]], r[1]] + [swap(v) for v in r[2:]]) for r in rows]
    b.lines[lo:hi] = new
    set_next_line(b.lines, len(rows) + 1)
    for r in rows:
        if mapping[r[0]] != r[0]:
            b.log(r[1], f'Decision {r[0]} is now {mapping[r[0]]} (board.py renumber): "{r[2][:80]}"')
    for old in olds:
        print(f"{old} -> {mapping[old]}")
    for title in ("Active", "Watching"):
        for c in table_rows(b.lines, title):
            for v in c[1:]:
                cited = [m.group(0) for m in OPEN_REF.finditer(v) if m.group(0) in mapping]
                if cited:
                    print(f"check: {title} row {key(c[0])} cites {' '.join(cited)}: {v[:80]}")
    b.msgs.append("renumbered " + ", ".join(f"{k} to {v}" for k, v in mapping.items() if k != v))


def cells(line):
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", line.strip())[1:-1]]


def fmt(values):
    return "| " + " | ".join(v.replace("|", "\\|") for v in values) + " |"


def section(lines, title):
    """Index range (first data row, end) of the table under '## title'."""
    start = next(i for i, l in enumerate(lines) if l.strip() == "## " + title)
    sep = next(i for i in range(start, len(lines)) if lines[i].startswith("|---"))
    end = sep + 1
    while end < len(lines) and lines[end].startswith("|"):
        end += 1
    return sep + 1, end


def header(lines, title):
    lo, _ = section(lines, title)
    return cells(lines[lo - 2])


def key(cell):
    """A row's key: the first word of its first cell, without backticks."""
    words = cell.strip("`").split()
    return words[0].strip("`") if words else ""


def find(lines, lo, hi, name):
    for i in range(lo, hi):
        first = cells(lines[i])[0]
        if first == name or key(first) == name:
            return i
    return None


def active_rows(lines):
    """Each Active row as {column key: cell}, with '' for a column the board lacks."""
    names = header(lines, "Active")
    lo, hi = section(lines, "Active")
    rows = []
    for i in range(lo, hi):
        c = dict(zip(names, cells(lines[i])))
        rows.append({k: c.get(h, "") for k, h in HEADERS.items()})
    return rows


def upgrade_active(lines, also=()):
    """Add any column in HEADERS that the Active table lacks, at the end, filled with '—'; an
    OPTIONAL column only when its key is in ALSO (a column about to be written)."""
    names = header(lines, "Active")
    missing = [h for k, h in HEADERS.items() if h not in names and (k not in OPTIONAL or k in also)]
    if missing:
        lo, hi = section(lines, "Active")
        lines[lo - 2] = fmt(names + missing)
        lines[lo - 1] = "|" + "---|" * (len(names) + len(missing))
        for i in range(lo, hi):
            lines[i] = fmt(cells(lines[i]) + ["—"] * len(missing))
    return names + missing


UNSET = ("none", "off", "no", "-")


def local_value(board, label, encoding=None, keep_unset=False):
    """The value after '- <label>...:' in LOCAL.md beside the board, without backticks. LOCAL.md is
    read as UTF-8 (or ENCODING when explicitly given)."""
    local = board.parent / "LOCAL.md"
    if local.exists():
        for line in local.read_text(encoding=encoding or "utf-8").splitlines():
            m = re.match(rf"- {re.escape(label)}( \([^)]*\))?:\s*(.+)", line)
            if m:
                value = m.group(2).strip().strip("`").split("`")[0].strip()
                # "- Review bot: none" is how LOCAL.md leaves an optional setting off.
                return None if (not keep_unset and value.lower() in UNSET) else value
    return None


class Repo:
    """A repo the board names: NAME as written on the board, its CHECKOUT, its GITHUB name
    ('owner/name', or None when LOCAL.md gives none) and whether it is the DEFAULT repo, the one a
    bare '#N' means."""

    def __init__(self, name, checkout, github, default):
        self.name, self.checkout, self.github, self.default = name, checkout, github, default


REPO_NAME = re.compile(r"[\w.][\w.-]*")
GITHUB_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._][\w.-]*")  # owner/name


def repos_table(board, encoding=None):
    """The rows of LOCAL.md's '## Repos' table (Name | Checkout | GitHub | Notes) as Repos, the
    first the default; [] when LOCAL.md has no such table. An empty GitHub cell is
    '<organization>/<Name>' when LOCAL.md names the organization. Exits on a bad name."""
    local = board.parent / "LOCAL.md"
    if not local.exists():
        return []
    lines = [l.rstrip() for l in local.read_text(encoding=encoding or "utf-8").splitlines()]
    if "## Repos" not in lines:
        return []
    start = lines.index("## Repos") + 1
    end = next((i for i in range(start, len(lines)) if lines[i].startswith("## ")), len(lines))
    first = next((i for i in range(start, end) if lines[i].startswith("|")), None)
    if first is None:
        return []  # prose before the next heading, but no table of its own
    if first + 1 >= end or not lines[first + 1].startswith("|---"):
        sys.exit("LOCAL.md's Repos table needs its header line, then a |---| line.")
    rows = []
    for line in lines[first + 2:end]:
        if not line.startswith("|"):
            break
        rows.append(cells(line))
    names = [n.strip().lower() for n in cells(lines[first])]
    if "name" not in names:
        sys.exit("LOCAL.md's Repos table needs a Name column (Name | Checkout | GitHub | Notes).")
    col = lambda c, title: blank((c[names.index(title)] if title in names and names.index(title) < len(c)
                                  else ""))
    org = organization(board, encoding)
    if org and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*", org):
        sys.exit(f"LOCAL.md's GitHub organization is {org!r}: write the organization's name only.")
    out = []
    for c in rows:
        name = col(c, "name")
        if not name:
            continue
        if not REPO_NAME.fullmatch(name) or name.lower() in NOT_REPOS or any(r.name == name for r in out):
            sys.exit(f"LOCAL.md's Repos table: {name!r} cannot name a repo (letters, digits, '.', "
                     "'_' and '-'; not PR or issue; each name once).")
        github = col(c, "github") or (f"{org}/{name}" if org else None)
        if github and not GITHUB_NAME.fullmatch(github):
            sys.exit(f"LOCAL.md's Repos table: the GitHub name of {name} is {github!r}; write it as "
                     "owner/name (no URL), or leave it empty.")
        out.append(Repo(name, col(c, "checkout"), github, not out))
    if out and not out[0].checkout:
        out[0].checkout = local_value(board, "Main checkout", encoding) or ""
    return out


def blank(cell):
    """A cell's text without backticks and spaces; '' for an empty cell or a placeholder ('—', '-')."""
    v = cell.strip().strip("`").strip()
    return "" if v in ("—", "-") else v


def organization(board, encoding=None):
    """The GitHub organization LOCAL.md names ('- GitHub organization: <name>'), else None."""
    return local_value(board, "GitHub organization", encoding) or None


def default_repo(board, encoding=None):
    """The repo a bare '#N' means: the Repos table's first row, else the Main checkout."""
    table = repos_table(board) if encoding is None else repos_table(board, encoding)
    if table:
        return table[0]
    checkout = (local_value(board, "Main checkout") if encoding is None
                else local_value(board, "Main checkout", encoding)) or ""
    return Repo(os.path.basename(checkout.rstrip("/")), checkout, None, True)


def main_checkout(board, encoding=None):
    """The default repo's checkout, where workers start and git and gh run: the Checkout of the
    Repos table's first row (an empty cell falls back to the line), else LOCAL.md's
    '- Main checkout:' line; None when neither names one. ENCODING as for local_value."""
    table = repos_table(board, encoding)
    checkout = table[0].checkout if table else local_value(board, "Main checkout", encoding)
    return os.path.normpath(checkout) if checkout else None  # 'a/b/' and 'a/b' are one folder


def row_checkout(board, row, encoding=None, strict=False):
    """The checkout ROW's relative worktree belongs to: its Repo cell's Checkout in LOCAL.md's
    Repos table, else main_checkout(board). With STRICT, exits when the Repo cell names an
    unknown repo, a board with no Repos table, or a repo with no Checkout."""
    cell = blank(row.get("repo", "")) if row else ""
    if not cell:
        return main_checkout(board) if encoding is None else main_checkout(board, encoding)
    table = repos_table(board) if encoding is None else repos_table(board, encoding)
    if not table:
        if strict:
            sys.exit(f"{key(row['session'])}'s Repo cell is {cell!r}, but LOCAL.md has no Repos table.")
        return None
    found = next((r for r in table if r.name == cell), None)
    if found is None:
        if strict:
            sys.exit(f"{key(row['session'])}'s Repo cell: " + unknown_repo(board, cell, encoding))
        return None
    if not found.checkout:
        if strict:
            sys.exit(f"LOCAL.md's Repos table gives no Checkout for repo {cell!r}.")
        return None
    return os.path.normpath(found.checkout)


def _escape_gitignore_rel(rel):
    """Escape gitignore glob metacharacters in a literal relative folder path."""
    return re.sub(r"([\\*?\[\]])", r"\\\1", rel)


def ensure_worker_excludes(target_dir, include_worktrees_dir=False, worker_names=(),
                           extra_patterns=(), extra_probes=(), install_always=False):
    """Ensure worker private files (and `.claude/worktrees/` when INCLUDE_WORKTREES_DIR) are
    excluded in TARGET_DIR's git common `info/exclude`, reject tracked private worker paths, and
    verify with `git check-ignore -z --stdin` that actual worker files are effectively ignored
    before launching a worker or writing private files. Uses raw bytes (surrogateescape-safe under
    LC_ALL=C) and appends patterns monotonically under `.exclude.lock` (never rolling back shared
    exclusions and failing closed if `.exclude.lock` cannot be acquired)."""
    if not target_dir:
        return
    target_dir = agy._fs_path(target_dir)
    if not os.path.isdir(os.fsencode(target_dir)):
        return
    git_env = dict(os.environ, LC_ALL="C")
    target_b = os.fsencode(target_dir)
    try:
        res = subprocess.run(
            [b"git", b"-c", b"core.quotepath=false", b"-C", target_b,
             b"rev-parse", b"--is-inside-work-tree", b"--show-toplevel", b"--git-common-dir"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=git_env,
        )
    except OSError as e:
        sys.exit(f"Could not verify git exclusions in {target_dir} ({e.strerror or type(e).__name__}).")
    if res.returncode != 0:
        err = (res.stderr or b"").decode("utf-8", "replace").strip()
        if "not a git repository" in err.lower() and not os.path.lexists(os.path.join(target_b, b".git")):
            return
        sys.exit(f"Could not verify git exclusions in {target_dir}: {err or f'git exited {res.returncode}'}.")
    parts_b = [l.strip() for l in res.stdout.splitlines() if l.strip()]
    if len(parts_b) < 3 or parts_b[0] != b"true":
        return
    raw_top_b, raw_common_b = parts_b[1], parts_b[2]
    top_b = os.path.realpath(raw_top_b if os.path.isabs(raw_top_b) else os.path.normpath(os.path.join(target_b, raw_top_b)))
    common_b = raw_common_b if os.path.isabs(raw_common_b) else os.path.normpath(os.path.join(target_b, raw_common_b))
    top = os.fsdecode(top_b)
    info_dir_b = os.path.join(common_b, b"info")
    excl_path_b = os.path.join(info_dir_b, b"exclude")
    excl_path = os.fsdecode(excl_path_b)

    names = []
    for w in tuple(worker_names) + ("orc-probe",):
        if isinstance(w, str) and w and "/" not in w and "\0" not in w and w not in names:
            names.append(w)

    patterns = []
    probes = []
    tracked_checks = []
    if include_worktrees_dir:
        patterns.append(".claude/worktrees/")
        for w in names:
            probes.append(f".claude/worktrees/{w}")
    for pat in ("/INBOX_*.md", "/DECISIONS_*.md", "/HANDOFF*.md"):
        patterns.append(pat)
    for w in names:
        for fn in (f"INBOX_{w}.md", f"DECISIONS_{w}.md", f"HANDOFF_{w}.md"):
            probes.append(fn)
            if w != "orc-probe":
                tracked_checks.append(fn)

    real_target_b = os.path.realpath(target_b)
    rel = ""
    esc_rel = ""
    if real_target_b != top_b:
        cand_rel = os.fsdecode(os.path.relpath(real_target_b, top_b)).replace(os.sep, "/")
        if cand_rel and not cand_rel.startswith(".."):
            rel = cand_rel
            esc_rel = _escape_gitignore_rel(rel)
            if rel == ".claude/worktrees" or rel.startswith(".claude/worktrees/"):
                if ".claude/worktrees/" not in patterns:
                    patterns.insert(0, ".claude/worktrees/")
                for w in names:
                    for fn in (f"{rel}/INBOX_{w}.md", f"{rel}/DECISIONS_{w}.md", f"{rel}/HANDOFF_{w}.md"):
                        probes.append(fn)
                        if w != "orc-probe":
                            tracked_checks.append(fn)
            else:
                for pat in (f"/{esc_rel}/INBOX_*.md", f"/{esc_rel}/DECISIONS_*.md", f"/{esc_rel}/HANDOFF*.md"):
                    patterns.append(pat)
                for w in names:
                    for fn in (f"{rel}/INBOX_{w}.md", f"{rel}/DECISIONS_{w}.md", f"{rel}/HANDOFF_{w}.md"):
                        probes.append(fn)
                        if w != "orc-probe":
                            tracked_checks.append(fn)

    for epat in extra_patterns:
        adj_pat = (f"/{esc_rel}{epat}" if (rel and epat.startswith("/")) else
                   f"/{esc_rel}/{epat}" if rel else epat)
        if adj_pat not in patterns:
            patterns.append(adj_pat)
        raw_dir = epat.strip("/")
        if raw_dir:
            chk_dir = f"{rel}/{raw_dir}" if rel else raw_dir
            if chk_dir not in tracked_checks:
                tracked_checks.append(chk_dir)

    for ep in extra_probes:
        adj_prb = f"{rel}/{ep}" if rel else ep
        if adj_prb not in probes:
            probes.append(adj_prb)
        if adj_prb not in tracked_checks and "probe" not in os.path.basename(ep):
            tracked_checks.append(adj_prb)

    if tracked_checks:
        ls_res = subprocess.run(
            [b"git", b"-c", b"core.quotepath=false", b"-C", top_b, b"ls-files", b"-z", b"--"]
            + [os.fsencode(tc) for tc in tracked_checks],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=git_env,
        )
        if ls_res.returncode != 0:
            err = (ls_res.stderr or b"").decode("utf-8", "replace").strip()
            sys.exit(f"Could not verify tracked files in {target_dir}: {err or f'git ls-files exited {ls_res.returncode}'}.")
        tracked = [p.decode("utf-8", "replace") for p in ls_res.stdout.split(b"\0") if p]
        if tracked:
            sys.exit(f"Private worker path(s) are tracked by git in {target_dir} "
                     f"({', '.join(tracked[:5])}); refusing to launch or write private worker files.")

    def _unignored():
        payload = b"\0".join(os.fsencode(p) for p in probes) + b"\0"
        chk = subprocess.run(
            [b"git", b"-c", b"core.quotepath=false", b"-C", top_b, b"check-ignore", b"-z", b"--stdin"],
            input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=git_env,
        )
        if chk.returncode not in (0, 1):
            err = (chk.stderr or b"").decode("utf-8", "replace").strip()
            sys.exit(f"Could not verify git exclusions in {target_dir}: {err or f'git check-ignore exited {chk.returncode}'}.")
        ignored_b = {p for p in chk.stdout.split(b"\0") if p}
        return [p for p in probes if os.fsencode(p) not in ignored_b]

    missing = _unignored()
    if not missing and not install_always:
        return
    lock_path_b = os.path.join(info_dir_b, b".exclude.lock")
    lock_fh = None
    try:
        os.makedirs(info_dir_b, exist_ok=True)
        lfd = os.open(lock_path_b, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o644)
        lock_fh = os.fdopen(lfd, "rb")
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)
        # Re-check under the lock in case a concurrent process already installed the exclusions.
        missing = _unignored()
        if not missing and not install_always:
            return
        had_excl = os.path.isfile(excl_path_b)
        prev_bytes = None
        existing_b = set()
        if had_excl:
            with open(excl_path_b, "rb") as fh:
                prev_bytes = fh.read()
            existing_b = {l.rstrip(b"\r\n") for l in prev_bytes.splitlines()}
        extra_pats = []
        for ep in extra_probes:
            adj_prb = f"{rel}/{ep}" if rel else ep
            if adj_prb in missing:
                head = ep.split("/", 1)[0]
                if head:
                    cand = f"/{esc_rel}/{_escape_gitignore_rel(head)}/" if rel else f"/{_escape_gitignore_rel(head)}/"
                    if cand not in patterns and cand not in extra_pats:
                        extra_pats.append(cand)
        to_add_b = [os.fsencode(pat) for pat in patterns + extra_pats if os.fsencode(pat) not in existing_b]
        if to_add_b:
            with open(excl_path_b, "ab") as fh:
                if prev_bytes and not prev_bytes.endswith(b"\n"):
                    fh.write(b"\n")
                for pat_b in to_add_b:
                    fh.write(pat_b + b"\n")
                fh.flush()
    except OSError as e:
        if lock_fh is not None:
            try:
                lock_fh.close()
            except OSError:
                pass
        sys.exit(f"Could not write git exclusions to {excl_path} ({e.strerror or type(e).__name__}); "
                 f"refusing to launch or write private worker files in {target_dir}.")
    try:
        still_missing = _unignored()
        if still_missing:
            sys.exit(f"Private worker files are not ignored by git in {target_dir} "
                     f"({', '.join(still_missing)}; check {excl_path} and .gitignore rules).")
    finally:
        if lock_fh is not None:
            try:
                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                lock_fh.close()
            except OSError:
                pass


def _verify_new_worktree_ref_excludes(checkout, worker_names):
    """Before `claude -w` or `make_worktree` creates a new worktree from CHECKOUT, verify that
    `<common>/info/exclude` alone (without relying on an untracked or uncommitted `.gitignore` in
    CHECKOUT) ignores private worker files, and that no candidate base ref (`origin/HEAD`, `HEAD`,
    `origin/main`, `origin/master`, or `worktree-<name>`) tracks private worker paths or commits a
    `.gitignore` that negates `<common>/info/exclude`."""
    if not checkout:
        return
    checkout = agy._fs_path(checkout)
    if not os.path.isdir(os.fsencode(checkout)):
        return
    git_env = dict(os.environ, LC_ALL="C")
    co_b = os.fsencode(checkout)
    res = subprocess.run(
        [b"git", b"-c", b"core.quotepath=false", b"-C", co_b,
         b"rev-parse", b"--is-inside-work-tree", b"--show-toplevel", b"--git-common-dir"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=git_env,
    )
    if res.returncode != 0:
        return
    parts_b = [l.strip() for l in res.stdout.splitlines() if l.strip()]
    if len(parts_b) < 3 or parts_b[0] != b"true":
        return
    raw_top_b, raw_common_b = parts_b[1], parts_b[2]
    top_b = os.path.realpath(raw_top_b if os.path.isabs(raw_top_b) else os.path.normpath(os.path.join(co_b, raw_top_b)))
    common_b = raw_common_b if os.path.isabs(raw_common_b) else os.path.normpath(os.path.join(co_b, raw_common_b))
    excl_b = os.path.join(common_b, b"info", b"exclude")
    names = []
    for w in tuple(worker_names) + ("orc-probe",):
        if isinstance(w, str) and w and "/" not in w and "\0" not in w and w not in names:
            names.append(w)
    probes_b = [os.fsencode(fn) for w in names for fn in (f"INBOX_{w}.md", f"DECISIONS_{w}.md", f"HANDOFF_{w}.md")]
    tracked_b = ([os.fsencode(fn) for w in names if w != "orc-probe"
                  for fn in (f"INBOX_{w}.md", f"DECISIONS_{w}.md", f"HANDOFF_{w}.md")]
                 + [b".kit-messages", b".agy-kit", b".copilot-kit"])
    payload_b = b"\0".join(probes_b) + b"\0"

    def _check_in_clean_repo(gitignore_bytes, label_str):
        with tempfile.TemporaryDirectory() as tmp_d:
            tmp_b = os.fsencode(tmp_d)
            subprocess.run([b"git", b"-C", tmp_b, b"init", b"-q"],
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           env=git_env, check=True)
            if os.path.isfile(excl_b):
                os.makedirs(os.path.join(tmp_b, b".git", b"info"), exist_ok=True)
                with open(excl_b, "rb") as src_f, open(os.path.join(tmp_b, b".git", b"info", b"exclude"), "wb") as dst_f:
                    dst_f.write(src_f.read())
            if gitignore_bytes is not None:
                with open(os.path.join(tmp_b, b".gitignore"), "wb") as gf:
                    gf.write(gitignore_bytes)
            chk = subprocess.run(
                [b"git", b"-c", b"core.quotepath=false", b"-C", tmp_b, b"check-ignore", b"-z", b"--stdin"],
                input=payload_b, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=git_env,
            )
            if chk.returncode not in (0, 1):
                err = (chk.stderr or b"").decode("utf-8", "replace").strip()
                sys.exit(f"Could not verify git exclusions for new worktree in {checkout}: "
                         f"{err or f'git check-ignore exited {chk.returncode}'}.")
            ignored = {p for p in chk.stdout.split(b"\0") if p}
            unign = [p.decode("utf-8", "replace") for p in probes_b if p not in ignored]
            if unign:
                sys.exit(f"Private worker files are not ignored in {label_str} of {checkout} "
                         f"({', '.join(unign)}); refusing new-worktree launch.")

    # 1. `<common>/info/exclude` alone must ignore all worker private files without relying on an
    # untracked or modified `.gitignore` in CHECKOUT.
    _check_in_clean_repo(None, "git common info/exclude")

    # 2. Check candidate base refs for tracked private files and `.gitignore` negations.
    cand_refs = [b"origin/HEAD", b"HEAD", b"refs/remotes/origin/main", b"refs/remotes/origin/master"]
    for w in names:
        if w != "orc-probe":
            cand_refs.append(b"refs/heads/worktree-" + os.fsencode(w))
    seen_oids = set()
    for ref_b in cand_refs:
        rev = subprocess.run([b"git", b"-C", top_b, b"rev-parse", b"--verify", b"-q", ref_b],
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=git_env)
        oid = rev.stdout.strip()
        if rev.returncode != 0 or not oid or oid in seen_oids:
            continue
        seen_oids.add(oid)
        ref_str = ref_b.decode("utf-8", "replace")
        if tracked_b:
            lt = subprocess.run([b"git", b"-c", b"core.quotepath=false", b"-C", top_b, b"ls-tree", b"-z", b"--name-only", oid, b"--"] + tracked_b,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=git_env)
            found = [p.decode("utf-8", "replace") for p in lt.stdout.split(b"\0") if p]
            if found:
                sys.exit(f"Private worker path(s) are tracked in {ref_str} of {checkout} "
                         f"({', '.join(found[:5])}); refusing new-worktree launch.")
        show_gi = subprocess.run([b"git", b"-C", top_b, b"show", oid + b":.gitignore"],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=git_env)
        if show_gi.returncode == 0:
            _check_in_clean_repo(show_gi.stdout, f"{ref_str}:.gitignore")


NO_CHECKOUT = ("LOCAL.md names no checkout: give the Repos table's first row a Checkout, or add "
               "'- Main checkout: <folder>'.")


def orchestrator_folder(board):
    """The folder the orchestrator runs in: LOCAL.md's '- Orchestrator folder:' line, else the
    default repo's checkout (as before the line existed); None when neither is named."""
    folder = local_value(board, "Orchestrator folder")
    return os.path.normpath(os.path.expanduser(folder)) if folder else main_checkout(board)


def unknown_repo(board, name, encoding=None):
    """The refusal for a repo name that is not in the Repos table."""
    table = repos_table(board) if encoding is None else repos_table(board, encoding)
    return (f"No repo named {name!r} in LOCAL.md's Repos table (known: "
            f"{', '.join(r.name for r in table) or 'none'}; a bare #N means "
            f"{default_repo(board, encoding).name or 'the default repo'}).")


# A ref to an issue or PR: '#45', 'alpha#45' or 'owner/alpha#45'. 'PR#45', 'PRs#45', 'issue#45'
# are bare refs written without a space. Refs may be joined by '/' or '-' ('#30/#31', '#70-#71',
# '#70/alpha#71': the second is alpha's).
REPO_REF = re.compile(r"(?:(?<![\w.#])((?:[\w.][\w.-]*/)?[\w.][\w.-]*)#|#)(\d+)\b")
GLUED = re.compile(r"[^\s`'\"(\[{<,;]*$")  # the text a '#' is glued to: 'github.com/acme/x' in 'github.com/acme/x#3'
NOT_REPOS = {"pr", "prs", "issue", "issues"}


class Ref:
    """One issue or PR ref in a text: REPO (None when NAME is not in the Repos table), NUM,
    TOKEN (the text matched) and LABEL ('#45' in the default repo, else 'alpha#45')."""

    def __init__(self, repo, num, token, name=None, end=None):
        self.repo, self.num, self.token, self.name, self.end = repo, num, token, name, end
        self.label = f"#{num}" if repo is not None and repo.default else f"{name if repo is None else repo.name}#{num}"


def refs(board, text):
    """Each issue or PR ref in TEXT, in order, each (repo, number) once. A bare '#N' is in the
    default repo. With a Repos table, 'alpha#N' and 'owner/alpha#N' name a repo there
    by its exact name or GitHub name; any other name gives a Ref whose repo is None. Without the
    table every ref is read as bare, as before the table existed."""
    table = repos_table(board)
    default = table[0] if table else default_repo(board)
    out, seen = [], set()
    for m in REPO_REF.finditer(text):
        name, num = m.group(1), m.group(2)
        repo = default
        if table and not name and m.start() and re.match(r"[\w.]", text[m.start() - 1]):
            name = GLUED.search(text[:m.start()]).group(0)  # 'x.y#3', 'host/acme/x#3': no repo
            repo = None
        elif table and name and name.lower() not in NOT_REPOS:
            match = [r for r in table if (r.github == name if "/" in name else r.name == name)]
            repo = match[0] if match else None
        ident = (repo.name if repo else "?" + name, num)
        if ident not in seen:
            seen.add(ident)
            out.append(Ref(repo, num, m.group(0), name, m.end()))
    return out


def unknown_refs(board, text):
    """The refusal for every ref in TEXT naming a repo not in the Repos table, else None."""
    bad = list(dict.fromkeys(r.name for r in refs(board, text) if r.repo is None))
    return "\n".join(unknown_repo(board, n) for n in bad) or None


def gh_repo_args(repo):
    """The arguments naming REPO to `gh pr view` ('-R owner/name'); [] when LOCAL.md gives no
    GitHub name, so gh reads the repo of its working folder, as before the Repos table."""
    return ["-R", repo.github] if repo.github else []


def gh_owner_args(repo):
    """The owner and name variables of a `gh api graphql` call for REPO: its GitHub name, else
    gh's own {owner} and {repo}, filled from the working folder."""
    owner, _, name = (repo.github or "").partition("/")
    if owner and name:
        return ["-f", f"owner={owner}", "-f", f"repo={name}"]  # -f: always a string, even 'true' or '123'
    return ["-F", "owner={owner}", "-F", "repo={repo}"]


def worktree_path(checkout, row):
    """The folder a row's worker runs in: the first path in its Worktree cell (relative to the
    checkout unless absolute), else the checkout."""
    for path in re.findall(r"`([^`\s]*/[^`\s]*)`", row["worktree"]):
        path = path.rstrip("/")
        return path if path.startswith("/") else (f"{checkout}/{path}" if checkout else "")
    return checkout


def _has_relative_worktree(row):
    """True when ROW's Worktree cell names a relative path that cannot be resolved without a checkout."""
    for path in re.findall(r"`([^`\s]*/[^`\s]*)`", (row or {}).get("worktree", "")):
        return not path.rstrip("/").startswith("/")
    return False


def session_cwd(checkout, row, sid):
    """Where to run `claude --resume SID`: the candidate folder whose transcript folder under
    projects_dir() holds SID (Claude Code names it after the path, every other character
    a dash); else the row's worktree."""
    candidates = [worktree_path(checkout, row), checkout]
    for c in candidates:
        if (project_folder(c) / f"{sid}.jsonl").exists():
            return c
    return candidates[0]


TASKS_LINK = re.compile(r"/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/tasks$")


def live_sessions():
    """{session id: pid} for every process that holds its session's tasks folder open (a live
    Claude Code session does: /tmp/claude-*/<project>/<session id>/tasks). Children that hold
    files inside that folder do not count. $BOARD_PROC replaces /proc, for tests."""
    proc = pathlib.Path(os.environ.get("BOARD_PROC", "/proc"))
    found = {}
    for fd_dir in proc.glob("[0-9]*/fd"):
        try:
            fds = list(fd_dir.iterdir())
        except OSError:  # gone, or another user's process
            continue
        for fd in fds:
            try:
                link = os.readlink(str(fd))
            except OSError:  # this fd closed while we looked
                continue
            m = TASKS_LINK.search(link)
            if m:
                found.setdefault(m.group(1), int(fd_dir.parent.name))
    return found


def socket_dir():
    sock = os.environ.get("CLAUDE_CODE_MESSAGING_SOCKET")
    if sock:
        return os.path.dirname(sock)
    if agy.is_agy_session() and not os.environ.get("BOARD_PROC"):
        cand = f"/tmp/cc-socks-{os.getuid()}"
        try:
            st = os.lstat(cand)
            if stat.S_ISDIR(st.st_mode) and st.st_uid == os.getuid():
                return cand
        except OSError:
            pass
    return None


def socket_owners():
    """{folder: pid} for every process that owns a socket beside ours (<pid>.sock), by the folder
    it runs in. A session is here from its start; live_sessions() sees it only once it has
    opened its tasks folder, which a session just woken has not. $BOARD_PROC replaces /proc."""
    sockets = socket_dir()
    proc = pathlib.Path(os.environ.get("BOARD_PROC", "/proc"))
    found = {}
    if sockets and os.path.isdir(sockets):
        for name in sorted(os.listdir(sockets)):
            if name.endswith(".sock") and name[:-5].isdigit():
                try:
                    found.setdefault(os.readlink(str(proc / name[:-5] / "cwd")), int(name[:-5]))
                except OSError:  # no such process, or another user's
                    continue
    return found


def socket_pids():
    """{pid: the folder it runs in, or None} for every socket beside ours (<pid>.sock), each
    pid once: unlike socket_owners(), two processes in one folder are both here."""
    sockets = socket_dir()
    proc = pathlib.Path(os.environ.get("BOARD_PROC", "/proc"))
    found = {}
    if sockets and os.path.isdir(sockets):
        try:
            names = os.listdir(sockets)
        except OSError:
            names = []
        for name in names:
            if name.endswith(".sock") and name[:-5].isdigit():
                try:
                    found[int(name[:-5])] = os.readlink(str(proc / name[:-5] / "cwd"))
                except OSError:
                    found[int(name[:-5])] = None
    return found


def _is_distinct_wt(wt, checkout):
    """True when WT is non-empty and its canonical path differs from CHECKOUT's canonical path."""
    if not wt:
        return False
    if not checkout:
        return True
    return os.path.realpath(agy._fs_path(wt)) != os.path.realpath(agy._fs_path(checkout))


def _wt_contains_checkout(wt, checkout):
    """True when canonical CHECKOUT is equal to or inside canonical WT (so descendant matching on
    WT would match processes running inside CHECKOUT)."""
    if not wt or not checkout:
        return False
    wt_real = os.path.realpath(agy._fs_path(wt))
    chk_real = os.path.realpath(agy._fs_path(checkout))
    return chk_real == wt_real or chk_real.startswith(wt_real.rstrip("/") + "/")


def _socket_owner_in_wt(wt, checkout, owners=None, taken=()):
    """(folder, pid) for a socket-owning process whose canonical cwd is WT or a descendant of WT,
    when WT is distinct from CHECKOUT and does not contain CHECKOUT (both canonicalized via
    realpath). Returns (None, None) when none matches."""
    if not _is_distinct_wt(wt, checkout) or _wt_contains_checkout(wt, checkout):
        return None, None
    wt_real = os.path.realpath(agy._fs_path(wt))
    prefix = wt_real.rstrip("/") + "/"
    if owners is None:
        pairs = [(f, p) for p, f in sorted(socket_pids().items()) if f]
    else:
        pairs = list(owners.items())
    for folder, pid in pairs:
        if pid in taken:
            continue
        f_real = os.path.realpath(agy._fs_path(folder))
        if f_real == wt_real or f_real.startswith(prefix):
            return folder, pid
    return None, None


def listed_sessions():
    """{session id: its entry} for the sessions `claude agents --json` lists: working or waiting
    on input (an idle one is not listed). Empty when the call fails. $BOARD_CLAUDE replaces
    `claude`."""
    try:
        return {a.get("sessionId"): a for a in listings(all_entries=False, empty_ok=True) or []}
    except OSError:
        return {}


# A listed session that no process holds, woken longer ago than this, and with no process with a
# socket in its folder (its Worktree cell's, or the entry's own `cwd`), is a stale entry. A woken
# session holds no tasks folder until its first tool call, but within seconds it has a process
# with a socket in its folder. `startedAt` is the time of the last wake (the minute of each
# `--resume`). On a new machine the listing still carries the old machine's entries, some of
# them `blocked` with no process, and without this rule `alive` would count them live.
STALE_AFTER = datetime.timedelta(minutes=10)
LISTED = {}  # session id -> its `claude agents` entry, for each row liveness() found only listed


def started(entry):
    """When a listing entry's session last started or was woken (`startedAt`, ms), local time;
    None when the entry has no such field."""
    try:
        return datetime.datetime.fromtimestamp(float(entry.get("startedAt")) / 1000).replace(microsecond=0)
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def is_live(how):
    """Does liveness()'s HOW stand for a live session? A stale entry does not."""
    return how in ("tasks", "folder", "listed", "herdr")


def stale_line(name, sid, stop=True):
    """What `alive`, `resume`, `account` and `sweep` print for a stale entry: what lists it and
    the stop line, under the account that lists it (without STOP, no stop line)."""
    e = LISTED.get(sid) or {}
    when = started(e)
    return (f"{name}  stale: `claude agents` lists it {e.get('state', '?')}"
            + (f" (woken {when:%Y-%m-%d %H:%M})" if when else "") + ", but no process on this node "
            "holds it" + (f"; stop the entry: `{claude_line(e.get('_account'))} stop {e.get('id') or sid[:8]}`"
                          if stop else ""))


def _claude_row_liveness(board, r, live, sockets, owners, listed, taken):
    """Claude-only (sid, pid, sock, how) for row R from LIVE (`live_sessions()`), SOCKETS
    (`socket_dir()`), OWNERS (`socket_owners()`), LISTED (`listed_sessions()`), and TAKEN (set of
    already-assigned PIDs), independent of `LOCAL.md` Herdr vendor switches."""
    sid = full_id(r)
    pid = live.get(sid) if sid else None
    how = "tasks" if pid else None
    if sid and not pid:
        try:
            r_co = row_checkout(board, r) or ""
        except SystemExit:
            r_co = ""
        r_co_fs = agy._fs_path(r_co)
        wt = agy._fs_path(worktree_path(r_co, r))
        _, cand = _socket_owner_in_wt(wt, r_co_fs, owners=owners, taken=taken)
        if cand is not None:
            pid, how = cand, "folder"
            taken.add(cand)
        elif sid in listed:
            LISTED[sid] = listed[sid]
            when = started(listed[sid])
            # A process with a socket in the entry's own folder may be this session (one
            # started in a job folder or the checkout, still without its tasks folder):
            # then it stays live, as before.
            held = os.path.realpath(agy._fs_path(listed[sid].get("cwd") or "/nonexistent")) in {
                os.path.realpath(agy._fs_path(f)) for f in owners}
            how = "stale" if when and now() - when > STALE_AFTER and not held else "listed"
    sock = f"{sockets}/{pid}.sock" if pid and sockets else None
    return sid, pid, (sock if sock and os.path.exists(sock) else None), how


def liveness(board, lines):
    """Each Active row as (row, session id or None, pid or None, socket path or None, how).
    how says what showed the session live: "tasks" (its process holds the session's tasks
    folder), "folder" (a process with a socket runs in the row's own worktree), "listed"
    (`claude agents --json` lists it, no process was found, and it was woken less than
    STALE_AFTER ago or its entry gives no time), "stale" (listed, no process, woken longer ago:
    an entry left by a session that ended, as on a new node; not live), or None (dead)."""
    live, sockets = live_sessions(), socket_dir()
    owners, listed, taken = None, None, set(live.values())
    out = []
    for r in active_rows(lines):
        sid = full_id(r)
        if is_herdr_worker(r):  # read through Herdr, never as a Claude session
            out.append((r, sid, None, None, agy_how(r)))
            continue
        if sid and sid not in live and owners is None:
            owners, listed = socket_owners(), listed_sessions()
        _, pid, sock, how = _claude_row_liveness(
            board, r, live, sockets, owners or {}, listed or {}, taken)
        out.append((r, sid, pid, sock, how))
    return out


# Are `- agy workers: on` / `- copilot workers: on` in LOCAL.md? Set once in main(). While a
# vendor's switch is off, read-only and typing verbs do not query Herdr for rows of that vendor:
# such a row is handled as before that vendor existed (vendor_tag and not_built). Destructive
# lifecycle verbs (`retire` and `done`) still check the real vendor and launch record in Herdr
# before removing a worktree or moving a row to DONE.md.
HERDR_VENDORS = ("agy", "copilot")
AGY = {"on": False}
COPILOT = {"on": False}


def is_agy(row):
    """Is ROW an agy worker's row the kit reads through Herdr? Only with agy workers on."""
    return AGY["on"] and vendors.vendor_of(row) == "agy"


def is_copilot(row):
    """Is ROW a copilot worker's row the kit reads through Herdr? Only with copilot workers on."""
    return COPILOT["on"] and vendors.vendor_of(row) == "copilot"


def is_herdr_worker(row):
    """Is ROW a Herdr-pane worker row (`agy` or `copilot`) whose vendor switch is on?"""
    return is_agy(row) or is_copilot(row)


_HERDR_LAUNCH_LOG_RE = re.compile(
    r"^\s*-\s*(?:\d{4}-\d\d-\d\d\s+\d\d:\d\d\s+)?Launched ([A-Za-z0-9][A-Za-z0-9._-]*) \((agy|copilot)\b"
)
_CLAUDE_LAUNCH_LOG_RE = re.compile(
    r"^\s*-\s*(?:\d{4}-\d\d-\d\d\s+\d\d:\d\d\s+)?Launched [^\n,]+, session ([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}), in "
)
_CLAUDE_PENDING_LOG_RE = re.compile(
    r"^\s*-\s*(?:\d{4}-\d\d-\d\d\s+\d\d:\d\d\s+)?Launched [^\n]+\(Claude session ([0-9a-f-]+)\), in "
)
_ROW_CLOSED_LOG_RE = re.compile(
    r"^\s*-\s*(?:\d{4}-\d\d-\d\d\s+\d\d:\d\d\s+)?(?:Retired at|Moved to DONE\.md at)\b"
)


def _herdr_record_identity_problem(rec, rowkey):
    """Identity validation for a non-empty Herdr launch record dict REC belonging to ROWKEY.
    Checks field types (`agy.record_problem`), vendor, row, required valid `name`, and
    `earlier_names` list."""
    prob = agy.record_problem(rec)
    if prob:
        return prob
    if not rec:
        return None
    if rec.get("vendor") is not None and rec.get("vendor") not in HERDR_VENDORS:
        return f"names unknown vendor {rec.get('vendor')!r}"
    if rec.get("row") is not None and rec.get("row") != rowkey:
        return f"names row {rec.get('row')!r}, not {rowkey!r}"
    if not isinstance(rec.get("name"), str) or not agy.NAME.match(rec["name"]):
        return f"holds no valid agent name ({rec.get('name')!r})"
    if agy.is_reserved_record_name(rec["name"]):
        return f"names reserved state {rec['name']!r}"
    earlier = rec.get("earlier_names")
    if earlier is not None:
        if not isinstance(earlier, list) or not all(isinstance(n, str) and agy.NAME.match(n) for n in earlier):
            return "holds an invalid earlier_names list"
        if any(agy.is_reserved_record_name(n) for n in earlier):
            return "names a reserved state in earlier_names"
    return None


def _herdr_live_stop_hint(row_vendor, real_vendor, for_done=False, can_stop=True):
    """Accurate stop guidance for a live Herdr worker when its vendor switch is off, its Model
    cell no longer matches REAL_VENDOR, or its launch record cannot be used by `board.py stop`."""
    if not can_stop:
        return "/exit in its pane" if for_done else "/exit it in its pane first"
    vendor_on = AGY["on"] if real_vendor == "agy" else COPILOT["on"]
    if vendor_on and row_vendor == real_vendor:
        return "`board.py stop`" if for_done else "`board.py stop` it first"
    steps = []
    if not vendor_on:
        steps.append(f"restore `- {real_vendor} workers: on` in LOCAL.md")
    if row_vendor != real_vendor:
        steps.append(f"restore its Model cell to `{real_vendor} ...`")
    restore = " and ".join(steps)
    if for_done:
        return f"/exit in its pane, or {restore} and `board.py stop`"
    return f"/exit it in its pane (or {restore} and `board.py stop` it) first"


def _herdr_missing_record_evidence(row, rowkey, row_v, rec_path, board=None):
    """When `<agy_state>/<rowkey>.json` is absent, check runtime state, staged worktree report
    files, anchored `log/<rowkey>.md` launch entries (since the last Retired/DONE line), and the
    row's Session id cell so a started or replacement Herdr worker without a launch record fails
    closed instead of falling back to ROWKEY."""
    state_ev = None
    if agy.NAME.match(rowkey) and not agy.is_reserved_record_name(rowkey):
        pdir = copilot.plugin_dir(rowkey)
        has_cop_plugin = os.path.lexists(str(pdir / "plugin.json")) or os.path.lexists(str(pdir / "hooks" / "hooks.json"))
        hdir = agy.hooks_dir(rowkey)
        has_agy_state = (os.path.lexists(str(agy.status_path(rowkey))) or bool(agy.ready_left(rowkey))
                         or os.path.lexists(str(hdir)))
        state_ev = "copilot" if has_cop_plugin else ("agy" if has_agy_state else None)

    stage_ev, rwt_disp, last_kind, log_ev, last_claude_sid = None, "", None, None, None
    if board is not None:
        try:
            rco = row_checkout(board, row) or ""
        except SystemExit:
            rco = ""
        rco_fs = agy._fs_path(rco)
        rwt_raw = worktree_path(rco, row)
        rwt_fs = agy._fs_path(rwt_raw)
        rwt_disp = rwt_raw
        if _is_distinct_wt(rwt_fs, rco_fs):
            if os.path.lexists(os.path.join(rwt_fs, copilot.STAGE, "report.json")):
                stage_ev = "copilot"
            elif os.path.lexists(os.path.join(rwt_fs, agy.STAGE, "report.json")):
                stage_ev = "agy"
        lp = log_path(board, rowkey)
        if lp.exists():
            try:
                log_lines = lp.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                log_lines = []
            for line in log_lines:
                if _ROW_CLOSED_LOG_RE.search(line):
                    last_kind, log_ev, last_claude_sid = None, None, None
                    continue
                mh = _HERDR_LAUNCH_LOG_RE.search(line)
                if mh:
                    last_kind, log_ev, last_claude_sid = "herdr", mh.group(2), None
                    continue
                mc = _CLAUDE_LAUNCH_LOG_RE.search(line)
                if mc:
                    last_kind, log_ev, last_claude_sid = "claude", None, mc.group(1)
                    continue
                mp = _CLAUDE_PENDING_LOG_RE.search(line)
                if mp:
                    last_kind, log_ev, last_claude_sid = "claude", None, mp.group(1)

    fix_hint = ("confirm no Herdr agent runs for it in Herdr, then relaunch or remove the "
                "worktree by hand and pass --force to done")
    if state_ev:
        v = row_v if row_v in HERDR_VENDORS else state_ev
        return v, f"no launch record at {rec_path} while {state_ev} runtime state exists for {rowkey}: {fix_hint}"
    if stage_ev:
        v = row_v if row_v in HERDR_VENDORS else stage_ev
        return v, f"no launch record at {rec_path} while staged {stage_ev} files exist in {rwt_disp}: {fix_hint}"
    if last_kind == "herdr" and log_ev:
        v = row_v if row_v in HERDR_VENDORS else log_ev
        reused = ("; if this is a reused row name whose earlier Herdr row was closed with `done`, "
                  "append `- Moved to DONE.md at YYYY-MM-DD HH:MM` to its log"
                  if row_v not in HERDR_VENDORS else "")
        return v, (f"no launch record at {rec_path} for a started {log_ev} row, so its Herdr agent name "
                   f"cannot be verified: {fix_hint}{reused}")
    row_sid = full_id(row)
    claude_matched = bool(last_kind == "claude" and last_claude_sid and (
        (row_sid and (row_sid == last_claude_sid or row_sid.startswith(last_claude_sid)))
        or (not row_sid and len(last_claude_sid) >= 8)
    ))
    if claude_matched:
        if row_v in HERDR_VENDORS:
            shown_id = (row_sid or last_claude_sid)[:8]
            return row_v, (f"no launch record at {rec_path}: {rowkey}'s session {shown_id} was launched as "
                           f"Claude while its Model cell names {row_v}; restore its Model cell to Claude or "
                           f"launch {row_v} first")
        return None, None
    if row_v in HERDR_VENDORS:
        # Never fall back to querying only ROWKEY when a Herdr-vendor row has no launch record:
        # a numbered replacement launched with `-w --row` may still be live even with a blank id.
        return row_v, (f"no launch record at {rec_path} for {row_v} row {rowkey}, so its Herdr agent name "
                       f"cannot be verified: {fix_hint}")
    return None, None


def real_herdr_info(row, board=None):
    """(is_herdr, vendor, wname, rec, rec_problem) for ROW, resolved from the row's Model cell,
    any launch record at agy.record_path(rowkey), runtime state, staged worktree report files,
    and anchored launch log history, regardless of LOCAL.md's vendor switches. Used by `retire`
    and `done` so turning a vendor switch off, deleting a record, or editing a Model cell never
    hides a live Herdr worker."""
    rowkey = key(row["session"])
    row_v = vendors.vendor_of(row)
    reserved = agy.is_reserved_record_name(rowkey)
    rec_path = agy.record_path(rowkey)
    has_rec = (not reserved) and os.path.lexists(str(rec_path))
    if not has_rec:
        ev_v, rec_prob = _herdr_missing_record_evidence(row, rowkey, row_v, rec_path, board=board)
        if ev_v is None:
            return False, None, None, {}, None
        return True, ev_v, rowkey, {}, rec_prob
    rec = {}
    rec_problem = None
    if os.path.islink(str(rec_path)):
        rec_problem = f"its launch record {rec_path} is a symlink"
    else:
        rec = agy.read_json(rec_path)
        if not rec:
            rec_problem = f"its launch record {rec_path} could not be read"
        else:
            id_prob = _herdr_record_identity_problem(rec, rowkey)
            if id_prob:
                rec_problem = f"its launch record {rec_path} cannot be used ({id_prob})"
    rec_v = rec.get("vendor") if isinstance(rec, dict) and rec.get("vendor") in HERDR_VENDORS else (
        "agy" if rec else None)
    vendor = rec_v or (row_v if row_v in HERDR_VENDORS else "agy")
    rec_name = (rec.get("name") if isinstance(rec, dict) and isinstance(rec.get("name"), str)
                and agy.NAME.match(rec["name"]) else None)
    wname = rec_name or rowkey
    return True, vendor, wname, rec, rec_problem


def real_herdr_check(row, board=None):
    """(is_herdr, vendor, wname, state, why) for ROW regardless of LOCAL.md vendor switches.
    state is 'herdr' (live in Herdr), 'unknown' (outside Herdr, Herdr unreachable, missing/bad
    launch record, or unexpected Herdr agent entry), or None (confirmed `agent_not_found`)."""
    is_h, vendor, wname, _, rec_problem = real_herdr_info(row, board=board)
    if not is_h:
        return False, None, None, None, None
    if rec_problem:
        return True, vendor, wname, "unknown", rec_problem
    if os.environ.get("HERDR_ENV") != "1":
        return True, vendor, wname, "unknown", "run this inside Herdr"
    a, why = agy.find(wname)
    if a is None:
        return True, vendor, wname, "unknown", agy.unread(why)
    if a == {}:
        return True, vendor, wname, None, None
    if a.get("agent") in HERDR_VENDORS:
        return True, a.get("agent"), wname, "herdr", None
    return True, vendor, wname, "unknown", f"Herdr lists agent {wname} with unexpected kind {a.get('agent')!r}"


def _claude_meta_sid(rowkey, require_row=False):
    """Validated full UUID `session_id` from `<runtime_state>/claude-hooks/<rowkey>.meta.json`, or None.
    When REQUIRE_ROW is True (required for destructive `claude rm` ownership), the metadata's
    `row` field must explicitly equal ROWKEY; when False (conservative liveness checks), an
    absent/null `row` is also accepted."""
    if not agy.MAILBOX_NAME.match(rowkey):
        return None
    meta = agy.read_claude_meta(rowkey)
    if not isinstance(meta, dict):
        return None
    if require_row:
        if meta.get("row") != rowkey:
            return None
    elif meta.get("row") not in (None, rowkey):
        return None
    msid = meta.get("session_id")
    return msid if isinstance(msid, str) and FULL_ID.fullmatch(msid) else None


def _row_claude_sids(row, require_row=False):
    """Ordered unique full Claude session IDs established for ROW: `full_id(row)` and any valid
    `session_id` recorded in its Claude hook metadata."""
    sids = []
    for cand in (full_id(row), _claude_meta_sid(key(row["session"]), require_row=require_row)):
        if cand and cand not in sids:
            sids.append(cand)
    return sids


def _row_has_claude_evidence(row, is_h, h_rec, wt_fs, checkout_fs, how=None):
    """True when ROW should be checked against Claude sessions (and cleaned up via claude_forget),
    even if its Model cell names a Herdr vendor or an old stopped Herdr launch record exists.
    Avoids invoking `claude` on pure Herdr rows whose Session id matches their launch record (or is blank)."""
    rowkey = key(row["session"])
    row_v = vendors.vendor_of(row)
    sid = full_id(row)
    rec_sid = ((h_rec.get("session_id") or h_rec.get("conversation"))
               if isinstance(h_rec, dict) and is_h else None)
    has_meta = bool(agy.MAILBOX_NAME.match(rowkey) and os.path.lexists(str(agy.claude_meta_path(rowkey))))
    if has_meta:
        return True
    sids = _row_claude_sids(row)
    if sids:
        live = live_sessions()
        if any(s in live for s in sids):
            return True
    if _socket_owner_in_wt(wt_fs, checkout_fs)[1] is not None:
        return True
    if is_h and sid and rec_sid and sid != rec_sid:
        return True
    if row_v not in HERDR_VENDORS:
        return not is_h or (how is None and (not rec_sid or sid != rec_sid))
    return False


def vendor_stage(vendor):
    return copilot.STAGE if vendor == "copilot" else agy.STAGE


def vendor_label(vendor):
    return f"{vendor} worker"


def vendor_tag(row):
    """' [agy]' after a row's name in alive and sweep lines when its vendor is not claude, and
    ' [refused]' for a claude row whose Model cell launch would refuse (`codex x`, `gpt5`,
    `claude gemini-2.5`): neither gets a Claude command."""
    v = vendors.vendor_of(row)
    if v != "claude":
        return f" [{v}]"
    return " [refused]" if vendors.refusal(row.get("model", "")) else ""


def not_built(row):
    """What `alive`, `resume` and `account` print in place of a Claude command for a row whose
    vendor is not claude or whose Model cell launch would refuse, or "" for a Claude row."""
    v = vendors.vendor_of(row)
    if v != "claude":
        return f"not built yet for {v}: no command for it here"
    no = vendors.refusal(row.get("model", ""))
    return f"not built: {no}; no command for it here" if no else ""


def state_word(row):
    m = re.match(r"`?([a-z][a-z-]*)", row["state"].strip().lower())
    return m.group(1) if m else ""


def own_account_line():
    """Print a line when this shell (the orchestrator's) runs under another account than LOCAL.md
    names; `alive` and `check` both run it, so the sweep and the pre-clear check see it. Skipped
    inside an agy orchestrator session (which has no Claude account of its own)."""
    if agy.is_agy_session():
        return
    own = os.environ.get("CLAUDE_CONFIG_DIR") or default_folder()
    if ACCOUNT["folder"] and not same_folder(own, ACCOUNT["folder"]):
        print(f"Account: this session runs under {own}, but account.env names {ACCOUNT['folder']}. "
              "Restart it under that account (COMMANDS.md, Switch the account).")


def alive(board, lines):
    own_account_line()
    rows = liveness(board, lines)
    # Only a running row must have a process: the daemon stops idle sessions by itself.
    # Herdr-pane worker rows (agy, copilot) do not count here: the line is about the Claude daemon.
    expected = [x for x in rows if x[1] and state_word(x[0]) == "running" and x[4] != "unknown"
                and not is_herdr_worker(x[0])]
    dead = [x for x in expected if not is_live(x[4])]
    if expected and len(dead) * 2 > len(expected):
        print(f"MOST WORKERS ARE DEAD ({len(dead)} of {len(expected)} running rows): the daemon "
              "probably restarted. See COMMANDS.md, After a daemon restart; `board.py resume` prints "
              "the wake commands.")
    if not socket_dir() and not agy.is_agy_session():
        print("CLAUDE_CODE_MESSAGING_SOCKET is not set here: no socket addresses.")
    listed = listed_sessions() if any(is_live(x[4]) and not is_herdr_worker(x[0]) for x in rows) else {}

    def prompt(r, sid):
        where = None if is_herdr_worker(r) else prompt_open(r, sid, listed)
        return f"  A PERMISSION PROMPT IS OPEN ({where}): the owner's to answer" if where else ""
    for r, sid, pid, sock, how in rows:
        name = key(r["session"]) + vendor_tag(r)
        if is_herdr_worker(r):
            print(f"{name}  {agy_alive_line(r)}")
        elif not sid:
            print(f"{name}  unknown (no session id in the row)")
        elif pid:
            runs_under = process_account(pid)
            other = ACCOUNT["folder"] and runs_under and not same_folder(runs_under, ACCOUNT["folder"])
            print(f"{name}  live  pid {pid}  " + (f"uds:{sock}" if sock else "no socket")
                  + ("" if how == "tasks" else "  (found by its folder)")
                  + (f"  <- runs under {runs_under}, not the account account.env names" if other else "")
                  + prompt(r, sid))
        elif how == "listed":
            print(f"{name}  live  (listed by `claude agents`; no process found, so no address)" + prompt(r, sid))
        elif how == "stale":
            print(stale_line(name, sid) if not not_built(r) else f"{stale_line(name, sid, stop=False)}; {not_built(r)}")
        else:
            word = state_word(r)
            print(f"{name}  dead" + ("  <- the row says running" if word == "running"
                                     else f" (row says {word or 'nothing'})"))


def resume(board, lines, args):
    checkout = main_checkout(board) or "<Main checkout>"
    node, here = local_value(board, "Node"), socket.gethostname().split(".")[0]
    message = '"<message>"'
    if args[:1] == ["--message-file"]:
        message = '"$(cat {})"'.format(shlex.quote(str(pathlib.Path(args[1]).resolve())))
    print(f"LOCAL.md node: {node or 'not recorded'}; this host: {here}")
    # A session the account has never run keeps no saved options there: woken under it, it
    # comes back without Remote Control and at the default effort. Passing flags with --resume
    # starts a copy instead. A "/remote-control" wake prompt can stop at a dialog and hang the
    # wake, so the wake is the plain one and Remote Control is turned on by hand when wanted.
    current = None
    if len(account_folders()) > 1:
        listed = listings(folders=[ACCOUNT["folder"]], empty_ok=True)
        if listed is None:
            print(f"`claude agents --all --json` failed under {ACCOUNT['folder']}: which sessions are new "
                  "to this account is not known, so every line is the plain one (COMMANDS.md, Switch "
                  "the account, for a session new to it)")
        else:
            current = [a.get("sessionId") for a in listed]
    problems = []
    for r, sid, pid, _, how in liveness(board, lines):
        name = key(r["session"]) + vendor_tag(r)
        r_co = checkout
        repo_err = None
        try:
            r_co = row_checkout(board, r, strict=True) or checkout
        except SystemExit as e:
            repo_err = str(e.code)
        # not_built() is a line of text for every row that is not Claude's, an agy row too: no
        # cold-cache forecast (a Claude transcript read) is made for one.
        forecast = None if is_live(how) or not_built(r) else drop_forecast(sid)
        if is_herdr_worker(r):  # no Claude check; not read is not dead
            if how != "herdr" and repo_err:
                print(f"{name}: not woken: {repo_err}")
                problems.append(repo_err)
                continue
            print(f"{name}: " + ("live in Herdr; not woken" if how == "herdr" else
                                 agy_unread(r) if how == "unknown" else
                                 f"`board.py wake {key(r['session'])}` (inside Herdr)"))
        elif pid:
            print(f"{name}: live (pid {pid}); not woken")
        elif how == "listed":
            print(f"{name}: live (listed by `claude agents`); not woken")
        elif not_built(r):  # another vendor's row: no `claude --resume` line
            print(f"{stale_line(name, sid, stop=False)}; not woken: {not_built(r)}" if how == "stale"
                  else f"{name}: not woken: {not_built(r)}")
        elif repo_err:
            if how == "stale":
                print(f"{stale_line(name, sid)}; not woken: {repo_err}")
            else:
                print(f"{name}: not woken: {repo_err}")
            problems.append(repo_err)
            continue
        elif how == "stale":
            print(f"{stale_line(name, sid)}; then wake it:")
            print(f"{name}: (cd {shlex.quote(session_cwd(r_co, r, sid))} && {claude_line()} --bg --resume {sid} {message})")
        elif sid and current is not None and sid not in current:
            print(f"{name}: (cd {shlex.quote(session_cwd(r_co, r, sid))} && {claude_line()} --bg --resume {sid} {message})"
                  "\n  new to this account: it comes back without Remote Control and at the account's "
                  f"default effort. For Remote Control, type /remote-control {name} in it "
                  f"(`{claude_line()} attach {sid[:8]}`; one dialog, Continue). Never send it /effort: "
                  "that sets the default for every session")
        elif sid:
            print(f"{name}: (cd {shlex.quote(session_cwd(r_co, r, sid))} && {claude_line()} --bg --resume {sid} {message})")
        else:
            print(f"{name}: no session id in the row (COMMANDS.md says where to find it)")
        if forecast:
            print(forecast)
    if problems:
        sys.exit("\n".join(problems))


CONTEXT_LIMIT = 400000  # tokens; past this a session hands off (workers) or suggests a clear

# Words read at every start (the skill's step 2): LOCAL.md, `board.py show --start`, and
# CHARTER.md. COMMANDS.md (read on demand by section) and BRIEF_RULES.md (read by `board.py brief`)
# stay out of a start. Limits: LOCAL.md 5,000 (lowered from 6,500 as an intentional warning — never
# a refusal — nudging unmigrated state folders with large brief rules toward BRIEF_RULES.md),
# show --start 1,500 (replaces full BOARD.md's 4,500), CHARTER.md 3,500; total 9,500 (down from
# 19,000). A warning, never a refusal.
START_LIMITS = (("LOCAL.md", "state", 5000), ("CHARTER.md", "kit", 3500))
START_VIEW_LIMIT = 1500
START_TOTAL = 9500


def start_reading(board):
    """One line with the words read at a start (LOCAL.md, `show --start`, CHARTER.md), and a
    warning per limit passed (plus leftover 'Briefs also carry' notes beside BRIEF_RULES.md)."""
    kit = pathlib.Path(local_value(board, "Kit") or pathlib.Path(__file__).resolve().parent)
    sizes, warn, counts = [], [], []
    for name, where, limit in START_LIMITS:
        path = board.parent / name if where == "state" else kit / name
        try:
            n = len(path.read_text(encoding="utf-8").split())
        except OSError:
            continue
        sizes.append(f"{name} {n:,}")
        counts.append(n)
        if n > limit:
            warn.append(f"Warning: {name} is {n:,} words, past its {limit:,}: "
                        + ("move brief rules to BRIEF_RULES.md, or dated notes or a topic to a "
                           "file of its own behind a pointer that says when to read it."
                           if name == "LOCAL.md" else
                           "a kit file: propose the cut to the owner."))
    try:
        view_words = len("\n".join(format_show_start(board.read_text(encoding="utf-8").split("\n"))).split())
    except (OSError, StopIteration, IndexError, ValueError):
        view_words = None
    if view_words is not None:
        at = 1 if sizes and sizes[0].startswith("LOCAL.md ") else 0
        sizes.insert(at, f"show --start {view_words:,}")
        counts.append(view_words)
        if view_words > START_VIEW_LIMIT:
            warn.append(f"Warning: show --start is {view_words:,} words, past its "
                        f"{START_VIEW_LIMIT:,}: move finished rows off BOARD.md (board.py retire, done).")
    if (board.parent / BRIEF_RULES_FILE).exists():
        ignored = local_carry_count(board)
        if ignored:
            warn.append(f"Warning: {BRIEF_RULES_FILE} exists, so {ignored} '{CARRY}' note(s) in "
                        f"LOCAL.md are ignored: move them to {BRIEF_RULES_FILE}.")
    total = sum(counts)
    if total > START_TOTAL:
        warn.append(f"Warning: the start reading holds {total:,} words, past {START_TOTAL:,}.")
    return [f"Start reading: {total:,} words ({', '.join(sizes)})."] + warn


def projects_dir():
    """Where transcripts are: $BOARD_PROJECTS, else the account's projects folder."""
    folder = ACCOUNT["folder"] or str(pathlib.Path.home() / ".claude")
    return pathlib.Path(os.environ.get("BOARD_PROJECTS", os.path.join(agy._fs_path(folder), "projects")))


def project_folder(path):
    """The transcript folder Claude Code uses for a session started in PATH."""
    return projects_dir() / re.sub(r"[^A-Za-z0-9]", "-", agy.normalize_utf8_text(str(path)))


def transcript(sid):
    """The largest transcript file of session SID in projects_dir(), or None."""
    files = []
    for p in projects_dir().glob(f"*/{sid}.jsonl"):
        try:
            files.append((p.stat().st_size, p))
        except OSError:
            continue
    files.sort(key=lambda item: item[0], reverse=True)
    return files[0][1] if files else None


def context_size(path):
    """(tokens, local time) of the last main-thread assistant turn in a transcript: its input,
    cache read and cache write tokens, which is the context it ran with. (None, None) if none."""
    size = path.stat().st_size
    with path.open("rb") as fh:
        fh.seek(max(0, size - 8000000))
        tail = fh.read().decode("utf-8", "ignore").split("\n")
    tokens, when = None, None
    for line in tail:
        if '"usage"' not in line:
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") != "assistant" or d.get("isSidechain"):
            continue
        u = (d.get("message") or {}).get("usage") or {}
        t = sum(u.get(k, 0) for k in ("input_tokens", "cache_read_input_tokens",
                                      "cache_creation_input_tokens"))
        if t and d.get("timestamp"):
            utc = datetime.datetime.strptime(d["timestamp"][:19], "%Y-%m-%dT%H:%M:%S")
            tokens = t
            when = datetime.datetime.fromtimestamp(calendar.timegm(utc.timetuple()))
    return tokens, when


def raw_derived_sessions(path):
    """Raw `sessions` list from PATH's top-level `derived-from` entry (first 50 lines), or None."""
    try:
        with path.open(encoding="utf-8", errors="ignore") as fh:
            for n, line in enumerate(fh):
                if n > 50:
                    break
                if '"derived-from"' not in line:
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(d, dict) or d.get("type") != "derived-from":
                    continue
                sessions = d.get("sessions")
                return sessions if isinstance(sessions, list) else None
    except OSError:
        return None
    return None


def derived_entries(path):
    """[(old_session_id, via), ...] from a transcript's top-level `derived-from` entry (first 50
    lines), keeping only valid FULL_ID session ids."""
    sessions = raw_derived_sessions(path)
    if not sessions:
        return []
    out = []
    for x in sessions:
        if isinstance(x, dict) and isinstance(x.get("id"), str) and FULL_ID.fullmatch(x["id"]):
            out.append((x["id"], x.get("via")))
    return out


def cleared_from(path):
    """The session ids a transcript says it was started from by a /clear: its "derived-from"
    entry, near the top, lists them with "via": "clear"."""
    return [sid for sid, via in derived_entries(path) if via == "clear"]


def after_clears(sid, seen=None):
    """(session id, number of /clear steps) of the newest transcript reached from SID by
    following "derived-from ... via clear" links forward: a /clear keeps the process and its
    tasks folder but starts a new transcript. A fork repeats its parent's link, so a link can
    branch: every branch is followed and the newest end wins. (SID, 0) when none follows."""
    seen = seen if seen is not None else {sid}
    path = transcript(sid)
    if not path:
        return sid, 0
    later = [f for f in path.parent.glob("*.jsonl")
             if f.stem not in seen and FULL_ID.fullmatch(f.stem) and f.stat().st_mtime >= path.stat().st_mtime]
    ends = [(sid, 0)]
    for f in later:
        if sid in cleared_from(f):
            seen.add(f.stem)
            end, steps = after_clears(f.stem, seen)
            ends.append((end, steps + 1))
    return max(ends, key=lambda e: (transcript(e[0]).stat().st_mtime if transcript(e[0]) else 0, e[1]))


AGY_ADDR = re.compile(r"^agy:([A-Za-z0-9_-]{1,64})\s*$")
AGY_VENDOR_LINE = re.compile(r"^orchestrator vendor:[ \t]*(\S+)[ \t]*$", re.M)
AGY_CONV_LINE = re.compile(r"^agy conversation:[ \t]*(\S+)[ \t]*$", re.M)
AGY_PID_LINE = re.compile(r"^agy pid:[ \t]*(\S+)[ \t]*$", re.M)


def parse_address(board):
    """Structured read of ADDRESS beside BOARD: dict with `line1`, `vendor` ('claude'|'agy'|None),
    `conv` (agy conversation id or None), and `pid_stamp` ((int pid, str|None start) or None)."""
    address = board.parent / "ADDRESS"
    if not address.exists():
        return {"line1": "", "vendor": None, "conv": None, "pid_stamp": None}
    held = address.read_text(encoding="utf-8", errors="replace")
    line1 = held.split("\n", 1)[0].strip()
    m_uds = re.match(r"uds:.*/(\d+)\.sock\s*$", line1)
    if m_uds:
        return {"line1": line1, "vendor": "claude", "conv": None, "pid_stamp": (int(m_uds.group(1)), None)}
    m_agy = AGY_ADDR.match(line1)
    m_vendor = AGY_VENDOR_LINE.search(held)
    if m_agy or (m_vendor and m_vendor.group(1).lower() == "agy"):
        m_conv = AGY_CONV_LINE.search(held)
        conv = (m_conv.group(1) if m_conv and agy.SESSION_ID.match(m_conv.group(1)) else
                m_agy.group(1) if m_agy else None)
        m_pid = AGY_PID_LINE.search(held)
        pm = agy.PID_STAMP.match(m_pid.group(1)) if m_pid else None
        pid_stamp = (int(pm.group(1)), pm.group(2)) if pm else None
        return {"line1": line1, "vendor": "agy", "conv": conv, "pid_stamp": pid_stamp}
    return {"line1": line1, "vendor": None, "conv": None, "pid_stamp": None}


def address_is_agy(board):
    """True when ADDRESS beside BOARD names an agy orchestrator."""
    return parse_address(board)["vendor"] == "agy"


def own_session(board, row_ids):
    """The orchestrator's own session id and how it was found: the process that owns the socket
    named in ADDRESS, then forward through each /clear to its newest transcript; else the newest
    transcript in the orchestrator folder's project folder that is no Active row's. (None, reason)
    when neither finds one."""
    address = board.parent / "ADDRESS"
    if address.exists():
        m = re.match(r"uds:.*/(\d+)\.sock\s*$", address.read_text(encoding="utf-8").split("\n")[0])
        if m:
            held = [sid for sid, pid in live_sessions().items() if pid == int(m.group(1))]
            ends = [after_clears(sid) for sid in held]
            ends = [(sid, steps) for sid, steps in ends if transcript(sid)] or ends
            if ends:
                sid, steps = max(ends, key=lambda e: transcript(e[0]).stat().st_mtime if transcript(e[0]) else 0)
                how = f"by the process of the ADDRESS socket (pid {m.group(1)})"
                if steps:
                    how += (f", then {steps} /clear link(s) forward to its newest transcript (the process "
                            "still holds the first session's tasks folder)")
                return sid, how
    folder = orchestrator_folder(board)
    if folder:
        files = [p for p in project_folder(folder).glob("*.jsonl")
                 if FULL_ID.fullmatch(p.stem) and p.stem not in row_ids]
        if files:
            newest = max(files, key=lambda p: p.stat().st_mtime)
            return newest.stem, ("by the newest transcript of the orchestrator folder's project folder "
                                 "(ADDRESS names no live process; check it is this session)")
    return None, "no ADDRESS process and no transcript in the orchestrator folder's project folder"


def context(board, lines):
    """Each Active row's context in tokens, its last turn and minutes idle; then this
    orchestrator's own."""
    entries, (sid, found) = context_entries(board, liveness(board, lines))
    print("%-28s %-5s %9s %9s %8s" % ("session", "live", "context", "last turn", "idle min"))
    for name, live, sid_, missing, tokens, when, pct in entries:
        if missing:
            print("%-28s %-5s %s" % (name, live, missing))
            continue
        idle = max(0, int((now() - when).total_seconds() // 60)) if when else ""
        mark = f"  past {CONTEXT_LIMIT // 1000}k" if (tokens or 0) > CONTEXT_LIMIT else ""
        if pct is not None:
            mark += f" ({pct:.0f}% of its window)" if mark else f"  ({pct:.0f}% of its window)"
        print("%-28s %-5s %9s %9s %8s%s" % (
            name, live, format(tokens or 0, ","), when.strftime("%H:%M") if when else "-", idle, mark))
    print(f"Orchestrator session {sid[:8] if sid else 'not found'}: found {found}.")


def context_entries(board, rows):
    """([(name, live yes/no/?, session id, why there is no size or None, tokens, last turn, the
    percent of its window an agy row uses or None)], (the orchestrator's own session id, how it
    was found)), the orchestrator last. ROWS is liveness()'s."""
    out = []

    def entry(name, live, sid):
        path = transcript(sid) if sid else None
        if not path:
            out.append((name, live, sid, "no session id" if not sid else "no transcript", None, None, None))
            return
        tokens, when = context_size(path)
        out.append((name, live, sid, None, tokens, when, None))

    for r, sid, pid, _, how in rows:
        if is_agy(r):
            tokens, pct = agy.context_usage(agy.status(agy_worker(r)[0]))
            ok = tokens is not None
            miss = None if ok else ("no window size in agy status" if pct is not None else "no agy status file")
            out.append((key(r["session"]), "yes" if is_live(how) else "?" if how == "unknown" else "no", sid,
                        miss, tokens, None, pct if ok else None))
            continue
        if is_copilot(r):
            _, rec = agy_worker(r)
            csid = agy_conversation(r, rec)
            tokens, pct = copilot.context_usage(csid) if csid else (None, None)
            ok = tokens is not None
            miss = None if ok else ("no copilot session id" if not csid else "no copilot events.jsonl usage")
            out.append((key(r["session"]), "yes" if is_live(how) else "?" if how == "unknown" else "no", csid,
                        miss, tokens, None, pct if ok else None))
            continue
        entry(key(r["session"]), "yes" if is_live(how) else "no", sid)
    if agy.is_agy_session() or address_is_agy(board):
        info = parse_address(board)
        expected_conv = (os.environ.get("ANTIGRAVITY_CONVERSATION_ID")
                         if agy.is_agy_session() else None) or info["conv"]
        st = agy.status(agy.ORCHESTRATOR)
        st_conv = st.get("conversation_id") if isinstance(st, dict) else None
        if st and expected_conv and isinstance(st_conv, str) and st_conv and st_conv != expected_conv:
            miss = f"agy status file is for another conversation ({st_conv[:8]})"
            tokens, pct = None, None
            sid = expected_conv
        else:
            tokens, pct = agy.context_usage(st)
            ok = tokens is not None
            miss = None if ok else ("no window size in agy status" if pct is not None else "no agy status file")
            sid = (st_conv if isinstance(st_conv, str) and st_conv else None) or expected_conv
        live = "yes" if (agy.is_agy_session() or address_pid(board)) else "?"
        out.append(("(this orchestrator)", live, sid, miss, tokens, None, pct if tokens is not None else None))
        return out, (sid, f"from agy status file ({agy.status_path(agy.ORCHESTRATOR).name})")
    own = own_session(board, {x[1] for x in rows if x[1]})
    entry("(this orchestrator)", "yes" if own[0] else "?", own[0])
    return out, own


def full_id(row):
    """The row's full session id; else a short id (8 hex) in the id or State cell, expanded
    from the transcript file names in projects_dir() when exactly one matches."""
    m = FULL_ID.search(row["id"])
    if m:
        return m.group(0)
    short = re.search(r"\b[0-9a-f]{8}\b", row["id"] + " " + row["state"])
    if short:
        found = {p.stem for p in projects_dir().glob(f"*/{short.group(0)}-*.jsonl")
                 if FULL_ID.fullmatch(p.stem)}
        if len(found) == 1:
            return found.pop()
    return None


INBOX_HEADING = re.compile(r"## (\d{4}-\d{2}-\d{2} \d{2}:\d{2})")


def inbox_files(board):
    """Sorted list of worker inbox files: inbox/*.md beside BOARD, INBOX_*.md in linked worktrees,
    and INBOX_<row>.md in any Active row's own worktree/job folder distinct from its checkout."""
    files = sorted((board.parent / "inbox").glob("*.md"))
    seen = {os.path.realpath(str(f)) for f in files}
    try:
        checkouts = []
        mc = main_checkout(board)
        if mc:
            checkouts.append(mc)
        for repo in repos_table(board):
            if repo.checkout:
                nc = os.path.normpath(repo.checkout)
                if nc not in checkouts:
                    checkouts.append(nc)
    except SystemExit:
        checkouts = []
    for co in checkouts:
        co_fs = agy._fs_path(co)
        for f in sorted(pathlib.Path(co_fs).glob(".claude/worktrees/*/INBOX_*.md")):
            rp = os.path.realpath(str(f))
            if rp not in seen:
                seen.add(rp)
                files.append(f)
    try:
        b_lines = board.read_text(encoding="utf-8", errors="replace").split("\n")
        rows = active_rows(b_lines)
    except (OSError, IndexError, ValueError, StopIteration):
        rows = []
    for r in rows:
        try:
            r_co = row_checkout(board, r) or ""
        except SystemExit:
            r_co = ""
        r_co_fs = agy._fs_path(r_co)
        wt = agy._fs_path(worktree_path(r_co, r))
        if not wt or (r_co_fs and os.path.realpath(wt) == os.path.realpath(r_co_fs)) or not os.path.isdir(wt):
            continue
        for cand in sorted(pathlib.Path(wt).glob("INBOX_*.md")):
            if cand.is_file():
                rp = os.path.realpath(str(cand))
                if rp not in seen:
                    seen.add(rp)
                    files.append(cand)
    return files


def _entry_wakes_notice(first_line):
    """True when an inbox entry's first non-empty line should wake `wait-notice` (DECISION,
    BLOCKED, DONE, or untagged — everything except a plain UPDATE entry)."""
    parts = (first_line or "").strip().split(None, 1)
    if not parts:
        return False
    return parts[0].upper() != "UPDATE"


def _read_inbox_entries_with_inodes(board, seen=None, seen_inodes=None):
    base = dict(seen) if isinstance(seen, dict) else {}
    base_ino = dict(seen_inodes) if isinstance(seen_inodes, dict) else {}
    read_cursors = {}
    entries = []
    for f in inbox_files(board):
        norm = agy._norm_path(f)
        snap_off = base.get(norm)
        prev = snap_off if isinstance(snap_off, int) else 0
        prev_ino = base_ino.get(norm)
        try:
            with open(str(f), "rb") as fh:
                st = os.fstat(fh.fileno())
                size = st.st_size
                ino = st.st_ino
                inode_changed = (prev_ino is not None and ino != prev_ino)
                start = 0 if (size < prev or inode_changed) else prev
                if size == start:
                    read_cursors[norm] = (snap_off, prev_ino, start, start, ino)
                    continue
                fh.seek(start)
                raw = fh.read(size - start)
        except OSError:
            continue
        read_cursors[norm] = (snap_off, prev_ino, start, start + len(raw), ino)
        chunk = raw.decode("utf-8", "replace")
        cur = None
        for line in chunk.splitlines() + ["## end"]:
            if line.startswith("## "):
                if cur:
                    first = cur[1] if len(cur) > 1 else ""
                    if first:
                        entries.append((f, cur[0], first, _entry_wakes_notice(first)))
                cur = None if line == "## end" else [line[3:].strip()]
            elif line.strip():
                if cur is None:
                    cur = ["(no heading)", line.strip()[:160]]
                elif len(cur) == 1:
                    cur.append(line.strip()[:160])
    return entries, read_cursors


def unread_inbox_entries(board, seen=None):
    """Read new bytes past SEEN (`{norm_path: byte_offset}`; None means from 0) across all
    inbox_files(board). Returns ([(path, heading, first_line, wakes_notice)], new_offsets). Files
    that shrank below their saved offset or changed inode are read from 0; new_offsets records
    exact bytes read."""
    base_seen = dict(seen) if isinstance(seen, dict) else {}
    seen_inodes = agy.read_inbox_inodes(board) if base_seen else {}
    entries, read_cursors = _read_inbox_entries_with_inodes(board, base_seen, seen_inodes)
    offsets = dict(base_seen)
    for norm, cur in read_cursors.items():
        offsets[norm] = cur[3]
    return entries, offsets


def _backfill_inbox_inodes(board, seen=None):
    """Migrate legacy offset-only `inbox-seen.json` entries under `.inbox-seen.lock`: record current
    inodes for surviving paths lacking an inode entry, and drop legacy offset-only entries for
    files confirmed missing (`FileNotFoundError`), scanning under the lock so competing migrators
    cannot interleave `stat()` and cursor updates."""
    if seen is None:
        cur_seen, cur_inodes = agy.read_inbox_state(board)
    else:
        cur_seen, cur_inodes = seen, agy.read_inbox_inodes(board)
    if not cur_seen:
        return
    if any(norm not in cur_inodes for norm in cur_seen):
        agy.migrate_inbox_inodes(board)


def init_inbox_seen(board):
    """Snapshot current byte sizes and inodes of inbox_files(board) into inbox-seen.json if not yet
    initialized for this board; backfill missing inodes for legacy offset-only cursors without
    changing saved offsets."""
    existing = agy.read_inbox_seen(board)
    if existing is not None:
        try:
            _backfill_inbox_inodes(board, existing)
        except OSError as e:
            print(f"warning: inbox cursor migration skipped ({e})", file=sys.stderr)
        return
    offsets, inodes = {}, {}
    for f in inbox_files(board):
        try:
            st = f.stat()
            norm = agy._norm_path(f)
            offsets[norm] = st.st_size
            inodes[norm] = st.st_ino
        except OSError:
            continue
    try:
        agy.write_inbox_seen(board, offsets, inodes=inodes, if_absent=True)
    except OSError as e:
        print(f"warning: could not initialize inbox cursor ({e})", file=sys.stderr)


def inbox(board, git, args):
    """Print inbox entries whose heading time is at or after --since or the last board commit,
    or (--ack) print entries unread since inbox-seen.json and advance the cursor."""
    if args == ["--ack"]:
        try:
            _backfill_inbox_inodes(board)
        except OSError as e:
            sys.exit(f"Could not lock or migrate inbox cursor ({e}).")
        seen, seen_inodes = agy.read_inbox_state(board)
        entries, read_cursors = _read_inbox_entries_with_inodes(board, seen or {}, seen_inodes)
        for f, heading, first, _ in entries:
            print(f"{f}\n  {heading}\n  {first}")
        sys.stdout.flush()
        try:
            agy.update_inbox_seen(board, read_cursors)
        except OSError as e:
            sys.exit(f"Could not lock or update inbox cursor ({e}).")
        if entries:
            print(f"Acknowledged {len(entries)} unread inbox entry(ies).")
        else:
            print("No unread inbox entries.")
        return
    if args[:1] == ["--since"] and len(args) == 2:
        since = datetime.datetime.strptime(args[1], "%Y-%m-%d %H:%M")
    elif not args:
        since = last_board_commit(board, git)
    else:
        sys.exit('inbox [--since "YYYY-MM-DD HH:MM" | --ack]')
    print(f"Inbox entries from {since:%Y-%m-%d %H:%M} on:")
    entries = inbox_entries(board, since)
    for f, heading, first in entries:
        print(f"{f}\n  {heading}\n  {first}")
    print(f"{len(entries)} entries.")


def last_board_commit(board, git):
    """The local minute of the last commit that changed BOARD.md."""
    stamp = subprocess.check_output(git + ["log", "-1", "--format=%ct", "--", board.name])
    return datetime.datetime.fromtimestamp(int(stamp)).replace(second=0, microsecond=0)


def inbox_entries(board, since):
    """[(file, heading, its first line, up to 160 characters)] of every inbox entry whose heading
    time is at or after SINCE: inbox/*.md here, and INBOX_*.md at each worktree's root."""
    out = []
    for f in inbox_files(board):
        entry = None
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines() + ["## end"]:
            if line.startswith("## "):
                if entry:
                    out.append((f, entry[0], entry[1] if len(entry) > 1 else ""))
                m = INBOX_HEADING.match(line)
                entry = None
                if m and datetime.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M") >= since:
                    entry = [line[3:]]
            elif entry is not None and line.strip() and len(entry) == 1:
                entry.append(line.strip()[:160])
    return out


def index_row(lines, title, values):
    """A row for the INDEX.md table under '## title', filled by header name ('—' otherwise)."""
    return fmt([values.get(h, "—") for h in header(lines, title)])


def archive_handoff(handoffs, index, name, reason):
    """Move active/NAME to archive/ and its INDEX.md row to the top of the Archived table."""
    src = handoffs / "active" / name
    if not src.exists():
        sys.exit(f"No handoff {src}.")
    shutil.move(str(src), str(handoffs / "archive" / name))
    lo, hi = section(index, "Active")
    i = find(index, lo, hi, f"active/{name}")
    old = dict(zip(header(index, "Active"), cells(index.pop(i)))) if i is not None else {}
    old.update({"File": f"`archive/{name}`", "Why archived": reason})
    lo, _ = section(index, "Archived")
    index.insert(lo, index_row(index, "Archived", old))
    print(f"archived active/{name}: {reason}", file=sys.stderr)


def placed_handoff(cell, allow_archive=False):
    """The placed handoff named at the start of Handoff CELL: filename when ALLOW_ARCHIVE is
    False (`active/...` only), or (folder, filename) when True (`active/...` or `archive/...`);
    None when the cell does not start with a placed path (such as `none yet (kit background:
    active/...)`), so background references to another row's handoff are never archived."""
    head = "(active|archive)" if allow_archive else "(active)"
    m = re.match(
        rf"^\s*(?:`{head}/(\d{{4}}-\d{{2}}-\d{{2}}_[^`\s;(),/]+\.md)`"
        rf"|{head}/(\d{{4}}-\d{{2}}-\d{{2}}_[^`\s;(),/]+\.md))(?:\s|$|[;(,])",
        cell or "",
    )
    if not m:
        return None
    folder, name = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
    return (folder, name) if allow_archive else name


def place(board, lines, args):
    """The place command; edits INDEX.md and the handoffs folder, and returns the board message."""
    folder = local_value(board, "Handoffs folder")
    if not folder:
        sys.exit("LOCAL.md names no handoffs folder ('- Handoffs folder: `PATH`').")
    handoffs = pathlib.Path(folder)
    index_file = handoffs / "INDEX.md"
    index = index_file.read_text(encoding="utf-8").split("\n")
    names = upgrade_active(lines)
    col = names.index(HEADERS["handoff"])
    today_ = today()

    if args[:1] == ["--archive"]:
        name, reason = pathlib.Path(args[1]).name, agy.normalize_utf8_text(args[2])
        archive_handoff(handoffs, index, name, reason)
        lo, hi = section(lines, "Active")
        for i in range(lo, hi):
            c = cells(lines[i])
            if f"active/{name}" in c[col]:
                c[col] = c[col].replace(f"active/{name}", f"archive/{name}")
                lines[i] = fmt(c)
        _atomic_write_text(index_file, "\n".join(index))
        return f"Board: handoff {name} archived"

    worker, src, topic, issues = args
    lo, hi = section(lines, "Active")
    i = find(lines, lo, hi, worker)
    if i is None:
        sys.exit(f"No Active row for {worker}.")
    name = f"{today_}_{topic}.md"
    row = cells(lines[i])
    previous = placed_handoff(row[col])
    shutil.copyfile(src, str(handoffs / "active" / name))
    print(f"copied {src} to {handoffs / 'active' / name}", file=sys.stderr)
    if previous and previous != name and (handoffs / "active" / previous).exists():
        archive_handoff(handoffs, index, previous, f"Replaced by `active/{name}`")
    values = {"File": f"`active/{name}`", "Topic": topic, "Issues / PRs": issues, "Written": today_,
              "Next action": "See the orchestrator's board"}
    ilo, ihi = section(index, "Active")
    j = find(index, ilo, ihi, f"active/{name}")
    if j is None:
        index.insert(ilo, index_row(index, "Active", values))
    else:
        index[j] = index_row(index, "Active", values)
    _atomic_write_text(index_file, "\n".join(index))
    row[col] = f"`active/{name}` (placed {today_})"
    lines[i] = fmt(row)
    return f"Board: {worker} handoff placed as {name}"


def raw_local_value(board, label):
    """The text after '- <label>:' in LOCAL.md as written, backticks kept; None if absent."""
    local = board.parent / "LOCAL.md"
    if local.exists():
        for line in local.read_text(encoding="utf-8").splitlines():
            m = re.match(rf"- {re.escape(label)}( \([^)]*\))?:\s*(.+)", line)
            if m:
                return m.group(2).strip()
    return None


CARRY = "Briefs also carry"
BRIEF_RULES_FILE = "BRIEF_RULES.md"
# A BRIEF_TEMPLATE.md placeholder written by hand: "<what to produce>", "<yes / no>", "<links>".
HAND_FILLED = re.compile(r'<(?:links|[A-Za-z"](?:[^<>]|<[a-z]+>)*?\s(?:[^<>]|<[a-z]+>)*)>')


def local_carry_count(board):
    """How many '- Briefs also carry...' notes LOCAL.md still holds."""
    local = board.parent / "LOCAL.md"
    if not local.exists():
        return 0
    return sum(1 for line in local.read_text(encoding="utf-8").splitlines() if line.startswith("- " + CARRY))


DEFAULT_REPO_ONLY = "## Default repo only"


def owner_rules(board, default_only=True):
    """The owner's rules for worker briefs, as sub-bullets (`  - ...`). Reads BRIEF_RULES.md
    beside the board when it exists (every top-level `- ` bullet, stripping an optional
    "Briefs also carry" prefix and keeping continuation lines, tables and nested sub-bullets;
    headings and non-bullet prose are skipped). A "## Default repo only" section, which runs to
    the next "## " heading and may appear more than once, holds rules for the default repo alone:
    with `default_only` false (a row in another repo) its bullets are left out; a heading that
    looks like it but is not exactly it ("## Default-repo-only", "### Default repo only",
    "## Default repo only, for now") is warned of on stderr. Otherwise reads every
    LOCAL.md note that begins "Briefs also carry", word for word, as before. "  - none" when no
    rules are present."""
    rules_file = board.parent / BRIEF_RULES_FILE
    if rules_file.exists():
        out, inside, pending_blank, skipping = [], False, False, False
        for line in rules_file.read_text(encoding="utf-8").splitlines():
            exact = line.rstrip().lower() == DEFAULT_REPO_ONLY.lower()
            if line.startswith("## "):
                skipping = not default_only and exact
            if (line.startswith("#") and not exact
                    and re.sub(r"[^a-z]", "", line.lower()).startswith("defaultrepoonly")):
                print(f"Warning: {BRIEF_RULES_FILE}: {line.strip()!r} is not '{DEFAULT_REPO_ONLY}', so "
                      "its rules go into every brief.", file=sys.stderr)
            if skipping:
                inside, pending_blank = False, False
                continue
            if line.startswith("- ") and line[2:].strip():
                if (line.startswith("- " + CARRY)
                        and line[2 + len(CARRY):3 + len(CARRY)] in ("", ":", ",", " ")):
                    text = line[2 + len(CARRY):]
                    text = text[1:] if text[:1] in (":", ",") else text
                    text = text.strip()
                else:
                    text = line[2:].strip()
                if text:
                    out.append("  - " + text)
                    inside, pending_blank = True, False
                else:
                    inside, pending_blank = False, False
            elif inside and not line.strip():
                pending_blank = True
            elif inside and (line.startswith(" ") or line.startswith("\t")) and line.strip():
                if pending_blank:
                    out.append("")
                    pending_blank = False
                expanded = line.expandtabs(4)
                indent = len(expanded) - len(expanded.lstrip(" "))
                out.append("    " + expanded[min(indent, 2):].rstrip())
            else:
                inside, pending_blank = False, False
        return "\n".join(out) or "  - none"
    local = board.parent / "LOCAL.md"
    out, inside = [], False
    for line in (local.read_text(encoding="utf-8").splitlines() if local.exists() else []):
        if line.startswith("- " + CARRY):
            text = line[2 + len(CARRY):]
            text = text[1:] if text[:1] in (":", ",") else text
            out.append("  - " + text.strip())
            inside = True
        elif inside and line.startswith(" ") and line.strip() and not line.lstrip().startswith("- "):
            out.append("    " + line.strip())
        else:
            inside = False
    return "\n".join(out) or "  - none"


def first_path(text):
    """TEXT up to the end of its first `backticked` part: 'the X section of `F` (note)' -> 'the
    X section of `F`'."""
    m = re.match(r"[^`]*`[^`]*`", text or "")
    return m.group(0) if m else text


def row_for(lines, name):
    """The Active row a session NAME works for: the row named NAME, else, for a numbered
    replacement session (NAME-2, NAME-3), the row named without the number."""
    rows = {key(r["session"]): r for r in active_rows(lines)}
    if name in rows:
        return rows[name]
    base = re.sub(r"-\d+$", "", name)
    return rows.get(base) if base != name else None


def inbox_path(board, lines, name, folder=None, checkout=None):
    """Where worker NAME appends its reports: INBOX_<row>.md at the root of FOLDER or of its
    row's worktree, else inbox/NAME.md in the state folder (a worker with no worktree). For an
    agy or copilot row, delegates to agy_inbox_file so `brief` and staged `report.json` agree on
    external worktrees. The checkout is the row's repo checkout in LOCAL.md, unless CHECKOUT
    gives it (peer)."""
    row = row_for(lines, name)
    if row:
        checkout = (row_checkout(board, row) or "") if checkout is None else checkout
        if not folder:
            wt = worktree_path(checkout, row)
            folder = wt if (wt and wt != checkout) else None
        if vendors.vendor_of(row) in HERDR_VENDORS:
            rowkey = key(row["session"])
            if folder:
                co_fs = agy._fs_path(checkout) if checkout else ""
                folder_fs = agy._fs_path(folder)
                cand = folder_fs if os.path.isabs(folder_fs) else (
                    os.path.join(co_fs, folder_fs) if co_fs and not os.path.exists(folder_fs)
                    else os.path.abspath(folder_fs))
                wt_cand = (worktree_of(co_fs, str(pathlib.Path(cand).resolve()))
                           if (co_fs and os.path.isdir(cand)) else None)
                if not wt_cand and co_fs:
                    wts_root = os.path.realpath(f"{co_fs}/.claude/worktrees")
                    real_cand = os.path.realpath(cand)
                    if real_cand.startswith(wts_root + os.sep):
                        first_comp = real_cand[len(wts_root) + 1:].split(os.sep, 1)[0]
                        if first_comp:
                            wt_cand = os.path.join(wts_root, first_comp)
                return agy.normalize_utf8_text(
                    agy_inbox_file(board, lines, name, wt_cand or cand, checkout=co_fs, rowkey=rowkey)[0]
                )
            return str(board.parent.resolve() / "inbox" / f"{rowkey}.md")
    if folder:
        return f"{folder.rstrip('/')}/INBOX_{key(row['session']) if row else name}.md"
    return str(board.parent.resolve() / "inbox" / f"{name}.md")


PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")


# {repo_rules}: whether BRIEF_RULES.md's default-repo-only sections apply here.
REPO_RULES = {True: "this is the default repo (`BRIEF_RULES.md`'s \"## Default repo only\" rules apply here)",
              False: "this is not the default repo (`BRIEF_RULES.md`'s \"## Default repo only\" "
                     "rules are left out; the repo's agent file, if any, governs it)"}


def brief_repo(board, lines, name):
    """The Repo a brief for NAME is about: its row's Repo cell in LOCAL.md's Repos table, else
    the default repo (also with no row on the board). Exits when the cell names no repo there."""
    row = row_for(lines, name)
    cell = blank(row.get("repo", "")) if row else ""
    if not cell:
        return default_repo(board)
    table = repos_table(board)
    if not table:
        sys.exit(f"{name}'s Repo cell is {cell!r}, but LOCAL.md has no Repos table.")
    found = next((r for r in table if r.name == cell), None)
    if found is None:
        sys.exit(f"{name}'s Repo cell: " + unknown_repo(board, cell))
    return found


def brief(board, lines, git, args):
    """Expand the placeholders of a draft brief from LOCAL.md; print it, or write it to --out
    and commit it when it lies in the state folder."""
    if not args or args[0].startswith("-") or "--from" not in args:
        sys.exit("brief NAME --from DRAFT [--out FILE] [--in DIR]")
    name, opts = args[0], dict(zip(args[1::2], args[2::2]))
    unknown = set(opts) - {"--from", "--out", "--in"}
    if unknown:
        sys.exit(f"brief: unknown option(s) {' '.join(sorted(unknown))}")
    draft = pathlib.Path(opts["--from"]).read_text(encoding="utf-8")
    draft = re.sub(r"\A<!--.*?-->\n", "", draft, flags=re.S)  # the template's note to the drafter
    state = board.parent.resolve()
    kit = local_value(board, "Kit") or str(pathlib.Path(__file__).resolve().parent)
    repo = brief_repo(board, lines, name)
    values = {
        "name": name,
        "owner_name": local_value(board, "Owner"),
        "rules": f"{kit}/RULES.md",
        "address": str(state / "ADDRESS"),
        "inbox": inbox_path(board, lines, name, opts.get("--in")),
        "handoff_rules": first_path(raw_local_value(board, "Handoff rules")),
        "owner_rules": owner_rules(board, default_only=repo.default),
        "repo": repo.name,
        "repo_github": repo.github,
        "repo_checkout": os.path.normpath(repo.checkout) if repo.checkout else None,
        "repo_rules": REPO_RULES[repo.default],
    }
    used = sorted(set(PLACEHOLDER.findall(draft)))
    missing = [u for u in used if u in values and not values[u]]
    if missing:
        where = ("its row in the Repos table" if repos_table(board)
                 else "no Repos table to give it" if "repo_github" in missing
                 else "the 'Main checkout' line")
        sys.exit(f"LOCAL.md gives no value for: {', '.join('{' + m + '}' for m in missing)}"
                 + (f" (repo {repo.name or '(none)'}: {where})"
                    if any(m.startswith("repo") for m in missing) else "") + ".")
    left = [u for u in used if u not in values]
    if left:
        print(f"left as written (not a brief placeholder): {' '.join('{' + u + '}' for u in left)}",
              file=sys.stderr)
    if "owner_rules" in used and (board.parent / BRIEF_RULES_FILE).exists():
        ignored = local_carry_count(board)
        if ignored:
            print(f"Warning: {BRIEF_RULES_FILE} exists, so {ignored} '{CARRY}' note(s) in LOCAL.md "
                  f"were ignored; move them to {BRIEF_RULES_FILE}.", file=sys.stderr)
    text = PLACEHOLDER.sub(lambda m: values.get(m.group(1)) or m.group(0), draft)
    unfilled = HAND_FILLED.findall(text)
    if unfilled:
        print(f"warning: {len(unfilled)} <...> placeholder(s) still to write by hand, first: "
              f"{' '.join(unfilled[0].split())[:70]}", file=sys.stderr)
    row_chk = row_for(lines, name)
    chk = row_checkout(board, row_chk) or ""
    in_state_inbox = os.path.realpath(agy._fs_path(values["inbox"])).startswith(
        os.path.realpath(str(state / "inbox")) + os.sep)
    row_wt_chk = worktree_path(chk, row_chk) if row_chk else ""
    if "--in" in opts and not in_state_inbox and not (
            row_wt_chk
            and os.path.realpath(agy._fs_path(row_wt_chk)) == os.path.realpath(agy._fs_path(opts["--in"]))):
        in_dir = opts["--in"]
        print(f"warning: the sweep reads that inbox only when {name}'s row names the folder: "
              f"board.py row {name} 'worktree=`{in_dir}`'", file=sys.stderr)
    if "--out" not in opts:
        sys.stdout.write(text)
        return
    raw_out = pathlib.Path(opts["--out"])
    out = raw_out.resolve()
    if agy.is_agy_session():
        # Under an agy orchestrator (`brief` is allowlisted), confine `--out` to state, handoffs,
        # or the row's own worktree (and refuse symlinks and kit/agy-state/memory/.git folders)
        # so `brief --out` can never overwrite allowlisted scripts or host files.
        row = row_for(lines, name)
        checkout = row_checkout(board, row)
        checkout_fs = agy._fs_path(checkout) if checkout else None
        handoffs = local_value(board, "Handoffs folder")
        allowed_roots = [os.path.realpath(str(state))]
        if handoffs:
            allowed_roots.append(os.path.realpath(agy._fs_path(handoffs)))
        if checkout_fs and row:
            wt = agy._fs_path(worktree_path(checkout, row))
            if wt and os.path.realpath(wt) != os.path.realpath(checkout_fs):
                allowed_roots.append(os.path.realpath(wt))
        forbidden_roots = [
            os.path.realpath(_KIT),
            os.path.realpath(str(agy.state_dir())),
            os.path.realpath(os.path.join(str(state), ".git")),
            os.path.realpath(os.path.join(str(state), ACCOUNT_FILE)),
        ]
        kit_local = local_value(board, "Kit")
        if kit_local:
            forbidden_roots.append(os.path.realpath(os.path.expanduser(agy._fs_path(kit_local))))
        if checkout_fs:
            forbidden_roots.append(os.path.realpath(os.path.join(checkout_fs, ".git")))
        mem_local = local_value(board, agy.ORCHESTRATOR_MEMORY_KEY)
        if mem_local:
            mem_p = os.path.expanduser(agy._fs_path(mem_local.strip()))
            forbidden_roots.append(os.path.realpath(os.path.dirname(os.path.abspath(mem_p))))
            forbidden_roots.append(os.path.dirname(os.path.realpath(mem_p)))
        if opts.get("--in"):
            in_real = os.path.realpath(agy._fs_path(opts["--in"]))
            in_forbidden = (".git" in pathlib.Path(in_real).parts
                            or any(in_real == r or in_real.startswith(r + os.sep) for r in forbidden_roots))
            if checkout_fs and in_real != os.path.realpath(checkout_fs) and not in_forbidden:
                if any(in_real == r or in_real.startswith(r + os.sep) for r in (
                        os.path.realpath(checkout_fs), *allowed_roots)):
                    allowed_roots.append(in_real)
        out_real = os.path.realpath(str(raw_out))
        if (".git" in pathlib.Path(out_real).parts
                or any(out_real == r or out_real.startswith(r + os.sep) for r in forbidden_roots)):
            sys.exit(f"Not written: under an agy session, `brief --out` refuses to write inside kit, "
                     f"agy state, memory, .git, or {ACCOUNT_FILE} ({raw_out}).")
        if not any(out_real.startswith(r + os.sep) for r in allowed_roots):
            sys.exit(f"Not written: under an agy session, `brief --out` may write only inside the "
                     f"state folder, handoffs folder, or the worker's worktree (not {raw_out}).")
        if os.path.islink(str(raw_out)) or os.path.islink(str(out)):
            sys.exit(f"Not written: {raw_out} is a symlink.")
        out = pathlib.Path(out_real)
    if state != out and state not in out.parents:
        _verify_private_file_git_ignored(out, raw_out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if agy.is_agy_session():
        try:
            fd = os.open(str(out), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o644)
        except OSError as e:
            sys.exit(f"Not written: could not safely write {out} ({e}).")
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
    else:
        out.write_text(text, encoding="utf-8")
    print(f"wrote {out}; inbox {values['inbox']}", file=sys.stderr)
    if state in out.parents:
        rel = str(out.relative_to(state))
        with board_commit_lock(board):
            subprocess.run(git + ["add", rel], check=True)
            if subprocess.run(git + ["diff", "--cached", "--quiet", rel]).returncode:
                subprocess.run(git + ["commit", "-q", "-m", f"Brief: {name}", rel], check=True)


def _verify_private_file_git_ignored(out_path, raw_out):
    """When writing a private file (such as `brief --out`) outside the local state repo, refuse
    if its parent sits inside a git worktree (or an unreadable/broken git repo) and git tracks or
    does not ignore the target path."""
    probe = pathlib.Path(agy._fs_path(str(out_path))).parent
    while not os.path.isdir(os.fsencode(str(probe))) and probe.parent != probe:
        probe = probe.parent
    probe_b = os.fsencode(str(probe))
    if not os.path.isdir(probe_b):
        return
    git_env = dict(os.environ, LC_ALL="C")
    try:
        res = subprocess.run(
            [b"git", b"-c", b"core.quotepath=false", b"-C", probe_b,
             b"rev-parse", b"--is-inside-work-tree", b"--show-toplevel"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=git_env,
        )
    except OSError as e:
        sys.exit(f"Not written: could not verify git exclusions for {raw_out} ({e.strerror or type(e).__name__}).")
    if res.returncode != 0:
        err = (res.stderr or b"").decode("utf-8", "replace").strip()
        has_git_marker = any(
            os.path.lexists(os.path.join(os.fsencode(str(anc)), b".git"))
            for anc in (probe, *probe.parents)
        )
        if "not a git repository" in err.lower() and not has_git_marker:
            return
        sys.exit(f"Not written: could not verify git exclusions for {raw_out}: "
                 f"{err or f'git exited {res.returncode}'}.")
    parts_b = [l.strip() for l in res.stdout.splitlines() if l.strip()]
    if len(parts_b) < 2 or parts_b[0] != b"true":
        sys.exit(f"Not written: {raw_out} sits inside a non-worktree git directory ({os.fsdecode(probe_b)}).")
    raw_top_b = parts_b[1]
    top_b = os.path.realpath(raw_top_b if os.path.isabs(raw_top_b) else os.path.normpath(os.path.join(probe_b, raw_top_b)))
    out_b = os.path.realpath(os.fsencode(agy._fs_path(str(out_path))))
    if not out_b.startswith(top_b + os.fsencode(os.sep)):
        return
    rel_b = os.path.relpath(out_b, top_b).replace(os.fsencode(os.sep), b"/")
    ls_res = subprocess.run(
        [b"git", b"-c", b"core.quotepath=false", b"-C", top_b, b"ls-files", b"-z", b"--", rel_b],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=git_env,
    )
    if ls_res.returncode != 0 or any(p for p in ls_res.stdout.split(b"\0") if p):
        sys.exit(f"Not written: {raw_out} is tracked by git in {os.fsdecode(top_b)}.")
    chk = subprocess.run(
        [b"git", b"-c", b"core.quotepath=false", b"-C", top_b, b"check-ignore", b"-z", b"--stdin"],
        input=rel_b + b"\0", stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=git_env,
    )
    if chk.returncode != 0 or not any(p for p in chk.stdout.split(b"\0") if p):
        sys.exit(f"Not written: {raw_out} is not ignored by git in {os.fsdecode(top_b)} "
                 "(write briefs under the state folder or an ignored folder).")


SETTLED = ("stopped", "done", "failed")  # `claude agents --all` states of a session that ended


# The Claude config folder (the account) every session runs under, from ACCOUNT_FILE, and the
# folders sessions ran under before a switch, from LOCAL.md; set by main().
ACCOUNT = {"folder": None, "earlier": []}
EARLIER = "Earlier Claude config folders"
# The one machine-readable source of the account: a file a shell can source, beside LOCAL.md,
# holding only `CLAUDE_CONFIG_DIR=<folder>`. `account switch` writes it; board.py, setup.sh's
# start line and any wrapper read it. LOCAL.md's '- Claude config folder:' line is rewritten
# with it for people to read and is not read once the file exists: a file with one fixed form
# is read the same way every time, where prose is not.
ACCOUNT_FILE = "account.env"
# One format, which board.py and a POSIX shell read the same way: `CLAUDE_CONFIG_DIR=` then a
# path of plain characters, or a path in single quotes with no quote or control character in it
# (single quotes make every other character literal). Nothing else on the line, one such line,
# and only comments and blank lines beside it. Anything a shell might expand, run or split
# (`$`, backticks, a space, `~`, a backslash, double quotes, a CR) is refused rather than read.
PLAIN = r"[A-Za-z0-9_./@%+,:=-]"
ACCOUNT_LINE = re.compile(r"(?:export )?CLAUDE_CONFIG_DIR=(?:(%s+)|'([^'\x00-\x1f\x7f]+)')" % PLAIN)


def account_value(folder):
    """FOLDER as written after `CLAUDE_CONFIG_DIR=`: plain when it can be, else single-quoted;
    None when it holds a single quote or a control character, which the format cannot carry."""
    if re.fullmatch(PLAIN + "+", folder):
        return folder
    if not folder or "'" in folder or re.search("[\x00-\x1f\x7f\udc80-\udcff]", folder):
        return None
    return f"'{folder}'"


def read_account_file(path):
    """The folder an account file names: None when it has no `CLAUDE_CONFIG_DIR=` line.
    Exits on any line that is not a comment, blank, or the one `CLAUDE_CONFIG_DIR=` line in the
    format above, and on a relative folder."""
    folder, seen = None, 0
    for n, line in enumerate(os.fsdecode(path.read_bytes()).split("\n"), 1):  # a CR is kept
        if not line.strip(" \t") or line.startswith("#"):
            continue
        m = ACCOUNT_LINE.fullmatch(line)
        seen += 1
        if not m or seen > 1:
            sys.exit(f"{path}, line {n}: only one line `CLAUDE_CONFIG_DIR=<folder>` belongs in it, the "
                     f"folder plain or in single quotes, nothing after it; not {line!r}.")
        folder = m.group(1) if m.group(1) is not None else m.group(2)
    if folder and re.search("[\udc80-\udcff]", folder):
        sys.exit(f"{path}: CLAUDE_CONFIG_DIR names a folder whose name is not UTF-8; use another folder.")
    if folder and not os.path.isabs(folder):
        sys.exit(f"{path}: CLAUDE_CONFIG_DIR must be an absolute path (no ~), not {folder}.")
    return folder or None


def stage_account_file(board, folder):
    """Write ACCOUNT_FILE's new text, naming FOLDER, to a temporary file beside it; return its
    path. ValueError for a folder the format cannot carry."""
    value = account_value(folder)
    if value is None:
        raise ValueError(f"{folder!r} is empty or holds a single quote or a control character, which "
                         f"{ACCOUNT_FILE} cannot carry")
    tmp = board.parent / ("." + ACCOUNT_FILE + ".tmp")
    tmp.write_bytes(os.fsencode(
        "# The Claude account every orchestrator session runs under. Written by `board.py account "
        "switch`;\n# board.py reads it and shells may source it. One line only.\n"
        f"CLAUDE_CONFIG_DIR={value}\n"))
    return tmp


def write_account_file(board, folder):
    """Write ACCOUNT_FILE beside the board, naming FOLDER, in one rename. Nothing is left behind
    on a failure."""
    tmp = None
    try:
        tmp = stage_account_file(board, folder)
        os.replace(str(tmp), str(board.parent / ACCOUNT_FILE))
    finally:
        leftover = board.parent / ("." + ACCOUNT_FILE + ".tmp")
        if leftover.is_file():
            leftover.unlink()
    return board.parent / ACCOUNT_FILE


def account_folder(board, label="Claude config folder"):
    """The account: the folder ACCOUNT_FILE beside the board names, or None. A state folder made
    before the file existed has only LOCAL.md's '- LABEL:' line: on the first run the file is
    written from it and committed (when the state folder is a git repository)."""
    path = board.parent / ACCOUNT_FILE
    if path.exists():
        folder = read_account_file(path)
        prose = local_value(board, label)
        if prose and not same_folder(prose, folder):
            print(f"Account: LOCAL.md's '{label}' line says {prose}, but {ACCOUNT_FILE} names "
                  f"{folder or 'none'}, and {ACCOUNT_FILE} decides. To change the account: board.py "
                  "account switch (COMMANDS.md, Switch the account).", file=sys.stderr)
        return folder
    folder = local_value(board, label)
    if folder and not os.path.isabs(folder):
        sys.exit(f"LOCAL.md: '{label}' must be an absolute path (no ~), not {folder}.")
    if folder and account_value(folder) is None:
        sys.exit(f"LOCAL.md: '{label}' names {folder!r}, which holds a single quote or a control "
                 f"character; {ACCOUNT_FILE} cannot carry it. Move the account to another folder.")
    if folder:
        write_account_file(board, folder)
        git = ["git", "-C", str(board.parent.resolve())]
        top = subprocess.run(git + ["rev-parse", "--show-toplevel"], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True).stdout.strip()
        own = bool(top) and os.path.realpath(top) == os.path.realpath(str(board.parent.resolve()))
        done = False
        if own:
            with board_commit_lock(board):
                added = subprocess.run(git + ["add", ACCOUNT_FILE], stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE)
                done = not added.returncode and not subprocess.run(
                    git + ["commit", "-q", "-m", f"Account: {ACCOUNT_FILE} from LOCAL.md's line", ACCOUNT_FILE],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE).returncode
                if not done:  # nothing left staged to stop a later switch
                    subprocess.run(git + ["reset", "-q", "--", ACCOUNT_FILE], stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE)
        print(f"Account: wrote {path.resolve()} from LOCAL.md's '{label}' line ({folder}); it is the source from "
              "now on" + ("" if done else ", not committed: commit it"), file=sys.stderr)
    return folder or None


def earlier_folders(board):
    """The folders LOCAL.md lists after '- Earlier Claude config folders:', each absolute."""
    text = raw_local_value(board, EARLIER) or ""
    folders = re.findall(r"`([^`]+)`", text) or [f.strip() for f in text.split(",") if f.strip()]
    for f in folders:
        if not os.path.isabs(f):
            sys.exit(f"LOCAL.md: '{EARLIER}' must list absolute paths (no ~), not {f}.")
    return folders


def same_folder(a, b):
    return bool(a and b) and os.path.realpath(agy._fs_path(a)) == os.path.realpath(agy._fs_path(b))


def account_folders():
    """The account account.env names, then each earlier one not the same folder; [] when it names
    none."""
    out = []
    for f in [ACCOUNT["folder"]] + ACCOUNT["earlier"] if ACCOUNT["folder"] else []:
        if not any(same_folder(f, o) for o in out):
            out.append(f)
    return out


def default_folder():
    return str(pathlib.Path.home() / ".claude")


def process_account(pid):
    """The config folder session process PID runs under: CLAUDE_CONFIG_DIR in its environment,
    unset meaning ~/.claude (a spare a daemon handed out carries the daemon's environment, which
    names the daemon's folder the same way). None when it cannot be read. $BOARD_PROC replaces
    /proc."""
    proc = pathlib.Path(os.environ.get("BOARD_PROC", "/proc"))
    try:
        items = (proc / str(pid) / "environ").read_bytes().split(b"\0")
    except OSError:  # gone, another user's, or a test process without one
        return None
    for item in items:
        if item.startswith(b"CLAUDE_CONFIG_DIR="):
            return os.path.expanduser(item.split(b"=", 1)[1].decode(errors="replace")) or default_folder()
    return default_folder()


LISTING_TIMEOUT = 120  # seconds


def listings(all_entries=True, empty_ok=False, folders=None, timeout=None):
    """`claude agents [--all] --json` under the account and each earlier one, every entry tagged
    with its folder ("_account"; None when account.env names no account). None when a listing fails:
    after a switch, a session the current account does not list may be listed by the old one.
    Empty output counts as a failure unless EMPTY_OK."""
    out = []
    for folder in folders or account_folders() or [None]:
        try:  # a listing that hangs is a failed one: the watcher calls this every few seconds
            res = _run_utf8(claude_cmd() + ["agents"] + (["--all"] if all_entries else []) + ["--json"],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=claude_env(folder), timeout=timeout or LISTING_TIMEOUT)
        except (subprocess.TimeoutExpired, OSError):
            return None
        try:
            if res.returncode or not (res.stdout.strip() or empty_ok):
                raise ValueError(res.stderr)
            rows = json.loads(res.stdout or "[]")
            if isinstance(rows, dict):
                rows = rows.get("agents", [])
            out += [dict(a, _account=folder) for a in rows]
        except (ValueError, TypeError, AttributeError):
            return None
    return out


def claude_cmd():
    return os.environ.get("BOARD_CLAUDE", "claude").split()


_AGY_ENV_VARS = ("ANTIGRAVITY_AGENT", "ANTIGRAVITY_CONVERSATION_ID", "ANTIGRAVITY_ROOT_CONVERSATION_ID")


def claude_env(folder=None, extra_env=None, strip_env=()):
    """The environment for a `claude` call: CLAUDE_CONFIG_DIR set to FOLDER, else to the account
    account.env names. Strips ANTIGRAVITY_* variables so an agy orchestrator never leaks them
    into Claude processes or the Claude daemon."""
    folder = folder or ACCOUNT["folder"]
    has_agy = any(k in os.environ for k in _AGY_ENV_VARS)
    has_strip = any(k in os.environ for k in strip_env)
    if not folder and not has_agy and not extra_env and not has_strip:
        return None
    drop = set(_AGY_ENV_VARS) | set(strip_env)
    env = {k: v for k, v in os.environ.items() if k not in drop}
    if folder:
        env["CLAUDE_CONFIG_DIR"] = agy._fs_path(folder)
    if extra_env:
        env.update(extra_env)
    return env


def claude_worker_env(board, folder=None):
    """Environment for launching, resuming or waking a Claude worker: sets BOARD_REVIEW_STATE to
    the board's state folder and strips BOARD_REVIEW_ROW. Claude daemon spares inherit the daemon's
    startup environment (TESTED.md, Switch the account), so passing a per-worker row would leak
    one worker's row into another; instead bin/review resolves the worker's canonical row from
    <state>/BOARD.md and its worktree cwd."""
    return claude_env(folder, extra_env={herdr_workers.REVIEW_STATE_ENV: os.path.realpath(str(board.parent.resolve()))},
                      strip_env=(herdr_workers.REVIEW_ROW_ENV,))


def claude_line(folder=None):
    """`claude` as printed for a person or a Herdr pane to run, the account in front."""
    folder = folder or ACCOUNT["folder"]
    return f"CLAUDE_CONFIG_DIR={shlex.quote(folder)} claude" if folder else "claude"


def agent_entry(short_or_full):
    """The `claude agents --all --json` entry whose id or sessionId is given, or None."""
    res = _run_utf8(claude_cmd() + ["agents", "--all", "--json"], stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, env=claude_env())
    try:
        for a in json.loads(res.stdout):
            if short_or_full in (a.get("id"), a.get("sessionId")):
                return a
    except (ValueError, TypeError, AttributeError):
        pass
    return None


def keepwarm_armed(sid):
    """Has the launch prompt armed Keep Warm? Its reply is a local command's output line."""
    return any("keepwarm on for" in path.read_text(encoding="utf-8", errors="ignore")
               for path in projects_dir().glob(f"*/{sid}.jsonl"))


def _keepwarm_has_no_turn(sid, folder):
    """True when a fresh Keep Warm session SID has not started any assistant turn, non-Keep-Warm
    user prompt, queued message, or background task yet — so a listing that still says `working`
    or `blocked` right after `/keepwarm` is safe to stop without killing a concurrent turn."""
    if unfinished_tasks(sid, folder) or message_queued(sid, folder):
        return False
    try:
        files = last_transcripts(sid, folder)
    except (OSError, ValueError):
        return False
    if not files:
        return False
    saw_keepwarm = False
    for path in files:
        try:
            raw = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            return False
        if "keepwarm on for" in raw:
            saw_keepwarm = True
        for line in raw.splitlines():
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if not isinstance(d, dict) or d.get("isSidechain"):
                continue
            t = d.get("type")
            if t == "assistant":
                return False
            if t == "system" and d.get("subtype") == "turn_duration":
                return False
            if t == "queue-operation" and d.get("operation") == "enqueue":
                return False
            if t == "user":
                if d.get("isMeta"):
                    continue
                content = (d.get("message") or {}).get("content")
                txt = (content if isinstance(content, str) else json.dumps(content or "")).strip()
                if not txt.startswith(("/keepwarm", "<command-name>/keepwarm</command-name>", "<local-command-stdout>")):
                    return False
    return saw_keepwarm


def poll(test, seconds):
    """TEST's first true value within SECONDS, or its last value. $BOARD_POLL is the interval."""
    step = float(os.environ.get("BOARD_POLL", "2"))
    deadline = time.time() + seconds
    while True:
        value = test()
        if value or time.time() >= deadline:
            return value
        time.sleep(step)


def record_id(board, git, row, sid, text):
    with board_commit_lock(board):
        if subprocess.check_output(git + ["status", "--porcelain", board.name, "DONE.md", "log"]).strip():
            sys.exit(f"{board}, DONE.md or log/ changed while launching; the session {sid} runs, but "
                     "its id is not recorded. Commit, then `board.py row` it.")
        b = Board(board)
        op_row(b, row, {"id": sid})
        b.log(row, text)
        commit(b, git, f"Board: {row} id")


LAUNCH_USAGE = ("launch NAME --brief FILE [--in DIR | -w] [--model M] [--effort E] "
                "[--permission-mode P] [--row ROW] [--label L] [--keepwarm | --no-keepwarm] [--wait SECONDS] [--dry-run]\n"
                "launch NAME --agent agy|copilot --brief FILE [--in DIR | -w] [--row ROW] [--label L] "
                "[--wait SECONDS] [--dry-run]")


def brief_message(board, name, brief_file, worktree=None, kit_wait=None):
    """The one message that starts a worker: where its brief is and where to reply."""
    addr_file = board.parent.resolve() / "ADDRESS"
    addr = addr_file.read_text(encoding="utf-8").split("\n")[0].strip() if addr_file.exists() else ""
    brief_disp = agy.normalize_utf8_text(str(brief_file))
    wt_disp = agy.normalize_utf8_text(str(worktree)) if worktree else None
    text = (f"your brief is the file {brief_disp}; read it in full and follow it as your starting "
            f"prompt. You are {name}" + (f", in the worktree {wt_disp} (enter it first)" if wt_disp else "")
            + ".")
    if addr.startswith("agy:"):
        text += (" The orchestrator is an agy session (no Claude socket): append your one-line "
                 "confirmation and every report to the inbox file your brief names.")
        if bool(worktree) if kit_wait is None else bool(kit_wait):
            text += (f" Keep `python3 {_KIT}/board.py wait-message` running in the background in your "
                     "worktree so messages in `.kit-messages/` wake you; read each file it prints and "
                     "start the wait again.")
    elif addr:
        text += (f" Reply to {addr} (also the first line of the ADDRESS file the brief names) with one "
                 "line once you have read it.")
    return text


def worktree_of(checkout, folder):
    """The linked worktree of the checkout that is FOLDER or holds it, or None (also when git
    cannot list the checkout's worktrees)."""
    checkout_fs = agy._fs_path(checkout)
    res = _run_utf8(["git", "-C", checkout_fs, "worktree", "list", "--porcelain"], stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE)
    real, main = os.path.realpath(agy._fs_path(folder)), os.path.realpath(checkout_fs)
    for line in res.stdout.splitlines() if not res.returncode else []:
        wt = os.path.realpath(agy._fs_path(line[len("worktree "):])) if line.startswith("worktree ") else None
        if wt and wt != main and (real == wt or real.startswith(wt + "/")):
            return wt
    return None


def herdr_cmd():
    return os.environ.get("BOARD_HERDR", "herdr").split()


def herdr_json(args):
    res = subprocess.run(herdr_cmd() + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         universal_newlines=True, timeout=60)
    if res.returncode:
        raise ValueError(f"`herdr {' '.join(args[:2])}` failed: {(res.stderr or res.stdout).strip()[:200]}")
    return json.loads(res.stdout)


def herdr_open(board, git, row, checkout, wt, label, sid):
    """Under Herdr: open WT's workspace (nested under the checkout's) and attach session SID in
    its pane, as COMMANDS.md, Herdr, says. A workspace already open on WT is kept; the session
    is attached in a pane of it that runs only its shell (attach_in_open). Returns what to
    print."""
    short = sid[:8]
    open_id = herdr_workspace(checkout, wt)
    if open_id:
        return attach_in_open(board, git, row, wt, open_id, sid)
    try:
        res = herdr_json(["worktree", "open", "--cwd", checkout, "--path", wt, "--label", label, "--no-focus"])
        ws = res["result"]["workspace"]
        pane = res["result"]["root_pane"]["pane_id"]
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as e:
        sys.exit(f"The session runs and its id is recorded, but no Herdr workspace was opened: {e}. "
                 "Open it by hand (COMMANDS.md, Herdr).")
    if not (ws.get("worktree") or {}).get("is_linked_worktree"):
        sys.exit(f"Herdr opened workspace {ws.get('workspace_id')} on {wt}, but not as a linked worktree, "
                 "so it is not nested. Look at it (COMMANDS.md, Herdr); the session runs.")
    res = subprocess.run(herdr_cmd() + ["pane", "run", pane, f"{claude_line()} attach {short}"],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    if res.returncode:
        sys.exit(f"Workspace {ws.get('workspace_id')} is open, but the attach failed: {res.stdout.strip()[:200]}. "
                 f"Run `herdr pane run {pane} \"{claude_line()} attach {short}\"`.")
    b = Board(board)
    b.log(row, f"Herdr workspace {ws.get('workspace_id')} ({label}) opened on {wt} at {{now}}; "
               f"session {short} attached in pane {pane}")
    commit(b, git, f"Board: {row} workspace")
    return [f"herdr: workspace {ws.get('workspace_id')} ({label}) opened on {wt}; attached in pane {pane}"]


# When an agy orchestrator launches a Claude worker without --no-keepwarm, keep Keep Warm
# (start with "/keepwarm 8h", stop, wait for stop to settle, resume with the brief). Flip to
# True to fall back to sending the brief as the launch prompt without Keep Warm.
AGY_ORCH_DEFAULT_NO_KEEPWARM = False


def launch(board, lines, git, args):
    """Start a worker as COMMANDS.md, Start a worker, says: start it with Keep Warm as its first
    prompt, record its full id in the row, wait until Keep Warm is armed, and under Herdr open
    its worktree's workspace and attach it. Then print its socket and the one message to send
    it, which points at the brief: no command line can send a message to a session, so the
    orchestrator sends it. Never stops or resumes a session. The row must exist; nothing but its
    Session id cell and its log is written."""
    flags = {"-w", "--no-keepwarm", "--keepwarm", "--dry-run"}
    if not args or args[0].startswith("-"):
        sys.exit(LAUNCH_USAGE)
    name, rest, opts = args[0], args[1:], {}
    while rest:
        a = rest.pop(0)
        if a in flags:
            opts[a] = True
        elif a in ("--brief", "--in", "--model", "--effort", "--permission-mode", "--row", "--wait",
                   "--label", "--agent") and rest:
            opts[a] = rest.pop(0)
        else:
            sys.exit(LAUNCH_USAGE)
    if "--brief" not in opts or ("-w" in opts and "--in" in opts):
        sys.exit(LAUNCH_USAGE)
    if "--no-keepwarm" in opts and "--keepwarm" in opts:
        sys.exit("Pass either --keepwarm or --no-keepwarm, not both.")
    if "--agent" in opts and not opts["--agent"].strip():
        sys.exit(f"--agent takes a vendor ({', '.join(vendors.VENDORS)}), not an empty word.")
    # The row is resolved once, here, and refused on and launched for as the same row (a
    # backticked --row is found by its first cell).
    lo = section(lines, "Active")[0]
    row = opts.get("--row") or key((row_for(lines, name) or {}).get("session", ""))
    at = find(lines, *section(lines, "Active"), row) if row else None
    cell = active_rows(lines)[at - lo].get("model", "") if at is not None else ""
    agent = (opts.get("--agent") or "claude").strip().lower()
    if agent not in vendors.VENDORS:
        sys.exit(f"--agent {opts['--agent']}: the vendors are {', '.join(vendors.VENDORS)}")
    if vendors.vendor_word(opts.get("--model")) not in (None, "claude"):
        sys.exit(f"--model names the vendor {vendors.vendor_word(opts['--model'])}: that worker's model "
                 "is its row's Model cell; set it there and launch with --agent")
    if agent != "claude" or vendors.vendor_of({"model": cell}) != "claude":
        return launch_agy(board, lines, git, name, row, at, cell, agent, opts)
    # A vendor this kit cannot start yet is refused before any Claude call. The row's cell is
    # checked even when --model names a claude model: launch never rewrites the Model cell.
    no = vendors.refusal(opts.get("--model", ""), "--model") or vendors.refusal(
        active_rows(lines)[at - lo].get("model", "") if at is not None else "")
    no = no or name_refusal(board, lines, name, "claude", at, opts)
    if no:
        sys.exit(no)
    # `--model "claude <model> [<effort>]"`: the model goes on without the vendor word, the effort
    # word to --effort. A --model without the vendor word goes on as given.
    if vendors.vendor_word(opts.get("--model")) == "claude":
        _, model, effort = vendors.parse_model_cell(opts["--model"])
        if not model:
            sys.exit(vendors.missing_model("claude", "--model"))
        if effort and opts.get("--effort", effort).lower() != effort:
            sys.exit(f"--model names the effort {effort} but --effort is {opts['--effort']}: give one, "
                     "or the same in both.")
        opts["--model"] = model
        if effort and "--effort" not in opts:
            opts["--effort"] = effort
    brief_file = pathlib.Path(opts["--brief"]).resolve()
    if not brief_file.is_file():
        sys.exit(f"No brief at {brief_file}.")
    if not row or at is None:
        sys.exit(f"No Active row for {opts.get('--row') or name}: add the row first (or pass --row).")
    checkout = row_checkout(board, active_rows(lines)[at - lo], strict=True)
    if not checkout:
        sys.exit(NO_CHECKOUT)
    checkout_fs = agy._fs_path(checkout)
    row_arg = row
    row = key(row)
    if agy.is_reserved_record_name(name) or agy.is_reserved_record_name(row):
        bad = name if agy.is_reserved_record_name(name) else row
        sys.exit(f"Not launched: {bad} is a reserved state name and cannot be used for a worker.")
    wait = float(opts.get("--wait", "120"))
    if "-w" in opts:
        start_in, home = checkout_fs, f"{checkout_fs}/.claude/worktrees/{name}"
    else:
        start_in = home = str(pathlib.Path(agy._fs_path(opts.get("--in", checkout_fs))).resolve())
    # Keep Warm needs a plugin that provides /keepwarm (COMMANDS.md, Keep Warm): off unless asked.
    keepwarm_on = "--keepwarm" in opts or (local_value(board, "Keep Warm") or "").lower().startswith("yes")
    auto_no_keepwarm = (agy.is_agy_session() and AGY_ORCH_DEFAULT_NO_KEEPWARM
                        and "--no-keepwarm" not in opts and "--keepwarm" not in opts and keepwarm_on)
    keepwarm = ("--no-keepwarm" not in opts) and keepwarm_on and not auto_no_keepwarm
    agy_keepwarm_resume = agy.is_agy_session() and keepwarm
    if auto_no_keepwarm:
        print("Warning: orchestrator is an agy session; falling back to --no-keepwarm so the brief "
              "goes as the launch prompt (pass --keepwarm to override).", file=sys.stderr)
    label = opts.get("--label") or name
    wt = home if "-w" in opts else worktree_of(checkout_fs, home)
    rel_wt = os.path.relpath(wt, checkout_fs) if wt and wt.startswith(checkout_fs + "/") else wt
    has_own_dir = os.path.realpath(home) != os.path.realpath(checkout_fs)
    message = brief_message(board, name, brief_file, rel_wt if (wt and home == wt) else None, kit_wait=has_own_dir)
    perm_mode = opts.get("--permission-mode", local_value(board, "Permission mode") or "auto")
    if agy.is_agy_session() and perm_mode != "auto":
        sys.exit(f"Not launched: under an agy orchestrator, Claude workers must use --permission-mode auto "
                 f"(got {perm_mode!r}).")
    use_hook = bool(agy.MAILBOX_NAME.match(name) and agy.MAILBOX_NAME.match(row))
    peer_base = (wt if (wt and os.path.realpath(wt) != os.path.realpath(checkout_fs))
                 else (home if has_own_dir else None))
    peer_dir = os.path.join(peer_base, KIT_MESSAGES_DIR) if peer_base else None
    if use_hook and name in _other_owned_worker_names(row):
        sys.exit(f"Not launched: worker name {name} is owned by another row's mailbox/hooks; choose another name.")
    settings_p = agy.claude_settings_path(name) if use_hook else None
    claude = claude_cmd()
    first = (claude + ["--bg", "-n", name] + (["-w", name] if "-w" in opts else []) + [
        "--model", opts.get("--model", local_value(board, "Worker model") or "claude-opus-5-5"),
        "--effort", opts.get("--effort", local_value(board, "Worker effort") or "medium"),
        "--permission-mode", perm_mode, "--remote-control", name]
        + (["--strict-mcp-config"] if strict_mcp_on(board) else [])
        + (["--settings", str(settings_p)] if settings_p is not None else [])
        + ["/keepwarm 8h" if keepwarm else message])
    herdr = os.environ.get("HERDR_ENV") == "1"

    # Before anything starts: a launch that cannot record its id, or a second session beside a
    # running one, is what these refuse.
    if board_status_porcelain(board, git, board.name, "DONE.md", "log").strip():
        sys.exit(f"{board}, DONE.md or log/ has uncommitted changes; look at them and commit first.")
    res = _run_utf8(claude + ["agents", "--all", "--json"], stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, env=claude_env())
    try:
        if res.returncode:
            raise ValueError(res.stderr)
        listed = json.loads(res.stdout or "[]")
    except ValueError:
        sys.exit(f"`{claude_line()} agents --all --json` failed, so a session of the same name cannot be ruled out.")
    same = [a for a in listed if a.get("name") == name]
    if same:
        sys.exit(f"A session named {name} exists ({same[0].get('id')}, {same[0].get('state')}): wake "
                 "it, `claude rm` it, or launch under a numbered name with --row.")
    current = full_id(active_rows(lines)[at - lo])
    everywhere = listed if len(account_folders()) < 2 else listings(empty_ok=True)
    if everywhere is None:
        sys.exit("`claude agents --all --json` failed under an earlier account, so the row's session "
                 "cannot be ruled out as running there.")
    if current and (current in live_sessions() or any(
            a.get("sessionId") == current and a.get("state") not in SETTLED for a in everywhere)):
        sys.exit(f"The row's session {current[:8]} is still running: stop it first (a replacement "
                 "starts after the old session ends).")
    cur_row = active_rows(lines)[at - lo]
    had_herdr_rec, old_hv, old_hw, h_how, h_why = real_herdr_check(cur_row, board=board)
    if had_herdr_rec:
        if h_how == "herdr":
            sys.exit(f"The row's earlier {old_hv} worker {old_hw} still runs in Herdr: stop it first "
                     f"(/exit in its pane, or restore the Model cell to `{old_hv} ...` and `board.py stop {row}`).")
        if h_how == "unknown":
            sys.exit(f"The row has an earlier {old_hv} launch record ({agy.record_path(row)}), and its "
                     f"{old_hv} worker {old_hw} is not known to be stopped ({h_why}): run this inside Herdr "
                     "once it is stopped so the old launch record can be cleared.")

    if "--dry-run" in opts:
        q = lambda cmd: " ".join(shlex.quote(c) for c in cmd)
        print(f"row {row_arg}; brief {brief_file}; dry run, nothing started:")
        if had_herdr_rec:
            print(f"  clear earlier {old_hv} launch record ({agy.record_path(row)})")
        account = f"CLAUDE_CONFIG_DIR={shlex.quote(ACCOUNT['folder'])} " if ACCOUNT["folder"] else ""
        print(f"(cd {shlex.quote(start_in)} && {account}{q(first)})")
        print(f"  read the full id from `{q(claude)} agents --all --json`; record it in {row}'s Session id cell")
        if keepwarm:
            print("  wait for 'keepwarm on for' in its transcript")
        if agy_keepwarm_resume:
            print(f"  {account}{q(claude)} stop <short id>; wait for stop to settle")
            print(f"  (cd {shlex.quote(home)} && {account}{q(claude)} --bg --resume <full id> {shlex.quote(message)})")
        if herdr and wt:
            print(f"  herdr worktree open --cwd {shlex.quote(checkout)} --path {shlex.quote(wt)} --label "
                  f"{shlex.quote(label)} --no-focus (unless a workspace is open on it); check "
                  f"is_linked_worktree; herdr pane run <its pane> \"{claude_line()} attach <short id>\"")
        elif herdr:
            print(f"  herdr: {home} is in no linked worktree, so no workspace (COMMANDS.md, Herdr)")
        print("  Keep Warm armed, stopped, settled, and resumed with the brief prompt" if agy_keepwarm_resume else
              "  print its socket and the message to send it" if keepwarm else
              "  the message went as the launch prompt")
        print(f"message: {message}")
        return

    if not os.path.isdir(start_in):
        sys.exit(f"Not launched: {start_in} does not exist.")
    wnames = tuple(dict.fromkeys(w for w in (row, name) if w))
    row_wt = agy._fs_path(worktree_path(checkout, cur_row))
    has_worktrees_dir = ("-w" in opts or bool(wt)
                         or bool(row_wt and os.path.realpath(row_wt) != os.path.realpath(checkout_fs)))
    ensure_worker_excludes(checkout_fs, include_worktrees_dir=has_worktrees_dir, worker_names=wnames,
                           install_always=("-w" in opts and not os.path.isdir(home)))
    if "-w" in opts and not os.path.isdir(home):
        _verify_new_worktree_ref_excludes(checkout_fs, wnames)
    checked_dirs = {os.path.realpath(checkout_fs)}
    for cand_dir in (start_in, home, row_wt):
        if cand_dir and os.path.isdir(cand_dir):
            rcand = os.path.realpath(cand_dir)
            if rcand not in checked_dirs:
                ensure_worker_excludes(cand_dir, worker_names=wnames)
                checked_dirs.add(rcand)

    saved_herdr_rec = None
    saved_stage_reports = []
    herdr_rec_path = agy.record_path(row)

    def _restore_herdr_before_start():
        if saved_herdr_rec is not None and not os.path.lexists(str(herdr_rec_path)):
            try:
                herdr_rec_path.write_bytes(saved_herdr_rec)
            except OSError:
                pass
        for rp, rp_bytes in saved_stage_reports:
            if not os.path.lexists(str(rp)):
                try:
                    rp.write_bytes(rp_bytes)
                except OSError:
                    pass

    def _note_claude_started_log(started_id_str):
        if not had_herdr_rec:
            return
        try:
            append_log(board, row,
                       f"Launched {name} (Claude session {started_id_str}), in {start_in}, "
                       f"by board.py launch at {stamp()}; brief {brief_file}")
        except OSError:
            pass

    hook_was_staged = False
    started_claude = False
    with _LaunchReservation(name, row, enabled=use_hook):
        try:
            if had_herdr_rec:
                old_rec = {}
                if os.path.isfile(str(herdr_rec_path)) and not os.path.islink(str(herdr_rec_path)):
                    try:
                        saved_herdr_rec = herdr_rec_path.read_bytes()
                    except OSError:
                        saved_herdr_rec = None
                    old_rec = agy.read_json(herdr_rec_path)
                own_names = {w for w in (row, old_hw, old_rec.get("name")) if isinstance(w, str) and w}
                lp = log_path(board, row)
                if lp.exists():
                    logged_names = set()
                    for line in lp.read_text(encoding="utf-8", errors="replace").splitlines():
                        if _ROW_CLOSED_LOG_RE.search(line):
                            logged_names.clear()
                            continue
                        mh = _HERDR_LAUNCH_LOG_RE.search(line)
                        if mh:
                            logged_names.add(mh.group(1))
                    own_names |= logged_names
                other_wts = set()
                other_names = {key(r["session"]) for r in active_rows(lines)} - {row}
                try:
                    rec_files = sorted(agy.state_dir().glob("*.json"))
                except OSError:
                    rec_files = []
                for p in rec_files:
                    if p.name.endswith(".status.json") or p.name == f"{row}.json":
                        continue
                    orec = agy.read_json(p)
                    owt = orec.get("worktree")
                    if isinstance(owt, str) and owt:
                        other_wts.add(os.path.realpath(agy._fs_path(owt)))
                    oname = orec.get("name")
                    if isinstance(oname, str) and oname:
                        other_names.add(oname)
                rco_real = os.path.realpath(checkout_fs)
                old_rec_wt = old_rec.get("worktree") if isinstance(old_rec.get("worktree"), str) else None
                old_rec_wt_fs = agy._fs_path(old_rec_wt) if old_rec_wt else None
                own_wts = {
                    os.path.realpath(d)
                    for d in (row_wt, old_rec_wt_fs)
                    if isinstance(d, str) and d and os.path.realpath(d) != rco_real
                } - other_wts
                state_real = os.path.realpath(str(agy.state_dir()))
                addr_real = os.path.realpath(str(board.parent.resolve() / "ADDRESS"))

                def _report_belongs_to_row(rconf, cand_path):
                    rstate = rconf.get("state")
                    if rstate is not None and (not isinstance(rstate, str) or not rstate
                                               or os.path.realpath(rstate) != state_real):
                        return False
                    raddr = rconf.get("address")
                    if raddr is not None and (not isinstance(raddr, str) or not raddr
                                              or os.path.realpath(raddr) != addr_real):
                        return False
                    rname = rconf.get("name")
                    if not isinstance(rname, str) or not rname or rname in other_names:
                        return False
                    rinbox = rconf.get("inbox")
                    if rinbox is not None:
                        if not isinstance(rinbox, str) or not rinbox:
                            return False
                        exp_inbox, _ = agy_inbox_file(board, lines, rname, cand_path, checkout=checkout_fs, rowkey=row)
                        if os.path.realpath(rinbox) != os.path.realpath(exp_inbox):
                            return False
                    if raddr is None or rinbox is None:
                        return rname in own_names
                    return True

                kept_herdr = list(agy_forget(cur_row, quiet=True))
                seen_stage_p = set()
                for cand_dir in (start_in, home, row_wt, old_rec_wt_fs):
                    if not cand_dir or not os.path.isdir(cand_dir):
                        continue
                    rcand = os.path.realpath(cand_dir)
                    if rcand in other_wts:
                        continue
                    for sd in (agy.STAGE, copilot.STAGE):
                        sdir = os.path.join(cand_dir, sd)
                        rp = pathlib.Path(os.path.join(sdir, "report.json"))
                        rp_s = str(rp)
                        if rp_s in seen_stage_p or not os.path.lexists(rp_s):
                            continue
                        seen_stage_p.add(rp_s)
                        if os.path.islink(sdir) or os.path.islink(rp_s) or not os.path.isfile(rp_s):
                            if rcand in own_wts:
                                kept_herdr.append(rp)
                            continue
                        rconf = agy.read_json(rp)
                        if not rconf:
                            if rcand in own_wts:
                                kept_herdr.append(rp)
                            continue
                        if not _report_belongs_to_row(rconf, cand_dir):
                            continue
                        try:
                            saved_stage_reports.append((rp, rp.read_bytes()))
                        except OSError:
                            kept_herdr.append(rp)
                            continue
                        try:
                            os.unlink(rp_s)
                        except FileNotFoundError:
                            pass
                        except OSError:
                            kept_herdr.append(rp)
                if kept_herdr or os.path.lexists(str(herdr_rec_path)):
                    left_str = ", ".join(str(p) for p in (kept_herdr or [herdr_rec_path]))
                    sys.exit(f"Could not clear earlier {old_hv} runtime state ({left_str}): "
                             "fix permissions or remove it by hand before launching Claude.")
            if use_hook:
                old_meta_pre = agy.read_claude_meta(row)
                hook_existed = bool(settings_p and settings_p.exists())
                try:
                    settings_p = agy.ensure_claude_hooks(name, _KIT, peer_dir=peer_dir)
                    if peer_dir and os.path.isdir(peer_dir):
                        agy.seed_seen_peer(name, peer_dir)
                    hook_was_staged = (not hook_existed) and (old_meta_pre.get("name") != name)
                except (OSError, ValueError) as e:
                    print(f"warning: could not stage Claude mailbox hooks for {name} ({e}); launching without hooks.",
                          file=sys.stderr)
                    use_hook = False
                    if settings_p is not None and "--settings" in first:
                        idx = first.index("--settings")
                        first = first[:idx] + first[idx + 2:]
                    settings_p = None
            pids_before = set(socket_pids())
            try:
                res = _run_utf8(first, cwd=start_in, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                env=claude_worker_env(board))
            except OSError as e:
                if hook_was_staged:
                    agy.forget_claude_hooks(name)
                sys.exit(f"The launch failed: {e}")
            m = re.search(r"backgrounded\W+([0-9a-f]{8})", res.stdout)
            if res.returncode or not m:
                if hook_was_staged:
                    agy.forget_claude_hooks(name)
                hint = (f"\nThis account has not trusted {start_in}: run `cd {shlex.quote(start_in)} && "
                        f"{claude_line()}` once, accept the trust prompt, then /exit."
                        if "not trusted" in res.stdout else "")
                sys.exit(f"The launch failed (exit {res.returncode}):\n{res.stdout.strip()}{hint}")
            started_claude = True
        finally:
            if not started_claude:
                _restore_herdr_before_start()
        short = m.group(1)
        # From here the session runs: never restore the old Herdr record, and every stop below
        # still prints the message to send it.
        resend = (f"\nThe session runs; once that is settled, send it (by its socket from `board.py "
                  f"alive`, or the name {name}):\nmessage: {message}") if keepwarm else ""
        entry = poll(lambda: agent_entry(short), 10)
        sid = (entry or {}).get("sessionId")
        if not sid or not FULL_ID.fullmatch(sid):
            _note_claude_started_log(short)
            sys.exit(f"Launched {short}, but `claude agents --all --json` gives no full id for it." + resend)
        try:
            record_id(board, git, row, sid, f"Launched {name}, session {sid}, in {start_in}"
                      + (" with -w" if "-w" in opts else "") + f", by board.py launch at {{now}}; brief {brief_file}")
        except SystemExit as e:
            _note_claude_started_log(sid)
            sys.exit(f"{e}{resend}")
        if use_hook:
            old_meta = agy.read_claude_meta(row)
            earlier = [n for n in (old_meta.get("earlier_names") or [])
                       if isinstance(n, str) and agy.MAILBOX_NAME.match(n) and n != name]
            old_name = old_meta.get("name")
            if (isinstance(old_name, str) and agy.MAILBOX_NAME.match(old_name)
                    and old_name != name and old_name not in earlier):
                earlier.append(old_name)
            launch_acct = ACCOUNT["folder"] or os.environ.get("CLAUDE_CONFIG_DIR") or default_folder()
            try:
                agy.write_claude_meta(row, {
                    "row": row,
                    "name": name,
                    "session_id": sid,
                    "account": os.path.realpath(agy._fs_path(launch_acct)) if launch_acct else "",
                    "settings": str(settings_p),
                    "peer": peer_dir or "",
                    "earlier_names": earlier,
                })
            except (OSError, ValueError) as e:
                print(f"warning: launched {name}, but could not write Claude hook metadata ({e}).", file=sys.stderr)
    print(f"launched {name}: {sid}", file=sys.stderr)
    print(f"Remote Control: a launch under another account can come up without it. If {name} "
          f"is not in the claude.ai session list, type /remote-control {name} in it "
          f"(`{claude_line()} attach {short}`; one dialog, Continue).", file=sys.stderr)
    # The socket of this session only: its tasks folder, else the one socket whose pid had none
    # before the launch, in its folder. An older session there, or two new ones (sessions run in
    # spare processes, so pid order is not start order), give no socket rather than a wrong one.
    def new_owner():
        new = [p for p, folder in socket_pids().items() if folder in (start_in, home) and p not in pids_before]
        return new[0] if len(new) == 1 else None
    if keepwarm and not poll(lambda: keepwarm_armed(sid), wait):
        sys.exit(f"No 'keepwarm on for' in {sid}'s transcript after {wait:.0f}s. Look at it before "
                 "sending the brief (COMMANDS.md, Keep Warm)." + resend)
    resume_outcome = None
    if agy_keepwarm_resume:
        proc = pathlib.Path(os.environ.get("BOARD_PROC", "/proc"))
        default_acct = ACCOUNT["folder"] or os.environ.get("CLAUDE_CONFIG_DIR") or default_folder()
        kw_deadline = time.time() + wait
        kw_step = env_seconds("BOARD_POLL", 2.0)
        kw_lock = None
        try:
            while True:
                try:
                    kw_lock = agy.open_claude_session_lock(sid)
                except (OSError, ValueError) as e:
                    sys.exit(f"Keep Warm armed on {sid}, but could not acquire Claude session lock for {name} ({e})." + resend)
                init_pid = live_sessions().get(sid) or new_owner()
                if init_pid and not _proc_live_non_zombie(proc, init_pid):
                    init_pid = None
                kw_entry, kw_status = _find_claude_entry(sid, init_pid, default_acct)
                if kw_status == "failed":
                    sys.exit(f"Keep Warm armed on {sid}, but `claude agents --all --json` failed under session lock; "
                             "nothing stopped or resumed." + resend)
                kw_live = bool(init_pid) or sid in live_sessions() or sid in listed_sessions()
                if kw_status == "stopped" and kw_live:
                    sys.exit(f"Keep Warm armed on {sid}, but {name} still has a live process while listing says stopped; "
                             "nothing resumed." + resend)
                if kw_status in ("stopped", "missing") and not kw_live:
                    break  # already stopped; proceed directly to --bg --resume under lock
                if kw_status != "live" or not kw_entry:
                    sys.exit(f"Keep Warm armed on {sid}, but {name} is live with no matching listing under session lock; "
                             "refusing to stop it." + resend)
                kw_acct_raw = kw_entry.get("_account") or ACCOUNT["folder"]
                kw_acct_dir = kw_acct_raw or default_acct
                kw_state = kw_entry.get("state")
                kw_tasks = unfinished_tasks(sid, kw_acct_dir)
                kw_idle = (not kw_tasks) and (
                    idle(kw_entry, kw_acct_dir) or _keepwarm_has_no_turn(sid, kw_acct_dir))
                if kw_idle:
                    try:
                        _, fresh_kw_row, fresh_kw_co = _reload_active_row(
                            board, row, action="Keep Warm armed, not stopped",
                            expected_sid=sid, expected_vendor="claude",
                        )
                        resume_cwd_chk = home if os.path.isdir(home) else start_in
                        _claude_wake_preflight(fresh_kw_row, fresh_kw_co, sid,
                                               action="Keep Warm armed, not stopped", board=board)
                        ensure_worker_excludes(resume_cwd_chk, worker_names=wnames)
                    except SystemExit as e:
                        sys.exit(f"{e.code}{resend}")
                    stop_short = kw_entry.get("id") or short
                    unproven_done = kw_state == "done" and not kw_live
                    err = stop_and_wait_settled(sid, stop_short, kw_acct_raw, pid=init_pid,
                                                stop_wait=min(wait, float(os.environ.get("BOARD_SWITCH_WAIT", "60"))),
                                                allow_done_noop=unproven_done)
                    if err:
                        sys.exit(f"Keep Warm armed on {sid}, but stopping before resuming with the brief failed: {err}" + resend)
                    break
                # Session is actively working, blocked on a dialog, or running background tasks
                # (e.g. a concurrent sender resumed it before launch acquired the lock): never
                # kill a running turn! Release the lock before exiting or waiting for idle.
                try:
                    kw_lock.close()
                except OSError:
                    pass
                kw_lock = None
                if kw_state == "blocked" and not turn_ended(sid, kw_acct_dir) and not kw_tasks:
                    sys.exit(f"Keep Warm armed on {sid}, but {name} is blocked (may wait on a permission dialog); "
                             "refusing to stop it." + resend)
                left = kw_deadline - time.time()
                if left <= 0:
                    why = (f"unfinished background task(s): {'; '.join(kw_tasks[:5])}" if kw_tasks
                           else f"busy (state {kw_state})")
                    sys.exit(f"Keep Warm armed on {sid}, but {name} is {why}; refusing to stop a running turn." + resend)
                time.sleep(min(kw_step, left))

            resume_cwd = home if os.path.isdir(home) else start_in
            seen = {d.get("uuid") for _, d in transcript_entries(sid, OUTCOME)}
            pids_before = set(socket_pids())
            resume_started = time.time()
            res_resume = _run_utf8(claude + ["--bg", "--resume", sid, message], cwd=resume_cwd,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   env=claude_worker_env(board))
            if res_resume.returncode or "started a copy" in res_resume.stdout.lower():
                sys.exit(f"Keep Warm armed on {sid} and stopped, but resuming with the brief failed "
                         f"(exit {res_resume.returncode}):\n{res_resume.stdout.strip()[:400]}\n"
                         f"Session {sid} is stopped (check `claude agents --all` for any copy to `claude rm`), "
                         f"then wake it with `board.py wake {row} --message-file ...`.")
            resume_outcome = poll(lambda: wake_outcome(sid, seen), min(wait, 60.0))
            if use_hook and resume_outcome and resume_outcome != ("turn", None):
                agy.clear_claude_pending_ups(name)
                agy.restore_claude_dropped_wake(name, sid, resume_started)
        finally:
            if kw_lock is not None:
                try:
                    kw_lock.close()
                except OSError:
                    pass
        agy_log_commit(board, git, row,
                       f"Resumed {name} ({sid}) with brief after Keep Warm settled at {{now}}: "
                       + ("a turn ran" if resume_outcome == ("turn", None) else
                          f"prompt dropped ({cut(resume_outcome[1], 160)})" if resume_outcome else
                          f"no turn within {min(wait, 60.0):.0f}s"),
                       f"Board: {row} brief resumed", best_effort=True)
    out = []
    if herdr:
        try:
            out += herdr_open(board, git, row, checkout_fs, wt, label, sid) if wt and os.path.isdir(wt) else [
                f"herdr: {agy.normalize_utf8_text(home)} is in no linked worktree, so no workspace (COMMANDS.md, Herdr)"]
        except SystemExit as e:
            if agy_keepwarm_resume:
                sys.exit(f"{e}\nSession {sid} already resumed with the brief; attach by hand "
                         f"(`{claude_line()} attach {short}`).")
            sys.exit(f"{e}{resend}")
    pid = poll(lambda: live_sessions().get(sid) or new_owner(), min(10, wait))
    sock = f"{socket_dir()}/{pid}.sock" if pid and socket_dir() else None
    addr = f"uds:{sock}" if sock and os.path.exists(sock) else None
    runs_under = process_account(pid) if pid else None
    if ACCOUNT["folder"] and runs_under and not same_folder(runs_under, ACCOUNT["folder"]):
        sys.exit(f"{name} ({sid}) runs under {runs_under}, not the account account.env names "
                 f"({ACCOUNT['folder']}). It is left running: look at it (a wrapper that sets "
                 "CLAUDE_CONFIG_DIR?) before using it, or stop it." + resend)
    by_folder = bool(addr) and live_sessions().get(sid) != pid
    print(f"{name}  {sid}  " + (addr or "no socket found yet (`board.py alive` finds it after its first tool call)")
          + ("  (by its folder: the one new socket there, not yet tied to its id; if no reply comes, "
             "check `board.py alive`)" if by_folder else ""))
    for line in out:
        print(line)
    if agy_keepwarm_resume:
        if resume_outcome == ("turn", None):
            print("Keep Warm armed, stopped, settled, and resumed with the brief prompt; it replies to its inbox")
            return
        if resume_outcome:
            sys.exit(f"Keep Warm armed and resumed {name} ({sid}), but the brief prompt was dropped by a hook "
                     f"({resume_outcome[1]}). Nothing was sent again; attach (`{claude_line()} attach {short}`) "
                     "or decide before re-sending.")
        sys.exit(f"Keep Warm armed and resumed {name} ({sid}), but no turn appeared in its transcript within "
                 f"{min(wait, 60.0):.0f}s; check (`{claude_line()} attach {short}`) before sending anything.")
    if not keepwarm:
        print("the message went as its launch prompt; it replies to the address in it")
        return
    print(f"send it, by {addr or 'its socket from `board.py alive`'} or else by the name {name}:")
    print(f"message: {message}")


AGY_OFF = f"agy workers are off: LOCAL.md has no `- {agy.SWITCH}: on` line (the owner turns them on)"
COPILOT_OFF = f"copilot workers are off: LOCAL.md has no `- {copilot.SWITCH}: on` line (the owner turns them on)"


def agy_on(board, encoding=None):
    """Has the owner turned agy workers on in LOCAL.md (`- agy workers: on`)?"""
    return (local_value(board, agy.SWITCH, encoding) or "").strip().lower() == "on"


def copilot_on(board, encoding=None):
    """Has the owner turned copilot workers on in LOCAL.md (`- copilot workers: on`)?"""
    return (local_value(board, copilot.SWITCH, encoding) or "").strip().lower() == "on"


def copilot_allow_all_on(board, encoding=None):
    """Has the owner turned COPILOT_ALLOW_ALL=true on in LOCAL.md (`- copilot allow all: on`)?"""
    return (local_value(board, copilot.ALLOW_ALL_SWITCH, encoding) or "").strip().lower() == "on"


def copilot_sync_on(board, encoding=None):
    """Has the owner turned Copilot session sync on in LOCAL.md (`- copilot sync session: on`)?"""
    return (local_value(board, copilot.SYNC_SWITCH, encoding) or "").strip().lower() == "on"


def worker_switch_on(board, vendor, encoding=None):
    if vendor == "agy":
        return agy_on(board, encoding)
    if vendor == "copilot":
        return copilot_on(board, encoding)
    return False


def worker_off_message(vendor):
    return COPILOT_OFF if vendor == "copilot" else AGY_OFF


def agy_remote_on(board, encoding=None):
    """Has the owner turned agy Remote Control on in LOCAL.md (`- agy remote control: on`)?"""
    return (local_value(board, agy.REMOTE_SWITCH, encoding) or "").strip().lower() == "on"


def agy_project(board, label, for_review=False, action="Not launched"):
    """(resolved_id, display_name) for LOCAL.md's `- LABEL:` line, or (None, None) when absent.
    Exits with a clear refusal when the setting is malformed, missing in agy's projects folder,
    ambiguous or (with FOR_REVIEW) holds workspace resources or permission grants."""
    raw = local_value(board, label)
    if raw is None:
        return None, None
    try:
        return agy.resolve_project(raw, for_review=for_review)
    except ValueError as e:
        sys.exit(f"{action}: {e} (LOCAL.md `- {label}:`).")


NAMES_SWITCH = "vendor in names"  # the LOCAL.md line that has launch check a name's vendor suffix
STRICT_MCP_SWITCH = "strict MCP config"  # the LOCAL.md line that passes --strict-mcp-config to Claude


def strict_mcp_on(board):
    """Has the owner turned strict MCP config on in LOCAL.md (`- strict MCP config: on`)?"""
    return (local_value(board, STRICT_MCP_SWITCH) or "").strip().lower() == "on"


def started_id(cell):
    """Does a Session id CELL hold a session's id: a full one, or 8 hex digits with a letter
    among them (a short id; not a date like 20261208 or a word like pending)?"""
    return bool(FULL_ID.search(cell) or re.search(r"\b(?=[0-9]*[a-f])[0-9a-f]{8}\b", cell))


def name_refusal(board, lines, name, vendor, at, opts):
    """Why launch must refuse NAME for a VENDOR worker (row at line AT), or None. Only while
    LOCAL.md says `- vendor in names: on`: the name then ends in the vendor's suffix
    (vendors.SUFFIX) before any replacement number. One exception, for a row started before the
    switch: with --row naming a row whose name has no suffix and whose Session id cell holds an
    id (started_id), NAME may be that row's name or its replacement (ROW-N) without a suffix, so
    the row keeps its naming. The name to use puts the suffix before a replacement number."""
    if (local_value(board, NAMES_SWITCH) or "").strip().lower() != "on":
        return None
    has = vendors.name_vendor(name)
    if has == vendor:
        return None
    r = active_rows(lines)[at - section(lines, "Active")[0]] if at is not None else None
    rowkey = key(r["session"]) if r else ""
    suffixed = vendors.name_vendor(rowkey) if rowkey else None
    # The row's name without its own suffix: orc-9-cld -> orc-9.
    base = rowkey[:vendors._suffix_at_end(rowkey, suffixed).start()] if suffixed else rowkey
    own = re.fullmatch(rf"{re.escape(base)}(-\d+)?", name) if base else None
    if has is None and "--row" in opts and own and not suffixed and started_id(r["id"]):
        return None
    if has is None and own:  # the row's name or its replacement: orc-7-2 -> orc-7-cld-2
        want = f"{base}-{vendors.SUFFIX[vendor]}{own.group(1) or ''}"
        row_name = f"{base}-{vendors.SUFFIX[vendor]}"
    else:
        want = vendors.name_for(name, vendor)
        m = vendors._suffix_at_end(want, vendor)
        row_name = want[:m.start(1)] if m and m.group(1) else want
    long = " (shorter: a Herdr name has at most 32 characters)" if vendor in HERDR_VENDORS and len(want) > 32 else ""
    return (f"Not launched: {name} does not end in -{vendors.SUFFIX[vendor]}, the {vendor} suffix (LOCAL.md "
            f"`- {NAMES_SWITCH}: on`): launch it as {want}{long}, with its row named {row_name} or --row ROW.")


def agy_clean(board, git):
    """Exit when BOARD.md, DONE.md or log/ has uncommitted changes. An agy verb checks before it
    starts or types anything, so its own commit never takes another writer's edit."""
    if board_status_porcelain(board, git, board.name, "DONE.md", "log").strip():
        sys.exit(f"{board}, DONE.md or log/ has uncommitted changes; look at them and commit first.")


def agy_commit(b, git, msg, done):
    """commit() for an agy verb that has started agy or typed already: a failure says DONE (what
    happened, where agy runs) and that the board's log was not committed, with no traceback."""
    try:
        commit(b, git, msg)
    except (subprocess.CalledProcessError, OSError, UnicodeError) as e:
        sys.exit(f"{done} The board's log was not committed ({e}): look at the state folder.")


def agy_text_file(path, flag):
    """The text of the file given to FLAG (--file, --message-file): UTF-8, stripped. A plain
    refusal when it is missing, unreadable, not UTF-8 or empty."""
    try:
        text = pathlib.Path(path).read_text(encoding="utf-8").strip()
    except UnicodeError:
        sys.exit(f"{flag} {path}: the file is not UTF-8 text; nothing sent.")
    except OSError as e:
        sys.exit(f"{flag} {path}: the file cannot be read ({e.strerror or type(e).__name__}); nothing sent.")
    if not text:
        sys.exit(f"{flag} {path}: the file is empty; nothing sent.")
    return text


def agy_record(rowkey, rec, state):
    """Write the launch record REC of row ROWKEY. Exits, saying STATE (what runs now), when it
    cannot be written."""
    if agy.is_reserved_record_name(rowkey):
        sys.exit(f"Refusing to write launch record for reserved state name {rowkey!r}: {state}")
    try:
        agy.write_json(agy.record_path(rowkey), rec)
    except OSError as e:
        sys.exit(f"The launch record {agy.record_path(rowkey)} could not be written "
                 f"({e.strerror or type(e).__name__}): {state}")


def herdr_why(e):
    """A Herdr answer's problem, for a line: agy.result's own words, else that its shape is
    another."""
    return str(e) if isinstance(e, ValueError) else "Herdr answered in another shape"


def agy_refusal(board, name, cell, agent):
    """Why an agy or copilot launch or wake of NAME (its row's Model CELL; AGENT from --agent,
    or None for wake) must stop before anything runs, or None."""
    vendor = vendors.vendor_of({"model": cell})
    if agent and agent != vendor:
        return (f"--agent {agent}, but the row's Model cell reads {cell or 'nothing'}: set the cell to "
                f"`{agent} <model>` (`board.py row`), or pass --agent {vendor}")
    if vendor not in HERDR_VENDORS:
        return f"no adapter for the vendor {vendor}"
    no = vendors.refusal(cell)
    if no:
        return no
    if not worker_switch_on(board, vendor):
        return worker_off_message(vendor)
    if not agy.NAME.match(name):
        return (f"{name} cannot be a Herdr agent name ([a-z][a-z0-9_-], at most 32 characters): "
                "launch under a shorter name with --row")
    if agy.is_reserved_record_name(name):
        return f"{name} is a reserved state name and cannot be used for a worker"
    if os.environ.get("HERDR_ENV") != "1":
        return f"{vendor} workers run in Herdr panes: run this inside Herdr (HERDR_ENV=1)"
    return None


def make_worktree(checkout, wt, name):
    """Create the linked worktree WT of CHECKOUT on a new branch worktree-NAME from the
    remote's default branch, as Claude's `-w NAME` does; a linked worktree already at WT is
    kept. Returns a line saying which, or exits."""
    if os.path.exists(wt):
        if worktree_of(checkout, wt) != os.path.realpath(wt):
            sys.exit(f"{wt} exists but is not a linked worktree of {checkout}: look at it.")
        return f"worktree {wt} kept"
    git = ["git", "-C", checkout]
    try:  # no prompt, no stdin, bounded: a failed fetch leaves the last fetched base
        res = subprocess.run(git + ["fetch", "-q", "origin"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.PIPE, encoding="utf-8", errors="replace", timeout=120,
                             env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
        failed = res.returncode and (res.stderr.strip().splitlines() or [f"exit {res.returncode}"])[-1]
    except (OSError, subprocess.TimeoutExpired) as e:
        failed = str(e) or type(e).__name__
    if failed:
        print(f"git fetch origin failed ({failed[:200]}): the worktree starts from the last fetched base")
    res = subprocess.run(git + ["rev-parse", "--abbrev-ref", "origin/HEAD"], stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, encoding="utf-8", errors="replace")
    base = res.stdout.strip() if not res.returncode and res.stdout.strip() else "origin/main"
    # --no-track: Claude's worktree-* branches have no upstream either.
    res = subprocess.run(git + ["worktree", "add", "-q", "--no-track", "-b", f"worktree-{name}", wt, base],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
    if res.returncode:
        sys.exit(f"`git worktree add --no-track -b worktree-{name} {wt} {base}` failed: {res.stdout.strip()[:300]}")
    return f"worktree {wt} made on worktree-{name} from {base}"


def agy_workspace(checkout, wt):
    """The id of the Herdr workspace open on worktree WT, or None. Exits when Herdr cannot be
    read: a failed list must not read as "none is open", or a second workspace is opened."""
    try:
        for w in agy.result(["worktree", "list", "--cwd", checkout], timeout=30)["worktrees"]:
            if os.path.realpath(w.get("path") or "") == os.path.realpath(wt):
                return w.get("open_workspace_id")
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        sys.exit(f"Herdr's workspaces could not be read ({herdr_why(e)}); nothing started.")
    return None


def agy_pane(checkout, wt, label):
    """(pane id, line) of a pane in WT's Herdr workspace that runs only its shell: the open
    workspace's, else the root pane of one opened now. Exits when none can be had."""
    open_id = agy_workspace(checkout, wt)
    if open_id:
        try:
            panes = agy.result(["pane", "list", "--workspace", open_id])["panes"]
            infos = [agy.result(["pane", "process-info", "--pane", p["pane_id"]])["process_info"] for p in panes]
            if not all(isinstance(i, dict) for i in infos):
                raise TypeError("a `process_info` that is no object")
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            sys.exit(f"Workspace {open_id} is open on {wt}, but its panes could not be read ({herdr_why(e)}).")
        free = [i["pane_id"] for i in infos if runs_only_shell(i) and isinstance(i.get("pane_id"), str)]
        if not free:
            sys.exit(f"Workspace {open_id} is open on {wt}, but no pane runs only its shell: split one "
                     "(`herdr pane split`) and launch again.")
        return free[0], f"herdr: workspace {open_id} kept; pane {free[0]} (it ran only its shell)"
    try:
        res = agy.result(["worktree", "open", "--cwd", checkout, "--path", wt, "--label", label, "--no-focus"])
        ws, pane = res["workspace"], res["root_pane"]["pane_id"]
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        sys.exit(f"No Herdr workspace could be opened on {wt}: {herdr_why(e)}")
    linked = ws.get("worktree") if isinstance(ws, dict) else None
    if not (isinstance(linked, dict) and linked.get("is_linked_worktree")):
        sys.exit(f"Herdr opened workspace {ws.get('workspace_id') if isinstance(ws, dict) else ws} on {wt}, but "
                 "not as a linked worktree, so it is not nested. Look at it (COMMANDS.md, Herdr); nothing started.")
    return pane, f"herdr: workspace {ws.get('workspace_id')} ({label}) opened on {wt}; pane {pane}"


def agy_wait(value, default, usage, flag="--wait"):
    """FLAG VALUE (DEFAULT when None) as seconds: a positive finite number, or a refusal."""
    try:
        wait = float(default if value is None else value)
    except ValueError:
        wait = None
    if wait is None or not math.isfinite(wait) or wait <= 0:
        sys.exit(f"{flag} takes a positive number of seconds, not {value!r}. {usage}")
    return wait


def agy_by_hand(name, pane, text, row=None, runs=True, logged=False, record=None, vendor="agy"):
    """The hand steps that finish an agy or copilot launch or wake the kit stopped short of: read
    the pane, type TEXT once no dialog shows, record the session/conversation id in ROW (when
    given). RUNS false: the start failed, and the agent may be up behind a dialog all the same;
    its launch record is written (RECORD, marked not started), so `alive`, `send` and `stop` reach
    it once Herdr lists it. LOGGED: the board's log already says what happened."""
    steps = (f"{vendor} {'runs' if runs else 'may still run'} in pane {pane} as {name}"
             + ("" if logged else "; the board is not updated") + ". "
             f"Read it: `herdr agent read {name} --source visible` (a dialog is the owner's to answer). ")
    if not runs:
        steps += (f"Its launch record is written, marked not started ({record or agy.record_path(row or name)}): once "
                  f"`board.py alive` shows {name} live, `send` and `stop` reach it; if {vendor} is not up, launch "
                  "or wake again. ")
    steps += f"To finish by hand: `herdr agent prompt {name} {shlex.quote(text)}`"
    if row:
        if vendor == "copilot":
            steps += f", then `board.py row {row} id=<id>` with the session id from {record or agy.record_path(row)}"
        else:
            steps += (f", then `board.py row {row} id=<id>` with the conversation id from its status file "
                      f"({agy.status_path(name)})")
    return steps + "."


def agy_shell_line(wt, name, token="ATTEMPT", review_project=None, unset_review_project=False,
                   vendor="agy", allow_all=False, unset_allow_all=False,
                   review_state=None, review_row=None):
    """The one line the pane's shell runs before a Herdr worker starts: into WT, vendor env
    settings, then the marker that shows it ran (agy.ready_path; TOKEN names the attempt, and a
    dry run prints the word ATTEMPT for it)."""
    parts = [f"cd {shlex.quote(wt)}"]
    if vendor == "copilot":
        exports = [copilot.NO_AUTO_UPDATE, copilot.COMPACT]
        if allow_all:
            exports.append(copilot.ALLOW_ALL_ENV)
        else:
            parts.append("unset COPILOT_ALLOW_ALL")
    else:
        exports = [agy.COMPACT]
        if review_project:
            exports.append(f"{agy.REVIEW_PROJECT_ENV}={shlex.quote(review_project)}")
        elif unset_review_project:
            parts.append(f"unset {agy.REVIEW_PROJECT_ENV}")
    if review_state:
        exports.append(f"{herdr_workers.REVIEW_STATE_ENV}={shlex.quote(review_state)}")
    if review_row:
        exports.append(f"{herdr_workers.REVIEW_ROW_ENV}={shlex.quote(review_row)}")
    parts.append("export " + " ".join(exports))
    parts.append(f": > {shlex.quote(str(agy.ready_path(name, token)))}")
    return " && ".join(parts)


def start_agy(name, pane, wt, args, wait, text, row=None, pending=None, logged=False, record=None,
              review_project=None, unset_review_project=False, vendor="agy",
              allow_all=False, unset_allow_all=False, review_state=None, review_row=None):
    """Start agy or copilot as Herdr agent NAME in PANE (a shell pane), in WT, with ARGS. Returns
    the start time (epoch seconds, taken just before `herdr agent start`); PENDING, when given, is
    called with it first. Exits on a failure, saying what may run and how to finish by hand."""
    token = f"{os.getpid()}-{int(time.time() * 1000)}"
    ready = agy.ready_path(name, token)
    try:
        ready.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.unlink(str(ready))
        except FileNotFoundError:
            pass
    except OSError as e:
        sys.exit(f"{ready} could not be cleared ({e.strerror or type(e).__name__}); nothing started.")
    line = agy_shell_line(wt, name, token, review_project=review_project,
                          unset_review_project=unset_review_project, vendor=vendor,
                          allow_all=allow_all, unset_allow_all=unset_allow_all,
                          review_state=review_state, review_row=review_row)
    why = agy.failure(*agy.herdr(["pane", "run", pane, line], timeout=30))
    if why:
        sys.exit(f"`herdr pane run {pane}` failed ({why}): look at the pane; nothing started.")
    if poll(lambda: os.path.isfile(str(ready)) and not os.path.islink(str(ready)), 10) is not True:
        sys.exit(f"Pane {pane}'s shell did not run the kit's line within 10s (`cd` into {wt}, the compaction "
                 f"setting): look at it; nothing started.")
    try:
        os.unlink(str(ready))
    except OSError:
        pass
    if vendor == "agy":
        if agy.is_reserved_record_name(name):
            sys.exit(f"Not launched: {name} is a reserved state name; nothing started.")
        e = agy.forget_status(name)  # the kit's own status file of an earlier run of this name
        if e:
            sys.exit(f"The earlier status file of {name} ({agy.status_path(name)}) could not be removed "
                     f"({e.strerror or type(e).__name__}); nothing started.")
    started_at = time.time()
    if pending:
        pending(started_at)
    timeout = min(wait, 300)
    why = agy.failure(*agy.herdr(["agent", "start", name, "--kind", vendor, "--pane", pane,
                                  "--timeout", str(int(timeout * 1000)), "--"] + args, timeout=timeout + 30))
    if why:
        hint = (" (if stopped at folder trust, trust the main checkout once in `copilot`, or set "
                f"`- {copilot.ALLOW_ALL_SWITCH}: on` in LOCAL.md)" if vendor == "copilot" and "agent_not_ready" in why else "")
        sys.exit(f"{vendor} did not come up ready in pane {pane}: {why}{hint}. "
                 + agy_by_hand(name, pane, text, row, runs=False, logged=logged, record=record, vendor=vendor))
    return started_at


def await_copilot_events(name, sid, pane, wait, text, row=None, logged=False, started_at=None, require_settled=False):
    """Wait up to min(20, WAIT) seconds for Copilot's `events.jsonl` to appear with `session.start`
    matching SID (written at startup before any prompt). With REQUIRE_SETTLED (used on `wake`),
    also waits for `typing_read` to report settled before typing the wake prompt."""
    gone = object()
    refused = []

    def ready():
        if require_settled and started_at is not None:
            kind, why, _, word = copilot.typing_read(name, started_at, session_id=sid)
            if kind is None:
                return True
            if kind == "no":
                if word == copilot.STOPPED:
                    return gone
                refused.append(why)
                return "no"
            return None
        ev = copilot.parse_events(sid, since=started_at)
        if ev["readable"] and ev["started"] and (not ev["session_id"] or ev["session_id"] == sid):
            return True
        return gone if copilot.find(name)[0] == {} else None

    got = poll(ready, min(20, wait))
    if got is gone:
        done_word = "settled" if require_settled else "appeared"
        sys.exit(f"copilot started in pane {pane}, but Herdr no longer lists {name}: it exited before "
                 f"events.jsonl {done_word}. Nothing was typed. Read the pane ({pane})"
                 + ("." if logged else "; the board is not updated."))
    if got == "no":
        sys.exit(f"copilot started in pane {pane}, but nothing was typed: {refused[-1]}. "
                 + agy_by_hand(name, pane, text, row, logged=logged, vendor="copilot"))
    if got is not True:
        what = "did not settle" if require_settled else f"({copilot.events_path(sid)}) did not appear"
        sys.exit(f"copilot started in pane {pane}, but events.jsonl {what} "
                 f"within {min(20, wait):.0f}s, so a dialog cannot be ruled out and nothing was typed. "
                 + agy_by_hand(name, pane, text, row, logged=logged, vendor="copilot"))


def await_status(name, pane, started_at, wait, text, row=None, logged=False):
    """Wait up to min(20, WAIT) seconds for agy's status line to write a status file after
    STARTED_AT (agy runs it at startup) that shows it idle or a dialog open: its first writes
    may show another state ("authenticating"; TESTED.md, Workers in `agy`). Stops early when
    Herdr says the agent is gone: agy exited. Exits, with the hand steps, when no status file
    comes; a state other than idle is then refused by the prompt."""
    gone = object()

    def settled():
        st = agy.fresh(name, started_at)
        if st is not None and (st.get("agent_state") == "idle" or bool(st.get("tool_confirmation_pending"))):
            return True
        return gone if agy.find(name)[0] == {} else None  # only Herdr's "not found" ends the wait
    if poll(settled, min(20, wait)) is gone:
        sys.exit(f"agy started in pane {pane}, but Herdr no longer lists {name}: it exited before its "
                 f"status line showed it idle. Nothing was typed. Read the pane ({pane})"
                 + ("." if logged else "; the board is not updated."))
    if agy.fresh(name, started_at) is None:
        sys.exit(f"agy started in pane {pane}, but its status line wrote no status file within "
                 f"{min(20, wait):.0f}s, so a dialog cannot be ruled out and nothing was typed. "
                 + agy_by_hand(name, pane, text, row, logged=logged))


def agy_sharing(wt, rowkey):
    """(row, Herdr agent name, its entry or None, why, vendor) of another row's Herdr worker whose
    launch record points at worktree WT and that Herdr lists, or cannot be asked about; None when
    no other row's live worker is there. Two workers in one worktree would share staged files."""
    real = os.path.realpath(wt)
    try:
        records = sorted(agy.state_dir().glob("*.json"))
    except OSError:
        records = []
    for path in records:
        if path.name.endswith(".status.json") or path.name == f"{rowkey}.json":
            continue
        rec = agy.read_json(path)
        other, held = rec.get("name"), rec.get("worktree")
        if not (isinstance(other, str) and other and isinstance(held, str) and os.path.realpath(held) == real):
            continue
        v = rec.get("vendor") if rec.get("vendor") in HERDR_VENDORS else "agy"
        a, why = agy.find(other)
        if a is None or a.get("agent") in HERDR_VENDORS:
            return path.name[:-len(".json")], other, a, why, (a.get("agent") if isinstance(a, dict) and a.get("agent") in HERDR_VENDORS else v)
    return None


def agy_shared_line(wt, shared):
    """The refusal for agy_sharing's answer SHARED on worktree WT, without what to do next."""
    v = shared[4] if len(shared) > 4 else "agy"
    stage_dir = vendor_stage(v)
    return (f"{wt} is the worktree of {shared[0]}'s {v} worker {shared[1]}, which "
            + (f"runs in Herdr (pane {shared[2].get('pane_id')})" if shared[2] else
               f"cannot be ruled out as running ({agy.unread(shared[3])})")
            + f": two workers in one worktree would share `{stage_dir}/`.")


def agy_holder(lines, wt, rowkey):
    """The key of another Active Herdr-worker row whose launch record points at worktree WT, live
    or not; None when there is none."""
    real = os.path.realpath(wt)
    for r in active_rows(lines):
        other = key(r["session"])
        if other == rowkey or vendors.vendor_of(r) not in HERDR_VENDORS:
            continue
        held = agy.read_json(agy.record_path(other)).get("worktree")
        if isinstance(held, str) and held and os.path.realpath(held) == real:
            return other
    return None


def _other_owned_worker_names(skip_rowkey):
    """Worker names currently owned (as `name` or `earlier_names`) by launch records or Claude
    hook metadata of rows other than SKIP_ROWKEY, so retiring one row never deletes another row's
    live worker state."""
    owned = set()
    try:
        records = sorted(agy.state_dir().glob("*.json"))
    except OSError:
        records = []
    for p in records:
        if agy.is_reserved_record_name(p.stem):
            continue
        other_row = p.stem
        if other_row == skip_rowkey:
            continue
        rec = agy._read_regular_json(p)
        if not rec:
            continue
        cur = rec.get("name")
        if isinstance(cur, str) and cur:
            owned.add(cur)
        for prev_n in (rec.get("earlier_names") if isinstance(rec.get("earlier_names"), list) else ()):
            if isinstance(prev_n, str) and prev_n:
                owned.add(prev_n)
    croot = agy.claude_hooks_root()
    if not os.path.islink(str(croot)) and croot.is_dir():
        try:
            metas = sorted(croot.glob("*.meta.json"))
        except OSError:
            metas = []
        for p in metas:
            other_row = p.name[:-len(".meta.json")]
            if other_row == skip_rowkey:
                continue
            rec = agy._read_regular_json(p)
            if not rec:
                continue
            cur = rec.get("name")
            if isinstance(cur, str) and cur:
                owned.add(cur)
            for prev_n in (rec.get("earlier_names") if isinstance(rec.get("earlier_names"), list) else ()):
                if isinstance(prev_n, str) and prev_n:
                    owned.add(prev_n)
    owned.update(agy.live_worker_reservations(skip_rowkey=skip_rowkey))
    return owned


class _LaunchReservation:
    """Atomically reserve worker NAME for ROW under `.launch.lock` across launch / launch_agy."""

    def __init__(self, name, row, enabled=True):
        self.name = name
        self.row = row
        self.enabled = enabled
        self.reserved = False

    def __enter__(self):
        if not self.enabled:
            return self
        if agy.is_reserved_record_name(self.name) or agy.is_reserved_record_name(self.row):
            bad = self.name if agy.is_reserved_record_name(self.name) else self.row
            sys.exit(f"Not launched: {bad} is a reserved state name and cannot be used for a worker.")
        try:
            with agy.open_launch_lock():
                if self.name in _other_owned_worker_names(self.row):
                    sys.exit(f"The name {self.name} is owned by another row's mailbox/hooks (cross-vendor collision): "
                             f"launch under another name (--row {self.row} keeps the row); nothing started.")
                agy.reserve_worker_name(self.name, self.row)
                self.reserved = True
        except (OSError, ValueError) as e:
            sys.exit(f"Not launched: could not acquire launch lock or reserve worker name {self.name} ({e}).")
        return self

    def __exit__(self, exc_type, exc, tb):
        if self.reserved:
            agy.release_worker_reservation(self.name, self.row)
        return False


def agy_forget(row, vendor=None, rec=None, quiet=False):
    """Remove what the kit keeps of an agy or copilot ROW outside the board, once the row is gone
    (`retire`, `done`, or replacement Claude `launch`): its launch record, status file,
    hooks/plugin dir, mailbox, markers and send records (including any earlier replacement worker
    names not owned by another row), so a later row does not inherit them. Never follows a
    symlinked launch record and never removes reserved shared or orchestrator state files
    (`inbox-seen.json`, `watcher.json`, `orchestrator.json`, `orchestrator.status.json`).
    Returns paths that could not be removed."""
    rowkey = key(row["session"])
    reserved = agy.is_reserved_record_name(rowkey)
    rec_path = agy.record_path(rowkey)
    if rec is None:
        raw = {} if (reserved or os.path.islink(str(rec_path))) else agy.read_json(rec_path)
        rec = raw if isinstance(raw, dict) and not _herdr_record_identity_problem(raw, rowkey) else {}
    elif not isinstance(rec, dict):
        rec = {}
    rec_name = rec.get("name")
    name = rec_name if isinstance(rec_name, str) and agy.NAME.match(rec_name) else rowkey
    v = vendor or (rec.get("vendor") if rec.get("vendor") in HERDR_VENDORS else vendors.vendor_of(row))
    other_owned = _other_owned_worker_names(rowkey)
    raw_earlier = rec.get("earlier_names") if isinstance(rec.get("earlier_names"), list) else ()
    prior = [n for n in raw_earlier
             if isinstance(n, str) and agy.NAME.match(n) and not agy.is_reserved_record_name(n)
             and n not in other_owned]
    all_names = []
    for cand in [name, rowkey] + prior:
        if cand and not agy.is_reserved_record_name(cand) and cand not in all_names and cand not in other_owned:
            all_names.append(cand)
    paths = ([] if reserved else [rec_path]) + [agy.status_path(n) for n in all_names]
    kept = []
    for n in all_names:
        kept += agy.forget_ready(n)
        kept += agy.forget_mailbox(n)
        if agy.NAME.match(n):
            if v == "copilot":
                kept += copilot.forget_plugin(n)
            else:
                kept += agy.forget_hooks(n)
    row_is_mine = (not reserved) and (rowkey not in other_owned)
    safe_name = name if (name and not agy.is_reserved_record_name(name) and name not in other_owned) else None
    kept += agy.forget_sends(rowkey, safe_name, match_row_as_worker=row_is_mine)
    for n in prior:
        kept += agy.forget_sends(rowkey, n, match_row_as_worker=row_is_mine)
    for path in paths:
        try:
            os.unlink(str(path))
        except FileNotFoundError:
            pass
        except OSError:
            kept.append(path)
    if not quiet:
        for path in kept:
            print(f"  {path} could not be removed: remove it by hand")
    return kept


def claude_forget(row):
    """Remove what the kit keeps for a Claude ROW's mailbox outside the board once the row is
    gone (`retire`, `done`): its Claude hook metadata, settings JSON, mailbox, and send records
    (sparing any reserved name or worker name owned by another active row)."""
    rowkey = key(row["session"])
    reserved = agy.is_reserved_record_name(rowkey)
    meta = agy.read_claude_meta(rowkey)
    mname = meta.get("name")
    name = mname if isinstance(mname, str) and agy.MAILBOX_NAME.match(mname) else rowkey
    other_owned = _other_owned_worker_names(rowkey)
    raw_earlier = meta.get("earlier_names") if isinstance(meta.get("earlier_names"), list) else ()
    prior = [n for n in raw_earlier
             if isinstance(n, str) and agy.MAILBOX_NAME.match(n) and not agy.is_reserved_record_name(n)
             and n not in other_owned]
    all_names = []
    for cand in [name, rowkey] + prior:
        if (cand and agy.MAILBOX_NAME.match(cand) and not agy.is_reserved_record_name(cand)
                and cand not in all_names and cand not in other_owned):
            all_names.append(cand)
    kept = []
    kept += agy.forget_claude_meta(rowkey)
    for n in all_names:
        kept += agy.forget_mailbox(n)
        kept += agy.forget_claude_hooks(n)
    row_is_mine = (not reserved) and (rowkey not in other_owned)
    safe_name = name if (name and not agy.is_reserved_record_name(name) and name not in other_owned) else None
    kept += agy.forget_sends(rowkey, safe_name, match_row_as_worker=row_is_mine)
    for n in prior:
        kept += agy.forget_sends(rowkey, n, match_row_as_worker=row_is_mine)
    for path in kept:
        print(f"  {path} could not be removed: remove it by hand")


def launch_agy(board, lines, git, name, row, at, cell, agent, opts):
    """`launch NAME --agent agy|copilot`: see agy.py and copilot.py. The row must exist; only its
    Session id cell and its log are written. Claude options (--model, --effort, --permission-mode,
    --no-keepwarm) are refused: the model is the row's."""
    vendor = vendors.vendor_of({"model": cell})
    if vendor == "claude" and agent in HERDR_VENDORS:
        vendor = agent
    art = "an agy" if vendor == "agy" else f"a {vendor}"
    claude_only = [o for o in ("--model", "--effort", "--permission-mode", "--keepwarm", "--no-keepwarm") if o in opts]
    if claude_only:
        sys.exit(f"{', '.join(claude_only)}: Claude options; {art} worker's model is its row's Model cell.")
    if "--brief" not in opts or ("-w" in opts and "--in" in opts):
        sys.exit(LAUNCH_USAGE)
    if not row or at is None:
        sys.exit(f"No Active row for {opts.get('--row') or name}: add the row first (or pass --row).")
    row = key(active_rows(lines)[at - section(lines, "Active")[0]]["session"])
    if agy.is_reserved_record_name(row) or agy.is_reserved_record_name(name):
        bad = row if agy.is_reserved_record_name(row) else name
        sys.exit(f"Not launched: {bad} is a reserved state name and cannot be used for a worker.")
    no = agy_refusal(board, name, cell, agent if "--agent" in opts else None)
    if "--agent" not in opts and not no:
        no = f"the row's Model cell names {vendor}: pass --agent {vendor}"
    no = no or name_refusal(board, lines, name, vendor, at, opts)
    if no:
        sys.exit(no)
    _, model, effort = vendors.parse_model_cell(cell)
    brief_file = pathlib.Path(opts["--brief"]).resolve()
    if not brief_file.is_file():
        sys.exit(f"No brief at {brief_file}.")
    checkout = row_checkout(board, active_rows(lines)[at - section(lines, "Active")[0]], strict=True)
    if not checkout:
        sys.exit(NO_CHECKOUT)
    wait = agy_wait(opts.get("--wait"), "120", LAUNCH_USAGE)
    label = opts.get("--label") or name
    if "-w" in opts:
        wt = f"{checkout}/.claude/worktrees/{name}"
    else:
        wt = worktree_of(checkout, str(pathlib.Path(opts.get("--in", checkout)).resolve()))
        if not wt:
            sys.exit(f"{opts.get('--in', checkout)} is in no linked worktree of {checkout}: {art} worker "
                     "runs in its own worktree (-w makes one).")
    kit = os.path.dirname(os.path.realpath(__file__))
    if vendor == "agy":
        rc = agy_remote_on(board)
        proj_id, proj_name = agy_project(board, agy.PROJECT_KEY, for_review=False, action="Not launched")
        rev_proj_id, _ = agy_project(board, agy.REVIEW_PROJECT_KEY, for_review=True, action="Not launched")
        usage_state = str(board.parent.resolve())
        agy_cfg = agy.usage_config_dir(usage_state)
        hdir = agy.hooks_dir(name)
        no = agy.locale_refusal(wt, kit, agy.state_dir(), checkout, brief_file, usage_state, hdir,
                                *((agy_cfg,) if agy_cfg else ()),
                                *(p for p in (proj_id, proj_name, rev_proj_id) if p))
    else:
        allow_all = copilot_allow_all_on(board)
        sync_session = copilot_sync_on(board)
        pdir = copilot.plugin_dir(name)
        no = copilot.locale_refusal(wt, kit, copilot.state_dir(), checkout, brief_file,
                                    str(board.parent.resolve()), copilot.copilot_home(), pdir)
    if no:  # before Herdr is asked anything and before any path is resolved
        sys.exit(f"Not launched: {no}.")
    agy_clean(board, git)
    cur_row = active_rows(lines)[at - section(lines, "Active")[0]]
    rec_path = agy.record_path(row)
    row_started = started_id(cur_row.get("id", ""))
    if os.path.islink(str(rec_path)):
        hint = _herdr_clear_record_hint(row, rec_path, has_record=True, row_started=row_started)
        sys.exit(f"Not launched: the launch record of {row} ({rec_path}) cannot be used (is a symlink): {hint}.")
    prev = agy.read_json(rec_path)
    if os.path.lexists(str(rec_path)):
        id_prob = "could not be read" if not prev else _herdr_record_identity_problem(prev, row)
        if id_prob:
            hint = _herdr_clear_record_hint(row, rec_path, has_record=True, row_started=row_started)
            sys.exit(f"Not launched: the launch record of {row} ({rec_path}) cannot be used ({id_prob}): {hint}.")
    elif row_started:
        hint = _herdr_clear_record_hint(row, rec_path, has_record=False, row_started=True)
        sys.exit(f"Not launched: no launch record at {rec_path} while {row} says a worker was started: {hint}.")
    earlier = prev.get("name") if isinstance(prev.get("name"), str) else None
    for who in [name] + sorted({earlier, row} - {name, None, ""}):
        a, why = agy.find(who)
        if a is None:
            sys.exit(f"{agy.unread(why)}, so a running agent named {who} cannot be ruled out; nothing started.")
        if who == name and a:
            sys.exit(f"A Herdr agent named {name} runs already: `board.py alive`, or stop it first.")
        if a.get("agent") in HERDR_VENDORS:
            sys.exit(f"The row's {a.get('agent')} worker {who} still runs in Herdr (pane {a.get('pane_id')}): stop it "
                     f"first (`board.py stop {row}`); a replacement starts after the old one ends.")
    shared = agy_sharing(wt, row)
    if shared:
        sys.exit(agy_shared_line(wt, shared) + " Stop it first, or give this one its own worktree (-w); "
                 "nothing started.")
    for r in active_rows(lines):  # one Herdr name, one row: `alive`, `send` and `stop` go by the record's name
        other = key(r["session"])
        if other != row and vendors.vendor_of(r) in HERDR_VENDORS:
            orec = agy.read_json(agy.record_path(other))
            other_names = {orec.get("name")} | {n for n in (orec.get("earlier_names") or []) if isinstance(n, str)}
            if name in other_names:
                sys.exit(f"The name {name} is the one {other}'s launch record holds: `alive`, `send` and `stop` of "
                         f"{other} would reach this worker. Launch under another name (--row {row} keeps the row); "
                         "nothing started.")
    if name in _other_owned_worker_names(row):
        sys.exit(f"The name {name} is owned by another row's mailbox/hooks (cross-vendor collision): "
                 f"launch under another name (--row {row} keeps the row); nothing started.")
    held = agy_holder(lines, wt, row)  # with -w too, and also a stopped one: its staged brief would be replaced
    if held:
        held_vendor = vendors.vendor_of(row_for(lines, held) or {})
        held_vendor = held_vendor if held_vendor in HERDR_VENDORS else vendor
        stage_dir = vendor_stage(held_vendor)
        sys.exit(f"{wt} holds the staged files of {held}'s {held_vendor} worker (its launch record names the folder), "
                 f"stopped or not: one worktree holds one {held_vendor} worker's `{stage_dir}/`. Retire {held} first, "
                 "or give this one a worktree of its own; nothing started.")

    if vendor == "copilot":
        with _LaunchReservation(name, row, enabled=("--dry-run" not in opts)):
            return _launch_copilot(board, lines, git, name, row, wt, checkout, label, model, effort,
                                   brief_file, wait, kit, prev, allow_all, sync_session, opts)

    if "--dry-run" in opts:
        real = os.path.realpath(wt) if os.path.exists(wt) else wt
        common = (agy.git_common_dir(real) if os.path.exists(wt) else None) or f"{checkout}/.git"
        args = agy.agy_args(model, effort, agy.settings(real, name, kit, usage_state=usage_state),
                            [common, str(hdir)],
                            remote_control=rc, remote_control_name=name if rc else None, project=proj_id)
        print(f"row {row}; brief {brief_file}; dry run, nothing started:")
        print(f"  worktree {wt}" + (" (kept)" if os.path.exists(wt) else
                                   f" (git worktree add --no-track -b worktree-{name} from origin's default branch)"))
        print(f"  stage the brief, the report script, RULES.md and WORKER.md in {real}/{agy.STAGE}/")
        print(f"  stage worker-scoped mailbox hooks in {hdir}/.agents/hooks.json")
        print(f"  herdr: a pane of the workspace on {real} that runs only its shell (opened, label {label}, if none is)")
        print("  herdr pane run <pane> "
              + shlex.quote(agy_shell_line(real, name, review_project=rev_proj_id,
                                           review_state=usage_state, review_row=row)) + "; wait for the marker")
        print(f"  herdr agent start {name} --kind agy --pane <pane> --timeout {int(min(wait, 300) * 1000)} -- "
              f"{' '.join(shlex.quote(a) for a in args)}")
        print(f"  herdr agent prompt {name} {shlex.quote(agy.rename_prompt(name))}")
        print(f"  herdr agent prompt {name} {shlex.quote(agy.first_prompt(name))}")
        print(f"  record the conversation id (its status file, {agy.status_path(name)}) in {row}'s Session id cell")
        return
    wnames = tuple(dict.fromkeys(w for w in (row, name) if w))
    ensure_worker_excludes(checkout, include_worktrees_dir=("-w" in opts), worker_names=wnames,
                           install_always=not os.path.exists(wt))
    if not os.path.exists(wt):
        _verify_new_worktree_ref_excludes(checkout, wnames)
    with _LaunchReservation(name, row, enabled=True):
        made = make_worktree(checkout, wt, name)
        wt = os.path.realpath(wt)
        ensure_worker_excludes(wt, worker_names=wnames)
        common = agy.git_common_dir(wt)
        if not common:
            sys.exit(f"git cannot read {wt}: look at it; nothing started.")
        try:
            hdir = agy.ensure_hooks(name, kit, wt)
        except OSError as e:
            sys.exit(f"The agy mailbox hooks could not be staged in {hdir}: {e}. "
                     f"No agy was started and no pane or workspace was opened; what exists: {made}.")
        agy_stage(board, lines, wt, brief_file, name, kit,
                  f"No agy was started and no pane or workspace was opened; what exists: {made}.", row)
        args = agy.agy_args(model, effort, agy.settings(wt, name, kit, usage_state=usage_state),
                            [common, str(hdir)],
                            remote_control=rc, remote_control_name=name if rc else None, project=proj_id)
        pane, opened = agy_pane(checkout, wt, label)
        first = agy.first_prompt(name)
        rec = {"name": name, "row": row, "vendor": "agy", "worktree": wt, "pane": pane, "model": model, "effort": effort,
               "add_dirs": [common, str(hdir)], "hooks_dir": str(hdir), "mailbox_hook": True,
               "args": args, "brief": str(brief_file), "launched": stamp(), "started": False}
        prev_names = [n for n in (prev.get("earlier_names") or []) if isinstance(n, str) and agy.NAME.match(n)]
        if earlier and agy.NAME.match(earlier) and earlier != name and earlier not in prev_names:
            prev_names.append(earlier)
        if prev_names:
            rec["earlier_names"] = [n for n in prev_names if n != name]
        if rev_proj_id:
            rec["review_project"] = rev_proj_id
        before = prev.get("conversation") if isinstance(prev.get("conversation"), str) else None
        earlier_wt = prev.get("worktree") if isinstance(prev.get("worktree"), str) else None
        if before and earlier_wt and os.path.realpath(earlier_wt) == wt:
            rec["conversation"] = before
        elif before or full_id(row_for(lines, row) or {"id": ""}):
            rec["earlier_conversation"] = before or full_id(row_for(lines, row))
            print(f"{row}: its earlier conversation {rec['earlier_conversation']}"
                  + (f" was in {earlier_wt}" if earlier_wt else "") + f"; this launch is in {wt} and starts a new one.")

        def pending(started_at):
            rec["started_at"] = started_at
            agy_record(row, rec, "nothing started.")
        started_at = start_agy(name, pane, wt, args, wait, first, row, pending=pending, review_project=rev_proj_id,
                               review_state=usage_state, review_row=row)
        rec["started"] = True
        agy_record(row, rec, f"agy runs as {name} in pane {pane}; the board is not updated. "
                   f"Read the pane, then stop it (`board.py stop {row}`: its record holds the start time) and "
                   "launch again.")
        await_status(name, pane, started_at, wait, first, row)
        rename = agy.rename_prompt(name)
        no = agy.prompt(name, rename, started_at)
        if no:
            sys.exit(("The rename: " if agy.unsure(no) else "The brief was not sent: ")
                     + f"{no}. " + agy_by_hand(name, pane, first, row))
        rename_wait = min(15, wait)

        def renamed():
            st = agy.fresh(name, started_at) or {}
            c = st.get("conversation_id")
            title = st.get("conversation_title")
            kind, why, _, word = agy.typing_read(name, started_at)
            if kind == "no":
                return ("no", word, why)
            if kind is None and isinstance(c, str) and FULL_ID.fullmatch(c):
                if title is None or title == name:
                    return ("ok", c, None)
            return None
        got = poll(renamed, rename_wait)
        if got and got[0] == "no":
            if got[1] == agy.STOPPED:
                sys.exit(f"agy ({name}, pane {pane}) took {rename}, but Herdr no longer lists it and no conversation "
                         f"id came: it exited. Read the pane ({pane}); the board is not updated.")
            sys.exit(f"The brief was not sent after {rename}: {got[2]}. " + agy_by_hand(name, pane, first, row))
        if not got:
            kind, why, _, word = agy.typing_read(name, started_at)
            if kind is not None:
                if word == agy.STOPPED:
                    sys.exit(f"agy ({name}, pane {pane}) took {rename}, but Herdr no longer lists it and no conversation "
                             f"id came: it exited. Read the pane ({pane}); the board is not updated.")
                sys.exit(f"The brief was not sent after {rename}: {why}. " + agy_by_hand(name, pane, first, row))
            st_now = agy.fresh(name, started_at) or {}
            c_now = st_now.get("conversation_id")
            if isinstance(c_now, str) and FULL_ID.fullmatch(c_now):
                print(f"{name}: {rename} did not confirm title {name!r} within {rename_wait:.0f}s "
                      f"(got {st_now.get('conversation_title')!r}); sending the brief")
            else:
                print(f"{name}: {rename} did not set a conversation id within {rename_wait:.0f}s; sending the brief")
        no = agy.prompt(name, first, started_at)
        if no:
            sys.exit(("The brief: " if agy.unsure(no) else "The brief was not sent: ")
                     + f"{no}. " + agy_by_hand(name, pane, first, row))
        gone = object()

        def conversation():
            st = agy.fresh(name, started_at) or {}
            c = st.get("conversation_id")
            if isinstance(c, str) and FULL_ID.fullmatch(c):
                return c
            a, _ = agy.find(name)  # an unread Herdr is not "gone": the wait goes on
            return gone if a is not None and a.get("agent") != "agy" else None
        conv = poll(conversation, wait)
        if conv is gone:
            sys.exit(f"agy ({name}, pane {pane}) took its brief, but Herdr no longer lists it and no conversation "
                     f"id came: it exited. Read the pane ({pane}); the board is not updated.")
        if not conv:
            sys.exit(f"agy runs as {name} in pane {pane} and has its brief, but no conversation id came "
                     f"within {wait:.0f}s ({agy.status_path(name)}). Read it later and record it with "
                     f"`board.py row {row} id=<id>`.")
        rec["conversation"] = conv
        agy_record(row, rec, f"agy runs as {name} in pane {pane}, conversation {conv}; the board is not updated. "
                   f"Record it: `board.py row {row} id={conv}`.")
        notes = ["auto mode"]
        if rc:
            notes.append("Remote Control on")
        if proj_id:
            notes.append(f"project {proj_name}")
        try:
            record_id(board, git, row, conv, f"Launched {name} (agy {model}{' ' + effort if effort else ''}, "
                      f"{', '.join(notes)}), conversation {conv}, in {wt}, Herdr pane {pane}, by board.py launch at "
                      f"{{now}}; brief {brief_file}")
        except (SystemExit, subprocess.CalledProcessError, OSError) as e:
            why = e.code if isinstance(e, SystemExit) else str(e)
            sys.exit(f"{why} agy runs as {name} in pane {pane}, conversation {conv}.")
        print(f"launched {name}: agy conversation {conv}")
        for line in (made, opened, f"herdr: agent {name} in pane {pane}; the brief went as its first prompt "
                     f"({agy.STAGE}/BRIEF.md)", f"attach: open pane {pane} in Herdr"):
            print(line)


def _launch_copilot(board, lines, git, name, row, wt, checkout, label, model, effort,
                    brief_file, wait, kit, prev, allow_all, sync_session, opts):
    """Copilot half of launch_agy after all shared validation and exclusivity checks pass."""
    pdir = copilot.plugin_dir(name)
    state_dir_str = str(board.parent.resolve())
    if "--dry-run" in opts:
        real = os.path.realpath(wt) if os.path.exists(wt) else wt
        common = (copilot.git_common_dir(real) if os.path.exists(wt) else None) or f"{checkout}/.git"
        args = copilot.copilot_args(model, effort, [common], pdir,
                                    session_id="<uuid>", name=name, sync_session=sync_session)
        print(f"row {row}; brief {brief_file}; dry run, nothing started:")
        print(f"  worktree {wt}" + (" (kept)" if os.path.exists(wt) else
                                   f" (git worktree add --no-track -b worktree-{name} from origin's default branch)"))
        print(f"  stage the brief, the report script, RULES.md and WORKER.md in {real}/{copilot.STAGE}/")
        print(f"  stage worker-scoped preToolUse guard plugin (with mailbox hooks) in {pdir}")
        print(f"  herdr: a pane of the workspace on {real} that runs only its shell (opened, label {label}, if none is)")
        print("  herdr pane run <pane> "
              + shlex.quote(agy_shell_line(real, name, vendor="copilot", allow_all=allow_all,
                                           review_state=state_dir_str, review_row=row)) + "; wait for the marker")
        print(f"  herdr agent start {name} --kind copilot --pane <pane> --timeout {int(min(wait, 300) * 1000)} -- "
              f"{' '.join(shlex.quote(a) for a in args)}")
        print(f"  herdr agent prompt {name} {shlex.quote(copilot.rename_prompt(name))}")
        print(f"  herdr agent prompt {name} {shlex.quote(copilot.first_prompt(name))}")
        print(f"  record the session id in {row}'s Session id cell")
        return

    wnames = tuple(dict.fromkeys(w for w in (row, name) if w))
    ensure_worker_excludes(checkout, include_worktrees_dir=("-w" in opts), worker_names=wnames,
                           install_always=not os.path.exists(wt))
    if not os.path.exists(wt):
        _verify_new_worktree_ref_excludes(checkout, wnames)
    made = make_worktree(checkout, wt, name)
    wt = os.path.realpath(wt)
    ensure_worker_excludes(wt, worker_names=wnames)
    common = copilot.git_common_dir(wt)
    if not common:
        sys.exit(f"git cannot read {wt}: look at it; nothing started.")
    try:
        pdir = copilot.ensure_plugin(name, kit, wt=wt)
    except OSError as e:
        sys.exit(f"The copilot guard plugin could not be staged in {pdir}: {e}. "
                 f"No copilot was started and no pane or workspace was opened; what exists: {made}.")
    agy_stage(board, lines, wt, brief_file, name, kit,
              f"No copilot was started and no pane or workspace was opened; what exists: {made}.",
              row, vendor="copilot")
    sid = copilot.new_session_id()
    args = copilot.copilot_args(model, effort, [common], pdir,
                                session_id=sid, name=name, sync_session=sync_session)
    pane, opened = agy_pane(checkout, wt, label)
    first = copilot.first_prompt(name)
    rec = {"name": name, "row": row, "vendor": "copilot", "worktree": wt, "pane": pane,
           "model": model, "effort": effort, "session_id": sid, "conversation": sid,
           "add_dirs": [common], "plugin_dir": str(pdir), "mailbox_hook": True,
           "args": args, "brief": str(brief_file),
           "launched": stamp(), "started": False, "allow_all": allow_all, "sync_session": sync_session}
    earlier_c = prev.get("name") if isinstance(prev.get("name"), str) else None
    prev_names_c = [n for n in (prev.get("earlier_names") or []) if isinstance(n, str) and agy.NAME.match(n)]
    if earlier_c and agy.NAME.match(earlier_c) and earlier_c != name and earlier_c not in prev_names_c:
        prev_names_c.append(earlier_c)
    if prev_names_c:
        rec["earlier_names"] = [n for n in prev_names_c if n != name]
    before = prev.get("session_id") or prev.get("conversation")
    earlier_wt = prev.get("worktree") if isinstance(prev.get("worktree"), str) else None
    row_old = full_id(row_for(lines, row) or {"id": ""})
    old_id = row_old or before
    if old_id and old_id != sid:
        rec["earlier_conversation"] = old_id
        if earlier_wt and os.path.realpath(earlier_wt) != wt:
            print(f"{row}: its earlier session {old_id} was in {earlier_wt}; this launch is in {wt} and starts {sid}.")

    unset_all = (not allow_all) and bool(prev.get("allow_all"))

    def pending(started_at):
        rec["started_at"] = started_at
        agy_record(row, rec, "nothing started.")
    started_at = start_agy(name, pane, wt, args, wait, first, row, pending=pending,
                           vendor="copilot", allow_all=allow_all, unset_allow_all=unset_all,
                           review_state=state_dir_str, review_row=row)
    rec["started"] = True
    agy_record(row, rec, f"copilot runs as {name} in pane {pane}; the board is not updated. "
               f"Read the pane, then stop it (`board.py stop {row}`: its record holds the start time) and "
               "launch again.")
    await_copilot_events(name, sid, pane, wait, first, row, started_at=started_at)
    rename = copilot.rename_prompt(name)
    no = copilot.prompt(name, rename, started_at, session_id=sid)
    if no:
        sys.exit(("The rename: " if copilot.unsure(no) else "The brief was not sent: ")
                 + f"{no}. " + agy_by_hand(name, pane, first, row, vendor="copilot"))
    rename_wait = min(15, wait)

    def renamed():
        kind, why, _, word = copilot.typing_read(name, started_at, session_id=sid)
        if kind == "no":
            return ("no", word, why)
        if kind is None:
            return ("ok", None, None)
        return None
    got = poll(renamed, rename_wait)
    if got and got[0] == "no":
        if got[1] == copilot.STOPPED:
            sys.exit(f"copilot ({name}, pane {pane}) took {rename}, but Herdr no longer lists it: it exited. "
                     f"Read the pane ({pane}); the board is not updated.")
        sys.exit(f"The brief was not sent after {rename}: {got[2]}. "
                 + agy_by_hand(name, pane, first, row, vendor="copilot"))
    if not got:
        kind, why, _, word = copilot.typing_read(name, started_at, session_id=sid)
        if kind is not None:
            if word == copilot.STOPPED:
                sys.exit(f"copilot ({name}, pane {pane}) took {rename}, but Herdr no longer lists it: it exited. "
                         f"Read the pane ({pane}); the board is not updated.")
            sys.exit(f"The brief was not sent after {rename}: {why}. "
                     + agy_by_hand(name, pane, first, row, vendor="copilot"))
    no = copilot.prompt(name, first, started_at, session_id=sid)
    if no:
        sys.exit(("The brief: " if copilot.unsure(no) else "The brief was not sent: ")
                 + f"{no}. " + agy_by_hand(name, pane, first, row, vendor="copilot"))
    notes = ["allow-all-tools", "guard plugin"]
    if allow_all:
        notes.append("COPILOT_ALLOW_ALL=true")
    if sync_session:
        notes.append("sync on")
    try:
        record_id(board, git, row, sid, f"Launched {name} (copilot {model}{' ' + effort if effort else ''}, "
                  f"{', '.join(notes)}), session {sid}, in {wt}, Herdr pane {pane}, by board.py launch at "
                  f"{{now}}; brief {brief_file}")
    except (SystemExit, subprocess.CalledProcessError, OSError) as e:
        why = e.code if isinstance(e, SystemExit) else str(e)
        sys.exit(f"{why} copilot runs as {name} in pane {pane}, session {sid}.")
    print(f"launched {name}: copilot session {sid}")
    for line in (made, opened, f"herdr: agent {name} in pane {pane}; the brief went as its first prompt "
                 f"({copilot.STAGE}/BRIEF.md)", f"attach: open pane {pane} in Herdr"):
        print(line)


def agy_inbox_file(board, lines, name, wt, checkout=None, rowkey=None):
    """(the inbox file agy worker NAME's reports go to, is it in the state folder?). One
    `board.py inbox` reads: INBOX_<row>.md at the root of a worktree under
    <checkout>/.claude/worktrees/, else (a worktree made elsewhere, given with --in)
    inbox/<row>.md in the state folder. The row is ROWKEY, the one launch and wake resolved
    (`--row` may name a row the worker's name does not lead to); without it, NAME's row. Nothing
    is written. The checkout is the row's repo checkout in LOCAL.md, unless CHECKOUT gives it (peer)."""
    if not rowkey:
        row = row_for(lines, name)
        rowkey = key(row["session"]) if row else name
    else:
        row = row_for(lines, rowkey)
    checkout = (row_checkout(board, row) or "") if checkout is None else checkout
    checkout_fs = agy._fs_path(checkout)
    if checkout_fs and os.path.dirname(os.path.realpath(wt)) == os.path.realpath(f"{checkout_fs}/.claude/worktrees"):
        return f"{wt.rstrip('/')}/INBOX_{rowkey}.md", False
    return str(board.parent.resolve() / "inbox" / f"{rowkey}.md"), True


def agy_inbox(board, lines, name, wt, rowkey=None):
    """agy_inbox_file's file, for staging: the state folder's inbox/ is made when the file goes
    there."""
    path, in_state = agy_inbox_file(board, lines, name, wt, rowkey=rowkey)
    if in_state:
        (board.parent.resolve() / "inbox").mkdir(exist_ok=True)
    return path


ORCHESTRATOR = "orchestrator"  # the orchestrator's session name, as RULES.md gives it


def peer(board_file, sender, recipient, cwd):
    """Who and where the worker RECIPIENT is, for a message from the worker SENDER whose script
    runs in the folder CWD (bin/agy-report --to). No verb: the report script imports it. It reads
    BOARD_FILE, LOCAL.md beside it and the recipient's launch record, each as UTF-8 whatever the
    locale, writes nothing and runs no command. Returns a dict: `row` (the recipient's row key),
    `vendor`, `worktree` (its real path), `session` (its Session id cell's id, or ""), `inbox`
    (the sender's inbox file), `sender_vendor`, and for an agy recipient `name` (its Herdr name:
    its record's, else its row key) and `started_at` (its record's, or None). Raises ValueError
    with a one-line refusal: agy workers off; no Active row for either name; both names on one
    row; two Claude workers; a recipient whose row names no worktree of its own; CWD outside the
    sender's worktree; an agy recipient whose launch record names another worktree than its
    row; a Claude sender whose row names no worktree of its own. The board decides who and
    where: a worktree only a launch record names is not taken.
    CWD and the paths returned are as the os functions take them under this locale."""
    def path(text):  # a path read from a UTF-8 file, as this locale's file names are spelled
        return os.fsdecode(text.encode("utf-8", "surrogateescape"))
    board = pathlib.Path(board_file)
    try:
        lines = board.read_text(encoding="utf-8").split("\n")
        agy_is_on = agy_on(board, "utf-8")
        cop_is_on = copilot_on(board, "utf-8")
        s_row, r_row = row_for(lines, sender), row_for(lines, recipient)
    except UnicodeError:
        raise ValueError(f"{board} or LOCAL.md beside it is not UTF-8 text")
    except (StopIteration, IndexError):
        raise ValueError(f"{board} holds no Active table")
    except SystemExit as e:  # a malformed Repos table: repos_table's message, as peer's error
        raise ValueError(str(e))
    if not agy_is_on and not cop_is_on:
        if any(row and vendors.vendor_of(row) == "copilot" for row in (s_row, r_row)):
            raise ValueError(f"copilot workers are off (LOCAL.md has no `- {copilot.SWITCH}: on`): Claude workers "
                             "message each other with SendMessage")
        raise ValueError(f"agy workers are off (LOCAL.md has no `- {agy.SWITCH}: on`): Claude workers message "
                         "each other with SendMessage")
    if recipient == ORCHESTRATOR:
        raise ValueError(f"{ORCHESTRATOR} is the orchestrator, not a worker: use a report (TAG and text, no --to)")
    for who, row in ((sender, s_row), (recipient, r_row)):
        if not row:
            raise ValueError(f"no Active row for {who}")
    s_key, r_key = key(s_row["session"]), key(r_row["session"])
    if s_key == r_key:
        raise ValueError(f"{sender} and {recipient} are the same row ({r_key}): a worker does not message itself")
    s_vendor, r_vendor = vendors.vendor_of(s_row), vendors.vendor_of(r_row)
    if s_vendor not in HERDR_VENDORS and r_vendor not in HERDR_VENDORS:
        raise ValueError(f"{s_key} and {r_key} are both Claude workers: use SendMessage")
    if "agy" in (s_vendor, r_vendor) and not agy_is_on:
        raise ValueError(f"agy workers are off (LOCAL.md has no `- {agy.SWITCH}: on`): Claude workers message "
                         "each other with SendMessage")
    if "copilot" in (s_vendor, r_vendor) and not cop_is_on:
        raise ValueError(f"copilot workers are off (LOCAL.md has no `- {copilot.SWITCH}: on`): Claude workers "
                         "message each other with SendMessage")
    try:
        r_co = row_checkout(board, r_row, "utf-8", strict=True)
        s_co = row_checkout(board, s_row, "utf-8", strict=True)
    except SystemExit as e:
        raise ValueError(str(e))
    if not r_co or not s_co:
        raise ValueError(NO_CHECKOUT)
    r_co_p, s_co_p = path(r_co), path(s_co)
    r_main, s_main = os.path.realpath(r_co_p), os.path.realpath(s_co_p)
    r_wt_raw = worktree_path(r_co_p, r_row)
    r_wt = os.path.realpath(path(r_wt_raw)) if r_wt_raw else r_main
    if r_wt == r_main:
        raise ValueError(f"{r_key}'s row names no worktree of its own (its Worktree cell): the kit writes no "
                         "message into the main checkout")
    if not os.path.isdir(r_wt):
        raise ValueError(f"{r_key}'s worktree, as its row names it, is no folder")
    s_wt_raw = worktree_path(s_co_p, s_row)
    s_wt, here = (os.path.realpath(path(s_wt_raw)) if s_wt_raw else s_main), os.path.realpath(cwd)
    if s_vendor not in HERDR_VENDORS and s_wt == s_main:  # every folder under the checkout would pass for its worktree
        raise ValueError(f"{s_key}'s row names no worktree of its own (its Worktree cell), so a run under its name "
                         "cannot be told from another worker's: ask the orchestrator to pass it on")
    if here != s_wt and not here.startswith(s_wt.rstrip("/") + "/"):
        raise ValueError(f"this runs outside {s_key}'s worktree, as its row names it (its Worktree cell): run it "
                         "from that worktree, or have the orchestrator correct the row")
    out = {"row": r_key, "vendor": r_vendor, "worktree": r_wt, "sender_vendor": s_vendor}
    held = FULL_ID.search(r_row["id"])
    out["session"] = held.group(0) if held else ""
    if s_vendor in HERDR_VENDORS:
        out["inbox"] = agy_inbox_file(board, lines, sender, s_wt, s_co_p, s_key)[0]
    else:
        out["inbox"] = path(inbox_path(board, lines, sender, checkout=s_co))
    if r_vendor in HERDR_VENDORS:
        r_rec_path = agy.record_path(r_key)
        rec = {} if os.path.islink(str(r_rec_path)) else agy.read_json(r_rec_path)
        id_prob = _herdr_record_identity_problem(rec, r_key) if rec else "unreadable"
        at = rec.get("worktree")
        if isinstance(at, str) and at and os.path.realpath(path(at)) != r_wt:
            raise ValueError(f"{r_key}'s launch record names another worktree than its row (its Worktree cell): "
                             "the board decides where a message goes; correct the row")
        name = rec.get("name")
        out["name"] = name if (not id_prob and isinstance(name, str) and agy.NAME.match(name)) else r_key
        out["started_at"] = None if id_prob else agy.number(rec.get("started_at"))
        out["mailbox_hook"] = False if id_prob else bool(rec.get("mailbox_hook"))
        if r_vendor == "copilot":
            out["session"] = agy_conversation(r_row, rec) or ""
    else:
        acct = _read_only_account_folder(board)
        expected_peer = os.path.join(r_wt, KIT_MESSAGES_DIR)
        has_hook, mb_name, _ = agy.claude_has_mailbox_hook(
            r_key, out["session"], current_account=acct, expected_peer=expected_peer)
        if has_hook:
            out["name"] = mb_name
            out["mailbox_hook"] = True
    return out


def agy_stage(board, lines, wt, brief_file, name, kit, left="Nothing started.", rowkey=None, vendor="agy"):
    """Stage in worktree WT what agy or copilot worker NAME reads and runs: its brief (kept as
    staged when BRIEF_FILE is None), the report script with the worker's inbox file (its row's:
    ROWKEY) and the state folder's ADDRESS file, RULES.md and WORKER.md. Exits when a file
    cannot be staged, saying LEFT: what exists by then."""
    stage_fn = copilot.stage if vendor == "copilot" else agy.stage
    stage_dir = vendor_stage(vendor)
    stage_path = os.path.join(wt, stage_dir)
    if os.path.islink(stage_path):
        sys.exit(f"The worker's files could not be staged in {wt}/{stage_dir}: "
                 f"{stage_path} is a symlink: the kit writes only into a folder of the worktree. {left}")
    wnames = tuple(dict.fromkeys(w for w in (rowkey, name) if w))
    pid_s = os.getpid()
    stage_files = (".gitignore", "BRIEF.md", "WORKER.md", "RULES.md", "report", "report.json")
    stage_probes = (tuple(f"{stage_dir}/{fn}" for fn in stage_files)
                    + tuple(f"{stage_dir}/.{fn}.{pid_s}.tmp" for fn in stage_files)
                    + (f"{stage_dir}/messages/probe.md", f"{stage_dir}/messages/.message.{pid_s}.tmp"))
    try:
        ensure_worker_excludes(
            wt,
            worker_names=wnames,
            extra_patterns=(f"/{stage_dir}/",),
            extra_probes=stage_probes,
        )
    except SystemExit as e:
        sys.exit(f"{e.code} {left}")
    try:
        stage_fn(wt, brief_file, name, kit, agy_inbox(board, lines, name, wt, rowkey),
                 board.parent.resolve() / "ADDRESS")
    except (OSError, UnicodeError) as e:
        sys.exit(f"The worker's files could not be staged in {wt}/{stage_dir}: {e}. {left}")


def agy_worker(row):
    """(Herdr agent name, launch record) of an agy or copilot ROW: the name its last launch used,
    from the record kept by row, else the row's own name."""
    rowkey = key(row["session"])
    if agy.is_reserved_record_name(rowkey):
        return rowkey, {}
    rec_path = agy.record_path(rowkey)
    if os.path.islink(str(rec_path)):
        return rowkey, {}
    rec = agy.read_json(rec_path)
    name = rec.get("name")  # a name of another type or reserved name is not a worker name
    return (name if isinstance(name, str) and name and not agy.is_reserved_record_name(name) else rowkey), rec


def _herdr_clear_record_hint(rowkey, rec_path, has_record=True, row_started=False):
    """Recovery guidance when a Herdr launch record is unusable or missing on a started row."""
    steps = [f"confirm in Herdr that no agent runs for {rowkey} (/exit in its pane if one does)"]
    if has_record:
        steps.append(f"remove {rec_path}")
    if row_started:
        steps.append(f"clear its Session id (`board.py row {rowkey} id=pending`)")
    if len(steps) == 1:
        return steps[0]
    if len(steps) == 2:
        return f"{steps[0]}, then {steps[1]}"
    return f"{steps[0]}, then {steps[1]} and {steps[2]}"


def agy_record_refusal(rowkey, rec, what, row=None):
    """Exit with one line when ROWKEY is reserved or the launch record REC of ROWKEY is a
    symlink, unreadable on disk, missing a valid agent identity, or holds a value of the wrong
    type or reserved identity: WHAT was not done."""
    if agy.is_reserved_record_name(rowkey):
        sys.exit(f"{what}: {rowkey} is a reserved state name and cannot be used as a worker.")
    rec_path = agy.record_path(rowkey)
    row_started = started_id((row or {}).get("id", ""))
    hint = _herdr_clear_record_hint(rowkey, rec_path, has_record=True, row_started=row_started)
    sentence = f"{hint[:1].upper()}{hint[1:]}."
    if os.path.islink(str(rec_path)):
        sys.exit(f"{what}: the launch record of {rowkey} ({rec_path}) cannot be used: is a symlink. {sentence}")
    if os.path.lexists(str(rec_path)) and not rec:
        sys.exit(f"{what}: the launch record of {rowkey} ({rec_path}) cannot be used: could not be read. {sentence}")
    no = _herdr_record_identity_problem(rec, rowkey)
    if no:
        sys.exit(f"{what}: the launch record of {rowkey} ({rec_path}) cannot be used: {no}. {sentence}")


AGY_UNREAD = {}  # row key -> why Herdr could not be read for it (agy_how), for the lines that say so


def agy_how(row):
    """liveness()'s HOW for an agy or copilot ROW: "herdr" when Herdr runs an agent of that
    vendor under its name, None when Herdr says it runs none, and "unknown" when that is not
    known: outside Herdr, or when Herdr could not be read (AGY_UNREAD then holds why)."""
    if os.environ.get("HERDR_ENV") != "1":
        return "unknown"
    v = vendors.vendor_of(row)
    a, why = agy.find(agy_worker(row)[0])
    if a is None:
        AGY_UNREAD[key(row["session"])] = why
        return "unknown"
    return "herdr" if a.get("agent") == v else None


def agy_unread(row):
    """Why an agy or copilot ROW whose HOW is "unknown" was not read, for `alive` and `resume`."""
    v = vendors.vendor_of(row)
    if os.environ.get("HERDR_ENV") != "1":
        return f"unknown: {v} workers are read through Herdr; run this inside Herdr"
    return f"unknown: {agy.unread(AGY_UNREAD.get(key(row['session']), 'no answer'))}"


def agy_alive_line(row):
    """The `alive` line of an agy or copilot ROW, after its name."""
    name, rec = agy_worker(row)
    if os.environ.get("HERDR_ENV") != "1":
        return agy_unread(row)
    v = vendors.vendor_of(row)
    if v == "copilot":
        live, line = copilot.live_line(name, session_id=agy_conversation(row, rec),
                                       context_limit=CONTEXT_LIMIT, since=rec.get("started_at"))
    else:
        live, line = agy.live_line(name, context_limit=CONTEXT_LIMIT)
    if live is False and state_word(row) == "running":  # not when Herdr could not be read
        line += "  <- the row says running"
    return line


AGY_WAKE_PROMPT = ("You were stopped and are woken now. Read your inbox file, your handoff if you "
                   f"wrote one and any unread message in `{agy.STAGE}/messages/`, then go on with your brief "
                   f"({agy.STAGE}/WORKER.md says how you report); "
                   f"report one line: `python3 {agy.STAGE}/report UPDATE \"<your state and next step>\"`.")


def _worker_typing_read(vendor, name, since, sid=None):
    return copilot.typing_read(name, since, session_id=sid) if vendor == "copilot" else agy.typing_read(name, since)


def _worker_prompt(vendor, name, text, since, sid=None):
    return copilot.prompt(name, text, since, session_id=sid) if vendor == "copilot" else agy.prompt(name, text, since)


def agy_target(lines, name, verb):
    """(row, Herdr agent name, record) for `stop`/`send` NAME, which must name an agy or copilot
    row (or a numbered launch of one) that the kit launched. Exits otherwise."""
    row = row_for(lines, name)
    if not row:
        sys.exit(f"No Active row for {name}.")
    vendor = vendors.vendor_of(row)
    if vendor not in HERDR_VENDORS:
        sys.exit(f"{key(row['session'])} is a Claude row: `board.py {verb}` is for agy/copilot workers "
                 "(Claude: SendMessage and `claude stop`, COMMANDS.md).")
    if not (AGY["on"] if vendor == "agy" else COPILOT["on"]):
        sys.exit(worker_off_message(vendor) + f". A worker that still runs is stopped in its pane (/exit), or with `board.py {verb}` "
                 "once the line is back.")
    agent_name, rec = agy_worker(row)
    if os.environ.get("HERDR_ENV") != "1":
        sys.exit(f"{vendor} workers are reached through Herdr: run this inside Herdr (HERDR_ENV=1).")
    rowkey = key(row["session"])
    rec_path = agy.record_path(rowkey)
    row_started = started_id(row.get("id", ""))
    if os.path.islink(str(rec_path)):
        hint = _herdr_clear_record_hint(rowkey, rec_path, has_record=True, row_started=row_started)
        sys.exit(f"Nothing typed: the launch record of {rowkey} ({rec_path}) is a symlink. "
                 f"{hint[:1].upper()}{hint[1:]}.")
    if not rec:
        hint = _herdr_clear_record_hint(rowkey, rec_path, has_record=os.path.lexists(str(rec_path)),
                                        row_started=row_started)
        sys.exit(f"No launch record for {rowkey} that can be read ({rec_path}): the start time "
                 f"of its {vendor} is not known, so a dialog in its pane cannot be ruled out and nothing is "
                 f"typed. {hint[:1].upper()}{hint[1:]}.")
    if agy.number(rec.get("started_at")) is None:
        sys.exit(f"The launch record of {rowkey} ({agy.record_path(rowkey)}) holds no start time that can be "
                 f"read, so a dialog in its pane cannot be ruled out and nothing is typed. Stop the {vendor} by "
                 f"hand (/exit in its pane), then `board.py wake {rowkey}`.")
    agy_record_refusal(rowkey, rec, "Nothing typed", row=row)
    rec_vendor = rec.get("vendor") or "agy"
    if rec_vendor != vendor:
        sys.exit(f"Nothing typed: the launch record of {rowkey} ({agy.record_path(rowkey)}) is for {rec_vendor}, "
                 f"but the row's Model cell names {vendor}: restore the Model cell to `{rec_vendor} ...` "
                 f"(or confirm in Herdr that no agent runs for {rowkey}, /exit in its pane if one does, first).")
    return row, agent_name, rec


def agy_conversation(row, rec):
    """The conversation/session id of the agy or copilot worker that ROW's launch record REC is
    of, or None: the row's Session id, else the record's. Not the row's id when the record marks
    it as the earlier worktree's (`earlier_conversation`)."""
    sid = full_id(row)
    if sid and sid == rec.get("earlier_conversation"):
        sid = None
    return sid or (rec.get("session_id") if isinstance(rec.get("session_id"), str) else None) or (
        rec.get("conversation") if isinstance(rec.get("conversation"), str) else None)


def agy_keep_conversation(row, rec, name):
    """Before the status file of agy worker NAME is removed: the conversation id it holds, when
    neither ROW nor the launch record REC holds one, is written into the record. Returns the
    id the worker can be woken with (the row's, the record's, or the one just kept), or None."""
    conv = agy_conversation(row, rec)
    if conv or vendors.vendor_of(row) != "agy":
        return conv
    held = agy.status(name).get("conversation_id")
    if not (isinstance(held, str) and FULL_ID.fullmatch(held)):
        return None
    rec["conversation"] = held
    rowkey = key(row["session"])
    try:
        agy.write_json(agy.record_path(rowkey), rec)
        print(f"{name}: its conversation id {held} was only in its status file; kept in its launch record. "
              f"Record it: `board.py row {rowkey} id={held}`.")
    except OSError as e:
        print(f"{name}: its conversation id is {held} (its launch record could not be written: "
              f"{e.strerror or type(e).__name__}). Record it: `board.py row {rowkey} id={held}`.")
    return held


def agy_stop(board, lines, git, args):
    """`stop NAME [--interrupt] [--wait SECONDS]`: end an agy or copilot worker with /exit,
    unless it is not settled or a dialog may be open (refused at once). With --interrupt, a
    worker in a running turn first gets the Esc key (cancels the turn, approves nothing); an open
    dialog is refused, since Esc would answer it and a dialog is the owner's alone; /exit follows
    once the typing check passes, waited for up to --wait seconds. From an agy orchestrator, also
    stops an idle Claude row."""
    usage = "stop NAME [--interrupt] [--wait SECONDS]"
    if not args or args[0].startswith("-"):
        sys.exit(usage)
    rest, wait, interrupt = args[1:], None, False
    while rest:
        a = rest.pop(0)
        if a == "--wait" and rest:
            wait = rest.pop(0)
        elif a == "--interrupt":
            interrupt = True
        else:
            sys.exit(usage)
    wait = agy_wait(wait, "30", usage)
    probe = row_for(lines, args[0])
    if probe and vendors.vendor_of(probe) == "claude" and agy.is_agy_session():
        if interrupt:
            sys.exit("Not stopped: --interrupt applies only to agy/copilot workers; for a Claude worker, attach to check it.")
        return claude_stop(board, lines, git, probe, wait)
    row, name, rec = agy_target(lines, args[0], "stop")
    vendor = vendors.vendor_of(row)
    sid = agy_conversation(row, rec)
    agy_clean(board, git)
    rowkey, since, esc, settled = key(row["session"]), rec.get("started_at"), False, True

    def woken():
        conv = agy_conversation(row, rec)
        kind = "session" if vendor == "copilot" else "conversation"
        return f"; wake with `board.py wake {args[0]}` ({kind} {conv})" if conv else ""
    kind, why, curable, word = _worker_typing_read(vendor, name, since, sid)
    if word == agy.STOPPED:  # Herdr says no such agent: it ended by itself (the owner's /exit, a crash)
        agy_keep_conversation(row, rec, name)
        if vendor == "agy" and not agy.is_reserved_record_name(name):
            agy.forget_status(name)  # an agy started later under this name must not pass on this file
        done = f"{name}: already stopped (Herdr lists no such agent)" + woken()
        agy_log_commit(board, git, rowkey,
                       f"{vendor} worker {name} was already stopped at {{now}}: Herdr lists no such agent"
                       + ("; its status file was removed" if vendor == "agy" else ""),
                       f"Board: {rowkey} already stopped", done=done)
        print(done)
        return
    if interrupt and word == agy.WORD_DIALOG:  # Esc cancels a prompt, which answers it: the owner's alone
        sys.exit(f"Not stopped: {why}. A permission prompt is the owner's alone to answer, and Esc would "
                 "cancel it: no Esc was sent.")
    if interrupt and kind is not None:
        if not curable:  # Esc cancels a turn; it mends no record, status file or Herdr
            sys.exit(f"Not stopped: {why}." + ("" if word == agy.WORD_DIALOG else
                                               " Esc cannot cure that, so none was sent."))
        esc_at = time.time()
        no = agy.interrupt(name)
        if agy.esc_unsure(no):  # Herdr gave no answer: the key may be in the pane, and a turn may be lost
            done = f"{name}: {no}. /exit was not sent."
            agy_log_commit(board, git, rowkey,
                           f"Esc to {vendor} worker {name} at {{now}}, Herdr gave no answer (it may have reached "
                           "it); /exit was not sent",
                           f"Board: {rowkey} Esc unanswered", done=done)
            sys.exit(done)
        if no:
            sys.exit(f"Not stopped: {no}.")
        esc = True
        if vendor == "agy":
            since = max(since, esc_at)

        def ready():
            a, _ = agy.find(name)
            if a is not None and a.get("agent") != vendor:
                return "gone"
            return _worker_typing_read(vendor, name, since, sid)[0] is None
        settled = poll(ready, wait)
        if settled == "gone":  # ended at the Esc: there is nothing left to type /exit into
            agy_keep_conversation(row, rec, name)
            if vendor == "agy" and not agy.is_reserved_record_name(name):
                agy.forget_status(name)
            done = f"{name}: stopped (it ended at the Esc; no /exit was typed)" + woken()
            agy_log_commit(board, git, rowkey,
                           f"Interrupted {vendor} worker {name} (Esc) at {{now}}; it ended at that, and Herdr lists "
                           "it no more",
                           f"Board: {rowkey} stopped", done=f"Esc was sent to {name}. " + done)
            print(done)
            return
    elif kind is not None:  # a plain stop the check refuses: the hint goes by this check, the one that refused
        sys.exit(f"Not stopped: {why}." + (" `stop --interrupt` sends Esc first: it cancels a running turn "
                                           "and approves nothing." if curable and word != agy.WORD_DIALOG else ""))
    if esc:
        AGY["on"], COPILOT["on"] = agy_on(board), copilot_on(board)
        fresh_row, fresh_name, fresh_rec = agy_target(board.read_text(encoding="utf-8").split("\n"), args[0], "stop")
        if fresh_name != name or fresh_rec.get("started_at") != rec.get("started_at"):
            sys.exit(f"Not stopped: {rowkey}'s launch record changed while waiting after Esc; read its pane first.")
        row, rec = fresh_row, fresh_rec
    no = _worker_prompt(vendor, name, "/exit", since, sid)
    if no and esc and agy.STALE in no:  # held against the Esc, not against the start
        no += "; nothing was written since the Esc, so what it was sent for may still be there"
    if no and esc and not agy.unsure(no):
        done = (f"{name}: interrupted (Esc), but /exit could not be typed"
                + ("" if settled is True else f" (its pane did not settle within {wait:.0f}s)") + f": {no}. Read its pane.")
        agy_log_commit(board, git, rowkey,
                       f"Interrupted {vendor} worker {name} (Esc) at {{now}}; /exit was not sent: {cut(no, 200)}",
                       f"Board: {rowkey} interrupted", done=f"Esc was sent to {name}. " + done)
        sys.exit(done)
    if no and not agy.unsure(no):
        fresh = _worker_typing_read(vendor, name, since, sid) if not interrupt else None
        sys.exit(f"Not stopped: {no}." + (" `stop --interrupt` sends Esc first: it cancels a running turn "
                                          "and approves nothing."
                                          if fresh and fresh[2] and fresh[3] != agy.WORD_DIALOG else ""))
    sent = "/exit may have reached it (Herdr gave no answer)" if no else "/exit sent"
    last = {}

    def gone():  # only Herdr's "not found" (or another agent under the name) says the worker ended
        last["a"], last["why"] = agy.find(name)
        return last["a"] is not None and last["a"].get("agent") != vendor
    stopped = poll(gone, wait)
    if stopped:
        agy_keep_conversation(row, rec, name)
        if vendor == "agy" and not agy.is_reserved_record_name(name):
            agy.forget_status(name)
        left = ""
    elif last["a"] is None:
        left = f"{agy.unread(last['why'])} after it, so it is not known to be stopped"
    else:
        left = f"Herdr still lists it after {wait:.0f}s"
    log_text = ((f"Interrupted {vendor} worker {name} (Esc), then stopped it (/exit) at {{now}}" if esc else
                 f"Stopped {vendor} worker {name} (/exit) at {{now}}")
                + ("" if stopped else "; still listed by Herdr" if last["a"] is not None else "; Herdr could not be read after it")
                + ("; Herdr gave no answer to the /exit prompt" if no else ""))
    done = f"{name}: " + ("stopped" + woken() if stopped else f"{sent}, but {left}: read its pane.")
    agy_log_commit(board, git, rowkey, log_text, f"Board: {rowkey} stopped",
                   done=("Esc and /exit were" if esc else "/exit was") + f" sent to {name}. " + done)
    if not stopped:
        sys.exit(done)
    print(done)


AGY_SEND_WAIT = "3600"  # default 1 hour wait for a busy agy worker (run in the background)


def agy_log_commit(board, git, rowkey, text, msg, done=None, best_effort=False):
    """Append TEXT to log/ROWKEY.md and commit ONLY that log file (never rewriting BOARD.md, so a
    background `send` that waited minutes never clobbers a concurrent board edit). Serializes
    concurrent log and board commits via board_commit_lock() and retries briefly on transient git
    lock contention. With BEST_EFFORT, a failed write or git commit prints a note to stderr and
    returns False."""
    try:
        with board_commit_lock(board):
            log_path_out = append_log(board, rowkey, fill(text))
            rel = str(log_path_out.relative_to(board.parent))
            last_err = None
            for attempt in range(4):
                try:
                    subprocess.run(git + ["add", "--", rel], check=True, stderr=subprocess.PIPE)
                    subprocess.run(git + ["commit", "-q", "-m", msg, "--", rel], check=True, stderr=subprocess.PIPE)
                    print(msg, file=sys.stderr)
                    return True
                except subprocess.CalledProcessError as e:
                    last_err = e
                    err_txt = (e.stderr or b"").decode("utf-8", "replace") if isinstance(e.stderr, bytes) else str(e.stderr or "")
                    if attempt < 3 and "index.lock" in err_txt:
                        time.sleep(0.25 * (attempt + 1))
                        continue
                    raise
            raise last_err
    except (subprocess.CalledProcessError, OSError, UnicodeError) as e:
        if best_effort:
            print(f"warning: could not commit {rowkey}'s log ({e}); the send record in "
                  f"{agy.sends_dir()} holds the outcome.", file=sys.stderr)
            return False
        sys.exit(f"{done} The board's log was not committed ({e}): look at the state folder.")


KIT_MESSAGES_DIR = ".kit-messages"
_MAX_KIT_JSON_BYTES = 1024 * 1024


def _read_nonlink_json(path, dir_fd=None):
    """Read a regular non-symlink JSON object from PATH (bounded to 1 MiB, O_NONBLOCK so a FIFO
    never hangs), or {}."""
    try:
        fd = os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
    except OSError:
        return {}
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > _MAX_KIT_JSON_BYTES:
            return {}
        chunks, total = [], 0
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            total += len(chunk)
            if total > _MAX_KIT_JSON_BYTES:
                return {}
            chunks.append(chunk)
        data = json.loads(b"".join(chunks).decode("utf-8", "replace"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}
    finally:
        os.close(fd)


def _put_in_dir_fd(dfd, name, data, mode=0o644, msg_dir=None):
    """Atomically write bytes DATA to NAME inside directory fd DFD (flushed & fsynced, never
    following a symlink). When MSG_DIR is given, verifies both the exact temporary file and NAME
    are git-ignored before creating the temporary file."""
    tmp = f".{name}.{os.getpid()}.{os.urandom(3).hex()}.tmp"
    if msg_dir is not None:
        mp = pathlib.Path(msg_dir)
        try:
            ensure_worker_excludes(
                str(mp.parent),
                extra_patterns=(f"/{mp.name}/",),
                extra_probes=(f"{mp.name}/{name}", f"{mp.name}/{tmp}"),
            )
        except SystemExit as e:
            raise OSError(str(e.code))
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode, dir_fd=dfd)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
            os.fchmod(fh.fileno(), mode)
        os.replace(tmp, name, src_dir_fd=dfd, dst_dir_fd=dfd)
    except BaseException:
        try:
            os.unlink(tmp, dir_fd=dfd)
        except OSError:
            pass
        raise


def _open_kit_messages_dir(msg_dir, create=False, worker_names=(), extra_probes=()):
    """Open MSG_DIR with O_DIRECTORY|O_NOFOLLOW, refusing symlinks and foreign-owned folders.
    When CREATE is True, creates MSG_DIR (racing safely on FileExistsError) and `.gitignore`.
    Returns (pathlib.Path(msg_dir), dir_fd); caller must close dir_fd."""
    msg_dir = pathlib.Path(agy._fs_path(msg_dir))
    if os.path.islink(str(msg_dir)):
        raise OSError(f"{msg_dir} is not a real folder (symlink)")
    if create:
        probes = (f"{msg_dir.name}/probe.md",
                  f"{msg_dir.name}/.gitignore",
                  f"{msg_dir.name}/.lock",
                  f"{msg_dir.name}/.wait.lock",
                  f"{msg_dir.name}/.waiter.json",
                  f"{msg_dir.name}/.seen.json",
                  f"{msg_dir.name}/.probe.{os.getpid()}.tmp") + tuple(extra_probes)
        try:
            ensure_worker_excludes(str(msg_dir.parent),
                                   worker_names=worker_names,
                                   extra_patterns=(f"/{msg_dir.name}/",),
                                   extra_probes=probes)
        except SystemExit as e:
            raise OSError(str(e.code))
        try:
            os.mkdir(str(msg_dir), 0o755)
        except FileExistsError:
            pass
    try:
        dfd = os.open(str(msg_dir), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as e:
        raise OSError(f"{msg_dir} is not a real folder ({e.strerror or type(e).__name__})")
    try:
        st = os.fstat(dfd)
        if not stat.S_ISDIR(st.st_mode):
            raise OSError(f"{msg_dir} is not a real folder")
        if st.st_uid != os.getuid():
            raise OSError(f"{msg_dir} is not owned by this user (uid {st.st_uid} != {os.getuid()})")
        if create:
            try:
                gfd = os.open(".gitignore", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=dfd)
            except FileExistsError:
                pass
            else:
                with os.fdopen(gfd, "wb") as fh:
                    fh.write(b"*\n")
        return msg_dir, dfd
    except BaseException:
        os.close(dfd)
        raise


def kit_messages_dir(board, row):
    """Path to ROW's `.kit-messages` folder when ROW has its own existing worktree/folder distinct
    from its checkout (and neither is a symlink), else None."""
    checkout = row_checkout(board, row)
    if not checkout:
        return None
    checkout_fs = agy._fs_path(checkout)
    wt = agy._fs_path(worktree_path(checkout, row))
    if not wt or os.path.islink(wt) or not os.path.isdir(wt):
        return None
    if os.path.realpath(wt) == os.path.realpath(checkout_fs):
        return None
    return pathlib.Path(wt) / KIT_MESSAGES_DIR


def _read_kit_seen(msg_dir, dir_fd=None):
    if dir_fd is not None:
        data = _read_nonlink_json(".seen.json", dir_fd=dir_fd)
    else:
        try:
            _, dfd = _open_kit_messages_dir(msg_dir, create=False)
        except OSError:
            return set()
        try:
            data = _read_nonlink_json(".seen.json", dir_fd=dfd)
        finally:
            os.close(dfd)
    held = data.get("seen")
    return {x for x in held if isinstance(x, str)} if isinstance(held, list) else set()


def _write_kit_seen(dfd, seen_set, msg_dir=None):
    payload = (json.dumps({"seen": sorted(seen_set)}, indent=1, sort_keys=True) + "\n").encode("utf-8")
    _put_in_dir_fd(dfd, ".seen.json", payload, msg_dir=msg_dir)


def kit_message_waiter(msg_dir, session_pid=None, dir_fd=None):
    """PID of a live `board.py wait-message` process watching MSG_DIR (and descending from
    SESSION_PID when SESSION_PID is known and present in /proc), or None."""
    if not msg_dir:
        return None
    own_fd = False
    dfd = dir_fd
    if dfd is None:
        try:
            _, dfd = _open_kit_messages_dir(msg_dir, create=False)
        except OSError:
            return None
        own_fd = True
    try:
        data = _read_nonlink_json(".waiter.json", dir_fd=dfd)
    finally:
        if own_fd:
            os.close(dfd)
    pid = data.get("pid")
    pid_start = data.get("pid_start")
    if isinstance(pid, bool) or not isinstance(pid, int) or pid <= 0:
        return None
    if not isinstance(pid_start, str) or not pid_start.isdigit():
        return None
    if agy._fs_path(data.get("dir")) != os.path.realpath(agy._fs_path(msg_dir)):
        return None
    if not agy.proc_alive(pid, pid_start):
        return None
    cmdline = agy.proc_cmdline(pid)
    if not cmdline or "wait-message" not in cmdline:
        return None
    if session_pid and not isinstance(session_pid, bool):
        proc = pathlib.Path(agy.proc_root())
        if (proc / str(session_pid)).exists():
            anc_pids = {p for p, _ in agy.proc_ancestors(pid)}
            if int(session_pid) not in anc_pids:
                return None
    return pid


def _clear_stale_waiter(msg_dir):
    """Best-effort: terminate any verified live `wait-message` process for MSG_DIR and remove
    `.waiter.json` so a stopped session's orphaned watcher cannot consume later messages."""
    if not msg_dir:
        return
    try:
        _, dfd = _open_kit_messages_dir(msg_dir, create=False)
    except OSError:
        return
    try:
        wpid = kit_message_waiter(msg_dir, dir_fd=dfd)
        if wpid and wpid != os.getpid():
            try:
                os.kill(wpid, signal.SIGTERM)
            except OSError:
                pass
        try:
            os.unlink(".waiter.json", dir_fd=dfd)
        except OSError:
            pass
    finally:
        os.close(dfd)


def deliver_kit_message(msg_dir, sender, recipient, body, written_at=None):
    """Atomically write one stamped message file into MSG_DIR (`.kit-messages/`), never
    overwriting an existing file or following symlinks. Verifies effective git exclusions for the
    exact final filename (including any collision retries) before linking. Returns
    (filename, full_path, delivered_at)."""
    w_names = (recipient,) if isinstance(recipient, str) and recipient else ()
    safe_sender = re.sub(r"[^a-z0-9_-]", "-", str(sender).lower())[:32] or "orchestrator"
    written_at = written_at or stamp()
    delivered_at = stamp()
    payload = agy.stamp_message(sender, recipient, body, written_at, delivered_at) + "\n"
    raw = payload.encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()[:8]
    ts = time.strftime("%Y%m%d-%H%M%S")
    first_cand = f"{ts}_{safe_sender}_{digest}.md"
    tmp = f".send.{os.getpid()}.{os.urandom(3).hex()}.tmp"
    mname = pathlib.Path(msg_dir).name
    msg_dir, dfd = _open_kit_messages_dir(
        msg_dir, create=True, worker_names=w_names,
        extra_probes=(f"{mname}/{first_cand}", f"{mname}/{tmp}"),
    )
    try:
        lock_fd = os.open(".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o644, dir_fd=dfd)
        with os.fdopen(lock_fd, "rb") as lf:
            try:
                fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
            except OSError:
                pass
            tfd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=dfd)
            try:
                with os.fdopen(tfd, "wb") as fh:
                    fh.write(raw)
                    fh.flush()
                    os.fsync(fh.fileno())
                fname = None
                for attempt in range(8):
                    cand = f"{ts}_{safe_sender}_{digest}.md"
                    if attempt > 0:
                        try:
                            ensure_worker_excludes(
                                str(msg_dir.parent),
                                worker_names=w_names,
                                extra_patterns=(f"/{mname}/",),
                                extra_probes=(f"{mname}/{cand}",),
                            )
                        except SystemExit as e:
                            raise OSError(str(e.code))
                    try:
                        os.link(tmp, cand, src_dir_fd=dfd, dst_dir_fd=dfd)
                    except FileExistsError:
                        digest = hashlib.sha256(raw + os.urandom(8)).hexdigest()[:8]
                        continue
                    fname = cand
                    break
                if fname is None:
                    raise OSError(f"could not pick an unused filename in {msg_dir}")
            finally:
                try:
                    os.unlink(tmp, dir_fd=dfd)
                except OSError:
                    pass
        return fname, msg_dir / fname, delivered_at
    finally:
        os.close(dfd)


def deliver_kit_wake_nudge(msg_dir, send_id, written_at=None):
    """Atomically write a fixed non-peer wake file `wake_<send_id>.md` into `.kit-messages/`
    so `board.py wait-message` wakes an idle hook-enabled Claude worker without matching
    `PEER_FILE_RE` (so `mailbox_hook.py` never treats it as a peer message). Returns
    (filename, full_path)."""
    if not agy._safe_send_id(send_id):
        raise ValueError(f"unsafe send id: {send_id!r}")
    fname = f"wake_{send_id}.md"
    tmp = f".wake.{os.getpid()}.{os.urandom(3).hex()}.tmp"
    mname = pathlib.Path(msg_dir).name
    msg_dir, dfd = _open_kit_messages_dir(
        msg_dir, create=True, extra_probes=(f"{mname}/{fname}", f"{mname}/{tmp}"),
    )
    try:
        written_at = written_at or stamp()
        payload = (f"[kit notice] unread orchestrator mailbox message (id={send_id}, written {written_at}); "
                   "run any tool or reply so the mailbox hook injects it.\n").encode("utf-8")
        lock_fd = os.open(".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o644, dir_fd=dfd)
        with os.fdopen(lock_fd, "rb") as lf:
            try:
                fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
            except OSError:
                pass
            tfd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=dfd)
            try:
                with os.fdopen(tfd, "wb") as fh:
                    fh.write(payload)
                    fh.flush()
                    os.fsync(fh.fileno())
                try:
                    os.link(tmp, fname, src_dir_fd=dfd, dst_dir_fd=dfd)
                except FileExistsError:
                    pass
            finally:
                try:
                    os.unlink(tmp, dir_fd=dfd)
                except OSError:
                    pass
        return fname, msg_dir / fname
    finally:
        os.close(dfd)


def _list_kit_messages_fd(dfd):
    """Sorted list of regular non-hidden `*.md` filenames inside directory fd DFD."""
    out = []
    try:
        names = sorted(os.listdir(dfd))
    except OSError:
        return []
    for n in names:
        if n.startswith(".") or not n.endswith(".md"):
            continue
        try:
            st = os.stat(n, dir_fd=dfd, follow_symlinks=False)
        except OSError:
            continue
        if stat.S_ISREG(st.st_mode):
            out.append(n)
    return out


def _read_first_line_fd(dfd, name, limit=4096):
    """First line of regular non-symlink file NAME inside DFD (non-blocking, bounded), or ''."""
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dfd)
    except OSError:
        return ""
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return ""
        raw = os.read(fd, limit).decode("utf-8", "replace")
        return raw.split("\n", 1)[0].strip()
    except OSError:
        return ""
    finally:
        os.close(fd)


def wait_message_cmd(args):
    """`wait-message [--dir DIR] [--timeout SECONDS] [--mark-seen]`: background watcher for a
    Claude worker's `.kit-messages/` folder. Runs without BOARD.md; records its PID in
    `.waiter.json` under `.wait.lock`, exits 0 and prints unseen `*.md` files (updating
    `.seen.json`) when a message arrives."""
    usage = "wait-message [--dir DIR] [--timeout SECONDS] [--mark-seen]"
    target_dir, timeout, mark_seen = KIT_MESSAGES_DIR, None, False
    rest = list(args)
    while rest:
        a = rest.pop(0)
        if a == "--dir" and rest:
            target_dir = rest.pop(0)
        elif a == "--timeout" and rest:
            timeout = rest.pop(0)
        elif a == "--mark-seen":
            mark_seen = True
        else:
            sys.exit(usage)
    wait = agy_wait(timeout, "3600", usage, flag="--timeout")
    try:
        step = float(os.environ.get("BOARD_POLL", "2"))
        if not math.isfinite(step) or step <= 0:
            step = 2.0
    except ValueError:
        step = 2.0
    try:
        msg_dir, dfd = _open_kit_messages_dir(pathlib.Path(target_dir), create=True)
    except OSError as e:
        sys.exit(f"wait-message: {e}")

    lock_fh = None
    locked = False
    try:
        try:
            lock_fd = os.open(".wait.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o644, dir_fd=dfd)
        except OSError as e:
            sys.exit(f"wait-message: could not open {msg_dir / '.wait.lock'} ({e}).")
        lock_fh = os.fdopen(lock_fd, "rb")
        lock_deadline = time.time() + 2.0
        while True:
            try:
                fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
                break
            except OSError as e:
                if e.errno not in (errno.EAGAIN, errno.EACCES, errno.EWOULDBLOCK):
                    # Filesystem without flock: fall back to checking .waiter.json.
                    other = kit_message_waiter(msg_dir, dir_fd=dfd)
                    if other and other != os.getpid():
                        sys.exit(f"wait-message: another watcher (pid {other}) is already running for {msg_dir}.")
                    break
                if time.time() >= lock_deadline:
                    sys.exit(f"wait-message: another watcher is already running for {msg_dir}.")
                time.sleep(0.1)

        if mark_seen:
            seen = _read_kit_seen(msg_dir, dir_fd=dfd) | set(_list_kit_messages_fd(dfd))
            _write_kit_seen(dfd, seen, msg_dir=msg_dir)
            print(f"wait-message: marked {len(seen)} message file(s) seen in {msg_dir}.")
            return

        my_pid = os.getpid()
        my_start = agy.proc_start_time(my_pid)
        waiter_rec = {
            "pid": my_pid,
            "pid_start": my_start,
            "started_at": time.time(),
            "dir": agy.normalize_utf8_text(os.path.realpath(agy._fs_path(msg_dir))),
        }
        try:
            _put_in_dir_fd(dfd, ".waiter.json",
                           (json.dumps(waiter_rec, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8"),
                           msg_dir=msg_dir)
            cwd_real = os.path.realpath(os.getcwd())
            msg_real = os.path.realpath(agy._fs_path(msg_dir))
            deadline = time.time() + wait
            while True:
                seen = _read_kit_seen(msg_dir, dir_fd=dfd)
                unseen = [n for n in _list_kit_messages_fd(dfd) if n not in seen]
                if unseen:
                    disp_dir = os.path.relpath(msg_real, cwd_real) if msg_real.startswith(cwd_real + os.sep) else str(msg_dir)
                    print(f"New message(s) in {disp_dir}/ ({len(unseen)}):")
                    for fn in unseen:
                        first = _read_first_line_fd(dfd, fn)
                        suffix = f"  {cut(first, 140)}" if first else ""
                        print(f"  {disp_dir}/{fn}{suffix}")
                    print(f"Read each file above, act on it, and start `python3 {_KIT}/board.py wait-message` "
                          "again in the background.", flush=True)
                    _write_kit_seen(dfd, seen | set(unseen), msg_dir=msg_dir)
                    return
                left = deadline - time.time()
                if left <= 0:
                    print(f"wait-message: no new messages within {wait:.0f}s (re-arm if still waiting).", flush=True)
                    return
                time.sleep(max(0.0, min(step, left)))
        finally:
            cur = _read_nonlink_json(".waiter.json", dir_fd=dfd)
            if cur.get("pid") == my_pid and cur.get("pid_start") == my_start:
                try:
                    os.unlink(".waiter.json", dir_fd=dfd)
                except OSError:
                    pass
    finally:
        if lock_fh is not None:
            if locked:
                try:
                    fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
                except OSError:
                    pass
            lock_fh.close()
        os.close(dfd)


def _proc_live_non_zombie(proc, pid):
    """True if PROC/PID exists and is not a zombie ('Z') or dead ('X') process."""
    pdir = proc / str(pid)
    if not pdir.exists():
        return False
    try:
        raw = (pdir / "stat").read_text(encoding="utf-8", errors="replace")
        end = raw.rfind(")")
        if end >= 0:
            fields = raw[end + 1:].split()
            if fields and fields[0] in ("Z", "X", "x"):
                return False
    except OSError:
        pass
    return True


def stop_and_wait_settled(sid, short_id, acct, pid=None, stop_wait=None, allow_done_noop=False):
    """Run `claude stop SHORT_ID` under ACCT (or None to inherit caller's `claude` env) and wait
    until process PID exits and listings settle to stopped/failed. When ALLOW_DONE_NOOP is True
    (for a `done` entry with no live process, socket, or active listing), an already-dead daemon
    no-op (`not running`/`no session` or unchanged `done`) settles cleanly without waiting 60s.
    Returns None on success, or an error string."""
    default_acct = ACCOUNT["folder"] or os.environ.get("CLAUDE_CONFIG_DIR") or default_folder()
    proc = pathlib.Path(os.environ.get("BOARD_PROC", "/proc"))
    try:
        grace = float(os.environ.get("BOARD_STOP_SETTLE", "2.0"))
        if not math.isfinite(grace) or grace < 0:
            grace = 2.0
    except ValueError:
        grace = 2.0
    res = _run_utf8(claude_cmd() + ["stop", short_id], stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, env=claude_env(acct))
    if res.returncode:
        low = res.stdout.lower()
        if (allow_done_noop
                and any(k in low for k in ("not running", "no session", "not found", "already stopped", "no background"))
                and sid not in live_sessions()
                and not (pid and _proc_live_non_zombie(proc, pid))
                and sid not in listed_sessions()):
            return None
        return f"`{claude_line(acct)} stop {short_id}` failed: {res.stdout.strip()[:200]}"
    wait_s = float(os.environ.get("BOARD_SWITCH_WAIT", "60")) if stop_wait is None else float(stop_wait)

    def _settled(ok_states):
        if sid in live_sessions():
            return False
        if pid and _proc_live_non_zombie(proc, pid):
            return False
        if sid in listed_sessions():
            return False
        ents = listings(empty_ok=True)
        if ents is None:
            return False
        still = [e for e in ents if e.get("sessionId") == sid
                 and (acct is None or same_folder(e.get("_account") or default_acct, acct))
                 and e.get("state") not in ok_states]
        return not still

    strict_ok = lambda: _settled(("stopped", "failed"))
    if allow_done_noop:
        noop_wait = min(wait_s, max(grace, 1.0) if grace > 0 else 0.1)
        if poll(strict_ok, noop_wait):
            if grace > 0:
                time.sleep(grace)
            return None
        if _settled(("stopped", "failed", "done")):
            return None
        rem = max(0.0, wait_s - noop_wait)
        if not poll(strict_ok, rem):
            return (f"`{claude_line(acct)} stop {short_id}` returned, but {sid[:8]} did not exit and "
                    f"settle within {wait_s:.0f}s")
    else:
        if not poll(strict_ok, wait_s):
            return (f"`{claude_line(acct)} stop {short_id}` returned, but {sid[:8]} did not exit and "
                    f"settle within {wait_s:.0f}s")
    # `claude agents --all` can flip to `stopped` ~15-500ms before the daemon logs `bg settled`;
    # wait briefly so an immediate `claude --bg --resume` does not race it and start a copy.
    if grace > 0:
        time.sleep(grace)
    return None


def _find_claude_entry(sid, cur_pid, default_acct):
    """Locate SID's active/stopped `claude agents --all` entry. Returns (entry, status) where
    status is 'live', 'stopped', 'missing', or 'failed'."""
    entries = listings()
    if entries is None:
        return None, "failed"
    same_sid = [a for a in entries if a.get("sessionId") == sid]
    runs_under = process_account(cur_pid) if cur_pid else None
    if cur_pid and runs_under:
        mine = [a for a in same_sid if same_folder(a.get("_account") or default_acct, runs_under)]
        if not mine:
            return None, "missing"
        active = [a for a in mine if a.get("state") not in SETTLED]
        chosen = active[0] if active else mine[0]
        # Process PID is live; never misclassify as 'stopped' even if the listing says stopped.
        return chosen, ("live" if chosen.get("state") not in ("stopped", "failed") else "missing")
    active_any = [a for a in same_sid if a.get("state") not in SETTLED]
    if active_any:
        return active_any[0], "live"
    if not cur_pid and ACCOUNT["folder"]:
        cur_acct = [a for a in same_sid if same_folder(a.get("_account") or default_acct, ACCOUNT["folder"])]
        if cur_acct:
            if any(a.get("state") == "done" for a in cur_acct):
                return next(a for a in cur_acct if a.get("state") == "done"), "live"
            if all(a.get("state") in ("stopped", "failed") for a in cur_acct):
                return cur_acct[0], "stopped"
    done_any = [a for a in same_sid if a.get("state") == "done"]
    if done_any:
        return done_any[0], "live"
    if same_sid and all(a.get("state") in ("stopped", "failed") for a in same_sid):
        return (None, "missing") if cur_pid else (same_sid[0], "stopped")
    return None, "missing"


def _reload_active_row(board, session_name, action=None, expected_sid=None, expected_vendor=None):
    """Re-read `BOARD.md` and `LOCAL.md` state before a delayed destructive step (`claude stop`,
    `wake`, Keep Warm stop-and-resume) so changes committed during an idle wait are validated
    against the current row and checkout before stopping the worker."""
    prefix = f"{action}: " if action else ""
    ACCOUNT["folder"], ACCOUNT["earlier"] = account_folder(board), earlier_folders(board)
    AGY["on"] = agy_on(board)
    COPILOT["on"] = copilot_on(board)
    np = node_problem(board)
    if np:
        sys.exit(prefix + np)
    fresh_lines = board.read_text(encoding="utf-8").split("\n")
    fresh_row = row_for(fresh_lines, session_name)
    if not fresh_row:
        sys.exit(f"{prefix}No Active row for {session_name}.")
    if expected_vendor is not None and vendors.vendor_of(fresh_row) != expected_vendor:
        sys.exit(f"{prefix}{key(fresh_row['session'])}'s Model cell changed to "
                 f"{fresh_row.get('model') or vendors.vendor_of(fresh_row)!r} while waiting.")
    if expected_sid is not None and full_id(fresh_row) != expected_sid:
        sys.exit(f"{prefix}{key(fresh_row['session'])}'s Session id changed while waiting.")
    try:
        fresh_co = row_checkout(board, fresh_row, strict=True)
    except SystemExit as e:
        sys.exit(f"{prefix}{e.code}" if prefix and not str(e.code).startswith(prefix) else e.code)
    if not fresh_co:
        sys.exit(prefix + NO_CHECKOUT)
    return fresh_lines, fresh_row, fresh_co


def _claude_wake_preflight(row, checkout, sid, action=None, board=None):
    """Verify that ROW has a valid Claude model cell, no conflicting Herdr launch record, an
    existing resume directory (`session_cwd`), and effective git exclusions across CHECKOUT, ROW's
    own worktree (independent of session_cwd), and `session_cwd`. Exits before stopping or waking
    on any failure."""
    prefix = f"{action}: " if action else ""
    no = vendors.refusal(row.get("model", ""))
    if no:
        sys.exit(prefix + no)
    name = key(row["session"])
    is_h, hv, _, _, h_prob = real_herdr_info(row, board=board)
    if is_h:
        detail = f" ({h_prob})" if h_prob else ""
        sys.exit(f"{prefix}{name} has a {hv} launch record ({agy.record_path(name)}){detail}: "
                 "launch a fresh Claude session on the row inside Herdr (once stopped) or restore its Model cell.")
    checkout_fs = agy._fs_path(checkout) if checkout else ""
    if not checkout_fs or not os.path.isdir(checkout_fs):
        sys.exit(f"{prefix}checkout {checkout} does not exist.")
    raw_wt = agy._fs_path(worktree_path(checkout, row))
    chk_real = os.path.realpath(checkout_fs)
    if raw_wt and os.path.realpath(raw_wt) != chk_real and os.path.lexists(raw_wt) and not os.path.isdir(raw_wt):
        sys.exit(f"{prefix}{raw_wt} exists and is not a directory.")
    wt = raw_wt if (raw_wt and os.path.realpath(raw_wt) != chk_real and os.path.isdir(raw_wt)) else None
    folder = agy._fs_path(session_cwd(checkout, row, sid))
    if not folder or not os.path.isdir(folder):
        sys.exit(f"{prefix}resume folder {folder} does not exist.")
    try:
        ensure_worker_excludes(checkout_fs, include_worktrees_dir=bool(wt), worker_names=(name,))
        checked = {chk_real}
        if wt:
            ensure_worker_excludes(wt, worker_names=(name,))
            checked.add(os.path.realpath(wt))
        if os.path.realpath(folder) not in checked:
            ensure_worker_excludes(folder, worker_names=(name,))
    except SystemExit as e:
        if prefix and not str(e.code).startswith(prefix):
            sys.exit(prefix + str(e.code))
        raise


def claude_stop(board, lines, git, row, wait):
    """Stop an idle Claude worker row from an agy orchestrator: refuses if working, blocked at a
    dialog, or running any unfinished background task (other than `board.py wait-message`)."""
    agy_clean(board, git)
    np = node_problem(board)
    if np:
        sys.exit("Not stopped: " + np)
    name = key(row["session"])
    v_ref = vendors.refusal(row.get("model", ""))
    if v_ref:
        sys.exit("Not stopped: " + v_ref)
    is_h, hv, _, _, h_prob = real_herdr_info(row, board=board)
    if is_h:
        detail = f" ({h_prob})" if h_prob else ""
        sys.exit(f"Not stopped: {name} has a {hv} launch record ({agy.record_path(name)}){detail}: "
                 f"restore its Model cell to `{hv} ...` (or /exit it in its pane).")
    try:
        r_co = row_checkout(board, row, strict=True)
    except SystemExit as e:
        sys.exit(f"Not stopped: {e.code}")
    if not r_co:
        sys.exit("Not stopped: " + NO_CHECKOUT)
    sid = full_id(row)
    if not sid:
        sys.exit(f"Not stopped: {name} has no session id in its row.")
    try:
        stop_lock = agy.open_claude_session_lock(sid)
    except (OSError, ValueError) as e:
        sys.exit(f"Not stopped: could not acquire Claude session lock for {name} ({e}).")
    try:
        found = next((x for x in liveness(board, lines) if x[1] == sid), (row, sid, None, None, None))
        how, pid = found[4], found[2]
        proc = pathlib.Path(os.environ.get("BOARD_PROC", "/proc"))
        default_acct = ACCOUNT["folder"] or os.environ.get("CLAUDE_CONFIG_DIR") or default_folder()
        cur_pid = live_sessions().get(sid) or pid
        if cur_pid and not _proc_live_non_zombie(proc, cur_pid):
            cur_pid = None
        entry, status = _find_claude_entry(sid, cur_pid, default_acct)
        if status == "failed":
            sys.exit("Not stopped: `claude agents --all --json` failed, so the worker's state cannot be checked.")
        proc_live = bool(cur_pid and _proc_live_non_zombie(proc, cur_pid)) or sid in live_sessions()
        in_listed = sid in listed_sessions()
        still_live = proc_live or in_listed
        if status == "stopped":
            if still_live:
                sys.exit(f"Not stopped: {name} still has a live process while `claude agents --all` shows stopped: "
                         "attach or stop it by hand.")
            print(f"{name}: already stopped.")
            return
        if status == "missing" and not still_live and how != "stale":
            print(f"{name}: already stopped.")
            return
        if status == "missing" or not entry:
            sys.exit(f"Not stopped: {name} is live but no account lists it as such: attach or stop it by hand.")
        acct_raw = entry.get("_account")
        acct_dir = acct_raw or default_acct
        unproven_done = entry.get("state") == "done" and not still_live
        if how != "stale" and not unproven_done:
            tasks = unfinished_tasks(sid, acct_dir)
            if tasks:
                sys.exit(f"Not stopped: {name} still has unfinished background task(s): "
                         f"{'; '.join(tasks[:5])}. Attach (`{claude_line(acct_raw)} attach {entry.get('id')}`) to check it.")
            if not idle(entry, acct_dir):
                sys.exit(f"Not stopped: {name} is not idle (state {entry.get('state')}); attach "
                         f"(`{claude_line(acct_raw)} attach {entry.get('id')}`) to check it.")
            cur_pid2 = live_sessions().get(sid) or cur_pid
            if cur_pid2 and not _proc_live_non_zombie(proc, cur_pid2):
                cur_pid2 = None
            entry2, st2 = _find_claude_entry(sid, cur_pid2, default_acct)
            if st2 == "stopped":
                if (cur_pid2 and _proc_live_non_zombie(proc, cur_pid2)) or sid in live_sessions():
                    sys.exit(f"Not stopped: {name} still has a live process while listing says stopped.")
                print(f"{name}: already stopped.")
                return
            if st2 != "live" or not entry2 or not idle(entry2, entry2.get("_account") or acct_dir):
                sys.exit(f"Not stopped: {name} is no longer idle; nothing stopped.")
            entry, acct_raw, cur_pid = entry2, entry2.get("_account"), cur_pid2
        agy_clean(board, git)
        _, row, _ = _reload_active_row(board, name, action="Not stopped",
                                       expected_sid=sid, expected_vendor="claude")
        v_ref2 = vendors.refusal(row.get("model", ""))
        if v_ref2:
            sys.exit("Not stopped: " + v_ref2)
        is_h2, hv2, _, _, h_prob2 = real_herdr_info(row, board=board)
        if is_h2:
            detail2 = f" ({h_prob2})" if h_prob2 else ""
            sys.exit(f"Not stopped: {name} has a {hv2} launch record ({agy.record_path(name)}){detail2}: "
                     f"restore its Model cell to `{hv2} ...` (or /exit it in its pane).")
        err = stop_and_wait_settled(sid, entry["id"], acct_raw, pid=live_sessions().get(sid) or cur_pid,
                                    stop_wait=wait, allow_done_noop=unproven_done)
        if err:
            sys.exit(f"Not stopped: {err}.")
        _clear_stale_waiter(kit_messages_dir(board, row))
    finally:
        try:
            stop_lock.close()
        except OSError:
            pass
    agy_log_commit(board, git, name, f"Stopped Claude worker {name} ({entry['id']}) at {{now}}",
                   f"Board: {name} stopped", done=f"{name} was stopped.")
    print(f"{name}: stopped ({entry['id']})")


def claude_send(board, lines, git, row, body, wait, via_wake=False):
    """Send a stamped message to a Claude row from an agy orchestrator (or --via-wake) without
    typing into its pane:
    - Hook-enabled Claude worker (unless --via-wake or already stopped): write to
      `<runtime_state>/mailbox/<worker>/orch/` and poll `acks/` for verbatim mid-turn injection
      (`PostToolUse` / `PostToolUseFailure` / `Stop`). On an open permission dialog (`blocked`)
      or wait expiry, leave queued (exit 0) for `sends`/`sweep` auto-promotion. When idle with
      `board.py wait-message` running, drop a non-peer `wake_<id>.md` nudge so `wait-message`
      wakes the worker and the hook injects the orchestrator message verbatim; when idle without
      `wait-message`, withdraw from `orch/` under lock and fall back to stop-and-wake.
    - Legacy Claude worker (no mailbox hook) or --via-wake: keep existing `.kit-messages/`
      `wait-message` delivery or stop-and-wake, stating `no mailbox hook` when falling back."""
    agy_clean(board, git)
    np = node_problem(board)
    if np:
        sys.exit("Not sent: " + np)
    name = key(row["session"])
    try:
        r_co = row_checkout(board, row, strict=True)
    except SystemExit as e:
        sys.exit(f"Not sent: {e.code}")
    if not r_co:
        sys.exit("Not sent: " + NO_CHECKOUT)
    orig_co_real = os.path.realpath(agy._fs_path(r_co))
    orig_wt_raw = worktree_path(r_co, row)
    orig_wt_real = os.path.realpath(agy._fs_path(orig_wt_raw)) if orig_wt_raw else ""
    sid = full_id(row)
    if not sid:
        sys.exit(f"Not sent: {name} has no session id in its row.")
    v_ref = vendors.refusal(row.get("model", ""))
    if v_ref:
        sys.exit("Not sent: " + v_ref)
    is_h, hv, _, _, h_prob = real_herdr_info(row, board=board)
    if is_h:
        detail = f" ({h_prob})" if h_prob else ""
        sys.exit(f"Not sent: {name} has a {hv} launch record ({agy.record_path(name)}){detail}: "
                 "launch a fresh Claude session on the row inside Herdr (once stopped) or restore its Model cell.")
    body = agy.normalize_utf8_text(body)
    found = next((x for x in liveness(board, lines) if x[1] == sid), (row, sid, None, None, None))
    how, pid = found[4], found[2]
    if how == "stale":
        sys.exit(stale_line(name, sid) + "; then send again.")
    proc = pathlib.Path(os.environ.get("BOARD_PROC", "/proc"))
    written_at = stamp()
    written_epoch = time.time()
    deadline = written_epoch + wait
    try:
        step = float(os.environ.get("BOARD_POLL", "2"))
        if not math.isfinite(step) or step <= 0:
            step = 2.0
    except ValueError:
        step = 2.0
    default_acct = ACCOUNT["folder"] or os.environ.get("CLAUDE_CONFIG_DIR") or default_folder()
    msg_dir = None if via_wake else kit_messages_dir(board, row)
    said = cut(" ".join(body.split()), 200)

    def current_pid():
        p = live_sessions().get(sid) or pid
        return p if (p and _proc_live_non_zombie(proc, p)) else None

    # Always consult `claude agents --all` even when `liveness()` missed a live idle `done`
    # session (which `claude agents --json` omits and which may have no open tasks fd yet),
    # so `wake` is never called while the session still runs in the daemon (preventing a copy).
    init_pid = current_pid()
    init_entry, init_status = _find_claude_entry(sid, init_pid, default_acct)
    if init_status == "failed":
        sys.exit("Not sent: `claude agents --all --json` failed, so the worker's state cannot be checked.")
    init_live = bool(init_pid) or sid in live_sessions() or sid in listed_sessions()
    if init_status == "stopped" and init_live:
        sys.exit(f"Not sent: {name} still has a live process while `claude agents --all` shows stopped: "
                 "attach or stop it first.")
    session_live = init_live or init_status == "live"
    session_acct = ((init_entry or {}).get("_account")
                    or (process_account(init_pid) if init_pid else None)
                    or default_acct)
    has_hook, mb_name, _ = agy.claude_has_mailbox_hook(name, sid, current_account=session_acct)
    legacy_tag = "no mailbox hook, " if (not has_hook and not via_wake) else ""

    def try_wait_message(session_pid=None):
        if via_wake or msg_dir is None:
            return False
        wpid = kit_message_waiter(msg_dir, session_pid=session_pid)
        if not wpid:
            return False
        try:
            fname, _, delivered_at = deliver_kit_message(msg_dir, "orchestrator", name, body, written_at)
        except OSError as e:
            sys.exit(f"Not sent: could not write message into {msg_dir} ({e}).")
        # Brief best-effort wait for wait-message to consume the file.
        picked = poll(lambda: fname in _read_kit_seen(msg_dir) or kit_message_waiter(msg_dir, session_pid=session_pid) != wpid,
                      min(5.0, max(0.5, wait)))
        agy_log_commit(board, git, name,
                       f"Sent to Claude worker {name} via {KIT_MESSAGES_DIR}/{fname} at {{now}} "
                       f"({legacy_tag}written {written_at}, delivered {delivered_at}, wait-message pid {wpid}): {said}",
                       f"Board: {name} sent", done=f"The message was written to {msg_dir / fname}.")
        note = "woke wait-message" if picked else "wait-message watching"
        print(f"sent to {name} via {KIT_MESSAGES_DIR}/{fname} ({legacy_tag}{note}, pid {wpid}, "
              f"written {written_at}, delivered {delivered_at})")
        return True

    send_rec = None
    send_id = None
    send_lock_fh = None
    use_mailbox_wake_nudge = False
    oversized_body = len((agy.stamp_message("orchestrator", name, body, written_at, written_at) + "\n").encode("utf-8")) > agy.MAX_CLAUDE_WAKE_ARG_BYTES

    def wake_hook_state():
        if via_wake:
            return False, name
        ok, w_mb, _ = agy.claude_has_mailbox_hook(name, sid, current_account=default_acct)
        return ok, w_mb

    def oversized_refusal():
        if via_wake:
            return (f"Not sent: message exceeds {agy.MAX_CLAUDE_WAKE_ARG_BYTES}-byte stop-and-wake "
                    f"argument cap with --via-wake; write the body to a file instead (or send without --via-wake).")
        return (f"Not sent: message exceeds {agy.MAX_CLAUDE_WAKE_ARG_BYTES}-byte stop-and-wake "
                f"argument cap and {name} has no `.kit-messages/` worktree folder; write the body to a file instead.")

    def acquire_session_lock():
        nonlocal send_lock_fh
        if send_lock_fh is not None:
            return True
        try:
            send_lock_fh = agy.open_claude_session_lock(sid)
            return True
        except (OSError, ValueError):
            return False

    def release_send_lock():
        nonlocal send_lock_fh
        if send_lock_fh is not None:
            try:
                send_lock_fh.close()
            except OSError:
                pass
            send_lock_fh = None

    def create_send_rec(target_mb, mode):
        nonlocal send_rec, send_id
        send_id = agy.new_send_id(target_mb)
        send_rec = {
            "id": send_id,
            "kind": "send",
            "board": agy.normalize_utf8_text(str(board.resolve())),
            "row": name,
            "worker": target_mb,
            "vendor": "claude",
            "sender": "orchestrator",
            "recipient": name,
            "pid": os.getpid(),
            "pid_start": agy.proc_start_time(os.getpid()),
            "written_at": written_at,
            "written_epoch": written_epoch,
            "wait_seconds": wait,
            "preview": said,
            "status": "pending",
            "delivery_mode": mode,
            "finished_at": None,
            "finished_epoch": None,
            "waited_seconds": None,
            "reason": None,
            "reason_kind": None,
            "acknowledged": False,
        }
        try:
            agy.write_send(send_rec)
        except OSError as e:
            print(f"warning: could not write pending send record ({e}); continuing.", file=sys.stderr)
        return send_id

    def save_outcome(status, reason=None, reason_kind=None, finished_at=None, waited=None,
                     delivery_mode=None, ack_event=None):
        if send_rec is None:
            return
        send_rec["status"] = status
        send_rec["finished_at"] = finished_at or stamp()
        send_rec["finished_epoch"] = time.time()
        send_rec["waited_seconds"] = (max(0, int(round(send_rec["finished_epoch"] - written_epoch)))
                                      if waited is None else waited)
        send_rec["reason"] = reason
        send_rec["reason_kind"] = reason_kind
        if delivery_mode is not None:
            send_rec["delivery_mode"] = delivery_mode
        if ack_event is not None:
            send_rec["ack_event"] = ack_event
        try:
            agy.write_send(send_rec)
        except OSError as e:
            print(f"warning: could not update send record {send_rec['id']} ({e}).", file=sys.stderr)

    def finish_delivered(ack, mode):
        delivered_at = (ack or {}).get("injected_at") or stamp()
        ack_ev = (ack or {}).get("event") or "hook"
        ack_ep = agy.number((ack or {}).get("injected_epoch"))
        waited = max(0, int(round((ack_ep if ack_ep is not None else time.time()) - written_epoch)))
        dur = agy.format_duration(waited)
        save_outcome("delivered", finished_at=delivered_at, waited=waited,
                     delivery_mode=mode, ack_event=ack_ev)
        done_msg = (f"The message was delivered to {name} via mailbox ({mode}, {ack_ev}, "
                    f"written {written_at}, delivered {delivered_at}).")
        agy_log_commit(board, git, name,
                       f"Sent to Claude worker {name} via mailbox ({mode}, {ack_ev}) at {{now}} "
                       f"(written {written_at}, delivered {delivered_at}, waited {dur}): {said}",
                       f"Board: {name} sent", done=done_msg)
        print(f"sent to {name} via mailbox ({mode}, {ack_ev}, written {written_at}, "
              f"delivered {delivered_at}, waited {dur})")

    def finish_queued(rkind, reason, mode):
        waited = max(0, int(round(time.time() - written_epoch)))
        dur = agy.format_duration(waited)
        save_outcome("queued", reason=reason, reason_kind=rkind, waited=waited, delivery_mode=mode)
        agy_log_commit(board, git, name,
                       f"Queued in mailbox for Claude worker {name} ({rkind}, written {written_at}, "
                       f"waited {dur}): {cut(reason, 160)}; message: {said}",
                       f"Board: {name} send queued", best_effort=True)
        print(f"queued in mailbox for {name} (unread, {rkind}, written {written_at}, waited {dur}; "
              f"send id: {send_id}; `board.py sends --ack {send_id}`)")

    def finish_unsure(rkind, reason, mode):
        waited = max(0, int(round(time.time() - written_epoch)))
        dur = agy.format_duration(waited)
        save_outcome("unsure", reason=reason, reason_kind=rkind, waited=waited, delivery_mode=mode)
        agy_log_commit(board, git, name,
                       f"Send to Claude worker {name} uncertain at {{now}} (written {written_at}, "
                       f"waited {dur}): {reason}; message: {said}",
                       f"Board: {name} send unsure", best_effort=True)
        sys.exit(f"Uncertain delivery for {name}: {reason}. "
                 f"(send id: {send_id}; `board.py sends --ack {send_id}`)")

    def confirm_withdrawn_or_finish(mode, why_label):
        """Return True ONLY when `orch/<send_id>.json` is confirmed removed unseen under
        the mailbox lock. Otherwise report delivered (if acked), queued (if still pending),
        or unsure (`withdraw_unconfirmed`, never resending a possible duplicate)."""
        if agy.remove_mailbox_message(mb_name, send_id):
            return True
        ack = agy.read_mailbox_ack(mb_name, send_id)
        if ack is not None:
            finish_delivered(ack, mode)
            return False
        if agy.mailbox_message_pending(mb_name, send_id):
            finish_queued(why_label, f"{name}: could not withdraw queued mailbox message", mode)
            return False
        finish_unsure(
            "withdraw_unconfirmed",
            f"mailbox withdrawal for {send_id} was not confirmed and no receipt was found; refusing to resend",
            mode,
        )

    try:
        # If initially stopped, acquire the per-session lock first and re-check liveness so a
        # concurrent sender waking during a stop settle grace cannot race or start a copy.
        if not session_live:
            if not acquire_session_lock():
                sys.exit(f"Not sent: could not acquire Claude session lock for {name}.")
            re_pid = current_pid()
            re_entry, re_status = _find_claude_entry(sid, re_pid, default_acct)
            if re_status == "failed":
                sys.exit("Not sent: `claude agents --all --json` failed, so the worker's state cannot be checked.")
            re_live = bool(re_pid) or sid in live_sessions() or sid in listed_sessions()
            if re_status == "stopped" and re_live:
                sys.exit(f"Not sent: {name} still has a live process while `claude agents --all` shows stopped: "
                         "attach or stop it first.")
            if re_live or re_status == "live":
                session_live = True
                init_pid, init_entry = re_pid, re_entry
                session_acct = ((init_entry or {}).get("_account")
                                or (process_account(init_pid) if init_pid else None)
                                or default_acct)
                has_hook, mb_name, _ = agy.claude_has_mailbox_hook(name, sid, current_account=session_acct)
                legacy_tag = "no mailbox hook, " if (not has_hook and not via_wake) else ""
                release_send_lock()  # session is live: release before waiting for hook delivery or idle

        if session_live and has_hook and not via_wake:
            create_send_rec(mb_name, "mailbox_hook")
            try:
                agy.deliver_mailbox_message(mb_name, send_id, body, written_at=written_at, written_epoch=written_epoch)
            except (OSError, ValueError) as e:
                save_outcome("failed", reason=f"mailbox write failed: {e}", reason_kind="mailbox_write_failed", waited=0)
                sys.exit(f"Not sent: could not write mailbox message for {mb_name} ({e}). (send id: {send_id})")

            idle_grace = env_nonneg_seconds("BOARD_MAILBOX_IDLE_GRACE", 2.0)
            ack_wait = env_seconds("BOARD_MAILBOX_ACK_WAIT", 30.0)
            idle_since = None
            nudged = False
            nudge_at = None

            while True:
                ack = agy.read_mailbox_ack(mb_name, send_id)
                if ack is not None:
                    return finish_delivered(ack, "mailbox_wait_message" if nudged else "mailbox_hook")

                cur_pid = current_pid()
                entry, status = _find_claude_entry(sid, cur_pid, default_acct)
                mode_now = "mailbox_wait_message" if nudged else "mailbox_hook"
                if status == "failed":
                    ack = agy.read_mailbox_ack(mb_name, send_id)
                    if ack is not None:
                        return finish_delivered(ack, mode_now)
                    return finish_queued("claude_list_failed",
                                         "`claude agents --all --json` failed; message remains queued in mailbox",
                                         mode_now)
                proc_live = bool(cur_pid) or sid in live_sessions()
                in_listed = sid in listed_sessions()
                still_live = proc_live or in_listed
                state = entry.get("state") if entry else None

                if status == "stopped" or state in ("stopped", "failed") or (status == "missing" and not still_live):
                    ack = agy.read_mailbox_ack(mb_name, send_id)
                    if ack is not None:
                        return finish_delivered(ack, mode_now)
                    if still_live:
                        return finish_queued("state_mismatch",
                                             f"{name} still has a live process while listing says {state or status}",
                                             mode_now)
                    if not acquire_session_lock():
                        return finish_queued("stopped", f"{name} stopped while message remains queued in mailbox",
                                             mode_now)
                    # Re-check under per-session lock in case another sender already woke it.
                    cur_pid_l = current_pid()
                    entry_l, st_l = _find_claude_entry(sid, cur_pid_l, default_acct)
                    if st_l == "failed":
                        release_send_lock()
                        return finish_queued("claude_list_failed",
                                             "`claude agents --all --json` failed under lock; message remains queued",
                                             mode_now)
                    still_l = bool(cur_pid_l) or sid in live_sessions() or sid in listed_sessions()
                    if still_l or (st_l == "live" and entry_l and entry_l.get("state") not in ("stopped", "failed")):
                        release_send_lock()
                        idle_since = None
                        continue
                    w_ok, _ = wake_hook_state()
                    if oversized_body and w_ok:
                        # Keep large message (>64 KiB) in orch/ and wake with short fixed nudge!
                        use_mailbox_wake_nudge = True
                        break
                    if not confirm_withdrawn_or_finish(mode_now, "stopped"):
                        return
                    if oversized_body and msg_dir is None:
                        ref = oversized_refusal()
                        save_outcome("failed", reason=ref, reason_kind="oversized_no_route")
                        sys.exit(ref)
                    break  # confirmed withdrawn under session lock; fall through to stop-and-wake

                if status == "missing" or not entry:
                    idle_since = None
                else:
                    acct_raw = entry.get("_account")
                    acct_dir = acct_raw or default_acct
                    if state == "blocked" and not turn_ended(sid, acct_dir) and not unfinished_tasks(sid, acct_dir):
                        ack = agy.read_mailbox_ack(mb_name, send_id)
                        if ack is not None:
                            return finish_delivered(ack, mode_now)
                        return finish_queued(
                            "permission_dialog",
                            f"{name} is blocked (may wait on a permission dialog); attach (`{claude_line(acct_raw)} attach {entry.get('id')}`)",
                            mode_now,
                        )
                    unproven_done = state == "done" and not still_live
                    if idle(entry, acct_dir) or unproven_done:
                        if not nudged:
                            now_t = time.time()
                            if idle_since is None:
                                idle_since = now_t
                            effective_grace = (min(idle_grace, wait / 2.0) if wait > 0 else 0.0)
                            if now_t - idle_since >= effective_grace:
                                ack = agy.read_mailbox_ack(mb_name, send_id)
                                if ack is not None:
                                    return finish_delivered(ack, "mailbox_hook")
                                wpid = kit_message_waiter(msg_dir, session_pid=cur_pid) if msg_dir else None
                                if wpid:
                                    try:
                                        deliver_kit_wake_nudge(msg_dir, send_id, written_at)
                                    except OSError:
                                        wpid = None
                                    else:
                                        nudged = True
                                        nudge_at = time.time()
                                        continue
                                # No live wait-message: serialize stop-and-wake fallback under per-session lock!
                                if board_status_porcelain(board, git, board.name, "DONE.md", "log").strip():
                                    return finish_queued(
                                        "board_dirty",
                                        "board has uncommitted changes before stop-and-wake; message remains queued",
                                        "mailbox_hook",
                                    )
                                if not acquire_session_lock():
                                    return finish_queued(
                                        "idle_unacked",
                                        "could not lock Claude stop-and-wake transition; message remains queued",
                                        "mailbox_hook",
                                    )
                                ack = agy.read_mailbox_ack(mb_name, send_id)
                                if ack is not None:
                                    return finish_delivered(ack, "mailbox_hook")
                                cur_pid2 = current_pid()
                                entry2, st2 = _find_claude_entry(sid, cur_pid2, default_acct)
                                if st2 == "failed":
                                    release_send_lock()
                                    return finish_queued(
                                        "claude_list_failed",
                                        "`claude agents --all --json` failed under lock; message remains queued",
                                        "mailbox_hook",
                                    )
                                still_live2 = bool(cur_pid2) or sid in live_sessions() or sid in listed_sessions()
                                w_ok, _ = wake_hook_state()
                                if st2 in ("stopped", "missing") and not still_live2:
                                    if oversized_body and w_ok:
                                        use_mailbox_wake_nudge = True
                                        break
                                    if not confirm_withdrawn_or_finish("mailbox_hook", "stopped"):
                                        return
                                    if oversized_body and msg_dir is None:
                                        ref = oversized_refusal()
                                        save_outcome("failed", reason=ref, reason_kind="oversized_no_route")
                                        sys.exit(ref)
                                    break
                                if st2 == "live" and entry2:
                                    unproven2 = entry2.get("state") == "done" and not still_live2
                                    if idle(entry2, entry2.get("_account") or acct_dir) or unproven2:
                                        pre_row = row_for(board.read_text(encoding="utf-8").split("\n"), name)
                                        try:
                                            pre_co = row_checkout(board, pre_row, strict=True) if pre_row else None
                                        except SystemExit as e:
                                            release_send_lock()
                                            return finish_queued("repo_invalid", str(e.code), "mailbox_hook")
                                        pre_co_real = os.path.realpath(agy._fs_path(pre_co)) if pre_co else ""
                                        pre_wt_raw = worktree_path(pre_co, pre_row) if (pre_co and pre_row) else ""
                                        pre_wt_real = os.path.realpath(agy._fs_path(pre_wt_raw)) if pre_wt_raw else ""
                                        if (not pre_row or full_id(pre_row) != sid
                                                or vendors.vendor_of(pre_row) != "claude"
                                                or vendors.refusal(pre_row.get("model", ""))
                                                or not pre_co or pre_co_real != orig_co_real
                                                or pre_wt_real != orig_wt_real):
                                            release_send_lock()
                                            return finish_queued("row_changed",
                                                                 f"{name}'s row, vendor, repo or worktree changed before stop-and-wake; message remains queued",
                                                                 "mailbox_hook")
                                        if oversized_body and w_ok:
                                            # Keep large message (>64 KiB) in orch/ so wake passes short nudge!
                                            use_mailbox_wake_nudge = True
                                        else:
                                            if not confirm_withdrawn_or_finish("mailbox_hook", "idle_unacked"):
                                                return
                                            if oversized_body and msg_dir is None:
                                                ref = oversized_refusal()
                                                save_outcome("failed", reason=ref, reason_kind="oversized_no_route")
                                                sys.exit(ref)
                                        err = stop_and_wait_settled(sid, entry2["id"], entry2.get("_account"),
                                                                    pid=cur_pid2, allow_done_noop=unproven2)
                                        if err:
                                            if use_mailbox_wake_nudge:
                                                return finish_queued("stop_failed", err, "mailbox_hook")
                                            save_outcome("failed", reason=err, reason_kind="stop_failed")
                                            sys.exit(f"Not sent: {err}; nothing resumed. (send id: {send_id})")
                                        _clear_stale_waiter(msg_dir)
                                        break
                                # Another sender resumed the worker while we waited for the lock: keep polling!
                                release_send_lock()
                                idle_since = None
                                continue
                    else:
                        idle_since = None

                now_t = time.time()
                stop_at = min(deadline, nudge_at + ack_wait) if nudged else deadline
                if now_t >= stop_at:
                    ack = agy.read_mailbox_ack(mb_name, send_id)
                    if ack is not None:
                        return finish_delivered(ack, "mailbox_wait_message" if nudged else "mailbox_hook")
                    if nudged:
                        return finish_queued("nudged_unacked",
                                             "wait-message wake nudge written; waiting for mailbox hook ack",
                                             "mailbox_wait_message")
                    if idle_since is not None:
                        return finish_queued("idle_unacked",
                                             "worker idle during grace; message queued in mailbox",
                                             "mailbox_hook")
                    return finish_queued("busy",
                                         f"{name} busy (state {state}); message queued for mailbox hook",
                                         "mailbox_hook")
                sleep_for = min(step, max(0.0, stop_at - now_t))
                if idle_since is not None and not nudged:
                    effective_grace = (min(idle_grace, wait / 2.0) if wait > 0 else 0.0)
                    grace_left = max(0.0, (idle_since + effective_grace) - now_t)
                    sleep_for = min(sleep_for, grace_left)
                if sleep_for > 0:
                    time.sleep(sleep_for)
        elif session_live:
            if oversized_body and msg_dir is None:
                sys.exit(oversized_refusal())
            if try_wait_message(session_pid=init_pid):
                return
            while True:
                cur_pid = current_pid()
                if try_wait_message(session_pid=cur_pid):
                    return
                entry, status = _find_claude_entry(sid, cur_pid, default_acct)
                if status == "failed":
                    sys.exit("Not sent: `claude agents --all --json` failed, so the worker's state cannot be checked.")
                proc_live = bool(cur_pid) or sid in live_sessions()
                in_listed = sid in listed_sessions()
                still_live = proc_live or in_listed
                state = entry.get("state") if entry else None
                if status == "stopped" or (status == "missing" and not still_live) or state in ("stopped", "failed"):
                    if still_live:
                        sys.exit(f"Not sent: {name} still has a live process while listing says {state or status}.")
                    if not acquire_session_lock():
                        sys.exit(f"Not sent: could not acquire Claude session lock for {name}.")
                    cur_pid_l = current_pid()
                    entry_l, st_l = _find_claude_entry(sid, cur_pid_l, default_acct)
                    if st_l == "failed":
                        release_send_lock()
                        sys.exit("Not sent: `claude agents --all --json` failed, so the worker's state cannot be checked.")
                    still_l = bool(cur_pid_l) or sid in live_sessions() or sid in listed_sessions()
                    if still_l or (st_l == "live" and entry_l and entry_l.get("state") not in ("stopped", "failed")):
                        release_send_lock()
                        continue
                    break
                if status == "missing" or not entry:
                    sys.exit(f"Not sent: {name} is live but no account lists it as such: attach or stop it first.")
                acct_raw = entry.get("_account")
                acct_dir = acct_raw or default_acct
                if state == "blocked" and not turn_ended(sid, acct_dir) and not unfinished_tasks(sid, acct_dir):
                    sys.exit(f"Not sent: {name} is blocked (may wait on a permission dialog); nothing sent. "
                             f"Attach (`{claude_line(acct_raw)} attach {entry.get('id')}`) to check it.")
                # A daemon-retired `done` entry with no live process or active listing is either a live
                # idle `done` session or already dead; never wait 3600s on a dead entry.
                unproven_done = state == "done" and not still_live
                if idle(entry, acct_dir) or unproven_done:
                    if try_wait_message(session_pid=cur_pid):
                        return
                    # Re-check board git cleanliness & worker state under session lock right before stopping
                    # so a dirty board or concurrent sender never races stop-and-wake.
                    agy_clean(board, git)
                    if not acquire_session_lock():
                        sys.exit(f"Not sent: could not acquire Claude session lock for {name}.")
                    cur_pid2 = current_pid()
                    entry2, st2 = _find_claude_entry(sid, cur_pid2, default_acct)
                    if st2 == "failed":
                        release_send_lock()
                        sys.exit("Not sent: `claude agents --all --json` failed, so the worker's state cannot be checked.")
                    proc_live2 = bool(cur_pid2) or sid in live_sessions()
                    in_listed2 = sid in listed_sessions()
                    still_live2 = proc_live2 or in_listed2
                    if st2 == "stopped":
                        if still_live2:
                            release_send_lock()
                            sys.exit(f"Not sent: {name} still has a live process while listing says stopped.")
                        break
                    if st2 == "missing" and not still_live2:
                        break
                    if st2 == "live" and entry2:
                        unproven2 = entry2.get("state") == "done" and not still_live2
                        if idle(entry2, entry2.get("_account") or acct_dir) or unproven2:
                            pre_row = row_for(board.read_text(encoding="utf-8").split("\n"), name)
                            if (not pre_row or full_id(pre_row) != sid
                                    or vendors.vendor_of(pre_row) != "claude"
                                    or vendors.refusal(pre_row.get("model", ""))):
                                release_send_lock()
                                sys.exit(f"Not sent: {name}'s row, vendor or session id changed before stop; nothing stopped.")
                            try:
                                pre_co = row_checkout(board, pre_row, strict=True)
                            except SystemExit as e:
                                release_send_lock()
                                sys.exit(f"Not sent: {e.code}")
                            if not pre_co:
                                release_send_lock()
                                sys.exit("Not sent: " + NO_CHECKOUT)
                            pre_co_real = os.path.realpath(agy._fs_path(pre_co))
                            pre_wt_raw = worktree_path(pre_co, pre_row)
                            pre_wt_real = os.path.realpath(agy._fs_path(pre_wt_raw)) if pre_wt_raw else ""
                            if pre_co_real != orig_co_real or pre_wt_real != orig_wt_real:
                                release_send_lock()
                                sys.exit(f"Not sent: {name}'s repo or worktree changed before stop; nothing stopped.")
                            _claude_wake_preflight(pre_row, pre_co, sid, action="Not sent", board=board)
                            err = stop_and_wait_settled(sid, entry2["id"], entry2.get("_account"),
                                                        pid=cur_pid2, allow_done_noop=unproven2)
                            if err:
                                release_send_lock()
                                sys.exit(f"Not sent: {err}; nothing resumed.")
                            _clear_stale_waiter(kit_messages_dir(board, row))
                            break
                    release_send_lock()
                left = deadline - time.time()
                if left <= 0:
                    sys.exit(f"Not sent: {name} did not become idle within {wait:.0f}s (state {state}); nothing sent.")
                time.sleep(max(0.0, min(step, left)))

        # Ensure session lock is held across wake() for every path!
        if send_lock_fh is None and not acquire_session_lock():
            sys.exit(f"Not sent: could not acquire Claude session lock for {name}.")

        fresh_lines = board.read_text(encoding="utf-8").split("\n")
        fresh_row = row_for(fresh_lines, name)
        fresh_co = None
        if fresh_row:
            try:
                fresh_co = row_checkout(board, fresh_row, strict=True)
            except SystemExit:
                fresh_co = None
        fresh_co_real = os.path.realpath(agy._fs_path(fresh_co)) if fresh_co else ""
        fresh_wt_raw = worktree_path(fresh_co, fresh_row) if (fresh_co and fresh_row) else ""
        fresh_wt_real = os.path.realpath(agy._fs_path(fresh_wt_raw)) if fresh_wt_raw else ""
        if (not fresh_row or full_id(fresh_row) != sid
                or vendors.vendor_of(fresh_row) != "claude"
                or vendors.refusal(fresh_row.get("model", ""))
                or not fresh_co or fresh_co_real != orig_co_real
                or fresh_wt_real != orig_wt_real):
            if use_mailbox_wake_nudge and not confirm_withdrawn_or_finish("mailbox_stop_and_wake", "session_changed"):
                return
            save_outcome("failed", reason="row session, vendor or repo changed before wake", reason_kind="session_changed")
            sys.exit(f"Not sent: {name}'s row, vendor, repo or session id changed before wake; nothing resumed.")
        _claude_wake_preflight(fresh_row, fresh_co, sid, action="Not sent", board=board)

        wake_hook_ok, wake_mb_name = wake_hook_state()
        wake_legacy_tag = "no mailbox hook, " if (not wake_hook_ok and not via_wake) else ""
        if use_mailbox_wake_nudge and not wake_hook_ok:
            if not confirm_withdrawn_or_finish("mailbox_stop_and_wake", "wake_hook_invalid"):
                return
            use_mailbox_wake_nudge = False

        delivered_at = stamp()
        kit_spill_rel = None
        if use_mailbox_wake_nudge:
            payload = agy.MAILBOX_IDLE_NUDGE
        elif oversized_body and wake_hook_ok:
            # Stopped hook-enabled worker (valid for wake's current account) with a large (>64 KiB)
            # message: create send_rec, drop in orch/, and pass short nudge so wake polls `acks/`.
            mb_name = wake_mb_name
            create_send_rec(mb_name, "mailbox_stop_and_wake")
            try:
                agy.deliver_mailbox_message(mb_name, send_id, body, written_at=written_at, written_epoch=written_epoch)
            except (OSError, ValueError) as e:
                save_outcome("failed", reason=f"mailbox write failed: {e}", reason_kind="mailbox_write_failed", waited=0)
                sys.exit(f"Not sent: could not write mailbox message for {mb_name} ({e}). (send id: {send_id})")
            use_mailbox_wake_nudge = True
            payload = agy.MAILBOX_IDLE_NUDGE
        elif oversized_body:
            if msg_dir is not None:
                fname, _, delivered_at = deliver_kit_message(msg_dir, "orchestrator", name, body, written_at)
                kit_spill_rel = f"{KIT_MESSAGES_DIR}/{fname}"
                payload = agy.stamp_message(
                    "orchestrator", name,
                    f"Message too large for a single CLI argument; read `{kit_spill_rel}` in full.",
                    written_at, delivered_at,
                )
            else:
                ref = oversized_refusal()
                save_outcome("failed", reason=ref, reason_kind="oversized_no_route")
                sys.exit(ref)
        else:
            payload = agy.stamp_message("orchestrator", name, body, written_at, delivered_at)

        fd, tmp_path = tempfile.mkstemp(prefix=f"send-{name}-", suffix=".md")
        wake_wait = min(max(wait, 1.0), 60.0)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload + "\n")
            try:
                wake_status = wake(board, fresh_lines, git, [name, "--message-file", tmp_path, "--wait", str(wake_wait)],
                                   expected_sid=sid, _lock_held=True)
            except SystemExit as exc:
                release_send_lock()
                if use_mailbox_wake_nudge:
                    ack = agy.read_mailbox_ack(mb_name, send_id)
                    if ack is not None:
                        return finish_delivered(ack, "mailbox_stop_and_wake")
                    if agy.mailbox_message_pending(mb_name, send_id):
                        return finish_queued(
                            "wake_failed",
                            f"wake failed ({cut(str(exc), 160)}); message remains queued in mailbox",
                            "mailbox_stop_and_wake",
                        )
                    ack = agy.read_mailbox_ack(mb_name, send_id)
                    if ack is not None:
                        return finish_delivered(ack, "mailbox_stop_and_wake")
                    finish_unsure(
                        "wake_failed_unacked",
                        f"wake failed ({cut(str(exc), 160)}) and message is no longer in orch/ without receipt",
                        "mailbox_stop_and_wake",
                    )
                raise
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
        release_send_lock()
        if use_mailbox_wake_nudge:
            ack_wait = env_seconds("BOARD_MAILBOX_ACK_WAIT", 30.0)
            if wake_status == "turn":
                poll_end = min(deadline, time.time() + ack_wait)
                while True:
                    ack = agy.read_mailbox_ack(mb_name, send_id)
                    if ack is not None:
                        return finish_delivered(ack, "mailbox_stop_and_wake")
                    left = poll_end - time.time()
                    if left <= 0:
                        break
                    time.sleep(min(step, 0.25, left))
                if agy.mailbox_message_pending(mb_name, send_id):
                    return finish_queued(
                        "wake_unacked",
                        f"{name} resumed and ran a turn, but no mailbox hook ack arrived; message remains queued in mailbox",
                        "mailbox_stop_and_wake",
                    )
                ack = agy.read_mailbox_ack(mb_name, send_id)
                if ack is not None:
                    return finish_delivered(ack, "mailbox_stop_and_wake")
                finish_unsure(
                    "wake_unacked",
                    f"{name} resumed and ran a turn, message is no longer in orch/, and no mailbox receipt was found",
                    "mailbox_stop_and_wake",
                )
            ack = agy.read_mailbox_ack(mb_name, send_id)
            if ack is not None:
                return finish_delivered(ack, "mailbox_stop_and_wake")
            if agy.mailbox_message_pending(mb_name, send_id):
                if wake_status == "live":
                    return finish_queued(
                        "wake_live",
                        f"{name} was still live when wake ran; message remains queued in mailbox",
                        "mailbox_stop_and_wake",
                    )
                if wake_status == "dropped":
                    return finish_queued(
                        "wake_dropped",
                        "wake prompt was dropped by a hook; message remains queued in mailbox (do not resend)",
                        "mailbox_stop_and_wake",
                    )
                return finish_queued(
                    "wake_timeout",
                    f"{name} resumed, but no turn appeared within {wake_wait:.0f}s; message remains queued in mailbox",
                    "mailbox_stop_and_wake",
                )
            ack = agy.read_mailbox_ack(mb_name, send_id)
            if ack is not None:
                return finish_delivered(ack, "mailbox_stop_and_wake")
            finish_unsure(
                "wake_unacked",
                f"{name} wake returned {wake_status}, message is no longer in orch/, and no mailbox receipt was found",
                "mailbox_stop_and_wake",
            )
        if wake_status == "turn":
            save_outcome("delivered", finished_at=delivered_at, delivery_mode="stop_and_wake")
            print(f"sent to {name} via stop-and-wake ({wake_legacy_tag}written {written_at}, delivered {delivered_at})")
            return
        spill_note = (f" Full body remains in `{kit_spill_rel}` (do not resend blindly; "
                      "`wait-message` may still read it)." if kit_spill_rel else "")
        if wake_status == "live":
            save_outcome("failed", reason="worker was still live when wake ran", reason_kind="wake_failed")
            sys.exit(f"Not sent: {name} was still live when wake ran; message was not delivered.{spill_note}")
        if wake_status == "dropped":
            save_outcome("failed", reason="message dropped by hook on wake", reason_kind="wake_dropped")
            sys.exit(f"Not sent: {name} resumed, but the message was dropped by a hook (see output above).{spill_note}")
        save_outcome("failed", reason=f"no turn within {wake_wait:.0f}s on wake", reason_kind="wake_timeout")
        sys.exit(f"Not sent: {name} resumed, but no turn appeared in its transcript within {wake_wait:.0f}s; "
                 f"check before re-sending.{spill_note}")
    finally:
        release_send_lock()


def agy_send(board, lines, git, args):
    """`send NAME (--file FILE | TEXT) [--wait SECONDS] [--via-wake]`: stamp the message with
    sender, recipient, written and delivered times and deliver it. For an agy row: type into its
    pane once settled (refused at once while a dialog may be open, waits up to --wait seconds,
    records outcome in agy.sends_dir() and log/ROW.md). For a Claude row when run from an agy
    orchestrator (or with --via-wake): stop once strictly idle() and deliver via `wake`."""
    usage = "send NAME (--file FILE | TEXT) [--wait SECONDS] [--via-wake]"
    if len(args) < 2 or args[0].startswith("-"):
        sys.exit(usage)
    name_arg, rest, wait, text, via_wake = args[0], args[1:], None, None, False
    while rest:
        a = rest.pop(0)
        if a == "--via-wake":
            via_wake = True
        elif a == "--file" and rest:
            if text is not None:
                sys.exit(f"--file takes the place of TEXT: give one of them, once. {usage}")
            text = agy_text_file(rest.pop(0), "--file")
        elif a == "--wait" and rest:
            wait = rest.pop(0)
        elif text is None and not a.startswith("--"):
            text = a
        else:
            sys.exit(usage if text is None or a.startswith("--") else
                     f"--file takes the place of TEXT: give one of them, once. {usage}")
    wait = agy_wait(wait, AGY_SEND_WAIT, usage)
    if not (text or "").strip():
        sys.exit("Nothing to send.")
    probe = row_for(lines, name_arg)
    if probe and vendors.vendor_of(probe) == "claude" and (agy.is_agy_session() or via_wake):
        return claude_send(board, lines, git, probe, text.strip(), wait, via_wake=via_wake)
    if via_wake and probe and vendors.vendor_of(probe) != "claude":
        sys.exit(f"Not sent: --via-wake applies only to Claude workers "
                 f"({key(probe['session'])} is a {vendors.vendor_of(probe)} worker).")
    row, name, rec = agy_target(lines, name_arg, "send")
    vendor = vendors.vendor_of(row)
    sid = agy_conversation(row, rec)
    agy_clean(board, git)
    rowkey = key(row["session"])
    since = rec.get("started_at")
    body = agy.normalize_utf8_text(text.strip())
    said = cut(" ".join(body.split()), 200)
    written_at = stamp()
    written_epoch = time.time()
    send_rec = {
        "id": agy.new_send_id(name),
        "kind": "send",
        "board": agy.normalize_utf8_text(str(board.resolve())),
        "row": rowkey,
        "worker": name,
        "sender": "orchestrator",
        "recipient": name,
        "pid": os.getpid(),
        "pid_start": agy.proc_start_time(os.getpid()),
        "written_at": written_at,
        "written_epoch": written_epoch,
        "wait_seconds": wait,
        "preview": said,
        "status": "pending",
        "finished_at": None,
        "finished_epoch": None,
        "waited_seconds": None,
        "reason": None,
        "reason_kind": None,
        "acknowledged": False,
    }
    try:
        agy.write_send(send_rec)
    except OSError as e:
        print(f"warning: could not write pending send record ({e}); continuing.", file=sys.stderr)

    def save_outcome(status, reason=None, reason_kind=None, finished_at=None, waited=None):
        now_ep = time.time()
        send_rec["status"] = status
        send_rec["finished_at"] = finished_at or stamp()
        send_rec["finished_epoch"] = now_ep
        send_rec["waited_seconds"] = max(0, int(round(now_ep - written_epoch))) if waited is None else waited
        send_rec["reason"] = reason
        send_rec["reason_kind"] = reason_kind
        try:
            agy.write_send(send_rec)
        except OSError as e:
            print(f"warning: could not update send record {send_rec['id']} ({e}).", file=sys.stderr)

    if rec.get("mailbox_hook"):
        return _agy_send_mailbox(board, git, rowkey, name, vendor, since, sid, body, said,
                                 written_at, written_epoch, wait, send_rec, save_outcome)

    # Legacy fallback for a worker started before mailbox hooks existed: wait until settled and type.
    send_rec["delivery_mode"] = "legacy_pty"

    def settled():
        read = _worker_typing_read(vendor, name, since, sid)
        return read if read[0] != agy.BUSY else None

    deadline = written_epoch + wait
    while True:
        left = max(0.0, deadline - time.time())
        kind, no, _, word = poll(settled, left) or _worker_typing_read(vendor, name, since, sid)
        if kind == agy.BUSY:
            waited = max(0, int(round(time.time() - written_epoch)))
            dur = agy.format_duration(waited)
            check_desc = ("Herdr idle or done, events.jsonl settled" if vendor == "copilot"
                          else "Herdr idle or done, its status line idle")
            msg = (f"{name} did not settle ({check_desc}) within {wait:.0f}s; "
                   f"nothing sent: {no}.")
            save_outcome("failed", reason=msg, reason_kind="busy", waited=waited)
            agy_log_commit(board, git, rowkey,
                           f"Send to {vendor} worker {name} (written {written_at}; legacy PTY, no mailbox hook) "
                           f"failed after {dur} (still working): {cut(no, 160)}; message: {said}",
                           f"Board: {rowkey} send timed out", best_effort=True)
            sys.exit(f"{msg} (no mailbox hook, legacy PTY; send id: {send_rec['id']}; "
                     f"`board.py sends --ack {send_rec['id']}`)")
        if no:
            waited = max(0, int(round(time.time() - written_epoch)))
            dur = agy.format_duration(waited)
            rkind = agy.failure_kind(word, no)
            save_outcome("failed", reason=no, reason_kind=rkind, waited=waited)
            agy_log_commit(board, git, rowkey,
                           f"Send to {vendor} worker {name} (written {written_at}; legacy PTY, no mailbox hook) "
                           f"refused after {dur} ({rkind}): {cut(no, 160)}; message: {said}",
                           f"Board: {rowkey} send refused", best_effort=True)
            sys.exit(f"Not sent: {no}. (no mailbox hook, legacy PTY; send id: {send_rec['id']}; "
                     f"`board.py sends --ack {send_rec['id']}`)")
        delivered_at = stamp()
        waited = max(0, int(round(time.time() - written_epoch)))
        dur = agy.format_duration(waited)
        try:
            AGY["on"], COPILOT["on"] = agy_on(board), copilot_on(board)
            _, fresh_name, fresh_rec = agy_target(board.read_text(encoding="utf-8").split("\n"), name_arg, "send")
            if fresh_name != name or fresh_rec.get("started_at") != since:
                sys.exit(f"{rowkey}'s launch record changed while waiting ({name} -> {fresh_name})")
        except SystemExit as e:
            why_chg = str(e.code)
            save_outcome("failed", reason=why_chg, reason_kind="target_changed", finished_at=delivered_at, waited=waited)
            agy_log_commit(board, git, rowkey,
                           f"Send to {vendor} worker {name} (written {written_at}) refused after {dur} (target_changed): "
                           f"{cut(why_chg, 160)}; message: {said}",
                           f"Board: {rowkey} send refused", best_effort=True)
            sys.exit(f"Not sent: {why_chg}. (send id: {send_rec['id']}; `board.py sends --ack {send_rec['id']}`)")
        payload = agy.stamp_message("orchestrator", name, body, written_at, delivered_at)
        no = _worker_prompt(vendor, name, payload, since, sid)
        if no and not agy.unsure(no):
            if no.startswith(agy.PROMPT_FAILED):
                rkind = "herdr_failed"
            else:
                k2, _, _, w2 = _worker_typing_read(vendor, name, since, sid)
                if k2 == agy.BUSY and time.time() < deadline:
                    time.sleep(min(float(os.environ.get("BOARD_POLL", "0.5")), max(0.0, deadline - time.time())))
                    continue
                rkind = agy.failure_kind(w2, no)
            save_outcome("failed", reason=no, reason_kind=rkind, finished_at=delivered_at, waited=waited)
            agy_log_commit(board, git, rowkey,
                           f"Send to {vendor} worker {name} (written {written_at}; legacy PTY, no mailbox hook) "
                           f"refused after {dur} ({rkind}): {cut(no, 160)}; message: {said}",
                           f"Board: {rowkey} send refused", best_effort=True)
            sys.exit(f"Not sent: {no}. (no mailbox hook, legacy PTY; send id: {send_rec['id']}; "
                     f"`board.py sends --ack {send_rec['id']}`)")
        break
    if no:  # Herdr gave no answer: the text may be in the pane, so the log says that, not "sent"
        save_outcome("unsure", reason=no, reason_kind="no_answer", finished_at=delivered_at, waited=waited)
        done = f"{name}: {no}. (no mailbox hook, legacy PTY; send id: {send_rec['id']}; `board.py sends --ack {send_rec['id']}`)"
        agy_log_commit(board, git, rowkey,
                       f"Send to {vendor} worker {name} at {{now}} (written {written_at}; legacy PTY, no mailbox hook), "
                       f"Herdr gave no answer (it may have been delivered): {said}",
                       f"Board: {rowkey} send unanswered", done=done)
        sys.exit(done)
    save_outcome("delivered", finished_at=delivered_at, waited=waited)
    agy_log_commit(board, git, rowkey,
                   f"Sent to {vendor} worker {name} at {{now}} (written {written_at}, delivered {delivered_at}, "
                   f"waited {dur}; legacy PTY, no mailbox hook): {said}",
                   f"Board: {rowkey} sent", done=f"The text was sent to {name}.")
    print(f"sent to {name} (written {written_at}, delivered {delivered_at}, waited {dur}; no mailbox hook, used legacy PTY)")


def _agy_send_mailbox(board, git, rowkey, name, vendor, since, sid, body, said,
                      written_at, written_epoch, wait, send_rec, save_outcome):
    """Hook-backed mailbox delivery for an agy or copilot worker: write atomically to `orch/`,
    poll `acks/<id>.json` without typing while busy, queue (exit 0) when a dialog is open or wait
    expires while live, and type only a fixed idle wake nudge when confirmed idle + no dialog."""
    send_id = send_rec["id"]

    def finish_delivered(ack, mode):
        delivered_at = ack.get("injected_at") or stamp()
        waited = max(0, int(round(time.time() - written_epoch)))
        dur = agy.format_duration(waited)
        ev_name = ack.get("event") or "hook"
        send_rec["delivery_mode"] = mode
        send_rec["ack_event"] = ev_name
        save_outcome("delivered", finished_at=delivered_at, waited=waited)
        agy_log_commit(board, git, rowkey,
                       f"Sent to {vendor} worker {name} via mailbox at {{now}} ({mode}, {ev_name}, "
                       f"written {written_at}, delivered {delivered_at}, waited {dur}): {said}",
                       f"Board: {rowkey} sent", done=f"The text was sent to {name}.")
        print(f"sent to {name} via mailbox ({mode}, {ev_name}, written {written_at}, "
              f"delivered {delivered_at}, waited {dur})")

    def finish_queued(rkind, reason, mode):
        waited = max(0, int(round(time.time() - written_epoch)))
        dur = agy.format_duration(waited)
        send_rec["delivery_mode"] = mode
        save_outcome("queued", reason=reason, reason_kind=rkind, waited=waited)
        agy_log_commit(board, git, rowkey,
                       f"Queued in mailbox for {vendor} worker {name} at {{now}} (written {written_at}, "
                       f"waited {dur}, {rkind}): {said}",
                       f"Board: {rowkey} send queued",
                       done=f"The message is queued in {name}'s mailbox (unread).")
        print(f"queued in mailbox for {name} (unread, {rkind}; written {written_at}, waited {dur}; "
              f"send id: {send_id})")

    # Fail closed before writing to orch/ if worker is stopped, Herdr failed, or status is unreadable.
    kind, no, _, word = _worker_typing_read(vendor, name, since, sid)
    if kind == "no" and word != agy.WORD_DIALOG:
        waited = max(0, int(round(time.time() - written_epoch)))
        dur = agy.format_duration(waited)
        rkind = agy.failure_kind(word, no)
        save_outcome("failed", reason=no, reason_kind=rkind, waited=waited)
        agy_log_commit(board, git, rowkey,
                       f"Send to {vendor} worker {name} (written {written_at}) refused after {dur} ({rkind}): "
                       f"{cut(no, 160)}; message: {said}",
                       f"Board: {rowkey} send refused", best_effort=True)
        sys.exit(f"Not sent: {no}. (send id: {send_id}; `board.py sends --ack {send_id}`)")

    try:
        agy.deliver_mailbox_message(name, send_id, body, sender="orchestrator",
                                    written_at=written_at, written_epoch=written_epoch)
    except (OSError, ValueError) as e:
        waited = max(0, int(round(time.time() - written_epoch)))
        msg = f"could not write mailbox message for {name}: {e}"
        save_outcome("failed", reason=msg, reason_kind="mailbox_write_failed", waited=waited)
        agy_log_commit(board, git, rowkey,
                       f"Send to {vendor} worker {name} (written {written_at}) failed (mailbox_write_failed): "
                       f"{cut(msg, 160)}; message: {said}",
                       f"Board: {rowkey} send failed", best_effort=True)
        sys.exit(f"Not sent: {msg}. (send id: {send_id}; `board.py sends --ack {send_id}`)")

    send_rec["delivery_mode"] = "mailbox_hook"
    if word == agy.WORD_DIALOG:
        return finish_queued(agy.failure_kind(word, no), no, "mailbox_hook")

    poll_step = env_seconds("BOARD_POLL", 0.5)
    idle_grace = env_nonneg_seconds("BOARD_MAILBOX_IDLE_GRACE", 2.0)
    ack_wait = env_seconds("BOARD_MAILBOX_ACK_WAIT", 30.0)
    deadline = written_epoch + wait
    idle_since = None
    nudged = False
    nudge_at = None

    while True:
        ack = agy.read_mailbox_ack(name, send_id)
        if ack is not None:
            return finish_delivered(ack, "mailbox_idle_nudge" if nudged else "mailbox_hook")

        kind, no, _, word = _worker_typing_read(vendor, name, since, sid)
        if word == agy.WORD_DIALOG:
            ack = agy.read_mailbox_ack(name, send_id)
            if ack is not None:
                return finish_delivered(ack, "mailbox_idle_nudge" if nudged else "mailbox_hook")
            return finish_queued(agy.failure_kind(word, no), no,
                                 "mailbox_idle_nudge" if nudged else "mailbox_hook")
        if kind == "no":
            ack = agy.read_mailbox_ack(name, send_id)
            if ack is not None:
                return finish_delivered(ack, "mailbox_idle_nudge" if nudged else "mailbox_hook")
            removed = agy.remove_mailbox_message(name, send_id)
            if not removed:
                ack = agy.read_mailbox_ack(name, send_id)
                if ack is not None:
                    return finish_delivered(ack, "mailbox_idle_nudge" if nudged else "mailbox_hook")
                if agy.mailbox_message_pending(name, send_id):
                    return finish_queued(
                        agy.failure_kind(word, no),
                        f"{no} (message remains queued in mailbox)",
                        "mailbox_idle_nudge" if nudged else "mailbox_hook",
                    )
                waited = max(0, int(round(time.time() - written_epoch)))
                dur = agy.format_duration(waited)
                reason = (f"mailbox withdrawal for {send_id} was not confirmed and no receipt was found "
                          f"({no}); refusing to treat as unsent")
                send_rec["delivery_mode"] = "mailbox_idle_nudge" if nudged else "mailbox_hook"
                save_outcome("unsure", reason=reason, reason_kind="withdraw_unconfirmed", waited=waited)
                agy_log_commit(board, git, rowkey,
                               f"Send to {vendor} worker {name} uncertain at {{now}} (written {written_at}, "
                               f"waited {dur}): {cut(reason, 160)}; message: {said}",
                               f"Board: {rowkey} send unsure", best_effort=True)
                sys.exit(f"Uncertain delivery for {name}: {reason}. "
                         f"(send id: {send_id}; `board.py sends --ack {send_id}`)")
            waited = max(0, int(round(time.time() - written_epoch)))
            dur = agy.format_duration(waited)
            rkind = agy.failure_kind(word, no)
            save_outcome("failed", reason=no, reason_kind=rkind, waited=waited)
            agy_log_commit(board, git, rowkey,
                           f"Send to {vendor} worker {name} (written {written_at}) refused after {dur} ({rkind}): "
                           f"{cut(no, 160)}; message: {said}",
                           f"Board: {rowkey} send refused", best_effort=True)
            sys.exit(f"Not sent: {no}. (send id: {send_id}; `board.py sends --ack {send_id}`)")

        effective_grace = (min(idle_grace, wait / 2.0) if wait > 0 else idle_grace)
        if kind == agy.BUSY:
            idle_since = None
        elif kind is None and not nudged:
            now_t = time.time()
            if idle_since is None:
                idle_since = now_t
            if now_t - idle_since >= effective_grace:
                ack = agy.read_mailbox_ack(name, send_id)
                if ack is not None:
                    return finish_delivered(ack, "mailbox_hook")
                pno = _worker_prompt(vendor, name, agy.MAILBOX_IDLE_NUDGE, since, sid)
                if pno is None:
                    nudged = True
                    nudge_at = time.time()
                    continue
                if agy.unsure(pno):
                    ack = agy.read_mailbox_ack(name, send_id)
                    if ack is not None:
                        return finish_delivered(ack, "mailbox_idle_nudge")
                    waited = max(0, int(round(time.time() - written_epoch)))
                    delivered_at = stamp()
                    send_rec["delivery_mode"] = "mailbox_idle_nudge"
                    save_outcome("unsure", reason=pno, reason_kind="no_answer",
                                 finished_at=delivered_at, waited=waited)
                    done = f"{name}: {pno}. (send id: {send_id}; `board.py sends --ack {send_id}`)"
                    agy_log_commit(board, git, rowkey,
                                   f"Send to {vendor} worker {name} at {{now}} (written {written_at}), "
                                   f"Herdr gave no answer (it may have been delivered): {said}",
                                   f"Board: {rowkey} send unanswered", done=done)
                    sys.exit(done)
                if pno.startswith(agy.PROMPT_FAILED):
                    ack = agy.read_mailbox_ack(name, send_id)
                    if ack is not None:
                        return finish_delivered(ack, "mailbox_idle_nudge")
                    k2, n2, _, w2 = _worker_typing_read(vendor, name, since, sid)
                    if w2 == agy.WORD_DIALOG:
                        return finish_queued(agy.failure_kind(w2, n2), n2, "mailbox_hook")
                    if k2 == agy.BUSY and time.time() < deadline:
                        idle_since = None
                        continue
                    removed = agy.remove_mailbox_message(name, send_id)
                    if not removed:
                        ack = agy.read_mailbox_ack(name, send_id)
                        if ack is not None:
                            return finish_delivered(ack, "mailbox_idle_nudge")
                        if agy.mailbox_message_pending(name, send_id):
                            return finish_queued("herdr_failed",
                                                 f"{pno} (message remains queued in mailbox)", "mailbox_hook")
                        waited = max(0, int(round(time.time() - written_epoch)))
                        dur = agy.format_duration(waited)
                        reason = (f"mailbox withdrawal for {send_id} was not confirmed and no receipt was found "
                                  f"({pno}); refusing to treat as unsent")
                        send_rec["delivery_mode"] = "mailbox_idle_nudge"
                        save_outcome("unsure", reason=reason, reason_kind="withdraw_unconfirmed", waited=waited)
                        agy_log_commit(board, git, rowkey,
                                       f"Send to {vendor} worker {name} uncertain at {{now}} (written {written_at}, "
                                       f"waited {dur}): {cut(reason, 160)}; message: {said}",
                                       f"Board: {rowkey} send unsure", best_effort=True)
                        sys.exit(f"Uncertain delivery for {name}: {reason}. "
                                 f"(send id: {send_id}; `board.py sends --ack {send_id}`)")
                    waited = max(0, int(round(time.time() - written_epoch)))
                    dur = agy.format_duration(waited)
                    save_outcome("failed", reason=pno, reason_kind="herdr_failed", waited=waited)
                    agy_log_commit(board, git, rowkey,
                                   f"Send to {vendor} worker {name} (written {written_at}) refused after {dur} "
                                   f"(herdr_failed): {cut(pno, 160)}; message: {said}",
                                   f"Board: {rowkey} send refused", best_effort=True)
                    sys.exit(f"Not sent: {pno}. (send id: {send_id}; `board.py sends --ack {send_id}`)")
                # Internal typing_refusal caught a state change right before typing; re-evaluate.
                idle_since = None
                continue

        now_t = time.time()
        stop_at = min(deadline, nudge_at + ack_wait) if nudged else deadline
        if now_t >= stop_at:
            ack = agy.read_mailbox_ack(name, send_id)
            if ack is not None:
                return finish_delivered(ack, "mailbox_idle_nudge" if nudged else "mailbox_hook")
            waited = max(0, int(round(now_t - written_epoch)))
            dur = agy.format_duration(waited)
            if nudged:
                return finish_queued(
                    "nudged_unacked",
                    f"idle wake nudge typed; no mailbox hook ack within {dur} yet",
                    "mailbox_idle_nudge",
                )
            if kind is None:
                return finish_queued(
                    "idle_unacked",
                    f"worker idle during {dur} grace; message stays queued in mailbox",
                    "mailbox_hook",
                )
            return finish_queued(
                "busy",
                f"still busy after {dur}; message stays queued in mailbox for next hook boundary",
                "mailbox_hook",
            )
        sleep_for = min(poll_step, max(0.0, stop_at - now_t))
        if idle_since is not None and not nudged:
            grace_left = max(0.0, (idle_since + effective_grace) - now_t)
            sleep_for = min(sleep_for, grace_left)
        if sleep_for > 0:
            time.sleep(sleep_for)


def sends_lines(board, since_epoch=None, show_all_delivered=False, recs=None, show_delivered=True):
    """Summary lines of unread notices, pending, queued (unread mailbox), unacknowledged
    failed/unsure, and recent delivered send records for BOARD. Read-only (also checks PID
    liveness on pending records and mailbox ack receipts on queued records)."""
    recs = agy.read_sends(board) if recs is None else recs
    notices = [r for r in recs if r.get("status") == "notice" and not r.get("acknowledged")]
    pending = [r for r in recs if r.get("status") == "pending"]
    queued = [r for r in recs if r.get("status") == "queued" and not r.get("acknowledged")]
    failed = [r for r in recs if r.get("status") in ("failed", "unsure") and not r.get("acknowledged")]
    delivered = ([r for r in recs if r.get("status") == "delivered" and (
        show_all_delivered or since_epoch is None or (agy.number(r.get("finished_epoch")) or 0) >= since_epoch)]
        if show_delivered else [])
    q_part = f", {len(queued)} queued (unread)" if queued else ""
    out = [f"Notices: {len(notices)} unread; sends: {len(pending)} pending{q_part}, {len(failed)} failed/unsure "
           f"(unacknowledged), {len(delivered)} delivered"
           + (":" if notices or pending or queued or failed or delivered else ".")]
    now = time.time()
    for r in notices:
        out.append(f"  NOTICE [{r.get('kind') or '?'}] {r.get('written_at')}: {cut(r.get('reason') or '', 200)}  "
                   f"[ack: `board.py sends --ack {r['id']}`]")
    for r in pending:
        elapsed = agy.format_duration(now - (agy.number(r.get("written_epoch")) or now))
        out.append(f"  pending (pid {r.get('pid')}, written {r.get('written_at')}, {elapsed} elapsed) "
                   f"-> {r.get('recipient') or r.get('worker')}: {cut(r.get('preview') or '', 90)} [{r['id']}]")
    for r in queued:
        kind = r.get("kind") or "send"
        route = f"{r.get('sender', '?')} -> {r.get('recipient') or r.get('worker') or '?'}"
        rkind = f" ({r['reason_kind']})" if r.get("reason_kind") else ""
        elapsed = agy.format_duration(now - (agy.number(r.get("written_epoch")) or now))
        out.append(f"  queued (unread) [{kind}] {route} (written {r.get('written_at')}, {elapsed} ago){rkind}: "
                   f"{cut(r.get('preview') or r.get('reason') or '', 120)} [{r['id']}]")
    for r in failed:
        kind = r.get("kind") or "send"
        tag = "unsure" if r.get("status") == "unsure" else "FAILED"
        route = f"{r.get('sender', '?')} -> {r.get('recipient') or r.get('worker') or '?'}"
        dur = f", waited {agy.format_duration(r['waited_seconds'])}" if agy.number(r.get("waited_seconds")) is not None else ""
        rkind = f" ({r['reason_kind']})" if r.get("reason_kind") else ""
        out.append(f"  {tag} [{kind}] {route} (written {r.get('written_at')}{dur}){rkind}: "
                   f"{cut(r.get('reason') or 'unknown', 140)}  [ack: `board.py sends --ack {r['id']}`]")
    for r in delivered:
        dur = agy.format_duration(agy.number(r.get("waited_seconds")) or 0)
        mode = f" [{r['delivery_mode']}]" if r.get("delivery_mode") else ""
        out.append(f"  delivered {r.get('finished_at')} (written {r.get('written_at')}, waited {dur}) "
                   f"-> {r.get('recipient') or r.get('worker')}: {cut(r.get('preview') or '', 90)}{mode}")
    return out


def agy_sends(board, args):
    """`sends [--ack (ID | WORKER | --all)]`: list or acknowledge notices and send records."""
    usage = "sends [--ack (ID | WORKER | --all)]"
    if not args:
        for line in sends_lines(board, show_all_delivered=True):
            print(line)
        return
    if args[0] == "--ack" and len(args) == 2:
        all_items = args[1] == "--all"
        target = None if all_items else args[1]
        acked = agy.ack_sends(board, target=target, all_items=all_items)
        if not acked:
            if target:
                still = [r for r in agy.read_sends(board) if r.get("id") == target and not r.get("acknowledged")
                         and r.get("kind") == "send"
                         and isinstance(r.get("worker") or r.get("recipient"), str)
                         and agy.mailbox_message_pending(r.get("worker") or r.get("recipient"), target)]
                if still:
                    sys.exit(f"Not acknowledged: could not withdraw queued mailbox message {target} from orch/.")
            print("No matching unacknowledged notices or failed/unsure sends.")
        else:
            print(f"Acknowledged {len(acked)} send record(s): {', '.join(acked)}")
        return
    sys.exit(usage)


# The watcher: `wait-notice` (COMMANDS.md, Notices). Silent unless something needs a look: a
# permission prompt open PROMPT_AFTER seconds, a running row idle IDLE_AFTER with no report, a
# failed send, this orchestrator's own context past CONTEXT_LIMIT. Each notice is a record in
# the sends queue (status "notice") until `board.py sends --ack`, plus a Herdr notification for
# the owner; nothing is typed into any pane. Prompts are looked for every WATCH_LOOK seconds with
# one Herdr and one `claude agents` call; idle rows and the context every SLOW_LOOK seconds. The
# reads run outside the lock; only the state update and the notices are written under it.
PROMPT_AFTER = 60
IDLE_AFTER = 30 * 60
WATCH_LOOK = 15  # seconds between two prompt looks; $BOARD_WATCH_LOOK overrides it
SLOW_LOOK = 300  # seconds between two idle and context looks; $BOARD_SLOW_LOOK overrides it
SAID_KEEP = 7 * 24 * 3600  # a said key older than this is dropped
UNACKED = ("failed", "unsure", "notice")
HEADING_LINE = re.compile(r"^## (\d{4}-\d{2}-\d{2} \d{2}:\d{2})", re.M)


def watch_file():
    return agy.state_dir() / "watcher.json"


def finite(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def watcher_state(board):
    """This board's watcher state: {"pid", "pid_start", "beat", "slow" (last idle look),
    "open": {name: [first seen, token[, where]]}, "open_unread": [name, ...],
    "prompt_logged": {name: [opened, where]},
    "prompt_pending": [[kind, name, opened, event_at, where], ...],
    "idle": {name: quiet since}, "said": {key: epoch}}. Anything of another shape is dropped."""
    held = agy.read_json(watch_file()).get(agy._norm_path(board))
    held = held if isinstance(held, dict) else {}
    out = {k: {} for k in ("open", "prompt_logged", "idle", "said")}
    out["open_unread"] = []
    out["prompt_pending"] = []
    out["notice_pending"] = []
    for k in ("idle", "said"):
        if isinstance(held.get(k), dict):
            out[k] = {n: v for n, v in held[k].items() if finite(v)}
    if isinstance(held.get("open"), dict):
        for n, v in held["open"].items():
            if not (isinstance(v, list) and len(v) in (2, 3) and finite(v[0])):
                continue
            if len(v) == 3 and not (v[2] is None or isinstance(v[2], str)):
                continue
            out["open"][n] = list(v)
    if isinstance(held.get("open_unread"), list):
        out["open_unread"] = sorted({n for n in held["open_unread"] if isinstance(n, str) and n in out["open"]})
    if isinstance(held.get("prompt_logged"), dict):
        for n, v in held["prompt_logged"].items():
            if isinstance(v, list) and len(v) == 2 and finite(v[0]) and (v[1] is None or isinstance(v[1], str)):
                out["prompt_logged"][n] = list(v)
    if isinstance(held.get("prompt_pending"), list):
        for item in held["prompt_pending"]:
            if (isinstance(item, list) and len(item) == 5
                    and item[0] in ("open", "gone") and isinstance(item[1], str) and item[1]
                    and finite(item[2]) and finite(item[3])
                    and (item[4] is None or isinstance(item[4], str))):
                out["prompt_pending"].append(list(item))
    if isinstance(held.get("notice_pending"), list):
        for item in held["notice_pending"]:
            if (isinstance(item, list) and len(item) == 4
                    and all(isinstance(x, str) and x for x in item)):
                out["notice_pending"].append(list(item))
    for k in ("pid", "pid_start", "beat", "slow"):
        out[k] = held.get(k)
    return out


def save_watcher_state(board, state):
    path = watch_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = agy.read_json(path)
    data[agy._norm_path(board)] = state
    agy.write_json(path, data)


def watch_lock():
    """An exclusive lock on the watcher's state file (two watchers write no notice twice).
    Fails closed if flock() raises OSError."""
    path = watch_file().parent / ".watcher.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    f = open(str(path), "a+")
    try:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
    except BaseException:
        try:
            f.close()
        except OSError:
            pass
        raise
    return f


def env_seconds(name, default):
    try:
        v = float(os.environ.get(name, default))
    except ValueError:
        v = default
    return v if math.isfinite(v) and v > 0 else default


def env_nonneg_seconds(name, default):
    try:
        v = float(os.environ.get(name, default))
    except ValueError:
        v = default
    return v if math.isfinite(v) and v >= 0 else default


def watcher_armed(st, now_epoch=None):
    """True when watcher state ST belongs to a live non-zombie process with a fresh heartbeat."""
    pid, beat = st.get("pid"), st.get("beat")
    t = time.time() if now_epoch is None else float(now_epoch)
    max_age = 3 * env_seconds("BOARD_WATCH_LOOK", WATCH_LOOK) + 60
    proc = pathlib.Path(os.environ.get("BOARD_PROC", "/proc"))
    return (isinstance(pid, int) and not isinstance(pid, bool)
            and agy.proc_alive(pid, st.get("pid_start"))
            and _proc_live_non_zombie(proc, pid)
            and finite(beat) and -300.0 <= t - beat <= max_age)


def _format_watcher_prompts(st, t):
    unread = set(st.get("open_unread") or ())
    verified = [(n, entry) for n, entry in st["open"].items() if n not in unread]
    if not verified:
        return None
    items = []
    for n, entry in sorted(verified, key=lambda kv: (kv[1][0], kv[0])):
        wait = _fmt_prompt_wait(max(0.0, t - entry[0]))
        loc = _clean_where(entry[2]) if len(entry) >= 3 else ""
        items.append(f"{n} ({loc}, {wait})" if loc else f"{n} ({wait})")
    return f"Prompts open: {'; '.join(items)}"


def watcher_status_lines(board, now_epoch=None):
    """Consistent watcher status + optional open-prompts line derived from a single watcher.json
    snapshot and single timestamp (never contradicts itself across a watcher restart). Suppresses
    unverified `open_unread` entries from `Prompts open:` and names them separately."""
    st = watcher_state(board)
    t = time.time() if now_epoch is None else float(now_epoch)
    if watcher_armed(st, now_epoch=t):
        out = [f"Watcher: armed (pid {st['pid']})."]
        pline = _format_watcher_prompts(st, t)
        if pline:
            out.append(pline)
        unread = sorted(n for n in (st.get("open_unread") or ()) if n in st["open"])
        if unread:
            out.append(f"Prompts unread (source not checked): {', '.join(unread)}")
        return out
    return ["Watcher: NOT ARMED: nothing tells this session of a prompt, an idle worker or a failed "
            "send. Run `board.py wait-notice` in the background (COMMANDS.md, Notices)."]


def watcher_line(board):
    """One sweep line: is a watcher armed for this board?"""
    return watcher_status_lines(board)[0]


def _fmt_prompt_time(epoch):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(epoch))


def _fmt_prompt_wait(seconds):
    mins = max(0, int(seconds // 60))
    if mins < 60:
        return f"{mins}m"
    hours, rem = divmod(mins, 60)
    return f"{hours}h{rem:02d}m" if rem else f"{hours}h"


def _clean_where(where):
    if not isinstance(where, str):
        return ""
    return " ".join(re.sub(r"[\x00-\x1f\x7f-\x9f]", "", where).split())


def watcher_prompts_line(board, now_epoch=None):
    """One sweep Notices line naming open prompts with their waited minutes from watcher state,
    or None when no watcher is armed or no verified prompt is open."""
    for line in watcher_status_lines(board, now_epoch=now_epoch)[1:]:
        if line.startswith("Prompts open:"):
            return line
    return None


def _safe_log_worker(worker):
    w = key(worker)
    if not w or w in (".", "..") or any(c in w for c in ("/", "\\", "\x00")):
        return ""
    if any(ord(c) < 32 or ord(c) == 127 for c in w):
        return ""
    return w


PROMPT_GIT_TIMEOUT = 30.0  # seconds before graceful SIGTERM ($BOARD_GIT_TIMEOUT overrides for tests)
PROMPT_GIT_GRACE = 5.0     # seconds after SIGTERM before SIGKILL ($BOARD_GIT_GRACE overrides)


def _terminate_proc_group(proc, grace):
    """Send SIGTERM to PROC's process group, wait up to GRACE seconds, then SIGKILL and reap."""
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except OSError:
        try:
            proc.terminate()
        except OSError:
            pass
    try:
        return proc.communicate(timeout=grace)
    except BaseException:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            try:
                proc.kill()
            except OSError:
                pass
        try:
            return proc.communicate(timeout=2.0)
        except BaseException:
            try:
                proc.wait(timeout=1.0)
            except BaseException:
                pass
            return b"", b""


def _run_git_graceful(cmd, timeout=None, grace=None, check=True):
    """Run git CMD in its own session with SIGTERM-before-SIGKILL timeout and BaseException
    cleanup so git (and any slow hook child) is always terminated and reaped before returning or
    raising (never leaving a live git process racing rollback on KeyboardInterrupt)."""
    t_out = env_seconds("BOARD_GIT_TIMEOUT", PROMPT_GIT_TIMEOUT) if timeout is None else timeout
    t_grace = env_seconds("BOARD_GIT_GRACE", PROMPT_GIT_GRACE) if grace is None else grace
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        out, err = proc.communicate(timeout=t_out)
    except subprocess.TimeoutExpired:
        out, err = _terminate_proc_group(proc, t_grace)
        exc = subprocess.TimeoutExpired(cmd, t_out, output=out)
        exc.stderr = err
        raise exc
    except BaseException:
        _terminate_proc_group(proc, t_grace)
        raise
    if check and proc.returncode != 0:
        raise subprocess.CalledProcessError(proc.returncode, cmd, output=out, stderr=err)
    return subprocess.CompletedProcess(cmd, proc.returncode, out, err)


def _log_already_has_event(log_text, expected_line, event_spec=None):
    """True when LOG_TEXT already holds the exact event identified by EVENT_SPEC
    (kind + second-resolution opening timestamp), even if a queued [open, gone] pair both
    committed before watcher.json could be saved and is later replayed."""
    lines = [l.strip() for l in log_text.splitlines() if l.strip()]
    if not lines:
        return False
    if event_spec is None:
        return lines[-1] == expected_line
    kind, opened_at = event_spec
    opened_str = _fmt_prompt_time(opened_at)
    opened_tag = f"opened {opened_str})"
    since_tag = f"since {opened_str})"
    if kind == "open":
        for line in reversed(lines[-200:]):
            if line == expected_line or ("Permission prompt open (" in line and opened_tag in line):
                return True
        return False
    if kind == "gone":
        for line in reversed(lines[-200:]):
            if line == expected_line or ("Permission prompt gone (" in line and since_tag in line):
                return True
        return False
    return lines[-1] == expected_line


def _head_has_log_line(git, repo_rel, expected_line, event_spec=None):
    """True if HEAD exists and HEAD:<repo_rel> already contains the event."""
    try:
        res = _run_git_graceful(git + ["show", f"HEAD:{repo_rel}"], timeout=10.0, grace=2.0, check=False)
    except (OSError, subprocess.SubprocessError):
        return False
    if res.returncode != 0:
        return False
    return _log_already_has_event(res.stdout.decode("utf-8", "replace"), expected_line, event_spec)


def prompt_log_commit(board, rowkey, text, msg, when=None, event_spec=None):
    """Append TEXT to log/ROWKEY.md and commit ONLY that file under board_commit_lock().
    - Refuses symlinks, non-regular files, already-dirty log files, git discovery errors, and
      untracked scratch boards inside enclosing repos.
    - For already-tracked log files, commits directly via `git commit -- <rel>` without mutating
      the shared index beforehand so external index.lock contention cannot leave a staged entry.
    - Idempotent via second-resolution opening timestamp in EVENT_SPEC so replaying a queued
      [open, gone] pair after a watcher.json save failure never duplicates either line.
    - Defers SIGTERM across append+commit, terminates & reaps git cleanly on timeout or
      KeyboardInterrupt, verifies HEAD before rolling back, and guards every rollback call so
      file restoration always runs. Silent on success; warns to stderr only on skip or failure."""
    w = _safe_log_worker(rowkey)
    if not w:
        print(f"wait-notice: skipped logging prompt for invalid worker name {rowkey!r}", file=sys.stderr)
        return False
    board_dir = board.parent.resolve()
    log_dir = board_dir / "log"
    log_file = log_dir / f"{w}.md"
    ts = time.strftime("%Y-%m-%d %H:%M", time.localtime(when)) if when is not None else stamp()
    expected_line = f"- {ts} {' '.join(text.split())}"
    try:
        with board_commit_lock(board):
            if log_dir.is_symlink() or log_file.is_symlink():
                print(f"wait-notice: skipped logging prompt for {w} (log path is a symlink)", file=sys.stderr)
                return False
            if log_dir.exists() and not log_dir.is_dir():
                print(f"wait-notice: skipped logging prompt for {w} (log/ is not a directory)", file=sys.stderr)
                return False
            if log_file.exists():
                st_mode = os.lstat(str(log_file)).st_mode
                if not stat.S_ISREG(st_mode):
                    print(f"wait-notice: skipped logging prompt for {w} (log file is not regular)", file=sys.stderr)
                    return False
            if log_dir.exists() and log_file.parent.resolve() != log_dir.resolve():
                print(f"wait-notice: skipped logging prompt for {w} (unsafe log path)", file=sys.stderr)
                return False
            git_info = _board_git_info(board)
            if git_info["status"] == "error":
                print(f"wait-notice: skipped logging prompt for {w} (git discovery failed: {cut(git_info['error'], 140)})",
                      file=sys.stderr)
                return False
            if git_info["status"] == "none":
                if log_file.exists():
                    cur_txt = log_file.read_text(encoding="utf-8", errors="replace")
                    if _log_already_has_event(cur_txt, expected_line, event_spec):
                        return True
                append_log(board, w, text, when=when)
                return True
            git = ["git", "-C", str(board_dir)]
            rel = f"log/{w}.md"
            if not git_info["is_own"]:
                tracked = _run_git_graceful(git + ["ls-files", "--error-unmatch", "--", board.name],
                                            timeout=10.0, grace=2.0, check=False)
                if tracked.returncode != 0:
                    print(f"wait-notice: skipped logging prompt for {w} "
                          f"({board.name} is untracked inside an enclosing git repository)", file=sys.stderr)
                    return False
            repo_rel = str((board_dir / rel).resolve().relative_to(git_info["toplevel"].resolve()))
            st = _run_git_graceful(git + ["status", "--porcelain", "-uall", "--", rel],
                                   timeout=15.0, grace=3.0, check=False)
            if st.returncode != 0:
                err = st.stderr.decode("utf-8", "replace").strip()
                print(f"wait-notice: skipped logging prompt for {w} (git status failed: {cut(err, 140)})",
                      file=sys.stderr)
                return False
            if st.stdout.strip():
                print(f"wait-notice: skipped logging prompt for {w} ({rel} has uncommitted changes)",
                      file=sys.stderr)
                return False
            if log_file.exists():
                cur_txt = log_file.read_text(encoding="utf-8", errors="replace")
                if _log_already_has_event(cur_txt, expected_line, event_spec):
                    return True
            rel_tracked = (
                log_file.exists()
                and _run_git_graceful(git + ["ls-files", "--error-unmatch", "--", rel],
                                      timeout=10.0, grace=2.0, check=False).returncode == 0
            )
            log_dir_existed = log_dir.exists()
            orig_bytes = log_file.read_bytes() if log_file.exists() else None

            # Defer SIGTERM across append+commit+rollback (main thread only) so the watcher cannot
            # be killed halfway through and leave log/ dirty.
            in_main = threading.current_thread() is threading.main_thread()
            got_term = [False]
            old_term = None
            if in_main:
                def _defer_term(_sig, _frame):
                    got_term[0] = True
                old_term = signal.signal(signal.SIGTERM, _defer_term)
            try:
                staged_new = False
                try:
                    append_log(board, w, text, when=when)
                    last_err = None
                    for attempt in range(4):
                        try:
                            if not rel_tracked:
                                _run_git_graceful(git + ["add", "--", rel])
                                staged_new = True
                            _run_git_graceful(git + ["commit", "-q", "-m", msg, "--", rel])
                            return True
                        except subprocess.CalledProcessError as e:
                            last_err = e
                            err_txt = (e.stderr or b"").decode("utf-8", "replace")
                            if attempt < 3 and "index.lock" in err_txt:
                                time.sleep(0.25 * (attempt + 1))
                                continue
                            raise
                    raise last_err
                except BaseException as e:
                    # First check whether the commit actually landed (e.g. slow post-commit hook
                    # timed out after HEAD advanced, or a concurrent commit picked it up).
                    if _head_has_log_line(git, repo_rel, expected_line, event_spec):
                        try:
                            st_after = _run_git_graceful(git + ["status", "--porcelain", "-uall", "--", rel],
                                                         timeout=10.0, grace=2.0, check=False)
                            if st_after.returncode == 0 and not st_after.stdout.strip():
                                if isinstance(e, Exception):
                                    return True
                                raise
                        except (OSError, subprocess.SubprocessError):
                            pass
                    # Roll back index (if staged) and working tree; guard every subprocess call so
                    # file restoration always executes even if git itself is stuck.
                    has_head_now = False
                    try:
                        has_head_now = _run_git_graceful(
                            git + ["rev-parse", "--verify", "HEAD"], timeout=10.0, grace=2.0, check=False
                        ).returncode == 0
                    except (OSError, subprocess.SubprocessError):
                        has_head_now = False
                    reset_ok = not staged_new
                    if staged_new:
                        for attempt in range(4):
                            try:
                                rcmd = (git + ["reset", "-q", "HEAD", "--", rel] if has_head_now
                                        else git + ["rm", "-q", "--cached", "-f", "--", rel])
                                rres = _run_git_graceful(rcmd, timeout=10.0, grace=2.0, check=False)
                                if rres.returncode == 0:
                                    reset_ok = True
                                    break
                                rerr = rres.stderr.decode("utf-8", "replace")
                                if attempt < 3 and "index.lock" in rerr:
                                    time.sleep(0.25 * (attempt + 1))
                                    continue
                                break
                            except (OSError, subprocess.SubprocessError):
                                break
                    restore_ok = True
                    try:
                        head_show = None
                        if has_head_now:
                            try:
                                head_show = _run_git_graceful(
                                    git + ["show", f"HEAD:{repo_rel}"], timeout=10.0, grace=2.0, check=False
                                )
                            except (OSError, subprocess.SubprocessError):
                                head_show = None
                        if head_show is not None and head_show.returncode == 0:
                            log_file.write_bytes(head_show.stdout)
                        elif orig_bytes is not None:
                            log_file.write_bytes(orig_bytes)
                        else:
                            if log_file.exists():
                                log_file.unlink()
                            if not log_dir_existed and log_dir.exists():
                                try:
                                    log_dir.rmdir()
                                except OSError:
                                    pass
                    except OSError:
                        restore_ok = False
                    dirty_after = True
                    try:
                        st_check = _run_git_graceful(git + ["status", "--porcelain", "-uall", "--", rel],
                                                     timeout=10.0, grace=2.0, check=False)
                        dirty_after = (st_check.returncode != 0 or bool(st_check.stdout.strip()))
                    except (OSError, subprocess.SubprocessError):
                        dirty_after = True
                    if not isinstance(e, Exception):
                        raise
                    detail = ""
                    if isinstance(e, subprocess.CalledProcessError) and e.stderr:
                        detail = (e.stderr if isinstance(e.stderr, str)
                                  else e.stderr.decode("utf-8", "replace")).strip()
                    elif isinstance(e, subprocess.TimeoutExpired) and getattr(e, "stderr", None):
                        se = e.stderr
                        detail = (se if isinstance(se, str) else se.decode("utf-8", "replace")).strip()
                    why = cut(detail or str(e) or type(e).__name__, 160)
                    extra = (" (rollback incomplete; check git status)"
                             if (not reset_ok or not restore_ok or dirty_after) else "")
                    print(f"wait-notice: could not commit prompt log for {w} ({why}){extra}", file=sys.stderr)
                    return False
            finally:
                if in_main and old_term is not None:
                    signal.signal(signal.SIGTERM, old_term)
                    if got_term[0]:
                        os.kill(os.getpid(), signal.SIGTERM)
    except (OSError, subprocess.SubprocessError, UnicodeError) as e:
        print(f"wait-notice: could not log prompt for {w} ({cut(str(e) or type(e).__name__, 160)})",
              file=sys.stderr)
        return False


def _log_prompt_open(board, worker, opened_at, where, t):
    loc = _clean_where(where)
    detail = f"{loc}; opened {_fmt_prompt_time(opened_at)}" if loc else f"opened {_fmt_prompt_time(opened_at)}"
    return prompt_log_commit(board, worker, f"Permission prompt open ({detail})",
                             f"Board: {worker} prompt open", when=t, event_spec=("open", opened_at))


def _log_prompt_gone(board, worker, opened_at, where, t):
    loc = _clean_where(where)
    dur = agy.format_duration(max(0.0, t - opened_at))
    parts = ([loc] if loc else []) + [f"seen gone {_fmt_prompt_time(t)}, open {dur} since {_fmt_prompt_time(opened_at)}"]
    return prompt_log_commit(board, worker, f"Permission prompt gone ({'; '.join(parts)})",
                             f"Board: {worker} prompt gone", when=t, event_spec=("gone", opened_at))


def herdr_notify(title, body, sound):
    """A Herdr notification for the owner, best effort: inside Herdr only, sound "request" for
    SOUND, else none. What wakes this session is the watcher's exit, not this."""
    if os.environ.get("HERDR_ENV") != "1":
        return
    try:
        subprocess.run(herdr_cmd() + ["notification", "show", cut(title, 80), "--body", cut(body, 300),
                                      "--sound", "request" if sound else "none"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
    except (OSError, subprocess.SubprocessError):
        pass


def _stable_notice_id(kind, worker, event_key):
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", str(worker or kind))[:32] or "notice"
    h = hashlib.sha256(f"{kind}:{worker}:{event_key}".encode("utf-8", "replace")).hexdigest()[:10]
    return f"notice-{kind}-{safe}-{h}"


def write_notice(board, kind, worker, text, notice_id=None):
    """Queue one notice (a record in the sends folder, status "notice") for this board.
    When NOTICE_ID is given and that record already exists on disk (even if acknowledged),
    does nothing so retrying a durable pending notice never duplicates it."""
    nid = notice_id or agy.new_send_id(worker or kind)
    if notice_id and os.path.lexists(str(agy.send_record_path(nid))):
        return
    when, ep = stamp(), time.time()
    agy.write_send({
        "id": nid, "kind": kind, "board": str(board.resolve()),
        "row": worker, "worker": worker, "sender": "watcher", "recipient": "orchestrator",
        "written_at": when, "written_epoch": ep, "finished_at": when, "finished_epoch": ep,
        "waited_seconds": 0, "preview": cut(text, 200), "status": "notice", "reason": text,
        "reason_kind": kind, "acknowledged": False})


def worker_account(entry=None):
    return (entry or {}).get("_account") or ACCOUNT["folder"] or os.environ.get("CLAUDE_CONFIG_DIR") or default_folder()


def newest_transcript_time(sid, acct):
    """The change time of session SID's newest transcript at the end of its /clear chains, or None."""
    times = []
    try:
        found = last_transcripts(sid, acct) if sid else []
    except OSError:
        found = []
    for f in found:
        try:
            times.append(f.stat().st_mtime)
        except OSError:
            continue
    return max(times) if times else None


WATCH_TIMEOUT = 30  # seconds a watcher waits for `claude agents`: under the 105 s an armed watcher may be silent
TURN_MEMO = {}  # (session id, account) -> (its transcripts' sizes and times, (turn ended, tasks open, queued))


def turn_reads(sid, acct):
    """(turn ended, a background task open, a message queued) for session SID, read once per
    change of its transcripts in this process: the watcher asks every 15 s, and an idle Keep Warm
    session reads `blocked` all day."""
    try:
        sig = tuple(sorted((str(f), f.stat().st_size, f.stat().st_mtime) for f in last_transcripts(sid, acct)))
    except OSError:
        sig = None
    held = TURN_MEMO.get((sid, acct))
    if sig and held and held[0] == sig:
        return held[1]
    reads = (turn_ended(sid, acct), bool(unfinished_tasks(sid, acct)), message_queued(sid, acct))
    if sig:  # no transcript found: nothing to hold the reads against
        TURN_MEMO[(sid, acct)] = (sig, reads)
    return reads


def claude_prompt(sid, entry):
    """(where, token) when Claude session SID, listed as ENTRY, waits on a permission prompt:
    listed blocked, its last turn has no end and no background task of its own runs (an idle
    Keep Warm session also reads blocked, but its turn ended). The token, its newest transcript's
    change time, is the same while one prompt waits and new for the next one. None otherwise."""
    if not entry or entry.get("state") != "blocked":
        return None
    acct = worker_account(entry)
    ended, tasks, _ = turn_reads(sid, acct)
    if ended or tasks:
        return None
    return f"`{claude_line(entry.get('_account'))} attach {entry.get('id') or sid[:8]}`", newest_transcript_time(sid, acct)


def agy_prompt(name, agent, vendor="agy", sid=None, since=None):
    """(where, None) when Herdr's AGENT for an agy or copilot worker NAME shows a prompt
    (`blocked`, `launch_pending`, agy status `tool_confirmation_pending`, or copilot open dialog
    in events.jsonl), else None."""
    if not isinstance(agent, dict) or agent.get("agent") != vendor:
        return None
    if vendor == "copilot":
        ev = copilot.parse_events(sid, since=since) if sid else None
        if (agent.get("agent_status") == "blocked" or agent.get("launch_pending") is True
                or (ev and ev["readable"] and ev["open_dialogs"])):
            return f"Herdr pane {agent.get('pane_id')}", None
        return None
    if agent.get("agent_status") == "blocked" or agy.status(name).get("tool_confirmation_pending"):
        return f"Herdr pane {agent.get('pane_id')}", None
    return None


def prompts_now(lines):
    """({row: (where, token)} of the open prompts, {rows not read this time}). Reads one
    `herdr agent list` (inside Herdr, agy/copilot workers on) and one `claude agents` listing;
    a row whose source cannot be read is unread, never "answered"."""
    shown, unread = {}, set()
    rows = [r for r in active_rows(lines) if state_word(r) != "stopped"]
    herdr_rows = [r for r in rows if is_herdr_worker(r)]
    if herdr_rows:
        if os.environ.get("HERDR_ENV") != "1":
            unread.update(key(r["session"]) for r in herdr_rows)
        else:
            agents, _ = agy.list_agents()
            by_name = {a.get("name"): a for a in agents or [] if isinstance(a, dict)}
            for r in herdr_rows:
                n = key(r["session"])
                if agents is None:
                    unread.add(n)
                    continue
                wname, rec = agy_worker(r)
                v = vendors.vendor_of(r)
                sid = agy_conversation(r, rec) if v == "copilot" else None
                p = agy_prompt(wname, by_name.get(wname), vendor=v, sid=sid, since=rec.get("started_at"))
                if p:
                    shown[n] = p
    claude_rows = [(r, full_id(r)) for r in rows if not is_herdr_worker(r) and not not_built(r)]
    claude_rows = [(r, sid) for r, sid in claude_rows if sid]
    if claude_rows:
        listed, live = listings(all_entries=False, empty_ok=True, timeout=WATCH_TIMEOUT), None
        for r, sid in claude_rows:
            n = key(r["session"])
            if listed is None:
                unread.add(n)
                continue
            entry = next((e for e in listed if e.get("sessionId") == sid), None)
            p = claude_prompt(sid, entry)
            if p:  # rare: only now the /proc scan, for an entry an ended session left (a new node)
                live = live_sessions() if live is None else live
                when = started(entry)
                if sid not in live and when and now() - when > STALE_AFTER:
                    continue
                shown[n] = p
    return shown, unread


def prompt_open(row, sid, listed=None):
    """Where an open permission prompt of a live ROW is shown, or None (alive and sweep).
    LISTED: listed_sessions(), read once by a caller that asks for many rows."""
    if is_herdr_worker(row):
        name, rec = agy_worker(row)
        v = vendors.vendor_of(row)
        a, _ = agy.find(name)
        p = agy_prompt(name, a, vendor=v, sid=agy_conversation(row, rec) if v == "copilot" else None,
                       since=rec.get("started_at"))
    else:
        p = claude_prompt(sid, (listed_sessions() if listed is None else listed).get(sid)) if sid else None
    return p[0] if p else None


def waits_elsewhere(row, decided):
    """Does ROW wait on the owner, a review or a merge (its Waits on cell, or an open Waiting on
    owner entry for it, DECIDED being those entries' session names)? The idle notice skips it."""
    waits = re.sub(r"[`*_]", "", row.get("waits", "")).strip().lower()
    if waits == "you" or waits.startswith(("you:", "you ")):
        return True
    return bool(re.search(r"\b(owner|review|reviews|reviewer|merge|merged)\b", waits)) or key(row["session"]) in decided


def last_reports(board):
    """{row name: epoch of its newest inbox heading} over inbox_files(board). Only a heading at
    a line's start counts, only a real time, and none later than now."""
    out, t = {}, time.time()
    for f in inbox_files(board):
        name = re.sub(r"^INBOX_", "", f.stem)
        try:
            heads = HEADING_LINE.findall(f.read_text(encoding="utf-8", errors="replace"))
        except OSError:
            continue
        for h in heads:
            try:
                ep = time.mktime(datetime.datetime.strptime(h, "%Y-%m-%d %H:%M").timetuple())
            except (ValueError, OverflowError):
                continue
            if ep <= t + 120:
                out[name] = max(out.get(name, 0), ep)
    return out


def quiet_now(row, sid, acct=None):
    """(is the live ROW doing nothing now, an estimate of since when, or None). agy: Herdr not
    busy and its status file idle with no prompt. Claude: its last turn ended, no message queued
    and no background task of its own (one that waits on a job is not idle); the estimate is its
    newest transcript's change time. None for the first when it is not read."""
    if is_agy(row):
        name = agy_worker(row)[0]
        a, _ = agy.find(name)
        if a is None:
            return None, None
        st = agy.status(name)
        quiet = (a.get("agent") == "agy" and a.get("agent_status") in agy.SETTLED
                 and st.get("agent_state") == "idle" and not st.get("tool_confirmation_pending"))
        return quiet, None
    if is_copilot(row):
        name, rec = agy_worker(row)
        a, _ = agy.find(name)
        if a is None:
            return None, None
        csid = agy_conversation(row, rec)
        ev = copilot.parse_events(csid, since=rec.get("started_at")) if csid else None
        quiet = (a.get("agent") == "copilot" and a.get("agent_status") in copilot.SETTLED
                 and a.get("launch_pending") is not True
                 and a.get("interactive_ready") is not False
                 and bool(ev and ev["readable"] and ev["started"] and not ev["partial_tail"]
                          and (not ev["session_id"] or ev["session_id"] == csid)
                          and not ev["open_dialogs"] and not ev["open_turns"]
                          and not ev["open_tools"] and not ev["open_hooks"]
                          and not ev["pending_prompt"]))
        return quiet, None
    acct = acct or worker_account()
    if not sid:
        return None, None
    ended, tasks, queued = turn_reads(sid, acct)
    quiet = ended and not tasks and not queued
    return quiet, newest_transcript_time(sid, acct) if quiet else None


def own_context(board, lines):
    """(this orchestrator's session id, tokens) or (None, None). For an agy seat, only a status
    file of the conversation ADDRESS names (as `board.py context` reads it)."""
    if agy.is_agy_session() or address_is_agy(board):
        conv = (os.environ.get("ANTIGRAVITY_CONVERSATION_ID") if agy.is_agy_session() else None) \
            or parse_address(board)["conv"]
        st = agy.status(agy.ORCHESTRATOR)
        if not conv or st.get("conversation_id") != conv:
            return None, None
        return conv, agy.context_usage(st)[0]
    sid, _ = own_session(board, {full_id(r) for r in active_rows(lines)} - {None})
    path = transcript(sid) if sid else None
    return (sid, context_size(path)[0]) if path else (None, None)


def slow_look(board, lines):
    """The idle and context reads: ({row: (quiet?, since estimate)} of running rows not waiting
    elsewhere, {row: last report epoch}, (own session id, tokens))."""
    decided = {key(c[1]) for c in table_rows(lines, "Waiting on owner") if len(c) > 1}
    quiet = {}
    for r, sid, pid, _, how in liveness(board, lines):
        if state_word(r) != "running" or waits_elsewhere(r, decided):
            continue
        if how == "unknown":  # Herdr not read: the stretch goes on
            quiet[key(r["session"])] = (None, None)
        elif is_live(how):
            acct = None if is_herdr_worker(r) else (process_account(pid) if pid else None) or (LISTED.get(sid) or {}).get("_account")
            quiet[key(r["session"])] = quiet_now(r, sid, acct)
    return quiet, last_reports(board), own_context(board, lines)


def _enqueue_prompt_event(pending, kind, worker, opened_at, event_at, where):
    key_t = round(float(opened_at), 3)
    for ev in pending:
        if ev[0] == kind and ev[1] == worker and round(float(ev[2]), 3) == key_t:
            return
    pending.append([kind, worker, float(opened_at), float(event_at), where])


def _flush_prompt_pending(board, state):
    """Attempt to commit queued prompt open/gone log events in FIFO order, preserving original
    timestamps and per-worker ordering (a 'gone' never overtakes a still-failing 'open')."""
    pending = state.setdefault("prompt_pending", [])
    logged = state.setdefault("prompt_logged", {})
    opened = state["open"]
    if not pending:
        return
    remaining = []
    blocked = set()
    for idx, ev in enumerate(pending):
        kind, w, opened_at, event_at, where = ev
        if w in blocked:
            remaining.append(ev)
            continue
        ok = (_log_prompt_open(board, w, opened_at, where, event_at) if kind == "open"
              else _log_prompt_gone(board, w, opened_at, where, event_at))
        if not ok:
            blocked.add(w)
            remaining.append(ev)
            continue
        if kind == "open":
            key_t = round(float(opened_at), 3)
            has_queued_gone = any(
                later[0] == "gone" and later[1] == w and round(float(later[2]), 3) == key_t
                for later in pending[idx + 1:]
            )
            cur = opened.get(w)
            if not has_queued_gone and cur is not None and round(float(cur[0]), 3) == key_t:
                logged[w] = [opened_at, where]
    state["prompt_pending"] = remaining


def apply_prompts(board, state, shown, unread, t, flush=True, pending_notices=None):
    """Queue a notice for each prompt open PROMPT_AFTER seconds, once; those due in one look share
    one Herdr notification. Persists pending open/gone log events in state['prompt_pending'] and
    flushes them to log/<worker>.md under board_commit_lock (unless FLUSH is False, for two-phase
    persistence in watch_look). When PENDING_NOTICES is a list, appends (kind, worker, text) to
    it instead of calling write_notice immediately so watcher.json can be saved before any
    external side effect. Returns notifications to show once the lock is let go."""
    opened, said = state["open"], state["said"]
    logged = state.setdefault("prompt_logged", {})
    pending = state.setdefault("prompt_pending", [])

    def _close_worker(n, closing_opened_at=None):
        prev = logged.pop(n, None)
        if prev is not None:
            _enqueue_prompt_event(pending, "gone", n, prev[0], t, prev[1])
            return
        if closing_opened_at is None:
            return
        key_t = round(float(closing_opened_at), 3)
        for ev in reversed(pending):
            if ev[0] == "open" and ev[1] == n and round(float(ev[2]), 3) == key_t:
                _enqueue_prompt_event(pending, "gone", n, ev[2], t, ev[4])
                return

    for n in sorted((set(opened) | set(logged)) - set(shown) - set(unread)):
        old_open = opened.pop(n, None)
        for k in [k for k in said if k.startswith(f"prompt:{n}:")]:
            del said[k]
        _close_worker(n, old_open[0] if old_open is not None else None)
    for n, (where, token) in sorted(shown.items()):
        cur = opened.get(n)
        if cur is None or (token is not None and cur[1] is not None and cur[1] != token):
            if cur is not None:
                for k in [k for k in said if k.startswith(f"prompt:{n}:")]:
                    del said[k]
                _close_worker(n, cur[0])
            opened[n] = [t, token, where]
        else:
            tok = cur[1] if cur[1] is not None else token
            loc = where if where else (cur[2] if len(cur) > 2 else None)
            opened[n] = [cur[0], tok, loc]
    state["open_unread"] = sorted(n for n in opened if n in unread)
    new = {n: f"prompt:{n}:{opened[n][0]:.3f}" for n in shown if f"prompt:{n}:{opened[n][0]:.3f}" not in said}
    shows = []
    if any(t - opened[n][0] >= PROMPT_AFTER for n in new):
        for n in sorted(new):
            k = new[n]
            where = shown[n][0]
            ntext = (f"{n}: a permission prompt is open ({where}). It is the owner's "
                     "to answer; nothing is typed into it.")
            if pending_notices is not None:
                nid = _stable_notice_id("prompt", n, k)
                if not any(item[0] == nid for item in pending_notices):
                    pending_notices.append([nid, "prompt", n, ntext])
            else:
                write_notice(board, "prompt", n, ntext)
            said[k] = t
            _enqueue_prompt_event(pending, "open", n, opened[n][0], t, where)
        shows = [(f"Prompt open: {', '.join(sorted(new))}",
                  "A permission prompt waits for the owner: " + "; ".join(f"{n} {shown[n][0]}" for n in sorted(new)), True)]
    if flush:
        _flush_prompt_pending(board, state)
    return shows


def apply_slow(board, state, quiet, reports, own, t, prompting):
    """Queue an idle notice once per stretch and the context notice once a session. A stretch
    ends when the row is seen working or stops being watched, or when it reports; newer work seen
    only as a later quiet start (a Keep Warm ping looks the same) delays the notice and starts no
    new stretch. Notifications are returned, to be shown once the lock is let go."""
    idle, said, out = state["idle"], state["said"], []
    for n in list(idle):
        if n not in quiet or quiet[n][0] is False:  # working, stopped or no longer watched
            del idle[n]
            for k in [k for k in said if k.startswith(f"idle:{n}:")]:
                del said[k]
    for n, (is_quiet, since) in quiet.items():
        if not is_quiet or n in prompting:
            continue
        if n not in idle or (finite(since) and since > idle[n]):
            idle[n] = min(t, since) if finite(since) else t
        rep = reports.get(n, 0)
        start = max(idle[n], rep)
        k = f"idle:{n}:{rep:.0f}"
        if k in said or t - start < IDLE_AFTER:
            continue
        text = (f"{n}: the board says running; idle {int((t - start) // 60)} min and no report since "
                + (time.strftime("%Y-%m-%d %H:%M", time.localtime(rep)) if rep else "it was first seen idle")
                + ". Read it (`board.py alive`, its inbox).")
        write_notice(board, "idle", n, text)
        out.append((f"Idle: {n}", text, False))
        said[k] = t
    sid, tokens = own
    if sid and tokens and tokens > CONTEXT_LIMIT and f"context:{sid}" not in said:
        text = (f"This orchestrator's context is {tokens // 1000}k, past {CONTEXT_LIMIT // 1000}k: finish the "
                "turn, run `board.py check` and suggest a clear (CHARTER.md).")
        write_notice(board, "context", "orchestrator", text)
        out.append(("Orchestrator past its size", text, False))
        said[f"context:{sid}"] = t
    return out


def watch_sends(state, recs):
    """The Herdr notification, once, for each failed or unsure send (it is queued already)."""
    said, t, out = state["said"], time.time(), []
    for r in recs:
        if r.get("status") in ("failed", "unsure") and not r.get("acknowledged") and f"send:{r['id']}" not in said:
            said[f"send:{r['id']}"] = t
            out.append((f"Send {r.get('status')}: {r.get('recipient') or r.get('worker') or '?'}",
                        cut(r.get("reason") or "unknown", 200), False))
    return out


def watch_look(board, slow):
    """One look: the prompts, and with SLOW the idle rows and the context; the reads outside the
    lock, then the state and the notices under it, then the Herdr notifications. A read that
    fails loses only its own part; the beat is written whatever happens."""
    lines = board.read_text(encoding="utf-8", errors="replace").split("\n")
    errors, shown, unread, later = [], {}, set(), None
    try:
        shown, unread = prompts_now(lines)
    except Exception as e:
        errors.append(f"prompts: {cut(str(e) or type(e).__name__, 120)}")
        unread = {key(r["session"]) for r in active_rows(lines)}  # nothing is taken as answered
    if slow:
        try:
            later = slow_look(board, lines)
        except Exception as e:
            errors.append(f"idle and context: {cut(str(e) or type(e).__name__, 120)}")
    t, shows = time.time(), []
    with watch_lock():
        state = watcher_state(board)
        notice_pending = state.setdefault("notice_pending", [])
        try:
            shows += apply_prompts(board, state, shown, unread, t, flush=False, pending_notices=notice_pending)
            if later:
                shows += apply_slow(board, state, *later, t, set(shown))
            if slow:
                state["slow"] = t  # a failed slow read waits for the next slow look too
            active_said = {f"prompt:{n}:{v[0]:.3f}" for n, v in state["open"].items()}
            for k in [k for k, v in state["said"].items() if t - v > SAID_KEEP and k not in active_said]:
                del state["said"][k]
        finally:
            state.update(pid=os.getpid(), pid_start=agy.proc_start_time(os.getpid()), beat=t)
            save_watcher_state(board, state)
        # Flush durable pending prompt notices AFTER watcher.json holds `said`, `prompt_pending`,
        # and `notice_pending`; any write failure stays in `notice_pending` and retries on the next
        # look under the same stable `notice_id` (no lost notices, no duplicates).
        notice_remaining = None
        if notice_pending:
            remaining = []
            for item in notice_pending:
                nid, kind, worker, text = item
                try:
                    write_notice(board, kind, worker, text, notice_id=nid)
                except OSError as e:
                    remaining.append(item)
                    errors.append(f"notice {worker}: {cut(str(e) or type(e).__name__, 120)}")
            if len(remaining) != len(notice_pending):
                notice_remaining = remaining
    # Alert the owner immediately before git log commits so a slow hook never delays notification.
    for title, body, sound in shows:
        herdr_notify(title, body, sound)
    # Flush queued prompt open/gone log commits and persist cleared notice_pending in one phase-2
    # save, refreshing beat afterwards so a slow flush never leaves the watcher heartbeat stale.
    with watch_lock():
        state = watcher_state(board)
        changed_phase2 = False
        if notice_remaining is not None:
            rem_ids = {item[0] for item in notice_remaining}
            flushed_ids = {item[0] for item in notice_pending if item[0] not in rem_ids}
            state["notice_pending"] = [item for item in state["notice_pending"] if item[0] not in flushed_ids]
            changed_phase2 = True
        if state["prompt_pending"]:
            _flush_prompt_pending(board, state)
            changed_phase2 = True
        if changed_phase2:
            state.update(pid=os.getpid(), pid_start=agy.proc_start_time(os.getpid()), beat=time.time())
            save_watcher_state(board, state)
    for e in errors:
        print(f"wait-notice: a look failed ({e})", file=sys.stderr)


def agy_wait_notice(board, args):
    """`wait-notice [--timeout SECONDS] [--inboxes | --no-inboxes]`: the watcher. Looks for what
    needs a look (above) and exits 0 as soon as any notice, failed or unsure send is
    unacknowledged, or (with `--inboxes`, or by default when ADDRESS is agy) an unread non-UPDATE
    inbox entry is past `inbox-seen.json`: its exit wakes the orchestrator through background
    task completion. Without `--timeout`, stays up indefinitely while quiet (no quiet exit)."""
    usage = "wait-notice [--timeout SECONDS] [--inboxes | --no-inboxes]"
    timeout, watch_opt = None, None
    rest = list(args)
    while rest:
        a = rest.pop(0)
        if a == "--timeout" and rest:
            timeout = rest.pop(0)
        elif a == "--inboxes":
            if watch_opt is False:
                sys.exit(f"Pass either --inboxes or --no-inboxes, not both. {usage}")
            watch_opt = True
        elif a == "--no-inboxes":
            if watch_opt is True:
                sys.exit(f"Pass either --inboxes or --no-inboxes, not both. {usage}")
            watch_opt = False
        else:
            sys.exit(usage)
    wait = None if timeout is None else agy_wait(timeout, None, usage, flag="--timeout")
    watch_inboxes = watch_opt if watch_opt is not None else (address_is_agy(board) or agy.is_agy_session())
    if watch_inboxes:
        try:
            _backfill_inbox_inodes(board)
        except OSError as e:
            print(f"wait-notice: inbox cursor migration skipped ({cut(str(e) or type(e).__name__, 160)})",
                  file=sys.stderr)
    step = env_seconds("BOARD_POLL", 2.0)
    look, slow_every = env_seconds("BOARD_WATCH_LOOK", WATCH_LOOK), env_seconds("BOARD_SLOW_LOOK", SLOW_LOOK)
    deadline, next_look = (None if wait is None else time.time() + wait), 0.0
    while True:
        if time.time() >= next_look:
            last_slow = watcher_state(board).get("slow")
            try:
                watch_look(board, not finite(last_slow) or time.time() - last_slow >= slow_every)
            except Exception as e:  # a look that fails must not end the watcher (an unreadable board)
                print(f"wait-notice: a look failed ({cut(str(e) or type(e).__name__, 160)})", file=sys.stderr)
            next_look = time.time() + look
        recs = agy.read_sends(board)
        unacked = [r for r in recs if r.get("status") in UNACKED and not r.get("acknowledged")]
        if any(r.get("status") != "notice" for r in unacked):
            with watch_lock():  # every failed send gets its notification before this exits
                state = watcher_state(board)
                shows = watch_sends(state, unacked)
                save_watcher_state(board, state)
            for title, body, sound in shows:
                herdr_notify(title, body, sound)
        wake_inboxes = []
        if watch_inboxes:
            seen, seen_inodes = agy.read_inbox_state(board)
            entries, _ = _read_inbox_entries_with_inodes(board, seen or {}, seen_inodes)
            wake_inboxes = [e for e in entries if e[3]]
        if unacked or wake_inboxes:
            if unacked:
                for line in sends_lines(board, recs=recs, show_delivered=False):
                    print(line)
            if wake_inboxes:
                print(f"Unread inbox entries ({len(wake_inboxes)}):")
                for f, heading, first, _ in wake_inboxes:
                    print(f"  {f.name} {heading}: {cut(first, 140)}")
            if unacked and wake_inboxes:
                print("Read and acknowledge unread inbox entries (`board.py inbox --ack`) and each handled "
                      "notice or send by id (`board.py sends --ack <id>` listed above); then start `wait-notice` again.")
            elif wake_inboxes:
                print("Read the inbox and acknowledge with `board.py inbox --ack`; then start `wait-notice` again.")
            else:
                print("Read each notice, acknowledge it by id (`board.py sends --ack <id>` listed above), "
                      "then start `wait-notice` again.")
            return
        if deadline is not None:
            left = deadline - time.time()
            if left <= 0:
                print(f"wait-notice: no unacknowledged notices within {wait:.0f}s; start it again.")
                return
            time.sleep(max(0.0, min(step, left)))
        else:
            time.sleep(max(0.0, step))


def agy_wake(board, lines, git, args):
    """`wake NAME` for an agy or copilot row: start the worker again in its worktree's Herdr
    workspace with the launch's flags (`--conversation <id>` for agy, `--resume <id>` for
    copilot), then one prompt (FILE's text, else the vendor's wake prompt). A live worker is left
    as it is. Once started, every outcome is logged; a prompt not sent exits non-zero."""
    opts, rest = {}, args[1:]
    while rest:
        a = rest.pop(0)
        if a == "--dry-run":
            opts[a] = True
        elif a in ("--message-file", "--wait") and rest:
            opts[a] = rest.pop(0)
        else:
            sys.exit(WAKE_USAGE)
    wait = agy_wait(opts.get("--wait"), "60", WAKE_USAGE)
    row = row_for(lines, args[0])
    if not row:
        sys.exit(f"No Active row for {args[0]}.")
    rowkey = key(row["session"])
    checkout = row_checkout(board, row, strict=True)
    if not checkout:
        sys.exit(NO_CHECKOUT)
    vendor = vendors.vendor_of(row)
    no = agy_refusal(board, "a", row.get("model", ""), None)
    if no:
        sys.exit(no)
    name, rec = agy_worker(row)
    agy_record_refusal(rowkey, rec, "Not woken", row=row)  # one check of the record's types, before anything reads it
    no = agy_refusal(board, name, row.get("model", ""), None)
    if no:
        sys.exit(no)
    rec_vendor = rec.get("vendor") or "agy"
    if rec and rec_vendor != vendor:
        sys.exit(f"Not woken: the launch record of {rowkey} ({agy.record_path(rowkey)}) is for {rec_vendor}, "
                 f"but the row's Model cell names {vendor}: restore the Model cell to `{rec_vendor} ...` "
                 f"(or confirm in Herdr that no agent runs for {rowkey}, /exit in its pane if one does, first).")
    kit = os.path.dirname(os.path.realpath(__file__))
    if vendor == "agy":
        usage_state = str(board.parent.resolve())
        agy_cfg = agy.usage_config_dir(usage_state)
        rc = agy_remote_on(board)
        rev_proj_id, _ = agy_project(board, agy.REVIEW_PROJECT_KEY, for_review=True, action="Not woken")
        hdir = agy.hooks_dir(name)
        no = agy.locale_refusal(rec.get("worktree") or "", kit, agy.state_dir(), usage_state, hdir,
                                *((agy_cfg,) if agy_cfg else ()),
                                *(rec.get("args") or []), *(p for p in (rev_proj_id,) if p))
        default_text = AGY_WAKE_PROMPT
    else:
        allow_all = copilot_allow_all_on(board)
        sync_session = copilot_sync_on(board)
        pdir = copilot.plugin_dir(name)
        no = copilot.locale_refusal(rec.get("worktree") or "", kit, copilot.state_dir(),
                                    str(board.parent.resolve()), copilot.copilot_home(), pdir,
                                    *(rec.get("args") or []))
        default_text = copilot.wake_prompt()
    if no:  # before Herdr is asked anything
        sys.exit(f"Not woken: {no}.")
    text = agy_text_file(opts["--message-file"], "--message-file") if "--message-file" in opts else default_text
    a, why = agy.find(name)
    if a is None:  # not known to be gone: a second worker beside a running one is what this refuses
        sys.exit(f"Not woken: {agy.unread(why)}, so {name} cannot be ruled out as running.")
    if a.get("agent") == vendor:
        print(f"{name}: live in Herdr (pane {a.get('pane_id')}); not woken")
        return
    if a:
        sys.exit(f"Not woken: Herdr's agent {name} (pane {a.get('pane_id')}) is {a.get('agent')}, not {vendor}: "
                 f"a {vendor} worker cannot start under a name in use. Look at that pane.")
    conv = agy_conversation(row, rec)
    id_kind = "session" if vendor == "copilot" else "conversation"
    if not conv and rec.get("earlier_conversation") and full_id(row) == rec.get("earlier_conversation"):
        sys.exit(f"Not woken: the last launch of {rowkey} was into {rec.get('worktree')} and left no {id_kind} "
                 f"id (it did not start, or the id did not come); the row's id {full_id(row)} is of its earlier "
                 "worktree, and is not passed to this one. Launch it again.")
    if not conv or not rec.get("args") or not rec.get("worktree"):
        if not rec:
            hint = _herdr_clear_record_hint(rowkey, agy.record_path(rowkey),
                                            has_record=False, row_started=started_id(row.get("id", "")))
            sys.exit(f"No {id_kind} id or launch record for {rowkey} ({agy.record_path(rowkey)}): it "
                     f"cannot be woken with its launch's flags; {hint}.")
        sys.exit(f"No {id_kind} id or launch record for {rowkey} ({agy.record_path(rowkey)}): it "
                 "cannot be woken with its launch's flags; launch it again.")
    wt = rec["worktree"]
    wt_fs = agy._fs_path(wt)
    if not os.path.isdir(wt_fs):
        sys.exit(f"Its worktree {wt} is gone.")
    resolved_wt = worktree_of(checkout, wt)
    if not resolved_wt or os.path.realpath(wt_fs) != os.path.realpath(resolved_wt):
        sys.exit(f"Not woken: {rowkey}'s recorded worktree {wt} is not a linked worktree of "
                 f"{checkout}: launch it again.")
    shared = agy_sharing(wt, rowkey)
    if shared:
        sys.exit("Not woken: " + agy_shared_line(wt, shared) + f" Stop it first; nothing was staged or started.")
    stage_dir = vendor_stage(vendor)
    if vendor == "agy":
        try:
            rec["args"] = agy.with_allow(rec["args"])  # a record of before the report script
            rec["args"] = agy.with_status_line(rec["args"], name, kit, usage_state=usage_state)
            rec["args"] = agy.with_remote_control(rec["args"], rc, name if rc else None)
            rec["args"] = agy.with_add_dir(rec["args"], str(hdir), replace_dir=rec.get("hooks_dir"))
        except (ValueError, TypeError) as e:
            sys.exit(f"Not woken: the launch record of {rowkey} ({agy.record_path(rowkey)}) cannot be used: "
                     f"{e if isinstance(e, ValueError) else 'its arguments are no list of words'}. Launch it again.")
        unset_rev = rev_proj_id is None and bool(rec.get("review_project"))
        args_ = list(rec["args"]) + ["--conversation", conv]
        shell_line = agy_shell_line(wt, name, review_project=rev_proj_id, unset_review_project=unset_rev,
                                    review_state=usage_state, review_row=rowkey)
    else:
        try:
            args_ = copilot.with_wake_args(rec["args"], conv, pdir, sync_session=sync_session)
        except (ValueError, TypeError) as e:
            sys.exit(f"Not woken: the launch record of {rowkey} ({agy.record_path(rowkey)}) cannot be used: "
                     f"{e if isinstance(e, ValueError) else 'its arguments are no list of words'}. Launch it again.")
        unset_all = (not allow_all) and bool(rec.get("allow_all"))
        shell_line = agy_shell_line(wt, name, vendor="copilot", allow_all=allow_all, unset_allow_all=unset_all,
                                    review_state=str(board.parent.resolve()), review_row=rowkey)
    brief = rec.get("brief")
    if brief is not None and not isinstance(brief, str):
        sys.exit(f"Not woken: the launch record of {rowkey} ({agy.record_path(rowkey)}) holds a brief that "
                 "is no path. Launch it again.")
    if "--dry-run" in opts:
        print(f"{name}: a pane of the workspace on {wt} that runs only its shell (the launch's, {rec.get('pane')}, "
              "if it still does)")
        print(f"  stage the report script, RULES.md and WORKER.md again in {wt}/{stage_dir}/ (the staged brief "
              "is kept; copied again only when it is missing)")
        if vendor == "copilot":
            print(f"  refresh worker-scoped preToolUse guard plugin (with mailbox hooks) in {pdir}")
        else:
            print(f"  refresh worker-scoped mailbox hooks in {hdir}/.agents/hooks.json")
        print("  herdr pane run <pane> " + shlex.quote(shell_line) + "; wait for the marker")
        print(f"  herdr agent start {name} --kind {vendor} --pane <pane> --timeout {int(min(wait, 300) * 1000)} -- "
              f"{' '.join(shlex.quote(a) for a in args_)}")
        print(f"  herdr agent prompt {name} {shlex.quote(text)}")
        return
    agy_clean(board, git)  # before the worker starts, as launch does
    wnames = tuple(dict.fromkeys(w for w in (rowkey, name) if w))
    ensure_worker_excludes(checkout, worker_names=wnames)
    ensure_worker_excludes(wt_fs, worker_names=wnames)
    upgrading_mailbox = not bool(rec.get("mailbox_hook"))
    if vendor == "copilot":
        try:
            copilot.ensure_plugin(name, kit, wt=wt)
        except OSError as e:
            sys.exit(f"The copilot guard plugin could not be refreshed in {pdir}: {e}. "
                     "Nothing started; no pane or workspace was opened.")
    else:
        try:
            hdir = agy.ensure_hooks(name, kit, wt)
        except OSError as e:
            sys.exit(f"The agy mailbox hooks could not be refreshed in {hdir}: {e}. "
                     "Nothing started; no pane or workspace was opened.")
    if upgrading_mailbox:
        try:
            agy.seed_seen_peer(name, os.path.join(wt, stage_dir, "messages"))
        except OSError:
            pass
    staged = os.path.join(wt, stage_dir, "BRIEF.md")
    recorded = brief if brief and os.path.isfile(brief) else None
    kept = os.path.isfile(staged) and not os.path.islink(staged)
    agy_stage(board, lines, wt, None if kept else recorded, name, kit,
              "Nothing started; no pane or workspace was opened.", rowkey, vendor=vendor)
    if kept and recorded:
        try:
            differs = pathlib.Path(staged).read_bytes() != pathlib.Path(recorded).read_bytes()
        except OSError:
            differs = False
        if differs:
            print(f"{name}: the staged brief is kept ({staged}); the recorded brief file {recorded} differs "
                  "from it. Launch again to change the brief.")
    elif not kept and not recorded:
        print(f"{name}: no brief is staged and the recorded brief file is gone: it wakes without "
              f"{stage_dir}/BRIEF.md.")
    pane = rec.get("pane")
    try:
        info = agy.result(["pane", "process-info", "--pane", pane])["process_info"] if pane else None
    except (ValueError, KeyError, TypeError, AttributeError):
        info = None
    if not (isinstance(info, dict) and runs_only_shell(info)):
        pane, _ = agy_pane(checkout, wt, rowkey)

    tried = []

    def pending(started_at):
        rec.update(pane=pane, started_at=started_at, started=False, mailbox_hook=True)
        if vendor == "agy":
            rec["hooks_dir"] = str(hdir)
            if rev_proj_id:
                rec["review_project"] = rev_proj_id
            else:
                rec.pop("review_project", None)
        else:
            rec.update(vendor="copilot", session_id=conv, conversation=conv, plugin_dir=str(pdir),
                       allow_all=allow_all, sync_session=sync_session)
        agy_record(rowkey, rec, "nothing started.")
        tried.append(started_at)

    if vendor == "agy":
        where = (f"agy worker {name}, conversation {conv}" + (", Remote Control on" if rc else "")
                 + f", in Herdr pane {pane} at {{now}}")
    else:
        where = (f"copilot worker {name}, session {conv}"
                 + (", COPILOT_ALLOW_ALL=true" if allow_all else "")
                 + f", in Herdr pane {pane} at {{now}}")
    try:
        if vendor == "agy":
            started_at = start_agy(name, pane, wt, args_, wait, text, pending=pending, logged=True,
                                   record=agy.record_path(rowkey), review_project=rev_proj_id,
                                   unset_review_project=unset_rev, review_state=usage_state, review_row=rowkey)
        else:
            started_at = start_agy(name, pane, wt, args_, wait, text, pending=pending, logged=True,
                                   record=agy.record_path(rowkey), vendor="copilot",
                                   allow_all=allow_all, unset_allow_all=unset_all,
                                   review_state=str(board.parent.resolve()), review_row=rowkey)
    except SystemExit as e:
        if tried:
            b = Board(board)
            b.log(rowkey, f"Wake of {where}: {cut(str(e), 200)}")
            agy_commit(b, git, f"Board: {rowkey} wake failed", str(e))
        raise
    rec["started"] = True
    try:
        agy.write_json(agy.record_path(rowkey), rec)
        unsaved = None
    except OSError as e:
        unsaved = e.strerror or type(e).__name__
    problem = no = None
    try:
        if vendor == "agy":
            await_status(name, pane, started_at, wait, text, logged=True)
        else:
            await_copilot_events(name, conv, pane, wait, text, logged=True, started_at=started_at, require_settled=True)
    except SystemExit as e:
        problem = str(e)
    if not problem:
        no = _worker_prompt(vendor, name, text, started_at, conv)
    b = Board(board)
    b.log(rowkey, f"Woke {where}"
          + (f"; nothing was typed: {cut(problem, 200)}" if problem else
             f"; its prompt: {cut(no, 200)}" if agy.unsure(no) else
             f"; the prompt was not sent: {cut(no, 200)}" if no else "")
          + (f"; its launch record could not be marked started ({unsaved})" if unsaved else ""))
    done = problem or f"{name}: woken in pane {pane}"
    if no:
        done += ((f"; its prompt: {no}. " if agy.unsure(no) else f", but the prompt was not sent: {no}. ")
                 + agy_by_hand(name, pane, text, logged=True, vendor=vendor))
    agy_commit(b, git, f"Board: {rowkey} woken", f"{vendor} runs as {name} in pane {pane}. " + done)
    if problem or no:
        sys.exit(done)
    print(done)


WAKE_USAGE = "wake NAME [--message-file FILE] [--wait SECONDS] [--dry-run]"

# The prompt cache lives an hour. A cache-keeping plugin may ping into each idle stretch to keep
# it, and its hook may drop a typed or resumed prompt sent to a cold cache and say what sending it
# again costs (TESTED.md, Wake a worker). The forecast is made only for a session whose transcript
# holds such a hook's lines ("cache-tax:").
COLD_AFTER = datetime.timedelta(hours=1)
HOOK = "cache-tax:"
RATE = re.compile(r"\$([0-9]+(?:\.[0-9]+)?)/MTok")


def drop_forecast(sid):
    """For a dead session: one line saying its first prompt will be dropped (the hook's lines
    are in its transcript and its last turn is over COLD_AFTER old), with the tokens to re-write
    and their cost at the rate the hook's last line gave. None without the hook, or warm."""
    path = transcript(sid) if sid else None
    if not path:
        return None
    said = [d.get("content") for _, d in transcript_entries(sid, (HOOK,))
            if d.get("type") == "system" and HOOK in str(d.get("content") or "")]
    tokens, when = context_size(path)
    if not said or not tokens or not when or now() - when <= COLD_AFTER:
        return None
    rates = [m.group(1) for line in said for m in RATE.finditer(str(line))]
    cost = (f", about ${tokens * float(rates[-1]) / 1e6:.2f} at ${rates[-1]}/MTok (the hook's last rate)"
            if rates else " (the hook's drop line gives the price)")
    return (f"  the first prompt will be dropped: a cache-keeping hook is in its transcript and the cache "
            f"went cold at {when + COLD_AFTER:%Y-%m-%d %H:%M}. Paying is the owner's call: sending it "
            f"again re-writes about {tokens // 1000}k tokens{cost}. A message by its socket is not dropped.")


def wake_message(board):
    """The default wake prompt: where to reply, and one line asked for."""
    addr_file = board.parent.resolve() / "ADDRESS"
    addr = addr_file.read_text(encoding="utf-8").split("\n")[0].strip() if addr_file.exists() else ""
    if addr.startswith("agy:"):
        return ("The orchestrator woke you (board.py wake). Read your inbox and handoff if you need to, then "
                "append one line to the inbox file your brief names: your state and your next step "
                "(the orchestrator is an agy session with no Claude socket). In your worktree, keep "
                f"`python3 {_KIT}/board.py wait-message` running in the background so messages in "
                "`.kit-messages/` wake you.")
    return ("The orchestrator woke you (board.py wake). Read your inbox and handoff if you need to, then "
            "reply" + (f" to {addr} (the first line of the ADDRESS file your brief names)" if addr else "")
            + " with one line: your state and your next step.")


def transcript_entries(sid, needles):
    """[(file, entry)] of the lines of session SID's transcripts in projects_dir() that hold one
    of NEEDLES, in file order: a resume may write to another project folder than the one the
    session started in. Only those lines are parsed: a transcript reaches tens of MB."""
    out = []
    for path in sorted(projects_dir().glob(f"*/{sid}.jsonl")):
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not any(n in line for n in needles):
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if isinstance(d, dict):
                out.append((path, d))
    return out


def dropped_reason(d):
    """The reason a transcript entry gives for a prompt a hook dropped, or None. Claude Code
    writes `promptSubmitEnding.ending` with kind "dropped_by_hook" (2.1.337)."""
    ending = (d.get("promptSubmitEnding") or {}).get("ending") or {}
    if ending.get("kind") == "dropped_by_hook":
        return str(ending.get("reason") or d.get("content") or "no reason given")
    return None


OUTCOME = ("dropped_by_hook", 'assistant"', "turn_duration")  # the lines wake_outcome reads


def wake_outcome(sid, seen):
    """What session SID's transcripts show since the entries in SEEN (uuids): ("dropped", the
    hook's reason), ("turn", None) for an assistant turn or a turn end, or None for neither."""
    turn = False
    for _, d in transcript_entries(sid, OUTCOME):
        if d.get("uuid") in seen or d.get("isSidechain"):
            continue
        reason = dropped_reason(d)
        if reason:
            return ("dropped", reason)
        if d.get("type") == "assistant" or (d.get("type") == "system" and d.get("subtype") == "turn_duration"):
            turn = True
    return ("turn", None) if turn else None


def herdr_infos(workspace):
    """[process info of each pane] of a Herdr workspace (`herdr pane list`, `pane process-info`)."""
    panes = herdr_json(["pane", "list", "--workspace", workspace])["result"]["panes"]
    return [herdr_json(["pane", "process-info", "--pane", p["pane_id"]])["result"]["process_info"]
            for p in panes]


def runs_only_shell(info):
    """Does a pane run only its shell? Its one foreground process is the shell (a plain shell
    pane shows exactly that; a pane with a job beside the shell shows two)."""
    procs = foreground(info)
    return len(procs) == 1 and procs[0].get("pid") == info.get("shell_pid")


def foreground(info):
    """A pane's foreground processes, each a dict; [] for an answer of another shape."""
    procs = info.get("foreground_processes") if isinstance(info, dict) else None
    return [p for p in procs if isinstance(p, dict)] if isinstance(procs, list) else []


def attaches(info, sid):
    """Does a pane's foreground run session SID: a `claude attach` of its short id, or a claude
    command line that names its full id?"""
    for p in foreground(info):
        argv = [str(a) for a in p.get("argv") or []]
        if ("attach" in argv and sid[:8] in argv) or any(sid in a for a in argv):
            return True
    return False


def pane_runs(info):
    """What a pane runs, for a line: "only its shell", else its last foreground command."""
    if runs_only_shell(info):
        return "only its shell"
    procs = foreground(info) or [{}]
    argv = [str(a) for a in procs[-1].get("argv") or ["?"]]
    return "`" + cut(" ".join([os.path.basename(argv[0])] + argv[1:]), 40) + "`"


def herdr_attach(board, git, row, checkout, wt, label, sid):
    """Under Herdr: attach session SID in its worktree's workspace. No workspace open: open it
    and attach (herdr_open). Open: attach in a pane that runs only its shell, unless a pane
    attaches it already. Returns what to print."""
    open_id = herdr_workspace(checkout, wt)
    if not open_id:
        return herdr_open(board, git, row, checkout, wt, label, sid)
    return attach_in_open(board, git, row, wt, open_id, sid)


def attach_in_open(board, git, row, wt, open_id, sid):
    short = sid[:8]
    by_hand = f"`{claude_line()} attach {short}`"
    try:
        infos = herdr_infos(open_id)
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as e:
        return [f"herdr: workspace {open_id} is already open on {wt}; kept. Its panes could not be read "
                f"({e}): check one runs only its shell (`herdr pane process-info`), then attach: "
                f"{by_hand} there"]
    for info in infos:
        if attaches(info, sid):
            return [f"herdr: pane {info.get('pane_id')} of workspace {open_id} already attaches {short}"]
    shells = [i for i in infos if runs_only_shell(i)]
    if not shells:
        return [f"herdr: workspace {open_id} is open on {wt}, but no pane runs only its shell; attach in "
                f"a free pane: {by_hand}"]
    pane = shells[0].get("pane_id")
    try:
        res = subprocess.run(herdr_cmd() + ["pane", "run", str(pane), f"{claude_line()} attach {short}"],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                             timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        return [f"herdr: the attach in pane {pane} failed ({e}). Run `herdr pane run {pane} "
                f"\"{claude_line()} attach {short}\"`"]
    if res.returncode:
        return [f"herdr: the attach in pane {pane} failed: {res.stdout.strip()[:200]}. Run `herdr pane run "
                f"{pane} \"{claude_line()} attach {short}\"`"]
    b = Board(board)
    b.log(row, f"Session {short} attached in pane {pane} of Herdr workspace {open_id} at {{now}}")
    commit(b, git, f"Board: {row} attached")
    return [f"herdr: attached {short} in pane {pane} of workspace {open_id} (it ran only its shell)"]


def unattached_rows(board, lines, rows):
    """Under Herdr, [(name, why)] for each live row in a worktree that no pane of its
    workspace attaches; [] outside Herdr. ROWS is liveness()'s."""
    if os.environ.get("HERDR_ENV") != "1":
        return []
    out = []
    for r, sid, pid, _, how in rows:
        r_co = row_checkout(board, r) or ""
        r_co_fs = agy._fs_path(r_co)
        wt = agy._fs_path(worktree_path(r_co, r))
        if how == "herdr" or not (sid and is_live(how) and wt and wt != r_co_fs and os.path.isdir(wt)):
            continue
        open_id = herdr_workspace(r_co_fs, wt)
        if not open_id:
            out.append((key(r["session"]), "no workspace is open on its worktree"))
            continue
        try:
            infos = herdr_infos(open_id)
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
            out.append((key(r["session"]), f"the panes of workspace {open_id} could not be read"))
            continue
        if not any(attaches(i, sid) for i in infos):
            runs = "; ".join(f"{i.get('pane_id')} runs {pane_runs(i)}" for i in infos)
            out.append((key(r["session"]), f"no pane of workspace {open_id} attaches it ({runs or 'no pane'})"))
    return out


def wake(board, lines, git, args, expected_sid=None, _lock_held=False):
    """Wake a row's session as COMMANDS.md, Wake a worker, says: the `resume` line, then read its
    transcript for a turn or a prompt a hook dropped, and under Herdr attach it in its pane.
    Sends nothing a second time: after a drop it prints the socket and the one message to
    send, for the owner's word. A live row is only attached."""
    opts, rest = {}, list(args)
    name = rest.pop(0) if rest and not rest[0].startswith("-") else sys.exit(WAKE_USAGE)
    while rest:
        a = rest.pop(0)
        if a == "--dry-run":
            opts[a] = True
        elif a in ("--message-file", "--wait") and rest:
            opts[a] = rest.pop(0)
        else:
            sys.exit(WAKE_USAGE)
    row_pre = row_for(lines, name)
    if expected_sid:
        if not row_pre:
            sys.exit(f"No Active row for {name}.")
        pre_name = key(row_pre["session"])
        pre_vendor = vendors.vendor_of(row_pre)
        if pre_vendor != "claude":
            sys.exit(f"{pre_name}: vendor changed to {pre_vendor} while waking Claude session "
                     f"{expected_sid}; refusing to wake another vendor.")
        pre_ref = vendors.refusal(row_pre.get("model", ""))
        if pre_ref:
            sys.exit(f"{pre_name}: model cell refused ({pre_ref}) while waking Claude session "
                     f"{expected_sid}; refusing to wake.")
        pre_sid = full_id(row_pre)
        if pre_sid != expected_sid:
            sys.exit(f"{pre_name}: session id changed ({pre_sid or 'none'} != {expected_sid}); "
                     "refusing to wake another session.")
    no = vendors.refusal((row_pre or {}).get("model", ""))
    if no:  # a vendor this kit cannot wake yet is refused before any Claude call
        sys.exit(no)
    if vendors.vendor_of(row_pre or {}) in HERDR_VENDORS:
        return agy_wake(board, lines, git, args)
    try:
        wait = float(opts.get("--wait", "60"))
    except ValueError:
        sys.exit(f"--wait takes seconds, not {opts['--wait']}. {WAKE_USAGE}")
    if "--message-file" in opts and not os.path.isfile(opts["--message-file"]):
        sys.exit(f"No message file at {opts['--message-file']}.")
    if node_problem(board):
        sys.exit("Not woken: " + node_problem(board))
    row = row_for(lines, name)
    if not row:
        sys.exit(f"No Active row for {name}.")
    name = key(row["session"])
    checkout = row_checkout(board, row, strict=True)
    if not checkout:
        sys.exit(NO_CHECKOUT)
    sid = full_id(row)
    if not sid:
        sys.exit(f"{name}: no session id in the row (COMMANDS.md says where to find it).")
    if expected_sid and sid != expected_sid:
        sys.exit(f"{name}: session id changed ({sid} != {expected_sid}); refusing to wake another session.")
    found = next((x for x in liveness(board, lines) if x[1] == sid), (row, sid, None, None, None))
    how, pid = found[4], found[2]
    if how == "stale":
        sys.exit(stale_line(name, sid) + "; then wake it again.")
    message = (pathlib.Path(opts["--message-file"]).read_text(encoding="utf-8").strip() if "--message-file" in opts
               else wake_message(board))
    checkout_fs = agy._fs_path(checkout)
    folder = agy._fs_path(session_cwd(checkout, row, sid))
    wt = agy._fs_path(worktree_path(checkout, row))
    wt = wt if os.path.realpath(wt) != os.path.realpath(checkout_fs) and os.path.isdir(wt) else None
    folder_disp = agy.normalize_utf8_text(folder)
    wt_disp = agy.normalize_utf8_text(wt) if wt else None
    herdr = os.environ.get("HERDR_ENV") == "1"
    label = name
    q = shlex.quote
    forecast = None if is_live(how) else drop_forecast(sid)
    if "--dry-run" in opts:
        if is_live(how):
            print(f"{name}: live" + (f" (pid {pid})" if pid else " (listed)") + "; not woken")
        else:
            print(f"{name}: (cd {q(folder_disp)} && {claude_line()} --bg --resume {sid} {q(message)})")
            if forecast:
                print(forecast)
            print("  then read its transcript for a turn, or a prompt a hook dropped")
        if herdr and wt:
            print(f"  herdr: attach {sid[:8]} in its workspace on {wt_disp} (open it if none is; a pane that "
                  "runs only its shell)")
        print("Dry run: nothing woken.")
        return "dry-run"
    if board_status_porcelain(board, git, board.name, "DONE.md", "log").strip():
        sys.exit(f"{board}, DONE.md or log/ has uncommitted changes; look at them and commit first.")
    wake_lock_fh = None
    if not _lock_held:
        try:
            wake_lock_fh = agy.open_claude_session_lock(sid)
        except (OSError, ValueError) as e:
            sys.exit(f"Not woken: could not acquire Claude session lock for {name} ({e}).")
    try:
        if wake_lock_fh is not None:
            # Re-check liveness under session lock in case a concurrent send/wake already started it.
            found = next((x for x in liveness(board, lines) if x[1] == sid), (row, sid, None, None, None))
            how, pid = found[4], found[2]
            if how == "stale":
                sys.exit(stale_line(name, sid) + "; then wake it again.")
        outcome, addr = None, None
        if is_live(how):
            print(f"{name}: live" + (f" (pid {pid})" if pid else " (listed by `claude agents`)") + "; not woken")
            sock = f"{socket_dir()}/{pid}.sock" if pid and socket_dir() else None
            addr = f"uds:{sock}" if sock and os.path.exists(sock) else None
        else:
            _claude_wake_preflight(row, checkout, sid, board=board)
            if forecast:
                print(name + ":" + forecast)
            # Refresh (or recreate) staged Claude mailbox hooks in place when this session was
            # launched with them under the current account; never pass --settings to `--bg --resume`
            # (Claude 2.1.351 keeps saved --settings and starts a copy if flags are passed).
            wake_acct = ACCOUNT["folder"] or os.environ.get("CLAUDE_CONFIG_DIR") or default_folder()
            has_hook, mb_name, meta = agy.claude_has_mailbox_hook(
                name, sid, current_account=wake_acct, require_settings_file=False)
            if has_hook:
                try:
                    agy.ensure_claude_hooks(mb_name, _KIT, peer_dir=meta.get("peer") or None)
                except (OSError, ValueError) as e:
                    print(f"warning: could not refresh Claude mailbox hooks for {mb_name} ({e}).", file=sys.stderr)
            seen = {d.get("uuid") for _, d in transcript_entries(sid, OUTCOME)}
            pids_before = set(socket_pids())
            wake_started = time.time()
            res = _run_utf8(claude_cmd() + ["--bg", "--resume", sid, message], cwd=folder,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            env=claude_worker_env(board))
            if res.returncode or "started a copy" in res.stdout.lower():
                sys.exit(f"The wake failed (exit {res.returncode}): {res.stdout.strip()[:300]}")
            print(f"{name}: woken ({' '.join(res.stdout.split())[:160]})")
            outcome = poll(lambda: wake_outcome(sid, seen), wait)
            if has_hook and outcome and outcome != ("turn", None):
                cleared = agy.clear_claude_pending_ups(mb_name)
                restored = agy.restore_claude_dropped_wake(mb_name, sid, wake_started)
                if cleared or restored:
                    print(f"{name}: dropped wake left queued mailbox message(s) unread"
                          + (f" (restored {', '.join(restored)})" if restored else " (provisional prompt receipt cleared)"))
            def new_owner():
                new = [p for p, f in socket_pids().items() if f in (folder, wt) and p not in pids_before]
                return new[0] if len(new) == 1 else None
            pid = poll(lambda: live_sessions().get(sid) or new_owner(), min(10, wait))
            sock = f"{socket_dir()}/{pid}.sock" if pid and socket_dir() else None
            addr = f"uds:{sock}" if sock and os.path.exists(sock) else None
            b = Board(board)
            b.log(name, f"Woken by board.py wake at {{now}} in {folder_disp}: " + (
                "a turn ran" if outcome == ("turn", None) else
                f"the prompt was dropped by a hook ({cut(outcome[1], 200)})" if outcome else
                f"no turn and no drop in its transcript within {wait:.0f}s"))
            commit(b, git, f"Board: {name} woken")
    finally:
        if wake_lock_fh is not None:
            try:
                wake_lock_fh.close()
            except OSError:
                pass
    out = []
    if herdr and wt:
        try:
            out = herdr_attach(board, git, name, checkout_fs, wt, label, sid)
        except (SystemExit, Exception) as e:  # the session is woken: what follows must print
            out = [f"herdr: the attach failed ({cut(str(e) or type(e).__name__, 160)}); attach by hand: "
                   f"`{claude_line()} attach {sid[:8]}` (COMMANDS.md, Herdr)"]
    elif herdr:
        out = [f"herdr: {name} runs in no linked worktree, so no workspace (COMMANDS.md, Herdr)"]
    print(f"{name}  {sid}  " + (addr or "no socket found yet (`board.py alive` finds it after its first tool call)"))
    for line in out:
        print(line)
    if outcome == ("turn", None):
        print("A turn ran: it took the message.")
        return "turn"
    if outcome:
        print(f"The prompt was dropped by a hook: {outcome[1]}")
        print("Nothing was sent again: paying is the owner's call. To pay it, send this by "
              f"{addr or 'its socket from `board.py alive`'} or else by the name {name} (a message "
              "by socket is not dropped: the hook lets a peer message through and it pays):")
        print(f"message: {message}")
        return "dropped"
    if is_live(how):
        return "live"
    print(f"No turn and no drop in its transcript yet: look (`{claude_line()} attach {sid[:8]}`) "
          "before sending anything.")
    return "no_turn"


ACCOUNT_USAGE = "account [--check | switch NAME-or-FOLDER [--stop] [--yes] [--dry-run]]"
ACCOUNTS = "Claude accounts"


def account_names(board):
    """{name: folder} from LOCAL.md's '- Claude accounts: name `folder`, name `folder`' line;
    each folder absolute. {} when the line is missing."""
    text = raw_local_value(board, ACCOUNTS) or ""
    names = dict(re.findall(r"([A-Za-z][\w-]*)\s+`([^`]+)`", text))
    for name, folder in names.items():
        if not os.path.isabs(folder):
            sys.exit(f"LOCAL.md: '{ACCOUNTS}' must give absolute paths (no ~), not {name} {folder}.")
    return names


def resolve_account(board, given):
    """The folder GIVEN names: a name from LOCAL.md's accounts line, else a path (absolute, ~,
    or with a /). A bare word that is no name is refused, not taken as a folder in the current
    directory."""
    names = account_names(board)
    if given in names:
        return names[given]
    if os.path.isabs(given) or given.startswith("~") or "/" in given:
        return os.path.abspath(os.path.expanduser(given))
    known = ", ".join(f"{n} ({f})" for n, f in names.items()) or "none: LOCAL.md has no '- Claude accounts:' line"
    sys.exit(f"No account named {given}. Known names: {known}. A folder path works too (~/.claude-x).")


def claude_json(folder):
    """FOLDER's .claude.json as a dict ({} when missing or unreadable)."""
    try:
        data = json.loads(pathlib.Path(folder, ".claude.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def trusts(folder, checkout):
    """Has the account in FOLDER accepted workspace trust for CHECKOUT? None when its
    .claude.json cannot be read. Trust accepted for a parent folder covers CHECKOUT: claude
    shows no prompt there and leaves CHECKOUT's own entry false."""
    data = claude_json(folder)
    if not data:
        return None
    projects = data.get("projects") or {}
    paths = set()
    for p in (checkout, os.path.realpath(checkout)):
        path = pathlib.PurePath(p)
        paths.update(str(x) for x in (path, *path.parents))
    return any((projects.get(p) or {}).get("hasTrustDialogAccepted") for p in paths)


def mcp_names(folder):
    return sorted(claude_json(folder).get("mcpServers") or {})


def yes(question):
    """True when the person at the terminal answers yes. False without a terminal."""
    if not sys.stdin.isatty():
        return False
    try:
        return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def write_account(board, folder, earlier):
    """Set LOCAL.md's account line, kept for people to read, to FOLDER and its earlier-folders
    line to EARLIER (dropped when empty; a missing line goes below the Main checkout
    line), then write ACCOUNT_FILE naming FOLDER, last."""
    local = board.parent / "LOCAL.md"
    lines = local.read_text(encoding="utf-8").split("\n")
    at = lambda label: next((n for n, l in enumerate(lines)
                             if re.match(rf"- {re.escape(label)}( \([^)]*\))?:", l)), None)
    for label, text, after in (
            ("Claude config folder", f"- Claude config folder: `{folder}`", "Main checkout"),
            (EARLIER, f"- {EARLIER}: " + ", ".join(f"`{e}`" for e in earlier), "Claude config folder")):
        i = at(label)
        wanted = label != EARLIER or bool(earlier)
        if i is not None and wanted:
            lines[i] = text
        elif i is not None:
            del lines[i]
        elif wanted:
            j = at(after)
            lines.insert(len(lines) if j is None else j + 1, text)
    before = local.read_text(encoding="utf-8")
    ltmp = local.with_name(".LOCAL.md.tmp")
    atmp = board.parent / ("." + ACCOUNT_FILE + ".tmp")
    try:
        # Both written before either rename: a full disk or a bad folder stops here, unchanged.
        ltmp.write_text("\n".join(lines), encoding="utf-8")
        stage_account_file(board, folder)
        os.replace(str(ltmp), str(local))
        try:
            os.replace(str(atmp), str(board.parent / ACCOUNT_FILE))  # last: the account changes here
        except OSError:
            ltmp.write_text(before, encoding="utf-8")  # LOCAL.md as it was, so no later run reads the new folder
            os.replace(str(ltmp), str(local))
            raise
    finally:
        for leftover in (ltmp, atmp):
            if leftover.is_file():
                leftover.unlink()


def cleared_into(path, seen):
    """The transcripts a /clear started from transcript PATH, in PATH's own folder: a /clear keeps
    the process but starts a new transcript, whose "derived-from" entry names the old one. A
    fork repeats its parent's link, so there may be several. Each is added to SEEN."""
    out = []
    for f in path.parent.glob("*.jsonl"):
        if (f.stem not in seen and FULL_ID.fullmatch(f.stem) and f.stat().st_mtime >= path.stat().st_mtime
                and path.stem in cleared_from(f)):
            seen.add(f.stem)
            out.append(f)
    return out


def clear_ends(path, seen=None):
    """The transcripts at the end of every /clear chain from transcript PATH (cleared_into).
    [PATH] when no /clear follows it."""
    seen = seen if seen is not None else {path.stem}
    ends = [e for f in cleared_into(path, seen) for e in clear_ends(f, seen)]
    return ends or [path]


def clear_chain(path, seen=None):
    """PATH and every transcript reached from it through /clear links (cleared_into)."""
    seen = seen if seen is not None else {path.stem}
    return [path] + [g for f in cleared_into(path, seen) for g in clear_chain(f, seen)]


def last_transcripts(sid, folder):
    """Session SID's transcripts at the end of each /clear chain, followed in the folder each
    was found in: FOLDER's projects folder (the account the session is listed under) and
    projects_dir(); $BOARD_PROJECTS replaces both. [] when none is found."""
    dirs = [projects_dir()] if os.environ.get("BOARD_PROJECTS") else [
        pathlib.Path(agy._fs_path(folder), "projects"), projects_dir()]
    starts = {os.path.realpath(str(f)): f for d in dirs for f in d.glob(f"*/{sid}.jsonl")}
    if len(starts) > 1:  # a small second copy (no prompt, no turn end) beside the full one
        starts = {k: f for k, f in starts.items() if not is_stub(f)} or starts
    return list({os.path.realpath(str(e)): e for f in starts.values() for e in clear_ends(f)}.values())


def is_stub(path):
    """A transcript with no prompt and no turn end: some sessions have such a copy (a few KB) in
    a second project folder beside their full transcript."""
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if '"turn_duration"' in line or '"queue-operation"' in line:
            return False
        if '"type": "user"' in line or '"type":"user"' in line:
            return False
    return True


def turn_ended(sid, folder):
    """Did session SID's last prompt get to the end of its turn? True when, in each of its last
    transcripts (last_transcripts), the last `turn_duration` entry comes after the last prompt (a
    user entry that is not a tool result) and the last queued message. A turn in progress, or
    one waiting on a permission prompt, has no such entry yet. False when no transcript is found
    or one cannot be read: the caller then refuses rather than stop a session that may work."""
    try:
        files = last_transcripts(sid, folder)
        return bool(files) and all(transcript_turn_ended(f) for f in files)
    except (OSError, ValueError):
        return False


def transcript_turn_ended(path):
    """True when transcript PATH's last `turn_duration` entry comes after its last prompt and its
    last queued message (turn_ended)."""
    prompt = end = -1
    for n, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines()):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if not isinstance(d, dict):
            continue
        content = (d.get("message") or {}).get("content")
        if d.get("type") == "user" and not (isinstance(content, list) and any(
                isinstance(c, dict) and c.get("type") == "tool_result" for c in content)):
            prompt = n
        elif d.get("type") == "queue-operation" and d.get("operation") == "enqueue":
            prompt = n  # a message waiting to start a turn
        elif d.get("type") == "system" and d.get("subtype") == "turn_duration":
            end = n
    return end > prompt


def queued_after_end(path):
    """How many messages a transcript shows queued after its last `turn_duration` entry (or
    since its start, with none) and not yet taken from the queue: each enqueue adds one, each
    dequeue or remove takes one, popAll empties the queue."""
    waiting = 0
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if not isinstance(d, dict):
            continue
        if d.get("type") == "system" and d.get("subtype") == "turn_duration":
            waiting = 0
        elif d.get("type") == "queue-operation":
            op = d.get("operation")
            waiting = (waiting + 1 if op == "enqueue" else max(0, waiting - 1) if op in ("dequeue", "remove")
                       else 0 if op == "popAll" else waiting)
    return waiting


def message_queued(sid, folder):
    """Does one of session SID's last transcripts show a message queued after its last turn
    ended? True also when one cannot be read; False when none is found (the listing decides)."""
    try:
        return any(queued_after_end(f) for f in last_transcripts(sid, folder))
    except (OSError, ValueError):
        return True


NOTIFICATION = re.compile(r"<task-notification>(.*?)</task-notification>", re.S)


_WAIT_MSG_SHELL_META = re.compile(r"[;|&`\n\r><]|\$\(")


def _is_wait_message_cmd(cmd):
    """True only when CMD is a plain invocation of `python[3] .../board.py wait-message` (with
    optional single leading `cd <dir> && ` and only `wait-message`'s own flags). Chained commands,
    pipes, redirects and subshells return False so real background work is never exempted."""
    if not isinstance(cmd, str):
        return False
    text = cmd.strip()
    if not text:
        return False
    # Allow at most one leading `cd <dir> && ` before the python command.
    if "&&" in text:
        head, tail = text.split("&&", 1)
        if _WAIT_MSG_SHELL_META.search(head) or _WAIT_MSG_SHELL_META.search(tail):
            return False
        try:
            hparts = shlex.split(head)
        except ValueError:
            return False
        if len(hparts) != 2 or hparts[0] != "cd":
            return False
        text = tail.strip()
    if _WAIT_MSG_SHELL_META.search(text):
        return False
    try:
        parts = shlex.split(text)
    except ValueError:
        return False
    if len(parts) < 3:
        return False
    exe = os.path.basename(parts[0]).lower()
    if not re.fullmatch(r"python(3(\.\d+)?)?", exe):
        return False
    if os.path.basename(parts[1]) != "board.py" or parts[2] != "wait-message":
        return False
    if os.path.realpath(parts[1]) != os.path.realpath(os.path.join(_KIT, "board.py")):
        return False
    rest = parts[3:]
    i = 0
    while i < len(rest):
        if rest[i] == "--mark-seen":
            i += 1
        elif rest[i] in ("--dir", "--timeout") and i + 1 < len(rest):
            i += 2
        else:
            return False
    return True


def task_events(path, shells_only=False):
    """(time, line number, "start" or "end", task id, what) for each background task a transcript
    shows starting or ending. A start is a tool result whose toolUseResult has backgroundTaskId
    (Bash), taskId with timeoutMs or persistent (Monitor) or with taskType (Workflow;
    TaskUpdate's taskId is no task), or agentId with isAsync, or resumedAgentId (an Agent
    started or resumed by SendMessage). A plain `board.py wait-message` background wait is not
    counted as unfinished work. An end is a <task-notification> naming the task with a
    <status> ("still running" notices carry none; "is waiting on its own background work" carries
    one but is no end), a Monitor's "[Monitor expired after" event, or a TaskStop result. SHELLS_ONLY (a subagent's transcript) keeps only shell and
    monitor starts: a subagent's own agents end inside it."""
    out = []
    tool_cmds = {}
    for n, line in enumerate(path.read_text(encoding="utf-8", errors="ignore").splitlines()):
        if "task-notification" not in line and "toolUseResult" not in line and "wait-message" not in line:
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if not isinstance(d, dict):
            continue
        msg = d.get("message")
        content = msg.get("content") if isinstance(msg, dict) else None
        if isinstance(content, list):
            for blk in content:
                if (isinstance(blk, dict) and blk.get("type") == "tool_use"
                        and blk.get("name") in ("Bash", "Monitor")
                        and isinstance(blk.get("id"), str) and isinstance(blk.get("input"), dict)
                        and isinstance(blk["input"].get("command"), str)):
                    tool_cmds[blk["id"]] = blk["input"]["command"]
        when = str(d.get("timestamp") or "")
        for note in NOTIFICATION.findall(line.replace("\\n", "\n")):
            tid = re.search(r"<task-id>([^<]+)</task-id>", note)
            if tid and ((re.search(r"<status>\w+</status>", note)
                         and "is waiting on its own background work" not in note)
                        or "[Monitor expired after" in note):
                out.append((when, n, "end", tid.group(1), ""))
        r = d.get("toolUseResult")
        if not isinstance(r, dict):
            continue
        cmd = r.get("command") if isinstance(r.get("command"), str) else None
        if not cmd and isinstance(content, list):
            tool_results = [blk for blk in content if isinstance(blk, dict) and blk.get("type") == "tool_result"]
            if len(tool_results) == 1:
                tuid = tool_results[0].get("tool_use_id")
                if tuid in tool_cmds:
                    cmd = tool_cmds[tuid]
        if r.get("backgroundTaskId"):
            if not _is_wait_message_cmd(cmd):
                out.append((when, n, "start", str(r["backgroundTaskId"]), "background shell"))
        elif r.get("taskId") and ("timeoutMs" in r or "persistent" in r):
            if not _is_wait_message_cmd(cmd):
                out.append((when, n, "start", str(r["taskId"]), "monitor"))
        elif r.get("taskId") and r.get("taskType"):
            out.append((when, n, "start", str(r["taskId"]), str(r["taskType"]).replace("local_", "")))
        elif not shells_only and (r.get("resumedAgentId") or (r.get("isAsync") and r.get("agentId"))):
            out.append((when, n, "start", str(r.get("resumedAgentId") or r["agentId"]), "subagent"))
        if r.get("task_id") and "stopped" in str(r.get("message", "")).lower():
            out.append((when, n, "end", str(r["task_id"]), ""))
    return out


def unfinished_tasks(sid, folder):
    """["<what> <id>", ...] for the background shells, subagents and monitors of session SID
    that its transcripts show started and not ended (task_events), replayed in time order: a
    task resumed after its end is open again. Read: every transcript of its /clear chains (a
    /clear keeps the process and its tasks) and the subagents' transcripts beside each, for the
    shells a subagent started (their end reaches the main transcript), in the folders
    last_transcripts reads. ["a transcript that could not be read"] when one cannot be read:
    the caller refuses."""
    dirs = [projects_dir()] if os.environ.get("BOARD_PROJECTS") else [
        pathlib.Path(agy._fs_path(folder), "projects"), projects_dir()]
    events = []
    try:
        starts = {os.path.realpath(str(f)): f for d in dirs for f in d.glob(f"*/{sid}.jsonl")}
        if len(starts) > 1:
            starts = {k: f for k, f in starts.items() if not is_stub(f)} or starts
        files = {os.path.realpath(str(g)): g for f in starts.values() for g in clear_chain(f)}
        for path in files.values():
            events += task_events(path)
            for sub in sorted((path.parent / path.stem / "subagents").glob("*.jsonl")):
                events += task_events(sub, shells_only=True)
    except OSError:
        return ["unreadable"]
    open_ = {}
    for when, n, kind, tid, what in sorted(events, key=lambda e: (e[0], e[1])):
        if kind == "start":
            open_[tid] = what
        else:
            open_.pop(tid, None)
    return [f"{what} {tid}" for tid, what in open_.items()]


def idle(entry, folder):
    """Is a live session idle? Its listing says `done` and its transcript shows no message
    queued after its last turn (a fresh Keep Warm session has prompts and no turn end, and is
    idle), or says `working` or `blocked` while its transcript shows its last turn ended
    (`claude agents` was seen to say `working` minutes after a turn ended, and `blocked` for an
    idle Keep Warm session). Never while a background shell, subagent or monitor it started
    has no end in its transcripts (unfinished_tasks)."""
    state, sid = entry.get("state"), entry.get("sessionId")
    if unfinished_tasks(sid, folder):
        return False  # a background shell or subagent may still run
    if state == "done":
        return not message_queued(sid, folder)
    return state in ("working", "blocked") and turn_ended(sid, folder)


def account(board, lines, git, args):
    if args == ["--check"]:
        # The start skill's first step: before anything else, is this session under LOCAL.md's
        # account? A plain `claude` can start the orchestrator under another, and otherwise only
        # the sweep would say so. An agy orchestrator has no Claude account of its own.
        if agy.is_agy_session():
            folder = ACCOUNT["folder"] or "none (each call keeps its caller's)"
            print(f"Account: agy orchestrator session (no Claude account of its own); Claude worker "
                  f"commands use account.env ({folder}).")
            return
        own = os.environ.get("CLAUDE_CONFIG_DIR") or default_folder()
        if not ACCOUNT["folder"]:
            print("Account: account.env names none, so there is nothing to compare.")
        elif same_folder(own, ACCOUNT["folder"]):
            print(f"Account: this session runs under {own}, the account account.env names.")
        else:
            names = {os.path.realpath(f): n for n, f in account_names(board).items()}
            sys.exit(f"Account: this session runs under {own}, but account.env names {ACCOUNT['folder']}. "
                     "Stop here and ask the owner one question: restart under account.env's account (/exit, "
                     "then `orc start` from a plain terminal on the node), or switch the account to this "
                     f"one (`orc switch {names.get(os.path.realpath(own), own)}`; COMMANDS.md, Switch the "
                     "account). Without the orc command: "
                     f"`python3 {shlex.quote(str(pathlib.Path(__file__).resolve()))} --board "
                     f"{shlex.quote(str(board.resolve()))} start`, or `account switch` in place of "
                     "`orc switch`.")
        return
    if not args:
        here = os.environ.get("CLAUDE_CONFIG_DIR")
        print("account.env names: " + (ACCOUNT['folder'] or "no account (each call keeps its caller's)"))
        if ACCOUNT["earlier"]:
            print(f"earlier: {', '.join(ACCOUNT['earlier'])}")
        print(f"this shell: {here or 'CLAUDE_CONFIG_DIR unset, so ' + default_folder()}")
        for r, sid, pid, _, how in liveness(board, lines):
            if is_herdr_worker(r):  # no Claude account: runs under its own login
                unread = ("not read outside Herdr" if os.environ.get("HERDR_ENV") != "1" else
                          "not read: Herdr could not be read")
                print(f"{key(r['session'])}{vendor_tag(r)}  " + ("live in Herdr" if how == "herdr" else
                      unread if how == "unknown" else "dead") + "; no Claude account")
            elif pid:
                print(f"{key(r['session'])}  pid {pid}  {process_account(pid) or 'account not readable'}")
            elif how == "stale":
                name = key(r["session"]) + vendor_tag(r)
                print(stale_line(name, sid) if not not_built(r) else f"{stale_line(name, sid, stop=False)}; {not_built(r)}")
            elif how:
                print(f"{key(r['session'])}  live (listed; no process found)")
        names = account_names(board)
        if names:
            print("names: " + ", ".join(f"{n} {f}" for n, f in names.items()))
        entries = listings(empty_ok=True)
        if entries is None:
            print("`claude agents --all --json` failed under an account account.env names")
        else:
            for e in live_entries(entries):
                print(f"listed: {e.get('name') or e.get('id')}  {e.get('state')}  "
                      f"under {e.get('_account') or 'this shell'}")
        return
    if args[0] != "switch" or len(args) < 2:
        sys.exit(ACCOUNT_USAGE)
    opts = set(args[2:])
    if opts - {"--stop", "--yes", "--dry-run"}:
        sys.exit(ACCOUNT_USAGE)
    switch_account(board, lines, git, resolve_account(board, args[1]), opts)


def switch_account(board, lines, git, new, opts):
    """`account switch`: every check first, then (once agreed) stop the idle workers, write
    LOCAL.md, and print what is left to do by hand. Nothing changes while a check fails."""
    old = ACCOUNT["folder"] or os.environ.get("CLAUDE_CONFIG_DIR") or default_folder()
    checkout = main_checkout(board) or ""
    rows = active_rows(lines)
    own = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if own and own in {full_id(r) for r in rows}:
        sys.exit("This shell is a worker on the board: run `account switch` from the orchestrator "
                 "or a terminal, since it may stop the session it runs in.")
    if same_folder(new, old):
        sys.exit(f"The account is already {old}.")
    problems, warnings = [], []
    if not (board.parent / "LOCAL.md").exists():
        problems.append("there is no LOCAL.md in the state folder (setup.sh writes it): the account "
                        "cannot be changed")
    if not os.path.isdir(new):
        problems.append(f"{new} is no folder")
    elif account_value(new) is None:
        problems.append(f"{new!r} holds a single quote or a control character, which {ACCOUNT_FILE} "
                        "cannot carry")
    node, here = local_value(board, "Node"), socket.gethostname().split(".")[0]
    if node and node != here:
        problems.append(f"LOCAL.md's node is {node}, this is {here}: live sessions are seen only on "
                        "their own node, so run it there")
    logged_in = False
    if os.path.isdir(new):  # no claude call under a path that is no folder: it might make one
        res = subprocess.run(claude_cmd() + ["auth", "status", "--json"], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True, env=claude_env(new))
        try:
            logged_in = bool(json.loads(res.stdout).get("loggedIn"))
        except (ValueError, AttributeError):
            logged_in = False
    if not logged_in and os.path.isdir(new):
        problems.append(f"{new} is not logged in: run `CLAUDE_CONFIG_DIR={shlex.quote(new)} claude` "
                        "and /login")
    trust = trusts(new, checkout) if checkout else None
    if trust is False:
        problems.append(f"{new} has not trusted {checkout}: run `cd {shlex.quote(checkout)} && "
                        f"CLAUDE_CONFIG_DIR={shlex.quote(new)} claude`, accept the trust prompt, /exit")
    elif trust is None:
        warnings.append(f"could not read whether {new} trusts {checkout}; a launch says so if not")
    orch = orchestrator_folder(board) or checkout  # where the orchestrator restarts
    if orch and (not checkout or os.path.realpath(orch) != os.path.realpath(checkout)):
        orch_trust = trusts(new, orch)
        if orch_trust is False:
            problems.append(f"{new} has not trusted the orchestrator folder {orch}: run "
                            f"`cd {shlex.quote(orch)} && CLAUDE_CONFIG_DIR={shlex.quote(new)} claude`, "
                            "accept the trust prompt, /exit")
        elif orch_trust is None:
            warnings.append(f"could not read whether {new} trusts the orchestrator folder {orch}; "
                            "its start says so if not")
    shared = same_folder(os.path.join(old, "projects"), os.path.join(new, "projects"))
    if not shared:
        warnings.append(f"{old}/projects and {new}/projects are different folders: a stopped worker "
                        "cannot be resumed with its context under the new account (each needs a "
                        "fresh session from its handoff)")
    home_json = str(pathlib.Path.home())  # where a session with no CLAUDE_CONFIG_DIR reads .claude.json
    names = lambda f: ", ".join(mcp_names(f)) or "none"
    if mcp_names(old) != mcp_names(new) or (same_folder(old, default_folder())
                                            and mcp_names(home_json) != mcp_names(new)):
        warnings.append(f"user MCP servers differ: {old}/.claude.json: {names(old)}; {new}/.claude.json: "
                        f"{names(new)}" + (f"; ~/.claude.json, read by a session started with no "
                                           f"CLAUDE_CONFIG_DIR: {names(home_json)}"
                                           if same_folder(old, default_folder()) else ""))
    if board_status_porcelain(board, git).strip():
        problems.append("the state folder has uncommitted changes; commit them first")
    entries = listings()
    if entries is None:
        problems.append("`claude agents --all --json` failed under "
                        + (", ".join(account_folders()) or "this shell's account")
                        + ", so live workers cannot be matched")
    stop, already = [], []
    live_map, sock_root = live_sessions(), socket_dir()
    owners, listed_active = socket_owners(), listed_sessions()
    # Always merge non-settled entries from `claude agents --all` so a failed or incomplete
    # active-only `listed_sessions()` call never hides a working or blocked session.
    for a in entries or []:
        asid = a.get("sessionId")
        if asid and a.get("state") not in SETTLED:
            listed_active.setdefault(asid, a)
    taken_pids = set(live_map.values())
    for r in rows:
        name = key(r["session"])
        try:
            r_co = row_checkout(board, r, strict=True) or ""
        except SystemExit as e:
            problems.append(str(e.code))
            continue
        r_co_fs = agy._fs_path(r_co)
        r_wt = agy._fs_path(worktree_path(r_co, r))
        sid, pid, _, how = _claude_row_liveness(
            board, r, live_map, sock_root, owners, listed_active, taken_pids)
        _, wt_sock_pid = _socket_owner_in_wt(r_wt, r_co_fs, owners=owners, taken=taken_pids) if not sid else (None, None)
        wt_sock = wt_sock_pid is not None
        if wt_sock:
            taken_pids.add(wt_sock_pid)
        r_v = vendors.vendor_of(r)
        is_h, hv, _, _, h_prob = real_herdr_info(r, board=board)
        if r_v in HERDR_VENDORS:
            if how or wt_sock:
                problems.append(f"{name} has a live Claude session while its Model cell names {r_v}: "
                                "restore its Model cell to Claude or stop it first")
            continue
        if is_h and r_v not in HERDR_VENDORS:
            rec_p = agy.record_path(name)
            if os.path.lexists(str(rec_p)):
                problems.append(f"{name} has a {hv} launch record ({rec_p}) while its Model cell "
                                f"is {r.get('model') or 'Claude'}: clear or restore it before switching accounts")
            else:
                detail = f" ({h_prob})" if h_prob else ""
                problems.append(f"{name} still has {hv} worker state{detail} while its Model cell "
                                f"is {r.get('model') or 'Claude'}: clear or restore it before switching accounts")
            continue
        nb = not_built(r)
        if nb:
            if how or wt_sock:
                problems.append(f"{name} has a live session while its Model cell is refused ({nb}): "
                                "fix its Model cell or stop it first")
            continue
        if not sid:
            if wt_sock:
                problems.append(f"{name} has no session id in its row, but pid {wt_sock_pid} runs in "
                                f"{r_wt}: record its id (`board.py row`) or stop it first")
            elif state_word(r) in ("running", "idle", "blocked"):
                warnings.append(f"{name} has no session id in its row, so it was not checked")
            continue
        if not how:
            continue
        runs_under = process_account(pid) if pid else None
        if runs_under and same_folder(runs_under, new):
            already.append(name)
            continue
        # After a switch back, the old account still lists a moved session as stopped: only the
        # entry under the account its process runs under says what it is doing.
        mine = [a for a in entries or [] if a.get("sessionId") == sid and (
            same_folder(a.get("_account") or old, runs_under) if runs_under else a.get("state") not in SETTLED)]
        where = f"pid {pid}" if pid else "no process found"
        if not mine:
            problems.append(f"{name} is live ({where}) but no account lists it as such (a Herdr pane, "
                            "started by hand, or only a stale entry?): /exit it there first")
        elif mine[0].get("state") == "working" and not turn_ended(sid, mine[0].get("_account") or old):
            problems.append(f"{name} is working (its last turn has not ended): ask it to hand off, and "
                            "wait until it is idle")
        elif unfinished_tasks(sid, mine[0].get("_account") or old):
            acct = mine[0].get("_account") or old
            tasks = unfinished_tasks(sid, acct)
            problems.append(f"{name} may still run a background task: " + (
                "a transcript could not be read" if tasks == ["unreadable"] else
                f"its transcript shows no end of {'; '.join(tasks[:5])}")
                            + (f" and {len(tasks) - 5} more" if len(tasks) > 5 else "") + ". Look "
                            f"(`{claude_line(acct)} attach {mine[0].get('id')}`, then /tasks). If none runs, "
                            f"stop it (`{claude_line(acct)} stop {mine[0].get('id')}`) and run the switch again")
        elif idle(mine[0], mine[0].get("_account") or old):
            stop.append((name, sid, pid, dict(mine[0], _account=mine[0].get("_account") or old), r["state"]))
        elif mine[0].get("state") == "working":
            problems.append(f"{name} is working (its last turn has not ended): ask it to hand off, and "
                            "wait until it is idle")
        elif mine[0].get("state") == "done":
            problems.append(f"{name} is done, but a message is queued for it after its last turn (its "
                            "transcript), or its transcript could not be read: it is about to start a "
                            "turn; wait until it is idle and run the switch again")
        else:
            acct = mine[0].get("_account") or old
            problems.append(f"{name} is {mine[0].get('state')} ({where}) and its last turn has not "
                            "ended: it may wait on a prompt or a question; look "
                            f"(`{claude_line(acct)} attach {mine[0].get('id')}`). If it is only idle, stop "
                            f"it (`{claude_line(acct)} stop {mine[0].get('id')}`) and run the switch again")

    print(f"Switch the account: {old} -> {new}")
    print(f"  logged in: {'yes' if logged_in else 'no'}; trusts the checkout: "
          f"{ {True: 'yes', False: 'no', None: 'not known'}[trust] }; transcripts shared: "
          f"{'yes' if shared else 'no'}")
    for name in already:
        print(f"  {name} already runs under {new}: left alone")
    for name, sid, pid, a, _ in stop:
        print(f"  {name} is idle ({a.get('state')}" + ("" if a.get("state") == "done" else ", its last turn ended")
              + ", " + (f"pid {pid}" if pid else "no process found")
              + "): stopped, once agreed; wake it later with `board.py resume`")
    for w in warnings:
        print(f"  warning: {w}")
    if problems:
        sys.exit("Not switched:\n  " + "\n  ".join(problems))
    if "--dry-run" in opts:
        print("Dry run: nothing changed.")
        return
    if stop and "--stop" not in opts and ("--yes" in opts or not sys.stdin.isatty()):
        sys.exit(f"Not switched: {len(stop)} idle worker(s) would be stopped; pass --stop to agree.")
    if "--yes" not in opts and not yes(f"Switch to {new}" + (f", stopping {len(stop)} idle worker(s)"
                                                              if stop else "")
                                       + (" despite the warnings" if warnings else "") + "?"):
        sys.exit("Not switched: not agreed (without a terminal, pass --yes).")

    stopped, wait = [], float(os.environ.get("BOARD_SWITCH_WAIT", "60"))
    failure = None
    was = {}
    sw_locks = []
    try:
        for name, sid, pid, a, state in stop:
            if sid and agy.SESSION_ID.match(sid):
                try:
                    sw_locks.append(agy.open_claude_session_lock(sid))
                except (OSError, ValueError) as e:
                    failure = f"{name}: could not acquire Claude session lock ({e})"
                    break
            now_ = next((e for e in listings() or [] if e.get("id") == a["id"]
                         and same_folder(e.get("_account") or old, a["_account"])), None)
            if not now_ or not idle(now_, a["_account"]):
                failure = (f"{name} is {(now_ or {}).get('state', 'no longer listed')} now, not idle: not "
                           "stopped")
                break
            err = stop_and_wait_settled(sid, a["id"], a["_account"], pid=pid, stop_wait=wait)
            if err:
                proc = pathlib.Path(os.environ.get("BOARD_PROC", "/proc"))
                if ("did not exit and settle" in err
                        and (sid in live_sessions() or (pid and (proc / str(pid)).exists()))):
                    failure = (f"{name}: `{claude_line(a['_account'])} stop {a['id']}` "
                               f"returned, but its process is still there after {wait:.0f}s")
                else:
                    failure = f"{name}: {err}"
                break
            stopped.append(name)
            was[name] = state
        if stopped:
            b = Board(board)
            for name in stopped:
                op_row(b, name, {"state": "stopped"})
                b.log(name, f"Stopped by `board.py account switch` at {{now}}, to move from {old} to {new}; "
                            f"its State was: {was[name]}. Wake it with the line `board.py resume` prints")
            try:
                commit(b, git, "Board: " + "; ".join(b.msgs))
            except (subprocess.CalledProcessError, OSError) as e:
                sys.exit(f"Not switched: committing the board failed ({e}). Stopped: {', '.join(stopped)}; "
                         "their rows may be set to stopped but not committed: check `git status` in the "
                         f"state folder and commit by hand. {failure + '. ' if failure else ''}account.env is "
                         f"unchanged; the account is still {old}.")
        if failure:
            sys.exit(f"Not switched: {failure}. Stopped so far (rows set to stopped): "
                     f"{', '.join(stopped) or 'none'}. account.env is unchanged; the account is still {old}.")

        earlier = []
        for f in [old] + ACCOUNT["earlier"]:
            if not same_folder(f, new) and not any(same_folder(f, e) for e in earlier):
                earlier.append(f)
        try:
            write_account(board, new, earlier)
        except (OSError, ValueError) as e:
            sys.exit(f"Not switched: writing account.env or LOCAL.md failed ({e}). Stopped (rows set to stopped): "
                     f"{', '.join(stopped) or 'none'}. account.env is unchanged; the account is still {old}.")
    finally:
        for lk in sw_locks:
            try:
                lk.close()
            except OSError:
                pass
    with board_commit_lock(board):
        subprocess.run(git + ["add", "LOCAL.md", ACCOUNT_FILE], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        res = subprocess.run(git + ["commit", "-q", "-m", f"Account: {old} -> {new}", "LOCAL.md", ACCOUNT_FILE],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    if res.returncode:
        sys.exit(f"account.env and LOCAL.md now name {new}, but their commit failed: {res.stdout.strip()}. Commit them "
                 "by hand; " + (f"stopped: {', '.join(stopped)}." if stopped else "nothing was stopped."))
    q = shlex.quote
    print(f"Switched: account.env names {new}; every launch and printed command uses it from now on.")
    if agy.is_agy_session() or address_is_agy(board):
        print("The orchestrator is an agy session, so it does not need to restart for a Claude account switch.")
        print("Left to do by hand:")
        print("  1. In any terminal pane running `claude agents`: Ctrl-C, then `orc agents`.")
    else:
        print("Left to do by hand (this command cannot restart the session it may run in):")
        print("  1. Stop the orchestrator: /exit in it.")
        print(f"  2. From a plain terminal on this node: orc start   (without orc: cd {q(orch)} && "
              f"CLAUDE_CONFIG_DIR={q(new)} claude -n orchestrator --remote-control orchestrator "
              + "".join(f"{flag} {q(local_value(board, label))} " for label, flag in ORCHESTRATOR_FLAGS
                        if local_value(board, label))
              + ("--strict-mcp-config " if strict_mcp_on(board) else "")
              + "/orchestrator). A fresh session: the board holds the state.")
        print("  3. In it: `board.py here` (its socket changes), then `board.py alive`.")
        print("  4. In any terminal pane running `claude agents`: Ctrl-C, then `orc agents`.")
    if shared:
        print("Workers wake under the new account with the lines `board.py resume` prints (each "
              "re-writes its cache once, and comes back without Remote Control: the line says how to "
              f"turn it on). Their old entries stay listed under {old} until `board.py retire`.")
    else:
        print(f"Workers cannot be resumed under the new account: {new}/projects is not {old}/projects, "
              "so their transcripts are not there. Start a fresh session per row from its handoff "
              f"(`board.py launch NAME --brief FILE --in <worktree>`). Their old entries stay listed "
              f"under {old} until `board.py retire`.")


ORCHESTRATOR_FLAGS = (("Orchestrator model", "--model"), ("Orchestrator effort", "--effort"),
                      ("Permission mode", "--permission-mode"))


def node_problem(board):
    """Why this host is not LOCAL.md's node, or None."""
    node, here = local_value(board, "Node"), socket.gethostname().split(".")[0]
    if node and node != here:
        return (f"LOCAL.md's node is {node}, this is {here}: sessions are seen and started only "
                f"there (ssh {node})")
    return None


def address_pid(board):
    """The pid of the live orchestrator process ADDRESS names (Claude socket or agy pid), else None."""
    info = parse_address(board)
    if not info["pid_stamp"]:
        return None
    pid, start = info["pid_stamp"]
    if info["vendor"] == "agy":
        return pid if agy.proc_alive(pid, start) else None
    proc = pathlib.Path(os.environ.get("BOARD_PROC", "/proc"))
    sock_path = info["line1"][4:] if (info.get("line1") or "").startswith("uds:") else ""
    sock_ok = (not sock_path) or os.path.exists(sock_path)
    return pid if sock_ok and (proc / str(pid)).exists() else None


def exec_claude(args, folder, cwd=None, extra_env=None, strip_env=()):
    """Print the line, then replace this process with `claude ARGS` under FOLDER (in CWD)."""
    print(("cd " + shlex.quote(cwd) + " && " if cwd else "") + claude_line(folder) + " "
          + " ".join(shlex.quote(a) for a in args), flush=True)
    if cwd:
        os.chdir(cwd)
    cmd = claude_cmd() + list(args)
    os.execvpe(cmd[0], cmd, claude_env(folder, extra_env=extra_env, strip_env=strip_env) or dict(os.environ))


START_USAGE = ("start [--agent claude|agy] [--mode accept-edits|auto] [--model M] [--effort E] "
               "[--restarted] [--dry-run]: permission mode comes from LOCAL.md")


def agy_cmd():
    return os.environ.get("BOARD_AGY", "agy").split()


def start(board, args):
    """`start`: the orchestrator, in LOCAL.md's 'Orchestrator folder' (else the default repo's
    checkout), named and with /orchestrator as its
    first prompt. Defaults to Claude (or LOCAL.md `- Orchestrator vendor:`); `--agent agy` starts
    an agy orchestrator with fail-closed permissions (`--mode accept-edits` by default), statusLine
    tracking its context, `--add-dir` for state and handoffs, read_file rules for the kit, agy
    state and optional memory index, a write deny on agy state and a write ask on the memory
    folder; it writes the kit, .git folders and account.env as a Claude seat does."""
    opts, rest = {}, list(args)
    while rest:
        a = rest.pop(0)
        if a in ("--dry-run", "--restarted"):
            opts[a] = True
        elif a in ("--agent", "--mode", "--model", "--effort") and rest:
            opts[a] = rest.pop(0)
        else:
            sys.exit(START_USAGE)
    vendor = (opts.get("--agent") or local_value(board, agy.ORCHESTRATOR_VENDOR_KEY) or "claude").strip().lower()
    if vendor not in ("claude", "agy"):
        sys.exit(f"Not started: --agent / '{agy.ORCHESTRATOR_VENDOR_KEY}' must be claude or agy, not {vendor!r}.")
    if vendor == "claude" and "--mode" in opts:
        sys.exit("Not started: --mode applies only to `--agent agy`.")
    problems = []
    if os.environ.get("CLAUDE_CODE_SESSION_ID"):
        problems.append("this shell is inside a Claude session: start the orchestrator from a plain "
                        "terminal")
    if agy.is_agy_session():
        problems.append("this shell is inside an agy session: start the orchestrator from a plain "
                        "terminal")
    restarted = "--restarted" in opts
    if node_problem(board) and not restarted:
        problems.append(node_problem(board) + "; after a move to this machine, add --restarted")
    pid = None if restarted else address_pid(board)
    if pid:
        live_vendor = parse_address(board)["vendor"] or "orchestrator"
        label_v = f"{live_vendor} orchestrator's" if live_vendor in ("claude", "agy") else "orchestrator's"
        problems.append(f"the {label_v} process (pid {pid}, ADDRESS) is still alive: /exit it "
                        "first, so there is only one; after a reboot, when no orchestrator runs, "
                        "add --restarted")
    folder = orchestrator_folder(board)  # the start folder; the default repo's checkout unless named
    if not folder or not os.path.isdir(folder):
        what = ("'Orchestrator folder'" if local_value(board, "Orchestrator folder")
                else "checkout (the Repos table's first row, or 'Main checkout')" if repos_table(board)
                else "'Main checkout'")
        problems.append(f"LOCAL.md's {what} is {folder or 'missing'}: no folder")
    if problems:
        sys.exit("Not started:\n  " + "\n  ".join(problems))
    if vendor == "claude":
        flags = ["-n", "orchestrator", "--remote-control", "orchestrator"]
        for label, flag in ORCHESTRATOR_FLAGS:
            val = opts.get(flag) or local_value(board, label)
            if val:
                flags += [flag, val]
        if strict_mcp_on(board):
            flags.append("--strict-mcp-config")
        argv = flags + ["/orchestrator"]
        if "--dry-run" in opts:
            print(("cd " + shlex.quote(folder) + " && ") + claude_line() + " "
                  + " ".join(shlex.quote(a) for a in argv))
            print("Dry run: nothing started.")
            return
        # Export BOARD_REVIEW_STATE only (strip BOARD_REVIEW_ROW) for a Claude orchestrator so any
        # manual `claude --bg` or printed `board.py resume` line run from it inherits the state folder
        # without seeding the Claude daemon with BOARD_REVIEW_ROW=orchestrator. `bin/review`
        # resolves `orchestrator` when run in the state, orchestrator or main-checkout folder.
        exec_claude(argv, None, cwd=folder,
                    extra_env={herdr_workers.REVIEW_STATE_ENV: os.path.realpath(str(board.parent.resolve()))},
                    strip_env=(herdr_workers.REVIEW_ROW_ENV,))
        return

    mode = (opts.get("--mode") or local_value(board, agy.ORCHESTRATOR_AGY_MODE_KEY)
            or agy.DEFAULT_ORCHESTRATOR_MODE).strip().lower()
    if mode not in agy.ORCHESTRATOR_MODES:
        sys.exit(f"Not started: --mode / '{agy.ORCHESTRATOR_AGY_MODE_KEY}' must be one of "
                 f"{', '.join(agy.ORCHESTRATOR_MODES)}, not {mode!r}.")
    cli_model = opts.get("--model")
    local_agy_model = raw_local_value(board, agy.ORCHESTRATOR_AGY_MODEL_KEY)
    if local_agy_model and local_agy_model.strip().strip("`").strip().lower() in UNSET:
        local_agy_model = None
    raw_model = (cli_model if cli_model is not None else local_agy_model
                 or agy.DEFAULT_ORCHESTRATOR_MODEL).strip()
    mwords = vendors.words_of(raw_model)
    inline_effort = None
    if len(mwords) >= 2 and mwords[-1].lower() in vendors.EFFORTS:
        inline_effort = mwords[-1].lower()
        rest_m = mwords[:-1]
        if rest_m and vendors.is_separator(rest_m[-1]):
            rest_m.pop()
        model = " ".join(rest_m)
    else:
        model = " ".join(mwords)
    if not model:
        sys.exit(f"Not started: --model / '{agy.ORCHESTRATOR_AGY_MODEL_KEY}' names no model.")
    cli_effort = opts.get("--effort")
    local_effort = local_value(board, agy.ORCHESTRATOR_AGY_EFFORT_KEY)
    if cli_effort:
        if cli_model and inline_effort and cli_effort.strip().lower() != inline_effort:
            sys.exit(f"Not started: --model names effort {inline_effort} but --effort is {cli_effort}: "
                     "give one, or the same in both.")
        effort = cli_effort.strip().lower()
    elif inline_effort:
        if not cli_model and local_effort and local_effort.strip().lower() != inline_effort:
            sys.exit(f"Not started: '{agy.ORCHESTRATOR_AGY_MODEL_KEY}' names effort {inline_effort} but "
                     f"'{agy.ORCHESTRATOR_AGY_EFFORT_KEY}' is {local_effort}: give one, or the same in both.")
        effort = inline_effort
    else:
        effort = (local_effort or agy.DEFAULT_ORCHESTRATOR_EFFORT).strip().lower()
    if effort not in vendors.EFFORTS:
        sys.exit(f"Not started: --effort / '{agy.ORCHESTRATOR_AGY_EFFORT_KEY}' must be one of "
                 f"{', '.join(sorted(vendors.EFFORTS))}, not {effort!r}.")
    raw_allow_stop = local_value(board, agy.ORCHESTRATOR_AGY_ALLOW_STOP_KEY, keep_unset=True)
    if raw_allow_stop is not None and raw_allow_stop.strip().lower() not in ("none", "-"):
        norm_stop = raw_allow_stop.strip().lower()
        if norm_stop not in ("on", "off"):
            sys.exit(f"Not started: '{agy.ORCHESTRATOR_AGY_ALLOW_STOP_KEY}' must be on or off, not {raw_allow_stop!r}.")
        allow_stop = norm_stop == "on"
    else:
        allow_stop = agy.DEFAULT_ORCHESTRATOR_ALLOW_STOP
    rc = agy_remote_on(board)
    orch_proj_raw = local_value(board, agy.ORCHESTRATOR_AGY_PROJECT_KEY)
    worker_proj_raw = local_value(board, agy.PROJECT_KEY)
    if orch_proj_raw is None and worker_proj_raw is not None:
        sys.exit(f"Not started: LOCAL.md sets '{agy.PROJECT_KEY}' for workers but no "
                 f"'{agy.ORCHESTRATOR_AGY_PROJECT_KEY}': give the orchestrator its own agy project, "
                 "apart from the workers'.")
    project_id, _ = agy_project(board, agy.ORCHESTRATOR_AGY_PROJECT_KEY, action="Not started")
    if project_id and worker_proj_raw is not None:
        worker_proj_id, _ = agy_project(board, agy.PROJECT_KEY, action="Not started")
        if worker_proj_id and project_id == worker_proj_id:
            sys.exit(f"Not started: '{agy.ORCHESTRATOR_AGY_PROJECT_KEY}' and '{agy.PROJECT_KEY}' "
                     f"resolve to the same project ({project_id}): give the orchestrator its own "
                     "agy project, apart from the workers'.")
    review_project_id, _ = agy_project(board, agy.REVIEW_PROJECT_KEY, for_review=True, action="Not started")

    mem_raw = local_value(board, agy.ORCHESTRATOR_MEMORY_KEY)
    mem_dirs = []
    if mem_raw:
        mem_path = os.path.expanduser(mem_raw.strip())
        if not os.path.isfile(mem_path):
            sys.exit(f"Not started: LOCAL.md's '{agy.ORCHESTRATOR_MEMORY_KEY}' is {mem_path}: no file")
        for d in (os.path.dirname(os.path.abspath(mem_path)), os.path.dirname(os.path.realpath(mem_path))):
            if d and d not in mem_dirs:
                mem_dirs.append(d)

    folder_real = os.path.realpath(folder)
    state_real = os.path.realpath(str(board.parent.resolve()))
    handoffs = local_value(board, "Handoffs folder")
    # Pass only state and handoffs in --add-dir (writable under accept-edits); kit, agy state, and
    # memory index stay out of --add-dir and get read_file allow (agy state also a write deny, the
    # memory folder a write ask).
    add_dirs = []
    for d in (state_real, handoffs):
        if not d:
            continue
        r = os.path.realpath(d)
        if r != folder_real and r not in add_dirs:
            add_dirs.append(r)

    kit_raw = local_value(board, "Kit")
    state_raw = local_value(board, "State folder")
    extra_kits = [os.path.expanduser(kit_raw)] if kit_raw else []
    extra_states = [os.path.abspath(str(board.parent))]
    if state_raw:
        extra_states.append(os.path.expanduser(state_raw))
    # The agy seat writes what a Claude seat writes: no write deny on a .git folder, the kit or
    # account.env. Only agy's own state folder stays closed.
    settings_obj = agy.orchestrator_settings(
        folder_real, _KIT, state_real, mode=mode, allow_stop=allow_stop,
        extra_kits=extra_kits, extra_states=extra_states,
        deny_write_dirs=[str(agy.state_dir())], ask_write_dirs=mem_dirs,
    )
    argv = agy.orchestrator_args(
        model, effort, settings_obj, add_dirs, mode=mode, remote_control=rc,
        remote_control_name=agy.ORCHESTRATOR if rc else None, project=project_id,
        prompt="/orchestrator",
    )
    cmd = agy_cmd() + argv
    env_prefix = [agy.COMPACT]
    if review_project_id:
        env_prefix.append(f"{agy.REVIEW_PROJECT_ENV}={shlex.quote(review_project_id)}")
    env_prefix.append(f"{herdr_workers.REVIEW_STATE_ENV}={shlex.quote(state_real)}")
    env_prefix.append(f"{herdr_workers.REVIEW_ROW_ENV}={shlex.quote(agy.ORCHESTRATOR)}")
    line = (f"cd {shlex.quote(folder_real)} && {' '.join(env_prefix)} "
            + " ".join(shlex.quote(a) for a in cmd))
    if "--dry-run" in opts:
        print(line)
        print("Dry run: nothing started.")
        return
    agy.forget_status(agy.ORCHESTRATOR)
    rec = {
        "name": agy.ORCHESTRATOR,
        "vendor": "agy",
        "started_at": time.time(),
        "mode": mode,
        "model": model,
        "effort": effort,
        "checkout": folder_real,  # the start folder (the name predates the Orchestrator folder line)
        "board": str(board.resolve()),
    }
    try:
        agy.write_json(agy.record_path(agy.ORCHESTRATOR), rec)
    except OSError as e:
        sys.exit(f"Not started: could not write {agy.record_path(agy.ORCHESTRATOR)} ({e}).")
    env = dict(os.environ)
    env["AGY_CLI_AUTO_COMPACT_OVERRIDE"] = "95%"
    if review_project_id:
        env[agy.REVIEW_PROJECT_ENV] = review_project_id
    else:
        env.pop(agy.REVIEW_PROJECT_ENV, None)
    env[herdr_workers.REVIEW_STATE_ENV] = state_real
    env[herdr_workers.REVIEW_ROW_ENV] = agy.ORCHESTRATOR
    print(line, flush=True)
    os.chdir(folder_real)
    os.execvpe(cmd[0], cmd, env)


TARGETED = ("attach", "stop", "logs", "respawn", "rm")


def live_entries(entries, running=None):
    """The entries of ENTRIES that stand for a live session. A session whose process runs: only
    its entry under the account the process runs under (after a switch the old account still
    lists it, stopped), or, when that account cannot be read, its entries that are not settled,
    else all of them (`done` is also said of a live session whose turn ended). A session with
    no process: its entries that are not settled."""
    running = live_sessions() if running is None else running
    out = []
    for e in entries:
        sid = e.get("sessionId")
        if sid in running:
            acct = process_account(running[sid])
            same = [x for x in entries if x.get("sessionId") == sid]
            if acct:
                mine = [x for x in same if same_folder(x.get("_account") or default_folder(), acct)]
            else:
                mine = [x for x in same if x.get("state") not in SETTLED] or same
            if e in mine[:1]:
                out.append(e)
        elif e.get("state") not in SETTLED:
            out.append(e)
    return out


def run_claude(board, args):
    """`claude ARGS`: claude under account.env's account. For a TARGETED command, under the account
    that lists its session live (a state not settled, or its process alive); a settled entry is
    refused (an attach would wake it outside
    `board.py resume`), except for logs and rm."""
    if node_problem(board):
        sys.exit("Not run: " + node_problem(board))
    folder = None
    if args[:1] and args[0] in TARGETED and len(args) > 1:
        entries = listings(empty_ok=True)
        if entries is None:
            sys.exit("`claude agents --all --json` failed under an account account.env names: the session "
                     "cannot be matched; run the claude command with CLAUDE_CONFIG_DIR by hand")
        want = args[1]
        hits = [e for e in entries if want in (e.get("id"), e.get("sessionId"), e.get("name"))]
        live = live_entries(hits)
        if args[0] in ("logs", "rm"):
            live = live or hits
        if not live:
            where = "; ".join(f"{e.get('state')} under {e.get('_account') or 'this shell'}" for e in hits)
            sys.exit(f"Not run: no account lists {want} as live" + (f" ({where})" if where else "")
                     + (". A stopped session is woken with the line `board.py resume` prints"
                        if hits and args[0] in ("attach", "respawn") else ""))
        if len({e.get("id") for e in live}) > 1 and want not in {e.get("id") for e in live} | {
                e.get("sessionId") for e in live}:
            sys.exit(f"Not run: more than one live session is named {want}: "
                     + ", ".join(f"{e.get('id')} ({e.get('state')})" for e in live) + "; give the id")
        if len({e.get("_account") for e in live}) > 1:
            sys.exit(f"Not run: {want} is listed live under more than one account: "
                     + ", ".join(str(e.get("_account")) for e in live))
        folder = live[0].get("_account")
        args = [args[0], live[0].get("id") or args[1]] + list(args[2:])  # stop and rm take an id
    exec_claude(args, folder)


CACHES = {"__pycache__", ".ruff_cache", ".pytest_cache"}


def git_lines(cwd, *args):
    res = _run_utf8(["git", "-C", agy._fs_path(cwd), *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if res.returncode:
        sys.exit(f"git {' '.join(args)} in {cwd} failed: {res.stderr.strip()}")
    return [l for l in res.stdout.splitlines() if l.strip()]


def leftover_files(wt):
    """(to move, caches) in worktree WT: every untracked path and every ignored path that is
    not a cache; folders git lists whole as one path ending in '/', and a path inside a listed
    folder is left out (it moves with the folder)."""
    untracked = git_lines(wt, "ls-files", "--others", "--exclude-standard", "--directory")
    ignored = git_lines(wt, "ls-files", "--others", "--ignored", "--exclude-standard", "--directory")
    caches = [p for p in ignored if CACHES & set(p.rstrip("/").split("/"))]
    # A path inside a folder already listed moves with that folder: list it once, at the top.
    paths = sorted(set(untracked + ignored))
    under = lambda p: any(q != p and q.endswith("/") and p.startswith(q) for q in paths)
    return [p for p in paths if p not in caches and not under(p)], [p for p in caches if not under(p)]


def linked_worktrees(checkout):
    """{real path: lock line or ""} for each worktree of the checkout's repo but the main one."""
    checkout_fs = agy._fs_path(checkout)
    out, path = {}, None
    for line in git_lines(checkout_fs, "worktree", "list", "--porcelain"):
        if line.startswith("worktree "):
            path = os.path.realpath(agy._fs_path(line[len("worktree "):]))
            out[path] = ""
        elif line.startswith("locked") and path:
            reason = line[len("locked"):].strip()
            out[path] = f"locked ({reason})" if reason else "locked"
    out.pop(os.path.realpath(checkout_fs), None)
    return out


def session_entries(row, wt, checkout, others, logged="", also=(), other_sids=()):
    """(taken, passed over): the `claude agents --all --json` entries of a row, and the entries
    named like its siblings that are not taken. Taken: its session id (and any verified Claude hook
    metadata session_id explicitly naming this row and not owned by another active row), every entry
    whose folder is in its worktree or folder, every entry named after it (NAME, NAME-2, ...) that
    is not another row's name (OTHERS), every entry whose short id is in ALSO, and, for a row named
    after a numbered session (BASE-2, BASE of three parts or more), each BASE or BASE-N entry
    whose short id a line of its log (LOGGED) that records a start holds. A name, or an id on
    any other line, is not enough: logs name other items' sessions too. Also returns the ids in
    ALSO that match no entry."""
    listed = listings()
    if listed is None:
        sys.exit("`claude agents --all --json` failed, so the session entries are not known.")
    name, row_sid = key(row["session"]), full_id(row)
    verified_meta_sid = _claude_meta_sid(name, require_row=True)
    if verified_meta_sid and verified_meta_sid in other_sids:
        verified_meta_sid = None
    named = re.compile(rf"{re.escape(name)}(-\d+)?$")
    # A trailing number can be a session number (merge-queue-2, then merge-queue-3) or the
    # issue or topic (orc-42, review-15): a base of one part (orc) has no siblings, and a
    # sibling of a longer base counts only by its short id in the row's log.
    base = re.sub(r"-\d+$", "", name)
    sibling = re.compile(rf"{re.escape(base)}(-\d+)?$") if base != name and base.count("-") >= 1 \
        and base not in others else None
    # Only explicit anchored lifecycle start lines count ("- YYYY-MM-DD HH:MM Launched <name>, session <id>"
    # or "- YYYY-MM-DD HH:MM <name> (<short_id>) started [by hand]"), matching ONLY the captured
    # session ID (and for hand-logged started lines, also matching the captured session name) so
    # free-form notes quoting other sessions never authorize `claude rm`.
    launch_re = re.compile(
        r"^\s*-\s*(?:\d{4}-\d\d-\d\d\s+\d\d:\d\d\s+)?Launched\s+([A-Za-z0-9][A-Za-z0-9._-]*)"
        r"(?:,\s+session\s+|\s+\(Claude session\s+)([0-9a-f]{8})(?:-[0-9a-f-]+)?\b"
    )
    hand_start_re = re.compile(
        r"^\s*-\s*(?:\d{4}-\d\d-\d\d\s+\d\d:\d\d\s+)?([A-Za-z0-9][A-Za-z0-9._-]*)"
        r"\s+\(([0-9a-f]{8})\)\s+started(?:\s+by\s+hand)?(?:\s*[,.;:]|\s*$)"
    )
    logged_launches = set()
    logged_hand_starts = set()
    for l in logged.split("\n"):
        ml = launch_re.search(l)
        if ml:
            logged_launches.add((ml.group(1), ml.group(2)))
            continue
        mh = hand_start_re.search(l)
        if mh:
            logged_hand_starts.add((mh.group(1), mh.group(2)))
    def in_log(a):
        aid = a.get("id")
        aname = a.get("name") or ""
        if not aid or a.get("sessionId") in other_sids:
            return False
        if any(sid8 == aid for _, sid8 in logged_launches):
            return True
        return (aname, aid) in logged_hand_starts
    wt_in_scope = _is_distinct_wt(wt, checkout) and not _wt_contains_checkout(wt, checkout)
    wt_real = os.path.realpath(agy._fs_path(wt)) if wt_in_scope else ""
    wt_prefix = wt_real.rstrip("/") + "/" if wt_real else ""
    def in_wt(cwd):
        if not wt_in_scope or not cwd:
            return False
        c_real = os.path.realpath(agy._fs_path(cwd))
        return c_real == wt_real or c_real.startswith(wt_prefix)
    own = lambda a: (a.get("name") or "") not in others and a.get("sessionId") not in other_sids and bool(named.fullmatch(a.get("name") or ""))
    like = lambda a: (a.get("name") or "") not in others and a.get("sessionId") not in other_sids and bool(sibling and sibling.fullmatch(a.get("name") or ""))
    by_verified_meta = lambda a: (
        bool(verified_meta_sid) and a.get("sessionId") == verified_meta_sid and (a.get("name") or "") not in others
    )
    taken = [a for a in listed if (row_sid and a.get("sessionId") == row_sid) or by_verified_meta(a)
             or (in_wt(a.get("cwd")) and a.get("sessionId") not in other_sids) or own(a) or a.get("id") in also or (like(a) and in_log(a))]
    ids = {a.get("id") for a in listed}
    return taken, [a for a in listed if a not in taken and like(a)], [i for i in also if i not in ids]


def herdr_worktrees(checkout, strict=False):
    """The `herdr worktree list` list of dicts for CHECKOUT, or []. Asked only inside Herdr
    (HERDR_ENV=1). When STRICT is False (default), a failed or odd answer counts as [];
    when STRICT is True, raises ValueError on Herdr failure or malformed output."""
    if os.environ.get("HERDR_ENV") != "1":
        return []
    try:
        res = agy.result(["worktree", "list", "--cwd", checkout], timeout=30)
        wts = res.get("worktrees")
        if not isinstance(wts, list):
            raise ValueError("`herdr worktree list` answered without a `worktrees` list")
        return [w for w in wts if isinstance(w, dict)]
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired) as e:
        if strict:
            raise ValueError(str(e) or type(e).__name__)
        return []


def herdr_workspace_entry(checkout, wt, strict=False):
    """The `herdr worktree list` dict for worktree WT, or None."""
    target = os.path.realpath(agy._fs_path(wt))
    for w in herdr_worktrees(agy._fs_path(checkout), strict=strict):
        wpath = w.get("path") or ""
        if wpath and os.path.realpath(agy._fs_path(wpath)) == target:
            return w
    return None


def herdr_workspace(checkout, wt):
    """The id of the Herdr workspace open on worktree WT, or None."""
    w = herdr_workspace_entry(checkout, wt)
    return w.get("open_workspace_id") if isinstance(w, dict) else None


ENTRY_START = re.compile(r"\s*-\s")
ENTRY_KEY = re.compile(r"\s*(?:-\s+)?(file|issue):\s*(.*?)\s*$")


def report_entries(path):
    """[(file, issue)] of each entry in a report list (a YAML list of entries with `file:` and
    `issue:` keys, read line by line: no YAML library is needed)."""
    out = []
    for line in pathlib.Path(path).read_text(encoding="utf-8").splitlines():
        if ENTRY_START.match(line):
            out.append({})
        m = ENTRY_KEY.match(line)
        if m and out:
            quoted = re.match(r"(['\"])(.*?)\1", m.group(2))  # a quoted value ends at its quote
            out[-1][m.group(1)] = quoted.group(2) if quoted else re.sub(r"\s+#.*$", "", m.group(2)).strip()
    return [(e["file"], e.get("issue")) for e in out if e.get("file")]


def reports_inside(board, checkout, wt):
    """Refusal lines when LOCAL.md's report list names a file inside worktree WT; [] when it
    names none, or LOCAL.md names no list. A relative entry is read against the checkout, the
    list's folder and the folder above it; paths compare by their real paths, so an entry
    written through a link to the checkout is found too."""
    listed = local_value(board, "Report list")
    if not listed:
        return []
    listed_fs = agy._fs_path(listed)
    if not os.path.isfile(listed_fs):
        return [f"LOCAL.md names the report list {listed}, which is not a file: fix the line"]
    checkout_fs = agy._fs_path(checkout)
    base = os.path.dirname(os.path.realpath(listed_fs))
    root = os.path.realpath(agy._fs_path(wt))
    found = []
    for file, issue in report_entries(listed_fs):
        file_fs = agy._fs_path(file)
        tries = ([file_fs] if os.path.isabs(file_fs)
                 else [os.path.join(d, file_fs) for d in (checkout_fs, base, os.path.dirname(base))])
        if any(os.path.realpath(t) == root or os.path.realpath(t).startswith(root + "/") for t in tries):
            found.append(file + (f" (issue {issue})" if issue else ""))
    if not found:
        return []
    return [f"the report list {listed} names {len(found)} file(s) inside {wt}: " + "; ".join(found)
            + ". Copy each report out of the worktree and point its entry at the copy first"]


RETIRE_USAGE = ("retire SESSION --to DIR [--outcome TEXT] [--also SHORT_ID ...] [--owner-agreed] "
                "[--close-workspace] [--dry-run]")


def retire(board, lines, git, args):
    """Close out a row whose work is finished: move the worktree's untracked and non-cache
    ignored files to DIR, `claude rm` its session entries, remove the worktree without force,
    archive its handoff, move the row to DONE.md. Refuses on unpushed commits, tracked changes,
    a session still running, an open Herdr workspace (unless --close-workspace is passed and all
    panes of that linked-worktree workspace run only their shell), or a report list entry naming a
    file inside the worktree. Deletes nothing itself; --dry-run prints the plan."""
    if not args or args[0].startswith("-"):
        sys.exit(RETIRE_USAGE)
    session, rest, opts = args[0], args[1:], {}
    while rest:
        a = rest.pop(0)
        if a in ("--dry-run", "--close-workspace", "--owner-agreed"):
            opts[a] = True
        elif a == "--also" and rest:
            opts.setdefault(a, []).append(rest.pop(0))
        elif a in ("--to", "--outcome") and rest:
            opts[a] = rest.pop(0)
        else:
            sys.exit(RETIRE_USAGE)
    if "--to" not in opts:
        sys.exit(RETIRE_USAGE)
    dest = pathlib.Path(opts["--to"]).resolve()
    lo, hi = section(lines, "Active")
    i = find(lines, lo, hi, session)
    if i is None:
        sys.exit(f"No Active row for {session}.")
    row = active_rows(lines)[i - lo]
    session = key(row["session"])
    checkout = row_checkout(board, row, strict=True) or ""
    if not checkout and _has_relative_worktree(row):
        sys.exit(NO_CHECKOUT)
    checkout_fs = agy._fs_path(checkout)
    wt = agy._fs_path(worktree_path(checkout, row))
    # Only a linked worktree of the row's repo checkout is moved out of and removed; a job folder,
    # another repo's worktree or the checkout itself keeps its files.
    linked = linked_worktrees(checkout_fs) if checkout_fs else {}
    distinct_wt = _is_distinct_wt(wt, checkout_fs)
    has_wt = distinct_wt and os.path.realpath(wt) in linked
    not_wt = distinct_wt and os.path.isdir(wt) and not has_wt
    others = {key(r["session"]) for r in active_rows(lines)} - {session}
    other_sids = {full_id(r) for r in active_rows(lines) if key(r["session"]) != session} - {None}
    logged = log_path(board, session).read_text(encoding="utf-8") if log_path(board, session).exists() else ""
    row_vendor = vendors.vendor_of(row)
    is_h, real_vendor, herdr_wname, h_rec, h_prob = real_herdr_info(row, board=board)
    _, real_vendor_c, _, how, herdr_why = real_herdr_check(row, board=board)
    if real_vendor_c:
        real_vendor = real_vendor_c
    check_claude = _row_has_claude_evidence(row, is_h, h_rec, wt, checkout_fs, how=how)
    entries, passed, unknown = (
        session_entries(row, wt, checkout_fs, others, logged, opts.get("--also", []), other_sids=other_sids)
        if check_claude else ([], [], list(opts.get("--also", [])))
    )
    handoff = placed_handoff(row["handoff"])
    handoffs = pathlib.Path(agy._fs_path(local_value(board, "Handoffs folder") or "/nonexistent"))
    handoff = handoff if handoff and (handoffs / "active" / handoff).exists() else None

    v_refusal = None if is_h else vendors.refusal(row.get("model", ""))
    refuse = []
    if v_refusal:
        refuse.append(f"model cell cannot be verified ({v_refusal})")
    live_map = live_sessions()
    live = set(live_map)
    running = sorted({f"{a['id']} ({a.get('name')})" for a in entries
                      if a.get("state") not in SETTLED or a.get("sessionId") in live})
    if running:
        refuse.append(f"session(s) {', '.join(running)} still running: stop them first")
    for sid_cand in _row_claude_sids(row):
        if sid_cand in live_map and not any(a.get("sessionId") == sid_cand for a in entries):
            refuse.append(f"live Claude process (pid {live_map[sid_cand]}) still holds session {sid_cand[:8]}: stop it first")
    # Conservative liveness check for unverified hook metadata (`row` omitted/null): never authorizes
    # `claude rm`, but still refuses retire if the recorded session is listed as non-settled.
    unverified_msid = _claude_meta_sid(session, require_row=False)
    if (check_claude and unverified_msid and unverified_msid != _claude_meta_sid(session, require_row=True)
            and unverified_msid not in other_sids
            and not any(a.get("sessionId") == unverified_msid for a in entries)):
        for a in listings(empty_ok=True) or []:
            if a.get("sessionId") == unverified_msid and a.get("state") not in SETTLED:
                refuse.append(f"session {unverified_msid[:8]} ({a.get('name')}, from hook metadata) still running: stop it first")
                break
    sock_dir, sock_pid = _socket_owner_in_wt(wt, checkout_fs)
    if sock_pid is not None:
        where = (f"{sock_dir} (under {wt})"
                 if os.path.realpath(agy._fs_path(sock_dir)) != os.path.realpath(wt) else wt)
        refuse.append(f"live Claude process (pid {sock_pid}) still runs in {where}: stop it first")
    # Independent of `claude rm` ownership (`other_sids`), never remove a worktree while ANY
    # non-settled Claude session (including one belonging to another Active row) is listed inside it.
    if check_claude and has_wt and _is_distinct_wt(wt, checkout_fs) and not _wt_contains_checkout(wt, checkout_fs):
        wt_real_chk = os.path.realpath(wt)
        wt_pfx_chk = wt_real_chk.rstrip("/") + "/"
        taken_ids = {a.get("sessionId") for a in entries if a.get("sessionId")}
        for a in listings(empty_ok=True) or []:
            asid = a.get("sessionId")
            if asid in taken_ids:
                continue
            if a.get("state") in SETTLED and asid not in live:
                continue
            acwd = a.get("cwd") or ""
            if not acwd:
                continue
            creal = os.path.realpath(agy._fs_path(acwd))
            if creal == wt_real_chk or creal.startswith(wt_pfx_chk):
                refuse.append(f"session {a.get('id') or (asid or '?')[:8]} ({a.get('name')}, "
                              f"{a.get('state', '?')}) is still running in {acwd}: stop it first")
    if how == "herdr":
        can_stop = bool(h_rec) and not h_prob and agy.number(h_rec.get("started_at")) is not None
        refuse.append(f"{real_vendor} worker {herdr_wname} is live in Herdr: "
                      f"{_herdr_live_stop_hint(row_vendor, real_vendor, can_stop=can_stop)}")
    elif how == "unknown":
        refuse.append(f"{real_vendor} worker {herdr_wname} is not known to be stopped: {herdr_why}")
    close_ws = None
    if has_wt:
        tracked = git_lines(wt, "status", "--porcelain", "--untracked-files=no")
        if tracked:
            refuse.append(f"{len(tracked)} tracked file(s) changed in {wt}: " + "; ".join(tracked[:5]))
        # After a squash merge whose branch was deleted, the branch's commits are on no remote; the
        # branch itself stays, so --owner-agreed (the owner's word, CHARTER.md) lets retire go on.
        unpushed = git_lines(wt, "log", "--oneline", "HEAD", "--not", "--remotes")
        if unpushed and "--owner-agreed" not in opts:
            refuse.append(f"{len(unpushed)} commit(s) on no remote in {wt}: " + "; ".join(unpushed[:5])
                          + ". Removing them needs the owner's word")
        refuse += reports_inside(board, checkout_fs, wt)
        try:
            wts = herdr_worktrees(checkout_fs, strict=("--close-workspace" in opts))
        except ValueError as e:
            refuse.append(f"Herdr worktrees could not be read ({e}): refusing --close-workspace")
            wts = []
        wt_real, chk_real = os.path.realpath(wt), os.path.realpath(checkout_fs)
        ws_entry = next((w for w in wts if os.path.realpath(agy._fs_path(w.get("path") or "")) == wt_real), None)
        main_entry = next((w for w in wts if os.path.realpath(agy._fs_path(w.get("path") or "")) == chk_real), None)
        main_ws = main_entry.get("open_workspace_id") if isinstance(main_entry, dict) else None
        workspace = ws_entry.get("open_workspace_id") if isinstance(ws_entry, dict) else None
        if workspace:  # removing the folder under it leaves a workspace Herdr cannot restore
            if "--close-workspace" not in opts:
                refuse.append(f"Herdr workspace {workspace} is open on {wt}: `herdr workspace close "
                              f"{workspace}` first (not `herdr worktree remove`, which deletes its files)")
            elif not ws_entry.get("is_linked_worktree"):
                refuse.append(f"Herdr workspace {workspace} on {wt} is not a linked worktree: refusing --close-workspace")
            elif not isinstance(workspace, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", workspace):
                refuse.append(f"Herdr workspace id {workspace!r} is not in Herdr's form: refusing --close-workspace")
            elif main_ws and workspace == main_ws:
                refuse.append(f"Herdr workspace {workspace} matches the main checkout workspace: refusing --close-workspace")
            else:
                try:
                    infos = herdr_infos(workspace)
                except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as e:
                    refuse.append(f"Herdr workspace {workspace}'s panes could not be read ({e}): refusing --close-workspace")
                else:
                    busy = [f"{i.get('pane_id')} runs {pane_runs(i)}" for i in infos if not runs_only_shell(i)]
                    if not infos:
                        refuse.append(f"Herdr workspace {workspace} listed no panes: refusing --close-workspace")
                    elif busy:
                        refuse.append(f"Herdr workspace {workspace} has active pane(s) ({'; '.join(busy)}): "
                                      "stop them before --close-workspace")
                    else:
                        close_ws = workspace
    if refuse:
        sys.exit(f"Not retired: {session}: " + "; ".join(refuse) + ".")

    move, caches = leftover_files(wt) if has_wt else ([], [])
    clash = [p for p in move if (dest / p.rstrip("/")).exists()]
    if clash:
        sys.exit(f"Not retired: already in {dest}, so `mv -n` would leave them: {', '.join(clash)}.")
    outcome = agy.normalize_utf8_text(opts.get("--outcome") or f"retired; its files moved to {dest}")
    print(f"Retire {session}:" + ("" if has_wt else f" no worktree to remove: {wt} is not a worktree "
                                  "of the checkout, so its files stay" if not_wt else " no worktree."))
    if close_ws:
        print(f"  herdr workspace close {close_ws} (linked worktree; all panes run only their shell)")
    for p in move:
        print(f"  move {wt}/{p} -> {dest}/{p}")
    for p in caches:
        print(f"  leave {p}: a cache, removed with the worktree")
    for a in entries:
        print(f"  claude rm {a['id']} ({a.get('name')}, {a.get('state')}, in {a.get('cwd')}"
              + (f"; account {a['_account']}" if len(account_folders()) > 1 else "") + ")")
    for i in unknown:
        print(f"  --also {i}: no session entry has that short id; nothing taken for it")
    for a in passed:
        print(f"  not taken: {a['id']} ({a.get('name')}, {a.get('state')}): named like this row's "
              f"sessions, but no line of the row's log records its start with its short id; add --also {a['id']} only if it is one of this row's")
    if has_wt:
        print(f"  git worktree remove {wt} (no --force; its branch is kept)")
        if linked[os.path.realpath(wt)]:
            print(f"  note: {wt} is {linked[os.path.realpath(wt)]} now. If the lock is still there "
                  "after `claude rm`, retire stops before the removal; unlock it and run retire again")
    if is_h:
        rkey = key(row["session"])
        valid_name = (isinstance(herdr_wname, str) and bool(agy.NAME.match(herdr_wname))
                      and not agy.is_reserved_record_name(herdr_wname))
        rec_desc = str(agy.record_path(rkey)) if not agy.is_reserved_record_name(rkey) else ""
        if rec_desc or valid_name:
            if real_vendor == "copilot":
                parts = ([rec_desc] if rec_desc else []) + ([str(copilot.plugin_dir(herdr_wname))] if valid_name else [])
                m_desc = f", its mailbox ({agy.mailbox_dir(herdr_wname)})" if valid_name else ""
                print(f"  remove its copilot launch record and guard plugin ({', '.join(parts)}){m_desc}, "
                      "and any marker file left for it")
            else:
                parts = ([rec_desc] if rec_desc else []) + ([str(agy.status_path(herdr_wname))] if valid_name else [])
                hm_desc = (f", its hooks and mailbox ({agy.hooks_dir(herdr_wname)}, {agy.mailbox_dir(herdr_wname)})"
                           if valid_name else "")
                print(f"  remove its agy launch record and status file ({', '.join(parts)}){hm_desc}, "
                      "and any marker file left for it")
    print(f"  archive handoff {handoff}" if handoff else "  no active handoff to archive")
    print(f"  move the row to DONE.md: {outcome}")
    if "--dry-run" in opts:
        print("Dry run: nothing changed.")
        return
    if board_status_porcelain(board, git, board.name, "DONE.md", "log").strip():
        sys.exit(f"{board}, DONE.md or log/ has uncommitted changes; look at them and commit first.")

    if close_ws:
        code, data, err = agy.herdr(["workspace", "close", close_ws], timeout=60)
        why = agy.failure(code, data, err)
        if why:
            sys.exit(f"Stopped: `herdr workspace close {close_ws}` failed ({why}); nothing moved or removed.")
        try:
            after = herdr_workspace_entry(checkout_fs, wt, strict=True)
        except ValueError as e:
            sys.exit(f"Stopped: could not confirm Herdr workspace {close_ws} closed ({e}); nothing moved or removed.")
        if isinstance(after, dict) and after.get("open_workspace_id"):
            sys.exit(f"Stopped: Herdr workspace {close_ws} is still open on {wt}; nothing moved or removed.")
        print(f"closed Herdr workspace {close_ws}")

    for p in move:
        src, dst = pathlib.Path(wt) / p.rstrip("/"), dest / p.rstrip("/")
        dst.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["mv", "-n", str(src), str(dst)], check=True)
        if src.exists() or not dst.exists():
            sys.exit(f"Stopped: {src} did not move to {dst}. Moved so far is in {dest}; nothing removed.")
    if has_wt and leftover_files(wt)[0]:
        sys.exit(f"Stopped: {wt} still holds files to keep: {', '.join(leftover_files(wt)[0])}. "
                 f"Moved so far is in {dest}; nothing removed.")
    for a in entries:
        res = _run_utf8(claude_cmd() + ["rm", a["id"]], stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, env=claude_env(a.get("_account")))
        print(f"claude rm {a['id']}: {res.stdout.strip() or res.returncode}")
        if res.returncode:
            sys.exit(f"Stopped: `claude rm {a['id']}` refused; the files are in {dest}, the worktree "
                     "and the row are left. Look at the session entry (`claude agents --all`), then run retire again.")
    if has_wt and os.path.isdir(wt):
        lock = linked_worktrees(checkout_fs).get(os.path.realpath(wt))
        if lock:  # often left by a dead session; whose it is, a person says
            sys.exit(f"Stopped: {wt} is {lock}. Entries removed, files in {dest}; the row is left. "
                     f"If the lock is the dead session's: `git -C {checkout} worktree unlock {wt}`, "
                     "then run retire again.")
        res = _run_utf8(["git", "-C", checkout_fs, "worktree", "remove", wt],
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if res.returncode:
            sys.exit(f"Stopped: git worktree remove {wt}: {res.stdout.strip()}. Entries removed, files "
                     f"in {dest}; the row is left.")
        print(f"removed worktree {wt}")
    elif has_wt:
        print(f"worktree {wt} already removed by `claude rm`")
    b = Board(board)
    # A Herdr worker was asked about above, before anything was moved: not again here.
    op_done(b, session, row["issues"] if row["issues"] not in ("", "—") else "none", outcome,
            asked=is_h, from_retire=True)
    if handoff:  # after done's own checks, so a refusal there leaves the handoff active
        index_file = handoffs / "INDEX.md"
        index = index_file.read_text(encoding="utf-8").split("\n")
        archive_handoff(handoffs, index, handoff, f"Done: {outcome}")
        _atomic_write_text(index_file, "\n".join(index))
    b.log(session, f"Retired at {{now}}: moved {len(move)} path(s) to {dest}; removed "
          f"{', '.join(a['id'] for a in entries) or 'no'} session entries"
          + (f"; closed Herdr workspace {close_ws}" if close_ws else "")
          + (f" and the worktree {wt}" if has_wt else "") + (f"; handoff {handoff} archived" if handoff else ""))
    commit(b, git, f"Board: {session} retired")
    if is_h:  # a later row of the same name must not inherit them
        agy_forget(row, vendor=real_vendor, rec=(h_rec if not h_prob else {}))
    if check_claude or not is_h or row_vendor not in HERDR_VENDORS:
        claude_forget(row)
    print(f"Retired {session}: {len(move)} path(s) in {dest}; row in DONE.md.")


def pr_numbers(cell):
    """PR numbers named in a cell: 'PR #12', 'PRs #12 #13', 'PRs #12 and #13'. A number after a
    comma is read as an issue: write 'PR #12, PR #13'."""
    nums = []
    for m in re.finditer(r"\bPRs?\s+((?:#\d+(?:\s*(?:and|&)\s*|\s+)?)+)", cell):
        nums += [n for n in re.findall(r"#(\d+)", m.group(1)) if n not in nums]
    return nums


def owned_prs(cell):
    """PR numbers in a PRs owned cell: every '#N' ('#70 open head abc1234; #71 merged')."""
    nums = []
    for n in re.findall(r"#(\d+)", cell):
        if n not in nums:
            nums.append(n)
    return nums


def pr_segment(cell, num):
    """The part of the cell about PR NUM: from '#NUM' to the next '#' or the end."""
    start = re.search(rf"#{num}\b", cell)
    rest = cell[start.end():] if start else ""
    stop = rest.find("#")
    return (rest[:stop] if stop >= 0 else rest).lower()


def pr_facts(pr):
    """gh's PR JSON as a short summary and the facts sync compares."""
    state = "draft" if pr.get("isDraft") and pr["state"] == "OPEN" else pr["state"].lower()
    head = (pr.get("headRefOid") or "")[:8]
    decision = (pr.get("reviewDecision") or "").lower().replace("_", " ")
    requested = [r.get("login") or r.get("slug") or r.get("name") or "?"
                 for r in pr.get("reviewRequests") or []]
    reviewers = [((r.get("author") or {}).get("login") or "") for r in pr.get("reviews") or []]
    failing, pending = [], 0
    for c in pr.get("statusCheckRollup") or []:
        result = (c.get("conclusion") or c.get("state") or "").upper()
        if result in ("FAILURE", "ERROR", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED"):
            failing.append(c.get("name") or c.get("context") or "?")
        elif result in ("", "PENDING", "EXPECTED") or (c.get("status") or "COMPLETED") != "COMPLETED":
            pending += 1
    checks = ("failing: " + ", ".join(failing)) if failing else (f"{pending} pending" if pending else "pass")
    return dict(state=state, head=head, decision=decision, requested=requested, checks=checks,
                failing=failing, reviewers=[r for r in reviewers if r])


NOT_LOGINS = {"requested", "required", "decision", "pending", "in", "by", "from", "of"}
LOGIN_WORD = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\[bot\])?")
# Words sync and pr print after "review" (the review decision), never a login.
CELL_WORDS = NOT_LOGINS | {"approved", "changes", "none", "review", "failing", "commented", "dismissed"}


def named_reviewers(seg, known=()):
    """Logins the row's text names as reviewers: each 'review <login>', and each bare word that
    is a login in KNOWN (those GitHub requests or that reviewed this PR). Any other word ('behind',
    'main', 'checks') is the row's own prose, not a login."""
    known = {k.lower() for k in known}
    out, prev = [], ""
    for w in re.findall(r"[a-z0-9][a-z0-9\[\]-]*", seg.lower()):
        after_review, prev = prev == "review", w
        if w in out or w in CELL_WORDS or not LOGIN_WORD.fullmatch(w):
            continue
        if after_review or w in known:
            out.append(w)
    return out


def pr_differences(f, seg):
    """What gh says that the row's text about this PR does not."""
    out = []
    if f["state"] not in seg:
        out.append(f"state is {f['state']}; the row does not say {f['state']}")
    if f["state"] in ("merged", "closed"):
        return out
    heads = re.findall(r"head ([0-9a-f]{7,40})", seg)
    if not any(f["head"].startswith(h[:7]) for h in heads):
        out.append(f"head is {f['head']}; the row says {', '.join(heads) or 'none'}")
    if f["decision"] == "approved" and "approv" not in seg:
        out.append("review decision is approved; the row does not say so")
    if f["decision"] == "changes requested" and "change" not in seg:
        out.append("review decision is changes requested; the row does not say so")
    # Reviewers are compared only when the row names any for this PR: three PRs with their
    # reviewers do not fit in one cell, so a row may leave them out (`board.py pr` shows them).
    requested = {r.lower() for r in f["requested"]}
    named = named_reviewers(seg, list(requested) + f.get("reviewers", []))
    if named or any(r in seg for r in requested):
        for r in f["requested"]:
            if r.lower() not in seg:
                out.append(f"review requested from {r}; the row does not name it")
        for r in named:
            if r not in requested:
                out.append(f"the row names reviewer {r}; GitHub no longer requests {r}")
    if f["state"] == "open" and f["decision"] == "review required" and not requested:
        out.append("waits on nobody: a review is required and no reviewer is requested; "
                   "ask the owner before requesting anyone")
    if f["failing"] and "fail" not in seg:
        out.append(f"checks {f['checks']}; the row does not say so")
    return out


def not_hints(stderr):
    """gh's stderr without its hint lines ('hint: ...' and the indented lines after it)."""
    return " ".join(l.strip() for l in stderr.splitlines()
                    if l.strip() and not l.startswith((" ", "\t", "hint:")))


def ref_segment(cell, end):
    """The part of CELL about the ref whose match ends at END, lower-cased: from there to the
    start of the next ref, or the end."""
    nxt = next((m.start() for m in REPO_REF.finditer(cell) if m.start() >= end), len(cell))
    return cell[end:nxt].lower()


def owned(board, cell):
    """[(ref label, Repo or None, number, the cell's text about it)] for each PR in a PRs owned
    cell. Without a Repos table, every '#N' in the checkout's repo, as before it existed."""
    if not repos_table(board):
        repo = default_repo(board)
        return [("#" + n, repo, n, pr_segment(cell, n)) for n in owned_prs(cell)]
    return [(r.label, r.repo, r.num, ref_segment(cell, r.end)) for r in refs(board, cell)]


def sync_results(board, lines):
    """([(row name, PR ref ('#70', or 'alpha#70' in another repo), the summary line or
    'gh failed: ...', [differences])], the rows that own no PR), from one `gh pr view` per owned
    PR, naming its repo when LOCAL.md gives its GitHub name."""
    checkout = main_checkout(board)
    gh = os.environ.get("BOARD_GH", "gh").split()
    fields = "state,isDraft,headRefOid,reviewDecision,reviewRequests,statusCheckRollup,reviews"
    results, unowned = [], []
    for r in active_rows(lines):
        prs = owned(board, r["prs"])
        if not prs:
            unowned.append(key(r["session"]))
        name = key(r["session"])
        for label, repo, num, seg in prs:
            if repo is None:
                results.append((name, label, "not checked: " + unknown_repo(board, label.rsplit("#", 1)[0]), []))
                continue
            if not repo.default and not repo.github:
                results.append((name, label, f"not checked: LOCAL.md gives no GitHub name for {repo.name}", []))
                continue
            res = subprocess.run(gh + ["pr", "view", num] + gh_repo_args(repo) + ["--json", fields],
                                 cwd=checkout, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 universal_newlines=True)
            if res.returncode:
                results.append((name, label, f"gh failed: {not_hints(res.stderr)[:200]}", []))
                continue
            f = pr_facts(json.loads(res.stdout))
            results.append((name, label, f"{f['state']}, head {f['head']}, review "
                                         f"{f['decision'] or 'none'}, requested "
                                         f"{', '.join(f['requested']) or 'none'}, checks {f['checks']}",
                            pr_differences(f, seg)))
    return results, unowned


def sync(board, lines):
    results, unowned = sync_results(board, lines)
    for name, ref, summary, diffs in results:
        print(f"{name}  PR {ref}: {summary}")
        for d in diffs:
            print(f"    differs: {d}")
    if unowned:
        print(f"No PRs owned: {', '.join(unowned)}.")
    print(f"{sum(len(d) for *_, d in results)} differences; the board is unchanged.")


MERGE_QUERY = """query($owner:String!,$repo:String!,$n:Int!){repository(owner:$owner,name:$repo){
pullRequest(number:$n){number state isDraft mergeStateStatus mergeable reviewDecision headRefOid
baseRefName author{login}
reviews(last:50){totalCount nodes{author{login} state commit{oid} submittedAt body}}
reviewThreads(first:100){totalCount nodes{isResolved}}
commits(last:1){nodes{commit{statusCheckRollup{contexts(first:100){totalCount nodes{__typename
... on CheckRun{name conclusion status isRequired(pullRequestNumber:$n)}
... on StatusContext{context state isRequired(pullRequestNumber:$n)}}}}}}}}}}"""
PERSON_NEEDED = re.compile(r"a person approves|need a person's approval|a person must approve", re.I)
HEAD_MOVED = re.compile(r"^> This review is of \w+, but the PR moved on")


def bot_reviews(reviews, bot):
    """(the bot's standing reviews, oldest first; how many were dismissed; how many were posted
    as a comment because the head moved). A standing review is neither of those two."""
    mine = [r for r in reviews if ((r.get("author") or {}).get("login") or "?") == bot]
    dismissed = sum(r["state"] == "DISMISSED" for r in mine)
    moved = sum(r["state"] != "DISMISSED" and bool(HEAD_MOVED.match(r.get("body") or "")) for r in mine)
    standing = [r for r in mine if r["state"] != "DISMISSED" and not HEAD_MOVED.match(r.get("body") or "")]
    return standing, dismissed, moved


def gh_json(board, args):
    """gh's JSON output of ARGS, run in the checkout ($BOARD_GH stands in); exits on a failure."""
    gh = os.environ.get("BOARD_GH", "gh").split()
    res = subprocess.run(gh + args, cwd=main_checkout(board) or None,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    try:
        if res.returncode:
            raise ValueError(res.stderr.strip()[:300])
        return json.loads(res.stdout)
    except ValueError as e:
        sys.exit(f"gh {' '.join(args[:2])} failed, so nothing is reported: {str(e)[:300]}")


def first_line(text, width=160):
    line = next((l.strip() for l in (text or "").splitlines() if l.strip()), "")
    return line if len(line) <= width else line[:width - 3] + "..."


def check_word(c):
    """'pass', 'fail', 'pending' or 'skipped' for one check run or status context."""
    result = (c.get("conclusion") or c.get("state") or "").upper()
    if result in ("SUCCESS",):
        return "pass"
    if result in ("NEUTRAL", "SKIPPED"):
        return "skipped"
    if result in ("FAILURE", "ERROR", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE"):
        return "fail"
    return "pending"


def mergeable(board, args):
    """What the orchestrator reads before a merge (COMMANDS.md, Merge a PR), from one GraphQL
    and one REST read: state, the review bot's latest review and whether it approves the head or
    says a person must approve, each person's latest review, required checks, unresolved
    threads, behind or clean, and the stack. Facts only: it decides nothing and writes nothing."""
    if len(args) not in (1, 3) or not args[0].lstrip("#").isdigit() or (len(args) == 3 and args[1] != "--bot"):
        sys.exit("mergeable N [--bot LOGIN]")
    n = args[0].lstrip("#")
    bot = args[2] if len(args) == 3 else review_bot(board)
    # With a Repos table, the default repo by its GitHub name; else gh's {owner}/{repo} of the checkout.
    repo = default_repo(board) if repos_table(board) else None
    path = (repo.github if repo and repo.github else "{owner}/{repo}")
    names = gh_owner_args(repo) if repo else ["-F", "owner={owner}", "-F", "repo={repo}"]
    data = gh_json(board, ["api", "graphql"] + names + ["-F", f"n={n}", "-f", "query=" + MERGE_QUERY])
    try:
        pr = data["data"]["repository"]["pullRequest"]
        if not pr:
            raise KeyError("pullRequest")
    except (KeyError, TypeError):
        sys.exit(f"gh gave no PR #{n}: {json.dumps(data)[:300]}")
    rest = gh_json(board, ["api", f"repos/{path}/pulls/{n}"])
    head = pr["headRefOid"] or ""
    on = lambda r: (((r.get("commit") or {}).get("oid") or "")[:8] or "?") + (
        " (the head)" if ((r.get("commit") or {}).get("oid") or "") == head else " (not the head)")
    login = lambda r: ((r.get("author") or {}).get("login") or "?")
    out = [f"PR #{n}: {pr['state'].lower()}{', draft' if pr.get('isDraft') else ''}, by "
           f"{(pr.get('author') or {}).get('login', '?')}; base {pr['baseRefName']}; head {head[:8]}"]
    out.append(f"merge state: {(pr.get('mergeStateStatus') or '?').lower()} (mergeable "
               f"{(pr.get('mergeable') or '?').lower()}); review decision "
               f"{(pr.get('reviewDecision') or 'none').lower().replace('_', ' ')}")

    reviews = pr["reviews"]["nodes"]
    if pr["reviews"]["totalCount"] > len(reviews):
        out.append(f"  (the last {len(reviews)} of {pr['reviews']['totalCount']} reviews read)")
    standing, dismissed, moved = bot_reviews(reviews, bot)
    if standing:
        r = standing[-1]
        person = bool(PERSON_NEEDED.search(first_line(r.get("body"), 10 ** 6)))
        out.append(f"bot {bot}, latest review: {r['state'].lower().replace('_', ' ')} on {on(r)}, "
                   f"{r.get('submittedAt', '?')}")
        out.append(f"  first line: {first_line(r.get('body')) or '(empty)'}")
        out.append(f"  approves the head: {'yes' if r['state'] == 'APPROVED' and on(r).endswith('(the head)') else 'no'}"
                   f"; says a person must approve: {'yes' if person else 'no'}")
    elif bot:
        out.append(f"bot {bot}: no review")
    else:
        out.append("review bot: none (LOCAL.md names no \"- Review bot:\"; --bot LOGIN names one)")
    if dismissed or moved:
        out.append(f"  not counted: {dismissed} dismissed, {moved} posted as a comment because the head moved")
    people = {}
    for r in reviews:
        if login(r) != bot and r["state"] in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            people[login(r)] = r
    out.append("people: " + ("; ".join(f"{who} {r['state'].lower().replace('_', ' ')} on {on(r)}"
                                      for who, r in people.items()) or "no approval or request for changes"))

    commits = pr["commits"]["nodes"]
    rollup = (commits[0]["commit"].get("statusCheckRollup") or {}) if commits else {}
    contexts = (rollup.get("contexts") or {"totalCount": 0, "nodes": []})
    required = [c for c in contexts["nodes"] if c.get("isRequired")]
    others = [c for c in contexts["nodes"] if not c.get("isRequired")]
    out.append("required checks: " + (", ".join(f"{c.get('name') or c.get('context')} {check_word(c)}"
                                                for c in required) or
                                      "none reported (a required check that has not started is not listed)"))
    counts = {}
    for c in others:
        counts[check_word(c)] = counts.get(check_word(c), 0) + 1
    out.append("other checks: " + (", ".join(f"{v} {k}" for k, v in sorted(counts.items())) or "none"))
    if contexts["totalCount"] > len(contexts["nodes"]):
        out.append(f"  (the first {len(contexts['nodes'])} of {contexts['totalCount']} checks read)")
    threads = pr["reviewThreads"]
    open_threads = sum(not t["isResolved"] for t in threads["nodes"])
    out.append(f"threads: {open_threads} unresolved of {threads['totalCount']}"
               + (f" (the first {len(threads['nodes'])} read)" if threads["totalCount"] > len(threads["nodes"]) else ""))
    stack = rest.get("stack") if isinstance(rest, dict) else None
    if stack:
        top = stack.get("position") == stack.get("size")
        out.append(f"stack: #{stack.get('number')}, level {stack.get('position')} of {stack.get('size')}"
                   f"{' (the top)' if top else ''}, on {(stack.get('base') or {}).get('ref', '?')}; a stack "
                   "merges in one merge-async call on its top PR, which takes every level below")
    else:
        out.append("stack: none")
    print("\n".join(out))


class GhError(Exception):
    pass


def gh_graphql(board, query, variables=(), partial=False, repo=None):
    """The data of one `gh api graphql` call, run in the checkout ($BOARD_GH stands in). gh's
    stderr (its hints included) is never printed; on a failure GhError carries its first line
    that is not a hint. $owner and $repo are REPO's GitHub name when given, else filled by gh
    from the checkout. With PARTIAL, data that came back beside an error (an unknown number among
    several) is returned."""
    gh = os.environ.get("BOARD_GH", "gh").split()
    repo = repo or (default_repo(board) if repos_table(board) else None)
    args = ["api", "graphql"] + (gh_owner_args(repo) if repo else ["-F", "owner={owner}", "-F", "repo={repo}"])
    for k, v in variables:
        args += ["-F", f"{k}={v}"]
    try:
        res = subprocess.run(gh + args + ["-f", "query=" + query],
                             cwd=main_checkout(board) or None,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    except OSError as e:
        raise GhError(str(e)[:200])
    try:
        data = json.loads(res.stdout)
    except ValueError:
        data = None
    if partial and isinstance(data, dict) and isinstance(data.get("data"), dict):
        return data["data"]
    if res.returncode or not isinstance(data, dict) or data.get("errors") or "data" not in data:
        said = [l.strip() for l in res.stderr.splitlines()
                if l.strip() and not l.startswith((" ", "\t", "hint:"))]
        if isinstance(data, dict) and data.get("errors"):
            said = [str(data["errors"][0].get("message", ""))] + said
        raise GhError((said[0] if said else f"gh exited {res.returncode}")[:200])
    return data["data"]


# Leading comments tell the test stand-in which query it is.
PR_FIELDS = """number title state isDraft baseRefName headRefOid mergeStateStatus reviewDecision
author{login}
reviewRequests(first:20){nodes{requestedReviewer{__typename ... on User{login} ... on Bot{login}
... on Mannequin{login} ... on Team{slug}}}}
reviews(last:50){totalCount nodes{author{login} state commit{oid} submittedAt body}}
commits(last:1){nodes{commit{statusCheckRollup{contexts(first:100){nodes{__typename
... on CheckRun{name conclusion status} ... on StatusContext{context state}}}}}}}"""
PRS_QUERY = """# board.py pr
query($owner:String!,$repo:String!){repository(owner:$owner,name:$repo){%s}}"""
PR_ALIAS = "p%s:issueOrPullRequest(number:%s){__typename ... on PullRequest{" + PR_FIELDS + "}}"
OPEN_QUERY = """# board.py reviews
query($owner:String!,$repo:String!,$after:String){viewer{login}
repository(owner:$owner,name:$repo){pullRequests(states:OPEN,first:50,after:$after){
pageInfo{hasNextPage endCursor} nodes{number title isDraft headRefOid author{login}
reviewRequests(first:20){nodes{requestedReviewer{__typename ... on User{login} ... on Team{slug}}}}
reviews(last:100){nodes{author{login} state commit{oid} submittedAt}}}}}}"""


def review_bot(board):
    """The review bot's login from LOCAL.md ("- Review bot: LOGIN"), or "" when there is none."""
    return local_value(board, "Review bot") or ""


def requested_logins(pr):
    out = []
    for n in (pr.get("reviewRequests") or {}).get("nodes") or []:
        r = n.get("requestedReviewer") or {}
        out.append(r.get("login") or r.get("slug") or "?")
    return out


def latest_reviews(pr, bot):
    """{login: latest review} in the order they last reviewed; the bot's from its standing
    reviews only (bot_reviews), a person's from any review but a pending one."""
    nodes = (pr.get("reviews") or {}).get("nodes") or []
    standing, _, _ = bot_reviews(nodes, bot)
    out = {}
    for r in nodes:
        who = (r.get("author") or {}).get("login") or "?"
        if r["state"] == "PENDING" or (who == bot and r not in standing):
            continue
        out.pop(who, None)
        out[who] = r
    return out


def pr_line(pr, bot):
    """One line for an open or closed PR, and the flags the sweep raises about it."""
    head = pr.get("headRefOid") or ""
    state = pr["state"].lower() + (", draft" if pr.get("isDraft") else "")
    if pr["state"] != "OPEN":
        return f"#{pr['number']} {state} (base {pr['baseRefName']}, head {head[:8]})", []
    oid = lambda r: ((r.get("commit") or {}).get("oid") or "")
    revs = ", ".join(f"{who} {r['state'].lower().replace('_', ' ')} on {oid(r)[:8] or '?'}"
                     + ("" if oid(r) == head else " (not the head)")
                     for who, r in latest_reviews(pr, bot).items()) or "none"
    contexts = []
    for c in (pr.get("commits") or {}).get("nodes") or []:
        contexts = ((((c.get("commit") or {}).get("statusCheckRollup") or {}).get("contexts") or {})
                    .get("nodes") or [])
    failing = [c.get("name") or c.get("context") or "?" for c in contexts if check_word(c) == "fail"]
    pending = sum(check_word(c) == "pending" for c in contexts)
    checks = ("failing " + ", ".join(failing)) if failing else (f"{pending} pending" if pending else
                                                                "pass" if contexts else "none")
    line = (f"#{pr['number']} {state} (base {pr['baseRefName']}, head {head[:8]}, "
            f"{(pr.get('mergeStateStatus') or '?').lower()}); review "
            f"{(pr.get('reviewDecision') or 'none').lower().replace('_', ' ')}; reviews: {revs}; "
            f"requested: {', '.join(requested_logins(pr)) or 'nobody'}; checks {checks}")
    flags = []
    bot_review = latest_reviews(pr, bot).get(bot)
    if bot_review and oid(bot_review) != head:
        flags.append(f"#{pr['number']}: the bot's latest review is on {oid(bot_review)[:8] or 'no commit'}, "
                     f"not the head {head[:8]}")
    return line, flags


def read_prs(board, nums):
    """{number: PR data} for NUMS in one gh call; a number that is no PR maps to None."""
    if not nums:
        return {}
    data = gh_graphql(board, PRS_QUERY % " ".join(PR_ALIAS % (n, n) for n in nums), partial=True)
    repo = data.get("repository") or {}
    return {n: (repo.get(f"p{n}") if (repo.get(f"p{n}") or {}).get("__typename") == "PullRequest"
                else None) for n in nums}


def pr_lines(board, nums):
    """(lines, flags) for the PRs NUMS, one line each."""
    lines, flags, bot = [], [], review_bot(board)
    for n, pr in read_prs(board, nums).items():
        if pr is None:
            lines.append(f"#{n}: no such PR")
            continue
        line, more = pr_line(pr, bot)
        lines.append(line)
        flags += more
    return lines, flags


def pr_command(board, args):
    nums = []
    for a in args:
        if not a.lstrip("#").isdigit():
            sys.exit("pr N [N ...]")
        if a.lstrip("#") not in nums:
            nums.append(a.lstrip("#"))
    if not nums:
        sys.exit("pr N [N ...]")
    try:
        lines, flags = pr_lines(board, nums)
    except GhError as e:
        sys.exit(f"gh failed, so nothing is reported: {e}")
    print("\n".join(lines + ["  " + f for f in flags]))


def team_requests(pr):
    return [((n.get("requestedReviewer") or {}).get("slug") or "?")
            for n in (pr.get("reviewRequests") or {}).get("nodes") or []
            if (n.get("requestedReviewer") or {}).get("__typename") == "Team"]


def review_requests(board):
    """(the owner's login, [(PR, the owner's latest review or None)], [(PR, team slugs)]) for
    every open PR that requests the owner's review, and every one that requests a team (whether
    the owner is in it is not read), page by page."""
    after, owner, out, teams = None, None, [], []
    while True:
        data = gh_graphql(board, OPEN_QUERY, [("after", after)] if after else [])
        owner = (data.get("viewer") or {}).get("login")
        page = data["repository"]["pullRequests"]
        for pr in page["nodes"]:
            if owner in requested_logins(pr):
                mine = [r for r in pr["reviews"]["nodes"]
                        if (r.get("author") or {}).get("login") == owner and r["state"] != "PENDING"]
                out.append((pr, mine[-1] if mine else None))
            if team_requests(pr):
                teams.append((pr, team_requests(pr)))
        if not page["pageInfo"]["hasNextPage"]:
            return owner, out, teams
        after = page["pageInfo"]["endCursor"]


def review_lines(owner, found):
    lines = []
    for pr, mine in sorted(found, key=lambda x: x[0]["number"]):
        head = pr.get("headRefOid") or ""
        title = pr.get("title") or ""
        title = title if len(title) <= 50 else title[:47] + "..."
        if mine:
            oid = (mine.get("commit") or {}).get("oid") or ""
            yours = (f"your last review: {mine['state'].lower().replace('_', ' ')} on {oid[:8]} "
                     f"({(mine.get('submittedAt') or '?')[:10]}), "
                     + ("the head moved since" if oid != head else "still the head"))
        else:
            yours = "no review from you yet"
        lines.append(f"#{pr['number']} by {(pr.get('author') or {}).get('login', '?')}"
                     f"{', draft' if pr.get('isDraft') else ''}: {title}; head {head[:8]}; {yours}")
    return lines


def reviews_command(board, args):
    if args:
        sys.exit("reviews")
    try:
        owner, found, teams = review_requests(board)
    except GhError as e:
        sys.exit(f"gh failed, so nothing is reported: {e}")
    print(f"Open PRs that request a review from {owner}: {len(found)}")
    for line in review_lines(owner, found) + team_lines(teams):
        print(line)


def team_lines(teams):
    return ([f"Requesting a team (membership not read): " + ", ".join(
        f"#{pr['number']} {' '.join(slugs)}" for pr, slugs in sorted(teams, key=lambda x: x[0]["number"]))]
            if teams else [])


MAP_LINE = re.compile(r"- #(\d+) \[map\]")
SWEEP_QUERY = "# board.py sweep\nquery($owner:String!,$repo:String!){repository(owner:$owner,name:$repo){%s}}"
FRONTIER_ALIAS = ("m%s:issue(number:%s){subIssues(first:100){totalCount nodes{number title state "
                  "assignees(first:3){nodes{login}} labels(first:5){nodes{name}} "
                  "blockedBy(first:10){nodes{number state}}}}}")
WATCH_ALIAS = ("w%s:issueOrPullRequest(number:%s){__typename ... on Issue{state updatedAt "
               "comments(last:1){nodes{author{login} createdAt}}} ... on PullRequest{state updatedAt "
               "comments(last:1){nodes{author{login} createdAt}}}}")
SWEEP_WIDTH = 100  # characters of a Watching row's item and condition in the sweep's checklist


def cut(text, width):
    text = " ".join(text.split())
    return text if len(text) <= width else text[:width - 3] + "..."


def map_numbers(board):
    """The maps LOCAL.md lists ('- #N [map] ...' lines), in its order."""
    local = board.parent / "LOCAL.md"
    text = local.read_text(encoding="utf-8") if local.exists() else ""
    return [m.group(1) for m in (MAP_LINE.match(l) for l in text.splitlines()) if m]


def frontier(issue):
    """The takeable tickets of a map: open, no assignee, no open blocker (COMMANDS.md)."""
    out = []
    for t in ((issue or {}).get("subIssues") or {}).get("nodes") or []:
        if t["state"] != "OPEN" or (t.get("assignees") or {}).get("nodes"):
            continue
        if any(b["state"] == "OPEN" for b in (t.get("blockedBy") or {}).get("nodes") or []):
            continue
        labels = ",".join(l["name"] for l in (t.get("labels") or {}).get("nodes") or [])
        out.append(f"#{t['number']} {labels} {cut(t['title'], 60)}")
    return out


def watch_state(item):
    """'#N open, last comment LOGIN DATE' from WATCH_ALIAS's data; 'no such item' for None."""
    if not item:
        return "no such item"
    last = ((item.get("comments") or {}).get("nodes") or [None])[-1]
    kind = "PR " if item.get("__typename") == "PullRequest" else ""
    said = (f"last comment {(last.get('author') or {}).get('login', '?')} {last['createdAt'][:10]}"
            if last else f"updated {(item.get('updatedAt') or '?')[:10]}")
    return f"{kind}{item['state'].lower()}, {said}"


def handoff_files(wt):
    """Handoffs a worker wrote in its worktree: HANDOFF*.md at its root or in a folder one or
    two levels below it, oldest first."""
    found = [f for pattern in ("HANDOFF*.md", "*/HANDOFF*.md", "*/*/HANDOFF*.md")
             for f in pathlib.Path(wt).glob(pattern)]
    return sorted(found, key=lambda p: p.stat().st_mtime)


def handoff_flags(board, lines):
    """A row whose worktree holds a handoff newer than its placed copy, or one with no placed copy."""
    folder = local_value(board, "Handoffs folder")
    folder_fs = agy._fs_path(folder) if folder else None
    clock = lambda p: datetime.datetime.fromtimestamp(p.stat().st_mtime).strftime("%m-%d %H:%M")
    flags = []
    for r in active_rows(lines):
        r_co = row_checkout(board, r) or ""
        r_co_fs = agy._fs_path(r_co)
        wt = agy._fs_path(worktree_path(r_co, r))
        if not wt or wt == r_co_fs or not os.path.isdir(wt):
            continue
        found = handoff_files(wt)
        if not found:
            continue
        newest, name = found[-1], key(r["session"])
        rel = os.path.relpath(str(newest), wt)
        found_placed = placed_handoff(r["handoff"], allow_archive=True)
        placed = pathlib.Path(folder_fs) / found_placed[0] / found_placed[1] if found_placed and folder_fs else None
        if not placed or not placed.exists():
            flags.append(f"{name}: its worktree holds {rel} ({clock(newest)}) and the row has no placed "
                         f"copy (Handoff: {cut(r['handoff'], 40)})")
        elif newest.stat().st_mtime > placed.stat().st_mtime and newest.read_bytes() != placed.read_bytes():
            flags.append(f"{name}: {rel} ({clock(newest)}) is newer than its placed copy "
                         f"{found_placed[0]}/{found_placed[1]} ({clock(placed)})")
    return flags


def squeue_jobs():
    """[(job id, name, state, time)] of `squeue -u $USER` ($BOARD_SQUEUE stands in)."""
    cmd = os.environ.get("BOARD_SQUEUE", "squeue").split()
    res = subprocess.run(cmd + ["-h", "-u", os.environ.get("USER", ""), "-o", "%i %j %T %M"],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    if res.returncode:
        raise OSError((res.stderr.strip().splitlines() or [f"exited {res.returncode}"])[0][:160])
    return [tuple((l.split() + ["?"] * 4)[:4]) for l in res.stdout.splitlines() if l.strip()]


def sweep(board, lines, git, args):
    """The charter's sweep as one read: each source in one or two lines, details only for what
    differs from the board or needs a look. Facts only: it writes nothing."""
    since = None
    if args[:1] == ["--since"] and len(args) == 2:
        try:
            since = datetime.datetime.strptime(args[1], "%Y-%m-%d %H:%M")
        except ValueError:
            sys.exit('sweep [--since "YYYY-MM-DD HH:MM"]')
    elif args:
        sys.exit('sweep [--since "YYYY-MM-DD HH:MM"]')
    out = [f"Sweep {stamp()}: facts only; the board is unchanged."]
    say = out.append

    def source(title, fn):
        try:
            fn()
        except Exception as e:  # facts only: one source's failure must not lose the others
            say(f"{title}: could not be read ({cut(str(e) or type(e).__name__, 120)})")

    # Unread notices and unacknowledged sends first, then whether a watcher is armed.
    def sends_status():
        for line in watcher_status_lines(board):
            say(line)
        if not AGY["on"] and not COPILOT["on"] and not agy.read_sends(board):
            return
        start = since or (last_board_commit(board, git) - datetime.timedelta(hours=1))
        for line in sends_lines(board, since_epoch=start.timestamp()):
            say(line)
    source("Notices", sends_status)

    # This session against ADDRESS.
    def address():
        sock = os.environ.get("CLAUDE_CODE_MESSAGING_SOCKET")
        info = parse_address(board)
        named = info["line1"]
        if sock:
            if named != f"uds:{sock}":
                say(f"Address: ADDRESS names {named or 'nothing'}, this session is uds:{sock}: run "
                    "`board.py here`, tell each live worker, read the inbox back to the move.")
            else:
                say("Address: ADDRESS is this session's socket.")
        elif agy.is_agy_session():
            cur_conv = os.environ.get("ANTIGRAVITY_CONVERSATION_ID") or ""
            cur_pid, cur_start = agy.ancestor_agy_process()
            if info["vendor"] != "agy":
                say(f"Address: ADDRESS names {named or 'nothing'}, this session is agy:{cur_conv or '?'}: "
                    "run `board.py here` outside the sandbox.")
            elif not cur_pid:
                say(f"Address: ADDRESS names agy:{info['conv'] or '?'}, but no agy ancestor is in /proc "
                    "(inside agy's sandbox?): run outside the sandbox.")
            elif (cur_conv and info["conv"] and info["conv"] != cur_conv) or (
                    info["pid_stamp"] != (cur_pid, cur_start)):
                addr_pid = info["pid_stamp"][0] if info["pid_stamp"] else "?"
                say(f"Address: ADDRESS names agy:{info['conv'] or '?'} (pid {addr_pid}), this session is "
                    f"agy:{cur_conv or '?'} (pid {cur_pid}): run `board.py here` outside the sandbox.")
            else:
                say(f"Address: ADDRESS is this agy session ({(info['conv'] or '?')[:8]}, pid {cur_pid}).")
        else:
            say(f"Address: not run from a Claude session, so not compared ({named or 'no ADDRESS'}).")
    source("Address", address)

    rows = []

    def sessions():
        rows.extend(liveness(board, lines))
        running = [x for x in rows if x[1] and state_word(x[0]) == "running"]
        dead = [key(x[0]["session"]) + vendor_tag(x[0]) for x in running
                if not is_live(x[4]) and x[4] != "unknown"]
        unread_by_vendor = {}
        for x in rows:
            if x[4] == "unknown":
                v = vendors.vendor_of(x[0])
                unread_by_vendor.setdefault(v, []).append(key(x[0]["session"]) + vendor_tag(x[0]))
        live = [x for x in rows if is_live(x[4])]
        stale = [x for x in rows if x[4] == "stale"]
        woke = [key(x[0]["session"]) + vendor_tag(x[0]) for x in live if state_word(x[0]) == "stopped"]
        # The daemon line counts Claude rows only: agy/copilot rows are not Claude daemon sessions.
        mine = [x for x in running if not is_herdr_worker(x[0])]
        gone = [x for x in mine if not is_live(x[4]) and x[4] != "unknown"]
        if mine and len(gone) * 2 > len(mine):
            say(f"MOST WORKERS ARE DEAD ({len(gone)} of {len(mine)} running rows): COMMANDS.md, "
                "After a daemon restart.")
        say(f"Sessions: {len(live)} live of {len(rows)} rows; dead but the row says running: "
            f"{', '.join(dead) or 'none'}; live but the row says stopped: {', '.join(woke) or 'none'}"
            f"; stale entries: {len(stale)}" + (":" if stale else "."))
        for v in HERDR_VENDORS:
            items = unread_by_vendor.get(v)
            if not items:
                continue
            if os.environ.get("HERDR_ENV") != "1":
                say(f"  not read outside Herdr ({v}): {', '.join(items)}")
            else:
                say(f"  not read, Herdr could not be read ({v}): {', '.join(items)}")
        for x in stale:
            tag = vendor_tag(x[0])  # another vendor's entry gets no `claude stop` line
            say("  " + stale_line(key(x[0]["session"]) + tag, x[1], stop=not tag))
        listed = listed_sessions() if any(not is_herdr_worker(x[0]) for x in live) else {}
        shown = [f"{key(x[0]['session'])} ({w})" for x in live for w in [prompt_open(x[0], x[1], listed)] if w]
        if shown:
            say(f"PROMPTS OPEN, the owner's to answer (nothing is typed into them): {'; '.join(shown)}")
        try:
            loose = unattached_rows(board, lines, rows)
        except Exception as e:  # facts only: Herdr's answer must not lose the lines above
            loose = []
            say(f"Herdr: could not be read ({cut(str(e) or type(e).__name__, 120)})")
        if loose:
            say(f"Herdr: live rows no pane attaches: {len(loose)}:")
            tags = {key(x[0]["session"]): vendor_tag(x[0]) for x in rows}
            for n, why in loose:  # another vendor's row gets no `board.py wake` hint
                say(f"  {n}{tags.get(n, '')}: {why}" + ("" if tags.get(n) else f"; `board.py wake {n}` "
                    "attaches it in a pane that runs only its shell"))
        if not agy.is_agy_session():
            own = os.environ.get("CLAUDE_CONFIG_DIR") or default_folder()
            if ACCOUNT["folder"] and not same_folder(own, ACCOUNT["folder"]):
                say(f"Account: this session runs under {own}, account.env names {ACCOUNT['folder']}.")
    source("Sessions", sessions)

    def context_sizes():
        entries, (sid, _) = context_entries(board, rows)
        row_vendors = {key(x[0]["session"]): vendors.vendor_of(x[0]) for x in rows}
        big = [f"{n} {t // 1000}k" if pct is None else
               f"{n} {t // 1000}k ({pct:.0f}% of its window, {row_vendors.get(n, 'agy')})"
               for n, live, _, miss, t, _, pct in entries[:-1]
               if live == "yes" and not miss and (t or 0) > CONTEXT_LIMIT]
        own = entries[-1]
        if own[4]:
            own_size = (f"{own[4] // 1000}k ({own[6]:.0f}% of its window, agy)"
                        if own[6] is not None else f"{own[4] // 1000}k")
        else:
            own_size = "not found" if not sid else own[3] or "?"
        say(f"Context: live rows past {CONTEXT_LIMIT // 1000}k: {', '.join(big) or 'none'}; this "
            f"orchestrator {own_size}" + (f" (past {CONTEXT_LIMIT // 1000}k: suggest a clear)"
                                          if (own[4] or 0) > CONTEXT_LIMIT else "") + ".")
    source("Context", context_sizes)

    def agents():
        listed = listings(all_entries=False, empty_ok=True)
        if listed is None:
            raise OSError("`claude agents --json` failed")
        known = {x[1] for x in rows if x[1]}
        names = {key(x[0]["session"]) for x in rows}
        stray = [f"{a.get('name') or '?'} ({(a.get('sessionId') or a.get('id') or '?')[:8]}, "
                 f"{a.get('state', '?')})" for a in listed
                 if (a.get("name") or "").startswith("orc-") and a.get("sessionId") not in known
                 and re.sub(r"-\d+$", "", a.get("name") or "") not in names and (a.get("name") or "") not in names]
        say(f"Agents listing: {len(listed)} working or waiting; orc- sessions on no row: "
            f"{', '.join(stray) or 'none'}.")
    source("Agents listing", agents)

    def inbox_new():
        start = since or (last_board_commit(board, git) - datetime.timedelta(hours=1))
        entries = inbox_entries(board, start)
        say(f"Inbox from {start:%Y-%m-%d %H:%M}: {len(entries)} entries" + (":" if entries else "."))
        for f, heading, first in entries:
            say(f"  {f.name} {heading}: {cut(first, 110)}")
    source("Inbox", inbox_new)

    def prs():
        results, _ = sync_results(board, lines)
        diffs = [(n, ref, d) for n, ref, summary, ds in results for d in ds]
        failed = [(n, ref, s) for n, ref, s, _ in results if s.startswith(("gh failed", "not checked"))]
        say(f"Sync: {len(results)} owned PRs, {len(diffs)} differences" + (":" if diffs or failed else "."))
        for n, ref, d in diffs:
            say(f"  {n} {ref}: {d}")
        for n, ref, s in failed:
            say(f"  {n} {ref}: {s}")
        # The bot reviews only the default repo: a PR in another repo is left out here.
        open_nums = [ref[1:] for n, ref, s, _ in results
                     if ref.startswith("#") and s.startswith(("open", "draft"))]
        _, flags = pr_lines(board, open_nums) if open_nums else ([], [])
        say(f"Bot reviews not on the head: {len(flags)}" + (":" if flags else "."))
        for f in flags:
            say("  " + f)
    source("PRs", prs)

    def requests():
        owner, found, teams = review_requests(board)
        say(f"Review requests for {owner}: {len(found)}" + (":" if found else "."))
        for line in review_lines(owner, found) + team_lines(teams):
            say("  " + cut(line, 150))
    source("Review requests", requests)

    def slurm():
        jobs = squeue_jobs()
        named = set(re.findall(r"\d+", " ".join(r["jobs"] for r in active_rows(lines))))
        off = [j for j in jobs if j[0].split("_")[0] not in named]
        say(f"Slurm: {len(jobs)} jobs of yours; on no row's Jobs cell: "
            + (", ".join(f"{j[0]} {j[1]} {j[2].lower()}" for j in off) or "none") + ".")
    if os.environ.get("BOARD_SQUEUE") or shutil.which("squeue"):  # Slurm is optional
        source("Slurm", slurm)

    def github_items():
        maps = map_numbers(board)
        lo_hi = section(lines, "Watching") if "## Watching" in lines else None
        watching = [cells(lines[i]) for i in range(*lo_hi)] if lo_hi else []
        # An open decision is re-read too: one can ask for approval on a PR merged meanwhile.
        decisions = table_rows(lines, "Waiting on owner")
        nums, others = [], {}  # refs in the default repo; {name: (Repo, [numbers])} for the rest
        for text in [" ".join(c[:2]) for c in watching] + [" ".join(c[2:3]) for c in decisions]:
            for r in sweep_refs(board, text):
                if r.repo is None:
                    continue
                group = nums if r.repo.default else others.setdefault(r.repo.name, (r.repo, []))[1]
                if r.num not in group:
                    group.append(r.num)
        aliases = [FRONTIER_ALIAS % (m, m) for m in maps] + [WATCH_ALIAS % (n, n) for n in nums]
        data = {}
        if aliases:
            data = gh_graphql(board, SWEEP_QUERY % " ".join(aliases), partial=True).get("repository")
        other_data, unread = {}, {}  # {repo name: its data}; {repo name: why it was not read}
        if aliases and data is None and repos_table(board):  # a GitHub cell naming no repo
            unread[default_repo(board).name] = f"GitHub found no repo {default_repo(board).github}"
        data = data or {}
        for name, (repo, found) in others.items():
            if not repo.github:
                unread[name] = f"LOCAL.md gives no GitHub name for {name}"
                continue
            try:
                got = gh_graphql(board, SWEEP_QUERY % " ".join(WATCH_ALIAS % (n, n) for n in found),
                                 partial=True, repo=repo).get("repository")
                if isinstance(got, dict):
                    other_data[name] = got
                else:
                    unread[name] = f"GitHub found no repo {repo.github}"
            except GhError as e:
                unread[name] = f"gh failed: {cut(str(e), 80)}"

        def item_of(r):
            return data.get("w" + r.num) if r.repo.default else (other_data.get(r.repo.name) or {}).get("w" + r.num)

        def fact(r):
            if r.repo is None:
                return f"{r.label} names no repo in LOCAL.md's Repos table"
            if r.repo.name in unread:
                return f"{r.label} not read ({unread[r.repo.name]})"
            return f"{r.label} {watch_state(item_of(r))}"
        for m in maps:
            issue = data.get("m" + m)
            if not issue:
                say(f"Map #{m}: could not be read (no such issue, or gh failed on it).")
                continue
            takeable = frontier(issue)
            subs = issue.get("subIssues") or {}
            more = subs.get("totalCount", 0) - len(subs.get("nodes") or [])
            say(f"Map #{m}: {len(takeable)} takeable" + (": " + "; ".join(takeable) if takeable else "")
                + (f" (only the first {len(subs.get('nodes') or [])} of {subs['totalCount']} tickets read)"
                   if more > 0 else "") + ("" if takeable and not more else "."))
        if not maps:
            say("Maps: LOCAL.md lists none.")
        say(f"Watching: {len(watching)} rows; check each condition:")
        for c in watching:
            c = c + [""] * (2 - len(c))  # a row with a missing cell is still one checklist line
            facts = "; ".join(fact(r) for r in sweep_refs(board, " ".join(c[:2]))) or "nothing on GitHub"
            say(f"  [ ] {cut(c[0], SWEEP_WIDTH)} | when: {cut(c[1], SWEEP_WIDTH)} | "
                f"{cut(facts, 2 * SWEEP_WIDTH)}")
        stale, unchecked = [], []
        for c in decisions:
            done = [f"{'PR' if item.get('__typename') == 'PullRequest' else 'issue'} {r.label} "
                    f"{item['state'].lower()}" for r in sweep_refs(board, " ".join(c[2:3])) if r.repo
                    for item in [item_of(r) or {}] if item.get("state") in ("CLOSED", "MERGED")]
            missed = [fact(r) for r in sweep_refs(board, " ".join(c[2:3]))
                      if r.repo is None or r.repo.name in unread]
            if missed:
                unchecked.append(f"  {c[0]} ({key(c[1]) if len(c) > 1 else '?'}): {'; '.join(missed)}")
            if done:
                stale.append(f"  {c[0]} ({key(c[1]) if len(c) > 1 else '?'}): names {', '.join(done)}; "
                             "is it still a question?")
        say(f"Open decisions naming a closed or merged item: {len(stale)}" + (":" if stale else "."))
        for line in stale:
            say(line)
        if unchecked:  # only with a Repos table: a ref in another repo that could not be read
            say(f"Open decisions with refs not checked: {len(unchecked)}:")
            for line in unchecked:
                say(line)
    source("Maps, Watching and decisions", github_items)

    def handoffs():
        flags = handoff_flags(board, lines)
        say(f"Handoffs in worktrees not placed, or newer than the placed copy: {len(flags)}"
            + (":" if flags else "."))
        for f in flags:
            say("  " + f)
    source("Handoffs", handoffs)

    print("\n".join(out))


def sweep_refs(board, text):
    """The sweep's refs in TEXT: with a Repos table, refs(); without it, every '#N' in the
    checkout's repo, as before the table existed."""
    if repos_table(board):
        return refs(board, text)
    repo = default_repo(board)
    return [Ref(repo, n, "#" + n) for n in dict.fromkeys(REF.findall(text))]


DNUM = re.compile(r"\bD(\d+)\b(?! of \d)")


def decision_dates(git):
    """{number: "MM-DD"} from the state repo's "D<n> asked" commits; the oldest date wins."""
    out = subprocess.check_output(git + ["log", "--format=%ad %s", "--date=format:%m-%d"],
                                  universal_newlines=True)
    dates = {}
    for line in out.splitlines():  # newest first, so later lines overwrite with older dates
        day, _, subject = line.partition(" ")
        for n in re.findall(r"\bD(\d+) asked", subject):
            dates[n] = day
    return dates


def date_numbers(text, dates):
    """Write each decision number cited in TEXT with its date: "D12" -> "D12 of 11-18"."""
    return DNUM.sub(lambda m: f"{m.group(0)} of {dates[m.group(1)]}" if m.group(1) in dates
                    else m.group(0), text)


def undate(text):
    return re.sub(r"\b(D\d+) of \d{2}-\d{2}", r"\1", text)


def shorten(header_, value):
    """What migrate keeps of a long cell: the part board.py reads, then TODO for the rest."""
    keep = ""
    if header_ == HEADERS["state"]:
        m = re.match(r"`?([a-z][a-z-]*)", value)
        keep = m.group(1) if m else ""
    elif header_ == HEADERS["worktree"]:
        keep = "; ".join(f"`{t}`" for t in re.findall(r"`([^`]+)`", value)[:2])
    elif header_ == HEADERS["handoff"]:
        m = re.search(r"(?:active|archive)/\d{4}-\d{2}-\d{2}_[^`\s;)]+\.md", value)
        keep = f"`{m.group(0)}`" if m else ""
    elif header_ == HEADERS["issues"]:
        keep = " ".join(sorted(set(re.findall(r"#\d+", value)), key=lambda t: int(t[1:])))
    keep = f"{keep} (TODO)" if keep else "TODO"
    return keep if len(keep) <= LIMIT else "TODO"


def table_rows(lines, title):
    if "## " + title not in lines:
        return []
    lo, hi = section(lines, title)
    return [cells(lines[i]) for i in range(lo, hi)]


def migrate(board, git, args):
    """Move each Active row's prose into its worker's log; leave short cells. Dry run unless
    --write."""
    write = args[:1] == ["--write"]
    b = Board(board)
    old = list(b.lines)
    names = upgrade_active(b.lines)
    dates = decision_dates(git)
    when = stamp()
    lo, hi = section(b.lines, "Active")
    todo_total, entries = 0, {}
    for i in range(lo, hi):
        row = cells(b.lines[i])
        worker = key(row[0])
        moved = [f"  - {h}: {date_numbers(v, dates)}" for h, v in zip(names, row)
                 if v not in ("", "—") and h != HEADERS["session"]]
        entries[worker] = f"- {when} Board row before the move to short cells:\n" + "\n".join(moved) + "\n"
        sid = full_id(dict(zip(COLS, [dict(zip(names, row)).get(HEADERS[k], "") for k in COLS])))
        todo = []
        for j, (h, v) in enumerate(zip(names, row)):
            if h == HEADERS["id"] and sid:
                row[j] = sid
            elif h == HEADERS["prs"] or len(v) > LIMIT:
                row[j] = shorten(h, v)
                todo.append(h)
            else:
                row[j] = date_numbers(v, dates)
        b.lines[i] = fmt(row)
        todo_total += len(todo)
        prs = pr_numbers(dict(zip(header(old, "Active"), cells(old[i]))).get(HEADERS["issues"], ""))
        print(f"{worker}: {len(moved)} cells to log/{worker}.md; to fill: {', '.join(todo)}"
              + (f"; PRs named in the row: {' '.join('#' + n for n in prs)}" if prs else ""))
    # Older decision numbers cited elsewhere carry their date too; the open rows keep their own.
    for title in ("Waiting on owner", "Watching", "Done"):
        if "## " + title not in b.lines:
            continue
        tlo, thi = section(b.lines, title)
        for i in range(tlo, thi):
            c = cells(b.lines[i])
            first = c[:1] if title == "Waiting on owner" else []
            rest = c[1:] if first else c
            b.lines[i] = fmt(first + [date_numbers(v, dates) for v in rest])

    # Nothing lost: same rows everywhere; every old Active cell is in its worker's log entry.
    problems = []
    for title in ("Waiting on owner", "Watching", "Done"):
        before, after = table_rows(old, title), table_rows(b.lines, title)
        if [[undate(v) for v in r] for r in after] != before:
            problems.append(f"the {title} table changed beyond dated numbers")
    old_active = table_rows(old, "Active")
    if sorted(key(r[0]) for r in old_active) != sorted(key(r[0]) for r in table_rows(b.lines, "Active")):
        problems.append("the Active rows differ")
    for r in old_active:
        entry = undate(entries.get(key(r[0]), ""))
        lost = [v for v in r[1:] if v not in ("", "—") and v not in entry]
        if lost:
            problems.append(f"{key(r[0])}: {len(lost)} cells not in its log entry")
    undated = sorted({n for t in old for n in DNUM.findall(t)} - set(dates), key=int)
    print(f"{len(old_active)} Active rows, {len(table_rows(old, 'Waiting on owner'))} open decisions, "
          f"{len(table_rows(old, 'Watching'))} Watching rows, {len(table_rows(old, 'Done'))} Done rows; "
          f"{todo_total} cells to fill."
          + (f" No date found for: {' '.join('D' + n for n in undated)}." if undated else ""))
    if problems:
        sys.exit("Migration would lose something: " + "; ".join(problems))
    print("Nothing lost: every row kept, every old Active cell in a log entry.")
    if not write:
        print("Dry run: nothing written. Rerun with --write to write and commit.")
        return
    with board_commit_lock(board):
        if subprocess.check_output(git + ["status", "--porcelain", board.name, "log"]).strip():
            sys.exit(f"{board} or log/ has uncommitted changes; look at them and commit first.")
        _atomic_write_text(board, "\n".join(b.lines))
        paths = [board.name]
        for worker, entry in entries.items():
            path = log_path(board, worker)
            path.parent.mkdir(exist_ok=True)
            head = f"# {worker}\n\nOne line per event, oldest first.\n\n"
            rest = path.read_text(encoding="utf-8")[len(head):] if path.exists() else ""
            _atomic_write_text(path, head + entry + rest)  # the migrated row is the first entry
            paths.append(str(path.relative_to(board.parent)))
        subprocess.run(git + ["add"] + paths, check=True)
        subprocess.run(git + ["commit", "-q", "-m", "Board: rows to short cells; their prose moved to log/"] + paths,
                       check=True)
    print("Board: migrated and committed.", file=sys.stderr)


class Board:
    """BOARD.md in memory, plus log lines to append; nothing is written until commit()."""

    def __init__(self, path):
        self.path = path
        self.lines = path.read_text(encoding="utf-8").split("\n")
        self.logs = []  # (worker, text)
        self.done = []  # DONE.md rows to add, oldest first
        self.msgs = []
        self.forget = []  # agy rows moved to DONE.md: what the kit keeps of them goes after the commit
        self.forget_inboxes = []  # inbox cursor paths to clear once a row moves to DONE.md

    def log(self, worker, text):
        self.logs.append((key(worker), fill(text)))


def fill(text):
    return text.replace("{now}", stamp())


def cell_problem(what, value):
    """Why VALUE cannot be a cell, as one line naming WHAT; None when it can. The length is
    counted as written, before {now} is filled: the writer cannot see the time's 16 characters."""
    value = value.strip()
    if "\n" in value or len(value) > LIMIT:
        return f"{what}: {len(value)} characters{' on several lines' if chr(10) in value else ''}"
    return None


def row_problems(session, values):
    return [p for p in (cell_problem(f"{session} {k}", v) for k, v in values.items()) if p]


def is_worktree_path(path):
    """Does PATH look like a worker's folder: under .claude/worktrees/, or absolute with at least
    two parts (`/a/b`; not a slash word like `/simplify`)?"""
    return bool(re.search(r"(^|/)\.claude/worktrees/[^/]", path) or re.match(r"/[^/]+/.", path))


def worktree_problems(session, values):
    """Why the Worktree cell in VALUES cannot be written, as a list of one line or none. Every
    verb that needs a row's folder reads the first backticked path in that cell as the worker's
    folder (worktree_path) and the main checkout without one, silently. So the cell is refused
    when it names a worktree path (is_worktree_path; backticked or not, a backtick left open or
    spaces inside the backticks included) that worktree_path would not read: no backticked path
    comes first, or the first is another path (a branch like `feat/7-x`). It is also refused when
    the first backticked path is a worktree path ending in punctuation (`x;`), which would be
    read with it. Words like n/a, a branch alone and paths after the worktree pass."""
    value = values.get("worktree")
    if value is None:
        return []
    first = re.search(r"`([^`\s]*/[^`\s]*)`", value)
    read = first.group(1).rstrip("/") if first else None
    if read and is_worktree_path(read):
        if re.search(r"[;,=\"'()\[\]]|[:.]$", read):
            return [f"{session} worktree: the path `{read}` holds punctuation that board.py would read as "
                    f"part of the folder; backtick the folder alone"]
        scan = value[:first.start()]  # a worktree path before it: the cell names two folders
    else:
        scan = value
    for word in re.split(r"[\s`;,=]+", scan):
        path = word.lstrip("([\"'").rstrip(".:)]\"'")
        if is_worktree_path(path):
            why = (f"board.py would read {read} as the worker's folder" if read else
                   "board.py would read the main checkout as the worker's folder")
            return [f"{session} worktree: the path {path} is not the first backticked path in the cell, so "
                    f"{why}; start the cell with `{path}`"]
    return []


def path_message(problems):
    """The refusal for Worktree cells whose worktree path board.py would not read, or None."""
    if problems:
        return ("A Worktree cell's folder is its first backticked path.\n"
                + "\n".join("  " + p for p in problems))
    return None


def cells_message(problems):
    """The refusal for cells too long, or None."""
    if problems:
        return (f"{len(problems)} cell(s) too long. A cell holds one line of at most {LIMIT} "
                "characters; put the detail in the worker's log (board.py note).\n"
                + "\n".join("  " + p for p in problems))
    return None


def refuse(*messages):
    """Exit with every refusal among MESSAGES at once; return when all are None."""
    found = [m for m in messages if m]
    if found:
        sys.exit("Nothing written: " + "\n".join(found))


def refuse_cells(problems):
    """Exit listing every cell that cannot be written; return when there is none."""
    refuse(cells_message(problems))


def op_row(b, session, values):
    unknown = set(values) - set(COLS)
    if unknown:
        sys.exit(f"Unknown column(s): {', '.join(sorted(unknown))}. Columns: {' '.join(COLS)}")
    refuse(cells_message(row_problems(session, values)),
           path_message(worktree_problems(session, values)),
           repo_message(b.path, values))
    values = {k: fill(v).strip() for k, v in values.items()}
    lines = b.lines
    names = upgrade_active(lines, also=[k for k, v in values.items() if blank(v)])
    lo, hi = section(lines, "Active")
    i = find(lines, lo, hi, session)
    row = cells(lines[i]) if i is not None else [f"`{session}`"] + ["—"] * (len(names) - 1)
    for k, v in values.items():
        if HEADERS[k] in names:  # an OPTIONAL column the table lacks is left out when emptied
            row[names.index(HEADERS[k])] = v
    if i is None:
        lines.insert(lo, fmt(row))
    else:
        lines[i] = fmt(row)
    b.msgs.append(f"{session} " + ", ".join(values))


def repo_message(board, values):
    """Why a row's VALUES cannot be written for their repos, else None: a Repo cell naming no repo
    in LOCAL.md's Repos table, or a cell with a ref like 'alpha#3' whose name is not there."""
    out = []
    name = blank(values.get("repo", ""))
    if name:
        if not repos_table(board):
            out.append("repo: LOCAL.md has no Repos table, so a row has no repo to name.")
        elif not any(r.name == name for r in repos_table(board)):
            out.append("repo: " + unknown_repo(board, name))
    for k, v in values.items():
        if k != "repo":
            bad = unknown_refs(board, v)
            if bad:
                out.append(f"{k}: {bad}")
    return "\n".join(out) or None


def op_note(b, worker, text):
    if not text.strip():
        sys.exit(f"Empty note for {worker}.")
    b.log(worker, text)
    b.msgs.append(f"{worker} note")


REF = re.compile(r"#(\d+)\b")
STATE_QUERY = ("query($owner:String!,$repo:String!){repository(owner:$owner,name:$repo){%s}}")
STATE_ALIAS = ("n%s:issueOrPullRequest(number:%s){__typename "
               "... on PullRequest{state} ... on Issue{state}}")
GH_TIMEOUT = 2  # seconds; a slower or failing gh lets the ask through with a warning


def closed_refs(board, text):
    """The refs in TEXT that GitHub says are closed or merged, as 'PR #N merged' (or 'PR alpha#N
    merged'); one gh call per repo, each naming its repo. On a gh failure or timeout, warn on
    stderr and leave that repo's refs out. Without a Repos table, as before it existed."""
    if not repos_table(board):
        return closed_refs_default(board, text)
    groups = {}
    for r in refs(board, text):
        if r.repo is not None:
            groups.setdefault(r.repo.name, (r.repo, []))[1].append(r)
    out = []
    for repo, found_refs in groups.values():
        shown = " ".join(r.label for r in found_refs)
        if not repo.default and not repo.github:
            print(f"warning: LOCAL.md gives no GitHub name for {repo.name}; states of {shown} not "
                  "checked", file=sys.stderr)
            continue
        found = graphql_states(board, repo, [r.num for r in found_refs], shown)
        for r in found_refs:
            item = found.get("n" + r.num)
            if item and item.get("state") in ("CLOSED", "MERGED"):
                kind = "PR" if item.get("__typename") == "PullRequest" else "issue"
                out.append(f"{kind} {r.label} {item['state'].lower()}")
    return out


def graphql_states(board, repo, nums, shown):
    """{'n<N>': {__typename, state}} for NUMS in REPO, from one `gh api graphql` call naming the
    repo; {} with a warning on stderr when gh fails or takes over GH_TIMEOUT."""
    gh = os.environ.get("BOARD_GH", "gh").split()
    query = STATE_QUERY % " ".join(STATE_ALIAS % (n, n) for n in nums)
    try:
        # An unknown number fails the call but leaves the others in stdout, so read it anyway.
        res = subprocess.run(gh + ["api", "graphql"] + gh_owner_args(repo) + ["-f", "query=" + query],
                             cwd=main_checkout(board) or None,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             universal_newlines=True, timeout=GH_TIMEOUT)
        found = json.loads(res.stdout)["data"]["repository"]
    except subprocess.TimeoutExpired:
        print(f"warning: gh took over {GH_TIMEOUT}s; states of {shown} not checked", file=sys.stderr)
        return {}
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"warning: gh failed ({str(e)[:80] or type(e).__name__}); states of {shown} not "
              "checked", file=sys.stderr)
        return {}
    if not isinstance(found, dict):  # "repository": null, a GitHub name that names no repo
        print(f"warning: GitHub found no repo {repo.github or repo.name}; states of {shown} not "
              "checked", file=sys.stderr)
        return {}
    return found


def closed_refs_default(board, text):
    """closed_refs on a board with no Repos table: every '#N' in the checkout's repo."""
    nums = []
    for n in REF.findall(text):
        if n not in nums:
            nums.append(n)
    if not nums:
        return []
    gh = os.environ.get("BOARD_GH", "gh").split()
    query = STATE_QUERY % " ".join(STATE_ALIAS % (n, n) for n in nums)
    try:
        # An unknown number fails the call but leaves the others in stdout, so read it anyway.
        res = subprocess.run(gh + ["api", "graphql", "-F", "owner={owner}", "-F", "repo={repo}",
                                   "-f", "query=" + query],
                             cwd=main_checkout(board) or None,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             universal_newlines=True, timeout=GH_TIMEOUT)
        found = json.loads(res.stdout)["data"]["repository"]
    except subprocess.TimeoutExpired:
        print(f"warning: gh took over {GH_TIMEOUT}s; states of {' '.join('#' + n for n in nums)} "
              "not checked", file=sys.stderr)
        return []
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f"warning: gh failed ({str(e)[:80] or type(e).__name__}); states of "
              f"{' '.join('#' + n for n in nums)} not checked", file=sys.stderr)
        return []
    out = []
    for n in nums:
        item = found.get("n" + n) if isinstance(found, dict) else None
        if item and item.get("state") in ("CLOSED", "MERGED"):
            kind = "PR" if item.get("__typename") == "PullRequest" else "issue"
            out.append(f"{kind} #{n} {item['state'].lower()}")
    return out


def op_ask(b, session, question, force=False):
    question = fill(question)
    refuse(unknown_refs(b.path, question))
    closed = closed_refs(b.path, question)
    if closed and not force:
        sys.exit(f"Not asked: the question names {', '.join(closed)}. Check it is still a question, "
                 "or pass --force (a question may be about a closed issue).")
    if closed:
        print(f"asked anyway (--force): {', '.join(closed)}", file=sys.stderr)
    num = next_decision(b.lines)
    lo, hi = section(b.lines, "Waiting on owner")
    b.lines.insert(hi, fmt([num, f"`{session}`", " ".join(question.split()), stamp()]))
    print(num)  # stdout carries only the number, so a caller can capture it
    b.msgs.append(f"{num} asked ({session})")


def op_answer(b, decisions, said=None):
    for d in decisions:
        lo, hi = section(b.lines, "Waiting on owner")
        i = find(b.lines, lo, hi, d)
        if i is None:
            sys.exit(f"No open decision {d}.")
        row = cells(b.lines.pop(i))
        if said is not None:  # the log keeps the words and the time; the number is dropped
            b.log(row[1], f'Owner answered "{row[2]}" (asked {row[3]}): "{fill(said)}"')
    b.msgs.append("answered " + " ".join(decisions))


def ensure_watching(lines):
    if "## Watching" not in lines:  # boards made before this table existed
        at = lines.index("## Done") if "## Done" in lines else len(lines)
        lines[at:at] = ["## Watching", "",
                        "Things to check at every sweep that no session is working on.", "",
                        "| Item | Condition | Action when met | Added |", "|---|---|---|---|", ""]


def op_watch(b, item, condition, action):
    refuse(unknown_refs(b.path, f"{item} {condition} {action}"))
    ensure_watching(b.lines)
    lo, hi = section(b.lines, "Watching")
    i = find(b.lines, lo, hi, item)
    row = fmt([fill(item), fill(condition), fill(action), today()])
    if i is None:
        b.lines.insert(hi, row)
    else:
        b.lines[i] = row
    b.msgs.append(f"watch {item}")


def op_unwatch(b, item):
    ensure_watching(b.lines)
    lo, hi = section(b.lines, "Watching")
    i = find(b.lines, lo, hi, item)
    if i is None:
        sys.exit(f"No Watching row for {item}.")
    b.lines.pop(i)
    b.msgs.append(f"unwatch {item}")


def leftovers(board, row, asked=False, strict_repo=True, others=(), other_sids=()):
    """What still exists of a worker: its git worktree folder, and its session in
    `claude agents --all --json` (listed until `claude rm`). $BOARD_CLAUDE replaces `claude`. An
    agy row: its worker, while Herdr lists it or cannot be asked; ASKED: the caller (`retire`)
    has asked Herdr already, so it is not asked again."""
    left = []
    checkout = row_checkout(board, row, strict=strict_repo) or ""
    if not checkout and _has_relative_worktree(row):
        if strict_repo:
            sys.exit(NO_CHECKOUT)
        left.append("its repo checkout is not configured, so its worktree could not be checked")
    checkout_fs = agy._fs_path(checkout)
    wt_raw = worktree_path(checkout, row)
    wt_fs = agy._fs_path(wt_raw)
    # A folder under .claude/worktrees/ counts while it exists at all (untracked files keep it
    # there); any other path only when it is a git worktree (it holds a .git file).
    if _is_distinct_wt(wt_fs, checkout_fs) and (os.path.isdir(wt_fs) if "/.claude/worktrees/" in wt_raw
                                                else os.path.isfile(os.path.join(wt_fs, ".git"))):
        left.append(f"its worktree {wt_raw} still exists")
    row_v = vendors.vendor_of(row)
    is_h, real_v, wname, h_rec, h_prob = real_herdr_info(row, board=board)
    v_ref = None if is_h else vendors.refusal(row.get("model", ""))
    if v_ref:
        left.append(f"its model cell cannot be verified ({v_ref})")
    how = None
    if is_h and not asked:  # no Claude session to list: Herdr says whether its worker still runs
        _, real_v_c, _, how, h_why = real_herdr_check(row, board=board)
        if real_v_c:
            real_v = real_v_c
        if how == "herdr":
            can_stop = bool(h_rec) and not h_prob and agy.number(h_rec.get("started_at")) is not None
            stop_hint = _herdr_live_stop_hint(row_v, real_v, for_done=True, can_stop=can_stop)
            left.append(f"its {real_v} worker {wname} is live in Herdr ({stop_hint})")
        elif how == "unknown":
            left.append(f"its {real_v} worker {wname} is not known to be stopped ({h_why})")
    rkey = key(row["session"])
    row_sid = full_id(row)
    verified_msid = _claude_meta_sid(rkey, require_row=True)
    if verified_msid and verified_msid in other_sids:
        verified_msid = None
    unverified_msid = _claude_meta_sid(rkey, require_row=False)
    if unverified_msid and unverified_msid in other_sids:
        unverified_msid = None
    liveness_sids = []
    for s in (row_sid, verified_msid, unverified_msid):
        if s and s not in liveness_sids:
            liveness_sids.append(s)
    check_claude = _row_has_claude_evidence(row, is_h, h_rec, wt_fs, checkout_fs, how=how)
    if check_claude:
        live_map = live_sessions()
        for s in liveness_sids:
            if s in live_map:
                left.append(f"a live Claude process (pid {live_map[s]}) still holds session {s[:8]}")
        sock_dir, sock_pid = _socket_owner_in_wt(wt_fs, checkout_fs)
        if sock_pid is not None:
            where = (f"{sock_dir} (under {wt_raw})"
                     if os.path.realpath(agy._fs_path(sock_dir)) != os.path.realpath(wt_fs) else wt_raw)
            left.append(f"a live Claude process (pid {sock_pid}) runs in {where}")
        wt_in_scope = _is_distinct_wt(wt_fs, checkout_fs) and not _wt_contains_checkout(wt_fs, checkout_fs)
        if liveness_sids or wt_in_scope:  # an agy or copilot row's id is no Claude session
            entries = listings(empty_ok=not (row_sid or verified_msid))
            if entries is None:
                left.append("`claude agents --all --json` failed, so its session could not be checked")
            wt_real = os.path.realpath(wt_fs) if wt_in_scope else ""
            wt_prefix = wt_real.rstrip("/") + "/" if wt_real else ""
            seen_tags = set()
            for a in entries or []:
                asid = a.get("sessionId")
                acwd = a.get("cwd") or ""
                cwd_real = os.path.realpath(agy._fs_path(acwd)) if acwd else ""
                in_row_wt = bool(wt_real and cwd_real and (cwd_real == wt_real or cwd_real.startswith(wt_prefix)))
                is_owned = bool(asid and (asid == row_sid or (asid == verified_msid and (a.get("name") or "") not in others)))
                is_unverified_live = bool(asid and asid == unverified_msid and not is_owned and a.get("state") not in SETTLED)
                if is_owned:
                    if asid in seen_tags:
                        continue
                    seen_tags.add(asid)
                    left.append(f"its session {asid[:8]} is still listed (`{claude_line(a['_account'])} rm "
                                f"{asid[:8]}`)")
                elif is_unverified_live:
                    if asid in seen_tags:
                        continue
                    seen_tags.add(asid)
                    left.append(f"session {asid[:8]} ({a.get('state', '?')}, from hook metadata) is still running")
                elif in_row_wt and a.get("state") not in SETTLED:
                    tag = asid[:8] if isinstance(asid, str) and asid else (a.get("id") or "?")
                    if tag in seen_tags:
                        continue
                    seen_tags.add(tag)
                    left.append(f"session {tag} ({a.get('state', '?')}) is still running in {acwd}")
    return left


def op_done(b, session, issues, outcome, force=False, asked=False, from_retire=False):
    lo, hi = section(b.lines, "Active")
    i = find(b.lines, lo, hi, session)
    if i is None:
        sys.exit(f"No Active row for {session}.")
    rows = active_rows(b.lines)
    row = rows[i - lo]
    others = {key(r["session"]) for r in rows} - {session}
    other_sids = {full_id(r) for r in rows if key(r["session"]) != session} - {None}
    left = leftovers(b.path, row, asked, strict_repo=not force, others=others, other_sids=other_sids)
    if left and not force:
        sys.exit(f"{session} is not finished: " + "; ".join(left) + ". Remove them first, "
                 "or pass --force.")
    if not asked:  # once the row is committed as done: its launch record, hooks/mailbox, markers and sends go
        b.forget.append(row)
    rkey = key(row["session"])
    if not from_retire and log_path(b.path, rkey).exists():
        b.log(rkey, "Moved to DONE.md at {now}")
    aliases = [rkey]
    other_owned = _other_owned_worker_names(rkey)
    rec_p = agy.record_path(rkey)
    if not agy.is_reserved_record_name(rkey) and not os.path.islink(str(rec_p)):
        hrec = agy.read_json(rec_p)
        if isinstance(hrec, dict) and not _herdr_record_identity_problem(hrec, rkey):
            for cand in [hrec.get("name")] + (hrec.get("earlier_names") if isinstance(hrec.get("earlier_names"), list) else []):
                if (isinstance(cand, str) and agy.NAME.match(cand)
                        and not agy.is_reserved_record_name(cand)
                        and cand not in other_owned and cand not in aliases):
                    aliases.append(cand)
    if agy.MAILBOX_NAME.match(rkey):
        cmeta = agy.read_claude_meta(rkey)
        if isinstance(cmeta, dict):
            for cand in [cmeta.get("name")] + (cmeta.get("earlier_names") if isinstance(cmeta.get("earlier_names"), list) else []):
                if isinstance(cand, str) and agy.MAILBOX_NAME.match(cand) and cand not in other_owned and cand not in aliases:
                    aliases.append(cand)
    for alias in aliases:
        b.forget_inboxes.append(str(b.path.parent.resolve() / "inbox" / f"{alias}.md"))
    try:
        rco = row_checkout(b.path, row) or ""
    except SystemExit:
        rco = ""
    rco_fs = agy._fs_path(rco)
    rwt = agy._fs_path(worktree_path(rco, row))
    if _is_distinct_wt(rwt, rco_fs):
        b.forget_inboxes.append(f"{rwt.rstrip('/')}/INBOX_{rkey}.md")
    name = cells(b.lines.pop(i))[0]
    b.done.append(fmt([name, fill(issues), today(), fill(outcome)]))
    b.msgs.append(f"{session} done")


DONE_HEAD = """# Finished sessions

Rows moved off the board by `board.py done`, newest first. Rules: `CHARTER.md` in the kit.

## Done

| Session | Issues / PRs | Finished | Outcome |
|---|---|---|---|
"""


def done_lines(board):
    """DONE.md beside the board, as lines; a new file's heading and empty table if absent."""
    path = board.parent / "DONE.md"
    return (path.read_text(encoding="utf-8") if path.exists() else DONE_HEAD).split("\n")


def archive_done(board, git, args):
    """Move the board's Done table rows into DONE.md, below its own rows. Dry run unless
    --write."""
    write = args[:1] == ["--write"]
    lines = board.read_text(encoding="utf-8").split("\n")
    if "## Done" not in lines:
        print("The board has no Done table; nothing to move.")
        return
    start = lines.index("## Done")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    lo, hi = section(lines, "Done")
    moving = lines[lo:hi]
    kept = lines[:start] + lines[end:]
    done = done_lines(board)
    dlo, dhi = section(done, "Done")
    before = done[dlo:dhi]
    new_done = done[:dhi] + moving + done[dhi:]

    # Nothing lost: DONE.md gains exactly the board's rows, byte for byte; the board loses only
    # its Done section, and that section held nothing but the heading, prose and the table.
    nlo, nhi = section(new_done, "Done")
    problems = []
    if sorted(new_done[nlo:nhi]) != sorted(before + moving):
        problems.append("DONE.md's rows would not be its old rows plus the board's")
    other = [l for l in lines[start:end] if l.startswith("|") and l not in moving]
    if other != lines[lo - 2:lo]:
        problems.append("the Done section holds a table row outside the Done table")
    print(f"{len(moving)} Done rows on the board; DONE.md holds {len(before)}; after the move it "
          f"holds {nhi - nlo} and the board no Done table.")
    if problems:
        sys.exit("The move would lose something: " + "; ".join(problems))
    print("Nothing lost: every row moved unchanged, the rest of the board as it was.")
    if not write:
        print("Dry run: nothing written. Rerun with --write to write and commit.")
        return
    with board_commit_lock(board):
        if subprocess.check_output(git + ["status", "--porcelain", board.name, "DONE.md", "log"]).strip():
            sys.exit(f"{board}, DONE.md or log/ has uncommitted changes; look at them and commit first.")
        _atomic_write_text(board, "\n".join(kept))
        _atomic_write_text(board.parent / "DONE.md", "\n".join(new_done))
        subprocess.run(git + ["add", board.name, "DONE.md"], check=True)
        subprocess.run(git + ["commit", "-q", "-m", f"Board: {len(moving)} Done rows moved to DONE.md",
                              board.name, "DONE.md"], check=True)
    print("Board: Done rows moved to DONE.md and committed.", file=sys.stderr)


# apply: op name -> (function, required fields, optional fields)
OPS = {
    "row": (lambda b, o: op_row(b, o["session"], {k: v for k, v in o.items() if k not in ("op", "session")}),
            ["session"], COLS),
    "note": (lambda b, o: op_note(b, o["worker"], o["text"]), ["worker", "text"], []),
    "ask": (lambda b, o: op_ask(b, o["session"], o["question"], o.get("force") == "yes"),
            ["session", "question"], ["force"]),
    "answer": (lambda b, o: op_answer(b, o["decisions"], o.get("said")), ["decisions"], ["said"]),
    "watch": (lambda b, o: op_watch(b, o["item"], o["condition"], o["action"]),
              ["item", "condition", "action"], []),
    "unwatch": (lambda b, o: op_unwatch(b, o["item"]), ["item"], []),
    "done": (lambda b, o: op_done(b, o["session"], o["issues"], o["outcome"], o.get("force") == "yes"),
             ["session", "issues", "outcome"], ["force"]),
}


def apply(b, path):
    """Run every change in a JSON file (a list of objects with an "op" key) on the board in
    memory; any error stops before anything is written."""
    try:
        ops = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except ValueError as e:
        sys.exit(f"{path} is not valid JSON: {e}")
    if not isinstance(ops, list):
        sys.exit(f"{path} must hold a JSON list of changes.")
    check_ops(b.path, ops)
    for o in ops:
        OPS[o["op"]][0](b, o)


def check_ops(board, ops):
    """Check every change before any runs: its fields, then every row cell's length, every
    Worktree cell's path and every repo name, all the refused cells listed at once."""
    long_cells, paths, refs_bad = [], [], []
    for n, o in enumerate(ops, 1):
        if not isinstance(o, dict) or o.get("op") not in OPS:
            sys.exit(f"Change {n}: needs \"op\", one of {', '.join(OPS)}.")
        _, required, optional = OPS[o["op"]]
        missing = [f for f in required if f not in o]
        extra = set(o) - set(required) - set(optional) - {"op"}
        if missing or extra:
            sys.exit(f"Change {n} ({o['op']}): " + "; ".join(
                (["missing " + ", ".join(missing)] if missing else []) +
                (["unknown " + ", ".join(sorted(extra))] if extra else [])))
        bad = [k for k, v in o.items() if k != "decisions" and not isinstance(v, str)]
        if bad or ("decisions" in o and not isinstance(o["decisions"], list)):
            sys.exit(f"Change {n} ({o['op']}): values are strings; decisions is a list.")
        if o["op"] == "row":
            long_cells += [f"change {n}, {p}" for p in
                           row_problems(o["session"], {k: v for k, v in o.items() if k in COLS})]
            paths += [f"change {n}, {p}" for p in worktree_problems(o["session"], o)]
            bad = repo_message(board, {k: v for k, v in o.items() if k in COLS and k != "session"})
        elif o["op"] in ("ask", "watch"):
            bad = unknown_refs(board, " ".join(o.get(k, "") for k in ("question", "item", "condition", "action")))
        else:
            bad = None
        if bad:
            refs_bad.append(f"change {n}: {bad}")
    refuse(cells_message(long_cells), path_message(paths), "\n".join(refs_bad) or None)


def commit(b, git, msg):
    with board_commit_lock(b.path):
        _atomic_write_text(b.path, "\n".join(b.lines))
        written = {append_log(b.path, w, t) for w, t in b.logs}
        paths = [b.path.name] + sorted(str(p.relative_to(b.path.parent)) for p in written)
        if b.done:  # newest first: the last row added goes on top
            done = done_lines(b.path)
            lo, _ = section(done, "Done")
            done[lo:lo] = list(reversed(b.done))
            _atomic_write_text(b.path.parent / "DONE.md", "\n".join(done))
            paths.append("DONE.md")
        subprocess.run(git + ["add"] + paths, check=True)
        if not subprocess.run(git + ["diff", "--cached", "--quiet", "--"] + paths).returncode:
            print(f"Nothing changed: {msg}", file=sys.stderr)  # 'repo=—' on a board with no Repo column
            return
        subprocess.run(git + ["commit", "-q", "-m", msg] + paths, check=True)
    if getattr(b, "forget_inboxes", None):
        try:
            agy.forget_inbox_seen(b.path, b.forget_inboxes)
        except OSError as e:
            print(f"warning: could not clear inbox cursor ({e})", file=sys.stderr)
    print(msg, file=sys.stderr)


SHOW_WIDTHS = {"session": 36, "state": 28, "waits": 40, "next": 50}
SHOW_USAGE = "show [--start | SESSION]"
_DATE_TIME = (
    r"\d{4}-\d{2}-\d{2}"
    r"(?:\s+\d{2}:\d{2}(?::\d{2}|(?!:\d{2}))|(?!\s+\d{2}:\d{2}))"
)
_STATE_DATE_PREFIX = re.compile(
    r"^([^\s(,;:—–]+)"
    r"(?:"
    r"(?:\s*[:;,—–]|\s+-)?\s*\((?:(?:since|at)\s+)?" + _DATE_TIME
    + r"(?:(?:\s*[:;,—–]\s*|\s+-\s+|\s+)([^)]*))?\)"
    r"|"
    r"(?:\s+(?:since|at)|\s*[:;,—–]|\s+-)?\s+" + _DATE_TIME + r"(?=$|\s|[:;,—–])"
    r")"
    r"(?:\s*[:;,—–]\s*|\s+-\s+|\s+)?(.*)$"
)
_STATE_PAREN_DATE = re.compile(
    r"^([^\s(,;:—–]+(?:\s*[:;,—–]|\s+-)?\s*\([^)]*?\S)"
    r"(?:\s*[:;,—–]\s*|\s+-\s+)(?:(?:since|at)\s+)?"
    + _DATE_TIME + r"\)"
)


def compact_state(text):
    """Drop a leading '(YYYY-MM-DD HH:MM):' (or 'since YYYY-MM-DD ...') date from a State cell
    so `show --start` keeps the state word and the description after the date."""
    s = " ".join(text.split())
    m = _STATE_DATE_PREFIX.match(s)
    if m:
        head = m.group(1)
        parts = [p.strip() for p in (m.group(2), m.group(3)) if p and p.strip()]
        return f"{head}: {'; '.join(parts)}" if parts else head
    return _STATE_PAREN_DATE.sub(r"\1)", s, count=1)


def repo_tag(row):
    """' (alpha)' for a row whose Repo cell names a repo, else '' (the default repo)."""
    name = blank(row.get("repo", ""))
    return f" ({name})" if name else ""


def format_show_start(lines):
    """Compact board view for the start: open decisions in full, one short line per Active row
    (name, state without leading date, waits on, next action; each cut to SHOW_WIDTHS), Watching
    by item only."""
    out = []
    lo, hi = section(lines, "Waiting on owner")
    decisions = [cells(lines[i]) for i in range(lo, hi)]
    if decisions:
        out.append(f"Waiting on owner ({len(decisions)}):")
        for c in decisions:
            out.append("  " + "  ".join(c))
    else:
        out.append("Waiting on owner: none.")
    rows = active_rows(lines)
    if rows:
        out.append(f"Active ({len(rows)}):")
        for r in rows:
            out.append(
                f"  {cut(key(r['session']), SHOW_WIDTHS['session'])}{repo_tag(r)}"
                f"  [{cut(compact_state(r['state']), SHOW_WIDTHS['state'])}]"
                f"  waits on: {cut(r['waits'], SHOW_WIDTHS['waits'])}"
                f"  next: {cut(r['next'], SHOW_WIDTHS['next'])}"
            )
    else:
        out.append("Active: none.")
    if "## Watching" in lines:
        lo, hi = section(lines, "Watching")
        watching = [cells(lines[i]) for i in range(lo, hi)]
        if watching:
            out.append(f"Watching ({len(watching)}):")
            for c in watching:
                out.append(f"  {c[0] if c else ''}")
        else:
            out.append("Watching: none.")
    old_done = table_rows(lines, "Done")
    if old_done:
        out.append(f"The board still holds {len(old_done)} Done rows: `board.py archive-done` "
                   "moves them to DONE.md.")
    return out


def format_show_row(lines, name):
    """One Active row in full (all columns untruncated) plus its open decisions, or None."""
    target = name.strip().strip("`")
    if not target or any(ch.isspace() for ch in target):
        return None
    row = row_for(lines, target)
    if row is None:
        return None
    out = [f"{label}: {row[col] or '—'}" for col, label in HEADERS.items()
           if col not in OPTIONAL or blank(row[col])]
    row_key = key(row["session"])
    lo, hi = section(lines, "Waiting on owner")
    row_decisions = []
    for i in range(lo, hi):
        c = cells(lines[i])
        if len(c) > 1:
            asked_for = key(c[1])
            owner = row_for(lines, asked_for)
            if asked_for == row_key or (owner is not None and key(owner["session"]) == row_key):
                row_decisions.append(c)
    if row_decisions:
        out.append("Waiting on owner:")
        for c in row_decisions:
            out.append("  " + "  ".join(c))
    return out


def show_board(board, lines, args):
    """`show`: default whole-board summary; `--start` compact start view; `SESSION` one row in full."""
    if not args:
        shown = 0
        lo, hi = section(lines, "Waiting on owner")
        for i in range(lo, hi):
            print("  ".join(cells(lines[i])))
            shown += 1
        for r in active_rows(lines):
            print(f"{r['session']}{repo_tag(r)}  [{r['state']}]  waits on: {r['waits']}  next: {r['next']}")
            shown += 1
        if "## Watching" in lines:
            lo, hi = section(lines, "Watching")
            for i in range(lo, hi):
                c = cells(lines[i])
                print(f"watching: {c[0]}  when: {c[1]}  then: {c[2]}")
                shown += 1
        if not shown:
            print(f"{board}: no open decisions, no Active rows, nothing watched.")
        old_done = table_rows(lines, "Done")
        if old_done:
            print(f"The board still holds {len(old_done)} Done rows: `board.py archive-done` moves "
                  "them to DONE.md.")
        return
    if args == ["--start"]:
        print("\n".join(format_show_start(lines)))
        return
    if len(args) == 1 and not args[0].startswith("-"):
        out = format_show_row(lines, args[0])
        if out is None:
            sys.exit(f"No Active row for {args[0]}.")
        print("\n".join(out))
        return
    sys.exit(SHOW_USAGE)


def _notify_live_workers_of_address(board, lines, git, prev_addr, new_addr, vendor, notify):
    """When ADDRESS changed (or --notify), tell live workers the new orchestrator address:
    - Live Claude workers with a running `wait-message` receive the notice directly in
      `.kit-messages/` when NOTIFY is True (zero disruption).
    - Other live Claude workers are listed with their exact `board.py send` (agy seat) or
      `SendMessage` socket (Claude seat) line.
    - Live agy workers are noted (their `.agy-kit/report` reads ADDRESS on every report)."""
    changed = bool(prev_addr.get("line1")) and prev_addr.get("line1") != new_addr
    if not notify and not changed:
        return
    rows = active_rows(lines)
    if not rows:
        return
    claude_rows = [r for r in rows if vendors.vendor_of(r) == "claude"]
    agy_rows = [key(r["session"]) for r in rows if vendors.vendor_of(r) == "agy"]
    cop_rows = [key(r["session"]) for r in rows if vendors.vendor_of(r) == "copilot"]
    if not claude_rows and not notify:
        return
    live_claude = []
    if claude_rows:
        # Check Claude liveness only; never query Herdr for agy/copilot rows during `here` since
        # `.agy-kit/report` / `.copilot-kit/report` read ADDRESS dynamically on every report.
        prev_agy, prev_cop = AGY["on"], COPILOT["on"]
        AGY["on"] = COPILOT["on"] = False
        try:
            for row, sid, pid, sock, how in liveness(board, lines):
                if vendors.vendor_of(row) == "claude" and is_live(how):
                    live_claude.append((row, key(row["session"]), pid, sock))
        finally:
            AGY["on"], COPILOT["on"] = prev_agy, prev_cop
    if not live_claude and not (notify and (agy_rows or cop_rows)):
        return
    if vendor == "agy":
        notice = (f"Orchestrator moved to an agy seat ({new_addr}, ADDRESS updated). Append every "
                  "report to your inbox file (there is no Claude uds: socket) and keep "
                  f"`python3 {_KIT}/board.py wait-message` running in the background in your "
                  "worktree so messages in `.kit-messages/` wake you.")
    elif prev_addr.get("vendor") == "agy":
        notice = (f"Orchestrator moved to a Claude seat ({new_addr}, ADDRESS updated). Read ADDRESS "
                  f"and send reports to {new_addr}; you do not need to re-arm wait-message.")
    else:
        notice = (f"Orchestrator address moved to {new_addr} (ADDRESS updated); read ADDRESS "
                  "and send reports there.")
    if live_claude:
        print("Live Claude worker(s) for new ADDRESS:")
        default_acct = ACCOUNT["folder"] or os.environ.get("CLAUDE_CONFIG_DIR") or default_folder()
        for row, name, pid, sock in live_claude:
            msg_dir = kit_messages_dir(board, row)
            wpid = kit_message_waiter(msg_dir, session_pid=pid) if msg_dir else None
            r_sid = full_id(row)
            r_entry, _ = _find_claude_entry(r_sid, pid, default_acct) if r_sid else (None, "missing")
            r_acct = ((r_entry or {}).get("_account")
                      or (process_account(pid) if pid else None)
                      or default_acct)
            has_hook, mb_name, _ = agy.claude_has_mailbox_hook(name, r_sid, current_account=r_acct)
            if notify and has_hook:
                nid = agy.new_send_id(mb_name)
                nudge_ok = False
                try:
                    written_at = stamp()
                    written_ep = time.time()
                    agy.deliver_mailbox_message(mb_name, nid, notice, written_at=written_at, written_epoch=written_ep)
                    if wpid and msg_dir:
                        try:
                            deliver_kit_wake_nudge(msg_dir, nid, written_at=written_at)
                            nudge_ok = True
                        except OSError:
                            nudge_ok = False
                    agy.write_send({
                        "id": nid, "kind": "send", "board": agy.normalize_utf8_text(str(board.resolve())),
                        "row": name, "worker": mb_name, "vendor": "claude",
                        "sender": "orchestrator", "recipient": name,
                        "written_at": written_at, "written_epoch": written_ep,
                        "finished_at": written_at, "finished_epoch": written_ep,
                        "waited_seconds": 0, "preview": cut(notice, 200),
                        "status": "queued", "delivery_mode": "mailbox_wait_message" if nudge_ok else "mailbox_hook",
                        "reason": f"ADDRESS update queued for {name}" + ("" if nudge_ok else " (no wait-message)"),
                        "reason_kind": "address_notify", "acknowledged": False,
                    })
                except (OSError, ValueError) as e:
                    print(f"  {name}: could not deliver to mailbox ({e})")
                else:
                    try:
                        tfiles = last_transcripts(r_sid, r_acct) if r_sid else []
                        is_busy = bool(tfiles) and not all(transcript_turn_ended(f) for f in tfiles)
                    except (OSError, ValueError):
                        is_busy = False
                    agy_log_commit(board, git, name,
                                   f"Queued new ADDRESS ({new_addr}) in mailbox ({nid}) for {name} "
                                   f"at {{now}}" + (f" (wait-message pid {wpid})" if nudge_ok else ""),
                                   f"Board: {name} address notified", best_effort=True)
                    if nudge_ok or is_busy:
                        print(f"  notified {name} via mailbox ({nid}, {written_at}"
                              + (f", wait-message pid {wpid})" if nudge_ok else ")"))
                        if vendor == "agy":
                            continue
                    else:
                        print(f"  queued in mailbox for {name} ({nid}, {written_at}; idle with no wait-message; "
                              "will be injected on its next turn, or force stop-and-wake via `board.py send --via-wake`)")
                        if vendor == "agy":
                            continue
            elif notify and wpid:
                try:
                    fname, _, delivered_at = deliver_kit_message(msg_dir, "orchestrator", name, notice)
                except OSError as e:
                    print(f"  {name}: could not deliver to {msg_dir} ({e})")
                else:
                    agy_log_commit(board, git, name,
                                   f"Notified {name} of new ADDRESS ({new_addr}) via {KIT_MESSAGES_DIR}/{fname} "
                                   f"at {{now}} (wait-message pid {wpid})",
                                   f"Board: {name} address notified", best_effort=True)
                    print(f"  notified {name} via {KIT_MESSAGES_DIR}/{fname} (wait-message pid {wpid}, {delivered_at})")
                    if vendor == "agy":
                        continue
            if vendor == "agy":
                print(f"  notify {name}: python3 {shlex.quote(_KIT)}/board.py send {shlex.quote(name)} "
                      f"{shlex.quote(notice)}")
            else:
                target = f"uds:{sock}" if sock else name
                print(f"  notify {name} by SendMessage ({target}): {notice}")
    if notify and agy_rows:
        print(f"Active agy row(s) ({', '.join(agy_rows)}): `.agy-kit/report` reads ADDRESS on each report.")
    if notify and cop_rows:
        print(f"Active copilot row(s) ({', '.join(cop_rows)}): `.copilot-kit/report` reads ADDRESS on each report.")


def main(argv):
    for _sname in ("stdout", "stderr"):
        _stream = getattr(sys, _sname, None)
        if _stream is not None and hasattr(_stream, "buffer"):
            _enc = (getattr(_stream, "encoding", None) or "").lower().replace("-", "").replace("_", "")
            if _enc in ("ascii", "ansix3.41968", "ansix341968"):
                setattr(sys, _sname, io.TextIOWrapper(
                    _stream.buffer, encoding="utf-8", errors="replace", line_buffering=_stream.isatty()))
    if argv[:1] == ["wait-message"]:
        wait_message_cmd(argv[1:])
        return
    board = pathlib.Path("BOARD.md")
    if argv[:1] == ["--board"]:
        board, argv = pathlib.Path(argv[1]), argv[2:]
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return
    cmd, args = argv[0], argv[1:]
    if cmd == "wait-message":
        wait_message_cmd(args)
        return
    git = ["git", "-C", str(board.parent.resolve())]
    lines = board.read_text(encoding="utf-8").split("\n")
    ACCOUNT["folder"], ACCOUNT["earlier"] = account_folder(board), earlier_folders(board)
    AGY["on"] = agy_on(board)
    COPILOT["on"] = copilot_on(board)

    if cmd == "show":
        show_board(board, lines, args)
        return
    if cmd == "resume":
        resume(board, lines, args)
        return
    if cmd == "alive":
        alive(board, lines)
        return
    if cmd == "account":
        account(board, lines, git, args)
        return
    if cmd == "context":
        context(board, lines)
        return
    if cmd == "start":
        start(board, args)
        return
    if cmd == "claude":
        run_claude(board, args)
        return
    if cmd == "brief":
        brief(board, lines, git, args)
        return
    if cmd == "launch":
        launch(board, lines, git, args)
        return
    if cmd == "wake":
        wake(board, lines, git, args)
        return
    if cmd == "stop":
        agy_stop(board, lines, git, args)
        return
    if cmd == "send":
        agy_send(board, lines, git, args)
        return
    if cmd == "sends":
        agy_sends(board, args)
        return
    if cmd == "wait-notice":
        agy_wait_notice(board, args)
        return
    if cmd == "retire":
        retire(board, lines, git, args)
        return
    if cmd == "inbox":
        inbox(board, git, args)
        return
    if cmd == "mergeable":
        return mergeable(board, args)
    if cmd == "pr":
        return pr_command(board, args)
    if cmd == "reviews":
        return reviews_command(board, args)
    if cmd == "sweep":
        return sweep(board, lines, git, args)
    if cmd == "sync":
        sync(board, lines)
        return
    if cmd == "check":
        own_account_line()
        problems = []
        if board_status_porcelain(board, git, read_only=True).strip():
            problems.append("the state folder has uncommitted changes")
        reading = start_reading(board)
        if problems:
            print("\n".join(reading))
            sys.exit("Not ready to clear: " + "; ".join(problems) + ".")
        print("Ready to clear: the state folder is committed.")
        for line in reading:
            print(line)
        if table_rows(lines, "Done"):
            print("Note: the board still holds a Done table; "
                  "`board.py archive-done` moves it to DONE.md.")
        return
    if cmd == "here":
        if any(a != "--notify" for a in args):
            sys.exit("here [--notify]")
        notify = "--notify" in args
        prev_addr = parse_address(board)
        sock = os.environ.get("CLAUDE_CODE_MESSAGING_SOCKET")
        if sock:
            address = board.parent / "ADDRESS"
            new_addr = f"uds:{sock}"
            text = (f"{new_addr}\n\norchestrator's address since {stamp()}, written by "
                    "`board.py here`. Send reports here first, and by name only when this "
                    "address fails.\n")
            # No `herdr pane:` line: nothing is typed into this session's pane. An agy worker's
            # report script queues a notice that the watcher (`wait-notice`) reads; a report script
            # staged before the watcher finds no pane here and queues a failed nudge instead.
            with board_commit_lock(board):
                _atomic_write_text(address, text)
                subprocess.run(git + ["add", "ADDRESS"], check=True)
                if subprocess.run(git + ["diff", "--cached", "--quiet", "ADDRESS"]).returncode:
                    subprocess.run(git + ["commit", "-q", "-m", f"Address: {new_addr}", "ADDRESS"], check=True)
            print(new_addr)
            _notify_live_workers_of_address(board, lines, git, prev_addr, new_addr, "claude", notify)
            return
        if agy.is_agy_session():
            pid, start_time = agy.ancestor_agy_process()
            if not pid:
                print("board.py here: running inside agy's sandbox (host /proc has no agy ancestor); "
                      "run again outside the sandbox.", file=sys.stderr)
                sys.exit(3)
            pane = None
            if os.environ.get("HERDR_ENV") == "1":
                agents, why = agy.list_agents()
                if agents is None:
                    print(f"board.py here: running inside agy's sandbox or Herdr is unreachable ({why}); "
                          "run again outside the sandbox.", file=sys.stderr)
                    sys.exit(3)
                pane, _, _, _ = agy.ancestor_pane("agy", agents=agents)
            conv = (os.environ.get("ANTIGRAVITY_CONVERSATION_ID") or "").strip()
            if not (conv and agy.SESSION_ID.match(conv)):
                st = agy.status(agy.ORCHESTRATOR)
                st_conv = st.get("conversation_id") if isinstance(st, dict) else ""
                conv = st_conv.strip() if isinstance(st_conv, str) and agy.SESSION_ID.match(st_conv.strip()) else ""
            if not conv:
                sys.exit("board.py here: $ANTIGRAVITY_CONVERSATION_ID is missing or invalid (and no "
                         "orchestrator status file names a conversation).")
            address = board.parent / "ADDRESS"
            new_addr = f"agy:{conv}"
            # Deliberately omits `herdr pane:` / `herdr session:` / `herdr pid:` so even older
            # staged `.agy-kit/report` copies never attempt PTY typing into an agy pane.
            lines_out = [
                new_addr,
                "",
                f"orchestrator's address since {stamp()}, written by `board.py here`.",
                "The orchestrator is an agy session (no Claude uds: socket): append every report",
                "to your inbox file (`board.py wait-notice` and `board.py sweep` read it).",
                "",
                "orchestrator vendor: agy",
                f"agy conversation: {conv}",
                f"agy pid: {pid}:{start_time}",
            ]
            if pane:
                lines_out.append(f"agy pane: {pane}")
            with board_commit_lock(board):
                _atomic_write_text(address, "\n".join(lines_out) + "\n")
                subprocess.run(git + ["add", "ADDRESS"], check=True)
                if subprocess.run(git + ["diff", "--cached", "--quiet", "ADDRESS"]).returncode:
                    subprocess.run(git + ["commit", "-q", "-m", f"Address: {new_addr}", "ADDRESS"], check=True)
            init_inbox_seen(board)
            print(new_addr)
            print("orchestrator vendor: agy")
            print(f"agy pid: {pid}:{start_time}")
            if pane:
                print(f"agy pane: {pane}")
            _notify_live_workers_of_address(board, lines, git, prev_addr, new_addr, "agy", notify)
            return
        sys.exit("CLAUDE_CODE_MESSAGING_SOCKET is not set: run this from the orchestrator's own "
                 "Bash tool.")
    if cmd == "migrate":
        migrate(board, git, args)
        return
    if cmd == "archive-done":
        archive_done(board, git, args)
        return
    if board_status_porcelain(board, git, board.name, "DONE.md", "log").strip():
        sys.exit(f"{board}, DONE.md or log/ has uncommitted changes; look at them and commit first.")

    b = Board(board)
    if cmd == "row":
        pairs = [a.split("=", 1) for a in args[1:]]
        if any(len(p) != 2 for p in pairs):
            sys.exit("row SESSION col=value ...")
        op_row(b, args[0], dict(pairs))
    elif cmd == "note" and len(args) == 2:
        op_note(b, *args)
    elif cmd == "done" and len([a for a in args if a != "--force"]) == 3:
        op_done(b, *[a for a in args if a != "--force"], force="--force" in args)
    elif cmd == "ask" and len([a for a in args if a != "--force"]) == 2:
        op_ask(b, *[a for a in args if a != "--force"], force="--force" in args)
    elif cmd == "answer":
        said = None
        if "--said" in args:
            at = args.index("--said")
            said, args = args[at + 1], args[:at] + args[at + 2:]
        op_answer(b, args, said)
    elif cmd == "renumber":
        op_renumber(b, args)
        if not b.msgs:
            return
    elif cmd == "watch" and len(args) == 3:
        op_watch(b, *args)
    elif cmd == "unwatch" and len(args) == 1:
        op_unwatch(b, args[0])
    elif cmd == "apply" and len(args) == 1:
        apply(b, args[0])
        if not b.msgs:
            sys.exit(f"{args[0]} holds no changes.")
    elif cmd == "place":
        before = list(b.lines)
        msg = place(board, b.lines, args)
        if b.lines == before:
            print(msg + " (board unchanged)", file=sys.stderr)
            return
        b.msgs.append(msg[len("Board: "):])
    else:
        sys.exit(__doc__)
    commit(b, git, "Board: " + "; ".join(b.msgs))
    for row in b.forget:
        is_h, real_v, _, h_rec, h_prob = real_herdr_info(row, board=board)
        rkey = key(row["session"])
        has_cmeta = bool(agy.MAILBOX_NAME.match(rkey) and os.path.lexists(str(agy.claude_meta_path(rkey))))
        if is_h:
            agy_forget(row, vendor=real_v, rec=(h_rec if not h_prob else {}))
        if not is_h or vendors.vendor_of(row) not in HERDR_VENDORS or has_cmeta:
            claude_forget(row)


if __name__ == "__main__":
    main(sys.argv[1:])
