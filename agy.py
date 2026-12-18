"""agy workers: interactive Antigravity CLI sessions in Herdr panes, the way Claude workers run.

board.py launches one with `launch NAME --agent agy`: in the worker's worktree, in a pane of the
Herdr workspace open on it, as `agy --mode auto --model <model>` with session-only settings, and
named NAME in Herdr, so `alive`, `send`, `stop` and `wake` reach it by that name. The owner
attaches by opening the pane. Everything here is off until the owner's LOCAL.md says
`- agy workers: on`. Without that line no verb types or sends a key, `launch`, `wake`, `send` and
`stop` refuse, read-only verbs print for such a row what the kit printed before agy workers
existed, and only destructive row/worktree teardown (`retire`, `done`, or a replacement Claude
`launch` clearing an old launch record) asks Herdr to verify the worker is stopped first. A worker
still running
when the line is removed is stopped in its pane (`/exit`), or with `board.py stop` after the
line is put back.

What the settings hold (`settings`), each tested by hand on agy 1.5.26 (TESTED.md, Workers in `agy`):
- trustedWorkspaces: the worktree's real path. agy trusts an exact launch path only; given
  inline it starts with no trust dialog and writes nothing to the owner's settings file.
  `bin/agy-here` passes the same for a worktree made by hand.
- permissions.deny: word-prefix speed bumps, not guards (a full path or `sh -c` passes them):
  the spellings of a push to main, and `herdr` itself. Auto mode has no safety classifier and
  retries a command outside its sandbox without asking, so workers run unattended only in their
  own worktrees under `AGY_WORKER.md`'s rules.
- permissions.allow: the staged report script, `python3 .agy-kit/report`. Auto mode asks before
  a command that types into another pane; with the rule it runs with no dialog. Not closed: the
  rule names a file in the worker's own folder, and report.json beside it is the worker's to
  edit too, so a worker that rewrites them runs its own code with no dialog and can type into
  another pane. What the script itself closes for a report: it types into no pane, and its
  Herdr notification holds no free text (the name and the tag only).
- statusLine: the kit's `bin/agy-status`, which keeps the conversation id, title, state, context
  and any open permission dialog in a status file (with the time it was written), then prints the
  owner's own status line. agy runs it at startup (an empty conversation id) and on each
  refresh.

Remote Control and naming, each tested on agy 1.5.27 (TESTED.md, Workers in `agy`):
- Remote Control: off until LOCAL.md says `- agy remote control: on`. When on, `launch` and `wake`
  pass `--remote-control` and `--remote-control-name <name>`: a session-scoped Remote Control
  connection straight from agy (no systemd daemon needed) labelled with the worker's name, which
  tears down on `/exit`. Turning the switch off removes both flags at the next `wake`.
- Conversation title: `launch` sends `/rename <name>` right after startup, before the first prompt.
  In agy 1.5.27 that creates the conversation and sets its title (`conversation_title` in the
  status line), which auto-title generation and `--conversation` wakes keep.
- Projects: optional LOCAL.md `- agy project: <name or id>` sets `--project <resolved id>` at
  launch; optional `- agy review project: <name or id>` exports `BOARD_AGY_REVIEW_PROJECT` in the
  worker pane's shell for `bin/review --vendor agy`. Both are checked read-only against
  `~/.gemini/config/projects/` before anything starts, since agy silently falls back to CLI Project
  when a project is missing; a review project must hold no workspace resources or permission grants.

What the worker finds in its folder (`stage`, at launch and again at each wake): `.agy-kit/`
with its brief, the kit's RULES.md, WORKER.md (the kit's AGY_WORKER.md: the rules for a worker
that is not a Claude session) and `report`, a copy of `bin/agy-report` with report.json (its
name, its inbox file, the orchestrator's ADDRESS file, the kit folder and the folder of the
launch records). The worker reports by running it: an
entry in its inbox and, for every tag but UPDATE, a notice queued for the orchestrator's
watcher (`board.py wait-notice`) and a Herdr notification for the owner; nothing is typed into
the orchestrator's pane. Each staged file is written under a
temporary name and moved into place, so a symlink or a read-only file left there is replaced,
never followed. At a wake the staged brief is kept; it is copied again only when it is missing.
The inbox file is one `board.py inbox` reads: INBOX_<row>.md at the root of a worktree under
the checkout's `.claude/worktrees/`, else inbox/<row>.md in the state folder.

The pane's shell gets `export AGY_CLI_AUTO_COMPACT_OVERRIDE=95%` before agy starts, so agy does
not compact its own context early; `board.py context` shows its size. The same line ends by
making a marker file in the state folder: agy is started only once the marker shows the shell
has run the line (a POSIX shell: `export` and `:`). The marker's name carries the attempt (the
pid and the time), so a line of an earlier attempt that a shell runs late is not taken for
this one's; `retire` and `done` remove any marker left for the row.

One worktree holds one agy worker's `.agy-kit/`: `launch` (with `-w` or `--in`) refuses a
worktree where another row's agy worker lives (or is not known to be gone) and one that another
Active agy row's launch record names, stopped or not (its staged brief would be replaced), and
`wake` refuses while another row's worker lives in its worktree. A launch record carries the earlier
conversation only into the same worktree.

Typing into an agy pane fails closed. An open dialog shows in Herdr as `done`, not `blocked`,
and typed text answers it, so the status file is the only signal: something is typed only when
Herdr shows the agent idle or done (not `blocked`), and a readable status file written since
this agy process started (`started_at` in the launch record, taken just before `herdr agent
start`) shows no permission dialog and the state "idle" (a question dialog shows "tool_use";
TESTED.md, Workers in `agy`). A launch record that is missing or unreadable, or that holds no
numeric `started_at`, refuses typing: the status file's age cannot be judged without it.
The check narrows these races, it does not close them:
- the check and the typing are two Herdr calls, so a dialog that opens between them is answered;
- agy draws a dialog before its status line has written it;
- two status refreshes that overlap can rename their files out of order, so an older one may win;
- a status line run that agy never makes, or one that can neither write the file nor remove it
  (`bin/agy-status` removes the file when its write fails), leaves an older idle file in place
  while a dialog opens;
- a dialog of a kind that sets neither `tool_confirmation_pending` nor a state other than "idle",
  and that Herdr shows idle or done, would pass;
- an agy started by hand under a worker's name is read by that worker's record and status file;
  `stop` (also of a worker that ended by itself), `retire` and `done` remove the status file,
  so one left by a stopped worker is not taken for it.

Herdr's answers are read one way (`failure`, `find`): an answer that holds an `error` is a
failure whatever the exit code, and only `agent_not_found` means the agent is not there. Any
other failure (a timeout, no binary, another error, another shape) means nothing is known:
the kit then does not start a second agy, does not call a worker stopped or dead, and types
nothing.

Messages between workers go by the same script (`report --to WORKER`; a Claude worker runs the
kit's own copy with `--as NAME`). The board decides who and where the recipient is (board.peer,
which only reads). The body is a file copied into the recipient's worktree: `.agy-kit/messages/`
for an agy worker, `.kit-messages/` for a Claude worker. One fixed line is typed into an agy
recipient's session, by prompt() after typing_check (prompt_when_settled); nothing is ever typed
into a Claude worker's pane: the sender's inbox entry says "pass it on" and the orchestrator
relays it.
- Closed, for a worker that has not edited its staged script or report.json: free text is never
  typed (the line is fixed text, the checked sender name and a file name the script built); an
  agy pane is typed into only after the check above; the folder comes from the board; nothing
  is overwritten; no link is followed at the folder levels the script makes below the worktree
  or at the last part of --file (the worktree's own path and the folders above --file are taken
  as the system resolves them); the same message run twice, one after the other or at once, is
  delivered once (a lock on the message folder, then on the delivered file); a temporary file
  that a killed run left in the message folder is removed by the next run.
- Not closed: a worker that edits its staged script or report.json runs its own code and can
  name another sender; an edited `state` in report.json (or BOARD_AGY_STATE in the shell of a
  Claude worker that runs --as) points the typing check at files the worker wrote, so a notice
  can then be typed into an agy pane that shows a dialog; the body is untrusted text; the
  check-then-type race; a message to a Claude worker waits for the orchestrator.

The worker's git common folder goes on --add-dir, so git runs in the sandbox at the first try.
`wake` starts agy again with the launch's exact flags (kept in the launch record) and
`--conversation <id>`, refreshing `statusLine` to match a fresh launch (and adding the report
script's allow rule to records from before it existed).

Shared Herdr, state-folder, `/proc`, staging and send-record helpers live in `herdr_workers.py`
and are re-exported here so callers and tests keep the exact `agy.*` interface.

Python 3.6, standard library only: board.py imports it from its own folder. Every text read and
write is UTF-8, whatever the locale.
"""
import json
import os
import pathlib
import shlex
import stat
import sys

