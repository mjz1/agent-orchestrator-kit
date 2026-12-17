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
import subprocess
import sys
import time

# Herdr's rule for an agent name; the worker's name is its Herdr name.
NAME = re.compile(r"[a-z][a-z0-9_-]{0,31}\Z")
PANE_ID = re.compile(r"[A-Za-z0-9]+:p[A-Za-z0-9]+\Z")  # a Herdr pane id, as bin/agy-report takes it
SESSION_ID = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")  # a session id, as bin/agy-report takes it
PID_STAMP = re.compile(r"([1-9]\d{0,9}):([0-9]{1,25})\Z")  # <pid>:<proc starttime>, fallback in ADDRESS
LINE_SEPS = frozenset("\r\n\x0b\x0c\x1c\x1d\x1e\x1f\x85\u2028\u2029")

TIMED_OUT = -1000  # herdr()'s exit code for a call that ran past its timeout (no process exits with it)

# What a launch record holds, by field, when it holds it: `wake`, `send` and `stop` refuse a
# record with a value of another type, naming the field (record_problem).
RECORD = (("name", str, "text"), ("worktree", str, "text"), ("pane", str, "text"), ("conversation", str, "text"),
          ("session_id", str, "text"), ("vendor", str, "text"), ("brief", str, "text"), ("args", list, "a list of words"))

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


def record_path(name):
    return state_dir() / f"{name}.json"


def status_path(name):
    return state_dir() / f"{name}.status.json"


def sends_dir():
    """Where send and undelivered-notice records live: outside the board's git working tree so
    `board.py check` stays clean while a send waits or holds an unacknowledged failure."""
    return state_dir() / "sends"


def inbox_seen_path():
    """Byte-offset cursor file for level-triggered inbox watching (`wait-notice` / `inbox --ack`)."""
    return state_dir() / "inbox-seen.json"


def _norm_path(path):
    return os.path.realpath(os.path.abspath(str(path))) if path else ""


