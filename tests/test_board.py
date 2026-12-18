"""Tests for board.py, on fixture files in a temporary git repo. No GitHub, no network.

Run: python3 tests/test_board.py   (or python3 -m unittest discover tests)
"""
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import unittest

KIT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import runtime_state  # noqa: E402,F401
BOARD_PY = KIT / "board.py"

# A board in the layout boards had before the Session id column, with one row.
OLD_BOARD = """# Board

## Waiting on owner

Next decision number: D3

| # | Session | Question | Asked |
|---|---|---|---|

## Active

| Session | Kind | Model / effort | Worktree / branch | Issues / PRs | Handoff | State | Waits on | In contact with | Jobs (ID, output) | Next action |
|---|---|---|---|---|---|---|---|---|---|---|
| `orc-7` | issue-bound | Opus / medium | `.claude/worktrees/orc-7`; `worktree-orc-7` | #7, PR #70 (open, head abc1234) | none yet | waiting-review | review of #70 | — | — | read the review |
| `orc-notes` | free-form | Opus / medium | none | none | none | running | — | — | — | — |

## Watching

| Item | Condition | Action when met | Added |
|---|---|---|---|

## Done

| Session | Issues / PRs | Finished | Outcome |
|---|---|---|---|
"""

LOCAL = """# Local settings

- Owner: Tester
- Main checkout: `/checkout`
- Node: nodeA
- Handoffs folder: `{handoffs}`
"""


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True).stdout