_KIT_DIR = os.path.dirname(os.path.realpath(__file__))
if _KIT_DIR not in sys.path:
    sys.path.insert(0, _KIT_DIR)

import herdr_workers  # noqa: E402
from herdr_workers import (  # noqa: E402, F401
    BUSY,
    DIALOG,
    ESC_UNSURE,
    HERDR_FAILED,
    LINE_SEPS,
    MAILBOX_IDLE_NUDGE,
    MAILBOX_NAME,
    MAILBOX_PEER_NUDGE,
    MAX_CLAUDE_WAKE_ARG_BYTES,
    MAX_MAILBOX_JSON_BYTES,
    NAME,
    NO_ANSWER,
    ORCHESTRATOR,
    PANE_ID,
    PID_STAMP,
    PROMPT_FAILED,
    RECORD,
    SESSION_ID,
    RESERVED_STATE_NAMES,
    SETTLED,
    STALE,
    STOPPED,
    TIMED_OUT,
    UNREADABLE,
    UNSURE,
    WORD_BUSY,
    WORD_DIALOG,
    _argv_is_agy,
    _argv_is_claude,
    _fs_path,
    _norm_path,
    _read_regular_json,
    _safe_send_id,
    ack_sends,
    acks_dir,
    claude_has_mailbox_hook,
    claude_hooks_root,
    claude_meta_path,
    claude_settings_path,
    clear_claude_pending_ups,
    deliver_mailbox_message,
    ensure_claude_hooks,
    error_code,
    esc_unsure,
    failure,
    failure_kind,
    forget_claude_hooks,
    forget_claude_meta,
    forget_inbox_seen,
    forget_mailbox,
    forget_ready,
    forget_sends,
    format_duration,
    git_common_dir,
    herdr,
    inbox_seen_path,
    is_reserved_record_name,
    live_worker_reservations,
    locale_refusal,
    mailbox_dir,
    mailbox_lock_path,
    mailbox_message_pending,
    mailbox_read_dir,
    mailbox_seen_path,
    mailbox_seen_peer_dir,
    migrate_inbox_inodes,
    new_send_id,
    normalize_utf8_text,
    number,
    open_claude_send_lock,
    open_claude_session_lock,
    open_launch_lock,
    orch_dir,
    panes_for_session,
    proc_alive,
    proc_ancestors,
    proc_cmdline,
    proc_root,
    proc_start_time,
    proc_stat,
    put,
    read_claude_meta,
    read_inbox_inodes,
    read_inbox_seen,
    read_inbox_state,
    read_json,
    read_mailbox_ack,
    read_sends,
    ready_left,
    ready_path,
    record_path,
    record_problem,
    release_worker_reservation,
    remove_mailbox_message,
    rename_prompt,
    reserve_worker_name,
    restore_claude_dropped_wake,
    seed_seen_peer,
    send_record_path,
    sends_dir,
    stamp_header,
    stamp_message,
    state_dir,
    status_path,
    unread,
    unsure,
    update_inbox_seen,
    write_claude_meta,
    write_inbox_seen,
    write_json,
    write_send,
)

# The folder in the worktree that holds the brief and the kit's files for the worker, so the
# worker reads nothing outside its own folder to start. Its .gitignore keeps it out of git.
STAGE = ".agy-kit"
DENY = ("command(git push origin main)", "command(git push origin HEAD:main)",
        "command(git push --force origin main)", "command(git push -f origin main)",
        "command(git push -u origin main)", "command(git push origin +main)",
        "command(git push origin HEAD:refs/heads/main)",
        "command(herdr)")
