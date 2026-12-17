"""Tests for bin/review, with fake `agy`, `claude` and `copilot` scripts (via $BOARD_AGY,
$BOARD_CLAUDE, $BOARD_COPILOT and a stub `copilot` first on PATH). No git, no network, no real agent.

Run from the kit root: python3 -m unittest tests.test_review -v
"""
import errno
import importlib.machinery
import json
import os
import pathlib
import re
import shlex
import signal
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

KIT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import runtime_state  # noqa: E402,F401
REVIEW = KIT / "bin" / "review"
SUFFIX = "End with one line: `Verdict: approve` or `Verdict: request changes`."
LEAD = "Review instructions follow.\n\n"
# bin/review is loaded in-process for its pure parts; no bytecode is written beside it.
sys.dont_write_bytecode = True


def load_review():
    loader = importlib.machinery.SourceFileLoader("review_under_test", str(REVIEW))
    module = types.ModuleType(loader.name)
    loader.exec_module(module)
    return module

# A stand-in agent: records its arguments and folder, then answers as the scenario file says.
# Arguments arrive as UTF-8 bytes whatever the locale; os.fsencode gets them back.
# With "spawn" it starts a sleeping child in its process group and records its pid; with "stray"
# the child leaves the group and keeps the agent's stdout open; with "touch" it writes that file
# into its working folder; with "chmod" it makes that file executable; with "overwrite" it
# rewrites that file in place with bytes of the same size and puts its mtime back; with
# "hardlink" [file, outside path] it links that file to a path outside the folder; with "sleep"
# it sleeps that long before answering. It records the GIT_* variable names it was given and the
# signals blocked in its mask.
FAKE_AGENT = r'''import json, os, signal, subprocess, sys, time
scenario, record = sys.argv[1], sys.argv[2]
args = [os.fsencode(a).decode("utf-8") for a in sys.argv[3:]]
with open(scenario, encoding="utf-8") as fh:
    sc = json.load(fh)
child = None
if sc.get("spawn"):
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).pid
if sc.get("stray"):
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"],
                             stderr=subprocess.DEVNULL, start_new_session=True).pid
if sc.get("touch"):
    with open(sc["touch"], "w") as fh:
        fh.write("written by the agent\n")
if sc.get("chmod"):
    os.chmod(sc["chmod"], 0o755)
if sc.get("overwrite"):
    st = os.stat(sc["overwrite"])
    with open(sc["overwrite"], "r+b") as fh:
        fh.write(b"Z" * st.st_size)
    os.utime(sc["overwrite"], ns=(st.st_atime_ns, st.st_mtime_ns))
if sc.get("hardlink"):
    os.link(*sc["hardlink"])
git = sorted(k for k in os.environ if k.startswith("GIT_"))
copilot_env = {k.decode("utf-8", "replace"): v.decode("utf-8", "replace")
               for k, v in os.environb.items() if k.startswith(b"COPILOT_")}
blocked = sorted(int(s) for s in signal.pthread_sigmask(signal.SIG_BLOCK, []))
if sc.get("usage_file") is not None and "--usage-output-file" in args:
    u_path = args[args.index("--usage-output-file") + 1]
    with open(u_path, "w", encoding="utf-8") as fh:
        json.dump(sc["usage_file"], fh, ensure_ascii=False)
with open(record + ".tmp", "w", encoding="utf-8") as fh:
    json.dump({"argv": args, "cwd": os.getcwd(), "child": child, "git": git,
               "copilot_env": copilot_env, "blocked": blocked}, fh, ensure_ascii=False)
os.rename(record + ".tmp", record)
time.sleep(sc.get("sleep", 0))
out = sc["raw"] if "raw" in sc else json.dumps(sc["json"], ensure_ascii=False)
sys.stdout.buffer.write(out.encode("utf-8"))
sys.stderr.buffer.write(sc.get("stderr", "").encode("utf-8"))
sys.exit(sc.get("exit", 0))
'''


def inside_git(path):
    here = os.path.realpath(path)
    while True:
        if os.path.lexists(os.path.join(here, ".git")):
            return True
        parent = os.path.dirname(here)
        if parent == here:
            return False
        here = parent


class ReviewCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(os.path.realpath(self.tmp.name))
        if inside_git(str(self.root)):
            self.tmp.cleanup()
            self.skipTest("the temporary folder {} is inside a git repository; set TMPDIR "
                          "elsewhere".format(self.root))
        self.fixtures = self.root / "fixtures"
        self.fixtures.mkdir()
        self.run_dir = self.root / "run"
        self.run_dir.mkdir()
        (self.run_dir / "diff.patch").write_text("--- a/x\n+++ b/x\n+hello\n")
        (self.run_dir / "files").mkdir()
        (self.run_dir / "files" / "x.py").write_text("print('hello')\n")
        self.prompt = self.fixtures / "prompt.txt"
        self.prompt.write_text("Read diff.patch and files/x.py. Do not run shell commands.\n")
        (self.fixtures / "fake_agent.py").write_text(FAKE_AGENT)
        self.scenario = self.fixtures / "scenario.json"
        self.record = self.fixtures / "record.json"
        fake = "{} {} {} {}".format(sys.executable, self.fixtures / "fake_agent.py",
                                    self.scenario, self.record)
        self.env = dict(os.environ, BOARD_AGY=fake, BOARD_CLAUDE=fake, BOARD_COPILOT=fake)
        self.env.pop("BOARD_AGY_REVIEW_PROJECT", None)
        self.env.pop("BOARD_AGY_PROJECTS", None)
        self.out_dir = self.root / "run.review"

    def tearDown(self):
        self.tmp.cleanup()

    def review(self, *extra, vendor="agy", folder=None, prompt=None, env=None):
        cmd = [sys.executable, str(REVIEW), "--vendor", vendor,
               "--folder", str(self.run_dir if folder is None else folder),
               "--prompt-file", str(prompt or self.prompt)] + list(extra)
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              env=env or self.env)
        return proc.returncode, proc.stdout.decode("utf-8"), proc.stderr.decode("utf-8")

    def answer(self, data=None, raw=None, exit=0, stderr="", **extra):
        sc = dict(extra, exit=exit, stderr=stderr)
        if raw is not None:
            sc["raw"] = raw
        else:
            sc["json"] = data
        self.scenario.write_text(json.dumps(sc))

    def recorded(self):
        return json.loads(self.record.read_text(encoding="utf-8"))

    def assertRefused(self, result, *fragments):
        code, out, err = result
        self.assertEqual(code, 2, err)
        self.assertTrue(err.startswith("REVIEW FAILED: "), err)
        for fragment in fragments:
            self.assertIn(fragment, err)
        self.assertEqual(out, "")


class TestRefusals(ReviewCase):
    def tearDown(self):
        # A refusal never starts the agent.
        self.assertFalse(self.record.exists())
        super().tearDown()

    def test_folder_under_a_git_repository(self):
        repo = self.root / "repo"
        (repo / ".git").mkdir(parents=True)
        (repo / "run").mkdir()
        self.assertRefused(self.review(folder=repo / "run"), "inside a git repository")

    def test_folder_whose_git_is_a_file(self):
        # In a worktree `.git` is a file.
        (self.run_dir / ".git").write_text("gitdir: elsewhere\n")
        self.assertRefused(self.review(), "inside a git repository")

    def test_git_repository_inside_the_folder(self):
        (self.run_dir / "files" / ".git").mkdir()
        self.assertRefused(self.review(), ".git")

    def test_earlier_outputs_in_the_folder(self):
        (self.run_dir / "review_agy.md").write_text("Verdict: approve\n")
        self.assertRefused(self.review(), "earlier review output", "review_agy.md")

    def test_output_folder_is_a_symlink(self):
        os.symlink(str(self.fixtures), str(self.out_dir))
        self.assertRefused(self.review(), "output folder", "is a symlink")

    def test_output_folder_is_a_file(self):
        self.out_dir.write_text("not a folder\n")
        self.assertRefused(self.review(), "output folder", "not a directory")

    def test_not_a_directory(self):
        self.assertRefused(self.review(folder=self.run_dir / "diff.patch"), "not a directory")

    def test_symlink_to_a_file(self):
        outside = self.fixtures / "outside.txt"
        outside.write_text("private\n")
        os.symlink(str(outside), str(self.run_dir / "files" / "link.txt"))
        self.assertRefused(self.review(), "link.txt: is a symlink")

    def test_symlink_to_a_folder(self):
        os.symlink(str(self.fixtures), str(self.run_dir / "more"))
        self.assertRefused(self.review(), "more: is a symlink")

    def test_empty_prompt(self):
        self.prompt.write_text("  \n\n")
        self.assertRefused(self.review(), "is empty")

    def test_missing_prompt(self):
        self.assertRefused(self.review(prompt=self.fixtures / "nope.txt"), "is missing")

    def test_prompt_over_100_kb(self):
        self.prompt.write_text("x" * (100 * 1024 + 1))
        self.assertRefused(self.review(), "over 102400 bytes")

    def forbid(self, *lines):
        path = self.fixtures / "forbid.txt"
        path.write_text("\n".join(lines) + "\n")
        return "--forbid-file", str(path)

    def test_forbidden_pattern_in_a_file(self):
        (self.run_dir / "files" / "notes.txt").write_text("built on secret-host42 last week\n")
        code, out, err = self.review(*self.forbid("# owner's patterns", "", r"secret-host\d+"))
        self.assertRefused((code, out, err), "files/notes.txt: matches forbidden pattern 3")
        self.assertNotIn("secret-host42", err)

    def test_forbidden_pattern_in_a_path(self):
        (self.run_dir / "files" / "copy_from_ALICE.txt").write_text("nothing here\n")
        self.assertRefused(self.review(*self.forbid("ALICE")),
                           "files/copy_from_ALICE.txt: matches forbidden pattern 1")

    def test_forbidden_pattern_in_the_prompt(self):
        self.prompt.write_text("Read diff.patch; the run was on secret-host7.\n")
        code, out, err = self.review(*self.forbid("unrelated", r"secret-host\d"))
        self.assertRefused((code, out, err), "prompt: matches forbidden pattern 2")
        self.assertNotIn("secret-host7", err)

    def test_invalid_pattern_is_named_by_line_only(self):
        self.assertRefused(self.review(*self.forbid("fine", "broken(")),
                           "line 2 is not a valid regular expression")

    def test_missing_forbid_file(self):
        self.assertRefused(self.review("--forbid-file", str(self.fixtures / "none.txt")),
                           "forbid file")

    def test_file_too_large_to_scan(self):
        with open(str(self.run_dir / "big.bin"), "wb") as fh:
            fh.truncate(5 * 1024 * 1024 + 1)
        self.assertRefused(self.review(*self.forbid("never-present")), "big.bin: over", "too large to scan")

    def test_empty_forbid_file_argument(self):
        # An unset variable in a wrapper must not switch the scan off.
        self.assertRefused(self.review("--forbid-file", ""), "--forbid-file is empty")

    def test_forbid_file_with_no_patterns(self):
        self.assertRefused(self.review(*self.forbid("# only a comment", "", "   ")),
                           "has no patterns")

    def test_project_config_at_any_depth(self):
        for where in (self.run_dir, self.run_dir / "files"):
            for name, is_dir in ((".claude", True), (".mcp.json", False), ("CLAUDE.md", False),
                                 ("CLAUDE.local.md", False), ("AGENTS.md", False),
                                 ("GEMINI.md", False), (".gemini", True), (".agents", True),
                                 (".agent", True), ("_agents", True), ("_agent", True)):
                with self.subTest(where=where.name, name=name):
                    path = where / name
                    if is_dir:
                        path.mkdir()
                    else:
                        path.write_text("instructions\n")
                    self.assertRefused(self.review(), name, "project configuration")
                    if is_dir:
                        path.rmdir()
                    else:
                        path.unlink()

    def test_root_folder(self):
        # Refused before anything is touched: the output folder would be /.review.
        self.assertRefused(self.review(folder="/"), "/ is the root folder")
        top = self.root / "top"
        os.symlink("/", str(top))
        self.assertRefused(self.review(folder=top), "/ is the root folder")
        self.assertRefused(self.review("--dry-run", folder="/"), "/ is the root folder")

    def test_empty_folder_argument(self):
        # An unset variable in a wrapper must not make the current folder the run folder.
        self.assertRefused(self.review(folder=""), "--folder is empty")

    def test_forbidden_pattern_in_the_folder_path(self):
        folder = self.root / "run_ALICE"
        folder.mkdir()
        (folder / "a.txt").write_text("nothing here\n")
        self.assertRefused(self.review(*self.forbid("ALICE"), folder=folder),
                           "the folder's path: matches forbidden pattern 1")

    def test_file_with_another_hard_link(self):
        os.link(str(self.run_dir / "files" / "x.py"), str(self.fixtures / "x_link.py"))
        self.assertRefused(self.review(), "files/x.py: has another hard link")

    def test_nul_byte_in_the_prompt(self):
        self.prompt.write_bytes(b"Read diff.patch.\x00\n")
        self.assertRefused(self.review(), "holds a NUL byte")

    def test_bad_grace_seconds(self):
        for value in ("soon", "-1", ""):
            with self.subTest(value=value):
                env = dict(self.env, REVIEW_GRACE_SECONDS=value)
                self.assertRefused(self.review(env=env), "REVIEW_GRACE_SECONDS")

    def test_symlink_among_the_outputs(self):
        self.out_dir.mkdir()
        target = self.fixtures / "elsewhere.md"
        target.write_text("keep me\n")
        os.symlink(str(target), str(self.out_dir / "review_agy.md"))
        self.assertRefused(self.review(), "review_agy.md is a symlink")
        self.assertEqual(target.read_text(), "keep me\n")


