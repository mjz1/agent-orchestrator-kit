"""The watcher (`board.py wait-notice`), its notice queue and the report script's notice: every
notice kind, the queue and its acknowledgement, and a board with no Herdr. Made-up names only."""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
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
        self.assertEqual(self.prompts({"orc-a": a}), 0)  # open, not a minute yet
        self.assertEqual(self.prompts({"orc-a": a, "orc-b": b}, later=61), 2)  # b opened beside a due one
        self.assertEqual(sorted(r["row"] for r in self.notices()), ["orc-a", "orc-b"])
        self.assertEqual(self.shown, [("Prompt open: orc-a, orc-b", True)])  # one notification, with sound
        self.assertEqual(self.prompts({"orc-a": a, "orc-b": b}, later=200), 0)  # the same prompts: said once

    def test_an_unread_source_is_not_an_answer(self):
        a = ("Herdr pane w1:p2", None)
        self.prompts({"orc-a": a})
        self.assertEqual(self.prompts({"orc-a": a}, later=61), 1)
        self.prompts({}, unread=["orc-a"], later=80)  # Herdr could not be read this time
        self.assertEqual(self.prompts({"orc-a": a}, later=200), 0)  # still the same prompt
        self.prompts({}, later=220)  # read, and gone: answered
        self.prompts({"orc-a": a}, later=230)
        self.assertEqual(self.prompts({"orc-a": a}, later=300), 1)  # the next prompt is a new one

    def test_a_new_token_is_a_new_prompt(self):
        self.prompts({"orc-b": ("x", 100.0)})
        self.assertEqual(self.prompts({"orc-b": ("x", 100.0)}, later=61), 1)
        # A watcher re-armed after a gap: the transcript changed, so this is another prompt.
        self.assertEqual(self.prompts({"orc-b": ("x", 150.0)}, later=70), 0)
        self.assertEqual(self.prompts({"orc-b": ("x", 150.0)}, later=140), 1)


class TestIdleNotice(ApplyCase):
    def test_idle_thirty_minutes_once_per_stretch(self):
        old = self.t - 40 * 60
        self.assertEqual(self.slow({"orc-a": (True, old), "orc-h": (True, self.t - 600)}), 1)
        [rec] = self.notices()
        self.assertEqual((rec["kind"], rec["row"]), ("idle", "orc-a"))
        self.assertIn("no report since it was first seen idle", rec["reason"])
        self.assertEqual(self.shown, [("Idle: orc-a", False)])
        self.assertEqual(self.slow({"orc-a": (True, old)}, later=300), 0)  # one notice per stretch
        self.assertEqual(self.slow({"orc-a": (None, None)}, later=400), 0)  # not read: the stretch goes on
        # A later quiet start (a Keep Warm ping looks the same) starts no new stretch.
        self.assertEqual(self.slow({"orc-a": (True, self.t + 450)}, later=500 + 31 * 60), 0)
        self.slow({"orc-a": (False, None)}, later=4000)  # seen working: the stretch ends
        self.assertEqual(self.slow({"orc-a": (True, self.t + 4000)}, later=4100), 0)
        self.assertEqual(self.slow({"orc-a": (True, self.t + 4000)}, later=4000 + 31 * 60), 1)

    def test_work_just_before_delays_the_notice(self):
        self.slow({"orc-a": (True, self.t)})  # first seen idle now
        # At 28 min it worked two minutes (seen only as a later quiet start): no notice at 30 min.
        self.assertEqual(self.slow({"orc-a": (True, self.t + 28 * 60)}, later=30 * 60), 0)
        self.assertEqual(self.slow({"orc-a": (True, self.t + 28 * 60)}, later=59 * 60), 1)

    def test_a_report_or_a_prompt_holds_it_back(self):
        old = self.t - 3 * 3600
        self.assertEqual(self.slow({"orc-a": (True, old)}, reports={"orc-a": self.t - 300}), 0)
        self.assertEqual(self.slow({"orc-a": (True, old)}, reports={"orc-a": self.t - 45 * 60}), 1)
        self.assertIn("no report since", self.notices()[0]["reason"])
        self.assertEqual(self.slow({"orc-b": (True, old)}, prompting=["orc-b"]), 0)


class TestContextNotice(ApplyCase):
    def test_once_past_the_limit(self):
        self.assertEqual(self.slow({}, own=("sid-orc", 390000)), 0)
        self.assertEqual(self.slow({}, own=("sid-orc", 410000)), 1)
        self.assertIn("410k, past 400k", self.notices()[0]["reason"])
        self.assertEqual(self.slow({}, own=("sid-orc", 410000)), 0)
        self.assertEqual(self.slow({}, own=("sid-next", 420000)), 1)  # a new session after a clear


class TestSendNotice(ApplyCase):
    def test_failed_send_notified_once(self):
        recs = [{"id": "r1", "status": "failed", "recipient": "orc-a", "reason": "busy"},
                {"id": "r2", "status": "delivered"}, {"id": "r3", "status": "failed", "acknowledged": True}]
        shows = kit_board.watch_sends(self.state, recs) + kit_board.watch_sends(self.state, recs)
        self.assertEqual([(title, sound) for title, _, sound in shows], [("Send failed: orc-a", False)])


class TestReaders(unittest.TestCase):
    """The real readers the watcher calls, on made-up files."""

    def setUp(self):
        self.tmp = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.tmp), True)
        self.board = self.tmp / "BOARD.md"
        self.board.write_text(board_text([("orc-a", "result: attach", "running", "—"),
                                          ("orc-b", "k", "running", "owner go-ahead on #12"),
                                          ("orc-c", "k", "running", "—"),
                                          ("orc-e", "k", "running", "review by a colleague"),
                                          ("orc-f", "k", "running", "You: which one?")], decisions=["orc-c"]))

    def test_waits_elsewhere(self):
        lines = self.board.read_text().split("\n")
        decided = {kit_board.key(c[1]) for c in kit_board.table_rows(lines, "Waiting on owner") if len(c) > 1}
        skipped = [r["session"] for r in kit_board.active_rows(lines) if kit_board.waits_elsewhere(r, decided)]
        self.assertEqual(skipped, ["orc-b", "orc-c", "orc-e", "orc-f"])  # attach rows are watched

    def test_last_reports_reads_real_headings_only(self):
        inbox = self.tmp / "inbox"
        inbox.mkdir()
        good = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() - 3600))
        (inbox / "orc-a.md").write_text(f"## {good}\nUPDATE done.\nquoted: ## 2099-01-01 00:00\n"
                                          " ## 2098-01-01 00:00\n## 2026-02-30 10:00\nDONE bad date\n")
        (inbox / "orc-b.md").write_text("## 2099-01-01 00:00\nDONE from the future\n")
        with mock.patch.object(kit_board, "main_checkout", lambda b: None):
            got = kit_board.last_reports(self.board)
        self.assertEqual(list(got), ["orc-a"])
        self.assertEqual(time.strftime("%Y-%m-%d %H:%M", time.localtime(got["orc-a"])), good)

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
        row = {"session": "orc-a", "model": "opus"}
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
        with mock.patch.dict(os.environ, {"BOARD_AGY_STATE": str(state), "ANTIGRAVITY_CONVERSATION_ID": ""}):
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
            return kit_board.prompt_open({"session": "orc-a", "model": "opus"}, "sid1",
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


if __name__ == "__main__":
    unittest.main()