ALLOW = f"command(python3 {STAGE}/report)"  # the staged report script, run as WORKER.md says
# Set in the pane's shell before agy starts: agy compacts its context only at 95% of its window.
COMPACT = "AGY_CLI_AUTO_COMPACT_OVERRIDE=95%"
SWITCH = "agy workers"  # the LOCAL.md line that turns agy workers on
REMOTE_SWITCH = "agy remote control"  # the LOCAL.md line that starts workers with Remote Control on
PROJECT_KEY = "agy project"  # optional LOCAL.md line naming the agy project for workers
REVIEW_PROJECT_KEY = "agy review project"  # optional LOCAL.md line naming the agy project for reviews
REVIEW_PROJECT_ENV = "BOARD_AGY_REVIEW_PROJECT"  # exported in the worker shell for bin/review --vendor agy
ORCHESTRATOR_VENDOR_KEY = "Orchestrator vendor"  # optional LOCAL.md line: claude (default) or agy
ORCHESTRATOR_AGY_MODEL_KEY = "Orchestrator agy model"
ORCHESTRATOR_AGY_EFFORT_KEY = "Orchestrator agy effort"
ORCHESTRATOR_AGY_MODE_KEY = "Orchestrator agy mode"
ORCHESTRATOR_AGY_PROJECT_KEY = "Orchestrator agy project"
ORCHESTRATOR_AGY_ALLOW_STOP_KEY = "Orchestrator agy allow stop"
ORCHESTRATOR_MEMORY_KEY = "Orchestrator memory index"
# Defaults for `board.py start --agent agy` (each overridable via LOCAL.md / CLI flags).
DEFAULT_ORCHESTRATOR_MODEL = "gemini-4-carbon"
DEFAULT_ORCHESTRATOR_EFFORT = "high"
DEFAULT_ORCHESTRATOR_MODE = "accept-edits"
DEFAULT_ORCHESTRATOR_ALLOW_STOP = True
ORCHESTRATOR_MODES = ("accept-edits", "auto")
ORCHESTRATOR_DENY = (
    "command(herdr worktree remove)",
    "command(herdr workspace close --group)",
    "command(herdr server stop)",
    "command(git push --force)",
    "command(git push -f)",
)
# Safe board.py verbs allowed without prompting under --mode accept-edits: every read, board edit,
# brief, launch, send, wake, stop (by default), retire, done, and `account --check`; bare `account`
# and `account switch` are not allowed (`account switch` is also in permissions.ask); arbitrary
# `board.py claude` stays outside allow (only read-only agents/logs).
ORCHESTRATOR_SAFE_BOARD_VERBS = (
    "show", "alive", "context", "check", "inbox", "sends", "wait-notice", "sync", "pr", "reviews",
    "mergeable", "sweep", "resume", "here", "row", "note", "ask", "answer", "renumber", "watch",
    "unwatch", "apply", "place", "brief", "archive-done", "launch", "wake", "send", "retire",
    "done", "account --check", "claude agents", "claude logs",
)
ORCHESTRATOR_ASK_BOARD_VERBS = ("account switch", "claude")
# Note: agy `command(...)` rules match word prefixes (speed bumps, e.g., `git diff/log/show`
# flags such as `--output=` are not filtered at the command prefix layer). File tools: only the agy
# state folder is denied writes and the memory folder asks; the kit, `.git` folders and
# `account.env` are writable, as for a Claude seat.
ORCHESTRATOR_SAFE_COMMANDS = (
    "cd", "hostname", "date", "pwd", "ls", "stat", "wc", "squeue", "sacct",
    "herdr notification", "herdr workspace close", "herdr workspace list",
    "herdr agent list", "herdr agent get", "herdr agent read",
    "herdr pane list", "herdr pane process-info", "herdr worktree list",
    "gh pr view", "gh pr checks", "gh pr diff", "gh pr list",
    "gh issue view", "gh issue list", "gh label list",
    "git status", "git diff", "git log", "git fetch", "git show",
    "git branch --list", "git branch --show-current", "git rev-parse", "git worktree list",
)
ORCHESTRATOR_ASK_COMMANDS = (
    "gh api", "gh pr update-branch", "gh pr merge",
    "gh pr create", "gh pr comment", "gh pr edit", "gh pr review", "gh pr close",
    "gh issue create", "gh issue edit", "gh issue comment", "gh issue close",
    "git push", "git worktree remove",
    "sbatch", "scancel", "claude stop", "claude rm", "orc switch",
)
# Flags in agy's argv that take the next word as their value (so flag rewrites never touch a value).
VALUE_FLAGS = frozenset(("--mode", "--model", "--effort", "--settings", "--add-dir", "--conversation",
                         "--project", "--remote-control-name", "--agent", "--log-file", "--output-format",
                         "--input-format", "--print-timeout", "--json-schema", "--prompt-interactive", "-i",
                         "--print", "-p", "--prompt", "--resume", "-r"))
# Keys allowed in a review project's JSON file: metadata plus empty projectResources only.
REVIEW_META_KEYS = frozenset(("id", "name", "createdAt", "created_at", "updatedAt", "updated_at"))
REVIEW_RES_KEYS = frozenset(("projectResources", "project_resources"))
MAX_PROJECT_BYTES = 1024 * 1024

# A caller's own Herdr command, as a list of words, taken in place of $BOARD_HERDR. bin/agy-report
# sets it when it sends a message, so the typing check asks the Herdr the script itself calls
# ($HERDR_BIN_PATH is one path and may hold a space; $BOARD_HERDR is split at spaces).
HERDR = None
herdr_workers.register_herdr_source(lambda: HERDR)


def herdr_cmd():
    if HERDR:
        return list(HERDR)
    return herdr_workers.herdr_cmd()


def result(args, timeout=60):
    """The `result` object of one herdr call (delegates to herdr_workers using agy.herdr)."""
    return herdr_workers.result(args, timeout=timeout, herdr_fn=herdr)


def is_agy_session():
    """True when this process runs inside an agy session (and not a Claude Code session)."""
    return (os.environ.get("ANTIGRAVITY_AGENT") == "1"
            and not os.environ.get("CLAUDE_CODE_SESSION_ID")
            and not os.environ.get("CLAUDE_CODE_MESSAGING_SOCKET"))


def ancestor_agy_process(pid=None):
    """Walk /proc ancestry (excluding PID itself) for the nearest ancestor whose cmdline is `agy`.
    Returns (pid, starttime) or (None, None). Inside agy's PID-namespaced sandbox this returns
    (None, None), distinguishing host execution from sandbox execution."""
    self_pid = os.getpid() if pid is None else int(pid)
    for p, start in proc_ancestors(self_pid):
        if p == self_pid:
            continue
        if _argv_is_agy(proc_cmdline(p)):
            return p, start
    return None, None


