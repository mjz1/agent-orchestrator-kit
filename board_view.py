#!/usr/bin/env python3
"""A read-only view of BOARD.md for a terminal pane: open prompts (from watcher.json), unsettled
messages (pending, queued (unread), and unacknowledged failed/unsure sends from sends/ and
mailbox acks/), open decisions, Active rows grouped by state, Watching, plus an optional
persistent account usage footer.

  board_view.py [--board PATH] [--filter all|you|live|agy|claude|copilot]
                [--repo-url URL] [--usage PATH] [--watcher PATH] [--no-poll]
                [--plain] [--color] [--links] [--no-links] [--width N]

In a terminal:
  j/k or Up/Down       scroll viewport line by line (mouse wheel scrolls 3 lines)
  Space/b, PgDn/PgUp   scroll a page
  g/G, Home/End        jump to top / bottom
  Tab/] and S-Tab/[    jump to next / previous section
  Click section header fold or unfold that section (or s stopped, w watching, z current)
  Click any row        open that row's detail page + URLs (Esc or click outside closes)
  o or Enter           enter row-inspect mode (j/k pick row, Enter full detail, Esc scroll)
  f / u / l            cycle filter (all/you/live/agy/claude/copilot) / toggle you / toggle live
  r / ? / q            reload / help / quit

Reloads automatically when BOARD.md, DONE.md, LOCAL.md, watcher.json, sends/, mailbox acks/ or
orch/, usage.json, or usage-accounts.json changes on disk, and refreshes ages and reset countdowns
as minutes pass.
Clickable #N, repo#N, and org/repo#N links render in blue (and emit OSC 8 when repo URLs are
detected from LOCAL.md's Repos table, checkout .git/config, or --repo-url); consistent with
board.py and BOARD.template.md, bare #N always refers to the default repository, while repo#N
and org/repo#N resolve to the named repository.

One-shot output: --plain, --color, --links, --width N, or non-terminal output (a pipe,
`watch`) prints the view once and exits (strictly read-only, never polls). --plain and NO_COLOR
disable colour; --plain and --no-links disable links.

Optional usage.json beside BOARD.md (or --usage PATH) schema:
  {"accounts": [{"name": "team-cld", "vendor": "claude", "active": true,
                 "five_hour": {"used_percentage": 40, "resets_at": "2026-12-11T15:00:00Z"},
                 "seven_day": {"remaining_percentage": 75, "resets_at": 1797206400}},
                {"name": "copilot", "vendor": "copilot", "active": true,
                 "monthly": {"used_percentage": 12.0, "resets_at": "2027-01-01T00:00:00Z"}}]}
Either used_percentage or remaining_percentage may be given (displayed as % used with time until
reset; five_hour, seven_day, or monthly may be omitted). Configured accounts in usage-accounts.json
with no reading yet show as "no data"; readings >= 30m old show their age (and past-reset windows
as "reset"). Copilot accounts also read passive quotaSnapshots from session-state/*/events.jsonl.
In interactive mode with default usage.json + usage-accounts.json, stale Claude and Copilot
accounts are refreshed in the background via `usage.py poll` (at most once per 30m per account;
`--no-poll` disables). Never writes BOARD.md. Standard library only; Python 3.6+.
"""
import calendar
import datetime
import json
import math
import os
import re
import select
import shutil
import signal
import stat
import subprocess
import sys
import textwrap
import time
import unicodedata

def _load_herdr_workers():
    """Load sibling herdr_workers.py by file path (works under `python3 -I` without mutating
    sys.path, shadowing stdlib, or being shadowed by system site-packages)."""
    hw_path = os.path.join(os.path.dirname(os.path.realpath(__file__)), "herdr_workers.py")
    mod = sys.modules.get("herdr_workers")
    if mod is not None:
        mod_file = getattr(mod, "__file__", None)
        if mod_file and os.path.realpath(mod_file) == os.path.realpath(hw_path):
            return mod
    if not os.path.isfile(hw_path):
        return None
    inserted = False
    try:
        import importlib.util
        mod_name = "herdr_workers" if "herdr_workers" not in sys.modules else "_board_view_herdr_workers"
        spec = importlib.util.spec_from_file_location(mod_name, hw_path)
        if spec is None or spec.loader is None:
            return None
        mod = importlib.util.module_from_spec(spec)
        if mod_name == "herdr_workers":
            sys.modules["herdr_workers"] = mod
            inserted = True
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        if inserted:
            sys.modules.pop("herdr_workers", None)
        return None


herdr_workers = _load_herdr_workers()

ORDER = ["blocked", "waiting-merge", "waiting-review", "running", "idle", "stopped"]
NONE = ("", "—", "-", "none", "none yet")
FILTERS = ("all", "you", "live", "agy", "claude", "copilot")
VENDOR_FILTERS = ("agy", "claude", "copilot")

# Plain-English section titles and subtle 16-colour styles (colour is never the sole signal).
STATE_HEAD = {
    "blocked": ("Blocked", "blocked"),
    "waiting-merge": ("Waiting to merge", "merge"),
    "waiting-review": ("Waiting on review", "review"),
    "running": ("Running", "run_bold"),
    "idle": ("Idle", "bold"),
    "stopped": ("Stopped", "stopped"),
}
OTHER_STATE_HEAD = ("Other", "bold")

# Basic 16-colour ANSI codes on default background (readable on both dark and light terminals).
ANSI = {
    "normal": "",
    "bold": "\033[1m",
    "dim": "\033[2m",
    "head": "\033[1m",
    "you": "\033[1;33m",
    "you_soft": "\033[33m",
    "blocked": "\033[1;31m",
    "blocked_soft": "\033[31m",
    "merge": "\033[1;35m",
    "review": "\033[36m",
    "run": "\033[32m",
    "run_bold": "\033[1;32m",
    "stopped": "\033[2m",
    "agy": "\033[36m",
    "link": "\033[94m",
}
ANSI_RESET = "\033[0m"
OSC8_OPEN = "\033]8;;%s\033\\"
OSC8_CLOSE = "\033]8;;\033\\"

_CTRL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
_TS_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})(?:[ T](\d{2}:\d{2}))?\b")
_VENDOR_SUFFIX_RE = re.compile(r"-(cld|agy|cop)(-\d+)?\Z")
_NOT_REPO_NAMES = frozenset(("pr", "prs", "issue", "issues"))
_REPO_NAME_RE = re.compile(r"^[A-Za-z0-9_.][A-Za-z0-9_.-]*\Z")
_GITHUB_ORG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*\Z")
_GITHUB_SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._][A-Za-z0-9_.-]*\Z")
_PR_REF_ATOM_RE = r"(?!(?:issues?)#)(?:[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?)?#\d+"
_PR_NUM_RE = re.compile(r"#(\d+)")
_PR_LIST_RE = re.compile(
    r"(?<![A-Za-z0-9_./-])PRs?(?:\s+|(?=#))((?:%s(?:\s*(?:and|&|,)\s*|\s+)?)+)" % _PR_REF_ATOM_RE,
    re.I,
)
_JOB_ID_RE = re.compile(r"\b(\d{5,})\b")
_STATE_CTX_RE = re.compile(
    r"(?:past|over|>=?)\s*400k\b|context\s+(?:limit|full|high)|"
    r"(?<!before\s)(?<!under\s)\b([4-9]\d{2}|[1-9]\d{3})k\b",
    re.I,
)
_TEXT_CTX_RE = re.compile(
    r"(?:past|over|at|>=?)\s*([4-9]\d{2}|[1-9]\d{3})k\b|"
    r"(?:^|[\s(,])([4-9]\d{2}|[1-9]\d{3})k\s*(?:ctx|tokens?|context)\b|"
    r"context\s+(?:limit|full)",
    re.I,
)
_CHECKOUT_LINE_RE = re.compile(r"^-\s+[^:\n]*checkout\s*:\s*(?:`([^`]+)`|([^\s`][^\n]*))", re.I | re.M)
_GITHUB_ORG_LINE_RE = re.compile(r"^-\s+GitHub organization\s*:\s*(.+)$", re.I | re.M)
_LINK_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9_./-])(?:([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)?)|)#(\d+)\b"
)
_PR_PREFIX_RE = re.compile(
    r"(?<![A-Za-z0-9_./-])PRs?\s+(?:%s(?:\s*(?:and|&|,)\s*|\s+))*\Z" % _PR_REF_ATOM_RE,
    re.I,
)
_BACKTICK_RE = re.compile(r"`([^`]+)`")
_SGR_MOUSE_RE = re.compile(rb"^\[<(\d+);(\d+);(\d+)([Mm])$")
_TZ_OFFSET_RE = re.compile(r"([+-])(\d{2}):?(\d{2})\Z")
_PLAIN_PATH = r"[A-Za-z0-9_./@%+,:=-]"
_ACCOUNT_ENV_RE = re.compile(
    r"(?:export )?CLAUDE_CONFIG_DIR=(?:(%s+)|'([^'\x00-\x1f\x7f]+)')" % _PLAIN_PATH
)
_LOCAL_CFG_RE = re.compile(r"^- Claude config folder(?: \([^)]*\))?:\s*(.+)$")
USAGE_STALE_SECS = 1800  # 30m: show reading age once a usage entry is this old
USAGE_POLL_CHECK_SECS = 5.0  # seconds between interactive checks for stale accounts
WATCH_LOOK_DEFAULT = 15.0  # matches board.py WATCH_LOOK; $BOARD_WATCH_LOOK overrides it
_USAGE_WIN_KEYS = ("five_hour", "5h", "seven_day", "weekly", "7d", "monthly", "month", "mo")
_USAGE_VENDORS = ("claude", "agy", "copilot")
_POLLABLE_VENDORS = ("claude", "copilot")
_MIN_VALID_EPOCH = 946684800  # 2000-01-01T00:00:00Z
_FUTURE_TS_SLACK_SECS = 300.0
_COPILOT_SESSION_SCAN_LIMIT = 50
_COPILOT_SESSION_TAIL_BYTES = 4 * 1024 * 1024
_COPILOT_SESSION_CACHE_MAX = 256
_COPILOT_SESSION_FILE_CACHE = {}


# ── Terminal display width & text sanitizing ──────────────────────────────────


def strip_ctrl(text):
    return _CTRL_RE.sub("", text or "")


def char_width(ch):
    """Display column width of a single Unicode character (0 combining, 2 wide, else 1)."""
    if unicodedata.combining(ch):
        return 0
    cat = unicodedata.category(ch)
    if cat in ("Mn", "Me", "Cf"):
        return 0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 2
    return 1


def str_width(text):
    return sum(char_width(c) for c in (text or ""))


def slice_by_width(text, max_cols):
    """Prefix of TEXT whose display width is <= MAX_COLS without splitting combining marks."""
    if max_cols <= 0 or not text:
        return ""
    out, used = [], 0
    for ch in text:
        cw = char_width(ch)
        if cw == 0:
            if out:
                out.append(ch)
            continue
        if used + cw > max_cols:
            break
        out.append(ch)
        used += cw
    return "".join(out)


def pad_to_width(text, target_cols):
    """Fit TEXT to TARGET_COLS display cells and right-pad with spaces."""
    clipped = fit(text, target_cols)
    rem = max(0, target_cols - str_width(clipped))
    return clipped + (" " * rem)


# ── Markdown parsing ──────────────────────────────────────────────────────────


def sections(text):
    out, name = {}, None
    for line in text.splitlines():
        if line.startswith("## "):
            name = line[3:].strip()
            out[name] = []
        elif name:
            out[name].append(line)
    return out


def split_row(line):
    cells, cur, i = [], "", 0
    s = line.strip()
    body = s[1:-1] if s.endswith("|") else s[1:]
    while i < len(body):
        if body[i] == "\\" and body[i + 1:i + 2] == "|":
            cur, i = cur + "|", i + 2
            continue
        if body[i] == "|":
            cells.append(cur.strip())
            cur = ""
        else:
            cur += body[i]
        i += 1
    return cells + [cur.strip()]


def table(body):
    rows = [l for l in body if l.startswith("|")]
    if len(rows) < 2:
        return []
    head = split_row(rows[0])
    return [dict(zip(head, split_row(r))) for r in rows[2:]]


def plain(text):
    cleaned = strip_ctrl(text).replace("`", "").replace("**", "")
    return " ".join(cleaned.split())


def is_empty(text):
    return plain(text).lower() in NONE


def fit(text, width):
    if width <= 0:
        return ""
    if str_width(text) <= width:
        return text
    if width == 1:
        return "…"
    return slice_by_width(text, width - 1) + "…"


# ── Field & board parsers (strictly read-only on BOARD.md) ────────────────────


def current_now(now=None):
    if now is not None:
        return now
    env = os.environ.get("BOARD_NOW", "").strip()
    if env:
        for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                return datetime.datetime.strptime(env, fmt)
            except ValueError:
                pass
    return datetime.datetime.now()


def parse_timestamp(text):
    """Return (datetime, has_time) for the last YYYY-MM-DD [HH:MM] in TEXT, else (None, False)."""
    matches = list(_TS_RE.finditer(text or ""))
    for m in reversed(matches):
        date_s, time_s = m.group(1), m.group(2)
        try:
            if time_s:
                return datetime.datetime.strptime(date_s + " " + time_s, "%Y-%m-%d %H:%M"), True
            return datetime.datetime.strptime(date_s, "%Y-%m-%d"), False
        except ValueError:
            continue
    return None, False