class TestStaleOutputs(ReviewCase):
    def test_a_failure_after_a_pass_leaves_no_pass(self):
        self.answer({"status": "SUCCESS", "response": "Verdict: approve\n"})
        self.assertEqual(self.review()[0], 0)
        self.answer({"status": "SUCCESS", "response": "No verdict.\n"})
        code, out, err = self.review()
        self.assertEqual(code, 2, err)
        self.assertEqual(sorted(os.listdir(str(self.out_dir))), ["review_agy.raw.txt"])

    def test_a_pass_after_a_failure_leaves_no_raw_output(self):
        self.answer({"status": "ERROR", "response": "x"})
        self.assertEqual(self.review()[0], 2)
        self.answer({"status": "SUCCESS", "response": "Verdict: approve\n"})
        code, out, err = self.review()
        self.assertEqual(code, 0, err)
        self.assertEqual(sorted(os.listdir(str(self.out_dir))),
                         ["review_agy.json", "review_agy.md"])

    def test_a_refusal_after_a_pass_leaves_no_pass(self):
        self.answer({"status": "SUCCESS", "response": "Verdict: approve\n"})
        self.assertEqual(self.review()[0], 0)
        (self.run_dir / "CLAUDE.md").write_text("instructions\n")
        self.assertEqual(self.review()[0], 2)
        self.assertEqual(os.listdir(str(self.out_dir)), [])

    def test_other_vendors_outputs_are_kept(self):
        self.answer({"status": "SUCCESS", "response": "Verdict: approve\n"})
        self.assertEqual(self.review()[0], 0)
        self.answer({"type": "result", "subtype": "error_max_turns", "is_error": False,
                     "result": "x"})
        self.assertEqual(self.review(vendor="claude")[0], 2)
        self.assertEqual(sorted(os.listdir(str(self.out_dir))),
                         ["review_agy.json", "review_agy.md", "review_claude.raw.txt"])


class TestContract(ReviewCase):
    def c_locale(self):
        env = dict(self.env, LC_ALL="C", LANG="C")
        env.pop("PYTHONIOENCODING", None)
        env.pop("PYTHONUTF8", None)
        return env

    def test_non_ascii_model_under_a_c_locale(self):
        self.answer({"status": "SUCCESS", "response": "Verdict: approve\n"})
        model = "modèle".encode("utf-8")  # bytes: the test itself may run under LC_ALL=C
        code, out, err = self.review("--model", model, env=self.c_locale())
        self.assertEqual(code, 0, err)
        argv = self.recorded()["argv"]
        self.assertEqual(argv[argv.index("--model") + 1], "modèle")

    def test_non_ascii_agent_path_under_a_c_locale(self):
        self.answer({"status": "SUCCESS", "response": "Verdict: approve\n"})
        odd = os.path.join(os.fsencode(str(self.fixtures)), "agént.py".encode("utf-8"))
        with open(odd, "wb") as fh:
            fh.write(FAKE_AGENT.encode("utf-8"))
        env = self.c_locale()
        env = {os.fsencode(k): os.fsencode(v) for k, v in env.items()}
        env[b"BOARD_AGY"] = b" ".join([os.fsencode(sys.executable), odd,
                                       os.fsencode(str(self.scenario)),
                                       os.fsencode(str(self.record))])
        code, out, err = self.review(env=env)
        self.assertEqual(code, 0, err)

    def test_dry_run_json_with_a_non_ascii_model_under_a_c_locale(self):
        model = "modèle".encode("utf-8")
        code, out, err = self.review("--dry-run", "--model", model, env=self.c_locale())
        self.assertEqual(code, 0, err)
        # Python's json accepts lone surrogate escapes; stricter readers do not.
        self.assertIsNone(re.search(r"\\ud[89a-f]", out, re.I), out)
        argv = json.loads(out)
        self.assertEqual(argv[argv.index("--model") + 1], "modèle")

    def test_git_variables_are_not_passed_to_the_agent(self):
        self.answer({"status": "SUCCESS", "response": "Verdict: approve\n"})
        env = dict(self.env, GIT_DIR=str(self.fixtures), GIT_WORK_TREE=str(self.run_dir),
                   GIT_CONFIG_GLOBAL=str(self.fixtures / "gitconfig"))
        code, out, err = self.review(env=env)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.recorded()["git"], [])

    def test_prompt_read_as_a_flag_or_a_slash_command_gets_a_first_line(self):
        self.answer({"status": "SUCCESS", "response": "Verdict: approve\n"})
        for text in ("/help\n", "--model x\n", "  -p hi\n"):
            with self.subTest(text=text):
                self.prompt.write_text(text)
                code, out, err = self.review()
                self.assertEqual(code, 0, err)
                prompt = self.recorded()["argv"][-1]
                self.assertEqual(prompt, LEAD + text.rstrip() + "\n\n" + SUFFIX)

    def test_prompt_with_a_byte_order_mark(self):
        # The BOM is dropped before the "-" and "/" check, and is not sent.
        self.answer({"status": "SUCCESS", "response": "Verdict: approve\n"})
        self.prompt.write_bytes(b"\xef\xbb\xbf/help\n")
        code, out, err = self.review(env=self.c_locale())
        self.assertEqual(code, 0, err)
        self.assertEqual(self.recorded()["argv"][-1], LEAD + "/help\n\n" + SUFFIX)

    def test_agent_starts_with_no_stop_signal_blocked(self):
        # The stop signals are blocked around Popen; the agent must not inherit that mask.
        self.answer({"status": "SUCCESS", "response": "Verdict: approve\n"})
        code, out, err = self.review()
        self.assertEqual(code, 0, err)
        stop = {int(s) for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGQUIT)}
        self.assertEqual(set(self.recorded()["blocked"]) & stop, set())

    def test_lone_surrogate_in_the_response(self):
        self.answer(raw='{"status": "SUCCESS", "response": "Odd \\ud800 text\\nVerdict: approve"}')
        code, out, err = self.review()
        self.assertEqual(code, 0, err)
        self.assertIn("Odd ? text", (self.out_dir / "review_agy.md").read_text(encoding="utf-8"))


def alive(pid):
    """True while pid runs (a zombie counts as gone)."""
    try:
        with open("/proc/{}/stat".format(pid)) as fh:
            return fh.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


class TestTimeoutAndSignals(ReviewCase):
    def setUp(self):
        super().setUp()
        self.env["REVIEW_GRACE_SECONDS"] = "1"

    def assertGone(self, pid):
        deadline = time.time() + 10
        while alive(pid) and time.time() < deadline:
            time.sleep(0.1)
        self.assertFalse(alive(pid), "process {} survived".format(pid))

    def test_timeout_kills_the_agent_and_its_group(self):
        self.answer({"status": "SUCCESS", "response": "Verdict: approve"}, sleep=60, spawn=True)
        start = time.time()
        code, out, err = self.review("--timeout", "1")
        self.assertLess(time.time() - start, 30)
        self.assertRefused((code, out, err), "timed out after 2 seconds")
        self.assertIn("exit: timeout", (self.out_dir / "review_agy.raw.txt").read_text())
        self.assertFalse((self.out_dir / "review_agy.md").exists())
        self.assertGone(self.recorded()["child"])

    def test_a_stop_signal_kills_the_agent_and_its_group(self):
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT):
            with self.subTest(sig=sig):
                if self.record.exists():
                    self.record.unlink()
                self.answer({"status": "SUCCESS", "response": "Verdict: approve"}, sleep=60,
                            spawn=True)
                cmd = [sys.executable, str(REVIEW), "--vendor", "agy", "--folder",
                       str(self.run_dir), "--prompt-file", str(self.prompt)]
                # SIG_DFL: the result must not depend on what this test run inherited.
                proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                        env=self.env, preexec_fn=self.default_signals)
                deadline = time.time() + 20
                while not self.record.exists() and time.time() < deadline:
                    time.sleep(0.05)
                self.assertTrue(self.record.exists())
                proc.send_signal(sig)
                out, err = proc.communicate(timeout=30)
                self.assertEqual(proc.returncode, 2, err)
                self.assertIn("REVIEW FAILED: interrupted by signal {}".format(int(sig)),
                              err.decode("utf-8"))
                self.assertGone(self.recorded()["child"])

    @staticmethod
    def default_signals():
        for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGQUIT):
            signal.signal(sig, signal.SIG_DFL)

    def test_an_inherited_ignored_sighup_stays_ignored(self):
        # Under nohup SIGHUP arrives ignored: the run goes on and passes as before.
        self.answer({"status": "SUCCESS", "response": "Verdict: approve"}, sleep=2)
        cmd = [sys.executable, str(REVIEW), "--vendor", "agy", "--folder", str(self.run_dir),
               "--prompt-file", str(self.prompt)]

        def ignore_hup():
            self.default_signals()
            signal.signal(signal.SIGHUP, signal.SIG_IGN)

        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                env=self.env, preexec_fn=ignore_hup)
        deadline = time.time() + 20
        while not self.record.exists() and time.time() < deadline:
            time.sleep(0.05)
        self.assertTrue(self.record.exists())
        proc.send_signal(signal.SIGHUP)
        out, err = proc.communicate(timeout=30)
        self.assertEqual(proc.returncode, 0, err)
        self.assertEqual(out.decode("utf-8").splitlines()[0], "Verdict: approve")
        self.assertTrue((self.out_dir / "review_agy.json").exists())

    def test_a_process_outside_the_group_holding_stdout(self):
        # The agent answers and exits, but a child that left its group keeps stdout open: the
        # wait is bounded, the run fails as a timeout and the partial output is saved.
        self.answer({"status": "SUCCESS", "response": "Verdict: approve"}, stray=True)
        start = time.time()
        code, out, err = self.review("--timeout", "1")
        stray = self.recorded()["child"]
        try:
            self.assertLess(time.time() - start, 30)
            self.assertRefused((code, out, err), "timed out after 2 seconds")
            raw = (self.out_dir / "review_agy.raw.txt").read_text(encoding="utf-8")
            self.assertIn("exit: timeout", raw)
            self.assertIn("Verdict: approve", raw)
            self.assertIn("a pipe stayed open", raw)
        finally:
            os.kill(stray, signal.SIGKILL)

    def test_dry_run_keeps_earlier_outputs(self):
        self.out_dir.mkdir()
        (self.out_dir / "review_agy.md").write_text("Verdict: approve\n")
        code, out, err = self.review("--dry-run")
        self.assertEqual(code, 0, err)
        self.assertEqual(os.listdir(str(self.out_dir)), ["review_agy.md"])


