"""The watcher (`board.py wait-notice`), its notice queue and the report script's notice: every
notice kind, the queue and its acknowledgement, and a board with no Herdr. Made-up names only."""
import io
import json
import os
import pathlib
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import runtime_state  # noqa: E402,F401
import agy  # noqa: E402
import board as kit_board  # noqa: E402
from test_agy import VerbsCase  # noqa: E402

HEADER = ("| Session | Kind | Model / effort | Worktree / branch | Issues / PRs | Handoff | State | Waits on "
          "| In contact with | Jobs (ID, output) | Next action | Session id | PRs owned |")


def board_text(rows, decisions=()):
    """A board with Active ROWS, each (name, kind, state, waits), and Waiting on owner DECISIONS
    (session names)."""
    out = ["# Board", "", "## Waiting on owner", "", "| # | Session | Question | Asked |", "|---|---|---|---|"]
    out += [f"| D{i + 1} | {s} | which one? | 2026-12-14 |" for i, s in enumerate(decisions)]
    out += ["", "## Active", "", HEADER, "|" + "---|" * 13]
    for name, kind, state, waits in rows:
        out.append(f"| {name} | {kind} | m | — | — | — | {state} | {waits} | — | — | — | — | — |")
    return "\n".join(out + ["", "## Watching", ""]) + "\n"


class ApplyCase(unittest.TestCase):
    """apply_prompts() and apply_slow() on made-up reads, Herdr's notification stood in for."""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.board = self.tmp / "BOARD.md"
        self.board.write_text(board_text([]))
        patcher = mock.patch.dict(os.environ, {"BOARD_AGY_STATE": str(self.tmp / "agystate"), "HERDR_ENV": ""})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.shown = []
        p = mock.patch.object(kit_board, "herdr_notify", lambda title, body, sound: self.shown.append((title, sound)))
        p.start()
        self.addCleanup(p.stop)
        self.state = {"open": {}, "idle": {}, "said": {}}
        self.t = time.time()

    def count(self, shows):
        """Notices queued by one apply call; its notifications go to self.shown."""
        before = len(agy.read_sends(self.board))
        shows = shows()
        self.shown += [(title, sound) for title, _, sound in shows]
        return len(agy.read_sends(self.board)) - before

    def prompts(self, shown, unread=(), later=0):
        return self.count(lambda: kit_board.apply_prompts(self.board, self.state, shown, set(unread), self.t + later))

    def slow(self, quiet, reports=None, own=(None, None), later=0, prompting=()):
        return self.count(lambda: kit_board.apply_slow(self.board, self.state, quiet, reports or {}, own,
                                                       self.t + later, set(prompting)))

    def notices(self):
        return [r for r in agy.read_sends(self.board) if r.get("status") == "notice" and not r.get("acknowledged")]


class TestPromptNotice(ApplyCase):
    def test_one_notice_per_prompt_after_a_minute_batched(self):
        a, b = ("Herdr pane w1:p2", None), ("`claude attach b`", 100.0)
        self.assertEqual(self.prompts({"scope-a": a}), 0)  # open, not a minute yet
        self.assertEqual(self.prompts({"scope-a": a, "scope-b": b}, later=61), 2)  # b opened beside a due one
        self.assertEqual(sorted(r["row"] for r in self.notices()), ["scope-a", "scope-b"])
        self.assertEqual(self.shown, [("Prompt open: scope-a, scope-b", True)])  # one notification, with sound
        self.assertEqual(self.prompts({"scope-a": a, "scope-b": b}, later=200), 0)  # the same prompts: said once

    def test_an_unread_source_is_not_an_answer(self):
        a = ("Herdr pane w1:p2", None)
        self.prompts({"scope-a": a})
        self.assertEqual(self.prompts({"scope-a": a}, later=61), 1)
        self.prompts({}, unread=["scope-a"], later=80)  # Herdr could not be read this time
        self.assertEqual(self.prompts({"scope-a": a}, later=200), 0)  # still the same prompt
        self.prompts({}, later=220)  # read, and gone: answered
        self.prompts({"scope-a": a}, later=230)
        self.assertEqual(self.prompts({"scope-a": a}, later=300), 1)  # the next prompt is a new one

    def test_a_new_token_is_a_new_prompt(self):
        self.prompts({"scope-b": ("x", 100.0)})
        self.assertEqual(self.prompts({"scope-b": ("x", 100.0)}, later=61), 1)
        # A watcher re-armed after a gap: the transcript changed, so this is another prompt.
        self.assertEqual(self.prompts({"scope-b": ("x", 150.0)}, later=70), 0)
        self.assertEqual(self.prompts({"scope-b": ("x", 150.0)}, later=140), 1)


class TestIdleNotice(ApplyCase):
    def test_idle_thirty_minutes_once_per_stretch(self):
        old = self.t - 40 * 60
        self.assertEqual(self.slow({"scope-a": (True, old), "scope-h": (True, self.t - 600)}), 1)
        [rec] = self.notices()
        self.assertEqual((rec["kind"], rec["row"]), ("idle", "scope-a"))
        self.assertIn("no report since it was first seen idle", rec["reason"])
        self.assertEqual(self.shown, [("Idle: scope-a", False)])
        self.assertEqual(self.slow({"scope-a": (True, old)}, later=300), 0)  # one notice per stretch
        self.assertEqual(self.slow({"scope-a": (None, None)}, later=400), 0)  # not read: the stretch goes on
        # A later quiet start (a Keep Warm ping looks the same) starts no new stretch.
        self.assertEqual(self.slow({"scope-a": (True, self.t + 450)}, later=500 + 31 * 60), 0)
        self.slow({"scope-a": (False, None)}, later=4000)  # seen working: the stretch ends
        self.assertEqual(self.slow({"scope-a": (True, self.t + 4000)}, later=4100), 0)
        self.assertEqual(self.slow({"scope-a": (True, self.t + 4000)}, later=4000 + 31 * 60), 1)

    def test_work_just_before_delays_the_notice(self):
        self.slow({"scope-a": (True, self.t)})  # first seen idle now
        # At 28 min it worked two minutes (seen only as a later quiet start): no notice at 30 min.
        self.assertEqual(self.slow({"scope-a": (True, self.t + 28 * 60)}, later=30 * 60), 0)
        self.assertEqual(self.slow({"scope-a": (True, self.t + 28 * 60)}, later=59 * 60), 1)

    def test_a_report_or_a_prompt_holds_it_back(self):
        old = self.t - 3 * 3600
        self.assertEqual(self.slow({"scope-a": (True, old)}, reports={"scope-a": self.t - 300}), 0)
        self.assertEqual(self.slow({"scope-a": (True, old)}, reports={"scope-a": self.t - 45 * 60}), 1)
        self.assertIn("no report since", self.notices()[0]["reason"])
        self.assertEqual(self.slow({"scope-b": (True, old)}, prompting=["scope-b"]), 0)


class TestContextNotice(ApplyCase):
    def test_once_past_the_limit(self):
        self.assertEqual(self.slow({}, own=("sid-orc", 390000)), 0)
        self.assertEqual(self.slow({}, own=("sid-orc", 410000)), 1)
        self.assertIn("410k, past 400k", self.notices()[0]["reason"])
        self.assertEqual(self.slow({}, own=("sid-orc", 410000)), 0)
        self.assertEqual(self.slow({}, own=("sid-next", 420000)), 1)  # a new session after a clear


class TestSendNotice(ApplyCase):
    def test_failed_send_notified_once(self):
        recs = [{"id": "r1", "status": "failed", "recipient": "scope-a", "reason": "busy"},
                {"id": "r2", "status": "delivered"}, {"id": "r3", "status": "failed", "acknowledged": True}]
        shows = kit_board.watch_sends(self.state, recs) + kit_board.watch_sends(self.state, recs)
        self.assertEqual([(title, sound) for title, _, sound in shows], [("Send failed: scope-a", False)])


