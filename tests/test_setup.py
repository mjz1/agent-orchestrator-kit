"""Tests for setup.sh. Run: python3 tests/test_setup.py"""
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

KIT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import runtime_state  # noqa: E402,F401


IDENTITY = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}


def setup(*args, cwd=None):
    return subprocess.run(["bash", str(KIT / "setup.sh"), *args], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True, cwd=cwd,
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

    def test_state_commit_adds_brief_rules_when_present(self):
        st = self.root / "st_brief_rules"
        st.mkdir()
        (st / "BRIEF_RULES.md").write_text("# Brief rules\n\n- Keep PRs small.\n")
        self.run_setup(st)
        tracked = subprocess.run(["git", "-C", str(st), "ls-files", "BRIEF_RULES.md"],
                                 stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout.strip()
        self.assertEqual(tracked, "BRIEF_RULES.md")
        status = subprocess.run(["git", "-C", str(st), "status", "--porcelain"],
                                stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout.strip()
        self.assertEqual(status, "")


class TestSkill(SetupCase):
    def test_the_account_check_is_the_first_step(self):
        self.run_setup(self.root / "st4")
        skill = (self.checkout / ".claude" / "skills" / "orchestrator" / "SKILL.md").read_text()
        self.assertNotIn("{{", skill)
        steps = [l for l in skill.splitlines() if l[:2] in ("1.", "2.", "3.", "4.", "5.", "6.")]
        self.assertTrue(steps[0].startswith("1. Before anything else, from the state folder run "
                                            f"`python3 {KIT}/board.py account --check`."), steps[0])
        self.assertTrue(steps[1].startswith("2. Read `LOCAL.md` in the state folder, then `CHARTER.md`"), steps[1])
        self.assertIn("show --start", skill)
        self.assertIn("do not read `COMMANDS.md` or `BRIEF_RULES.md` at a start", " ".join(skill.split()))
        self.assertIn("no quiet exit by default", " ".join(skill.split()))
        self.assertIn("send no report", " ".join(skill.split()))
        self.assertEqual([l[:2] for l in steps], ["1.", "2.", "3.", "4.", "5.", "6."])

    def test_agy_skill_written_and_only_its_folder_excluded(self):
        tracked_dir = self.checkout / ".agents" / "skills" / "pr-review"
        tracked_dir.mkdir(parents=True)
        tracked_file = tracked_dir / "SKILL.md"
        tracked_file.write_text("---\nname: pr-review\n---\n")
        subprocess.run(["git", "-C", str(self.checkout), "add", ".agents/skills/pr-review/SKILL.md"],
                       check=True, env=dict(os.environ, **IDENTITY))
        subprocess.run(["git", "-C", str(self.checkout), "commit", "-q", "-m", "track pr-review"],
                       check=True, env=dict(os.environ, **IDENTITY))
        out, _ = self.run_setup(self.root / "st_agy")
        agy_skill = (self.checkout / ".agents" / "skills" / "orchestrator" / "SKILL.md").read_text()
        self.assertNotIn("{{", agy_skill)
        self.assertIn("BypassSandbox: true", agy_skill)
        self.assertIn("account --check", agy_skill)
        self.assertIn("here --notify", agy_skill)
        self.assertIn("wait-notice", agy_skill)
        self.assertIn("no quiet exit by default", " ".join(agy_skill.split()))
        self.assertIn("send no report", " ".join(agy_skill.split()))
        steps = [l for l in agy_skill.splitlines() if l[:2] in ("1.", "2.", "3.", "4.", "5.", "6.")]
        st_excl = (self.root / "st_agy" / ".git" / "info" / "exclude").read_text().splitlines()
        self.assertIn("review-usage.jsonl", st_excl)
        self.assertIn(".review-usage.jsonl.*", st_excl)
        excl_path = self.root / "st_agy" / ".git" / "info" / "exclude"
        raw_pre = b"# custom \xff\xfe\nkeep-me"
        excl_path.write_bytes(raw_pre)
        self.run_setup(self.root / "st_agy")
        raw_post = excl_path.read_bytes()
        self.assertTrue(raw_post.startswith(b"# custom \xff\xfe\nkeep-me\n"), raw_post)
        self.assertIn(b"\nreview-usage.jsonl\n", raw_post)
        self.assertIn(b"\n.review-usage.jsonl.*\n", raw_post)
        outside = self.root / "outside_excl"
        outside.write_text("")
        excl_path.unlink()
        os.symlink(str(outside), str(excl_path))
        r_warn = setup("--owner", "Tester", "--repo", str(self.checkout),
                       "--state", str(self.root / "st_agy"))
        self.assertEqual(r_warn.returncode, 0, r_warn.stderr)
        self.assertIn("warning:", r_warn.stderr)
        self.assertEqual(outside.read_text(), "")
        self.assertEqual([l[:2] for l in steps], ["1.", "2.", "3.", "4.", "5.", "6."])
        excl = (self.checkout / ".git" / "info" / "exclude").read_text().splitlines()
        self.assertIn(".agents/skills/orchestrator/", excl)
        self.assertNotIn(".agents/", excl)
        ign_orch = subprocess.run(["git", "-C", str(self.checkout), "check-ignore", "-q",
                                   ".agents/skills/orchestrator/SKILL.md"])
        ign_pr = subprocess.run(["git", "-C", str(self.checkout), "check-ignore", "-q",
                                 ".agents/skills/pr-review/SKILL.md"])
        self.assertEqual(ign_orch.returncode, 0)
        self.assertNotEqual(ign_pr.returncode, 0)
        self.assertIn("start --agent agy", out)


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
        clean_env = {k: v for k, v in os.environ.items()
                     if k not in ("ANTIGRAVITY_AGENT", "ANTIGRAVITY_CONVERSATION_ID", "ANTIGRAVITY_ROOT_CONVERSATION_ID")}
        r = subprocess.run([sys.executable, str(KIT / "board.py"), "--board", str(self.root / "st5" / "BOARD.md"),
                            "account", "--check"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           universal_newlines=True, env=dict(clean_env, CLAUDE_CONFIG_DIR=str(acct)))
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


class TestOrchestratorDir(SetupCase):
    """--orchestrator-dir: the start skills go to a folder apart from the checkout, outside any git
    checkout, and LOCAL.md names it."""

    def setUp(self):
        super().setUp()
        self.seat = self.root / "seat"
        self.seat.mkdir()
        outside = subprocess.run(["git", "-C", str(self.seat), "rev-parse", "--git-dir"],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertNotEqual(outside.returncode, 0, "the scratch folder must be outside any git repo")

    def skills(self, root):
        return [root / ".claude" / "skills" / "orchestrator" / "SKILL.md",
                root / ".agents" / "skills" / "orchestrator" / "SKILL.md"]

    def test_first_setup_writes_the_skills_and_the_line_there(self):
        state = self.root / "st_seat"
        r = setup("--owner", "Tester", "--repo", str(self.checkout), "--state", str(state),
                  "--orchestrator-dir", str(self.seat), cwd=str(self.seat))
        self.assertEqual(r.returncode, 0, r.stderr)
        for f in self.skills(self.seat):
            self.assertIn("board.py", f.read_text())
        for f in self.skills(self.checkout):
            self.assertFalse(f.exists(), f)
        local = (state / "LOCAL.md").read_text()
        self.assertIn(f"- Main checkout: `{self.checkout}`\n- Orchestrator folder: `{self.seat}`\n", local)
        self.assertIn(f"from {self.seat}", r.stdout)
        exclude = self.checkout / ".git" / "info" / "exclude"
        self.assertNotIn("seat", exclude.read_text() if exclude.exists() else "")

    def test_a_rerun_outside_any_checkout_reads_the_checkout_from_local_md(self):
        state = self.root / "st_rerun"
        self.run_setup(state)
        other = self.root / "project" / "alpha"
        other.mkdir(parents=True)
        subprocess.run(["git", "init", "-q", str(other)], check=True)
        local = (state / "LOCAL.md").read_text() + (
            "\n## Repos\n\n| Name | Checkout | GitHub | Notes |\n|---|---|---|---|\n"
            f"| alpha | `{other}` | acme/alpha | |\n")
        (state / "LOCAL.md").write_text(local)
        r = setup("--state", str(state), "--orchestrator-dir", str(self.seat), cwd=str(self.seat))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((state / "LOCAL.md").read_text(), local)
        self.assertIn(f"    - Orchestrator folder: `{self.seat}`", r.stdout)
        for f in self.skills(self.seat):
            self.assertTrue(f.exists(), f)
        for f in self.skills(other):
            self.assertFalse(f.exists(), f)
        self.assertIn(f"from {self.seat}", r.stdout)
        (state / "LOCAL.md").write_text(local + f"- Orchestrator folder: `{self.seat}`\n")
        r = setup("--state", str(state), "--orchestrator-dir", str(self.seat), cwd=str(self.seat))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("Orchestrator folder", r.stdout)

    def test_a_rerun_without_the_flag_keeps_the_skills_in_the_named_folder(self):
        state = self.root / "st keep"
        seat = self.root / "my seat"
        seat.mkdir()
        r = setup("--owner", "Tester", "--repo", str(self.checkout), "--state", str(state),
                  "--orchestrator-dir", str(seat), cwd=str(self.seat))
        self.assertEqual(r.returncode, 0, r.stderr)
        for f in self.skills(seat):
            f.unlink()
        r = setup("--state", str(state), cwd=str(self.seat))
        self.assertEqual(r.returncode, 0, r.stderr)
        for f in self.skills(seat):
            self.assertTrue(f.exists(), f)
        for f in self.skills(self.checkout):
            self.assertFalse(f.exists(), f)
        self.assertIn(f"from {seat}", r.stdout)
        r = setup("--state", str(state), "--orchestrator-dir", str(self.seat), cwd=str(self.seat))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"LOCAL.md's '- Orchestrator folder:' is {seat}, not {self.seat}", r.stdout)
        for f in self.skills(self.seat):
            self.assertTrue(f.exists(), f)

    def test_a_rerun_from_the_checkout_with_no_flags_reads_the_default_state(self):
        r = setup("--owner", "Tester", "--orchestrator-dir", str(self.seat), cwd=str(self.checkout))
        self.assertEqual(r.returncode, 0, r.stderr)
        state = self.checkout / ".orchestrator" / "state"
        self.assertIn(f"- Orchestrator folder: `{self.seat}`", (state / "LOCAL.md").read_text())
        for f in self.skills(self.seat):
            f.unlink()
        r = setup("--owner", "Tester", cwd=str(self.checkout))
        self.assertEqual(r.returncode, 0, r.stderr)
        for f in self.skills(self.seat):
            self.assertTrue(f.exists(), f)
        for f in self.skills(self.checkout):
            self.assertFalse(f.exists(), f)
        self.assertIn(f"from {self.seat}", r.stdout)
        other = self.root / "other seat"
        other.mkdir()
        r = setup("--owner", "Tester", "--orchestrator-dir", str(other), cwd=str(self.checkout))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"LOCAL.md's '- Orchestrator folder:' is {self.seat}, not {other}", r.stdout)
        self.seat.rename(self.root / "moved")
        r = setup("--owner", "Tester", cwd=str(self.checkout))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(f"LOCAL.md's '- Orchestrator folder:' is {self.seat}: no folder.", r.stderr)

    def test_refusals(self):
        r = setup("--state", str(self.root / "none"), cwd=str(self.seat))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("Not inside a git checkout; pass --repo (or --state of an existing state folder).",
                      r.stderr)
        r = setup("--owner", "T", "--repo", str(self.checkout), "--state", str(self.root / "s"),
                  "--orchestrator-dir", str(self.root / "gone"), cwd=str(self.seat))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn(f"--orchestrator-dir: {self.root / 'gone'} is no folder.", r.stderr)
        self.assertFalse((self.root / "s").exists())

    def test_refuses_tracked_or_unrelated_existing_skills(self):
        tracked = self.checkout / ".agents" / "skills" / "orchestrator" / "SKILL.md"
        tracked.parent.mkdir(parents=True, exist_ok=True)
        tracked.write_text("# My project's tracked orchestrator skill\n")
        subprocess.run(["git", "-C", str(self.checkout), "add", str(tracked)], check=True)
        subprocess.run(["git", "-C", str(self.checkout), "commit", "-qm", "add skill"], check=True)
        r = setup("--owner", "T", "--state", str(self.root / "s_tracked"), cwd=str(self.checkout))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("tracked by git; refusing to overwrite", r.stderr)
        self.assertEqual(tracked.read_text(), "# My project's tracked orchestrator skill\n")
        self.assertFalse((self.root / "s_tracked").exists())

        untracked_seat = self.root / "custom_seat"
        other_skill = untracked_seat / ".claude" / "skills" / "orchestrator" / "SKILL.md"
        other_skill.parent.mkdir(parents=True, exist_ok=True)
        other_skill.write_text("# Unrelated skill mentioning CHARTER.md and account --check\n")
        r = setup("--owner", "T", "--repo", str(self.checkout), "--state", str(self.root / "s_custom"),
                  "--orchestrator-dir", str(untracked_seat), cwd=str(untracked_seat))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("was not written by setup.sh", r.stderr)
        self.assertEqual(other_skill.read_text(), "# Unrelated skill mentioning CHARTER.md and account --check\n")
        self.assertFalse((self.root / "s_custom").exists())

        link_seat = self.root / "link_seat"
        (link_seat / ".agents" / "skills").mkdir(parents=True, exist_ok=True)
        target_dir = self.root / "link_target"
        target_dir.mkdir()
        os.symlink(str(target_dir), str(link_seat / ".agents" / "skills" / "orchestrator"))
        r = setup("--owner", "T", "--repo", str(self.checkout), "--state", str(self.root / "s_link"),
                  "--orchestrator-dir", str(link_seat), cwd=str(link_seat))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("is a symlink; refusing to replace it", r.stderr)
        self.assertTrue((link_seat / ".agents" / "skills" / "orchestrator").is_symlink())
        self.assertFalse((self.root / "s_link").exists())

        for rel_parent in (".claude", ".claude/skills", ".agents", ".agents/skills"):
            anc_seat = self.root / ("anc_" + rel_parent.replace("/", "_").lstrip("."))
            anc_seat.mkdir(parents=True, exist_ok=True)
            (anc_seat / rel_parent).parent.mkdir(parents=True, exist_ok=True)
            outside_target = self.root / ("out_" + rel_parent.replace("/", "_").lstrip("."))
            outside_target.mkdir()
            os.symlink(str(outside_target), str(anc_seat / rel_parent))
            st_anc = self.root / ("st_" + rel_parent.replace("/", "_").lstrip("."))
            r = setup("--owner", "T", "--repo", str(self.checkout), "--state", str(st_anc),
                      "--orchestrator-dir", str(anc_seat), cwd=str(anc_seat))
            self.assertNotEqual(r.returncode, 0, rel_parent)
            self.assertIn("is a symlink; refusing to replace it", r.stderr)
            self.assertEqual(list(outside_target.iterdir()), [])
            self.assertFalse(st_anc.exists())

    def test_upgrade_from_pre_marker_main_setup(self):
        # Simulate an installation created by `main`'s pre-marker setup.sh: only the Claude skill
        # exists, carrying main's two-line "Written by the orchestrator\nkit's `setup.sh`" header
        # and no HTML marker, and no `.agents/skills/orchestrator` directory exists yet.
        state = self.checkout / ".orchestrator" / "state"
        self.run_setup(state)
        agy_dir = self.checkout / ".agents" / "skills" / "orchestrator"
        (agy_dir / "SKILL.md").unlink()
        agy_dir.rmdir()
        claude_skill = self.checkout / ".claude" / "skills" / "orchestrator" / "SKILL.md"
        legacy_text = (
            "---\nname: orchestrator\ndescription: Start or resume the orchestrator session.\n---\n\n"
            f"The state folder is `{state}`; the kit is `{KIT}`. Written by the orchestrator\n"
            "kit's `setup.sh`; rerun it rather than editing this file.\n\n"
            f"1. Before anything else, from the state folder run `python3 {KIT}/board.py account --check`.\n"
        )
        claude_skill.write_text(legacy_text)
        self.assertNotIn("<!-- generated by", claude_skill.read_text())
        local_before = (state / "LOCAL.md").read_text()
        board_before = (state / "BOARD.md").read_text()
        (state / "BRIEF_RULES.md").write_text("- Run linters before committing.\n")

        # Follow REFERENCE.md's documented update (`<kit>/setup.sh --state <state folder>`) from outside the checkout.
        r = setup("--state", str(state), cwd=str(self.root))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("<!-- generated by agent-orchestrator-kit/setup.sh -->", claude_skill.read_text())
        self.assertIn("wait-notice", claude_skill.read_text())
        self.assertTrue((agy_dir / "SKILL.md").is_file())
        self.assertIn("<!-- generated by agent-orchestrator-kit/setup.sh -->", (agy_dir / "SKILL.md").read_text())
        self.assertEqual((state / "LOCAL.md").read_text(), local_before)
        self.assertEqual((state / "BOARD.md").read_text(), board_before)
        st_status = subprocess.run(["git", "-C", str(state), "status", "--porcelain"],
                                   stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout
        self.assertEqual(st_status.strip(), "")

    def test_seat_in_linked_worktree_and_exclusion_failure(self):
        seat_main = self.root / "seat_main"
        seat_main.mkdir()
        subprocess.run(["git", "init", "-q", str(seat_main)], check=True)
        (seat_main / "README.md").write_text("# Seat repo\n")
        subprocess.run(["git", "-C", str(seat_main), "add", "README.md"], check=True,
                       env=dict(os.environ, **IDENTITY))
        subprocess.run(["git", "-C", str(seat_main), "commit", "-qm", "init"], check=True,
                       env=dict(os.environ, **IDENTITY))
        linked_seat = self.root / "linked_seat_wt"
        subprocess.run(["git", "-C", str(seat_main), "worktree", "add", "-q", "-b", "seat-wt", str(linked_seat)],
                       check=True)
        state = self.root / "st_linked_seat"
        r = setup("--owner", "Tester", "--repo", str(self.checkout), "--state", str(state),
                  "--orchestrator-dir", str(linked_seat), cwd=str(linked_seat))
        self.assertEqual(r.returncode, 0, r.stderr)
        for f in self.skills(linked_seat):
            self.assertTrue(f.is_file(), f)
            ign = subprocess.run(["git", "-C", str(linked_seat), "check-ignore", "-q",
                                  str(f.relative_to(linked_seat))])
            self.assertEqual(ign.returncode, 0, f)
        wt_status = subprocess.run(["git", "-C", str(linked_seat), "status", "--porcelain"],
                                   stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout
        self.assertEqual(wt_status.strip(), "")

        # When `.gitignore` negates a worker private file so effective exclusion fails, setup.sh exits 1
        # before creating state files or start skills.
        neg_repo = self.root / "neg_repo"
        neg_repo.mkdir()
        subprocess.run(["git", "init", "-q", str(neg_repo)], check=True)
        (neg_repo / ".gitignore").write_text("!INBOX_*.md\n")
        neg_state = self.root / "st_neg"
        r_neg = setup("--owner", "Tester", "--repo", str(neg_repo), "--state", str(neg_state))
        self.assertNotEqual(r_neg.returncode, 0)
        self.assertIn("not ignored by git", r_neg.stderr)
        self.assertFalse(neg_state.exists())
        self.assertFalse((neg_repo / ".claude" / "skills" / "orchestrator").exists())

    def test_rerun_with_state_from_another_git_repo_and_multi_repo_excludes(self):
        state = self.root / "st_multi"
        self.run_setup(state)
        alpha = self.root / "alpha"
        alpha.mkdir()
        subprocess.run(["git", "init", "-q", str(alpha)], check=True)
        seat_repo = self.root / "seat_repo"
        seat_repo.mkdir()
        subprocess.run(["git", "init", "-q", str(seat_repo)], check=True)
        local = (state / "LOCAL.md").read_text() + (
            f"- Orchestrator folder: `{seat_repo}`\n\n"
            "## Repos\n\n| Name | Checkout | GitHub | Notes |\n|---|---|---|---|\n"
            f"| main | `{self.checkout}` | acme/main | |\n"
            f"| alpha | `{alpha}` | acme/alpha | |\n"
        )
        (state / "LOCAL.md").write_text(local)
        # Running setup.sh --state from inside KIT (another git repo!) still uses LOCAL.md's checkout.
        r = setup("--state", str(state), cwd=str(KIT))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((KIT / ".claude" / "skills" / "orchestrator").exists())
        for f in self.skills(seat_repo):
            self.assertTrue(f.exists(), f)
        seat_excl = (seat_repo / ".git" / "info" / "exclude").read_text()
        self.assertIn(".claude/skills/orchestrator/", seat_excl)
        self.assertIn(".agents/skills/orchestrator/", seat_excl)
        alpha_excl = (alpha / ".git" / "info" / "exclude").read_text()
        for pat in (".claude/worktrees/", "/INBOX_*.md", "/DECISIONS_*.md", "/HANDOFF*.md"):
            self.assertIn(pat, alpha_excl)


if __name__ == "__main__":
    unittest.main()
