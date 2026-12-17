"""Tests for vendors.py and for board.py's use of it: the Model cell names a worker's vendor.

Run: python3 tests/test_vendors.py   (or python3 -m unittest discover tests)
"""
import codecs
import json
import locale
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import unittest

KIT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KIT))
sys.path.insert(0, str(KIT / "tests"))
import runtime_state  # noqa: E402,F401

import vendors  # noqa: E402
# Only these: importing a TestCase subclass from test_board would run its tests a second time.
from test_board import BoardCase, NO_PROC, FAKE_CLAUDE, FAKE_WAKE, ID7, IDN, git  # noqa: E402

AGY_OFF = "agy workers are off: LOCAL.md has no `- agy workers: on` line"
CLAUDE_OPTS = "Claude options; an agy worker's model is its row's Model cell"
AGY_MODEL_FLAG = "--model names the vendor agy"
AGY_WAKE = AGY_OFF  # wake refuses an agy row while agy workers are off


def agy_workers_on(case):
    """Turn agy workers on in CASE's LOCAL.md, as the owner does. Until then a row whose Model
    cell names agy is read as it was before agy workers existed (the classes named ...Off)."""
    local = case.state / "LOCAL.md"
    local.write_text(local.read_text(encoding="utf-8") + "- agy workers: on\n", encoding="utf-8")
    git(case.state, "commit", "-qam", "agy workers on")
# BoardCase writes a BOARD.md holding "—" without an encoding, and board.py reads it so: under
# the C locale Python 3.6 can do neither, so the cases that run board.py on a board need UTF-8.
UTF8 = codecs.lookup(locale.getpreferredencoding(False)).name == "utf-8"
NEEDS_UTF8 = unittest.skipUnless(UTF8, "test_board's BoardCase and board.py need a UTF-8 locale under Python 3.6")


class TestParse(unittest.TestCase):
    def test_claude_free_text_is_kept_whole(self):
        self.assertEqual(vendors.parse_model_cell("Opus / medium"), ("claude", "Opus / medium", None))
        self.assertEqual(vendors.parse_model_cell("  claude-opus-5-5 high "), ("claude", "claude-opus-5-5 high", None))

    def test_claude_vendor_word(self):
        self.assertEqual(vendors.parse_model_cell("claude opus-5.5 medium"), ("claude", "opus-5.5", "medium"))

    def test_agy_model_with_effort_in_its_name(self):
        self.assertEqual(vendors.parse_model_cell("agy gemini-4-neon-high"), ("agy", "gemini-4-neon-high", None))

    def test_agy_model_and_effort(self):
        self.assertEqual(vendors.parse_model_cell("agy gemini-4-neon high"), ("agy", "gemini-4-neon", "high"))

    def test_effort_needs_a_model_before_it(self):
        self.assertEqual(vendors.parse_model_cell("agy high"), ("agy", "high", None))
        self.assertEqual(vendors.parse_model_cell("agy"), ("agy", "", None))

    def test_empty(self):
        for text in ("", "   ", "—", " — ", None):
            self.assertEqual(vendors.parse_model_cell(text), ("claude", "", None))

    def test_vendor_of_reads_the_model_key(self):
        self.assertEqual(vendors.vendor_of({"model": "agy gemini-4-neon high"}), "agy")
        self.assertEqual(vendors.vendor_of({"model": "Opus / medium"}), "claude")
        self.assertEqual(vendors.vendor_of({"model": "codex gpt-6"}), "claude")  # never raises
        self.assertEqual(vendors.vendor_of({}), "claude")


class TestLooksLikeVendor(unittest.TestCase):
    def test_vendor_like_words(self):
        for w in ("codex", "gemini", "Gemini", "agyy", "agy2", "Agyy", "AGY2", "openai"):
            self.assertTrue(vendors.looks_like_vendor(w), w)
        # A vendor word reads in any case: `Agy` and `AGY` are the agy vendor.
        for w in ("Agy", "AGY", "Claude"):
            self.assertFalse(vendors.looks_like_vendor(w), w)

    def test_configured_and_model_words_are_not(self):
        for w in ("agy", "claude", "claude-opus-5-5", "claude-haiku-5-5", "Opus", "Sonnet", "—", ""):
            self.assertFalse(vendors.looks_like_vendor(w), w)

    def test_refusal(self):
        self.assertIsNone(vendors.refusal("Opus / medium"))
        self.assertIsNone(vendors.refusal("claude-opus-5-5"))
        self.assertIsNone(vendors.refusal(""))
        self.assertIsNone(vendors.refusal("agy gemini-4-neon high"))
        self.assertEqual(vendors.refusal("codex gpt-6"), "unknown vendor word 'codex' in the model cell")


class TestAdapterFor(unittest.TestCase):
    def test_claude(self):
        a = vendors.adapter_for("claude")
        self.assertIsInstance(a, vendors.ClaudeAdapter)
        self.assertIsInstance(a, vendors.Adapter)
        for verb in ("launch", "alive", "wake", "stop", "context", "send"):
            with self.assertRaises(NotImplementedError):
                getattr(vendors.Adapter(), verb)()

    def test_agy_is_built(self):
        self.assertIsInstance(vendors.adapter_for("agy"), vendors.AgyAdapter)

    def test_copilot_is_built(self):
        self.assertIsInstance(vendors.adapter_for("copilot"), vendors.CopilotAdapter)

    def test_unknown(self):
        with self.assertRaises(ValueError):
            vendors.adapter_for("codex")