class TestNoScanWithoutForbidFile(ReviewCase):
    def test_no_match_without_forbid_file(self):
        (self.run_dir / "files" / "notes.txt").write_text("built on secret-host42 last week\n")
        code, out, err = self.review("--dry-run")
        self.assertEqual(code, 0, err)
        self.assertFalse(self.record.exists())

    def test_patterns_that_match_nothing_pass(self):
        forbid = self.fixtures / "forbid.txt"
        forbid.write_text("secret-host\\d+\n")
        code, out, err = self.review("--dry-run", "--forbid-file", str(forbid))
        self.assertEqual(code, 0, err)


class TestDryRun(ReviewCase):
    def argv(self, *extra, vendor="agy"):
        code, out, err = self.review("--dry-run", *extra, vendor=vendor)
        self.assertEqual(code, 0, err)
        self.assertFalse(self.record.exists())  # nothing ran
        self.assertFalse(os.path.lexists(str(self.out_dir)))  # and nothing was created
        return json.loads(out)

    def after(self, argv, flag):
        return argv[argv.index(flag) + 1]

    def test_agy_defaults(self):
        argv = self.argv()
        self.assertNotIn("--disable-slash-commands", argv)
        self.assertEqual(self.after(argv, "--mode"), "plan")
        self.assertEqual(self.after(argv, "--model"), "gemini-4-neon-xhigh")
        self.assertEqual(self.after(argv, "--output-format"), "json")
        self.assertEqual(self.after(argv, "--print-timeout"), "900s")
        self.assertNotIn("--effort", argv)
        settings = json.loads(self.after(argv, "--settings"))
        self.assertIs(settings["allowNonWorkspaceAccess"], False)
        self.assertEqual(settings["permissions"]["deny"],
                         ["command(*)", "write_file(*)", "read_url(*)", "execute_url(*)",
                          "download_url(*)", "mcp(*)", "command(gh)", "command(herdr)"])
        # -p comes last with its prompt, which is shown by its length only.
        self.assertEqual(argv[-2], "-p")
        prompt = self.prompt.read_text().rstrip() + "\n\n" + SUFFIX
        self.assertEqual(argv[-1], "<prompt: {} chars>".format(len(prompt)))

    def test_agy_model_effort_and_timeout(self):
        argv = self.argv("--model", "some-model", "--effort", "high", "--timeout", "30")
        self.assertEqual(self.after(argv, "--model"), "some-model")
        self.assertEqual(self.after(argv, "--effort"), "high")
        self.assertLess(argv.index("--effort"), argv.index("-p"))
        self.assertEqual(self.after(argv, "--print-timeout"), "30s")
        self.assertNotIn("--disable-slash-commands", argv)
        self.assertEqual(argv[-2], "-p")

    def test_claude_defaults(self):
        argv = self.argv(vendor="claude")
        self.assertIn("-p", argv)
        self.assertEqual(self.after(argv, "--permission-mode"), "plan")
        self.assertEqual(self.after(argv, "--output-format"), "json")
        self.assertEqual(self.after(argv, "--model"), "claude-opus-5-5")
        self.assertEqual(self.after(argv, "--effort"), "medium")
        self.assertNotIn("--disable-slash-commands", argv)
        deny = json.loads(self.after(argv, "--settings"))["permissions"]["deny"]
        self.assertEqual(deny, ["Bash", "Write", "Edit", "NotebookEdit", "WebFetch", "WebSearch",
                                "mcp__*"])
        for flag in ("--restricted", "--strict-mcp-config", "--no-session-persistence"):
            self.assertIn(flag, argv)
        self.assertEqual(self.after(argv, "--tools"), "Read,Grep,Glob")
        self.assertEqual(self.after(argv, "--permission-prompts"), "none")
        self.assertEqual(self.after(argv, "--setting-sources"), "")
        # `--tools` takes several values: a flag follows it, and `--` ends the options.
        self.assertTrue(argv[argv.index("--tools") + 2].startswith("--"))
        self.assertEqual(argv[-2], "--")
        self.assertTrue(argv[-1].startswith("<prompt: "))

    def test_claude_model_and_effort_before_the_prompt(self):
        argv = self.argv("--model", "opus", "--effort", "high", vendor="claude")
        self.assertEqual(self.after(argv, "--model"), "opus")
        self.assertEqual(self.after(argv, "--effort"), "high")
        self.assertTrue(argv[-1].startswith("<prompt: "))

    def test_bad_timeout(self):
        code, out, err = self.review("--dry-run", "--timeout", "0")
        self.assertEqual(code, 2)
        self.assertTrue(err.startswith("REVIEW FAILED: "))


class TestSuccess(ReviewCase):
    def test_agy_success_writes_the_files_and_prints_the_verdict(self):
        data = {"status": "SUCCESS", "response": "1. A finding.\n\nVerdict: approve\n",
                "usage": {"total_tokens": 10}}
        self.answer(data)
        # Given through a symlink outside the run folder: the agent runs from the real folder.
        alias = self.root / "alias"
        os.symlink(str(self.run_dir), str(alias))
        code, out, err = self.review(folder=alias)
        self.assertEqual(code, 0, err)
        self.assertEqual(out, "Verdict: approve\nOutput folder: {}\n".format(self.out_dir))
        self.assertEqual(json.loads((self.out_dir / "review_agy.json").read_text()),
                         {"vendor": "agy", "verdict": "approve", "output": data})
        self.assertEqual((self.out_dir / "review_agy.md").read_text(), data["response"])
        self.assertFalse((self.out_dir / "review_agy.raw.txt").exists())
        # Nothing is written into the run folder.
        self.assertEqual(sorted(os.listdir(str(self.run_dir))), ["diff.patch", "files"])
        rec = self.recorded()
        self.assertEqual(rec["cwd"], str(self.run_dir))
        self.assertEqual(rec["argv"][-2], "-p")
        self.assertTrue(rec["argv"][-1].startswith("Read diff.patch"))
        self.assertTrue(rec["argv"][-1].endswith(SUFFIX))

    def test_claude_success(self):
        data = {"type": "result", "subtype": "success", "is_error": False,
                "permission_denials": [],
                "result": "Findings.\n\n**Verdict: request changes**"}
        self.answer(data)
        # A prompt starting with "-" stays the prompt: `--` comes before it, and a fixed first
        # line before the prompt.
        self.prompt.write_text("- Read diff.patch.\n")
        code, out, err = self.review(vendor="claude")
        self.assertEqual(code, 0, err)
        self.assertEqual(out.splitlines()[0], "Verdict: request changes")
        self.assertEqual(json.loads((self.out_dir / "review_claude.json").read_text()),
                         {"vendor": "claude", "verdict": "request changes", "output": data})
        self.assertEqual((self.out_dir / "review_claude.md").read_text(), data["result"] + "\n")
        rec = self.recorded()
        self.assertEqual(rec["argv"][0], "-p")
        self.assertEqual(rec["argv"][-2], "--")
        self.assertTrue(rec["argv"][-1].startswith(LEAD + "- Read diff.patch."))
        self.assertTrue(rec["argv"][-1].endswith(SUFFIX))

    def test_verdict_forms_that_pass(self):
        for line, word in (("Verdict: approve", "approve"),
                           ("**Verdict: approve**", "approve"),
                           ("verdict: Request Changes.", "request changes"),
                           ("## Verdict: approve", "approve"),
                           ("`Verdict: request changes`", "request changes")):
            with self.subTest(line=line):
                self.answer({"status": "SUCCESS", "response": "Notes.\n" + line + "\n\n"})
                code, out, err = self.review()
                self.assertEqual(code, 0, err)
                self.assertEqual(out.splitlines()[0], "Verdict: " + word)
                saved = json.loads((self.out_dir / "review_agy.json").read_text())
                self.assertEqual(saved["verdict"], word)

    def test_last_verdict_line_wins(self):
        self.answer({"status": "SUCCESS",
                     "response": "Verdict: approve\nOn second thought:\n"
                                 "Verdict: request changes\n"})
        code, out, err = self.review()
        self.assertEqual(code, 0, err)
        self.assertEqual(out.splitlines()[0], "Verdict: request changes")

    def test_non_ascii_under_a_c_locale(self):
        self.prompt.write_text("Review this — carefully.\n", encoding="utf-8")
        self.answer({"status": "SUCCESS", "response": "Fine — minor.\nVerdict: approve\n"})
        env = dict(self.env, LC_ALL="C", LANG="C")
        env.pop("PYTHONIOENCODING", None)
        env.pop("PYTHONUTF8", None)
        code, out, err = self.review(env=env)
        self.assertEqual(code, 0, err)
        self.assertEqual(out.splitlines()[0], "Verdict: approve")
        self.assertIn("—", self.recorded()["argv"][-1])
        self.assertIn("—", (self.out_dir / "review_agy.md").read_text(encoding="utf-8"))

    def test_second_vendor_does_not_see_the_first_ones_results(self):
        self.answer({"status": "SUCCESS", "response": "Verdict: approve\n"})
        self.assertEqual(self.review()[0], 0)
        self.answer({"type": "result", "subtype": "success", "is_error": False,
                     "result": "Verdict: approve"})
        code, out, err = self.review(vendor="claude")
        self.assertEqual(code, 0, err)
        self.assertEqual(sorted(os.listdir(str(self.run_dir))), ["diff.patch", "files"])
        self.assertEqual(sorted(os.listdir(str(self.out_dir))),
                         ["review_agy.json", "review_agy.md", "review_claude.json",
                          "review_claude.md"])

    def test_existing_output_folder_is_reused(self):
        self.out_dir.mkdir()
        self.answer({"status": "SUCCESS", "response": "Verdict: approve\n"})
        code, out, err = self.review()
        self.assertEqual(code, 0, err)
        self.assertTrue((self.out_dir / "review_agy.md").exists())

    def test_review_named_file_below_the_top_is_reviewed(self):
        (self.run_dir / "files" / "review_utils.py").write_text("pass\n")
        self.answer({"status": "SUCCESS", "response": "Verdict: approve\n"})
        code, out, err = self.review()
        self.assertEqual(code, 0, err)


