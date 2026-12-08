#!/usr/bin/env python3
"""Edit the orchestrator's BOARD.md and commit it.

  board.py row SESSION col=value ...   set cells of an Active row (adds the row if new); a cell
                                       is one line of at most 120 characters as written ({now}
                                       counts as 5), and a refusal lists every cell too long,
                                       with its length
  board.py note WORKER TEXT            append TEXT, stamped with the time, to log/WORKER.md
  board.py apply FILE                  run the changes in a JSON file, all in one commit or none
                                       (format below); checks every cell of every change first
  board.py done SESSION ISSUES OUTCOME [--force]
                                       move a row from Active to the top of DONE.md beside
                                       the board, dated today; refuses while its worktree
                                       exists or `claude agents --all` still lists its session
  board.py retire SESSION --to DIR [--outcome TEXT] [--also SHORT_ID ...] [--owner-agreed] [--dry-run]
                                       for closed-out work: refuses on commits on no remote,
                                       changed tracked files, a running session, (inside Herdr) a
                                       workspace open on the worktree, or an entry of the report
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
  board.py show                        open decisions, each Active row's state, Watching rows
  board.py check                       is everything in the state folder committed? Also the
                                       words of the files read at a start (LOCAL.md, BOARD.md,
                                       CHARTER.md, COMMANDS.md), with a warning per file past
                                       its limit and past 19,000 in all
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
                                       FOLDER is logged in and trusts the checkout, this is
                                       LOCAL.md's node, the state folder is committed, and every
                                       live worker is idle and listed (it is stopped, once
                                       agreed: a prompt, or --stop); then writes LOCAL.md, then account.env, and
                                       prints the orchestrator's restart line. Without a
                                       terminal, --yes is needed. Removes nothing
  board.py start [--dry-run] [--restarted]
                                       start the orchestrator under account.env's account, in the
                                       checkout, with /orchestrator as its first prompt;
                                       refuses off LOCAL.md's node, while the ADDRESS process
                                       holds its socket, and inside a Claude session;
                                       --restarted (after a reboot or a move) skips the first two
  board.py claude ARGS...              claude ARGS under account.env's account; for attach, stop,
                                       logs, respawn and rm ID, under the account that lists ID
                                       live (refused when its entry is settled), on LOCAL.md's node
  board.py context                     each Active row's context in tokens (its last turn) and
                                       minutes idle, marked past 400k; then this orchestrator's
                                       own, found by the ADDRESS socket's process (then forward
                                       through each /clear, by the transcripts' derived-from
                                       links) or else the newest transcript of the main checkout
                                       (it says which)
  board.py here                        write this session's socket address to ADDRESS beside
                                       the board, where workers send first
  board.py resume [--message-file FILE]
                                       the node in LOCAL.md, this host, and a wake command for
                                       each Active row whose session is dead; the command sends
                                       FILE's text as the message. When a cache-keeping hook's
                                       lines ("cache-tax:") are in a session's transcript and its cache is cold
                                       (last turn over an hour old), a line says the first
                                       prompt will be dropped and what paying costs
  board.py brief NAME --from DRAFT [--out FILE] [--in DIR]
                                       a worker's brief: DRAFT with {owner_rules} (every LOCAL.md
                                       note that begins "Briefs also carry", word for word),
                                       {rules}, {address}, {inbox}, {handoff_rules}, {name} and
                                       {owner_name} filled from LOCAL.md. {inbox} is INBOX_<row>.md
                                       in DIR or the row's worktree, else inbox/NAME.md here.
                                       Prints it, or writes FILE (committed when in this folder)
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
                                       --dry-run prints the commands
  board.py wake NAME [--message-file FILE] [--wait SECONDS] [--dry-run]
                                       wake a row's session as COMMANDS.md, Wake a worker: the
                                       line `resume` prints (FILE's text as the message, else
                                       one asking for a line back), then its transcript read
                                       for a turn or a prompt a hook dropped, and with
                                       HERDR_ENV=1 the session attached in its workspace (opened
                                       if none is) in a pane that runs only its shell. A live
                                       row is only attached. Sends nothing again: after a drop
                                       it prints the socket and the one message to send
  board.py inbox [--since "YYYY-MM-DD HH:MM"]
                                       worker inbox entries from that minute on (default: the
                                       minute of the last board commit)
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

Columns: session kind model worktree issues handoff state waits contact jobs next id prs
(id is the worker's full session id; prs the PRs the row owns). Every value may contain {now},
filled with the time ("YYYY-MM-DD HH:MM"). apply's FILE is a JSON list, for example:

  [{"op": "row", "session": "orc-7", "state": "waiting-review", "prs": "#70 open head abc1234"},
   {"op": "note", "worker": "orc-7", "text": "Pushed abc1234 at {now}; review requested"},
   {"op": "ask", "session": "orc-7", "question": "Merge #70?"},
   {"op": "answer", "decisions": ["D4"], "said": "yes, merge it"},
   {"op": "watch", "item": "#70", "condition": "a review", "action": "tell the worker"},
   {"op": "unwatch", "item": "#69"},
   {"op": "done", "session": "orc-6", "issues": "#6, PR #60", "outcome": "merged"}]
  (done and ask also take "force": "yes")

The board is BOARD.md in the current folder, or --board PATH. LOCAL.md sits beside it and names
the checkout and the handoffs folder. account.env beside it, if present, names the Claude config
folder (the account) every `claude` call and printed command runs under
("CLAUDE_CONFIG_DIR=/abs/path"; written from LOCAL.md's "- Claude config folder:" line on the first
run of a state folder made before it); transcripts are read from that folder's projects folder. A
worker's log is log/WORKER.md beside the board. sync and ask run `gh` from the checkout. alive and
resume find live sessions in /proc (by the session's tasks folder, else by a process running in
the row's worktree), else in `claude agents --json`; sockets sit beside
$CLAUDE_CODE_MESSAGING_SOCKET. With HERDR_ENV=1, retire asks `herdr worktree list` whether a
Herdr workspace is open on the worktree. Every write refuses while BOARD.md, DONE.md or log/ has
uncommitted changes, so another writer's edit is never overwritten unseen.

For tests, $BOARD_NOW ("YYYY-MM-DD HH:MM"), $BOARD_PROC, $BOARD_PROJECTS, $BOARD_CLAUDE,
$BOARD_HERDR, $BOARD_GH and $BOARD_SQUEUE stand in for the clock, /proc, the transcripts folder,
`claude`, `herdr`, `gh` and `squeue`.
"""
import calendar
import datetime
import json
import os
import pathlib
import re
import shlex
import shutil
import socket
import subprocess
import sys
import time

# Column key -> Active table header. Cells are found by header, so a board made before a column
# existed still reads; a write adds the missing column at the end.
HEADERS = {
    "session": "Session", "kind": "Kind", "model": "Model / effort",
    "worktree": "Worktree / branch", "issues": "Issues / PRs", "handoff": "Handoff",
    "state": "State", "waits": "Waits on", "contact": "In contact with",
    "jobs": "Jobs (ID, output)", "next": "Next action", "id": "Session id", "prs": "PRs owned",
}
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


def append_log(board, worker, text):
    """Append one stamped line to the worker's log; return the path written."""
    path = log_path(board, worker)
    path.parent.mkdir(exist_ok=True)
    if not path.exists():
        path.write_text(f"# {key(worker)}\n\nOne line per event, oldest first.\n\n")
    with path.open("a") as fh:
        fh.write(f"- {stamp()} {' '.join(text.split())}\n")
    return path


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


def upgrade_active(lines):
    """Add any column in HEADERS that the Active table lacks, at the end, filled with '—'."""
    names = header(lines, "Active")
    missing = [h for h in HEADERS.values() if h not in names]
    if missing:
        lo, hi = section(lines, "Active")
        lines[lo - 2] = fmt(names + missing)
        lines[lo - 1] = "|" + "---|" * (len(names) + len(missing))
        for i in range(lo, hi):
            lines[i] = fmt(cells(lines[i]) + ["—"] * len(missing))
    return names + missing


def local_value(board, label):
    """The value after '- <label>...:' in LOCAL.md beside the board, without backticks."""
    local = board.parent / "LOCAL.md"
    if local.exists():
        for line in local.read_text().splitlines():
            m = re.match(rf"- {re.escape(label)}( \([^)]*\))?:\s*(.+)", line)
            if m:
                value = m.group(2).strip().strip("`").split("`")[0].strip()
                # "- Review bot: none" is how LOCAL.md leaves an optional setting off.
                return None if value.lower() in UNSET else value
    return None


UNSET = ("none", "off", "no", "-")


def worktree_path(checkout, row):
    """The folder a row's worker runs in: the first path in its Worktree cell (relative to the
    checkout unless absolute; in backticks, or else the first word holding a "/"), else the
    checkout."""
    cell = row["worktree"]
    found = [f.strip() for f in re.findall(r"`([^`]*/[^`]*)`", cell)] or [
        w.strip(",;()") for w in cell.split() if "/" in w and "`" not in w]
    for path in found:
        path = path.rstrip("/")
        return path if path.startswith("/") else f"{checkout}/{path}"
    return checkout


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
    return os.path.dirname(sock) if sock else None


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
        for name in os.listdir(sockets):
            if name.endswith(".sock") and name[:-5].isdigit():
                try:
                    found[int(name[:-5])] = os.readlink(str(proc / name[:-5] / "cwd"))
                except OSError:
                    found[int(name[:-5])] = None
    return found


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
    return how in ("tasks", "folder", "listed")


def stale_line(name, sid):
    """What `alive`, `resume`, `account` and `sweep` print for a stale entry: what lists it and
    the stop line, under the account that lists it."""
    e = LISTED.get(sid) or {}
    when = started(e)
    return (f"{name}  stale: `claude agents` lists it {e.get('state', '?')}"
            + (f" (woken {when:%Y-%m-%d %H:%M})" if when else "") + ", but no process on this node "
            f"holds it; stop the entry: `{claude_line(e.get('_account'))} stop {e.get('id') or sid[:8]}`")