def utf8_locale():
    """A list of one UTF-8 locale this machine has (C.UTF-8 when present), or an empty list."""
    try:
        names = subprocess.run(["locale", "-a"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                               universal_newlines=True).stdout.split()
    except OSError:
        return []
    utf8 = [n for n in names if n.lower().replace("-", "").endswith(".utf8")]
    return sorted(utf8, key=lambda n: not n.lower().startswith("c."))[:1]

class BoardCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.listed = self.root / "listed.json"
        self.listed.write_text("[]")
        (self.root / "fake_claude.py").write_text(
            "import sys\nsys.stdout.write(open(sys.argv[1]).read())\n")
        os.environ["BOARD_CLAUDE"] = f"{sys.executable} {self.root / 'fake_claude.py'} {self.listed}"
        # gh: GitHub as a JSON file (FAKE_GH, below); empty, every number is unknown.
        (self.root / "fake_gh.py").write_text(FAKE_GH)
        self.prs = self.root / "prs.json"
        self.prs.write_text("{}")
        self.gh = f"{sys.executable} {self.root / 'fake_gh.py'} {self.prs}"
        os.environ["BOARD_GH"] = self.gh
        self.state = self.root / "state"
        self.handoffs = self.root / "handoffs"
        self.state.mkdir()
        (self.state / "BOARD.md").write_text(OLD_BOARD)
        (self.state / "LOCAL.md").write_text(LOCAL.format(handoffs=self.handoffs))
        git(self.state, "init", "-q")
        git(self.state, "config", "user.email", "t@example.com")
        git(self.state, "config", "user.name", "t")
        git(self.state, "add", ".")
        git(self.state, "commit", "-qm", "init")

    def tearDown(self):
        os.environ.pop("BOARD_CLAUDE", None)
        os.environ.pop("BOARD_GH", None)
        self.tmp.cleanup()

    def run_board(self, *args, ok=True, env=None):
        base = {k: v for k, v in os.environ.items()
                if k not in ("ANTIGRAVITY_AGENT", "ANTIGRAVITY_CONVERSATION_ID", "ANTIGRAVITY_ROOT_CONVERSATION_ID")}
        r = subprocess.run([sys.executable, str(BOARD_PY), *args], cwd=self.state, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                           env={**base, **(env or {})})
        if ok:
            self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def board(self):
        return (self.state / "BOARD.md").read_text()


class TestLocalValuesAndCells(BoardCase):
    def test_none_or_off_leaves_an_optional_setting_unset(self):
        sys.path.insert(0, str(KIT))
        import board
        local = self.state / "LOCAL.md"
        local.write_text(local.read_text() + "- Review bot: none\n- Keep Warm: off\n")
        path = self.state / "BOARD.md"
        self.assertIsNone(board.local_value(path, "Review bot"))
        self.assertIsNone(board.local_value(path, "Keep Warm"))
        self.assertEqual(board.local_value(path, "Owner"), "Tester")

    def test_start_refuses_flags_it_would_drop(self):
        r = self.run_board("start", "--permission-mode", "manual", ok=False)
        self.assertIn("permission mode comes from LOCAL.md", r.stderr)

    def test_worktree_path_reads_the_first_backticked_path(self):
        sys.path.insert(0, str(KIT))
        import board
        self.assertEqual(
            board.worktree_path("/c", {"worktree": "`.claude/worktrees/orc-12`, branch worktree-orc-12"}),
            "/c/.claude/worktrees/orc-12",
        )
        # Unbackticked branch names with slashes do not masquerade as folders.
        self.assertEqual(board.worktree_path("/c", {"worktree": "none; branch feat/x"}), "/c")


class TestSessionId(BoardCase):
    def test_row_adds_session_id_column_to_old_board(self):
        self.run_board("row", "orc-7", "id=1a1a1a1a-4aaa-4bbb-8ccc-dddddddddddd")
        lines = self.board().splitlines()
        head = next(l for l in lines if l.startswith("| Session | Kind"))
        self.assertTrue(head.endswith("| Next action | Session id | PRs owned |"))
        row7 = next(l for l in lines if l.startswith("| `orc-7`"))
        self.assertTrue(row7.endswith("| 1a1a1a1a-4aaa-4bbb-8ccc-dddddddddddd | — |"))
        other = next(l for l in lines if l.startswith("| `orc-notes`"))
        self.assertTrue(other.endswith("| — | — |"))
        self.assertEqual(git(self.state, "status", "--porcelain"), "")

    def test_show_says_when_the_board_is_empty(self):
        (self.state / "BOARD.md").write_text((KIT / "BOARD.template.md").read_text())
        git(self.state, "commit", "-qam", "empty board")
        self.assertIn("no open decisions, no Active rows, nothing watched.", self.run_board("show").stdout)

    def test_show_reads_old_board(self):
        out = self.run_board("show").stdout
        self.assertIn("[waiting-review]", out)

    def test_resume_prints_wake_commands(self):
        self.run_board("row", "orc-7", "id=1a1a1a1a-4aaa-4bbb-8ccc-dddddddddddd")
        out = self.run_board("resume", env=NO_PROC(self.root)).stdout
        self.assertIn("LOCAL.md node: nodeA", out)
        self.assertIn("(cd /checkout/.claude/worktrees/orc-7 && claude --bg --resume "
                      "1a1a1a1a-4aaa-4bbb-8ccc-dddddddddddd \"<message>\")", out)
        self.assertIn("orc-notes: no session id", out)


ID7 = "1a1a1a1a-4aaa-4bbb-8ccc-dddddddddddd"
IDN = "11111111-2222-4333-8444-555555555555"


def NO_PROC(root):
    """An environment with an empty /proc, isolated runtime state, and no transcripts."""
    (root / "proc").mkdir(exist_ok=True)
    (root / "agy-state").mkdir(exist_ok=True)
    (root / "xdg-state").mkdir(exist_ok=True)
    return {"BOARD_PROC": str(root / "proc"), "BOARD_PROJECTS": str(root / "projects"),
            "BOARD_AGY_STATE": str(root / "agy-state"),
            "XDG_STATE_HOME": str(root / "xdg-state"),
            "BOARD_COPILOT_HOME": str(root / "copilot-home"),
            "BOARD_AGY_SETTINGS": str(root / "agy-settings.json"),
            "BOARD_AGY_PROJECTS": str(root / "agy-projects"),
            "CLAUDE_CODE_MESSAGING_SOCKET": str(root / "socks" / "1.sock"),
            "BOARD_CLAUDE": "true",  # prints nothing: no session is listed
            "HERDR_ENV": ""}  # not inside Herdr, even when the tests run in a Herdr pane


class TestAlive(BoardCase):
    def setUp(self):
        super().setUp()
        self.run_board("row", "orc-7", f"id={ID7}")
        self.run_board("row", "orc-notes", f"id={IDN}")
        self.env = NO_PROC(self.root)
        (self.root / "socks").mkdir()

    def process(self, pid, *targets):
        fd = self.root / "proc" / str(pid) / "fd"
        fd.mkdir(parents=True)
        for n, t in enumerate(targets):
            os.symlink(t, str(fd / str(n)))

    def test_live_and_dead_rows(self):
        self.run_board("row", "orc-notes", "state=idle")
        self.process(500, f"/tmp/claude-1/-checkout/{ID7}/tasks", "/dev/null")
        (self.root / "socks" / "500.sock").write_text("")
        # A child writing inside the notes session's tasks folder is not that session.
        self.process(600, f"/tmp/claude-1/-checkout/{IDN}/tasks/x.output")
        out = self.run_board("alive", env=self.env).stdout
        self.assertIn(f"orc-7  live  pid 500  uds:{self.root}/socks/500.sock", out)
        self.assertIn("orc-notes  dead (row says idle)", out)
        self.assertNotIn("MOST WORKERS ARE DEAD", out)
        wake = self.run_board("resume", env=self.env).stdout
        self.assertIn("orc-7: live (pid 500); not woken", wake)
        self.assertIn(f"orc-notes: (cd /checkout && claude --bg --resume {IDN} \"<message>\")", wake)

    def test_just_woken_session_is_found_by_its_folder_or_the_listing(self):
        # A session just woken holds no tasks folder yet. Its process owns a socket and runs
        # in the row's worktree; a worker without a worktree is found in `claude agents --json`.
        self.run_board("row", "orc-7", "state=running")
        (self.root / "proc" / "700").mkdir(parents=True)
        os.symlink("/checkout/.claude/worktrees/orc-7", str(self.root / "proc" / "700" / "cwd"))
        (self.root / "socks" / "700.sock").write_text("")
        stub = self.root / "claude"
        stub.write_text('#!/bin/sh\necho \'[{"sessionId": "%s", "state": "working"}]\'\n' % IDN)
        stub.chmod(0o755)
        env = dict(self.env, BOARD_CLAUDE=str(stub))
        out = self.run_board("alive", env=env).stdout
        self.assertIn(f"orc-7  live  pid 700  uds:{self.root}/socks/700.sock  (found by its folder)", out)
        self.assertIn("orc-notes  live  (listed by `claude agents`; no process found, so no address)", out)
        self.assertNotIn("MOST WORKERS ARE DEAD", out)
        wake = self.run_board("resume", env=env).stdout
        self.assertIn("orc-7: live (pid 700); not woken", wake)
        self.assertIn("orc-notes: live (listed by `claude agents`); not woken", wake)

    def test_a_listed_entry_no_process_holds_is_stale_once_woken_long_ago(self):
        # On a new machine, entries woken days before read `blocked` with no process.
        # Woken minutes ago, the same entry is a session starting, and stays live.
        import time
        ms = lambda when: int(time.mktime(time.strptime(when, "%Y-%m-%d %H:%M")) * 1000)
        self.run_board("row", "orc-7", "state=running")
        stub = self.root / "claude"
        stub.write_text("#!/bin/sh\necho '%s'\n" % json.dumps([
            {"id": ID7[:8], "sessionId": ID7, "state": "blocked", "startedAt": ms("2026-12-04 16:00")},
            {"id": IDN[:8], "sessionId": IDN, "state": "working", "startedAt": ms("2026-12-07 10:05")}]))
        stub.chmod(0o755)
        env = dict(self.env, BOARD_CLAUDE=str(stub), BOARD_NOW="2026-12-07 10:07")
        stop = f"stop the entry: `claude stop {ID7[:8]}`"
        out = self.run_board("alive", env=env).stdout
        self.assertIn("orc-7  stale: `claude agents` lists it blocked (woken 2026-12-04 16:00), "
                      "but no process on this node holds it; " + stop, out)
        self.assertIn("orc-notes  live  (listed by `claude agents`", out)
        self.assertNotIn("MOST WORKERS ARE DEAD", out)  # 1 of 2 running rows is not most
        wake = self.run_board("resume", env=env).stdout
        self.assertIn(stop + "; then wake it:\norc-7: (cd /checkout/.claude/worktrees/orc-7 && claude --bg --resume", wake)
        self.assertIn("orc-notes: live (listed by `claude agents`); not woken", wake)
        out = self.run_board("account", env=env).stdout
        self.assertIn("orc-7  stale: ", out)
        sweep = self.run_board("sweep", env=dict(env, BOARD_GH="false", BOARD_SQUEUE="true")).stdout
        self.assertIn("Sessions: 1 live of 2 rows; dead but the row says running: orc-7; live but "
                      "the row says stopped: none; stale entries: 1:\n  orc-7  stale: ", sweep)
        # Twenty minutes later the second entry, still with no process, is stale too.
        out = self.run_board("alive", env=dict(env, BOARD_NOW="2026-12-07 10:27")).stdout
        self.assertTrue(out.startswith("MOST WORKERS ARE DEAD (2 of 2 running rows)"), out)
        self.assertIn(f"orc-notes  stale: `claude agents` lists it working", out)

    def test_a_process_in_the_entrys_own_folder_keeps_it_live(self):
        # A session started in a job folder (not its Worktree cell) and woken, still without its
        # tasks folder: a process with a socket runs in the entry's `cwd`, so it is not stale.
        import time
        job = self.root / "jobs" / "q"
        job.mkdir(parents=True)
        (self.root / "proc" / "710").mkdir(parents=True)
        os.symlink(str(job), str(self.root / "proc" / "710" / "cwd"))
        (self.root / "socks" / "710.sock").write_text("")
        ms = int(time.mktime(time.strptime("2026-12-07 09:00", "%Y-%m-%d %H:%M")) * 1000)
        stub = self.root / "claude"
        stub.write_text("#!/bin/sh\necho '%s'\n" % json.dumps([
            {"id": IDN[:8], "sessionId": IDN, "state": "blocked", "startedAt": ms, "cwd": str(job)}]))
        stub.chmod(0o755)
        env = dict(self.env, BOARD_CLAUDE=str(stub), BOARD_NOW="2026-12-07 10:07")
        out = self.run_board("alive", env=env).stdout
        self.assertIn("orc-notes  live  (listed by `claude agents`", out)
        os.unlink(str(self.root / "socks" / "710.sock"))
        out = self.run_board("alive", env=env).stdout
        self.assertIn("orc-notes  stale: ", out)

    def test_most_running_rows_dead_is_loud(self):
        # The fixture's rows are waiting-review and running: only the running one counts.
        out = self.run_board("alive", env=self.env).stdout
        self.assertTrue(out.startswith("MOST WORKERS ARE DEAD (1 of 1 running rows)"), out)
        self.assertIn("orc-7  dead (row says waiting-review)", out)
        self.assertIn("orc-notes  dead  <- the row says running", out)
        self.run_board("row", "orc-notes", "state=idle")
        out = self.run_board("alive", env=self.env).stdout
        self.assertNotIn("MOST WORKERS ARE DEAD", out)

    def test_resume_message_file_and_transcript_folder(self):
        msg = self.root / "wake.txt"
        msg.write_text("Restarted; your orchestrator is at uds:x.")
        # The notes session was started in the checkout, so it resumes from there; the 7 row's
        # worker started in its worktree.
        folder = self.root / "projects" / "-checkout--claude-worktrees-orc-7"
        folder.mkdir(parents=True)
        (folder / f"{ID7}.jsonl").write_text("")
        out = self.run_board("resume", "--message-file", str(msg), env=self.env).stdout
        self.assertIn(f"(cd /checkout/.claude/worktrees/orc-7 && claude --bg --resume {ID7} "
                      f"\"$(cat {msg})\")", out)

    def test_resume_under_the_account_and_its_transcripts(self):
        # LOCAL.md names the account: the wake line carries it, and the transcript that picks the
        # folder is read from the account's projects folder.
        account = self.root / "acct b"
        folder = account / "projects" / "-checkout--claude-worktrees-orc-7"
        folder.mkdir(parents=True)
        (folder / f"{ID7}.jsonl").write_text("")
        with open(str(self.state / "LOCAL.md"), "a") as fh:
            fh.write(f"- Claude config folder: `{account}`\n")
        env = {k: v for k, v in self.env.items() if k != "BOARD_PROJECTS"}
        saved = os.environ.pop("BOARD_PROJECTS", None)
        try:
            out = self.run_board("resume", env=env).stdout
        finally:
            if saved is not None:
                os.environ["BOARD_PROJECTS"] = saved
        self.assertIn(f"(cd /checkout/.claude/worktrees/orc-7 && CLAUDE_CONFIG_DIR='{account}' "
                      f"claude --bg --resume {ID7} \"<message>\")", out)

    def test_a_relative_account_folder_is_refused(self):
        with open(str(self.state / "LOCAL.md"), "a") as fh:
            fh.write("- Claude config folder: `~/.claude-b`\n")
        r = self.run_board("alive", env=self.env, ok=False)
        self.assertIn("must be an absolute path", r.stderr)


def turn(tokens, when, sidechain=False):
    """One transcript line: an assistant turn that ran with TOKENS of context at WHEN (UTC)."""
    return json.dumps({"type": "assistant", "isSidechain": sidechain, "timestamp": when,
                       "message": {"usage": {"input_tokens": 10, "cache_read_input_tokens": tokens - 110,
                                             "cache_creation_input_tokens": 100}}}) + "\n"


class TestContext(BoardCase):
    OWN = "99999999-8888-4777-8666-555555555555"

    def setUp(self):
        super().setUp()
        self.run_board("row", "orc-7", f"id={ID7}")
        self.env = NO_PROC(self.root)
        self.env["TZ"] = "UTC"
        self.env["BOARD_NOW"] = "2026-11-25 13:30"
        main = self.root / "projects" / "-checkout"
        main.mkdir(parents=True)
        (main / f"{ID7}.jsonl").write_text(
            turn(500000, "2026-11-25T13:00:05.000Z") + turn(9, "2026-11-25T13:10:00Z", sidechain=True)
            + "not json\n")
        (main / f"{self.OWN}.jsonl").write_text(turn(120000, "2026-11-25T13:29:00Z"))

    def test_rows_and_the_orchestrator_by_newest_transcript(self):
        out = self.run_board("context", env=self.env).stdout
        self.assertRegex(out, r"orc-7 +no +500,000 +13:00 +29  past 400k")
        self.assertRegex(out, r"orc-notes +no +no session id")
        self.assertRegex(out, r"\(this orchestrator\) +yes +120,000 +13:29 +1\n")
        self.assertIn("Orchestrator session 99999999: found by the newest transcript of the "
                      "orchestrator folder's project folder", out)

    def test_orchestrator_by_the_address_socket(self):
        (self.state / "ADDRESS").write_text("uds:/tmp/socks/4242.sock\n\nwritten by board.py here\n")
        fd = self.root / "proc" / "4242" / "fd"
        fd.mkdir(parents=True)
        os.symlink(f"/tmp/claude-1/-checkout/{IDN}/tasks", str(fd / "3"))
        (self.root / "projects" / "-elsewhere").mkdir()
        (self.root / "projects" / "-elsewhere" / f"{IDN}.jsonl").write_text(turn(410000, "2026-11-25T13:20:00Z"))
        out = self.run_board("context", env=self.env).stdout
        self.assertRegex(out, r"\(this orchestrator\) +yes +410,000 +13:20 +10  past 400k")
        self.assertIn("Orchestrator session 11111111: found by the process of the ADDRESS socket "
                      "(pid 4242).", out)


    def test_orchestrator_after_clears_follows_the_derived_from_links(self):
        # The process still holds the first session's tasks folder; each /clear started a new
        # transcript that names the one before it ("derived-from ... via clear").
        (self.state / "ADDRESS").write_text("uds:/tmp/socks/4242.sock\n")
        fd = self.root / "proc" / "4242" / "fd"
        fd.mkdir(parents=True)
        os.symlink(f"/tmp/claude-1/-checkout/{IDN}/tasks", str(fd / "3"))
        d = self.root / "projects" / "-elsewhere"
        d.mkdir()
        a, b, launched, other = ("aaaaaaaa-0000-4000-8000-00000000000" + c for c in "1234")

        def derived(parent, via):
            return json.dumps({"type": "derived-from", "v": "1", "sessions": [
                {"type": "claude_code_session", "id": parent, "via": via}]}) + "\n"
        files = [(IDN, turn(453000, "2026-11-24T22:52:00Z")),
                 (a, derived(IDN, "clear") + turn(100000, "2026-11-25T10:00:00Z")),
                 (b, json.dumps({"type": "mode"}) + "\n" + derived(a, "clear") + turn(150000, "2026-11-25T13:25:00Z")),
                 (launched, derived(b, "launch") + turn(9000, "2026-11-25T13:28:00Z")),
                 (other, turn(7000, "2026-11-25T13:29:00Z"))]
        for n, (sid, text) in enumerate(files):
            (d / f"{sid}.jsonl").write_text(text)
            os.utime(str(d / f"{sid}.jsonl"), (1000 + n, 1000 + n))
        # A fork of A repeats A's parent link and continues in its own chain; the newest end wins.
        fork, fork_next = ("bbbbbbbb-0000-4000-8000-00000000000" + c for c in "12")
        (d / f"{fork}.jsonl").write_text(json.dumps({"type": "derived-from", "sessions": [
            {"type": "claude_code_session", "id": IDN, "via": "clear"},
            {"type": "claude_code_session", "id": a, "via": "fork"}]}) + "\n" + turn(5000, "2026-11-25T11:00:00Z"))
        (d / f"{fork_next}.jsonl").write_text(derived(fork, "clear") + turn(6000, "2026-11-25T11:30:00Z"))
        os.utime(str(d / f"{fork}.jsonl"), (1001.2, 1001.2))  # newer than A, so a single step would take it
        os.utime(str(d / f"{fork_next}.jsonl"), (1001.5, 1001.5))
        out = self.run_board("context", env=self.env).stdout
        self.assertRegex(out, r"\(this orchestrator\) +yes +150,000 +13:25 +5\n")
        self.assertIn("Orchestrator session aaaaaaaa: found by the process of the ADDRESS socket "
                      "(pid 4242), then 2 /clear link(s) forward to its newest transcript", out)


BRIEF_LOCAL = """
- Kit: `/kit`
- Handoff rules: the Handoffs section of `/checkout/NOTES.md` (with an older table). Point briefs there.

## Briefs also carry

- Briefs also carry: shell: `rm` is aliased; use `\\rm -f`.
- Briefs also carry (synthetic example rule A): every post gets a pass
  first (plain sentences); editing it is approved.
- Briefs also carry (synthetic example rule B): a write into the tree
  is approved in your own session.

## Other

- Not carried: this note stays here.
  - nor this one.
"""


class TestBrief(BoardCase):
    DRAFT = ("# Brief: {name}\n\nWorking for {owner_name}. First read `{rules}`.\n"
             "- **Handoff**: none. Content rules: {handoff_rules}.\n- **Address**: `{address}`.\n"
             "- **Inbox**: `{inbox}`.\n- Frontier: gh api -F owner='{owner}' ...\n"
             "- **Owner's rules**:\n{owner_rules}\n- **For this worker only**: none\n")

    def setUp(self):
        super().setUp()
        with (self.state / "LOCAL.md").open("a") as fh:
            fh.write(BRIEF_LOCAL)
        git(self.state, "commit", "-qam", "local")
        self.run_board("row", "orc-7", "worktree=`.claude/worktrees/orc-7`; `worktree-orc-7`")
        self.draft = self.root / "draft.md"
        self.draft.write_text(self.DRAFT)

    def test_expands_every_placeholder_from_local(self):
        r = self.run_board("brief", "orc-7", "--from", str(self.draft))
        self.assertIn("left as written (not a brief placeholder): {owner}", r.stderr)
        state = self.state.resolve()
        self.assertEqual(r.stdout, (
            "# Brief: orc-7\n\nWorking for Tester. First read `/kit/RULES.md`.\n"
            "- **Handoff**: none. Content rules: the Handoffs section of `/checkout/NOTES.md`.\n"
            f"- **Address**: `{state}/ADDRESS`.\n"
            "- **Inbox**: `/checkout/.claude/worktrees/orc-7/INBOX_orc-7.md`.\n"
            "- Frontier: gh api -F owner='{owner}' ...\n"
            "- **Owner's rules**:\n"
            "  - shell: `rm` is aliased; use `\\rm -f`.\n"
            "  - (synthetic example rule A): every post gets a pass\n"
            "    first (plain sentences); editing it is approved.\n"
            "  - (synthetic example rule B): a write into the tree\n"
            "    is approved in your own session.\n"
            "- **For this worker only**: none\n"))

    def test_inbox_for_a_replacement_a_folder_and_no_worktree(self):
        def inbox(*args):
            out = self.run_board("brief", *args, "--from", str(self.draft)).stdout
            return next(l for l in out.splitlines() if "Inbox" in l)
        self.assertIn("/checkout/.claude/worktrees/orc-7/INBOX_orc-7.md", inbox("orc-7-3"))
        self.assertIn("/jobs/x/INBOX_orc-notes.md", inbox("orc-notes", "--in", "/jobs/x/"))
        r = self.run_board("brief", "orc-notes", "--in", "/jobs/x/", "--from", str(self.draft))
        self.assertIn("warning: the sweep reads that inbox only when orc-notes's row names the "
                      "folder: board.py row orc-notes 'worktree=`/jobs/x/`'", r.stderr)
        self.assertIn(f"{self.state.resolve()}/inbox/orc-notes.md", inbox("orc-notes"))
        self.assertIn(f"{self.state.resolve()}/inbox/orc-new.md", inbox("orc-new"))

    def test_out_in_the_state_folder_is_committed(self):
        self.run_board("brief", "orc-7", "--from", str(self.draft), "--out", "briefs/orc-7.md")
        self.assertIn("# Brief: orc-7", (self.state / "briefs" / "orc-7.md").read_text())
        self.assertEqual(git(self.state, "status", "--porcelain"), "")
        self.assertEqual(git(self.state, "log", "-1", "--format=%s").strip(), "Brief: orc-7")

    def test_missing_local_value_is_refused(self):
        (self.state / "LOCAL.md").write_text(LOCAL.format(handoffs=self.handoffs))
        r = self.run_board("brief", "orc-7", "--from", str(self.draft), ok=False)
        self.assertIn("LOCAL.md gives no value for: {handoff_rules}.", r.stderr)
        # A new setup's LOCAL.md has no "Briefs also carry" note: the rules read "none".
        with (self.state / "LOCAL.md").open("a") as fh:
            fh.write("- Handoff rules: `/kit/HANDOFFS.md`\n")
        out = self.run_board("brief", "orc-7", "--from", str(self.draft)).stdout
        self.assertIn("- **Owner's rules**:\n  - none\n", out)

    def test_the_kit_template_expands_fully(self):
        r = self.run_board("brief", "orc-7", "--from", str(KIT / "BRIEF_TEMPLATE.md"))
        self.assertTrue(r.stdout.startswith("# Brief: orc-7\n"), r.stdout[:80])
        self.assertNotRegex(r.stdout, r"\{[a-z_]+\}")
        # Every <...> of the template, those that span lines or hold an <owner> included.
        self.assertIn("warning: 19 <...> placeholder(s) still to write by hand, first: <what to produce>",
                      r.stderr)

    def test_the_kit_template_asks_about_jobs_and_their_size(self):
        steps = (KIT / "BRIEF_TEMPLATE.md").read_text().split("**Pre-approved steps**")[1]
        steps = " ".join(steps.split("- **How the result reaches the owner**")[0].split())
        self.assertIn("Jobs within a stated size: <yes / no, and the size", steps)
        self.assertIn("A job past this size is asked for each time", steps)
        rules = " ".join((KIT / "RULES.md").read_text().split())
        self.assertIn("merges, deletions, and jobs beyond the size the brief states", rules)

    def test_brief_rules_file_overrides_local_and_warns_on_leftover_local_notes(self):
        (self.state / "BRIEF_RULES.md").write_text(
            "# Brief rules\n\n"
            "Copied into every worker's brief; not read at orchestrator start.\n\n"
            "- shell: `rm` is aliased; use `\\rm -f`.\n"
            "- Briefs also carry (synthetic example rule C): every post gets a pass\n"
            "  first (plain sentences).\n"
            "- review cadence:\n"
            "  | Push | Claude | agy |\n"
            "  |---|---|---|\n"
            "  | First | yes | yes |\n"
            "  - sub-rule one\n"
            "    wrapped sub-rule\n"
            "\n"
            "  second paragraph under same rule\n"
            "- Briefs also carry-over rule stays intact.\n"
            "\n"
            "## Ignored heading\n"
            "Plain prose outside bullets is ignored.\n"
        )
        r = self.run_board("brief", "orc-7", "--from", str(self.draft))
        self.assertIn("Warning: BRIEF_RULES.md exists, so 3 'Briefs also carry' note(s) in LOCAL.md "
                      "were ignored; move them to BRIEF_RULES.md.", r.stderr)
        self.assertIn(
            "- **Owner's rules**:\n"
            "  - shell: `rm` is aliased; use `\\rm -f`.\n"
            "  - (synthetic example rule C): every post gets a pass\n"
            "    first (plain sentences).\n"
            "  - review cadence:\n"
            "    | Push | Claude | agy |\n"
            "    |---|---|---|\n"
            "    | First | yes | yes |\n"
            "    - sub-rule one\n"
            "      wrapped sub-rule\n"
            "\n"
            "    second paragraph under same rule\n"
            "  - Briefs also carry-over rule stays intact.\n"
            "- **For this worker only**: none\n",
            r.stdout,
        )
        self.assertNotIn("Plain prose outside bullets", r.stdout)
        no_rules_draft = self.root / "no_rules.md"
        no_rules_draft.write_text("# Brief: {name}\n\nOwner: {owner_name}\n")
        r_no_rules = self.run_board("brief", "orc-7", "--from", str(no_rules_draft))
        self.assertEqual(r_no_rules.stderr, "")
        saved_rules = (self.state / "BRIEF_RULES.md").read_text()
        (self.state / "BRIEF_RULES.md").write_text("# Brief rules\n\nNothing yet.\n")
        r = self.run_board("brief", "orc-7", "--from", str(self.draft))
        self.assertIn("- **Owner's rules**:\n  - none\n", r.stdout)
        (self.state / "BRIEF_RULES.md").write_text(saved_rules)
        clean_local = "\n".join(l for l in (self.state / "LOCAL.md").read_text().splitlines()
                                if not l.startswith("- Briefs also carry") and not l.startswith("  "))
        (self.state / "LOCAL.md").write_text(clean_local + "\n")
        r = self.run_board("brief", "orc-7", "--from", str(KIT / "BRIEF_TEMPLATE.md"))
        self.assertNotIn("left as written", r.stderr)
        self.assertNotIn("BRIEF_RULES.md exists", r.stderr)
        self.assertIn("  - shell: `rm` is aliased; use `\\rm -f`.\n", r.stdout)


# claude for launch: sessions in a JSON file, transcripts under $BOARD_PROJECTS, each call
# logged with its folder. MODE in the state file: "ok", or "nokeepwarm" (the launch prompt does
# not arm Keep Warm).
FAKE_CLAUDE = r'''import json, os, re, sys
state_file, args = sys.argv[1], sys.argv[2:]
st = json.load(open(state_file))
st["calls"].append({"cwd": os.getcwd(), "args": args, "config": os.environ.get("CLAUDE_CONFIG_DIR")})
projects = os.environ["BOARD_PROJECTS"]
SID = "2b2b2b2b-4eee-4fff-8aaa-bbbbbbbbbbbb"

def write(folder, *entries):
    d = os.path.join(projects, re.sub(r"[^A-Za-z0-9]", "-", folder))
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, SID + ".jsonl"), "a") as fh:
        for e in entries:
            fh.write(json.dumps(e) + "\n")

if args[:1] == ["agents"]:
    print(json.dumps(st["agents"]))
elif "--bg" in args:
    name = args[args.index("-n") + 1]
    folder = os.getcwd() + ("/.claude/worktrees/" + name if "-w" in args else "")
    st["home"] = os.getcwd()
    st["agents"] = [{"id": SID[:8], "sessionId": SID, "name": name, "cwd": os.getcwd(), "state": "working"}]
    if args[-1] == "/keepwarm 8h" and st["mode"] != "nokeepwarm":
        write(folder, {"type": "system", "subtype": "local_command",
                       "content": "<local-command-stdout>keepwarm on for 8h00m</local-command-stdout>"})
    elif args[-1] != "/keepwarm 8h":
        write(folder, {"type": "user", "message": {"content": args[-1]}}, {"type": "assistant", "message": {}})
    print("backgrounded · " + SID[:8] + " · " + name)
json.dump(st, open(state_file, "w"))
'''

SID_T = "2b2b2b2b-4eee-4fff-8aaa-bbbbbbbbbbbb"


# herdr for launch: answers from a JSON file, each call logged in it.
FAKE_HERDR = r"""import json, sys
state_file, args = sys.argv[1], sys.argv[2:]
st = json.load(open(state_file))
st["calls"].append(args)
json.dump(st, open(state_file, "w"))
if args[:2] == ["worktree", "list"]:
    print(json.dumps({"result": {"worktrees": st["worktrees"]}}))
elif args[:2] == ["worktree", "open"]:
    print(json.dumps({"result": {"workspace": {"workspace_id": "w9", "worktree": {"is_linked_worktree": st["linked"]}},
                                 "root_pane": {"pane_id": "w9:p1"}}}))
elif args[:2] == ["pane", "run"]:
    print("ok")
elif args[:2] == ["pane", "list"] and "panes" in st:  # panes: {pane id: its process info}
    print(json.dumps({"result": {"panes": [{"pane_id": p} for p in st["panes"]]}}))
elif args[:2] == ["pane", "process-info"] and "panes" in st:
    print(json.dumps({"result": {"process_info": dict(st["panes"][args[3]], pane_id=args[3])}}))
"""


class LaunchCase(BoardCase):
    def setUp(self):
        super().setUp()
        self.checkout = self.root / "checkout"
        self.wt = self.checkout / ".claude" / "worktrees" / "orc-7"
        self.wt.mkdir(parents=True)
        self.jobdir = self.root / "jobs" / "x"
        self.jobdir.mkdir(parents=True)
        local = (self.state / "LOCAL.md").read_text().replace("`/checkout`", f"`{self.checkout}`")
        (self.state / "LOCAL.md").write_text(local + "- Keep Warm: yes\n")
        (self.state / "ADDRESS").write_text("uds:/run/orc.sock\n")
        git(self.state, "add", "ADDRESS")
        git(self.state, "commit", "-qam", "local")
        (self.root / "fake_launch.py").write_text(FAKE_CLAUDE)
        (self.root / "fake_herdr.py").write_text(FAKE_HERDR)
        (self.root / "socks").mkdir()
        self.st = self.root / "claude_state.json"
        self.hst = self.root / "herdr_state.json"
        self.brief = self.root / "brief.md"
        self.brief.write_text("# Brief: orc-7\n\nYou are a worker.\n")
        self.env = NO_PROC(self.root)
        self.env.update(BOARD_CLAUDE=f"{sys.executable} {self.root / 'fake_launch.py'} {self.st}",
                        BOARD_HERDR=f"{sys.executable} {self.root / 'fake_herdr.py'} {self.hst}",
                        BOARD_POLL="0.01")

    def message(self, worktree=True):
        return (f"message: your brief is the file {self.brief}; read it in full and follow it as your "
                "starting prompt. You are orc-7"
                + (", in the worktree .claude/worktrees/orc-7 (enter it first)" if worktree else "")
                + ". Reply to uds:/run/orc.sock (also the first line of the ADDRESS file the brief names) "
                "with one line once you have read it.")

    def launch(self, *args, mode="ok", ok=True, agents=(), env=None, herdr=None):
        self.st.write_text(json.dumps({"mode": mode, "calls": [], "agents": list(agents)}))
        self.hst.write_text(json.dumps(dict({"calls": [], "worktrees": [], "linked": True}, **(herdr or {}))))
        import shutil
        shutil.rmtree(str(self.root / "projects"), ignore_errors=True)  # each launch its own transcripts
        r = self.run_board("launch", *args, "--brief", str(self.brief), "--wait", "1",
                           env=dict(self.env, **(env or {})), ok=ok)
        return r, json.loads(self.st.read_text())["calls"]

    def herdr_calls(self):
        return json.loads(self.hst.read_text())["calls"]

    def process(self, pid, cwd=None, tasks=None):
        d = self.root / "proc" / str(pid)
        (d / "fd").mkdir(parents=True)
        if tasks:
            os.symlink(f"/tmp/claude-1/-x/{tasks}/tasks", str(d / "fd" / "0"))
        if cwd:
            os.symlink(str(cwd), str(d / "cwd"))
        (self.root / "socks" / f"{pid}.sock").write_text("")

class TestLaunch(LaunchCase):
    def test_w_launch_records_the_id_and_prints_the_message(self):
        self.process(500, tasks=SID_T)  # the new session's process, found by its id
        r, calls = self.launch("orc-7", "-w", "--model", "claude-haiku-5-5", "--effort", "low")
        started = [c for c in calls if c["args"][0] != "agents"]
        self.assertEqual(len(started), 1)  # no stop, no resume
        self.assertEqual(started[0]["cwd"], str(self.checkout))
        expected_settings = str(self.root / "agy-state" / "claude-hooks" / "orc-7.json")
        self.assertEqual(started[0]["args"], ["--bg", "-n", "orc-7", "-w", "orc-7", "--model",
                                              "claude-haiku-5-5", "--effort", "low", "--permission-mode", "auto",
                                              "--remote-control", "orc-7", "--settings", expected_settings,
                                              "/keepwarm 8h"])
        self.assertIn(f"orc-7  {SID_T}  uds:{self.root}/socks/500.sock", r.stdout)
        self.assertNotIn("by its folder", r.stdout)
        self.assertIn(f"send it, by uds:{self.root}/socks/500.sock or else by the name orc-7:", r.stdout)
        self.assertIn(self.message(), r.stdout)
        row = next(l for l in self.board().splitlines() if l.startswith("| `orc-7`"))
        self.assertIn(f"| {SID_T} |", row)
        self.assertIn(f"Launched orc-7, session {SID_T}", (self.state / "log" / "orc-7.md").read_text())
        self.assertEqual(self.herdr_calls(), [])  # not inside Herdr
        self.assertEqual(git(self.state, "status", "--porcelain"), "")

    def test_every_call_runs_under_the_account_local_md_names(self):
        # No line: calls keep the caller's environment, as before.
        dry, calls = self.launch("orc-7", "-w", "--dry-run", env={"CLAUDE_CONFIG_DIR": "/elsewhere"})
        self.assertEqual({c["config"] for c in calls}, {"/elsewhere"})
        self.assertNotIn("CLAUDE_CONFIG_DIR=", dry.stdout)
        account = self.root / "acct-b"
        with open(str(self.state / "LOCAL.md"), "a") as fh:
            fh.write(f"- Claude config folder: `{account}`\n")
        git(self.state, "commit", "-qam", "account")
        dry, _ = self.launch("orc-7", "-w", "--dry-run")
        self.assertIn(f"&& CLAUDE_CONFIG_DIR={account} ", dry.stdout)
        self.process(500, tasks=SID_T)
        r, calls = self.launch("orc-7", "-w", env={"CLAUDE_CONFIG_DIR": "/elsewhere"})
        self.assertTrue(calls)
        self.assertEqual({c["config"] for c in calls}, {str(account)})

    def test_a_session_on_another_account_is_named_and_left_running(self):
        account = self.root / "acct-b"
        with open(str(self.state / "LOCAL.md"), "a") as fh:
            fh.write(f"- Claude config folder: `{account}`\n")
        git(self.state, "commit", "-qam", "account")
        self.process(500, tasks=SID_T)
        (self.root / "proc" / "500" / "environ").write_bytes(b"CLAUDE_CONFIG_DIR=/other\0")
        r, calls = self.launch("orc-7", "-w", ok=False)
        self.assertIn(f"runs under /other, not the account account.env names ({account})", r.stderr)
        self.assertIn(self.message(), r.stderr)
        self.assertFalse([c for c in calls if c["args"][0] in ("stop", "rm")])

    def test_an_untrusted_folder_gets_the_fix(self):
        stub = self.root / "untrusted.py"
        stub.write_text("import sys\nif sys.argv[1] == 'agents': print('[]')\nelse:\n"
                        "    print('Workspace not trusted. Run `claude` in /x once.'); sys.exit(1)\n")
        r = self.run_board("launch", "orc-7", "-w", "--brief", str(self.brief), ok=False,
                           env=dict(self.env, BOARD_CLAUDE=f"{sys.executable} {stub}"))
        self.assertIn(f"This account has not trusted {self.checkout}: run `cd {self.checkout} && claude` "
                      "once, accept the trust prompt, then /exit.", r.stderr)

    def test_an_older_socket_in_the_same_folder_is_not_named(self):
        self.process(600, cwd=self.jobdir)  # an older session's process, there before the launch
        r, _ = self.launch("orc-7-2", "--in", str(self.jobdir))
        self.assertIn(f"orc-7-2  {SID_T}  no socket found yet", r.stdout)
        self.assertNotIn("600.sock", r.stdout)
        self.assertIn("send it, by its socket from `board.py alive` or else by the name orc-7-2:", r.stdout)

    def test_a_new_socket_in_its_folder_is_named_beside_two_older_ones(self):
        # Two older sessions share the folder; the launch's own process has no tasks folder yet.
        self.process(600, cwd=self.jobdir)
        self.process(601, cwd=self.jobdir)
        fake = (self.root / "fake_launch.py").read_text()
        (self.root / "fake_launch.py").write_text(fake.replace(
            'print("backgrounded · "',
            'pd = os.path.join(os.environ["BOARD_PROC"], "700"); os.makedirs(pd, exist_ok=True)\n'
            '    os.path.exists(pd + "/cwd") or os.symlink(os.getcwd(), pd + "/cwd")\n'
            '    open(os.path.join(os.path.dirname(os.environ["CLAUDE_CODE_MESSAGING_SOCKET"]), "700.sock"), "w").close()\n'
            '    print("backgrounded · "'))
        r, _ = self.launch("orc-7-2", "--in", str(self.jobdir))
        self.assertIn(f"orc-7-2  {SID_T}  uds:{self.root}/socks/700.sock", r.stdout)
        self.assertIn("700.sock  (by its folder: the one new socket there, not yet tied to its id", r.stdout)

    def test_two_new_sockets_in_its_folder_give_no_socket(self):
        # A foreign session's spare process can appear in the checkout
        # during a -w launch, with a lower pid than the new session's.
        fake = (self.root / "fake_launch.py").read_text()
        (self.root / "fake_launch.py").write_text(fake.replace(
            'print("backgrounded · "',
            'for pid in ("690", "700"):\n'
            '        pd = os.path.join(os.environ["BOARD_PROC"], pid); os.makedirs(pd, exist_ok=True)\n'
            '        os.path.exists(pd + "/cwd") or os.symlink(os.getcwd(), pd + "/cwd")\n'
            '        open(os.path.join(os.path.dirname(os.environ["CLAUDE_CODE_MESSAGING_SOCKET"]), pid + ".sock"), "w").close()\n'
            '    print("backgrounded · "'))
        r, _ = self.launch("orc-7", "-w")
        self.assertIn(f"orc-7  {SID_T}  no socket found yet", r.stdout)
        self.assertNotIn(".sock or else", r.stdout)
        self.assertIn("send it, by its socket from `board.py alive` or else by the name orc-7:", r.stdout)

    def test_no_full_id_and_a_board_edit_still_give_the_message(self):
        fake = (self.root / "fake_launch.py").read_text()
        (self.root / "fake_launch.py").write_text(fake.replace(
            '"sessionId": SID, "name": name', '"sessionId": "", "name": name'))
        r, _ = self.launch("orc-7", "-w", ok=False)
        self.assertIn("gives no full id for it", r.stderr)
        self.assertIn(self.message(), r.stderr)
        (self.root / "fake_launch.py").write_text(fake.replace(
            'print("backgrounded · "',
            'open(os.environ["BOARD_FILE"], "a").write("hand edit\\n")\n    print("backgrounded · "'))
        r, _ = self.launch("orc-7", "-w", ok=False, env={"BOARD_FILE": str(self.state / "BOARD.md")})
        self.assertIn("changed while launching", r.stderr)
        self.assertIn(self.message(), r.stderr)

    def test_a_stop_after_the_start_still_gives_the_message(self):
        r, _ = self.launch("orc-7", "-w", mode="nokeepwarm", ok=False)
        self.assertIn("No 'keepwarm on for'", r.stderr)
        self.assertIn(self.message(), r.stderr)
        r, _ = self.launch("orc-7", "-w", env={"HERDR_ENV": "1"}, herdr={"linked": False}, ok=False)
        self.assertIn("not as a linked worktree", r.stderr)
        self.assertIn(self.message(), r.stderr)

    def test_replacement_inside_a_folder_records_the_plain_row(self):
        r, calls = self.launch("orc-7-2", "--in", str(self.jobdir))
        bg = next(c for c in calls if c["args"][0] == "--bg")
        self.assertEqual(bg["cwd"], str(self.jobdir))
        self.assertNotIn("-w", bg["args"])
        row = next(l for l in self.board().splitlines() if l.startswith("| `orc-7`"))
        self.assertIn(f"| {SID_T} |", row)
        self.assertNotIn("orc-7-2 |", self.board())
        self.assertIn("You are orc-7-2. Reply to uds:/run/orc.sock", r.stdout)  # no worktree

    def test_dry_run_starts_nothing(self):
        before = self.board()
        r, calls = self.launch("orc-7", "-w", "--dry-run")
        self.assertEqual([c["args"][0] for c in calls], ["agents"])  # its checks only
        self.assertEqual(self.board(), before)
        self.assertIn(f"(cd {self.checkout} && ", r.stdout)
        expected_settings = str(self.root / "agy-state" / "claude-hooks" / "orc-7.json")
        self.assertIn(f"--remote-control orc-7 --settings {expected_settings} '/keepwarm 8h')", r.stdout)
        self.assertFalse(pathlib.Path(expected_settings).exists())  # dry run stages no hook file
        self.assertIn("wait for 'keepwarm on for' in its transcript", r.stdout)
        self.assertNotIn("--resume", r.stdout)
        self.assertNotIn("stop", r.stdout)
        self.assertIn(self.message(), r.stdout)
        r, _ = self.launch("orc-7", "-w", "--dry-run", env={"HERDR_ENV": "1"})
        self.assertIn(f"herdr worktree open --cwd {self.checkout} --path {self.wt} --label orc-7 --no-focus", r.stdout)
        self.assertEqual(self.herdr_calls(), [])

    def test_worker_defaults_come_from_local_md(self):
        local = self.state / "LOCAL.md"
        local.write_text(local.read_text() + "- Worker model: model-x\n- Worker effort: high\n"
                         "- Permission mode: acceptEdits\n")
        r, _ = self.launch("orc-7", "-w", "--dry-run")
        self.assertIn("--model model-x --effort high --permission-mode acceptEdits", r.stdout)
        r, _ = self.launch("orc-7", "-w", "--dry-run", "--model", "model-y")
        self.assertIn("--model model-y --effort high", r.stdout)

    def test_keep_warm_is_off_unless_asked(self):
        local = self.state / "LOCAL.md"
        local.write_text(local.read_text().replace("- Keep Warm: yes\n", ""))
        r, _ = self.launch("orc-7", "-w", "--dry-run")
        self.assertNotIn("/keepwarm", r.stdout)
        self.assertIn("the message went as the launch prompt", r.stdout)
        r, _ = self.launch("orc-7", "-w", "--dry-run", "--keepwarm")
        expected_settings = str(self.root / "agy-state" / "claude-hooks" / "orc-7.json")
        self.assertIn(f"--remote-control orc-7 --settings {expected_settings} '/keepwarm 8h')", r.stdout)

    def test_refusals_and_failures(self):
        r, calls = self.launch("orc-99", "-w", ok=False)
        self.assertIn("No Active row for orc-99: add the row first", r.stderr)
        self.assertEqual(calls, [])
        r, calls = self.launch("orc-7", "-w", mode="nokeepwarm", ok=False)
        self.assertIn("No 'keepwarm on for'", r.stderr)
        self.assertIn("before sending the brief", r.stderr)
        self.assertEqual([c["args"][0] for c in calls if c["args"][0] != "agents"], ["--bg"])
        r = self.run_board("launch", "orc-7", "-w", "--brief", str(self.root / "none.md"), env=self.env, ok=False)
        self.assertIn("No brief at", r.stderr)

    def test_refuses_before_starting_a_second_session(self):
        def bg(calls):
            return [c for c in calls if c["args"][0] != "agents"]
        r, calls = self.launch("orc-7", "-w", ok=False, agents=[
            {"id": "aaaa0000", "sessionId": "x", "name": "orc-7", "state": "done"}])
        self.assertIn("A session named orc-7 exists (aaaa0000, done)", r.stderr)
        self.assertEqual(bg(calls), [])
        self.run_board("row", "orc-7", f"id={ID7}")
        r, calls = self.launch("orc-7-2", "--in", str(self.jobdir), ok=False, agents=[
            {"id": ID7[:8], "sessionId": ID7, "name": "orc-7", "state": "working"}])
        self.assertIn(f"The row's session {ID7[:8]} is still running", r.stderr)
        self.assertEqual(bg(calls), [])
        r = self.run_board("launch", "orc-7-2", "--in", str(self.jobdir), "--brief", str(self.brief),
                           env=dict(self.env, BOARD_CLAUDE="false"), ok=False)
        self.assertIn("`claude agents --all --json` failed", r.stderr)
        with (self.state / "BOARD.md").open("a") as fh:
            fh.write("hand edit\n")
        r, calls = self.launch("orc-7-2", "--in", str(self.jobdir), ok=False)
        self.assertIn("uncommitted changes", r.stderr)
        self.assertEqual(calls, [])

    def test_without_keepwarm_the_message_is_the_launch_prompt(self):
        r, calls = self.launch("orc-7", "-w", "--no-keepwarm")
        self.assertEqual([c["args"][0] for c in calls if c["args"][0] != "agents"], ["--bg"])
        prompt = next(c for c in calls if c["args"][0] == "--bg")["args"][-1]
        self.assertEqual("message: " + prompt, self.message())
        self.assertIn("the message went as its launch prompt", r.stdout)
        self.assertNotIn("message: ", r.stdout)

    def test_under_herdr_the_workspace_is_opened_and_attached(self):
        r, _ = self.launch("orc-7", "-w", env={"HERDR_ENV": "1"})
        calls = self.herdr_calls()
        self.assertEqual(calls[0], ["worktree", "list", "--cwd", str(self.checkout)])
        self.assertEqual(calls[1], ["worktree", "open", "--cwd", str(self.checkout), "--path", str(self.wt),
                                    "--label", "orc-7", "--no-focus"])
        self.assertEqual(calls[2], ["pane", "run", "w9:p1", f"claude attach {SID_T[:8]}"])
        self.assertIn(f"herdr: workspace w9 (orc-7) opened on {self.wt}; attached in pane w9:p1", r.stdout)
        self.assertIn(self.message(), r.stdout)
        log = (self.state / "log" / "orc-7.md").read_text()
        self.assertIn(f"Herdr workspace w9 (orc-7) opened on {self.wt}", log)
        self.assertEqual(git(self.state, "status", "--porcelain"), "")

    def test_under_herdr_an_open_workspace_is_kept_and_an_unlinked_one_stops_it(self):
        r, _ = self.launch("orc-7", "-w", "--label", "w7", env={"HERDR_ENV": "1"},
                           herdr={"worktrees": [{"path": str(self.wt), "open_workspace_id": "w4"}]})
        # The fake gives no panes: they cannot be read, so the attach is left to a person.
        self.assertEqual([c[:2] for c in self.herdr_calls()], [["worktree", "list"], ["pane", "list"]])
        self.assertIn(f"herdr: workspace w4 is already open on {self.wt}; kept. Its panes could not be read", r.stdout)
        self.assertIn(f"`claude attach {SID_T[:8]}` there", r.stdout)
        r, _ = self.launch("orc-7", "-w", env={"HERDR_ENV": "1"}, herdr={"linked": False}, ok=False)
        self.assertIn("but not as a linked worktree, so it is not nested", r.stderr)
        self.assertNotIn(["pane", "run"], [c[:2] for c in self.herdr_calls()])
        row = next(l for l in self.board().splitlines() if l.startswith("| `orc-7`"))
        self.assertIn(f"| {SID_T} |", row)  # the id is recorded before Herdr is asked

    def test_under_herdr_a_folder_in_no_worktree_gets_no_workspace(self):
        r, _ = self.launch("orc-7-2", "--in", str(self.jobdir), env={"HERDR_ENV": "1"})
        self.assertIn(f"herdr: {self.jobdir} is in no linked worktree, so no workspace", r.stdout)
        self.assertEqual(self.herdr_calls(), [])

    def test_strict_mcp_config_is_off_by_default_and_passed_when_on(self):
        dry, _ = self.launch("orc-7", "-w", "--dry-run")
        self.assertNotIn("--strict-mcp-config", dry.stdout)
        with open(str(self.state / "LOCAL.md"), "a") as fh:
            fh.write("- strict MCP config: off\n")
        git(self.state, "commit", "-qam", "strict mcp off")
        dry, _ = self.launch("orc-7", "-w", "--dry-run")
        self.assertNotIn("--strict-mcp-config", dry.stdout)
        local = (self.state / "LOCAL.md").read_text().replace("- strict MCP config: off", "- strict MCP config: on")
        (self.state / "LOCAL.md").write_text(local)
        git(self.state, "commit", "-qam", "strict mcp on")
        dry, _ = self.launch("orc-7", "-w", "--dry-run")
        expected_settings = str(self.root / "agy-state" / "claude-hooks" / "orc-7.json")
        self.assertIn(f"--remote-control orc-7 --strict-mcp-config --settings {expected_settings} '/keepwarm 8h'", dry.stdout)
        dry_no_kw, _ = self.launch("orc-7-2", "--in", str(self.jobdir), "--no-keepwarm", "--dry-run")
        self.assertIn("--remote-control orc-7-2 --strict-mcp-config --settings ", dry_no_kw.stdout)
        self.process(500, tasks=SID_T)
        _, calls = self.launch("orc-7", "-w")
        started = [c for c in calls if c["args"][0] != "agents"]
        self.assertEqual(started[0]["args"], ["--bg", "-n", "orc-7", "-w", "orc-7", "--model",
                                              "claude-opus-5-5", "--effort", "medium", "--permission-mode", "auto",
                                              "--remote-control", "orc-7", "--strict-mcp-config",
                                              "--settings", expected_settings, "/keepwarm 8h"])


class TestLaunchVendorNames(LaunchCase):
    SID = "463f7702-27ff-4926-9fef-77f839bc1f36"

    def names_on(self, value="on"):
        with open(str(self.state / "LOCAL.md"), "a") as fh:
            fh.write(f"- vendor in names: {value}\n")

    def refused(self, *args):
        r, calls = self.launch(*args, ok=False)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(calls, [], "nothing runs before the name is checked")
        return r.stderr.strip()

    def test_on_an_unknown_vendor_is_refused_before_the_name(self):
        self.names_on()
        self.run_board("row", "orc-9-agy", "model=gemini-4-neon high")
        err = self.refused("orc-9-agy", "-w", "--dry-run")
        self.assertNotIn("suffix", err)
        self.assertNotIn("Traceback", err)

    def test_off_any_name_launches_as_before(self):
        self.run_board("row", "orc-9-agy", "model=Opus / medium")
        for value in (None, "off"):
            if value:
                self.names_on(value)
            for name in ("orc-7", "orc-9-agy"):
                r, _ = self.launch(name, "-w", "--dry-run")
                self.assertIn("dry run, nothing started", r.stdout)

    def test_on_a_name_without_the_suffix_is_refused_with_the_name_to_use(self):
        self.names_on()
        err = self.refused("orc-7", "-w", "--dry-run")
        self.assertEqual(err.count("\n"), 0, err)
        self.assertIn("orc-7 does not end in -cld, the claude suffix", err)
        self.assertIn("launch it as orc-7-cld,", err)

    def test_on_the_other_vendors_suffix_is_refused_and_swapped(self):
        self.names_on()
        self.run_board("row", "orc-9-agy-2", "model=Opus / medium", f"id={self.SID}")
        err = self.refused("orc-9-agy-2", "-w", "--dry-run")
        self.assertIn("launch it as orc-9-cld-2,", err)
        self.run_board("row", "orc-7", f"id={self.SID}")
        err = self.refused("orc-9-agy-2", "--in", str(self.wt), "--row", "orc-7", "--dry-run")
        self.assertIn("launch it as orc-9-cld-2,", err)

    def test_on_the_suffix_and_a_replacement_number_launch(self):
        self.names_on()
        self.run_board("row", "orc-9-cld", "model=Opus / medium")
        for name, extra in (("orc-9-cld", ["-w"]), ("orc-9-cld-2", ["--in", str(self.wt)]),
                            ("orc-9-cld-3", ["--in", str(self.wt), "--row", "orc-9-cld"])):
            r, _ = self.launch(name, *extra, "--dry-run")
            self.assertIn("row orc-9-cld;", r.stdout)

    def test_on_a_replacement_on_an_older_row_keeps_its_naming(self):
        self.names_on()
        err = self.refused("orc-7-2", "--in", str(self.wt), "--row", "orc-7", "--dry-run")
        self.assertIn("launch it as orc-7-cld-2, with its row named orc-7-cld or --row ROW.", err)
        for bad in ("-", "n/a", "pending", "20261208"):
            self.run_board("row", "orc-7", f"id={bad}")
            self.refused("orc-7-2", "--in", str(self.wt), "--row", "orc-7", "--dry-run")
        self.run_board("row", "orc-7", f"id={self.SID}")
        for name, row in (("orc-7-2", "orc-7"), ("orc-7-3", "`orc-7`"), ("orc-7", "orc-7")):
            r, _ = self.launch(name, "--in", str(self.wt), "--row", row, "--dry-run")
            self.assertIn(f"row {row}; brief", r.stdout)
        self.assertIn("launch it as orc-7-cld-2,", self.refused("orc-7-2", "--in", str(self.wt), "--dry-run"))
        self.run_board("row", "orc-9-cld", "model=Opus / medium", f"id={self.SID}")
        err = self.refused("orc-9-2", "--in", str(self.wt), "--row", "orc-9-cld", "--dry-run")
        self.assertIn("launch it as orc-9-cld-2, with its row named orc-9-cld or", err)
        err = self.refused("orc-other", "--in", str(self.wt), "--row", "orc-7", "--dry-run")
        self.assertIn("launch it as orc-other-cld, with its row named orc-other-cld", err)


# claude for wake: `--bg --resume` appends to the session's transcript what st["mode"] says: a
# turn, a prompt the cache-tax hook dropped (the lines such a hook writes), or nothing.
FAKE_WAKE = r'''import json, os, re, sys
state_file, args = sys.argv[1], sys.argv[2:]
st = json.load(open(state_file))
st["calls"].append({"cwd": os.getcwd(), "args": args, "config": os.environ.get("CLAUDE_CONFIG_DIR")})
json.dump(st, open(state_file, "w"))
if args[:1] == ["agents"]:
    print(json.dumps(st["agents"]))
elif args[:2] == ["--bg", "--resume"]:
    sid = args[2]
    d = os.path.join(os.environ["BOARD_PROJECTS"], re.sub(r"[^A-Za-z0-9]", "-", os.getcwd()))
    os.makedirs(d, exist_ok=True)
    reason = ("cache-tax: the prompt cache went cold 2d 22h ago. Sending this re-writes up to 120,000 "
              "tokens at $8/MTok = $0.96 (a warm turn would have cost $0.03). Send it again to pay it, "
              "and keepwarm will then hold the cache for 6h00m. Or /clear and start from a note.")
    u = os.urandom(4).hex() + "-"  # each wake its own entries
    new = {"turn": [{"type": "user", "uuid": u + "1", "message": {"content": args[3]}},
                    {"type": "assistant", "uuid": u + "2", "message": {}}],
           "drop": [{"type": "system", "subtype": "informational", "uuid": u + "1", "content":
                     "cache-tax: resuming cold. The first message re-writes 120,000 tokens, about $0.96."},
                    {"type": "system", "subtype": "informational", "uuid": u + "2", "level": "warning",
                     "content": "Prompt dropped by a hook: " + reason, "preventContinuation": True,
                     "promptSubmitEnding": {"ending": {"kind": "dropped_by_hook", "reason": reason},
                                            "promptKept": False}}],
           "none": []}[st["mode"]]
    with open(os.path.join(d, sid + ".jsonl"), "a") as fh:
        for e in new:
            fh.write(json.dumps(e) + "\n")
    print("woke session " + sid[:8] + " with its saved options")
'''

DROP_OLD = {"type": "system", "subtype": "informational", "uuid": "old2", "content": "Prompt dropped by a hook: old",
            "promptSubmitEnding": {"ending": {"kind": "dropped_by_hook", "reason": "an older drop"}}}


class TestWake(BoardCase):
    def setUp(self):
        super().setUp()
        self.checkout = self.root / "checkout"
        self.wt = self.checkout / ".claude" / "worktrees" / "orc-7"
        self.wt.mkdir(parents=True)
        local = (self.state / "LOCAL.md").read_text().replace("`/checkout`", f"`{self.checkout}`")
        local = local.replace("- Node: nodeA", "- Node: " + __import__("socket").gethostname().split(".")[0])
        (self.state / "LOCAL.md").write_text(local)
        (self.state / "ADDRESS").write_text("uds:/run/orc.sock\n")
        git(self.state, "add", "ADDRESS")
        git(self.state, "commit", "-qam", "local")
        self.run_board("row", "orc-7", f"id={ID7}", "worktree=`.claude/worktrees/orc-7`")
        # The session's transcript, from before: a turn, and a prompt dropped at an earlier wake.
        folder = self.root / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(self.wt))
        folder.mkdir(parents=True)
        (folder / f"{ID7}.jsonl").write_text(json.dumps({"type": "assistant", "uuid": "old1", "message": {}})
                                             + "\n" + json.dumps(DROP_OLD) + "\n")
        (self.root / "fake_wake.py").write_text(FAKE_WAKE)
        (self.root / "fake_herdr.py").write_text(FAKE_HERDR)
        (self.root / "socks").mkdir()
        self.st = self.root / "claude_state.json"
        self.hst = self.root / "herdr_state.json"
        self.env = NO_PROC(self.root)
        self.env.update(BOARD_CLAUDE=f"{sys.executable} {self.root / 'fake_wake.py'} {self.st}",
                        BOARD_HERDR=f"{sys.executable} {self.root / 'fake_herdr.py'} {self.hst}",
                        BOARD_POLL="0.01")

    def wake(self, *args, mode="drop", ok=True, agents=(), env=None, herdr=None):
        self.st.write_text(json.dumps({"mode": mode, "calls": [], "agents": list(agents)}))
        self.hst.write_text(json.dumps(dict({"calls": [], "worktrees": [], "linked": True}, **(herdr or {}))))
        r = self.run_board("wake", "orc-7", *args, "--wait", "2", env=dict(self.env, **(env or {})), ok=ok)
        return r, [c for c in json.loads(self.st.read_text())["calls"] if c["args"][0] != "agents"]

    def herdr_calls(self):
        return json.loads(self.hst.read_text())["calls"]

    def test_a_dropped_prompt_is_read_and_not_sent_again(self):
        r, calls = self.wake()
        msg = ("The orchestrator woke you (board.py wake). Read your inbox and handoff if you need to, then "
               "reply to uds:/run/orc.sock (the first line of the ADDRESS file your brief names) with one "
               "line: your state and your next step.")
        self.assertEqual([(c["cwd"], c["args"]) for c in calls], [(str(self.wt), ["--bg", "--resume", ID7, msg])])
        self.assertIn("The prompt was dropped by a hook: cache-tax: the prompt cache went cold 2d 22h ago.", r.stdout)
        self.assertNotIn("an older drop", r.stdout)  # only what came after the wake counts
        self.assertIn("Nothing was sent again: paying is the owner's call.", r.stdout)
        self.assertIn("message: " + msg, r.stdout)
        log = (self.state / "log" / "orc-7.md").read_text()
        self.assertIn(f"Woken by board.py wake at", log)
        self.assertIn("the prompt was dropped by a hook (cache-tax: the prompt cache went cold", log)
        self.assertEqual(git(self.state, "status", "--porcelain"), "")

    def test_a_turn_needs_nothing_more_and_a_message_file_is_the_prompt(self):
        (self.root / "wake.txt").write_text("Back on a new node; reply with one line.\n")
        r, calls = self.wake("--message-file", str(self.root / "wake.txt"), mode="turn")
        self.assertEqual(calls[0]["args"][-1], "Back on a new node; reply with one line.")
        self.assertIn("A turn ran: it took the message.", r.stdout)
        self.assertNotIn("message: ", r.stdout)
        r, _ = self.wake(mode="none")
        self.assertIn("No turn and no drop in its transcript yet: look (`claude attach 1a1a1a1a`)", r.stdout)

    def test_under_herdr_it_attaches_in_a_pane_that_runs_only_its_shell(self):
        shell = {"shell_pid": 10, "foreground_processes": [{"pid": 10, "name": "bash", "argv": ["/bin/bash"]}]}
        busy = {"shell_pid": 11, "foreground_processes": [{"pid": 11, "argv": ["/bin/bash"]},
                                                         {"pid": 12, "argv": ["python3", "board_view.py"]}]}
        herdr = {"worktrees": [{"path": str(self.wt), "open_workspace_id": "w4"}],
                 "panes": {"w4:p1": busy, "w4:p2": shell}}
        r, _ = self.wake(mode="turn", env={"HERDR_ENV": "1"}, herdr=herdr)
        self.assertIn(["pane", "run", "w4:p2", f"claude attach {ID7[:8]}"], self.herdr_calls())
        self.assertIn(f"herdr: attached {ID7[:8]} in pane w4:p2 of workspace w4 (it ran only its shell)", r.stdout)
        # A live row is not woken, only attached; a pane that attaches it already is left alone.
        os.makedirs(str(self.root / "proc" / "900" / "fd"))
        os.symlink(f"/tmp/claude-1/-x/{ID7}/tasks", str(self.root / "proc" / "900" / "fd" / "0"))
        (self.root / "socks" / "900.sock").write_text("")
        herdr["panes"]["w4:p2"] = {"shell_pid": 10, "foreground_processes": [
            {"pid": 13, "argv": ["/opt/u/bin/claude", "attach", ID7[:8]]}]}
        r, calls = self.wake(env={"HERDR_ENV": "1"}, herdr=herdr)
        self.assertEqual(calls, [])
        self.assertIn("orc-7: live (pid 900); not woken", r.stdout)
        self.assertIn(f"herdr: pane w4:p2 of workspace w4 already attaches {ID7[:8]}", r.stdout)
        self.assertNotIn("pane", [c[0] for c in self.herdr_calls() if c[1:2] == ["run"]])
        # No workspace open: it is opened and attached, as launch does.
        r, _ = self.wake(env={"HERDR_ENV": "1"})
        self.assertIn(["pane", "run", "w9:p1", f"claude attach {ID7[:8]}"], self.herdr_calls())

    def test_a_stale_entry_is_refused_and_a_dry_run_runs_nothing(self):
        import time
        old = int(time.mktime(time.strptime("2026-12-04 16:00", "%Y-%m-%d %H:%M")) * 1000)
        r, calls = self.wake(ok=False, agents=[{"id": ID7[:8], "sessionId": ID7, "state": "blocked",
                                                "startedAt": old}], env={"BOARD_NOW": "2026-12-07 10:00"})
        self.assertIn(f"stop the entry: `claude stop {ID7[:8]}`; then wake it again.", r.stderr)
        self.assertEqual(calls, [])
        r, calls = self.wake("--dry-run", env={"HERDR_ENV": "1"})
        self.assertEqual(calls, [])
        self.assertIn(f"orc-7: (cd {self.wt} && claude --bg --resume {ID7} 'The orchestrator woke you", r.stdout)
        self.assertIn("Dry run: nothing woken.", r.stdout)
        self.assertEqual(self.herdr_calls(), [])

    def test_resume_and_wake_say_in_advance_that_a_cold_prompt_will_be_dropped(self):
        transcript = next((self.root / "projects").glob(f"*/{ID7}.jsonl"))
        hook = {"type": "system", "subtype": "informational", "uuid": "h1", "content":
                "cache-tax: the prompt cache went cold 9m ago. Sending this re-writes up to 100,000 tokens "
                "at $20/MTok = $2.00 (a warm turn would have cost $0.10). Sending anyway, since this peer "
                "prompt cannot be sent again; keepwarm will hold the cache for 6h00m once it lands."}
        transcript.write_text(json.dumps(hook) + "\n" + turn(278000, "2026-12-04T21:46:00Z"))
        import calendar, datetime
        last = datetime.datetime.fromtimestamp(calendar.timegm((2026, 12, 4, 21, 46, 0)))
        env = {"BOARD_NOW": "2026-12-07 16:10"}
        line = (f"  the first prompt will be dropped: a cache-keeping hook is in its transcript and the cache "
                f"went cold at {last + datetime.timedelta(hours=1):%Y-%m-%d %H:%M}. Paying is the owner's "
                "call: sending it again re-writes about 278k tokens, about $5.56 at $20/MTok (the hook's "
                "last rate). A message by its socket is not dropped.")
        out = self.run_board("resume", env=dict(self.env, **env)).stdout
        self.assertIn(f"claude --bg --resume {ID7} \"<message>\")\n" + line, out)
        r, _ = self.wake(env=env)
        self.assertIn("orc-7:" + line, r.stdout)
        # Warm (its last turn under an hour ago), or no hook in the transcript: nothing is said.
        out = self.run_board("resume", env=dict(self.env, BOARD_NOW=f"{last:%Y-%m-%d %H:%M}")).stdout
        self.assertNotIn("will be dropped", out)
        transcript.write_text(turn(278000, "2026-12-04T21:46:00Z"))
        out = self.run_board("resume", env=dict(self.env, **env)).stdout
        self.assertNotIn("will be dropped", out)

    def test_a_bad_wait_or_message_file_wakes_nothing(self):
        self.st.write_text(json.dumps({"mode": "drop", "calls": [], "agents": []}))
        r = self.run_board("wake", "orc-7", "--wait", "1m", env=self.env, ok=False)
        self.assertIn("--wait takes seconds, not 1m.", r.stderr)
        r = self.run_board("wake", "orc-7", "--message-file", str(self.root / "none.txt"), env=self.env, ok=False)
        self.assertIn("No message file at", r.stderr)
        self.assertEqual([c for c in json.loads(self.st.read_text())["calls"] if c["args"][0] != "agents"], [])

    def test_a_failed_attach_still_prints_the_drop_and_the_message(self):
        herdr = {"worktrees": [{"path": str(self.wt), "open_workspace_id": "w4"}],
                 "panes": {"w4:p1": {"shell_pid": 10, "foreground_processes": [{"pid": 10, "argv": ["/bin/bash"]}]}}}
        self.hst.write_text(json.dumps(dict({"calls": [], "linked": True}, **herdr)))
        broken = self.root / "broken_herdr.py"
        broken.write_text(FAKE_HERDR.replace('elif args[:2] == ["pane", "run"]:\n    print("ok")',
                                             'elif args[:2] == ["pane", "run"]:\n    sys.exit("no such pane")'))
        r, _ = self.wake(env={"HERDR_ENV": "1", "BOARD_HERDR": f"{sys.executable} {broken} {self.hst}"}, herdr=herdr)
        self.assertIn("herdr: the attach in pane w4:p1 failed: no such pane.", r.stdout)
        self.assertIn("The prompt was dropped by a hook:", r.stdout)
        self.assertIn("message: The orchestrator woke you", r.stdout)
        # A pane list of another shape: one line, and the outcome still prints.
        odd = self.root / "odd_herdr.py"
        odd.write_text(FAKE_HERDR.replace('"process_info": dict(st["panes"][args[3]], pane_id=args[3])',
                                          '"process_info": "odd"'))
        r, _ = self.wake(env={"HERDR_ENV": "1", "BOARD_HERDR": f"{sys.executable} {odd} {self.hst}"}, herdr=herdr)
        self.assertIn("no pane runs only its shell", r.stdout)
        self.assertIn("message: The orchestrator woke you", r.stdout)

    def test_sweep_names_a_live_row_no_pane_attaches(self):
        os.makedirs(str(self.root / "proc" / "900" / "fd"))
        os.symlink(f"/tmp/claude-1/-x/{ID7}/tasks", str(self.root / "proc" / "900" / "fd" / "0"))
        self.hst.write_text(json.dumps({"calls": [], "linked": True,
                                        "worktrees": [{"path": str(self.wt), "open_workspace_id": "w4"}],
                                        "panes": {"w4:p1": {"shell_pid": 10, "foreground_processes": [
                                            {"pid": 10, "argv": ["/bin/bash"]}]}}}))
        env = dict(self.env, HERDR_ENV="1", BOARD_GH="false", BOARD_SQUEUE="true", BOARD_CLAUDE="true")
        out = self.run_board("sweep", env=env).stdout
        self.assertIn("Herdr: live rows no pane attaches: 1:\n  orc-7: no pane of workspace w4 attaches "
                      "it (w4:p1 runs only its shell); `board.py wake orc-7` attaches it in a pane that runs only its shell", out)
        out = self.run_board("sweep", env=dict(env, HERDR_ENV="")).stdout
        self.assertNotIn("Herdr:", out)
        # Herdr failing outright is one line; the Sessions line stays.
        out = self.run_board("sweep", env=dict(env, BOARD_HERDR="false")).stdout
        self.assertIn("Sessions: 1 live of 2 rows", out)
        self.assertIn("orc-7: no workspace is open on its worktree", out)