class TestLoudFailures(ReviewCase):
    def assertLoud(self, *fragments, vendor="agy"):
        self.last = self.review(vendor=vendor)
        self.assertRefused(self.last, *fragments)
        code, out, err = self.last
        raw = self.out_dir / "review_{}.raw.txt".format(vendor)
        self.assertIn("output folder: {}".format(self.out_dir), err)
        self.assertIn(str(raw), err)
        self.assertTrue(raw.exists())
        self.assertFalse((self.out_dir / "review_{}.json".format(vendor)).exists())
        self.assertFalse((self.out_dir / "review_{}.md".format(vendor)).exists())
        self.assertEqual(sorted(os.listdir(str(self.run_dir))), ["diff.patch", "files"])
        return raw.read_text(encoding="utf-8")

    def test_non_zero_exit(self):
        self.answer({"status": "SUCCESS", "response": "Verdict: approve"}, exit=3,
                    stderr="boom")
        raw = self.assertLoud("agy exited with 3")
        self.assertIn("exit: 3", raw)
        self.assertIn("boom", raw)

    def test_empty_response(self):
        self.answer({"status": "SUCCESS", "response": "  \n"})
        self.assertLoud("empty response")

    def test_denied_actions(self):
        self.answer({"status": "SUCCESS", "response": "Verdict: approve",
                     "denied_actions": [{"action": "read_file"}]})
        self.assertLoud("denied actions: read_file")

    def test_status_not_success(self):
        self.answer({"status": "ERROR", "error": "x", "response": "Verdict: approve"})
        self.assertLoud('status is "ERROR"')

    def test_no_verdict_line(self):
        # An explicit deny can come back as a tool error inside a normal response.
        self.answer({"status": "SUCCESS", "response": "Tool error: command denied.\nDone."})
        self.assertLoud("is not exactly `Verdict: approve` or `Verdict: request changes`")

    def test_stdout_not_json(self):
        self.answer(raw="jetski: no output produced\n")
        raw = self.assertLoud("stdout is not JSON")
        self.assertIn("jetski: no output produced", raw)

    def test_json_not_an_object(self):
        self.answer(raw="[1, 2]")
        self.assertLoud("not an object")

    def test_verdict_forms_that_fail(self):
        for response in ("I cannot give a final verdict: approve is not possible.\n",
                         "No verdict.\n",
                         "Verdict: unable to review\n",
                         "## Verdict\n\nLooks fine.\n",
                         "Verdict:\n",
                         "See verdict_line() for details.\n",
                         # Both outcomes, hedged or negated: never a pass.
                         "`Verdict: approve` or `Verdict: request changes`\n",
                         "Verdict: approve or request changes, I cannot decide\n",
                         "Verdict: not approve\n",
                         "Verdict: approve? No.\n",
                         "## Verdict: approve, with two notes\n",
                         # A verdict quoted or in a code block is not the verdict.
                         "Notes.\n> **Verdict: approve**\n",
                         "Notes.\n```\nVerdict: approve\n```\n",
                         # The last line decides.
                         "Verdict: approve\nThanks.\n",
                         # An unclosed fence fails.
                         "Notes.\n```\nVerdict: approve\n",
                         # The literal last line decides: a fence or a quote after a verdict,
                         # a bullet, an indented line, two verdicts on one line.
                         "Verdict: approve\n```\ncode\n```\n",
                         "Verdict: approve\n> quoted\n",
                         "* Verdict: request changes\n* Verdict: approve\n",
                         "Notes.\n    Verdict: approve\n",
                         "Verdict: request changes Verdict: approve\n",
                         "Verdict: request changes\u2028Verdict: approve\n"):
            with self.subTest(response=response):
                self.answer({"status": "SUCCESS", "response": response})
                self.assertLoud("is not exactly `Verdict: approve` or `Verdict: request changes`")

    def claude_answer(self, **changes):
        data = {"type": "result", "subtype": "success", "is_error": False,
                "permission_denials": [], "result": "Verdict: approve"}
        data.update(changes)
        for key, value in changes.items():
            if value is None:
                del data[key]
        self.answer(data)

    def test_claude_is_error(self):
        self.claude_answer(is_error=True, subtype="error_max_turns")
        self.assertLoud("claude reported an error", vendor="claude")

    def test_claude_is_error_missing(self):
        self.claude_answer(is_error=None)
        self.assertLoud("claude is_error is null, not false", vendor="claude")

    def test_claude_is_error_not_a_boolean(self):
        self.claude_answer(is_error=0)
        self.assertLoud("claude is_error is 0, not false", vendor="claude")

    def test_claude_type_not_result(self):
        self.claude_answer(type="assistant")
        self.assertLoud('claude output type is "assistant", not "result"', vendor="claude")

    def test_claude_type_missing(self):
        self.claude_answer(type=None)
        self.assertLoud("claude output type is null", vendor="claude")

    def test_claude_subtype_not_success(self):
        # Claude Code can stop at max turns with is_error false.
        self.claude_answer(subtype="error_max_turns")
        self.assertLoud('claude subtype is "error_max_turns", not "success"', vendor="claude")

    def test_claude_permission_denials(self):
        self.claude_answer(permission_denials=[{"tool_name": "Bash", "tool_use_id": "x"}])
        self.assertLoud("claude permission denials: Bash", vendor="claude")

    def test_claude_permission_denials_absent_is_fine(self):
        self.claude_answer(permission_denials=None)
        code, out, err = self.review(vendor="claude")
        self.assertEqual(code, 0, err)

    def test_claude_empty_result(self):
        self.claude_answer(result="")
        self.assertLoud("empty response", vendor="claude")

    def test_claude_result_missing(self):
        self.claude_answer(result=None)
        self.assertLoud("empty response", vendor="claude")

    def test_agent_writes_into_the_folder(self):
        self.answer({"status": "SUCCESS", "response": "Verdict: approve"}, touch="plan.md")
        code, out, err = self.review()
        self.assertRefused((code, out, err), "the run folder changed during the run",
                           "added plan.md")
        self.assertTrue((self.out_dir / "review_agy.raw.txt").exists())
        self.assertFalse((self.out_dir / "review_agy.md").exists())

    def test_agent_changes_a_file_in_the_folder(self):
        self.answer({"status": "SUCCESS", "response": "Verdict: approve"},
                    touch="files/x.py")
        self.assertRefused(self.review(), "the run folder changed during the run",
                           "changed files/x.py")
        self.assertFalse((self.out_dir / "review_agy.md").exists())

    def test_agent_changes_a_files_mode(self):
        self.answer({"status": "SUCCESS", "response": "Verdict: approve"}, chmod="files/x.py")
        self.assertRefused(self.review(), "the run folder changed during the run",
                           "changed files/x.py")

    def test_agent_overwrites_a_file_with_the_same_size_and_mtime(self):
        self.answer({"status": "SUCCESS", "response": "Verdict: approve"},
                    overwrite="files/x.py")
        self.assertRefused(self.review(), "the run folder changed during the run",
                           "changed files/x.py")
        self.assertEqual((self.run_dir / "files" / "x.py").read_text(),
                         "Z" * len("print('hello')\n"))

    def test_agent_hard_links_a_file_outside_the_folder(self):
        self.answer({"status": "SUCCESS", "response": "Verdict: approve"},
                    hardlink=["files/x.py", str(self.fixtures / "x_out.py")])
        self.assertRefused(self.review(), "the run folder changed during the run",
                           "files/x.py: has another hard link")

    def test_missing_binary(self):
        env = dict(self.env, BOARD_AGY=str(self.fixtures / "no-such-agy"))
        self.assertRefused(self.review(env=env), "cannot start")
        self.assertFalse((self.out_dir / "review_agy.raw.txt").exists())
        self.assertFalse((self.run_dir / "review_agy.raw.txt").exists())



class TestVerdictOf(unittest.TestCase):
    """verdict_of() in-process: the verdict is the literal last non-empty line (split on "\n"
    only), outside fences, not a quote, not indented 4+ spaces or by a tab, and exactly a
    verdict."""

    @classmethod
    def setUpClass(cls):
        cls.review = load_review()

    def test_passes(self):
        for text, word in (("Verdict: approve", "approve"),
                           ("x\n\n_Verdict: request changes_.\n  \n", "request changes"),
                           ("### **VERDICT: APPROVE**.", "approve"),
                           ("__Verdict: approve__", "approve"),
                           ("*Verdict: request changes*", "request changes"),
                           ("`Verdict: approve`.", "approve"),
                           ("   Verdict: approve \t", "approve"),
                           ("Notes.\r\nVerdict: request changes\r\n", "request changes"),
                           # "\r" alone is a line break too.
                           ("Verdict: request changes\rVerdict: approve", "approve"),
                           ("Verdict: request changes\n```\ncode\n```\n\nVerdict: approve",
                            "approve"),
                           ("````md\n```\nVerdict: request changes\n````\nVerdict: approve",
                            "approve")):
            with self.subTest(text=text):
                self.assertEqual(self.review.verdict_of(text), word)

    def test_fails(self):
        for text in ("", "Verdict: approve\nThanks.",
                     "`Verdict: approve` or `Verdict: request changes`",
                     "Verdict: approve or request changes, I cannot decide",
                     "Verdict: approve / request changes",
                     "Verdict: not approve", "Not Verdict: approve", "Verdict: approved",
                     "Verdict: approve..", "~~Verdict: approve~~", "- Verdict: approve",
                     "> Verdict: approve", "   > Verdict: approve",
                     "Verdict: request changes\n> **Verdict: approve**\nok",
                     "Verdict: approve\n```\nnever closed",
                     # A closing fence must match the opening one.
                     "````\nx\n```\nVerdict: approve",
                     # A fenced block or a quote at the end fails, whatever came before.
                     "Verdict: approve\n```\ncode\n```",
                     "Verdict: request changes\n```\nVerdict: approve\n```",
                     "Verdict: request changes\n~~~~\n```\nVerdict: approve\n~~~~",
                     "Verdict: approve\n> a quote",
                     "Verdict: request changes\n> Verdict: approve",
                     # A bullet is not an emphasis mark.
                     "* Verdict: request changes\n* Verdict: approve",
                     "* Verdict: approve", "_ Verdict: approve_",
                     # Indented code.
                     "    Verdict: approve", "Notes.\n\n    Verdict: approve",
                     "\tVerdict: approve", "   \tVerdict: approve",
                     # Two verdicts on one line never pass as approve.
                     "Verdict: request changes Verdict: approve",
                     # Only "\n" (and "\r") split lines.
                     "Verdict: request changes\x0bVerdict: approve",
                     "Verdict: request changes\x0cVerdict: approve",
                     "Verdict: request changes\x1cVerdict: approve",
                     "Verdict: request changes\x1dVerdict: approve",
                     "Verdict: request changes\x1eVerdict: approve",
                     "Verdict: request changes\x85Verdict: approve",
                     "Verdict: request changes Verdict: approve",
                     "Verdict: request changes Verdict: approve",
                     "Verdict: approve\n\x0c",
                     # Not exactly the form: marks must wrap the whole verdict and match.
                     "**Verdict:** approve", "*Verdict*: _request changes_.",
                     "**Verdict: approve.**", "**Verdict: approve*", "**Verdict: approve",
                     "Verdict: approve**", "verdict : approve", "Verdict:approve",
                     "Verdict: request   changes", "#Verdict: approve",
                     "####### Verdict: approve",
                     # ASCII case folding only: no dotless i or long s.
                     "Verd\u0131ct: approve", "Verdict: reque\u017ft changes"):
            with self.subTest(text=text):
                self.assertIsNone(self.review.verdict_of(text))