def liveness(board, lines):
    """Each Active row as (row, session id or None, pid or None, socket path or None, how).
    how says what showed the session live: "tasks" (its process holds the session's tasks
    folder), "folder" (a process with a socket runs in the row's own worktree), "listed"
    (`claude agents --json` lists it, no process was found, and it was woken less than
    STALE_AFTER ago or its entry gives no time), "stale" (listed, no process, woken longer ago:
    an entry left by a session that ended, as on a new node; not live), or None (dead)."""
    live, sockets = live_sessions(), socket_dir()
    checkout = local_value(board, "Main checkout") or ""
    owners, listed, taken = None, None, set(live.values())
    out = []
    for r in active_rows(lines):
        sid = full_id(r)
        pid = live.get(sid) if sid else None
        how = "tasks" if pid else None
        if sid and not pid:
            if owners is None:
                owners, listed = socket_owners(), listed_sessions()
            wt = worktree_path(checkout, r)
            cand = owners.get(wt) if wt != checkout else None
            if cand and cand not in taken:
                pid, how = cand, "folder"
                taken.add(cand)
            elif sid in listed:
                LISTED[sid] = listed[sid]
                when = started(listed[sid])
                # A process with a socket in the entry's own folder may be this session (one
                # started in a job folder or the checkout, still without its tasks folder):
                # then it stays live, as before.
                held = os.path.realpath(listed[sid].get("cwd") or "/nonexistent") in {
                    os.path.realpath(f) for f in owners}
                how = "stale" if when and now() - when > STALE_AFTER and not held else "listed"
        sock = f"{sockets}/{pid}.sock" if pid and sockets else None
        out.append((r, sid, pid, sock if sock and os.path.exists(sock) else None, how))
    return out


def state_word(row):
    m = re.match(r"`?([a-z][a-z-]*)", row["state"].strip().lower())
    return m.group(1) if m else ""


def own_account_line():
    """Print a line when this shell (the orchestrator's) runs under another account than LOCAL.md
    names; `alive` and `check` both run it, so the sweep and the pre-clear check see it."""
    own = os.environ.get("CLAUDE_CONFIG_DIR") or default_folder()
    if ACCOUNT["folder"] and not same_folder(own, ACCOUNT["folder"]):
        print(f"Account: this session runs under {own}, but account.env names {ACCOUNT['folder']}. "
              "Restart it under that account (COMMANDS.md, Switch the account).")


def alive(board, lines):
    own_account_line()
    rows = liveness(board, lines)
    # Only a running row must have a process: the daemon stops idle sessions by itself.
    expected = [x for x in rows if x[1] and state_word(x[0]) == "running"]
    dead = [x for x in expected if not is_live(x[4])]
    if expected and len(dead) * 2 > len(expected):
        print(f"MOST WORKERS ARE DEAD ({len(dead)} of {len(expected)} running rows): the daemon "
              "probably restarted. See COMMANDS.md, After a daemon restart; `board.py resume` prints "
              "the wake commands.")
    if not socket_dir():
        print("CLAUDE_CODE_MESSAGING_SOCKET is not set here: no socket addresses.")
    for r, sid, pid, sock, how in rows:
        name = key(r["session"])
        if not sid:
            print(f"{name}  unknown (no session id in the row)")
        elif pid:
            runs_under = process_account(pid)
            other = ACCOUNT["folder"] and runs_under and not same_folder(runs_under, ACCOUNT["folder"])
            print(f"{name}  live  pid {pid}  " + (f"uds:{sock}" if sock else "no socket")
                  + ("" if how == "tasks" else "  (found by its folder)")
                  + (f"  <- runs under {runs_under}, not the account account.env names" if other else ""))
        elif how == "listed":
            print(f"{name}  live  (listed by `claude agents`; no process found, so no address)")
        elif how == "stale":
            print(stale_line(name, sid))
        else:
            word = state_word(r)
            print(f"{name}  dead" + ("  <- the row says running" if word == "running"
                                     else f" (row says {word or 'nothing'})"))


def resume(board, lines, args):
    checkout = local_value(board, "Main checkout") or "<Main checkout>"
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
    for r, sid, pid, _, how in liveness(board, lines):
        name = key(r["session"])
        forecast = None if is_live(how) else drop_forecast(sid)
        if pid:
            print(f"{name}: live (pid {pid}); not woken")
        elif how == "listed":
            print(f"{name}: live (listed by `claude agents`); not woken")
        elif how == "stale":
            print(f"{stale_line(name, sid)}; then wake it:")
            print(f"{name}: (cd {shlex.quote(session_cwd(checkout, r, sid))} && {claude_line()} --bg --resume {sid} {message})")
        elif sid and current is not None and sid not in current:
            print(f"{name}: (cd {shlex.quote(session_cwd(checkout, r, sid))} && {claude_line()} --bg --resume {sid} {message})"
                  "\n  new to this account: it comes back without Remote Control and at the account's "
                  f"default effort. For Remote Control, type /remote-control {name} in it "
                  f"(`{claude_line()} attach {sid[:8]}`; one dialog, Continue). Never send it /effort: "
                  "that sets the default for every session")
        elif sid:
            print(f"{name}: (cd {shlex.quote(session_cwd(checkout, r, sid))} && {claude_line()} --bg --resume {sid} {message})")
        else:
            print(f"{name}: no session id in the row (COMMANDS.md says where to find it)")
        if forecast:
            print(forecast)


CONTEXT_LIMIT = 400000  # tokens; past this a session hands off (workers) or suggests a clear

# Words read at every start (the skill's step 2), per file and in all. Past a limit, `check` warns
# that the start is getting heavy (a board of about 25 rows fits); a warning, never a refusal.
START_LIMITS = (("LOCAL.md", "state", 6500), ("BOARD.md", "state", 4500),
                ("CHARTER.md", "kit", 3500), ("COMMANDS.md", "kit", 5500))
START_TOTAL = 19000


def start_reading(board):
    """One line with the words of each file read at a start, and a warning per limit passed."""
    kit = pathlib.Path(local_value(board, "Kit") or pathlib.Path(__file__).resolve().parent)
    sizes, warn = [], []
    for name, where, limit in START_LIMITS:
        path = board if name == "BOARD.md" else (board.parent / name if where == "state" else kit / name)
        try:
            n = len(path.read_text().split())
        except OSError:
            continue
        sizes.append(f"{name} {n:,}")
        if n > limit:
            warn.append(f"Warning: {name} is {n:,} words, past its {limit:,}: "
                        + ("move dated notes, or a topic, to a file of its own behind a pointer that "
                           "says when to read it." if name == "LOCAL.md" else
                           "move finished rows off it (board.py retire, done)." if name == "BOARD.md" else
                           "a kit file: propose the cut to the owner."))
    total = sum(int(s.split()[-1].replace(",", "")) for s in sizes)
    if total > START_TOTAL:
        warn.append(f"Warning: the files read at a start hold {total:,} words, past {START_TOTAL:,}.")
    return [f"Start reading: {total:,} words ({', '.join(sizes)})."] + warn


def projects_dir():
    """Where transcripts are: $BOARD_PROJECTS, else the account's projects folder."""
    folder = ACCOUNT["folder"] or str(pathlib.Path.home() / ".claude")
    return pathlib.Path(os.environ.get("BOARD_PROJECTS", os.path.join(folder, "projects")))


def project_folder(path):
    """The transcript folder Claude Code uses for a session started in PATH."""
    return projects_dir() / re.sub(r"[^A-Za-z0-9]", "-", str(path))


def transcript(sid):
    """The largest transcript file of session SID in projects_dir(), or None."""
    files = sorted(projects_dir().glob(f"*/{sid}.jsonl"), key=lambda p: p.stat().st_size, reverse=True)
    return files[0] if files else None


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


def cleared_from(path):
    """The session ids a transcript says it was started from by a /clear: its "derived-from"
    entry, near the top, lists them with "via": "clear"."""
    with path.open(errors="ignore") as fh:
        for n, line in enumerate(fh):
            if n > 50:
                break
            if '"derived-from"' in line:
                try:
                    d = json.loads(line)
                except ValueError:
                    return []
                return [x.get("id") for x in d.get("sessions") or [] if x.get("via") == "clear"]
    return []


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


def own_session(board, row_ids):
    """The orchestrator's own session id and how it was found: the process that owns the socket
    named in ADDRESS, then forward through each /clear to its newest transcript; else the newest
    transcript in the main checkout's project folder that is no Active row's. (None, reason)
    when neither finds one."""
    address = board.parent / "ADDRESS"
    if address.exists():
        m = re.match(r"uds:.*/(\d+)\.sock\s*$", address.read_text().split("\n")[0])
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
    checkout = local_value(board, "Main checkout")
    if checkout:
        files = [p for p in project_folder(checkout).glob("*.jsonl")
                 if FULL_ID.fullmatch(p.stem) and p.stem not in row_ids]
        if files:
            newest = max(files, key=lambda p: p.stat().st_mtime)
            return newest.stem, ("by the newest transcript of the main checkout's project folder "
                                 "(ADDRESS names no live process; check it is this session)")
    return None, "no ADDRESS process and no transcript in the main checkout's project folder"