def format_age(text, now):
    """Compact duration like '15m', '3h', '2d', or '' when TEXT holds no timestamp."""
    dt, has_time = parse_timestamp(text)
    if dt is None:
        return ""
    if not has_time:
        days = (now.date() - dt.date()).days
        return "0d" if days <= 0 else ("%dd" % days)
    mins = int((now - dt).total_seconds() // 60)
    if mins <= 0:
        return "0m"
    if mins < 60:
        return "%dm" % mins
    hours = mins // 60
    return ("%dh" % hours) if hours < 24 else ("%dd" % (hours // 24))


def age_minutes(text, now):
    dt, has_time = parse_timestamp(text)
    if dt is None:
        return -1
    if not has_time:
        return max(0, (now.date() - dt.date()).days * 1440)
    return max(0, int((now - dt).total_seconds() // 60))


def state_word(text):
    w = (plain(text).split(" ") or ["?"])[0].split("(")[0].rstrip(";,").lower()
    return w or "?"


def short_session(session):
    name = plain(session)
    return name[len("orc-"):] if name.startswith("orc-") else name


def parse_vendor(session, model_cell, allow_suffix_fallback=False):
    """Return ('agy'|'claude'|'copilot'|'', base_name, suffix_text)."""
    short = short_session(session)
    if not short:
        return "", short, ""
    m = _VENDOR_SUFFIX_RE.search(short)
    suffix = m.group(0) if m else ""
    base = short[:m.start()] if m else short
    suf_vend = None
    if m:
        tag = m.group(1)
        suf_vend = "agy" if tag == "agy" else ("copilot" if tag == "cop" else "claude")
    raw = plain(model_cell)
    if raw and raw.lower() not in NONE:
        first = unicodedata.normalize("NFKC", raw.split()[0]).lower().strip("`*_")
        vend = "agy" if first == "agy" else ("copilot" if first == "copilot" else "claude")
        if m and suf_vend == vend:
            return vend, base, suffix
        return vend, short, ""
    if allow_suffix_fallback:
        return (suf_vend, base, suffix) if suf_vend else ("", base, "")
    return "claude", short, ""


def context_warning(row):
    """Return compact '435k' / '400k' if row cells note a context limit, else ''."""
    found_generic = False
    m = _STATE_CTX_RE.search(plain(row.get("State", "")))
    if m:
        if m.group(1):
            return "%sk" % m.group(1)
        found_generic = True
    for col in ("Waits on", "Next action"):
        m2 = _TEXT_CTX_RE.search(plain(row.get(col, "")))
        if m2:
            num = m2.group(1) or m2.group(2)
            if num:
                return "%sk" % num
            found_generic = True
    return "400k" if found_generic else ""


def parse_prs(row):
    """Parse PRs owned (or PR #N fallback in Issues / PRs) into structured PR dicts."""
    cell = plain(row.get("PRs owned", ""))
    if cell and cell.lower() not in NONE:
        matches = list(_LINK_TOKEN_RE.finditer(cell))
        seen = set()
        out = []
        for idx, m in enumerate(matches):
            raw_pfx = m.group(1) or ""
            if raw_pfx.lower() in ("issue", "issues"):
                continue
            repo_pfx = "" if raw_pfx.lower() in _NOT_REPO_NAMES else raw_pfx
            n = m.group(2)
            key = (repo_pfx.lower(), n)
            if key in seen:
                continue
            seen.add(key)
            next_start = matches[idx + 1].start() if idx + 1 < len(matches) else len(cell)
            seg = cell[m.end():next_start].lower()
            if "merged" in seg:
                pstate = "merged"
            elif "closed" in seg:
                pstate = "closed"
            elif "draft" in seg:
                pstate = "draft"
            else:
                pstate = "open"
            if "failing" in seg:
                pstatus = "fail"
            elif "changes requested" in seg:
                pstatus = "chg"
            elif "approved" in seg:
                pstatus = "ok"
            else:
                pstatus = ""
            out.append({"repo": repo_pfx, "num": n, "state": pstate, "status": pstatus})
        out.sort(key=lambda p: 1 if p["state"] in ("merged", "closed") else 0)
        return out
    issues = plain(row.get("Issues / PRs", ""))
    if issues and issues.lower() not in NONE:
        seen = set()
        out = []
        for m in _PR_LIST_RE.finditer(issues):
            for rm in _LINK_TOKEN_RE.finditer(m.group(1)):
                raw_pfx = rm.group(1) or ""
                repo_pfx = "" if raw_pfx.lower() in _NOT_REPO_NAMES else raw_pfx
                n = rm.group(2)
                key = (repo_pfx.lower(), n)
                if key not in seen:
                    seen.add(key)
                    out.append({"repo": repo_pfx, "num": n, "state": "ref", "status": ""})
        if out:
            return out
    return []


def parse_job(row):
    cell = plain(row.get("Jobs (ID, output)", ""))
    if not cell or cell.lower() in NONE:
        return ""
    m = _JOB_ID_RE.search(cell)
    return "job " + m.group(1) if m else "job"


def job_in_text(job, text):
    if not job or not text:
        return False
    jid = job[4:] if job.startswith("job ") else ""
    return bool(jid and jid in text)


def waits_on_owner(row):
    waits = plain(row.get("Waits on", "")).lower()
    st = plain(row.get("State", "")).lower()
    if waits.startswith(("owner", "you:", "you ")) or waits == "you":
        return True
    if "owner:" in waits or "owner go-ahead" in waits or "owner merge" in waits:
        return True
    return "blocked on owner" in st or "blocked on the owner" in st


def parse_board(text, now=None, error=None):
    """Parse BOARD.md into decisions, active rows, watching rows, and optional read error."""
    now = current_now(now)
    secs = sections(text)
    raw_dec = table(secs.get("Waiting on owner", []))
    raw_act = table(secs.get("Active", []))
    raw_wtc = table(secs.get("Watching", []))

    active_by_sess = {}
    sess_counts = {}
    for r in raw_act:
        s = plain(r.get("Session", ""))
        sess_counts[s] = sess_counts.get(s, 0) + 1
    active_dup_seen = {}
    active = []
    for idx, r in enumerate(raw_act):
        sess = plain(r.get("Session", ""))
        sw = state_word(r.get("State", ""))
        vendor, base, suffix = parse_vendor(sess, r.get("Model / effort", ""))
        prs = parse_prs(r)
        if sess and sess_counts.get(sess, 0) == 1:
            akey = ("active", sess)
        else:
            afp = (
                sess,
                plain(r.get("Session id", "")),
                plain(r.get("Worktree / branch", "")),
                plain(r.get("Issues / PRs", "")),
                plain(r.get("Kind", "")),
                plain(r.get("Model / effort", "")),
                plain(r.get("Handoff", "")),
            )
            a_occ = active_dup_seen.get(afp, 0)
            active_dup_seen[afp] = a_occ + 1
            akey = ("active_dup", afp, a_occ)
        item = {
            "kind": "active",
            "key": akey,
            "raw": r,
            "session": sess,
            "short": short_session(sess),
            "vendor": vendor,
            "base": base,
            "suffix": suffix,
            "state": sw,
            "state_raw": plain(r.get("State", "")),
            "age": format_age(r.get("State", ""), now),
            "age_mins": age_minutes(r.get("State", ""), now),
            "waits": "" if is_empty(r.get("Waits on", "")) else plain(r.get("Waits on", "")),
            "next": "" if is_empty(r.get("Next action", "")) else plain(r.get("Next action", "")),
            "issues": "" if is_empty(r.get("Issues / PRs", "")) else plain(r.get("Issues / PRs", "")),
            "prs": prs,
            "has_pr_problem": any(p["status"] in ("fail", "chg") for p in prs),
            "job": parse_job(r),
            "ctx": context_warning(r),
            "owner_wait": waits_on_owner(r),
            "decisions": [],
            "repo_url": None,
            "repo_prefix": "",
        }
        active.append(item)
        if sess:
            active_by_sess[sess] = item

    dec_base_counts = {}
    for idx, r in enumerate(raw_dec):
        dnum = plain(r.get("#", "")) or ("D%d" % (idx + 1))
        sess = plain(r.get("Session", ""))
        db = dnum + ":" + sess
        dec_base_counts[db] = dec_base_counts.get(db, 0) + 1
    dec_dup_seen = {}
    decisions = []
    for idx, r in enumerate(raw_dec):
        dnum = plain(r.get("#", "")) or ("D%d" % (idx + 1))
        sess = plain(r.get("Session", ""))
        linked = active_by_sess.get(sess)
        vendor, base, suffix = parse_vendor(
            sess, linked["raw"].get("Model / effort", "") if linked else "",
            allow_suffix_fallback=(linked is None),
        )
        q_text = plain(r.get("Question", ""))
        asked_text = plain(r.get("Asked", ""))
        dkey_base = dnum + ":" + sess
        if dec_base_counts.get(dkey_base, 0) == 1:
            dkey = ("decision", dkey_base)
        else:
            dfp = (dnum, sess, q_text, asked_text)
            d_occ = dec_dup_seen.get(dfp, 0)
            dec_dup_seen[dfp] = d_occ + 1
            dkey = ("decision_dup", dfp, d_occ)
        ditem = {
            "kind": "decision",
            "key": dkey,
            "raw": r,
            "num": dnum,
            "session": sess,
            "short": short_session(sess),
            "vendor": vendor,
            "base": base,
            "suffix": suffix,
            "question": q_text,
            "asked": asked_text,
            "age": format_age(r.get("Asked", ""), now),
            "linked": linked,
            "repo_url": None,
            "repo_prefix": "",
        }
        decisions.append(ditem)
        if linked is not None:
            linked["decisions"].append(ditem)

    for a in active:
        a["needs_you"] = bool(a["decisions"]) or a["owner_wait"] or a["state"] == "waiting-merge"

    wtc_key_seen = {}
    watching = []
    for idx, r in enumerate(raw_wtc):
        name = plain(r.get("Item", ""))
        cond = plain(r.get("Condition", ""))
        act_when = plain(r.get("Action when met", ""))
        added = plain(r.get("Added", ""))
        wsig = (name or str(idx), cond, act_when, added)
        w_occ = wtc_key_seen.get(wsig, 0)
        wtc_key_seen[wsig] = w_occ + 1
        watching.append({
            "kind": "watching",
            "key": ("watching", wsig, w_occ),
            "raw": r,
            "item": name,
            "condition": cond,
            "action": act_when,
            "added": added,
            "age": format_age(r.get("Added", ""), now),
            "repo_url": None,
            "repo_prefix": "",
        })

    return {
        "decisions": decisions,
        "active": active,
        "watching": watching,
        "now": now,
        "error": plain(error) if error else None,
        "default_repo_url": None,
        "repo_urls": {},
        "known_prs": set(),
    }


# ── Repo URL detection & link helpers (read-only on LOCAL.md / .git/config) ───


def normalize_repo_url(raw):
    """Convert an SSH, git://, or HTTPS git remote URL into https://<host>/<org>/<repo>, else None.
    Strips any embedded userinfo/credentials and optional SSH/git port; rejects control chars."""
    s = (raw or "").strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ('"', "'"):
        s = s[1:-1].strip()
    if not s or _CTRL_RE.search(s) or any(c.isspace() for c in s):
        return None
    m = re.match(r"^(?:ssh|git)://([^/]+)/(.+)$", s, re.I)
    if m:
        netloc, path = m.group(1), m.group(2)
        host = netloc.rsplit("@", 1)[-1]
        if ":" in host and not host.startswith("["):
            host = host.rsplit(":", 1)[0]
    else:
        m = re.match(r"^https?://([^/]+)/(.+)$", s, re.I)
        if m:
            netloc, path = m.group(1), m.group(2)
            host = netloc.rsplit("@", 1)[-1]
        else:
            # SCP-like syntax: require user@ (no ':' in user) and forbid '://' in path.
            m = re.match(r"^[^@:/]+@([^@:/]+):(?!//)(.+)$", s)
            if not m:
                return None
            host, path = m.group(1), m.group(2)
    host = host.strip()
    path = path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    if not host or "/" not in path or "@" in path or "://" in path:
        return None
    return "https://%s/%s" % (host, path)


def _read_origin_from_git_config(cfg_path):
    try:
        with open(cfg_path, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return None
    in_origin = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("["):
            in_origin = (s.lower() == '[remote "origin"]')
        elif in_origin and "=" in s:
            k, v = s.split("=", 1)
            if k.strip().lower() == "url":
                return v.strip()
    return None


def read_git_origin(checkout_dir):
    """Read [remote "origin"] url from CHECKOUT_DIR's .git/config (normal repo or worktree)."""
    if not checkout_dir:
        return None
    checkout_dir = os.path.expanduser(checkout_dir)
    dot_git = os.path.join(checkout_dir, ".git")
    git_dir = None
    if os.path.isdir(dot_git):
        git_dir = dot_git
    elif os.path.isfile(dot_git):
        try:
            with open(dot_git, encoding="utf-8", errors="replace") as fh:
                first = fh.readline().strip()
        except OSError:
            return None
        if first.startswith("gitdir:"):
            target = first[len("gitdir:"):].strip()
            git_dir = target if os.path.isabs(target) else os.path.normpath(os.path.join(checkout_dir, target))
    if not git_dir:
        return None
    url = _read_origin_from_git_config(os.path.join(git_dir, "config"))
    if url:
        return url
    commondir = os.path.join(git_dir, "commondir")
    if os.path.isfile(commondir):
        try:
            with open(commondir, encoding="utf-8", errors="replace") as fh:
                rel = fh.read().strip()
        except OSError:
            return None
        common = rel if os.path.isabs(rel) else os.path.normpath(os.path.join(git_dir, rel))
        return _read_origin_from_git_config(os.path.join(common, "config"))
    return None


def _git_common_parent(checkout_dir):
    """If CHECKOUT_DIR is a git linked worktree, return the parent folder of its common .git dir."""
    if not checkout_dir:
        return None
    dot_git = os.path.join(os.path.expanduser(checkout_dir), ".git")
    if not os.path.isfile(dot_git):
        return None
    try:
        with open(dot_git, encoding="utf-8", errors="replace") as fh:
            first = fh.readline().strip()
    except OSError:
        return None
    if not first.startswith("gitdir:"):
        return None
    target = first[len("gitdir:"):].strip()
    git_dir = target if os.path.isabs(target) else os.path.normpath(os.path.join(checkout_dir, target))
    commondir = os.path.join(git_dir, "commondir")
    if not os.path.isfile(commondir):
        return None
    try:
        with open(commondir, encoding="utf-8", errors="replace") as fh:
            rel = fh.read().strip()
    except OSError:
        return None
    common = rel if os.path.isabs(rel) else os.path.normpath(os.path.join(git_dir, rel))
    return os.path.dirname(os.path.normpath(common))


def _strip_local_cell(val):
    s = plain(val).strip()
    return "" if s.lower() in NONE else s


def _github_cell_url(gh_val, host="https://github.com"):
    s = _strip_local_cell(gh_val)
    if not s:
        return None
    if _GITHUB_SLUG_RE.match(s):
        return "%s/%s" % (host.rstrip("/"), s)
    return normalize_repo_url(s)


def read_local_repos(board_path):
    """Read LOCAL.md beside BOARD_PATH (strictly read-only, never exits) for its `## Repos`
    table, `- GitHub organization:` line, and fallback `- ... checkout:` line. Configured
    GitHub names take priority over `.git/config` `origin` (so fork checkouts link upstream)."""
    empty = {
        "default_name": "",
        "default_checkout": None,
        "default_url": None,
        "repos": [],
        "by_name": {},
        "by_slug": {},
        "repo_urls": {},
    }
    if not board_path:
        return empty
    local_md = os.path.join(os.path.dirname(os.path.abspath(board_path)), "LOCAL.md")
    try:
        with open(local_md, encoding="utf-8", errors="replace") as fh:
            text = fh.read(256 * 1024)
    except OSError:
        return empty
    legacy_co = None
    for m_co in _CHECKOUT_LINE_RE.finditer(text):
        raw_co = (m_co.group(1) or m_co.group(2) or "").strip()
        if raw_co and raw_co.lower() not in NONE:
            legacy_co = os.path.expanduser(raw_co)
            break
    m_org = _GITHUB_ORG_LINE_RE.search(text)
    org = ""
    if m_org:
        cand_org = _strip_local_cell(m_org.group(1))
        if _GITHUB_ORG_RE.match(cand_org):
            org = cand_org

    secs = sections(text)
    raw_rows = table(secs.get("Repos", []))
    repos = []
    by_name = {}
    by_slug = {}
    repo_urls = {}
    seen_names = set()
    for r in raw_rows:
        lc = {k.strip().lower(): v for k, v in r.items()}
        name = _strip_local_cell(lc.get("name", ""))
        if not name or not _REPO_NAME_RE.match(name) or name.lower() in _NOT_REPO_NAMES:
            continue
        if name in seen_names:
            continue
        seen_names.add(name)
        co_raw = _strip_local_cell(lc.get("checkout", ""))
        co = os.path.expanduser(co_raw) if co_raw else (legacy_co if not repos else None)
        gh = _strip_local_cell(lc.get("github", ""))
        if not gh and org:
            gh = "%s/%s" % (org, name)
        url = _github_cell_url(gh) if gh else None
        if not url and co:
            url = normalize_repo_url(read_git_origin(co))
        entry = {
            "name": name,
            "checkout": co,
            "github": gh,
            "url": url,
            "default": not repos,
        }
        repos.append(entry)
        by_name[name] = entry
        if name.lower() not in by_name:
            by_name[name.lower()] = entry
        if url:
            slug = repo_slug(url)
            if slug:
                by_slug[slug.lower()] = entry
                repo_urls[slug] = url
                repo_urls[slug.lower()] = url
            repo_urls[name] = url
            if name.lower() not in repo_urls:
                repo_urls[name.lower()] = url

    if repos:
        def_entry = repos[0]
        def_co = def_entry["checkout"] or legacy_co
        def_url = def_entry["url"] or (normalize_repo_url(read_git_origin(def_co)) if def_co else None)
        return {
            "default_name": def_entry["name"],
            "default_checkout": def_co,
            "default_url": def_url,
            "repos": repos,
            "by_name": by_name,
            "by_slug": by_slug,
            "repo_urls": repo_urls,
        }
    def_url = normalize_repo_url(read_git_origin(legacy_co)) if legacy_co else None
    return {
        "default_name": "",
        "default_checkout": legacy_co,
        "default_url": def_url,
        "repos": [],
        "by_name": {},
        "by_slug": {},
        "repo_urls": {},
    }


def detect_checkout(board_path):
    """Read the default checkout path from LOCAL.md beside BOARD_PATH (Repos row 0, else
    checkout line), else None."""
    return read_local_repos(board_path)["default_checkout"]


def detect_repo_url(board_path):
    """Auto-detect https://<host>/<org>/<repo> from LOCAL.md beside BOARD_PATH (Repos table
    configured GitHub name first, else checkout .git/config origin), else None."""
    return read_local_repos(board_path)["default_url"]


def repo_slug(repo_url):
    if not repo_url:
        return ""
    m = re.match(r"^https?://[^/]+/(.+)$", repo_url.rstrip("/"))
    return m.group(1) if m else ""


def repo_host(repo_url):
    if repo_url:
        m = re.match(r"^(https?://[^/]+)/", repo_url.rstrip("/") + "/")
        if m:
            return m.group(1)
    return "https://github.com"


def worktree_folder(cell, main_checkout=None):
    """Extract a row's worktree folder (first backticked path, else first path-like token)."""
    raw = (cell or "").strip()
    if not raw or plain(raw).lower() in NONE:
        return None
    m = _BACKTICK_RE.search(raw)
    cand = m.group(1).strip() if m else raw.split(";")[0].strip()
    if not cand or cand.lower() in NONE:
        return None
    cand = os.path.expanduser(cand)
    if os.path.isabs(cand):
        return cand
    if main_checkout:
        joined = os.path.normpath(os.path.join(main_checkout, cand))
        if "/" in cand or os.path.exists(joined):
            return joined
    if "/" in cand and os.path.exists(cand):
        return os.path.abspath(cand)
    return None


def _match_checkout_repo(wt, repos):
    """Return the LOCAL.md Repos entry whose Checkout contains WT (or WT's linked-worktree
    common repo dir), preferring the longest matching Checkout prefix, else None."""
    if not wt or not repos:
        return None
    cands = [os.path.realpath(os.path.abspath(wt))]
    cparent = _git_common_parent(wt)
    if cparent:
        cands.append(os.path.realpath(os.path.abspath(cparent)))
    best, best_len = None, -1
    for entry in repos:
        co = entry.get("checkout")
        if not co:
            continue
        co_real = os.path.realpath(os.path.abspath(co))
        for cp in cands:
            if cp == co_real or cp.startswith(co_real + os.sep):
                if len(co_real) > best_len:
                    best, best_len = entry, len(co_real)
    return best


def detect_row_repo(worktree_cell, main_checkout=None, default_repo_url=None, cache=None,
                    repo_cell=None, local_repos=None, default_override=False):
    """Resolve an Active row's repo URL: Repo cell in LOCAL.md Repos table / explicit GitHub
    slug first, then Worktree matched against LOCAL.md Repos checkouts (configured GitHub name
    over fork origin), then worktree .git/config origin, then default_repo_url."""
    lr = local_repos if isinstance(local_repos, dict) else None
    rc = _strip_local_cell(repo_cell) if repo_cell else ""
    row_co = main_checkout
    explicit_non_default = False
    unmapped_repo = False
    if rc:
        if lr:
            entry = lr["by_name"].get(rc) or lr["by_name"].get(rc.lower()) or lr["by_slug"].get(rc.lower())
            if entry is not None:
                if entry.get("default") and default_override and default_repo_url:
                    return default_repo_url
                if entry.get("url"):
                    return entry["url"]
                row_co = entry.get("checkout") or (main_checkout if entry.get("default") else None)
                explicit_non_default = not entry.get("default")
            else:
                direct = _github_cell_url(rc, host=repo_host(default_repo_url))
                if direct:
                    return direct
                row_co = None
                explicit_non_default = True
                unmapped_repo = True
        else:
            direct = _github_cell_url(rc, host=repo_host(default_repo_url))
            if direct:
                return direct
            row_co = None
            explicit_non_default = True
            unmapped_repo = True
    fallback = None if explicit_non_default else default_repo_url
    wt = worktree_folder(worktree_cell, row_co)
    if not wt:
        return fallback
    if explicit_non_default:
        # An explicit non-default Repo without a URL must never inherit main_checkout or another repo.
        if lr and lr.get("repos"):
            matched_other = _match_checkout_repo(wt, lr["repos"])
            if matched_other is not None and (
                unmapped_repo or matched_other.get("name", "").lower() != rc.lower()
            ):
                return None
        if main_checkout:
            wt_real = os.path.realpath(os.path.abspath(wt))
            co_real = os.path.realpath(os.path.abspath(main_checkout))
            cparent = _git_common_parent(wt)
            cands = [wt_real] + ([os.path.realpath(os.path.abspath(cparent))] if cparent else [])
            if any(cp == co_real or cp.startswith(co_real + os.sep) for cp in cands):
                return None
    if lr and lr.get("repos") and not explicit_non_default:
        matched = _match_checkout_repo(wt, lr["repos"])
        if matched is not None and matched.get("url"):
            if matched.get("default") and default_override and default_repo_url:
                return default_repo_url
            return matched["url"]
    if cache is not None and wt in cache:
        found = cache[wt]
    else:
        found = normalize_repo_url(read_git_origin(wt))
        if cache is not None:
            cache[wt] = found
    if explicit_non_default and found and default_repo_url and repo_slug(found).lower() == repo_slug(default_repo_url).lower():
        return None
    return found or fallback


def _ref_slug_for_prefix(raw_pfx, row_slug, repo_urls=None):
    """Resolve an optional ref prefix ('alpha' or 'org/repo') to a lowercase 'org/repo' slug."""
    if not raw_pfx or raw_pfx.lower() in _NOT_REPO_NAMES:
        return row_slug
    if repo_urls:
        u = repo_urls.get(raw_pfx) or repo_urls.get(raw_pfx.lower())
        if u:
            return repo_slug(u).lower()
    if "/" in raw_pfx:
        return raw_pfx.lower()
    return ""


def collect_known_prs(data):
    """Set of (repo_slug_lower, num) pairs for PRs seen in PRs owned or 'PR [repo]#N' text."""
    prs = set()
    def_slug = repo_slug(data.get("default_repo_url")).lower()
    repo_urls = data.get("repo_urls") or {}

    def add_pr_refs(text, row_slug, allow_bare=True):
        for m in _PR_LIST_RE.finditer(text or ""):
            for rm in _LINK_TOKEN_RE.finditer(m.group(1)):
                raw_pfx = rm.group(1) or ""
                if raw_pfx.lower() in ("issue", "issues"):
                    continue
                is_bare = (not raw_pfx) or (raw_pfx.lower() in _NOT_REPO_NAMES)
                if is_bare and not allow_bare:
                    continue
                sk = _ref_slug_for_prefix(raw_pfx, row_slug, repo_urls)
                if sk or is_bare:
                    prs.add((sk, rm.group(2)))

    for a in data["active"]:
        unres = bool(a.get("repo_unresolved"))
        slug = "" if unres else (repo_slug(a.get("repo_url")).lower() or def_slug)
        for p in a["prs"]:
            raw_pfx = p.get("repo") or ""
            is_bare = not raw_pfx
            if is_bare and unres:
                continue
            sk = _ref_slug_for_prefix(raw_pfx, slug, repo_urls)
            if sk or is_bare:
                prs.add((sk, p["num"]))
        for col in ("Issues / PRs", "Waits on", "Next action"):
            add_pr_refs(a["raw"].get(col, ""), slug, allow_bare=not unres)
    for d in data["decisions"]:
        unres = bool(d.get("repo_unresolved"))
        slug = "" if unres else (repo_slug(d.get("repo_url")).lower() or def_slug)
        add_pr_refs(d["question"], slug, allow_bare=not unres)
    for w in data["watching"]:
        slug = repo_slug(w.get("repo_url")).lower() or def_slug
        for txt in (w["item"], w["condition"], w["action"]):
            add_pr_refs(txt, slug, allow_bare=True)
    return prs


def annotate_row_repos(data, board_path=None, default_repo_url=None, main_checkout=None):
    """Attach default repo_url, LOCAL.md repo_urls map, and known_prs to DATA.

    Consistent with board.py and BOARD.template.md, a bare '#N' always refers to the default
    repository; 'repo#N' (from LOCAL.md's ## Repos table, taking configured GitHub names ahead
    of fork worktree origins) or 'org/repo#N' names another repository.
    """
    lr = read_local_repos(board_path) if board_path else read_local_repos(None)
    main_co = main_checkout if main_checkout is not None else lr["default_checkout"]
    has_override = bool(default_repo_url)
    def_url = default_repo_url or lr["default_url"] or (
        normalize_repo_url(read_git_origin(main_co)) if main_co else None
    )
    def_slug = repo_slug(def_url)
    repo_urls = dict(lr["repo_urls"])
    if has_override and lr["default_name"] and def_url:
        repo_urls[lr["default_name"]] = def_url
        repo_urls[lr["default_name"].lower()] = def_url
    if def_url and def_slug:
        repo_urls.setdefault(def_slug.lower(), def_url)
    for a in data["active"]:
        a["repo_url"] = def_url
        a["repo_unresolved"] = False
        a["repo_prefix"] = ""
        if a["prs"] and (def_slug or repo_urls):
            deduped, seen_prs = [], set()
            for p in a["prs"]:
                sk = _ref_slug_for_prefix(p.get("repo") or "", def_slug.lower(), repo_urls)
                pk = (sk or (p.get("repo") or "").lower(), p["num"])
                if pk not in seen_prs:
                    seen_prs.add(pk)
                    deduped.append(p)
            a["prs"] = deduped
    for d in data["decisions"]:
        d["repo_url"] = def_url
        d["repo_unresolved"] = False
        d["repo_prefix"] = ""
    for w in data["watching"]:
        w["repo_url"] = def_url
        w["repo_unresolved"] = False
        w["repo_prefix"] = ""
    data["default_repo_url"] = def_url
    data["repo_urls"] = repo_urls
    data["known_prs"] = collect_known_prs(data)
    return data


def resolve_ref_url(explicit_slug, num, row_repo, known_prs=None, is_pr=False, repo_urls=None):
    """Build https://<host>/<org>/<repo>/(pull|issues)/<num> for a reference, or None."""
    if explicit_slug:
        mapped = (repo_urls.get(explicit_slug) or repo_urls.get(explicit_slug.lower())) if repo_urls else None
        if mapped:
            target = mapped
            slug_key = repo_slug(mapped).lower()
        elif "/" in explicit_slug:
            host = repo_host(row_repo)
            target = "%s/%s" % (host, explicit_slug)
            slug_key = explicit_slug.lower()
        else:
            return None
    elif row_repo:
        target = row_repo
        slug_key = repo_slug(row_repo).lower()
    else:
        return None
    in_prs = bool(known_prs and ((slug_key, num) in known_prs or num in known_prs))
    kind = "pull" if (is_pr or in_prs) else "issues"
    return "%s/%s/%s" % (target.rstrip("/"), kind, num)


def expand_repo_refs(text, repo_prefix="", repo_urls=None):
    """Prefix bare '#N' in TEXT with REPO_PREFIX (leaving explicit 'org/repo#N' or named
    'repo#N' untouched)."""
    if not repo_prefix or not text:
        return text

    def _sub(m):
        pfx = m.group(1) or ""
        num = m.group(2)
        if not pfx:
            return "%s#%s" % (repo_prefix, num)
        if pfx.lower() in _NOT_REPO_NAMES:
            return "%s %s#%s" % (pfx, repo_prefix, num)
        return m.group(0)

    return _LINK_TOKEN_RE.sub(_sub, text)


def style_link_spans(spans, repo_prefix="", repo_url=None, known_prs=None, blue_links=True,
                     repo_urls=None):
    """Expand bare '#N' with REPO_PREFIX, colour clickable links blue, and attach resolved URLs
    BEFORE clipping so truncated '#123…' tokens never produce links to the wrong issue."""
    if not repo_prefix and not blue_links and not repo_url and not repo_urls:
        return spans
    out = []
    prev_text = ""
    for sp in spans:
        text, style = sp[0], sp[1]
        pos = 0
        for m in _LINK_TOKEN_RE.finditer(text):
            if m.start() > pos:
                chunk = text[pos:m.start()]
                out.append((chunk, style, None))
                prev_text += chunk
            raw_pfx = m.group(1) or ""
            num = m.group(2)
            pfx_low = raw_pfx.lower()
            is_pr = bool(_PR_PREFIX_RE.search(prev_text))
            if raw_pfx and pfx_low in _NOT_REPO_NAMES:
                if repo_prefix:
                    out.append((raw_pfx + " ", style, None))
                    prev_text += raw_pfx + " "
                    tok = "%s#%s" % (repo_prefix, num)
                else:
                    out.append((raw_pfx, style, None))
                    prev_text += raw_pfx
                    tok = "#" + num
                is_pr = False if pfx_low in ("issue", "issues") else True
                explicit = ""
            elif raw_pfx:
                has_mapped = bool(repo_urls and (raw_pfx in repo_urls or pfx_low in repo_urls))
                if "/" not in raw_pfx and not has_mapped:
                    out.append((m.group(0), style, None))
                    prev_text += m.group(0)
                    pos = m.end()
                    continue
                explicit = raw_pfx
                tok = m.group(0)
            else:
                explicit = ""
                tok = ("%s#%s" % (repo_prefix, num)) if repo_prefix else m.group(0)
            url = resolve_ref_url(
                explicit, num, repo_url, known_prs=known_prs, is_pr=is_pr, repo_urls=repo_urls
            )
            out.append((tok, "link" if blue_links else style, url if blue_links else None))
            prev_text += tok
            pos = m.end()
        if pos < len(text):
            tail = text[pos:]
            out.append((tail, style, None))
            prev_text += tail
    return out


# ── Styled span primitives (2-tuples or 3-tuples: (text, style[, url])) ──────


def spans_len(spans):
    return sum(str_width(s[0]) for s in spans)


def spans_plain(spans):
    return "".join(s[0] for s in spans)


def fit_spans(spans, width):
    """Clip spans to WIDTH display columns with '…'. Drops link URL and link colour if a link
    token is partially cut so truncated '#123…' never becomes a bogus link to #123."""
    if width <= 0:
        return []
    if spans_len(spans) <= width:
        return spans
    if width == 1:
        return [("…", "dim", None)]
    budget = width - 1
    out = []
    for sp in spans:
        text, style = sp[0], sp[1]
        url = sp[2] if len(sp) > 2 else None
        if budget <= 0:
            break
        w = str_width(text)
        if w <= budget:
            out.append((text, style, url))
            budget -= w
        else:
            part = slice_by_width(text, budget)
            if part:
                # Token was partially cut: drop URL and link styling so it won't mis-link.
                clipped_style = "dim" if style == "link" else style
                out.append((part, clipped_style, None))
            budget = 0
    out.append(("…", "dim", None))
    return out


def spans_to_ansi(spans, use_color=True, use_links=False):
    parts = []
    for sp in spans:
        text, style = sp[0], sp[1]
        url = sp[2] if len(sp) > 2 else None
        if not text:
            continue
        code = ANSI.get(style, "") if use_color else ""
        rendered = (code + text + ANSI_RESET) if code else text
        if use_links and url:
            parts.append((OSC8_OPEN % url) + rendered + OSC8_CLOSE)
        else:
            parts.append(rendered)
    return "".join(parts)


def line_entry(spans, item=None, section=None, group=None, is_header=False):
    return {
        "spans": spans,
        "item": item,
        "section": section,
        "group": group,
        "is_header": is_header,
    }


def _wrap_text(text, width):
    return textwrap.wrap(text, max(1, width), break_on_hyphens=False, break_long_words=False) or [""]


# ── Calm board renderer ───────────────────────────────────────────────────────


def filter_board(data, flt):
    if flt == "all":
        return data["decisions"], data["active"], data["watching"]
    if flt == "you":
        return data["decisions"], [a for a in data["active"] if a["needs_you"]], []
    if flt == "live":
        return data["decisions"], [a for a in data["active"] if a["state"] != "stopped"], data["watching"]
    if flt in VENDOR_FILTERS:
        return (
            [d for d in data["decisions"] if d["vendor"] == flt],
            [a for a in data["active"] if a["vendor"] == flt],
            [],
        )
    return data["decisions"], data["active"], data["watching"]


def _session_spans(item, dimmed=False):
    base, suffix, vendor = item["base"], item["suffix"], item["vendor"]
    if dimmed:
        return [(item["short"], "stopped")]
    if suffix:
        v_style = "agy" if vendor == "agy" else "dim"
        return ([(base, "normal")] if base else []) + [(suffix, v_style)]
    if vendor == "agy":
        return [(base, "normal"), (" (agy)", "agy")]
    if vendor == "copilot":
        return [(base, "normal"), (" (copilot)", "dim")]
    return [(base, "normal")]


def _pr_spans(prs, dimmed=False):
    if not prs:
        return []
    out = []
    shown = [p for p in prs if p["state"] not in ("merged", "closed")] or prs[:1]
    for idx, p in enumerate(shown[:2]):
        if idx:
            out.append(("  ", "normal"))
        num = ("%s#%s" % (p["repo"], p["num"])) if p.get("repo") else ("#" + p["num"])
        st, flag = p["state"], p["status"]
        if dimmed:
            out.append((num, "stopped"))
            if flag == "ok":
                out.append((" approved", "stopped"))
        elif flag == "fail":
            out.append((num, "normal"))
            out.append((" failing", "blocked_soft"))
        elif flag == "chg":
            out.append((num, "normal"))
            out.append((" changes req", "blocked_soft"))
        elif flag == "ok":
            out.append((num, "normal"))
            out.append((" approved", "run"))
        elif st in ("draft", "merged", "closed"):
            out.append((num, "dim"))
            out.append((" " + st, "dim"))
        else:
            out.append((num, "normal"))
    return out


def _prompt_vendor(session, model_cell, allow_suffix_fallback=False):
    """Return ('agy'|'claude'|'copilot'|'', base_name, suffix_text) for a worker row."""
    return parse_vendor(session, model_cell, allow_suffix_fallback=allow_suffix_fallback)


def build_view(data, width, done_n=None, flt="all", folds=None, blue_links=True, prompts=None,
               messages=None):
    """Build the board view as styled line_entry dicts."""
    width = max(1, width)
    folds = folds or set()
    decs, acts, wtcs = filter_board(data, flt)
    known_prs = data.get("known_prs") or set()
    repo_urls = data.get("repo_urls") or None
    active_by_sess = {a["session"]: a for a in data["active"] if a["session"]}
    out = []

    if data.get("error"):
        for wl in _wrap_text("Error: " + data["error"], width):
            out.append(line_entry(fit_spans([(wl, "blocked")], width)))
        out.append(line_entry([("", "normal")]))

    if flt != "all":
        out.append(line_entry(fit_spans([("Filter: %s  (f to change)" % flt, "you_soft")], width)))
        out.append(line_entry([("", "normal")]))

    # PROMPTS OPEN (from watcher.json; hidden only when armed with none open, or prompts is None)
    if isinstance(prompts, dict):
        pstatus = prompts.get("status")
        if pstatus == "stale":
            age = prompts.get("beat_age")
            msg = (
                "Prompts open: no watcher armed (state %s old)" % age
                if age else "Prompts open: no watcher armed"
            )
            for wl in _wrap_text(msg, width):
                out.append(line_entry(fit_spans([(wl, "you_soft")], width)))
            out.append(line_entry([("", "normal")]))
        elif pstatus == "armed":
            active_models = {a["session"]: a["raw"].get("Model / effort", "") for a in data["active"]}
            shown_prompts = []
            for p in prompts.get("prompts", ()):
                linked = active_by_sess.get(p["session"])
                vend, base, suffix = _prompt_vendor(
                    p["session"], active_models.get(p["session"], ""),
                    allow_suffix_fallback=(linked is None),
                )
                if flt in VENDOR_FILTERS and vend != flt:
                    continue
                shown_prompts.append({
                    "kind": "prompt",
                    "key": ("prompt", p["session"]),
                    "session": p["session"],
                    "short": p["short"],
                    "vendor": vend,
                    "base": base,
                    "suffix": suffix,
                    "wait_label": p["wait_label"],
                    "where": p["where"],
                    "linked": linked,
                    "repo_url": linked.get("repo_url") if linked else data.get("default_repo_url"),
                    "repo_unresolved": bool(linked and linked.get("repo_unresolved")),
                    "repo_prefix": linked.get("repo_prefix", "") if linked else "",
                })
            unread_names = [
                u for u in (prompts.get("unread") or ())
                if flt not in VENDOR_FILTERS
                or _prompt_vendor(u, active_models.get(u, ""), allow_suffix_fallback=(u not in active_by_sess))[0] == flt
            ]
            if shown_prompts:
                p_folded = "prompts" in folds
                phdr = [("%s PROMPTS OPEN (%d)" % ("▸" if p_folded else "▾", len(shown_prompts)), "blocked")]
                if p_folded:
                    phdr.append(("  (click to show)", "dim"))
                    out.append(line_entry(fit_spans(phdr, width), section="prompts", group="prompts", is_header=True))
                else:
                    out.append(line_entry(fit_spans(phdr, width), section="prompts", group="prompts", is_header=True))
                    for p in shown_prompts:
                        wait_sp = [("  " + p["wait_label"], "blocked_soft")]
                        sess_sp = _session_spans(p)
                        prefix = [("  ", "normal")] + sess_sp + wait_sp
                        # On narrow panes, trim the worker name first so waited minutes stay visible.
                        if spans_len(prefix) > width and width >= spans_len(wait_sp) + 4:
                            name_budget = width - 2 - spans_len(wait_sp)
                            prefix = [("  ", "normal"), (fit(p["short"], name_budget), "normal")] + wait_sp
                        loc = p["where"]
                        if not loc:
                            out.append(line_entry(fit_spans(prefix, width), item=p))
                        elif spans_len(prefix) + 2 + str_width(loc) <= width:
                            out.append(line_entry(fit_spans(prefix + [("  " + loc, "normal")], width), item=p))
                        else:
                            out.append(line_entry(fit_spans(prefix, width), item=p))
                            indent = "    " if width > 8 else "  "
                            avail = max(1, width - len(indent))
                            for wl in textwrap.wrap(loc, avail, break_on_hyphens=False, break_long_words=True) or [loc]:
                                out.append(line_entry(fit_spans([(indent + wl, "normal")], width), item=p))
                    if unread_names:
                        umsg = "  unread (source not checked): " + ", ".join(short_session(u) for u in unread_names)
                        out.append(line_entry(fit_spans([(umsg, "dim")], width)))
                out.append(line_entry([("", "normal")]))
            elif unread_names:
                umsg = "Prompts unread (source not checked): " + ", ".join(short_session(u) for u in unread_names)
                for wl in _wrap_text(umsg, width):
                    out.append(line_entry(fit_spans([(wl, "dim")], width)))
                out.append(line_entry([("", "normal")]))

    # MESSAGES (unsettled sends from sends/ & mailbox acks/; hidden when empty)
    if messages:
        shown_messages = []
        for m in messages:
            recip = m["recipient"]
            linked = (
                active_by_sess.get(recip)
                or active_by_sess.get(m["row"])
                or active_by_sess.get(m["worker"])
            )
            model_cell = linked["raw"].get("Model / effort", "") if linked else ""
            pv, base, suffix = _prompt_vendor(recip, model_cell, allow_suffix_fallback=(linked is None))
            vend = m["vendor"] or pv
            if flt in VENDOR_FILTERS and vend != flt:
                continue
            m_item = dict(m)
            m_item.update({
                "kind": "message",
                "rec_kind": m["kind"],
                "key": ("message", m["raw_id"]),
                "vendor": vend,
                "base": base,
                "suffix": suffix,
                "linked": linked,
                "repo_url": linked.get("repo_url") if linked else data.get("default_repo_url"),
                "repo_unresolved": bool(linked and linked.get("repo_unresolved")),
                "repo_prefix": linked.get("repo_prefix", "") if linked else "",
            })
            shown_messages.append(m_item)
        if shown_messages:
            m_folded = "messages" in folds
            has_urgent = any(m["status"] in ("failed", "unsure") for m in shown_messages)
            m_hstyle = "blocked" if has_urgent else "you"
            mhdr = [("%s MESSAGES (%d)" % ("▸" if m_folded else "▾", len(shown_messages)), m_hstyle)]
            if m_folded:
                mhdr.append(("  (click to show)", "dim"))
                out.append(line_entry(fit_spans(mhdr, width), section="messages", group="messages", is_header=True))
            else:
                out.append(line_entry(fit_spans(mhdr, width), section="messages", group="messages", is_header=True))
                for m in shown_messages:
                    state_sp = [(m["state_label"], m["state_style"])]
                    wait_sp = [("  " + m["wait_label"], "dim")] if m["wait_label"] else []
                    meta_sp = [("  ", "normal")] + state_sp + wait_sp
                    sess_sp = _session_spans(m)
                    prefix = [("  ", "normal")] + sess_sp + meta_sp
                    raw_snippet = m["preview"] or m["reason"]
                    is_peer = (m["rec_kind"] == "peer" and bool(m["sender_short"]))
                    peer_tag = ("from %s" % m["sender_short"]) if is_peer else ""
                    snippet = (
                        ("%s: %s" % (peer_tag, raw_snippet)) if (is_peer and raw_snippet)
                        else (peer_tag if is_peer else raw_snippet)
                    )
                    indent = "    " if width > 8 else "  "
                    avail = max(1, width - len(indent))

                    def _append_wrapped_snippet():
                        if is_peer and raw_snippet and str_width(peer_tag) + 2 + 6 > avail:
                            for wl in textwrap.wrap(peer_tag, avail, break_on_hyphens=False, break_long_words=True) or [peer_tag]:
                                out.append(line_entry(fit_spans([(indent + wl, "dim")], width), item=m))
                            snip_sp = style_link_spans(
                                [(indent + raw_snippet, "normal")],
                                repo_prefix=m["repo_prefix"], repo_url=m["repo_url"],
                                known_prs=known_prs, blue_links=blue_links, repo_urls=repo_urls,
                            )
                            out.append(line_entry(fit_spans(snip_sp, width), item=m))
                        elif snippet:
                            snip_sp = style_link_spans(
                                [(indent + snippet, "normal")],
                                repo_prefix=m["repo_prefix"], repo_url=m["repo_url"],
                                known_prs=known_prs, blue_links=blue_links, repo_urls=repo_urls,
                            )
                            out.append(line_entry(fit_spans(snip_sp, width), item=m))

                    inline_min = (str_width(peer_tag) + 2 + 6) if (is_peer and raw_snippet) else 8
                    if spans_len(prefix) <= width:
                        if not snippet:
                            out.append(line_entry(fit_spans(prefix, width), item=m))
                        elif spans_len(prefix) + 2 + inline_min <= width:
                            snip_sp = style_link_spans(
                                [("  " + snippet, "normal")],
                                repo_prefix=m["repo_prefix"], repo_url=m["repo_url"],
                                known_prs=known_prs, blue_links=blue_links, repo_urls=repo_urls,
                            )
                            out.append(line_entry(fit_spans(prefix + snip_sp, width), item=m))
                        else:
                            out.append(line_entry(fit_spans(prefix, width), item=m))
                            _append_wrapped_snippet()
                    else:
                        line1 = [("  ", "normal")] + sess_sp
                        wait_placed = False
                        if wait_sp and spans_len(line1) + spans_len(wait_sp) <= width:
                            line1 = line1 + wait_sp
                            wait_placed = True
                        if spans_len(line1) <= width:
                            out.append(line_entry(fit_spans(line1, width), item=m))
                        else:
                            # Wrap long recipient rather than dropping its suffix or vendor tag.
                            name_avail = max(1, width - 2)
                            full_label = spans_plain(sess_sp)
                            for wl in textwrap.wrap(
                                full_label, name_avail, break_on_hyphens=False, break_long_words=True
                            ) or [full_label]:
                                out.append(line_entry(fit_spans([("  " + wl, "normal")], width), item=m))
                        for wl in textwrap.wrap(
                            m["state_label"], avail, break_on_hyphens=False, break_long_words=True
                        ) or [m["state_label"]]:
                            out.append(line_entry(fit_spans([(indent + wl, m["state_style"])], width), item=m))
                        if m["wait_label"] and not wait_placed:
                            out.append(line_entry(fit_spans([(indent + m["wait_label"], "dim")], width), item=m))
                        _append_wrapped_snippet()
            out.append(line_entry([("", "normal")]))

    # WAITING ON YOU
    dec_folded = "decisions" in folds
    dhdr = [("%s WAITING ON YOU (%d)" % ("▸" if dec_folded else "▾", len(decs)), "you")]
    if dec_folded:
        dhdr.append(("  (click to show)", "dim"))
    out.append(line_entry(fit_spans(dhdr, width), section="decisions", group="decisions", is_header=True))
    if dec_folded:
        out.append(line_entry([("", "normal")]))
    else:
        if not decs:
            out.append(line_entry(fit_spans([("  none", "dim")], width)))
            out.append(line_entry([("", "normal")]))
        for d in decs:
            d_repo = d.get("repo_url")
            q_text = expand_repo_refs(d["question"], d.get("repo_prefix", ""), repo_urls=repo_urls)
            prefix = [("  ", "normal"), (d["num"], "you"), ("  ", "normal")]
            prefix.extend(_session_spans(d))
            if d["age"]:
                prefix.append((" (%s)" % d["age"], "dim"))
            prefix.append((": ", "dim"))
            p_len = spans_len(prefix)
            if p_len + 18 <= width:
                wrapped = _wrap_text(q_text, width - p_len)
                q_first = style_link_spans(
                    [(wrapped[0], "normal")], repo_url=d_repo, known_prs=known_prs,
                    blue_links=blue_links, repo_urls=repo_urls,
                )
                out.append(line_entry(fit_spans(prefix + q_first, width), item=d))
                rest = " ".join(wrapped[1:]) if len(wrapped) > 1 else ""
                if rest:
                    for wl in _wrap_text(rest, max(10, width - 6)):
                        cont = style_link_spans(
                            [("      " + wl, "normal")], repo_url=d_repo,
                            known_prs=known_prs, blue_links=blue_links, repo_urls=repo_urls,
                        )
                        out.append(line_entry(fit_spans(cont, width), item=d))
            else:
                out.append(line_entry(fit_spans(prefix, width), item=d))
                indent = "    " if width > 8 else "  "
                for wl in _wrap_text(q_text, max(1, width - len(indent))):
                    cont = style_link_spans(
                        [(indent + wl, "normal")], repo_url=d_repo,
                        known_prs=known_prs, blue_links=blue_links, repo_urls=repo_urls,
                    )
                    out.append(line_entry(fit_spans(cont, width), item=d))
            out.append(line_entry([("", "normal")]))

    # Active grouped by state (plain English headings, blank line between groups)
    grouped = {}
    for a in acts:
        g = a["state"] if a["state"] in ORDER else "other"
        grouped.setdefault(g, []).append(a)

    for g in list(ORDER) + (["other"] if "other" in grouped else []):
        rows = grouped.get(g, [])
        if not rows:
            continue
        title, hstyle = STATE_HEAD.get(g, OTHER_STATE_HEAD)
        is_stopped = (g == "stopped")
        g_folded = g in folds
        hdr = [("%s %s (%d)" % ("▸" if g_folded else "▾", title, len(rows)), hstyle)]
        if g_folded:
            hdr.append(("  (%s)" % ("click or s" if is_stopped else "click to show"), "dim"))
            out.append(line_entry(fit_spans(hdr, width), section=g, group=g, is_header=True))
            out.append(line_entry([("", "normal")]))
            continue
        out.append(line_entry(fit_spans(hdr, width), section=g, group=g, is_header=True))
        rows = sorted(rows, key=lambda r: (
            0 if r["ctx"] else 1,
            0 if r["owner_wait"] else 1,
            0 if r["has_pr_problem"] else 1,
            -r["age_mins"],
        ))
        for a in rows:
            rpref = a.get("repo_prefix", "")
            r_repo = a.get("repo_url")
            sp = [("  ", "normal")]
            sp.extend(_session_spans(a, dimmed=is_stopped))
            if a["age"]:
                sp.append(("  " + a["age"], "dim"))
            if a["ctx"]:
                sp.append(("  [%s]" % a["ctx"], "blocked_soft"))
            if a["prs"]:
                sp.append(("  ", "normal"))
                sp.extend(_pr_spans(a["prs"], dimmed=is_stopped))
            if a["job"] and not is_stopped and not job_in_text(a["job"], a["waits"]):
                sp.append(("  " + a["job"], "dim"))
            tail = a["waits"] or ("" if a["prs"] else a["issues"])
            if tail:
                tstyle = "you_soft" if (a["owner_wait"] and not is_stopped) else ("stopped" if is_stopped else "normal")
                sp.append(("  ", "normal"))
                sp.append((tail, tstyle))
            sp = style_link_spans(
                sp, repo_prefix=rpref, repo_url=r_repo, known_prs=known_prs,
                blue_links=blue_links, repo_urls=repo_urls,
            )
            out.append(line_entry(fit_spans(sp, width), item=a))
            if not is_stopped and a["next"]:
                nsp = [("    next: ", "dim")] + style_link_spans(
                    [(a["next"], "normal")], repo_prefix=rpref, repo_url=r_repo,
                    known_prs=known_prs, blue_links=blue_links, repo_urls=repo_urls,
                )
                out.append(line_entry(fit_spans(nsp, width), item=a))
        out.append(line_entry([("", "normal")]))

    # WATCHING
    if wtcs or flt in ("all", "live"):
        w_folded = "watching" in folds
        whdr = [("%s WATCHING (%d)" % ("▸" if w_folded else "▾", len(wtcs)), "head")]
        if w_folded:
            whdr.append(("  (click or w)", "dim"))
            out.append(line_entry(fit_spans(whdr, width), section="watching", group="watching", is_header=True))
        else:
            out.append(line_entry(fit_spans(whdr, width), section="watching", group="watching", is_header=True))
            if not wtcs:
                out.append(line_entry(fit_spans([("  none", "dim")], width)))
            for w in wtcs:
                w_repo = w.get("repo_url")
                sp = [("  ", "normal"), (w["item"], "normal")]
                if w["age"]:
                    sp.append((" (%s)" % w["age"], "dim"))
                if w["condition"]:
                    sp.append((": when " + w["condition"], "dim"))
                sp = style_link_spans(
                    sp, repo_url=w_repo, known_prs=known_prs, blue_links=blue_links,
                    repo_urls=repo_urls,
                )
                out.append(line_entry(fit_spans(sp, width), item=w))

    if done_n is not None:
        out.append(line_entry([("", "normal")]))
        out.append(line_entry(fit_spans([("done: %d (DONE.md)" % done_n, "dim")], width)))
    return out


def render_entries(text, width, done_count=None, flt="all", folds=None, now=None,
                   board_path=None, default_repo_url=None, blue_links=True, data=None, error=None,
                   prompts=None, messages=None):
    width = max(1, width)
    if data is None:
        data = parse_board(text, now=now, error=error)
        annotate_row_repos(data, board_path=board_path, default_repo_url=default_repo_url)
    return build_view(data, width, done_n=done_count, flt=flt, folds=folds, blue_links=blue_links,
                      prompts=prompts, messages=messages)


def render(text, width, done_count=None):
    """Plain view as (lines, kinds): kind 'head' for a section heading, else 'text'."""
    entries = render_entries(text, width, done_count=done_count, blue_links=False)
    return (
        [spans_plain(e["spans"]) for e in entries],
        ["head" if e["is_header"] else "text" for e in entries],
    )


# ── Detail & help overlays ────────────────────────────────────────────────────


def _item_links(item, repo_url, known_prs=None, repo_urls=None):
    """Collect deduplicated (label, full_url) pairs for every #N, repo#N, and org/repo#N in ITEM."""
    if item is None:
        return []
    row_repo = None if item.get("repo_unresolved") else (item.get("repo_url") or repo_url)
    texts = []
    kind = item["kind"]
    if kind == "decision":
        texts.append(item["question"])
        linked = item.get("linked")
        if linked:
            texts.extend([
                plain(linked["raw"].get("PRs owned", "")),
                linked["issues"], linked["waits"], linked["next"],
            ])
    elif kind == "active":
        texts.extend([
            plain(item["raw"].get("PRs owned", "")),
            item["issues"], item["waits"], item["next"],
        ])
        for d in item["decisions"]:
            texts.append(d["question"])
    elif kind == "watching":
        texts.extend([item["item"], item["condition"], item["action"]])
    elif kind == "prompt":
        texts.append(item.get("where", ""))
        linked = item.get("linked")
        if linked:
            texts.extend([
                plain(linked["raw"].get("PRs owned", "")),
                linked["issues"], linked["waits"], linked["next"],
            ])
            for d in linked.get("decisions", ()):
                texts.append(d["question"])
    elif kind == "message":
        texts.extend([item.get("preview", ""), item.get("reason", "")])
        linked = item.get("linked")
        if linked:
            texts.extend([
                plain(linked["raw"].get("PRs owned", "")),
                linked["issues"], linked["waits"], linked["next"],
            ])

    seen, links = set(), []
    for txt in texts:
        for m in _LINK_TOKEN_RE.finditer(txt or ""):
            raw_pfx = m.group(1) or ""
            num = m.group(2)
            pfx_low = raw_pfx.lower()
            is_pr = bool(_PR_PREFIX_RE.search((txt or "")[:m.start()]))
            if raw_pfx and pfx_low in _NOT_REPO_NAMES:
                explicit = ""
                is_pr = False if pfx_low in ("issue", "issues") else True
            elif raw_pfx:
                has_mapped = bool(repo_urls and (raw_pfx in repo_urls or pfx_low in repo_urls))
                if "/" not in raw_pfx and not has_mapped:
                    continue
                explicit = raw_pfx
            else:
                explicit = ""
            url = resolve_ref_url(
                explicit, num, row_repo, known_prs=known_prs, is_pr=is_pr, repo_urls=repo_urls
            )
            if not url or url in seen:
                continue
            seen.add(url)
            links.append((m.group(0), url))
    return links


def build_detail_lines(item, width, repo_url=None, known_prs=None, blue_links=True, repo_urls=None):
    """Render every field of a Decision, Active row, Watching, Prompt, or Message row, wrapped to WIDTH."""
    width = max(1, width)
    out = []
    item_repo = (
        None if (item and item.get("repo_unresolved"))
        else ((item.get("repo_url") if item else None) or repo_url)
    )

    def add_field(label, value, val_style="normal", raw_spans=None):
        if raw_spans is None and (not value or value.lower() in NONE):
            return
        lbl = "%-9s" % (label + ":")
        if raw_spans is not None:
            out.append(fit_spans([(lbl, "dim")] + raw_spans, width))
            return
        val_w = max(8, width - len(lbl))
        wrapped = _wrap_text(value, val_w)
        first = style_link_spans([(wrapped[0], val_style)], repo_url=item_repo,
                                 known_prs=known_prs, blue_links=blue_links, repo_urls=repo_urls)
        out.append(fit_spans([(lbl, "dim")] + first, width))
        for cont in wrapped[1:]:
            csp = style_link_spans([(cont, val_style)], repo_url=item_repo,
                                   known_prs=known_prs, blue_links=blue_links, repo_urls=repo_urls)
            out.append(fit_spans([(" " * len(lbl), "normal")] + csp, width))

    def add_linked(linked):
        if not linked:
            return
        out.append([("", "normal")])
        _t, st_style = STATE_HEAD.get(linked["state"], OTHER_STATE_HEAD)
        st_line = [(linked["state_raw"], st_style)]
        if linked["ctx"]:
            st_line.append(("  [%s]" % linked["ctx"], "blocked_soft"))
        add_field("State", "", raw_spans=st_line)
        add_field("Repo", plain(linked["raw"].get("Repo", "")), "dim")
        add_field("PRs", plain(linked["raw"].get("PRs owned", "")), "normal")
        add_field("Next", linked["next"], "normal")
        add_field("Branch", plain(linked["raw"].get("Worktree / branch", "")), "dim")
        add_field("Jobs", plain(linked["raw"].get("Jobs (ID, output)", "")), "run")
        add_field("Handoff", plain(linked["raw"].get("Handoff", "")), "dim")

    def add_links():
        if not blue_links:
            return
        links = _item_links(item, repo_url, known_prs, repo_urls=repo_urls)
        if not links:
            return
        out.append([("", "normal")])
        out.append(fit_spans([("Links:", "dim")], width))
        for _tag, url in links:
            out.append(fit_spans([("  ", "normal"), (url, "link", url)], width))

    if item is None:
        return [fit_spans([("Select a row to inspect its full details.", "dim")], width)]

    kind = item["kind"]
    if kind == "decision":
        hdr = [(item["num"] + "  ", "you")] + _session_spans(item)
        if item["age"]:
            hdr.append(("  (" + item["age"] + " ago)", "dim"))
        out.append(fit_spans(hdr, width))
        add_field("Asked", item["asked"], "dim")
        add_field("Question", item["question"], "normal")
        add_linked(item.get("linked"))
        add_links()
        return out

    if kind == "prompt":
        hdr = _session_spans(item) + [("  prompt open", "blocked_soft")]
        if item.get("wait_label"):
            hdr.append(("  (" + item["wait_label"] + ")", "dim"))
        out.append(fit_spans(hdr, width))
        if item.get("session") and item["session"] != item.get("short"):
            add_field("Session", item["session"], "dim")
        add_field("Waited", item.get("wait_label", ""), "blocked_soft")
        add_field("Where", item.get("where", ""), "normal")
        add_linked(item.get("linked"))
        add_links()
        return out

    if kind == "message":
        hdr = _session_spans(item) + [("  " + item["state_label"], item["state_style"])]
        if item.get("wait_label"):
            hdr.append(("  (" + item["wait_label"] + ")", "dim"))
        out.append(fit_spans(hdr, width))
        st_val = item["state_label"] + (
            (" (%s)" % item["reason_kind"]) if item.get("reason_kind") else ""
        )
        add_field("State", st_val, item["state_style"])
        add_field("To", item.get("recipient", ""), "normal")
        add_field("From", item.get("sender", ""), "dim")
        rec_kind = item.get("rec_kind") or "send"
        kind_val = rec_kind + (
            (" [%s]" % item["delivery_mode"]) if item.get("delivery_mode") else ""
        )
        add_field("Kind", kind_val, "dim")
        w_at = item.get("written_at", "")
        w_lbl = item.get("wait_label", "")
        written_val = ("%s (%s ago)" % (w_at, w_lbl)) if (w_at and w_lbl) else (w_at or w_lbl)
        add_field("Written", written_val, "dim")
        if item.get("finished_at") and item.get("status") in ("failed", "unsure"):
            add_field("Ended", item["finished_at"], "dim")
        add_field("Message", item.get("preview", ""), "normal")
        if item.get("reason") and item["reason"] != item.get("preview"):
            r_style = "blocked_soft" if item.get("status") in ("failed", "unsure") else "dim"
            add_field("Reason", item["reason"], r_style)
        add_field("Send id", item.get("id", ""), "dim")
        if item.get("id"):
            if item.get("status") == "queued" or item.get("has_live_orch"):
                add_field("Remove", "board.py sends --ack " + item["id"] + " (withdraws unread)", "dim")
            elif item.get("status") in ("failed", "unsure"):
                add_field("Ack", "board.py sends --ack " + item["id"], "dim")
        add_linked(item.get("linked"))
        add_links()
        return out

    if kind == "active":
        r = item["raw"]
        _t, st_style = STATE_HEAD.get(item["state"], OTHER_STATE_HEAD)
        hdr = _session_spans(item) + [("  " + item["state"], st_style)]
        if item["age"]:
            hdr.append((" (" + item["age"] + ")", "dim"))
        if item["ctx"]:
            hdr.append(("  [%s]" % item["ctx"], "blocked_soft"))
        out.append(fit_spans(hdr, width))
        add_field("State", item["state_raw"], st_style)
        add_field("Waits", item["waits"], "you_soft" if item["owner_wait"] else "normal")
        add_field("Next", item["next"], "normal")
        if item["prs"]:
            pr_sp = style_link_spans(
                _pr_spans(item["prs"]), repo_prefix=item.get("repo_prefix", ""),
                repo_url=item_repo, known_prs=known_prs, blue_links=blue_links,
                repo_urls=repo_urls,
            )
            add_field("PRs", "", raw_spans=pr_sp)
            raw_prs = plain(r.get("PRs owned", ""))
            if raw_prs and raw_prs.lower() not in NONE:
                add_field("PR text", raw_prs, "dim")
        add_field("Repo", plain(r.get("Repo", "")), "dim")
        add_field("Issues", item["issues"], "normal")
        add_field("Jobs", plain(r.get("Jobs (ID, output)", "")), "run")
        add_field("Model", plain(r.get("Model / effort", "")), "agy" if item["vendor"] == "agy" else "dim")
        add_field("Kind", plain(r.get("Kind", "")), "dim")
        add_field("Branch", plain(r.get("Worktree / branch", "")), "dim")
        add_field("Handoff", plain(r.get("Handoff", "")), "dim")
        add_field("Contact", plain(r.get("In contact with", "")), "dim")
        add_field("Session", plain(r.get("Session id", "")), "dim")
        for d in item["decisions"]:
            add_field(d["num"], d["question"], "you_soft")
        add_links()
        return out

    if kind == "watching":
        hdr = [(item["item"], "bold")]
        if item["age"]:
            hdr.append(("  (added " + item["added"] + ", " + item["age"] + ")", "dim"))
        out.append(fit_spans(hdr, width))
        add_field("When", item["condition"], "normal")
        add_field("Action", item["action"], "you_soft")
        if not item["age"]:
            add_field("Added", item["added"], "dim")
        add_links()
        return out

    return out


def build_help_lines(width):
    width = max(1, width)
    rows = [
        ("Scroll", "j/k or ↑/↓ line · mouse wheel · Space/b or PgDn/PgUp page · g/G top/bottom"),
        ("Sections", "Tab or ] next section · Shift-Tab or [ previous section"),
        ("Fold", "click any section header · s stopped · w watching · z current section"),
        ("Inspect", "click any row for detail + URLs · or o/Enter pick, Enter open · Esc/click outside close"),
        ("Filter", "f cycle (all/you/live/agy/claude/copilot) · u needs-you · l live-only"),
        ("Links", "Option+Cmd-click (or Cmd-click) any blue #N, repo#N, or org/repo#N"),
        ("Other", "r reload board · ? toggle help · q quit"),
    ]
    out = [fit_spans([("BOARD VIEW KEYS", "bold")], width), [("", "normal")]]
    for k, desc in rows:
        lbl = "%-10s " % k
        wrapped = _wrap_text(desc, max(10, width - len(lbl)))
        out.append(fit_spans([(lbl, "you_soft"), (wrapped[0], "normal")], width))
        for cont in wrapped[1:]:
            out.append(fit_spans([(" " * len(lbl), "normal"), (cont, "normal")], width))
    out.append([("", "normal")])
    out.append(fit_spans([("j/k scroll · Esc/q/?/Enter to close help.", "dim")], width))
    return out


# ── Optional usage.json persistent footer & background poll helpers ───────────


def default_usage_path(board):
    return os.path.join(os.path.dirname(os.path.abspath(board)), "usage.json")


def default_usage_accounts_path(usage_path):
    if not usage_path or os.path.basename(usage_path) != "usage.json":
        return None
    return os.path.join(os.path.dirname(os.path.abspath(usage_path)), "usage-accounts.json")


def default_usage_poll_state_path(usage_path):
    if not usage_path or os.path.basename(usage_path) != "usage.json":
        return None
    return os.path.join(os.path.dirname(os.path.abspath(usage_path)), ".usage.json.poll.json")


def default_watcher_path():
    base = os.environ.get("BOARD_AGY_STATE") or os.path.join(
        os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"),
        "orchestrator-kit", "agy",
    )
    return os.path.join(os.path.abspath(base), "watcher.json")


def _watch_stale_secs():
    try:
        look = float(os.environ.get("BOARD_WATCH_LOOK", WATCH_LOOK_DEFAULT))
    except ValueError:
        look = WATCH_LOOK_DEFAULT
    if not math.isfinite(look) or look <= 0:
        look = WATCH_LOOK_DEFAULT
    return 3.0 * look + 60.0


def _proc_alive(pid, expected_start=None):
    if isinstance(pid, bool):
        return False
    try:
        pid_i = int(pid)
    except (TypeError, ValueError):
        return False
    if pid_i <= 0:
        return False
    proc_root = os.environ.get("BOARD_PROC") or "/proc"
    try:
        with open(os.path.join(proc_root, str(pid_i), "stat"), encoding="utf-8", errors="replace") as fh:
            raw = fh.read()
    except OSError:
        return False
    end = raw.rfind(")")
    if end < 0:
        return False
    fields = raw[end + 1:].split()
    if len(fields) < 20 or fields[0] in ("Z", "X", "x") or not fields[19].isdigit():
        return False
    return expected_start is None or str(fields[19]) == str(expected_start)


def _fmt_prompt_wait(delta_secs):
    mins = max(0, int(delta_secs // 60))
    if mins < 60:
        return "%dm" % mins
    hours, rem_m = divmod(mins, 60)
    return ("%dh%02dm" % (hours, rem_m)) if rem_m else ("%dh" % hours)


def _now_epoch(now=None):
    if now is None and not os.environ.get("BOARD_NOW", "").strip():
        return time.time()
    dt = current_now(now)
    return float(time.mktime(dt.timetuple()))


def read_watcher_entry(watcher_path, board_path):
    """Read BOARD_PATH's entry from WATCHER_PATH (strictly read-only, non-symlink, bounded),
    else None."""
    if not watcher_path or not board_path:
        return None
    try:
        raw, st = _read_bounded_tail(watcher_path, 2 * 1024 * 1024)
        if not raw or st.st_size > 2 * 1024 * 1024:
            return None
        data = json.loads(raw.decode("utf-8", "replace"))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    key = os.path.realpath(os.path.abspath(str(board_path)))
    entry = data.get(key)
    return entry if isinstance(entry, dict) else None


def parse_watcher_prompts(entry, now=None, check_pid=True):
    """Parse one board's watcher.json entry into {'status', 'prompts', 'unread', 'beat_age'}.

    status: 'stale' (no entry, unreadable/symlinked watcher.json, old/invalid beat, or dead/zombie
    watcher PID: render no-watcher-armed notice and never show stale prompts), or 'armed' (live
    non-zombie watcher with fresh beat: render verified open prompts sorted longest-waiting first,
    suppressing unverified open_unread entries into 'unread', or nothing when none is open).
    """
    if not isinstance(entry, dict):
        return {"status": "stale", "prompts": [], "unread": [], "beat_age": ""}
    now_ep = _now_epoch(now)
    beat = _finite_pct(entry.get("beat"))
    pid = entry.get("pid")
    max_age = _watch_stale_secs()
    beat_delta = (now_ep - beat) if beat is not None else None
    beat_fresh = (beat_delta is not None and -_FUTURE_TS_SLACK_SECS <= beat_delta <= max_age)
    pid_ok = (
        isinstance(pid, int) and not isinstance(pid, bool)
        and (not check_pid or _proc_alive(pid, entry.get("pid_start")))
    )
    if not (beat_fresh and pid_ok):
        if beat_delta is not None and beat_delta >= 60.0:
            beat_age = _fmt_usage_age(beat_delta)
        elif beat_delta is not None and beat_delta >= 0.0:
            beat_age = "<1m"
        else:
            beat_age = ""
        return {"status": "stale", "prompts": [], "unread": [], "beat_age": beat_age}

    raw_unread = entry.get("open_unread")
    unread_set = set(u for u in raw_unread if isinstance(u, str)) if isinstance(raw_unread, list) else set()
    prompts = []
    unread_out = []
    raw_open = entry.get("open")
    if isinstance(raw_open, dict):
        for worker, val in raw_open.items():
            if not isinstance(worker, str):
                continue
            if not (isinstance(val, list) and len(val) in (2, 3)):
                continue
            opened_ep = _finite_pct(val[0])
            if opened_ep is None:
                continue
            if len(val) == 3 and val[2] is not None and not isinstance(val[2], str):
                continue
            sess = plain(worker)
            if not sess:
                continue
            if worker in unread_set:
                unread_out.append(sess)
                continue
            where = plain(val[2]) if len(val) >= 3 and isinstance(val[2], str) else ""
            wait_secs = max(0.0, now_ep - opened_ep)
            prompts.append({
                "session": sess,
                "short": short_session(sess),
                "opened_ep": opened_ep,
                "wait_secs": wait_secs,
                "wait_label": _fmt_prompt_wait(wait_secs),
                "where": where,
            })
    prompts.sort(key=lambda p: (p["opened_ep"], p["session"]))
    unread_out.sort()
    return {"status": "armed", "prompts": prompts, "unread": unread_out, "beat_age": ""}


def _prompts_view_key(prompts_info):
    if not isinstance(prompts_info, dict):
        return None
    return (
        prompts_info.get("status"),
        prompts_info.get("beat_age"),
        tuple((p["session"], p["wait_label"], p["where"]) for p in prompts_info.get("prompts", ())),
        tuple(prompts_info.get("unread", ())),
    )


_MSG_STATE_META = {
    "failed": ("failed", "blocked_soft", 0),
    "unsure": ("unsure", "blocked_soft", 1),
    "pending": ("pending", "you_soft", 2),
    "queued": ("queued (unread)", "you_soft", 3),
}


def _fmt_message_wait(delta_secs):
    secs = max(0.0, float(delta_secs))
    if secs < 60.0:
        return "<1m"
    mins = int(secs // 60)
    if mins < 60:
        return "%dm" % mins
    hours, rem_m = divmod(mins, 60)
    if hours < 24:
        return ("%dh%02dm" % (hours, rem_m)) if rem_m else ("%dh" % hours)
    days, rem_h = divmod(hours, 24)
    return ("%dd%dh" % (days, rem_h)) if rem_h else ("%dd" % days)


def _safe_text(val):
    return plain(val) if isinstance(val, str) else ""


def read_sends_records(board_path):
    """Read send/notice records for BOARD_PATH via herdr_workers.read_sends (strictly read-only)."""
    if herdr_workers is None or not board_path:
        return []
    try:
        recs = herdr_workers.read_sends(board_path)
    except (OSError, ValueError, TypeError, OverflowError, RecursionError):
        return []
    return recs if isinstance(recs, list) else []


def parse_sends_messages(records, now=None):
    """Filter raw read_sends() records to unsettled sends (pending, queued (unread), and
    unacknowledged failed/unsure), sorted by urgency then longest waiting first."""
    if not records:
        return []
    now_ep = _now_epoch(now)
    out = []
    for idx, r in enumerate(records):
        if not isinstance(r, dict):
            continue
        st = r.get("status")
        if not isinstance(st, str) or st not in _MSG_STATE_META:
            continue
        if r.get("acknowledged"):
            continue
        state_label, state_style, prio = _MSG_STATE_META[st]
        raw_id = r.get("id")
        rec_id_key = raw_id if (isinstance(raw_id, str) and raw_id) else ("idx", idx)
        rec_id = " ".join(strip_ctrl(raw_id).split()) if isinstance(raw_id, str) else ""
        if not rec_id:
            rec_id = "rec-%d" % idx
        rec_kind = _safe_text(r.get("kind")) or "send"
        recipient = _safe_text(r.get("recipient")) or _safe_text(r.get("worker")) or _safe_text(r.get("row")) or "?"
        worker = _safe_text(r.get("worker")) or recipient
        row_name = _safe_text(r.get("row")) or recipient
        sender = _safe_text(r.get("sender"))
        vendor_raw = _safe_text(r.get("vendor")).lower()
        vendor = vendor_raw if vendor_raw in ("agy", "claude", "copilot") else ""
        written_at = _safe_text(r.get("written_at"))
        finished_at = _safe_text(r.get("finished_at"))
        delivery_mode = _safe_text(r.get("delivery_mode"))
        reason_kind = _safe_text(r.get("reason_kind"))
        preview = _safe_text(r.get("preview"))
        reason = _safe_text(r.get("reason"))
        w_ep = _finite_pct(r.get("written_epoch"))
        if w_ep is None and written_at:
            dt, _ = parse_timestamp(written_at)
            if dt is not None:
                try:
                    w_ep = float(time.mktime(dt.timetuple()))
                except (OverflowError, ValueError):
                    w_ep = None
        waited_raw = _finite_pct(r.get("waited_seconds"))
        wait_secs = 0.0
        wait_label = ""
        if w_ep is not None:
            delta = now_ep - w_ep
            if math.isfinite(delta):
                wait_secs = max(0.0, delta)
                wait_label = _fmt_message_wait(wait_secs)
        if not wait_label and waited_raw is not None and waited_raw >= 0.0:
            wait_secs = float(waited_raw)
            wait_label = _fmt_message_wait(wait_secs)
        ack_key = r.get("ack_id") if isinstance(r.get("ack_id"), str) and r.get("ack_id") else (
            raw_id if isinstance(raw_id, str) and raw_id else ""
        )
        worker_raw = r.get("worker") if isinstance(r.get("worker"), str) and r.get("worker") else (
            r.get("recipient") if isinstance(r.get("recipient"), str) and r.get("recipient") else ""
        )
        has_live_orch = False
        if (
            rec_kind == "send" and worker_raw and isinstance(raw_id, str) and raw_id
            and herdr_workers is not None
        ):
            try:
                has_live_orch = bool(herdr_workers.mailbox_message_pending(worker_raw, raw_id))
            except (OSError, ValueError):
                has_live_orch = False
        out.append({
            "id": rec_id,
            "raw_id": rec_id_key,
            "kind": rec_kind,
            "status": st,
            "state_label": state_label,
            "state_style": state_style,
            "_prio": prio,
            "recipient": recipient,
            "short": short_session(recipient),
            "worker": worker,
            "worker_raw": worker_raw,
            "row": row_name,
            "sender": sender,
            "sender_short": short_session(sender) if sender else "",
            "vendor": vendor,
            "written_at": written_at,
            "written_epoch": w_ep,
            "finished_at": finished_at,
            "wait_secs": wait_secs,
            "wait_label": wait_label,
            "preview": preview,
            "reason": reason,
            "reason_kind": reason_kind,
            "delivery_mode": delivery_mode,
            "ack_key": ack_key,
            "has_live_orch": has_live_orch,
        })
    out.sort(key=lambda m: (
        m["_prio"],
        0 if m["wait_label"] else 1,
        -m["wait_secs"],
        m["id"],
        str(m["raw_id"]),
    ))
    return out


def _messages_view_key(messages):
    if not messages:
        return ()
    return tuple(
        (
            m["raw_id"], m["id"], m["status"], m["recipient"], m["worker"], m["row"], m["vendor"],
            m["sender"], m["kind"], m["written_at"], m["wait_label"], m["preview"],
            m["reason"], m["reason_kind"], m["delivery_mode"], m["finished_at"],
            m["has_live_orch"],
        )
        for m in messages
    )


_SENDS_DIRTY = object()
_ACK_WATCH_MAX_AGE_SECS = 7 * 24 * 3600


def _sends_watch_targets(records, now=None):
    """Extract lightweight (worker_raw, ack_key, id, pid, pid_start) watch targets from raw
    read_sends() records whose displayed state depends on mailbox acks/, orch/, or PID liveness
    (including recent acked_from_queued records promoted to delivered via acks/)."""
    now_ep = _now_epoch(now)
    targets = []
    for r in (records or ()):
        if not isinstance(r, dict) or r.get("acknowledged"):
            continue
        st = r.get("status")
        is_unsettled = isinstance(st, str) and st in _MSG_STATE_META
        is_acked_q = bool(r.get("acked_from_queued"))
        if not (is_unsettled or is_acked_q):
            continue
        if is_acked_q and not is_unsettled:
            fin_ep = _finite_pct(r.get("finished_epoch"))
            if fin_ep is not None and (now_ep - fin_ep) > _ACK_WATCH_MAX_AGE_SECS:
                continue
        raw_id = r.get("id") if isinstance(r.get("id"), str) else ""
        ack_k = r.get("ack_id") if isinstance(r.get("ack_id"), str) and r.get("ack_id") else raw_id
        w_raw = r.get("worker") if isinstance(r.get("worker"), str) and r.get("worker") else (
            r.get("recipient") if isinstance(r.get("recipient"), str) and r.get("recipient") else ""
        )
        pid = r.get("pid") if (st == "pending" and isinstance(r.get("pid"), int)
                               and not isinstance(r.get("pid"), bool)) else None
        pid_start = r.get("pid_start") if pid is not None else None
        targets.append((w_raw, ack_k, raw_id, pid, pid_start))
    return tuple(targets)


def _lstat_reg_sig(path, dir_fd=None):
    try:
        st = os.lstat(os.fsencode(str(path)), dir_fd=dir_fd)
    except (OSError, ValueError):
        return None
    if not stat.S_ISREG(st.st_mode):
        return None
    return (st.st_ino, st.st_mtime_ns, st.st_size)


def _sends_sig(watch_targets=None):
    """Lightweight dir_fd lstat/proc signature of sends/, mailbox acks/ & orch/, and pending PIDs."""
    if herdr_workers is None:
        return None
    sends_fd = herdr_workers._open_dir_chain_nofollow(herdr_workers.state_dir(), "sends")
    if sends_fd is None:
        return None
    try:
        st_dir = os.fstat(sends_fd)
        names = sorted(os.listdir(sends_fd))
        file_sigs = []
        for fn in names:
            if not fn.endswith(".json"):
                continue
            sig = _lstat_reg_sig(fn, dir_fd=sends_fd)
            if sig is not None:
                file_sigs.append((fn, sig))
    except OSError:
        return None
    finally:
        try:
            os.close(sends_fd)
        except OSError:
            pass
    base_state = herdr_workers.state_dir()
    target_sigs = []
    for item in (watch_targets or ()):
        w_raw, ack_k, rid, pid, pid_start = item
        a_sig = None
        o_sig = None
        if isinstance(w_raw, str) and herdr_workers.MAILBOX_NAME.match(w_raw):
            if ack_k and herdr_workers._safe_send_id(ack_k):
                ad_fd = herdr_workers._open_dir_chain_nofollow(base_state, "mailbox", w_raw, "acks")
                if ad_fd is not None:
                    try:
                        a_sig = _lstat_reg_sig("%s.json" % ack_k, dir_fd=ad_fd)
                    finally:
                        try:
                            os.close(ad_fd)
                        except OSError:
                            pass
            if rid and herdr_workers._safe_send_id(rid):
                od_fd = herdr_workers._open_dir_chain_nofollow(base_state, "mailbox", w_raw, "orch")
                if od_fd is not None:
                    try:
                        o_sig = _lstat_reg_sig("%s.json" % rid, dir_fd=od_fd)
                    finally:
                        try:
                            os.close(od_fd)
                        except OSError:
                            pass
        alive = herdr_workers.proc_alive(pid, pid_start) if pid is not None else None
        target_sigs.append((w_raw, ack_k, rid, a_sig, o_sig, alive))
    return ((st_dir.st_ino, st_dir.st_mtime_ns), tuple(file_sigs), tuple(target_sigs))


def _load_sends_snapshot(board_path, prev_targets=()):
    """Read sends/ & mailbox state with pre/post signature verification so an arrival or
    mailbox change mid-read is never paired with a stale empty snapshot."""
    pre_sig = _sends_sig(prev_targets)
    raw_sends = read_sends_records(board_path)
    msgs = parse_sends_messages(raw_sends)
    targets = _sends_watch_targets(raw_sends)
    if targets != prev_targets or _sends_sig(prev_targets) != pre_sig:
        return msgs, targets, _SENDS_DIRTY
    return msgs, targets, pre_sig


def read_usage(path):
    """Read optional usage.json or usage-accounts.json (read-only). Returns dict or None."""
    if not path:
        return None
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError, RecursionError):
        return None


def _same_dir(a, b):
    if not a or not b:
        return False
    try:
        return (os.path.realpath(os.path.abspath(os.path.expanduser(str(a))))
                == os.path.realpath(os.path.abspath(os.path.expanduser(str(b)))))
    except (OSError, UnicodeError):
        return False


def read_active_claude_dir(state_dir):
    """Read the active Claude config folder from account.env (or LOCAL.md fallback), else None."""
    if not state_dir:
        return None
    base = os.path.abspath(state_dir)
    env_file = os.path.join(base, "account.env")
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
    local_file = os.path.join(base, "LOCAL.md")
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


def _valid_usage_dt(dt):
    return dt if (dt is not None and dt.year >= 2000) else None


def _fmt_usage_age(delta_secs):
    mins = max(1, int(delta_secs // 60))
    if mins < 60:
        return "%dm" % mins
    hours = mins // 60
    if hours < 24:
        return "%dh" % hours
    return "%dd" % (hours // 24)


def _parse_epoch_or_iso(val):
    """Parse Unix epoch or ISO-8601 (naive local, UTC 'Z', or ±HH:MM offset) to local naive dt."""
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        if not math.isfinite(val):
            return None
        try:
            return datetime.datetime.fromtimestamp(val)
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
                epoch = calendar.timegm(dt.timetuple()) - offset_secs
                return datetime.datetime.fromtimestamp(epoch)
            return dt
        except (OSError, OverflowError, ValueError):
            continue
    return None


def _fmt_countdown(delta_secs):
    mins = max(1, int((delta_secs + 59) // 60))
    if mins < 60:
        return "%dm" % mins
    hours, rem_m = divmod(mins, 60)
    if hours < 24:
        return ("%dh%02dm" % (hours, rem_m)) if rem_m else ("%dh" % hours)
    days, rem_h = divmod(hours, 24)
    return ("%dd%dh" % (days, rem_h)) if rem_h else ("%dd" % days)


def _finite_pct(val):
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    try:
        f = float(val)
    except OverflowError:
        return None
    return f if math.isfinite(f) else None


def _window_state(win, now, is_stale=False):
    """Return (used_pct_or_None, countdown, stale_reset) for window WIN at NOW."""
    if not isinstance(win, dict):
        return None, "", False
    reset_dt = _valid_usage_dt(_parse_epoch_or_iso(win.get("resets_at")))
    if reset_dt is not None and now >= reset_dt:
        if is_stale:
            return None, "", True
        return 0, "", False
    used = _finite_pct(win.get("used_percentage"))
    rem = _finite_pct(win.get("remaining_percentage"))
    if used is not None:
        pct = int(round(max(0.0, min(100.0, used))))
    elif rem is not None:
        pct = int(round(max(0.0, min(100.0, 100.0 - rem))))
    else:
        return None, "", False
    cd = _fmt_countdown((reset_dt - now).total_seconds()) if reset_dt is not None else ""
    return pct, cd, False


def _usage_pct_style(used_pct):
    if used_pct >= 85:
        return "blocked"
    if used_pct > 50:
        return "you_soft"
    return "run"


def _usage_window_cell(used, cd, is_reset, pct_digits):
    if is_reset:
        return [("reset", "dim")]
    if used is None:
        return [("—", "dim")]
    pad = pct_digits - len(str(used))
    sp = ([(" " * pad, "normal")] if pad > 0 else []) + [("%d%%" % used, _usage_pct_style(used))]
    if cd:
        sp.append((" (%s)" % cd, "blocked_soft" if used >= 85 else "dim"))
    return sp


def _parse_timestamp_epoch(val):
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


def _parse_copilot_quota_snapshots(quota_snapshots, account=None):
    """Parse Copilot quotaSnapshots map into {used_percentage[, resets_at]}, or None."""
    if not isinstance(quota_snapshots, dict) or not quota_snapshots:
        return None
    account = account or {}
    bucket = None
    explicit = account.get("monthly_bucket")
    if isinstance(explicit, str) and explicit.strip():
        val = quota_snapshots.get(explicit.strip())
        bucket = val if isinstance(val, dict) else None
    else:
        for key in ("premium_interactions", "premium-interactions"):
            val = quota_snapshots.get(key)
            if isinstance(val, dict) and val.get("isUnlimitedEntitlement") is not True:
                ent = _finite_pct(val.get("entitlementRequests"))
                if ent is None or ent >= 0:
                    bucket = val
                    break
        if bucket is None:
            for key in sorted(quota_snapshots.keys()):
                val = quota_snapshots.get(key)
                if not isinstance(val, dict) or val.get("isUnlimitedEntitlement") is True:
                    continue
                ent = _finite_pct(val.get("entitlementRequests"))
                if ent is not None and ent < 0:
                    continue
                rem = _finite_pct(val.get("remainingPercentage"))
                if rem is not None or (ent is not None and ent > 0):
                    bucket = val
                    break
    if not isinstance(bucket, dict) or bucket.get("isUnlimitedEntitlement") is True:
        return None
    ent = _finite_pct(bucket.get("entitlementRequests"))
    if ent is not None and ent < 0:
        return None
    rem = _finite_pct(bucket.get("remainingPercentage"))
    used_req = _finite_pct(bucket.get("usedRequests"))
    overage = _finite_pct(bucket.get("overage"))
    if rem is not None:
        if overage is not None and overage > 0:
            used_pct = 100.0
        else:
            used_pct = round(max(0.0, min(100.0, 100.0 - rem)), 1)
    elif ent is not None and ent > 0 and used_req is not None and used_req >= 0:
        extra = overage if (overage is not None and overage > 0) else 0.0
        used_pct = round(max(0.0, min(100.0, ((used_req + extra) / ent) * 100.0)), 1)
    else:
        return None
    out = {"used_percentage": used_pct}
    reset_ms = _finite_pct(bucket.get("resetDateEpochMs"))
    reset_candidates = (
        bucket.get("resetDate"),
        bucket.get("resets_at"),
        (reset_ms / 1000.0) if reset_ms is not None else None,
    )
    for reset_val in reset_candidates:
        if reset_val is None:
            continue
        ep = _parse_timestamp_epoch(reset_val)
        if ep is not None and ep >= _MIN_VALID_EPOCH:
            out["resets_at"] = int(round(ep)) if isinstance(reset_val, (int, float)) else reset_val.strip()
            break
    return out


def _open_dir_nofollow(path, dir_fd=None):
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


def _extract_copilot_file_snapshots(raw, account=None):
    """Extract sorted (ts_epoch, ts_stamp, win) tuples from raw events.jsonl bytes."""
    if not raw or (b"quotaSnapshots" not in raw and b"quota_snapshots" not in raw):
        return ()
    found = []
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
        ts_ep = _parse_timestamp_epoch(ev.get("timestamp"))
        if ts_ep is None or ts_ep < _MIN_VALID_EPOCH:
            continue
        data = ev.get("data") if isinstance(ev.get("data"), dict) else {}
        qs = (
            data.get("quotaSnapshots")
            or data.get("quota_snapshots")
            or ev.get("quotaSnapshots")
            or ev.get("quota_snapshots")
        )
        win = _parse_copilot_quota_snapshots(qs, account=account)
        if win is None:
            continue
        ts_ep = float(int(ts_ep))
        ts_stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts_ep))
        found.append((ts_ep, ts_stamp, win))
    found.sort(key=lambda item: item[0], reverse=True)
    return tuple(found)


def read_copilot_session_quota(config_dir, account=None, now_epoch=None):
    """Passively scan newest <config_dir>/session-state/*/events.jsonl for the latest quotaSnapshot.

    Strictly read-only, symlink-safe (dir_fd + O_NOFOLLOW), bounded, and cached per-file on
    (ino, mtime_ns, size). Requires each event's own valid timestamp (never falls back to file
    mtime) and rejects future timestamps (> now + 300s).
    """
    if not config_dir or not isinstance(config_dir, str):
        return None
    now_ep = time.time() if now_epoch is None else float(now_epoch)
    max_ts = now_ep + _FUTURE_TS_SLACK_SECS
    sess_root = os.path.join(os.path.abspath(os.path.expanduser(config_dir)), "session-state")
    root_fd = _open_dir_nofollow(sess_root)
    if root_fd is None:
        return None
    bucket_key = None
    if isinstance(account, dict) and isinstance(account.get("monthly_bucket"), str):
        bucket_key = account["monthly_bucket"].strip() or None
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
            candidates.append((ev_st.st_mtime_ns, name, ev_st.st_ino, ev_st.st_size))
        candidates.sort(key=lambda item: (item[0], item[1]), reverse=True)
        best = None
        for mtime_ns, name, st_ino, st_size in candidates[:_COPILOT_SESSION_SCAN_LIMIT]:
            if best is not None and best[0] >= (mtime_ns / 1e9) + _FUTURE_TS_SLACK_SECS:
                break
            ckey = (sess_root, name, st_ino, mtime_ns, st_size, bucket_key)
            snaps = _COPILOT_SESSION_FILE_CACHE.get(ckey)
            if snaps is None:
                sub_fd = _open_dir_nofollow(name, dir_fd=root_fd)
                if sub_fd is None:
                    continue
                try:
                    raw, _st = _read_bounded_tail("events.jsonl", _COPILOT_SESSION_TAIL_BYTES, dir_fd=sub_fd)
                except OSError:
                    continue
                finally:
                    os.close(sub_fd)
                snaps = _extract_copilot_file_snapshots(raw, account=account)
                if len(_COPILOT_SESSION_FILE_CACHE) >= _COPILOT_SESSION_CACHE_MAX:
                    _COPILOT_SESSION_FILE_CACHE.clear()
                _COPILOT_SESSION_FILE_CACHE[ckey] = snaps
            for ts_ep, ts_stamp, win in snaps:
                if ts_ep <= max_ts:
                    if best is None or ts_ep > best[0]:
                        best = (ts_ep, ts_stamp, win)
                    break
        if best is None:
            return None
        return {"monthly": best[2], "updated_at": best[1], "updated_epoch": best[0]}
    finally:
        os.close(root_fd)


def _copilot_sessions_sig(accounts_data):
    """Lightweight stat-only signature for Copilot session-state folders in ACCOUNTS_DATA."""
    if not isinstance(accounts_data, dict):
        return None
    cfg_list = accounts_data.get("accounts")
    if not isinstance(cfg_list, list):
        return None
    sigs = []
    for item in cfg_list:
        if not isinstance(item, dict) or item.get("vendor") != "copilot":
            continue
        cfg_dir = item.get("config_dir")
        if not isinstance(cfg_dir, str) or not cfg_dir.strip():
            continue
        sess_root = os.path.join(os.path.abspath(os.path.expanduser(cfg_dir)), "session-state")
        root_sig = None
        newest = None
        root_fd = _open_dir_nofollow(sess_root)
        if root_fd is not None:
            try:
                rst = os.fstat(root_fd)
                root_sig = (rst.st_ino, rst.st_mtime_ns, rst.st_size)
                for name in os.listdir(root_fd):
                    sub_fd = _open_dir_nofollow(name, dir_fd=root_fd)
                    if sub_fd is None:
                        continue
                    try:
                        st = os.stat("events.jsonl", dir_fd=sub_fd, follow_symlinks=False)
                    except OSError:
                        continue
                    finally:
                        os.close(sub_fd)
                    if not stat.S_ISLNK(st.st_mode) and stat.S_ISREG(st.st_mode):
                        cand = (st.st_mtime_ns, st.st_size, st.st_ino)
                        if newest is None or cand > newest:
                            newest = cand
            except OSError:
                pass
            finally:
                os.close(root_fd)
        sigs.append((cfg_dir, root_sig, newest))
    return tuple(sigs) if sigs else None


def merge_copilot_session_usage(usage_data, accounts_data, now=None):
    """Merge fresher passive Copilot session-file snapshots into a copy of USAGE_DATA (read-only)."""
    if not isinstance(accounts_data, dict):
        return usage_data
    cfg_list = accounts_data.get("accounts")
    if not isinstance(cfg_list, list):
        return usage_data
    now_dt = current_now(now)
    now_ep = time.mktime(now_dt.timetuple())
    raw_u = usage_data.get("accounts") if isinstance(usage_data, dict) else None
    existing = [dict(e) for e in raw_u if isinstance(e, dict)] if isinstance(raw_u, list) else []
    by_name_idx = {}
    for idx, entry in enumerate(existing):
        nm = entry.get("name")
        if isinstance(nm, str) and nm and nm not in by_name_idx:
            by_name_idx[nm] = idx

    changed = False
    for item in cfg_list:
        if not isinstance(item, dict) or item.get("vendor") != "copilot":
            continue
        nm = _clean_poll_label(item.get("name"))
        if not nm or item.get("monthly", True) is False:
            continue
        cfg_dir = item.get("config_dir")
        if not isinstance(cfg_dir, str) or not cfg_dir.strip():
            continue
        snap = read_copilot_session_quota(cfg_dir, account=item, now_epoch=now_ep)
        if snap is None:
            continue
        idx = by_name_idx.get(nm)
        if idx is not None:
            cur = existing[idx]
            cur_has_mo = _has_recorded_window(cur, False, False, allow_mo=True)
            cur_ep = _parse_timestamp_epoch(cur.get("updated_at"))
            if cur_has_mo and cur_ep is not None and cur_ep >= snap["updated_epoch"]:
                continue
            merged_entry = dict(cur)
            merged_entry["vendor"] = "copilot"
            merged_entry["monthly"] = dict(snap["monthly"])
            merged_entry["updated_at"] = snap["updated_at"]
            merged_entry["source"] = "session"
            existing[idx] = merged_entry
        else:
            by_name_idx[nm] = len(existing)
            existing.append({
                "name": nm,
                "vendor": "copilot",
                "active": True,
                "monthly": dict(snap["monthly"]),
                "updated_at": snap["updated_at"],
                "source": "session",
            })
        changed = True
    if not changed:
        return usage_data
    return {"accounts": existing}


def build_usage_footer(usage_data, width, now=None, accounts_data=None,
                       active_claude_dir=None, stale_secs=USAGE_STALE_SECS):
    """Render persistent account usage footer (% used with reset countdowns, one account per line).

    Uses aligned columns (name, 5h, wk, mo, stale age) sized for narrow half-screen panes, degrading
    cleanly below ~45 columns. Configured accounts in usage-accounts.json with no reading yet show
    as 'no data'; readings older than STALE_SECS show their age (and past-reset windows as 'reset')."""
    width = max(1, width)
    raw_usage = usage_data.get("accounts") if isinstance(usage_data, dict) else None
    usage_list = raw_usage if isinstance(raw_usage, list) else []
    raw_cfg = accounts_data.get("accounts") if isinstance(accounts_data, dict) else None
    cfg_list = raw_cfg if isinstance(raw_cfg, list) else []
    if not usage_list and not cfg_list:
        return []
    now = current_now(now)

    # Merge configured accounts (preserving order and window flags) with recorded usage readings.
    by_name = {}
    for item in usage_list:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
            continue
        nm = plain(item["name"])
        if nm and nm not in by_name:
            by_name[nm] = item

    merged = []
    if cfg_list:
        valid_cfg = []
        seen_cfg = set()
        for item in cfg_list:
            if not isinstance(item, dict) or not isinstance(item.get("name"), str):
                continue
            nm = plain(item["name"])
            if not nm or nm in seen_cfg:
                continue
            rv = item.get("vendor")
            vend = plain(rv).lower() if isinstance(rv, str) else ""
            cfg_dir = item.get("config_dir")
            if vend not in _USAGE_VENDORS or not isinstance(cfg_dir, str) or not cfg_dir.strip():
                continue
            seen_cfg.add(nm)
            valid_cfg.append((nm, vend, item))
        cfg_vendor_counts = {}
        for _nm, v, _it in valid_cfg:
            cfg_vendor_counts[v] = cfg_vendor_counts.get(v, 0) + 1
        for nm, vend, cfg in valid_cfg:
            u = by_name.get(nm)
            if vend == "claude":
                if active_claude_dir and isinstance(cfg.get("config_dir"), str) and cfg["config_dir"].strip():
                    act = _same_dir(cfg["config_dir"], active_claude_dir)
                elif u is not None:
                    act = bool(u.get("active", False))
                else:
                    act = False
            elif vend in ("agy", "copilot"):
                if cfg_vendor_counts.get(vend, 0) <= 1:
                    act = True
                elif u is not None:
                    act = bool(u.get("active", False))
                else:
                    act = False
            else:
                act = bool(u.get("active", False)) if u is not None else False
            entry = dict(u) if u is not None else {}
            entry["name"] = nm
            entry["vendor"] = vend
            entry["active"] = act
            is_copilot = (vend == "copilot")
            merged.append((
                entry, True,
                bool(cfg.get("five_hour", not is_copilot)),
                bool(cfg.get("seven_day", not is_copilot)),
                bool(cfg.get("monthly", is_copilot)),
            ))
        for item in usage_list:
            if not isinstance(item, dict) or not isinstance(item.get("name"), str):
                continue
            nm = plain(item["name"])
            if nm and nm not in seen_cfg:
                merged.append((item, False, True, True, True))
    else:
        for item in usage_list:
            merged.append((item, False, True, True, True))

    # First collect valid accounts so vendor_counts only reflects actually rendered accounts.
    valid = []
    any_low = False
    for acc, from_config, allow_5h, allow_7d, allow_mo in merged:
        if not isinstance(acc, dict):
            continue
        raw_name = acc.get("name")
        if not isinstance(raw_name, str):
            continue
        name = plain(raw_name)
        if not name:
            continue
        raw_vendor = acc.get("vendor")
        vendor = plain(raw_vendor).lower() if isinstance(raw_vendor, str) else ""
        active = bool(acc.get("active", False))
        updated_dt = _valid_usage_dt(_parse_epoch_or_iso(acc.get("updated_at")))
        age_secs = (now - updated_dt).total_seconds() if updated_dt is not None else None
        is_stale = (
            age_secs is not None
            and stale_secs is not None
            and stale_secs >= 0
            and age_secs >= stale_secs
        )
        age_label = _fmt_usage_age(age_secs) if is_stale else ""
        w5 = (acc.get("five_hour") or acc.get("5h")) if allow_5h else None
        w7 = (acc.get("seven_day") or acc.get("weekly") or acc.get("7d")) if allow_7d else None
        wmo = (acc.get("monthly") or acc.get("month") or acc.get("mo")) if allow_mo else None
        u5, cd5, r5 = _window_state(w5, now, is_stale=is_stale)
        u7, cd7, r7 = _window_state(w7, now, is_stale=is_stale)
        umo, cdmo, rmo = _window_state(wmo, now, is_stale=is_stale)
        has_5 = (u5 is not None or r5)
        has_7 = (u7 is not None or r7)
        has_mo = (umo is not None or rmo)
        if not has_5 and not has_7 and not has_mo:
            if not from_config:
                has_win_key = any(k in acc for k in _USAGE_WIN_KEYS)
                if has_win_key or (raw_vendor is not None and not isinstance(raw_vendor, str)):
                    continue
            age_label = ""
        if (u5 is not None and u5 >= 85) or (u7 is not None and u7 >= 85) or (umo is not None and umo >= 85):
            any_low = True
        valid.append((name, vendor, active, u5, cd5, r5, u7, cd7, r7, umo, cdmo, rmo, age_label))

    if not valid:
        return []

    vendor_counts = {}
    for item in valid:
        v = item[1]
        vendor_counts[v] = vendor_counts.get(v, 0) + 1

    show_5h = any((item[3] is not None or item[5]) for item in valid)
    show_7d = any((item[6] is not None or item[8]) for item in valid)
    show_mo = any((item[9] is not None or item[11]) for item in valid)
    show_age = any(item[12] for item in valid)
    pct5_digits = max([len(str(item[3])) for item in valid if item[3] is not None] or [1])
    pct7_digits = max([len(str(item[6])) for item in valid if item[6] is not None] or [1])
    pctmo_digits = max([len(str(item[9])) for item in valid if item[9] is not None] or [1])

    rows = []
    for name, vendor, active, u5, cd5, r5, u7, cd7, r7, umo, cdmo, rmo, age_label in valid:
        mark = "*" if (active and vendor_counts.get(vendor, 0) > 1) else ""
        nstyle = "agy" if vendor == "agy" else ("bold" if active else "dim")
        has_5 = (u5 is not None or r5)
        has_7 = (u7 is not None or r7)
        has_mo = (umo is not None or rmo)
        no_data = (not has_5 and not has_7 and not has_mo)
        rows.append({
            "name": name,
            "mark": mark,
            "nstyle": nstyle,
            "no_data": no_data,
            "u5": u5, "cd5": cd5, "r5": r5, "has_5": has_5,
            "u7": u7, "cd7": cd7, "r7": r7, "has_7": has_7,
            "umo": umo, "cdmo": cdmo, "rmo": rmo, "has_mo": has_mo,
            "age_label": age_label,
            "c5": _usage_window_cell(u5, cd5, r5, pct5_digits) if show_5h else [],
            "c7": _usage_window_cell(u7, cd7, r7, pct7_digits) if show_7d else [],
            "cmo": _usage_window_cell(umo, cdmo, rmo, pctmo_digits) if show_mo else [],
            "age_sp": [(age_label + " old", "dim")] if age_label else [],
        })

    hdr_text = "LOW" if any_low else "usage"
    hdr_style = "blocked" if any_low else "dim"
    any_mark = any(r["mark"] for r in rows)
    name_w = max(str_width(r["name"]) for r in rows)
    w5 = max([2] + [spans_len(r["c5"]) for r in rows if not r["no_data"]]) if show_5h else 0
    w7 = max([2] + [spans_len(r["c7"]) for r in rows if not r["no_data"]]) if show_7d else 0
    wmo = max([2] + [spans_len(r["cmo"]) for r in rows if not r["no_data"]]) if show_mo else 0
    wage = max([spans_len(r["age_sp"]) for r in rows if r["age_sp"]] or [0]) if show_age else 0
    has_no_data = any(r["no_data"] for r in rows)

    active_cols = []
    if show_5h:
        active_cols.append(("5h", "c5", w5))
    if show_7d:
        active_cols.append(("wk", "c7", w7))
    if show_mo:
        active_cols.append(("mo", "cmo", wmo))

    def _data_width(gap):
        dw = 0
        for _lbl, _key, cw in active_cols:
            dw += gap + cw
        if show_age:
            dw += gap + wage
        if has_no_data:
            dw = max(dw, gap + len("no data"))
        return dw

    def _render_table(lead_w, gap, name_cap, col0_w):
        lines = []
        hdr = [(hdr_text, hdr_style)]
        cur_w = len(hdr_text)
        col_start = col0_w + gap
        for lbl, _key, cw in active_cols:
            hdr.append((" " * (col_start - cur_w), "normal"))
            hdr.append((lbl, "dim"))
            cur_w = col_start + len(lbl)
            col_start = col_start + cw + gap
        lines.append(fit_spans(hdr, width))

        for r in rows:
            disp_name = fit(r["name"], name_cap)
            sp = []
            if lead_w == 2:
                if r["mark"]:
                    sp.append((" ", "normal"))
                    sp.append(("*" + disp_name, r["nstyle"]))
                else:
                    sp.append(("  ", "normal"))
                    sp.append((disp_name, r["nstyle"]))
            elif lead_w == 1:
                if r["mark"]:
                    sp.append(("*" + disp_name, r["nstyle"]))
                else:
                    sp.append((" ", "normal"))
                    sp.append((disp_name, r["nstyle"]))
            else:
                sp.append((r["mark"] + disp_name, r["nstyle"]))
            cur_w = spans_len(sp)
            if r["no_data"]:
                sp.append((" " * (col0_w - cur_w + gap), "normal"))
                sp.append(("no data", "dim"))
            else:
                col_start = col0_w + gap
                for _lbl, ckey, cw in active_cols:
                    sp.append((" " * (col_start - cur_w), "normal"))
                    sp.extend(r[ckey])
                    cur_w = col_start + spans_len(r[ckey])
                    col_start = col_start + cw + gap
                if r["age_sp"]:
                    sp.append((" " * (col_start - cur_w), "normal"))
                    sp.extend(r["age_sp"])
            lines.append(fit_spans(sp, width))
        return lines

    # Tier 1: standard aligned table (2-space indent, 2-space column gaps).
    col0_t1 = max(len(hdr_text), 2 + name_w)
    if col0_t1 + _data_width(2) <= width:
        return _render_table(2, 2, name_w, col0_t1)

    # Tier 2a: tight aligned table (0/1-space indent, 1-space column gaps, full names).
    lead_t2 = 1 if any_mark else 0
    dw_t2 = _data_width(1)
    col0_t2 = max(len(hdr_text), lead_t2 + name_w)
    if col0_t2 + dw_t2 <= width:
        return _render_table(lead_t2, 1, name_w, col0_t2)

    # Tier 2b: tight aligned table with clipped account names (keeps all numbers + resets intact).
    avail_col0 = width - dw_t2
    avail_name = avail_col0 - lead_t2
    if avail_col0 >= len(hdr_text) and avail_name >= 8:
        return _render_table(lead_t2, 1, avail_name, avail_col0)

    # Tier 3: ultra-narrow fallback (compact one account per line, cleanly clipped to width).
    lines = [fit_spans([(hdr_text, hdr_style)], width)]
    for r in rows:
        sp = []
        if width >= 20:
            sp.append((" " if r["mark"] else "  ", "normal"))
        sp.append((r["mark"] + r["name"], r["nstyle"]))
        if r["no_data"]:
            sp.append((" no data", "dim"))
        else:
            shown_any = False
            for has_w, lbl, uval, cdval, rval in (
                (r["has_5"], "5h", r["u5"], r["cd5"], r["r5"]),
                (r["has_7"], "wk", r["u7"], r["cd7"], r["r7"]),
                (r["has_mo"], "mo", r["umo"], r["cdmo"], r["rmo"]),
            ):
                if not has_w:
                    continue
                sp.append((" · %s " % lbl if shown_any else " %s " % lbl, "dim"))
                shown_any = True
                if rval:
                    sp.append(("reset", "dim"))
                else:
                    sp.append(("%d%%" % uval, _usage_pct_style(uval)))
                    if cdval:
                        sp.append((" (%s)" % cdval, "blocked_soft" if uval >= 85 else "dim"))
            if r["age_label"]:
                sp.append((" · %s old" % r["age_label"], "dim"))
        lines.append(fit_spans(sp, width))
    return lines


def _has_recorded_window(entry, allow_5h, allow_7d, allow_mo=False):
    if not isinstance(entry, dict):
        return False
    checks = []
    if allow_5h:
        checks.append(entry.get("five_hour"))
    if allow_7d:
        checks.append(entry.get("seven_day"))
    if allow_mo:
        checks.append(entry.get("monthly"))
    for win in checks:
        if isinstance(win, dict) and (
            _finite_pct(win.get("used_percentage")) is not None
            or _finite_pct(win.get("remaining_percentage")) is not None
        ):
            return True
    return False


def _clean_poll_label(val):
    if not isinstance(val, str):
        return ""
    if re.search(r"[\x00-\x1f\x7f-\x9f\ud800-\udfff]", val):
        return ""
    s = val.strip()
    return s if s == val and s else ""


def needs_usage_poll(usage_data, accounts_data, poll_state=None, now=None, stale_secs=USAGE_STALE_SECS):
    """True when polling is not halted and at least one poll-enabled Claude or Copilot account is
    stale (>= STALE_SECS) or has no data, its config_dir exists, and it is not in 30m cooldown.

    Matches usage.py's strict account validation so board_view and usage.py never disagree."""
    if not isinstance(accounts_data, dict) or accounts_data.get("poll") is False:
        return False
    if isinstance(poll_state, dict):
        halted = poll_state.get("halted")
        if isinstance(halted, dict) and halted.get("reason"):
            return False
    cfg_list = accounts_data.get("accounts")
    if not isinstance(cfg_list, list) or not cfg_list:
        return False
    now = current_now(now)

    usage_by_name = {}
    raw_u = usage_data.get("accounts") if isinstance(usage_data, dict) else None
    if isinstance(raw_u, list):
        for item in raw_u:
            if isinstance(item, dict) and isinstance(item.get("name"), str):
                nm = item["name"]
                if nm and nm not in usage_by_name:
                    usage_by_name[nm] = item

    p_accs = poll_state.get("accounts") if isinstance(poll_state, dict) else None
    if not isinstance(p_accs, dict):
        p_accs = {}

    for item in cfg_list:
        if not isinstance(item, dict):
            continue
        nm = _clean_poll_label(item.get("name"))
        if not nm:
            continue
        vend = item.get("vendor")
        if vend not in _POLLABLE_VENDORS:
            continue
        if item.get("poll") is False:
            continue
        cfg_dir = item.get("config_dir")
        if not isinstance(cfg_dir, str) or not cfg_dir.strip():
            continue
        try:
            if not os.path.isdir(os.path.abspath(os.path.expanduser(cfg_dir))):
                continue
        except (OSError, UnicodeError, ValueError):
            continue

        is_copilot = (vend == "copilot")
        allow_5h = bool(item.get("five_hour", not is_copilot))
        allow_7d = bool(item.get("seven_day", not is_copilot))
        allow_mo = bool(item.get("monthly", is_copilot))
        if not allow_5h and not allow_7d and not allow_mo:
            continue
        u = usage_by_name.get(nm)
        if _has_recorded_window(u, allow_5h, allow_7d, allow_mo=allow_mo):
            updated_dt = _valid_usage_dt(_parse_epoch_or_iso(u.get("updated_at")))
            if updated_dt is not None and (now - updated_dt).total_seconds() < stale_secs:
                continue

        pinfo = p_accs.get(nm)
        if isinstance(pinfo, dict):
            att_dt = _valid_usage_dt(_parse_epoch_or_iso(pinfo.get("last_attempt_at")))
            if att_dt is not None:
                delta = (now - att_dt).total_seconds()
                if -300.0 <= delta < stale_secs:
                    continue

        if is_copilot and allow_mo:
            snap = read_copilot_session_quota(cfg_dir, account=item, now_epoch=time.mktime(now.timetuple()))
            if snap is not None:
                snap_dt = _valid_usage_dt(_parse_epoch_or_iso(snap.get("updated_at")))
                if snap_dt is not None and (now - snap_dt).total_seconds() < stale_secs:
                    continue
        return True
    return False


def _stop_poll_proc(proc):
    if proc is None or proc.poll() is not None:
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except OSError:
        try:
            proc.terminate()
        except OSError:
            pass
    try:
        proc.wait(timeout=1.5)
        return
    except (OSError, subprocess.TimeoutExpired):
        pass
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except OSError:
        try:
            proc.kill()
        except OSError:
            pass
    try:
        proc.wait(timeout=1.0)
    except (OSError, subprocess.TimeoutExpired):
        pass


# ── File I/O & scroll math (strictly read-only) ───────────────────────────────


def done_count(board):
    path = os.path.join(os.path.dirname(os.path.abspath(board)), "DONE.md")
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return sum(1 for line in fh if line.startswith("| `"))
    except OSError:
        return None


def _file_sig(path):
    if not path:
        return None
    try:
        st = os.stat(path)
        return (st.st_ino, st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def board_sig(board, usage_path=None):
    bdir = os.path.dirname(os.path.abspath(board))
    dpath = os.path.join(bdir, "DONE.md")
    blmd = os.path.join(bdir, "LOCAL.md")
    apath = default_usage_accounts_path(usage_path)
    if apath:
        udir = os.path.dirname(os.path.abspath(apath))
        aenv = os.path.join(udir, "account.env")
        lmd = os.path.join(udir, "LOCAL.md")
    else:
        aenv = lmd = None
    return (
        _file_sig(board), _file_sig(dpath), _file_sig(blmd), _file_sig(usage_path),
        _file_sig(apath), _file_sig(aenv), _file_sig(lmd),
    )


def read_board(board):
    """Read BOARD path as UTF-8, returning (text, error_or_None)."""
    try:
        with open(board, encoding="utf-8", errors="replace") as fh:
            return fh.read(), None
    except OSError as exc:
        return "", "cannot read %s: %s" % (board, exc)


def read(board):
    text, err = read_board(board)
    if err:
        return "## Waiting on owner\n\n%s\n" % err, None
    try:
        return text, os.stat(board).st_mtime
    except OSError:
        return text, None


def clamp(top, total, height):
    return max(0, min(top, total - height))


KEYS = {"j": 1, "k": -1, " ": "page", "b": "-page", "g": "top", "G": "bottom"}


def step(top, key, total, height):
    """The new top line after KEY ('down', 'up', 'npage', 'ppage', or a letter)."""
    move = {"down": 1, "up": -1, "npage": "page", "ppage": "-page"}.get(key, KEYS.get(key, 0))
    if move == "page":
        top += max(1, height - 1)
    elif move == "-page":
        top -= max(1, height - 1)
    elif move == "top":
        top = 0
    elif move == "bottom":
        top = total
    else:
        top += move
    return clamp(top, total, height)


def toggle_fold(folds, group):
    if group in folds:
        folds.remove(group)
    else:
        folds.add(group)


def selectable_indices(entries):
    out, seen = [], set()
    for idx, e in enumerate(entries):
        item = e.get("item")
        if item is not None:
            k = item["key"]
            if k not in seen:
                seen.add(k)
                out.append(idx)
        elif e.get("is_header") and e.get("group"):
            k = ("group", e["group"])
            if k not in seen:
                seen.add(k)
                out.append(idx)
    return out


def entry_id(entry):
    if entry.get("item") is not None:
        return entry["item"]["key"]
    if entry.get("is_header") and entry.get("group"):
        return ("group", entry["group"])
    return None


def find_cursor_for_id(entries, sel_id):
    if sel_id is None:
        return None
    for idx, e in enumerate(entries):
        if entry_id(e) == sel_id:
            return idx
    return None


def section_indices(entries):
    return [i for i, e in enumerate(entries) if e.get("is_header") and e.get("section")]


def jump_section(cur, entries, direction, max_top=None):
    secs = section_indices(entries)
    if not secs:
        return cur
    if direction > 0:
        for s in secs:
            if s > cur and (max_top is None or min(s, max_top) > cur):
                return s
        return secs[0]
    for s in reversed(secs):
        if s < cur:
            return s
    return secs[-1]


# ── Raw-ANSI interactive UI (OSC 8 links + SGR click-to-fold + zero flicker) ──


class _TtySetupError(Exception):
    """Raised only when raw TTY setup fails before entering alternate screen."""


def _apply_cursor(spans, width):
    if not spans:
        return [("> ", "you_soft", None)]
    first = spans[0]
    first_t, first_s = first[0], first[1]
    first_u = first[2] if len(first) > 2 else None
    if first_t.startswith("  "):
        rest = [(first_t[2:], first_s, first_u)] if len(first_t) > 2 else []
        return fit_spans([("> ", "you_soft", None)] + rest + list(spans[1:]), width)
    return fit_spans([("> ", "you_soft", None)] + list(spans), width)


def _term_size(fd):
    try:
        sz = os.get_terminal_size(fd)
        if sz.columns > 0 and sz.lines > 0:
            return sz.lines, sz.columns
    except OSError:
        pass
    sz = shutil.get_terminal_size((80, 24))
    return max(1, sz.lines), max(1, sz.columns)


def _read_key(fd, timeout):
    """Read one key or SGR mouse event from raw FD, or None on timeout/unrecognised noise."""
    if not select.select([fd], [], [], timeout)[0]:
        return None
    try:
        ch = os.read(fd, 1)
    except OSError:
        return None
    if not ch:
        return "q"
    b = ch[0]
    if b == 3:
        return "q"
    if b in (10, 13):
        return "enter"
    if b == 9:
        return "tab"
    if b in (8, 127):
        return "bs"
    if b != 27:
        return chr(b) if 32 <= b < 127 else None
    # Wait up to 80ms for follow-up bytes of a CSI/SGR sequence (resilient on slow SSH).
    seq = b""
    while len(seq) < 32 and select.select([fd], [], [], 0.08)[0]:
        try:
            nxt = os.read(fd, 1)
        except OSError:
            break
        if not nxt:
            break
        seq += nxt
        if seq == b"[M":
            # X10 legacy mouse fallback: drain 3 payload bytes so they never act as keys.
            for _ in range(3):
                if select.select([fd], [], [], 0.05)[0]:
                    try:
                        os.read(fd, 1)
                    except OSError:
                        break
            return None
        if 64 <= nxt[0] <= 126 and not (len(seq) == 1 and nxt in (b"[", b"O")):
            break
    if not seq:
        return "esc"
    m = _SGR_MOUSE_RE.match(seq)
    if m:
        btn, col, row, act = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)
        if act == b"M":
            if btn == 0:
                return ("click", row - 1, col - 1)
            if btn == 64:
                return "wheel_up"
            if btn == 65:
                return "wheel_down"
        return None
    return {
        b"[A": "up", b"OA": "up",
        b"[B": "down", b"OB": "down",
        b"[5~": "ppage", b"[6~": "npage",
        b"[H": "g", b"[1~": "g", b"OH": "g",
        b"[F": "G", b"[4~": "G", b"OF": "G",
        b"[Z": "btab",
    }.get(seq)


def interactive(board, flt="all", no_color=False, repo_url=None,
                use_links=True, blue_links=True, usage_path=None, main_checkout=None, poll=True,
                watcher_path=None):
    import termios
    import tty

    in_fd = sys.stdin.fileno()
    out_fd = sys.stdout.fileno()
    try:
        old_term = termios.tcgetattr(in_fd)
    except (OSError, termios.error) as exc:
        raise _TtySetupError(str(exc))

    resized = [False]
    stop_flag = [False]

    def on_winch(_sig, _frame):
        resized[0] = True

    def on_term(_sig, _frame):
        stop_flag[0] = True

    old_winch = signal.signal(signal.SIGWINCH, on_winch)
    old_sigterm = signal.signal(signal.SIGTERM, on_term)
    old_sighup = signal.signal(signal.SIGHUP, on_term)
    use_color = not no_color

    def write_all(text):
        data = text.encode("utf-8", "replace")
        view = memoryview(data)
        while view:
            n = os.write(out_fd, view)
            view = view[n:]

    state = {
        "flt": flt,
        "folds": set(),
        "top": 0,
        "sel_id": None,
        "picking": False,
        "overlay": None,  # None | "detail" | "help"
        "overlay_top": 0,
    }
    text, read_err, sig, loaded, done_n = "", None, None, "", None
    parsed_data = None
    raw_usage_data = None
    usage_data = None
    accounts_data = None
    copilot_sig = None
    active_claude = None
    entries = []
    sels = []
    usage_lines = []
    last_usage_key = None
    last_minute = None
    last_render_key = None
    force = True
    dirty = True
    last_size = (0, 0)
    last_stat = 0.0
    if usage_path is None:
        usage_path = default_usage_path(board)
    if watcher_path is None:
        watcher_path = default_watcher_path()
    watcher_sig = None
    watcher_entry = None
    prompts_info = None
    last_watcher_check = 0.0
    sends_sig = None
    sends_targets = ()
    messages_info = []
    last_sends_check = 0.0
    detail_vis_len = 0
    accounts_path = default_usage_accounts_path(usage_path)
    poll_state_path = default_usage_poll_state_path(usage_path)
    usage_dir = os.path.dirname(os.path.abspath(usage_path)) if usage_path else None
    usage_py = os.path.join(os.path.dirname(os.path.realpath(__file__)), "usage.py")
    poll_active = bool(poll and accounts_path and usage_dir and os.path.isfile(usage_py))
    poll_proc = None
    poll_halted = False
    poll_backoff_until = 0.0
    poll_noop_backoff = 30.0
    poll_state = None
    poll_state_sig = None
    poll_spawn_sigs = (None, None)
    last_poll_check = 0.0
    last_copilot_check = 0.0

    raw_entered = False
    try:
        try:
            tty.setraw(in_fd)
            raw_entered = True
        except (OSError, termios.error) as exc:
            raise _TtySetupError(str(exc))

        # Alternate screen, hide cursor, disable auto-wrap, enable SGR mouse clicks + wheel.
        try:
            write_all("\033[?1049h\033[?25l\033[?7l\033[?1000h\033[?1006h")
        except OSError:
            return
        while not stop_flag[0]:
            now_m = time.monotonic()
            cur_min = time.strftime("%Y-%m-%d %H:%M")
            tick_check = force or (now_m - last_stat) >= 0.8
            if tick_check:
                last_stat = now_m
                if poll_proc is not None:
                    rc = poll_proc.poll()
                    if rc is not None:
                        poll_proc = None
                        cur_psig = _file_sig(poll_state_path)
                        cur_usig = _file_sig(usage_path)
                        if rc == 2:
                            poll_halted = True
                        elif rc != 0 and cur_psig == poll_spawn_sigs[0]:
                            # Poller failed before it could persist cooldown state: back off 30m.
                            poll_backoff_until = now_m + USAGE_STALE_SECS
                        elif rc == 0 and cur_psig == poll_spawn_sigs[0] and cur_usig == poll_spawn_sigs[1]:
                            # Nothing written (lock held or no-op): back off exponentially up to 30m.
                            poll_backoff_until = now_m + poll_noop_backoff
                            poll_noop_backoff = min(float(USAGE_STALE_SECS), poll_noop_backoff * 2.0)
                        else:
                            poll_noop_backoff = 30.0
                        poll_state_sig = cur_psig
                        poll_state = read_usage(poll_state_path)
                cur_sig = board_sig(board, usage_path=usage_path)
                file_changed = force or (cur_sig != sig)
                min_changed = (last_minute is not None and cur_min != last_minute)
                copilot_changed = False
                if file_changed:
                    text, read_err = read_board(board)
                    sig = cur_sig
                    done_n = done_count(board)
                    raw_usage_data = read_usage(usage_path)
                    accounts_data = read_usage(accounts_path)
                    copilot_sig = _copilot_sessions_sig(accounts_data)
                    last_copilot_check = now_m
                    usage_data = (
                        merge_copilot_session_usage(raw_usage_data, accounts_data)
                        if accounts_data else raw_usage_data
                    )
                    active_claude = read_active_claude_dir(usage_dir) if accounts_data else None
                    watcher_sig = _file_sig(watcher_path)
                    watcher_entry = read_watcher_entry(watcher_path, board)
                    prompts_info = parse_watcher_prompts(watcher_entry)
                    last_watcher_check = now_m
                    messages_info, sends_targets, sends_sig = _load_sends_snapshot(board, sends_targets)
                    last_sends_check = now_m
                    loaded = time.strftime("%H:%M:%S")
                    force = False
                else:
                    cur_wsig = _file_sig(watcher_path)
                    if cur_wsig != watcher_sig:
                        watcher_sig = cur_wsig
                        watcher_entry = read_watcher_entry(watcher_path, board)
                        last_watcher_check = now_m
                        new_prompts = parse_watcher_prompts(watcher_entry)
                        if _prompts_view_key(new_prompts) != _prompts_view_key(prompts_info):
                            prompts_info = new_prompts
                            last_render_key = None
                            dirty = True
                    elif watcher_entry is not None and (
                        min_changed or (now_m - last_watcher_check) >= USAGE_POLL_CHECK_SECS
                    ):
                        last_watcher_check = now_m
                        new_prompts = parse_watcher_prompts(watcher_entry)
                        if _prompts_view_key(new_prompts) != _prompts_view_key(prompts_info):
                            prompts_info = new_prompts
                            last_render_key = None
                            dirty = True
                    cur_ssig = _sends_sig(sends_targets)
                    if (
                        cur_ssig != sends_sig
                        or (messages_info and (min_changed or (now_m - last_sends_check) >= USAGE_POLL_CHECK_SECS))
                    ):
                        new_messages, sends_targets, sends_sig = _load_sends_snapshot(board, sends_targets)
                        last_sends_check = now_m
                        if _messages_view_key(new_messages) != _messages_view_key(messages_info):
                            messages_info = new_messages
                            last_render_key = None
                            dirty = True
                    if accounts_data and (now_m - last_copilot_check) >= USAGE_POLL_CHECK_SECS:
                        last_copilot_check = now_m
                        cur_csig = _copilot_sessions_sig(accounts_data)
                        if cur_csig != copilot_sig:
                            copilot_sig = cur_csig
                            usage_data = merge_copilot_session_usage(raw_usage_data, accounts_data)
                            copilot_changed = True
                if poll_active and poll_proc is None and accounts_data:
                    if file_changed or copilot_changed or (now_m - last_poll_check) >= USAGE_POLL_CHECK_SECS:
                        last_poll_check = now_m
                        cur_psig = _file_sig(poll_state_path)
                        if cur_psig != poll_state_sig:
                            poll_state_sig = cur_psig
                            poll_state = read_usage(poll_state_path)
                            poll_noop_backoff = 30.0
                            # A manual `usage.py poll --force` clears the persisted halt flag.
                            if not (isinstance(poll_state, dict) and isinstance(poll_state.get("halted"), dict)
                                    and poll_state["halted"].get("reason")):
                                poll_halted = False
                        if (not poll_halted and now_m >= poll_backoff_until
                                and needs_usage_poll(usage_data, accounts_data, poll_state,
                                                     datetime.datetime.now(), stale_secs=USAGE_STALE_SECS)):
                            try:
                                poll_spawn_sigs = (poll_state_sig, _file_sig(usage_path))
                                poll_proc = subprocess.Popen(
                                    [sys.executable, "-I", usage_py, "poll", "--state", usage_dir],
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, start_new_session=True,
                                )
                            except OSError:
                                poll_proc = None
                                poll_backoff_until = now_m + USAGE_STALE_SECS
                if file_changed or min_changed:
                    last_minute = cur_min
                    prev_plain = tuple(spans_plain(e["spans"]) for e in entries) if not file_changed else None
                    parsed_data = parse_board(text, error=read_err)
                    if blue_links:
                        annotate_row_repos(
                            parsed_data, board_path=board,
                            default_repo_url=repo_url, main_checkout=main_checkout,
                        )
                    last_render_key = None
                    if file_changed:
                        dirty = True
                    else:
                        # Minute rolled over: reuse computed entries and redraw only if ages changed.
                        _hn, w_now = _term_size(out_fd)
                        uw_now = max(1, w_now - 1)
                        entries = render_entries(
                            text, uw_now, done_count=done_n, flt=state["flt"],
                            folds=state["folds"], blue_links=blue_links, data=parsed_data,
                            prompts=prompts_info, messages=messages_info,
                        )
                        sels = selectable_indices(entries)
                        last_render_key = (id(parsed_data), uw_now, done_n, state["flt"],
                                           frozenset(state["folds"]), blue_links,
                                           _prompts_view_key(prompts_info),
                                           _messages_view_key(messages_info))
                        if tuple(spans_plain(e["spans"]) for e in entries) != prev_plain:
                            dirty = True

            h, w = _term_size(out_fd)
            if resized[0] or (h, w) != last_size:
                resized[0] = False
                last_size = (h, w)
                dirty = True

            usable_w = max(1, w - 1)
            if tick_check or dirty:
                if (usage_data or accounts_data) and state["overlay"] is None and h >= 6:
                    raw_ul = build_usage_footer(
                        usage_data, usable_w,
                        accounts_data=accounts_data, active_claude_dir=active_claude,
                    )
                    max_ul = max(0, h - 3)
                    usage_lines = raw_ul[:max_ul]
                else:
                    usage_lines = []
                usage_key = tuple(tuple(l) for l in usage_lines)
                if usage_key != last_usage_key:
                    last_usage_key = usage_key
                    dirty = True

            body_h = max(1, h - 1 - len(usage_lines)) if h > 1 else 1
            render_key = (id(parsed_data), usable_w, done_n, state["flt"], frozenset(state["folds"]),
                          blue_links, _prompts_view_key(prompts_info), _messages_view_key(messages_info))
            if render_key != last_render_key:
                entries = render_entries(
                    text, usable_w, done_count=done_n, flt=state["flt"],
                    folds=state["folds"], blue_links=blue_links, data=parsed_data,
                    prompts=prompts_info, messages=messages_info,
                )
                sels = selectable_indices(entries)
                last_render_key = render_key

            cur_idx = 0
            selected_item = None
            scroll_only = not state["picking"]
            if state["overlay"] == "detail":
                found = find_cursor_for_id(entries, state["sel_id"])
                if found is None or entries[found].get("item") is None:
                    # If the inspected row disappeared on reload, close detail cleanly.
                    state["overlay"] = None
                    state["overlay_top"] = 0
                    state["picking"] = False
                    state["sel_id"] = None
                    scroll_only = True
                    dirty = True
                    if (usage_data or accounts_data) and h >= 6:
                        raw_ul = build_usage_footer(
                            usage_data, usable_w,
                            accounts_data=accounts_data, active_claude_dir=active_claude,
                        )
                        usage_lines = raw_ul[:max(0, h - 3)]
                        last_usage_key = tuple(tuple(l) for l in usage_lines)
                        body_h = max(1, h - 1 - len(usage_lines)) if h > 1 else 1
                else:
                    cur_idx = found
                    selected_item = entries[cur_idx].get("item")
            if state["overlay"] != "detail" and not scroll_only and sels:
                found = find_cursor_for_id(entries, state["sel_id"])
                if found is None:
                    first_vis = next(
                        (i for i in sels if i >= state["top"] and entries[i].get("item") is not None),
                        None,
                    )
                    cur_idx = first_vis if first_vis is not None else next(
                        (i for i in sels if entries[i].get("item") is not None), sels[0]
                    )
                    state["sel_id"] = entry_id(entries[cur_idx])
                else:
                    cur_idx = found
                selected_item = entries[cur_idx].get("item")
                last_idx = cur_idx
                sel_k = state["sel_id"]
                while last_idx + 1 < len(entries) and entry_id(entries[last_idx + 1]) == sel_k:
                    last_idx += 1
                if cur_idx < state["top"]:
                    state["top"] = cur_idx
                elif last_idx >= state["top"] + body_h:
                    state["top"] = max(cur_idx - body_h + 1, last_idx - body_h + 1)
                    if cur_idx < state["top"]:
                        state["top"] = cur_idx
                state["top"] = clamp(state["top"], len(entries), body_h)
            elif state["overlay"] != "detail":
                state["top"] = clamp(state["top"], len(entries), body_h)

            if dirty:
                known_prs = parsed_data.get("known_prs") if parsed_data else set()
                out_rows = []
                if state["overlay"] == "help":
                    hlines = build_help_lines(usable_w)
                    state["overlay_top"] = clamp(state["overlay_top"], len(hlines), body_h)
                    for sp in hlines[state["overlay_top"]:state["overlay_top"] + body_h]:
                        out_rows.append(spans_to_ansi(fit_spans(sp, usable_w), use_color=use_color))
                    status = " HELP · j/k scroll · Esc/q/? close "
                elif state["overlay"] == "detail":
                    sel_repo = (
                        None if (selected_item and selected_item.get("repo_unresolved"))
                        else (
                            (selected_item.get("repo_url") if selected_item else None)
                            or (parsed_data.get("default_repo_url") if parsed_data else None)
                            or repo_url
                        )
                    )
                    sel_repo_urls = parsed_data.get("repo_urls") if parsed_data else None
                    dlines = build_detail_lines(
                        selected_item, usable_w,
                        repo_url=sel_repo if blue_links else None,
                        known_prs=known_prs, blue_links=blue_links,
                        repo_urls=sel_repo_urls if blue_links else None,
                    )
                    state["overlay_top"] = clamp(state["overlay_top"], len(dlines), body_h)
                    vis_dlines = dlines[state["overlay_top"]:state["overlay_top"] + body_h]
                    detail_vis_len = len(vis_dlines)
                    for sp in vis_dlines:
                        out_rows.append(spans_to_ansi(
                            fit_spans(sp, usable_w), use_color=use_color, use_links=use_links
                        ))
                    status = " DETAIL · j/k scroll · Esc/q/click outside close "
                else:
                    for y, e in enumerate(entries[state["top"]:state["top"] + body_h]):
                        is_sel = bool((not scroll_only) and sels and state["top"] + y == cur_idx)
                        sp = _apply_cursor(e["spans"], usable_w) if is_sel else fit_spans(e["spans"], usable_w)
                        out_rows.append(spans_to_ansi(sp, use_color=use_color, use_links=use_links))
                    flt_s = "" if state["flt"] == "all" else (" [%s]" % state["flt"])
                    if state["picking"]:
                        status = " INSPECT · j/k pick row · Enter open detail · Esc scroll "
                    else:
                        status = (
                            " %d-%d/%d%s · %s · j/k PgUp/PgDn Tab s w f o:inspect ? q "
                            % (state["top"] + 1, min(state["top"] + body_h, len(entries)),
                               len(entries), flt_s, loaded)
                        )

                while len(out_rows) < body_h:
                    out_rows.append("")
                out_rows = out_rows[:body_h]

                if h <= 1:
                    frame = ["\033[H", out_rows[0] if out_rows else "", "\033[K"]
                else:
                    st_text = fit(status, usable_w)
                    if state["overlay"] is None:
                        st_line = (ANSI["dim"] + st_text + ANSI_RESET) if use_color else st_text
                    else:
                        st_line = "\033[7m" + pad_to_width(st_text, usable_w) + ANSI_RESET
                    frame = ["\033[H"]
                    for r in out_rows:
                        frame.append(r + "\033[K\r\n")
                    for ul in usage_lines:
                        frame.append(spans_to_ansi(ul, use_color=use_color) + "\033[K\r\n")
                    frame.append(st_line + "\033[K")
                try:
                    write_all("".join(frame))
                except OSError:
                    return
                dirty = False

            key = _read_key(in_fd, 0.2)
            if key is None:
                continue
            dirty = True

            if state["overlay"] == "help":
                if key in ("esc", "enter", "q", "Q", "?", "bs") or isinstance(key, tuple):
                    state["overlay"] = None
                    state["overlay_top"] = 0
                else:
                    hlines = build_help_lines(usable_w)
                    if key == "wheel_up":
                        state["overlay_top"] = clamp(state["overlay_top"] - 3, len(hlines), body_h)
                    elif key == "wheel_down":
                        state["overlay_top"] = clamp(state["overlay_top"] + 3, len(hlines), body_h)
                    else:
                        state["overlay_top"] = step(state["overlay_top"], key, len(hlines), body_h)
                continue

            if state["overlay"] == "detail":
                if isinstance(key, tuple) and key[0] == "click":
                    click_y = key[1]
                    if not (0 <= click_y < detail_vis_len):
                        state["overlay"] = None
                        state["overlay_top"] = 0
                        state["picking"] = False
                        state["sel_id"] = None
                    else:
                        dirty = False
                    continue
                if isinstance(key, tuple):
                    dirty = False
                    continue
                if key in ("esc", "enter", "o", "bs", "q", "Q"):
                    state["overlay"] = None
                    state["overlay_top"] = 0
                    state["picking"] = False
                    state["sel_id"] = None
                else:
                    sel_repo = (
                        None if (selected_item and selected_item.get("repo_unresolved"))
                        else (
                            (selected_item.get("repo_url") if selected_item else None)
                            or (parsed_data.get("default_repo_url") if parsed_data else None)
                            or repo_url
                        )
                    )
                    known_prs = parsed_data.get("known_prs") if parsed_data else set()
                    sel_repo_urls = parsed_data.get("repo_urls") if parsed_data else None
                    dlines = build_detail_lines(
                        selected_item, usable_w,
                        repo_url=sel_repo if blue_links else None,
                        known_prs=known_prs, blue_links=blue_links,
                        repo_urls=sel_repo_urls if blue_links else None,
                    )
                    if key == "wheel_up":
                        state["overlay_top"] = clamp(state["overlay_top"] - 3, len(dlines), body_h)
                    elif key == "wheel_down":
                        state["overlay_top"] = clamp(state["overlay_top"] + 3, len(dlines), body_h)
                    else:
                        state["overlay_top"] = step(state["overlay_top"], key, len(dlines), body_h)
                continue

            if isinstance(key, tuple) and key[0] == "click":
                click_y = key[1]
                if 0 <= click_y < body_h:
                    idx = state["top"] + click_y
                    if 0 <= idx < len(entries):
                        e = entries[idx]
                        if e.get("is_header") and e.get("group"):
                            toggle_fold(state["folds"], e["group"])
                            continue
                        if e.get("item") is not None:
                            state["sel_id"] = entry_id(e)
                            state["overlay"] = "detail"
                            state["overlay_top"] = 0
                            continue
                dirty = False
                continue

            if key in ("wheel_up", "wheel_down"):
                delta = -3 if key == "wheel_up" else 3
                if scroll_only:
                    state["top"] = clamp(state["top"] + delta, len(entries), body_h)
                elif sels:
                    pos = sels.index(cur_idx) if cur_idx in sels else 0
                    pos = max(0, min(len(sels) - 1, pos + (-2 if delta < 0 else 2)))
                    state["sel_id"] = entry_id(entries[sels[pos]])
                continue

            if key in ("q", "Q"):
                return
            if key == "r":
                force = True
                continue
            if key == "?":
                state["overlay"] = "help"
                state["overlay_top"] = 0
                continue
            if key == "esc" and state["picking"]:
                state["picking"] = False
                state["sel_id"] = None
                continue
            if key in ("enter", "o"):
                if not state["picking"]:
                    state["picking"] = True
                    state["sel_id"] = None
                    continue
                if sels:
                    e = entries[cur_idx]
                    if e.get("item") is not None:
                        state["overlay"] = "detail"
                        state["overlay_top"] = 0
                    elif e.get("is_header") and e.get("group"):
                        toggle_fold(state["folds"], e["group"])
                continue
            if key == "f":
                idx = FILTERS.index(state["flt"]) if state["flt"] in FILTERS else 0
                state["flt"] = FILTERS[(idx + 1) % len(FILTERS)]
                state["top"] = 0
                continue
            if key == "u":
                state["flt"] = "all" if state["flt"] == "you" else "you"
                state["top"] = 0
                continue
            if key == "l":
                state["flt"] = "all" if state["flt"] == "live" else "live"
                state["top"] = 0
                continue
            if key == "s":
                toggle_fold(state["folds"], "stopped")
                continue
            if key == "w":
                toggle_fold(state["folds"], "watching")
                continue
            if key == "z":
                anchor = state["top"] if scroll_only else cur_idx
                target_g = None
                for i in range(anchor, -1, -1):
                    if entries[i].get("is_header") and entries[i].get("group"):
                        target_g = entries[i]["group"]
                        break
                if target_g:
                    toggle_fold(state["folds"], target_g)
                    if not scroll_only:
                        state["sel_id"] = ("group", target_g)
                continue
            if key in ("tab", "]"):
                anchor = state["top"] if scroll_only else cur_idx
                max_t = max(0, len(entries) - body_h) if scroll_only else None
                nxt = jump_section(anchor, entries, +1, max_top=max_t)
                if not scroll_only:
                    state["sel_id"] = entry_id(entries[nxt])
                state["top"] = clamp(nxt, len(entries), body_h)
                continue
            if key in ("btab", "["):
                anchor = state["top"] if scroll_only else cur_idx
                prv = jump_section(anchor, entries, -1)
                if not scroll_only:
                    state["sel_id"] = entry_id(entries[prv])
                state["top"] = clamp(prv, len(entries), body_h)
                continue

            if scroll_only:
                new_top = step(state["top"], key, len(entries), body_h)
                if new_top == state["top"] and key not in KEYS and key not in ("up", "down", "npage", "ppage"):
                    dirty = False
                state["top"] = new_top
                continue

            if sels:
                pos = sels.index(cur_idx) if cur_idx in sels else 0
                if key in ("j", "down"):
                    pos = min(len(sels) - 1, pos + 1)
                elif key in ("k", "up"):
                    pos = max(0, pos - 1)
                elif key in (" ", "npage"):
                    target_line = cur_idx + max(1, body_h - 2)
                    pos = next((i for i, li in enumerate(sels) if li >= target_line), len(sels) - 1)
                elif key in ("b", "ppage"):
                    target_line = max(0, cur_idx - max(1, body_h - 2))
                    pos = next((i for i in range(len(sels) - 1, -1, -1) if sels[i] <= target_line), 0)
                elif key == "g":
                    pos = 0
                elif key == "G":
                    pos = len(sels) - 1
                else:
                    dirty = False
                    continue
                state["sel_id"] = entry_id(entries[sels[pos]])
                if key == "g":
                    state["top"] = 0
                elif key == "G":
                    state["top"] = clamp(len(entries), len(entries), body_h)
    finally:
        _stop_poll_proc(poll_proc)
        if raw_entered:
            try:
                write_all("\033[?1006l\033[?1000l\033[?7h\033[0m\033[?25h\033[?1049l")
            except OSError:
                pass
            try:
                termios.tcsetattr(in_fd, termios.TCSADRAIN, old_term)
            except (OSError, termios.error):
                pass
        for sig_num, prev in ((signal.SIGWINCH, old_winch),
                              (signal.SIGTERM, old_sigterm),
                              (signal.SIGHUP, old_sighup)):
            try:
                signal.signal(sig_num, prev)
            except (OSError, ValueError):
                pass


# ── CLI entry point ───────────────────────────────────────────────────────────


def _write_stdout_utf8(text):
    data = (text + "\n").encode("utf-8", "replace")
    buf = getattr(sys.stdout, "buffer", None)
    if buf is not None:
        buf.write(data)
        buf.flush()
    else:
        sys.stdout.write(text + "\n")
        sys.stdout.flush()


def _print_once(board, width, flt, repo_url, usage_path, use_color, use_links,
                blue_links, main_checkout=None, watcher_path=None):
    text, read_err = read_board(board)
    parsed = parse_board(text, error=read_err)
    if blue_links:
        annotate_row_repos(
            parsed, board_path=board, default_repo_url=repo_url, main_checkout=main_checkout,
        )
    w_path = watcher_path if watcher_path is not None else default_watcher_path()
    prompts_info = parse_watcher_prompts(read_watcher_entry(w_path, board))
    messages_info = parse_sends_messages(read_sends_records(board))
    entries = render_entries(
        text, width, done_count=done_count(board), flt=flt, blue_links=blue_links, data=parsed,
        prompts=prompts_info, messages=messages_info,
    )
    out_lines = [
        spans_to_ansi(e["spans"], use_color=use_color, use_links=use_links)
        for e in entries
    ]
    accounts_path = default_usage_accounts_path(usage_path)
    accounts_data = read_usage(accounts_path)
    active_claude = (
        read_active_claude_dir(os.path.dirname(os.path.abspath(usage_path)))
        if (usage_path and accounts_data) else None
    )
    raw_usage = read_usage(usage_path)
    merged_usage = merge_copilot_session_usage(raw_usage, accounts_data) if accounts_data else raw_usage
    u_lines = build_usage_footer(
        merged_usage, width,
        accounts_data=accounts_data, active_claude_dir=active_claude,
    )
    if u_lines:
        out_lines.append("")
        out_lines.extend(spans_to_ansi(ul, use_color=use_color) for ul in u_lines)
    _write_stdout_utf8("\n".join(out_lines))


def main(argv):
    board = "BOARD.md"
    flt = "all"
    want_plain = False
    want_color = False
    want_links = False
    disable_links = False
    disable_poll = False
    repo_url_arg = None
    usage_arg = None
    watcher_arg = None
    forced_width = None

    args = list(argv)
    while args:
        a = args.pop(0)
        if a == "--board" and args:
            board = args.pop(0)
        elif a == "--filter" and args:
            flt = args.pop(0)
            if flt not in FILTERS:
                sys.exit("unknown --filter %r (choose from: %s)" % (flt, ", ".join(FILTERS)))
        elif a == "--repo-url" and args:
            repo_url_arg = normalize_repo_url(args.pop(0))
            if not repo_url_arg:
                sys.exit("--repo-url must be a valid https:// or git@ repository URL")
        elif a == "--usage" and args:
            usage_arg = args.pop(0)
        elif a == "--watcher" and args:
            watcher_arg = args.pop(0)
        elif a == "--width" and args:
            try:
                forced_width = int(args.pop(0))
            except ValueError:
                sys.exit("--width must be an integer")
            if forced_width <= 0:
                sys.exit("--width must be positive")
        elif a == "--plain":
            want_plain = True
        elif a == "--color":
            want_color = True
        elif a == "--links":
            want_links = True
        elif a == "--no-links":
            disable_links = True
        elif a == "--no-poll":
            disable_poll = True
        elif a in ("-h", "--help"):
            _write_stdout_utf8(__doc__.strip())
            return 0
        else:
            sys.exit(__doc__)

    no_color = bool(os.environ.get("NO_COLOR", "")) or want_plain
    main_co = None
    repo_url = None if disable_links else repo_url_arg
    usage_path = usage_arg if usage_arg is not None else default_usage_path(board)
    watcher_path = watcher_arg if watcher_arg is not None else default_watcher_path()
    is_tty = sys.stdout.isatty() and sys.stdin.isatty()

    if want_plain or want_color or want_links or forced_width is not None or not is_tty:
        width = (forced_width if forced_width is not None
                 else max(1, shutil.get_terminal_size((90, 40)).columns - 1))
        use_color = want_color and not no_color
        use_links = want_links and not want_plain and not disable_links
        _print_once(board, width, flt, repo_url, usage_path, use_color, use_links,
                    not disable_links, main_checkout=main_co, watcher_path=watcher_path)
        return 0

    try:
        interactive(
            board, flt=flt, no_color=no_color, repo_url=repo_url,
            use_links=(not disable_links), blue_links=(not disable_links),
            usage_path=usage_path, main_checkout=main_co,
            poll=(not disable_poll and usage_arg is None),
            watcher_path=watcher_path,
        )
    except KeyboardInterrupt:
        pass
    except _TtySetupError:
        width = max(1, shutil.get_terminal_size((90, 40)).columns - 1)
        _print_once(board, width, flt, repo_url, usage_path, False, False,
                    not disable_links, main_checkout=main_co, watcher_path=watcher_path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
