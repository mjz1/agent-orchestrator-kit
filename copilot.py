"""Copilot workers: interactive GitHub Copilot CLI (`copilot`) sessions in Herdr panes.

board.py launches one with `launch NAME --agent copilot`: in the worker's worktree, in a pane of
the Herdr workspace open on it, as `copilot --model <model> [--reasoning-effort <effort>]` with
a worker-scoped `--plugin-dir` guard (`bin/copilot-guard`, never in `~/.copilot` and never inside
the worktree's `.github/` or `.claude/`), `--allow-all-tools --add-dir <git common dir>
--deny-tool shell(herdr) --no-ask-user --no-auto-update --sync-session=off`, and named NAME in
Herdr so `alive`, `send`, `stop` and `wake` reach it by that name. Everything here is off until
the owner's LOCAL.md says `- copilot workers: on`.

Session identity, observability and fail-closed typing (tested on copilot 1.0.128, Herdr 0.9.5;
TESTED.md, Workers in `copilot`):
- Session id: generated upfront (`uuid.uuid4()`), passed via `--session-id <uuid>` and `--name
  <name>` on launch, saved in the launch record and the row's Session id cell, and confirmed in
  `$COPILOT_HOME/session-state/<uuid>/events.jsonl` (`session.start` is written at startup before
  any prompt). The kit does not depend on Herdr's `~/.copilot/hooks/herdr-agent-state.sh` (which
  uses Python 3.7+ `time.time_ns()` and fails on Python 3.6; Herdr's PTY detection tracks
  `agent: "copilot"` and `idle`/`working`/`blocked`/`done`/`launch_pending` without it).
- Typing check (`typing_read`): fails closed by requiring BOTH:
  1. Herdr (`herdr agent get <name>`) reports `agent == "copilot"`, `agent_status in ("idle",
     "done")`, `launch_pending` not true, `interactive_ready` not false; AND
  2. `events.jsonl` for the worker's `session_id` exists, parses cleanly, matches `session_id` in
     `session.start`, and shows zero unresolved permission/user-input/elicitation/plan dialogs,
     zero open main-agent turns or tool calls, zero open `preToolUse` hooks, and no pending
     submitted prompt.
  This narrows the check-then-type race without closing it (as for `agy`).
- Context usage: read from `events.jsonl` (`session.usage_info`, `session.usage_record`
  `inputTokens`/`maxPromptTokens`, or `session.shutdown` `currentTokens`).
- Worker guard: staged in `<state_dir>/copilot-plugins/<name>/` (outside the worktree) and passed
  via `--plugin-dir`. Blocks `herdr`, force pushes, pushes to protected branches, branch deletes,
  and `gh pr merge` while allowing feature-branch pushes and `python3 .copilot-kit/report`.
- Folder trust: subfolders of a trusted folder inherit trust in Copilot CLI, so worktrees under a
  trusted main checkout start with no dialog. For untrusted scratch folders, optional LOCAL.md
  `- copilot allow all: on` exports `COPILOT_ALLOW_ALL=true` in the pane shell, which enables
  `--allow-all` (all tools, paths and URLs) in addition to trusting the folder for that session
  without writing to `~/.copilot/config.json` (leave off on already-trusted real checkouts).

Shared Herdr, state-folder, `/proc`, staging and send-record helpers live in `herdr_workers.py`.

Python 3.6+, standard library only. Every text read and write is UTF-8, whatever the locale.
"""
import calendar
import json
import os
import pathlib
import re
import shlex
import stat
import sys
import uuid

_KIT_DIR = os.path.dirname(os.path.realpath(__file__))
if _KIT_DIR not in sys.path:
    sys.path.insert(0, _KIT_DIR)

