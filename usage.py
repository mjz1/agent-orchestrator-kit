#!/usr/bin/env python3
"""Account usage writers, stale account poller, installer, and undo for board_view.py's footer.

Populates <state>/usage.json passively from the rate-limit / quota JSON that Claude Code and agy
pipe to their statusLine command on stdin (zero extra API calls, zero tokens spent, zero
credential reads), reads Copilot quota snapshots passively from <copilot_home>/session-state/
*/events.jsonl, and refreshes stale Claude and Copilot accounts (>= 30m old or no data) on demand
via zero-token / zero-credit commands (`claude -p "/usage"` and `copilot --headless --stdio`
`account.getQuota`; `usage.py poll`, also triggered non-blockingly by interactive `board_view.py`).

Account labels, vendors, config folders, window flags (e.g. weekly-only plans with no 5h limit,
monthly-only Copilot accounts), and per-account poll flags (`poll`, default on for Claude and
Copilot accounts) live in <state>/usage-accounts.json, never in the kit's code.

Usage:
  usage.py install --state DIR --config-dir DIR --name LABEL
                   [--vendor claude|agy|copilot] [--no-five-hour] [--quota-prefix PREFIX]
                   [--poll | --no-poll] [--dry-run]
  usage.py undo    --config-dir DIR [--state DIR] [--keep-account] [--force]
                   [--restore-backup] [--dry-run]
  usage.py undo    --all --state DIR [--keep-account] [--force] [--restore-backup] [--dry-run]
  usage.py poll    --state DIR [--account NAME] [--timeout SECS] [--force] [--dry-run]
  usage.py status  --state DIR

Standard library only; Python 3.6.8+.
"""
import calendar
import datetime
import errno
import fcntl
import json
import math
import os
import re
import select
import shlex
import signal
import stat
import subprocess
import sys
import tempfile
import time

ACCOUNTS_FILE = "usage-accounts.json"
USAGE_FILE = "usage.json"
LOCK_FILE = ".usage.json.lock"
POLL_LOCK_FILE = ".usage.json.poll.lock"
POLL_STATE_FILE = ".usage.json.poll.json"
POLL_LOG_FILE = ".usage.json.poll.log"
BACKUP_SUFFIX = ".usage-backup"
EXCLUDE_ENTRIES = ("usage.json", ".usage.json.*", "usage-accounts.json", ".usage-accounts.json.*")
VALID_VENDORS = ("claude", "agy", "copilot")
STATUS_LINE_VENDORS = ("claude", "agy")
POLLABLE_VENDORS = ("claude", "copilot")
RESET_TOLERANCE_SECS = 60
STALE_AFTER_SECS = 1800  # 30m: matches board_view.USAGE_STALE_SECS
POLL_INTERVAL_SECS = STALE_AFTER_SECS  # at most one poll per account per 30m
POLL_TIMEOUT_SECS = 60  # seconds a single usage poll may take
POLL_LOG_MAX_BYTES = 64 * 1024
POLL_LOG_KEEP_LINES = 200
POLL_EXIT_MODEL_TURN = 2
HEARTBEAT_SECS = 900  # 15m: refresh updated_at on unchanged live ticks so open sessions stay fresh
LOCK_WAIT_SECS = 0.15
MIN_VALID_RESET_EPOCH = 946684800  # 2000-01-01T00:00:00Z: rejects 0 and Go zero-time 0001-01-01
CLAUDE_POLL_ARGS = (
    "-p", "/usage",
    "--tools", "",
    "--output-format", "stream-json",
    "--verbose",
    "--setting-sources", "",
    "--strict-mcp-config",
    "--no-session-persistence",
)
COPILOT_POLL_ARGS = (
    "--headless",
    "--stdio",
    "--no-auto-update",
    "--log-level", "none",
)
COPILOT_KEEP_ENV = frozenset((
    "COPILOT_GITHUB_TOKEN",
    "COPILOT_GH_HOST",
    "COPILOT_CACHE_HOME",
))
COPILOT_SESSION_SCAN_LIMIT = 50
COPILOT_SESSION_TAIL_BYTES = 4 * 1024 * 1024
COPILOT_RPC_MAX_BYTES = 2 * 1024 * 1024
FUTURE_TIMESTAMP_SLACK_SECS = 300.0
_TOKEN_USAGE_KEYS = (
    "input_tokens", "output_tokens",
    "cache_creation_input_tokens", "cache_read_input_tokens",
    "inputTokens", "outputTokens",
    "cacheCreationInputTokens", "cacheReadInputTokens",
)
_ACTIVE_POLL_PROC = [None]
_POLL_INTERRUPTED = [False]
_POLL_INTERRUPT_SIG = [0]

# Matches board.py's strict account.env format (one CLAUDE_CONFIG_DIR line, plain or single-quoted).
_PLAIN_PATH = r"[A-Za-z0-9_./@%+,:=-]"
_ACCOUNT_ENV_RE = re.compile(
    r"(?:export )?CLAUDE_CONFIG_DIR=(?:(%s+)|'([^'\x00-\x1f\x7f]+)')" % _PLAIN_PATH
)
_LOCAL_CFG_RE = re.compile(r"^- Claude config folder(?: \([^)]*\))?:\s*(.+)$")
_TZ_OFFSET_RE = re.compile(r"([+-])(\d{2}):?(\d{2})\Z")
_CTRL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_SURROGATE_RE = re.compile(r"[\ud800-\udfff]")
_PYTHON_EXE_RE = re.compile(r"python(?:3(?:\.\d+)*)?\Z")
_FIVE_H_RE = re.compile(r"(?:^|[-_\s])(?:5h|5hr|5-hour|five_hour|five-hour)\Z", re.I)
_SEVEN_D_RE = re.compile(r"(?:^|[-_\s])(?:weekly|7d|7-day|seven_day|seven-day)\Z", re.I)


# ── Path, locale, number, timestamp, and safe JSON helpers ────────────────────


def kit_root():
    return os.path.dirname(os.path.realpath(__file__))


def wrapper_script_path(kit_dir=None):
    base = os.path.realpath(kit_dir) if kit_dir else kit_root()
    return os.path.join(base, "bin", "usage-status")


def accounts_path(state_dir):
    return os.path.join(os.path.abspath(state_dir), ACCOUNTS_FILE)


def usage_path(state_dir):
    return os.path.join(os.path.abspath(state_dir), USAGE_FILE)


def lock_path(state_dir):
    return os.path.join(os.path.abspath(state_dir), LOCK_FILE)


def poll_lock_path(state_dir):
    return os.path.join(os.path.abspath(state_dir), POLL_LOCK_FILE)


def poll_state_path(state_dir):
    return os.path.join(os.path.abspath(state_dir), POLL_STATE_FILE)


def poll_log_path(state_dir):
    return os.path.join(os.path.abspath(state_dir), POLL_LOG_FILE)


def norm_dir(path):
    return os.path.abspath(os.path.expanduser(str(path)))


def same_dir(a, b):
    if not a or not b:
        return False
    try:
        return os.path.realpath(norm_dir(a)) == os.path.realpath(norm_dir(b))
    except (OSError, UnicodeError):
        return False


def locale_refusal(*paths):
    """Return refusal reason when a path holds lone surrogates or cannot survive a non-UTF-8 locale."""
    fs_utf8 = sys.getfilesystemencoding().lower().replace("-", "") == "utf8"
    for p in paths:
        if not p:
            continue
        s = str(p)
        if _SURROGATE_RE.search(s):
            return (
                "a path contains undecodable bytes under this locale (%s): "
                "run usage.py under a UTF-8 locale (LANG=C.UTF-8 or en_US.UTF-8)"
                % sys.getfilesystemencoding()
            )
        if not fs_utf8:
            try:
                s.encode("ascii")
            except UnicodeError:
                return (
                    "a non-ASCII path cannot be written safely into settings.json under this locale (%s): "
                    "run usage.py under a UTF-8 locale (LANG=C.UTF-8 or en_US.UTF-8)"
                    % sys.getfilesystemencoding()
                )
    return None


def _safe_print(text, stream=None):
    """Print TEXT + newline without failing on UnicodeEncodeError under LC_ALL=C on Python 3.6."""
    stream = sys.stdout if stream is None else stream
    line = str(text) + "\n"
    try:
        stream.write(line)
        stream.flush()
    except UnicodeEncodeError:
        enc = getattr(stream, "encoding", None) or "ascii"
        buf = getattr(stream, "buffer", None)
        if buf is not None:
            buf.write(line.encode("utf-8", "replace"))
            buf.flush()
        else:
            stream.write(line.encode(enc, "replace").decode(enc, "replace"))
            stream.flush()


def _finite_num(val):
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    return float(val) if math.isfinite(val) else None


def _clean_label(text):
    if not isinstance(text, str):
        return ""
    if _CTRL_RE.search(text) or _SURROGATE_RE.search(text):
        return ""
    s = text.strip()
    return s if s == text and s else ""


def parse_timestamp_epoch(val):
    """Parse Unix epoch or ISO-8601 (naive local, UTC 'Z', or ±HH:MM) to Unix epoch float, or None."""
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        if not math.isfinite(val):
            return None
        try:
            datetime.datetime.fromtimestamp(val)
            return float(val)
        except (OSError, OverflowError, ValueError):
            return None
    if not isinstance(val, str):
        return None
    s = val.strip()
    if not s:
        return None
    offset_secs = None
    if s.endswith(("Z", "z")):
        offset_secs = 0
        s = s[:-1]
    else:
        m = _TZ_OFFSET_RE.search(s)
        if m:
            sign = 1 if m.group(1) == "+" else -1
            oh, om = int(m.group(2)), int(m.group(3))
            if oh > 23 or om > 59:
                return None
            offset_secs = sign * (oh * 3600 + om * 60)
            s = s[:m.start()]
    core = s.replace("T", " ").replace("t", " ").split(".")[0].strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            dt = datetime.datetime.strptime(core, fmt)
            if offset_secs is not None:
                epoch = float(calendar.timegm(dt.timetuple()) - offset_secs)
                datetime.datetime.fromtimestamp(epoch)
                return epoch
            return float(time.mktime(dt.timetuple()))
        except (OSError, OverflowError, ValueError):
            continue
    return None


def read_json_dict(path):
    """Read a JSON object from PATH as UTF-8, or {} when missing/unreadable/not a dict."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, RecursionError):
        return {}


def atomic_write_bytes(path, raw, mode=None):
    """Atomically write RAW bytes to PATH via a unique sibling temp file and os.replace."""
    parent = os.path.dirname(os.path.abspath(path))
    base = os.path.basename(path)
    tmp = None
    fd = None
    try:
        prefix = base if base.startswith(".") else ("." + base)
        for _ in range(16):
            cand = os.path.join(parent, "%s.%d.%s.tmp" % (prefix, os.getpid(), os.urandom(4).hex()))
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
            if hasattr(os, "O_NOFOLLOW"):
                flags |= os.O_NOFOLLOW
            try:
                fd = os.open(cand, flags, 0o600 if mode is None else (mode & 0o777))
                tmp = cand
                break
            except FileExistsError:
                continue
        if fd is None:
            raise OSError(errno.EEXIST, "could not create temporary file", parent)
        if mode is not None:
            try:
                os.fchmod(fd, mode & 0o777)
            except OSError:
                pass
        view = memoryview(raw)
        written = 0
        while written < len(view):
            n = os.write(fd, view[written:])
            if n <= 0:
                raise OSError("short write")
            written += n
        os.close(fd)
        fd = None
        os.replace(tmp, path)
        tmp = None
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except OSError:
                pass
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def atomic_write_json(path, data, mode=None, indent=1, sort_keys=True, ensure_ascii=False):
    text = json.dumps(data, indent=indent, sort_keys=sort_keys, ensure_ascii=ensure_ascii) + "\n"
    atomic_write_bytes(path, text.encode("utf-8"), mode=mode)


# ── Active Claude account detection (read-only) ───────────────────────────────


def read_active_claude_dir(state_dir):
    """Return the active Claude config folder named by account.env (or LOCAL.md fallback), or None."""
    env_file = os.path.join(os.path.abspath(state_dir), "account.env")
    if os.path.isfile(env_file):
        try:
            with open(env_file, "rb") as fh:
                raw = fh.read()
            folder, seen = None, 0
            for line in os.fsdecode(raw).split("\n"):
                if not line.strip(" \t") or line.startswith("#"):
                    continue
                m = _ACCOUNT_ENV_RE.fullmatch(line)
                seen += 1
                if not m or seen > 1:
                    return None
                folder = m.group(1) if m.group(1) is not None else m.group(2)
            if folder and os.path.isabs(folder):
                return folder
        except OSError:
            return None
        return None
    local_file = os.path.join(os.path.abspath(state_dir), "LOCAL.md")
    if os.path.isfile(local_file):
        try:
            with open(local_file, "r", encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    m = _LOCAL_CFG_RE.match(line.rstrip("\r\n"))
                    if m:
                        val = os.path.expanduser(m.group(1).strip().strip("`").strip())
                        if val and os.path.isabs(val):
                            return val
                        break
        except OSError:
            pass
    return None


# ── State-folder account config (usage-accounts.json) ─────────────────────────


def _normalize_account_entry(raw):
    if not isinstance(raw, dict):
        return None
    name = _clean_label(raw.get("name"))
    vendor = raw.get("vendor")
    cfg = raw.get("config_dir")
    if not name or vendor not in VALID_VENDORS or not isinstance(cfg, str) or not cfg.strip():
        return None
    raw_poll = raw.get("poll")
    poll_enabled = (raw_poll if isinstance(raw_poll, bool) else True) if vendor in POLLABLE_VENDORS else False
    is_copilot = (vendor == "copilot")
    out = {
        "name": name,
        "vendor": vendor,
        "config_dir": norm_dir(cfg),
        "five_hour": bool(raw.get("five_hour", not is_copilot)),
        "seven_day": bool(raw.get("seven_day", not is_copilot)),
        "monthly": bool(raw.get("monthly", is_copilot)),
        "poll": poll_enabled,
    }
    for opt in ("quota_prefix", "five_hour_bucket", "seven_day_bucket", "monthly_bucket"):
        val = raw.get(opt)
        if isinstance(val, str) and val.strip():
            out[opt] = val.strip()
    return out


def load_poll_enabled(state_dir):
    """Return False if top-level 'poll' in <state>/usage-accounts.json is explicitly False, else True."""
    data = read_json_dict(accounts_path(state_dir))
    return data.get("poll") is not False


def load_accounts(state_dir):
    """Load validated account mappings from <state>/usage-accounts.json."""
    data = read_json_dict(accounts_path(state_dir))
    raw_list = data.get("accounts")
    if not isinstance(raw_list, list):
        return []
    out = []
    for item in raw_list:
        acc = _normalize_account_entry(item)
        if acc is not None:
            out.append(acc)
    return out


def save_accounts(state_dir, accounts):
    existing = read_json_dict(accounts_path(state_dir))
    cleaned = []
    for acc in accounts:
        vendor = acc["vendor"]
        if vendor == "copilot":
            entry = {
                "name": acc["name"],
                "vendor": "copilot",
                "config_dir": norm_dir(acc["config_dir"]),
            }
            if acc.get("five_hour", False) is True:
                entry["five_hour"] = True
            if acc.get("seven_day", False) is True:
                entry["seven_day"] = True
            if acc.get("monthly", True) is False:
                entry["monthly"] = False
            if acc.get("poll", True) is False:
                entry["poll"] = False
            if acc.get("monthly_bucket"):
                entry["monthly_bucket"] = acc["monthly_bucket"]
        else:
            entry = {
                "name": acc["name"],
                "vendor": vendor,
                "config_dir": norm_dir(acc["config_dir"]),
                "five_hour": bool(acc.get("five_hour", True)),
            }
            if not acc.get("seven_day", True):
                entry["seven_day"] = False
            if acc.get("monthly", False) is True:
                entry["monthly"] = True
            if vendor == "claude" and acc.get("poll", True) is False:
                entry["poll"] = False
            for opt in ("quota_prefix", "five_hour_bucket", "seven_day_bucket", "monthly_bucket"):
                if acc.get(opt):
                    entry[opt] = acc[opt]
        cleaned.append(entry)
    doc = {"accounts": cleaned}
    if existing.get("poll") is False:
        doc["poll"] = False
    atomic_write_json(accounts_path(state_dir), doc, indent=2)


def resolve_runtime_config_dir(vendor, explicit_dir=None):
    """Determine which account config folder this status-line invocation belongs to."""
    if explicit_dir:
        return norm_dir(explicit_dir)
    if vendor == "claude":
        env_dir = os.environ.get("CLAUDE_CONFIG_DIR", "").strip()
        if env_dir:
            return norm_dir(env_dir)
        return norm_dir("~/.claude")
    if vendor == "agy":
        env_settings = os.environ.get("BOARD_AGY_SETTINGS", "").strip()
        if env_settings:
            return os.path.dirname(norm_dir(env_settings))
        return norm_dir("~/.gemini/antigravity-cli")
    if vendor == "copilot":
        env_dir = os.environ.get("COPILOT_HOME", "").strip()
        if env_dir:
            return norm_dir(env_dir)
        return norm_dir("~/.copilot")
    return None


def find_account(accounts, vendor, config_dir=None, allow_single_agy_fallback=False):
    """Match an account in ACCOUNTS by VENDOR and CONFIG_DIR (resolved via realpath)."""
    same_vendor = [a for a in accounts if a["vendor"] == vendor]
    if not same_vendor:
        return None
    if config_dir:
        for a in same_vendor:
            if same_dir(a["config_dir"], config_dir):
                return a
        if vendor == "agy" and allow_single_agy_fallback and len(same_vendor) == 1:
            return same_vendor[0]
        return None
    if vendor == "agy" and len(same_vendor) == 1:
        return same_vendor[0]
    return None


# ── Status-line payload parsing (Claude Code & agy) ───────────────────────────


def _clamp_pct(val):
    return round(max(0.0, min(100.0, val)), 1)


def _parse_claude_window(win):
    if not isinstance(win, dict):
        return None
    used = _finite_num(win.get("used_percentage"))
    rem = _finite_num(win.get("remaining_percentage"))
    if used is not None:
        used_pct = _clamp_pct(used)
    elif rem is not None:
        used_pct = _clamp_pct(100.0 - rem)
    else:
        return None
    out = {"used_percentage": used_pct}
    resets = win.get("resets_at")
    if resets is not None:
        ep = parse_timestamp_epoch(resets)
        if ep is not None and ep >= MIN_VALID_RESET_EPOCH:
            out["resets_at"] = int(round(ep)) if isinstance(resets, (int, float)) else resets.strip()
    return out


def parse_claude_windows(data):
    """Parse (five_hour, seven_day) windows from Claude Code's statusLine stdin JSON."""
    if not isinstance(data, dict):
        return None, None
    rl = data.get("rate_limits")
    if not isinstance(rl, dict):
        return None, None
    return _parse_claude_window(rl.get("five_hour")), _parse_claude_window(rl.get("seven_day"))


