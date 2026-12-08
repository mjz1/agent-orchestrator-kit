"""Tests for setup.sh. Run: python3 tests/test_setup.py"""
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

KIT = pathlib.Path(__file__).resolve().parent.parent


IDENTITY = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}


def setup(*args):
    return subprocess.run(["bash", str(KIT / "setup.sh"), *args], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True,
                          env=dict(os.environ, **IDENTITY))


class SetupCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name).resolve()
        self.checkout = self.root / "checkout"
        self.checkout.mkdir()
        (self.checkout / "README.md").write_text("# A repository\n")
        subprocess.run(["git", "init", "-q", str(self.checkout)], check=True)

    def tearDown(self):
        self.tmp.cleanup()

    def run_setup(self, state, *extra):
        r = setup("--owner", "Tester", "--repo", str(self.checkout), "--state", str(state), *extra)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout, (state / "LOCAL.md").read_text()


class TestChecksAndExcludes(SetupCase):
    def test_no_git_identity_stops_before_writing(self):
        home = self.root / "home"
        home.mkdir()
        (home / ".gitconfig").write_text("[user]\n\tuseConfigOnly = true\n")
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(HOME=str(home), XDG_CONFIG_HOME=str(home), GIT_CONFIG_NOSYSTEM="1", EMAIL="")
        # An identity in the checkout's own config does not count: the state repository is another.
        subprocess.run(["git", "-C", str(self.checkout), "config", "user.name", "Local"], check=True)
        subprocess.run(["git", "-C", str(self.checkout), "config", "user.email", "l@example.com"], check=True)
        r = subprocess.run(["bash", str(KIT / "setup.sh"), "--owner", "T", "--repo", str(self.checkout),
                            "--state", str(self.root / "st")], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           universal_newlines=True, env=env)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("git has no identity here", r.stderr)
        self.assertFalse((self.root / "st" / "LOCAL.md").exists())

    def test_from_inside_the_state_folder(self):
        state = self.root / "st"
        self.run_setup(state)
        # A rerun there is refused rather than nesting a second state folder inside it.
        r = subprocess.run(["bash", str(KIT / "setup.sh"), "--owner", "T"], cwd=str(state),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("This is the orchestrator's state folder", r.stderr)
        self.assertFalse((state / ".orchestrator").exists())
        # --install-bin there finds the state folder it runs in.
        bindir = self.root / "bin"
        bindir.mkdir()
        r = subprocess.run(["bash", str(KIT / "setup.sh"), "--install-bin", str(bindir)], cwd=str(state),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((bindir / "orc").exists())

    def test_a_state_folder_inside_a_tracked_folder_excludes_only_itself(self):
        (self.checkout / "docs").mkdir()
        (self.checkout / "docs" / "guide.md").write_text("# Guide\n")
        subprocess.run(["git", "-C", str(self.checkout), "add", "docs"], check=True)
        self.run_setup(self.checkout / "docs" / "orc-state")
        exclude = (self.checkout / ".git" / "info" / "exclude").read_text().splitlines()
        self.assertIn("/docs/orc-state/", exclude)
        self.assertNotIn("docs/", exclude)
        (self.checkout / "docs" / "new.md").write_text("new\n")
        status = subprocess.run(["git", "-C", str(self.checkout), "status", "--porcelain"],
                                stdout=subprocess.PIPE, universal_newlines=True).stdout
        self.assertIn("docs/new.md", status)
        self.assertNotIn("orc-state", status)

    def test_claude_config_after_setup_names_the_local_line(self):
        state = self.root / "st"
        self.run_setup(state)
        acct = self.root / "acct"
        acct.mkdir()
        r = setup("--owner", "Tester", "--repo", str(self.checkout), "--state", str(state),
                  "--claude-config", str(acct))
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"add the line '- Claude config folder: {acct}' to LOCAL.md and commit", r.stderr)

    def test_a_state_folder_whose_name_holds_spaces_and_shell_characters(self):
        state = self.root / "st a&b|c"
        out, _ = self.run_setup(state)
        skill = (self.checkout / ".claude" / "skills" / "orchestrator" / "SKILL.md").read_text()
        self.assertIn(f"The state folder is `{state}`", skill)  # copied as it is
        start = next(l for l in out.splitlines() if "board.py --board" in l)
        self.assertIn("st\\ a\\&b\\|c/BOARD.md start", start)  # shell-quoted

    def test_the_node_is_the_name_board_py_compares(self):
        import socket
        _, local = self.run_setup(self.root / "st")
        self.assertIn(f"- Node: {socket.gethostname().split('.')[0]}\n", local)

    def test_worker_files_are_excluded_once(self):
        self.run_setup(self.root / "st")
        self.run_setup(self.root / "st")
        exclude = (self.checkout / ".git" / "info" / "exclude").read_text().splitlines()
        for pattern in ("/INBOX_*.md", "/DECISIONS_*.md", "/HANDOFF*.md"):
            self.assertEqual(exclude.count(pattern), 1, pattern)


class TestReportList(SetupCase):
    def test_without_reports_no_line(self):
        _, local = self.run_setup(self.root / "st1")
        self.assertNotIn("Report list", local)
        self.assertIn("- Handoff rules: `", local)
        self.assertIn("`\n\n## Optional settings", local)
        # The optional settings start off: board.py reads "none" as no value.
        for key in ("Review bot", "Keep Warm", "Permission mode", "Worker model", "Worker effort",
                    "Orchestrator model", "Orchestrator effort"):
            self.assertIn(f"\n- {key}: none\n", local)

    def test_with_reports_the_line_board_py_reads(self):
        reports = self.root / "site" / "reports.yaml"
        _, local = self.run_setup(self.root / "st2", "--reports", str(reports))
        self.assertIn(f"- Report list (optional; `board.py retire` checks it): `{reports}`\n\n## Optional settings", local)
        # A rerun leaves an existing LOCAL.md alone and prints the line to add.
        (self.root / "st3").mkdir()
        (self.root / "st3" / "LOCAL.md").write_text("# Local settings\n")
        out, local = self.run_setup(self.root / "st3", "--reports", str(reports))
        self.assertEqual(local, "# Local settings\n")
        self.assertIn(f"- Report list (optional; `board.py retire` checks it): `{reports}`", out)


class TestSkill(SetupCase):
    def test_the_account_check_is_the_first_step(self):
        self.run_setup(self.root / "st4")
        skill = (self.checkout / ".claude" / "skills" / "orchestrator" / "SKILL.md").read_text()
        self.assertNotIn("{{", skill)
        steps = [l for l in skill.splitlines() if l[:2] in ("1.", "2.", "3.", "4.", "5.", "6.")]
        self.assertTrue(steps[0].startswith("1. Before anything else, from the state folder run "
                                            f"`python3 {KIT}/board.py account --check`."), steps[0])
        self.assertTrue(steps[1].startswith("2. Read `LOCAL.md` and `BOARD.md`"), steps[1])
        self.assertEqual([l[:2] for l in steps], ["1.", "2.", "3.", "4.", "5.", "6."])


class TestAccountFile(SetupCase):
    def test_claude_config_writes_account_env_and_the_start_line_reads_it(self):
        acct = self.root / "acct (x);1"
        acct.mkdir()
        out, local = self.run_setup(self.root / "st5", "--claude-config", str(acct))
        env = (self.root / "st5" / "account.env").read_text()
        sourced = subprocess.run(["bash", "-c", f'unset CLAUDE_CONFIG_DIR; . "{self.root}/st5/account.env"; '
                                                'printf %s "$CLAUDE_CONFIG_DIR"'],
                                 stdout=subprocess.PIPE, universal_newlines=True).stdout
        self.assertEqual(sourced, str(acct))
        self.assertIn(f"- Claude config folder: `{acct}`", local)  # kept for people
        self.assertIn("CLAUDE_CONFIG_DIR=" + str(acct).replace(" ", "\\ ").replace("(", "\\(").replace(")", "\\)")
                      .replace(";", "\\;") + " claude -n orchestrator", out)
        quote = self.root / "owner's"
        quote.mkdir()
        r = setup("--owner", "T", "--repo", str(self.checkout), "--state", str(self.root / "st7"),
                  "--claude-config", str(quote))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("holds a single quote", r.stderr)
        latin = os.fsencode(str(self.root)) + b"/caf\xe9"
        os.mkdir(latin)
        r = subprocess.run(["bash", str(KIT / "setup.sh"), "--owner", "T", "--repo", str(self.checkout),
                            "--state", str(self.root / "st8"), "--claude-config", latin],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=dict(os.environ, **IDENTITY))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(b"not UTF-8", r.stderr)
        tracked = subprocess.run(["git", "-C", str(self.root / "st5"), "ls-files"], stdout=subprocess.PIPE,
                                 universal_newlines=True).stdout.split()
        self.assertIn("account.env", tracked)
        # board.py reads the file setup.sh wrote, and so does a POSIX sh.
        r = subprocess.run([sys.executable, str(KIT / "board.py"), "--board", str(self.root / "st5" / "BOARD.md"),
                            "account", "--check"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           universal_newlines=True, env=dict(os.environ, CLAUDE_CONFIG_DIR=str(acct)))
        self.assertIn(f"this session runs under {acct}, the account account.env names", r.stdout, r.stderr)
        sh = subprocess.run(["sh", "-c", f'unset CLAUDE_CONFIG_DIR; . "{self.root}/st5/account.env"; '
                                         'printf %s "$CLAUDE_CONFIG_DIR"'], stdout=subprocess.PIPE,
                            universal_newlines=True).stdout
        self.assertEqual(sh, str(acct))
        # A rerun reads the file, not LOCAL.md's line.
        (self.root / "st5" / "account.env").write_text(env.replace(f"'{acct}'", "/other"))
        out, _ = self.run_setup(self.root / "st5")
        self.assertIn("CLAUDE_CONFIG_DIR=/other claude -n orchestrator", out)

    def test_a_state_folder_with_only_the_local_line_still_starts_under_it(self):
        state = self.root / "st6"
        state.mkdir()
        (state / "LOCAL.md").write_text("# Local settings\n\n- Claude config folder: `/old/acct`\n")
        out, _ = self.run_setup(state)
        self.assertIn("CLAUDE_CONFIG_DIR=/old/acct claude -n orchestrator", out)
        self.assertFalse((state / "account.env").exists())  # board.py writes it on its first run
        # The line as SETUP.md shows it, without backticks, reads the same.
        state = self.root / "st7"
        state.mkdir()
        (state / "LOCAL.md").write_text("# Local settings\n\n- Claude config folder: /old/acct\n")
        out, _ = self.run_setup(state)
        self.assertIn("CLAUDE_CONFIG_DIR=/old/acct claude -n orchestrator", out)


if __name__ == "__main__":
    unittest.main()