import herdr_workers  # noqa: E402
from herdr_workers import (  # noqa: E402, F401
    BUSY,
    ESC_UNSURE,
    HERDR_FAILED,
    MAILBOX_IDLE_NUDGE,
    MAILBOX_PEER_NUDGE,
    NAME,
    NO_ANSWER,
    PROMPT_FAILED,
    SESSION_ID,
    SETTLED,
    STOPPED,
    UNREADABLE,
    UNSURE,
    WORD_BUSY,
    WORD_DIALOG,
    deliver_mailbox_message,
    esc_unsure,
    failure,
    failure_kind,
    forget_mailbox,
    forget_ready,
    forget_sends,
    format_duration,
    git_common_dir,
    herdr,
    mailbox_dir,
    number,
    put,
    read_json,
    read_mailbox_ack,
    ready_path,
    record_path,
    record_problem,
    remove_mailbox_message,
    rename_prompt,
    state_dir,
    unread,
    unsure,
    write_json,
)


def find(name):
    return herdr_workers.find(name, herdr_fn=herdr)


def result(args, timeout=60):
    return herdr_workers.result(args, timeout=timeout, herdr_fn=herdr)


def interrupt(name):
    return herdr_workers.interrupt(name, herdr_fn=herdr)


def list_agents():
    return herdr_workers.list_agents(herdr_fn=herdr)

STAGE = ".copilot-kit"
WORKER_DOC = "COPILOT_WORKER.md"
SWITCH = "copilot workers"  # the LOCAL.md line that turns copilot workers on
ALLOW_ALL_SWITCH = "copilot allow all"  # optional LOCAL.md line exporting COPILOT_ALLOW_ALL=true
SYNC_SWITCH = "copilot sync session"  # optional LOCAL.md line passing --sync-session=on
COMPACT = "COPILOT_BACKGROUND_COMPACTION_THRESHOLD=0.95"
NO_AUTO_UPDATE = "COPILOT_AUTO_UPDATE=false"
ALLOW_ALL_ENV = "COPILOT_ALLOW_ALL=true"
DENY_HERDR = "shell(herdr)"
# Flags in copilot's argv that take the next word as their value (so flag rewrites never touch values).
VALUE_FLAGS = frozenset((
    "--model", "--reasoning-effort", "--effort", "--session-id", "--name", "-n",
    "--resume", "-r", "--add-dir", "--deny-tool", "--allow-tool", "--plugin-dir",
    "--log-dir", "--log-level", "--context", "--mode", "--max-ai-credits",
    "--usage-output-file", "-C", "--agent", "--allow-url", "--deny-url",
    "--available-tools", "--excluded-tools", "--disable-mcp-server", "--enable-mcp-server",
    "--additional-mcp-config", "--auto-tier", "--max-autopilot-continues",
    "--output-format", "--stream", "--secret-env-vars", "-i", "--interactive", "-p", "--prompt",
))


def new_session_id():
    """A fresh UUID for `--session-id`."""
    return str(uuid.uuid4())


def copilot_home():
    """Copilot's state directory: $BOARD_COPILOT_HOME (for tests), else $COPILOT_HOME, else ~/.copilot."""
    raw = os.environ.get("BOARD_COPILOT_HOME") or os.environ.get("COPILOT_HOME") or "~/.copilot"
    return pathlib.Path(os.path.abspath(os.path.expanduser(raw)))


def valid_session_id(session_id):
    return (isinstance(session_id, str) and bool(session_id)
            and bool(SESSION_ID.match(session_id))
            and "/" not in session_id and "\\" not in session_id
            and session_id not in (".", ".."))


def events_path(session_id):
    """Path to Copilot's session event log `$COPILOT_HOME/session-state/<id>/events.jsonl`, or None."""
    if not valid_session_id(session_id):
        return None
    return copilot_home() / "session-state" / session_id / "events.jsonl"


def plugin_dir(name):
    """Worker-scoped plugin directory outside the worktree: `<state_dir>/copilot-plugins/<name>`."""
    if not isinstance(name, str) or not NAME.match(name):
        raise ValueError(f"invalid worker name for copilot plugin: {name!r}")
    return state_dir() / "copilot-plugins" / name