def _pick_agy_bucket(quota, kind, account=None):
    """Pick the bucket dict for KIND ('5h' or 'weekly') from agy's quota map."""
    account = account or {}
    explicit_key = account.get("five_hour_bucket" if kind == "5h" else "seven_day_bucket")
    if explicit_key:
        val = quota.get(explicit_key)
        return val if isinstance(val, dict) else None

    prefix = (account.get("quota_prefix") or "").strip().lower()
    lower_map = {}
    for k in sorted(quota.keys()):
        if isinstance(k, str) and isinstance(quota[k], dict):
            lower_map[k.lower()] = quota[k]
    if not lower_map:
        return None

    if prefix:
        exact = (prefix + "-5h", prefix + "_5h", prefix + "-five_hour") if kind == "5h" else (
            prefix + "-weekly", prefix + "_weekly", prefix + "-7d", prefix + "_7d", prefix + "-seven_day"
        )
        for cand in exact:
            if cand in lower_map:
                return lower_map[cand]
        pat = _FIVE_H_RE if kind == "5h" else _SEVEN_D_RE
        for k in sorted(lower_map.keys()):
            if k.startswith(prefix) and pat.search(k):
                return lower_map[k]
        return None

    preferred = ("gemini-5h", "5h", "five_hour") if kind == "5h" else (
        "gemini-weekly", "gemini-7d", "weekly", "7d", "seven_day"
    )
    for cand in preferred:
        if cand in lower_map:
            return lower_map[cand]

    pat = _FIVE_H_RE if kind == "5h" else _SEVEN_D_RE
    matches = [k for k in sorted(lower_map.keys()) if pat.search(k)]
    if not matches:
        return None
    # Prefer Gemini buckets, then other non-3p buckets, then 3p buckets.
    matches.sort(key=lambda k: (0 if "gemini" in k else (2 if k.startswith("3p") else 1), k))
    return lower_map[matches[0]]


def _parse_agy_bucket(bucket, now_epoch):
    if not isinstance(bucket, dict):
        return None
    frac = _finite_num(bucket.get("remaining_fraction"))
    rem_pct = _finite_num(bucket.get("remaining_percentage"))
    used_pct_raw = _finite_num(bucket.get("used_percentage"))
    if frac is not None:
        clamped = max(0.0, min(1.0, frac))
        used_pct = _clamp_pct((1.0 - clamped) * 100.0)
    elif rem_pct is not None:
        used_pct = _clamp_pct(100.0 - rem_pct)
    elif used_pct_raw is not None:
        used_pct = _clamp_pct(used_pct_raw)
    else:
        return None
    out = {"used_percentage": used_pct}
    # Prefer absolute reset_time / resets_at over countdown reset_in_seconds so idle ticks never drift.
    reset_time = bucket.get("reset_time")
    resets_at = bucket.get("resets_at")
    rt_ep = parse_timestamp_epoch(reset_time) if reset_time is not None else None
    ra_ep = parse_timestamp_epoch(resets_at) if resets_at is not None else None
    if rt_ep is not None and rt_ep >= MIN_VALID_RESET_EPOCH:
        out["resets_at"] = int(round(rt_ep)) if isinstance(reset_time, (int, float)) else reset_time.strip()
    elif ra_ep is not None and ra_ep >= MIN_VALID_RESET_EPOCH:
        out["resets_at"] = int(round(ra_ep)) if isinstance(resets_at, (int, float)) else resets_at.strip()
    else:
        secs = _finite_num(bucket.get("reset_in_seconds"))
        if secs is not None and secs > 0:
            # Store unrounded epoch; _windows_equivalent suppresses <=60s countdown jitter.
            target = int(round(now_epoch + secs))
            t_ep = parse_timestamp_epoch(target)
            if t_ep is not None and t_ep >= MIN_VALID_RESET_EPOCH:
                out["resets_at"] = target
    return out


def parse_agy_windows(data, account=None, now_epoch=None):
    """Parse (five_hour, seven_day) windows from agy's statusLine stdin JSON."""
    if not isinstance(data, dict):
        return None, None
    quota = data.get("quota")
    if not isinstance(quota, dict) or not quota:
        return None, None
    now = time.time() if now_epoch is None else float(now_epoch)
    b5 = _pick_agy_bucket(quota, "5h", account=account)
    b7 = _pick_agy_bucket(quota, "weekly", account=account)
    return _parse_agy_bucket(b5, now), _parse_agy_bucket(b7, now)


def _pick_copilot_bucket(quota_snapshots, account=None):
    """Pick the monthly quota bucket dict from Copilot's quotaSnapshots map."""
    if not isinstance(quota_snapshots, dict) or not quota_snapshots:
        return None
    account = account or {}
    explicit = account.get("monthly_bucket")
    if explicit:
        val = quota_snapshots.get(explicit)
        return val if isinstance(val, dict) else None
    for key in ("premium_interactions", "premium-interactions"):
        val = quota_snapshots.get(key)
        if isinstance(val, dict) and val.get("isUnlimitedEntitlement") is not True:
            ent = _finite_num(val.get("entitlementRequests"))
            if ent is None or ent >= 0:
                return val
    for key in sorted(quota_snapshots.keys()):
        val = quota_snapshots.get(key)
        if not isinstance(val, dict) or val.get("isUnlimitedEntitlement") is True:
            continue
        ent = _finite_num(val.get("entitlementRequests"))
        if ent is not None and ent < 0:
            continue
        rem = _finite_num(val.get("remainingPercentage"))
        if rem is not None or (ent is not None and ent > 0):
            return val
    return None


def _parse_copilot_bucket(bucket):
    """Parse one Copilot quota snapshot bucket into {used_percentage[, resets_at]}."""
    if not isinstance(bucket, dict) or bucket.get("isUnlimitedEntitlement") is True:
        return None
    ent = _finite_num(bucket.get("entitlementRequests"))
    if ent is not None and ent < 0:
        return None
    rem = _finite_num(bucket.get("remainingPercentage"))
    used_req = _finite_num(bucket.get("usedRequests"))
    overage = _finite_num(bucket.get("overage"))
    if rem is not None:
        if overage is not None and overage > 0:
            used_pct = 100.0
        else:
            used_pct = _clamp_pct(100.0 - rem)
    elif ent is not None and ent > 0 and used_req is not None and used_req >= 0:
        extra = overage if (overage is not None and overage > 0) else 0.0
        used_pct = _clamp_pct(((used_req + extra) / ent) * 100.0)
    else:
        return None
    out = {"used_percentage": used_pct}
    reset_ms = _finite_num(bucket.get("resetDateEpochMs"))
    reset_candidates = (
        bucket.get("resetDate"),
        bucket.get("resets_at"),
        (reset_ms / 1000.0) if reset_ms is not None else None,
    )
    for reset_val in reset_candidates:
        if reset_val is None:
            continue
        ep = parse_timestamp_epoch(reset_val)
        if ep is not None and ep >= MIN_VALID_RESET_EPOCH:
            out["resets_at"] = int(round(ep)) if isinstance(reset_val, (int, float)) else reset_val.strip()
            break
    return out


def parse_copilot_quota_snapshots(quota_snapshots, account=None):
    """Parse Copilot quotaSnapshots map into a monthly window dict, or None."""
    bucket = _pick_copilot_bucket(quota_snapshots, account=account)
    return _parse_copilot_bucket(bucket)


def _open_dir_nofollow(path, dir_fd=None):
    """Open directory PATH without following symlinks, returning fd or None."""
    flags = os.O_RDONLY
    if hasattr(os, "O_DIRECTORY"):
        flags |= os.O_DIRECTORY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        fd = os.open(path, flags, dir_fd=dir_fd)
    except OSError:
        return None
    try:
        st = os.fstat(fd)
        if not stat.S_ISDIR(st.st_mode):
            os.close(fd)
            return None
        return fd
    except OSError:
        os.close(fd)
        return None


def _read_bounded_tail(path, max_bytes, dir_fd=None):
    """Read at most MAX_BYTES from the tail of regular file PATH without following symlinks."""
    flags = os.O_RDONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    if hasattr(os, "O_NONBLOCK"):
        flags |= os.O_NONBLOCK
    fd = os.open(path, flags, dir_fd=dir_fd)
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_size <= 0:
            return b"", st
        truncated = False
        if st.st_size > max_bytes:
            os.lseek(fd, st.st_size - max_bytes, os.SEEK_SET)
            truncated = True
        chunks = []
        remaining = max_bytes
        while remaining > 0:
            chunk = os.read(fd, min(65536, remaining))
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        raw = b"".join(chunks)
        if truncated:
            raw = raw.split(b"\n", 1)[1] if b"\n" in raw else b""
        return raw, st
    finally:
        os.close(fd)


def read_copilot_session_quota(config_dir, account=None, now_epoch=None):
    """Passively scan newest <config_dir>/session-state/*/events.jsonl for the latest quotaSnapshot.

    Strictly read-only, symlink-safe (dir_fd + O_NOFOLLOW), and bounded. Requires each event's own
    valid timestamp (never falls back to file mtime) and rejects future timestamps (> now + 300s).
    Returns {"monthly": win, "updated_at": iso, "updated_epoch": float} or None.
    """
    if not config_dir:
        return None
    now = time.time() if now_epoch is None else float(now_epoch)
    max_ts = now + FUTURE_TIMESTAMP_SLACK_SECS
    sess_root = os.path.join(norm_dir(config_dir), "session-state")
    root_fd = _open_dir_nofollow(sess_root)
    if root_fd is None:
        return None
    try:
        try:
            names = os.listdir(root_fd)
        except OSError:
            return None

        candidates = []
        for name in names:
            sub_fd = _open_dir_nofollow(name, dir_fd=root_fd)
            if sub_fd is None:
                continue
            try:
                ev_st = os.stat("events.jsonl", dir_fd=sub_fd, follow_symlinks=False)
            except OSError:
                continue
            finally:
                os.close(sub_fd)
            if stat.S_ISLNK(ev_st.st_mode) or not stat.S_ISREG(ev_st.st_mode) or ev_st.st_size <= 0:
                continue
            candidates.append((ev_st.st_mtime_ns, name))

        candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
        best = None  # (ts_epoch, ts_stamp, win)
        for mtime_ns, name in candidates[:COPILOT_SESSION_SCAN_LIMIT]:
            if best is not None and best[0] >= (mtime_ns / 1e9) + FUTURE_TIMESTAMP_SLACK_SECS:
                break
            sub_fd = _open_dir_nofollow(name, dir_fd=root_fd)
            if sub_fd is None:
                continue
            try:
                raw, _st = _read_bounded_tail("events.jsonl", COPILOT_SESSION_TAIL_BYTES, dir_fd=sub_fd)
            except OSError:
                continue
            finally:
                os.close(sub_fd)
            if not raw or (b"quotaSnapshots" not in raw and b"quota_snapshots" not in raw):
                continue
            for raw_line in reversed(raw.split(b"\n")):
                if b"quotaSnapshots" not in raw_line and b"quota_snapshots" not in raw_line:
                    continue
                s = raw_line.decode("utf-8", "replace").strip(" \t\r")
                if not s:
                    continue
                try:
                    ev = json.loads(s)
                except ValueError:
                    continue
                if not isinstance(ev, dict):
                    continue
                ts_ep = parse_timestamp_epoch(ev.get("timestamp"))
                if ts_ep is None or ts_ep < MIN_VALID_RESET_EPOCH or ts_ep > max_ts:
                    continue
                data = ev.get("data") if isinstance(ev.get("data"), dict) else {}
                qs = (
                    data.get("quotaSnapshots")
                    or data.get("quota_snapshots")
                    or ev.get("quotaSnapshots")
                    or ev.get("quota_snapshots")
                )
                win = parse_copilot_quota_snapshots(qs, account=account)
                if win is None:
                    continue
                ts_ep = float(int(ts_ep))
                ts_stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts_ep))
                if best is None or ts_ep > best[0]:
                    best = (ts_ep, ts_stamp, win)

        if best is None:
            return None
        return {"monthly": best[2], "updated_at": best[1], "updated_epoch": best[0]}
    finally:
        os.close(root_fd)


def extract_windows(data, vendor, account=None, now_epoch=None):
    if vendor == "claude":
        w5, w7 = parse_claude_windows(data)
    elif vendor == "agy":
        w5, w7 = parse_agy_windows(data, account=account, now_epoch=now_epoch)
    else:
        return None, None
    if account:
        if not account.get("five_hour", True):
            w5 = None
        if not account.get("seven_day", True):
            w7 = None
    return w5, w7


# ── Change detection and concurrency-safe usage.json updates ──────────────────


def _window_used_pct(win):
    if not isinstance(win, dict):
        return None
    used = _finite_num(win.get("used_percentage"))
    if used is not None:
        return _clamp_pct(used)
    rem = _finite_num(win.get("remaining_percentage"))
    if rem is not None:
        return _clamp_pct(100.0 - rem)
    return None


def _window_used_int(win):
    """Whole percent used as board_view.py renders it, or None."""
    used = _window_used_pct(win)
    if used is None:
        return None
    return int(round(max(0.0, min(100.0, used))))