def context(board, lines):
    """Each Active row's context in tokens, its last turn and minutes idle; then this
    orchestrator's own."""
    entries, (sid, found) = context_entries(board, liveness(board, lines))
    print("%-28s %-5s %9s %9s %8s" % ("session", "live", "context", "last turn", "idle min"))
    for name, live, sid_, missing, tokens, when in entries:
        if missing:
            print("%-28s %-5s %s" % (name, live, missing))
            continue
        idle = max(0, int((now() - when).total_seconds() // 60)) if when else ""
        print("%-28s %-5s %9s %9s %8s%s" % (
            name, live, format(tokens or 0, ","), when.strftime("%H:%M") if when else "-", idle,
            f"  past {CONTEXT_LIMIT // 1000}k" if (tokens or 0) > CONTEXT_LIMIT else ""))
    print(f"Orchestrator session {sid[:8] if sid else 'not found'}: found {found}.")


def context_entries(board, rows):
    """([(name, live yes/no/?, session id, why there is no size or None, tokens, last turn)],
    (the orchestrator's own session id, how it was found)), the orchestrator last. ROWS is
    liveness()'s."""
    out = []

    def entry(name, live, sid):
        path = transcript(sid) if sid else None
        if not path:
            out.append((name, live, sid, "no session id" if not sid else "no transcript", None, None))
            return
        tokens, when = context_size(path)
        out.append((name, live, sid, None, tokens, when))

    for r, sid, pid, _, how in rows:
        entry(key(r["session"]), "yes" if is_live(how) else "no", sid)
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


def inbox(board, git, args):
    """Print inbox entries whose heading time is at or after --since or the last board commit."""
    if args[:1] == ["--since"]:
        since = datetime.datetime.strptime(args[1], "%Y-%m-%d %H:%M")
    else:
        since = last_board_commit(board, git)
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
    time is at or after SINCE: inbox/*.md here, INBOX_*.md at each worktree's root, and INBOX_*.md
    in the folder each Active row names (a worker started with --in DIR)."""
    checkout = local_value(board, "Main checkout")
    files = sorted((board.parent / "inbox").glob("*.md"))
    if checkout:
        files += sorted(pathlib.Path(checkout).glob(".claude/worktrees/*/INBOX_*.md"))
        for row in active_rows(board.read_text().split("\n")):
            folder = worktree_path(checkout, row)
            if folder != checkout and os.path.isdir(folder):
                files += sorted(pathlib.Path(folder).glob("INBOX_*.md"))
    seen, unique = set(), []
    for f in files:
        if os.path.realpath(str(f)) not in seen:
            seen.add(os.path.realpath(str(f)))
            unique.append(f)
    files = unique
    out = []
    for f in files:
        entry = None
        for line in f.read_text().splitlines() + ["## end"]:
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


def place(board, lines, args):
    """The place command; edits INDEX.md and the handoffs folder, and returns the board message."""
    folder = local_value(board, "Handoffs folder")
    if not folder:
        sys.exit("LOCAL.md names no handoffs folder ('- Handoffs folder: `PATH`').")
    handoffs = pathlib.Path(folder)
    index_file = handoffs / "INDEX.md"
    index = index_file.read_text().split("\n")
    names = upgrade_active(lines)
    col = names.index(HEADERS["handoff"])
    today_ = today()

    if args[:1] == ["--archive"]:
        name, reason = pathlib.Path(args[1]).name, args[2]
        archive_handoff(handoffs, index, name, reason)
        lo, hi = section(lines, "Active")
        for i in range(lo, hi):
            c = cells(lines[i])
            if f"active/{name}" in c[col]:
                c[col] = c[col].replace(f"active/{name}", f"archive/{name}")
                lines[i] = fmt(c)
        index_file.write_text("\n".join(index))
        return f"Board: handoff {name} archived"

    worker, src, topic, issues = args
    lo, hi = section(lines, "Active")
    i = find(lines, lo, hi, worker)
    if i is None:
        sys.exit(f"No Active row for {worker}.")
    name = f"{today_}_{topic}.md"
    row = cells(lines[i])
    previous = re.search(r"active/(\d{4}-\d{2}-\d{2}_[^`\s;)]+\.md)", row[col])
    shutil.copyfile(src, str(handoffs / "active" / name))
    print(f"copied {src} to {handoffs / 'active' / name}", file=sys.stderr)
    if previous and previous.group(1) != name and (handoffs / "active" / previous.group(1)).exists():
        archive_handoff(handoffs, index, previous.group(1), f"Replaced by `active/{name}`")
    values = {"File": f"`active/{name}`", "Topic": topic, "Issues / PRs": issues, "Written": today_,
              "Next action": "See the orchestrator's board"}
    ilo, ihi = section(index, "Active")
    j = find(index, ilo, ihi, f"active/{name}")
    if j is None:
        index.insert(ilo, index_row(index, "Active", values))
    else:
        index[j] = index_row(index, "Active", values)
    index_file.write_text("\n".join(index))
    row[col] = f"`active/{name}` (placed {today_})"
    lines[i] = fmt(row)
    return f"Board: {worker} handoff placed as {name}"


def raw_local_value(board, label):
    """The text after '- <label>:' in LOCAL.md as written, backticks kept; None if absent."""
    local = board.parent / "LOCAL.md"
    if local.exists():
        for line in local.read_text().splitlines():
            m = re.match(rf"- {re.escape(label)}( \([^)]*\))?:\s*(.+)", line)
            if m:
                return m.group(2).strip()
    return None


CARRY = "Briefs also carry"
# A BRIEF_TEMPLATE.md placeholder written by hand: "<what to produce>", "<yes / no>", "<links>".
# A <...> the drafter writes by hand: it may span lines and hold a <word> such as <owner>.
HAND_FILLED = re.compile(r'<(?:links|[A-Za-z"](?:[^<>]|<[a-z]+>)*?\s(?:[^<>]|<[a-z]+>)*)>')


def owner_rules(board):
    """Every LOCAL.md note that begins "Briefs also carry", word for word, as a brief's
    sub-bullets: the opening words and the ':' or ',' after them dropped, continuation lines
    kept. "  - none" when LOCAL.md has none, as a new setup's does."""
    local = board.parent / "LOCAL.md"
    out, inside = [], False
    for line in (local.read_text().splitlines() if local.exists() else []):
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


def inbox_path(board, lines, name, folder=None):
    """Where worker NAME appends its reports: INBOX_<row>.md at the root of FOLDER or of its
    row's worktree, else inbox/NAME.md in the state folder (a worker with no worktree)."""
    row = row_for(lines, name)
    if not folder and row:
        checkout = local_value(board, "Main checkout") or ""
        wt = worktree_path(checkout, row)
        folder = wt if wt != checkout else None
    if folder:
        return f"{folder.rstrip('/')}/INBOX_{key(row['session']) if row else name}.md"
    return str(board.parent.resolve() / "inbox" / f"{name}.md")


PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")


def brief(board, lines, git, args):
    """Expand the placeholders of a draft brief from LOCAL.md; print it, or write it to --out
    and commit it when it lies in the state folder."""
    if not args or args[0].startswith("-") or "--from" not in args:
        sys.exit("brief NAME --from DRAFT [--out FILE] [--in DIR]")
    name, opts = args[0], dict(zip(args[1::2], args[2::2]))
    unknown = set(opts) - {"--from", "--out", "--in"}
    if unknown:
        sys.exit(f"brief: unknown option(s) {' '.join(sorted(unknown))}")
    draft = pathlib.Path(opts["--from"]).read_text()
    draft = re.sub(r"\A<!--.*?-->\n", "", draft, flags=re.S)  # the template's note to the drafter
    state = board.parent.resolve()
    kit = local_value(board, "Kit") or str(pathlib.Path(__file__).resolve().parent)
    values = {
        "name": name,
        "owner_name": local_value(board, "Owner"),
        "rules": f"{kit}/RULES.md",
        "address": str(state / "ADDRESS"),
        "inbox": inbox_path(board, lines, name, opts.get("--in")),
        "handoff_rules": first_path(raw_local_value(board, "Handoff rules")),
        "owner_rules": owner_rules(board),
    }
    used = sorted(set(PLACEHOLDER.findall(draft)))
    missing = [u for u in used if u in values and not values[u]]
    if missing:
        sys.exit(f"LOCAL.md gives no value for: {', '.join('{' + m + '}' for m in missing)}.")
    left = [u for u in used if u not in values]
    if left:
        print(f"left as written (not a brief placeholder): {' '.join('{' + u + '}' for u in left)}",
              file=sys.stderr)
    text = PLACEHOLDER.sub(lambda m: values.get(m.group(1)) or m.group(0), draft)
    unfilled = HAND_FILLED.findall(text)
    if unfilled:
        print(f"warning: {len(unfilled)} <...> placeholder(s) still to write by hand, first: "
              f"{' '.join(unfilled[0].split())[:70]}", file=sys.stderr)
    row, checkout = row_for(lines, name), local_value(board, "Main checkout") or ""
    if "--in" in opts and not (row and os.path.realpath(worktree_path(checkout, row))
                               == os.path.realpath(opts["--in"])):
        print(f"warning: the sweep reads that inbox only when {name}'s row names the folder: "
              f"board.py row {name} worktree={opts['--in']}", file=sys.stderr)
    if "--out" not in opts:
        sys.stdout.write(text)
        return
    out = pathlib.Path(opts["--out"]).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text)
    print(f"wrote {out}; inbox {values['inbox']}", file=sys.stderr)
    if state in out.parents:
        rel = str(out.relative_to(state))
        subprocess.run(git + ["add", rel], check=True)
        if subprocess.run(git + ["diff", "--cached", "--quiet", rel]).returncode:
            subprocess.run(git + ["commit", "-q", "-m", f"Brief: {name}", rel], check=True)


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
        added = subprocess.run(git + ["add", ACCOUNT_FILE], stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE) if own else None
        done = own and not added.returncode and not subprocess.run(
            git + ["commit", "-q", "-m", f"Account: {ACCOUNT_FILE} from LOCAL.md's line", ACCOUNT_FILE],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE).returncode
        if own and not done:  # nothing left staged to stop a later switch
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
    return bool(a and b) and os.path.realpath(a) == os.path.realpath(b)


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


def listings(all_entries=True, empty_ok=False, folders=None):
    """`claude agents [--all] --json` under the account and each earlier one, every entry tagged
    with its folder ("_account"; None when account.env names no account). None when a listing fails:
    after a switch, a session the current account does not list may be listed by the old one.
    Empty output counts as a failure unless EMPTY_OK."""
    out = []
    for folder in folders or account_folders() or [None]:
        res = subprocess.run(claude_cmd() + ["agents"] + (["--all"] if all_entries else []) + ["--json"],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                             env=claude_env(folder))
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


def claude_env(folder=None):
    """The environment for a `claude` call: CLAUDE_CONFIG_DIR set to FOLDER, else to the account
    account.env names. None (this process's own environment) when neither is set."""
    folder = folder or ACCOUNT["folder"]
    return dict(os.environ, CLAUDE_CONFIG_DIR=folder) if folder else None


def claude_line(folder=None):
    """`claude` as printed for a person or a Herdr pane to run, the account in front."""
    folder = folder or ACCOUNT["folder"]
    return f"CLAUDE_CONFIG_DIR={shlex.quote(folder)} claude" if folder else "claude"


def agent_entry(short_or_full):
    """The `claude agents --all --json` entry whose id or sessionId is given, or None."""
    res = subprocess.run(claude_cmd() + ["agents", "--all", "--json"], stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, universal_newlines=True, env=claude_env())
    try:
        for a in json.loads(res.stdout):
            if short_or_full in (a.get("id"), a.get("sessionId")):
                return a
    except (ValueError, TypeError, AttributeError):
        pass
    return None


def keepwarm_armed(sid):
    """Has the launch prompt armed Keep Warm? Its reply is a local command's output line."""
    return any("keepwarm on for" in path.read_text(errors="ignore")
               for path in projects_dir().glob(f"*/{sid}.jsonl"))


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
    if subprocess.check_output(git + ["status", "--porcelain", board.name, "DONE.md", "log"]).strip():
        sys.exit(f"{board}, DONE.md or log/ changed while launching; the session {sid} runs, but "
                 "its id is not recorded. Commit, then `board.py row` it.")
    b = Board(board)
    op_row(b, row, {"id": sid})
    b.log(row, text)
    commit(b, git, f"Board: {row} id")


LAUNCH_USAGE = ("launch NAME --brief FILE [--in DIR | -w] [--model M] [--effort E] "
                "[--permission-mode P] [--row ROW] [--label L] [--keepwarm | --no-keepwarm] [--wait SECONDS] [--dry-run]")


def brief_message(board, name, brief_file, worktree=None):
    """The one message that starts a worker: where its brief is and where to reply."""
    addr_file = board.parent.resolve() / "ADDRESS"
    addr = addr_file.read_text().split("\n")[0].strip() if addr_file.exists() else ""
    text = (f"your brief is the file {brief_file}; read it in full and follow it as your starting "
            f"prompt. You are {name}" + (f", in the worktree {worktree} (enter it first)" if worktree else "")
            + ".")
    if addr:
        text += (f" Reply to {addr} (also the first line of the ADDRESS file the brief names) with one "
                 "line once you have read it.")
    return text


def worktree_of(checkout, folder):
    """The linked worktree of the checkout that is FOLDER or holds it, or None (also when git
    cannot list the checkout's worktrees)."""
    res = subprocess.run(["git", "-C", checkout, "worktree", "list", "--porcelain"], stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, universal_newlines=True)
    real, main = os.path.realpath(folder), os.path.realpath(checkout)
    for line in res.stdout.splitlines() if not res.returncode else []:
        wt = os.path.realpath(line[len("worktree "):]) if line.startswith("worktree ") else None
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


def launch(board, lines, git, args):
    """Start a worker as COMMANDS.md, Start a worker, says: start it with the message that points
    at its brief as its first prompt, record its full id in the row, and under Herdr open its
    worktree's workspace and attach it, then print its socket. With Keep Warm on, the first
    prompt is /keepwarm instead: wait until it is armed, then print the message for the
    orchestrator to send, since no command line can send a message to a session. Never stops or
    resumes a session. The row must exist; nothing but its Session id cell and its log is
    written."""
    flags = {"-w", "--keepwarm", "--no-keepwarm", "--dry-run"}
    if not args or args[0].startswith("-"):
        sys.exit(LAUNCH_USAGE)
    name, rest, opts = args[0], args[1:], {}
    while rest:
        a = rest.pop(0)
        if a in flags:
            opts[a] = True
        elif a in ("--brief", "--in", "--model", "--effort", "--permission-mode", "--row", "--wait",
                   "--label") and rest:
            opts[a] = rest.pop(0)
        else:
            sys.exit(LAUNCH_USAGE)
    if "--brief" not in opts or ("-w" in opts and "--in" in opts):
        sys.exit(LAUNCH_USAGE)
    brief_file = pathlib.Path(opts["--brief"]).resolve()
    if not brief_file.is_file():
        sys.exit(f"No brief at {brief_file}.")
    checkout = local_value(board, "Main checkout")
    if not checkout:
        sys.exit("LOCAL.md names no Main checkout.")
    row = opts.get("--row") or key((row_for(lines, name) or {}).get("session", ""))
    if not row or find(lines, *section(lines, "Active"), row) is None:
        sys.exit(f"No Active row for {opts.get('--row') or name}: add the row first (or pass --row).")
    wait = float(opts.get("--wait", "120"))
    if "-w" in opts:
        start_in, home = checkout, f"{checkout}/.claude/worktrees/{name}"
    else:
        start_in = home = str(pathlib.Path(opts.get("--in", checkout)).resolve())
    # Keep Warm needs a plugin that provides /keepwarm (COMMANDS.md, Keep Warm): off unless asked.
    keepwarm = "--no-keepwarm" not in opts and (
        "--keepwarm" in opts or (local_value(board, "Keep Warm") or "").lower().startswith("yes"))
    label = opts.get("--label") or name
    wt = home if "-w" in opts else worktree_of(checkout, home)
    rel_wt = os.path.relpath(wt, checkout) if wt and wt.startswith(checkout + "/") else wt
    message = brief_message(board, name, brief_file, rel_wt if home == wt else None)
    claude = claude_cmd()
    first = claude + ["--bg", "-n", name] + (["-w", name] if "-w" in opts else []) + [
        "--model", opts.get("--model", local_value(board, "Worker model") or "claude-opus-5-5"),
        "--effort", opts.get("--effort", local_value(board, "Worker effort") or "medium"),
        "--permission-mode", opts.get("--permission-mode", local_value(board, "Permission mode") or "auto"),
        "--remote-control", name,
        "/keepwarm 8h" if keepwarm else message]
    herdr = os.environ.get("HERDR_ENV") == "1"

    # Before anything starts: a launch that cannot record its id, or a second session beside a
    # running one, is what these refuse.
    if subprocess.check_output(git + ["status", "--porcelain", board.name, "DONE.md", "log"]).strip():
        sys.exit(f"{board}, DONE.md or log/ has uncommitted changes; look at them and commit first.")
    res = subprocess.run(claude + ["agents", "--all", "--json"], stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, universal_newlines=True, env=claude_env())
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
    current = full_id(active_rows(lines)[find(lines, *section(lines, "Active"), row) - section(lines, "Active")[0]])
    everywhere = listed if len(account_folders()) < 2 else listings(empty_ok=True)
    if everywhere is None:
        sys.exit("`claude agents --all --json` failed under an earlier account, so the row's session "
                 "cannot be ruled out as running there.")
    if current and (current in live_sessions() or any(
            a.get("sessionId") == current and a.get("state") not in SETTLED for a in everywhere)):
        sys.exit(f"The row's session {current[:8]} is still running: stop it first (a replacement "
                 "starts after the old session ends).")

    if "--dry-run" in opts:
        q = lambda cmd: " ".join(shlex.quote(c) for c in cmd)
        print(f"row {row}; brief {brief_file}; dry run, nothing started:")
        account = f"CLAUDE_CONFIG_DIR={shlex.quote(ACCOUNT['folder'])} " if ACCOUNT["folder"] else ""
        print(f"(cd {shlex.quote(start_in)} && {account}{q(first)})")
        print(f"  read the full id from `{q(claude)} agents --all --json`; record it in {row}'s Session id cell")
        if keepwarm:
            print("  wait for 'keepwarm on for' in its transcript")
        if herdr and wt:
            print(f"  herdr worktree open --cwd {shlex.quote(checkout)} --path {shlex.quote(wt)} --label "
                  f"{shlex.quote(label)} --no-focus (unless a workspace is open on it); check "
                  f"is_linked_worktree; herdr pane run <its pane> \"{claude_line()} attach <short id>\"")
        elif herdr:
            print(f"  herdr: {home} is in no linked worktree, so no workspace (COMMANDS.md, Herdr)")
        print("  print its socket and the message to send it" if keepwarm else
              "  the message went as the launch prompt")
        print(f"message: {message}")
        return

    pids_before = set(socket_pids())
    res = subprocess.run(first, cwd=start_in, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         universal_newlines=True, env=claude_env())
    m = re.search(r"backgrounded\W+([0-9a-f]{8})", res.stdout)
    if res.returncode or not m:
        hint = (f"\nThis account has not trusted {start_in}: run `cd {shlex.quote(start_in)} && "
                f"{claude_line()}` once, accept the trust prompt, then /exit."
                if "not trusted" in res.stdout else "")
        sys.exit(f"The launch failed (exit {res.returncode}):\n{res.stdout.strip()}{hint}")
    short = m.group(1)
    # From here the session runs: every stop below still prints the message to send it.
    resend = (f"\nThe session runs; once that is settled, send it (by its socket from `board.py "
              f"alive`, or the name {name}):\nmessage: {message}") if keepwarm else ""
    entry = poll(lambda: agent_entry(short), 10)
    sid = (entry or {}).get("sessionId")
    if not sid or not FULL_ID.fullmatch(sid):
        sys.exit(f"Launched {short}, but `claude agents --all --json` gives no full id for it." + resend)
    try:
        record_id(board, git, row, sid, f"Launched {name}, session {sid}, in {start_in}"
                  + (" with -w" if "-w" in opts else "") + f", by board.py launch at {{now}}; brief {brief_file}")
    except SystemExit as e:
        sys.exit(f"{e}{resend}")
    print(f"launched {name}: {sid}", file=sys.stderr)
    if len(account_folders()) > 1:
        print(f"Remote Control: a launch under another account can come up without it. If {name} "
              f"is not in the claude.ai session list, type /remote-control {name} in it "
              f"(`{claude_line()} attach {short}`; one dialog, Continue).", file=sys.stderr)
    if keepwarm and not poll(lambda: keepwarm_armed(sid), wait):
        sys.exit(f"No 'keepwarm on for' in {sid}'s transcript after {wait:.0f}s. Look at it before "
                 "sending the brief (COMMANDS.md, Keep Warm)." + resend)
    out = []
    if herdr:
        try:
            out += herdr_open(board, git, row, checkout, wt, label, sid) if wt and os.path.isdir(wt) else [
                f"herdr: {home} is in no linked worktree, so no workspace (COMMANDS.md, Herdr)"]
        except SystemExit as e:
            sys.exit(f"{e}{resend}")
    # The socket of this session only: its tasks folder, else the one socket whose pid had none
    # before the launch, in its folder. An older session there, or two new ones (sessions run in
    # spare processes, so pid order is not start order), give no socket rather than a wrong one.
    def new_owner():
        new = [pid for pid, folder in socket_pids().items() if folder in (start_in, home) and pid not in pids_before]
        return new[0] if len(new) == 1 else None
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
    if not keepwarm:
        print("the message went as its launch prompt; it replies to the address in it")
        return
    print(f"send it, by {addr or 'its socket from `board.py alive`'} or else by the name {name}:")
    print(f"message: {message}")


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
    addr = addr_file.read_text().split("\n")[0].strip() if addr_file.exists() else ""
    return ("The orchestrator woke you (board.py wake). Read your inbox and handoff if you need to, then "
            "reply" + (f" to {addr} (the first line of the ADDRESS file your brief names)" if addr else "")
            + " with one line: your state and your next step.")


def transcript_entries(sid, needles):
    """[(file, entry)] of the lines of session SID's transcripts in projects_dir() that hold one
    of NEEDLES, in file order: a resume may write to another project folder than the one the
    session started in. Only those lines are parsed: a transcript reaches tens of MB."""
    out = []
    for path in sorted(projects_dir().glob(f"*/{sid}.jsonl")):
        for line in path.read_text(errors="ignore").splitlines():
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
    checkout = local_value(board, "Main checkout") or ""
    out = []
    for r, sid, pid, _, how in rows:
        wt = worktree_path(checkout, r)
        if not (sid and is_live(how) and wt != checkout and os.path.isdir(wt)):
            continue
        open_id = herdr_workspace(checkout, wt)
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


def wake(board, lines, git, args):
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
    checkout = local_value(board, "Main checkout")
    if not checkout:
        sys.exit("LOCAL.md names no Main checkout.")
    sid = full_id(row)
    if not sid:
        sys.exit(f"{name}: no session id in the row (COMMANDS.md says where to find it).")
    found = next((x for x in liveness(board, lines) if x[1] == sid), (row, sid, None, None, None))
    how, pid = found[4], found[2]
    if how == "stale":
        sys.exit(stale_line(name, sid) + "; then wake it again.")
    message = (pathlib.Path(opts["--message-file"]).read_text().strip() if "--message-file" in opts
               else wake_message(board))
    folder = session_cwd(checkout, row, sid)
    wt = worktree_path(checkout, row)
    wt = wt if wt != checkout and os.path.isdir(wt) else None
    herdr = os.environ.get("HERDR_ENV") == "1"
    label = name
    q = shlex.quote
    forecast = None if is_live(how) else drop_forecast(sid)
    if "--dry-run" in opts:
        if is_live(how):
            print(f"{name}: live" + (f" (pid {pid})" if pid else " (listed)") + "; not woken")
        else:
            print(f"{name}: (cd {q(folder)} && {claude_line()} --bg --resume {sid} {q(message)})")
            if forecast:
                print(forecast)
            print("  then read its transcript for a turn, or a prompt a hook dropped")
        if herdr and wt:
            print(f"  herdr: attach {sid[:8]} in its workspace on {wt} (open it if none is; a pane that "
                  "runs only its shell)")
        print("Dry run: nothing woken.")
        return
    if subprocess.check_output(git + ["status", "--porcelain", board.name, "DONE.md", "log"]).strip():
        sys.exit(f"{board}, DONE.md or log/ has uncommitted changes; look at them and commit first.")
    outcome, addr = None, None
    if is_live(how):
        print(f"{name}: live" + (f" (pid {pid})" if pid else " (listed by `claude agents`)") + "; not woken")
        sock = f"{socket_dir()}/{pid}.sock" if pid and socket_dir() else None
        addr = f"uds:{sock}" if sock and os.path.exists(sock) else None
    else:
        if forecast:
            print(name + ":" + forecast)
        seen = {d.get("uuid") for _, d in transcript_entries(sid, OUTCOME)}
        pids_before = set(socket_pids())
        res = subprocess.run(claude_cmd() + ["--bg", "--resume", sid, message], cwd=folder,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True,
                             env=claude_env())
        if res.returncode:
            sys.exit(f"The wake failed (exit {res.returncode}): {res.stdout.strip()[:300]}")
        print(f"{name}: woken ({' '.join(res.stdout.split())[:160]})")
        outcome = poll(lambda: wake_outcome(sid, seen), wait)

        def new_owner():
            new = [p for p, f in socket_pids().items() if f in (folder, wt) and p not in pids_before]
            return new[0] if len(new) == 1 else None
        pid = poll(lambda: live_sessions().get(sid) or new_owner(), min(10, wait))
        sock = f"{socket_dir()}/{pid}.sock" if pid and socket_dir() else None
        addr = f"uds:{sock}" if sock and os.path.exists(sock) else None
        b = Board(board)
        b.log(name, f"Woken by board.py wake at {{now}} in {folder}: " + (
            "a turn ran" if outcome == ("turn", None) else
            f"the prompt was dropped by a hook ({cut(outcome[1], 200)})" if outcome else
            f"no turn and no drop in its transcript within {wait:.0f}s"))
        commit(b, git, f"Board: {name} woken")
    out = []
    if herdr and wt:
        try:
            out = herdr_attach(board, git, name, checkout, wt, label, sid)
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
    elif outcome:
        print(f"The prompt was dropped by a hook: {outcome[1]}")
        print("Nothing was sent again: paying is the owner's call. To pay it, send this by "
              f"{addr or 'its socket from `board.py alive`'} or else by the name {name} (a message "
              "by socket is not dropped: the hook lets a peer message through and it pays):")
        print(f"message: {message}")
    elif not is_live(how):
        print(f"No turn and no drop in its transcript yet: look (`{claude_line()} attach {sid[:8]}`) "
              "before sending anything.")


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
        data = json.loads(pathlib.Path(folder, ".claude.json").read_text())
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def trusts(folder, checkout):
    """Has the account in FOLDER accepted workspace trust for CHECKOUT? None when its
    .claude.json cannot be read."""
    data = claude_json(folder)
    if not data:
        return None
    projects = data.get("projects") or {}
    return any((projects.get(p) or {}).get("hasTrustDialogAccepted")
               for p in {checkout, os.path.realpath(checkout)})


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
    lines = local.read_text().split("\n")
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
    before = local.read_text()
    ltmp = local.with_name(".LOCAL.md.tmp")
    atmp = board.parent / ("." + ACCOUNT_FILE + ".tmp")
    try:
        # Both written before either rename: a full disk or a bad folder stops here, unchanged.
        ltmp.write_text("\n".join(lines))
        stage_account_file(board, folder)
        os.replace(str(ltmp), str(local))
        try:
            os.replace(str(atmp), str(board.parent / ACCOUNT_FILE))  # last: the account changes here
        except OSError:
            ltmp.write_text(before)  # LOCAL.md as it was, so no later run reads the new folder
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
        pathlib.Path(folder, "projects"), projects_dir()]
    starts = {os.path.realpath(str(f)): f for d in dirs for f in d.glob(f"*/{sid}.jsonl")}
    if len(starts) > 1:  # a small second copy (no prompt, no turn end) beside the full one
        starts = {k: f for k, f in starts.items() if not is_stub(f)} or starts
    return list({os.path.realpath(str(e)): e for f in starts.values() for e in clear_ends(f)}.values())