FAKE_RM = r'''import json, sys
listed_file, args = sys.argv[1], sys.argv[2:]
listed = json.load(open(listed_file))
if args[:1] == ["agents"]:
    print(json.dumps(listed))
elif args[:1] == ["rm"]:
    if any(a["id"] == args[1] and a.get("refuse") for a in listed):
        sys.exit("The worktree has uncommitted changes")
    json.dump([a for a in listed if a["id"] != args[1]], open(listed_file, "w"))
    print("removed " + args[1])
'''


class TestRetire(BoardCase):
    def setUp(self):
        super().setUp()
        origin, self.checkout = self.root / "origin.git", self.root / "checkout"
        subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
        subprocess.run(["git", "clone", "-q", str(origin), str(self.checkout)], check=True,
                       stderr=subprocess.PIPE)
        for k, v in (("user.email", "t@example.com"), ("user.name", "t")):
            git(self.checkout, "config", k, v)
        (self.checkout / ".gitignore").write_text("job/\n__pycache__/\n")
        (self.checkout / "a.py").write_text("x = 1\n")
        git(self.checkout, "add", ".")
        git(self.checkout, "commit", "-qm", "init")
        git(self.checkout, "push", "-q", "origin", "HEAD")
        self.wt = self.checkout / ".claude" / "worktrees" / "orc-7"
        git(self.checkout, "worktree", "add", "-q", "-b", "worktree-orc-7", str(self.wt))
        (self.wt / "HANDOFF_7.md").write_text("handoff\n")
        (self.wt / "drafts").mkdir()
        (self.wt / "drafts" / "body.md").write_text("draft\n")
        (self.wt / "job" / "__pycache__").mkdir(parents=True)
        (self.wt / "job" / "big.dat").write_text("data\n")
        (self.wt / "__pycache__").mkdir()
        (self.wt / "__pycache__" / "a.pyc").write_text("cache\n")
        for d in ("active", "archive"):
            (self.handoffs / d).mkdir(parents=True)
        (self.handoffs / "INDEX.md").write_text(INDEX)
        (self.handoffs / "active" / "2026-01-01_first_7.md").write_text("first\n")
        local = (self.state / "LOCAL.md").read_text().replace("`/checkout`", f"`{self.checkout}`")
        (self.state / "LOCAL.md").write_text(local)
        git(self.state, "commit", "-qam", "local")
        self.run_board("row", "orc-7", f"id={ID7}", "handoff=`active/2026-01-01_first_7.md` (placed 2026-01-01)",
                       "worktree=`.claude/worktrees/orc-7`; `worktree-orc-7`", "issues=#7, PR #70")
        (self.root / "fake_rm.py").write_text(FAKE_RM)
        self.entries = [{"id": ID7[:8], "sessionId": ID7, "name": "orc-7", "cwd": str(self.checkout), "state": "done"},
                        {"id": "c0ffee01", "sessionId": "c0ffee01-0000-4000-8000-000000000000", "name": "x",
                         "cwd": str(self.wt), "state": "stopped"},
                        {"id": "abcd1234", "sessionId": "abcd1234-0000-4000-8000-000000000000",
                         "name": "orc-7-2", "cwd": "/elsewhere", "state": "done"},
                        {"id": "ffff0000", "sessionId": "ffff0000-0000-4000-8000-000000000000",
                         "name": "orc-77", "cwd": "/elsewhere", "state": "working"}]
        self.listed.write_text(json.dumps(self.entries))
        self.dest = self.root / "work" / "retired_7"
        self.env = NO_PROC(self.root)
        self.env["BOARD_CLAUDE"] = f"{sys.executable} {self.root / 'fake_rm.py'} {self.listed}"

    def retire(self, *extra, ok=True):
        return self.run_board("retire", "orc-7", "--to", str(self.dest), *extra, env=self.env, ok=ok)

    def test_dry_run_prints_the_plan_and_changes_nothing(self):
        before = self.board()
        out = self.retire("--dry-run").stdout
        for p in ("HANDOFF_7.md", "drafts/", "job/"):
            self.assertIn(f"  move {self.wt}/{p} -> {self.dest}/{p}", out)
        self.assertIn("  leave __pycache__/: a cache, removed with the worktree", out)
        self.assertIn(f"  claude rm {ID7[:8]} ", out)
        self.assertIn("  claude rm c0ffee01 ", out)  # a copy started in the worktree
        self.assertIn("  claude rm abcd1234 ", out)  # a numbered replacement
        self.assertNotIn("ffff0000", out)  # another row's session
        self.assertIn("  archive handoff 2026-01-01_first_7.md", out)
        self.assertIn("Dry run: nothing changed.", out)
        self.assertEqual(self.board(), before)
        self.assertTrue((self.wt / "job" / "big.dat").exists())
        self.assertFalse(self.dest.exists())

    def test_retire_moves_removes_archives_and_closes_the_row(self):
        out = self.retire().stdout
        self.assertEqual((self.dest / "job" / "big.dat").read_text(), "data\n")
        self.assertTrue((self.dest / "job" / "__pycache__").is_dir())  # inside a moved folder
        self.assertTrue((self.dest / "drafts" / "body.md").exists())
        self.assertTrue((self.dest / "HANDOFF_7.md").exists())
        self.assertFalse(self.wt.exists())
        self.assertIn("worktree-orc-7", git(self.checkout, "branch"))  # the branch is kept
        self.assertEqual([a["id"] for a in json.loads(self.listed.read_text())], ["ffff0000"])
        self.assertTrue((self.handoffs / "archive" / "2026-01-01_first_7.md").exists())
        done = (self.state / "DONE.md").read_text()
        self.assertIn("| `orc-7` | #7, PR #70 |", done)
        self.assertNotIn("orc-7", self.board().split("## Watching")[0])
        self.assertIn("Retired at", (self.state / "log" / "orc-7.md").read_text())
        self.assertIn("Retired orc-7: 3 path(s)", out)
        self.assertEqual(git(self.state, "status", "--porcelain"), "")

    def test_refusals(self):
        before = self.board()
        (self.wt / "a.py").write_text("x = 2\n")
        r = self.retire(ok=False)
        self.assertIn("1 tracked file(s) changed", r.stderr)
        git(self.wt, "commit", "-qam", "local only")
        r = self.retire(ok=False)
        self.assertIn("1 commit(s) on no remote", r.stderr)
        self.assertNotIn("tracked file", r.stderr)
        r = self.retire("--owner-agreed", "--dry-run")  # a squash-merged branch, with the owner's word
        self.assertNotIn("on no remote", r.stdout + r.stderr)
        git(self.wt, "push", "-q", "origin", "HEAD")
        self.listed.write_text(json.dumps([dict(self.entries[0], state="working")]))
        r = self.retire(ok=False)
        self.assertIn(f"session(s) {ID7[:8]} (orc-7) still running", r.stderr)
        self.listed.write_text(json.dumps(self.entries))
        (self.dest / "drafts").mkdir(parents=True)
        r = self.retire(ok=False)
        self.assertIn("already in", r.stderr)
        self.assertIn("drafts/", r.stderr)
        self.assertEqual(self.board(), before)
        self.assertTrue((self.wt / "job" / "big.dat").exists())

    def test_a_folder_that_is_no_worktree_keeps_its_files(self):
        job = self.checkout / "work" / "job_9"
        job.mkdir(parents=True)
        (job / "result.tsv").write_text("x\n")
        self.run_board("row", "orc-9", "worktree=job folder `work/job_9/`")
        self.listed.write_text(json.dumps([{"id": "99990000", "sessionId": "9999", "name": "orc-9",
                                            "cwd": str(job), "state": "done"}]))
        out = self.run_board("retire", "orc-9", "--to", str(self.dest), env=self.env).stdout
        self.assertIn("is not a worktree of the checkout, so its files stay", out)
        self.assertTrue((job / "result.tsv").exists())
        self.assertFalse(self.dest.exists())
        self.assertIn("| `orc-9` |", (self.state / "DONE.md").read_text())

    def test_another_rows_numbered_name_is_left_alone(self):
        self.run_board("row", "orc-7-2", "state=idle")
        out = self.retire("--dry-run").stdout
        self.assertNotIn("abcd1234", out)  # orc-7-2 is a row of its own here

    def test_a_locked_worktree_stops_before_the_removal(self):
        git(self.checkout, "worktree", "lock", "--reason", "held", str(self.wt))
        self.assertIn("is locked (held) now", self.retire("--dry-run").stdout)
        r = self.retire(ok=False)
        self.assertIn("is locked", r.stderr)
        self.assertIn("worktree unlock", r.stderr)
        self.assertTrue(self.wt.exists())
        self.assertTrue((self.handoffs / "active" / "2026-01-01_first_7.md").exists())
        self.assertIn("| `orc-7` |", self.board())

    def test_a_refused_claude_rm_stops_before_the_worktree(self):
        self.listed.write_text(json.dumps([dict(self.entries[0], refuse=True)]))
        r = self.retire(ok=False)
        self.assertIn(f"`claude rm {ID7[:8]}` refused", r.stderr)
        self.assertTrue(self.wt.exists())
        self.assertTrue((self.dest / "job" / "big.dat").exists())
        self.assertIn("| `orc-7` |", self.board())


    def test_an_open_herdr_workspace_stops_it(self):
        listing = {"result": {"worktrees": [{"path": str(self.checkout), "open_workspace_id": "w1"},
                                            {"path": str(self.wt), "open_workspace_id": "w4"}]}}
        (self.root / "herdr.json").write_text(json.dumps(listing))
        herdr = f"{sys.executable} {self.root / 'fake_claude.py'} {self.root / 'herdr.json'}"
        before = self.board()
        r = self.run_board("retire", "orc-7", "--to", str(self.dest), ok=False,
                           env=dict(self.env, HERDR_ENV="1", BOARD_HERDR=herdr))
        self.assertIn(f"Herdr workspace w4 is open on {self.wt}: `herdr workspace close w4` first", r.stderr)
        self.assertTrue(self.wt.exists())
        self.assertEqual(self.board(), before)
        listing["result"]["worktrees"][1].pop("open_workspace_id")  # closed: retire goes on
        (self.root / "herdr.json").write_text(json.dumps(listing))
        self.run_board("retire", "orc-7", "--to", str(self.dest),
                       env=dict(self.env, HERDR_ENV="1", BOARD_HERDR=herdr))
        self.assertFalse(self.wt.exists())

    def sibling_case(self, row, note, entries, *extra, ok=True):
        job = self.checkout / "work" / row
        job.mkdir(parents=True, exist_ok=True)
        if f"| `{row}` |" not in self.board():
            self.run_board("row", row, f"worktree=job folder `work/{row}/`")
        if note:
            self.run_board("note", row, note)
        self.listed.write_text(json.dumps([
            {"id": i, "sessionId": i + "-0000-4000-8000-000000000000", "name": n, "cwd": "/elsewhere",
             "state": st} for i, n, st in entries]))
        r = self.run_board("retire", row, "--to", str(self.dest), "--dry-run", *extra, env=self.env, ok=ok)
        return r.stdout + r.stderr

    def test_a_numbered_row_takes_a_sibling_by_its_short_id_in_the_log(self):
        # Retiring the row merge-queue-2 must take the merge-queue-3 entry too; its log
        # names it with its short id.
        out = self.sibling_case("orc-merge-queue-2", "orc-merge-queue-3 (22220000) started by hand",
                                [("11110000", "orc-merge-queue-2", "done"),
                                 ("22220000", "orc-merge-queue-3", "done"),
                                 ("33330000", "orc-merge-queue-4", "done"),
                                 ("44440000", "orc-merge-queue-tail", "done")])
        self.assertIn("  claude rm 11110000 ", out)
        self.assertIn("  claude rm 22220000 ", out)
        self.assertNotIn("  claude rm 33330000 ", out)  # its short id is not in the log
        self.assertIn("  not taken: 33330000 (orc-merge-queue-4, done): named like this row's "
                      "sessions, but no line of the row's log records its start with its short id; "
                      "add --also 33330000", out)
        self.assertNotIn("44440000", out)

    def test_a_name_in_the_log_takes_nothing(self):
        # A log names another item's session by name: review-276 talks with review-279.
        out = self.sibling_case("orc-review-276", "in contact with orc-review-279 about it",
                                [("55550000", "orc-review-276-2", "done"),
                                 ("66660000", "orc-review-279", "done")])
        self.assertIn("  claude rm 55550000 ", out)
        self.assertNotIn("  claude rm 66660000 ", out)
        self.assertIn("  not taken: 66660000 (orc-review-279, done)", out)

    def test_an_id_on_a_contact_line_takes_nothing(self):
        # Logs write "name (short id)" for other items' sessions too.
        out = self.sibling_case("orc-review-276", "asked orc-review-279 (66660000) about it",
                                [("55550000", "orc-review-276-2", "done"),
                                 ("66660000", "orc-review-279", "working")])
        self.assertIn("  claude rm 55550000 ", out)
        self.assertNotIn("  claude rm 66660000 ", out)
        self.assertNotIn("still running", out)
        self.assertIn("  not taken: 66660000 (orc-review-279, working)", out)

    def test_an_issue_row_has_no_siblings(self):
        # Row orc-288 whose log names orc-287 (and its id);
        # the 287 entry has no row. It is never taken, and running it does not stop the retire.
        note = "reads orc-287's (22220000) decisions"
        for state in ("done", "working"):
            out = self.sibling_case("orc-288", note, [("11110000", "orc-288", "done"),
                                                            ("22220000", "orc-287", state)])
            self.assertIn("  claude rm 11110000 ", out)
            self.assertNotIn("22220000", out)
            self.assertNotIn("still running", out)

    def test_also_takes_an_entry_and_a_refusal_names_the_session(self):
        out = self.sibling_case("orc-review-276", "", [("55550000", "orc-review-276-2", "done"),
                                                              ("66660000", "orc-review-279", "done")],
                                "--also", "66660000")
        self.assertIn("  claude rm 66660000 ", out)
        self.assertNotIn("not taken", out)
        out = self.sibling_case("orc-review-276", "", [("55550000", "orc-review-276-2", "done")],
                                "--also", "deadbeef")
        self.assertIn("  --also deadbeef: no session entry has that short id; nothing taken for it", out)
        out = self.sibling_case("orc-review-276", "", [("55550000", "orc-review-276-2", "working")],
                                ok=False)
        self.assertIn("session(s) 55550000 (orc-review-276-2) still running: stop them first", out)

    def test_a_numbered_row_leaves_the_plain_rows_entries(self):
        self.run_board("row", "orc-7-2", "state=idle")  # orc-7 is a row too
        self.listed.write_text(json.dumps(self.entries + [
            {"id": "77770000", "sessionId": "x", "name": "orc-7-3", "cwd": "/elsewhere", "state": "done"}]))
        out = self.run_board("retire", "orc-7-2", "--to", str(self.dest), "--dry-run", env=self.env).stdout
        self.assertIn("  claude rm abcd1234 ", out)  # its own name
        self.assertNotIn("77770000", out)  # orc-7-3 is the plain row's replacement
        self.assertNotIn(ID7[:8], out)

    def test_a_nested_path_is_planned_once(self):
        # An untracked folder holding an ignored one: git lists the folder as untracked and the
        # inner one as ignored (as with lightning_logs/ and its version_1/).
        logs = self.wt / "lightning_logs"
        (logs / "version_1").mkdir(parents=True)
        (logs / ".gitignore").write_text("version_1/\n")
        (logs / "version_1" / "history.pkl").write_text("h\n")
        (logs / "notes.txt").write_text("n\n")
        out = self.retire("--dry-run").stdout
        self.assertEqual(out.count(f"  move {self.wt}/lightning_logs/"), 1, out)
        self.assertIn(f"  move {self.wt}/lightning_logs/ -> {self.dest}/lightning_logs/\n", out)
        self.retire()
        self.assertEqual((self.dest / "lightning_logs" / "version_1" / "history.pkl").read_text(), "h\n")
        self.assertFalse(self.wt.exists())

    def test_a_report_list_entry_inside_the_worktree_stops_it(self):
        site = self.root / "work" / "reports"
        site.mkdir(parents=True)
        (self.root / "link").symlink_to(self.checkout)  # an old path that links to the checkout
        reports = site / "reports.yaml"
        reports.write_text(
            "# file: relative to this folder, to the checkout, or absolute\n"
            "people:\n  someone: Someone\n\nreports:\n"
            f"  - file: {self.root / 'link'}/.claude/worktrees/orc-7/docs/r_280.html\n"
            "    issue: 280\n    why: \"through the link\"\n"
            "  - file: '.claude/worktrees/orc-7/docs/r_287.html'\n    prs: [293]\n"
            "    issue: 287\n"
            f"  - file: {self.wt}/notes/r_9.html  # a comment after the path\n    issue: 9\n"
            f"  - file: '{self.wt}/notes/r_8.html'  # a quoted path, then a comment\n    issue: 8\n"
            "  - file: reports/copies/r_61.html\n    issue: 61\n"
            "    source: .claude/worktrees/orc-7/docs/r_61.html\n"  # the render, kept on purpose
            f"  - file: {self.checkout}/.claude/worktrees/orc-77/r.html\n")
        with (self.state / "LOCAL.md").open("a") as fh:
            fh.write(f"- Report list (optional; retire checks it): `{reports}`\n")
        git(self.state, "commit", "-qam", "report list")
        before = self.board()
        for extra in (("--dry-run",), ()):
            r = self.retire(*extra, ok=False)
            self.assertIn(f"the report list {reports} names 4 file(s) inside", r.stderr)
            self.assertIn(f"{self.wt}/notes/r_8.html (issue 8)", r.stderr)
            self.assertIn(f"{self.wt}/notes/r_9.html (issue 9)", r.stderr)
            self.assertIn("link/.claude/worktrees/orc-7/docs/r_280.html (issue 280); "
                          ".claude/worktrees/orc-7/docs/r_287.html (issue 287); ",
                          r.stderr)
            self.assertNotIn("r_61.html", r.stderr)
            self.assertNotIn("orc-77", r.stderr)
        self.assertEqual(self.board(), before)
        self.assertTrue(self.wt.exists())
        reports.write_text("reports:\n  - file: reports/copies/r_61.html\n    issue: 61\n")
        self.retire("--dry-run")
        reports.unlink()
        r = self.retire("--dry-run", ok=False)
        self.assertIn(f"LOCAL.md names the report list {reports}, which is not a file", r.stderr)

    def test_retire_ignores_quoted_started_note_and_other_active_session_ids(self):
        # Free-form notes mentioning another sibling session and "started" (even directly after
        # `<name> (<id>)`) must NOT cause retire to rm that unrelated stopped session.
        self.run_board("row", "orc-review-276", "worktree=none", "state=stopped",
                       "id=11111111-1111-4111-8111-111111111111")
        self.run_board("note", "orc-review-276",
                       "Asked orc-review-279 (66660000) whether testing started on its branch")
        self.run_board("note", "orc-review-276",
                       "Confirmed orc-review-279 (66660000) started testing")
        self.run_board("note", "orc-review-276",
                       "orc-review-279 (66660000) started its test run")
        listed = [
            {"id": "11111111", "sessionId": "11111111-1111-4111-8111-111111111111",
             "name": "orc-review-276", "cwd": str(self.checkout), "state": "stopped"},
            {"id": "66660000", "sessionId": "66660000-2222-4222-8222-222222222222",
             "name": "orc-review-279", "cwd": str(self.checkout), "state": "stopped"},
        ]
        cl = self.root / "fake_ret_log.py"
        cl.write_text(FAKE_RM)
        st = self.root / "ret_log.json"
        st.write_text(json.dumps(listed))
        env = {**NO_PROC(self.root), "BOARD_CLAUDE": f"{sys.executable} {cl} {st}"}
        r = self.run_board("retire", "orc-review-276", "--to", str(self.root / "keep_276"), env=env)
        left_ids = [a["id"] for a in json.loads(st.read_text())]
        self.assertEqual(left_ids, ["66660000"], r.stdout + r.stderr)

        # Even when another Active row owns a live session (`other_sids` excludes it from claude rm),
        # retire MUST refuse to remove a worktree while that live session is listed inside it.
        other_sid = "77770000-3333-4333-8333-333333333333"
        self.run_board("row", "orc-other", f"id={other_sid}", "state=running")
        self.listed.write_text(json.dumps([
            {"id": "77770000", "sessionId": other_sid, "name": "orc-other",
             "cwd": str(self.wt), "state": "working"},
        ]))
        r_live = self.retire(ok=False)
        self.assertIn("still running in", r_live.stderr)
        self.assertTrue(self.wt.exists())