def _windows_equivalent(old_win, new_win):
    if old_win is None and new_win is None:
        return True
    if not isinstance(old_win, dict) or not isinstance(new_win, dict):
        return False
    if _window_used_int(old_win) != _window_used_int(new_win):
        return False
    old_r = old_win.get("resets_at")
    new_r = new_win.get("resets_at")
    if old_r is None and new_r is None:
        return True
    if old_r is None or new_r is None:
        return False
    if old_r == new_r:
        return True
    old_ep = parse_timestamp_epoch(old_r)
    new_ep = parse_timestamp_epoch(new_r)
    if old_ep is None or new_ep is None:
        return False
    return abs(old_ep - new_ep) <= RESET_TOLERANCE_SECS


def _entry_semantic_equal(old_entry, new_entry):
    if not isinstance(old_entry, dict) or not isinstance(new_entry, dict):
        return False
    if old_entry.get("name") != new_entry.get("name"):
        return False
    if old_entry.get("vendor") != new_entry.get("vendor"):
        return False
    if bool(old_entry.get("active", False)) != bool(new_entry.get("active", False)):
        return False
    if (old_entry.get("source") or "") != (new_entry.get("source") or ""):
        return False
    if not _windows_equivalent(old_entry.get("five_hour"), new_entry.get("five_hour")):
        return False
    if not _windows_equivalent(old_entry.get("seven_day"), new_entry.get("seven_day")):
        return False
    if not _windows_equivalent(old_entry.get("monthly"), new_entry.get("monthly")):
        return False
    return True


def _desired_active(acc, active_claude_dir, is_writer, writer_vendor, vendor_counts, existing_entry):
    vend = acc["vendor"]
    if vend == "claude":
        if active_claude_dir:
            return same_dir(acc["config_dir"], active_claude_dir)
        if writer_vendor == "claude":
            return is_writer
        return bool(existing_entry.get("active", False)) if isinstance(existing_entry, dict) else False
    if vendor_counts.get(vend, 0) <= 1:
        return True
    if writer_vendor == vend:
        return is_writer
    return bool(existing_entry.get("active", False)) if isinstance(existing_entry, dict) else False


def _window_expired(win, now_epoch):
    if not isinstance(win, dict):
        return False
    ep = parse_timestamp_epoch(win.get("resets_at"))
    return ep is not None and MIN_VALID_RESET_EPOCH <= ep <= now_epoch


def _build_updated_doc(existing_doc, accounts, matched, w5, w7, active_claude_dir, now_epoch,
                       source=None, poll_started_epoch=None, wmo=None, explicit_updated_at=None):
    """Compute (new_doc, changed) from EXISTING_DOC and the incoming windows for MATCHED."""
    raw_existing = existing_doc.get("accounts") if isinstance(existing_doc, dict) else None
    existing_list = [e for e in raw_existing if isinstance(e, dict)] if isinstance(raw_existing, list) else []

    by_name = {}
    for entry in existing_list:
        n = entry.get("name")
        if isinstance(n, str) and n and n not in by_name:
            by_name[n] = entry

    is_poll = (source == "poll")
    is_session = (source == "session")
    if is_poll and matched is not None and poll_started_epoch is not None:
        old_writer = by_name.get(matched["name"])
        if isinstance(old_writer, dict) and old_writer.get("source") != "poll":
            old_ts = parse_timestamp_epoch(old_writer.get("updated_at"))
            if old_ts is not None and old_ts >= math.floor(poll_started_epoch):
                # A live statusLine tick or session snapshot updated this account in or after poll start.
                return existing_doc, False
    if is_session and matched is not None:
        exp_ts = parse_timestamp_epoch(explicit_updated_at) if explicit_updated_at else now_epoch
        if exp_ts is None or exp_ts < MIN_VALID_RESET_EPOCH:
            exp_ts = now_epoch
        old_writer = by_name.get(matched["name"])
        if isinstance(old_writer, dict):
            old_ts = parse_timestamp_epoch(old_writer.get("updated_at"))
            if old_ts is not None and old_ts >= exp_ts:
                return existing_doc, False

    configured_names = set(a["name"] for a in accounts)
    writer_will_exist = (
        matched is not None
        and (
            matched["name"] in by_name
            or (matched.get("five_hour", matched["vendor"] != "copilot") and w5 is not None)
            or (matched.get("seven_day", matched["vendor"] != "copilot") and w7 is not None)
            or (matched.get("monthly", matched["vendor"] == "copilot") and wmo is not None)
        )
    )
    # Polling or passive session sync must never flip the active mark when account.env is absent.
    writer_vendor = None if (is_poll or is_session) else (matched["vendor"] if writer_will_exist else None)
    vendor_counts = {}
    for a in accounts:
        v = a["vendor"]
        vendor_counts[v] = vendor_counts.get(v, 0) + 1
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_epoch))

    new_accounts = []
    any_heartbeat = False
    force_write = False
    for acc in accounts:
        name = acc["name"]
        is_copilot = (acc["vendor"] == "copilot")
        is_writer = (matched is not None and name == matched["name"])
        old = by_name.get(name)
        if old is None and (not is_writer or (w5 is None and w7 is None and wmo is None)):
            continue
        entry = {
            "name": name,
            "vendor": acc["vendor"],
            "active": _desired_active(acc, active_claude_dir, is_writer, writer_vendor, vendor_counts, old),
        }
        old_w5 = old.get("five_hour") if isinstance(old, dict) else None
        old_w7 = old.get("seven_day") if isinstance(old, dict) else None
        old_wmo = old.get("monthly") if isinstance(old, dict) else None
        if acc.get("five_hour", not is_copilot):
            chosen_5 = (w5 if (is_poll or is_session) else (w5 if w5 is not None else old_w5)) if is_writer else old_w5
            if isinstance(chosen_5, dict):
                entry["five_hour"] = dict(chosen_5)
        if acc.get("seven_day", not is_copilot):
            chosen_7 = (w7 if (is_poll or is_session) else (w7 if w7 is not None else old_w7)) if is_writer else old_w7
            if isinstance(chosen_7, dict):
                entry["seven_day"] = dict(chosen_7)
        if acc.get("monthly", is_copilot):
            chosen_mo = (wmo if (is_poll or is_session) else (wmo if wmo is not None else old_wmo)) if is_writer else old_wmo
            if isinstance(chosen_mo, dict):
                entry["monthly"] = dict(chosen_mo)
        if "five_hour" not in entry and "seven_day" not in entry and "monthly" not in entry:
            continue
        has_incoming = is_writer and (w5 is not None or w7 is not None or wmo is not None)
        old_source = old.get("source") if (isinstance(old, dict) and isinstance(old.get("source"), str)) else None
        if is_writer and has_incoming:
            if is_poll:
                entry["source"] = "poll"
            elif is_session:
                entry["source"] = "session"
            # Passive statusLine update with live windows supersedes any prior 'poll' source.
        elif old_source:
            entry["source"] = old_source

        if is_writer and is_poll and has_incoming:
            entry["updated_at"] = stamp
            force_write = True
        elif is_writer and is_session and has_incoming:
            entry["updated_at"] = explicit_updated_at if isinstance(explicit_updated_at, str) and explicit_updated_at else stamp
            force_write = True
        else:
            win_changed = (
                is_writer and (
                    old is None
                    or not _windows_equivalent(old_w5, entry.get("five_hour"))
                    or not _windows_equivalent(old_w7, entry.get("seven_day"))
                    or not _windows_equivalent(old_wmo, entry.get("monthly"))
                )
            )
            heartbeat_due = False
            incoming_expired = any(_window_expired(w, now_epoch) for w in (w5, w7, wmo) if w is not None)
            if has_incoming and not incoming_expired and not win_changed and isinstance(old, dict):
                old_ts = parse_timestamp_epoch(old.get("updated_at"))
                if (old_source == "poll"
                        or old_ts is None
                        or old_ts < MIN_VALID_RESET_EPOCH
                        or (now_epoch - old_ts) >= HEARTBEAT_SECS):
                    heartbeat_due = True
                    any_heartbeat = True
            if win_changed or heartbeat_due:
                entry["updated_at"] = stamp
            elif isinstance(old, dict) and isinstance(old.get("updated_at"), str):
                entry["updated_at"] = old["updated_at"]
            elif is_writer:
                entry["updated_at"] = stamp
        new_accounts.append(entry)

    # Preserve any unmanaged entries in usage.json after configured ones.
    for entry in existing_list:
        n = entry.get("name")
        if not isinstance(n, str) or n not in configured_names:
            new_accounts.append(dict(entry))

    if not any_heartbeat and not force_write and len(new_accounts) == len(existing_list) and all(
        _entry_semantic_equal(o, n) for o, n in zip(existing_list, new_accounts)
    ):
        return existing_doc, False
    return {"accounts": new_accounts}, True


def _acquire_lock(lpath, wait_secs=LOCK_WAIT_SECS):
    flags = os.O_RDWR | os.O_CREAT
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(lpath, flags, 0o600)
    deadline = time.monotonic() + wait_secs
    delay = 0.005
    try:
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return fd
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN):
                    raise
                if time.monotonic() >= deadline:
                    os.close(fd)
                    return None
                time.sleep(min(delay, max(0.001, deadline - time.monotonic())))
                delay = min(0.025, delay * 2)
    except Exception:
        try:
            os.close(fd)
        except OSError:
            pass
        raise


def record_usage(state_dir, data, vendor, config_dir=None, now_epoch=None):
    """Update <state_dir>/usage.json from statusLine payload DATA if a number or active flag changed.

    Returns True if usage.json was written, False otherwise. Fast path does zero locking and zero
    disk writes when nothing changed.
    """
    if not state_dir:
        return False
    state_dir = norm_dir(state_dir)
    if not os.path.isdir(state_dir):
        return False
    accounts = load_accounts(state_dir)
    if not accounts:
        return False
    resolved_dir = resolve_runtime_config_dir(vendor, explicit_dir=config_dir)
    allow_fallback = (vendor == "agy" and config_dir is None)
    matched = find_account(accounts, vendor, resolved_dir, allow_single_agy_fallback=allow_fallback)
    if matched is None:
        return False
    now = time.time() if now_epoch is None else float(now_epoch)
    w5, w7 = extract_windows(data, vendor, account=matched, now_epoch=now)
    active_claude = read_active_claude_dir(state_dir)
    upath = usage_path(state_dir)

    # Lockless fast path: avoid lock acquisition entirely when nothing changed.
    existing = read_json_dict(upath)
    _, changed = _build_updated_doc(existing, accounts, matched, w5, w7, active_claude, now)
    if not changed:
        return False

    lfd = _acquire_lock(lock_path(state_dir))
    if lfd is None:
        return False
    try:
        # Re-read accounts, active_claude, and usage.json under lock to avoid clobbering
        # concurrent refreshes, account switches, or undo removals.
        fresh_accounts = load_accounts(state_dir)
        fresh_matched = find_account(
            fresh_accounts, vendor, resolved_dir, allow_single_agy_fallback=allow_fallback
        )
        if fresh_matched is None:
            return False
        fw5, fw7 = extract_windows(data, vendor, account=fresh_matched, now_epoch=now)
        fresh_active = read_active_claude_dir(state_dir)
        fresh = read_json_dict(upath)
        updated, still_changed = _build_updated_doc(
            fresh, fresh_accounts, fresh_matched, fw5, fw7, fresh_active, now
        )
        if not still_changed:
            return False
        atomic_write_json(upath, updated, indent=2)
        return True
    finally:
        try:
            fcntl.flock(lfd, fcntl.LOCK_UN)
        except OSError:
            pass
        try:
            os.close(lfd)
        except OSError:
            pass


def record_usage_safe(state_dir, data, vendor, config_dir=None, now_epoch=None):
    """Same as record_usage(), swallowing all errors so a status line can never fail."""
    try:
        return record_usage(state_dir, data, vendor, config_dir=config_dir, now_epoch=now_epoch)
    except Exception:
        return False


def record_polled_usage(state_dir, account_name, w5, w7, now_epoch=None, poll_started_epoch=None,
                        wmo=None, source="poll", updated_at=None):
    """Write polled or session-synced windows for ACCOUNT_NAME into <state_dir>/usage.json.

    Returns 'written', 'superseded' (a fresher live statusLine or reading won),
    'missing' (account no longer configured or windows filtered out), or 'locked'.
    """
    state_dir = norm_dir(state_dir)
    if not os.path.isdir(state_dir):
        return "missing"
    now = time.time() if now_epoch is None else float(now_epoch)
    upath = usage_path(state_dir)
    lfd = _acquire_lock(lock_path(state_dir), wait_secs=1.0)
    if lfd is None:
        return "locked"
    try:
        fresh_accounts = load_accounts(state_dir)
        matched = next(
            (a for a in fresh_accounts if a["name"] == account_name and a["vendor"] in POLLABLE_VENDORS),
            None,
        )
        if matched is None:
            return "missing"
        is_copilot = (matched["vendor"] == "copilot")
        fw5 = w5 if matched.get("five_hour", not is_copilot) else None
        fw7 = w7 if matched.get("seven_day", not is_copilot) else None
        fwmo = wmo if matched.get("monthly", is_copilot) else None
        if fw5 is None and fw7 is None and fwmo is None:
            return "missing"
        fresh_active = read_active_claude_dir(state_dir)
        fresh = read_json_dict(upath)
        updated, changed = _build_updated_doc(
            fresh, fresh_accounts, matched, fw5, fw7, fresh_active, now,
            source=source, poll_started_epoch=poll_started_epoch,
            wmo=fwmo, explicit_updated_at=updated_at,
        )
        if not changed:
            return "superseded"
        atomic_write_json(upath, updated, indent=2)
        return "written"
    finally:
        try:
            fcntl.flock(lfd, fcntl.LOCK_UN)
        except OSError:
            pass
        try:
            os.close(lfd)
        except OSError:
            pass


# ── Stale account polling (Claude /usage and Copilot account.getQuota) ────────


def _positive_tokens(usage_obj):
    if not isinstance(usage_obj, dict):
        return False
    for key in _TOKEN_USAGE_KEYS:
        val = _finite_num(usage_obj.get(key))
        if val is not None and val > 0:
            return True
    return False


def _model_usage_has_activity(mu):
    if not isinstance(mu, dict):
        return False
    for val in mu.values():
        if not isinstance(val, dict):
            continue
        if _positive_tokens(val):
            return True
        for ckey in ("costUSD", "cost_usd", "total_cost_usd"):
            cval = _finite_num(val.get(ckey))
            if cval is not None and cval > 0:
                return True
    return False


def _detect_model_turn(msg):
    """Return a short reason string if stream-json event MSG shows a model turn or token spend."""
    mtype = msg.get("type")
    if mtype == "assistant":
        inner = msg.get("message") if isinstance(msg.get("message"), dict) else {}
        if _positive_tokens(inner.get("usage")):
            return "assistant message reported non-zero tokens"
        lcr = msg.get("local_command_run")
        has_local_cmd = isinstance(lcr, dict)
        has_report = isinstance(msg.get("usage_report"), dict)
        if not has_local_cmd and not has_report:
            return "assistant message without local_command_run or usage_report"
        if not has_local_cmd and isinstance(inner.get("model"), str) and inner["model"].strip():
            return "assistant message carried a model id without local_command_run"
    report = msg.get("usage_report")
    if isinstance(report, dict):
        sess = report.get("session")
        if isinstance(sess, dict):
            cost = _finite_num(sess.get("total_cost_usd"))
            if cost is not None and cost > 0:
                return "usage_report session total_cost_usd=%g" % cost
            if _model_usage_has_activity(sess.get("model_usage")) or _model_usage_has_activity(sess.get("modelUsage")):
                return "usage_report session model_usage reported non-zero activity"
    if mtype == "result":
        turns = _finite_num(msg.get("num_turns"))
        if turns is not None and turns > 0:
            return "result reported num_turns=%g" % turns
        cost = _finite_num(msg.get("total_cost_usd"))
        if cost is not None and cost > 0:
            return "result reported total_cost_usd=%g" % cost
        if _positive_tokens(msg.get("usage")):
            return "result reported non-zero token usage"
        if _model_usage_has_activity(msg.get("modelUsage")) or _model_usage_has_activity(msg.get("model_usage")):
            return "result modelUsage reported non-zero activity"
    return None