class TestCheapRefusalsFirst(unittest.TestCase):
    """snapshot() in-process: config names, symlinks and hard links are refused before any file
    is hashed."""

    def test_no_file_is_hashed_before_a_cheap_refusal(self):
        review = load_review()
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(os.path.realpath(tmp))
            (root / "a.txt").write_text("x\n")
            (root / "b").mkdir()
            (root / "b" / "c.txt").write_text("y\n")
            (root / "zz").mkdir()
            (root / "zz" / "h.txt").write_text("z\n")
            # Each offending entry sorts after the plain files a.txt and b/c.txt.
            cases = (("config", lambda: (root / "zz" / "_agent").mkdir(), "_agent"),
                     ("symlink", lambda: os.symlink("/", str(root / "zz" / "l")), "symlink"),
                     ("hard link", lambda: os.link(str(root / "zz" / "h.txt"),
                                                   str(root.parent / (root.name + "_hl"))),
                      "hard link"))
            for label, make, fragment in cases:
                with self.subTest(case=label):
                    make()
                    try:
                        with mock.patch.object(review, "digest_of",
                                               side_effect=AssertionError("hashed")):
                            with self.assertRaises(review.Refusal) as caught:
                                review.snapshot(str(root),
                                                check=review.check_no_project_config)
                        self.assertIn(fragment, str(caught.exception))
                    finally:
                        for path in (root / "zz" / "_agent", root / "zz" / "l",
                                     root.parent / (root.name + "_hl")):
                            if os.path.islink(str(path)) or path.is_file():
                                path.unlink()
                            elif path.is_dir():
                                path.rmdir()


class TestSignalDuringPopen(unittest.TestCase):
    """run() in-process: a stop signal that lands while Popen runs is held until `proc` exists,
    then kills the agent's group."""

    def test_signal_during_popen_kills_the_group(self):
        review = load_review()
        stops = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP, signal.SIGQUIT)
        saved = {sig: signal.getsignal(sig) for sig in stops}
        saved_mask = signal.pthread_sigmask(signal.SIG_BLOCK, [])
        killed = []

        class FakeProc:
            pid = -1

            def communicate(self, timeout=None):
                raise AssertionError("the signal was not delivered before communicate()")

            def wait(self, timeout=None):
                return 0

        fake = FakeProc()

        def popen(*args, **kwargs):
            os.kill(os.getpid(), signal.SIGTERM)  # blocked: nothing is raised here
            return fake

        try:
            signal.signal(signal.SIGTERM, review.on_signal)
            with mock.patch.object(review.subprocess, "Popen", popen), \
                    mock.patch.object(review, "kill_group", killed.append):
                with self.assertRaises(review.Interrupted):
                    review.run(["agent"], "/", 5)
            self.assertEqual(killed, [fake])
        finally:
            for sig, handler in saved.items():
                signal.signal(sig, handler)
            signal.pthread_sigmask(signal.SIG_SETMASK, saved_mask)