class TestDecisions(BoardCase):
    def ask(self, when, question="Q?"):
        return self.run_board("ask", "orc-7", question, env={"BOARD_NOW": when}).stdout.strip()

    def test_numbers_continue_while_any_is_open(self):
        # Nothing open: D1, whatever the fixture's line says.
        self.assertEqual(self.ask("2026-11-18 09:00"), "D1")
        self.assertEqual(self.ask("2026-11-18 10:00"), "D2")
        self.assertIn("Next decision number: D3\n", self.board())
        self.run_board("answer", "D1")
        # A new day does not restart while D2 is open; a gap below the highest is not reused.
        self.assertEqual(self.ask("2026-11-19 08:00"), "D3")
        self.run_board("answer", "D3")
        self.assertEqual(self.ask("2026-11-19 08:01"), "D3")
        self.run_board("answer", "D2", "D3")
        self.assertEqual(self.ask("2026-11-19 09:00"), "D1")

    def open_rows(self):
        return [l for l in self.board().split("## Active")[0].splitlines() if l.startswith("| D")]

    def test_renumber_in_the_order_asked(self):
        text = self.board().replace(
            "|---|---|---|---|\n\n## Active",
            "|---|---|---|---|\n| D27 | `orc-7` | first; see D31 | 2026-11-25 12:03 |\n"
            "| D31 | `orc-notes` | second (after D27; D64 of 11-18 stays) | 2026-11-25 12:38 |\n"
            "| D28 | `orc-7` | asked between | 2026-11-25 12:24 |\n\n## Active").replace(
            "| read the review |", "| relay D31 |")
        (self.state / "BOARD.md").write_text(text)
        git(self.state, "commit", "-qam", "open")
        r = self.run_board("renumber", env={"BOARD_NOW": "2026-11-25 13:00"})
        self.assertEqual(r.stdout.splitlines()[:3], ["D27 -> D1", "D31 -> D3", "D28 -> D2"])
        self.assertIn("check: Active row orc-7 cites D31: relay D31", r.stdout)
        self.assertEqual(self.open_rows(), [
            "| D1 | `orc-7` | first; see D3 | 2026-11-25 12:03 |",
            "| D2 | `orc-7` | asked between | 2026-11-25 12:24 |",
            "| D3 | `orc-notes` | second (after D1; D64 of 11-18 stays) | 2026-11-25 12:38 |"])
        self.assertIn("relay D31", self.board())  # other cells are named, not rewritten
        self.assertIn("Next decision number: D4\n", self.board())
        log = (self.state / "log" / "orc-notes.md").read_text()
        self.assertIn('- 2026-11-25 13:00 Decision D31 is now D3 (board.py renumber): "second', log)
        self.assertEqual(git(self.state, "status", "--porcelain"), "")
        self.assertEqual(self.ask("2026-11-25 13:01"), "D4")
        # In an order the owner gives; a list that misses an open number is refused.
        r = self.run_board("renumber", "D4", "D1", ok=False)
        self.assertIn("every open decision once: D1 D2 D3 D4", r.stderr)
        self.run_board("renumber", "D4", "D1", "D2", "D3")
        self.assertEqual([l.split(" | ")[2] for l in self.open_rows()],
                         ["Q?", "first; see D4", "asked between", "second (after D2; D64 of 11-18 stays)"])
        n = git(self.state, "rev-list", "--count", "HEAD")
        self.assertIn("nothing renumbered", self.run_board("renumber", "D1", "D2", "D3", "D4").stdout)
        self.assertEqual(git(self.state, "rev-list", "--count", "HEAD"), n)

    def test_answer_said_logs_words_without_the_number(self):
        self.ask("2026-11-18 09:00", "Merge PR #70?")
        self.run_board("answer", "D1", "--said", "yes, merge it", env={"BOARD_NOW": "2026-11-18 09:30"})
        log = (self.state / "log" / "orc-7.md").read_text()
        self.assertIn('- 2026-11-18 09:30 Owner answered "Merge PR #70?" (asked 2026-11-18 09:00): '
                      '"yes, merge it"', log)
        self.assertNotIn("D1", log)
        self.assertNotIn("| D1 |", self.board())
        self.assertEqual(git(self.state, "status", "--porcelain"), "")


class TestAskChecksStates(BoardCase):
    def setUp(self):
        super().setUp()
        checkout = self.root / "checkout"
        checkout.mkdir()
        local = (self.state / "LOCAL.md").read_text().replace("`/checkout`", f"`{checkout}`")
        (self.state / "LOCAL.md").write_text(local)
        git(self.state, "commit", "-qam", "local")

    def ask(self, question, *extra, ok=True):
        return self.run_board("ask", "orc-7", question, *extra, ok=ok)

    def github(self, **items):
        self.prs.write_text(json.dumps(items))

    def test_open_or_unknown_numbers_go_through(self):
        self.github(**{"item 70": {"__typename": "PullRequest", "state": "OPEN"}})
        r = self.ask("Merge #70? Fixes #7.")
        self.assertEqual(r.stdout.strip(), "D1")
        self.assertEqual(r.stderr.strip().splitlines()[-1], "Board: D1 asked (orc-7)")

    def test_closed_or_merged_is_refused_unless_forced(self):
        self.github(**{"item 70": {"__typename": "PullRequest", "state": "MERGED"},
                       "item 7": {"__typename": "Issue", "state": "CLOSED"}})
        before = self.board()
        r = self.ask("Merge #70 for #7?", ok=False)
        self.assertIn("Not asked: the question names PR #70 merged, issue #7 closed", r.stderr)
        self.assertEqual((r.stdout, self.board()), ("", before))
        r = self.ask("Reopen #7?", "--force")
        self.assertEqual(r.stdout.strip(), "D1")
        self.assertIn("asked anyway (--force): issue #7 closed", r.stderr)

    def test_apply_checks_too(self):
        self.github(**{"item 70": {"__typename": "PullRequest", "state": "CLOSED"}})
        changes = self.root / "changes.json"
        changes.write_text(json.dumps([{"op": "note", "worker": "orc-7", "text": "x"},
                                       {"op": "ask", "session": "orc-7", "question": "Merge #70?"}]))
        before = self.board()
        r = self.run_board("apply", str(changes), ok=False)
        self.assertIn("PR #70 closed", r.stderr)
        self.assertEqual(self.board(), before)
        changes.write_text(json.dumps([{"op": "ask", "session": "orc-7", "question": "Merge #70?",
                                        "force": "yes"}]))
        self.assertEqual(self.run_board("apply", str(changes)).stdout.strip(), "D1")

    def test_gh_failing_or_slow_warns_and_asks(self):
        import time
        self.github(FAIL=1)
        r = self.ask("Merge #70?")
        self.assertEqual(r.stdout.strip(), "D1")
        self.assertIn("warning: gh failed", r.stderr)
        self.github(SLOW=5)
        start = time.time()
        r = self.ask("Merge #70?")
        self.assertLess(time.time() - start, 4.5)
        self.assertEqual(r.stdout.strip(), "D2")
        self.assertIn("warning: gh took over 2s; states of #70 not checked", r.stderr)


class TestWorktreeCellBackticks(BoardCase):
    def refused(self, *args):
        before, n = self.board(), git(self.state, "rev-list", "--count", "HEAD")
        r = self.run_board(*args, ok=False)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(self.board(), before)
        self.assertEqual(git(self.state, "rev-list", "--count", "HEAD"), n)
        return r.stderr

    def test_row_refuses_a_worktree_path_board_py_would_not_read(self):
        for cell, path in ((".claude/worktrees/orc-review-88; files in notes/x/",
                            ".claude/worktrees/orc-review-88"),
                           (".claude/worktrees/orc-9; `feat/9-branch`", ".claude/worktrees/orc-9"),
                           ("/abs/elsewhere, branch b", "/abs/elsewhere"),
                           ("`feat/7-x`; .claude/worktrees/x", ".claude/worktrees/x"),
                           ("branch `feat/7-x`; `.claude/worktrees/x`", ".claude/worktrees/x"),
                           ("`.claude/worktrees/x; branch b`", ".claude/worktrees/x"),
                           ("`.claude/worktrees/x `", ".claude/worktrees/x"),
                           ("`.claude/worktrees/x; files", ".claude/worktrees/x"),
                           (".claude/worktrees/x`; files", ".claude/worktrees/x"),
                           ("wt=.claude/worktrees/x", ".claude/worktrees/x"),
                           (".claude/worktrees/x;branch b", ".claude/worktrees/x"),
                           (".claude/worktrees/b; `.claude/worktrees/a`", ".claude/worktrees/b")):
            err = self.refused("row", "orc-7", f"worktree={cell}")
            self.assertIn(f"the path {path} is not the first backticked path in the cell", err)
            self.assertIn(f"start the cell with `{path}`", err)
        err = self.refused("row", "orc-7", "worktree=`feat/7-x`; .claude/worktrees/x")
        self.assertIn("board.py would read feat/7-x as the worker's folder", err)
        for read in (".claude/worktrees/x'", ".claude/worktrees/x;", ".claude/worktrees/x;branch",
                     ".claude/worktrees/x,branch", "/abs/wt;branch", "wt=/abs/.claude/worktrees/x",
                     "'/abs/.claude/worktrees/x'"):
            err = self.refused("row", "orc-7", f"worktree=`{read}` branch b")
            self.assertIn(f"the path `{read}` holds punctuation", err)

    def test_row_writes_backticked_and_pathless_cells(self):
        for cell in ("`.claude/worktrees/orc-7`; files in notes/x/, branch feat/7-x",
                     "`.claude/worktrees/a`; earlier in .claude/worktrees/b", "—", "n/a", "none",
                     "job folder notes/7/", "`feat/7-x` only", "checkout; run /simplify next",
                     "`/abs/wt/`; branch b", "`.claude/worktrees/` (none yet)"):
            self.run_board("row", "orc-7", f"worktree={cell}")
            self.assertIn(f"| {cell} |", self.board())

    def test_a_row_change_without_the_worktree_cell_is_not_checked(self):
        board = self.board().replace("`.claude/worktrees/orc-7`; `worktree-orc-7`",
                                     ".claude/worktrees/orc-7; `worktree-orc-7`")
        (self.state / "BOARD.md").write_text(board)
        git(self.state, "commit", "-qam", "an old cell")
        self.run_board("row", "orc-7", "state=running")
        self.assertIn("| running |", self.board())

    def test_apply_refuses_every_such_cell_and_writes_nothing(self):
        changes = self.root / "changes.json"
        changes.write_text(json.dumps([
            {"op": "note", "worker": "orc-7", "text": "first"},
            {"op": "row", "session": "orc-7", "worktree": ".claude/worktrees/orc-7; branch b"},
            {"op": "row", "session": "orc-notes", "worktree": "/abs/notes"},
        ]))
        err = self.refused("apply", str(changes))
        self.assertIn("change 2, orc-7 worktree: the path .claude/worktrees/orc-7 is not", err)
        self.assertIn("change 3, orc-notes worktree: the path /abs/notes is not", err)
        self.assertFalse((self.state / "log" / "orc-7.md").exists())

    def test_apply_lists_long_cells_and_paths_at_once(self):
        changes = self.root / "changes.json"
        changes.write_text(json.dumps([
            {"op": "row", "session": "orc-7", "worktree": ".claude/worktrees/orc-7; branch b"},
            {"op": "row", "session": "orc-notes", "next": "x" * 130},
        ]))
        err = self.refused("apply", str(changes))
        self.assertIn("1 cell(s) too long", err)
        self.assertIn("change 1, orc-7 worktree: the path .claude/worktrees/orc-7 is not", err)