class TestNameSuffix(unittest.TestCase):
    def test_every_vendor_has_its_own_suffix(self):
        self.assertEqual(set(vendors.SUFFIX), set(vendors.VENDORS))
        self.assertEqual(len(set(vendors.SUFFIX.values())), len(vendors.VENDORS))

    def test_name_vendor(self):
        for name, vendor in (("orc-x-cld", "claude"), ("orc-x-cld-2", "claude"),
                             ("orc-x-agy", "agy"), ("orc-x-agy-12", "agy"),
                             ("orc-x-cop", "copilot"), ("orc-x-cop-3", "copilot"),
                             ("orc-42", None), ("orc-x-cldx", None), ("orc-x-copx", None),
                             ("orc-x-cld-2a", None), ("orc-cld-x", None)):
            self.assertEqual(vendors.name_vendor(name), vendor, name)

    def test_name_for(self):
        for name, vendor, want in (("orc-42", "claude", "orc-42-cld"),
                                   ("orc-42", "copilot", "orc-42-cop"),
                                   ("orc-x-agy-2", "claude", "orc-x-cld-2"),
                                   ("orc-x-agy-2", "copilot", "orc-x-cop-2"),
                                   ("orc-x-cop", "agy", "orc-x-agy"),
                                   ("orc-x-cld", "agy", "orc-x-agy"),
                                   ("orc-x-cld-3", "claude", "orc-x-cld-3")):
            self.assertEqual(vendors.name_for(name, vendor), want, name)
            self.assertEqual(vendors.name_vendor(want), vendor)


@NEEDS_UTF8
class StandInCase(BoardCase):
    """A checkout, LOCAL.md on this node, a brief, and a Claude stand-in that logs every call."""
    FAKE = FAKE_CLAUDE

    def setUp(self):
        super().setUp()
        self.checkout = self.root / "checkout"
        (self.checkout / ".claude" / "worktrees" / "orc-7").mkdir(parents=True)
        local = (self.state / "LOCAL.md").read_text(encoding="utf-8").replace("`/checkout`", f"`{self.checkout}`")
        local = local.replace("- Node: nodeA", "- Node: " + socket.gethostname().split(".")[0])
        (self.state / "LOCAL.md").write_text(local, encoding="utf-8")
        (self.state / "ADDRESS").write_text("uds:/run/orc.sock\n", encoding="utf-8")
        git(self.state, "add", "ADDRESS")
        git(self.state, "commit", "-qam", "local")
        self.run_board("row", "orc-7", f"id={ID7}", "worktree=`.claude/worktrees/orc-7`")
        (self.root / "fake.py").write_text(self.FAKE, encoding="utf-8")
        (self.root / "socks").mkdir()
        self.st = self.root / "claude_state.json"
        self.brief = self.root / "brief.md"
        self.brief.write_text("# Brief: orc-7\n\nYou are a worker.\n", encoding="utf-8")
        self.env = NO_PROC(self.root)
        self.env.update(BOARD_CLAUDE=f"{sys.executable} {self.root / 'fake.py'} {self.st}",
                        BOARD_HERDR="false", BOARD_POLL="0.01")

    def calls(self):
        return json.loads(self.st.read_text(encoding="utf-8"))["calls"]  # every call, `agents` too

    def go(self, *args, ok=True):
        self.st.write_text(json.dumps({"mode": "none", "calls": [], "agents": []}), encoding="utf-8")
        return self.run_board(*args, env=self.env, ok=ok)