def _parse_poll_limit_row(row):
    if not isinstance(row, dict):
        return None
    pct = _finite_num(row.get("percent"))
    if pct is None:
        pct = _finite_num(row.get("used_percentage"))
    if pct is None:
        return None
    out = {"used_percentage": _clamp_pct(pct)}
    resets = row.get("resets_at")
    if resets is not None:
        ep = parse_timestamp_epoch(resets)
        if ep is not None and ep >= MIN_VALID_RESET_EPOCH:
            out["resets_at"] = int(round(ep))
    return out


def parse_claude_poll_output(stdout_text):
    """Parse `claude -p "/usage" --output-format stream-json --verbose` stdout.

    Checks EVERY event for model turns / non-zero tokens before accepting any rate-limit rows.
    """
    w5 = None
    w7 = None
    found_report = False
    result_error = None
    for line in (stdout_text or "").splitlines():
        s = line.strip()
        if not s:
            continue
        try:
            msg = json.loads(s)
        except ValueError:
            continue
        if not isinstance(msg, dict):
            continue
        reason = _detect_model_turn(msg)
        if reason is not None:
            return {
                "five_hour": None,
                "seven_day": None,
                "found_report": False,
                "model_turn": True,
                "model_turn_reason": reason,
                "error": "model turn detected: %s" % reason,
            }
        if msg.get("type") == "result" and msg.get("is_error") is True:
            raw_err = msg.get("result")
            result_error = _sanitize_log_snippet(raw_err) if isinstance(raw_err, str) and raw_err.strip() else "result is_error=true"
        report = msg.get("usage_report")
        if not isinstance(report, dict):
            continue
        rl = report.get("rate_limits")
        rows = rl.get("limits") if isinstance(rl, dict) else None
        if not isinstance(rows, list):
            continue
        found_report = True
        for row in rows:
            if not isinstance(row, dict):
                continue
            scope = row.get("scope")
            if isinstance(scope, dict) and scope.get("model"):
                continue
            kind = row.get("kind")
            if kind in ("session", "five_hour"):
                parsed = _parse_poll_limit_row(row)
                if parsed is not None:
                    w5 = parsed
            elif kind in ("weekly_all", "seven_day"):
                parsed = _parse_poll_limit_row(row)
                if parsed is not None:
                    w7 = parsed
    if result_error is not None:
        return {
            "five_hour": None,
            "seven_day": None,
            "found_report": found_report,
            "model_turn": False,
            "model_turn_reason": None,
            "error": result_error,
        }
    return {
        "five_hour": w5,
        "seven_day": w7,
        "found_report": found_report,
        "model_turn": False,
        "model_turn_reason": None,
        "error": None,
    }


def _sanitize_log_snippet(text, limit=180):
    if not text:
        return ""
    cleaned = _CTRL_RE.sub(" ", str(text))
    cleaned = _SURROGATE_RE.sub("?", cleaned)
    flat = " ".join(cleaned.split())
    if len(flat) > limit:
        return flat[:limit - 3] + "..."
    return flat


def _poll_env(config_dir):
    env = {}
    for k, v in os.environ.items():
        if k == "CLAUDECODE" or k.startswith("CLAUDE_CODE_") or k.startswith("GIT_"):
            continue
        env[k] = v
    env["CLAUDE_CONFIG_DIR"] = norm_dir(config_dir)
    env["DISABLE_AUTOUPDATER"] = "1"
    return env


def _claude_poll_argv(claude_cmd=None):
    if claude_cmd:
        base = list(claude_cmd) if isinstance(claude_cmd, (list, tuple)) else [str(claude_cmd)]
    else:
        raw = os.environ.get("BOARD_CLAUDE", "").strip()
        if raw:
            try:
                base = shlex.split(raw) or ["claude"]
            except ValueError:
                base = raw.split() or ["claude"]
        else:
            base = ["claude"]
    return base + list(CLAUDE_POLL_ARGS)


def _kill_proc_group(proc):
    if proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            try:
                proc.kill()
            except OSError:
                pass
    for pipe in (proc.stdin, proc.stdout, proc.stderr):
        if pipe is not None:
            try:
                pipe.close()
            except (OSError, ValueError):
                pass
    try:
        proc.wait(timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        pass


def _copilot_poll_env(config_dir):
    env = {}
    for k, v in os.environ.items():
        if k.startswith("GIT_") or k == "NODE_OPTIONS":
            continue
        if k.startswith("COPILOT_") and k not in COPILOT_KEEP_ENV:
            continue
        env[k] = v
    env["COPILOT_HOME"] = norm_dir(config_dir)
    env["COPILOT_AUTO_UPDATE"] = "false"
    env["COPILOT_PLUGIN_DIR_ONLY"] = "true"
    return env


def _copilot_poll_argv(copilot_cmd=None, log_dir=None):
    if copilot_cmd:
        base = list(copilot_cmd) if isinstance(copilot_cmd, (list, tuple)) else [str(copilot_cmd)]
    else:
        raw = os.environ.get("BOARD_COPILOT", "").strip()
        if raw:
            try:
                base = shlex.split(raw) or ["copilot"]
            except ValueError:
                base = raw.split() or ["copilot"]
        else:
            base = ["copilot"]
    argv = base + list(COPILOT_POLL_ARGS)
    if log_dir:
        argv += ["--log-dir", log_dir]
    return argv


def _extract_lsp_frames(buf):
    """Extract Content-Length framed JSON-RPC dicts from BUF.

    Returns (messages, remaining_buf, frame_error_or_None).
    """
    msgs = []
    while buf:
        sep_idx = buf.find(b"\r\n\r\n")
        sep_len = 4
        alt_idx = buf.find(b"\n\n")
        if alt_idx != -1 and (sep_idx == -1 or alt_idx < sep_idx):
            sep_idx = alt_idx
            sep_len = 2
        if sep_idx == -1:
            if len(buf) > 4096:
                return msgs, buf, "unframed output before Content-Length header"
            break
        header_bytes = buf[:sep_idx]
        content_len = None
        for hline in header_bytes.split(b"\n"):
            hline = hline.rstrip(b"\r").strip()
            if not hline:
                continue
            if b":" not in hline:
                return msgs, buf, "malformed JSON-RPC header"
            hk, hv = hline.split(b":", 1)
            if hk.strip().lower() == b"content-length":
                try:
                    content_len = int(hv.strip().decode("ascii"))
                except (UnicodeDecodeError, ValueError):
                    return msgs, buf, "invalid Content-Length header"
        if content_len is None or content_len < 0 or content_len > COPILOT_RPC_MAX_BYTES:
            return msgs, buf, "missing or out-of-range Content-Length header"
        body_start = sep_idx + sep_len
        if len(buf) < body_start + content_len:
            break
        body = buf[body_start:body_start + content_len]
        buf = buf[body_start + content_len:]
        try:
            obj = json.loads(body.decode("utf-8", "replace"))
        except ValueError:
            return msgs, buf, "invalid JSON in JSON-RPC frame"
        if not isinstance(obj, dict):
            return msgs, buf, "non-object JSON-RPC frame"
        msgs.append(obj)
    return msgs, buf, None


def _detect_copilot_spend(obj, depth=0):
    """Return a short reason if a Copilot headless RPC message indicates model/credit spend."""
    if depth > 6 or not isinstance(obj, dict):
        return None
    method = obj.get("method")
    if isinstance(method, str) and method in ("assistant.message", "assistant.usage", "session.usage_record"):
        return "unexpected %s event during quota poll" % method
    ev_type = obj.get("type")
    if isinstance(ev_type, str) and ev_type in ("assistant.message", "assistant.usage", "session.usage_record"):
        return "unexpected %s payload during quota poll" % ev_type
    for k in ("totalNanoAiu", "totalPremiumRequestCost", "inputTokens", "outputTokens"):
        val = _finite_num(obj.get(k))
        if val is not None and val > 0:
            return "quota poll reported non-zero %s=%g" % (k, val)
    for sub in ("result", "params", "data", "usage"):
        if isinstance(obj.get(sub), dict):
            reason = _detect_copilot_spend(obj[sub], depth=depth + 1)
            if reason is not None:
                return reason
    return None


def parse_copilot_quota_response(rpc_msg, account=None):
    """Parse one JSON-RPC 2.0 response dict from Copilot's account.getQuota."""
    if not isinstance(rpc_msg, dict):
        return {
            "monthly": None, "model_turn": False, "model_turn_reason": None,
            "error": "missing account.getQuota response",
        }
    reason = _detect_copilot_spend(rpc_msg)
    if reason is not None:
        return {
            "monthly": None, "model_turn": True, "model_turn_reason": reason,
            "error": "model turn detected: %s" % reason,
        }
    err_obj = rpc_msg.get("error")
    if err_obj is not None:
        if isinstance(err_obj, dict):
            msg = err_obj.get("message") or str(err_obj.get("code") or "RPC error")
        else:
            msg = str(err_obj)
        return {
            "monthly": None, "model_turn": False, "model_turn_reason": None,
            "error": _sanitize_log_snippet(msg),
        }
    result = rpc_msg.get("result")
    if not isinstance(result, dict):
        return {
            "monthly": None, "model_turn": False, "model_turn_reason": None,
            "error": "account.getQuota response missing result object",
        }
    qs = result.get("quotaSnapshots")
    if qs is None:
        qs = result.get("quota_snapshots")
    wmo = parse_copilot_quota_snapshots(qs, account=account)
    if wmo is None:
        return {
            "monthly": None, "model_turn": False, "model_turn_reason": None,
            "error": "no usable monthly quota snapshot in account.getQuota response",
        }
    return {
        "monthly": wmo, "model_turn": False, "model_turn_reason": None,
        "error": None,
    }


def _run_copilot_quota(config_dir, timeout_secs=POLL_TIMEOUT_SECS, copilot_cmd=None):
    """Run zero-credit `copilot --headless --stdio` account.getQuota under COPILOT_HOME=CONFIG_DIR.

    Uses an empty temp cwd and temp --log-dir, keeps stdin open until the id=1 response arrives,
    then closes stdin cleanly and reaps the child process group.
    """
    env = _copilot_poll_env(config_dir)
    with tempfile.TemporaryDirectory(prefix="usage-poll-") as tmpdir:
        work_dir = os.path.join(tmpdir, "work")
        log_dir = os.path.join(tmpdir, "logs")
        os.mkdir(work_dir)
        os.mkdir(log_dir)
        argv = _copilot_poll_argv(copilot_cmd=copilot_cmd, log_dir=log_dir)
        try:
            proc = subprocess.Popen(
                argv, cwd=work_dir, env=env,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                start_new_session=True,
            )
        except OSError as exc:
            return {
                "rc": None, "stdout": "", "stderr": "", "rpc_msg": None,
                "timed_out": False, "enoent": (exc.errno == errno.ENOENT),
                "model_turn": False, "model_turn_reason": None,
                "error": _sanitize_log_snippet(str(exc)),
            }
        _ACTIVE_POLL_PROC[0] = proc
        if _POLL_INTERRUPTED[0]:
            _kill_proc_group(proc)
            _ACTIVE_POLL_PROC[0] = None
            return {
                "rc": None, "stdout": "", "stderr": "", "rpc_msg": None,
                "timed_out": False, "enoent": False,
                "model_turn": False, "model_turn_reason": None,
                "error": "interrupted by signal",
            }

        req_body = json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "account.getQuota", "params": {},
        }).encode("utf-8")
        wire = ("Content-Length: %d\r\n\r\n" % len(req_body)).encode("ascii") + req_body
        if proc.stdin is not None:
            try:
                proc.stdin.write(wire)
                proc.stdin.flush()
            except OSError:
                pass

        out_chunks = []
        err_chunks = []
        out_total = 0
        err_total = 0
        frame_buf = b""
        frame_err = None
        rpc_msg = None
        open_fds = {}
        if proc.stdout is not None:
            open_fds[proc.stdout.fileno()] = "out"
        if proc.stderr is not None:
            open_fds[proc.stderr.fileno()] = "err"
        deadline = time.monotonic() + float(timeout_secs)
        timed_out = False
        mt_reason = None
        killed_for_frame_err = False
        try:
            while open_fds:
                if _POLL_INTERRUPTED[0]:
                    _kill_proc_group(proc)
                    break
                rem = deadline - time.monotonic()
                if rem <= 0:
                    timed_out = True
                    _kill_proc_group(proc)
                    break
                try:
                    ready, _, _ = select.select(list(open_fds.keys()), [], [], min(0.25, rem))
                except (InterruptedError, OSError):
                    continue
                for fd in ready:
                    try:
                        chunk = os.read(fd, 65536)
                    except InterruptedError:
                        continue
                    except OSError:
                        chunk = b""
                    if not chunk:
                        open_fds.pop(fd, None)
                        continue
                    if open_fds.get(fd) == "out":
                        out_total += len(chunk)
                        if out_total > COPILOT_RPC_MAX_BYTES:
                            frame_err = "account.getQuota response exceeded %d bytes" % COPILOT_RPC_MAX_BYTES
                            killed_for_frame_err = True
                            _kill_proc_group(proc)
                            open_fds.clear()
                            break
                        out_chunks.append(chunk)
                        if frame_err is None:
                            frame_buf += chunk
                            msgs, frame_buf, f_err = _extract_lsp_frames(frame_buf)
                            if f_err is not None:
                                frame_err = f_err
                            for msg in msgs:
                                reason = _detect_copilot_spend(msg)
                                if reason is not None:
                                    mt_reason = reason
                                    _kill_proc_group(proc)
                                    open_fds.clear()
                                    break
                                if msg.get("id") == 1 and not isinstance(msg.get("id"), bool):
                                    rpc_msg = msg
                                    if proc.stdin is not None:
                                        try:
                                            proc.stdin.close()
                                        except OSError:
                                            pass
                                    open_fds.clear()
                                    break
                            if frame_err is not None and mt_reason is None and rpc_msg is None:
                                if proc.stdin is not None:
                                    try:
                                        proc.stdin.close()
                                    except OSError:
                                        pass
                                open_fds.clear()
                                break
                        if mt_reason is not None or rpc_msg is not None or frame_err is not None:
                            break
                    else:
                        if err_total < 65536:
                            err_chunks.append(chunk[:65536 - err_total])
                            err_total += len(chunk)
            if not timed_out and mt_reason is None and not _POLL_INTERRUPTED[0]:
                if proc.stdin is not None:
                    try:
                        proc.stdin.close()
                    except OSError:
                        pass
                if rpc_msg is not None or frame_err is not None:
                    wait_lim = min(2.0, max(0.1, deadline - time.monotonic()))
                else:
                    wait_lim = max(0.0, deadline - time.monotonic())
                try:
                    proc.wait(timeout=wait_lim)
                except subprocess.TimeoutExpired:
                    if rpc_msg is not None:
                        _kill_proc_group(proc)
                    elif frame_err is not None:
                        killed_for_frame_err = True
                        _kill_proc_group(proc)
                    else:
                        timed_out = True
                        _kill_proc_group(proc)
                # Drain any short stderr tail if the process exited cleanly/crashed on frame_err.
                if frame_err is not None and not killed_for_frame_err and proc.stderr is not None and err_total < 65536:
                    try:
                        tail_err = proc.stderr.read(65536 - err_total)
                        if tail_err:
                            err_chunks.append(tail_err)
                    except OSError:
                        pass
        finally:
            for pipe in (proc.stdin, proc.stdout, proc.stderr):
                if pipe is not None:
                    try:
                        pipe.close()
                    except (OSError, ValueError):
                        pass
            if proc.poll() is None:
                _kill_proc_group(proc)
            _ACTIVE_POLL_PROC[0] = None

        stdout_s = b"".join(out_chunks).decode("utf-8", "replace")
        stderr_s = b"".join(err_chunks).decode("utf-8", "replace")
        if mt_reason is not None:
            return {
                "rc": None, "stdout": stdout_s, "stderr": stderr_s, "rpc_msg": None,
                "timed_out": False, "enoent": False,
                "model_turn": True, "model_turn_reason": mt_reason,
                "error": "model turn detected: %s" % mt_reason,
            }
        if timed_out:
            return {
                "rc": None, "stdout": stdout_s, "stderr": stderr_s, "rpc_msg": None,
                "timed_out": True, "enoent": False,
                "model_turn": False, "model_turn_reason": None,
                "error": "timed out after %gs" % timeout_secs,
            }
        # Once a complete id=1 JSON-RPC response arrived, parse it regardless of shutdown exit code.
        if rpc_msg is not None:
            rc = 0
        elif killed_for_frame_err:
            rc = 0
        else:
            rc = proc.returncode
        return {
            "rc": rc, "stdout": stdout_s, "stderr": stderr_s, "rpc_msg": rpc_msg,
            "timed_out": False, "enoent": False,
            "model_turn": False, "model_turn_reason": None,
            "error": frame_err if (rpc_msg is None and frame_err is not None) else None,
        }