class TestReaders(unittest.TestCase):
    """The real readers the watcher calls, on made-up files."""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.board = self.tmp / "BOARD.md"
        self.board.write_text(board_text([("scope-a", "result: attach", "running", "—"),
                                          ("scope-b", "k", "running", "owner go-ahead on #12"),
                                          ("scope-c", "k", "running", "—"),
                                          ("scope-e", "k", "running", "review by a colleague"),
                                          ("scope-f", "k", "running", "You: which one?")], decisions=["scope-c"]))

    def test_waits_elsewhere(self):
        lines = self.board.read_text().split("\n")
        decided = {kit_board.key(c[1]) for c in kit_board.table_rows(lines, "Waiting on owner") if len(c) > 1}
        skipped = [r["session"] for r in kit_board.active_rows(lines) if kit_board.waits_elsewhere(r, decided)]
        self.assertEqual(skipped, ["scope-b", "scope-c", "scope-e", "scope-f"])  # attach rows are watched

    def test_last_reports_reads_real_headings_only(self):
        inbox = self.tmp / "inbox"
        inbox.mkdir()
        good = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() - 3600))
        (inbox / "scope-a.md").write_text(f"## {good}\nUPDATE done.\nquoted: ## 2099-01-01 00:00\n"
                                          " ## 2098-01-01 00:00\n## 2026-02-30 10:00\nDONE bad date\n")
        (inbox / "scope-b.md").write_text("## 2099-01-01 00:00\nDONE from the future\n")
        with mock.patch.object(kit_board, "main_checkout", lambda b: None):
            got = kit_board.last_reports(self.board)
        self.assertEqual(list(got), ["scope-a"])
        self.assertEqual(time.strftime("%Y-%m-%d %H:%M", time.localtime(got["scope-a"])), good)

    def test_watcher_state_drops_odd_values(self):
        with mock.patch.dict(os.environ, {"BOARD_AGY_STATE": str(self.tmp / "agystate")}):
            kit_board.save_watcher_state(self.board, {"open": {"a": [float("nan"), None], "b": [1.0, 2.0], "c": 3},
                                                      "idle": {"a": float("inf"), "b": 5}, "said": {"k": "x"}})
            st = kit_board.watcher_state(self.board)
        self.assertEqual((st["open"], st["idle"], st["said"]), ({"b": [1.0, 2.0]}, {"b": 5}, {}))

    def test_claude_quiet_and_prompt_from_transcripts(self):
        proj = self.tmp / "projects" / "p"
        proj.mkdir(parents=True)
        sid = "0a2891c0-4ddd-4ada-91d1-d14d0a53fe6f"
        turn = [{"type": "user", "message": {"content": "go"}, "uuid": "u1"},
                {"type": "assistant", "message": {"content": [], "usage": {"input_tokens": 5}}, "uuid": "a1",
                 "timestamp": "2026-12-14T10:00:00Z"}]
        f = proj / f"{sid}.jsonl"
        f.write_text("\n".join(json.dumps(d) for d in turn) + "\n")
        row = {"session": "scope-a", "model": "opus"}
        with mock.patch.dict(os.environ, {"BOARD_PROJECTS": str(self.tmp / "projects")}):
            self.assertEqual(kit_board.quiet_now(row, sid), (False, None))  # no turn end: working or a prompt
            self.assertIsNotNone(kit_board.claude_prompt(sid, {"state": "blocked", "id": "x"}))
            with f.open("a") as fh:
                fh.write(json.dumps({"type": "system", "subtype": "turn_duration", "uuid": "s1"}) + "\n")
            quiet, since = kit_board.quiet_now(row, sid)
            self.assertTrue(quiet)
            self.assertAlmostEqual(since, f.stat().st_mtime)
            self.assertIsNone(kit_board.claude_prompt(sid, {"state": "blocked", "id": "x"}))  # Keep Warm's blocked

    def test_own_context_agy_needs_its_own_conversation(self):
        (self.tmp / "ADDRESS").write_text("agy:conv-1\n\norchestrator vendor: agy\nagy conversation: conv-1\n")
        state = self.tmp / "agystate"
        state.mkdir()
        st = {"conversation_id": "conv-0", "context_window": {"used_percentage": 50, "context_window_size": 1000000}}
        (state / "orchestrator.status.json").write_text(json.dumps(st))
        with mock.patch.dict(os.environ, {"BOARD_AGY_STATE": str(state)}):
            self.assertEqual(kit_board.own_context(self.board, []), (None, None))  # another conversation's file
            st["conversation_id"] = "conv-1"
            (state / "orchestrator.status.json").write_text(json.dumps(st))
            self.assertEqual(kit_board.own_context(self.board, []), ("conv-1", 500000))


class TestTurnMemo(unittest.TestCase):
    def test_reads_once_per_transcript_change(self):
        tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(tmp), True)
        f = tmp / "s.jsonl"
        f.write_text("{}\n")
        calls = []
        with mock.patch.object(kit_board, "last_transcripts", lambda sid, a: [f]), \
                mock.patch.object(kit_board, "turn_ended", lambda sid, a: calls.append(1) or True), \
                mock.patch.object(kit_board, "unfinished_tasks", lambda sid, a: []), \
                mock.patch.object(kit_board, "message_queued", lambda sid, a: 0), \
                mock.patch.dict(kit_board.TURN_MEMO, clear=True):
            kit_board.turn_reads("s", "acct")
            kit_board.turn_reads("s", "acct")
            self.assertEqual(len(calls), 1)  # unchanged: read once
            with f.open("a") as fh:
                fh.write("{}\n")
            kit_board.turn_reads("s", "acct")
            self.assertEqual(len(calls), 2)


class TestClaudePrompt(unittest.TestCase):
    """A Claude worker's prompt: listed blocked, no turn end, no background task of its own."""

    def check(self, state, ended, tasks):
        with mock.patch.object(kit_board, "turn_ended", lambda sid, f: ended), \
                mock.patch.object(kit_board, "unfinished_tasks", lambda sid, f: ["shell x"] if tasks else []), \
                mock.patch.object(kit_board, "newest_transcript_time", lambda sid, f: 1.0):
            return kit_board.prompt_open({"session": "scope-a", "model": "opus"}, "sid1",
                                         {"sid1": {"sessionId": "sid1", "state": state, "id": "abcd1234"}})

    def test_reads(self):
        self.assertIn("attach abcd1234", self.check("blocked", False, False))
        self.assertIsNone(self.check("blocked", True, False))   # Keep Warm's idle blocked
        self.assertIsNone(self.check("blocked", False, True))   # waits on its own background task
        self.assertIsNone(self.check("working", False, False))