def is_stub(path):
    """A transcript with no prompt and no turn end: some sessions have such a copy (a few KB) in
    a second project folder beside their full transcript."""
    for line in path.read_text(errors="ignore").splitlines():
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
    for n, line in enumerate(path.read_text(errors="ignore").splitlines()):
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
    for line in path.read_text(errors="ignore").splitlines():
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


def task_events(path, shells_only=False):
    """(time, line number, "start" or "end", task id, what) for each background task a transcript
    shows starting or ending. A start is a tool result whose toolUseResult has backgroundTaskId
    (Bash), taskId with timeoutMs or persistent (Monitor) or with taskType (Workflow;
    TaskUpdate's taskId is no task), or agentId with isAsync, or resumedAgentId (an Agent
    started or resumed by SendMessage). An end is a <task-notification> naming the task with a
    <status> ("still running" notices carry none; "is waiting on its own background work" carries
    one but is no end), a Monitor's "[Monitor expired after" event, or a TaskStop result. SHELLS_ONLY (a subagent's transcript) keeps only shell and
    monitor starts: a subagent's own agents end inside it."""
    out = []
    for n, line in enumerate(path.read_text(errors="ignore").splitlines()):
        if "task-notification" not in line and "toolUseResult" not in line:
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if not isinstance(d, dict):
            continue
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
        if r.get("backgroundTaskId"):
            out.append((when, n, "start", str(r["backgroundTaskId"]), "background shell"))
        elif r.get("taskId") and ("timeoutMs" in r or "persistent" in r):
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
        pathlib.Path(folder, "projects"), projects_dir()]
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
        # the sweep would say so.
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
            if pid:
                print(f"{key(r['session'])}  pid {pid}  {process_account(pid) or 'account not readable'}")
            elif how == "stale":
                print(stale_line(key(r["session"]), sid))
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
    checkout = local_value(board, "Main checkout") or ""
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
    if subprocess.check_output(git + ["status", "--porcelain"]).strip():
        problems.append("the state folder has uncommitted changes; commit them first")
    entries = listings()
    if entries is None:
        problems.append("`claude agents --all --json` failed under "
                        + (", ".join(account_folders()) or "this shell's account")
                        + ", so live workers cannot be matched")
    stop, already = [], []
    owners = socket_owners()
    for r, sid, pid, _, how in liveness(board, lines):
        name = key(r["session"])
        if not sid:
            wt = worktree_path(checkout, r)
            if wt != checkout and wt in owners:
                problems.append(f"{name} has no session id in its row, but pid {owners[wt]} runs in "
                                f"{wt}: record its id (`board.py row`) or stop it first")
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
    proc = pathlib.Path(os.environ.get("BOARD_PROC", "/proc"))
    failure = None
    was = {}
    for name, sid, pid, a, state in stop:
        now_ = next((e for e in listings() or [] if e.get("id") == a["id"]
                     and same_folder(e.get("_account") or old, a["_account"])), None)
        if not now_ or not idle(now_, a["_account"]):
            failure = (f"{name} is {(now_ or {}).get('state', 'no longer listed')} now, not idle: not "
                       "stopped")
            break
        res = subprocess.run(claude_cmd() + ["stop", a["id"]], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, universal_newlines=True,
                             env=claude_env(a["_account"]))
        gone = lambda: sid not in live_sessions() and not (pid and (proc / str(pid)).exists())
        if res.returncode or not poll(gone, wait):
            failure = (f"{name}: `{claude_line(a['_account'])} stop {a['id']}` " + (f"failed: {res.stdout.strip()}" if res.returncode
                       else f"returned, but its process is still there after {wait:.0f}s"))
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
    subprocess.run(git + ["add", "LOCAL.md", ACCOUNT_FILE], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    res = subprocess.run(git + ["commit", "-q", "-m", f"Account: {old} -> {new}", "LOCAL.md", ACCOUNT_FILE],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    if res.returncode:
        sys.exit(f"account.env and LOCAL.md now name {new}, but their commit failed: {res.stdout.strip()}. Commit them "
                 "by hand; " + (f"stopped: {', '.join(stopped)}." if stopped else "nothing was stopped."))
    q = shlex.quote
    print(f"Switched: account.env names {new}; every launch and printed command uses it from now on.")
    print("Left to do by hand (this command cannot restart the session it may run in):")
    print("  1. Stop the orchestrator: /exit in it.")
    print(f"  2. From a plain terminal on this node: orc start   (without orc: cd {q(checkout)} && "
          f"CLAUDE_CONFIG_DIR={q(new)} claude -n orchestrator --remote-control orchestrator "
          + "".join(f"{flag} {q(local_value(board, label))} " for label, flag in ORCHESTRATOR_FLAGS
                    if local_value(board, label))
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
    """The pid of the process that owns the socket ADDRESS names, if it is alive, else None."""
    address = board.parent / "ADDRESS"
    if not address.exists():
        return None
    line = address.read_text().split("\n")[0].strip()
    m = re.match(r"uds:(.*/(\d+)\.sock)$", line)
    proc = pathlib.Path(os.environ.get("BOARD_PROC", "/proc"))
    # Both the socket and the process: after a restart the pid may belong to another process.
    alive = m and os.path.exists(m.group(1)) and (proc / m.group(2)).exists()
    return int(m.group(2)) if alive else None


def exec_claude(args, folder, cwd=None):
    """Print the line, then replace this process with `claude ARGS` under FOLDER (in CWD)."""
    print(("cd " + shlex.quote(cwd) + " && " if cwd else "") + claude_line(folder) + " "
          + " ".join(shlex.quote(a) for a in args), flush=True)
    if cwd:
        os.chdir(cwd)
    cmd = claude_cmd() + list(args)
    os.execvpe(cmd[0], cmd, claude_env(folder) or dict(os.environ))


def start(board, args):
    """`start`: the orchestrator, under account.env's account, in the main checkout, named and with
    Remote Control, /orchestrator as its first prompt. Model and effort from LOCAL.md's
    '- Orchestrator model:' and '- Orchestrator effort:' lines, when present. `--restarted`, after
    a reboot or on a new machine, skips the node check and the check for a live orchestrator; the
    /orchestrator skill then moves the board to this node (CHARTER.md, Node and restart)."""
    if any(a not in ("--dry-run", "--restarted") for a in args):
        sys.exit("start [--dry-run] [--restarted]: model, effort and permission mode come from "
                 "LOCAL.md")
    restarted = "--restarted" in args
    problems = []
    if os.environ.get("CLAUDE_CODE_SESSION_ID"):
        problems.append("this shell is inside a Claude session: start the orchestrator from a plain "
                        "terminal")
    if node_problem(board) and not restarted:
        problems.append(node_problem(board) + "; after a move to this machine, add --restarted")
    pid = None if restarted else address_pid(board)
    if pid:
        problems.append(f"the orchestrator's process (pid {pid}, ADDRESS) is still alive: /exit it "
                        "first, so there is only one; after a reboot, when no orchestrator runs, "
                        "add --restarted")
    checkout = local_value(board, "Main checkout")
    if not checkout or not os.path.isdir(checkout):
        problems.append(f"LOCAL.md's 'Main checkout' is {checkout or 'missing'}: no folder")
    if problems:
        sys.exit("Not started:\n  " + "\n  ".join(problems))
    flags = ["-n", "orchestrator", "--remote-control", "orchestrator"]
    for label, flag in ORCHESTRATOR_FLAGS:
        if local_value(board, label):
            flags += [flag, local_value(board, label)]
    argv = flags + ["/orchestrator"]
    if "--dry-run" in args:
        print(("cd " + shlex.quote(checkout) + " && ") + claude_line() + " "
              + " ".join(shlex.quote(a) for a in argv))
        print("Dry run: nothing started.")
        return
    exec_claude(argv, None, cwd=checkout)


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
    res = subprocess.run(["git", "-C", cwd, *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         universal_newlines=True)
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
    out, path = {}, None
    for line in git_lines(checkout, "worktree", "list", "--porcelain"):
        if line.startswith("worktree "):
            path = os.path.realpath(line[len("worktree "):])
            out[path] = ""
        elif line.startswith("locked") and path:
            reason = line[len("locked"):].strip()
            out[path] = f"locked ({reason})" if reason else "locked"
    out.pop(os.path.realpath(checkout), None)
    return out


def session_entries(row, wt, checkout, others, logged="", also=()):
    """(taken, passed over): the `claude agents --all --json` entries of a row, and the entries
    named like its siblings that are not taken. Taken: its session id, every entry whose folder
    is in its worktree or folder, every entry named after it (NAME, NAME-2, ...) that is not
    another row's name (OTHERS), every entry whose short id is in ALSO, and, for a row named
    after a numbered session (BASE-2, BASE of three parts or more), each BASE or BASE-N entry
    whose short id a line of its log (LOGGED) that records a start holds. A name, or an id on
    any other line, is not enough: logs name other items' sessions too. Also returns the ids in
    ALSO that match no entry."""
    listed = listings()
    if listed is None:
        sys.exit("`claude agents --all --json` failed, so the session entries are not known.")
    name, sid = key(row["session"]), full_id(row)
    named = re.compile(rf"{re.escape(name)}(-\d+)?$")
    # A trailing number can be a session number (merge-queue-2, then merge-queue-3) or the
    # issue or topic (orc-288, review-276): a base of one part (orc) has no siblings, and a
    # sibling of a longer base counts only by its short id in the row's log.
    base = re.sub(r"-\d+$", "", name)
    sibling = re.compile(rf"{re.escape(base)}(-\d+)?$") if base != name and base.count("-") >= 1 \
        and base not in others else None
    # Only a line that records the session's start counts ("Launched ..., session <id>", "<name>
    # (<id>) started"): logs name other items' sessions with their ids too.
    starts = "\n".join(l for l in logged.split("\n") if re.search(r"\b(Launched|started)\b", l))
    in_log = lambda a: bool(a.get("id")) and bool(re.search(rf"(?<![0-9a-f]){re.escape(a['id'])}", starts))
    in_wt = lambda cwd: wt != checkout and (cwd == wt or (cwd or "").startswith(wt + "/"))
    own = lambda a: (a.get("name") or "") not in others and bool(named.fullmatch(a.get("name") or ""))
    like = lambda a: (a.get("name") or "") not in others and bool(sibling and sibling.fullmatch(a.get("name") or ""))
    taken = [a for a in listed if (sid and a.get("sessionId") == sid) or in_wt(a.get("cwd")) or own(a)
             or a.get("id") in also or (like(a) and in_log(a))]
    ids = {a.get("id") for a in listed}
    return taken, [a for a in listed if a not in taken and like(a)], [i for i in also if i not in ids]


def herdr_workspace(checkout, wt):
    """The id of the Herdr workspace open on worktree WT, or None. Asked only inside Herdr
    (HERDR_ENV=1); a failed or odd `herdr worktree list` counts as none. $BOARD_HERDR replaces
    `herdr`."""
    if os.environ.get("HERDR_ENV") != "1":
        return None
    herdr = os.environ.get("BOARD_HERDR", "herdr").split()
    try:
        res = subprocess.run(herdr + ["worktree", "list", "--cwd", checkout], stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, universal_newlines=True, timeout=30)
        for w in json.loads(res.stdout)["result"]["worktrees"]:
            if os.path.realpath(w.get("path") or "") == os.path.realpath(wt):
                return w.get("open_workspace_id")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired):
        pass
    return None


ENTRY_START = re.compile(r"\s*-\s")
ENTRY_KEY = re.compile(r"\s*(?:-\s+)?(file|issue):\s*(.*?)\s*$")


def report_entries(path):
    """[(file, issue)] of each entry in a report list (a YAML list of entries with `file:` and
    `issue:` keys, read line by line: no YAML library is needed)."""
    out = []
    for line in pathlib.Path(path).read_text().splitlines():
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
    if not os.path.isfile(listed):
        return [f"LOCAL.md names the report list {listed}, which is not a file: fix the line"]
    base = pathlib.Path(listed).resolve().parent
    root = os.path.realpath(wt)
    found = []
    for file, issue in report_entries(listed):
        tries = [file] if os.path.isabs(file) else [os.path.join(d, file) for d in (checkout, base, base.parent)]
        if any(os.path.realpath(t) == root or os.path.realpath(t).startswith(root + "/") for t in tries):
            found.append(file + (f" (issue {issue})" if issue else ""))
    if not found:
        return []
    return [f"the report list {listed} names {len(found)} file(s) inside {wt}: " + "; ".join(found)
            + ". Copy each report out of the worktree and point its entry at the copy first"]


RETIRE_USAGE = ("retire SESSION --to DIR [--outcome TEXT] [--also SHORT_ID ...] [--owner-agreed] "
                "[--dry-run]")


def retire(board, lines, git, args):
    """Close out a row whose work is finished: move the worktree's untracked and non-cache
    ignored files to DIR, `claude rm` its session entries, remove the worktree without force,
    archive its handoff, move the row to DONE.md. Refuses on unpushed commits, tracked changes,
    a session still running, or a report list entry naming a file inside the worktree. Deletes nothing itself; --dry-run prints the plan."""
    if not args or args[0].startswith("-"):
        sys.exit(RETIRE_USAGE)
    session, rest, opts = args[0], args[1:], {}
    while rest:
        a = rest.pop(0)
        if a in ("--dry-run", "--owner-agreed"):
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
    checkout = local_value(board, "Main checkout") or ""
    wt = worktree_path(checkout, row)
    # Only a linked worktree of the checkout's repo is moved out of and removed; a job folder,
    # another repo's worktree or the checkout itself keeps its files.
    linked = linked_worktrees(checkout) if checkout else {}
    has_wt = wt != checkout and os.path.realpath(wt) in linked
    not_wt = wt != checkout and os.path.isdir(wt) and not has_wt
    others = {key(r["session"]) for r in active_rows(lines)} - {session}
    logged = log_path(board, session).read_text() if log_path(board, session).exists() else ""
    entries, passed, unknown = session_entries(row, wt, checkout, others, logged, opts.get("--also", []))
    handoff = re.search(r"active/(\d{4}-\d{2}-\d{2}_[^`\s;)]+\.md)", row["handoff"])
    handoffs = pathlib.Path(local_value(board, "Handoffs folder") or "/nonexistent")
    handoff = handoff.group(1) if handoff and (handoffs / "active" / handoff.group(1)).exists() else None

    refuse = []
    live = set(live_sessions())
    running = sorted({f"{a['id']} ({a.get('name')})" for a in entries
                      if a.get("state") not in SETTLED or a.get("sessionId") in live})
    if running:
        refuse.append(f"session(s) {', '.join(running)} still running: stop them first")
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
        refuse += reports_inside(board, checkout, wt)
        workspace = herdr_workspace(checkout, wt)
        if workspace:  # removing the folder under it leaves a workspace Herdr cannot restore
            refuse.append(f"Herdr workspace {workspace} is open on {wt}: `herdr workspace close "
                          f"{workspace}` first (not `herdr worktree remove`, which deletes its files)")
    if refuse:
        sys.exit(f"Not retired: {session}: " + "; ".join(refuse) + ".")

    move, caches = leftover_files(wt) if has_wt else ([], [])
    clash = [p for p in move if (dest / p.rstrip("/")).exists()]
    if clash:
        sys.exit(f"Not retired: already in {dest}, so `mv -n` would leave them: {', '.join(clash)}.")
    outcome = opts.get("--outcome") or f"retired; its files moved to {dest}"
    print(f"Retire {session}:" + ("" if has_wt else f" no worktree to remove: {wt} is not a worktree "
                                  "of the checkout, so its files stay" if not_wt else " no worktree."))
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
    print(f"  archive handoff {handoff}" if handoff else "  no active handoff to archive")
    print(f"  move the row to DONE.md: {outcome}")
    if "--dry-run" in opts:
        print("Dry run: nothing changed.")
        return
    if subprocess.check_output(git + ["status", "--porcelain", board.name, "DONE.md", "log"]).strip():
        sys.exit(f"{board}, DONE.md or log/ has uncommitted changes; look at them and commit first.")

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
        res = subprocess.run(claude_cmd() + ["rm", a["id"]], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, universal_newlines=True,
                             env=claude_env(a.get("_account")))
        print(f"claude rm {a['id']}: {res.stdout.strip() or res.returncode}")
        if res.returncode:
            sys.exit(f"Stopped: `claude rm {a['id']}` refused; the files are in {dest}, the worktree "
                     "and the row are left. Look at the session entry (`claude agents --all`), then run retire again.")
    if has_wt and os.path.isdir(wt):
        lock = linked_worktrees(checkout).get(os.path.realpath(wt))
        if lock:  # often left by a dead session; whose it is, a person says
            sys.exit(f"Stopped: {wt} is {lock}. Entries removed, files in {dest}; the row is left. "
                     f"If the lock is the dead session's: `git -C {checkout} worktree unlock {wt}`, "
                     "then run retire again.")
        res = subprocess.run(["git", "-C", checkout, "worktree", "remove", wt],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        if res.returncode:
            sys.exit(f"Stopped: git worktree remove {wt}: {res.stdout.strip()}. Entries removed, files "
                     f"in {dest}; the row is left.")
        print(f"removed worktree {wt}")
    elif has_wt:
        print(f"worktree {wt} already removed by `claude rm`")
    b = Board(board)
    op_done(b, session, row["issues"] if row["issues"] not in ("", "—") else "none", outcome)
    if handoff:  # after done's own checks, so a refusal there leaves the handoff active
        index_file = handoffs / "INDEX.md"
        index = index_file.read_text().split("\n")
        archive_handoff(handoffs, index, handoff, f"Done: {outcome}")
        index_file.write_text("\n".join(index))
    b.log(session, f"Retired at {{now}}: moved {len(move)} path(s) to {dest}; removed "
          f"{', '.join(a['id'] for a in entries) or 'no'} session entries"
          + (f" and the worktree {wt}" if has_wt else "") + (f"; handoff {handoff} archived" if handoff else ""))
    commit(b, git, f"Board: {session} retired")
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


def sync_results(board, lines):
    """([(row name, PR number, the summary line or 'gh failed: ...', [differences])], the rows
    that own no PR), from one `gh pr view` per owned PR."""
    checkout = local_value(board, "Main checkout")
    gh = os.environ.get("BOARD_GH", "gh").split()
    fields = "state,isDraft,headRefOid,reviewDecision,reviewRequests,statusCheckRollup,reviews"
    results, unowned = [], []
    for r in active_rows(lines):
        if not owned_prs(r["prs"]):
            unowned.append(key(r["session"]))
        for num in owned_prs(r["prs"]):
            res = subprocess.run(gh + ["pr", "view", num, "--json", fields], cwd=checkout,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 universal_newlines=True)
            name = key(r["session"])
            if res.returncode:
                results.append((name, num, f"gh failed: {not_hints(res.stderr)[:200]}", []))
                continue
            f = pr_facts(json.loads(res.stdout))
            results.append((name, num, f"{f['state']}, head {f['head']}, review "
                                       f"{f['decision'] or 'none'}, requested "
                                       f"{', '.join(f['requested']) or 'none'}, checks {f['checks']}",
                            pr_differences(f, pr_segment(r["prs"], num))))
    return results, unowned


def sync(board, lines):
    results, unowned = sync_results(board, lines)
    for name, num, summary, diffs in results:
        print(f"{name}  PR #{num}: {summary}")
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
    res = subprocess.run(gh + args, cwd=local_value(board, "Main checkout") or None,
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
    data = gh_json(board, ["api", "graphql", "-F", "owner={owner}", "-F", "repo={repo}", "-F", f"n={n}",
                           "-f", "query=" + MERGE_QUERY])
    try:
        pr = data["data"]["repository"]["pullRequest"]
        if not pr:
            raise KeyError("pullRequest")
    except (KeyError, TypeError):
        sys.exit(f"gh gave no PR #{n}: {json.dumps(data)[:300]}")
    rest = gh_json(board, ["api", f"repos/{{owner}}/{{repo}}/pulls/{n}"])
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


def gh_graphql(board, query, variables=(), partial=False):
    """The data of one `gh api graphql` call, run in the checkout ($BOARD_GH stands in). gh's
    stderr (its hints included) is never printed; on a failure GhError carries its first line
    that is not a hint. {owner} and {repo} are filled by gh from the checkout. With PARTIAL, data
    that came back beside an error (an unknown number among several) is returned."""
    gh = os.environ.get("BOARD_GH", "gh").split()
    args = ["api", "graphql", "-F", "owner={owner}", "-F", "repo={repo}"]
    for k, v in variables:
        args += ["-F", f"{k}={v}"]
    try:
        res = subprocess.run(gh + args + ["-f", "query=" + query],
                             cwd=local_value(board, "Main checkout") or None,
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
    text = local.read_text() if local.exists() else ""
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
    checkout = local_value(board, "Main checkout") or ""
    folder = local_value(board, "Handoffs folder")
    clock = lambda p: datetime.datetime.fromtimestamp(p.stat().st_mtime).strftime("%m-%d %H:%M")
    flags = []
    for r in active_rows(lines):
        wt = worktree_path(checkout, r)
        if wt == checkout or not os.path.isdir(wt):
            continue
        found = handoff_files(wt)
        if not found:
            continue
        newest, name = found[-1], key(r["session"])
        rel = os.path.relpath(str(newest), wt)
        m = re.search(r"\b(active|archive)/(\d{4}-\d{2}-\d{2}_[^`\s;)]+\.md)", r["handoff"])
        placed = pathlib.Path(folder) / m.group(1) / m.group(2) if m and folder else None
        if not placed or not placed.exists():
            flags.append(f"{name}: its worktree holds {rel} ({clock(newest)}) and the row has no placed "
                         f"copy (Handoff: {cut(r['handoff'], 40)})")
        elif newest.stat().st_mtime > placed.stat().st_mtime and newest.read_bytes() != placed.read_bytes():
            flags.append(f"{name}: {rel} ({clock(newest)}) is newer than its placed copy "
                         f"{m.group(1)}/{m.group(2)} ({clock(placed)})")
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

    # This session against ADDRESS.
    def address():
        sock = os.environ.get("CLAUDE_CODE_MESSAGING_SOCKET")
        path = board.parent / "ADDRESS"
        named = path.read_text().split("\n")[0].strip() if path.exists() else ""
        if not sock:
            say(f"Address: not run from a Claude session, so not compared ({named or 'no ADDRESS'}).")
        elif named != f"uds:{sock}":
            say(f"Address: ADDRESS names {named or 'nothing'}, this session is uds:{sock}: run "
                "`board.py here`, tell each live worker, read the inbox back to the move.")
        else:
            say("Address: ADDRESS is this session's socket.")
    source("Address", address)

    rows = []

    def sessions():
        rows.extend(liveness(board, lines))
        running = [x for x in rows if x[1] and state_word(x[0]) == "running"]
        dead = [key(x[0]["session"]) for x in running if not is_live(x[4])]
        live = [x for x in rows if is_live(x[4])]
        stale = [x for x in rows if x[4] == "stale"]
        woke = [key(x[0]["session"]) for x in live if state_word(x[0]) == "stopped"]
        if running and len(dead) * 2 > len(running):
            say(f"MOST WORKERS ARE DEAD ({len(dead)} of {len(running)} running rows): COMMANDS.md, "
                "After a daemon restart.")
        say(f"Sessions: {len(live)} live of {len(rows)} rows; dead but the row says running: "
            f"{', '.join(dead) or 'none'}; live but the row says stopped: {', '.join(woke) or 'none'}"
            f"; stale entries: {len(stale)}" + (":" if stale else "."))
        for x in stale:
            say("  " + stale_line(key(x[0]["session"]), x[1]))
        try:
            loose = unattached_rows(board, lines, rows)
        except Exception as e:  # facts only: Herdr's answer must not lose the lines above
            loose = []
            say(f"Herdr: could not be read ({cut(str(e) or type(e).__name__, 120)})")
        if loose:
            say(f"Herdr: live rows no pane attaches: {len(loose)}:")
            for n, why in loose:
                say(f"  {n}: {why}; `board.py wake {n}` attaches it in a pane that runs only its shell")
        own = os.environ.get("CLAUDE_CONFIG_DIR") or default_folder()
        if ACCOUNT["folder"] and not same_folder(own, ACCOUNT["folder"]):
            say(f"Account: this session runs under {own}, account.env names {ACCOUNT['folder']}.")
    source("Sessions", sessions)

    def context_sizes():
        entries, (sid, _) = context_entries(board, rows)
        big = [f"{n} {t // 1000}k" for n, live, _, miss, t, _ in entries[:-1]
               if live == "yes" and not miss and (t or 0) > CONTEXT_LIMIT]
        own = entries[-1]
        own_size = f"{own[4] // 1000}k" if own[4] else ("not found" if not sid else own[3] or "?")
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
        diffs = [(n, num, d) for n, num, summary, ds in results for d in ds]
        failed = [(n, num, s) for n, num, s, _ in results if s.startswith("gh failed")]
        say(f"Sync: {len(results)} owned PRs, {len(diffs)} differences" + (":" if diffs or failed else "."))
        for n, num, d in diffs:
            say(f"  {n} #{num}: {d}")
        for n, num, s in failed:
            say(f"  {n} #{num}: {s}")
        open_nums = [num for n, num, s, _ in results if s.startswith(("open", "draft"))]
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
        nums = []
        for text in [" ".join(c[:2]) for c in watching] + [" ".join(c[2:3]) for c in decisions]:
            for n in REF.findall(text):
                if n not in nums:
                    nums.append(n)
        aliases = [FRONTIER_ALIAS % (m, m) for m in maps] + [WATCH_ALIAS % (n, n) for n in nums]
        data = {}
        if aliases:
            data = gh_graphql(board, SWEEP_QUERY % " ".join(aliases), partial=True).get("repository") or {}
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
            refs = []
            for n in REF.findall(" ".join(c[:2])):
                if n not in refs:
                    refs.append(n)
            facts = "; ".join(f"#{n} {watch_state(data.get('w' + n))}" for n in refs) or "nothing on GitHub"
            say(f"  [ ] {cut(c[0], SWEEP_WIDTH)} | when: {cut(c[1], SWEEP_WIDTH)} | "
                f"{cut(facts, 2 * SWEEP_WIDTH)}")
        stale = []
        for c in decisions:
            done = [f"{'PR' if item.get('__typename') == 'PullRequest' else 'issue'} #{n} "
                    f"{item['state'].lower()}" for n in dict.fromkeys(REF.findall(" ".join(c[2:3])))
                    for item in [data.get("w" + n) or {}] if item.get("state") in ("CLOSED", "MERGED")]
            if done:
                stale.append(f"  {c[0]} ({key(c[1]) if len(c) > 1 else '?'}): names {', '.join(done)}; "
                             "is it still a question?")
        say(f"Open decisions naming a closed or merged item: {len(stale)}" + (":" if stale else "."))
        for line in stale:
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
    if subprocess.check_output(git + ["status", "--porcelain", board.name, "log"]).strip():
        sys.exit(f"{board} or log/ has uncommitted changes; look at them and commit first.")
    board.write_text("\n".join(b.lines))
    paths = [board.name]
    for worker, entry in entries.items():
        path = log_path(board, worker)
        path.parent.mkdir(exist_ok=True)
        head = f"# {worker}\n\nOne line per event, oldest first.\n\n"
        rest = path.read_text()[len(head):] if path.exists() else ""
        path.write_text(head + entry + rest)  # the migrated row is the first entry
        paths.append(str(path.relative_to(board.parent)))
    subprocess.run(git + ["add"] + paths, check=True)
    subprocess.run(git + ["commit", "-q", "-m", "Board: rows to short cells; their prose moved to log/"] + paths,
                   check=True)
    print("Board: migrated and committed.", file=sys.stderr)


class Board:
    """BOARD.md in memory, plus log lines to append; nothing is written until commit()."""

    def __init__(self, path):
        self.path = path
        self.lines = path.read_text().split("\n")
        self.logs = []  # (worker, text)
        self.done = []  # DONE.md rows to add, oldest first
        self.msgs = []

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


def refuse_cells(problems):
    """Exit listing every cell that cannot be written; return when there is none."""
    if problems:
        sys.exit(f"Nothing written: {len(problems)} cell(s) too long. A cell holds one line of at "
                 f"most {LIMIT} characters; put the detail in the worker's log (board.py note).\n"
                 + "\n".join("  " + p for p in problems))


def op_row(b, session, values):
    unknown = set(values) - set(COLS)
    if unknown:
        sys.exit(f"Unknown column(s): {', '.join(sorted(unknown))}. Columns: {' '.join(COLS)}")
    refuse_cells(row_problems(session, values))
    values = {k: fill(v).strip() for k, v in values.items()}
    lines = b.lines
    names = upgrade_active(lines)
    lo, hi = section(lines, "Active")
    i = find(lines, lo, hi, session)
    row = cells(lines[i]) if i is not None else [f"`{session}`"] + ["—"] * (len(names) - 1)
    for k, v in values.items():
        row[names.index(HEADERS[k])] = v
    if i is None:
        lines.insert(lo, fmt(row))
    else:
        lines[i] = fmt(row)
    b.msgs.append(f"{session} " + ", ".join(values))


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
    """The '#N' in TEXT that GitHub says are closed or merged, as 'PR #N merged'; one gh call for
    all of them. On a gh failure or timeout, warn on stderr and return []."""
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
                             cwd=local_value(board, "Main checkout") or None,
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


def leftovers(board, row):
    """What still exists of a worker: its git worktree folder, and its session in
    `claude agents --all --json` (listed until `claude rm`). $BOARD_CLAUDE replaces `claude`."""
    left = []
    checkout = local_value(board, "Main checkout") or ""
    wt = worktree_path(checkout, row)
    # A folder under .claude/worktrees/ counts while it exists at all (untracked files keep it
    # there); any other path only when it is a git worktree (it holds a .git file).
    if wt != checkout and (os.path.isdir(wt) if "/.claude/worktrees/" in wt
                           else os.path.isfile(os.path.join(wt, ".git"))):
        left.append(f"its worktree {wt} still exists")
    sid = full_id(row)
    if sid:
        entries = listings()
        if entries is None:
            left.append("`claude agents --all --json` failed, so its session could not be checked")
        for a in entries or []:
            if a.get("sessionId") == sid:
                left.append(f"its session {sid[:8]} is still listed (`{claude_line(a['_account'])} rm "
                            f"{sid[:8]}`)")
    return left


def op_done(b, session, issues, outcome, force=False):
    lo, hi = section(b.lines, "Active")
    i = find(b.lines, lo, hi, session)
    if i is None:
        sys.exit(f"No Active row for {session}.")
    left = leftovers(b.path, active_rows(b.lines)[i - lo])
    if left and not force:
        sys.exit(f"{session} is not finished: " + "; ".join(left) + ". Remove them first, "
                 "or pass --force.")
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
    return (path.read_text() if path.exists() else DONE_HEAD).split("\n")


def archive_done(board, git, args):
    """Move the board's Done table rows into DONE.md, below its own rows. Dry run unless
    --write."""
    write = args[:1] == ["--write"]
    lines = board.read_text().split("\n")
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
    if subprocess.check_output(git + ["status", "--porcelain", board.name, "DONE.md", "log"]).strip():
        sys.exit(f"{board}, DONE.md or log/ has uncommitted changes; look at them and commit first.")
    board.write_text("\n".join(kept))
    (board.parent / "DONE.md").write_text("\n".join(new_done))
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
        ops = json.loads(pathlib.Path(path).read_text())
    except ValueError as e:
        sys.exit(f"{path} is not valid JSON: {e}")
    if not isinstance(ops, list):
        sys.exit(f"{path} must hold a JSON list of changes.")
    check_ops(ops)
    for o in ops:
        OPS[o["op"]][0](b, o)


def check_ops(ops):
    """Check every change before any runs: its fields, then the length of every row cell, all
    the long ones listed at once."""
    long_cells = []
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
    refuse_cells(long_cells)


def commit(b, git, msg):
    b.path.write_text("\n".join(b.lines))
    written = {append_log(b.path, w, t) for w, t in b.logs}
    paths = [b.path.name] + sorted(str(p.relative_to(b.path.parent)) for p in written)
    if b.done:  # newest first: the last row added goes on top
        done = done_lines(b.path)
        lo, _ = section(done, "Done")
        done[lo:lo] = list(reversed(b.done))
        (b.path.parent / "DONE.md").write_text("\n".join(done))
        paths.append("DONE.md")
    subprocess.run(git + ["add"] + paths, check=True)
    subprocess.run(git + ["commit", "-q", "-m", msg] + paths, check=True)
    print(msg, file=sys.stderr)


def main(argv):
    board = pathlib.Path("BOARD.md")
    if argv[:1] == ["--board"]:
        board, argv = pathlib.Path(argv[1]), argv[2:]
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return
    cmd, args = argv[0], argv[1:]
    git = ["git", "-C", str(board.parent.resolve())]
    lines = board.read_text().split("\n")
    ACCOUNT["folder"], ACCOUNT["earlier"] = account_folder(board), earlier_folders(board)

    if cmd == "show":
        shown = 0
        lo, hi = section(lines, "Waiting on owner")
        for i in range(lo, hi):
            print("  ".join(cells(lines[i])))
            shown += 1
        for r in active_rows(lines):
            print(f"{r['session']}  [{r['state']}]  waits on: {r['waits']}  next: {r['next']}")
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
        if subprocess.check_output(git + ["status", "--porcelain"]).strip():
            problems.append("the state folder has uncommitted changes")
        reading = start_reading(board)
        if problems:
            print("\n".join(reading))
            sys.exit("Not ready to clear: " + "; ".join(problems) + ".")
        print("Ready to clear: the state folder is committed.")
        for line in reading:
            print(line)
        if table_rows(lines, "Done"):
            print("Note: the board still holds a Done table, read at every start; "
                  "`board.py archive-done` moves it to DONE.md.")
        return
    if cmd == "here":
        sock = os.environ.get("CLAUDE_CODE_MESSAGING_SOCKET")
        if not sock:
            sys.exit("CLAUDE_CODE_MESSAGING_SOCKET is not set: run this from the orchestrator's own "
                     "Bash tool.")
        address = board.parent / "ADDRESS"
        address.write_text(f"uds:{sock}\n\norchestrator's address since {stamp()}, written by "
                           "`board.py here`. Send reports here first, and by name only when this "
                           "address fails.\n")
        subprocess.run(git + ["add", "ADDRESS"], check=True)
        if subprocess.run(git + ["diff", "--cached", "--quiet", "ADDRESS"]).returncode:
            subprocess.run(git + ["commit", "-q", "-m", f"Address: uds:{sock}", "ADDRESS"], check=True)
        print(f"uds:{sock}")
        return
    if cmd == "migrate":
        migrate(board, git, args)
        return
    if cmd == "archive-done":
        archive_done(board, git, args)
        return
    if subprocess.check_output(git + ["status", "--porcelain", board.name, "DONE.md", "log"]).strip():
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


if __name__ == "__main__":
    main(sys.argv[1:])