def owner_settings_file():
    """agy's own settings file for this user ($BOARD_AGY_SETTINGS replaces it in tests)."""
    return pathlib.Path(os.environ.get("BOARD_AGY_SETTINGS")
                        or os.path.expanduser("~/.gemini/antigravity-cli/settings.json"))


def owner_status_command():
    """The owner's own agy status line command, or None. Read only."""
    line = read_json(owner_settings_file()).get("statusLine")
    cmd = line.get("command") if isinstance(line, dict) and line.get("type") == "command" else None
    return cmd if isinstance(cmd, str) and cmd.strip() else None


def _safe_realpath(path):
    try:
        return os.path.realpath(path)
    except (OSError, UnicodeError):
        return path


def usage_config_dir(state):
    """The agy account config_dir from <state>/usage-accounts.json matching owner_settings_file(),
    or the sole agy account's config_dir when exactly one is configured, else None."""
    data = read_json(os.path.join(str(state), "usage-accounts.json"))
    accs = data.get("accounts")
    if not isinstance(accs, list):
        return None
    agy_accs = [a for a in accs if isinstance(a, dict) and a.get("vendor") == "agy"
                and isinstance(a.get("config_dir"), str) and a.get("config_dir").strip()]
    if not agy_accs:
        return None
    want = _safe_realpath(str(owner_settings_file().parent))
    for a in agy_accs:
        cand = os.path.abspath(os.path.expanduser(a["config_dir"]))
        if _safe_realpath(cand) == want:
            return cand
    if len(agy_accs) == 1:
        return os.path.abspath(os.path.expanduser(agy_accs[0]["config_dir"]))
    return None


_agy_usage_config_dir = usage_config_dir


def _is_kit_usage_wrapper(cmd, kit, usage_state=None):
    if not cmd or "usage-status" not in cmd:
        return False
    try:
        kit_here = os.path.dirname(os.path.realpath(__file__))
        if kit_here not in sys.path:
            sys.path.insert(0, kit_here)
        import usage
        parsed = usage.parse_wrapper_command(cmd, expected_script=usage.wrapper_script_path(str(kit)))
        if parsed is None or parsed.get("vendor") != "agy":
            return False
        if usage_state and not usage.same_dir(parsed["state"], usage_state):
            return False
        return True
    except Exception:
        return False


def status_line(name, kit, usage_state=None):
    """The statusLine settings object for worker NAME (shared by launch and wake)."""
    status = [sys.executable or "python3", str(pathlib.Path(kit) / "bin" / "agy-status"), str(status_path(name))]
    owner = owner_status_command()
    if usage_state and not _is_kit_usage_wrapper(owner, kit, usage_state=usage_state):
        agy_cfg = usage_config_dir(usage_state)
        if agy_cfg:
            status += ["--usage-state", str(usage_state), "--usage-config-dir", agy_cfg]
    if owner:
        status += ["--then", owner]
    return {"type": "command", "command": " ".join(shlex.quote(c) for c in status)}


def settings(wt, name, kit, usage_state=None):
    """The session-only settings of worker NAME in worktree WT (a real path)."""
    return {"trustedWorkspaces": [wt],
            "permissions": {"allow": [ALLOW], "deny": list(DENY)},
            "statusLine": status_line(name, kit, usage_state=usage_state)}


def _safe_rule(kind, text):
    if not text or ")" in text or any(ord(c) < 0x20 or ord(c) == 0x7f or c in LINE_SEPS for c in text):
        return None
    return f"{kind}({text})"


def _safe_cmd_rule(text):
    return _safe_rule("command", text)


def _unique_paths(*paths):
    out = []
    for p in paths:
        if not p:
            continue
        for cand in (os.path.abspath(str(p)), os.path.realpath(str(p))):
            if cand and cand not in out:
                out.append(cand)
    return out


def orchestrator_permissions(kit, state, mode=DEFAULT_ORCHESTRATOR_MODE,
                             allow_stop=DEFAULT_ORCHESTRATOR_ALLOW_STOP,
                             extra_kits=(), extra_states=(),
                             deny_write_dirs=(), ask_write_dirs=(),
                             deny_write_paths=()):
    """Build agy permissions for an orchestrator session.
    - `accept-edits` (default, fail-closed): explicit `allow` for reads (including `read_file` on
      the kit, `deny_write_dirs`, and `ask_write_dirs` so they stay out of `--add-dir`), board
      edits, briefs, launches, sends, wakes, `board.py stop` (unless allow_stop=False), workspace
      close, `board.py retire`, `done`, and `account --check`, plus `ask` on `account switch`,
      `gh pr merge` and `write_file` on `ask_write_dirs`, and `deny` on footguns (`herdr workspace
      close --group`, `herdr worktree remove`, `herdr server stop`, force pushes) and `write_file`
      on `deny_write_dirs` (the agy state folder) and any `deny_write_paths` a caller passes
      (`board.py start` passes none). The kit is read in place
      (`read_file` allow) and is not closed to writes, as for a Claude seat. Every GitHub write,
      `git push`, `sbatch`, arbitrary `claude` subcommand and any delete pauses for the owner.
    - `auto` (fail-open speed bumps): `ask` on outward/destructive command prefixes plus `deny`."""
    if mode not in ORCHESTRATOR_MODES:
        raise ValueError(f"orchestrator mode must be one of {', '.join(ORCHESTRATOR_MODES)}, not {mode!r}")
    kits = _unique_paths(kit, *extra_kits)
    states = _unique_paths(state, *extra_states)
    board_prefixes = []
    for k in kits:
        board_prefixes.append(f"python3 {k}/board.py")
        for s in states:
            board_prefixes.append(f"python3 {k}/board.py --board {s}/BOARD.md")

    def add_rules(target, items, kind="command"):
        for item in items:
            rule = _safe_rule(kind, item)
            if rule and rule not in target:
                target.append(rule)

    def add_path_rules(target, dirs, kind):
        for d in _unique_paths(*dirs):
            base = d.rstrip("/") or "/"
            add_rules(target, [base, f"{base}/*", f"{base}/**"], kind=kind)

    deny = list(ORCHESTRATOR_DENY)
    add_path_rules(deny, list(deny_write_dirs) + list(deny_write_paths), kind="write_file")
    if mode == "accept-edits":
        allow = []
        add_rules(allow, ORCHESTRATOR_SAFE_COMMANDS)
        add_rules(allow, [f"python3 {k}/check_post.py" for k in kits])
        verbs = list(ORCHESTRATOR_SAFE_BOARD_VERBS) + (["stop"] if allow_stop else [])
        add_rules(allow, [f"{pfx} {v}" for pfx in board_prefixes for v in verbs])
        add_path_rules(allow, list(kits) + list(deny_write_dirs) + list(ask_write_dirs), kind="read_file")
        ask = ["command(gh pr merge)"]  # a merge pauses for the owner, as git push does
        add_rules(ask, [f"{pfx} account switch" for pfx in board_prefixes])
        add_path_rules(ask, ask_write_dirs, kind="write_file")
        return {"allow": allow, "ask": ask, "deny": deny}

    ask = []
    add_rules(ask, ORCHESTRATOR_ASK_COMMANDS)
    ask_verbs = list(ORCHESTRATOR_ASK_BOARD_VERBS) + ([] if allow_stop else ["stop"])
    add_rules(ask, [f"{pfx} {v}" for pfx in board_prefixes for v in ask_verbs])
    add_path_rules(ask, ask_write_dirs, kind="write_file")
    return {"ask": ask, "deny": deny}