class TestWatcherLive(VerbsCase):
    """wait-notice, sends, sweep, stop and the report script against the stand-in Herdr."""

    def setUp(self):
        super().setUp()
        self.env.update(BOARD_WATCH_LOOK="0.1")
        self.key = os.path.realpath(str(self.state / "BOARD.md"))

    def notifications(self):
        return self.calls("notification", "show")

    def test_prompt_wakes_the_orchestrator_once(self):
        self.write_status(agent_state="tool_use", tool_confirmation_pending=True)
        out = self.run_board("wait-notice", "--timeout", "0.5", env=self.env).stdout
        self.assertIn("no unacknowledged notices", out)  # open less than a minute
        data = json.loads((self.agystate / "watcher.json").read_text())
        data[self.key]["open"]["orc-7"][0] -= 120
        (self.agystate / "watcher.json").write_text(json.dumps(data))
        out = self.run_board("wait-notice", "--timeout", "10", env=self.env).stdout
        self.assertIn("NOTICE [prompt]", out)
        self.assertIn("orc-7: a permission prompt is open", out)
        [call] = self.notifications()
        self.assertEqual(call[-2:], ["--sound", "request"])
        self.assertEqual(self.calls("agent", "prompt"), [])  # nothing typed
        out = self.run_board("wait-notice", "--timeout", "10", env=self.env).stdout
        self.assertIn("NOTICE [prompt]", out)  # unacknowledged: wakes at once again
        self.assertIn("Acknowledged 1", self.run_board("sends", "--ack", "--all", env=self.env).stdout)
        out = self.run_board("wait-notice", "--timeout", "0.5", env=self.env).stdout
        self.assertIn("no unacknowledged notices", out)  # the same prompt: not said twice
        self.assertEqual(len(self.notifications()), 1)

    def test_alive_and_sweep_show_the_prompt(self):
        self.write_status(agent_state="tool_use", tool_confirmation_pending=True)
        self.assertIn("A PERMISSION DIALOG IS OPEN", self.run_board("alive", env=self.env).stdout)
        out = self.run_board("sweep", env=self.env).stdout
        self.assertIn("PROMPTS OPEN, the owner's to answer", out)

    def test_stop_interrupt_refuses_an_open_prompt(self):
        self.write_status(agent_state="tool_use", tool_confirmation_pending=True)
        err = self.refused("stop", "orc-7", "--interrupt", "--wait", "1")
        self.assertIn("the owner's alone to answer", err)
        self.assertEqual(self.calls("agent", "send-keys"), [])

    def report(self, tag, env=None):
        return subprocess.run([sys.executable, f"{agy.STAGE}/report", tag, "Made-up report text."],
                              cwd=str(self.wt), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, env={**os.environ, **(env or self.env)}, check=True)

    def test_report_queues_a_notice_and_types_nothing(self):
        self.report("DONE")
        self.report("DECISION")
        self.report("UPDATE")
        recs = [json.loads(p.read_text()) for p in sorted((self.agystate / "sends").glob("*.json"))]
        self.assertEqual(sorted((r["status"], r["kind"], r["preview"]) for r in recs),
                         [("notice", "report", "Made-up report text.")] * 2)
        self.assertEqual(sorted(c[-1] for c in self.notifications()), ["none", "request"])
        self.assertTrue(all("Made-up" not in " ".join(c) for c in self.notifications()))
        self.assertEqual(self.calls("agent", "prompt"), [])
        out = self.run_board("wait-notice", "--timeout", "5", env=self.env).stdout
        self.assertIn("NOTICE [report]", out)
        self.assertIn("reported DECISION", out)

    def test_a_failed_send_sounds_before_the_watcher_exits(self):
        sends = self.agystate / "sends"
        sends.mkdir(exist_ok=True)
        rid = "20261214-120000-1-orc-7-abcd"
        (sends / f"{rid}.json").write_text(json.dumps({
            "id": rid, "kind": "send", "board": self.key, "recipient": "orc-7", "status": "failed",
            "reason": "busy for 3600s", "written_at": "2026-12-14 12:00", "written_epoch": time.time()}))
        env = dict(self.env, BOARD_WATCH_LOOK="3600")  # no look between: the poll itself notifies
        out = self.run_board("wait-notice", "--timeout", "5", env=env).stdout
        self.assertIn("FAILED [send]", out)
        self.assertEqual([c[2] for c in self.notifications()], ["Send failed: orc-7"])
        self.run_board("wait-notice", "--timeout", "5", env=env)
        self.assertEqual(len(self.notifications()), 1)

    def test_a_report_that_cannot_queue_its_notice_exits_3(self):
        sends = self.agystate / "sends"
        sends.mkdir(exist_ok=True)
        sends.chmod(0o500)
        try:
            r = subprocess.run([sys.executable, f"{agy.STAGE}/report", "DONE", "Made-up report text."],
                               cwd=str(self.wt), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               universal_newlines=True, env={**os.environ, **self.env})
        finally:
            sends.chmod(0o700)
        self.assertEqual(r.returncode, 3, r.stderr)
        self.assertIn("cannot be written from here", r.stderr)
        self.assertNotIn("Made-up report text.", (self.wt / "INBOX_orc-7.md").read_text()
                         if (self.wt / "INBOX_orc-7.md").exists() else "")

    def test_no_herdr_behaves_as_before(self):
        env = dict(self.env, HERDR_ENV="")
        self.report("DONE", env)
        out = self.run_board("wait-notice", "--timeout", "5", env=env).stdout
        self.assertIn("NOTICE [report]", out)
        self.run_board("sends", "--ack", "--all", env=env)
        self.run_board("wait-notice", "--timeout", "0.3", env=env)
        self.assertEqual(self.notifications(), [])
        self.assertEqual(self.calls("agent", "get"), [])  # outside Herdr nothing asks Herdr

    def test_sweep_lists_notices_first_and_the_watcher(self):
        self.report("BLOCKED")
        out = self.run_board("sweep", env=self.env).stdout.splitlines()
        self.assertTrue(out[1].startswith("Watcher: NOT ARMED"), out[:3])
        self.assertTrue(out[2].startswith("Notices: 1 unread"), out[:3])
        self.assertIn("NOTICE [report]", out[3])
        env = dict(self.env, BOARD_PROC="/proc")
        (self.agystate / "watcher.json").write_text(json.dumps({self.key: {
            "pid": os.getpid(), "pid_start": agy.proc_start_time(os.getpid()), "beat": time.time()}}))
        out = self.run_board("sweep", env=env).stdout.splitlines()
        self.assertTrue(out[1].startswith(f"Watcher: armed (pid {os.getpid()})"), out[:3])

    def test_wait_notice_has_no_quiet_exit_by_default_and_keeps_timeout(self):
        env = dict(os.environ, **self.env)
        env.update(BOARD_POLL="0.05", BOARD_WATCH_LOOK="0.1")
        for k in ("ANTIGRAVITY_AGENT", "ANTIGRAVITY_CONVERSATION_ID", "ANTIGRAVITY_ROOT_CONVERSATION_ID"):
            env.pop(k, None)
        proc = subprocess.Popen(
            [sys.executable, str(pathlib.Path(kit_board.__file__).resolve()),
             "--board", str(self.state / "BOARD.md"), "wait-notice"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=env,
        )
        try:
            time.sleep(0.4)
            self.assertIsNone(proc.poll(), "wait-notice without --timeout exited while quiet")
            self.report("DONE")
            out, err = proc.communicate(timeout=5)
            self.assertEqual(proc.returncode, 0, err)
            self.assertIn("NOTICE [report]", out)
            self.assertNotIn("no unacknowledged notices", out)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate(timeout=5)
        self.run_board("sends", "--ack", "--all", env=self.env)
        # Explicit --timeout still exits on quiet and refuses bad values.
        timed = self.run_board("wait-notice", "--timeout", "0.2", env=self.env).stdout
        self.assertIn("no unacknowledged notices within 0s", timed)
        bad = self.run_board("wait-notice", "--timeout", "0", ok=False, env=self.env)
        self.assertIn("--timeout takes a positive number of seconds", bad.stderr)

    def test_wait_notice_no_timeout_survives_past_3600s(self):
        """Virtual clock jumps past the old 3600s cap: wait-notice without --timeout keeps
        polling and exits only when a notice arrives (would have exited early under default 3600s)."""
        board_path = self.state / "BOARD.md"
        now = [1000.0]
        sleeps = []

        def fake_time():
            return now[0]

        def fake_sleep(secs):
            sleeps.append(secs)
            now[0] += 4000.0  # jump well past 3600s on the very first sleep
            if len(sleeps) == 3:  # after >12,000s simulated quiet, queue a notice
                self.report("DONE")

        out = []
        with mock.patch.dict(os.environ, self.env), \
                mock.patch.object(kit_board.time, "time", side_effect=fake_time), \
                mock.patch.object(kit_board.time, "sleep", side_effect=fake_sleep), \
                mock.patch.object(kit_board, "watch_look", lambda b, slow: None), \
                mock.patch("builtins.print", side_effect=lambda *a, **kw: out.append(" ".join(map(str, a)))):
            kit_board.agy_wait_notice(board_path, [])
        self.assertEqual(len(sleeps), 3)
        joined = "\n".join(out)
        self.assertIn("NOTICE [report]", joined)
        self.assertNotIn("no unacknowledged notices", joined)

    def test_live_prompt_logs_open_and_gone_and_sweep_notices_show_minutes(self):
        self.write_status(agent_state="tool_use", tool_confirmation_pending=True)
        out = self.run_board("wait-notice", "--timeout", "0.5", env=self.env).stdout
        self.assertIn("no unacknowledged notices", out)
        log_file = self.state / "log" / "orc-7.md"
        self.assertFalse(any("Permission prompt" in l for l in log_file.read_text().splitlines()))

        # Backdate prompt open by 4 minutes and arm watcher pid so sweep Notices shows it.
        data = json.loads((self.agystate / "watcher.json").read_text())
        data[self.key]["open"]["orc-7"][0] -= 245
        (self.agystate / "watcher.json").write_text(json.dumps(data))

        out = self.run_board("wait-notice", "--timeout", "10", env=self.env).stdout
        self.assertIn("NOTICE [prompt]", out)
        self.assertTrue(log_file.exists())
        open_lines = [l for l in log_file.read_text().splitlines() if "Permission prompt open" in l]
        self.assertEqual(len(open_lines), 1)
        self.assertIn("Herdr pane w9:p1", open_lines[0])
        self.assertIn("opened ", open_lines[0])
        # State repo must stay completely clean after watcher commit.
        self.assertEqual(subprocess.check_output(["git", "-C", str(self.state), "status", "--porcelain"]).strip(), b"")

        # While watcher is armed and prompt stays open, sweep Notices block lists it with waited minutes.
        data = json.loads((self.agystate / "watcher.json").read_text())
        data[self.key]["pid"] = os.getpid()
        data[self.key]["pid_start"] = agy.proc_start_time(os.getpid())
        data[self.key]["beat"] = time.time()
        (self.agystate / "watcher.json").write_text(json.dumps(data))
        env_proc = dict(self.env, BOARD_PROC="/proc")
        sweep_lines = self.run_board("sweep", env=env_proc).stdout.splitlines()
        self.assertTrue(sweep_lines[1].startswith(f"Watcher: armed (pid {os.getpid()})"), sweep_lines[:4])
        self.assertTrue(sweep_lines[2].startswith("Prompts open: orc-7 (Herdr pane w9:p1, 4m)"), sweep_lines[:4])

        # Ack notice, then clear the prompt: next wait-notice look logs the gone line once and commits cleanly.
        self.run_board("sends", "--ack", "--all", env=self.env)
        self.write_status(agent_state="idle", tool_confirmation_pending=False)
        out = self.run_board("wait-notice", "--timeout", "0.5", env=self.env).stdout
        self.assertIn("no unacknowledged notices", out)
        all_lines = [l for l in log_file.read_text().splitlines() if l.startswith("- ")]
        open_lines = [l for l in all_lines if "Permission prompt open" in l]
        gone_lines = [l for l in all_lines if "Permission prompt gone" in l]
        self.assertEqual(len(open_lines), 1)
        self.assertEqual(len(gone_lines), 1)
        self.assertIn("Herdr pane w9:p1", gone_lines[0])
        self.assertIn("open 4m", gone_lines[0])
        self.assertEqual(subprocess.check_output(["git", "-C", str(self.state), "status", "--porcelain"]).strip(), b"")


def _init_git_state(tmp_dir, board_body):
    """Create a real scratch git repo holding BOARD.md and LOCAL.md."""
    state = pathlib.Path(tmp_dir)
    board = state / "BOARD.md"
    board.write_text(board_body, encoding="utf-8")
    (state / "LOCAL.md").write_text("# Local\n", encoding="utf-8")
    git = ["git", "-C", str(state)]
    subprocess.run(git + ["init", "-q"], check=True)
    subprocess.run(git + ["config", "user.email", "test@example.com"], check=True)
    subprocess.run(git + ["config", "user.name", "Test User"], check=True)
    subprocess.run(git + ["add", "BOARD.md", "LOCAL.md"], check=True)
    subprocess.run(git + ["commit", "-q", "-m", "Init"], check=True)
    return board, git


    def test_recreated_inbox_of_equal_size_after_done_or_unlink_is_not_skipped(self):
        inbox_file = self.wt / "INBOX_orc-7.md"
        first_msg = "## 2026-12-10 10:00\nDONE task alpha.\n"
        second_msg = "## 2026-12-10 11:00\nDONE task bravo.\n"
        third_msg = "## 2026-12-10 12:00\nDONE task delta.\n"
        self.assertEqual(len(first_msg), len(second_msg))
        self.assertEqual(len(first_msg), len(third_msg))
        inbox_file.write_text(first_msg)
        ack1 = self.run_board("inbox", "--ack", env=self.env).stdout
        self.assertIn("DONE task alpha.", ack1)
        self.assertIn("No unread inbox entries.", self.run_board("inbox", "--ack", env=self.env).stdout)
        # 1. Unlink and write a brand-new file at a new inode with identical byte length: must be read!
        filler = self.wt / "hold_old_inode.tmp"
        os.link(str(inbox_file), str(filler))
        inbox_file.unlink()
        inbox_file.write_text(second_msg)
        filler.unlink()
        ack2 = self.run_board("inbox", "--ack", env=self.env).stdout
        self.assertIn("DONE task bravo.", ack2)
        # 2. Stop orc-7, remove its worktree, and run `board.py done`: cursor for the gone worktree
        # inbox is dropped, so a recreated worktree inbox of identical byte length is read from byte 0.
        self.gone()
        subprocess.run(["git", "-C", str(self.checkout), "worktree", "remove", "--force", str(self.wt)], check=True)
        self.run_board("done", "orc-7", "#7", "finished", env=self.env)
        self.wt.mkdir(parents=True)
        inbox_file.write_text(third_msg)
        ack3 = self.run_board("inbox", "--ack", env=self.env).stdout
        self.assertIn("DONE task delta.", ack3)

    def test_done_and_retire_preserve_cursors_for_surviving_inboxes(self):
        # Free-form worker `orc-notes` has no worktree; its inbox is `<state>/inbox/orc-notes.md`,
        # which stays on disk after `done` and `retire`.
        state_inbox = self.state / "inbox" / "orc-notes.md"
        state_inbox.parent.mkdir(parents=True, exist_ok=True)
        state_inbox.write_text(
            "## 2026-12-10 09:00\nDECISION Need go-ahead for step 1.\n\n"
            "## 2026-12-10 09:30\nDONE All steps complete.\n"
        )
        ack = self.run_board("inbox", "--ack", env=self.env).stdout
        self.assertIn("DECISION Need go-ahead", ack)
        self.assertIn("DONE All steps complete.", ack)
        self.run_board("done", "orc-notes", "none", "completed", env=self.env)
        self.assertIn("No unread inbox entries.", self.run_board("inbox", "--ack", env=self.env).stdout)
        w = self.run_board("wait-notice", "--inboxes", "--timeout", "0.5", env=self.env).stdout
        self.assertIn("no unacknowledged notices", w)
        # A subsequent report appended to the surviving file is still detected cleanly.
        with open(str(state_inbox), "a", encoding="utf-8") as fh:
            fh.write("\n## 2026-12-10 10:00\nDONE Follow-up note.\n")
        self.assertIn("DONE Follow-up note.", self.run_board("inbox", "--ack", env=self.env).stdout)

        # `done --force` on a row whose worktree inbox still exists also preserves its cursor,
        # and `retire` on a no-worktree row preserves `<state>/inbox/<row>.md`'s cursor too.
        self.gone()
        wt_inbox = self.wt / "INBOX_orc-7.md"
        wt_inbox.write_text("## 2026-12-10 10:15\nDECISION Keep worktree?\n")
        self.assertIn("DECISION Keep worktree?", self.run_board("inbox", "--ack", env=self.env).stdout)
        self.run_board("done", "orc-7", "#7", "kept", "--force", env=self.env)
        self.assertIn("No unread inbox entries.", self.run_board("inbox", "--ack", env=self.env).stdout)

        self.run_board("row", "orc-free", "kind=free-form", "worktree=none", "state=stopped", env=self.env)
        free_inbox = self.state / "inbox" / "orc-free.md"
        free_inbox.write_text("## 2026-12-10 10:20\nDONE Free-form report.\n")
        self.assertIn("DONE Free-form report.", self.run_board("inbox", "--ack", env=self.env).stdout)
        ret_env = dict(self.env, BOARD_CLAUDE=f"{sys.executable} {self.root / 'fake_claude.py'} {self.listed}")
        self.run_board("retire", "orc-free", "--to", str(self.root / "retired_free"), env=ret_env)
        self.assertIn("No unread inbox entries.", self.run_board("inbox", "--ack", env=self.env).stdout)


class TestPromptLogging(unittest.TestCase):
    """Watcher prompt open/gone logging, git-commit safety, rollback, locking, and sweep Notices."""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.state_dir = self.tmp / "state"
        self.state_dir.mkdir()
        self.board, self.git = _init_git_state(
            self.state_dir,
            board_text([
                ("scope-a-agy", "k", "running", "—"),
                ("scope-b-cop", "k", "running", "—"),
                ("scope-c-cld", "k", "running", "—"),
            ]),
        )
        self.agystate = self.tmp / "agystate"
        self.env_patch = mock.patch.dict(os.environ, {
            "BOARD_AGY_STATE": str(self.agystate),
            "HERDR_ENV": "",
            "BOARD_PROC": "/proc",
        })
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        self.state = {"open": {}, "prompt_logged": {}, "idle": {}, "said": {}}
        self.t = 1765980000.0  # deterministic epoch

    def git_status(self):
        return subprocess.check_output(self.git + ["status", "--porcelain"]).decode("utf-8").strip()

    def git_log_subjects(self):
        return subprocess.check_output(self.git + ["log", "--format=%s"]).decode("utf-8").splitlines()

    def test_open_and_gone_pair_once_per_prompt_across_all_worker_kinds(self):
        shown = {
            "scope-a-agy": ("Herdr pane w1:p2", None),
            "scope-b-cop": ("Herdr pane w2:p3", None),
            "scope-c-cld": ("`claude attach abcd1234`", 100.0),
        }
        # Before PROMPT_AFTER: tracked in open with where, nothing logged yet.
        kit_board.apply_prompts(self.board, self.state, shown, set(), self.t)
        self.assertEqual(self.state["open"]["scope-a-agy"], [self.t, None, "Herdr pane w1:p2"])
        self.assertEqual(self.state["open"]["scope-b-cop"], [self.t, None, "Herdr pane w2:p3"])
        self.assertEqual(self.state["open"]["scope-c-cld"], [self.t, 100.0, "`claude attach abcd1234`"])
        self.assertFalse((self.state_dir / "log").exists())

        # At +61s: notice raised, exactly one open line per worker committed silently.
        err = io.StringIO()
        with mock.patch("sys.stderr", err):
            kit_board.apply_prompts(self.board, self.state, shown, set(), self.t + 61)
        self.assertEqual(err.getvalue(), "")
        self.assertEqual(self.git_status(), "")

        # Repeated looks while still open write nothing more.
        kit_board.apply_prompts(self.board, self.state, shown, set(), self.t + 120)
        kit_board.apply_prompts(self.board, self.state, shown, set(), self.t + 180)
        # Unread look must not close the prompt.
        kit_board.apply_prompts(self.board, self.state, {}, set(shown), self.t + 200)
        for w in shown:
            lines = [l for l in (self.state_dir / "log" / f"{w}.md").read_text().splitlines() if l.startswith("- ")]
            self.assertEqual(len(lines), 1, w)

        # Prompt gone at +305s: exactly one gone line with duration 5m 05s, committed cleanly.
        err = io.StringIO()
        with mock.patch("sys.stderr", err):
            kit_board.apply_prompts(self.board, self.state, {}, set(), self.t + 305)
        self.assertEqual(err.getvalue(), "")
        self.assertEqual(self.git_status(), "")
        self.assertEqual(self.state["open"], {})
        self.assertEqual(self.state["prompt_logged"], {})

        for w, (where, _) in shown.items():
            lines = [l for l in (self.state_dir / "log" / f"{w}.md").read_text().splitlines() if l.startswith("- ")]
            self.assertEqual(len(lines), 2, w)
            self.assertIn("Permission prompt open", lines[0])
            self.assertIn(where, lines[0])
            self.assertIn("opened ", lines[0])
            self.assertIn("Permission prompt gone", lines[1])
            self.assertIn(where, lines[1])
            self.assertIn("open 5m 05s", lines[1])
        subjects = self.git_log_subjects()
        self.assertIn("Board: scope-a-agy prompt open", subjects)
        self.assertIn("Board: scope-a-agy prompt gone", subjects)
        self.assertIn("Board: scope-c-cld prompt gone", subjects)

    def test_short_prompt_under_a_minute_writes_no_log_lines(self):
        a = {"scope-a-agy": ("Herdr pane w1:p2", None)}
        kit_board.apply_prompts(self.board, self.state, a, set(), self.t)
        kit_board.apply_prompts(self.board, self.state, a, set(), self.t + 30)
        kit_board.apply_prompts(self.board, self.state, {}, set(), self.t + 45)
        self.assertFalse((self.state_dir / "log").exists())
        self.assertEqual(self.git_status(), "")

    def test_claude_token_change_closes_old_prompt_before_opening_new_one(self):
        kit_board.apply_prompts(self.board, self.state, {"scope-c-cld": ("`claude attach c1`", 100.0)}, set(), self.t)
        kit_board.apply_prompts(self.board, self.state, {"scope-c-cld": ("`claude attach c1`", 100.0)}, set(), self.t + 61)
        # New token at +90s closes prompt 1 (1m 30s) and opens prompt 2 without logging prompt 2 yet.
        kit_board.apply_prompts(self.board, self.state, {"scope-c-cld": ("`claude attach c1`", 150.0)}, set(), self.t + 90)
        log_path = self.state_dir / "log" / "scope-c-cld.md"
        lines = [l for l in log_path.read_text().splitlines() if l.startswith("- ")]
        self.assertEqual(len(lines), 2)
        self.assertIn("Permission prompt open", lines[0])
        self.assertIn("Permission prompt gone", lines[1])
        self.assertIn("open 1m 30s", lines[1])
        # Prompt 2 crosses 60s at +155s, then closes at +215s (2m 05s).
        kit_board.apply_prompts(self.board, self.state, {"scope-c-cld": ("`claude attach c1`", 150.0)}, set(), self.t + 155)
        kit_board.apply_prompts(self.board, self.state, {}, set(), self.t + 215)
        lines = [l for l in log_path.read_text().splitlines() if l.startswith("- ")]
        self.assertEqual(len(lines), 4)
        self.assertIn("Permission prompt open", lines[2])
        self.assertIn("Permission prompt gone", lines[3])
        self.assertIn("open 2m 05s", lines[3])
        self.assertEqual(self.git_status(), "")

    def test_dirty_log_file_skipped_and_commit_failure_rolls_back_cleanly(self):
        # 1. Dirty log/scope-a-agy.md: watcher skips modifying it, preserves content, queues notice
        #    and retains pending open event; when prompt closes and dirty file clears, both open &
        #    gone flush in order with original timestamps and no duplicate notice.
        log_dir = self.state_dir / "log"
        log_dir.mkdir()
        dirty = log_dir / "scope-a-agy.md"
        dirty.write_text("# scope-a-agy\n\n- uncommitted hand note\n")
        a = {"scope-a-agy": ("Herdr pane w1:p2", None)}
        kit_board.apply_prompts(self.board, self.state, a, set(), self.t)
        err = io.StringIO()
        with mock.patch("sys.stderr", err):
            kit_board.apply_prompts(self.board, self.state, a, set(), self.t + 61)
        self.assertIn("uncommitted changes", err.getvalue())
        self.assertEqual(dirty.read_text(), "# scope-a-agy\n\n- uncommitted hand note\n")
        self.assertEqual(len(self.state["prompt_pending"]), 1)
        self.assertEqual(len(agy.read_sends(self.board)), 1)
        # Prompt closes while still dirty -> gone queues behind pending open, neither writes yet.
        err = io.StringIO()
        with mock.patch("sys.stderr", err):
            kit_board.apply_prompts(self.board, self.state, {}, set(), self.t + 185)
        self.assertEqual(dirty.read_text(), "# scope-a-agy\n\n- uncommitted hand note\n")
        self.assertEqual([ev[0] for ev in self.state["prompt_pending"]], ["open", "gone"])
        # Once dirty file is cleared, next look flushes both open & gone in order with original times.
        dirty.unlink()
        log_dir.rmdir()
        kit_board.apply_prompts(self.board, self.state, {}, set(), self.t + 240)
        self.assertEqual(self.state["prompt_pending"], [])
        self.assertEqual(self.git_status(), "")
        self.assertEqual(len(agy.read_sends(self.board)), 1)  # no duplicate notice
        flushed = [l for l in dirty.read_text().splitlines() if l.startswith("- ")]
        self.assertEqual(len(flushed), 2)
        self.assertIn("Permission prompt open", flushed[0])
        self.assertIn("Permission prompt gone", flushed[1])
        self.assertIn("open 3m 05s", flushed[1])  # preserved original 185s duration, not 240s!

        # 2. Staged BOARD.md edit stays untouched while watcher commits ONLY log/scope-b-cop.md.
        orig_board = self.board.read_text()
        self.board.write_text(orig_board + "\n<!-- staged edit -->\n")
        subprocess.run(self.git + ["add", "BOARD.md"], check=True)
        b = {"scope-b-cop": ("Herdr pane w2:p3", None)}
        kit_board.apply_prompts(self.board, self.state, b, set(), self.t + 300)
        kit_board.apply_prompts(self.board, self.state, b, set(), self.t + 365)
        self.assertEqual(self.git_status(), "M  BOARD.md")
        self.assertTrue((self.state_dir / "log" / "scope-b-cop.md").exists())
        subprocess.run(self.git + ["reset", "-q", "HEAD", "--", "BOARD.md"], check=True)
        self.board.write_text(orig_board)
        self.assertEqual(self.git_status(), "")

        # 3. Failing pre-commit hook: rollback leaves state repo 100% clean for both new & existing logs,
        #    and retries flush cleanly once the hook is removed.
        hook = self.state_dir / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        try:
            bc = {"scope-b-cop": b["scope-b-cop"], "scope-c-cld": ("`claude attach c1`", 200.0)}
            kit_board.apply_prompts(self.board, self.state, bc, set(), self.t + 400)
            err = io.StringIO()
            with mock.patch("sys.stderr", err):
                kit_board.apply_prompts(self.board, self.state, bc, set(), self.t + 465)
            self.assertIn("could not commit prompt log", err.getvalue())
            self.assertFalse((self.state_dir / "log" / "scope-c-cld.md").exists())
            self.assertEqual(self.git_status(), "")
            before_b = (self.state_dir / "log" / "scope-b-cop.md").read_bytes()
            err = io.StringIO()
            with mock.patch("sys.stderr", err):
                kit_board.apply_prompts(self.board, self.state, {"scope-c-cld": bc["scope-c-cld"]}, set(), self.t + 500)
            self.assertIn("could not commit prompt log", err.getvalue())
            self.assertEqual((self.state_dir / "log" / "scope-b-cop.md").read_bytes(), before_b)
            self.assertEqual(self.git_status(), "")
        finally:
            hook.unlink()
        # Removing the failing hook lets queued open (scope-c-cld) and gone (scope-b-cop) flush cleanly.
        kit_board.apply_prompts(self.board, self.state, {"scope-c-cld": ("`claude attach c1`", 200.0)}, set(), self.t + 520)
        self.assertEqual(self.state["prompt_pending"], [])
        self.assertEqual(self.git_status(), "")
        self.assertIn("Permission prompt open", (self.state_dir / "log" / "scope-c-cld.md").read_text())
        self.assertIn("Permission prompt gone", (self.state_dir / "log" / "scope-b-cop.md").read_text())

    def test_slow_pre_commit_and_post_commit_hooks_and_held_index_lock(self):
        # 1. Slow pre-commit hook times out -> SIGTERM cleans up index.lock, rollback leaves repo clean.
        pre_hook = self.state_dir / ".git" / "hooks" / "pre-commit"
        pre_hook.write_text("#!/bin/sh\nsleep 10\n")
        pre_hook.chmod(0o755)
        try:
            with mock.patch.dict(os.environ, {"BOARD_GIT_TIMEOUT": "0.5", "BOARD_GIT_GRACE": "2.0"}):
                err = io.StringIO()
                with mock.patch("sys.stderr", err):
                    ok = kit_board._log_prompt_open(self.board, "scope-a-agy", self.t, "Herdr pane w1:p2", self.t + 61)
                self.assertFalse(ok)
                self.assertIn("could not commit prompt log", err.getvalue())
        finally:
            pre_hook.unlink()
        self.assertFalse((self.state_dir / ".git" / "index.lock").exists())
        self.assertFalse((self.state_dir / "log" / "scope-a-agy.md").exists())
        self.assertEqual(self.git_status(), "")

        # 2. Slow post-commit hook times out AFTER HEAD advanced -> verified as success, NOT rolled back!
        post_hook = self.state_dir / ".git" / "hooks" / "post-commit"
        post_hook.write_text("#!/bin/sh\nsleep 10\n")
        post_hook.chmod(0o755)
        try:
            with mock.patch.dict(os.environ, {"BOARD_GIT_TIMEOUT": "0.5", "BOARD_GIT_GRACE": "2.0"}):
                err = io.StringIO()
                with mock.patch("sys.stderr", err):
                    ok = kit_board._log_prompt_open(self.board, "scope-a-agy", self.t, "Herdr pane w1:p2", self.t + 61)
                self.assertTrue(ok, err.getvalue())
        finally:
            post_hook.unlink()
        self.assertEqual(self.git_status(), "")
        self.assertIn("Permission prompt open", (self.state_dir / "log" / "scope-a-agy.md").read_text())

        # 3. Held external index.lock -> commit fails cleanly after retries, working tree stays clean.
        idx_lock = self.state_dir / ".git" / "index.lock"
        idx_lock.write_text("locked")
        try:
            before = (self.state_dir / "log" / "scope-a-agy.md").read_bytes()
            err = io.StringIO()
            with mock.patch("sys.stderr", err), mock.patch.object(kit_board.time, "sleep", lambda _: None):
                ok = kit_board._log_prompt_gone(self.board, "scope-a-agy", self.t, "Herdr pane w1:p2", self.t + 180)
            self.assertFalse(ok)
            self.assertEqual((self.state_dir / "log" / "scope-a-agy.md").read_bytes(), before)
            self.assertEqual(self.git_status(), "")
        finally:
            idx_lock.unlink()
        # Once lock clears, retry commits cleanly.
        self.assertTrue(kit_board._log_prompt_gone(self.board, "scope-a-agy", self.t, "Herdr pane w1:p2", self.t + 180))
        self.assertEqual(self.git_status(), "")

    def test_save_watcher_state_failure_after_commit_does_not_duplicate_log_lines(self):
        # 1. Phase-1 save_watcher_state failure (before side effects): ZERO notices and ZERO commits!
        kit_board.save_watcher_state(self.board, {
            "open": {"scope-a-agy": [self.t, None, "Herdr pane w1:p2"]},
            "open_unread": [], "prompt_logged": {}, "prompt_pending": [], "idle": {}, "said": {},
        })
        real_save = kit_board.save_watcher_state
        with mock.patch.object(kit_board, "prompts_now", lambda lines: ({"scope-a-agy": ("Herdr pane w1:p2", None)}, set())), \
                mock.patch.object(kit_board.time, "time", lambda: self.t + 65), \
                mock.patch.object(kit_board, "save_watcher_state", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                kit_board.watch_look(self.board, slow=False)
        self.assertEqual(agy.read_sends(self.board), [])
        self.assertFalse((self.state_dir / "log" / "scope-a-agy.md").exists())

        # 2. Phase-2 save_watcher_state failure (AFTER open committed, BEFORE state updated), AND
        #    prompt disappears before recovery look: ZERO duplicate notices, ZERO duplicate open,
        #    AND gone line still written (no orphaned open)!
        calls = [0]

        def fail_second_save(board, state):
            calls[0] += 1
            if calls[0] == 2:
                raise OSError("simulated phase-2 save failure")
            return real_save(board, state)

        with mock.patch.object(kit_board, "prompts_now", lambda lines: ({"scope-a-agy": ("Herdr pane w1:p2", None)}, set())), \
                mock.patch.object(kit_board.time, "time", lambda: self.t + 65), \
                mock.patch.object(kit_board, "save_watcher_state", side_effect=fail_second_save):
            with self.assertRaises(OSError):
                kit_board.watch_look(self.board, slow=False)
        log_path = self.state_dir / "log" / "scope-a-agy.md"
        self.assertEqual(len(agy.read_sends(self.board)), 1)
        self.assertEqual(sum(1 for l in log_path.read_text().splitlines() if "Permission prompt open" in l), 1)
        # Prompt is ALREADY GONE on the recovery look: no duplicate open, no duplicate notice, gone IS written!
        with mock.patch.object(kit_board, "prompts_now", lambda lines: ({}, set())), \
                mock.patch.object(kit_board.time, "time", lambda: self.t + 190), \
                mock.patch.object(kit_board, "save_watcher_state", side_effect=real_save):
            kit_board.watch_look(self.board, slow=False)
        self.assertEqual(len(agy.read_sends(self.board)), 1)
        lines = [l for l in log_path.read_text().splitlines() if l.startswith("- ")]
        self.assertEqual(sum(1 for l in lines if "Permission prompt open" in l), 1)
        self.assertEqual(sum(1 for l in lines if "Permission prompt gone" in l), 1)

        # 3. Replay of a queued [open, gone] pair after BOTH commit and phase-2 save fails: ZERO duplicates!
        t2 = self.t + 500
        kit_board.save_watcher_state(self.board, {
            "open": {}, "open_unread": [], "prompt_logged": {},
            "prompt_pending": [
                ["open", "scope-b-cop", t2, t2 + 61, "Herdr pane w2:p3"],
                ["gone", "scope-b-cop", t2, t2 + 185, "Herdr pane w2:p3"],
            ],
            "idle": {}, "said": {},
        })
        calls[0] = 0
        with mock.patch.object(kit_board, "prompts_now", lambda lines: ({}, set())), \
                mock.patch.object(kit_board.time, "time", lambda: t2 + 200), \
                mock.patch.object(kit_board, "save_watcher_state", side_effect=fail_second_save):
            with self.assertRaises(OSError):
                kit_board.watch_look(self.board, slow=False)
        log_b = self.state_dir / "log" / "scope-b-cop.md"
        self.assertEqual(sum(1 for l in log_b.read_text().splitlines() if "Permission prompt open" in l), 1)
        self.assertEqual(sum(1 for l in log_b.read_text().splitlines() if "Permission prompt gone" in l), 1)
        # Replay the same queued pair on recovery look -> both recognized idempotently, ZERO duplicates!
        with mock.patch.object(kit_board, "prompts_now", lambda lines: ({}, set())), \
                mock.patch.object(kit_board.time, "time", lambda: t2 + 260), \
                mock.patch.object(kit_board, "save_watcher_state", side_effect=real_save):
            kit_board.watch_look(self.board, slow=False)
        self.assertEqual(sum(1 for l in log_b.read_text().splitlines() if "Permission prompt open" in l), 1)
        self.assertEqual(sum(1 for l in log_b.read_text().splitlines() if "Permission prompt gone" in l), 1)
        self.assertEqual(kit_board.watcher_state(self.board)["prompt_pending"], [])
        self.assertEqual(self.git_status(), "")

    def test_keyboard_interrupt_and_git_discovery_error_and_atomic_mode_preservation(self):
        # 1. KeyboardInterrupt during a slow pre-commit hook terminates & reaps git before rollback.
        pre_hook = self.state_dir / ".git" / "hooks" / "pre-commit"
        pre_hook.write_text("#!/bin/sh\nsleep 10\n")
        pre_hook.chmod(0o755)
        real_popen = subprocess.Popen
        spawned = []

        def interrupting_popen(cmd, *a, **kw):
            p = real_popen(cmd, *a, **kw)
            if "commit" in cmd:
                spawned.append(p)
                orig_comm = p.communicate

                def comm_raise(*ca, **ckw):
                    time.sleep(0.15)
                    raise KeyboardInterrupt()

                p.communicate = comm_raise
                # Restore real communicate after the first call so _terminate_proc_group can reap.
                def comm_once(*ca, **ckw):
                    p.communicate = orig_comm
                    return comm_raise(*ca, **ckw)

                p.communicate = comm_once
            return p

        try:
            with mock.patch.object(kit_board.subprocess, "Popen", side_effect=interrupting_popen):
                with self.assertRaises(KeyboardInterrupt):
                    kit_board._log_prompt_open(self.board, "scope-a-agy", self.t, "Herdr pane w1:p2", self.t + 61)
        finally:
            pre_hook.unlink()
        self.assertTrue(spawned)
        self.assertIsNotNone(spawned[0].poll(), "git commit process was left running after KeyboardInterrupt")
        self.assertFalse((self.state_dir / ".git" / "index.lock").exists())
        self.assertFalse((self.state_dir / "log" / "scope-a-agy.md").exists())
        self.assertEqual(self.git_status(), "")

        # 2. Git discovery error (not "not a git repository") fails closed instead of appending unlocked.
        sub = self.tmp / "mystery_board"
        sub.mkdir()
        mboard = sub / "BOARD.md"
        mboard.write_text(board_text([("scope-a-agy", "k", "running", "—")]), encoding="utf-8")
        fake_err = subprocess.CompletedProcess(["git"], 128, "", "fatal: detected dubious ownership\n")
        with mock.patch.object(kit_board.subprocess, "run", return_value=fake_err):
            self.assertEqual(kit_board._board_git_info(mboard)["status"], "error")
            err = io.StringIO()
            with mock.patch("sys.stderr", err):
                ok = kit_board._log_prompt_open(mboard, "scope-a-agy", self.t, "Herdr pane w1:p2", self.t + 61)
            self.assertFalse(ok)
            self.assertFalse((sub / "log").exists())

        # 3. Atomic write preserves restrictive file permissions (0600) and follows symlinks.
        priv = self.tmp / "private.md"
        priv.write_text("old\n", encoding="utf-8")
        priv.chmod(0o600)
        kit_board._atomic_write_text(priv, "new\n")
        self.assertEqual(stat.S_IMODE(priv.stat().st_mode), 0o600)
        self.assertEqual(priv.read_text(encoding="utf-8"), "new\n")
        target = self.tmp / "real_board.md"
        target.write_text("v1\n", encoding="utf-8")
        link = self.tmp / "link_board.md"
        link.symlink_to(target)
        kit_board._atomic_write_text(link, "v2\n")
        self.assertTrue(link.is_symlink())
        self.assertEqual(target.read_text(encoding="utf-8"), "v2\n")

        # 4. watch_lock fails closed on flock OSError.
        with mock.patch.object(kit_board.fcntl, "flock", side_effect=OSError("no lock")):
            with self.assertRaises(OSError):
                kit_board.watch_lock()

    def test_parent_repo_subfolder_and_worktree_gitfile_layouts(self):
        # 1. Tracked state/BOARD.md in a subfolder of an enclosing git repo -> commits cleanly inside enclosing repo.
        parent = self.tmp / "parent_repo"
        sub = parent / "state"
        sub.mkdir(parents=True)
        sub_board = sub / "BOARD.md"
        sub_board.write_text(board_text([("scope-a-agy", "k", "running", "—")]), encoding="utf-8")
        pgit = ["git", "-C", str(parent)]
        subprocess.run(pgit + ["init", "-q"], check=True)
        subprocess.run(pgit + ["config", "user.email", "test@example.com"], check=True)
        subprocess.run(pgit + ["config", "user.name", "Test User"], check=True)
        subprocess.run(pgit + ["add", "state/BOARD.md"], check=True)
        subprocess.run(pgit + ["commit", "-q", "-m", "Init sub"], check=True)
        self.assertTrue(kit_board._log_prompt_open(sub_board, "scope-a-agy", self.t, "Herdr pane w1:p2", self.t + 61))
        self.assertEqual(subprocess.check_output(pgit + ["status", "--porcelain"]).strip(), b"")
        self.assertIn("Permission prompt open", (sub / "log" / "scope-a-agy.md").read_text())

        # 2. Untracked scratch/BOARD.md inside the same enclosing repo -> skipped safely, parent repo stays clean!
        untracked_dir = parent / "scratch"
        untracked_dir.mkdir()
        untracked_board = untracked_dir / "BOARD.md"
        untracked_board.write_text(board_text([("scope-a-agy", "k", "running", "—")]), encoding="utf-8")
        err = io.StringIO()
        with mock.patch("sys.stderr", err):
            ok = kit_board._log_prompt_open(untracked_board, "scope-a-agy", self.t, "Herdr pane w1:p2", self.t + 61)
        self.assertFalse(ok)
        self.assertIn("untracked inside an enclosing git repository", err.getvalue())
        self.assertFalse((untracked_dir / "log").exists())

        # 3. Linked git worktree (.git gitfile + commondir) -> commits cleanly under common-dir lock.
        wt_dir = self.tmp / "wt_state"
        subprocess.run(self.git + ["worktree", "add", "-q", "-b", "wt-branch", str(wt_dir)], check=True)
        wt_board = wt_dir / "BOARD.md"
        self.assertTrue((wt_dir / ".git").is_file())
        self.assertTrue(kit_board._log_prompt_open(wt_board, "scope-a-agy", self.t, "Herdr pane w1:p2", self.t + 61))
        self.assertEqual(subprocess.check_output(["git", "-C", str(wt_dir), "status", "--porcelain"]).strip(), b"")

    def test_commit_lock_fails_closed_and_check_falls_back_read_only(self):
        # flock OSError must fail closed (never write unlocked).
        with mock.patch.object(kit_board.fcntl, "flock", side_effect=OSError("no locks")):
            with self.assertRaises(OSError):
                with kit_board.board_commit_lock(self.board):
                    pass
            err = io.StringIO()
            with mock.patch("sys.stderr", err):
                ok = kit_board._log_prompt_open(self.board, "scope-a-agy", self.t, "Herdr pane w1:p2", self.t + 61)
            self.assertFalse(ok)
            self.assertFalse((self.state_dir / "log").exists())
            # Read-only status check (`board.py check`) still succeeds when locking fails.
            self.assertEqual(kit_board.board_status_porcelain(self.board, self.git, read_only=True).strip(), b"")

    def test_outside_herdr_marks_herdr_rows_unread_no_false_gone(self):
        btext = (
            "# Board\n\n## Waiting on owner\n\n| # | Session | Question | Asked |\n|---|---|---|---|\n\n"
            "## Active\n\n" + HEADER + "\n|" + "---|" * 13 + "\n"
            "| scope-a-agy | k | agy gemini-4-neon | — | — | — | running | — | — | — | — | — | — |\n\n"
            "## Watching\n\n"
        )
        lines = btext.splitlines()
        with mock.patch.dict(kit_board.AGY, {"on": True}), mock.patch.dict(os.environ, {"HERDR_ENV": ""}):
            shown, unread = kit_board.prompts_now(lines)
        self.assertEqual(shown, {})
        self.assertIn("scope-a-agy", unread)
        # Applying with unread must keep an open logged prompt intact (no false gone line).
        st = {
            "open": {"scope-a-agy": [self.t, None, "Herdr pane w1:p2"]},
            "prompt_logged": {"scope-a-agy": [self.t, "Herdr pane w1:p2"]},
            "prompt_pending": [], "idle": {}, "said": {f"prompt:scope-a-agy:{self.t:.3f}": self.t + 61},
        }
        kit_board.apply_prompts(self.board, st, shown, unread, self.t + 120)
        self.assertIn("scope-a-agy", st["open"])
        self.assertIn("scope-a-agy", st["prompt_logged"])
        self.assertEqual(st["prompt_pending"], [])
        self.assertEqual(st["open_unread"], ["scope-a-agy"])
        # Sweep suppresses unverified open_unread prompts from `Prompts open:` and names them separately.
        st.update(pid=os.getpid(), pid_start=agy.proc_start_time(os.getpid()), beat=self.t + 120)
        kit_board.save_watcher_state(self.board, st)
        wlines = kit_board.watcher_status_lines(self.board, now_epoch=self.t + 120)
        self.assertFalse(any(l.startswith("Prompts open:") for l in wlines))
        self.assertIn("Prompts unread (source not checked): scope-a-agy", wlines)

    def test_concurrent_watcher_log_commit_and_board_edits_do_not_race(self):
        errors = []
        board_py = str(pathlib.Path(kit_board.__file__).resolve())
        env = dict(os.environ, BOARD_AGY_STATE=str(self.agystate), HERDR_ENV="")
        apply_json = self.tmp / "apply.json"

        def watcher_worker():
            try:
                st = {"open": {}, "prompt_logged": {}, "prompt_pending": [], "idle": {}, "said": {}}
                for i in range(6):
                    base = self.t + i * 200
                    # Also read BOARD.md concurrently as watch_look does while commit() atomically replaces it.
                    btxt = self.board.read_text(encoding="utf-8")
                    if "scope-a-agy" not in btxt:
                        errors.append(("watch_read", "partial BOARD.md read"))
                    shown = {"scope-a-agy": ("Herdr pane w1:p2", None)}
                    kit_board.apply_prompts(self.board, st, shown, set(), base)
                    kit_board.apply_prompts(self.board, st, shown, set(), base + 65)
                    kit_board.apply_prompts(self.board, st, {}, set(), base + 125)
            except BaseException as exc:
                errors.append(("watcher_worker", repr(exc)))

        def board_editor():
            try:
                for i in range(6):
                    apply_json.write_text(json.dumps([
                        {"op": "row", "session": "scope-b-cop", "waits": f"apply-{i}"},
                        {"op": "note", "worker": "scope-a-agy", "text": f"Apply note {i}"},
                    ]), encoding="utf-8")
                    for cmd in (
                        ["note", "scope-a-agy", f"Orchestrator note {i}"],
                        ["apply", str(apply_json)],
                        ["check"],
                    ):
                        r = subprocess.run(
                            [sys.executable, board_py, "--board", str(self.board)] + cmd,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            universal_newlines=True, env=env,
                        )
                        if r.returncode != 0:
                            errors.append((cmd, r.returncode, r.stdout, r.stderr))
                    # Also exercise background agy_log_commit contention on the same log file.
                    kit_board.agy_log_commit(
                        self.board, self.git, "scope-a-agy", f"Send log {i}", f"Board: scope-a-agy send {i}"
                    )
            except BaseException as exc:
                errors.append(("board_editor", repr(exc)))

        t1 = threading.Thread(target=watcher_worker)
        t2 = threading.Thread(target=board_editor)
        t1.start()
        t2.start()
        t1.join(timeout=45)
        t2.join(timeout=45)
        self.assertFalse(t1.is_alive(), "watcher_worker hung")
        self.assertFalse(t2.is_alive(), "board_editor hung")
        self.assertEqual(errors, [])
        self.assertEqual(self.git_status(), "")
        log_lines = (self.state_dir / "log" / "scope-a-agy.md").read_text().splitlines()
        self.assertEqual(sum(1 for l in log_lines if "Permission prompt open" in l), 6)
        self.assertEqual(sum(1 for l in log_lines if "Permission prompt gone" in l), 6)
        self.assertEqual(sum(1 for l in log_lines if "Orchestrator note" in l), 6)
        self.assertEqual(sum(1 for l in log_lines if "Apply note" in l), 6)
        self.assertEqual(sum(1 for l in log_lines if "Send log" in l), 6)

    def test_watcher_state_backward_compat_and_validation(self):
        kit_board.save_watcher_state(self.board, {
            "open": {
                "legacy": [100.0, 50.0],
                "modern": [200.0, None, "Herdr pane w1:p2"],
                "bad_where": [300.0, None, 12345],
                "bad_len": [400.0, None, "x", "extra"],
            },
            "prompt_logged": {
                "good": [100.0, "Herdr pane w1:p2"],
                "good_none": [100.0, None],
                "bad_ts": [float("nan"), "x"],
                "bad_loc": [100.0, 99],
            },
            "idle": {},
            "said": {},
        })
        st = kit_board.watcher_state(self.board)
        self.assertEqual(st["open"], {
            "legacy": [100.0, 50.0],
            "modern": [200.0, None, "Herdr pane w1:p2"],
        })
        self.assertEqual(st["prompt_logged"], {
            "good": [100.0, "Herdr pane w1:p2"],
            "good_none": [100.0, None],
        })
        # Upgrading a legacy 2-element open entry preserves its opening timestamp and fills where.
        kit_board.apply_prompts(self.board, st, {"legacy": ("`claude attach l1`", 50.0)}, set(), 120.0)
        self.assertEqual(st["open"]["legacy"], [100.0, 50.0, "`claude attach l1`"])

    def test_watcher_prompts_line_and_sweep_notices_block(self):
        now_ep = time.time()
        pid = os.getpid()
        pstart = agy.proc_start_time(pid)
        # Armed watcher with 2 open prompts (Claude-only board: AGY/COPILOT off).
        kit_board.save_watcher_state(self.board, {
            "pid": pid, "pid_start": pstart, "beat": now_ep,
            "open": {
                "orc-c-cld": [now_ep - 95, 100.0, "`claude attach abcd1234`"],
                "orc-a-agy": [now_ep - 260, None, "Herdr pane w1:p2"],
            },
            "prompt_logged": {}, "idle": {}, "said": {},
        })
        pline = kit_board.watcher_prompts_line(self.board, now_epoch=now_ep)
        self.assertEqual(
            pline,
            "Prompts open: orc-a-agy (Herdr pane w1:p2, 4m); orc-c-cld (`claude attach abcd1234`, 1m)",
        )
        # Run `board.py sweep` on a Claude-only board (no agy/copilot switches, no sends): Notices block includes Prompts open.
        board_py = str(pathlib.Path(kit_board.__file__).resolve())
        env = dict(os.environ, BOARD_AGY_STATE=str(self.agystate), HERDR_ENV="", BOARD_PROC="/proc")
        for k in ("ANTIGRAVITY_AGENT", "ANTIGRAVITY_CONVERSATION_ID", "ANTIGRAVITY_ROOT_CONVERSATION_ID"):
            env.pop(k, None)
        out = subprocess.check_output(
            [sys.executable, board_py, "--board", str(self.board), "sweep"],
            env=env, universal_newlines=True,
        ).splitlines()
        self.assertTrue(out[1].startswith(f"Watcher: armed (pid {pid})"), out[:4])
        self.assertIn("Prompts open: orc-a-agy (Herdr pane w1:p2, 4m)", out[2])
        self.assertIn("orc-c-cld (`claude attach abcd1234`, 1m)", out[2])

        # Stale watcher (old beat) must NOT report stale prompts in Notices block.
        kit_board.save_watcher_state(self.board, {
            "pid": pid, "pid_start": pstart, "beat": now_ep - 600,
            "open": {"orc-a-agy": [now_ep - 700, None, "Herdr pane w1:p2"]},
            "prompt_logged": {}, "idle": {}, "said": {},
        })
        self.assertIsNone(kit_board.watcher_prompts_line(self.board, now_epoch=now_ep))
        out_stale = subprocess.check_output(
            [sys.executable, board_py, "--board", str(self.board), "sweep"],
            env=env, universal_newlines=True,
        ).splitlines()
        self.assertTrue(out_stale[1].startswith("Watcher: NOT ARMED"), out_stale[:4])
        self.assertFalse(any(l.startswith("Prompts open:") for l in out_stale))

    def test_failed_notice_write_retries_durably_without_duplicates(self):
        # If write_notice fails after watcher.json records `said`, `notice_pending` retains the
        # stable notice_id and the next watch_look writes it once without losing or duplicating it.
        t0 = 1700000000.0
        with mock.patch.object(kit_board, "prompts_now", return_value=({"orc-7": ("Herdr pane w1:p1", None)}, set())), \
             mock.patch.object(kit_board, "herdr_notify"), \
             mock.patch.object(kit_board, "_flush_prompt_pending"):
            with mock.patch.object(kit_board.time, "time", return_value=t0):
                kit_board.watch_look(self.board, slow=False)
            with mock.patch.object(kit_board.time, "time", return_value=t0 + kit_board.PROMPT_AFTER + 5), \
                 mock.patch.object(kit_board, "write_notice", side_effect=OSError("disk full")):
                kit_board.watch_look(self.board, slow=False)
            st1 = kit_board.watcher_state(self.board)
            self.assertEqual(len(st1["notice_pending"]), 1)
            self.assertEqual(agy.read_sends(str(self.board.resolve())), [])
            with mock.patch.object(kit_board.time, "time", return_value=t0 + kit_board.PROMPT_AFTER + 20):
                kit_board.watch_look(self.board, slow=False)
            st2 = kit_board.watcher_state(self.board)
            self.assertEqual(st2["notice_pending"], [])
            recs = agy.read_sends(str(self.board.resolve()))
            self.assertEqual(len(recs), 1)
            self.assertEqual(recs[0]["id"], st1["notice_pending"][0][0])
            # Re-flushing the same notice_id never creates a duplicate or un-acks an acked notice.
            agy.ack_sends(str(self.board.resolve()), recs[0]["id"])
            kit_board.write_notice(self.board, "prompt", "orc-7", "retry", notice_id=recs[0]["id"])
            recs2 = agy.read_sends(str(self.board.resolve()))
            self.assertEqual(len(recs2), 1)
            self.assertTrue(recs2[0]["acknowledged"])


if __name__ == "__main__":
    unittest.main()