def _run_claude_usage(config_dir, timeout_secs=POLL_TIMEOUT_SECS, claude_cmd=None):
    """Run zero-token `claude -p "/usage"` under CONFIG_DIR in an empty temp folder.

    Streams stdout line-by-line and kills the process group immediately if any stream-json event
    indicates a model turn or non-zero token usage.
    """
    argv = _claude_poll_argv(claude_cmd=claude_cmd)
    env = _poll_env(config_dir)
    with tempfile.TemporaryDirectory(prefix="usage-poll-") as tmpdir:
        try:
            proc = subprocess.Popen(
                argv, cwd=tmpdir, env=env,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                start_new_session=True,
            )
        except OSError as exc:
            return {
                "rc": None, "stdout": "", "stderr": "",
                "timed_out": False, "enoent": (exc.errno == errno.ENOENT),
                "model_turn": False, "model_turn_reason": None,
                "error": _sanitize_log_snippet(str(exc)),
            }
        _ACTIVE_POLL_PROC[0] = proc
        if _POLL_INTERRUPTED[0]:
            _kill_proc_group(proc)
            _ACTIVE_POLL_PROC[0] = None
            return {
                "rc": None, "stdout": "", "stderr": "",
                "timed_out": False, "enoent": False,
                "model_turn": False, "model_turn_reason": None,
                "error": "interrupted by signal",
            }
        out_chunks = []
        err_chunks = []
        line_buf = b""
        open_fds = {}
        if proc.stdout is not None:
            open_fds[proc.stdout.fileno()] = "out"
        if proc.stderr is not None:
            open_fds[proc.stderr.fileno()] = "err"
        deadline = time.monotonic() + float(timeout_secs)
        timed_out = False
        mt_reason = None
        try:
            while open_fds:
                if _POLL_INTERRUPTED[0]:
                    _kill_proc_group(proc)
                    break
                rem = deadline - time.monotonic()
                if rem <= 0:
                    timed_out = True
                    _kill_proc_group(proc)
                    break
                try:
                    ready, _, _ = select.select(list(open_fds.keys()), [], [], min(0.25, rem))
                except (InterruptedError, OSError):
                    continue
                for fd in ready:
                    try:
                        chunk = os.read(fd, 65536)
                    except InterruptedError:
                        continue
                    except OSError:
                        chunk = b""
                    if not chunk:
                        open_fds.pop(fd, None)
                        continue
                    if open_fds.get(fd) == "out":
                        out_chunks.append(chunk)
                        line_buf += chunk
                        while b"\n" in line_buf:
                            raw_line, line_buf = line_buf.split(b"\n", 1)
                            s = raw_line.decode("utf-8", "replace").strip()
                            if s:
                                try:
                                    msg = json.loads(s)
                                except ValueError:
                                    msg = None
                                if isinstance(msg, dict):
                                    reason = _detect_model_turn(msg)
                                    if reason is not None:
                                        mt_reason = reason
                                        _kill_proc_group(proc)
                                        open_fds.clear()
                                        break
                        if mt_reason is not None:
                            break
                    else:
                        err_chunks.append(chunk)
            if not timed_out and mt_reason is None and not _POLL_INTERRUPTED[0]:
                rem = max(0.0, deadline - time.monotonic())
                try:
                    proc.wait(timeout=rem)
                except subprocess.TimeoutExpired:
                    timed_out = True
                    _kill_proc_group(proc)
        finally:
            for pipe in (proc.stdout, proc.stderr):
                if pipe is not None:
                    try:
                        pipe.close()
                    except (OSError, ValueError):
                        pass
            if proc.poll() is None:
                _kill_proc_group(proc)
            _ACTIVE_POLL_PROC[0] = None

        stdout_s = b"".join(out_chunks).decode("utf-8", "replace")
        stderr_s = b"".join(err_chunks).decode("utf-8", "replace")
        if mt_reason is not None:
            return {
                "rc": None, "stdout": stdout_s, "stderr": stderr_s,
                "timed_out": False, "enoent": False,
                "model_turn": True, "model_turn_reason": mt_reason,
                "error": "model turn detected: %s" % mt_reason,
            }
        if timed_out:
            return {
                "rc": None, "stdout": stdout_s, "stderr": stderr_s,
                "timed_out": True, "enoent": False,
                "model_turn": False, "model_turn_reason": None,
                "error": "timed out after %gs" % timeout_secs,
            }
        return {
            "rc": proc.returncode, "stdout": stdout_s, "stderr": stderr_s,
            "timed_out": False, "enoent": False,
            "model_turn": False, "model_turn_reason": None,
            "error": None,
        }


def _load_poll_state(state_dir):
    doc = read_json_dict(poll_state_path(state_dir))
    accs = doc.get("accounts")
    out = {}
    if isinstance(accs, dict):
        for k, v in accs.items():
            if isinstance(k, str) and isinstance(v, dict):
                out[k] = dict(v)
    res = {"accounts": out}
    halted = doc.get("halted")
    if isinstance(halted, dict) and halted.get("reason"):
        res["halted"] = dict(halted)
    return res


def _save_poll_state(state_dir, data):
    atomic_write_json(poll_state_path(state_dir), data, mode=0o600, indent=2)


def _append_poll_log(state_dir, message):
    lpath = poll_log_path(state_dir)
    line = _sanitize_log_snippet(message, limit=400) + "\n"
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_APPEND
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        fd = os.open(lpath, flags, 0o600)
        try:
            os.write(fd, line.encode("utf-8", "replace"))
        finally:
            os.close(fd)
        st = os.stat(lpath)
        if st.st_size > POLL_LOG_MAX_BYTES:
            with open(lpath, "r", encoding="utf-8", errors="replace") as fh:
                lines = fh.readlines()
            tail = "".join(lines[-POLL_LOG_KEEP_LINES:])
            atomic_write_bytes(lpath, tail.encode("utf-8", "replace"), mode=0o600)
    except OSError:
        pass


def _account_has_fresh_reading(acc, usage_entry, now_epoch, interval_secs):
    if not isinstance(usage_entry, dict):
        return False
    is_copilot = (acc.get("vendor") == "copilot")
    has_win = False
    for key, default_on in (("five_hour", not is_copilot), ("seven_day", not is_copilot), ("monthly", is_copilot)):
        if acc.get(key, default_on) and isinstance(usage_entry.get(key), dict) and _window_used_pct(usage_entry[key]) is not None:
            has_win = True
    if not has_win:
        return False
    updated_ep = parse_timestamp_epoch(usage_entry.get("updated_at"))
    if updated_ep is None or updated_ep < MIN_VALID_RESET_EPOCH:
        return False
    return (now_epoch - updated_ep) < interval_secs


def _attempt_in_cooldown(pentry, now_epoch, interval_secs):
    if not isinstance(pentry, dict):
        return False
    att_ep = parse_timestamp_epoch(pentry.get("last_attempt_at"))
    if att_ep is None or att_ep < MIN_VALID_RESET_EPOCH:
        return False
    delta = now_epoch - att_ep
    return -300.0 <= delta < interval_secs


def _format_poll_cmd_preview(config_dir, vendor="claude", claude_cmd=None, copilot_cmd=None):
    if vendor == "copilot":
        argv = _copilot_poll_argv(copilot_cmd=copilot_cmd)
        return "COPILOT_HOME=%s %s (account.getQuota)" % (
            shlex.quote(norm_dir(config_dir)),
            " ".join(shlex.quote(a) for a in argv),
        )
    argv = _claude_poll_argv(claude_cmd=claude_cmd)
    return "CLAUDE_CONFIG_DIR=%s %s" % (
        shlex.quote(norm_dir(config_dir)),
        " ".join(shlex.quote(a) for a in argv),
    )


def _format_window_brief(w5, w7, wmo=None):
    bits = []
    if isinstance(w5, dict):
        u5 = _window_used_int(w5)
        if u5 is not None:
            bits.append("5h=%d%%" % u5)
    if isinstance(w7, dict):
        u7 = _window_used_int(w7)
        if u7 is not None:
            bits.append("wk=%d%%" % u7)
    if isinstance(wmo, dict):
        umo = _window_used_int(wmo)
        if umo is not None:
            bits.append("mo=%d%%" % umo)
    return " ".join(bits) if bits else "no-windows"