def ensure_plugin(name, kit, wt=None):
    """Stage `<state_dir>/copilot-plugins/<name>/` with `plugin.json` and `hooks/hooks.json`
    pointing `preToolUse` at `<kit>/bin/copilot-guard` and `postToolUse`, `agentStop`, and
    `userPromptSubmitted` at `<kit>/bin/kit-mailbox-hook`. Never follows symlinks and never
    touches `~/.copilot` or the worker's worktree. Returns the plugin directory Path."""
    pdir = plugin_dir(name)
    root_b = os.fsencode(str(pdir.parent))
    pdir_b = os.fsencode(str(pdir))
    hooks_b = os.path.join(pdir_b, b"hooks")
    if os.path.islink(root_b):
        raise OSError(f"{pdir.parent} is a symlink: refusing to stage Copilot plugin")
    os.makedirs(root_b, exist_ok=True)
    if os.path.islink(pdir_b):
        raise OSError(f"{pdir} is a symlink: refusing to stage Copilot plugin")
    os.makedirs(pdir_b, exist_ok=True)
    if os.path.islink(hooks_b):
        raise OSError(f"{pdir / 'hooks'} is a symlink: refusing to stage Copilot plugin")
    os.makedirs(hooks_b, exist_ok=True)

    guard = os.path.abspath(os.path.join(str(kit), "bin", "copilot-guard"))
    hook_script = os.path.abspath(os.path.join(str(kit), "bin", "kit-mailbox-hook"))
    py = sys.executable or "python3"
    cmd = f"{shlex.quote(py)} {shlex.quote(guard)}"

    def mailbox_cmd(ev_name):
        parts = [hook_script, "--vendor", "copilot", "--worker", name,
                 "--state", str(state_dir()), "--event", ev_name, "--python", py]
        if wt:
            parts += ["--peer", os.path.abspath(os.path.join(str(wt), STAGE, "messages"))]
        return " ".join(shlex.quote(p) for p in parts)

    manifest = {
        "name": f"kit-copilot-worker-{name}",
        "version": "0.1.0",
        "description": "Orchestrator kit worker-scoped preToolUse guard and mailbox hooks",
        "hooks": "hooks/hooks.json",
    }
    hooks = {
        "version": 1,
        "hooks": {
            "preToolUse": [
                {
                    "type": "command",
                    "bash": cmd,
                    "matcher": "bash|write_bash|shell|powershell|sh|zsh",
                    "timeoutSec": 15,
                }
            ],
            "postToolUse": [
                {
                    "type": "command",
                    "bash": mailbox_cmd("postToolUse"),
                    "timeoutSec": 10,
                }
            ],
            "agentStop": [
                {
                    "type": "command",
                    "bash": mailbox_cmd("agentStop"),
                    "timeoutSec": 10,
                }
            ],
            "userPromptSubmitted": [
                {
                    "type": "command",
                    "bash": mailbox_cmd("userPromptSubmitted"),
                    "timeoutSec": 10,
                }
            ],
        },
    }
    put(pdir_b, b"plugin.json", (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    put(hooks_b, b"hooks.json", (json.dumps(hooks, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    return pdir


def forget_plugin(name):
    """Remove the files staged by ensure_plugin(NAME) without recursive deletion of unknown paths.
    Returns paths that could not be removed."""
    if not isinstance(name, str) or not NAME.match(name):
        return []
    pdir = plugin_dir(name)
    kept = []
    for path in (pdir / "hooks" / "hooks.json", pdir / "plugin.json"):
        try:
            os.unlink(str(path))
        except FileNotFoundError:
            pass
        except OSError:
            kept.append(path)
    for folder in (pdir / "hooks", pdir):
        try:
            os.rmdir(str(folder))
        except FileNotFoundError:
            pass
        except OSError:
            pass  # non-empty or not removable; leave without force-deleting unknown files
    return kept


def copilot_args(model, effort, add_dirs, plugin_path, session_id=None, name=None,
                 resume=None, sync_session=False):
    """copilot's arguments (after the executable) for a worker launch or wake."""
    args = ["--model", model]
    if effort:
        args += ["--reasoning-effort", effort]
    if resume:
        args += ["--resume", resume]
    else:
        if session_id:
            args += ["--session-id", session_id]
        if name:
            args += ["--name", name]
    args += ["--allow-all-tools"]
    for d in add_dirs:
        args += ["--add-dir", str(d)]
    args += ["--deny-tool", DENY_HERDR]
    if plugin_path:
        args += ["--plugin-dir", str(plugin_path)]
    args += ["--no-ask-user", "--no-auto-update",
             "--sync-session=on" if sync_session else "--sync-session=off"]
    return args


def with_wake_args(args, resume_id, plugin_path, sync_session=False):
    """Rewrite a launch's copilot ARGS for `wake`: drop `--session-id`, `--name`/`-n`, prior
    `--resume`/`-r`, `--plugin-dir`, and `--sync-session*`; ensure `--resume RESUME_ID`,
    `--plugin-dir PLUGIN_PATH`, `--deny-tool shell(herdr)`, `--no-ask-user`, `--no-auto-update`,
    and `--sync-session=on|off`."""
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        raise ValueError("the launch's arguments are no list of words")
    out, tail = [], []
    i, n = 0, len(args)
    drop_pair = frozenset(("--session-id", "--name", "-n", "--resume", "-r", "--plugin-dir"))
    drop_prefix = ("--session-id=", "--name=", "--resume=", "--plugin-dir=", "--sync-session=")
    has_deny_herdr = False
    has_no_ask = False
    has_no_update = False
    while i < n:
        a = args[i]
        if a == "--":
            tail = list(args[i:])
            break
        if a in drop_pair:
            i += 2 if i + 1 < n else 1
            continue
        if a == "--sync-session":
            if i + 1 < n and args[i + 1] in ("on", "off"):
                i += 2
            else:
                i += 1
            continue
        if a.startswith(drop_prefix):
            i += 1
            continue
        if a == "--deny-tool" and i + 1 < n:
            if args[i + 1] == DENY_HERDR:
                has_deny_herdr = True
            out += [a, args[i + 1]]
            i += 2
            continue
        if a == f"--deny-tool={DENY_HERDR}":
            has_deny_herdr = True
            out.append(a)
            i += 1
            continue
        if a == "--no-ask-user":
            has_no_ask = True
        elif a == "--no-auto-update":
            has_no_update = True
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
    out += ["--resume", resume_id]
    if not has_deny_herdr:
        out += ["--deny-tool", DENY_HERDR]
    if plugin_path:
        out += ["--plugin-dir", str(plugin_path)]
    if not has_no_ask:
        out.append("--no-ask-user")
    if not has_no_update:
        out.append("--no-auto-update")
    out.append("--sync-session=on" if sync_session else "--sync-session=off")
    return out + tail


def locale_refusal(*paths):
    """Why a copilot launch or wake must stop under a non-UTF-8 locale, or None."""
    return herdr_workers.locale_refusal(*paths, vendor="copilot")


def stage(wt, brief_file, name, kit, inbox, address):
    """Stage WT/.copilot-kit/ for a Copilot worker (delegates to herdr_workers.stage_worker)."""
    return herdr_workers.stage_worker(wt, brief_file, name, kit, inbox, address,
                                      stage_dir=STAGE, worker_doc=WORKER_DOC, vendor="copilot")


def first_prompt(name):
    """The one message that starts a Copilot worker."""
    return herdr_workers.first_prompt_for(name, STAGE)


def wake_prompt():
    """The default wake prompt for a Copilot worker."""
    return herdr_workers.wake_prompt_for(STAGE)


_ISO_TS_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d+))?(Z|[+-]\d{2}:?\d{2})\Z")


def _parse_event_epoch(ts):
    """Parse Copilot's ISO-8601 event timestamp into UTC epoch seconds (Python 3.6 safe), or None."""
    if not isinstance(ts, str):
        return None
    m = _ISO_TS_RE.match(ts.strip())
    if not m:
        return None
    yr, mo, dy, hr, mn, sc, frac, tz = m.groups()
    try:
        base = calendar.timegm((int(yr), int(mo), int(dy), int(hr), int(mn), int(sc), 0, 0, 0))
    except (ValueError, OverflowError):
        return None
    if frac:
        base += float("0." + frac)
    if tz != "Z":
        sign = 1 if tz[0] == "+" else -1
        tzh = int(tz[1:3])
        tzm = int(tz[-2:])
        base -= sign * (tzh * 3600 + tzm * 60)
    return float(base)


def parse_events(session_id, since=None):
    """Read `$COPILOT_HOME/session-state/<session_id>/events.jsonl` line-by-line.
    Returns a structured dict summarizing dialogs, active turns/tools/hooks, pending prompt,
    context tokens/limit, and readability. Fails closed on missing, symlinked, non-regular,
    unreadable, or mismatched-session files. Clears transient dialogs/turns on session.start,
    session.resume, and session.shutdown; when SINCE (epoch seconds of the current process start)
    is given, unclosed dialogs/turns/tools/hooks from timestamps strictly earlier than SINCE - 2s
    (a prior crashed process) are not attributed to the current process."""
    base = {
        "exists": False,
        "readable": False,
        "corrupt": False,
        "partial_tail": False,
        "started": False,
        "session_id": None,
        "open_dialogs": [],
        "open_turns": 0,
        "open_tools": 0,
        "open_hooks": 0,
        "pending_prompt": False,
        "context_tokens": None,
        "context_limit": None,
        "total_nano_aiu": None,
        "path": None,
    }
    path = events_path(session_id)
    if path is None:
        return base
    base["path"] = str(path)
    try:
        fd = os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return base
    except OSError:
        base["exists"] = True
        return base
    base["exists"] = True
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return base
        with os.fdopen(fd, "rb") as fh:
            fd = None
            raw_bytes = fh.read()
    except OSError:
        return base
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass

    ends_with_nl = raw_bytes.endswith(b"\n")
    lines = raw_bytes.split(b"\n")
    if lines and lines[-1] == b"":
        lines.pop()
    if not lines:
        return base

    since_cut = (float(since) - 2.0) if number(since) is not None else None
    open_perms = set()
    open_inputs = set()
    open_elicits = set()
    open_plans = set()
    open_turns = set()
    open_tools = set()
    open_pre_hooks = set()
    pending_prompt = False
    last_finish_reason = None
    started_sid = None
    started = False
    ctx_tokens = None
    ctx_limit = None
    total_nano = None
    summed_nano = 0
    line_count = 0

    def is_stale_ev(ev_epoch):
        return since_cut is not None and ev_epoch is not None and ev_epoch < since_cut

    def clear_live_state():
        nonlocal pending_prompt, last_finish_reason
        open_perms.clear()
        open_inputs.clear()
        open_elicits.clear()
        open_plans.clear()
        open_turns.clear()
        open_tools.clear()
        open_pre_hooks.clear()
        pending_prompt = False
        last_finish_reason = None

    for idx, raw_line in enumerate(lines):
        if raw_line.endswith(b"\r"):
            raw_line = raw_line[:-1]
        if not raw_line.strip():
            continue
        try:
            ev = json.loads(raw_line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            if idx == len(lines) - 1 and not ends_with_nl:
                base["partial_tail"] = True
                break
            base["corrupt"] = True
            return base
        if not isinstance(ev, dict):
            base["corrupt"] = True
            return base
        line_count += 1
        t = ev.get("type")
        d = ev.get("data") if isinstance(ev.get("data"), dict) else {}
        ev_ep = _parse_event_epoch(ev.get("timestamp"))
        stale = is_stale_ev(ev_ep)

        if t == "session.start":
            started = True
            if isinstance(d.get("sessionId"), str) and d["sessionId"]:
                started_sid = d["sessionId"]
            clear_live_state()
        elif t == "session.resume":
            clear_live_state()
        elif t == "user.message":
            if not stale:
                pending_prompt = True
                last_finish_reason = None
        elif t == "hook.start":
            ht = d.get("hookType")
            hid = d.get("hookInvocationId")
            if not stale:
                if ht == "userPromptSubmitted":
                    pending_prompt = True
                    last_finish_reason = None
                elif ht == "preToolUse" and isinstance(hid, str) and hid:
                    open_pre_hooks.add(hid)
        elif t == "hook.end":
            ht = d.get("hookType")
            hid = d.get("hookInvocationId")
            if ht == "preToolUse" and isinstance(hid, str):
                open_pre_hooks.discard(hid)
            elif ht == "agentStop":
                pending_prompt = False
        elif t == "assistant.turn_start":
            if not stale and not d.get("parentToolCallId"):
                tid = d.get("turnId")
                open_turns.add(str(tid) if tid is not None else f"_turn_{idx}")
                last_finish_reason = None
        elif t == "assistant.turn_end":
            if not d.get("parentToolCallId"):
                tid = d.get("turnId")
                if tid is not None:
                    open_turns.discard(str(tid))
                elif open_turns:
                    open_turns.clear()
                if (last_finish_reason == "stop" and not open_turns and not open_tools
                        and not open_perms and not open_inputs and not open_elicits and not open_plans):
                    pending_prompt = False
        elif t in ("assistant.idle", "session.idle"):
            open_turns.clear()
            pending_prompt = False
        elif t in ("abort", "session.error"):
            open_turns.clear()
            open_tools.clear()
            pending_prompt = False
        elif t == "session.shutdown":
            clear_live_state()
            ct = number(d.get("currentTokens"))
            if ct is not None and ct >= 0:
                ctx_tokens = int(ct)
            tn = number(d.get("totalNanoAiu"))
            if tn is not None and tn >= 0:
                total_nano = int(tn)
        elif t == "tool.execution_start":
            if not stale and not d.get("parentToolCallId"):
                cid = d.get("toolCallId")
                open_tools.add(str(cid) if cid is not None else f"_tool_{idx}")
        elif t == "tool.execution_complete":
            cid = d.get("toolCallId")
            if cid is not None:
                open_tools.discard(str(cid))
        elif t in ("permission.requested", "program.permission_requested"):
            if not stale and not d.get("resolvedByHook"):
                rid = d.get("requestId")
                open_perms.add(str(rid) if rid is not None else f"_perm_{idx}")
        elif t == "permission.completed":
            rid = d.get("requestId")
            if rid is not None:
                open_perms.discard(str(rid))
        elif t == "user_input.requested":
            if not stale:
                rid = d.get("requestId")
                open_inputs.add(str(rid) if rid is not None else f"_input_{idx}")
        elif t == "user_input.completed":
            rid = d.get("requestId")
            if rid is not None:
                open_inputs.discard(str(rid))
        elif t == "elicitation.requested":
            if not stale:
                rid = d.get("requestId")
                open_elicits.add(str(rid) if rid is not None else f"_elicit_{idx}")
        elif t == "elicitation.completed":
            rid = d.get("requestId")
            if rid is not None:
                open_elicits.discard(str(rid))
        elif t == "exit_plan_mode.requested":
            if not stale:
                rid = d.get("requestId")
                open_plans.add(str(rid) if rid is not None else f"_plan_{idx}")
        elif t == "exit_plan_mode.completed":
            rid = d.get("requestId")
            if rid is not None:
                open_plans.discard(str(rid))
        elif t == "session.usage_info":
            ct = number(d.get("currentTokens"))
            lim = number(d.get("tokenLimit"))
            if ct is not None and ct >= 0:
                ctx_tokens = int(ct)
            if lim is not None and lim > 0:
                ctx_limit = int(lim)
        elif t == "session.usage_record":
            u = d.get("usage") if isinstance(d.get("usage"), dict) else {}
            if not d.get("parentToolCallId"):
                if isinstance(u.get("finishReason"), str):
                    last_finish_reason = u["finishReason"]
                it = number(u.get("inputTokens"))
                lim = number(u.get("maxPromptTokens"))
                if it is not None and it >= 0:
                    ctx_tokens = int(it)
                if lim is not None and lim > 0:
                    ctx_limit = int(lim)
            cu = u.get("copilotUsage") if isinstance(u.get("copilotUsage"), dict) else {}
            tn = number(cu.get("totalNanoAiu"))
            if tn is not None and tn >= 0:
                summed_nano += int(tn)
        elif t == "session.usage_checkpoint":
            if not open_turns and not open_tools and last_finish_reason != "tool_calls":
                pending_prompt = False
            tn = number(d.get("totalNanoAiu"))
            if tn is not None and tn >= 0:
                total_nano = int(tn)

    if line_count == 0:
        return base

    dialogs = ([("permission", r) for r in sorted(open_perms)]
               + [("user_input", r) for r in sorted(open_inputs)]
               + [("elicitation", r) for r in sorted(open_elicits)]
               + [("exit_plan_mode", r) for r in sorted(open_plans)])
    base.update(
        readable=True,
        started=started,
        session_id=started_sid,
        open_dialogs=dialogs,
        open_turns=len(open_turns),
        open_tools=len(open_tools),
        open_hooks=len(open_pre_hooks),
        pending_prompt=pending_prompt,
        context_tokens=ctx_tokens,
        context_limit=ctx_limit,
        total_nano_aiu=total_nano if total_nano is not None else (summed_nano or None),
    )
    return base


def _context_from_events(ev):
    if not ev or not ev["readable"] or ev["context_tokens"] is None:
        return None, None
    tokens = ev["context_tokens"]
    limit = ev["context_limit"]
    if limit and limit > 0:
        return tokens, 100.0 * tokens / limit
    return tokens, None


def context_usage(session_id):
    """(tokens, pct) from Copilot's `events.jsonl` for SESSION_ID, or (None, None)."""
    return _context_from_events(parse_events(session_id))


def _session_id_for(name, session_id=None):
    if valid_session_id(session_id):
        return session_id
    rec = read_json(record_path(name))
    sid = rec.get("session_id") or rec.get("conversation")
    return sid if valid_session_id(sid) else None


def live_line(name, session_id=None, context_limit=400000, since=None):
    """(live?, one line) for `alive`: Herdr's agent NAME and Copilot's events.jsonl."""
    a, why = find(name)
    if a is None:
        return None, f"unknown: {unread(why)}"
    if a.get("agent") != "copilot":
        other = f" (Herdr's agent {name} is {a.get('agent')})" if a else ""
        return False, f"dead: no copilot agent named {name} in Herdr{other}"
    sid = _session_id_for(name, session_id)
    if since is None:
        since = read_json(record_path(name)).get("started_at")
    ev = parse_events(sid, since=since) if sid else None
    tokens, pct = _context_from_events(ev)
    parts = [f"live  herdr {a.get('pane_id')}", f"state {a.get('agent_status')}"]
    if tokens is not None:
        if pct is not None:
            parts.append(f"context {tokens // 1000}k ({pct:.0f}%)")
        else:
            parts.append(f"context {tokens // 1000}k")
        if tokens > context_limit:
            parts.append(f"past {context_limit // 1000}k")
    if (a.get("agent_status") == "blocked" or a.get("launch_pending") is True
            or (ev and ev["readable"] and ev["open_dialogs"])):
        parts.append("A PERMISSION DIALOG IS OPEN: the owner's to answer; nothing is typed into it")
    return True, "  ".join(parts)


def typing_read(name, since, session_id=None):
    """(kind, why, esc, word) for typing into Copilot worker NAME's pane now.
    Fails closed across Herdr (`agent == 'copilot'`, settled status, not blocked/launch_pending,
    not interactive_ready==False) and `events.jsonl` (exists, matches session_id, zero open
    dialogs/turns/tools/hooks/pending prompts)."""
    a, why = find(name)
    if a is None:
        return "no", f"{unread(why)}, so a dialog in {name}'s pane cannot be ruled out", False, HERDR_FAILED
    if a.get("agent") != "copilot":
        return ("no", f"no copilot agent named {name} runs in Herdr"
                + (f" (Herdr's agent {name} is {a.get('agent')})" if a else ""),
                False, UNREADABLE if a else STOPPED)
    if number(since) is None:
        return ("no", f"the launch record of {name} ({record_path(name)}, or its row's) holds no start time "
                "that can be read, so a dialog cannot be ruled out: stop copilot by hand (/exit in its pane), "
                "then `board.py wake` it", False, UNREADABLE)
    sid = _session_id_for(name, session_id)
    ev = parse_events(sid, since=since) if sid else None
    sound_events = bool(ev and ev["readable"] and ev["started"]
                        and (not ev["session_id"] or ev["session_id"] == sid))

    if a.get("launch_pending") is True:
        return ("no", f"Herdr shows {name} blocked during startup (pane {a.get('pane_id')}: folder trust or "
                "startup dialog). Read the pane (`herdr agent read`) and leave it to the owner",
                False, WORD_DIALOG)
    if a.get("agent_status") == "blocked":
        detail = ("permission dialog (Herdr shows blocked)"
                  if (sound_events and ev["open_dialogs"]) else "dialog (Herdr shows blocked)")
        return ("no", f"{name} shows a {detail} (pane {a.get('pane_id')}): typed text would answer it. "
                "Read the pane (`herdr agent read`) and leave it to the owner",
                sound_events, WORD_DIALOG)
    if not sid:
        return ("no", f"no session id for copilot worker {name}: events.jsonl cannot be read, so a dialog "
                "cannot be ruled out", False, UNREADABLE)
    if not ev or not ev["exists"]:
        return ("no", f"no Copilot events.jsonl for {name} ({events_path(sid)}): session state is unknown, "
                "so a dialog cannot be ruled out", False, UNREADABLE)
    if not ev["readable"]:
        return ("no", f"Copilot events.jsonl for {name} ({ev['path']}) cannot be read, so a dialog "
                "cannot be ruled out", False, UNREADABLE)
    if not ev["started"] or (ev["session_id"] and ev["session_id"] != sid):
        return ("no", f"Copilot events.jsonl for {name} ({ev['path']}) does not match session {sid}, "
                "so a dialog cannot be ruled out", False, UNREADABLE)
    if ev["open_dialogs"]:
        kinds = ", ".join(sorted({k for k, _ in ev["open_dialogs"]}))
        return ("no", f"{name} shows a permission dialog ({kinds} open in events.jsonl, pane "
                f"{a.get('pane_id')}): typed text would answer it. Read the pane (`herdr agent read`) "
                "and leave it to the owner", True, WORD_DIALOG)
    if a.get("interactive_ready") is False:
        return BUSY, f"Herdr shows {name} not interactive_ready yet (pane {a.get('pane_id')})", False, WORD_BUSY
    if ev["partial_tail"]:
        return BUSY, f"Copilot events.jsonl for {name} is mid-write (pane {a.get('pane_id')})", False, WORD_BUSY
    if ev["open_turns"] or ev["open_tools"] or ev["open_hooks"] or ev["pending_prompt"]:
        return (BUSY, f"Copilot events.jsonl shows {name} mid-turn (turns={ev['open_turns']}, "
                f"tools={ev['open_tools']}, hooks={ev['open_hooks']}, pending={ev['pending_prompt']}, "
                f"pane {a.get('pane_id')})", True, WORD_BUSY)
    if a.get("agent_status") not in SETTLED:
        return (BUSY, f"Herdr shows {name} {a.get('agent_status')!r}, not idle or done",
                a.get("agent_status") == "working", WORD_BUSY)
    return None, None, False, None


def typing_state(name, since, session_id=None):
    return typing_read(name, since, session_id=session_id)[:3]


def typing_check(name, since, session_id=None):
    return typing_read(name, since, session_id=session_id)[:2]


def typing_refusal(name, since, session_id=None):
    return typing_check(name, since, session_id=session_id)[1]


def prompt(name, text, since, wait=None, session_id=None):
    """Type TEXT into Copilot agent NAME as one prompt after typing_refusal."""
    return herdr_workers.prompt_with(
        name, text, since, lambda n, s: typing_refusal(n, s, session_id=session_id),
        wait=wait, herdr_fn=herdr,
    )


def prompt_when_settled(name, text, since, wait, step=5.0, session_id=None):
    """Type TEXT into Copilot agent NAME once typing_read lets it, waiting up to WAIT seconds."""
    return herdr_workers.prompt_when_settled_with(
        name, text, since, wait, step,
        lambda n, s: typing_read(n, s, session_id=session_id),
        lambda n, body, s: prompt(n, body, s, session_id=session_id),
    )