class TestShortCellsAndLog(BoardCase):
    NOW = {"BOARD_NOW": "2026-11-18 21:00"}

    def commits(self):
        return int(git(self.state, "rev-list", "--count", "HEAD"))

    def test_note_appends_a_stamped_line(self):
        self.run_board("note", "orc-7", "Pushed abc1234 at {now}.", env=self.NOW)
        log = (self.state / "log" / "orc-7.md").read_text()
        self.assertTrue(log.endswith("- 2026-11-18 21:00 Pushed abc1234 at 2026-11-18 21:00.\n"), log)
        self.assertEqual(git(self.state, "status", "--porcelain"), "")

    def test_long_cell_is_refused(self):
        before = self.board()
        r = self.run_board("row", "orc-7", "state=" + "x" * 121, "waits=ok",
                           "next=" + "y" * 130, ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("2 cell(s) too long", r.stderr)
        self.assertIn("at most 120", r.stderr)
        self.assertIn("orc-7 state: 121 characters", r.stderr)
        self.assertIn("orc-7 next: 130 characters", r.stderr)
        self.assertNotIn("waits", r.stderr)
        self.assertEqual(self.board(), before)

    def test_apply_lists_every_long_cell_of_every_change(self):
        changes = self.root / "changes.json"
        changes.write_text(json.dumps([
            {"op": "row", "session": "orc-7", "state": "x" * 125, "waits": "fine"},
            {"op": "note", "worker": "orc-7", "text": "z" * 500},
            {"op": "row", "session": "orc-notes", "next": "two\nlines"},
        ]))
        before, n = self.board(), self.commits()
        r = self.run_board("apply", str(changes), ok=False)
        self.assertIn("2 cell(s) too long", r.stderr)
        self.assertIn("change 1, orc-7 state: 125 characters", r.stderr)
        self.assertIn("change 3, orc-notes next: 9 characters on several lines", r.stderr)
        self.assertEqual((self.board(), self.commits()), (before, n))

    def test_limit_is_counted_before_now_is_filled(self):
        # 120 characters as written; 131 once {now} becomes "2026-11-18 21:00".
        state = "waiting-review since {now}; " + "x" * 92
        self.assertEqual(len(state), 120)
        self.run_board("row", "orc-7", "state=" + state, env=self.NOW)
        self.assertIn("| waiting-review since 2026-11-18 21:00; " + "x" * 92 + " |", self.board())
        r = self.run_board("row", "orc-7", "state=" + state + "x", env=self.NOW, ok=False)
        self.assertIn("orc-7 state: 121 characters", r.stderr)
        changes = self.root / "changes.json"
        changes.write_text(json.dumps([{"op": "row", "session": "orc-7", "next": state}]))
        self.run_board("apply", str(changes), env=self.NOW)

    def test_apply_runs_every_change_in_one_commit(self):
        changes = self.root / "changes.json"
        changes.write_text(json.dumps([
            {"op": "row", "session": "orc-7", "state": "waiting-review since {now}",
             "prs": "#70 open head abc1234"},
            {"op": "note", "worker": "orc-7", "text": "Asked for review; \"quotes\" and $HOME stay as written."},
            {"op": "ask", "session": "orc-7", "question": "Merge #70?"},
            {"op": "watch", "item": "#70 review", "condition": "a review", "action": "tell the worker"},
            {"op": "done", "session": "orc-notes", "issues": "none", "outcome": "notes written"},
        ]))
        n = self.commits()
        out = self.run_board("apply", str(changes), env=self.NOW).stdout
        self.assertEqual(out.strip(), "D1")
        self.assertEqual(self.commits(), n + 1)
        board = self.board()
        self.assertIn("waiting-review since 2026-11-18 21:00", board)
        self.assertIn("| #70 open head abc1234 |", board)
        self.assertIn("| #70 review | a review | tell the worker | 2026-11-18 |", board)
        self.assertIn("| `orc-notes` | none | 2026-11-18 | notes written |",
                      (self.state / "DONE.md").read_text())
        self.assertNotIn("orc-notes", board)
        self.assertIn('"quotes" and $HOME stay as written.',
                      (self.state / "log" / "orc-7.md").read_text())
        self.assertEqual(git(self.state, "status", "--porcelain"), "")

    def test_apply_writes_nothing_when_one_change_fails(self):
        changes = self.root / "changes.json"
        changes.write_text(json.dumps([
            {"op": "note", "worker": "orc-7", "text": "first"},
            {"op": "answer", "decisions": ["D9"]},
        ]))
        before, n = self.board(), self.commits()
        r = self.run_board("apply", str(changes), ok=False)
        self.assertIn("No open decision D9", r.stderr)
        self.assertEqual((self.board(), self.commits()), (before, n))
        self.assertFalse((self.state / "log").exists())

    def test_apply_rejects_unknown_fields(self):
        changes = self.root / "changes.json"
        changes.write_text(json.dumps([{"op": "row", "session": "orc-7", "colour": "red"}]))
        r = self.run_board("apply", str(changes), ok=False)
        self.assertIn("Change 1 (row): unknown colour", r.stderr)


LONG = "a long story " * 12


class TestShow(BoardCase):
    def test_show_start_cuts_active_keeps_decisions_full_and_lists_watching_items_only(self):
        long_q = "Approve the release plan for PR #70 after checking every single integration test and report? " + "x" * 90
        self.run_board("ask", "orc-7", long_q)
        long_name = "orc-very-long-session-name-beyond-36-chars-here"
        long_state = "stopped (node verylonghostname01)"
        long_waits = "waiting on a very long review explanation past forty characters"
        long_next = "do a very long sequence of follow-up checks well past fifty characters"
        self.run_board("row", long_name, f"state={long_state}", f"waits={long_waits}", f"next={long_next}",
                       "handoff=active/2026-12-11_long.md", "prs=#99 open head abcdef1")
        self.run_board("watch", "PR #70 merge", "once reviewer approves", "retire orc-7")
        out = self.run_board("show", "--start").stdout
        self.assertIn("Waiting on owner (1):", out)
        self.assertIn(long_q, out)
        self.assertIn("Active (3):", out)
        self.assertIn(f"  {long_name[:33]}...  [{long_state[:25]}...]  "
                      f"waits on: {long_waits[:37]}...  next: {long_next[:47]}...", out)
        self.assertNotIn("active/2026-12-11_long.md", out)
        self.assertNotIn("abcdef1", out)
        self.assertIn("Watching (1):\n  PR #70 merge\n", out)
        self.assertNotIn("once reviewer approves", out)
        self.assertNotIn("retire orc-7", out)
        plain = self.run_board("show").stdout
        self.assertIn("watching: PR #70 merge  when: once reviewer approves  then: retire orc-7", plain)
        self.assertIn(long_next, plain)

    def test_show_start_on_empty_sections(self):
        (self.state / "BOARD.md").write_text((KIT / "BOARD.template.md").read_text())
        git(self.state, "commit", "-qam", "empty board")
        out = self.run_board("show", "--start").stdout
        self.assertEqual(out, "Waiting on owner: none.\nActive: none.\nWatching: none.\n")

    def test_show_start_drops_leading_date_from_state_and_keeps_description(self):
        cases = (
            ("orc-a", "running (2026-12-11 17:32): building start-context and tests",
             "[running: building start-c...]", True),
            ("orc-b", "stopped (2026-12-11 17:32): handoff placed",
             "[stopped: handoff placed]", True),
            ("orc-c", "stopped (2026-12-08 10:00)",
             "[stopped]", True),
            ("orc-c2", "stopped (2026-12-11 17:32):",
             "[stopped]", True),
            ("orc-d", "blocked since 2026-12-09 10:00; past 400k",
             "[blocked: past 400k]", True),
            ("orc-d2", "stopped at 2026-12-09 10:00: idle",
             "[stopped: idle]", True),
            ("orc-e", "stopped (node a; 2026-12-07 10:00)",
             "[stopped (node a)]", True),
            ("orc-e2", "stopped (node a; 2026-12-07 10:00): handoff",
             "[stopped (node a): handoff]", True),
            ("orc-f", "waiting-review (2026-12-11 17:32): -1 failing",
             "[waiting-review: -1 failing]", True),
            ("orc-f2", "running (2026-12-11 17:32) - waiting",
             "[running: waiting]", True),
            ("orc-g", "running (2026-12-11 17:32, agy): tests (2 of 3)",
             "[running: agy; tests (2 of 3)]", True),
            ("orc-h", "running 2026-12-11_note.md",
             "[running 2026-12-11_note.md]", False),
            ("orc-h2", "running (2026-12-11_note.md)",
             "[running (2026-12-11_note.md)]", False),
            ("orc-i", "running: rerun (2026-12-01 - 2026-12-05)",
             "[running: rerun (2026-12-0...]", False),
            ("orc-j", "waiting: due (due: 2026-12-15)",
             "[waiting: due (due: 2026-1...]", False),
            ("orc-k", "stopped (: 2026-12-07 10:00)",
             "[stopped (: 2026-12-07 10:00)]", False),
            ("orc-l", "running (2026-12-11 17:32:05Z): done",
             "[running (2026-12-11 17:32...]", False),
            ("orc-m", "running 2026-12-11 17:32Z: building",
             "[running 2026-12-11 17:32Z...]", False),
            ("orc-n", "running (2026-12-11 17:32-18:00): run",
             "[running (2026-12-11 17:32...]", False),
        )
        for name, state, _, _ in cases:
            self.run_board("row", name, f"state={state}")
        out = self.run_board("show", "--start").stdout
        for name, _, want, stripped in cases:
            line = next(l for l in out.splitlines() if l.startswith(f"  {name}  "))
            self.assertIn(want, line, line)
            if stripped:
                self.assertNotIn("2026-12-", line, line)
        self.assertIn("State: running (2026-12-11 17:32): building start-context and tests",
                      self.run_board("show", "orc-a").stdout)
        self.assertIn("[running (2026-12-11 17:32): building start-context and tests]",
                      self.run_board("show").stdout)

    def test_show_row_prints_all_columns_untruncated_and_its_open_decisions(self):
        self.run_board("row", "orc-7", f"id={ID7}", "kind=issue-bound, result: files",
                       "prs=#70 open head abc1234", "next=full untruncated next action text beyond fifty characters here")
        self.run_board("ask", "orc-7", "Merge #70 now?")
        self.run_board("ask", "orc-7-2", "Push replacement commit?")
        self.run_board("ask", "orc-notes", "Keep notes open?")
        out = self.run_board("show", "orc-7").stdout
        for expected in (
            "Session: `orc-7`",
            "Kind: issue-bound, result: files",
            "Model / effort: Opus / medium",
            "Worktree / branch: `.claude/worktrees/orc-7`; `worktree-orc-7`",
            "Issues / PRs: #7, PR #70 (open, head abc1234)",
            "Handoff: none yet",
            "State: waiting-review",
            "Waits on: review of #70",
            "Next action: full untruncated next action text beyond fifty characters here",
            f"Session id: {ID7}",
            "PRs owned: #70 open head abc1234",
            "Waiting on owner:\n  D1  `orc-7`  Merge #70 now?",
            "D2  `orc-7-2`  Push replacement commit?",
        ):
            self.assertIn(expected, out)
        self.assertNotIn("Keep notes open?", out)
        self.assertEqual(self.run_board("show", "`orc-7`").stdout, out)
        self.assertEqual(self.run_board("show", "orc-7-2").stdout, out)
        r = self.run_board("show", "orc-missing", ok=False)
        self.assertIn("No Active row for orc-missing.", r.stderr)
        self.assertIn("No Active row for orc-7 extra.", self.run_board("show", "orc-7 extra", ok=False).stderr)
        self.assertIn("show [--start | SESSION]", self.run_board("show", "--unknown", ok=False).stderr)
        self.assertIn("show [--start | SESSION]", self.run_board("show", "--start", "orc-7", ok=False).stderr)


class TestStartReading(BoardCase):
    def test_check_counts_the_start_reading_and_warns_but_still_clears(self):
        out = self.run_board("check").stdout
        self.assertIn("Ready to clear", out)
        self.assertRegex(out, r"Start reading: [\d,]+ words \(LOCAL\.md \d+, show --start \d+, "
                              r"CHARTER\.md [\d,]+\)\.")
        self.assertNotIn("COMMANDS.md", out)
        self.assertNotIn("BOARD.md", out)
        self.assertNotIn("Warning", out)
        (self.state / "BRIEF_RULES.md").write_text("# Brief rules\n\n- " + "rule " * 6000 + "\n")
        git(self.state, "add", "BRIEF_RULES.md")
        git(self.state, "commit", "-qm", "brief rules")
        self.assertNotIn("Warning", self.run_board("check").stdout)
        local = (self.state / "LOCAL.md").read_text()
        (self.state / "LOCAL.md").write_text(local + "\n- Briefs also carry: leftover rule.\n")
        git(self.state, "commit", "-qam", "leftover")
        r = self.run_board("check")
        self.assertIn("Ready to clear", r.stdout)
        self.assertIn("Warning: BRIEF_RULES.md exists, so 1 'Briefs also carry' note(s) in LOCAL.md "
                      "are ignored: move them to BRIEF_RULES.md.", r.stdout)
        (self.state / "LOCAL.md").write_text(local + "\n- A note: " + "word " * 5100 + "\n")
        git(self.state, "commit", "-qam", "long note")
        r = self.run_board("check")
        self.assertIn("Ready to clear", r.stdout)
        self.assertIn("Warning: LOCAL.md is 5,", r.stdout)
        self.assertIn("past its 5,000: move brief rules to BRIEF_RULES.md", r.stdout)
        (self.state / "stray.txt").write_text("x")
        r = self.run_board("check", ok=False)
        self.assertIn("Not ready to clear", r.stderr)
        self.assertIn("Warning: LOCAL.md is 5,", r.stdout)
        (self.state / "stray.txt").unlink()
        (self.state / "LOCAL.md").write_text(local)
        git(self.state, "commit", "-qam", "short local")
        self.run_board("ask", "orc-7", "decision " * 1550)
        r = self.run_board("check")
        self.assertIn("Warning: show --start is 1,", r.stdout)
        self.assertIn("past its 1,500: move finished rows off BOARD.md", r.stdout)
        (self.state / "LOCAL.md").write_text(local + "\n- Note: " + "word " * 4700 + "\n")
        git(self.state, "commit", "-qam", "combined total")
        r = self.run_board("check")
        self.assertIn("Warning: the start reading holds ", r.stdout)
        self.assertIn("past 9,500.", r.stdout)
        (self.state / "BOARD.md").write_text("# Broken board\n\nNo tables here.\n")
        git(self.state, "commit", "-qam", "broken board")
        r = self.run_board("check")
        self.assertIn("Ready to clear", r.stdout)
        self.assertNotIn("show --start", r.stdout)
        self.assertNotIn("Traceback", r.stderr)
        self.assertNotIn("CHARTER.md is", r.stdout)


class TestHere(BoardCase):
    def test_writes_and_commits_the_address(self):
        out = self.run_board("here", env={"CLAUDE_CODE_MESSAGING_SOCKET": "/tmp/s/42.sock"}).stdout
        self.assertEqual(out.strip(), "uds:/tmp/s/42.sock")
        self.assertTrue((self.state / "ADDRESS").read_text().startswith("uds:/tmp/s/42.sock\n"))
        self.assertEqual(git(self.state, "status", "--porcelain"), "")


class TestDone(BoardCase):
    def setUp(self):
        super().setUp()
        self.checkout = self.root / "checkout"
        self.wt = self.checkout / ".claude" / "worktrees" / "orc-7"
        self.wt.mkdir(parents=True)
        (self.wt / ".git").write_text("gitdir: elsewhere\n")
        local = (self.state / "LOCAL.md").read_text().replace("`/checkout`", f"`{self.checkout}`")
        (self.state / "LOCAL.md").write_text(local)
        git(self.state, "commit", "-qam", "local")
        self.run_board("row", "orc-7", f"id={ID7}")
        self.listed.write_text(json.dumps([{"sessionId": ID7, "state": "done"}]))

    def test_refuses_while_worktree_or_session_is_left(self):
        r = self.run_board("done", "orc-7", "#7", "merged", ok=False)
        self.assertIn(f"its worktree {self.wt} still exists", r.stderr)
        self.assertIn("its session 1a1a1a1a is still listed", r.stderr)
        self.assertIn("| `orc-7` |", self.board().split("## Watching")[0])

    def test_done_once_removed_or_forced(self):
        (self.wt / ".git").unlink()  # untracked files alone still keep the worktree folder
        r = self.run_board("done", "orc-7", "#7", "merged", ok=False)
        self.assertIn("still exists", r.stderr)
        self.wt.rmdir()
        self.listed.write_text("[]")
        self.run_board("done", "orc-7", "#7", "merged")
        self.assertIn("| `orc-7` | #7 |", (self.state / "DONE.md").read_text())
        self.assertNotIn("orc-7", self.board())
        self.listed.write_text("not json")
        r = self.run_board("done", "orc-notes", "none", "x", ok=False)
        self.assertNotIn("could not be checked", r.stderr)  # no session id: nothing to check
        self.run_board("row", "orc-notes", f"id={IDN}")
        r = self.run_board("done", "orc-notes", "none", "x", ok=False)
        self.assertIn("could not be checked", r.stderr)
        self.run_board("done", "orc-notes", "none", "x", "--force")


class TestDoneFile(BoardCase):
    """DONE.md, newest first, on a board from the new template and on an old one."""

    def done_rows(self):
        return [l for l in (self.state / "DONE.md").read_text().splitlines() if l.startswith("| `")]

    def use_template(self):
        (self.state / "BOARD.md").write_text((KIT / "BOARD.template.md").read_text())
        git(self.state, "commit", "-qam", "template")
        self.run_board("row", "orc-7", "state=idle")
        self.run_board("row", "orc-notes", "state=idle")

    def test_template_board(self):
        self.use_template()
        self.assertNotIn("## Done", self.board())
        self.run_board("done", "orc-7", "#7", "merged", env={"BOARD_NOW": "2026-11-18 09:00"})
        self.run_board("done", "orc-notes", "none", "written", env={"BOARD_NOW": "2026-11-19 09:00"})
        self.assertEqual(self.done_rows(), ["| `orc-notes` | none | 2026-11-19 | written |",
                                            "| `orc-7` | #7 | 2026-11-18 | merged |"])
        self.run_board("watch", "#70", "a review", "tell the worker")  # no Done heading to place it by
        self.assertIn("| #70 | a review | tell the worker |", self.board())
        self.assertEqual(git(self.state, "status", "--porcelain"), "")
        self.assertNotIn("Done rows", self.run_board("show").stdout)

    def test_uncommitted_done_file_blocks_writes(self):
        self.run_board("done", "orc-notes", "none", "x")
        with (self.state / "DONE.md").open("a") as fh:
            fh.write("| hand edit |\n")
        r = self.run_board("note", "orc-7", "x", ok=False)
        self.assertIn("DONE.md or log/ has uncommitted changes", r.stderr)

    def test_archive_done_moves_old_rows_losing_none(self):
        old_rows = ["| `orc-5` | #5 | 2026-11-17 | merged |",
                    "| `orc-4` | #4, a \\| pipe | 2026-11-16 | closed |"]
        # The fixture's Done table is the last table on the board.
        text = self.board().rstrip("\n") + "\n" + "\n".join(old_rows) + "\n"
        (self.state / "BOARD.md").write_text(text)
        git(self.state, "commit", "-qam", "old done rows")
        self.run_board("done", "orc-notes", "none", "new", env={"BOARD_NOW": "2026-11-19 09:00"})
        self.assertIn("2 Done rows", self.run_board("show").stdout)
        before = self.board()
        out = self.run_board("archive-done").stdout
        self.assertIn("2 Done rows on the board; DONE.md holds 1; after the move it holds 3", out)
        self.assertIn("Dry run", out)
        self.assertEqual(self.board(), before)
        self.run_board("archive-done", "--write")
        self.assertEqual(self.done_rows(), ["| `orc-notes` | none | 2026-11-19 | new |"] + old_rows)
        self.assertNotIn("## Done", self.board())
        self.assertEqual(self.board().rstrip("\n"), before[:before.index("## Done")].rstrip("\n"))
        self.assertEqual(git(self.state, "status", "--porcelain"), "")
        self.assertIn("no Done table", self.run_board("archive-done").stdout)


class TestMigrate(BoardCase):
    def setUp(self):
        super().setUp()
        text = self.board().replace(
            "| `orc-7` | issue-bound |",
            "| `orc-7` | issue-bound (pre-approved on D2: " + LONG + ") |").replace(
            "| waiting-review |", "| waiting-review (1a1a1a1a; " + LONG + ") |").replace(
            "| none yet |", "| `active/2026-01-01_first_7.md` (placed 2026-01-01; " + LONG + ") |").replace(
            "|---|---|---|---|\n\n## Active",
            "|---|---|---|---|\n| D2 | `orc-7` | Merge? (follows D1) | 2026-11-17 20:00 |\n\n## Active")
        (self.state / "BOARD.md").write_text(text)
        git(self.state, "commit", "-qam", "Board: D1 asked")
        git(self.state, "commit", "-q", "--allow-empty", "-m", "Board: D2 asked (orc-7)")
        self.old = text

    def test_dry_run_writes_nothing(self):
        out = self.run_board("migrate").stdout
        self.assertIn("Nothing lost", out)
        self.assertIn("Dry run", out)
        self.assertEqual(self.board(), self.old)

    def test_write_moves_prose_and_keeps_what_board_py_reads(self):
        out = self.run_board("migrate", "--write", env={"BOARD_NOW": "2026-11-18 21:00"}).stdout
        self.assertIn("2 Active rows, 1 open decisions", out)
        board = self.board()
        day = git(self.state, "log", "-1", "--format=%ad", "--date=format:%m-%d").strip()
        row7 = next(l for l in board.splitlines() if l.startswith("| `orc-7`"))
        self.assertNotIn("long story", row7)
        self.assertIn("| waiting-review (TODO) |", row7)
        self.assertIn("| `active/2026-01-01_first_7.md` (TODO) |", row7)
        self.assertIn(f"| D2 | `orc-7` | Merge? (follows D1 of {day}) | 2026-11-17 20:00 |", board)
        log = (self.state / "log" / "orc-7.md").read_text()
        self.assertIn("- 2026-11-18 21:00 Board row before the move to short cells:", log)
        self.assertIn(f"  - Kind: issue-bound (pre-approved on D2 of {day}: " + LONG.strip(), log)
        self.assertIn("  - Next action: read the review", log)
        self.assertEqual(git(self.state, "status", "--porcelain"), "")


class TestInbox(BoardCase):
    def setUp(self):
        super().setUp()
        import datetime
        now = datetime.datetime.now()
        self.new = (now + datetime.timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M")
        self.old = (now - datetime.timedelta(days=1)).strftime("%Y-%m-%d %H:%M")
        checkout = self.root / "checkout"
        wt = checkout / ".claude" / "worktrees" / "orc-7"
        wt.mkdir(parents=True)
        (wt / "INBOX_orc-7.md").write_text(
            f"## {self.old} EST\n\nUPDATE old report.\n\n## {self.new} EST\n\nDONE PR #70 is ready.\n")
        (self.state / "inbox").mkdir()
        (self.state / "inbox" / "orc-notes.md").write_text(
            f"## {self.old} EST\n\nUPDATE notes, old.\n")
        local = (self.state / "LOCAL.md").read_text().replace("`/checkout`", f"`{checkout}`")
        (self.state / "LOCAL.md").write_text(local)
        git(self.state, "commit", "-qam", "local")

    def test_lists_only_entries_after_last_board_commit(self):
        out = self.run_board("inbox").stdout
        self.assertIn("DONE PR #70 is ready.", out)
        self.assertNotIn("old report", out)
        self.assertNotIn("notes, old", out)
        self.assertIn("1 entries.", out)

    def test_reads_the_folder_a_row_names(self):
        job = self.root / "jobs" / "x"
        job.mkdir(parents=True)
        (job / "INBOX_orc-notes.md").write_text(f"## {self.new} EST\n\nDONE notes are written.\n")
        self.run_board("row", "orc-notes", "kind=free-form; result: files", f"worktree=`{job}`",
                       "state=running")
        out = self.run_board("inbox", "--since", self.old).stdout
        self.assertIn("DONE notes are written.", out)
        self.assertEqual(out.count("DONE PR #70 is ready."), 1)

    def test_since_widens_the_window(self):
        out = self.run_board("inbox", "--since", self.old).stdout
        self.assertIn("old report", out)
        self.assertIn("notes, old", out)
        self.assertIn("3 entries.", out)


INDEX = """# Handoffs index

## Active

Newest first.

| File | Topic | Issues / PRs | Written | Next action |
|---|---|---|---|---|
| `active/2026-01-01_first_7.md` | first take on #7 | #7 | 2026-01-01 | See the orchestrator's board |
| `active/2026-01-02_other.md` | other work | #9 | 2026-01-02 | See the orchestrator's board |

## Archived

| File | Topic | Issues / PRs | Written | Why archived |
|---|---|---|---|---|
| `archive/2025-12-01_old.md` | old | #1 | 2025-12-01 | Done |

## Older handoffs, left where they are

| Last changed | File |
|---|---|
| 2025-09-01 | `HANDOFF_old.md` |
"""


class TestPlace(BoardCase):
    def setUp(self):
        super().setUp()
        import datetime
        self.today = datetime.date.today().isoformat()
        for d in ("active", "archive"):
            (self.handoffs / d).mkdir(parents=True)
        (self.handoffs / "INDEX.md").write_text(INDEX)
        (self.handoffs / "active" / "2026-01-01_first_7.md").write_text("first\n")
        (self.handoffs / "active" / "2026-01-02_other.md").write_text("other\n")
        self.src = self.root / "HANDOFF_7.md"
        self.src.write_text("second\n")
        self.run_board("row", "orc-7", "handoff=`active/2026-01-01_first_7.md` (placed 2026-01-01)")

    def index(self):
        return (self.handoffs / "INDEX.md").read_text()

    def test_place_copies_indexes_and_archives_the_older_handoff(self):
        self.run_board("place", "orc-7", str(self.src), "second_7", "#7, PR #70")
        name = f"{self.today}_second_7.md"
        self.assertEqual((self.handoffs / "active" / name).read_text(), "second\n")
        self.assertTrue((self.handoffs / "archive" / "2026-01-01_first_7.md").exists())
        lines = self.index().splitlines()
        active = lines.index("|---|---|---|---|---|") + 1
        self.assertEqual(lines[active], f"| `active/{name}` | second_7 | #7, PR #70 | {self.today} "
                                        "| See the orchestrator's board |")
        self.assertIn("| `archive/2026-01-01_first_7.md` | first take on #7 | #7 | 2026-01-01 | "
                      f"Replaced by `active/{name}` |", self.index())
        self.assertIn("| 2025-09-01 | `HANDOFF_old.md` |", self.index())
        self.assertIn(f"`active/{name}` (placed {self.today})", self.board())
        self.assertEqual(git(self.state, "status", "--porcelain"), "")

    def test_placing_twice_on_one_day_updates_the_row(self):
        self.run_board("place", "orc-7", str(self.src), "second_7", "#7")
        self.src.write_text("third\n")
        self.run_board("place", "orc-7", str(self.src), "second_7", "#7, PR #70")
        name = f"{self.today}_second_7.md"
        self.assertEqual(self.index().count(f"| `active/{name}` |"), 1)
        self.assertEqual((self.handoffs / "active" / name).read_text(), "third\n")

    def test_archive_moves_file_and_row(self):
        self.run_board("place", "--archive", "2026-01-02_other.md", "Done: PR #90 merged")
        self.assertTrue((self.handoffs / "archive" / "2026-01-02_other.md").exists())
        self.assertNotIn("`active/2026-01-02_other.md`", self.index())
        self.assertIn("| `archive/2026-01-02_other.md` | other work | #9 | 2026-01-02 | "
                      "Done: PR #90 merged |", self.index())

    def test_place_does_not_archive_background_handoff_reference(self):
        for cell in (
            "none yet (kit background: active/2026-01-02_other.md)",
            "none yet (`active/2026-01-02_other.md` background)",
            "see active/2026-01-02_other.md",
        ):
            with self.subTest(cell=cell):
                self.run_board("row", "orc-8", f"handoff={cell}")
                self.run_board("place", "orc-8", str(self.src), "topic_8", "#8")
                self.assertTrue((self.handoffs / "active" / "2026-01-02_other.md").exists())
                self.assertFalse((self.handoffs / "archive" / "2026-01-02_other.md").exists())
                self.assertIn("`active/2026-01-02_other.md`", self.index())
                self.assertIn(f"`active/{self.today}_topic_8.md` (placed {self.today})", self.board())
        self.run_board("row", "orc-7",
                       "handoff=active/2026-01-01_first_7.md,active/2026-01-02_other.md")
        self.run_board("place", "orc-7", str(self.src), "second_7", "#7")
        self.assertTrue((self.handoffs / "archive" / "2026-01-01_first_7.md").exists())
        self.assertTrue((self.handoffs / "active" / "2026-01-02_other.md").exists())

    def test_retire_and_sweep_ignore_background_handoff_reference(self):
        checkout = self.root / "checkout"
        checkout.mkdir(parents=True, exist_ok=True)
        git(checkout, "init", "-q")
        git(checkout, "config", "user.email", "t@example.com")
        git(checkout, "config", "user.name", "t")
        (checkout / "README").write_text("hi\n")
        git(checkout, "add", "README")
        git(checkout, "commit", "-qm", "init")
        wt = checkout / ".claude" / "worktrees" / "orc-8"
        wt.mkdir(parents=True, exist_ok=True)
        (wt / "HANDOFF_8.md").write_text("fresh\n")
        local = (self.state / "LOCAL.md").read_text().replace("`/checkout`", f"`{checkout}`")
        (self.state / "LOCAL.md").write_text(local)
        git(self.state, "add", "LOCAL.md")
        git(self.state, "commit", "-qm", "local checkout")
        self.run_board("row", "orc-8", "worktree=`.claude/worktrees/orc-8`",
                       "handoff=none yet (kit background: active/2026-01-02_other.md)")
        sweep_env = dict(BOARD_GH="false", BOARD_SQUEUE="true", BOARD_CLAUDE="false", BOARD_PROC=str(NO_PROC))
        sweep = self.run_board("sweep", env=sweep_env).stdout
        self.assertIn("orc-8: its worktree holds HANDOFF_8.md", sweep)
        self.assertIn("the row has no placed copy", sweep)
        stub = self.root / "claude_none"
        stub.write_text("#!/bin/sh\necho '[]'\n")
        stub.chmod(0o755)
        retire_env = dict(BOARD_CLAUDE=str(stub), BOARD_PROC=str(NO_PROC))
        out = self.run_board("retire", "orc-8", "--to", str(self.root / "keep"), "--dry-run",
                             env=retire_env).stdout
        self.assertNotIn("2026-01-02_other.md", out)
        out7 = self.run_board("retire", "orc-7", "--to", str(self.root / "keep7"), "--dry-run",
                              env=retire_env).stdout
        self.assertIn("archive handoff 2026-01-01_first_7.md", out7)
        (self.handoffs / "archive" / "2026-01-02_done_8.md").write_text("fresh\n")
        self.run_board("row", "orc-8", "handoff=`archive/2026-01-02_done_8.md` (archived)")
        sweep2 = self.run_board("sweep", env=sweep_env).stdout
        self.assertNotIn("orc-8: its worktree holds HANDOFF_8.md", sweep2)


FAKE_GH = """import json, re, sys, time
prs = json.load(open(sys.argv[1]))
query = next((a for a in sys.argv if a.startswith("query=")), "")
if "# board.py" in query:  # gh's own hint, which board.py keeps out of its output
    sys.stderr.write("hint: if you need to wait for this pull request, use this instead\\n"
                     "    gh event listen --resource x\\n")
    if "FAIL" in prs:
        sys.exit("gh: no network")
if query.startswith("query=# board.py pr"):  # pr: one alias per number; "pr N" is that PR
    found = {}
    for n in re.findall(r"p(\\d+):issueOrPullRequest", query):
        item = prs.get("pr " + n)
        found["p" + n] = dict(item, __typename="PullRequest") if item else None
    out = {"data": {"repository": found}}
    if None in found.values():
        out["errors"] = [{"message": "Could not resolve to an issue or pull request"}]
    print(json.dumps(out))
    sys.exit(1 if None in found.values() else 0)
if query.startswith("query=# board.py reviews"):  # reviews: "open" is a list of pages
    after = next((a[6:] for a in sys.argv if a.startswith("after=")), "0")
    pages = prs.get("open", [[]])
    page = int(after)
    print(json.dumps({"data": {"viewer": {"login": prs.get("viewer", "owner1")},
                               "repository": {"pullRequests": {"nodes": pages[page], "pageInfo": {
                                   "hasNextPage": page + 1 < len(pages), "endCursor": str(page + 1)}}}}}))
    sys.exit(0)
if query.startswith("query=# board.py sweep"):  # maps ("map N") and Watching items ("watch N")
    repo = {}
    for m in re.findall(r"m(\\d+):issue\\(", query):
        repo["m" + m] = prs.get("map " + m)
    for n in re.findall(r"w(\\d+):issueOrPullRequest", query):
        repo["w" + n] = prs.get("watch " + n)
    print(json.dumps({"data": {"repository": repo}}))
    sys.exit(0)
if any("pullRequest(number" in a for a in sys.argv):  # mergeable's GraphQL read
    n = next(a[2:] for a in sys.argv if a.startswith("n="))
    if "graphql " + n not in prs:
        sys.exit("GraphQL: Could not resolve to a PullRequest with the number of " + n)
    print(json.dumps({"data": {"repository": {"pullRequest": prs["graphql " + n]}}}))
    sys.exit(0)
if sys.argv[2:3] == ["api"] and "/pulls/" in sys.argv[3]:  # mergeable's REST read
    print(json.dumps(prs.get("rest " + sys.argv[3].rsplit("/", 1)[1], {"stack": None})))
    sys.exit(0)
if "graphql" in sys.argv:  # ask: states of the numbers in the query; null for an unknown one
    query = next(a for a in sys.argv if a.startswith("query="))
    if "SLOW" in prs:
        time.sleep(prs["SLOW"])
    if "FAIL" in prs:
        sys.exit("gh: no network")
    found = {"n" + n: prs.get("item " + n) for n in re.findall(r"n(\\d+):", query)}
    print(json.dumps({"data": {"repository": found}}))
    sys.exit(1 if None in found.values() else 0)
num = sys.argv[sys.argv.index("view") + 1]
if num not in prs:
    sys.exit("no pull request " + num)
print(json.dumps(prs[num]))
"""


class TestSync(BoardCase):
    def setUp(self):
        super().setUp()
        checkout = self.root / "checkout"
        checkout.mkdir()
        local = (self.state / "LOCAL.md").read_text().replace("`/checkout`", f"`{checkout}`")
        (self.state / "LOCAL.md").write_text(local)
        git(self.state, "commit", "-qam", "local")
        # The row owns PR #70; PR #71 is only mentioned in its Issues cell.
        self.run_board("row", "orc-7", "issues=#7, PR #70, related PR #71",
                       "prs=#70 open, head abc1234")

    def sync(self, prs):
        self.prs.write_text(json.dumps(prs))
        before = self.board()
        out = self.run_board("sync", env={"BOARD_GH": self.gh}).stdout
        self.assertEqual(self.board(), before)
        return out

    def test_matching_row_reports_no_difference(self):
        out = self.sync({"70": {"state": "OPEN", "isDraft": False, "headRefOid": "abc1234ffff",
                                "reviewDecision": "", "reviewRequests": [],
                                "statusCheckRollup": [{"name": "test", "status": "COMPLETED",
                                                       "conclusion": "SUCCESS"}]}})
        self.assertIn("PR #70: open, head abc1234f", out)
        self.assertNotIn("#71", out)
        self.assertIn("No PRs owned: orc-notes.", out)
        self.assertIn("0 differences", out)

    def test_reports_what_differs(self):
        out = self.sync({"70": {"state": "OPEN", "isDraft": False, "headRefOid": "def5678aaaa",
                                "reviewDecision": "CHANGES_REQUESTED",
                                "reviewRequests": [{"login": "reviewer1"}],
                                "statusCheckRollup": [{"name": "test", "status": "COMPLETED",
                                                       "conclusion": "FAILURE"}]}})
        self.assertIn("differs: head is def5678a; the row says abc1234", out)
        self.assertIn("differs: review decision is changes requested", out)
        self.assertIn("differs: checks failing: test", out)
        # The row names no reviewer for #70, so reviewers are not compared.
        self.assertNotIn("reviewer1", out.split("checks failing: test")[1])
        self.assertIn("3 differences", out)

    def test_reviewers_compared_only_when_the_row_names_any(self):
        # Three PRs with two reviewers each do not fit in 120 characters: a row may leave a PR's
        # reviewers out, and sync then says nothing about them.
        self.run_board("row", "orc-7", "prs=#70 open head abc1234; #72 open head 7777777 "
                       "alice review bob; #73 open head 8888888")
        pr = lambda head, *who: {"state": "OPEN", "isDraft": False, "headRefOid": head,
                                 "reviewDecision": "REVIEW_REQUIRED", "statusCheckRollup": [],
                                 "reviewRequests": [{"login": w} for w in who]}
        out = self.sync({"70": pr("abc1234f", "alice", "bob"), "72": pr("7777777f", "alice", "carol"),
                         "73": pr("8888888f")})
        lines = out.splitlines()
        at70 = next(i for i, l in enumerate(lines) if "PR #70:" in l)
        self.assertIn("requested alice, bob", lines[at70])
        self.assertFalse(lines[at70 + 1].startswith("    differs"), out)
        # #72: carol is new; bob, named with 'review', is no longer requested.
        self.assertIn("differs: review requested from carol; the row does not name it", out)
        self.assertIn("differs: the row names reviewer bob; GitHub no longer requests bob", out)
        # #73 waits on nobody whatever the cell names.
        self.assertIn("differs: waits on nobody", out)
        self.assertIn("3 differences", out)

    def test_bare_logins_and_cell_words(self):
        sys.path.insert(0, str(KIT))
        import board
        known = ["ReviewerA", "reviewer-b", "reviewer-c", "review-bot"]
        self.assertEqual(board.named_reviewers("open head c0ffee02, reviewera requested", known),
                         ["reviewera"])
        self.assertEqual(board.named_reviewers("open head c0ffee03 reviewer-b reviewer-c "
                                               "review-bot changes requested failing", known),
                         ["reviewer-b", "reviewer-c", "review-bot"])
        self.assertEqual(board.named_reviewers("draft head c0ffee04 approved", known), [])
        # The row's own prose is not a login: only words GitHub knows on the PR, or 'review X'.
        self.assertEqual(board.named_reviewers("open head abc1234f behind main, checks failing, "
                                               "stacked on #69, ready for reviewer-b", known), ["reviewer-b"])
        self.assertEqual(board.named_reviewers("open review carol", known), ["carol"])
        # sync's own summary words after 'review' are not logins.
        self.assertEqual(board.named_reviewers("open head abc1234f review approved, review none, "
                                               "review review required", known), [])

    def test_prose_in_the_cell_gives_no_false_difference(self):
        self.run_board("row", "orc-7", "prs=#70 open head abc1234 behind main alice; checks pass")
        out = self.sync({"70": {"state": "OPEN", "isDraft": False, "headRefOid": "abc1234f",
                                "reviewDecision": "REVIEW_REQUIRED", "statusCheckRollup": [],
                                "reviewRequests": [{"login": "alice"}],
                                "reviews": [{"author": {"login": "bot1"}}]}})
        self.assertIn("0 differences", out)
        # A reviewer who reviewed and is no longer requested, still named in the cell, is reported.
        self.run_board("row", "orc-7", "prs=#70 open head abc1234 alice bot1")
        out = self.sync({"70": {"state": "OPEN", "isDraft": False, "headRefOid": "abc1234f",
                                "reviewDecision": "REVIEW_REQUIRED", "statusCheckRollup": [],
                                "reviewRequests": [{"login": "alice"}],
                                "reviews": [{"author": {"login": "bot1"}}]}})
        self.assertIn("differs: the row names reviewer bot1; GitHub no longer requests bot1", out)
        self.assertIn("1 differences", out)

    def test_merged_pr(self):
        out = self.sync({"70": {"state": "MERGED", "isDraft": False, "headRefOid": "def5678",
                                "reviewDecision": "APPROVED", "reviewRequests": [],
                                "statusCheckRollup": []}})
        self.assertIn("differs: state is merged; the row does not say merged", out)
        self.assertIn("1 differences", out)

    def pr(self, **kw):
        base = {"state": "OPEN", "isDraft": False, "headRefOid": "abc1234ffff",
                "reviewDecision": "", "reviewRequests": [], "statusCheckRollup": []}
        base.update(kw)
        return {"70": base}

    def test_row_names_a_reviewer_no_longer_requested(self):
        self.run_board("row", "orc-7", "prs=#70 open head abc1234 review reviewer1")
        out = self.sync(self.pr(reviewDecision="REVIEW_REQUIRED",
                                reviewRequests=[{"login": "reviewer2"}]))
        self.assertIn("differs: review requested from reviewer2; the row does not name it", out)
        self.assertIn("differs: the row names reviewer reviewer1; GitHub no longer requests reviewer1", out)
        self.assertNotIn("waits on nobody", out)
        self.assertIn("2 differences", out)

    def test_pr_that_waits_on_nobody(self):
        out = self.sync(self.pr(reviewDecision="REVIEW_REQUIRED"))
        self.assertIn("differs: waits on nobody: a review is required and no reviewer is requested", out)
        self.assertIn("1 differences", out)
        # A draft, an approved PR, or one with no required review waits on nobody by choice.
        for kw in ({"isDraft": True}, {"reviewDecision": "APPROVED"}, {"reviewDecision": ""}):
            self.run_board("row", "orc-7", "prs=#70 {} head abc1234{}".format(
                "draft" if kw.get("isDraft") else "open",
                " approved" if kw.get("reviewDecision") == "APPROVED" else ""))
            out = self.sync(self.pr(**dict({"reviewDecision": "REVIEW_REQUIRED"}, **kw)))
            self.assertNotIn("waits on nobody", out)
            self.assertIn("0 differences", out)

    def test_words_after_review_that_are_not_logins(self):
        sys.path.insert(0, str(KIT))
        import board
        self.assertEqual(board.named_reviewers("open head abc review required; review reviewer1, "
                                               "review requested"), ["reviewer1"])

    def test_pr_numbers(self):
        sys.path.insert(0, str(KIT))
        import board
        self.assertEqual(board.pr_numbers("#7, PR #70 (open), PRs #265 and #284 (merged), "
                                          "PRs #213 #215, #9"), ["70", "265", "284", "213", "215"])


HEAD = "c0ffee05" + "0" * 32


def review(who, state, oid, body, at="2026-12-02T20:00:00Z"):
    return {"author": {"login": who}, "state": state, "commit": {"oid": oid}, "submittedAt": at, "body": body}


def check(name, conclusion, required, status="COMPLETED"):
    return {"__typename": "CheckRun", "name": name, "conclusion": conclusion, "status": status,
            "isRequired": required}


def pr_json(reviews=(), checks=(), threads=(), **over):
    pr = {"number": 289, "state": "OPEN", "isDraft": False, "mergeStateStatus": "BEHIND",
          "mergeable": "MERGEABLE", "reviewDecision": "REVIEW_REQUIRED", "headRefOid": HEAD,
          "baseRefName": "main", "author": {"login": "someone"},
          "reviews": {"totalCount": len(reviews), "nodes": list(reviews)},
          "reviewThreads": {"totalCount": len(threads), "nodes": [{"isResolved": t} for t in threads]},
          "commits": {"nodes": [{"commit": {"statusCheckRollup": {
              "contexts": {"totalCount": len(checks), "nodes": list(checks)}}}}]}}
    pr.update(over)
    return pr


class TestMergeable(BoardCase):
    def setUp(self):
        super().setUp()
        checkout = self.root / "checkout"
        checkout.mkdir()
        local = (self.state / "LOCAL.md").read_text().replace("`/checkout`", f"`{checkout}`")
        (self.state / "LOCAL.md").write_text(local + "- Review bot: review-bot\n")
        git(self.state, "commit", "-qam", "local")

    def mergeable(self, prs, *args, ok=True):
        self.prs.write_text(json.dumps(prs))
        before = (self.board(), git(self.state, "rev-parse", "HEAD"))
        r = self.run_board("mergeable", *args, ok=ok)
        self.assertEqual((self.board(), git(self.state, "rev-parse", "HEAD")), before)
        return r

    def test_a_held_back_bot_review_in_a_stack(self):
        held = ("> Nothing blocking. This PR changes paths that need a person's approval (`docs/`): "
                "request a review from one.\n\n## Summary")
        moved = ("> This review is of c0ffee060, but the PR moved on to c0ffee070 while it ran, so it is "
                 "posted as a comment.")
        prs = {"graphql 289": pr_json(
            reviews=[review("review-bot", "DISMISSED", "c0ffee08" + "0" * 32, "## Summary\nRequest changes"),
                     review("reviewer1", "APPROVED", "c0ffee07" + "0" * 32, "Looks right"),
                     review("reviewer1", "COMMENTED", HEAD, "a note"),
                     review("review-bot", "COMMENTED", HEAD, held, "2026-12-03T02:00:00Z"),
                     review("review-bot", "COMMENTED", HEAD, moved, "2026-12-03T02:10:00Z")],
            checks=[check("pre-commit", "SUCCESS", True), check("test (3.12)", None, True, "IN_PROGRESS"),
                    check("parse", "SUCCESS", False), check("changes", "FAILURE", False)],
            threads=[True, False], baseRefName="worktree-orc-280"),
            "rest 289": {"stack": {"base": {"ref": "main"}, "number": 294, "position": 2, "size": 2}}}
        out = self.mergeable(prs, "289").stdout
        self.assertIn("PR #289: open, by someone; base worktree-orc-280; head c0ffee05", out)
        self.assertIn("merge state: behind (mergeable mergeable); review decision review required", out)
        self.assertIn("bot review-bot, latest review: commented on c0ffee05 (the head), "
                      "2026-12-03T02:00:00Z", out)
        self.assertIn("  first line: > Nothing blocking. This PR changes paths that need a person's approval", out)
        self.assertIn("  approves the head: no; says a person must approve: yes", out)
        self.assertIn("  not counted: 1 dismissed, 1 posted as a comment because the head moved", out)
        self.assertIn("people: reviewer1 approved on c0ffee07 (not the head)", out)
        self.assertIn("required checks: pre-commit pass, test (3.12) pending", out)
        self.assertIn("other checks: 1 fail, 1 pass", out)
        self.assertIn("threads: 1 unresolved of 2", out)
        self.assertIn("stack: #294, level 2 of 2 (the top), on main", out)

    def test_no_review_bot_named(self):
        local = self.state / "LOCAL.md"
        local.write_text(local.read_text().replace("- Review bot: review-bot\n", ""))
        prs = {"graphql 291": pr_json(reviews=[review("reviewer1", "APPROVED", HEAD, "Looks right")]),
               "rest 291": {}}
        out = self.mergeable(prs, "291").stdout
        self.assertIn("review bot: none (LOCAL.md names no", out)
        self.assertIn("people: reviewer1 approved on c0ffee05 (the head)", out)

    def test_an_approval_on_the_head_and_no_required_check_seen(self):
        prs = {"graphql 290": pr_json(reviews=[review("review-bot", "APPROVED", HEAD, "## Summary\nApprove.")],
                                      checks=[check("parse", "SUCCESS", False)], number=290,
                                      reviewDecision="APPROVED", mergeStateStatus="CLEAN", isDraft=True)}
        with (self.state / "LOCAL.md").open("a") as fh:
            fh.write("- Review bot: `review-bot`\n")
        git(self.state, "commit", "-qam", "bot")
        out = self.mergeable(prs, "#290").stdout
        self.assertIn("PR #290: open, draft, by someone", out)
        self.assertIn("merge state: clean", out)
        self.assertIn("bot review-bot, latest review: approved on c0ffee05 (the head)", out)
        self.assertIn("approves the head: yes; says a person must approve: no", out)
        self.assertIn("required checks: none reported (a required check that has not started is not listed)", out)
        self.assertIn("threads: 0 unresolved of 0", out)
        self.assertIn("stack: none", out)
        out = self.mergeable(prs, "290", "--bot", "someone-else").stdout
        self.assertIn("bot someone-else: no review", out)
        self.assertIn("people: review-bot approved on c0ffee05 (the head)", out)

    def test_a_failed_read_says_so(self):
        r = self.mergeable({}, "291", ok=False)
        self.assertIn("gh api graphql failed, so nothing is reported", r.stderr)
        self.assertIn("Could not resolve to a PullRequest", r.stderr)
        r = self.mergeable({}, "abc", ok=False)
        self.assertIn("mergeable N [--bot LOGIN]", r.stderr)


def open_pr(num, head, requested=(), reviews=(), checks=(), **over):
    pr = {"number": num, "title": f"PR {num}", "state": "OPEN", "isDraft": False,
          "baseRefName": "main", "headRefOid": head, "mergeStateStatus": "CLEAN",
          "reviewDecision": "REVIEW_REQUIRED", "author": {"login": "colleague"},
          "reviewRequests": {"nodes": [{"requestedReviewer": {"__typename": "User", "login": w}}
                                       for w in requested]},
          "reviews": {"totalCount": len(reviews), "nodes": list(reviews)},
          "commits": {"nodes": [{"commit": {"statusCheckRollup": {"contexts": {
              "nodes": list(checks)}}}}]}}
    pr.update(over)
    return pr


H1, H2 = "a" * 40, "b" * 40


class TestPrAndReviews(BoardCase):
    def setUp(self):
        super().setUp()
        checkout = self.root / "checkout"
        checkout.mkdir()
        local = (self.state / "LOCAL.md").read_text().replace("`/checkout`", f"`{checkout}`")
        (self.state / "LOCAL.md").write_text(local + "- Review bot: review-bot\n")
        git(self.state, "commit", "-qam", "local")

    def ask_gh(self, prs, *args, ok=True):
        self.prs.write_text(json.dumps(prs))
        return self.run_board(*args, ok=ok)

    def test_one_line_per_pr_with_reviews_on_their_commits(self):
        prs = {"pr 70": open_pr(70, H2, requested=["alice"], mergeStateStatus="BEHIND",
                                reviews=[review("review-bot", "COMMENTED", H1, "Nothing blocking."),
                                         review("bob", "APPROVED", H1, ""),
                                         review("bob", "PENDING", H2, "")],
                                checks=[check("test", "FAILURE", True), check("lint", "SUCCESS", False)]),
               "pr 71": open_pr(71, H1, reviews=[review("review-bot", "APPROVED", H1, "ok")],
                                state="MERGED")}
        r = self.ask_gh(prs, "pr", "70", "#71", "70")
        lines = r.stdout.splitlines()
        self.assertEqual(lines[0], "#70 open (base main, head bbbbbbbb, behind); review review required; "
                         "reviews: review-bot commented on aaaaaaaa (not the head), bob approved on "
                         "aaaaaaaa (not the head); requested: alice; checks failing test")
        self.assertEqual(lines[1], "#71 merged (base main, head aaaaaaaa)")
        self.assertEqual(lines[2], "  #70: the bot's latest review is on aaaaaaaa, not the head bbbbbbbb")
        self.assertEqual(len(lines), 3)
        self.assertNotIn("hint", r.stdout + r.stderr)

    def test_a_bot_comment_because_the_head_moved_is_not_its_review(self):
        moved = "> This review is of aaaaaaa, but the PR moved on. Nothing new."
        prs = {"pr 70": open_pr(70, H2, reviews=[review("review-bot", "COMMENTED", H2, "Fine."),
                                                 review("review-bot", "COMMENTED", H1, moved)])}
        out = self.ask_gh(prs, "pr", "70").stdout
        self.assertIn("reviews: review-bot commented on bbbbbbbb;", out)
        self.assertNotIn("not the head", out)

    def test_an_unknown_number_and_a_failed_read(self):
        out = self.ask_gh({"pr 70": open_pr(70, H1)}, "pr", "70", "9999").stdout
        self.assertIn("#70 open", out)
        self.assertIn("#9999: no such PR", out)
        r = self.ask_gh({"FAIL": 1}, "pr", "70", ok=False)
        self.assertIn("gh failed, so nothing is reported: gh: no network", r.stderr)
        self.assertNotIn("hint", r.stderr)
        self.assertIn("pr N [N ...]", self.ask_gh({}, "pr", "x", ok=False).stderr)

    def test_reviews_lists_every_page_with_the_owners_last_review(self):
        pages = [[open_pr(257, H1, requested=["owner1", "carol"]),
                  open_pr(258, H1, requested=["carol"])],
                 [open_pr(270, H2, requested=["owner1"],
                          reviews=[review("owner1", "CHANGES_REQUESTED", H1, "", at="2026-12-03T10:00:00Z")]),
                  open_pr(271, H1, requested=["owner1"],
                          reviews=[review("owner1", "COMMENTED", H1, "", at="2026-12-03T10:00:00Z")])]]
        out = self.ask_gh({"open": pages, "viewer": "owner1"}, "reviews").stdout.splitlines()
        self.assertEqual(out[0], "Open PRs that request a review from owner1: 3")
        self.assertEqual(out[1], "#257 by colleague: PR 257; head aaaaaaaa; no review from you yet")
        self.assertEqual(out[2], "#270 by colleague: PR 270; head bbbbbbbb; your last review: changes "
                         "requested on aaaaaaaa (2026-12-03), the head moved since")
        self.assertEqual(out[3], "#271 by colleague: PR 271; head aaaaaaaa; your last review: commented "
                         "on aaaaaaaa (2026-12-03), still the head")
        self.assertEqual(len(out), 4)


class TestSweep(BoardCase):
    def setUp(self):
        super().setUp()
        self.checkout = self.root / "checkout"
        self.wt = self.checkout / ".claude" / "worktrees" / "orc-7"
        self.wt.mkdir(parents=True)
        (self.handoffs / "active").mkdir(parents=True)
        self.placed = self.handoffs / "active" / "2026-12-01_seven.md"
        self.placed.write_text("handoff v1\n")
        (self.wt / "HANDOFF_7.md").write_text("handoff v1\n")
        local = (self.state / "LOCAL.md").read_text().replace("`/checkout`", f"`{self.checkout}`")
        (self.state / "LOCAL.md").write_text(local + "- Review bot: review-bot\n\n## Maps\n\n- #305 [map] Data import\n"
                                             "- #325 plan (closed)\n")
        self.env = NO_PROC(self.root)
        (self.state / "ADDRESS").write_text(f"uds:{self.env['CLAUDE_CODE_MESSAGING_SOCKET']}\n")
        (self.root / "fake_squeue.py").write_text("print('123 run_x RUNNING 1:00')\nprint('456 notebook RUNNING 9:00')\n")
        self.env["BOARD_SQUEUE"] = f"{sys.executable} {self.root / 'fake_squeue.py'}"
        self.env["BOARD_GH"] = self.gh
        git(self.state, "add", ".")
        git(self.state, "commit", "-qm", "local")
        self.run_board("row", "orc-7", "worktree=`.claude/worktrees/orc-7`",
                       "handoff=`active/2026-12-01_seven.md` (placed 2026-12-01)", "jobs=123 run",
                       "prs=#70 open head abc1234")
        self.run_board("watch", "#285 note", "the reviewer replies", "tell the owner")
        self.run_board("watch", "Merge flow", "the reviewer answers", "record it")
        pr70 = {"state": "OPEN", "isDraft": False, "headRefOid": "abc1234ffff", "reviewDecision": "",
                "reviewRequests": [], "statusCheckRollup": []}
        self.github = {
            "70": pr70, "pr 70": open_pr(70, "abc1234f" + "0" * 32), "open": [[]], "viewer": "owner1",
            "map 305": {"subIssues": {"nodes": [
                {"number": 310, "title": "Review dashboard", "state": "OPEN", "assignees": {"nodes": []},
                 "labels": {"nodes": [{"name": "type:prototype"}]}, "blockedBy": {"nodes": []}},
                {"number": 208, "title": "Blocked", "state": "OPEN", "assignees": {"nodes": []},
                 "labels": {"nodes": []}, "blockedBy": {"nodes": [{"number": 207, "state": "OPEN"}]}},
                {"number": 209, "title": "Taken", "state": "OPEN", "assignees": {"nodes": [{"login": "x"}]},
                 "labels": {"nodes": []}, "blockedBy": {"nodes": []}}]}},
            "watch 285": {"__typename": "Issue", "state": "OPEN", "updatedAt": "2026-12-03T10:00:00Z",
                          "comments": {"nodes": [{"author": {"login": "reviewer-b"}, "createdAt": "2026-12-03T10:00:00Z"}]}}}

    def sweep(self, github=None, ok=True, env=None):
        self.prs.write_text(json.dumps(github or self.github))
        before = (self.board(), git(self.state, "log", "--oneline"))
        r = self.run_board("sweep", ok=ok, env=dict(self.env, **(env or {})))
        self.assertEqual((self.board(), git(self.state, "log", "--oneline")), before)
        return r.stdout.splitlines()

    def test_nothing_differs_fits_on_a_screen(self):
        out = self.sweep()
        text = "\n".join(out)
        self.assertIn("Address: ADDRESS is this session's socket.", text)
        self.assertIn("Sessions: 0 live of 2 rows; dead but the row says running: none", text)
        self.assertIn("Sync: 1 owned PRs, 0 differences.", text)
        self.assertIn("Bot reviews not on the head: 0.", text)
        self.assertIn("Review requests for owner1: 0.", text)
        self.assertIn("Slurm: 2 jobs of yours; on no row's Jobs cell: 456 notebook running.", text)
        self.assertIn("Map #305: 1 takeable: #310 type:prototype Review dashboard", text)
        self.assertNotIn("#325", text)
        self.assertIn("  [ ] #285 note | when: the reviewer replies | #285 open, last comment reviewer-b 2026-12-03", text)
        self.assertIn("  [ ] Merge flow | when: the reviewer answers | nothing on GitHub", text)
        self.assertIn("Handoffs in worktrees not placed, or newer than the placed copy: 0.", text)
        self.assertNotIn("could not be read", text)
        self.assertNotIn("hint", text)
        self.assertLessEqual(len(out), 17, text)  # 16, and the watcher line

    def test_flags_a_newer_handoff_an_unplaced_one_and_a_moved_address(self):
        os.utime(str(self.placed), (1, 1))
        (self.wt / "HANDOFF_7.md").write_text("handoff v2\n")
        out = "\n".join(self.sweep(env={"CLAUDE_CODE_MESSAGING_SOCKET": "/elsewhere/9.sock"}))
        self.assertIn("ADDRESS names uds:", out)
        self.assertIn("this session is uds:/elsewhere/9.sock: run `board.py here`", out)
        self.assertIn("orc-7: HANDOFF_7.md (", out)
        self.assertIn("is newer than its placed copy active/2026-12-01_seven.md", out)
        # A handoff in a job folder, on a row with none placed.
        self.run_board("row", "orc-7", "handoff=none yet")
        (self.wt / "notes" / "seven").mkdir(parents=True)
        (self.wt / "notes" / "seven" / "HANDOFF_seven.md").write_text("x\n")
        out = "\n".join(self.sweep())
        self.assertIn("orc-7: its worktree holds notes/seven/HANDOFF_seven.md", out)
        self.assertIn("the row has no placed copy (Handoff: none yet)", out)

    def test_a_failed_source_is_one_line_and_the_rest_runs(self):
        github = dict(self.github, FAIL=1)
        out = "\n".join(self.sweep(github, env={"BOARD_SQUEUE": "false"}))
        self.assertIn("Slurm: could not be read", out)
        self.assertIn("Review requests: could not be read (gh: no network)", out)
        self.assertIn("Maps, Watching and decisions: could not be read (gh: no network)", out)
        self.assertNotIn("Open decisions naming", out)  # a failed read never reads as "none"
        self.assertIn("Handoffs in worktrees not placed, or newer than the placed copy: 0.", out)

    def test_an_open_decision_naming_a_merged_pr_is_flagged(self):
        # A decision can ask for approval on a PR merged meanwhile.
        self.prs.write_text("{}")  # ask's own check: the numbers are unknown, so it asks
        self.run_board("ask", "orc-review-244", "Post your approval on PR #244 and #70?")
        self.run_board("ask", "orc-7", "Close #285 once the reviewer replies?")
        github = dict(self.github, **{"watch 244": {"__typename": "PullRequest", "state": "MERGED"},
                                      "watch 70": {"__typename": "PullRequest", "state": "OPEN"}})
        out = "\n".join(self.sweep(github))
        self.assertIn("Open decisions naming a closed or merged item: 1:\n"
                      "  D1 (orc-review-244): names PR #244 merged; is it still a question?", out)
        github["watch 285"] = dict(github["watch 285"], state="CLOSED")
        out = "\n".join(self.sweep(github))
        self.assertIn("Open decisions naming a closed or merged item: 2:", out)
        self.assertIn("  D2 (orc-7): names issue #285 closed; is it still a question?", out)
        self.assertIn("  [ ] #285 note | when: the reviewer replies | #285 closed", out)  # Watching reads it too

    def test_a_broken_watching_row_and_a_bad_map_are_one_line_each(self):
        lines = "\n".join("| Merge flow |" if l.startswith("| Merge flow |") else l
                          for l in (self.state / "BOARD.md").read_text().split("\n"))
        (self.state / "BOARD.md").write_text(lines)
        git(self.state, "commit", "-qam", "short row")
        github = dict(self.github)
        del github["map 305"]
        out = "\n".join(self.sweep(github))
        self.assertIn("Map #305: could not be read", out)
        self.assertIn("  [ ] Merge flow | when:  | nothing on GitHub", out)
        self.assertIn("  [ ] #285 note | when: the reviewer replies", out)
        self.assertNotIn("Maps and Watching: could not be read", out)
        self.assertIn("Handoffs in worktrees not placed", out)
        r = self.run_board("sweep", "--since", "yesterday", ok=False, env=self.env)
        self.assertIn('sweep [--since "YYYY-MM-DD HH:MM"]', r.stderr)

    def test_jobs_match_whole_ids_and_flags_show(self):
        self.run_board("row", "orc-7", "jobs=1234 done")
        github = dict(self.github)
        github["pr 70"] = open_pr(70, "abc1234f" + "0" * 32, reviews=[{
            "author": {"login": "review-bot"}, "state": "COMMENTED", "commit": None, "body": "ok"}])
        github["open"] = [[open_pr(257, H1, requested=["owner1"]),
                           open_pr(258, H1, reviewRequests={"nodes": [{"requestedReviewer": {
                               "__typename": "Team", "slug": "reviewers"}}]})]]
        out = "\n".join(self.sweep(github))
        self.assertIn("on no row's Jobs cell: 123 run_x running, 456 notebook running.", out)
        self.assertIn("#70: the bot's latest review is on no commit, not the head abc1234f", out)
        self.assertIn("Review requests for owner1: 1:", out)
        self.assertIn("Requesting a team (membership not read): #258 reviewers", out)

    def test_inbox_from_an_hour_before_the_last_board_commit(self):
        last = git(self.state, "log", "-1", "--format=%ci").strip()[:16]
        (self.wt / "INBOX_orc-7.md").write_text(f"## {last}\n\nDONE orc-7: finished.\n")
        out = "\n".join(self.sweep())
        self.assertIn("entries:", out)
        self.assertIn(f"  INBOX_orc-7.md {last}: DONE orc-7: finished.", out)


# claude for accounts: each config folder (CLAUDE_CONFIG_DIR, "default" when unset) has its own
# listing in a JSON state file {"agents": {folder: [entry]}, "auth": {folder: bool}, "procs":
# {short id: pid}, "calls": []}. `stop` marks the entry stopped and removes its process from
# $BOARD_PROC (when "stop_fails" is not set); `rm` drops the entry.
FAKE_ACCOUNTS = r'''import json, os, shutil, sys
state_file, args = sys.argv[1], sys.argv[2:]
st = json.load(open(state_file))
folder = os.environ.get("CLAUDE_CONFIG_DIR") or "default"
st["calls"].append({"config": folder, "args": args})
mine = st["agents"].setdefault(folder, [])
out, code = "", 0
if args[:1] == ["agents"]:
    out = json.dumps([a for a in mine if "--all" in args or a["state"] == "working"])
elif args[:2] == ["auth", "status"]:
    out = json.dumps({"loggedIn": st.get("auth", {}).get(folder, True)})
elif args[:1] == ["stop"]:
    hit = [a for a in mine if a["id"] == args[1]]
    if not hit:
        out, code = "No session matching '%s'." % args[1], 1
    else:
        hit[0]["state"] = "stopped"
        out = "stopped " + args[1]
        pid = st.get("procs", {}).get(args[1])
        if pid and not st.get("stop_fails") and args[1] not in st.get("stop_fails_ids", []):
            shutil.rmtree(os.path.join(os.environ["BOARD_PROC"], str(pid)), ignore_errors=True)
elif args[:1] == ["rm"]:
    st["agents"][folder] = [a for a in mine if a["id"] != args[1]]
    out = "removed " + args[1]
json.dump(st, open(state_file, "w"))
print(out)
sys.exit(code)
'''


class AccountCase(BoardCase):
    def setUp(self):
        super().setUp()
        self.env = NO_PROC(self.root)
        (self.root / "socks").mkdir()
        self.a, self.b = self.root / "acct-a", self.root / "acct-b"
        for f in (self.a, self.b):
            (f / "projects").mkdir(parents=True)
        self.st = self.root / "accounts.json"
        self.accounts({})
        (self.root / "fake_accounts.py").write_text(FAKE_ACCOUNTS)
        self.env["BOARD_CLAUDE"] = f"{sys.executable} {self.root / 'fake_accounts.py'} {self.st}"
        self.run_board("row", "orc-7", f"id={ID7}", "state=running")
        self.run_board("row", "orc-notes", f"id={IDN}", "state=idle")

    def accounts(self, agents, **more):
        self.st.write_text(json.dumps(dict({"agents": {str(k): v for k, v in agents.items()},
                                            "calls": []}, **more)))

    def calls(self):
        return json.loads(self.st.read_text())["calls"]

    def set_local(self, current, earlier=()):
        text = (self.state / "LOCAL.md").read_text()
        text = "\n".join(l for l in text.splitlines() if "Claude config folder" not in l) + "\n"
        if current:
            text += f"- Claude config folder: `{current}`\n"
        if earlier:
            text += "- Earlier Claude config folders: " + ", ".join(f"`{e}`" for e in earlier) + "\n"
        (self.state / "LOCAL.md").write_text(text)
        # account.env is the source once it exists; the LOCAL.md line is for people.
        env = self.state / "account.env"
        if current:
            env.write_text(f"CLAUDE_CONFIG_DIR={current}\n")
            git(self.state, "add", "account.env")
        elif env.exists():
            git(self.state, "rm", "-q", "account.env")
        git(self.state, "commit", "-qam", "account")

    def process(self, pid, sid, config=None):
        d = self.root / "proc" / str(pid)
        (d / "fd").mkdir(parents=True)
        os.symlink(f"/tmp/claude-1/-checkout/{sid}/tasks", str(d / "fd" / "0"))
        env = b"HOME=/h\0" + (f"CLAUDE_CONFIG_DIR={config}\0".encode() if config is not None else b"")
        (d / "environ").write_bytes(env)
        (self.root / "socks" / f"{pid}.sock").write_text("")


class TestAccounts(AccountCase):
    def test_alive_marks_a_session_on_another_account(self):
        self.set_local(self.b, [self.a])
        self.process(500, ID7, config=self.a)
        self.process(501, IDN, config=self.b)
        out = self.run_board("alive", env=self.env).stdout
        self.assertIn(f"orc-7  live  pid 500  uds:{self.root}/socks/500.sock  <- runs under {self.a}, "
                      "not the account account.env names", out)
        line = next(l for l in out.splitlines() if l.startswith("orc-notes"))
        self.assertNotIn("runs under", line)
        # No setting: no mark, whatever the process runs under.
        self.set_local(None)
        self.assertNotIn("runs under", self.run_board("alive", env=self.env).stdout)

    def test_a_session_listed_only_by_the_earlier_account_is_live_not_woken(self):
        self.set_local(self.b, [self.a])
        self.accounts({self.a: [{"id": IDN[:8], "sessionId": IDN, "state": "working"}]})
        wake = self.run_board("resume", env=self.env).stdout
        self.assertIn("orc-notes: live (listed by `claude agents`); not woken", wake)
        # orc-7 never ran under B: woken with Remote Control as its prompt.
        self.assertIn(f"orc-7: (cd /checkout/.claude/worktrees/orc-7 && CLAUDE_CONFIG_DIR={self.b} "
                      f"claude --bg --resume {ID7} \"<message>\")\n  new to this account: it comes back without "
                      "Remote Control", wake)
        self.assertIn("type /remote-control orc-7 in it", wake)
        self.assertNotIn("\"/remote-control", wake)
        self.assertEqual({c["config"] for c in self.calls()}, {str(self.a), str(self.b)})
        # Listed under B (it ran there before): B's saved options, the plain line.
        self.accounts({self.b: [{"id": ID7[:8], "sessionId": ID7, "state": "stopped"}]})
        wake = self.run_board("resume", env=self.env).stdout
        self.assertIn(f"claude --bg --resume {ID7} \"<message>\")", wake)
        self.assertNotIn(f"{ID7} \"/remote-control", wake)
        # The current account's listing fails: said so, and every line is the plain one.
        st = json.loads(self.st.read_text())
        st["agents"][str(self.b)] = "broken"
        self.st.write_text(json.dumps(st))
        wake = self.run_board("resume", env=self.env).stdout
        self.assertIn("failed under", wake)
        self.assertNotIn("\"/remote-control", wake)

    def test_done_and_retire_see_entries_under_the_earlier_account(self):
        self.set_local(self.b, [self.a])
        self.accounts({self.a: [{"id": IDN[:8], "sessionId": IDN, "name": "orc-notes",
                                 "state": "stopped", "cwd": "/checkout"}]})
        r = self.run_board("done", "orc-notes", "none", "x", ok=False, env=self.env)
        self.assertIn(f"its session {IDN[:8]} is still listed (`CLAUDE_CONFIG_DIR={self.a} claude rm", r.stderr)
        checkout = self.root / "checkout"
        subprocess.run(["git", "init", "-q", str(checkout)], check=True)
        local = (self.state / "LOCAL.md").read_text().replace("`/checkout`", f"`{checkout}`")
        (self.state / "LOCAL.md").write_text(local)
        git(self.state, "commit", "-qam", "checkout")
        self.run_board("retire", "orc-notes", "--to", str(self.root / "kept"), env=self.env)
        rm = [c for c in self.calls() if c["args"][0] == "rm"]
        self.assertEqual(rm, [{"config": str(self.a), "args": ["rm", IDN[:8]]}])
        self.assertNotIn("orc-notes", self.board().split("## Watching")[0])

    def test_check_names_a_session_on_another_account(self):
        self.set_local(self.b)
        out = self.run_board("check", env=dict(self.env, CLAUDE_CONFIG_DIR=str(self.a))).stdout
        self.assertIn(f"Account: this session runs under {self.a}, but account.env names {self.b}.", out)
        out = self.run_board("alive", env=dict(self.env, CLAUDE_CONFIG_DIR=str(self.a))).stdout
        self.assertTrue(out.startswith(f"Account: this session runs under {self.a}"), out)
        out = self.run_board("check", env=dict(self.env, CLAUDE_CONFIG_DIR=str(self.b))).stdout
        self.assertNotIn("Account:", out)

    def test_account_check_is_the_start_skills_first_step(self):
        # A plain `claude` can start the orchestrator under another account than account.env's.
        r = self.run_board("account", "--check", env=dict(self.env, CLAUDE_CONFIG_DIR=str(self.a)))
        self.assertIn("account.env names none, so there is nothing to compare.", r.stdout)
        self.set_local(self.b)
        with open(str(self.state / "LOCAL.md"), "a") as fh:
            fh.write(f"- Claude accounts: work `{self.a}`, personal `{self.b}`\n")
        git(self.state, "commit", "-qam", "names")
        r = self.run_board("account", "--check", env=dict(self.env, CLAUDE_CONFIG_DIR=str(self.a)), ok=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"Account: this session runs under {self.a}, but account.env names {self.b}. Stop here and "
                      "ask the owner one question: restart under account.env's account (/exit, then `orc start` "
                      "from a plain terminal on the node), or switch the account to this one (`orc switch "
                      "work`; COMMANDS.md, Switch the account).", r.stderr)
        self.assertEqual(self.calls(), [])  # no `claude` call: it is quick
        r = self.run_board("account", "--check", env=dict(self.env, CLAUDE_CONFIG_DIR=str(self.b)))
        self.assertIn(f"Account: this session runs under {self.b}, the account account.env names.", r.stdout)


class TestAccountFile(AccountCase):
    """The account is read from account.env, not LOCAL.md's prose."""

    def test_a_state_folder_with_only_the_local_line_is_migrated_once(self):
        with open(str(self.state / "LOCAL.md"), "a") as fh:
            fh.write(f"- Claude config folder: `{self.b}`\n")
        git(self.state, "commit", "-qam", "old style")
        r = self.run_board("account", "--check", env=dict(self.env, CLAUDE_CONFIG_DIR=str(self.b)))
        self.assertIn(f"Account: wrote {self.state / 'account.env'} from LOCAL.md's", r.stderr)
        self.assertIn(f"this session runs under {self.b}, the account account.env names", r.stdout)
        env = (self.state / "account.env").read_text()
        self.assertIn(f"\nCLAUDE_CONFIG_DIR={self.b}\n", env)
        self.assertEqual(git(self.state, "status", "--porcelain"), "")  # committed
        # A shell can source it.
        out = subprocess.run(["bash", "-c", f'unset CLAUDE_CONFIG_DIR; . "{self.state}/account.env"; '
                                            'printf %s "$CLAUDE_CONFIG_DIR"'], stdout=subprocess.PIPE,
                             universal_newlines=True).stdout
        self.assertEqual(out, str(self.b))
        # From now on the file decides; LOCAL.md's line is not read.
        text = (self.state / "LOCAL.md").read_text().replace(f"`{self.b}`", f"`{self.a}`")
        (self.state / "LOCAL.md").write_text(text)
        git(self.state, "commit", "-qam", "edit the prose")
        r = self.run_board("account", "--check", env=dict(self.env, CLAUDE_CONFIG_DIR=str(self.b)))
        self.assertNotIn("wrote", r.stderr)
        self.assertIn(f"runs under {self.b}, the account account.env names", r.stdout)
        self.assertIn(f"Account: LOCAL.md's 'Claude config folder' line says {self.a}, but account.env names "
                      f"{self.b}, and account.env decides.", r.stderr)
        self.assertIn(f"CLAUDE_CONFIG_DIR={self.b} claude --bg --resume", self.run_board("resume", env=self.env).stdout)

    def test_the_migration_commits_only_in_the_state_folders_own_repository(self):
        import shutil
        shutil.rmtree(str(self.state / ".git"))
        git(self.root, "init", "-q")  # an enclosing repository, as the main checkout is
        with open(str(self.state / "LOCAL.md"), "a") as fh:
            fh.write(f"- Claude config folder: `{self.b}`\n")
        r = self.run_board("account", "--check", env=dict(self.env, CLAUDE_CONFIG_DIR=str(self.b)))
        self.assertIn("it is the source from now on, not committed: commit it", r.stderr)
        self.assertTrue((self.state / "account.env").exists())
        self.assertEqual(git(self.root, "log", "--oneline", "--all"), "")  # nothing committed there

    def test_a_quoted_folder_and_a_bad_line(self):
        odd = self.root / "acct c (1);x"
        odd.mkdir()
        (self.state / "account.env").write_text(f"# comment\nexport CLAUDE_CONFIG_DIR='{odd}'\n")
        r = self.run_board("account", "--check", env=dict(self.env, CLAUDE_CONFIG_DIR=str(odd)))
        self.assertIn(f"runs under {odd}, the account", r.stdout)
        # Read as a POSIX shell (sh and bash) reads it.
        for shell in ("sh", "bash"):
            out = subprocess.run([shell, "-c", f'unset CLAUDE_CONFIG_DIR; . "{self.state}/account.env"; '
                                               'printf %s "$CLAUDE_CONFIG_DIR"'], stdout=subprocess.PIPE,
                                 universal_newlines=True).stdout
            self.assertEqual(out, str(odd), shell)
        # Each value a shell reads otherwise is refused.
        for bad in ('"/srv/$USER/x"', "/a;id", "/a`id`", "/a$(id)", "/a|b", " /usr/bin/id",
                    """"/a/'$(id)'\"""", "/a/\\'$(id)\\'", "/a:~/b", "/a # note", "/a b", "'/a'b'",
                    "/a\r", '"/a"', "'/a'/b", "", "''"):
            (self.state / "account.env").write_text(f"CLAUDE_CONFIG_DIR={bad}\n")
            r = self.run_board("account", "--check", ok=False)
            self.assertIn("only one line `CLAUDE_CONFIG_DIR=<folder>` belongs in it", r.stderr, repr(bad))
        (self.state / "account.env").write_text("CLAUDE_CONFIG_DIR=/a\necho hi\n")
        self.assertIn("line 2: only one line", self.run_board("account", "--check", ok=False).stderr)
        (self.state / "account.env").write_text("CLAUDE_CONFIG_DIR=foo/bar\nCLAUDE_CONFIG_DIR=/a\n")
        self.assertIn("line 2: only one line", self.run_board("account", "--check", ok=False).stderr)
        (self.state / "account.env").write_text("CLAUDE_CONFIG_DIR='/a;b'\n")  # single-quoted: a plain path
        self.assertIn("but account.env names /a;b.", self.run_board("account", "--check", ok=False).stderr)
        (self.state / "account.env").write_text("CLAUDE_CONFIG_DIR=foo/bar\n")
        r = self.run_board("alive", ok=False)
        self.assertIn("CLAUDE_CONFIG_DIR must be an absolute path", r.stderr)
        # A line a shell runs as a command is no blank line.
        for junk in ("\r", "\x0c", "\xa0"):
            (self.state / "account.env").write_bytes(f"{junk}\nCLAUDE_CONFIG_DIR=/a\n".encode())
            r = self.run_board("account", "--check", ok=False)
            self.assertIn("line 1: only one line", r.stderr, repr(junk))
        # A folder whose name is not UTF-8 is refused, in any locale, rather than misread or
        # crashing a print.
        raw = os.fsencode(str(self.root)) + b"/caf\xe9"
        os.mkdir(raw)
        (self.state / "account.env").write_bytes(b"CLAUDE_CONFIG_DIR='" + raw + b"'\n")
        # Under plain C, Python 3.6 cannot read a non-ASCII BOARD.md at all: run this case in a
        # UTF-8 locale the machine has, and only when it has one.
        for lang in utf8_locale():
            r = subprocess.run([sys.executable, str(BOARD_PY), "account", "--check"], cwd=str(self.state),
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               env=dict(self.env, LANG=lang, LC_ALL=lang, CLAUDE_CONFIG_DIR=os.fsdecode(raw)))
            self.assertEqual(r.returncode, 1, lang)
            self.assertIn(b"whose name is not UTF-8", r.stderr, lang)
        (self.state / "account.env").write_text("# no line\n")
        r = self.run_board("account", "--check")
        self.assertIn("names none", r.stdout)

    def test_a_folder_the_file_cannot_carry_and_a_failed_migration_commit(self):
        # A single quote in the folder: the migration stops rather than write a file it misreads.
        with open(str(self.state / "LOCAL.md"), "a") as fh:
            fh.write("- Claude config folder: `/srv/u/owner's acct`\n")
        git(self.state, "commit", "-qam", "quote")
        r = self.run_board("account", "--check", ok=False)
        self.assertIn("holds a single quote or a control character", r.stderr)
        self.assertFalse((self.state / "account.env").exists())
        # A failed commit leaves the file written but nothing staged, so a later switch is not blocked.
        text = (self.state / "LOCAL.md").read_text().replace("/srv/u/owner's acct", str(self.b))
        (self.state / "LOCAL.md").write_text(text)
        git(self.state, "commit", "-qam", "plain")
        hook = self.state / ".git" / "hooks" / "commit-msg"
        hook.write_text("#!/bin/sh\necho 'rejected by hook'; exit 1\n")
        hook.chmod(0o755)
        r = self.run_board("account", "--check", env=dict(self.env, CLAUDE_CONFIG_DIR=str(self.b)))
        self.assertIn("not committed: commit it", r.stderr)
        self.assertEqual(git(self.state, "status", "--porcelain").strip(), "?? account.env")


class TestAccountSwitch(AccountCase):
    def setUp(self):
        super().setUp()
        import socket
        local = (self.state / "LOCAL.md").read_text().replace(
            "- Node: nodeA", f"- Node: {socket.gethostname().split('.')[0]}")
        (self.state / "LOCAL.md").write_text(local)
        git(self.state, "commit", "-qam", "node")
        for f in (self.a, self.b):
            (f / ".claude.json").write_text(json.dumps(
                {"projects": {"/checkout": {"hasTrustDialogAccepted": True}}, "mcpServers": {"m1": {}}}))
        (self.b / "projects").rmdir()
        os.symlink(str(self.a / "projects"), str(self.b / "projects"))  # shared transcripts
        self.set_local(self.a)
        self.env.update(BOARD_POLL="0.01", BOARD_SWITCH_WAIT="0.2", CLAUDE_CODE_SESSION_ID="")

    def switch(self, folder, *flags, ok=True, env=None):
        return self.run_board("account", "switch", str(folder), *flags, ok=ok, env=dict(self.env, **(env or {})))

    def local(self):
        return (self.state / "LOCAL.md").read_text()

    def idle_worker(self):
        """orc-7 live under A (pid 500) and idle; listed by A."""
        self.process(500, ID7, config=self.a)
        self.accounts({self.a: [{"id": ID7[:8], "sessionId": ID7, "name": "orc-7", "state": "done"}]},
                      procs={ID7[:8]: 500})

    def test_switch_stops_the_idle_worker_and_writes_local(self):
        self.idle_worker()
        r = self.switch(self.b, "--stop", "--yes")
        self.assertIn(f"Switch the account: {self.a} -> {self.b}", r.stdout)
        self.assertIn("orc-7 is idle (done, pid 500): stopped, once agreed", r.stdout)
        stops = [c for c in self.calls() if c["args"][0] == "stop"]
        self.assertEqual(stops, [{"config": str(self.a), "args": ["stop", ID7[:8]]}])
        self.assertFalse((self.root / "proc" / "500").exists())
        self.assertIn(f"- Claude config folder: `{self.b}`", self.local())
        self.assertIn(f"- Earlier Claude config folders: `{self.a}`", self.local())
        self.assertIn(f"\nCLAUDE_CONFIG_DIR={self.b}\n", (self.state / "account.env").read_text())
        row = next(l for l in self.board().splitlines() if l.startswith("| `orc-7`"))
        self.assertIn("| stopped |", row)
        self.assertIn("Stopped by `board.py account switch`", (self.state / "log" / "orc-7.md").read_text())
        self.assertEqual(git(self.state, "status", "--porcelain"), "")
        self.assertIn(f"Account: {self.a} -> {self.b}", git(self.state, "log", "-1", "--format=%s"))
        self.assertIn(f"CLAUDE_CONFIG_DIR={self.b} claude -n orchestrator --remote-control "
                      "orchestrator /orchestrator", r.stdout)
        self.assertNotIn("--resume", r.stdout)
        self.assertNotIn("rm", [c["args"][0] for c in self.calls()])
        # And back: A is the account again, B the earlier one, A not listed twice.
        self.switch(self.a, "--yes")
        self.assertIn(f"- Claude config folder: `{self.a}`", self.local())
        self.assertIn(f"- Earlier Claude config folders: `{self.b}`\n", self.local())
        self.assertEqual(self.local().count("Earlier Claude config folders"), 1)

    def test_run_board_closes_stdin_even_on_a_tty(self):
        import pty
        master, slave = pty.openpty()
        saved = os.dup(0)
        try:
            os.write(master, b"y\n")
            os.dup2(slave, 0)
            r = self.switch(self.b, ok=False)
        finally:
            os.dup2(saved, 0)
            os.close(saved)
            os.close(slave)
            os.close(master)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Not switched: not agreed", r.stdout + r.stderr)
        self.assertIn(f"- Claude config folder: `{self.a}`", self.local())

    def test_switch_under_c_locale_with_non_ascii_local(self):
        # Under LC_ALL=C (Python 3.6), switching with a non-ASCII LOCAL.md must not crash after stopping workers.
        local_p = self.state / "LOCAL.md"
        local_p.write_text(local_p.read_text(encoding="utf-8") + "\n- Note: café — résumé\n", encoding="utf-8")
        git(self.state, "commit", "-qam", "non-ascii local")
        self.idle_worker()
        cenv = {k: v for k, v in os.environ.items()
                if not k.startswith(("LC_", "LANG", "PYTHONUTF8", "PYTHONIOENCODING", "ANTIGRAVITY_", "CLAUDE_CODE_"))}
        cenv.update(self.env)
        cenv.update(LC_ALL="C", LANG="C", PYTHONUTF8="0", PYTHONCOERCECLOCALE="0")
        r = subprocess.run(
            [sys.executable, str(KIT / "board.py"), "--board", str(self.state / "BOARD.md"),
             "account", "switch", str(self.b), "--stop", "--yes"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, env=cenv,
        )
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        updated = local_p.read_text(encoding="utf-8")
        self.assertIn("café — résumé", updated)
        self.assertIn(f"- Claude config folder: `{self.b}`", updated)
        self.assertIn(f"- Earlier Claude config folders: `{self.a}`", updated)
        self.assertIn(f"\nCLAUDE_CONFIG_DIR={self.b}\n", (self.state / "account.env").read_text(encoding="utf-8"))
        self.assertEqual(git(self.state, "status", "--porcelain"), "")

    def test_every_refusal_is_listed_and_nothing_changes(self):
        self.process(500, ID7, config=self.a)      # working
        self.process(501, IDN, config=self.a)      # live, listed by no account
        self.accounts({self.a: [{"id": ID7[:8], "sessionId": ID7, "state": "working"}]},
                      auth={str(self.b): False})
        (self.b / ".claude.json").write_text(json.dumps({"projects": {}}))
        local = self.local().replace("- Node: ", "- Node: other-")
        (self.state / "LOCAL.md").write_text(local)  # also leaves the state folder uncommitted
        before = self.local()
        r = self.switch(self.b, "--stop", "--yes", ok=False)
        for text in ("is not logged in", "has not trusted /checkout", "LOCAL.md's node is other-",
                     "uncommitted changes", "orc-7 is working (its last turn has not ended): ask it to hand off",
                     "orc-notes is live (pid 501) but no account lists it"):
            self.assertIn(text, r.stderr)
        self.assertEqual(self.local(), before)
        self.assertEqual([c for c in self.calls() if c["args"][0] == "stop"], [])

    def test_agreement_is_needed_without_a_terminal_and_dry_run_changes_nothing(self):
        self.idle_worker()
        r = self.switch(self.b, ok=False)
        self.assertIn("pass --stop to agree", r.stderr)
        r = self.switch(self.b, "--stop", ok=False)
        self.assertIn("without a terminal, pass --yes", r.stderr)
        r = self.switch(self.b, "--dry-run")
        self.assertIn("Dry run: nothing changed.", r.stdout)
        self.assertIn(f"- Claude config folder: `{self.a}`", self.local())
        self.assertEqual([c for c in self.calls() if c["args"][0] == "stop"], [])
        self.assertTrue((self.root / "proc" / "500").exists())

    def test_a_stop_that_does_not_end_the_process_leaves_local_unchanged(self):
        self.idle_worker()
        st = json.loads(self.st.read_text())
        st["stop_fails"] = True
        self.st.write_text(json.dumps(st))
        r = self.switch(self.b, "--stop", "--yes", ok=False)
        self.assertIn("its process is still there", r.stderr)
        self.assertIn("account.env is unchanged; the account is still", r.stderr)
        self.assertIn(f"- Claude config folder: `{self.a}`", self.local())

    def test_a_failed_local_write_leaves_the_account_file_on_the_old_account(self):
        # account.env is written last: a failure before it leaves the account where it was.
        (self.state / ".LOCAL.md.tmp").mkdir()  # LOCAL.md's write fails
        r = self.switch(self.b, "--yes", ok=False)
        self.assertIn("Not switched: writing account.env or LOCAL.md failed", r.stderr)
        self.assertIn(f"CLAUDE_CONFIG_DIR={self.a}\n", (self.state / "account.env").read_text())

    def test_a_failed_account_file_write_puts_local_back(self):
        # LOCAL.md written, then account.env fails. LOCAL.md is put back,
        # so no later run reads the new folder from it; also on a first switch, with no file yet.
        for first in (False, True):
            if first:
                self.set_local(None)
            before = self.local()
            (self.state / ".account.env.tmp").mkdir()
            r = self.switch(self.b, "--yes", ok=False)
            self.assertIn("Not switched: writing account.env or LOCAL.md failed", r.stderr)
            self.assertEqual(self.local(), before)
            (self.state / ".account.env.tmp").rmdir()
            self.assertEqual(git(self.state, "status", "--porcelain"), "")
            r = self.run_board("account", env=self.env)
            self.assertNotIn(str(self.b), r.stdout.split("\n")[0], first)
        self.assertFalse((self.state / "account.env").exists())  # the first switch left none

    def test_switching_back_uses_the_entry_under_the_process_account(self):
        # Moved A -> B earlier: A still lists the worker as stopped (stale); it runs under B.
        self.set_local(self.b, [self.a])
        self.process(500, ID7, config=self.b)
        stale = {"id": ID7[:8], "sessionId": ID7, "name": "orc-7", "state": "stopped"}
        self.accounts({self.a: [stale], self.b: [dict(stale, state="done")]}, procs={ID7[:8]: 500})
        self.switch(self.a, "--stop", "--yes")
        stops = [c for c in self.calls() if c["args"][0] == "stop"]
        self.assertEqual(stops, [{"config": str(self.b), "args": ["stop", ID7[:8]]}])
        self.assertIn(f"- Claude config folder: `{self.a}`", self.local())
        # A working session there is refused, though the stale entry says stopped.
        self.set_local(self.b, [self.a])
        self.process(501, IDN, config=self.b)
        self.accounts({self.a: [dict(stale, id=IDN[:8], sessionId=IDN)],
                       self.b: [dict(stale, id=IDN[:8], sessionId=IDN, state="working")]})
        r = self.switch(self.a, "--stop", "--yes", ok=False)
        self.assertIn("orc-notes is working", r.stderr)

    def test_yes_alone_does_not_stop_and_a_blocked_worker_is_refused(self):
        self.idle_worker()
        r = self.switch(self.b, "--yes", ok=False)
        self.assertIn("pass --stop to agree", r.stderr)
        self.accounts({self.a: [{"id": ID7[:8], "sessionId": ID7, "state": "blocked"}]})
        r = self.switch(self.b, "--stop", "--yes", ok=False)
        self.assertIn("orc-7 is blocked (pid 500) and its last turn has not ended: it may wait on a prompt", r.stderr)
        self.assertIn(f"CLAUDE_CONFIG_DIR={self.a} claude stop {ID7[:8]}", r.stderr)

    def test_a_second_stop_failing_keeps_local_and_records_the_first(self):
        self.process(500, ID7, config=self.a)
        self.process(501, IDN, config=self.a)
        entry = lambda sid, name: {"id": sid[:8], "sessionId": sid, "name": name, "state": "done"}
        self.accounts({self.a: [entry(ID7, "orc-7"), entry(IDN, "orc-notes")]},
                      procs={ID7[:8]: 500, IDN[:8]: 501}, stop_fails_ids=[IDN[:8]])
        r = self.switch(self.b, "--stop", "--yes", ok=False)
        self.assertIn("Stopped so far (rows set to stopped): orc-7.", r.stderr)
        self.assertIn(f"- Claude config folder: `{self.a}`", self.local())
        self.assertIn("its State was: running", (self.state / "log" / "orc-7.md").read_text())
        self.assertEqual(git(self.state, "status", "--porcelain"), "")

    def test_a_row_without_an_id_but_a_process_in_its_worktree_is_refused(self):
        self.run_board("row", "orc-7", "id=—")
        (self.root / "proc" / "700").mkdir(parents=True)
        os.symlink("/checkout/.claude/worktrees/orc-7", str(self.root / "proc" / "700" / "cwd"))
        (self.root / "socks" / "700.sock").write_text("")
        r = self.switch(self.b, "--dry-run", ok=False)
        self.assertIn("orc-7 has no session id in its row, but pid 700 runs in", r.stderr)

    def test_the_account_line_goes_at_the_end_without_a_checkout_line(self):
        text = "\n".join(l for l in self.local().splitlines() if "Main checkout" not in l) + "\n"
        (self.state / "LOCAL.md").write_text(text)
        git(self.state, "commit", "-qam", "no checkout")
        self.switch(self.b, "--yes")
        self.assertTrue(self.local().rstrip().endswith(f"- Earlier Claude config folders: `{self.a}`"))
        self.assertEqual(self.local().count("- Claude config folder:"), 1)

    def test_listed_working_or_blocked_but_turn_ended_is_idle(self):
        # `claude agents` said working minutes after a turn ended; the transcript decides.
        folder = self.root / "projects" / "-checkout"
        folder.mkdir(parents=True, exist_ok=True)
        ended = [{"type": "user", "message": {"content": "do x"}},
                 {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash"}]}},
                 {"type": "user", "message": {"content": [{"type": "tool_result", "content": "ok"}]}},
                 {"type": "assistant", "message": {"content": [{"type": "text", "text": "OK"}]}},
                 {"type": "system", "subtype": "turn_duration"}]
        (folder / f"{ID7}.jsonl").write_text("".join(json.dumps(e) + "\n" for e in ended))
        self.process(500, ID7, config=self.a)
        for state in ("working", "blocked"):
            self.accounts({self.a: [{"id": ID7[:8], "sessionId": ID7, "name": "orc-7", "state": state}]})
            r = self.switch(self.b, "--dry-run")
            self.assertIn(f"orc-7 is idle ({state}, its last turn ended, pid 500)", r.stdout)
        # A message queued after the turn ended, not started yet, is not idle; nor is a line that
        # is not an object a crash.
        (folder / f"{ID7}.jsonl").write_text("".join(json.dumps(e) + "\n" for e in ended)
                                              + "[1]\n" + json.dumps({"type": "queue-operation", "operation": "enqueue"}) + "\n")
        r = self.switch(self.b, "--dry-run", ok=False)
        self.assertIn("orc-7 is blocked (pid 500) and its last turn has not ended", r.stderr)
        # A new prompt, or a tool call waiting on a permission prompt, is not idle.
        (folder / f"{ID7}.jsonl").write_text("".join(json.dumps(e) + "\n" for e in ended + ended[:2]))
        r = self.switch(self.b, "--dry-run", ok=False)
        self.assertIn("orc-7 is blocked (pid 500) and its last turn has not ended", r.stderr)

    def test_refusals_before_any_check(self):
        r = self.switch(self.a, ok=False)
        self.assertIn("The account is already", r.stderr)
        r = self.switch(self.b, ok=False, env={"CLAUDE_CODE_SESSION_ID": ID7})
        self.assertIn("This shell is a worker on the board", r.stderr)

    def test_first_switch_without_a_line_and_the_warnings(self):
        self.set_local(None)
        c = self.root / "acct-c"
        (c / "projects").mkdir(parents=True)
        (c / ".claude.json").write_text(json.dumps({"projects": {"/checkout": {"hasTrustDialogAccepted": True}}}))
        r = self.switch(c, "--yes", env={"CLAUDE_CONFIG_DIR": str(self.a)})
        self.assertIn(f"Switch the account: {self.a} -> {c}", r.stdout)
        self.assertIn("projects are different folders", r.stdout)
        self.assertIn("user MCP servers differ", r.stdout)
        self.assertIn("2. From a plain terminal on this node: orc start", r.stdout)
        # Without shared transcripts, no resume lines: each worker starts afresh.
        self.assertIn("Workers cannot be resumed under the new account", r.stdout)
        self.assertNotIn("Workers wake under the new account", r.stdout)
        self.assertIn(f"- Earlier Claude config folders: `{self.a}`", self.local())
        out = self.run_board("account", env=self.env).stdout
        self.assertIn(f"account.env names: {c}", out)

    def test_trust_of_a_parent_folder_covers_the_checkout(self):
        self.set_local(None)
        c = self.root / "acct-c"
        (c / "projects").mkdir(parents=True)
        (c / ".claude.json").write_text(json.dumps({"projects": {
            "/": {"hasTrustDialogAccepted": True}, "/checkout": {"hasTrustDialogAccepted": False}}}))
        r = self.switch(c, "--yes", env={"CLAUDE_CONFIG_DIR": str(self.a)})
        self.assertIn("trusts the checkout: yes", r.stdout)
        self.assertNotIn("has not trusted", r.stdout + r.stderr)

    def unshared(self, name):
        """A logged-in account folder trusting /checkout, with its own projects folder."""
        c = self.root / name
        (c / "projects").mkdir(parents=True)
        (c / ".claude.json").write_text(json.dumps({"projects": {"/checkout": {"hasTrustDialogAccepted": True}}}))
        return c

    def cleared_mid_turn(self, projects):
        """In PROJECTS: orc-7's transcript before a /clear (its turn ended), and the one the
        /clear started, in the middle of a turn."""
        folder = projects / "-checkout"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{ID7}.jsonl").write_text(dump(ENDED))
        (folder / f"{CLEARED}.jsonl").write_text(dump(
            [{"type": "derived-from", "sessions": [{"id": ID7, "via": "clear"}]},
             {"type": "user", "message": {"content": "long job"}},
             {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash"}]}}]))

    def transcripts_env(self, **more):
        """self.env without $BOARD_PROJECTS, so transcripts are found under the account folders;
        HOME is a scratch folder, so ~/.claude is no real one."""
        home = self.root / "home"
        (home / ".claude" / "projects").mkdir(parents=True, exist_ok=True)
        env = {k: v for k, v in self.env.items() if k != "BOARD_PROJECTS"}
        env.update(dict({"HOME": str(home), "CLAUDE_CONFIG_DIR": ""}, **more))
        return env

    def test_after_a_clear_the_newest_transcript_in_the_workers_own_folder_decides(self):
        # No account line; the shell and the worker run under A, whose projects folder is not
        # ~/.claude's. The worker is in the middle of a turn after a /clear: not idle.
        self.set_local(None)
        c = self.unshared("acct-c")
        self.cleared_mid_turn(self.a / "projects")
        self.process(500, ID7, config=self.a)
        working = {"id": ID7[:8], "sessionId": ID7, "name": "orc-7", "state": "working"}
        self.accounts({str(self.a): [working]}, procs={ID7[:8]: 500})
        env = self.transcripts_env(CLAUDE_CONFIG_DIR=str(self.a))
        r = self.run_board("account", "switch", str(c), "--dry-run", ok=False, env=env)
        self.assertIn("orc-7 is working (its last turn has not ended)", r.stderr)
        r = self.run_board("account", "switch", str(c), "--stop", "--yes", ok=False, env=env)
        self.assertEqual([x for x in self.calls() if x["args"][:1] == ["stop"]], [])
        self.assertTrue((self.root / "proc" / "500").exists())
        # A leftover worker on an earlier account whose transcripts are not shared: the same.
        d = self.unshared("acct-d")
        self.set_local(d, [self.a])
        self.accounts({str(self.a): [working], str(d): []}, procs={ID7[:8]: 500})
        env = self.transcripts_env()
        r = self.run_board("account", "switch", str(c), "--stop", "--yes", ok=False, env=env)
        self.assertIn("orc-7 is working (its last turn has not ended)", r.stderr)
        self.assertEqual([x for x in self.calls() if x["args"][:1] == ["stop"]], [])
        # Its turn ends in the transcript after the /clear: idle.
        (self.a / "projects" / "-checkout" / f"{CLEARED}.jsonl").write_text(dump(
            [{"type": "derived-from", "sessions": [{"id": ID7, "via": "clear"}]}] + ENDED))
        r = self.run_board("account", "switch", str(c), "--dry-run", env=env)
        self.assertIn("orc-7 is idle (working, its last turn ended, pid 500)", r.stdout)
        # A fork repeats the link: every end of the chain must have ended, not only the newest.
        fork = "33333333-4444-4555-8666-777777777777"
        (self.a / "projects" / "-checkout" / f"{fork}.jsonl").write_text(dump(
            [{"type": "derived-from", "sessions": [{"id": ID7, "via": "clear"}]}] + ENDED[:1]))
        os.utime(str(self.a / "projects" / "-checkout" / f"{CLEARED}.jsonl"))
        r = self.run_board("account", "switch", str(c), "--dry-run", ok=False, env=env)
        self.assertIn("orc-7 is working (its last turn has not ended)", r.stderr)

    def test_listed_done_with_a_message_queued_after_its_last_turn_is_not_idle(self):
        folder = self.root / "projects" / "-checkout"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{ID7}.jsonl"
        q = lambda op: {"type": "queue-operation", "operation": op}
        self.idle_worker()  # listed done
        path.write_text(dump(ENDED + [q("enqueue")]))
        r = self.switch(self.b, "--stop", "--yes", ok=False)
        self.assertIn("orc-7 is done, but a message is queued for it", r.stderr)
        self.assertEqual([c for c in self.calls() if c["args"][0] == "stop"], [])
        self.assertTrue((self.root / "proc" / "500").exists())
        # Taken from the queue, or removed: idle. So is a fresh session with prompts and no
        # turn end (Keep Warm's own), and one with no transcript at all.
        for tail in ([q("enqueue"), q("dequeue")], [q("enqueue"), q("remove")],
                     [q("enqueue"), q("enqueue"), q("popAll")]):
            path.write_text(dump(ENDED + tail))
            self.assertIn("orc-7 is idle (done, pid 500)", self.switch(self.b, "--dry-run").stdout)
        path.write_text(dump([{"type": "user", "isMeta": True, "message": {"content": "keepwarm"}},
                              {"type": "user", "message": {"content": "/keepwarm"}}]))
        self.assertIn("orc-7 is idle (done, pid 500)", self.switch(self.b, "--dry-run").stdout)
        path.unlink()
        self.assertIn("orc-7 is idle (done, pid 500)", self.switch(self.b, "--dry-run").stdout)
        # Queued before the turn ended, and none after it: idle; two queued, one taken: not.
        path.write_text(dump([q("enqueue")] + ENDED))
        self.assertIn("orc-7 is idle (done, pid 500)", self.switch(self.b, "--dry-run").stdout)
        path.write_text(dump(ENDED + [q("enqueue"), q("enqueue"), q("dequeue")]))
        self.assertIn("a message is queued", self.switch(self.b, "--dry-run", ok=False).stderr)

    def test_a_background_shell_or_subagent_still_running_is_not_idle(self):
        folder = self.root / "projects" / "-checkout"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{ID7}.jsonl"
        t = lambda m: f"2026-12-03T10:{m:02d}:00.000Z"
        launch = lambda m, **r: {"type": "user", "timestamp": t(m), "toolUseResult": dict(r), "message": {
            "content": [{"type": "tool_result", "tool_use_id": "toolu_x", "content": "started"}]}}
        note = lambda m, tid, extra: {"type": "queue-operation", "operation": "enqueue", "timestamp": t(m), "content":
                                      f"<task-notification>\n<task-id>{tid}</task-id>\n{extra}</task-notification>"}
        taken = lambda m: {"type": "queue-operation", "operation": "remove", "timestamp": t(m)}
        turn = lambda m, *mid: [dict(ENDED[0], timestamp=t(m))] + list(mid) + [
            dict(ENDED[1], timestamp=t(m)), dict(ENDED[2], timestamp=t(m))]
        shell = turn(1, launch(1, backgroundTaskId="b1"))
        agent = turn(1, launch(1, isAsync=True, agentId="a1", status="async_launched"))
        monitor = turn(1, launch(1, taskId="m1", timeoutMs=1800000, persistent=False))
        self.idle_worker()
        for state in ("done", "working", "blocked"):
            self.accounts({self.a: [{"id": ID7[:8], "sessionId": ID7, "name": "orc-7", "state": state}]},
                          procs={ID7[:8]: 500})
            for body, what in ((shell, "background shell b1"), (agent, "subagent a1"), (monitor, "monitor m1")):
                path.write_text(dump(body))
                r = self.switch(self.b, "--stop", "--yes", ok=False)
                self.assertIn(f"orc-7 may still run a background task: its "
                              f"transcript shows no end of {what}", r.stderr)
                self.assertIn(f"claude attach {ID7[:8]}", r.stderr)
                self.assertEqual([c for c in self.calls() if c["args"][0] == "stop"], [])
        self.accounts({self.a: [{"id": ID7[:8], "sessionId": ID7, "name": "orc-7", "state": "done"}]},
                      procs={ID7[:8]: 500})
        idle = lambda: self.assertIn("orc-7 is idle (done, pid 500)", self.switch(self.b, "--dry-run").stdout)
        busy = lambda: self.assertIn("may still run a background task", self.switch(self.b, "--dry-run", ok=False).stderr)
        # Ended: a notification with a status, or TaskStop. A "still running" notice (no
        # status) and a Monitor event are no end.
        for status in ("completed", "failed", "killed", "stopped"):
            path.write_text(dump(shell + [note(2, "b1", f"<status>{status}</status>\n"), taken(2)]))
            idle()
        path.write_text(dump(shell + [{"type": "user", "timestamp": t(2), "toolUseResult": {
            "task_id": "b1", "message": "Successfully stopped task: b1"}, "message": {"content": []}}]))
        idle()
        for extra in ("<summary>Background command \"x\" is still running after 30m</summary>\n",
                      "<summary>Monitor event: \"x\"</summary>\n"):
            path.write_text(dump(shell + [note(2, "b1", extra), taken(2)]))
            busy()
        # An agent resumed by SendMessage after its end is open again.
        path.write_text(dump(agent + [note(2, "a1", "<status>completed</status>\n"), taken(2)]
                             + turn(3, launch(3, success=True, resumedAgentId="a1"))))
        busy()
        path.write_text(dump(agent + [note(2, "a1", "<status>completed</status>\n"), taken(2)]
                             + turn(3, launch(3, success=True, resumedAgentId="a1"))
                             + [note(4, "a1", "<status>completed</status>\n"), taken(4)]))
        idle()
        # A subagent "waiting on its own background work" has not ended (the notice carries a
        # status); a Monitor's expiry ends it; a Workflow is a task.
        path.write_text(dump(agent + [note(2, "a1", "<status>completed</status>\n<summary>Agent \"x\" is "
                                      "waiting on its own background work</summary>\n"), taken(2)]))
        busy()
        path.write_text(dump(monitor + [note(2, "m1", "<event>[Monitor expired after 30m with 1 event "
                                        "delivered.]</event>\n"), taken(2)]))
        idle()
        path.write_text(dump(turn(1, launch(1, status="async_launched", taskId="w1", taskType="local_workflow"))))
        busy()
        self.assertIn("workflow w1", self.switch(self.b, "--dry-run", ok=False).stderr)
        # A shell a subagent started: its start is in the subagent's transcript.
        subs = folder / ID7 / "subagents"
        subs.mkdir(parents=True)
        path.write_text(dump(agent + [note(2, "a1", "<status>completed</status>\n"), taken(2)]))
        (subs / "agent-a1.jsonl").write_text(dump([launch(1, backgroundTaskId="s1"),
                                                   launch(1, isAsync=True, agentId="inner")]))
        busy()
        path.write_text(dump(agent + [note(2, "a1", "<status>completed</status>\n"), taken(2),
                                      note(3, "s1", "<status>completed</status>\n"), taken(3)]))
        idle()  # the subagent's own agent ("inner") is not read
        # TaskUpdate's taskId is no background task.
        (subs / "agent-a1.jsonl").unlink()
        path.write_text(dump(turn(1, launch(1, success=True, taskId="1", updatedFields=["status"]))))
        idle()
        # Launched before a /clear: the chain is read whole.
        path.write_text(dump(shell))
        (folder / f"{CLEARED}.jsonl").write_text(dump(
            [{"type": "derived-from", "sessions": [{"id": ID7, "via": "clear"}]}] + turn(5)))
        busy()
        # A worker mid-turn is told it is working, not about its tasks.
        self.accounts({self.a: [{"id": ID7[:8], "sessionId": ID7, "name": "orc-7", "state": "working"}]},
                      procs={ID7[:8]: 500})
        (folder / f"{CLEARED}.jsonl").write_text(dump(
            [{"type": "derived-from", "sessions": [{"id": ID7, "via": "clear"}]}, ENDED[0]]))
        r = self.switch(self.b, "--dry-run", ok=False)
        self.assertIn("orc-7 is working (its last turn has not ended)", r.stderr)
        self.assertNotIn("background task", r.stderr)

    def test_a_stub_copy_of_the_transcript_does_not_decide(self):
        # Some sessions have a small second copy in another project folder: no prompt, no
        # turn end. The full copy decides; a stub alone still counts as not ended.
        projects = self.root / "projects"
        for sub in ("-checkout", "-checkout-wt"):
            (projects / sub).mkdir(parents=True, exist_ok=True)
        stub = [{"type": "summary", "summary": "x"}, {"type": "file-history-snapshot"}]
        (projects / "-checkout" / f"{ID7}.jsonl").write_text(dump(ENDED))
        (projects / "-checkout-wt" / f"{ID7}.jsonl").write_text(dump(stub))
        self.process(500, ID7, config=self.a)
        for state in ("working", "blocked"):
            self.accounts({self.a: [{"id": ID7[:8], "sessionId": ID7, "name": "orc-7", "state": state}]})
            r = self.switch(self.b, "--dry-run")
            self.assertIn(f"orc-7 is idle ({state}, its last turn ended, pid 500)", r.stdout)
        (projects / "-checkout" / f"{ID7}.jsonl").unlink()
        r = self.switch(self.b, "--dry-run", ok=False)
        self.assertIn("orc-7 is blocked (pid 500) and its last turn has not ended", r.stderr)

    def test_an_account_is_named_by_the_accounts_line(self):
        self.idle_worker()
        (self.state / "LOCAL.md").write_text(self.local() + f"- Claude accounts: one `{self.a}`, two `{self.b}`\n")
        git(self.state, "commit", "-qam", "names")
        r = self.switch("two", "--dry-run")
        self.assertIn(f"Switch the account: {self.a} -> {self.b}", r.stdout)
        r = self.switch("three", "--dry-run", ok=False)
        self.assertIn(f"No account named three. Known names: one ({self.a}), two ({self.b})", r.stderr)
        self.assertEqual([c for c in self.calls() if c["args"][0] != "agents"], [c for c in self.calls()
                         if c["args"][0] == "auth"])  # nothing but listings and the auth check
        r = self.switch(str(self.b), "--dry-run")  # a path still works
        self.assertIn(f"-> {self.b}", r.stdout)

    def test_start_refuses_until_safe_then_runs_claude_in_the_checkout(self):
        checkout = self.root / "checkout"
        checkout.mkdir()
        (self.state / "LOCAL.md").write_text(self.local().replace("`/checkout`", f"`{checkout}`")
                                             + "- Orchestrator model: opus\n")
        git(self.state, "commit", "-qam", "checkout")
        (self.state / "ADDRESS").write_text(f"uds:{self.root}/socks/900.sock\n")
        (self.root / "proc" / "900").mkdir(parents=True)
        (self.root / "socks").mkdir(exist_ok=True)
        (self.root / "socks" / "900.sock").write_text("")
        r = self.run_board("start", ok=False, env=dict(self.env, CLAUDE_CODE_SESSION_ID=ID7))
        self.assertIn("inside a Claude session", r.stderr)
        self.assertIn("pid 900, ADDRESS) is still alive: /exit it first", r.stderr)
        self.assertEqual(self.calls(), [])
        # After a reboot the pid may be another process: --restarted starts anyway.
        r = self.run_board("start", "--restarted", "--dry-run", env=self.env)
        self.assertIn("claude -n orchestrator", r.stdout)
        # Without its socket, the pid is not the orchestrator's.
        os.unlink(str(self.root / "socks" / "900.sock"))
        self.assertIn("/orchestrator", self.run_board("start", "--dry-run", env=self.env).stdout)
        (self.root / "proc" / "900").rmdir()
        r = self.run_board("start", "--dry-run", env=self.env)
        self.assertIn(f"cd {checkout} && CLAUDE_CONFIG_DIR={self.a} claude -n orchestrator "
                      "--remote-control orchestrator --model opus /orchestrator", r.stdout)
        self.assertEqual(self.calls(), [])
        self.run_board("start", env=self.env)
        self.assertEqual(self.calls(), [{"config": str(self.a), "args": [
            "-n", "orchestrator", "--remote-control", "orchestrator", "--model", "opus",
            "/orchestrator"]}])
        local = self.local().replace("- Node: ", "- Node: other-")
        (self.state / "LOCAL.md").write_text(local)
        r = self.run_board("start", "--dry-run", ok=False, env=self.env)
        self.assertIn("LOCAL.md's node is other-", r.stderr)
        self.assertIn("add --restarted", r.stderr)
        # On a new machine, --restarted starts it; the skill then moves the board to this node.
        r = self.run_board("start", "--restarted", "--dry-run", env=self.env)
        self.assertIn("Dry run: nothing started.", r.stdout)

    def test_start_and_switch_pass_strict_mcp_config_only_when_on(self):
        checkout = self.root / "checkout"
        checkout.mkdir()
        base = self.local().replace("`/checkout`", f"`{checkout}`")
        (self.state / "LOCAL.md").write_text(base + "- strict MCP config: off\n")
        git(self.state, "commit", "-qam", "strict off")
        r = self.run_board("start", "--dry-run", env=self.env)
        self.assertNotIn("--strict-mcp-config", r.stdout)
        (self.state / "LOCAL.md").write_text(base + "- strict MCP config: on\n")
        git(self.state, "commit", "-qam", "strict on")
        r = self.run_board("start", "--dry-run", env=self.env)
        self.assertIn(f"cd {checkout} && CLAUDE_CONFIG_DIR={self.a} claude -n orchestrator "
                      "--remote-control orchestrator --strict-mcp-config /orchestrator", r.stdout)
        self.run_board("start", env=self.env)
        self.assertEqual(self.calls(), [{"config": str(self.a), "args": [
            "-n", "orchestrator", "--remote-control", "orchestrator",
            "--strict-mcp-config", "/orchestrator"]}])
        (self.b / ".claude.json").write_text(json.dumps(
            {"projects": {str(checkout): {"hasTrustDialogAccepted": True}}, "mcpServers": {"m1": {}}}))
        out = self.switch(self.b, "--yes").stdout
        self.assertIn("--remote-control orchestrator --strict-mcp-config /orchestrator", out)

    def test_claude_runs_under_the_account_that_lists_the_session_live(self):
        self.set_local(self.b, [self.a])
        live = {"id": ID7[:8], "sessionId": ID7, "name": "orc-7", "state": "done"}
        old = {"id": IDN[:8], "sessionId": IDN, "name": "orc-notes", "state": "stopped"}
        self.accounts({self.a: [live], self.b: [old]})
        self.process(500, ID7, config=self.a)  # done, with its process alive: live
        self.run_board("claude", "attach", "orc-7", env=self.env)
        self.run_board("claude", "agents", env=self.env)
        self.assertEqual([c for c in self.calls() if c["args"] != ["agents", "--all", "--json"]],
                         [{"config": str(self.a), "args": ["attach", ID7[:8]]},
                          {"config": str(self.b), "args": ["agents"]}])
        r = self.run_board("claude", "attach", IDN[:8], ok=False, env=self.env)
        self.assertIn(f"no account lists {IDN[:8]} as live (stopped under {self.b}). A stopped session "
                      "is woken with the line `board.py resume` prints", r.stderr)
        self.run_board("claude", "logs", IDN[:8], env=self.env)  # logs of a settled one: fine
        self.assertEqual(self.calls()[-1], {"config": str(self.b), "args": ["logs", IDN[:8]]})
        # After a switch a woken worker is listed under both accounts: stopped under the old one,
        # done under the one its process runs under. That one is taken, by id; status shows it once.
        self.process(501, IDN, config=self.b)
        self.accounts({self.a: [dict(old)], self.b: [dict(old, state="done")]}, procs={IDN[:8]: 501})
        out = self.run_board("account", env=self.env).stdout
        self.assertEqual([l for l in out.splitlines() if l.startswith("listed: orc-notes")],
                         [f"listed: orc-notes  done  under {self.b}"])
        self.run_board("claude", "stop", "orc-notes", env=self.env)
        self.assertEqual(self.calls()[-1], {"config": str(self.b), "args": ["stop", IDN[:8]]})
        # Two live sessions with one name: refused, the ids listed.
        import shutil
        shutil.rmtree(str(self.root / "proc" / "500"))
        self.process(502, ID7, config=self.b)
        self.accounts({self.b: [dict(old, state="done"), dict(live, name="orc-notes")]})
        self.process(503, IDN, config=self.b)
        r = self.run_board("claude", "attach", "orc-notes", ok=False, env=self.env)
        self.assertIn(f"more than one live session is named orc-notes: ", r.stderr)
        self.assertIn("give the id", r.stderr)

    def test_install_bin_writes_only_the_shim_and_the_accounts_line(self):
        bindir = self.root / "bin"
        bindir.mkdir()
        setup = [str(KIT / "setup.sh"), "--install-bin", str(bindir), "--state", str(self.state)]
        run = lambda *extra, ok=True: subprocess.run(setup + list(extra), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                                     universal_newlines=True, env=dict(os.environ, **self.env))
        before = set(p.name for p in self.state.iterdir())
        r = run("--account", f"one={self.a}", "--account", f"two={self.b}")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"- Claude accounts: one `{self.a}`, two `{self.b}`", self.local())
        self.assertLess(self.local().index("Claude config folder"), self.local().index("Claude accounts"))
        self.assertEqual(git(self.state, "status", "--porcelain"), "")
        self.assertEqual(set(p.name for p in self.state.iterdir()), before)
        self.assertEqual(sorted(p.name for p in bindir.iterdir()), ["orc"])
        # A second run keeps the line; a foreign orc is not replaced.
        r = run("--account", f"one={self.b}")
        self.assertIn("already: kept", r.stdout)
        self.assertEqual(self.local().count("Claude accounts"), 1)
        # The shim runs the kit's orc against this state folder, from any folder.
        self.idle_worker()
        r = subprocess.run([str(bindir / "orc"), "switch", "two", "--dry-run"], cwd=str(self.root),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                           env=dict(os.environ, **self.env))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"Switch the account: {self.a} -> {self.b}", r.stdout)
        r = subprocess.run([str(bindir / "orc"), "status"], cwd=str(self.root), stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, universal_newlines=True, env=dict(os.environ, **self.env))
        self.assertIn("listed: orc-7  done  under", r.stdout)
        (bindir / "orc").write_text("#!/bin/sh\necho mine\n")
        r = run(ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("was not written by setup.sh: left as it is", r.stderr)
        self.assertEqual((bindir / "orc").read_text(), "#!/bin/sh\necho mine\n")

    def test_a_path_that_is_no_folder_gets_no_claude_call(self):
        r = self.switch(self.root / "acct-typo", "--dry-run", ok=False)
        self.assertIn("acct-typo is no folder", r.stderr)
        self.assertEqual([c for c in self.calls() if c["args"][:1] == ["auth"]], [])
        self.assertFalse((self.root / "acct-typo").exists())

    def reject_commits(self, prefix):
        """Make the state folder's git refuse every commit whose message starts with PREFIX."""
        hook = self.state / ".git" / "hooks" / "commit-msg"
        hook.write_text(f"#!/bin/sh\ngrep -q '^{prefix}' \"$1\" && {{ echo 'rejected by hook'; exit 1; }}\nexit 0\n")
        hook.chmod(0o755)

    def test_a_failure_after_the_stops_says_what_was_stopped_without_a_traceback(self):
        # The board's commit fails after the stop.
        self.idle_worker()
        self.reject_commits("Board:")
        r = self.switch(self.b, "--stop", "--yes", ok=False)
        self.assertNotIn("Traceback", r.stderr)
        self.assertIn("Stopped: orc-7", r.stderr)
        self.assertIn("committing the board failed", r.stderr)
        self.assertIn(f"account.env is unchanged; the account is still {self.a}", r.stderr)
        self.assertIn(f"- Claude config folder: `{self.a}`", self.local())
        # LOCAL.md's commit fails: it names the new account, uncommitted, and what was stopped.
        (self.state / ".git" / "hooks" / "commit-msg").unlink()
        git(self.state, "commit", "-qam", "by hand")
        self.idle_worker()
        self.reject_commits("Account:")
        r = self.switch(self.b, "--stop", "--yes", ok=False)
        self.assertNotIn("Traceback", r.stderr)
        self.assertIn(f"account.env and LOCAL.md now name {self.b}, but their commit failed", r.stderr)
        self.assertIn("stopped: orc-7", r.stderr)

    def test_no_local_md_is_refused_before_any_stop(self):
        self.idle_worker()
        git(self.state, "rm", "-q", "LOCAL.md")
        git(self.state, "commit", "-qm", "no LOCAL.md")
        r = self.switch(self.b, "--stop", "--yes", ok=False)
        self.assertNotIn("Traceback", r.stderr)
        self.assertIn("no LOCAL.md", r.stderr)
        self.assertEqual([c for c in self.calls() if c["args"][0] == "stop"], [])
        self.assertTrue((self.root / "proc" / "500").exists())


ENDED = [{"type": "user", "message": {"content": "do x"}},
         {"type": "assistant", "message": {"content": [{"type": "text", "text": "OK"}]}},
         {"type": "system", "subtype": "turn_duration"}]
CLEARED = "22222222-3333-4444-8555-666666666666"


def dump(entries):
    return "".join(json.dumps(e) + "\n" for e in entries)


if __name__ == "__main__":
    unittest.main()