def number(value):
    """VALUE when it is a finite int or float (not a bool), else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return value if math.isfinite(value) else None


def read_json(path):
    """A JSON object from PATH, or {} (missing, unreadable, or not an object)."""
    try:
        data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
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


def read_inbox_seen(board_path):
    """Saved `{norm_inbox_path: byte_offset}` dict for BOARD_PATH, or None if not initialized yet."""
    data = read_json(inbox_seen_path())
    key = _norm_path(board_path)
    held = data.get(key)
    if not isinstance(held, dict):
        return None
    out = {}
    for k, v in held.items():
        if isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and v >= 0:
            out[k] = v
    return out


def read_inbox_inodes(board_path):
    """Saved `{norm_inbox_path: st_ino}` dict for BOARD_PATH, or `{}` when absent."""
    data = read_json(inbox_seen_path())
    held = data.get(_norm_path(board_path) + ":inodes")
    if not isinstance(held, dict):
        return {}
    out = {}
    for k, v in held.items():
        if isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and v >= 0:
            out[k] = v
    return out


def write_inbox_seen(board_path, offsets, inodes=None):
    """Atomically store `{norm_inbox_path: byte_offset}` (and optional inodes) for BOARD_PATH."""
    path = inbox_seen_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = path.parent / ".inbox-seen.lock"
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
    with open(str(lock_path), "a+") as lf:
        try:
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        except OSError:
            pass
        data = read_json(path)
        data[bkey] = clean
        if clean_ino is not None:
            data[bkey + ":inodes"] = clean_ino
        write_json(path, data)


def forget_inbox_seen(board_path, paths):
    """Remove retired/finished inbox PATHS from inbox-seen.json so a reused row starts fresh."""
    path = inbox_seen_path()
    if not path.exists():
        return
    targets = {_norm_path(p) for p in paths if p}
    if not targets:
        return
    lock_path = path.parent / ".inbox-seen.lock"
    bkey = _norm_path(board_path)
    ikey = bkey + ":inodes"
    try:
        with open(str(lock_path), "a+") as lf:
            try:
                fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
            except OSError:
                pass
            data = read_json(path)
            changed = False
            for key in (bkey, ikey):
                held = data.get(key)
                if isinstance(held, dict):
                    for t in targets:
                        if t in held:
                            del held[t]
                            changed = True
            if changed:
                write_json(path, data)
    except OSError:
        pass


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
    if len(fields) < 20:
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
            and "/" not in send_id and os.sep not in send_id
            and send_id not in (".", "..") and "\\" not in send_id)


def send_record_path(send_id):
    if not _safe_send_id(send_id):
        raise ValueError(f"unsafe send id: {send_id!r}")
    return sends_dir() / f"{send_id}.json"


def write_send(rec):
    """Atomically write send record REC into sends_dir()."""
    write_json(send_record_path(rec["id"]), rec)


def read_sends(board_path=None):
    """Every readable send/notice record in sends_dir(), filtered to BOARD_PATH (matching either
    rec['board'] or rec['address'] beside the board) when given, sorted chronologically.
    Requires rec['id'] == filename stem (preventing path traversal). A `pending` record whose
    sender PID is no longer alive is re-read once before being marked `failed (process_died)` so
    a finishing sender that wrote `delivered` and exited is never misreported."""
    folder = sends_dir()
    if os.path.islink(str(folder)) or not os.path.isdir(str(folder)):
        return []
    want_board = _norm_path(board_path) if board_path else ""
    want_addr = _norm_path(pathlib.Path(board_path).parent / "ADDRESS") if board_path else ""
    out = []
    try:
        names = sorted(os.listdir(str(folder)))
    except OSError:
        return []
    for fn in names:
        if not fn.endswith(".json"):
            continue
        stem = fn[:-len(".json")]
        full = os.path.join(str(folder), fn)
        if os.path.islink(full):
            continue
        rec = read_json(full)
        if not rec or rec.get("id") != stem or not _safe_send_id(stem):
            continue
        if board_path:
            rb = _norm_path(rec.get("board"))
            ra = _norm_path(rec.get("address"))
            if rb != want_board and ra != want_addr:
                continue
        item = dict(rec)
        if item.get("status") == "pending":
            pid = item.get("pid")
            alive = isinstance(pid, int) and not isinstance(pid, bool) and proc_alive(pid, item.get("pid_start"))
            if not alive:
                fresh = read_json(full) if not os.path.islink(full) else {}
                if fresh and fresh.get("id") == stem and fresh.get("status") != "pending":
                    item = dict(fresh)
                else:
                    item["status"] = "failed"
                    item["reason_kind"] = "process_died"
                    item["reason"] = "sender process exited without recording an outcome"
                    item["dead_pending"] = True
        out.append(item)
    out.sort(key=lambda r: (number(r.get("written_epoch")) or 0.0, r.get("id", "")))
    return out


def ack_sends(board_path, target=None, all_items=False):
    """Acknowledge unacknowledged notices and failed/unsure (including dead-pending) records for
    BOARD_PATH matching TARGET (record id, row, worker, sender or recipient) or all when
    ALL_ITEMS is True. Returns the list of acknowledged record ids."""
    if not all_items and not (isinstance(target, str) and target):
        return []
    acked = []
    for rec in read_sends(board_path):
        if rec.get("acknowledged"):
            continue
        if rec.get("status") not in ("failed", "unsure", "notice"):
            continue
        if not all_items:
            keys = {rec.get("id"), rec.get("row"), rec.get("worker"), rec.get("sender"), rec.get("recipient")} - {None, ""}
            if target not in keys:
                continue
        rid = rec["id"]
        path = send_record_path(rid)
        if os.path.islink(str(path)):
            continue
        saved = read_json(path)
        if not saved or saved.get("id") != rid:
            continue
        if saved.get("status") == "pending":
            pid = saved.get("pid")
            if isinstance(pid, int) and not isinstance(pid, bool) and proc_alive(pid, saved.get("pid_start")):
                continue
            again = read_json(path)
            if not again or again.get("id") != rid or again.get("status") != "pending":
                continue
            saved = again
            saved["status"] = "failed"
            saved["reason_kind"] = "process_died"
            saved["reason"] = "sender process exited without recording an outcome"
        elif saved.get("status") not in ("failed", "unsure", "notice"):
            continue
        saved["acknowledged"] = True
        write_send(saved)
        acked.append(rid)
    return acked


def forget_sends(rowkey, name=None):
    """Remove send records belonging to row ROWKEY (or worker NAME) when a row is retired/done.
    Returns paths that could not be removed."""
    folder = sends_dir()
    if os.path.islink(str(folder)) or not os.path.isdir(str(folder)):
        return []
    targets = {rowkey, name} - {None, ""}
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
        if rec and ({rec.get("row"), rec.get("worker")} & targets):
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
    res = subprocess.run(["git", "-C", wt, "rev-parse", "--git-common-dir"], stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, encoding="utf-8", errors="replace")
    if res.returncode or not res.stdout.strip():
        return None
    return os.path.realpath(os.path.join(wt, res.stdout.strip()))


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