def orchestrator_settings(checkout, kit, state, mode=DEFAULT_ORCHESTRATOR_MODE,
                          allow_stop=DEFAULT_ORCHESTRATOR_ALLOW_STOP,
                          extra_kits=(), extra_states=(),
                          deny_write_dirs=(), ask_write_dirs=(),
                          deny_write_paths=()):
    """The session-only --settings object for an agy orchestrator in CHECKOUT."""
    real = os.path.realpath(str(checkout))
    return {
        "trustedWorkspaces": [real],
        "permissions": orchestrator_permissions(
            kit, state, mode=mode, allow_stop=allow_stop,
            extra_kits=extra_kits, extra_states=extra_states,
            deny_write_dirs=deny_write_dirs, ask_write_dirs=ask_write_dirs,
            deny_write_paths=deny_write_paths,
        ),
        "statusLine": status_line(ORCHESTRATOR, kit, usage_state=state),
    }


def orchestrator_args(model, effort, settings_, add_dirs, mode=DEFAULT_ORCHESTRATOR_MODE,
                      remote_control=False, remote_control_name=None, project=None,
                      prompt="/orchestrator"):
    """agy's arguments (after the executable) for an agy orchestrator session."""
    if mode not in ORCHESTRATOR_MODES:
        raise ValueError(f"orchestrator mode must be one of {', '.join(ORCHESTRATOR_MODES)}, not {mode!r}")
    args = ["--mode", mode, "--model", model]
    if effort:
        args += ["--effort", effort]
    args += ["--settings", json.dumps(settings_, sort_keys=True)]
    for d in add_dirs:
        args += ["--add-dir", str(d)]
    if project:
        args += ["--project", project]
    if remote_control:
        args += ["--remote-control"]
        if remote_control_name:
            args += ["--remote-control-name", remote_control_name]
    if prompt:
        args += ["--prompt-interactive", prompt]
    return args


def projects_dir():
    """Where agy stores local project JSON files ($BOARD_AGY_PROJECTS replaces it in tests)."""
    return pathlib.Path(os.environ.get("BOARD_AGY_PROJECTS")
                        or os.path.expanduser("~/.gemini/config/projects"))


def _bad_token(text):
    """Why TEXT cannot be a single-line CLI project name/id, or None."""
    if not isinstance(text, str):
        return "must be text"
    if any(ord(c) < 0x20 or ord(c) == 0x7f or c in LINE_SEPS for c in text):
        return "holds a control character or line break"
    trimmed = text.strip(" \t")
    if not trimmed:
        return "is empty"
    if trimmed != text:
        return "has leading or trailing whitespace"
    if trimmed.startswith("-"):
        return "must not start with '-'"
    return None


def _is_empty_field(val):
    return val is None or val == "" or val == [] or val == {}


def _review_project_problem(data):
    """Why a project JSON object DATA is unsafe for an isolated review run, or None. Fail closed:
    only metadata keys and an empty projectResources ({} or {"resources": []}) may be non-empty."""
    for k, v in data.items():
        if k in REVIEW_META_KEYS:
            continue
        if k in REVIEW_RES_KEYS:
            if v is None or v == {}:
                continue
            if isinstance(v, dict) and set(v.keys()) <= {"resources"} and (v.get("resources") in (None, [])):
                continue
            return ("holds `projectResources` (folders or resources agy adds to the review workspace); "
                    "use a project with empty `projectResources` ({})")
        if not _is_empty_field(v):
            return f"holds `{k}` (a review project may hold only id, name and empty projectResources)"
    return None