def poll_accounts(state_dir, account_name=None, force=False, dry_run=False,
                  timeout_secs=POLL_TIMEOUT_SECS, interval_secs=POLL_INTERVAL_SECS,
                  now_epoch=None, claude_cmd=None, copilot_cmd=None):
    """Poll stale Claude and Copilot accounts in <state_dir>/usage-accounts.json.

    Uses `claude -p "/usage"` for Claude and passive session-state/*/events.jsonl (with zero-credit
    `copilot --headless --stdio` account.getQuota when stale) for Copilot. Enforces at most one
    poll per account per INTERVAL_SECS (default 30m), one account at a time under an exclusive
    non-blocking lock, zero model tokens/credits (aborts immediately with model_turn=True if
    unexpected spend appears), and logs failures without overwriting existing readings.
    """
    state = norm_dir(state_dir)
    if not os.path.isdir(state):
        raise ValueError("state folder does not exist: %s" % state)
    if isinstance(timeout_secs, bool) or not isinstance(timeout_secs, (int, float)) or not math.isfinite(timeout_secs) or timeout_secs <= 0:
        raise ValueError("--timeout must be a positive number")
    if isinstance(interval_secs, bool) or not isinstance(interval_secs, (int, float)) or not math.isfinite(interval_secs) or interval_secs < 0:
        raise ValueError("interval_secs must be non-negative")

    accounts = load_accounts(state)
    top_poll = load_poll_enabled(state)
    if account_name is not None:
        matched = next((a for a in accounts if a["name"] == account_name), None)
        if matched is None:
            raise ValueError("unknown account %r in %s" % (account_name, accounts_path(state)))
        if matched["vendor"] not in POLLABLE_VENDORS:
            raise ValueError(
                "only Claude and Copilot accounts are polled (%s is %s)"
                % (matched["name"], matched["vendor"])
            )

    lfd = None
    if not dry_run:
        try:
            ensure_state_git_exclude(state, dry_run=False)
        except OSError:
            pass
        lfd = _acquire_lock(poll_lock_path(state), wait_secs=0.0)
        if lfd is None:
            return {
                "locked": True, "dry_run": False, "halted": False, "halted_reason": None,
                "model_turn": False, "failed": False, "interrupted": False, "results": [],
            }

    results = []
    model_turn = False
    halted_flag = False
    halted_reason = None
    failed = False
    interrupted = False
    missing_vendors = set()
    try:
        # Re-read under lock so concurrent install/undo edits are honoured.
        accounts = load_accounts(state)
        top_poll = load_poll_enabled(state)
        targets = [a for a in accounts if a["name"] == account_name] if account_name is not None else list(accounts)
        pstate = _load_poll_state(state)

        halted_info = pstate.get("halted")
        if isinstance(halted_info, dict) and halted_info.get("reason") and not force:
            halted_flag = True
            halted_reason = _sanitize_log_snippet(halted_info["reason"])
            model_turn = True
            failed = True
            return {
                "locked": False, "dry_run": dry_run, "halted": True,
                "halted_reason": halted_reason, "model_turn": True,
                "failed": True, "interrupted": False, "results": [],
            }

        def _record_halt(acc_name, acc_vendor, stamp_s, done_s, prev_ok_s, err_msg):
            nonlocal model_turn, halted_flag, halted_reason, failed
            pstate["halted"] = {"reason": err_msg, "account": acc_name, "vendor": acc_vendor, "at": done_s}
            pstate["accounts"][acc_name] = {
                "last_attempt_at": stamp_s,
                "last_ok_at": prev_ok_s,
                "last_status": "model_turn",
                "last_error": err_msg,
            }
            for rem in accounts:
                if rem["name"] != acc_name and rem["vendor"] == acc_vendor:
                    rp = pstate["accounts"].get(rem["name"])
                    pstate["accounts"][rem["name"]] = {
                        "last_attempt_at": stamp_s,
                        "last_ok_at": rp.get("last_ok_at") if isinstance(rp, dict) else None,
                        "last_status": "aborted_model_turn",
                        "last_error": err_msg,
                    }
            _save_poll_state(state, pstate)
            _append_poll_log(state, "%s MODEL_TURN %s: %s (polling halted)" % (done_s, acc_name, err_msg))
            results.append({"name": acc_name, "status": "model_turn", "reason": err_msg})
            model_turn = True
            halted_flag = True
            halted_reason = err_msg
            failed = True

        def _record_err(acc_name, stamp_s, done_s, prev_ok_s, err_msg, st_kind="error"):
            nonlocal failed
            pstate["accounts"][acc_name] = {
                "last_attempt_at": stamp_s,
                "last_ok_at": prev_ok_s,
                "last_status": st_kind,
                "last_error": err_msg,
            }
            _save_poll_state(state, pstate)
            _append_poll_log(state, "%s %s %s: %s" % (done_s, st_kind, acc_name, err_msg))
            results.append({"name": acc_name, "status": st_kind, "reason": err_msg})
            failed = True

        for idx, acc in enumerate(targets):
            if _POLL_INTERRUPTED[0]:
                interrupted = True
                break
            name = acc["name"]
            vendor = acc["vendor"]
            is_copilot = (vendor == "copilot")
            now = time.time() if now_epoch is None else float(now_epoch)
            stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))

            if vendor not in POLLABLE_VENDORS:
                results.append({"name": name, "status": "skipped", "reason": "agy updates passively"})
                continue
            if vendor in missing_vendors:
                results.append({"name": name, "status": "skipped", "reason": "cooldown"})
                continue
            has_any_win = (
                acc.get("five_hour", not is_copilot)
                or acc.get("seven_day", not is_copilot)
                or acc.get("monthly", is_copilot)
            )
            if not has_any_win:
                results.append({"name": name, "status": "skipped", "reason": "all windows disabled"})
                continue
            poll_allowed = bool(top_poll and acc.get("poll", True))
            if not poll_allowed and not (force and account_name is not None):
                reason = "polling disabled in usage-accounts.json"
                results.append({"name": name, "status": "skipped", "reason": reason})
                continue

            udoc = read_json_dict(usage_path(state))
            raw_u = udoc.get("accounts") if isinstance(udoc.get("accounts"), list) else []
            u_entry = next((e for e in raw_u if isinstance(e, dict) and e.get("name") == name), None)
            if not force and _account_has_fresh_reading(acc, u_entry, now, interval_secs):
                results.append({"name": name, "status": "skipped", "reason": "fresh"})
                continue

            cfg = acc["config_dir"]
            if is_copilot and acc.get("monthly", True) and not force and os.path.isdir(cfg):
                snap = read_copilot_session_quota(cfg, account=acc, now_epoch=now)
                if snap is not None and (now - snap["updated_epoch"]) < interval_secs:
                    if dry_run:
                        results.append({"name": name, "status": "skipped", "reason": "fresh session snapshot"})
                        continue
                    write_res = record_polled_usage(
                        state, name, None, None, now_epoch=now,
                        wmo=snap["monthly"], source="session", updated_at=snap["updated_at"],
                    )
                    brief = _format_window_brief(None, None, wmo=snap["monthly"])
                    if write_res == "written":
                        _append_poll_log(state, "%s session %s: %s" % (stamp, name, brief))
                        results.append({"name": name, "status": "session", "monthly": snap["monthly"], "summary": brief})
                        continue
                    if write_res == "superseded":
                        results.append({"name": name, "status": "skipped", "reason": "fresh"})
                        continue
                    results.append({"name": name, "status": "skipped", "reason": "usage.json busy (%s)" % write_res})
                    continue

            p_entry = pstate["accounts"].get(name)
            if not force and _attempt_in_cooldown(p_entry, now, interval_secs):
                results.append({"name": name, "status": "skipped", "reason": "cooldown"})
                continue

            if not os.path.isdir(cfg):
                msg = _sanitize_log_snippet("config folder does not exist: %s" % cfg)
                if not dry_run:
                    _record_err(name, stamp, stamp, p_entry.get("last_ok_at") if isinstance(p_entry, dict) else None, msg)
                else:
                    results.append({"name": name, "status": "skipped", "reason": msg})
                continue

            cmd_preview = _format_poll_cmd_preview(cfg, vendor=vendor, claude_cmd=claude_cmd, copilot_cmd=copilot_cmd)
            if dry_run:
                results.append({"name": name, "status": "would_poll", "command": cmd_preview})
                continue

            # Persist attempt timestamp BEFORE invoking CLI so crashes/kills never cause retry loops.
            prev_ok = p_entry.get("last_ok_at") if isinstance(p_entry, dict) else None
            pstate["accounts"][name] = {
                "last_attempt_at": stamp,
                "last_ok_at": prev_ok,
                "last_status": "running",
                "last_error": None,
            }
            _save_poll_state(state, pstate)

            poll_started = now
            if is_copilot:
                run_res = _run_copilot_quota(cfg, timeout_secs=timeout_secs, copilot_cmd=copilot_cmd)
            else:
                run_res = _run_claude_usage(cfg, timeout_secs=timeout_secs, claude_cmd=claude_cmd)
            done_now = time.time() if now_epoch is None else float(now_epoch)
            done_stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(done_now))

            if run_res.get("model_turn"):
                _record_halt(name, vendor, stamp, done_stamp, prev_ok, _sanitize_log_snippet(run_res["error"]))
                break

            if _POLL_INTERRUPTED[0]:
                interrupted = True
                pstate["accounts"][name] = {
                    "last_attempt_at": stamp,
                    "last_ok_at": prev_ok,
                    "last_status": "interrupted",
                    "last_error": "interrupted by signal",
                }
                _save_poll_state(state, pstate)
                _append_poll_log(state, "%s interrupted %s" % (done_stamp, name))
                results.append({"name": name, "status": "interrupted", "reason": "interrupted by signal"})
                break

            if run_res["enoent"]:
                err = _sanitize_log_snippet("%s binary not found: %s" % (vendor, run_res["error"]))
                pstate["accounts"][name] = {
                    "last_attempt_at": stamp,
                    "last_ok_at": prev_ok,
                    "last_status": "error",
                    "last_error": err,
                }
                # Put remaining eligible stale accounts of the same vendor into cooldown so board_view won't loop.
                for rem in targets[idx + 1:]:
                    if rem["vendor"] == vendor and top_poll and rem.get("poll", True):
                        rp = pstate["accounts"].get(rem["name"])
                        pstate["accounts"][rem["name"]] = {
                            "last_attempt_at": stamp,
                            "last_ok_at": rp.get("last_ok_at") if isinstance(rp, dict) else None,
                            "last_status": "error",
                            "last_error": err,
                        }
                _save_poll_state(state, pstate)
                _append_poll_log(state, "%s error %s: %s" % (done_stamp, name, err))
                results.append({"name": name, "status": "error", "reason": err})
                failed = True
                missing_vendors.add(vendor)
                continue

            if run_res["timed_out"]:
                _record_err(name, stamp, done_stamp, prev_ok, _sanitize_log_snippet(run_res["error"]), st_kind="timeout")
                continue

            if is_copilot:
                parsed = (
                    parse_copilot_quota_response(run_res.get("rpc_msg"), account=acc)
                    if run_res.get("rpc_msg") is not None else None
                )
            else:
                parsed = parse_claude_poll_output(run_res["stdout"])

            if parsed is not None and parsed["model_turn"]:
                _record_halt(name, vendor, stamp, done_stamp, prev_ok, _sanitize_log_snippet(parsed["error"]))
                break

            if run_res["rc"] is None:
                err = _sanitize_log_snippet(
                    "failed to start %s: %s" % (vendor, run_res.get("error") or "unknown error")
                )
                _record_err(name, stamp, done_stamp, prev_ok, err)
                continue

            if run_res["rc"] != 0:
                detail = _sanitize_log_snippet(run_res["stderr"] or run_res["stdout"])
                err = "%s exited %d%s" % (vendor, run_res["rc"], (": " + detail) if detail else "")
                _record_err(name, stamp, done_stamp, prev_ok, err)
                continue

            if parsed is None:
                err = _sanitize_log_snippet(run_res.get("error") or "missing account.getQuota response")
                _record_err(name, stamp, done_stamp, prev_ok, err)
                continue

            if parsed["error"]:
                _record_err(name, stamp, done_stamp, prev_ok, _sanitize_log_snippet(parsed["error"]))
                continue

            w5 = parsed.get("five_hour") if acc.get("five_hour", not is_copilot) else None
            w7 = parsed.get("seven_day") if acc.get("seven_day", not is_copilot) else None
            wmo = parsed.get("monthly") if acc.get("monthly", is_copilot) else None
            if w5 is None and w7 is None and wmo is None:
                err = (
                    "no usable monthly quota snapshot in account.getQuota response"
                    if is_copilot else "no usable rate-limit windows in /usage output"
                )
                _record_err(name, stamp, done_stamp, prev_ok, err)
                continue

            write_res = record_polled_usage(
                state, name, w5, w7, now_epoch=done_now, poll_started_epoch=poll_started, wmo=wmo,
            )
            brief = _format_window_brief(w5, w7, wmo=wmo)
            if write_res in ("written", "superseded"):
                cur_halted = pstate.get("halted")
                if isinstance(cur_halted, dict):
                    halted_vend = cur_halted.get("vendor") or "claude"
                    has_halted_vend = any(a["vendor"] == halted_vend for a in accounts)
                    if halted_vend == vendor or (force and account_name is None and not has_halted_vend):
                        pstate.pop("halted", None)
                if write_res == "written":
                    pstate["accounts"][name] = {
                        "last_attempt_at": stamp,
                        "last_ok_at": done_stamp,
                        "last_status": "ok",
                        "last_error": None,
                    }
                    _save_poll_state(state, pstate)
                    _append_poll_log(state, "%s ok %s: %s" % (done_stamp, name, brief))
                    res_item = {"name": name, "status": "ok", "summary": brief}
                    if is_copilot:
                        res_item["monthly"] = wmo
                    else:
                        res_item["five_hour"] = w5
                        res_item["seven_day"] = w7
                    results.append(res_item)
                else:
                    pstate["accounts"][name] = {
                        "last_attempt_at": stamp,
                        "last_ok_at": done_stamp,
                        "last_status": "superseded",
                        "last_error": None,
                    }
                    _save_poll_state(state, pstate)
                    _append_poll_log(state, "%s superseded %s (fresher reading wrote first)" % (done_stamp, name))
                    results.append({"name": name, "status": "superseded", "reason": "live reading is fresher"})
            else:
                _record_err(name, stamp, done_stamp, prev_ok, "usage.json write failed (%s)" % write_res)
    finally:
        if lfd is not None:
            try:
                fcntl.flock(lfd, fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                os.close(lfd)
            except OSError:
                pass

    return {
        "locked": False,
        "dry_run": dry_run,
        "halted": halted_flag,
        "halted_reason": halted_reason,
        "model_turn": model_turn,
        "failed": failed,
        "interrupted": interrupted,
        "results": results,
    }


# ── Wrapper command formatting & safe unwrapping ──────────────────────────────


def _has_unquoted_shell_meta(cmd):
    """True when CMD has unquoted shell meta/glob/comment chars or unsafe double-quote escapes."""
    in_sq = False
    in_dq = False
    escaped = False
    for idx, ch in enumerate(cmd):
        if escaped:
            escaped = False
            continue
        if in_sq:
            if ch == "'":
                in_sq = False
            continue
        if in_dq:
            if ch == "\\":
                nxt = cmd[idx + 1] if idx + 1 < len(cmd) else ""
                if nxt not in ('"', "\\"):
                    return True
                escaped = True
            elif ch == '"':
                in_dq = False
            elif ch in ("$", "`"):
                return True
            continue
        if ch == "\\":
            nxt = cmd[idx + 1] if idx + 1 < len(cmd) else ""
            if nxt in ("\n", "\r"):
                return True
            escaped = True
        elif ch == "'":
            in_sq = True
        elif ch == '"':
            in_dq = True
        elif ch in (";", "|", "&", "<", ">", "`", "$", "(", ")", "\n", "\r", "#", "*", "?", "[", "]", "~"):
            return True
    return in_sq or in_dq or escaped


def format_wrapper_command(state_dir, vendor, config_dir=None, then=None, kit_dir=None, python_exe=None):
    """Format the shell command string that wraps an account's statusLine with bin/usage-status.

    Defaults to `python3` (never baking a transient venv's sys.executable into persistent settings).
    For Claude accounts, --config-dir is omitted so a shared symlinked settings.json resolves the
    account dynamically from CLAUDE_CONFIG_DIR (default ~/.claude) at runtime.
    """
    py = python_exe or "python3"
    argv = [py, wrapper_script_path(kit_dir), "--state", norm_dir(state_dir)]
    if vendor == "agy" and config_dir:
        argv += ["--config-dir", norm_dir(config_dir)]
    argv += ["--vendor", vendor]
    if then:
        argv += ["--then", then]
    return " ".join(shlex.quote(a) for a in argv)


def parse_wrapper_command(cmd, expected_script=None):
    """Parse a bin/usage-status wrapper command string, or return None if CMD is not one."""
    if not isinstance(cmd, str) or not cmd.strip():
        return None
    if _has_unquoted_shell_meta(cmd):
        return None
    try:
        toks = shlex.split(cmd, comments=False, posix=True)
    except ValueError:
        return None
    if not toks or "=" in toks[0]:
        return None
    if os.path.basename(toks[0]) == "usage-status":
        python_tok, script, idx = None, toks[0], 1
    elif len(toks) >= 2 and _PYTHON_EXE_RE.match(os.path.basename(toks[0])) and os.path.basename(toks[1]) == "usage-status":
        python_tok, script, idx = toks[0], toks[1], 2
    else:
        return None
    if expected_script is not None:
        try:
            if os.path.realpath(script) != os.path.realpath(expected_script):
                return None
        except OSError:
            return None
    parsed = {"python": python_tok, "script": script, "state": None, "config_dir": None, "vendor": None, "then": None}
    seen = set()
    i = idx
    while i < len(toks):
        flag = toks[i]
        if flag not in ("--state", "--config-dir", "--vendor", "--then") or flag in seen or i + 1 >= len(toks):
            return None
        seen.add(flag)
        val = toks[i + 1]
        key = flag[2:].replace("-", "_")
        parsed[key] = val
        i += 2
    if not parsed["state"] or parsed["vendor"] not in STATUS_LINE_VENDORS:
        return None
    return parsed


# ── State-folder git exclude & usage.json cleanup helpers ─────────────────────


def _resolve_git_common_dir(repo_dir):
    dot_git = os.path.join(os.path.abspath(repo_dir), ".git")
    git_dir = None
    if os.path.isdir(dot_git):
        git_dir = dot_git
    elif os.path.isfile(dot_git):
        try:
            with open(dot_git, "r", encoding="utf-8", errors="replace") as fh:
                first = fh.readline().strip()
            if first.startswith("gitdir:"):
                target = first[len("gitdir:"):].strip()
                if target:
                    git_dir = target if os.path.isabs(target) else os.path.normpath(os.path.join(repo_dir, target))
        except OSError:
            return None
    if not git_dir or not os.path.isdir(git_dir):
        return None
    commondir_file = os.path.join(git_dir, "commondir")
    if os.path.isfile(commondir_file):
        try:
            with open(commondir_file, "r", encoding="utf-8", errors="replace") as fh:
                rel = fh.readline().strip()
            if rel:
                common = rel if os.path.isabs(rel) else os.path.normpath(os.path.join(git_dir, rel))
                if os.path.isdir(common):
                    return common
        except OSError:
            pass
    return git_dir


def ensure_state_git_exclude(state_dir, dry_run=False):
    """Ensure usage files and temp files are excluded in the state folder's git repo."""
    git_dir = _resolve_git_common_dir(state_dir)
    if not git_dir:
        return []
    exclude_file = os.path.join(git_dir, "info", "exclude")
    existing_lines = []
    file_mode = 0o644
    if os.path.isfile(exclude_file):
        try:
            file_mode = os.stat(exclude_file).st_mode & 0o777
            with open(exclude_file, "r", encoding="utf-8", errors="replace") as fh:
                existing_lines = [line.rstrip("\r\n") for line in fh]
        except OSError:
            return []
    present = set(line.strip() for line in existing_lines)
    to_add = [entry for entry in EXCLUDE_ENTRIES if entry not in present]
    if not to_add or dry_run:
        return to_add
    os.makedirs(os.path.dirname(exclude_file), exist_ok=True)
    new_lines = list(existing_lines) + to_add
    raw = ("\n".join(new_lines) + "\n").encode("utf-8")
    atomic_write_bytes(exclude_file, raw, mode=file_mode)
    return to_add


def _mutate_usage_json(state_dir, mutator):
    """Run MUTATOR(accounts_list) -> (new_list, changed) under lock on <state_dir>/usage.json.

    Returns 'updated', 'unchanged', or 'locked'.
    """
    upath = usage_path(state_dir)
    if not os.path.isfile(upath):
        return "unchanged"
    lfd = _acquire_lock(lock_path(state_dir), wait_secs=1.0)
    if lfd is None:
        return "locked"
    try:
        doc = read_json_dict(upath)
        raw_list = doc.get("accounts")
        if not isinstance(raw_list, list):
            return "unchanged"
        new_list, changed = mutator(list(raw_list))
        if not changed:
            return "unchanged"
        atomic_write_json(upath, {"accounts": new_list}, indent=2)
        return "updated"
    finally:
        try:
            fcntl.flock(lfd, fcntl.LOCK_UN)
        except OSError:
            pass
        try:
            os.close(lfd)
        except OSError:
            pass


# ── Settings file inspection, install, and undo ───────────────────────────────


def infer_vendor(config_dir):
    norm = norm_dir(config_dir)
    base = os.path.basename(norm).lower()
    parent_base = os.path.basename(os.path.dirname(norm)).lower()
    if "copilot" in base:
        return "copilot"
    if "antigravity" in base or ".gemini" in (base, parent_base):
        return "agy"
    return "claude"


def _settings_looks_wrapped(config_dir):
    """True when CONFIG_DIR holds a usage-status wrapped settings.json or its backup (best-effort)."""
    try:
        _sp, real, _is_link = _resolve_settings_target(config_dir)
    except ValueError:
        return False
    if os.path.exists(real + BACKUP_SUFFIX):
        return True
    try:
        data, _, _ = _read_settings_strict(real)
    except (ValueError, OSError):
        return False
    sl = data.get("statusLine")
    return (
        isinstance(sl, dict)
        and sl.get("type") == "command"
        and isinstance(sl.get("command"), str)
        and parse_wrapper_command(sl["command"]) is not None
    )


def _resolve_settings_target(config_dir):
    """Return (settings_path, real_settings_path, is_symlink) or raise ValueError on unsafe link."""
    cfg = norm_dir(config_dir)
    spath = os.path.join(cfg, "settings.json")
    is_link = os.path.islink(spath)
    if is_link:
        real = os.path.realpath(spath)
        if not os.path.exists(real):
            raise ValueError("settings.json is a dangling symlink (%s -> %s)" % (spath, real))
        if not os.path.isfile(real):
            raise ValueError("settings.json symlink target is not a regular file: %s" % real)
        return spath, real, True
    if os.path.exists(spath) and not os.path.isfile(spath):
        raise ValueError("settings.json exists but is not a regular file: %s" % spath)
    return spath, os.path.abspath(spath), False


def _read_settings_strict(path):
    """Read existing settings.json as (dict, raw_bytes, file_mode), or ({}, None, None) if missing."""
    if not os.path.exists(path):
        return {}, None, None
    st = os.stat(path)
    if not stat.S_ISREG(st.st_mode):
        raise ValueError("not a regular file: %s" % path)
    with open(path, "rb") as fh:
        raw = fh.read()
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ValueError("invalid JSON in %s: %s" % (path, exc))
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object in %s" % path)
    return data, raw, (st.st_mode & 0o777)


def _strip_status_line(doc):
    return {k: v for k, v in doc.items() if k != "statusLine"}


def install_account(state_dir, config_dir, name, vendor=None, five_hour=True, quota_prefix=None,
                    poll=None, dry_run=False, kit_dir=None, python_exe=None):
    """Wrap an account's settings.json statusLine (Claude/agy) and register it in <state>/usage-accounts.json."""
    state = norm_dir(state_dir)
    if not os.path.isdir(state):
        raise ValueError("state folder does not exist: %s" % state)
    cfg = norm_dir(config_dir)
    if not os.path.isdir(cfg):
        raise ValueError("config folder does not exist: %s" % cfg)
    label = _clean_label(name)
    if not label:
        raise ValueError("account --name must be non-empty plain text without control characters or edge spaces")
    vend = vendor or infer_vendor(cfg)
    if vend not in VALID_VENDORS:
        raise ValueError("unknown --vendor %r (expected claude, agy, or copilot)" % (vend,))
    if poll is True and vend not in POLLABLE_VENDORS:
        raise ValueError("--poll is only supported for Claude and Copilot accounts (agy updates passively)")
    if quota_prefix is not None:
        if vend == "copilot":
            raise ValueError("--quota-prefix is not supported for Copilot accounts")
        quota_prefix = _clean_label(quota_prefix)
        if not quota_prefix:
            raise ValueError("--quota-prefix must be non-empty plain text")
    if vend == "copilot" and five_hour is False:
        raise ValueError("--no-five-hour / --weekly-only is not applicable to Copilot accounts (monthly quota only)")

    accounts = load_accounts(state)
    old_acc = None
    for acc in accounts:
        if acc["name"] == label and not same_dir(acc["config_dir"], cfg):
            raise ValueError(
                "account name %r is already registered for %s (cannot also assign to %s)"
                % (label, acc["config_dir"], cfg)
            )
        if same_dir(acc["config_dir"], cfg):
            old_acc = acc
    old_name = old_acc["name"] if old_acc else None

    if vend == "copilot":
        refused = locale_refusal(state, cfg)
        if refused:
            raise ValueError(refused)
        if _settings_looks_wrapped(cfg):
            raise ValueError(
                "settings.json in %s is wrapped by usage-status; run `usage.py undo` first before registering as copilot"
                % cfg
            )
        if poll is not None:
            poll_val = bool(poll)
        elif old_acc is not None:
            poll_val = bool(old_acc.get("poll", True))
        else:
            poll_val = True
        new_entry = {
            "name": label,
            "vendor": "copilot",
            "config_dir": cfg,
            "five_hour": False,
            "seven_day": False,
            "monthly": bool(old_acc.get("monthly", True)) if old_acc else True,
            "poll": poll_val,
        }
        if old_acc and old_acc.get("monthly_bucket"):
            new_entry["monthly_bucket"] = old_acc["monthly_bucket"]
        updated_accounts = []
        replaced = False
        for acc in accounts:
            if same_dir(acc["config_dir"], cfg):
                updated_accounts.append(new_entry)
                replaced = True
            else:
                updated_accounts.append(acc)
        if not replaced:
            updated_accounts.append(new_entry)
        notes = [
            "settings.json not modified (Copilot reads session files and polls via account.getQuota)"
        ]
        excluded = ensure_state_git_exclude(state, dry_run=dry_run)
        if excluded:
            notes.append("git exclude added: %s" % ", ".join(excluded))
        if not dry_run:
            save_accounts(state, updated_accounts)
            if old_name and old_name != label:
                def _rename_cop(items):
                    changed = False
                    out = []
                    for it in items:
                        if isinstance(it, dict) and it.get("name") == old_name:
                            cp = dict(it)
                            cp["name"] = label
                            if "five_hour" in cp or "seven_day" in cp or "monthly" in cp:
                                out.append(cp)
                            changed = True
                        else:
                            out.append(it)
                    return out, changed
                if _mutate_usage_json(state, _rename_cop) == "locked":
                    notes.append("usage.json was busy; rename will apply on next refresh")
        return {
            "name": label,
            "vendor": vend,
            "config_dir": cfg,
            "settings": None,
            "backup": None,
            "wrapped_command": None,
            "orig_command": None,
            "five_hour": False,
            "monthly": new_entry["monthly"],
            "poll": poll_val,
            "settings_changed": False,
            "dry_run": dry_run,
            "notes": notes,
        }

    spath, real_settings, is_link = _resolve_settings_target(cfg)
    refused = locale_refusal(wrapper_script_path(kit_dir), state, cfg, real_settings, python_exe)
    if refused:
        raise ValueError(refused)
    backup_path = real_settings + BACKUP_SUFFIX
    if os.path.islink(backup_path):
        raise ValueError("backup path is a symlink (refusing to touch): %s" % backup_path)

    settings_data, raw_bytes, file_mode = _read_settings_strict(real_settings)
    cur_sl = settings_data.get("statusLine")
    already_wrapped = False
    if cur_sl is None:
        orig_then = None
        new_sl = {"type": "command"}
        if vend == "agy":
            new_sl["stack_with_default"] = True
    elif isinstance(cur_sl, dict) and cur_sl.get("type") == "command" and isinstance(cur_sl.get("command"), str):
        parsed = parse_wrapper_command(cur_sl["command"])
        if parsed is not None:
            already_wrapped = True
            orig_then = parsed["then"]
        else:
            orig_then = cur_sl["command"].strip() or None
        new_sl = dict(cur_sl)
    else:
        raise ValueError("unsupported statusLine in %s (expected type='command' or absent)" % real_settings)

    wrapped_cmd = format_wrapper_command(
        state, vend, config_dir=(cfg if vend == "agy" else None),
        then=orig_then, kit_dir=kit_dir, python_exe=python_exe,
    )
    new_sl["command"] = wrapped_cmd
    new_settings = dict(settings_data)
    new_settings["statusLine"] = new_sl

    settings_changed = (settings_data != new_settings) or (raw_bytes is None)
    # Never copy an already-wrapped file into .usage-backup.
    need_backup = (raw_bytes is not None) and (not already_wrapped)

    if vend == "claude":
        if poll is not None:
            poll_val = bool(poll)
        elif old_acc is not None:
            poll_val = bool(old_acc.get("poll", True))
        else:
            poll_val = True
    else:
        poll_val = False

    new_entry = {
        "name": label,
        "vendor": vend,
        "config_dir": cfg,
        "five_hour": bool(five_hour),
        "seven_day": bool(old_acc.get("seven_day", True)) if old_acc else True,
        "monthly": bool(old_acc.get("monthly", False)) if old_acc else False,
        "poll": poll_val,
    }
    if old_acc:
        for opt in ("quota_prefix", "five_hour_bucket", "seven_day_bucket", "monthly_bucket"):
            if old_acc.get(opt):
                new_entry[opt] = old_acc[opt]
    if quota_prefix:
        new_entry["quota_prefix"] = quota_prefix

    updated_accounts = []
    replaced = False
    for acc in accounts:
        if same_dir(acc["config_dir"], cfg):
            updated_accounts.append(new_entry)
            replaced = True
        else:
            updated_accounts.append(acc)
    if not replaced:
        updated_accounts.append(new_entry)

    notes = []
    if is_link:
        notes.append("settings.json is a symlink to %s (kept symlink intact)" % real_settings)
    if need_backup:
        notes.append("backup: %s" % backup_path)
    elif os.path.exists(backup_path):
        notes.append("backup kept: %s" % backup_path)
    if settings_changed:
        notes.append("wrapped statusLine in %s" % real_settings)
    else:
        notes.append("statusLine already wrapped in %s" % real_settings)

    excluded = ensure_state_git_exclude(state, dry_run=dry_run)
    if excluded:
        notes.append("git exclude added: %s" % ", ".join(excluded))

    if not dry_run:
        if need_backup:
            atomic_write_bytes(backup_path, raw_bytes, mode=file_mode)
        if settings_changed:
            atomic_write_json(real_settings, new_settings, mode=file_mode, indent=2,
                              sort_keys=False, ensure_ascii=False)
        save_accounts(state, updated_accounts)
        # Keep existing usage.json in sync if renamed or switched to weekly-only.
        if old_name and old_name != label:
            def _rename(items):
                changed = False
                out = []
                for it in items:
                    if isinstance(it, dict) and it.get("name") == old_name:
                        cp = dict(it)
                        cp["name"] = label
                        if not five_hour and "five_hour" in cp:
                            del cp["five_hour"]
                        if "five_hour" in cp or "seven_day" in cp or "monthly" in cp:
                            out.append(cp)
                        changed = True
                    else:
                        out.append(it)
                return out, changed
            if _mutate_usage_json(state, _rename) == "locked":
                notes.append("usage.json was busy; rename will apply on next refresh")
        elif not five_hour:
            def _strip_5h(items):
                changed = False
                out = []
                for it in items:
                    if isinstance(it, dict) and it.get("name") == label and "five_hour" in it:
                        cp = dict(it)
                        del cp["five_hour"]
                        if "seven_day" in cp or "monthly" in cp:
                            out.append(cp)
                        changed = True
                    else:
                        out.append(it)
                return out, changed
            if _mutate_usage_json(state, _strip_5h) == "locked":
                notes.append("usage.json was busy; five_hour will clear on next refresh")

    return {
        "name": label,
        "vendor": vend,
        "config_dir": cfg,
        "settings": real_settings,
        "backup": backup_path if (need_backup or os.path.exists(backup_path)) else None,
        "wrapped_command": wrapped_cmd,
        "orig_command": orig_then,
        "five_hour": bool(five_hour),
        "poll": poll_val,
        "settings_changed": settings_changed,
        "dry_run": dry_run,
        "notes": notes,
    }


def _accounts_sharing_settings(accounts, real_settings, exclude_cfgs):
    target_real = os.path.realpath(real_settings)
    sharing = []
    for acc in accounts:
        if any(same_dir(acc["config_dir"], ex) for ex in exclude_cfgs):
            continue
        other_sp = os.path.join(norm_dir(acc["config_dir"]), "settings.json")
        try:
            if os.path.exists(other_sp) and os.path.realpath(other_sp) == target_real:
                sharing.append(acc["name"])
        except OSError:
            continue
    return sharing


def _unregister_from_state(state, remaining, removed_names, notes, dry_run):
    if not (state and os.path.isdir(state) and removed_names):
        return
    notes.append("unregistered from %s: %s" % (accounts_path(state), ", ".join(removed_names)))
    if dry_run:
        return
    save_accounts(state, remaining)
    drop = set(removed_names)

    def _drop(items):
        kept = [it for it in items if not (isinstance(it, dict) and it.get("name") in drop)]
        return kept, len(kept) != len(items)

    if _mutate_usage_json(state, _drop) == "locked":
        notes.append("usage.json was busy; stale entry was not removed")


def undo_account(config_dir, state_dir=None, keep_account=False, force=False,
                 restore_backup=False, dry_run=False, _also_removing=None):
    """Restore an account's settings.json (Claude/agy) and unregister it from usage-accounts.json."""
    cfg = norm_dir(config_dir)
    if not os.path.isdir(cfg):
        raise ValueError("config folder does not exist: %s" % cfg)

    state_hint = norm_dir(state_dir) if state_dir else None
    hint_accounts = load_accounts(state_hint) if (state_hint and os.path.isdir(state_hint)) else []
    matched_hint = [a for a in hint_accounts if same_dir(a["config_dir"], cfg)]
    is_copilot_dir = (
        (matched_hint and all(a["vendor"] == "copilot" for a in matched_hint))
        or (not matched_hint and infer_vendor(cfg) == "copilot" and not _settings_looks_wrapped(cfg))
    )
    if is_copilot_dir:
        notes = ["settings.json not modified for copilot"]
        removed_names = [a["name"] for a in matched_hint]
        remaining = [a for a in hint_accounts if not same_dir(a["config_dir"], cfg)]
        if not keep_account:
            if state_hint is None:
                notes.append("no --state given for copilot account: pass --state DIR to unregister from usage-accounts.json")
            else:
                _unregister_from_state(state_hint, remaining, removed_names, notes, dry_run)
        return {
            "config_dir": cfg,
            "settings": None,
            "restored": False,
            "removed_accounts": removed_names if (not keep_account and state_hint is not None) else [],
            "dry_run": dry_run,
            "notes": notes,
        }

    spath, real_settings, is_link = _resolve_settings_target(cfg)
    backup_path = real_settings + BACKUP_SUFFIX
    if os.path.islink(backup_path):
        raise ValueError("backup path is a symlink (refusing to touch): %s" % backup_path)

    settings_data, raw_bytes, file_mode = _read_settings_strict(real_settings)
    cur_sl = settings_data.get("statusLine")
    parsed = None
    if isinstance(cur_sl, dict) and cur_sl.get("type") == "command" and isinstance(cur_sl.get("command"), str):
        parsed = parse_wrapper_command(cur_sl["command"])

    state = norm_dir(state_dir) if state_dir else (norm_dir(parsed["state"]) if parsed else None)
    accounts = load_accounts(state) if (state and os.path.isdir(state)) else []
    removed_names = [a["name"] for a in accounts if same_dir(a["config_dir"], cfg)]
    remaining = [a for a in accounts if not same_dir(a["config_dir"], cfg)]

    notes = []
    if is_link:
        notes.append("settings.json is a symlink to %s (kept symlink intact)" % real_settings)

    # Always check other accounts sharing real_settings; only --force overrides it.
    exclude_cfgs = [cfg] + list(_also_removing or [])
    sharing = _accounts_sharing_settings(remaining, real_settings, exclude_cfgs)

    restored = False
    if sharing and not force:
        notes.append(
            "kept shared %s wrapped because %s still uses it"
            % (real_settings, ", ".join(sharing))
        )
    else:
        has_backup = os.path.isfile(backup_path)
        if parsed is None and not has_backup:
            notes.append("settings.json is not wrapped and no backup exists: nothing to restore")
        elif parsed is None and has_backup and not restore_backup:
            notes.append(
                "settings.json is no longer wrapped by usage-status; kept current %s and left %s "
                "(pass --restore-backup to restore it)" % (real_settings, backup_path)
            )
        elif has_backup:
            # Validate backup and finish restoring real_settings BEFORE unregistering from state.
            backup_data, backup_raw, backup_mode = _read_settings_strict(backup_path)
            mode = file_mode if file_mode is not None else backup_mode
            if restore_backup or _strip_status_line(settings_data) == _strip_status_line(backup_data):
                notes.append("restored %s from %s" % (real_settings, backup_path))
                if not dry_run:
                    atomic_write_bytes(real_settings, backup_raw, mode=mode)
                    os.unlink(backup_path)
            else:
                merged = dict(settings_data)
                if "statusLine" in backup_data:
                    merged["statusLine"] = backup_data["statusLine"]
                else:
                    merged.pop("statusLine", None)
                notes.append(
                    "unwrapped statusLine in %s from %s (kept later edits to other settings)"
                    % (real_settings, backup_path)
                )
                if not dry_run:
                    atomic_write_json(real_settings, merged, mode=mode, indent=2,
                                      sort_keys=False, ensure_ascii=False)
                    os.unlink(backup_path)
            restored = True
        else:
            merged = dict(settings_data)
            if parsed and parsed["then"]:
                sl = dict(cur_sl)
                sl["command"] = parsed["then"]
                merged["statusLine"] = sl
            else:
                merged.pop("statusLine", None)
            notes.append("unwrapped statusLine in %s (no backup file existed)" % real_settings)
            if not dry_run:
                atomic_write_json(real_settings, merged, mode=file_mode, indent=2,
                                  sort_keys=False, ensure_ascii=False)
            restored = True

    if not keep_account:
        if state is None:
            notes.append("no --state given and settings.json was not wrapped: pass --state DIR to unregister from usage-accounts.json")
        else:
            _unregister_from_state(state, remaining, removed_names, notes, dry_run)

    return {
        "config_dir": cfg,
        "settings": real_settings,
        "restored": restored,
        "removed_accounts": removed_names if (not keep_account and state is not None) else [],
        "dry_run": dry_run,
        "notes": notes,
    }


def undo_all(state_dir, keep_account=False, force=False, restore_backup=False, dry_run=False):
    state = norm_dir(state_dir)
    if not os.path.isdir(state):
        raise ValueError("state folder does not exist: %s" % state)
    accounts = load_accounts(state)
    results = []
    seen_cfgs = []
    for acc in accounts:
        cfg = acc["config_dir"]
        if not os.path.isdir(cfg):
            notes = ["config folder no longer exists: %s" % cfg]
            cur_accounts = load_accounts(state)
            removed = [a["name"] for a in cur_accounts if same_dir(a["config_dir"], cfg)]
            rem = [a for a in cur_accounts if not same_dir(a["config_dir"], cfg)]
            if not keep_account:
                _unregister_from_state(state, rem, removed, notes, dry_run)
            results.append({
                "config_dir": cfg,
                "settings": os.path.join(cfg, "settings.json"),
                "restored": False,
                "removed_accounts": removed if not keep_account else [],
                "dry_run": dry_run,
                "notes": notes,
            })
            seen_cfgs.append(cfg)
            continue
        results.append(undo_account(
            cfg, state_dir=state, keep_account=keep_account,
            force=force, restore_backup=restore_backup, dry_run=dry_run,
            _also_removing=seen_cfgs,
        ))
        seen_cfgs.append(cfg)
    return results


def _fmt_age(delta_secs):
    mins = max(1, int(delta_secs // 60))
    if mins < 60:
        return "%dm" % mins
    hours = mins // 60
    if hours < 24:
        return "%dh" % hours
    return "%dd" % (hours // 24)


def _fmt_countdown(delta_secs):
    mins = max(1, int((delta_secs + 59) // 60))
    if mins < 60:
        return "%dm" % mins
    hours, rem_m = divmod(mins, 60)
    if hours < 24:
        return ("%dh%02dm" % (hours, rem_m)) if rem_m else ("%dh" % hours)
    days, rem_h = divmod(hours, 24)
    return ("%dd%dh" % (days, rem_h)) if rem_h else ("%dd" % days)


def status_report(state_dir):
    state = norm_dir(state_dir)
    if not os.path.isdir(state):
        raise ValueError("state folder does not exist: %s" % state)
    accounts = load_accounts(state)
    top_poll = load_poll_enabled(state)
    active_claude = read_active_claude_dir(state)
    upath = usage_path(state)
    udoc = read_json_dict(upath)
    pstate_doc = _load_poll_state(state)
    pstate = pstate_doc["accounts"]
    halted_info = pstate_doc.get("halted")
    now = time.time()
    by_name = {}
    for item in (udoc.get("accounts") if isinstance(udoc.get("accounts"), list) else []):
        if isinstance(item, dict) and isinstance(item.get("name"), str):
            by_name[item["name"]] = item
    lines = ["State: %s" % state]
    poll_note = "" if top_poll else ", polling disabled globally"
    lines.append("Accounts config: %s (%d configured%s)" % (accounts_path(state), len(accounts), poll_note))
    lines.append("Active Claude dir: %s" % (active_claude or "none"))
    if isinstance(halted_info, dict) and halted_info.get("reason"):
        h_reason = _sanitize_log_snippet(halted_info["reason"], limit=160)
        lines.append(
            "Polling halted: %s (pass --force to `usage.py poll` after verifying zero-spend polling)"
            % h_reason
        )
    for acc in accounts:
        cfg = acc["config_dir"]
        vend = acc["vendor"]
        is_copilot = (vend == "copilot")
        if is_copilot:
            if not os.path.isdir(cfg):
                state_str = "config folder missing"
            elif top_poll and acc.get("poll", True):
                state_str = "session-files + poll"
            else:
                state_str = "session-files"
            win_flag = "mo" if acc.get("monthly", True) else "no-windows"
        else:
            sp = os.path.join(cfg, "settings.json")
            state_str = "missing"
            if os.path.islink(sp) or os.path.exists(sp):
                try:
                    _, real, is_link = _resolve_settings_target(cfg)
                    sdata, _, _ = _read_settings_strict(real)
                    sl = sdata.get("statusLine")
                    wrapped = isinstance(sl, dict) and parse_wrapper_command(sl.get("command", "")) is not None
                    bkp = os.path.isfile(real + BACKUP_SUFFIX)
                    parts = ["wrapped" if wrapped else "not wrapped"]
                    if bkp:
                        parts.append("backup")
                    if is_link:
                        parts.append("symlink -> %s" % real)
                    state_str = ", ".join(parts)
                except ValueError as exc:
                    state_str = "error: %s" % exc
            win_flag = "5h+wk" if acc.get("five_hour", True) else "wk-only"
        meta_bits = [vend, win_flag]
        if vend in POLLABLE_VENDORS and not (top_poll and acc.get("poll", True)):
            meta_bits.append("poll off")
        cur = by_name.get(acc["name"])
        if is_copilot and acc.get("monthly", True) and os.path.isdir(cfg):
            snap = read_copilot_session_quota(cfg, account=acc, now_epoch=now)
            if snap is not None:
                cur_ep = parse_timestamp_epoch(cur.get("updated_at")) if isinstance(cur, dict) else None
                cur_has_mo = isinstance(cur, dict) and isinstance(cur.get("monthly"), dict) and _window_used_pct(cur["monthly"]) is not None
                if not cur_has_mo or cur_ep is None or snap["updated_epoch"] > cur_ep:
                    cur = {
                        "name": acc["name"],
                        "vendor": "copilot",
                        "monthly": snap["monthly"],
                        "updated_at": snap["updated_at"],
                        "source": "session",
                    }
        cur_str = " | no data"
        if cur:
            updated_ep = parse_timestamp_epoch(cur.get("updated_at"))
            if updated_ep is not None and updated_ep < MIN_VALID_RESET_EPOCH:
                updated_ep = None
            age_secs = (now - updated_ep) if updated_ep is not None else None
            is_stale = age_secs is not None and age_secs >= STALE_AFTER_SECS
            bits = []
            for k, lbl, default_on in (
                ("five_hour", "5h", not is_copilot),
                ("seven_day", "wk", not is_copilot),
                ("monthly", "mo", is_copilot),
            ):
                if not acc.get(k, default_on):
                    continue
                win = cur.get(k)
                if not isinstance(win, dict):
                    continue
                ep = parse_timestamp_epoch(win.get("resets_at"))
                if ep is not None and ep >= MIN_VALID_RESET_EPOCH and now >= ep:
                    if is_stale:
                        bits.append("%s reset" % lbl)
                    else:
                        bits.append("%s 0%% used" % lbl)
                else:
                    used = _window_used_int(win)
                    if used is not None:
                        cd = ""
                        if ep is not None and ep >= MIN_VALID_RESET_EPOCH and ep > now:
                            cd = " (%s)" % _fmt_countdown(ep - now)
                        bits.append("%s %d%% used%s" % (lbl, used, cd))
            if bits:
                tags = []
                if cur.get("source") == "poll":
                    tags.append("polled")
                elif cur.get("source") == "session":
                    tags.append("session")
                if is_stale:
                    tags.append("%s old" % _fmt_age(age_secs))
                suffix = (" (%s)" % ", ".join(tags)) if tags else ""
                cur_str = " | " + ", ".join(bits) + suffix
        pinfo = pstate.get(acc["name"])
        if isinstance(pinfo, dict) and pinfo.get("last_status") in ("error", "timeout", "model_turn", "aborted_model_turn"):
            err_txt = _sanitize_log_snippet(pinfo.get("last_error") or "", limit=120)
            cur_str += "; last poll %s%s" % (pinfo["last_status"], (": " + err_txt) if err_txt else "")
        lines.append("  - %s (%s): %s [%s]%s" % (acc["name"], ", ".join(meta_bits), cfg, state_str, cur_str))
    lines.append("usage.json: %s (%s)" % (upath, "present" if os.path.isfile(upath) else "not written yet"))
    plog = poll_log_path(state)
    if os.path.isfile(plog):
        lines.append("poll log: %s" % plog)
    return "\n".join(lines)


# ── CLI entry point ───────────────────────────────────────────────────────────


_CMD_FLAGS = {
    "install": (
        {"--state", "--config-dir", "--name", "--vendor", "--quota-prefix"},
        {"--no-five-hour", "--weekly-only", "--poll", "--no-poll", "--dry-run", "-h", "--help"},
    ),
    "undo": (
        {"--state", "--config-dir"},
        {"--all", "--keep-account", "--force", "--restore-backup", "--dry-run", "-h", "--help"},
    ),
    "poll": (
        {"--state", "--account", "--timeout"},
        {"--force", "--dry-run", "-h", "--help"},
    ),
    "status": (
        {"--state"},
        {"-h", "--help"},
    ),
}


def _parse_cli(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        return "help", {}
    cmd = argv[0]
    if cmd not in _CMD_FLAGS:
        raise ValueError("unknown command: %s (expected install, undo, poll, or status)" % cmd)
    val_flags, bool_flags = _CMD_FLAGS[cmd]
    rest = argv[1:]
    opts = {}
    i = 0
    while i < len(rest):
        tok = rest[i]
        if tok in bool_flags:
            opts[tok] = True
            i += 1
        elif tok in val_flags:
            if i + 1 >= len(rest):
                raise ValueError("%s requires a value" % tok)
            opts[tok] = rest[i + 1]
            i += 2
        else:
            raise ValueError("unknown argument for %s: %s" % (cmd, tok))
    return cmd, opts


def _run_poll_cli(opts):
    if not opts.get("--state"):
        raise ValueError("poll requires --state")
    timeout = POLL_TIMEOUT_SECS
    if "--timeout" in opts:
        try:
            timeout = float(opts["--timeout"])
        except ValueError:
            raise ValueError("--timeout must be a positive number")
    _POLL_INTERRUPTED[0] = False
    _POLL_INTERRUPT_SIG[0] = 0

    def _on_stop(sig_num, _frame):
        _POLL_INTERRUPTED[0] = True
        _POLL_INTERRUPT_SIG[0] = sig_num
        proc = _ACTIVE_POLL_PROC[0]
        if proc is not None and proc.returncode is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                pass

    old_term = signal.signal(signal.SIGTERM, _on_stop)
    old_int = signal.signal(signal.SIGINT, _on_stop)
    try:
        res = poll_accounts(
            state_dir=opts["--state"],
            account_name=opts.get("--account"),
            force=bool(opts.get("--force")),
            dry_run=bool(opts.get("--dry-run")),
            timeout_secs=timeout,
        )
    finally:
        signal.signal(signal.SIGTERM, old_term)
        signal.signal(signal.SIGINT, old_int)
        interrupted_sig = _POLL_INTERRUPT_SIG[0]
        _POLL_INTERRUPTED[0] = False
        _POLL_INTERRUPT_SIG[0] = 0

    if res["locked"]:
        _safe_print("poll already running for %s" % norm_dir(opts["--state"]))
        return 0
    prefix = "[dry-run] " if res["dry_run"] else ""
    if res.get("halted") and not res["results"]:
        _safe_print(
            "usage.py poll: halted after an earlier model turn (%s); pass --force to retry"
            % (res.get("halted_reason") or "model_turn"),
            stream=sys.stderr,
        )
        return POLL_EXIT_MODEL_TURN
    if res.get("interrupted") and not res["results"]:
        return (128 + interrupted_sig) if interrupted_sig else 130
    if not res["results"]:
        _safe_print("%sNo accounts configured in %s" % (prefix, accounts_path(opts["--state"])))
        return 0
    for item in res["results"]:
        st = item["status"]
        if st == "ok":
            _safe_print("%s%s: polled (%s)" % (prefix, item["name"], item["summary"]))
        elif st == "session":
            _safe_print("%s%s: synced from session (%s)" % (prefix, item["name"], item["summary"]))
        elif st == "would_poll":
            _safe_print("%s%s: would poll via %s" % (prefix, item["name"], item["command"]))
        else:
            detail = item.get("reason") or ""
            _safe_print("%s%s: %s%s" % (prefix, item["name"], st, (": " + detail) if detail else ""))
    if res.get("interrupted"):
        return (128 + interrupted_sig) if interrupted_sig else 130
    if res["model_turn"]:
        _safe_print("usage.py poll: aborted because a model turn was detected", stream=sys.stderr)
        return POLL_EXIT_MODEL_TURN
    return 1 if res["failed"] else 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        cmd, opts = _parse_cli(argv)
        if cmd == "help" or opts.get("-h") or opts.get("--help"):
            _safe_print(__doc__.strip())
            return 0
        if cmd == "install":
            for req in ("--state", "--config-dir", "--name"):
                if not opts.get(req):
                    raise ValueError("install requires %s" % req)
            if opts.get("--poll") and opts.get("--no-poll"):
                raise ValueError("install accepts --poll or --no-poll, not both")
            poll_opt = True if opts.get("--poll") else (False if opts.get("--no-poll") else None)
            res = install_account(
                state_dir=opts["--state"],
                config_dir=opts["--config-dir"],
                name=opts["--name"],
                vendor=opts.get("--vendor"),
                five_hour=not (opts.get("--no-five-hour") or opts.get("--weekly-only")),
                quota_prefix=opts.get("--quota-prefix"),
                poll=poll_opt,
                dry_run=bool(opts.get("--dry-run")),
            )
            prefix = "[dry-run] " if res["dry_run"] else ""
            if res["vendor"] == "copilot":
                win = "monthly"
            else:
                win = "5h + weekly" if res["five_hour"] else "weekly only (no 5h)"
            poll_s = "" if res["vendor"] not in POLLABLE_VENDORS else (", poll on" if res["poll"] else ", poll off")
            _safe_print("%sInstalled %s (%s, %s%s) for %s" % (prefix, res["name"], res["vendor"], win, poll_s, res["config_dir"]))
            for n in res["notes"]:
                _safe_print("  %s" % n)
            if res.get("wrapped_command"):
                _safe_print("  command: %s" % res["wrapped_command"])
            return 0
        if cmd == "undo":
            if opts.get("--all") and "--config-dir" in opts:
                raise ValueError("undo accepts --all or --config-dir, not both")
            if opts.get("--all"):
                if not opts.get("--state"):
                    raise ValueError("undo --all requires --state")
                results = undo_all(
                    state_dir=opts["--state"],
                    keep_account=bool(opts.get("--keep-account")),
                    force=bool(opts.get("--force")),
                    restore_backup=bool(opts.get("--restore-backup")),
                    dry_run=bool(opts.get("--dry-run")),
                )
                if not results:
                    _safe_print("No accounts configured in %s" % accounts_path(opts["--state"]))
                    return 0
                for res in results:
                    prefix = "[dry-run] " if res["dry_run"] else ""
                    _safe_print("%sUndo %s:" % (prefix, res["config_dir"]))
                    for n in res["notes"]:
                        _safe_print("  %s" % n)
                return 0
            if not opts.get("--config-dir"):
                raise ValueError("undo requires --config-dir (or --all --state DIR)")
            res = undo_account(
                config_dir=opts["--config-dir"],
                state_dir=opts.get("--state"),
                keep_account=bool(opts.get("--keep-account")),
                force=bool(opts.get("--force")),
                restore_backup=bool(opts.get("--restore-backup")),
                dry_run=bool(opts.get("--dry-run")),
            )
            prefix = "[dry-run] " if res["dry_run"] else ""
            _safe_print("%sUndo %s:" % (prefix, res["config_dir"]))
            for n in res["notes"]:
                _safe_print("  %s" % n)
            return 0
        if cmd == "poll":
            return _run_poll_cli(opts)
        if cmd == "status":
            if not opts.get("--state"):
                raise ValueError("status requires --state")
            _safe_print(status_report(opts["--state"]))
            return 0
        raise ValueError("unknown command: %s (expected install, undo, poll, or status)" % cmd)
    except (ValueError, OSError) as exc:
        _safe_print("usage.py: %s" % exc, stream=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