class TestLaunchRefuses(StandInCase):
    def launch(self, *extra, ok=True):
        return self.go("launch", "orc-7", "-w", "--brief", str(self.brief), "--wait", "1", "--dry-run",
                       *extra, ok=ok)

    def test_a_claude_row_reaches_the_stand_in(self):
        self.launch()
        self.assertTrue(self.calls())

    def test_an_agy_row_is_refused_before_any_claude_call(self):
        self.run_board("row", "orc-7", "model=agy gemini-4-neon high")
        r = self.launch(ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(AGY_OFF, r.stderr)
        self.assertEqual(self.calls(), [])

    def test_an_agy_model_flag_is_refused(self):
        r = self.launch("--model", "agy gemini-4-neon", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(AGY_MODEL_FLAG, r.stderr)
        self.assertEqual(self.calls(), [])

    def test_an_unknown_vendor_word_is_refused(self):
        self.run_board("row", "orc-7", "model=codex gpt-6")
        r = self.launch(ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("unknown vendor word 'codex' in the model cell", r.stderr)
        self.assertEqual(self.calls(), [])


class TestWakeRefuses(StandInCase):
    FAKE = FAKE_WAKE

    def test_a_claude_row_reaches_the_stand_in(self):
        self.go("wake", "orc-7", "--dry-run")
        self.assertTrue(self.calls())

    def test_an_agy_row_is_refused_before_any_claude_call(self):
        self.run_board("row", "orc-7", "model=agy gemini-4-neon high")
        r = self.go("wake", "orc-7", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(AGY_WAKE, r.stderr)
        self.assertEqual(self.calls(), [])

    def test_an_unknown_vendor_word_is_refused(self):
        self.run_board("row", "orc-7", "model=agyy gemini-4")
        r = self.go("wake", "orc-7", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("unknown vendor word 'agyy' in the model cell", r.stderr)
        self.assertEqual(self.calls(), [])


@NEEDS_UTF8
class TestVendorInLines(BoardCase):
    def setUp(self):
        super().setUp()
        agy_workers_on(self)
        self.run_board("row", "orc-7", f"id={ID7}")
        self.run_board("row", "orc-notes", f"id={IDN}")
        self.env = NO_PROC(self.root)

    def test_alive_tags_an_agy_row_only(self):
        before = self.run_board("alive", env=self.env).stdout.splitlines()
        self.run_board("row", "orc-notes", "model=agy gemini-4-neon high")
        after = self.run_board("alive", env=self.env).stdout.splitlines()
        seven = [l for l in before if l.startswith("orc-7 ")]
        self.assertEqual(seven, ["orc-7  dead (row says waiting-review)"])
        self.assertEqual([l for l in after if l.startswith("orc-7 ")], seven)  # unchanged
        self.assertIn("orc-notes  dead  <- the row says running", before)
        self.assertIn("orc-notes [agy]  unknown: agy workers are read through Herdr; run this inside Herdr", after)
        self.assertFalse(any(l.startswith("MOST WORKERS") for l in after), after)

    def test_sweep_stale_line_tags_an_agy_row_only(self):
        ms = lambda when: int(time.mktime(time.strptime(when, "%Y-%m-%d %H:%M")) * 1000)
        stub = self.root / "claude"
        stub.write_text("#!/bin/sh\necho '%s'\n" % json.dumps([
            {"id": ID7[:8], "sessionId": ID7, "state": "blocked", "startedAt": ms("2026-12-04 16:00")},
            {"id": IDN[:8], "sessionId": IDN, "state": "blocked", "startedAt": ms("2026-12-04 16:00")}]),
            encoding="utf-8")
        stub.chmod(0o755)
        self.run_board("row", "orc-notes", "model=agy gemini-4-neon high")
        env = dict(self.env, BOARD_CLAUDE=str(stub), BOARD_NOW="2026-12-07 10:07")
        out = self.run_board("sweep", env=env).stdout
        self.assertIn("  orc-7  stale: `claude agents` lists it blocked", out)
        self.assertNotIn("orc-notes [agy]  stale", out)
        self.assertNotIn(f"claude stop {IDN[:8]}", out)


class TestVendorEdgeCases(unittest.TestCase):
    """Separator forms, backticks, vendor_word, effort case, and missing-model refusals."""

    def test_1_vendor_looking_names_with_a_separator_are_refused(self):
        for name in ("gemini-4-neon", "gpt-6", "gpt-5", "codex-mini", "openai/gpt-5", "google/gemini-2.5-pro",
                     "Gemini-4", "openai:gpt-5"):
            self.assertTrue(vendors.looks_like_vendor(name), name)
            self.assertEqual(vendors.refusal(name), f"unknown vendor word '{name}' in the model cell")
            self.assertEqual(vendors.refusal(name + " high", "--model"), f"unknown vendor word '{name}' in --model")

    def test_1_claude_names_still_pass(self):
        for name in ("claude-opus-5-5", "opus", "Opus / medium", "sonnet", "haiku", "claude-haiku-5-5 high"):
            self.assertIsNone(vendors.refusal(name), name)
            self.assertIsNone(vendors.refusal(name, "--model"), name)
            self.assertEqual(vendors.parse_model_cell(name), ("claude", name, None))

    def test_2_backticks_are_stripped_from_the_cell_and_each_word(self):
        self.assertEqual(vendors.parse_model_cell("`agy gemini-4-neon high`"), ("agy", "gemini-4-neon", "high"))
        self.assertEqual(vendors.parse_model_cell(" `agy` gemini "), ("agy", "gemini", None))
        self.assertEqual(vendors.parse_model_cell("`Opus / medium`"), ("claude", "Opus / medium", None))
        self.assertEqual(vendors.parse_model_cell("`—`"), ("claude", "", None))
        self.assertEqual(vendors.vendor_of({"model": "`agy` gemini"}), "agy")
        self.assertIsNone(vendors.refusal("`agy gemini-4-neon high`"))
        self.assertIsNone(vendors.refusal("`agy` gemini"))
        self.assertEqual(vendors.refusal("`codex gpt-6`"), "unknown vendor word 'codex' in the model cell")
        self.assertEqual(vendors.refusal("`codex` gpt-6"), "unknown vendor word 'codex' in the model cell")
        self.assertTrue(vendors.looks_like_vendor("`gemini-4-neon`"))

    def test_3_vendor_word(self):
        self.assertEqual(vendors.vendor_word("claude opus high"), "claude")
        self.assertEqual(vendors.vendor_word("`claude` opus"), "claude")
        self.assertEqual(vendors.vendor_word("agy gemini-4-neon"), "agy")
        for text in ("opus", "claude-opus-5-5", "Opus / medium", "", None, "—"):
            self.assertIsNone(vendors.vendor_word(text), text)

    def test_5_effort_any_case_and_a_slash_before_it(self):
        self.assertEqual(vendors.parse_model_cell("agy gemini-4-neon High"), ("agy", "gemini-4-neon", "high"))
        self.assertEqual(vendors.parse_model_cell("agy gemini-4-neon XHIGH"), ("agy", "gemini-4-neon", "xhigh"))
        self.assertEqual(vendors.parse_model_cell("agy gemini-4-neon / high"), ("agy", "gemini-4-neon", "high"))
        self.assertEqual(vendors.parse_model_cell("claude Opus / Medium"), ("claude", "Opus", "medium"))
        self.assertEqual(vendors.parse_model_cell("agy / high"), ("agy", "", "high"))
        # Without a vendor word the text stays whole, as before.
        self.assertEqual(vendors.parse_model_cell("Opus / High"), ("claude", "Opus / High", None))

    def test_5_a_vendor_word_with_no_model_is_refused_as_missing_a_model(self):
        missing = "no model after the vendor word 'agy' in {}: name a model after the vendor word"
        self.assertEqual(vendors.refusal("agy / high"), missing.format("the model cell"))
        self.assertEqual(vendors.refusal("agy"), missing.format("the model cell"))
        self.assertEqual(vendors.refusal("`agy`", "--model"), missing.format("--model"))
        self.assertIsNone(vendors.refusal("claude"))  # a bare claude cell reads as before


class TestIsolatedMode(unittest.TestCase):
    def test_7_board_runs_under_python_dash_capital_i_from_another_folder(self):
        with tempfile.TemporaryDirectory() as there:
            r = subprocess.run([sys.executable, "-I", str(KIT / "board.py")], cwd=there,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertNotIn(b"ModuleNotFoundError", r.stderr)
        self.assertIn(b"board.py row SESSION col=value", r.stdout + r.stderr)  # its usage


class TestLaunchModelFlag(StandInCase):
    """--model "claude <model> [<effort>]", the row's cell against --model, --row and numbered names."""

    def launch(self, *extra, name="orc-7", ok=True):
        return self.go("launch", name, "-w", "--brief", str(self.brief), "--wait", "1", "--dry-run", *extra, ok=ok)

    def refused(self, *extra, name="orc-7"):
        r = self.launch(*extra, name=name, ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.calls(), [])
        return r.stderr

    def test_3_the_claude_word_is_stripped_and_its_effort_used(self):
        out = self.launch("--model", "claude claude-opus-5-5 high").stdout
        self.assertIn(" --model claude-opus-5-5 --effort high --permission-mode ", out)
        out = self.launch("--model", "`claude` Opus / Low").stdout
        self.assertIn(" --model Opus --effort low --permission-mode ", out)
        out = self.launch("--model", "claude opus", "--effort", "xhigh").stdout
        self.assertIn(" --model opus --effort xhigh --permission-mode ", out)
        out = self.launch("--model", "claude opus high", "--effort", "high").stdout
        self.assertIn(" --model opus --effort high --permission-mode ", out)

    def test_3_without_the_vendor_word_the_model_goes_on_as_given(self):
        out = self.launch("--model", "opus high").stdout
        self.assertIn(" --model 'opus high' --effort medium --permission-mode ", out)
        out = self.launch("--model", "Opus / medium", "--effort", "low").stdout
        self.assertIn(" --model 'Opus / medium' --effort low --permission-mode ", out)
        out = self.launch().stdout
        self.assertIn(" --model claude-opus-5-5 --effort medium --permission-mode ", out)

    def test_3_a_bare_claude_and_a_second_effort_are_refused(self):
        self.assertIn("no model after the vendor word 'claude' in --model: name a model after the vendor word",
                      self.refused("--model", "claude"))
        self.assertIn("--model names the effort high but --effort is low: give one, or the same in both.",
                      self.refused("--model", "claude opus high", "--effort", "low"))

    def test_4_a_claude_model_flag_does_not_launch_an_agy_row(self):
        self.run_board("row", "orc-7", "model=agy gemini-4-neon high")
        for model in ("claude-opus-5-5", "claude opus high", "opus"):
            self.assertIn(CLAUDE_OPTS, self.refused("--model", model))
        self.assertIn("agy gemini-4-neon high", self.board())  # the row's cell is left as it was

    def test_9_an_unknown_vendor_word_in_the_model_flag(self):
        self.assertIn("unknown vendor word 'codex' in --model", self.refused("--model", "codex gpt-6"))
        self.assertIn("unknown vendor word 'codex-mini' in --model", self.refused("--model", "codex-mini"))
        self.assertIn("unknown vendor word 'openai/gpt-5' in --model", self.refused("--model", "openai/gpt-5"))

    def test_1_a_vendor_looking_cell_with_a_separator_is_refused(self):
        self.run_board("row", "orc-7", "model=gemini-4-neon high")
        self.assertIn("unknown vendor word 'gemini-4-neon' in the model cell", self.refused())

    def test_2_a_backticked_agy_cell_is_refused(self):
        self.run_board("row", "orc-7", "model=`agy gemini-4-neon high`")
        self.assertIn(AGY_OFF, self.refused())
        self.run_board("row", "orc-7", "model=`agy` gemini-4-neon")
        self.assertIn(AGY_OFF, self.refused())

    def test_9_launch_with_row_to_an_agy_row(self):
        self.run_board("row", "orc-notes", "model=agy gemini-4-neon high")
        self.assertIn(AGY_OFF, self.refused("--row", "orc-notes"))
        self.assertIn(AGY_OFF, self.refused("--row", "orc-notes", name="orc-7-2"))

    def test_9_a_numbered_name_resolves_to_its_agy_row(self):
        self.run_board("row", "orc-7", "model=agy gemini-4-neon high")
        self.assertIn(AGY_OFF, self.refused(name="orc-7-2"))


class TestWakeNumbered(StandInCase):
    FAKE = FAKE_WAKE

    def test_9_a_numbered_name_resolves_to_its_agy_row(self):
        self.run_board("row", "orc-7", "model=agy gemini-4-neon high")
        r = self.go("wake", "orc-7-2", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(AGY_WAKE, r.stderr)
        self.assertEqual(self.calls(), [])

    def test_2_a_backticked_agy_cell_is_refused(self):
        self.run_board("row", "orc-7", "model=`agy gemini-4-neon high`")
        r = self.go("wake", "orc-7", ok=False)
        self.assertIn(AGY_WAKE, r.stderr)
        self.assertEqual(self.calls(), [])


class TestSweepTags(StandInCase):
    """The sweep's lists, stale lines and Herdr lines: an agy row tagged and without Claude hints;
    a Claude row as before."""

    def live(self, sid):
        fd = self.root / "proc" / "900" / "fd"
        fd.mkdir(parents=True, exist_ok=True)
        os.symlink(f"/tmp/claude-1/-x/{sid}/tasks", str(fd / "0"))

    def sweep(self, **env):
        return self.run_board("sweep", env=dict(self.env, BOARD_GH="false", BOARD_SQUEUE="true",
                                                BOARD_CLAUDE="true", **env)).stdout

    def test_9_herdr_loose_line(self):
        agy_workers_on(self)
        self.live(ID7)
        claude = ("  orc-7: no workspace is open on its worktree; `board.py wake orc-7` attaches it "
                  "in a pane that runs only its shell\n")
        out = self.sweep(HERDR_ENV="1", BOARD_HERDR="false")
        self.assertIn("Herdr: live rows no pane attaches: 1:\n" + claude, out)
        self.run_board("row", "orc-7", "model=agy gemini-4-neon high")
        out = self.sweep(HERDR_ENV="1", BOARD_HERDR="false")
        # An agy row is read through Herdr. Herdr answers nothing here, so the row is not read:
        # neither dead nor a loose one.
        self.assertNotIn("Herdr: live rows no pane attaches", out)
        self.assertNotIn("board.py wake", out)

    def test_6_dead_and_woke_lists(self):
        agy_workers_on(self)
        self.run_board("row", "orc-notes", f"id={IDN}")
        self.live(ID7)
        self.run_board("row", "orc-7", "state=stopped")
        out = self.sweep()
        self.assertIn("dead but the row says running: orc-notes; live but the row says stopped: "
                      "orc-7;", out)
        self.run_board("row", "orc-7", "model=agy gemini-4-neon high")
        self.run_board("row", "orc-notes", "model=`agy` gemini-4-neon")
        out = self.sweep()
        self.assertIn("dead but the row says running: none; live but the row says stopped: none;", out)
        self.assertIn("  not read outside Herdr (agy): orc-7 [agy], orc-notes [agy]", out)


@NEEDS_UTF8
class TestSweepStaleHint(BoardCase):
    def test_6_an_agy_stale_line_has_no_claude_stop_hint(self):
        agy_workers_on(self)
        self.run_board("row", "orc-7", f"id={ID7}")
        self.run_board("row", "orc-notes", f"id={IDN}", "model=agy gemini-4-neon high")
        ms = lambda when: int(time.mktime(time.strptime(when, "%Y-%m-%d %H:%M")) * 1000)
        stub = self.root / "claude"
        stub.write_text("#!/bin/sh\necho '%s'\n" % json.dumps([
            {"id": ID7[:8], "sessionId": ID7, "state": "blocked", "startedAt": ms("2026-12-04 16:00")},
            {"id": IDN[:8], "sessionId": IDN, "state": "blocked", "startedAt": ms("2026-12-04 16:00")}]),
            encoding="utf-8")
        stub.chmod(0o755)
        env = dict(NO_PROC(self.root), BOARD_CLAUDE=str(stub), BOARD_NOW="2026-12-07 10:07")
        lines = self.run_board("sweep", env=env).stdout.splitlines()
        seven = [l for l in lines if l.startswith("  orc-7  stale:")]
        notes = [l for l in lines if l.startswith("  orc-notes [agy]  stale:")]
        self.assertEqual(len(seven), 1)
        self.assertTrue(seven[0].endswith(f"holds it; stop the entry: `claude stop {ID7[:8]}`"), seven[0])
        self.assertEqual(notes, [])  # an agy row is read through Herdr, never as a Claude entry
        self.assertIn("  not read outside Herdr (agy): orc-notes [agy]", lines)



class TestVendorPrefixesAndCase(unittest.TestCase):
    """Vendor-like models after claude, extra vendor forms, case-insensitive vendor words, and separators."""

    def test_1_a_vendor_looking_model_after_claude_is_refused(self):
        for text in ("claude gemini-2.5-pro", "claude openai/gpt-5 high", "Claude gpt5", "claude agy gemini",
                     "claude claude opus"):
            no = vendors.refusal(text, "--model")
            self.assertIsNotNone(no, text)
            self.assertIn("after the vendor word 'claude' in --model", no)
            self.assertIsNotNone(vendors.refusal(text), text)
        for text in ("claude opus high", "claude claude-opus-5-5", "claude Opus / medium", "claude fable"):
            self.assertIsNone(vendors.refusal(text, "--model"), text)

    def test_2_more_vendor_forms_are_vendor_like(self):
        for w in ("gpt5", "gpt4o", "Gemini2.5", "gemini_2", "gemini.2", "codex_mini", "models/gemini-2.5",
                  "vertex_ai/gemini-2", '"gemini-2.5"', "(gpt-5)", "GPT\u20115", "'gpt-5'", "[codex]",
                  "o3", "o4-mini", "O1", "grok-4", "deepseek-r1", "\"agy\"", "(claude)"):
            self.assertTrue(vendors.looks_like_vendor(w), w)
            self.assertEqual(vendors.refusal(w + " high", "--model"), f"unknown vendor word '{w}' in --model")

    def test_2_claude_names_still_pass(self):
        for name in ("opus", "sonnet", "haiku", "fable", "claude-opus-5-5", "Opus / medium", "Opus 5.5 high",
                     "Fable", "claude-sonnet-5", "claude-haiku-5-5 high", "opus[1m]", "—"):
            self.assertIsNone(vendors.refusal(name), name)
            self.assertIsNone(vendors.refusal(name, "--model"), name)
            self.assertFalse(vendors.looks_like_vendor(name.split()[0]), name)
            self.assertEqual(vendors.vendor_of({"model": name}), "claude")

    def test_4_the_vendor_word_in_any_case(self):
        self.assertEqual(vendors.parse_model_cell("Agy gemini high"), ("agy", "gemini", "high"))
        self.assertEqual(vendors.parse_model_cell("AGY gemini"), ("agy", "gemini", None))
        self.assertEqual(vendors.vendor_of({"model": "Agy gemini"}), "agy")
        self.assertEqual(vendors.vendor_of({"model": "AGY gemini"}), "agy")
        self.assertIsNone(vendors.refusal("Agy gemini"))
        self.assertIsNone(vendors.refusal("AGY gemini", "--model"))
        self.assertEqual(vendors.vendor_word("Claude opus"), "claude")
        self.assertEqual(vendors.parse_model_cell("Claude opus high"), ("claude", "opus", "high"))

    def test_5_a_vendor_word_and_only_separators_has_no_model(self):
        for text in ("claude /", "claude \u2014", "claude - ", "claude | high"):
            self.assertEqual(vendors.parse_model_cell(text)[:2], ("claude", ""), text)
        self.assertEqual(vendors.parse_model_cell("agy /"), ("agy", "", None))
        self.assertEqual(vendors.parse_model_cell("agy \u2014 high"), ("agy", "", "high"))
        missing = "no model after the vendor word 'agy' in the model cell: name a model after the vendor word"
        self.assertEqual(vendors.refusal("agy /"), missing)
        self.assertEqual(vendors.refusal("agy \u2014"), missing)
        self.assertIsNone(vendors.refusal("claude /"))  # in a cell, as a bare claude: reads as before
        self.assertEqual(vendors.parse_model_cell("agy high"), ("agy", "high", None))

    def test_6_only_a_matched_pair_of_backticks_is_stripped(self):
        self.assertEqual(vendors.clean("`opus` / `medium`"), "`opus` / `medium`")
        self.assertEqual(vendors.parse_model_cell("`opus` / `medium`"), ("claude", "`opus` / `medium`", None))
        self.assertEqual(vendors.parse_model_cell("`Opus` medium"), ("claude", "`Opus` medium", None))
        self.assertEqual(vendors.clean(" `Opus / medium` "), "Opus / medium")
        self.assertEqual(vendors.clean("``opus``"), "opus")
        self.assertEqual(vendors.clean("`—`"), "")


class TestVendorLaunchEdgeCases(StandInCase):
    """Launch: a vendor-like model after `claude`, a backticked --row, `Claude` in any case,
    a vendor word with only separators."""
    launch = TestLaunchModelFlag.launch  # its helpers only: subclassing would run its tests twice
    refused = TestLaunchModelFlag.refused

    def test_1_claude_and_a_vendor_like_model_never_reach_claude(self):
        for model in ("claude gemini-2.5-pro", "claude openai/gpt-5 high", "claude gpt5"):
            self.assertIn("after the vendor word 'claude' in --model", self.refused("--model", model))

    def test_3_a_backticked_row_is_refused_on_its_own_cell(self):
        self.run_board("row", "orc-notes", "model=agy gemini-4-neon high")
        self.assertIn(AGY_OFF, self.refused("--row", "`orc-notes`"))

    def test_4_claude_in_any_case_is_the_vendor_word(self):
        out = self.launch("--model", "Claude opus high").stdout
        self.assertIn(" --model opus --effort high --permission-mode ", out)
        self.run_board("row", "orc-7", "model=AGY gemini-4-neon")
        self.assertIn(AGY_OFF, self.refused())

    def test_5_claude_and_only_separators_is_missing_a_model(self):
        for model in ("claude /", "claude \u2014"):
            self.assertIn("no model after the vendor word 'claude' in --model", self.refused("--model", model))

    def test_6_a_per_word_backticked_claude_cell_launches(self):
        self.run_board("row", "orc-7", "model=`opus` / `medium`")
        self.assertTrue(self.launch().returncode == 0 and self.calls())


@NEEDS_UTF8
class TestNonClaudeHints(BoardCase):
    """alive, resume and account: an agy row gets a not-built line, no Claude command."""

    SWITCH = True

    def setUp(self):
        super().setUp()
        if self.SWITCH:
            agy_workers_on(self)
        self.run_board("row", "orc-7", f"id={ID7}")
        self.run_board("row", "orc-notes", f"id={IDN}", "model=agy gemini-4-neon high")
        self.env = NO_PROC(self.root)

    def stale(self):
        ms = lambda when: int(time.mktime(time.strptime(when, "%Y-%m-%d %H:%M")) * 1000)
        stub = self.root / "claude"
        stub.write_text("#!/bin/sh\necho '%s'\n" % json.dumps([
            {"id": ID7[:8], "sessionId": ID7, "state": "blocked", "startedAt": ms("2026-12-04 16:00")},
            {"id": IDN[:8], "sessionId": IDN, "state": "blocked", "startedAt": ms("2026-12-04 16:00")}]),
            encoding="utf-8")
        stub.chmod(0o755)
        return dict(self.env, BOARD_CLAUDE=str(stub), BOARD_NOW="2026-12-07 10:07")

    def check(self, out, claude_hint):
        seven = [l for l in out.splitlines() if l.startswith("orc-7")]
        notes = [l for l in out.splitlines() if l.startswith("orc-notes")]
        self.assertTrue(any(claude_hint in l for l in seven), out)
        self.assertTrue(all(l.startswith("orc-notes [agy]") for l in notes), notes)
        # An agy row is read through Herdr (not here, outside it), never as a Claude entry.
        self.assertTrue(all("stale" not in l and "claude" not in l for l in notes), notes)
        self.assertNotIn(IDN[:8] + "`", out)  # no `claude stop <id>` for it
        self.assertNotIn("--resume " + IDN, out)

    def test_7_alive(self):
        out = self.run_board("alive", env=self.stale()).stdout
        self.check(out, f"stop {ID7[:8]}`")
        self.assertIn("orc-notes [agy]  unknown: agy workers are read through Herdr", out)

    def test_7_account(self):
        self.check(self.run_board("account", env=self.stale()).stdout, f"stop {ID7[:8]}`")

    def test_7_resume(self):
        self.check(self.run_board("resume", env=self.stale()).stdout, f"--bg --resume {ID7}")
        out = self.run_board("resume", env=self.env).stdout
        self.check(out, f"--bg --resume {ID7}")
        # Outside Herdr the agy row was not read: that is said, not "wake it".
        self.assertIn("orc-notes [agy]: unknown: agy workers are read through Herdr; run this inside "
                      "Herdr", out)
        self.assertNotIn("board.py wake orc-notes", out)


# With no `- agy workers: on` line in LOCAL.md a row whose Model cell names agy is read as on
# the base (before agy workers): the classes below hold the base's own assertions for the
# tests above that changed when agy rows came to be read through Herdr.

@NEEDS_UTF8
class TestVendorInLinesOff(BoardCase):
    def setUp(self):
        super().setUp()
        self.run_board("row", "orc-7", f"id={ID7}")
        self.run_board("row", "orc-notes", f"id={IDN}")
        self.env = NO_PROC(self.root)

    def test_alive_tags_an_agy_row_only(self):
        before = self.run_board("alive", env=self.env).stdout.splitlines()
        self.run_board("row", "orc-notes", "model=agy gemini-4-neon high")
        after = self.run_board("alive", env=self.env).stdout.splitlines()
        seven = [l for l in before if l.startswith("orc-7 ")]
        self.assertEqual(seven, ["orc-7  dead (row says waiting-review)"])
        self.assertEqual([l for l in after if l.startswith("orc-7 ")], seven)  # unchanged
        self.assertIn("orc-notes  dead  <- the row says running", before)
        self.assertIn("orc-notes [agy]  dead  <- the row says running", after)
        self.assertTrue(any(l.startswith("MOST WORKERS ARE DEAD (1 of 1 running rows)") for l in after), after)

    def test_sweep_stale_line_tags_an_agy_row_only(self):
        ms = lambda when: int(time.mktime(time.strptime(when, "%Y-%m-%d %H:%M")) * 1000)
        stub = self.root / "claude"
        stub.write_text("#!/bin/sh\necho '%s'\n" % json.dumps([
            {"id": ID7[:8], "sessionId": ID7, "state": "blocked", "startedAt": ms("2026-12-04 16:00")},
            {"id": IDN[:8], "sessionId": IDN, "state": "blocked", "startedAt": ms("2026-12-04 16:00")}]),
            encoding="utf-8")
        stub.chmod(0o755)
        self.run_board("row", "orc-notes", "model=agy gemini-4-neon high")
        env = dict(self.env, BOARD_CLAUDE=str(stub), BOARD_NOW="2026-12-07 10:07")
        lines = self.run_board("sweep", env=env).stdout.splitlines()
        self.assertTrue(any(l.startswith("  orc-7  stale: `claude agents` lists it blocked") for l in lines))
        notes = [l for l in lines if l.startswith("  orc-notes [agy]  stale: `claude agents` lists it blocked")]
        self.assertEqual(len(notes), 1)
        self.assertTrue(notes[0].endswith(", but no process on this node holds it"), notes[0])
        self.assertFalse(any("not read" in l for l in lines), lines)


class TestSweepTagsOff(TestSweepTags):
    def test_9_herdr_loose_line(self):
        self.live(ID7)
        self.run_board("row", "orc-7", "model=agy gemini-4-neon high")
        out = self.sweep(HERDR_ENV="1", BOARD_HERDR="false")
        self.assertIn("Herdr: live rows no pane attaches: 1:\n  orc-7 [agy]: no workspace is open on its "
                      "worktree\n", out)
        self.assertNotIn("board.py wake", out)

    def test_6_dead_and_woke_lists(self):
        self.run_board("row", "orc-notes", f"id={IDN}")
        self.live(ID7)
        self.run_board("row", "orc-7", "state=stopped")
        self.run_board("row", "orc-7", "model=agy gemini-4-neon high")
        self.run_board("row", "orc-notes", "model=`agy` gemini-4-neon")
        out = self.sweep()
        self.assertIn("dead but the row says running: orc-notes [agy]; live but the row says stopped: "
                      "orc-7 [agy];", out)
        self.assertNotIn("not read", out)


@NEEDS_UTF8
class TestNonClaudeHintsOff(TestNonClaudeHints):
    """alive, resume and account with the switch off: the not-built line of the base."""
    SWITCH = False

    def check(self, out, claude_hint):
        seven = [l for l in out.splitlines() if l.startswith("orc-7")]
        notes = [l for l in out.splitlines() if l.startswith("orc-notes")]
        self.assertTrue(any(claude_hint in l for l in seven), out)
        self.assertTrue(notes, out)
        self.assertTrue(all(l.startswith("orc-notes [agy]") for l in notes), notes)
        self.assertTrue(any("not built yet for agy" in l for l in notes), notes)
        self.assertNotIn(IDN[:8] + "`", out)  # no `claude stop <id>` for it
        self.assertNotIn("--resume " + IDN, out)

    def test_7_alive(self):
        self.check(self.run_board("alive", env=self.stale()).stdout, f"stop {ID7[:8]}`")

    def test_7_resume(self):
        self.check(self.run_board("resume", env=self.stale()).stdout, f"--bg --resume {ID7}")
        self.check(self.run_board("resume", env=self.env).stdout, f"--bg --resume {ID7}")


class TestVendorFormattingAndNfkc(unittest.TestCase):
    """Emphasis around a cell or a word, NFKC, more vendor-like prefixes."""

    def test_1_emphasis_around_the_cell_or_a_word_is_read_through(self):
        for text in ("**agy gemini**", "*agy* gemini", "__agy gemini__", "_agy_ gemini high"):
            self.assertEqual(vendors.vendor_of({"model": text}), "agy", text)
            self.assertIsNone(vendors.refusal(text), text)
        for text in ("_gpt-5_", "__gemini-2.5__", "**gpt5**", "*codex* x", "**claude gemini-2.5**",
                     "*claude* *gpt5*"):
            self.assertIsNotNone(vendors.refusal(text), text)
            self.assertIsNotNone(vendors.refusal(text, "--model"), text)

    def test_1_claude_cells_are_unchanged(self):
        for text in ("Opus / medium", "**Opus** / high", "Opus 5.5 high", "opus_test", "*opus*", "**Fable**",
                     "— agy gemini"):
            self.assertIsNone(vendors.refusal(text), text)
            self.assertEqual(vendors.parse_model_cell(text), ("claude", text, None), text)

    def test_2_nfkc_and_more_prefixes(self):
        for text in ("\uff47\uff50\uff54-5", "\uff27\uff25\uff2d\uff29\uff2e\uff29 x", "chatgpt-4o", "ChatGPT", "gemma-2",
                     "google/gemma-3"):
            self.assertIsNotNone(vendors.refusal(text), text)
        self.assertEqual(vendors.vendor_of({"model": "\uff41\uff47\uff59 gemini"}), "agy")


@NEEDS_UTF8
class TestRefusedVendorHints(TestNonClaudeHints):
    """alive, resume and account: a row launch would refuse gets no Claude command either."""

    def setUp(self):
        BoardCase.setUp(self)
        self.run_board("row", "orc-7", f"id={ID7}")
        self.run_board("row", "orc-notes", f"id={IDN}")
        self.env = NO_PROC(self.root)

    def check(self, out, claude_hint):
        seven = [l for l in out.splitlines() if l.startswith("orc-7")]
        notes = [l for l in out.splitlines() if l.startswith("orc-notes")]
        self.assertTrue(any(claude_hint in l for l in seven), out)
        self.assertTrue(notes, out)
        self.assertTrue(all(l.startswith("orc-notes [refused]") for l in notes), notes)
        self.assertTrue(any("not built: " in l for l in notes), notes)
        self.assertNotIn(IDN[:8] + "`", out)
        self.assertNotIn("--resume " + IDN, out)

    def each_cell(self, verb):
        for cell in ("codex x", "gpt5", "claude gemini-2.5", "**gpt5**"):
            with self.subTest(cell=cell):
                self.run_board("row", "orc-notes", f"model={cell}")
                self.check(self.run_board(verb, env=self.stale()).stdout,
                           f"--bg --resume {ID7}" if verb == "resume" else f"stop {ID7[:8]}`")

    def test_7_alive(self):
        self.each_cell("alive")

    def test_7_account(self):
        self.each_cell("account")

    def test_7_resume(self):
        self.each_cell("resume")


class TestCopilotVendor(unittest.TestCase):
    def test_copilot_parse_efforts_and_refusals(self):
        self.assertEqual(vendors.parse_model_cell("copilot gpt-6.2-sol high"), ("copilot", "gpt-6.2-sol", "high"))
        self.assertEqual(vendors.parse_model_cell("copilot gpt-6-luna minimal"), ("copilot", "gpt-6-luna", "minimal"))
        self.assertEqual(vendors.parse_model_cell("copilot gpt-6-luna none"), ("copilot", "gpt-6-luna", "none"))
        self.assertEqual(vendors.parse_model_cell("COPILOT gpt-6.2-sol / XHIGH"), ("copilot", "gpt-6.2-sol", "xhigh"))
        self.assertEqual(vendors.vendor_of({"model": "copilot gpt-6.2-sol"}), "copilot")
        self.assertIsNone(vendors.refusal("copilot gpt-6.2-sol high"))
        # No silent default: bare copilot or separator-only is refused.
        for bad in ("copilot", "copilot /", "copilot / high"):
            self.assertIn("no model after the vendor word 'copilot'", vendors.refusal(bad), bad)
        # Vendor-like prefixes added alongside copilot, plus quoted/suffixed copilot.
        for w in ("ghcp", "mai-code-2", "kimi-k3", "copilotx", '"copilot"'):
            self.assertTrue(vendors.looks_like_vendor(w), w)
            self.assertIsNotNone(vendors.refusal(w + " x"), w)
        # Copilot after claude is refused.
        self.assertIn("after the vendor word 'claude'", vendors.refusal("claude copilot gpt-6.2-sol"))


if __name__ == "__main__":
    unittest.main()
