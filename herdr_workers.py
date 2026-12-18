"""Shared Herdr-pane worker plumbing used by non-Claude worker vendors (`agy.py`, `copilot.py`).

Holds the vendor-neutral parts of running interactive CLI workers in Herdr panes:
- Herdr JSON-RPC CLI calls (`herdr`, `failure`, `error_code`, `result`, `find`, `list_agents`,
  `interrupt`, `panes_for_session`, `session_panes`, `ancestor_pane`),
- state-folder storage (`state_dir`, `record_path`, `status_path`, `sends_dir`, `inbox_seen_path`,
  `read_inbox_seen`, `write_inbox_seen`, `ready_path`, `ready_left`, `forget_ready`),
- send/notice records (`new_send_id`, `send_record_path`, `write_send`, `read_sends`,
  `ack_sends`, `forget_sends`),
- `/proc` inspection (`proc_root`, `proc_stat`, `proc_start_time`, `proc_alive`, `proc_ancestors`,
  `proc_cmdline`),
- atomic JSON/file writes, worktree staging (`put`, `stage_worker`, `first_prompt_for`,
  `wake_prompt_for`), formatting (`stamp_header`, `stamp_message`, `format_duration`,
  `locale_refusal`, `git_common_dir`, `rename_prompt`, `record_problem`),
- generic fail-closed prompt & settled-wait loops (`prompt_with`, `prompt_when_settled_with`).

Python 3.6+, standard library only. Every text read and write is UTF-8, whatever the locale.
"""
import fcntl
import json
import math
import os
import pathlib
import re
import shlex
import stat
import subprocess
import sys
import time

# Herdr's rule for an agent name; the worker's name is its Herdr name.
NAME = re.compile(r"[a-z][a-z0-9_-]{0,31}\Z")
# Mailbox & Claude-hook worker names (allows longer Claude session names while remaining path-safe).
MAILBOX_NAME = re.compile(r"[a-z][a-z0-9_-]{0,127}\Z")
PANE_ID = re.compile(r"[A-Za-z0-9]+:p[A-Za-z0-9]+\Z")  # a Herdr pane id, as bin/agy-report takes it
SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")  # a session id, as bin/agy-report takes it
PID_STAMP = re.compile(r"([1-9]\d{0,9}):([0-9]{1,25})\Z")  # <pid>:<proc starttime>, fallback in ADDRESS
LINE_SEPS = frozenset("\r\n\x0b\x0c\x1c\x1d\x1e\x1f\x85\u2028\u2029")

TIMED_OUT = -1000  # herdr()'s exit code for a call that ran past its timeout (no process exits with it)

# What a launch record holds, by field, when it holds it: `wake`, `send` and `stop` refuse a
# record with a value of another type, naming the field (record_problem).
RECORD = (("name", str, "text"), ("worktree", str, "text"), ("pane", str, "text"), ("conversation", str, "text"),
          ("session_id", str, "text"), ("vendor", str, "text"), ("brief", str, "text"), ("args", list, "a list of words"),
          ("hooks_dir", str, "text"), ("mailbox_hook", bool, "a boolean"))

MAILBOX_IDLE_NUDGE = "[kit notice] unread orchestrator mailbox message; read the injected message"
MAILBOX_PEER_NUDGE = "[kit notice] unread peer mailbox message; read the injected message"
MAX_MAILBOX_JSON_BYTES = 4 * 1024 * 1024  # 4 MiB serialized cap matching mailbox_hook.py
MAX_CLAUDE_WAKE_ARG_BYTES = 64 * 1024  # keep single argv well below Linux MAX_ARG_STRLEN (128 KiB)
PEER_FILE_RE = re.compile(r"\d{8}-\d{6}_([a-z][a-z0-9_-]{0,127})_[0-9a-f]{8}\.md\Z")


def _fs_path(text):
    """Convert a UTF-8 path string (e.g., decoded from JSON) to filesystem-native `str`
    using surrogateescape so `os.path.*` and `os.fsencode` never raise under Python 3.6 LC_ALL=C."""
    if isinstance(text, pathlib.Path):
        text = str(text)
    if not isinstance(text, str) or not text:
        return text
    try:
        return os.fsdecode(text.encode("utf-8", "surrogateescape"))
    except UnicodeEncodeError:
        return os.fsdecode(text.encode("utf-8", "replace"))


def normalize_utf8_text(text):
    """Convert Python 3.6 surrogate-escaped UTF-8 CLI text (under LC_ALL=C) to valid Unicode."""
    if not isinstance(text, str):
        return text
    try:
        text.encode("utf-8")
        return text
    except UnicodeEncodeError:
        return text.encode("utf-8", "surrogateescape").decode("utf-8", "replace")

DIALOG = "dialog open"
STALE = "is stale"  # in checked_status's line for a status file older than the time it is held against
BUSY = "busy"
SETTLED = ("idle", "done")  # Herdr's states in which an agent waits for a prompt (or shows a dialog)

# Why a notice was not typed, in one or two fixed words: what a message's record in the sender's
# inbox says (bin/agy-report). STOPPED only when Herdr answers `agent_not_found`; WORD_DIALOG for
# Herdr's `blocked` or a pending dialog; UNREADABLE for everything else that is a "no".
STOPPED, WORD_BUSY, WORD_DIALOG = "stopped", "busy", "dialog"
HERDR_FAILED, UNREADABLE = "Herdr failed", "status unreadable"
NO_ANSWER = "no answer from Herdr"  # the typing itself was not answered in time: the text may be in the pane

UNSURE = "it may have been delivered"
PROMPT_FAILED = "`herdr agent prompt` failed"  # how prompt()'s line starts when Herdr refused the typing
ESC_UNSURE = "Esc may have reached it"
REVIEW_STATE_ENV = "BOARD_REVIEW_STATE"  # exported for bin/review to log usage under the state folder
REVIEW_ROW_ENV = "BOARD_REVIEW_ROW"      # exported for bin/review to tag usage lines with the board row

# A caller's own Herdr command, as a list of words, taken in place of $BOARD_HERDR. Vendor modules
# (like agy.py) may also register a callable returning their module-level HERDR override so callers
# that assign `agy.HERDR = [...]` keep working transparently.
HERDR = None
_HERDR_SOURCES = []


def register_herdr_source(fn):
    if fn not in _HERDR_SOURCES:
        _HERDR_SOURCES.append(fn)


def herdr_cmd():
    if HERDR:
        return list(HERDR)
    for src in _HERDR_SOURCES:
        val = src()
        if val:
            return list(val)
    return os.environ.get("BOARD_HERDR", "herdr").split()