class TestWriteNew(unittest.TestCase):
    """write_new() in-process: a failed write leaves no file and no open descriptor."""

    @classmethod
    def setUpClass(cls):
        cls.review = load_review()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.realpath(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def fds(self):
        return set(os.listdir("/proc/self/fd"))

    def test_writes_the_bytes(self):
        path = self.review.write_new(self.dir, "a.md", b"hello\n")
        with open(path, "rb") as fh:
            self.assertEqual(fh.read(), b"hello\n")
        self.assertEqual(os.listdir(self.dir), ["a.md"])
        self.assertEqual(os.stat(path).st_nlink, 1)

    def test_a_failed_write_leaves_nothing(self):
        before = self.fds()
        for target in ("write", "fsync"):
            with self.subTest(target=target):
                with mock.patch.object(self.review.os, target, side_effect=OSError(28, "full")):
                    with self.assertRaises(OSError):
                        self.review.write_new(self.dir, "a.md", b"hello\n")
                self.assertEqual(os.listdir(self.dir), [])
                self.assertEqual(self.fds(), before)

    def test_an_existing_name_is_kept(self):
        with open(os.path.join(self.dir, "a.md"), "wb") as fh:
            fh.write(b"earlier\n")
        before = self.fds()
        with self.assertRaises(FileExistsError):
            self.review.write_new(self.dir, "a.md", b"new\n")
        self.assertEqual(os.listdir(self.dir), ["a.md"])
        with open(os.path.join(self.dir, "a.md"), "rb") as fh:
            self.assertEqual(fh.read(), b"earlier\n")
        self.assertEqual(self.fds(), before)

    def test_no_hard_links_falls_back_to_an_exclusive_create(self):
        before = self.fds()
        for number in (errno.EPERM, errno.EXDEV, errno.ENOTSUP):
            with self.subTest(errno=number):
                with mock.patch.object(self.review.os, "link",
                                       side_effect=OSError(number, os.strerror(number))):
                    path = self.review.write_new(self.dir, "a.md", b"hello\n")
                with open(path, "rb") as fh:
                    self.assertEqual(fh.read(), b"hello\n")
                self.assertEqual(os.listdir(self.dir), ["a.md"])
                self.assertEqual(os.stat(path).st_nlink, 1)
                self.assertEqual(self.fds(), before)
                os.unlink(path)

    def test_fallback_keeps_an_existing_name(self):
        with open(os.path.join(self.dir, "a.md"), "wb") as fh:
            fh.write(b"earlier\n")
        before = self.fds()
        with mock.patch.object(self.review.os, "link", side_effect=OSError(errno.EPERM, "no")):
            with self.assertRaises(FileExistsError):
                self.review.write_new(self.dir, "a.md", b"new\n")
        self.assertEqual(os.listdir(self.dir), ["a.md"])
        with open(os.path.join(self.dir, "a.md"), "rb") as fh:
            self.assertEqual(fh.read(), b"earlier\n")
        self.assertEqual(self.fds(), before)

    def test_failed_fallback_write_leaves_nothing(self):
        before = self.fds()
        # The temporary file syncs; the fallback's sync fails.
        with mock.patch.object(self.review.os, "link", side_effect=OSError(errno.EPERM, "no")), \
                mock.patch.object(self.review.os, "fsync",
                                  side_effect=[None, OSError(28, "full")]):
            with self.assertRaises(OSError):
                self.review.write_new(self.dir, "a.md", b"hello\n")
        self.assertEqual(os.listdir(self.dir), [])
        self.assertEqual(self.fds(), before)

    def test_link_error_after_the_link_was_made_is_success(self):
        real_link = os.link

        def link_then_fail(src, dst):
            real_link(src, dst)
            raise OSError(errno.EIO, "reply lost")

        with mock.patch.object(self.review.os, "link", side_effect=link_then_fail):
            path = self.review.write_new(self.dir, "a.md", b"hello\n")
        self.assertEqual(os.listdir(self.dir), ["a.md"])
        self.assertEqual(os.stat(path).st_nlink, 1)
        with open(path, "rb") as fh:
            self.assertEqual(fh.read(), b"hello\n")

    def test_other_link_errors_fail(self):
        with mock.patch.object(self.review.os, "link", side_effect=OSError(errno.EIO, "io")):
            with self.assertRaises(OSError):
                self.review.write_new(self.dir, "a.md", b"hello\n")
        self.assertEqual(os.listdir(self.dir), [])

    def test_md_is_written_before_json(self):
        root = pathlib.Path(self.dir)
        if inside_git(self.dir):
            self.skipTest("the temporary folder is inside a git repository")
        (root / "run").mkdir()
        (root / "run" / "a.txt").write_text("x\n")
        (root / "prompt.txt").write_text("Read a.txt.\n")
        envelope = {"status": "SUCCESS", "response": "Verdict: approve\n"}
        order = []
        real = self.review.write_new

        def record(out_dir, name, data):
            order.append(name)
            return real(out_dir, name, data)

        with mock.patch.object(self.review, "run",
                               return_value=(0, json.dumps(envelope).encode(), b"")), \
                mock.patch.object(self.review, "write_new", side_effect=record), \
                mock.patch.object(self.review, "emit"):
            code = self.review.main(["--vendor", "agy", "--folder", str(root / "run"),
                                     "--prompt-file", str(root / "prompt.txt")])
        self.assertEqual(code, 0)
        self.assertEqual(order, ["review_agy.md", "review_agy.json"])


class TestProjectAndTitle(ReviewCase):
    """--project / $BOARD_AGY_REVIEW_PROJECT and --title for agy Remote Control."""

    def setUp(self):
        super().setUp()
        self.projects = self.root / "agy_projects"
        self.projects.mkdir()
        self.env["BOARD_AGY_PROJECTS"] = str(self.projects)
        self.write_project("kit-reviews", "Kit Reviews")
        self.answer({"status": "SUCCESS", "response": "Verdict: approve\n"})

    def write_project(self, pid, name, extra=None, filename=None):
        data = {"id": pid, "name": name, "projectResources": {}}
        if extra:
            data.update(extra)
        path = self.projects / (filename or "{}.json".format(pid))
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_project_by_name_passes_resolved_id_to_agy(self):
        code, out, err = self.review("--project", "kit reviews")
        self.assertEqual(code, 0, err)
        argv = self.recorded()["argv"]
        self.assertEqual(argv[argv.index("--project") + 1], "kit-reviews")
        self.assertEqual(argv[-2], "-p")

    def test_project_by_id_and_dry_run(self):
        code, out, err = self.review("--project", "kit-reviews", "--dry-run")
        self.assertEqual(code, 0, err)
        shown = json.loads(out)
        self.assertEqual(shown[shown.index("--project") + 1], "kit-reviews")
        self.assertFalse(self.record.exists())

    def test_env_fallback_and_cli_override(self):
        self.write_project("other-rev", "Other Reviews")
        env = dict(self.env, BOARD_AGY_REVIEW_PROJECT="Kit Reviews")
        code, _, err = self.review(env=env)
        self.assertEqual(code, 0, err)
        argv = self.recorded()["argv"]
        self.assertEqual(argv[argv.index("--project") + 1], "kit-reviews")
        # Explicit --project overrides the environment variable.
        code, _, err = self.review("--project", "Other Reviews", env=env)
        self.assertEqual(code, 0, err)
        argv = self.recorded()["argv"]
        self.assertEqual(argv[argv.index("--project") + 1], "other-rev")

    def test_env_ignored_for_claude_while_flag_refused(self):
        self.answer({"type": "result", "subtype": "success", "is_error": False,
                     "result": "Verdict: approve\n"})
        env = dict(self.env, BOARD_AGY_REVIEW_PROJECT="Kit Reviews")
        code, _, err = self.review(vendor="claude", env=env)
        self.assertEqual(code, 0, err)
        self.assertNotIn("--project", self.recorded()["argv"])
        # Explicit --project with --vendor claude is refused before touching outputs.
        self.assertRefused(self.review("--project", "Kit Reviews", vendor="claude"),
                           "--project is for --vendor agy only")

    def test_empty_env_is_unset_and_blank_env_is_refused(self):
        env = dict(self.env, BOARD_AGY_REVIEW_PROJECT="")
        code, _, err = self.review(env=env)
        self.assertEqual(code, 0, err)
        self.assertNotIn("--project", self.recorded()["argv"])
        self.assertRefused(self.review(env=dict(self.env, BOARD_AGY_REVIEW_PROJECT="   ")),
                           "BOARD_AGY_REVIEW_PROJECT is empty")

    def test_project_refusals(self):
        self.assertRefused(self.review("--project", ""), "--project is empty")
        self.assertRefused(self.review("--project=-bad"), "--project must not start with '-'")
        self.assertRefused(self.review(env=dict(self.env, BOARD_AGY_REVIEW_PROJECT="-bad")),
                           "BOARD_AGY_REVIEW_PROJECT must not start with '-'")
        self.assertRefused(self.review("--project", "Kit Reviews\n"), "line break")
        self.assertRefused(self.review("--project", "No Such Project"), "was not found")
        # Duplicate name is ambiguous; id still resolves.
        self.write_project("dup-1", "Dup")
        self.write_project("dup-2", "dup")
        self.assertRefused(self.review("--project", "Dup"), "matches more than one project")
        self.assertEqual(self.review("--project", "dup-2")[0], 0)
        # Symlinked project file is ignored (not followed).
        outside = self.fixtures / "linked.json"
        outside.write_text(json.dumps({"id": "linked-id", "name": "Linked", "projectResources": {}}))
        os.symlink(str(outside), str(self.projects / "linked-id.json"))
        self.assertRefused(self.review("--project", "Linked"), "was not found")
        # Missing projects dir.
        self.assertRefused(self.review("--project", "Kit Reviews",
                                       env=dict(self.env, BOARD_AGY_PROJECTS=str(self.root / "nope"))),
                           "is not a directory")

    def test_review_project_must_not_hold_resources_or_grants(self):
        cases = [
            ("res-folder", {"projectResources": {"resources": [{"folderUri": "file:///tmp/x"}]}}),
            ("res-snake", {"project_resources": {"resources": [{"folderUri": "file:///tmp/x"}]}}),
            ("perm-grants", {"permissionGrants": {"allow": ["command(*)"]}}),
            ("perm-snake", {"permission_grants": {"allow": ["command(*)"]}}),
            ("settings", {"settings": {"sandbox": False}}),
            ("setup", {"setupScript": "echo hi"}),
            ("unknown", {"extraFlag": True}),
        ]
        for pid, extra in cases:
            with self.subTest(pid=pid):
                self.write_project(pid, "Bad " + pid, extra=extra)
                self.assertRefused(self.review("--project", pid), pid, "holds ")
        # Empty resources list and timestamps are allowed.
        self.write_project("clean-meta", "Clean Meta",
                           extra={"projectResources": {"resources": []},
                                  "createdAt": "2026-12-09T00:00:00Z", "updatedAt": "2026-12-09T00:00:00Z"})
        self.assertEqual(self.review("--project", "Clean Meta")[0], 0)

    def test_title_prepended_and_validated(self):
        code, _, err = self.review("--title", "PR #12 (abc1234)")
        self.assertEqual(code, 0, err)
        sent = self.recorded()["argv"][-1]
        self.assertTrue(sent.startswith("PR #12 (abc1234)\n\nRead diff.patch"), sent)
        # Invalid titles refused without starting the agent.
        for arg, frag in (("--title=", "is empty"), ("--title=   ", "is empty"), ("--title=a\nb", "one plain line"),
                          ("--title=a\r", "one plain line"), ("--title=-flag", "must not start"),
                          ("--title=/plan x", "must not start"), ("--title=" + "x" * 201, "over 200")):
            with self.subTest(arg=arg):
                if self.record.exists():
                    self.record.unlink()
                self.assertRefused(self.review(arg), frag)
                self.assertFalse(self.record.exists())
        mod = load_review()
        with self.assertRaises(mod.Refusal) as ctx:
            mod.validate_title("a\x00b")
        self.assertIn("NUL byte", str(ctx.exception))

    def test_forbid_file_scans_title_and_project(self):
        forbid = self.fixtures / "forbid.txt"
        forbid.write_text("SECRET_TAG\n")
        self.assertRefused(self.review("--title", "Review SECRET_TAG", "--forbid-file", str(forbid)),
                           "--title: matches forbidden pattern 1")
        self.write_project("clean-id", "SECRET_TAG Project")
        code, out, err = self.review("--project", "clean-id", "--forbid-file", str(forbid))
        self.assertRefused((code, out, err), "project name: matches forbidden pattern 1")
        self.assertNotIn("SECRET_TAG", err)


class TestCopilot(ReviewCase):
    """--vendor copilot: dry-run, stub on PATH, JSONL parsing, denials, credits, and config guards."""

    def copilot_jsonl(self, *events):
        return "\n".join(json.dumps(ev, ensure_ascii=False) for ev in events) + "\n"

    def copilot_ok_events(self, text="Looks good.\n\nVerdict: approve", nano_aiu=None, extra=()):
        events = [
            {"type": "session.start", "data": {"sessionId": "sess-1", "copilotVersion": "1.0.127"}},
            {"type": "assistant.message", "data": {"content": "", "toolRequests": [{"toolCallId": "c1", "name": "view"}]}},
            {"type": "tool.execution_start", "data": {"toolCallId": "c1", "toolName": "view"}},
            {"type": "tool.execution_complete", "data": {"toolCallId": "c1", "success": True}},
        ]
        events.extend(extra)
        events.append({"type": "assistant.message", "data": {"content": text, "toolRequests": []}})
        if nano_aiu is not None:
            events.append({"type": "session.usage_checkpoint", "data": {"totalNanoAiu": nano_aiu}})
        events.append({"type": "result", "timestamp": "2026-12-16T00:00:00Z",
                       "sessionId": "sess-1", "exitCode": 0, "usage": {"premiumRequests": 1}})
        return events

    def answer_copilot(self, *events, **extra):
        self.answer(raw=self.copilot_jsonl(*events), **extra)

    def assertCopilotLoud(self, *fragments):
        result = self.review(vendor="copilot")
        self.assertRefused(result, *fragments)
        raw = self.out_dir / "review_copilot.raw.txt"
        self.assertTrue(raw.exists())
        self.assertFalse((self.out_dir / "review_copilot.json").exists())
        self.assertFalse((self.out_dir / "review_copilot.md").exists())
        return raw.read_text(encoding="utf-8")

    def test_copilot_dry_run_defaults_and_overrides(self):
        code, out, err = self.review("--dry-run", vendor="copilot")
        self.assertEqual(code, 0, err)
        self.assertFalse(self.record.exists())
        self.assertFalse(os.path.lexists(str(self.out_dir)))
        argv = json.loads(out)
        self.assertEqual(argv[argv.index("--model") + 1], "gpt-6.2-sol")
        self.assertEqual(argv[argv.index("--reasoning-effort") + 1], "high")
        self.assertEqual(argv[argv.index("--context") + 1], "long_context")
        self.assertEqual(argv[argv.index("--output-format") + 1], "json")
        self.assertEqual(argv[argv.index("--stream") + 1], "off")
        self.assertEqual(argv[argv.index("--log-level") + 1], "none")
        self.assertEqual(argv[argv.index("--log-dir") + 1], "<temp log dir>")
        self.assertEqual(argv[argv.index("--usage-output-file") + 1], "<temp usage file>")
        avail_idx = argv.index("--available-tools")
        self.assertEqual(argv[avail_idx + 1:avail_idx + 4], ["view", "grep", "glob"])
        excl_idx = argv.index("--excluded-tools")
        for tool_name in ("bash", "edit", "create", "web_fetch", "task", "skill"):
            self.assertIn(tool_name, argv[excl_idx + 1:argv.index("--deny-tool")])
        deny_idx = argv.index("--deny-tool")
        self.assertEqual(argv[deny_idx + 1:deny_idx + 5], ["shell", "write", "url", "memory"])
        for flag in ("--disable-builtin-mcps", "--no-custom-instructions", "--disallow-temp-dir",
                     "--no-ask-user", "--no-auto-update", "--sync-session=off"):
            self.assertIn(flag, argv)
        self.assertNotIn("--max-ai-credits", argv)
        self.assertEqual(argv[-2], "-p")
        self.assertTrue(argv[-1].startswith("<prompt: "))

        # Explicit overrides
        code, out, err = self.review("--dry-run", "--model", "gpt-6.3-astra", "--effort", "xhigh",
                                     "--context", "default", "--title", "PR #12", vendor="copilot")
        self.assertEqual(code, 0, err)
        argv2 = json.loads(out)
        self.assertEqual(argv2[argv2.index("--model") + 1], "gpt-6.3-astra")
        self.assertEqual(argv2[argv2.index("--reasoning-effort") + 1], "xhigh")
        self.assertEqual(argv2[argv2.index("--context") + 1], "default")

    def test_context_and_project_vendor_checks(self):
        for vendor in ("claude", "agy"):
            with self.subTest(vendor=vendor):
                self.assertRefused(self.review("--dry-run", "--context", "default", vendor=vendor),
                                   "--context is for --vendor copilot only")
        self.assertRefused(self.review("--dry-run", "--project", "kit-reviews", vendor="copilot"),
                           "--project is for --vendor agy only")
        code, _, err = self.review("--dry-run", "--context", "bogus", vendor="copilot")
        self.assertEqual(code, 2)
        self.assertIn("invalid choice", err)
        # $BOARD_AGY_REVIEW_PROJECT is ignored for copilot.
        env = dict(self.env, BOARD_AGY_REVIEW_PROJECT="Kit Reviews")
        code, out, err = self.review("--dry-run", vendor="copilot", env=env)
        self.assertEqual(code, 0, err)
        self.assertNotIn("--project", json.loads(out))

    def test_copilot_stub_first_on_path_success_and_credits(self):
        # Put an executable `copilot` stub first on PATH with BOARD_COPILOT unset (no real copilot).
        stub_bin = self.root / "stub_bin"
        stub_bin.mkdir()
        stub_copilot = stub_bin / "copilot"
        stub_copilot.write_text("#!/bin/sh\nexec {} {} {} {} \"$@\"\n".format(
            shlex.quote(sys.executable), shlex.quote(str(self.fixtures / "fake_agent.py")),
            shlex.quote(str(self.scenario)), shlex.quote(str(self.record))))
        os.chmod(str(stub_copilot), 0o755)
        usage_payload = {"totalNanoAiu": 35718000, "aiCreditsStatus": "complete"}
        self.answer_copilot(*self.copilot_ok_events("Clean diff.\n\nVerdict: approve\n"),
                            usage_file=usage_payload)
        env = dict(os.environ)
        env.pop("BOARD_COPILOT", None)
        env.pop("BOARD_AGY_REVIEW_PROJECT", None)
        env["PATH"] = str(stub_bin) + os.pathsep + env.get("PATH", "")
        env["COPILOT_ALLOW_ALL"] = "true"
        env["COPILOT_ASSISTED_APPROVAL"] = "true"
        env["COPILOT_ALLOW_PROCESS_SPAWN"] = "0"
        env["COPILOT_MODEL"] = "ambient-model"
        env["COPILOT_AUTO_TIER"] = "efficiency"
        env["COPILOT_PLUGIN_DIR"] = str(self.fixtures / "plugins")
        env["COPILOT_CUSTOM_INSTRUCTIONS_DIRS"] = str(self.fixtures / "instr")
        env["COPILOT_SKILLS_DIRS"] = str(self.fixtures / "skills")
        env["COPILOT_AUTO_UPDATE"] = "true"
        env["COPILOT_HOME"] = str(self.fixtures / "copilot_home")
        env["GIT_DIR"] = str(self.fixtures)

        code, out, err = self.review("--title", "PR #42", vendor="copilot", env=env)
        self.assertEqual(code, 0, err)
        self.assertEqual(out, "Verdict: approve\nOutput folder: {}\nAI credits: 0.0357\n".format(
            self.out_dir))
        self.assertEqual(sorted(os.listdir(str(self.out_dir))),
                         ["review_copilot.json", "review_copilot.md"])
        self.assertEqual((self.out_dir / "review_copilot.md").read_text(encoding="utf-8"),
                         "Clean diff.\n\nVerdict: approve\n")
        saved = json.loads((self.out_dir / "review_copilot.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["vendor"], "copilot")
        self.assertEqual(saved["verdict"], "approve")
        self.assertAlmostEqual(saved["ai_credits"], 0.035718)
        self.assertEqual(saved["output"]["result"]["exitCode"], 0)
        self.assertEqual(saved["output"]["usage_file"], usage_payload)
        self.assertEqual(len(saved["output"]["events"]), 6)

        rec = self.recorded()
        self.assertEqual(rec["git"], [])
        cenv = rec["copilot_env"]
        self.assertEqual(cenv.get("COPILOT_PLUGIN_DIR_ONLY"), "true")
        self.assertEqual(cenv.get("COPILOT_AUTO_UPDATE"), "false")
        self.assertEqual(cenv.get("COPILOT_HOME"), str(self.fixtures / "copilot_home"))
        for stripped in ("COPILOT_ALLOW_ALL", "COPILOT_ASSISTED_APPROVAL",
                         "COPILOT_ALLOW_PROCESS_SPAWN", "COPILOT_MODEL", "COPILOT_AUTO_TIER",
                         "COPILOT_PLUGIN_DIR", "COPILOT_CUSTOM_INSTRUCTIONS_DIRS",
                         "COPILOT_SKILLS_DIRS"):
            self.assertNotIn(stripped, cenv)
        # Temporary parent dir, log dir and usage file were cleaned up after the run.
        argv = rec["argv"]
        log_dir = argv[argv.index("--log-dir") + 1]
        usage_file = argv[argv.index("--usage-output-file") + 1]
        self.assertFalse(os.path.exists(log_dir))
        self.assertFalse(os.path.exists(usage_file))
        self.assertFalse(os.path.exists(os.path.dirname(log_dir)))
        self.assertTrue(argv[-1].startswith("PR #42\n\nRead diff.patch"))

    def test_copilot_credits_fallback_to_checkpoint_and_optional(self):
        # Without --usage-output-file written, falls back to session.usage_checkpoint.
        self.answer_copilot(*self.copilot_ok_events("Verdict: request changes", nano_aiu=1250000000))
        code, out, err = self.review(vendor="copilot")
        self.assertEqual(code, 0, err)
        self.assertIn("Verdict: request changes\n", out)
        self.assertIn("AI credits: 1.2500\n", out)
        saved = json.loads((self.out_dir / "review_copilot.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["ai_credits"], 1.25)

        # Without either, succeeds cleanly without ai_credits.
        self.answer_copilot(*self.copilot_ok_events("Verdict: approve"))
        code, out, err = self.review(vendor="copilot")
        self.assertEqual(code, 0, err)
        self.assertEqual(out, "Verdict: approve\nOutput folder: {}\n".format(self.out_dir))
        saved = json.loads((self.out_dir / "review_copilot.json").read_text(encoding="utf-8"))
        self.assertNotIn("ai_credits", saved)

    def test_copilot_project_config_refusals_and_github_allowances(self):
        # Refused at top level and under files/.
        for where in (self.run_dir, self.run_dir / "files"):
            for name, is_dir in ((".copilot", True), ("copilot-instructions.md", False)):
                with self.subTest(where=where.name, name=name):
                    path = where / name
                    path.mkdir() if is_dir else path.write_text("instructions\n")
                    self.assertRefused(self.review("--dry-run", vendor="copilot"),
                                       name, "project configuration")
                    path.rmdir() if is_dir else path.unlink()
            gh = where / ".github"
            gh.mkdir()
            for sub, is_dir in (("copilot", True), ("copilot-instructions.md", False),
                                ("instructions", True), ("hooks", True), ("skills", True),
                                ("agents", True), ("mcp.json", False), ("extensions", True)):
                with self.subTest(where=where.name, github_sub=sub):
                    path = gh / sub
                    path.mkdir() if is_dir else path.write_text("x\n")
                    self.assertRefused(self.review("--dry-run", vendor="copilot"),
                                       sub, "project configuration")
                    path.rmdir() if is_dir else path.unlink()
            gh.rmdir()

        # Nested .github/<sub> deeper than files/, .github/copilot as a file, and descendant silence.
        deep_hooks = self.run_dir / "files" / "pkg" / ".github" / "hooks"
        deep_hooks.mkdir(parents=True)
        (deep_hooks / "secret_nested.sh").write_text("echo x\n")
        res = self.review("--dry-run", vendor="copilot")
        self.assertRefused(res, "files/pkg/.github/hooks", "project configuration")
        self.assertNotIn("secret_nested.sh", res[2])
        (deep_hooks / "secret_nested.sh").unlink()
        deep_hooks.rmdir()
        (self.run_dir / "files" / "pkg" / ".github" / "copilot").write_text("x\n")
        self.assertRefused(self.review("--dry-run", vendor="copilot"),
                           "files/pkg/.github/copilot", "project configuration")
        (self.run_dir / "files" / "pkg" / ".github" / "copilot").unlink()
        (self.run_dir / "files" / "pkg" / ".github").rmdir()
        (self.run_dir / "files" / "pkg").rmdir()

        # Non-copilot .github files (including non-direct subpaths named like config dirs) and a
        # plain `copilot/` code package under files/ stay reviewable.
        (self.run_dir / "files" / ".github" / "workflows" / "hooks").mkdir(parents=True)
        (self.run_dir / "files" / ".github" / "workflows" / "ci.yml").write_text("name: ci\n")
        (self.run_dir / "files" / ".github" / "workflows" / "hooks" / "step.yml").write_text("ok: 1\n")
        (self.run_dir / "files" / ".github" / "pull_request_template.md").write_text("## Summary\n")
        (self.run_dir / "files" / "copilot").mkdir()
        (self.run_dir / "files" / "copilot" / "client.py").write_text("pass\n")
        code, out, err = self.review("--dry-run", vendor="copilot")
        self.assertEqual(code, 0, err)

    def test_copilot_loud_failures(self):
        # Empty, non-ASCII whitespace, or invalid JSONL
        self.answer(raw="")
        self.assertCopilotLoud("stdout is not JSON")
        self.answer(raw='{"type":"session.start"}\n\u00a0\n')
        self.assertCopilotLoud("stdout is not JSON (line 2)")
        self.answer(raw='{"type":"session.start"}\nnot-json\n')
        self.assertCopilotLoud("stdout is not JSON (line 2)")
        self.answer(raw='{"type":"session.start"}\n[1, 2]\n')
        self.assertCopilotLoud("line 2 is JSON but not an object")

        # Non-zero exit cleans up temp dir
        self.answer_copilot(*self.copilot_ok_events("Verdict: approve"), exit=1)
        self.assertCopilotLoud("copilot exited with 1")
        rec = self.recorded()
        self.assertFalse(os.path.exists(os.path.dirname(rec["argv"][rec["argv"].index("--log-dir") + 1])))

        # Missing, duplicate, or non-final result events
        self.answer_copilot({"type": "assistant.message", "data": {"content": "Verdict: approve"}})
        self.assertCopilotLoud('no "result" event')
        self.answer_copilot(
            {"type": "assistant.message", "data": {"content": "Verdict: approve"}},
            {"type": "result", "exitCode": 1},
            {"type": "result", "exitCode": 0},
        )
        self.assertCopilotLoud('2 "result" events, expected 1')
        self.answer_copilot(
            {"type": "assistant.message", "data": {"content": "First.\nVerdict: request changes"}},
            {"type": "result", "exitCode": 0},
            {"type": "assistant.message", "data": {"content": "Trailing.\nVerdict: approve"}},
        )
        self.assertCopilotLoud('events after "result"')

        # Bad result exitCode or outcome
        for bad_code in (1, False, None, "0", 0.0):
            with self.subTest(exitCode=bad_code):
                self.answer_copilot(
                    {"type": "assistant.message", "data": {"content": "Verdict: approve"}},
                    {"type": "result", "exitCode": bad_code},
                )
                self.assertCopilotLoud("copilot result exitCode is")
        self.answer_copilot(
            {"type": "assistant.message", "data": {"content": "Verdict: approve"}},
            {"type": "result", "exitCode": 0, "outcome": "blocked"},
        )
        self.assertCopilotLoud('copilot outcome is "blocked"')

        # Session error and abort events
        self.answer_copilot(
            {"type": "session.error", "data": {"message": "rate limit exceeded"}},
            {"type": "assistant.message", "data": {"content": "Verdict: approve"}},
            {"type": "result", "exitCode": 0},
        )
        self.assertCopilotLoud("copilot session error: rate limit exceeded")
        self.answer_copilot(
            {"type": "abort", "data": {"reason": "user_cancelled"}},
            {"type": "assistant.message", "data": {"content": "Verdict: approve"}},
            {"type": "result", "exitCode": 0},
        )
        self.assertCopilotLoud("copilot aborted: user_cancelled")

        # Unresolved permission.requested fails (both keyed and unkeyed)
        self.answer_copilot(*self.copilot_ok_events(extra=[
            {"type": "permission.requested", "data": {"requestId": "r-open", "permissionRequest": {"kind": "shell"}}},
        ]))
        self.assertCopilotLoud("copilot permission denials: shell (incomplete)")
        self.answer_copilot(*self.copilot_ok_events(extra=[
            {"type": "permission.requested", "data": {"permissionRequest": {"kind": "write"}}},
        ]))
        self.assertCopilotLoud("copilot permission denials: write (incomplete)")

        # Disallowed tool execution (excluded built-in, MCP, shellToolInfo, readOnly=False) vs report_intent
        for label, start_data in (
            ("excluded", {"toolCallId": "c2", "toolName": "bash"}),
            ("mcp", {"toolCallId": "c2", "toolName": "gh_search", "mcpServerName": "github-mcp-server"}),
            ("shell_info", {"toolCallId": "c2", "toolName": "local_shell", "shellToolInfo": {"possiblePaths": []}}),
            ("non_readonly", {"toolCallId": "c2", "toolName": "future_mutator", "readOnly": False}),
        ):
            with self.subTest(disallowed=label):
                self.answer_copilot(*self.copilot_ok_events(extra=[
                    {"type": "tool.execution_start", "data": start_data},
                    {"type": "tool.execution_complete", "data": {"toolCallId": "c2", "success": True}},
                ]))
                self.assertCopilotLoud("copilot ran disallowed tools:")
        self.answer_copilot(*self.copilot_ok_events(extra=[
            {"type": "tool.execution_start", "data": {"toolCallId": "c2", "toolName": "report_intent"}},
            {"type": "tool.execution_complete", "data": {"toolCallId": "c2", "success": True}},
        ]))
        self.assertEqual(self.review(vendor="copilot")[0], 0)

        # Permission denials vs approved permissions
        for bad_kind in ("denied-by-rules", "denied-no-approval-rule-and-could-not-request-from-user",
                         "cancelled", "approved-fake", None):
            with self.subTest(perm_kind=bad_kind):
                events = self.copilot_ok_events(extra=[
                    {"type": "permission.requested", "data": {"requestId": "r1", "permissionRequest": {"kind": "shell"}}},
                    {"type": "permission.completed", "data": {"requestId": "r1", "result": {"kind": bad_kind}}},
                ])
                self.answer_copilot(*events)
                self.assertCopilotLoud("copilot permission denials:")
        for ok_kind in ("approved", "approved-read-only-for-session", "approved-for-session",
                        "approved-for-location"):
            with self.subTest(perm_kind=ok_kind):
                events = self.copilot_ok_events(extra=[
                    {"type": "permission.requested", "data": {"requestId": "r1", "permissionRequest": {"kind": "read"}}},
                    {"type": "permission.completed", "data": {"requestId": "r1", "result": {"kind": ok_kind}}},
                ])
                self.answer_copilot(*events)
                code, out, err = self.review(vendor="copilot")
                self.assertEqual(code, 0, err)

        # Tool execution denial (e.g. PreToolUse hook error) vs benign file_not_found
        denied_ev = self.copilot_ok_events(extra=[
            {"type": "tool.execution_start", "data": {"toolCallId": "c2", "toolName": "view"}},
            {"type": "tool.execution_complete", "data": {"toolCallId": "c2", "success": False,
                                                         "error": {"code": "denied", "message": "hook errored"}}},
        ])
        self.answer_copilot(*denied_ev)
        self.assertCopilotLoud("copilot denied tools: view")

        benign_ev = self.copilot_ok_events(extra=[
            {"type": "tool.execution_start", "data": {"toolCallId": "c2", "toolName": "view"}},
            {"type": "tool.execution_complete", "data": {"toolCallId": "c2", "success": False,
                                                         "error": {"code": "file_not_found", "message": "ENOENT"}}},
        ])
        self.answer_copilot(*benign_ev)
        code, out, err = self.review(vendor="copilot")
        self.assertEqual(code, 0, err)

        # Empty final assistant message must fail even if an earlier turn had text
        self.answer_copilot(
            {"type": "assistant.message", "data": {"content": "Verdict: approve", "toolRequests": [{"name": "view"}]}},
            {"type": "assistant.message", "data": {"content": "   "}},
            {"type": "result", "exitCode": 0},
        )
        self.assertCopilotLoud("empty response")

        # Final assistant message with pending toolRequests fails
        self.answer_copilot(
            {"type": "assistant.message", "data": {"content": "Verdict: approve", "toolRequests": [{"name": "view"}]}},
            {"type": "result", "exitCode": 0},
        )
        self.assertCopilotLoud("pending tool requests")

        # Subagent messages (top-level or data-nested agentId / parentToolCallId) do not override main
        for sub_ev in (
            {"type": "assistant.message", "agentId": "sub-1", "data": {"content": "Sub.\nVerdict: request changes"}},
            {"type": "assistant.message", "data": {"agentId": "sub-2", "content": "Sub.\nVerdict: request changes"}},
            {"type": "assistant.message", "parentToolCallId": "p-1", "data": {"content": "Sub.\nVerdict: request changes"}},
            {"type": "assistant.message", "data": {"parentToolCallId": "p-2", "content": "Sub.\nVerdict: request changes"}},
        ):
            with self.subTest(sub_ev=sub_ev):
                self.answer_copilot(
                    {"type": "assistant.message", "data": {"content": "Main.\nVerdict: approve"}},
                    sub_ev,
                    {"type": "result", "exitCode": 0},
                )
                code, out, err = self.review(vendor="copilot")
                self.assertEqual(code, 0, err)
                self.assertEqual(out.splitlines()[0], "Verdict: approve")

        # Folder mutation during a copilot run fails loudly
        self.answer_copilot(*self.copilot_ok_events(), touch="extra.txt")
        self.assertCopilotLoud("the run folder changed during the run", "added extra.txt")

    def test_copilot_jsonl_unicode_line_separators_and_crlf(self):
        # Node.js JSON.stringify emits literal U+2028/U+2029/U+0085 unescaped inside strings.
        tricky = "line\u2028sep\u2029next\u0085end"
        events = self.copilot_ok_events(
            text="Checked {}.\n\nVerdict: approve".format(tricky),
            extra=[{"type": "tool.execution_complete", "data": {"toolCallId": "c1", "success": True,
                                                                "result": {"content": tricky}}}],
        )
        raw_crlf = "\r\n".join(json.dumps(ev, ensure_ascii=False) for ev in events) + "\r\n"
        self.assertIn("\u2028", raw_crlf)
        self.answer(raw=raw_crlf)
        code, out, err = self.review(vendor="copilot")
        self.assertEqual(code, 0, err)
        self.assertEqual(out.splitlines()[0], "Verdict: approve")
        self.assertIn(tricky, (self.out_dir / "review_copilot.md").read_text(encoding="utf-8"))

    def test_copilot_read_usage_safety_and_edge_values(self):
        mod = load_review()
        # Symlink refused via O_NOFOLLOW
        real = self.fixtures / "real_usage.json"
        real.write_text('{"totalNanoAiu": 1000000000}', encoding="utf-8")
        link = self.fixtures / "link_usage.json"
        os.symlink(str(real), str(link))
        self.assertIsNone(mod.read_copilot_usage(str(link)))
        # Directory ignored
        self.assertIsNone(mod.read_copilot_usage(str(self.fixtures)))
        # Oversized file ignored
        big = self.fixtures / "big_usage.json"
        big.write_bytes(b"{" + b" " * (mod.MAX_SCAN_BYTES + 16) + b"}")
        self.assertIsNone(mod.read_copilot_usage(str(big)))
        # Non-dict JSON ignored
        arr = self.fixtures / "arr_usage.json"
        arr.write_text("[1, 2, 3]", encoding="utf-8")
        self.assertIsNone(mod.read_copilot_usage(str(arr)))
        # Valid dict read
        self.assertEqual(mod.read_copilot_usage(str(real)), {"totalNanoAiu": 1000000000})
        # _finite_nonneg guards NaN, inf, negatives, bools, huge int OverflowError, and -0.0
        for bad in (float("nan"), float("inf"), float("-inf"), -1, -0.5, True, False, "1", None, 10 ** 400):
            with self.subTest(bad=bad):
                self.assertIsNone(mod._finite_nonneg(bad))
        zero = mod._finite_nonneg(-0.0)
        self.assertEqual(zero, 0.0)
        self.assertEqual("{:.4f}".format(zero), "0.0000")

        # Non-dict usage_file falls back cleanly to session.usage_checkpoint; 0 reports 0.0000
        self.answer_copilot(*self.copilot_ok_events("Verdict: approve", nano_aiu=0), usage_file=[1, 2])
        code, out, err = self.review(vendor="copilot")
        self.assertEqual(code, 0, err)
        self.assertIn("AI credits: 0.0000\n", out)
        saved = json.loads((self.out_dir / "review_copilot.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["ai_credits"], 0.0)
        self.assertNotIn("usage_file", saved["output"])

    def test_copilot_timeout_and_sigterm_clean_up_temp_dir(self):
        # Timeout cleans up review_copilot_* parent dir
        self.answer_copilot(*self.copilot_ok_events("Verdict: approve"), sleep=30)
        env = dict(self.env, REVIEW_GRACE_SECONDS="0")
        res = self.review("--timeout", "1", vendor="copilot", env=env)
        self.assertRefused(res, "timed out after 1 seconds")
        rec = self.recorded()
        self.assertFalse(os.path.exists(os.path.dirname(rec["argv"][rec["argv"].index("--log-dir") + 1])))

        # SIGTERM during run cleans up review_copilot_* parent dir
        self.record.unlink()
        self.answer_copilot(*self.copilot_ok_events("Verdict: approve"), sleep=30)
        proc = subprocess.Popen(
            [sys.executable, str(REVIEW), "--vendor", "copilot",
             "--folder", str(self.run_dir), "--prompt-file", str(self.prompt)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=self.env,
        )
        deadline = time.time() + 10
        while not self.record.exists() and time.time() < deadline:
            time.sleep(0.05)
        self.assertTrue(self.record.exists(), "fake copilot did not start in time")
        proc.send_signal(signal.SIGTERM)
        _, err = proc.communicate(timeout=10)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("interrupted by signal", err.decode("utf-8", "replace"))
        rec2 = self.recorded()
        self.assertFalse(os.path.exists(os.path.dirname(rec2["argv"][rec2["argv"].index("--log-dir") + 1])))

    def test_copilot_c_locale_non_ascii(self):
        (self.run_dir / "diff.patch").write_text("--- a/f\n+++ b/f\n+# café résumé\n", encoding="utf-8")
        self.prompt.write_text("Review naïve café diff.\n", encoding="utf-8")
        self.answer_copilot(*self.copilot_ok_events("Résumé looks good.\n\nVerdict: approve\n"),
                            usage_file={"totalNanoAiu": 12000000})
        env = dict(self.env, LC_ALL="C", LANG="C")
        env.pop("PYTHONIOENCODING", None)
        env.pop("PYTHONUTF8", None)
        benv = {os.fsencode(k): os.fsencode(v) for k, v in env.items()}
        benv[b"COPILOT_EXTRA"] = "café".encode("utf-8")
        code, out, err = self.review("--title", "PR #7: café".encode("utf-8"), vendor="copilot", env=benv)
        self.assertEqual(code, 0, err)
        self.assertEqual(out.splitlines()[0], "Verdict: approve")
        self.assertIn("AI credits: 0.0120", out)
        self.assertIn("café", self.recorded()["argv"][-1])
        self.assertEqual(self.recorded()["copilot_env"].get("COPILOT_EXTRA"), "café")
        self.assertEqual((self.out_dir / "review_copilot.md").read_text(encoding="utf-8"),
                         "Résumé looks good.\n\nVerdict: approve\n")

    def test_copilot_keeps_other_vendors_outputs(self):
        self.answer({"status": "SUCCESS", "response": "Verdict: approve\n"})
        self.assertEqual(self.review(vendor="agy")[0], 0)
        self.answer_copilot(*self.copilot_ok_events("Verdict: approve\n"))
        self.assertEqual(self.review(vendor="copilot")[0], 0)
        self.assertEqual(sorted(os.listdir(str(self.out_dir))),
                         ["review_agy.json", "review_agy.md", "review_copilot.json",
                          "review_copilot.md"])


if __name__ == "__main__":
    unittest.main()