def resolve_project(spec, for_review=False):
    """Resolve an agy project SPEC (id or case-insensitive name) read-only against projects_dir().
    Returns (resolved_id, display_name). Raises ValueError when SPEC is malformed, missing,
    ambiguous (two projects share the name), or—with FOR_REVIEW—holds workspace resources,
    permission grants or other non-empty config fields. Skips symlinks and unreadable files."""
    if not isinstance(spec, str):
        raise ValueError("agy project must be text")
    if any(ord(c) < 0x20 or ord(c) == 0x7f or c in LINE_SEPS for c in spec):
        raise ValueError(f"agy project {spec!r} holds a control character or line break")
    spec = spec.strip(" \t")
    bad = _bad_token(spec)
    if bad:
        raise ValueError(f"agy project {spec!r} {bad}")
    folder = projects_dir()
    if os.path.islink(str(folder)) or not os.path.isdir(str(folder)):
        raise ValueError(f"agy project {spec!r} cannot be read: {folder} is not a directory")
    by_id, by_name = [], []
    try:
        names = sorted(os.listdir(str(folder)))
    except OSError as e:
        raise ValueError(f"agy project {spec!r} cannot be read: {folder} ({e.strerror or type(e).__name__})")
    for fn in names:
        if not fn.endswith(".json"):
            continue
        full = os.path.join(str(folder), fn)
        try:
            fd = os.open(full, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except OSError:
            continue
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_PROJECT_BYTES:
                continue
            chunks, total = [], 0
            too_big = False
            while True:
                chunk = os.read(fd, 65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_PROJECT_BYTES:
                    too_big = True
                    break
                chunks.append(chunk)
            if too_big:
                continue
            raw = b"".join(chunks).decode("utf-8")
            data = json.loads(raw)
        except (OSError, UnicodeError, ValueError):
            continue
        finally:
            os.close(fd)
        if not isinstance(data, dict):
            continue
        pid = data.get("id")
        pname = data.get("name")
        if isinstance(pid, str) and pid == spec:
            by_id.append((pid, pname if isinstance(pname, str) else pid, data))
        if isinstance(pname, str) and pname.lower() == spec.lower():
            by_name.append((pid, pname, data))
    if by_id:
        if len(by_id) > 1:
            raise ValueError(f"agy project id {spec!r} appears in more than one file in {folder}")
        pid, pname, data = by_id[0]
    elif by_name:
        if len(by_name) > 1:
            ids = ", ".join(str(p[0]) for p in by_name)
            raise ValueError(f"agy project {spec!r} matches more than one project in {folder} ({ids}): "
                             "name it by its id or remove the duplicate")
        pid, pname, data = by_name[0]
    else:
        raise ValueError(f"agy project {spec!r} was not found in {folder} (agy would fall back to CLI Project): "
                         "create it first, or clear the setting")
    if not isinstance(pid, str) or _bad_token(pid):
        raise ValueError(f"agy project {spec!r} in {folder} has an unusable id ({pid!r})")
    if for_review:
        why = _review_project_problem(data)
        if why:
            raise ValueError(f"agy review project {spec!r} (id {pid}) cannot be used for reviews: {why}")
    return pid, pname


def hooks_dir(name):
    """Worker-scoped agy hooks directory outside the worktree (sibling to mailbox/):
    `<state_dir>/agy-hooks/<name>`."""
    if not isinstance(name, str) or not NAME.match(name):
        raise ValueError(f"invalid worker name for agy hooks: {name!r}")
    return state_dir() / "agy-hooks" / name


def ensure_hooks(name, kit, wt=None):
    """Stage `<state_dir>/agy-hooks/<name>/.agents/hooks.json` pointing `PreInvocation` and
    `Stop` at `<kit>/bin/kit-mailbox-hook`. Passed to `agy` via `--add-dir` (outside the
    worktree and sibling to `mailbox/`). Refuses symlinks at any level. Returns the hooks
    directory Path."""
    hdir = hooks_dir(name)
    root_b = os.fsencode(str(hdir.parent))
    hdir_b = os.fsencode(str(hdir))
    agents_b = os.path.join(hdir_b, b".agents")
    for folder_b, label in ((root_b, hdir.parent), (hdir_b, hdir), (agents_b, hdir / ".agents")):
        if os.path.islink(folder_b):
            raise OSError(f"{label} is a symlink: refusing to stage agy mailbox hooks")
        os.makedirs(folder_b, exist_ok=True)
        if os.path.islink(folder_b) or not os.path.isdir(folder_b):
            raise OSError(f"{label} is not a real directory")

    hook_script = os.path.abspath(os.path.join(str(kit), "bin", "kit-mailbox-hook"))
    py = sys.executable or "python3"
    parts = [hook_script, "--vendor", "agy", "--worker", name, "--state", str(state_dir()), "--python", py]
    if wt:
        parts += ["--peer", os.path.abspath(os.path.join(str(wt), STAGE, "messages"))]
    cmd = " ".join(shlex.quote(p) for p in parts)

    hooks = {
        "kit-mailbox": {
            "PreInvocation": [
                {
                    "type": "command",
                    "command": cmd,
                    "timeout": 10,
                }
            ],
            "Stop": [
                {
                    "type": "command",
                    "command": cmd,
                    "timeout": 10,
                }
            ],
        }
    }
    put(agents_b, b"hooks.json", (json.dumps(hooks, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    return hdir


def forget_hooks(name):
    """Remove the files staged by ensure_hooks(NAME) without recursive deletion of unknown
    paths or following symlinks. Returns paths that could not be removed."""
    if not isinstance(name, str) or not NAME.match(name):
        return []
    hdir = hooks_dir(name)
    if os.path.islink(str(hdir.parent)) or os.path.islink(str(hdir)):
        return []
    kept = []
    hj = hdir / ".agents" / "hooks.json"
    if not os.path.islink(str(hdir / ".agents")):
        try:
            os.unlink(str(hj))
        except FileNotFoundError:
            pass
        except OSError:
            kept.append(hj)
    for folder in (hdir / ".agents", hdir, hdir.parent):
        if os.path.islink(str(folder)):
            continue
        try:
            os.rmdir(str(folder))
        except FileNotFoundError:
            pass
        except OSError:
            pass
    return kept


def with_add_dir(args, directory, replace_dir=None):
    """ARGS (a launch's agy arguments) with `--add-dir DIRECTORY` ensured (inserted before
    `--conversation` or `--` when absent). Walks VALUE_FLAGS so flag values are untouched.
    When REPLACE_DIR is given and differs from DIRECTORY, removes `--add-dir REPLACE_DIR`."""
    directory = str(directory)
    replace_dir = str(replace_dir) if replace_dir and str(replace_dir) != directory else None
    out, tail = [], []
    has_dir = False
    i, n = 0, len(args)
    while i < n:
        a = args[i]
        if a == "--":
            tail = list(args[i:])
            break
        if a == "--add-dir":
            if i + 1 >= n:
                raise ValueError("the launch's arguments hold a dangling --add-dir")
            val = args[i + 1]
            if replace_dir and val == replace_dir:
                i += 2
                continue
            if val == directory:
                has_dir = True
            out += [a, val]
            i += 2
            continue
        if a.startswith("--add-dir="):
            val = a[len("--add-dir="):]
            if replace_dir and val == replace_dir:
                i += 1
                continue
            if val == directory:
                has_dir = True
            out.append(a)
            i += 1
            continue
        if a in VALUE_FLAGS:
            out.append(a)
            if i + 1 < n:
                out.append(args[i + 1])
                i += 2
            else:
                i += 1
            continue
        out.append(a)
        i += 1
    if not has_dir:
        pos = len(out)
        j = 0
        while j < len(out):
            if out[j] == "--conversation":
                pos = j
                break
            j += 2 if out[j] in VALUE_FLAGS and j + 1 < len(out) else 1
        out[pos:pos] = ["--add-dir", directory]
    return out + tail


def agy_args(model, effort, settings_, add_dirs, conversation=None, remote_control=False,
             remote_control_name=None, project=None):
    """agy's arguments (after the executable) for a worker."""
    args = ["--mode", "auto", "--model", model]
    if effort:
        args += ["--effort", effort]
    args += ["--settings", json.dumps(settings_, sort_keys=True)]
    for d in add_dirs:
        args += ["--add-dir", d]
    if project:
        args += ["--project", project]
    if remote_control:
        args += ["--remote-control"]
        if remote_control_name:
            args += ["--remote-control-name", remote_control_name]
    if conversation:
        args += ["--conversation", conversation]
    return args


def with_remote_control(args, enabled, name=None):
    """ARGS (a launch's agy arguments) with --remote-control (and --remote-control-name NAME when
    given) added when ENABLED, or stripped when not. Walks value-taking flags so a flag's value is
    never mistaken for a flag. Inserted before --conversation (or --) when present."""
    out = []
    i = 0
    n = len(args)
    tail = []
    while i < n:
        a = args[i]
        if a == "--":
            tail = list(args[i:])
            break
        if a == "--remote-control" or a.startswith("--remote-control="):
            i += 1
            continue
        if a == "--remote-control-name":
            i += 2 if i + 1 < n else 1
            continue
        if a.startswith("--remote-control-name="):
            i += 1
            continue
        if a in VALUE_FLAGS:
            out.append(a)
            if i + 1 < n:
                out.append(args[i + 1])
                i += 2
            else:
                i += 1
            continue
        out.append(a)
        i += 1
    if enabled:
        add = ["--remote-control"] + (["--remote-control-name", name] if name else [])
        pos = len(out)
        j = 0
        while j < len(out):
            if out[j] == "--conversation":
                pos = j
                break
            j += 2 if out[j] in VALUE_FLAGS and j + 1 < len(out) else 1
        out[pos:pos] = add
    return out + tail


def _settings_index(args):
    """Index of --settings's value in ARGS (respecting VALUE_FLAGS and --), or raise ValueError."""
    i, n = 0, len(args)
    while i < n:
        a = args[i]
        if a == "--":
            break
        if a == "--settings":
            if i + 1 >= n:
                raise ValueError("the launch's arguments hold no --settings")
            return i + 1
        i += 2 if a in VALUE_FLAGS and i + 1 < n else 1
    raise ValueError("the launch's arguments hold no --settings")


def with_allow(args):
    """ARGS (a launch's agy arguments) with the report script's allow rule in their --settings,
    added when it is absent: a worker launched before the rule existed gets it at its next
    wake. ARGS as given when the rule is there. ValueError when there are no --settings, or they
    are no JSON object, or `permissions` or its `allow` is of another type: nothing malformed is
    handed on."""
    out = list(args)
    at = _settings_index(out)
    try:
        held = json.loads(out[at])
    except (ValueError, TypeError):
        raise ValueError("the launch's --settings are not JSON")
    perms = held.setdefault("permissions", {}) if isinstance(held, dict) else None
    allow = perms.setdefault("allow", []) if isinstance(perms, dict) else None
    if not isinstance(allow, list):
        raise ValueError("the launch's --settings hold no `permissions.allow` list")
    if ALLOW in allow:
        return list(args)
    allow.append(ALLOW)
    out[at] = json.dumps(held, sort_keys=True)
    return out


def with_status_line(args, name, kit, usage_state=None):
    """ARGS (a launch's agy arguments) with --settings's statusLine refreshed to match a fresh
    launch (`status_line(name, kit, usage_state=usage_state)`), keeping every other settings key
    unchanged. ARGS as given when statusLine already matches. ValueError when --settings is
    missing or not a JSON object."""
    out = list(args)
    at = _settings_index(out)
    try:
        held = json.loads(out[at])
    except (ValueError, TypeError):
        raise ValueError("the launch's --settings are not JSON")
    if not isinstance(held, dict):
        raise ValueError("the launch's --settings are not a JSON object")
    new_sl = status_line(name, kit, usage_state=usage_state)
    if held.get("statusLine") == new_sl:
        return list(args)
    held["statusLine"] = new_sl
    out[at] = json.dumps(held, sort_keys=True)
    return out


def stage(wt, brief_file, name, kit, inbox, address):
    """Stage WT/.agy-kit/ for an agy worker (delegates to herdr_workers.stage_worker)."""
    return herdr_workers.stage_worker(wt, brief_file, name, kit, inbox, address,
                                      stage_dir=STAGE, worker_doc="AGY_WORKER.md", vendor="agy")


def first_prompt(name):
    """The one message that starts an agy worker."""
    return herdr_workers.first_prompt_for(name, STAGE)


def status(name):
    """The worker's status file: conversation_id, conversation_title, agent_state,
    tool_confirmation_pending, context_window, written_at; {} when none was written."""
    return read_json(status_path(name))


def forget_status(name):
    """Remove worker NAME's status file (none is fine): what an agy that has ended last wrote
    must not be read for a later agy of that name. Returns None, or the error."""
    try:
        status_path(name).unlink()
    except FileNotFoundError:
        return None
    except OSError as e:
        return e
    return None


def fresh(name, since):
    """The worker's status file when it was written at or after SINCE (epoch seconds: this agy
    process's start), else None."""
    st = status(name)
    return st if written_since(st, since) else None


def written_since(st, since):
    """Was the status ST written at or after SINCE?"""
    at, since = number(st.get("written_at")), number(since)
    return at is not None and since is not None and at >= since


def checked_status(name, since):
    """(why the status file does not let anything be typed into worker NAME's pane, or None; the
    status file as read, once). The file must be readable and written since SINCE (this agy
    process's start); DIALOG when it says a permission dialog is open. A SINCE that is no
    number (a launch record that is missing or damaged, or holds no start time) is a refusal:
    without it the file's age cannot be judged."""
    if number(since) is None:
        return (f"the launch record of {name} ({record_path(name)}, or its row's) holds no start time "
                "that can be read, so the age of its status file is not known and a dialog cannot be "
                "ruled out: stop the agy by hand (/exit in its pane), then `board.py wake` it"), {}
    path = status_path(name)
    if not path.exists():
        return (f"no status file for {name} ({path}): agy's status line has not run since it started, "
                "so a dialog cannot be ruled out"), {}
    st = read_json(path)
    if not st:
        return f"the status file of {name} ({path}) cannot be read, so a dialog cannot be ruled out", {}
    if not written_since(st, since):
        return (f"the status file of {name} ({path}) {STALE} (not written since this agy started), "
                "so a dialog cannot be ruled out"), st
    return (DIALOG if st.get("tool_confirmation_pending") else None), st


def status_problem(name, since):
    """Why the status file does not let anything be typed into worker NAME's pane, or None
    (checked_status)."""
    return checked_status(name, since)[0]


def find(name):
    """What Herdr says of the agent NAME (`herdr agent get`), using agy.herdr."""
    return herdr_workers.find(name, herdr_fn=herdr)


def context_usage(st):
    """(tokens, pct) from status dict ST's `context_window`: (int(pct * size / 100), pct) when both
    `used_percentage` and `context_window_size` are finite non-negative numbers (with size > 0);
    (None, pct) when only `used_percentage` is; (None, None) otherwise."""
    cw = st.get("context_window") if isinstance(st, dict) else None
    if not isinstance(cw, dict):
        return None, None
    pct = number(cw.get("used_percentage"))
    if pct is None or pct < 0:
        return None, None
    size = number(cw.get("context_window_size"))
    if size is None or size <= 0:
        return None, pct
    return int(pct * size / 100), pct


def live_line(name, context_limit=400000):
    """(live?, one line) for `alive`: Herdr's agent NAME and the status file. live? is None when
    Herdr could not be read: the worker is then neither live nor dead."""
    a, why = find(name)
    if a is None:
        return None, f"unknown: {unread(why)}"
    if a.get("agent") != "agy":
        other = f" (Herdr's agent {name} is {a.get('agent')})" if a else ""
        return False, f"dead: no agy agent named {name} in Herdr{other}"
    st = status(name)
    tokens, pct = context_usage(st)
    parts = [f"live  herdr {a.get('pane_id')}", f"state {a.get('agent_status')}"]
    if tokens is not None:
        parts.append(f"context {tokens // 1000}k ({pct:.0f}%)")
        if tokens > context_limit:
            parts.append(f"past {context_limit // 1000}k")
    elif pct is not None:
        parts.append(f"context {pct:.0f}%")
    if st.get("tool_confirmation_pending") or a.get("agent_status") == "blocked":
        parts.append("A PERMISSION DIALOG IS OPEN: the owner's to answer; nothing is typed into it")
    return True, "  ".join(parts)


def typing_read(name, since):
    """(kind, why, esc, word) for typing into agy worker NAME's pane now."""
    a, why = find(name)
    if a is None:
        return "no", f"{unread(why)}, so a dialog in {name}'s pane cannot be ruled out", False, HERDR_FAILED
    if a.get("agent") != "agy":
        return ("no", f"no agy agent named {name} runs in Herdr"
                + (f" (Herdr's agent {name} is {a.get('agent')})" if a else ""), False, UNREADABLE if a else STOPPED)
    no, st = checked_status(name, since)
    sound = no in (None, DIALOG)  # the status file is there, readable and of this agy process
    if a.get("agent_status") == "blocked" and not sound:
        return "no", (f"Herdr shows {name} blocked (pane {a.get('pane_id')}): a dialog, which typed text "
                      f"would answer; and {no}, so no Esc is sent either. Read the pane (`herdr agent "
                      "read`) and leave it to the owner"), False, WORD_DIALOG
    if no == DIALOG:
        return "no", (f"{name} shows a permission dialog (pane {a.get('pane_id')}): typed text would answer it. "
                      "Read the pane (`herdr agent read`) and leave it to the owner"), sound, WORD_DIALOG
    if a.get("agent_status") == "blocked":
        detail = ("question or prompt dialog (Herdr shows blocked, status tool_use)"
                  if st.get("agent_state") == "tool_use" else "dialog (Herdr shows blocked)")
        return "no", (f"{name} shows a {detail} (pane {a.get('pane_id')}): typed text would answer it. "
                      "Read the pane (`herdr agent read`) and leave it to the owner"), sound, WORD_DIALOG
    if no:
        return "no", no, False, UNREADABLE
    state = st.get("agent_state")
    if state != "idle":
        return BUSY, (f"{name}'s status line shows the state {state!r}, not 'idle' (a question dialog "
                      f"shows 'tool_use'): typed text could answer it (pane {a.get('pane_id')})"), True, WORD_BUSY
    if a.get("agent_status") not in SETTLED:
        return (BUSY, f"Herdr shows {name} {a.get('agent_status')!r}, not idle or done",
                a.get("agent_status") == "working", WORD_BUSY)
    return None, None, False, None


def typing_state(name, since):
    """typing_read's (kind, why, esc)."""
    return typing_read(name, since)[:3]


def typing_check(name, since):
    """typing_read's (kind, why)."""
    return typing_read(name, since)[:2]


def typing_refusal(name, since):
    """Why nothing may be typed into worker NAME's pane now, or None (typing_check)."""
    return typing_check(name, since)[1]


def prompt(name, text, since, wait=None):
    """Type TEXT into agent NAME as one prompt (Herdr's `agent prompt`; TEXT goes as given, even
    when it starts with "-"), after typing_refusal with SINCE. No `--` before TEXT (Herdr 0.9.5)."""
    return herdr_workers.prompt_with(name, text, since, typing_refusal, wait=wait, herdr_fn=herdr)


def prompt_when_settled(name, text, since, wait, step=5.0):
    """Type TEXT into agy agent NAME once typing_read lets it, waiting up to WAIT seconds."""
    return herdr_workers.prompt_when_settled_with(name, text, since, wait, step, typing_read, prompt)


def interrupt(name):
    """Send the Esc key to agent NAME (`herdr agent send-keys NAME esc`)."""
    return herdr_workers.interrupt(name, herdr_fn=herdr)


def list_agents():
    """(agents list, why) from one `herdr agent list` call."""
    return herdr_workers.list_agents(herdr_fn=herdr)


def session_panes(session):
    """(panes, why): the panes of Herdr's `claude` agents whose session is SESSION."""
    return herdr_workers.session_panes(session, herdr_fn=herdr)


def ancestor_pane(agent_kind="claude", agents=None):
    """Find a Herdr AGENT_KIND (`claude` or `agy`) pane whose foreground process is an ancestor."""
    return herdr_workers.ancestor_pane(agent_kind=agent_kind, agents=agents, herdr_fn=herdr)