def herdr(args, timeout=60):
    """(exit code, parsed JSON answer or None, stderr text) of one herdr call. The answer is read
    from stdout, else from stderr. TIMED_OUT as the code when it ran past TIMEOUT seconds
    ($BOARD_HERDR_TIMEOUT replaces every call's, for tests). The arguments go as UTF-8 bytes, so
    a prompt that is not ASCII is typed as it is under any locale."""
    try:
        timeout = float(os.environ.get("BOARD_HERDR_TIMEOUT") or timeout)
    except ValueError:
        pass
    try:
        res = subprocess.run([a.encode("utf-8", "surrogateescape") for a in herdr_cmd() + args],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                             encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        return TIMED_OUT, None, f"no answer within {timeout:.0f}s"
    except (OSError, ValueError) as e:  # no binary; an argument no process can take (a null byte)
        return 1, None, str(e) or type(e).__name__
    try:
        data = json.loads(res.stdout) if res.stdout.strip() else None
    except ValueError:
        data = None
    err = res.stderr.strip()
    if data is None and err.startswith("{"):
        try:
            data = json.loads(err)
        except ValueError:
            pass
    return res.returncode, data, err


def error_code(data):
    """The error code of a herdr JSON answer (a word), or None."""
    error = data.get("error") if isinstance(data, dict) else None
    code = error.get("code") if isinstance(error, dict) else None
    return code if isinstance(code, str) and code else None


def failure(code, data, err):
    """Why one herdr call (herdr()'s three values) failed, in a few words, or None. An answer that
    holds an `error` is a failure whatever the exit code: Herdr 0.9.5 answers `agent get` of an
    unknown name with an error object and exit 0 (TESTED.md, Workers in `agy`)."""
    if isinstance(data, dict) and data.get("error") is not None:
        return error_code(data) or f"an error Herdr did not name ({str(data['error'])[:80]})"
    if code:
        return err[:200] or f"exit {code}"
    return None


def result(args, timeout=60, herdr_fn=None):
    """The `result` object of one herdr call. ValueError, saying why, when the call failed
    (failure) or answered in another shape."""
    code, data, err = (herdr_fn or herdr)(args, timeout)
    why = failure(code, data, err)
    if why:
        raise ValueError(f"`herdr {' '.join(args[:2])}` failed: {why}")
    res = data.get("result") if isinstance(data, dict) else None
    if not isinstance(res, dict):
        raise ValueError(f"`herdr {' '.join(args[:2])}` answered in another shape")
    return res


FORBID_STATE_ENV = "BOARD_FORBID_STATE_DIRS"


def check_forbidden_state(path):
    """Fail if PATH resolves to or inside any directory in $BOARD_FORBID_STATE_DIRS (set by the
    test suite so no test or subprocess can touch real worker state)."""
    raw = os.environ.get(FORBID_STATE_ENV) or ""
    if not raw or not path:
        return
    real = os.fsencode(os.path.realpath(os.path.abspath(str(path))))
    sep = os.fsencode(os.sep)
    for entry in raw.split(os.pathsep):
        if not entry:
            continue
        forbid = os.fsencode(os.path.realpath(os.path.abspath(entry))).rstrip(sep)
        if forbid and (real == forbid or real.startswith(forbid + sep)):
            raise RuntimeError(f"Refusing to access real runtime state folder: {path}")


def state_dir():
    """Where Herdr worker launch records, status files, plugins and send records live:
    $BOARD_AGY_STATE, else the user's state folder. Outside the board's git folder, which `check`
    wants clean."""
    base = os.environ.get("BOARD_AGY_STATE") or os.path.join(
        os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "orchestrator-kit", "agy")
    resolved = pathlib.Path(os.path.abspath(base))  # status hooks run in the worktree, board.py elsewhere
    check_forbidden_state(resolved)
    return resolved


ORCHESTRATOR = "orchestrator"  # launch record and status file name for an agy orchestrator
RESERVED_STATE_NAMES = frozenset({"inbox-seen", "watcher", ORCHESTRATOR})


def is_reserved_record_name(name):
    """True when NAME would collide with a shared, orchestrator, or status JSON file in state_dir()."""
    return not isinstance(name, str) or name in RESERVED_STATE_NAMES or name.endswith(".status")


def record_path(name):
    return state_dir() / f"{name}.json"


def status_path(name):
    return state_dir() / f"{name}.status.json"


def sends_dir():
    """Where send and undelivered-notice records live: outside the board's git working tree so
    `board.py check` stays clean while a send waits or holds an unacknowledged failure."""
    return state_dir() / "sends"


def mailbox_dir(name):
    """Worker-scoped mailbox root outside the worktree: `<state_dir>/mailbox/<name>`."""
    if not isinstance(name, str) or not MAILBOX_NAME.match(name):
        raise ValueError(f"invalid worker name for mailbox: {name!r}")
    return state_dir() / "mailbox" / name


def orch_dir(name):
    """Orchestrator-only mailbox drop folder for worker NAME (`<state_dir>/mailbox/<name>/orch`)."""
    return mailbox_dir(name) / "orch"


def acks_dir(name):
    """Hook delivery receipt folder for worker NAME (`<state_dir>/mailbox/<name>/acks`)."""
    return mailbox_dir(name) / "acks"


def mailbox_read_dir(name):
    """Processed orchestrator messages for worker NAME (`<state_dir>/mailbox/<name>/read`)."""
    return mailbox_dir(name) / "read"


def mailbox_seen_peer_dir(name):
    """Fast-path marker folder for seen peer messages (`<state_dir>/mailbox/<name>/seen-peer`)."""
    return mailbox_dir(name) / "seen-peer"


def mailbox_seen_path(name):
    return mailbox_dir(name) / "seen.json"


def mailbox_lock_path(name):
    """Stable per-worker lock file outside `mailbox/<name>/` (`<state_dir>/mailbox/.<name>.lock`)
    shared by hook reads, sends, withdrawals, and `forget_mailbox` cleanup."""
    if not isinstance(name, str) or not MAILBOX_NAME.match(name):
        raise ValueError(f"invalid worker name for mailbox: {name!r}")
    return state_dir() / "mailbox" / f".{name}.lock"


def _ensure_real_mailbox_dirs(name):
    mb = mailbox_dir(name)
    for folder in (mb.parent, mb, mb / "orch", mb / "acks", mb / "read", mb / "seen-peer"):
        fb = os.fsencode(str(folder))
        if os.path.islink(fb):
            raise OSError(f"{folder} is a symlink: refusing to use mailbox directory")
        os.makedirs(fb, exist_ok=True)
        if os.path.islink(fb) or not os.path.isdir(fb):
            raise OSError(f"{folder} is not a real directory")
    return mb


def _open_mailbox_lock(name):
    lock_p = mailbox_lock_path(name)
    root_b = os.fsencode(str(lock_p.parent))
    if os.path.islink(root_b):
        raise OSError(f"{lock_p.parent} is a symlink: refusing to lock mailbox")
    os.makedirs(root_b, exist_ok=True)
    if os.path.islink(root_b) or not os.path.isdir(root_b):
        raise OSError(f"{lock_p.parent} is not a real directory")
    lock_b = os.fsencode(str(lock_p))
    fd = os.open(lock_b, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o644)
    fh = os.fdopen(fd, "r+b")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
    except OSError:
        try:
            fh.close()
        except OSError:
            pass
        raise
    return fh


def deliver_mailbox_message(name, send_id, body, sender="orchestrator", written_at=None, written_epoch=None):
    """Atomically write an orchestrator mailbox message for worker NAME under `.lock` without
    following symlinks, enforcing MAX_MAILBOX_JSON_BYTES. Returns the final Path in `orch/`."""
    if not _safe_send_id(send_id):
        raise ValueError(f"unsafe send id: {send_id!r}")
    if not isinstance(body, str):
        raise ValueError("mailbox body must be text")
    body = normalize_utf8_text(body)
    mb = _ensure_real_mailbox_dirs(name)
    orch = mb / "orch"
    now_ep = time.time() if written_epoch is None else written_epoch
    rec = {
        "id": send_id,
        "channel": "orchestrator",
        "sender": sender,
        "recipient": name,
        "written_at": written_at or time.strftime("%Y-%m-%d %H:%M"),
        "written_epoch": now_ep,
        "body": body,
    }
    raw = (json.dumps(rec, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    if len(raw) > MAX_MAILBOX_JSON_BYTES:
        raise ValueError(f"mailbox message ({len(raw)} bytes) exceeds {MAX_MAILBOX_JSON_BYTES}-byte limit")
    orch_b = os.fsencode(str(orch))
    tmp_b = os.path.join(orch_b, os.fsencode(f".{send_id}.{os.getpid()}.tmp"))
    final_b = os.path.join(orch_b, os.fsencode(f"{send_id}.json"))
    with _open_mailbox_lock(name):
        try:
            try:
                os.unlink(tmp_b)
            except FileNotFoundError:
                pass
            fd = os.open(tmp_b, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
            with os.fdopen(fd, "wb") as fh:
                fh.write(raw)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_b, final_b)
        except BaseException:
            try:
                os.unlink(tmp_b)
            except OSError:
                pass
            raise
    return orch / f"{send_id}.json"


def mailbox_message_pending(name, send_id):
    """True when `orch/<send_id>.json` for worker NAME exists as a regular non-symlink file."""
    if not (isinstance(name, str) and MAILBOX_NAME.match(name) and _safe_send_id(send_id)):
        return False
    od_fd = _open_dir_chain_nofollow(state_dir(), "mailbox", name, "orch")
    if od_fd is None:
        return False
    try:
        st = os.lstat(os.fsencode(f"{send_id}.json"), dir_fd=od_fd)
    except (OSError, ValueError):
        return False
    finally:
        try:
            os.close(od_fd)
        except OSError:
            pass
    return stat.S_ISREG(st.st_mode)


def seed_seen_peer(name, peer_dir):
    """Mark any pre-existing peer message files in PEER_DIR as seen for worker NAME under
    `.lock` so upgrading a pre-hook worker on `wake` does not replay old peer messages."""
    if not (isinstance(name, str) and MAILBOX_NAME.match(name) and peer_dir):
        return 0
    peer_s = _fs_path(peer_dir)
    if os.path.islink(peer_s) or not os.path.isdir(peer_s):
        return 0
    try:
        existing = [fn for fn in sorted(os.listdir(peer_s))
                    if PEER_FILE_RE.match(fn) and not os.path.islink(os.path.join(peer_s, fn))]
    except OSError:
        return 0
    if not existing:
        return 0
    mb = _ensure_real_mailbox_dirs(name)
    seen_p = mb / "seen.json"
    seen_peer_d = mb / "seen-peer"
    with _open_mailbox_lock(name):
        data = read_json(seen_p) if not os.path.islink(str(seen_p)) else {}
        orch_s = [x for x in data.get("orch", []) if isinstance(x, str)]
        peer_s_set = set(x for x in data.get("peer", []) if isinstance(x, str))
        added = 0
        for fn in existing:
            if fn not in peer_s_set:
                peer_s_set.add(fn)
                added += 1
            marker = seen_peer_d / fn
            if not marker.exists() and not os.path.islink(str(marker)):
                try:
                    put(os.fsencode(str(seen_peer_d)), os.fsencode(fn), b"")
                except OSError:
                    pass
        if added:
            put(os.fsencode(str(mb)), b"seen.json",
                (json.dumps({"orch": sorted(set(orch_s)), "peer": sorted(peer_s_set)},
                            indent=1, sort_keys=True) + "\n").encode("utf-8"))
    return added


def read_mailbox_ack(name, ack_id):
    """Read `acks/<ack_id>.json` for worker NAME without following symlinks. Returns the ack
    dict (verifying `id == ack_id`), or None when absent/unreadable/invalid."""
    if not (isinstance(name, str) and MAILBOX_NAME.match(name) and _safe_send_id(ack_id)):
        return None
    ad_fd = _open_dir_chain_nofollow(state_dir(), "mailbox", name, "acks")
    if ad_fd is None:
        return None
    try:
        data = _read_regular_json(f"{ack_id}.json", max_bytes=MAX_MAILBOX_JSON_BYTES, dir_fd=ad_fd)
    finally:
        try:
            os.close(ad_fd)
        except OSError:
            pass
    return data if data and data.get("id") == ack_id else None


def _read_mailbox_seen_orch(mb):
    """Read `seen.json["orch"]` inside mailbox folder MB without following symlinks.
    Returns a set of message ids (empty when `seen.json` is absent), or None when `seen.json`
    is a symlink, non-regular file, unreadable, or invalid JSON (callers fail closed)."""
    seen_p = mb / "seen.json"
    fd = None
    try:
        fd = os.open(str(seen_p), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return None
        with os.fdopen(fd, "rb") as fh:
            fd = None
            data = json.loads(fh.read().decode("utf-8"))
    except FileNotFoundError:
        return set()
    except (OSError, UnicodeDecodeError, ValueError):
        return None
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
    if not isinstance(data, dict):
        return None
    orch = data.get("orch", [])
    if not isinstance(orch, list):
        return None
    return {x for x in orch if isinstance(x, str)}


def _repair_mailbox_ack(mb, send_id):
    """Best-effort repair of `acks/<send_id>.json` when `seen.json` proves the orchestrator
    message was already injected (e.g., an earlier `write_ack()` failed). Returns True when the
    ack file was written."""
    acks_d = mb / "acks"
    if os.path.islink(str(acks_d)):
        return False
    try:
        os.makedirs(str(acks_d), exist_ok=True)
        if os.path.islink(str(acks_d)) or not os.path.isdir(str(acks_d)):
            return False
        rec = {
            "id": send_id,
            "channel": "orchestrator",
            "repaired": True,
            "injected_at": os.environ.get("BOARD_NOW") or time.strftime("%Y-%m-%d %H:%M"),
            "injected_epoch": time.time(),
        }
        raw = (json.dumps(rec, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8", "replace")
        put(os.fsencode(str(acks_d)), os.fsencode(f"{send_id}.json"), raw)
        return True
    except OSError:
        return False


def remove_mailbox_message(name, send_id):
    """Remove an unacked orchestrator mailbox message `orch/<send_id>.json` under `.lock`.
    Also checks `seen.json` and provisional Claude `pending-ups.json` under the lock: if SEND_ID
    is already in `seen.json["orch"]` (already injected, e.g. `write_ack` failed), repairs the
    missing ack (and archives `orch/<send_id>.json` to `read/` once the ack is written) and
    returns False; if `pending-ups.json` is unreadable/symlinked or lists SEND_ID (already
    injected on `UserPromptSubmit` awaiting tool/stop confirmation), leaves `orch/<send_id>.json`
    in place and returns False. Returns True only when an unseen message was removed from `orch/`."""
    if not (isinstance(name, str) and MAILBOX_NAME.match(name) and _safe_send_id(send_id)):
        return False
    mb = mailbox_dir(name)
    if any(os.path.islink(str(d)) for d in (mb.parent, mb, mb / "orch")):
        return False
    if not (mb / "orch").is_dir():
        return False
    try:
        with _open_mailbox_lock(name):
            if read_mailbox_ack(name, send_id) is not None:
                return False
            pending_p = mb / "pending-ups.json"
            if os.path.lexists(str(pending_p)):
                if os.path.islink(str(pending_p)):
                    return False
                try:
                    pfd = os.open(str(pending_p), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                    try:
                        pst = os.fstat(pfd)
                        if not stat.S_ISREG(pst.st_mode) or pst.st_size > MAX_MAILBOX_JSON_BYTES:
                            return False
                        with os.fdopen(pfd, "rb") as pfh:
                            pfd = None
                            raw_p = pfh.read(MAX_MAILBOX_JSON_BYTES + 1)
                    finally:
                        if pfd is not None:
                            os.close(pfd)
                    if len(raw_p) > MAX_MAILBOX_JSON_BYTES:
                        return False
                    pending = json.loads(raw_p.decode("utf-8"))
                except (OSError, ValueError, UnicodeError):
                    return False
                if not isinstance(pending, dict):
                    return False
                orch_list = pending.get("orch")
                if orch_list is not None and not isinstance(orch_list, list):
                    return False
                for item in (orch_list or ()):
                    if isinstance(item, dict) and item.get("id") == send_id:
                        return False
            seen_orch = _read_mailbox_seen_orch(mb)
            if seen_orch is None:
                return False
            if send_id in seen_orch:
                if _repair_mailbox_ack(mb, send_id):
                    read_d = mb / "read"
                    if not os.path.islink(str(read_d)):
                        try:
                            os.makedirs(str(read_d), exist_ok=True)
                            if not os.path.islink(str(read_d)) and os.path.isdir(str(read_d)):
                                os.replace(str(mb / "orch" / f"{send_id}.json"), str(read_d / f"{send_id}.json"))
                        except OSError:
                            pass
                return False
            path = mb / "orch" / f"{send_id}.json"
            try:
                os.unlink(str(path))
                return True
            except FileNotFoundError:
                return False
    except OSError:
        return False


def forget_mailbox(name):
    """Remove known mailbox files and folders for worker NAME under the shared lock
    `mailbox/.<name>.lock`, without recursive deletion of unknown paths or following symlinks.
    Aborts without deleting anything if the lock cannot be acquired. Returns paths that could
    not be removed."""
    if not isinstance(name, str) or not MAILBOX_NAME.match(name):
        return []
    mb = mailbox_dir(name)
    if os.path.islink(str(mb.parent)) or os.path.islink(str(mb)) or not os.path.isdir(str(mb)):
        return []
    try:
        lock_fh = _open_mailbox_lock(name)
    except OSError:
        return [mb]
    kept = []

    def unlink_matching(folder, pred):
        if os.path.islink(str(folder)) or not os.path.isdir(str(folder)):
            return
        try:
            entries = sorted(os.listdir(str(folder)))
        except OSError:
            kept.append(folder)
            return
        for fn in entries:
            if not pred(fn):
                continue
            full = folder / fn
            try:
                os.unlink(str(full))
            except FileNotFoundError:
                pass
            except OSError:
                kept.append(full)

    try:
        unlink_matching(mb / "orch", lambda fn: fn.endswith(".json") or fn.endswith(".tmp"))
        unlink_matching(mb / "acks", lambda fn: fn.endswith(".json") or fn.endswith(".tmp"))
        unlink_matching(mb / "read", lambda fn: fn.endswith(".json") or fn.endswith(".txt") or fn.endswith(".tmp"))
        unlink_matching(mb / "seen-peer", lambda fn: fn not in (".", ".."))
        unlink_matching(mb, lambda fn: fn in ("seen.json", "pending-ups.json", ".lock")
                        or (fn.startswith((".seen.json.", ".pending-ups.json.")) and fn.endswith(".tmp")))
        for folder in (mb / "orch", mb / "acks", mb / "read", mb / "seen-peer", mb):
            if os.path.islink(str(folder)):
                continue
            try:
                os.rmdir(str(folder))
            except FileNotFoundError:
                pass
            except OSError:
                pass
    finally:
        try:
            lock_fh.close()
        except OSError:
            pass
    return kept


def claude_hooks_root():
    """Directory holding Claude worker `--settings` hook JSON files and row metadata:
    `<state_dir>/claude-hooks`, sibling to `mailbox/` and outside any git worktree."""
    return state_dir() / "claude-hooks"


def claude_settings_path(name):
    """Path to the Claude `--settings` JSON file for worker NAME."""
    if not isinstance(name, str) or not MAILBOX_NAME.match(name):
        raise ValueError(f"invalid worker name for Claude hooks: {name!r}")
    return claude_hooks_root() / f"{name}.json"


def claude_meta_path(rowkey):
    """Path to the row-keyed Claude hook launch metadata file `<rowkey>.meta.json`."""
    if not isinstance(rowkey, str) or not MAILBOX_NAME.match(rowkey):
        raise ValueError(f"invalid row key for Claude hooks metadata: {rowkey!r}")
    return claude_hooks_root() / f"{rowkey}.meta.json"


def _ensure_claude_hooks_dir():
    root = claude_hooks_root()
    for folder in (root.parent, root):
        fb = os.fsencode(str(folder))
        if os.path.islink(fb):
            raise OSError(f"{folder} is a symlink: refusing to stage Claude mailbox hooks")
        os.makedirs(fb, exist_ok=True)
        if os.path.islink(fb) or not os.path.isdir(fb):
            raise OSError(f"{folder} is not a real directory")
    return root


def _open_dir_chain_nofollow(base_dir, *subdirs):
    """Open BASE_DIR and each component of SUBDIRS using O_DIRECTORY|O_NOFOLLOW per hop.
    Returns an open directory fd (caller must os.close), or None on error/symlink."""
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    nf = getattr(os, "O_NOFOLLOW", 0)
    cur = None
    try:
        cur = os.open(os.fsencode(str(base_dir)), flags)
        for sub in subdirs:
            nxt = os.open(os.fsencode(str(sub)), flags | nf, dir_fd=cur)
            os.close(cur)
            cur = nxt
        return cur
    except (OSError, ValueError):
        if cur is not None:
            try:
                os.close(cur)
            except OSError:
                pass
        return None


def _read_regular_json(path, max_bytes=262144, dir_fd=None):
    """Read regular non-symlink JSON file PATH with O_NOFOLLOW|O_NONBLOCK and a size cap.
    Returns a dict on success, or {} on missing/symlink/non-regular/oversized/invalid JSON."""
    fd = None
    try:
        fd = os.open(os.fsencode(str(path)), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dir_fd)
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size > max_bytes:
            return {}
        chunks, got = [], 0
        want = max_bytes + 1
        while got < want:
            chunk = os.read(fd, min(65536, want - got))
            if not chunk:
                break
            chunks.append(chunk)
            got += len(chunk)
        if got > max_bytes:
            return {}
        data = json.loads(b"".join(chunks).decode("utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, UnicodeDecodeError, ValueError, RecursionError):
        return {}
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass


def ensure_claude_hooks(name, kit, peer_dir=None):
    """Stage `<state_dir>/claude-hooks/<name>.json` for `claude --bg --settings <file>`,
    wiring `PostToolUse`, `PostToolUseFailure`, `UserPromptSubmit`, and `Stop` to
    `<kit>/bin/kit-mailbox-hook`. Refuses symlinks at any level. Returns the settings Path."""
    target = claude_settings_path(name)
    root = _ensure_claude_hooks_dir()
    hook_script = os.path.abspath(os.path.join(_fs_path(kit), "bin", "kit-mailbox-hook"))
    py = sys.executable or "python3"
    base = [hook_script, "--vendor", "claude", "--worker", name, "--state", str(state_dir()), "--python", py]
    if peer_dir:
        base += ["--peer", os.path.abspath(_fs_path(peer_dir))]
    hooks = {}
    for ev in ("PostToolUse", "PostToolUseFailure", "UserPromptSubmit", "Stop"):
        cmd = " ".join(shlex.quote(p) for p in base + ["--event", ev])
        hooks[ev] = [{"hooks": [{"type": "command", "command": cmd, "timeout": 10}]}]
    put(os.fsencode(str(root)), os.fsencode(f"{name}.json"),
        (json.dumps({"hooks": hooks}, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
        .encode("utf-8", "surrogateescape"))
    return target


def read_claude_meta(rowkey):
    """Read `<state_dir>/claude-hooks/<rowkey>.meta.json` (bounded, no-follow), converting
    stored UTF-8 paths to filesystem-native strings (C-locale safe on Python 3.6), or {}."""
    if not isinstance(rowkey, str) or not MAILBOX_NAME.match(rowkey):
        return {}
    root = claude_hooks_root()
    if os.path.islink(str(root.parent)) or os.path.islink(str(root)):
        return {}
    data = _read_regular_json(root / f"{rowkey}.meta.json")
    if data:
        for k in ("settings", "account", "peer"):
            if isinstance(data.get(k), str) and data[k]:
                data[k] = _fs_path(data[k])
    return data


def write_claude_meta(rowkey, rec):
    """Atomically write `<state_dir>/claude-hooks/<rowkey>.meta.json`, refusing symlinks."""
    path = claude_meta_path(rowkey)
    root = _ensure_claude_hooks_dir()
    put(os.fsencode(str(root)), os.fsencode(f"{rowkey}.meta.json"),
        (json.dumps(rec, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
        .encode("utf-8", "surrogateescape"))
    return path


def open_claude_send_lock(name):
    """Acquire an exclusive per-worker flock at `<state_dir>/claude-hooks/.<name>.send.lock`."""
    if not isinstance(name, str) or not MAILBOX_NAME.match(name):
        raise ValueError(f"invalid worker name for Claude send lock: {name!r}")
    root = _ensure_claude_hooks_dir()
    lock_b = os.path.join(os.fsencode(str(root)), os.fsencode(f".{name}.send.lock"))
    fd = os.open(lock_b, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o644)
    fh = os.fdopen(fd, "r+b")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
    except OSError:
        try:
            fh.close()
        except OSError:
            pass
        raise
    return fh


def open_claude_session_lock(sid):
    """Acquire an exclusive per-session flock at `<state_dir>/claude-hooks/.sid-<sid>.lock`
    to serialize EVERY stop-and-wake / `wake` transition for Claude session SID (including
    stopped sessions, legacy rows, `--via-wake`, and manual `board.py wake`)."""
    if not isinstance(sid, str) or not SESSION_ID.match(sid):
        raise ValueError(f"invalid session id for Claude session lock: {sid!r}")
    root = _ensure_claude_hooks_dir()
    lock_b = os.path.join(os.fsencode(str(root)), os.fsencode(f".sid-{sid}.lock"))
    fd = os.open(lock_b, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o644)
    fh = os.fdopen(fd, "r+b")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
    except OSError:
        try:
            fh.close()
        except OSError:
            pass
        raise
    return fh


def _launch_lock_root():
    """Parent folder holding `.{state_dir.name}.launch.lock` and `.{state_dir.name}.launch-reservations`
    beside `state_dir()` (so `state_dir()` itself holds no extra top-level files)."""
    sd = state_dir()
    parent = sd.parent
    tag = sd.name or "agy"
    if not os.path.islink(str(parent)) and not parent.exists():
        try:
            os.makedirs(os.fsencode(str(parent)), exist_ok=True)
        except OSError:
            pass
    if (not os.path.islink(str(parent)) and parent.is_dir()
            and os.access(str(parent), os.W_OK | os.X_OK)):
        return parent, f".{tag}"
    return sd, ""


def open_launch_lock():
    """Acquire an exclusive flock beside `state_dir()` to serialize cross-vendor
    worker-name ownership checks and launch reservations."""
    root, prefix = _launch_lock_root()
    root_b = os.fsencode(str(root))
    if os.path.islink(root_b):
        raise OSError(f"{root} is a symlink: refusing launch lock")
    os.makedirs(root_b, exist_ok=True)
    if os.path.islink(root_b) or not os.path.isdir(root_b):
        raise OSError(f"{root} is not a real directory")
    lock_name = f"{prefix}.launch.lock" if prefix else ".launch.lock"
    lock_b = os.path.join(root_b, os.fsencode(lock_name))
    fd = os.open(lock_b, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o644)
    fh = os.fdopen(fd, "r+b")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
    except OSError:
        try:
            fh.close()
        except OSError:
            pass
        raise
    return fh


def _reservations_dir():
    root, prefix = _launch_lock_root()
    return root / (f"{prefix}.launch-reservations" if prefix else ".launch-reservations")


def live_worker_reservations(skip_rowkey=None):
    """Worker names currently reserved by live in-flight `board.py launch` processes of rows
    other than SKIP_ROWKEY. Stale reservations from dead PIDs are ignored automatically."""
    out = set()
    rdir = _reservations_dir()
    if os.path.islink(str(rdir.parent)) or os.path.islink(str(rdir)) or not rdir.is_dir():
        return out
    try:
        entries = sorted(os.listdir(str(rdir)))
    except OSError:
        return out
    for fn in entries:
        if not fn.endswith(".json") or fn.startswith("."):
            continue
        rec = _read_regular_json(rdir / fn)
        if not rec:
            continue
        row = rec.get("row")
        wname = rec.get("name")
        pid = rec.get("pid")
        pstart = rec.get("pid_start")
        if skip_rowkey and row == skip_rowkey:
            continue
        if not (isinstance(wname, str) and MAILBOX_NAME.match(wname)):
            continue
        if isinstance(pid, int) and not isinstance(pid, bool) and proc_alive(pid, pstart):
            out.add(wname)
    return out


def reserve_worker_name(name, rowkey):
    """Write a live PID-bound launch reservation for worker NAME under row ROWKEY (caller
    should hold `open_launch_lock()`). Refuses symlinks."""
    if not (isinstance(name, str) and MAILBOX_NAME.match(name)):
        raise ValueError(f"invalid worker name for reservation: {name!r}")
    rdir = _reservations_dir()
    for folder in (rdir.parent, rdir):
        fb = os.fsencode(str(folder))
        if os.path.islink(fb):
            raise OSError(f"{folder} is a symlink: refusing launch reservation")
        os.makedirs(fb, exist_ok=True)
        if os.path.islink(fb) or not os.path.isdir(fb):
            raise OSError(f"{folder} is not a real directory")
    pid = os.getpid()
    rec = {"name": name, "row": rowkey, "pid": pid, "pid_start": proc_start_time(pid)}
    put(os.fsencode(str(rdir)), os.fsencode(f"{name}.json"),
        (json.dumps(rec, indent=1, sort_keys=True) + "\n").encode("utf-8"))


def release_worker_reservation(name, rowkey=None):
    """Remove this process's launch reservation for worker NAME under `.launch.lock` (best-effort)."""
    if not (isinstance(name, str) and MAILBOX_NAME.match(name)):
        return
    try:
        with open_launch_lock():
            rdir = _reservations_dir()
            if os.path.islink(str(rdir.parent)) or os.path.islink(str(rdir)):
                return
            path = rdir / f"{name}.json"
            rec = _read_regular_json(path)
            if rec and rec.get("pid") == os.getpid() and (rowkey is None or rec.get("row") == rowkey):
                try:
                    os.unlink(str(path))
                except OSError:
                    pass
                try:
                    os.rmdir(str(rdir))
                except OSError:
                    pass
    except OSError:
        pass


def clear_claude_pending_ups(name):
    """Remove any unconfirmed provisional `pending-ups.json` for worker NAME under mailbox lock."""
    if not (isinstance(name, str) and MAILBOX_NAME.match(name)):
        return False
    mb = mailbox_dir(name)
    if os.path.islink(str(mb.parent)) or os.path.islink(str(mb)):
        return False
    p = mb / "pending-ups.json"
    if not p.exists() and not os.path.islink(str(p)):
        return False
    try:
        with _open_mailbox_lock(name):
            try:
                os.unlink(str(p))
                return True
            except FileNotFoundError:
                return False
    except OSError:
        return False


def claude_has_mailbox_hook(rowkey, sid, current_account=None, expected_peer=None, require_settings_file=True):
    """Return `(True, worker_name, meta)` when Claude row ROWKEY's current session SID was
    launched with kit mailbox hooks (matching account, expected settings path, and optional
    expected peer folder); else `(False, rowkey, {})`."""
    if not (isinstance(rowkey, str) and MAILBOX_NAME.match(rowkey) and isinstance(sid, str) and sid):
        return False, rowkey, {}
    meta = read_claude_meta(rowkey)
    if not meta or meta.get("session_id") != sid:
        return False, rowkey, {}
    wname = meta.get("name")
    settings = meta.get("settings")
    if not (isinstance(wname, str) and MAILBOX_NAME.match(wname) and isinstance(settings, str) and settings):
        return False, rowkey, {}
    expected_settings = claude_settings_path(wname)
    if _norm_path(settings) != _norm_path(expected_settings):
        return False, rowkey, {}
    if current_account is not None:
        meta_acct = meta.get("account")
        if not isinstance(meta_acct, str) or not meta_acct or _norm_path(meta_acct) != _norm_path(current_account):
            return False, rowkey, {}
    if expected_peer is not None:
        meta_peer = meta.get("peer")
        if not isinstance(meta_peer, str) or not meta_peer or _norm_path(meta_peer) != _norm_path(expected_peer):
            return False, rowkey, {}
    if require_settings_file:
        try:
            st = os.lstat(os.fsencode(settings))
        except OSError:
            return False, rowkey, {}
        if not stat.S_ISREG(st.st_mode):
            return False, rowkey, {}
    return True, wname, meta


def restore_claude_dropped_wake(name, sid, since_epoch):
    """Restore any orchestrator or peer mailbox messages consumed on `UserPromptSubmit` during a
    Claude wake whose prompt was dropped by another hook (e.g., Keep Warm) so no queued message
    is falsely marked delivered when no turn ran. Runs under the shared mailbox lock and returns
    the list of restored message/ack ids."""
    if not isinstance(name, str) or not MAILBOX_NAME.match(name):
        return []
    mb = mailbox_dir(name)
    acks_d = mb / "acks"
    orch_d = mb / "orch"
    read_d = mb / "read"
    seen_peer_d = mb / "seen-peer"
    if any(os.path.islink(str(d)) for d in (mb.parent, mb, acks_d, orch_d, read_d, seen_peer_d)):
        return []
    if not acks_d.is_dir():
        return []
    restored = []
    try:
        with _open_mailbox_lock(name):
            seen_data = _read_regular_json(mb / "seen.json", max_bytes=MAX_MAILBOX_JSON_BYTES)
            seen_orch = {x for x in (seen_data.get("orch") or []) if isinstance(x, str)}
            seen_peer = {x for x in (seen_data.get("peer") or []) if isinstance(x, str)}
            seen_changed = False
            try:
                ack_files = sorted(os.listdir(str(acks_d)))
            except OSError:
                ack_files = []
            for fn in ack_files:
                if not fn.endswith(".json") or fn.startswith("."):
                    continue
                ack_p = acks_d / fn
                rec = _read_regular_json(ack_p)
                if not rec:
                    continue
                if rec.get("vendor") != "claude" or rec.get("event") != "UserPromptSubmit":
                    continue
                if sid and rec.get("session_id") and rec.get("session_id") != sid:
                    continue
                ep = number(rec.get("injected_epoch"))
                if ep is None or ep < float(since_epoch) - 0.5:
                    continue
                aid = rec.get("id")
                if not isinstance(aid, str) or not _safe_send_id(aid):
                    continue
                chan = rec.get("channel")
                if chan == "orchestrator":
                    src = read_d / f"{aid}.json"
                    dst = orch_d / f"{aid}.json"
                    try:
                        os.makedirs(str(orch_d), exist_ok=True)
                        if not os.path.islink(str(src)) and src.is_file() and not dst.exists():
                            os.replace(str(src), str(dst))
                    except OSError:
                        continue
                    if aid in seen_orch:
                        seen_orch.discard(aid)
                        seen_changed = True
                    try:
                        os.unlink(str(ack_p))
                    except OSError:
                        pass
                    restored.append(aid)
                elif chan == "peer":
                    pfn = rec.get("file")
                    if not isinstance(pfn, str) or not PEER_FILE_RE.match(pfn):
                        continue
                    if pfn in seen_peer:
                        seen_peer.discard(pfn)
                        seen_changed = True
                    try:
                        os.unlink(str(seen_peer_d / pfn))
                    except OSError:
                        pass
                    try:
                        os.unlink(str(ack_p))
                    except OSError:
                        pass
                    restored.append(aid)
            if seen_changed:
                put(os.fsencode(str(mb)), b"seen.json",
                    (json.dumps({"orch": sorted(seen_orch), "peer": sorted(seen_peer)},
                                indent=1, sort_keys=True) + "\n").encode("utf-8"))
    except OSError:
        return restored
    return restored


def forget_claude_hooks(name):
    """Remove `<state_dir>/claude-hooks/<name>.json` without following symlinks."""
    if not isinstance(name, str) or not MAILBOX_NAME.match(name):
        return []
    root = claude_hooks_root()
    if os.path.islink(str(root.parent)) or os.path.islink(str(root)):
        return []
    target = root / f"{name}.json"
    try:
        os.unlink(str(target))
    except FileNotFoundError:
        pass
    except OSError:
        return [target]
    return []


def forget_claude_meta(rowkey):
    """Remove `<state_dir>/claude-hooks/<rowkey>.meta.json` without following symlinks."""
    if not isinstance(rowkey, str) or not MAILBOX_NAME.match(rowkey):
        return []
    root = claude_hooks_root()
    if os.path.islink(str(root.parent)) or os.path.islink(str(root)):
        return []
    target = root / f"{rowkey}.meta.json"
    try:
        os.unlink(str(target))
    except FileNotFoundError:
        pass
    except OSError:
        return [target]
    return []


def inbox_seen_path():
    """Byte-offset cursor file for level-triggered inbox watching (`wait-notice` / `inbox --ack`)."""
    return state_dir() / "inbox-seen.json"


def _norm_path(path):
    if not isinstance(path, (str, pathlib.Path)) or not path:
        return ""
    try:
        p = _fs_path(path)
        if "\x00" in p:
            return ""
        return os.path.realpath(os.path.abspath(p))
    except (OSError, ValueError):
        return ""


def number(value):
    """VALUE when it is a finite int or float (not a bool), else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return value if math.isfinite(value) else None
    except OverflowError:
        return None


def read_json(path):
    """A JSON object from PATH, or {} (missing, unreadable, or not an object)."""
    try:
        data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}


def write_json(path, data):
    """Write DATA to PATH by a temporary file of this process and a rename; the temporary file
    is removed when that fails."""
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=1, sort_keys=True) + "\n"
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(str(tmp), str(path))
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def _open_inbox_seen_lock():
    """Acquire an exclusive flock at `<state_dir>/.inbox-seen.lock` (no symlink follow).
    Raises OSError if the lock file cannot be opened or locked."""
    path = inbox_seen_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_b = os.fsencode(str(path.parent / ".inbox-seen.lock"))
    fd = os.open(lock_b, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o644)
    fh = os.fdopen(fd, "r+b")
    try:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
    except OSError:
        try:
            fh.close()
        except OSError:
            pass
        raise
    return fh


def read_inbox_state(board_path):
    """Consistent snapshot `(seen_or_none, inodes)` for BOARD_PATH from a single `inbox-seen.json`
    read. `seen_or_none` is None when BOARD_PATH has never been initialized."""
    data = read_json(inbox_seen_path())
    bkey = _norm_path(board_path)
    held = data.get(bkey)
    seen = None
    if isinstance(held, dict):
        seen = {}
        for k, v in held.items():
            if isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and v >= 0:
                seen[k] = v
    held_ino = data.get(bkey + ":inodes")
    inodes = {}
    if isinstance(held_ino, dict):
        for k, v in held_ino.items():
            if isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and v >= 0:
                inodes[k] = v
    return seen, inodes


def read_inbox_seen(board_path):
    """Saved `{norm_inbox_path: byte_offset}` dict for BOARD_PATH, or None if not initialized yet."""
    return read_inbox_state(board_path)[0]


def read_inbox_inodes(board_path):
    """Saved `{norm_inbox_path: st_ino}` dict for BOARD_PATH, or `{}` when absent."""
    return read_inbox_state(board_path)[1]


def write_inbox_seen(board_path, offsets, inodes=None, if_absent=False):
    """Atomically store `{norm_inbox_path: byte_offset}` (and optional inodes) for BOARD_PATH
    under `.inbox-seen.lock`. Raises OSError if locking or writing fails. When IF_ABSENT is True,
    does nothing and returns False if BOARD_PATH already has an entry."""
    path = inbox_seen_path()
    clean = {}
    for k, v in offsets.items():
        if isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and v >= 0:
            clean[_norm_path(k)] = v
    clean_ino = None
    if isinstance(inodes, dict):
        clean_ino = {}
        for k, v in inodes.items():
            if isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and v >= 0:
                clean_ino[_norm_path(k)] = v
    bkey = _norm_path(board_path)
    with _open_inbox_seen_lock():
        data = read_json(path)
        if if_absent and isinstance(data.get(bkey), dict):
            return False
        data[bkey] = clean
        if clean_ino is not None:
            data[bkey + ":inodes"] = clean_ino
        write_json(path, data)
    return True


def update_inbox_seen(board_path, cursors):
    """Reconcile read inbox CURSORS (`{path: (snap_off, snap_ino, start, end, ino)}` or legacy
    `(start, end, ino)`) against the latest locked `inbox-seen.json` under `.inbox-seen.lock`.
    Never restores a cursor concurrently dropped by migration/cleanup, never advances past unread
    bytes when `start > 0` no longer matches the locked state, preserves genuine same-inode
    truncations when the locked state matches the snapshot, and never rewinds a concurrently
    advanced offset on the same inode. Raises OSError if locking or writing fails."""
    path = inbox_seen_path()
    clean = {}
    for k, val in (cursors or {}).items():
        if not isinstance(k, str) or not isinstance(val, (tuple, list)):
            continue
        if len(val) == 5:
            snap_off, snap_ino, start, end, ino = val
            if snap_off is not None and (not isinstance(snap_off, int) or isinstance(snap_off, bool) or snap_off < 0):
                continue
            if snap_ino is not None and (not isinstance(snap_ino, int) or isinstance(snap_ino, bool) or snap_ino < 0):
                continue
        elif len(val) == 3:
            snap_off, snap_ino = None, None
            start, end, ino = val
        else:
            continue
        if not all(isinstance(x, int) and not isinstance(x, bool) and x >= 0 for x in (start, end, ino)):
            continue
        if end < start:
            continue
        clean[_norm_path(k)] = (snap_off, snap_ino, start, end, ino)
    bkey = _norm_path(board_path)
    ikey = bkey + ":inodes"
    with _open_inbox_seen_lock():
        data = read_json(path)
        held = data.get(bkey)
        if not isinstance(held, dict):
            held = {}
        inodes = data.get(ikey)
        if not isinstance(inodes, dict):
            inodes = {}
        for k, (snap_off, snap_ino, start, end, ino) in clean.items():
            raw_off = held.get(k)
            prev_off = raw_off if (isinstance(raw_off, int) and not isinstance(raw_off, bool) and raw_off >= 0) else None
            raw_ino = inodes.get(k)
            prev_ino = raw_ino if (isinstance(raw_ino, int) and not isinstance(raw_ino, bool) and raw_ino >= 0) else None
            if start > 0:
                # We skipped [0, start) relying on an existing cursor; only commit if the latest
                # locked state still covers [0, start) for the same file (or unmigrated legacy entry).
                if prev_off is None or prev_off < start:
                    continue
                if prev_ino is not None and prev_ino != ino:
                    continue
                held[k] = max(prev_off, end)
                inodes[k] = ino
            else:
                # We read [0, end) of inode `ino`.
                if prev_off is None and not os.path.lexists(_fs_path(k)):
                    continue  # file was deleted/retired before we acquired the lock
                if prev_ino is not None and prev_ino == ino and prev_off is not None:
                    # If the locked offset still matches our snapshot, we observed a genuine
                    # same-inode truncation (or start from 0), so write `end` rather than keeping
                    # the stale larger offset. Otherwise another writer updated it concurrently.
                    if snap_off is not None and prev_off == snap_off:
                        held[k] = end
                    else:
                        held[k] = max(prev_off, end)
                    inodes[k] = ino
                elif prev_ino is not None and prev_ino != ino:
                    try:
                        live_ino = os.stat(_fs_path(k)).st_ino
                    except OSError:
                        live_ino = None
                    if live_ino == prev_ino:
                        continue  # locked state already tracks the newer file on disk
                    held[k] = end
                    inodes[k] = ino
                else:
                    if prev_off is not None and snap_off is not None and prev_off != snap_off:
                        held[k] = max(prev_off, end)
                    else:
                        held[k] = end
                    inodes[k] = ino
        data[bkey] = held
        data[ikey] = inodes
        write_json(path, data)


def migrate_inbox_inodes(board_path, existing_inodes=None, missing_paths=()):
    """Atomically migrate legacy offset-only `inbox-seen.json` entries under `.inbox-seen.lock`.
    When EXISTING_INODES is None and MISSING_PATHS is empty, inspects all entries lacking an inode
    via `os.stat()` while holding the lock (serializing competing migrators): records current
    inodes for surviving files and drops entries for files confirmed missing (`FileNotFoundError`).
    When explicit EXISTING_INODES or MISSING_PATHS are supplied, merges them against the latest
    locked state without overwriting concurrently established cursors. Raises OSError if locking
    or writing fails."""
    path = inbox_seen_path()
    if not path.exists():
        return
    scan_under_lock = (existing_inodes is None and not missing_paths)
    clean_ino = {}
    missing = set()
    if not scan_under_lock:
        for k, v in (existing_inodes or {}).items():
            if isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and v >= 0:
                clean_ino[_norm_path(k)] = v
        missing = {_norm_path(p) for p in (missing_paths or ()) if p}
        if not clean_ino and not missing:
            return
    bkey = _norm_path(board_path)
    ikey = bkey + ":inodes"
    with _open_inbox_seen_lock():
        if not path.exists():
            return
        data = read_json(path)
        held = data.get(bkey)
        if not isinstance(held, dict):
            return
        inodes = data.get(ikey)
        if not isinstance(inodes, dict):
            inodes = {}
        changed = False
        if scan_under_lock:
            for k in list(held):
                if k in inodes:
                    continue
                try:
                    inodes[k] = os.stat(_fs_path(k)).st_ino
                    changed = True
                except FileNotFoundError:
                    del held[k]
                    changed = True
                except OSError:
                    continue
        else:
            for k, v in clean_ino.items():
                if k in held and k not in inodes:
                    inodes[k] = v
                    changed = True
            for k in missing:
                # Confirmed missing before lock: drop legacy offset-only cursor even if a replacement
                # file appeared before the lock, unless a concurrent ack already established an inode.
                if k in held and k not in inodes:
                    del held[k]
                    changed = True
        if changed:
            data[bkey] = held
            data[ikey] = inodes
            write_json(path, data)


def forget_inbox_seen(board_path, paths):
    """Remove retired/finished inbox PATHS whose files are gone from inbox-seen.json so a reused
    row starts fresh, while keeping cursors for surviving files (such as state/inbox/<row>.md) and
    for any replacement file already acknowledged under a new inode before the lock was acquired.
    Raises OSError if locking or writing fails."""
    path = inbox_seen_path()
    if not path.exists():
        return
    targets = {_norm_path(p) for p in paths if p and not os.path.lexists(_fs_path(p))}
    if not targets:
        return
    bkey = _norm_path(board_path)
    ikey = bkey + ":inodes"
    with _open_inbox_seen_lock():
        if not path.exists():
            return
        data = read_json(path)
        held = data.get(bkey)
        inodes = data.get(ikey)
        changed = False
        for t in targets:
            # Re-verify under lock: if a replacement file appeared and was already acknowledged
            # (its live inode matches the locked inode entry), preserve the new acknowledgement.
            if os.path.lexists(_fs_path(t)):
                try:
                    live_ino = os.stat(_fs_path(t)).st_ino
                except OSError:
                    live_ino = None
                cur_ino = inodes.get(t) if isinstance(inodes, dict) else None
                if live_ino is not None and isinstance(cur_ino, int) and not isinstance(cur_ino, bool) and cur_ino == live_ino:
                    continue
            if isinstance(held, dict) and t in held:
                del held[t]
                changed = True
            if isinstance(inodes, dict) and t in inodes:
                del inodes[t]
                changed = True
        if changed:
            write_json(path, data)


def proc_root():
    return os.environ.get("BOARD_PROC") or "/proc"


def proc_cmdline(pid):
    """List of argv strings from /proc/<pid>/cmdline (respecting $BOARD_PROC), or None."""
    if isinstance(pid, bool):
        return None
    try:
        pid = int(pid)
        if pid <= 0:
            return None
        raw = pathlib.Path(proc_root(), str(pid), "cmdline").read_bytes()
    except (OSError, ValueError):
        return None
    if not raw:
        return []
    parts = [p.decode("utf-8", "replace") for p in raw.split(b"\x00")]
    while parts and parts[-1] == "":
        parts.pop()
    return parts


def proc_stat(pid):
    """(ppid, starttime) from /proc/<pid>/stat (respecting $BOARD_PROC), or None when unread."""
    if isinstance(pid, bool):
        return None
    try:
        pid = int(pid)
        if pid <= 0:
            return None
        raw = pathlib.Path(proc_root(), str(pid), "stat").read_text(encoding="utf-8", errors="replace")
    except (OSError, ValueError):
        return None
    end = raw.rfind(")")
    if end < 0:
        return None
    fields = raw[end + 1:].split()
    if len(fields) < 20 or fields[0] in ("Z", "X", "x"):
        return None
    try:
        ppid = int(fields[1])
    except ValueError:
        return None
    start = fields[19]
    return (ppid, start) if start.isdigit() else None


def proc_start_time(pid):
    """Kernel process start time (ticks since boot) for PID, or None."""
    st = proc_stat(pid)
    return st[1] if st else None


def proc_alive(pid, expected_start=None):
    """Is PID still running (and, when EXPECTED_START is given, the same process incarnation)?"""
    if isinstance(pid, bool):
        return False
    start = proc_start_time(pid)
    if start is None:
        return False
    return expected_start is None or str(start) == str(expected_start)


def proc_ancestors(pid=None):
    """Ordered list of (pid, starttime) from PID (default os.getpid()) up to (excluding) PID 1."""
    cur = os.getpid() if pid is None else int(pid)
    chain, seen = [], set()
    for _ in range(64):
        if cur <= 1 or cur in seen:
            break
        st = proc_stat(cur)
        if st is None:
            break
        ppid, start = st
        seen.add(cur)
        chain.append((cur, start))
        cur = ppid
    return chain


def stamp_header(sender, recipient, written, delivered=None):
    """One programmatic first line for every message the kit carries: who sent it, to whom, when
    it was written and (when delivered later, or given) when it was delivered."""
    parts = [f"from {sender} -> {recipient}", f"written {written}"]
    if delivered:
        parts.append(f"delivered {delivered}")
    return "[" + " | ".join(parts) + "]"


def stamp_message(sender, recipient, text, written, delivered=None):
    """TEXT with stamp_header() as its first line."""
    return stamp_header(sender, recipient, written, delivered) + "\n" + text


def format_duration(seconds):
    """Whole seconds as a short plain duration ('0s', '45s', '12m', '1h 05m')."""
    s = max(0, int(round(seconds)))
    if s < 60:
        return f"{s}s"
    m, rem = divmod(s, 60)
    if m < 60:
        return f"{m}m" if rem == 0 else f"{m}m {rem:02d}s"
    h, m = divmod(m, 60)
    return f"{h}h" if m == 0 else f"{h}h {m:02d}m"


def new_send_id(worker):
    """A unique filename-safe send record id for WORKER."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", str(worker))[:32] or "worker"
    return f"{stamp}-{os.getpid()}-{safe}-{os.urandom(2).hex()}"


def _safe_send_id(send_id):
    return (isinstance(send_id, str) and bool(send_id)
            and "\x00" not in send_id
            and "/" not in send_id and os.sep not in send_id
            and send_id not in (".", "..") and "\\" not in send_id)


def send_record_path(send_id):
    if not _safe_send_id(send_id):
        raise ValueError(f"unsafe send id: {send_id!r}")
    return sends_dir() / f"{send_id}.json"


def write_send(rec):
    """Atomically write send record REC into sends_dir()."""
    write_json(send_record_path(rec["id"]), rec)


def _apply_mailbox_ack(item):
    """If ITEM has a mailbox receipt under `acks/`, promote it in-memory to `delivered` and
    return True; otherwise return False."""
    ack_key = item.get("ack_id") or item.get("id")
    worker = item.get("worker") or item.get("recipient")
    if not (isinstance(worker, str) and isinstance(ack_key, str)):
        return False
    ack = read_mailbox_ack(worker, ack_key)
    if ack is None:
        return False
    item["status"] = "delivered"
    item["finished_at"] = ack.get("injected_at") or item.get("finished_at")
    ack_ep = number(ack.get("injected_epoch"))
    if ack_ep is not None:
        item["finished_epoch"] = ack_ep
        w_ep = number(item.get("written_epoch"))
        if w_ep is not None:
            delta = ack_ep - w_ep
            if math.isfinite(delta):
                item["waited_seconds"] = max(0, int(round(delta)))
    if ack.get("event"):
        item["ack_event"] = ack["event"]
    if not item.get("delivery_mode"):
        item["delivery_mode"] = "mailbox_hook"
    item["acked_from_queued"] = True
    return True


def _is_mailbox_record(item):
    return (item.get("status") == "queued"
            or str(item.get("delivery_mode") or "").startswith("mailbox")
            or bool(item.get("ack_id")))


def read_sends(board_path=None):
    """Every readable send/notice record in sends_dir(), filtered to BOARD_PATH (matching either
    rec['board'] or rec['address'] beside the board) when given, sorted chronologically.
    Requires rec['id'] == filename stem (preventing path traversal). Reconciles mailbox receipts
    (`acks/`) for queued, pending, unsure and failed mailbox records; a dead `pending` sender
    whose file still sits in `orch/` is reported as `queued (sender_exited)` rather than
    `failed (process_died)`."""
    sends_fd = _open_dir_chain_nofollow(state_dir(), "sends")
    if sends_fd is None:
        return []
    want_board = _norm_path(board_path) if board_path else ""
    want_addr = _norm_path(pathlib.Path(board_path).parent / "ADDRESS") if board_path else ""
    out = []
    try:
        try:
            names = sorted(os.listdir(sends_fd))
        except OSError:
            return []
        for fn in names:
            if not fn.endswith(".json"):
                continue
            stem = fn[:-len(".json")]
            if not _safe_send_id(stem):
                continue
            try:
                rec = _read_regular_json(fn, max_bytes=MAX_MAILBOX_JSON_BYTES, dir_fd=sends_fd)
                if not rec or rec.get("id") != stem:
                    continue
                if board_path:
                    rb = _norm_path(rec.get("board"))
                    ra = _norm_path(rec.get("address"))
                    if rb != want_board and ra != want_addr:
                        continue
                item = dict(rec)
                st = item.get("status")
                if st == "pending":
                    pid = item.get("pid")
                    alive = isinstance(pid, int) and not isinstance(pid, bool) and proc_alive(pid, item.get("pid_start"))
                    if not alive:
                        fresh = _read_regular_json(fn, max_bytes=MAX_MAILBOX_JSON_BYTES, dir_fd=sends_fd)
                        if fresh and fresh.get("id") == stem and fresh.get("status") != "pending":
                            item = dict(fresh)
                            st = item.get("status")
                        elif _apply_mailbox_ack(item):
                            st = "delivered"
                        else:
                            worker = item.get("worker") or item.get("recipient")
                            if isinstance(worker, str) and mailbox_message_pending(worker, stem):
                                item["status"] = "queued"
                                item["reason_kind"] = "sender_exited"
                                item["reason"] = "sender process exited while message remains queued in mailbox (unread)"
                                item["delivery_mode"] = item.get("delivery_mode") or "mailbox_hook"
                                st = "queued"
                            else:
                                item["status"] = "failed"
                                item["reason_kind"] = "process_died"
                                item["reason"] = "sender process exited without recording an outcome"
                                item["dead_pending"] = True
                                st = "failed"
                if st in ("queued", "unsure", "failed") and _is_mailbox_record(item):
                    _apply_mailbox_ack(item)
                out.append(item)
            except (OSError, ValueError, TypeError, OverflowError):
                continue
    finally:
        try:
            os.close(sends_fd)
        except OSError:
            pass
    out.sort(key=lambda r: (number(r.get("written_epoch")) or 0.0, r.get("id", "")))
    return out


def ack_sends(board_path, target=None, all_items=False):
    """Acknowledge unacknowledged notices and failed/unsure (including dead-pending) records for
    BOARD_PATH matching TARGET (record id, row, worker, sender or recipient) or all when
    ALL_ITEMS is True. Any record with an unread orchestrator message still in `orch/` (whether
    `queued`, `unsure`, `failed`, or dead `pending`) requires TARGET to match its exact record
    id AND requires confirmed removal from `orch/` under the mailbox lock before being marked
    acknowledged (if removal fails, the record is retained unacknowledged). Returns the list of
    acknowledged record ids."""
    if not all_items and not (isinstance(target, str) and target):
        return []
    acked = []
    for rec in read_sends(board_path):
        if rec.get("acknowledged"):
            continue
        st = rec.get("status")
        rid = rec["id"]
        worker_hint = rec.get("worker") or rec.get("recipient")
        has_live_orch = (rec.get("kind") == "send" and isinstance(worker_hint, str)
                         and mailbox_message_pending(worker_hint, rid))
        if st == "queued" or has_live_orch:
            if all_items or target != rid:
                continue
        elif st not in ("failed", "unsure", "notice"):
            continue
        else:
            if not all_items:
                keys = {rid, rec.get("row"), rec.get("worker"), rec.get("sender"), rec.get("recipient")} - {None, ""}
                if target not in keys:
                    continue
        path = send_record_path(rid)
        if os.path.islink(str(path)):
            continue
        saved = read_json(path)
        if not saved or saved.get("id") != rid:
            continue
        ack_key = saved.get("ack_id") or saved.get("id")
        worker = saved.get("worker") or saved.get("recipient")
        if saved.get("status") == "pending":
            pid = saved.get("pid")
            if isinstance(pid, int) and not isinstance(pid, bool) and proc_alive(pid, saved.get("pid_start")):
                continue
            again = read_json(path)
            if not again or again.get("id") != rid or again.get("status") != "pending":
                continue
            saved = again
            if isinstance(worker, str) and isinstance(ack_key, str) and read_mailbox_ack(worker, ack_key) is not None:
                continue  # delivered via hook ack
            if isinstance(worker, str) and mailbox_message_pending(worker, rid):
                if all_items or target != rid:
                    continue
                if not remove_mailbox_message(worker, rid):
                    # Either just acked or removal failed (lock/FS error): never hide a live message!
                    continue
                saved["withdrawn"] = True
                saved["status"] = "queued"
                saved["reason_kind"] = "sender_exited"
                saved["reason"] = "sender process exited while message remained queued in mailbox (unread)"
            else:
                saved["status"] = "failed"
                saved["reason_kind"] = "process_died"
                saved["reason"] = "sender process exited without recording an outcome"
        elif saved.get("status") in ("queued", "failed", "unsure"):
            if (_is_mailbox_record(saved) and isinstance(worker, str) and isinstance(ack_key, str)
                    and read_mailbox_ack(worker, ack_key) is not None):
                continue  # already delivered via hook ack
            if saved.get("kind") == "send" and isinstance(worker, str) and mailbox_message_pending(worker, rid):
                if all_items or target != rid:
                    continue  # still deliverable in orch/: require exact-id withdrawal
                if not remove_mailbox_message(worker, rid):
                    # Confirmed withdrawal failed (lock/FS error or just acked): retain record!
                    continue
                saved["withdrawn"] = True
        elif saved.get("status") != "notice":
            continue
        saved["acknowledged"] = True
        write_send(saved)
        acked.append(rid)
    return acked


def forget_sends(rowkey, name=None, match_row_as_worker=True):
    """Remove send records belonging to row ROWKEY (or worker NAME) when a row is retired/done.
    When MATCH_ROW_AS_WORKER is False (e.g., another row owns a worker named ROWKEY), ROWKEY is
    matched only against `rec["row"]`, never `rec["worker"]`. NAME is matched only against
    `rec["worker"]`. Returns paths that could not be removed."""
    folder = sends_dir()
    if os.path.islink(str(folder)) or not os.path.isdir(str(folder)):
        return []
    worker_targets = {n for n in (name, rowkey if match_row_as_worker else None) if n}
    kept = []
    try:
        names = sorted(os.listdir(str(folder)))
    except OSError:
        return []
    for fn in names:
        if not fn.endswith(".json"):
            continue
        full = pathlib.Path(folder) / fn
        if os.path.islink(str(full)):
            continue
        rec = read_json(full)
        if not rec:
            continue
        row_match = bool(rowkey and rec.get("row") == rowkey)
        if row_match and not match_row_as_worker and rec.get("worker") == rowkey and rec.get("kind") in ("report", "report_nudge"):
            row_match = False  # report notices set row=worker; worker belongs to another row
        if row_match or (rec.get("worker") in worker_targets):
            try:
                full.unlink()
            except FileNotFoundError:
                pass
            except OSError:
                kept.append(full)
    return kept


def ready_path(name, token):
    """The marker the pane's shell makes when it has run the kit's line before a worker starts.
    TOKEN names the attempt (the starting process and the time), so a line of an earlier attempt
    that a shell runs late makes another file, never this start's marker."""
    return state_dir() / f"{name}.{token}.ready"


def ready_left(name):
    """Every marker file left for NAME: of any attempt, and of the kit before a marker named its
    attempt."""
    try:
        return sorted(p for p in state_dir().iterdir()
                      if p.name.startswith(f"{name}.") and p.name.endswith(".ready"))
    except OSError:
        return []


def forget_ready(name):
    """Remove every marker file left for NAME, a dangling symlink too (os.unlink never follows
    one). Returns the paths that could not be removed."""
    kept = []
    for path in ready_left(name):
        try:
            os.unlink(str(path))
        except FileNotFoundError:
            pass
        except OSError:
            kept.append(path)
    return kept


def record_problem(rec):
    """Which field of the launch record REC holds a value of the wrong type, as "its `field` is
    no <kind>", or None. A field that is absent, or null, is not a problem here."""
    for field, kind, said in RECORD:
        value = rec.get(field)
        if value is not None and not isinstance(value, kind):
            return f"its `{field}` is no {said}"
    args = rec.get("args")
    if isinstance(args, list) and not all(isinstance(a, str) for a in args):
        return "its `args` is no list of words"
    if rec.get("started_at") is not None and number(rec.get("started_at")) is None:
        return "its `started_at` is no number"
    return None


def locale_refusal(*paths, vendor="agy"):
    """Why a launch or wake must stop under this locale, or None: with a file system encoding
    that is not UTF-8 (the C locale on Python 3.6), a path that is not ASCII cannot be handed
    whole to the worker CLI, to git and to Herdr. PATHS are the ones a start hands on."""
    if sys.getfilesystemencoding().lower().replace("-", "") == "utf8":
        return None
    for path in paths:
        try:
            str(path).encode("ascii")
        except UnicodeError:
            return (f"a path that is not ASCII cannot be handed to {vendor} and Herdr under this locale "
                    f"({sys.getfilesystemencoding()}): run board.py under a UTF-8 locale (LANG=C.UTF-8 or en_US.UTF-8)")
    return None


def git_common_dir(wt):
    """The real path of WT's git common folder (the main checkout's .git), or None."""
    wt_fs = _fs_path(wt)
    res = subprocess.run(["git", "-C", wt_fs, "rev-parse", "--git-common-dir"], stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, encoding="utf-8", errors="replace")
    if res.returncode or not res.stdout.strip():
        return None
    return os.path.realpath(os.path.join(wt_fs, _fs_path(res.stdout.strip())))


def rename_prompt(name):
    """The slash command sent before the brief so the session's title is NAME."""
    return f"/rename {name}"


def put(folder, name, data, mode=0o644):
    """Write the bytes DATA as NAME in FOLDER (bytes paths) under a temporary name of this
    process, then move it into place: what is there (a symlink, a read-only file) is replaced,
    never followed or written through. The temporary file does not outlive a failure."""
    tmp, path = os.path.join(folder, b"." + name + b"." + str(os.getpid()).encode() + b".tmp"), os.path.join(folder, name)
    try:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)  # never through a link
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def stage_worker(wt, brief_file, name, kit, inbox, address, stage_dir, worker_doc,
                 report_script="agy-report", vendor="agy", extra_conf=None):
    """Put in WT/STAGE_DIR (made if missing; its .gitignore keeps it out of git) what worker NAME
    reads and runs there, so it needs nothing outside its own folder to start and to report:
    BRIEF.md (a copy of BRIEF_FILE, which must be UTF-8; left as it is when BRIEF_FILE is None),
    `report` (KIT's bin/<report_script>, mode 755), report.json (NAME, its inbox file INBOX, the
    orchestrator's ADDRESS file, KIT itself, state_dir(), and vendor), RULES.md (KIT's) and
    WORKER.md (KIT's WORKER_DOC with {kit} and {name} filled in). Each by put(), as bytes, so a
    path that is not ASCII is written as its own bytes under any locale. Returns the folder.
    OSError or UnicodeError when a file cannot be staged; a STAGE_DIR that is a symlink is refused."""
    kit_b = os.fsencode(str(kit))
    folder = os.path.join(os.fsencode(str(wt)), os.fsencode(stage_dir))
    if os.path.islink(folder):
        raise OSError(f"{os.fsdecode(folder)} is a symlink: the kit writes only into a folder of the worktree")
    os.makedirs(folder, exist_ok=True)

    def read(*parts):
        with open(os.path.join(*parts), "rb") as f:
            return f.read()

    put(folder, b".gitignore", b"*\n")
    if brief_file is not None:
        brief = read(os.fsencode(str(brief_file)))
        brief.decode("utf-8")  # a brief that is not UTF-8 is not staged
        put(folder, b"BRIEF.md", brief)
    put(folder, b"report", read(kit_b, b"bin", os.fsencode(report_script)), 0o755)
    conf = {"name": name, "inbox": os.path.abspath(str(inbox)), "address": os.path.abspath(str(address)),
            "kit": os.path.abspath(os.fsdecode(kit_b)), "state": str(state_dir())}
    if vendor and vendor != "agy":
        conf["vendor"] = vendor
    if extra_conf:
        conf.update(extra_conf)
    put(folder, b"report.json", (json.dumps(conf, indent=1, sort_keys=True, ensure_ascii=False) + "\n")
        .encode("utf-8", "surrogateescape"))
    put(folder, b"RULES.md", read(kit_b, b"RULES.md"))
    put(folder, b"WORKER.md",
        read(kit_b, os.fsencode(worker_doc)).replace(b"{kit}", kit_b).replace(b"{name}", name.encode("utf-8")))
    return pathlib.Path(os.fsdecode(folder))


def first_prompt_for(name, stage_dir):
    """The one message that starts a Herdr-pane worker: the staged files to read, by paths in its
    folder, and the one line to report with the staged script."""
    return (f"You are {name}, a worker started by the orchestrator. In this folder, read "
            f"`{stage_dir}/WORKER.md` first, then `{stage_dir}/RULES.md`, then your brief `{stage_dir}/BRIEF.md`, in "
            "full, and follow the brief as your starting prompt. When you have read them, report one "
            f"line: `python3 {stage_dir}/report UPDATE \"{name} has read its brief\"`.")


def wake_prompt_for(stage_dir):
    """The default wake prompt for a Herdr-pane worker whose staged files sit in STAGE_DIR."""
    return ("You were stopped and are woken now. Read your inbox file, your handoff if you "
            f"wrote one and any unread message in `{stage_dir}/messages/`, then go on with your brief "
            f"({stage_dir}/WORKER.md says how you report); "
            f"report one line: `python3 {stage_dir}/report UPDATE \"<your state and next step>\"`.")


def find(name, herdr_fn=None):
    """What Herdr says of the agent NAME (`herdr agent get`), as (entry, why):
    (its entry, None) when it runs; ({}, None) only when Herdr answers `agent_not_found`: it
    exited or was never started; (None, why) for every other answer (a timeout, no binary,
    another error, another shape): nothing is known, and no caller may read that as gone."""
    code, data, err = (herdr_fn or herdr)(["agent", "get", name], timeout=30)
    if error_code(data) == "agent_not_found":
        return {}, None
    why = failure(code, data, err)
    if why:
        return None, why
    res = data.get("result") if isinstance(data, dict) else None
    a = res.get("agent") if isinstance(res, dict) else None
    if not isinstance(a, dict) or not a:
        return None, "an answer in another shape"
    return a, None


def unread(why):
    """The words for a Herdr answer that says nothing (find's WHY)."""
    return f"Herdr could not be read ({why})"


def unsure(no):
    """Does prompt()'s answer NO say the text may have reached the pane (Herdr gave no answer)?"""
    return isinstance(no, str) and no.startswith(UNSURE)


def esc_unsure(no):
    """Does interrupt()'s answer NO say the Esc may have reached the pane (Herdr gave no answer)?"""
    return isinstance(no, str) and no.startswith(ESC_UNSURE)


def prompt_with(name, text, since, typing_refusal_fn, wait=None, herdr_fn=None):
    """Type TEXT into agent NAME as one prompt (Herdr's `agent prompt`; TEXT goes as given, even
    when it starts with "-"), after TYPING_REFUSAL_FN(name, since). Returns None, or why it was
    not sent; when Herdr gave no answer in time, a line that starts with UNSURE (unsure())."""
    no = typing_refusal_fn(name, since)
    if no:
        return no
    # No `--` before TEXT: Herdr 0.9.5 takes `herdr agent prompt NAME "-x test"` as text and
    # fails `herdr agent prompt NAME -- "-x test"` with "unknown option" (TESTED.md, Workers in `agy`).
    args = ["agent", "prompt", name, text]
    if wait:
        args += ["--wait", "--timeout", str(int(wait * 1000))]
    code, data, err = (herdr_fn or herdr)(args, timeout=(wait or 0) + 60)
    if code == TIMED_OUT:
        return f"{UNSURE}: `herdr agent prompt` gave {err}; read the pane before sending again"
    why = failure(code, data, err)
    if why:
        return f"{PROMPT_FAILED}: {why}"
    return None


def failure_kind(word, why=""):
    """Machine-readable reason_kind for a send record from typing_read's WORD and WHY."""
    if word == WORD_DIALOG:
        if "permission dialog" in (why or ""):
            return "permission_dialog"
        if "question or prompt dialog" in (why or ""):
            return "question_dialog"
        return "dialog"
    return {WORD_BUSY: "busy", STOPPED: "stopped", HERDR_FAILED: "herdr_failed",
            UNREADABLE: "status_unreadable", NO_ANSWER: "no_answer"}.get(word, "failed")


def prompt_when_settled_with(name, text, since, wait, step, typing_read_fn, prompt_fn):
    """Type TEXT (a string, or a zero-arg callable producing the string at delivery time) into
    agent NAME as one prompt once TYPING_READ_FN lets it: PROMPT_FN, which checks again itself,
    after TYPING_READ_FN passes. While the check answers BUSY it is asked again every STEP
    seconds, up to WAIT seconds; a "no" ends the wait at once. Returns (None, None) when TEXT
    was typed, else (word, why)."""
    deadline = time.time() + wait
    while True:
        kind, why, _, word = typing_read_fn(name, since)
        if kind is None:
            body = text() if callable(text) else text
            no = prompt_fn(name, body, since)
            if no is None:
                return None, None
            if unsure(no):
                return NO_ANSWER, no
            if no.startswith(PROMPT_FAILED):
                return HERDR_FAILED, no
            kind, why, _, word = typing_read_fn(name, since)
            if kind is None:
                kind, why, word = BUSY, no, WORD_BUSY
        left = deadline - time.time()
        if kind == "no" or left <= 0:
            return word, why
        time.sleep(max(0.0, min(step, left)))


def interrupt(name, herdr_fn=None):
    """Send the Esc key to agent NAME (Herdr's `agent send-keys NAME esc`). Cancels an open
    dialog or interrupts a running turn; never approves. Returns None, or why it was not sent;
    when Herdr gave no answer in time, a line that starts with ESC_UNSURE (esc_unsure())."""
    code, data, err = (herdr_fn or herdr)(["agent", "send-keys", name, "esc"], timeout=30)
    if code == TIMED_OUT:
        return f"{ESC_UNSURE}: `herdr agent send-keys` gave {err}; read the pane"
    why = failure(code, data, err)
    if why:
        return f"`herdr agent send-keys` failed: {why}"
    return None


def list_agents(herdr_fn=None):
    """(agents list, why) from one `herdr agent list` call."""
    try:
        agents = result(["agent", "list"], timeout=30, herdr_fn=herdr_fn).get("agents")
    except ValueError as e:
        return None, str(e)
    if not isinstance(agents, list):
        return None, "`herdr agent list` answered in another shape"
    return agents, None


def panes_for_session(agents, session):
    """The panes in AGENTS (`herdr agent list`) of `claude` agents whose `agent_session.value`
    equals SESSION: never an agy or copilot agent's pane."""
    if not session or not isinstance(agents, list):
        return []
    panes = []
    for a in agents:
        held = a.get("agent_session") if isinstance(a, dict) else None
        pane = a.get("pane_id") if isinstance(a, dict) else None
        if (isinstance(held, dict) and held.get("value") == session and a.get("agent") == "claude"
                and isinstance(pane, str)
                and PANE_ID.match(pane) and pane not in panes):
            panes.append(pane)
    return panes


def session_panes(session, herdr_fn=None):
    """(panes, why): the panes of Herdr's `claude` agents whose session (`agent_session.value` in
    `herdr agent list`) is SESSION, a Claude session id: never an agy or copilot agent's pane."""
    if not session:
        return [], None
    agents, why = list_agents(herdr_fn=herdr_fn)
    if agents is None:
        return None, why
    return panes_for_session(agents, session), None


def _argv_is_agy(argv):
    if not isinstance(argv, list) or not argv:
        return False
    for word in argv[:2]:
        base = os.path.basename(str(word)).lower()
        if base == "agy" or base.startswith("agy-") or "antigravity" in base:
            return True
    return False


def _argv_is_claude(argv):
    if not isinstance(argv, list) or not argv:
        return False
    for word in argv[:2]:
        if "claude" in os.path.basename(str(word)).lower():
            return True
    return False


def ancestor_pane(agent_kind="claude", agents=None, herdr_fn=None):
    """Find a Herdr AGENT_KIND (`claude` or `agy`) pane whose foreground process (excluding the
    pane's long-lived shell_pid and os.getpid()) is an ancestor of this process in /proc, preferring
    the agent binary ancestor (oldest non-shell ancestor, never a transient Bash subshell). Accepts
    an already-fetched AGENTS list from list_agents() to avoid calling `herdr agent list` twice.
    Returns (pane, pid, starttime, why)."""
    chain = proc_ancestors()
    if not chain:
        return None, None, None, "process ancestry could not be read from /proc"
    depth = {pid: (idx, start) for idx, (pid, start) in enumerate(chain)}
    self_pid = os.getpid()
    if agents is None:
        agents, why = list_agents(herdr_fn=herdr_fn)
        if agents is None:
            return None, None, None, why
    elif not isinstance(agents, list):
        return None, None, None, "`herdr agent list` answered in another shape"
    matcher = _argv_is_agy if agent_kind == "agy" else _argv_is_claude
    agent_panes = []
    for a in agents:
        if not isinstance(a, dict):
            continue
        pane = a.get("pane_id")
        if a.get("agent") == agent_kind and isinstance(pane, str) and PANE_ID.match(pane) and pane not in agent_panes:
            agent_panes.append(pane)
    matches = []
    for pane in agent_panes:
        try:
            info = result(["pane", "process-info", "--pane", pane], timeout=15,
                          herdr_fn=herdr_fn).get("process_info")
        except ValueError:
            continue
        if not isinstance(info, dict):
            continue
        shell_pid = info.get("shell_pid")
        procs = info.get("foreground_processes")
        if not isinstance(procs, list):
            continue
        cands = []
        for pr in procs:
            if not isinstance(pr, dict):
                continue
            pid = pr.get("pid")
            if not isinstance(pid, int) or isinstance(pid, bool):
                continue
            if pid == self_pid or pid == shell_pid or pid not in depth:
                continue
            idx, start = depth[pid]
            cands.append((1 if matcher(pr.get("argv")) else 0, idx, pid, start))
        if cands:
            cands.sort(key=lambda t: (t[0], t[1]), reverse=True)
            _, _, pid, start = cands[0]
            matches.append((pane, pid, start))
    if not matches:
        return None, None, None, None
    hint = os.environ.get("HERDR_PANE_ID")
    if len(matches) == 1:
        p, pid, st = matches[0]
        return p, pid, st, None
    for p, pid, st in matches:
        if p == hint:
            return p, pid, st, None
    panes_str = ", ".join(m[0] for m in matches)
    return None, None, None, f"{len(matches)} panes hold an ancestor process ({panes_str}) and $HERDR_PANE_ID names none"
