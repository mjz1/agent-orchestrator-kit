"""Tests for the orchestrator's folder: the checkout taken from the Repos table's first row (else
LOCAL.md's "Main checkout" line), `start` in the "Orchestrator folder" (else that
checkout), and `mergeable` naming the default repo. A LOCAL.md with neither a table nor the folder
line behaves as before. No network: gh, claude and agy are stand-ins.

Run: python3 tests/test_folder.py   (or python3 -m unittest discover tests)
"""
import json
import os
import pathlib
import shlex
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import runtime_state  # noqa: E402,F401
import test_agy  # noqa: E402
import test_board  # noqa: E402
import test_repos  # noqa: E402
from test_board import pr_json, git  # noqa: E402

KIT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KIT))
import board  # noqa: E402

TABLE = """
## Repos

| Name | Checkout | GitHub | Notes |
|---|---|---|---|
| alpha | `{alpha}` | acme/alpha | the default |
| alpha-tools | `{tools}` | acme/alpha-tools | |
"""


def without_tests(base):
    """BASE's set-up and helpers with its tests left out (they run in their own module)."""
    return type("Base", (base,), {n: None for n in dir(base) if n.startswith("test_")})


class FolderCase(without_tests(test_board.TestAccountSwitch)):
    """TestAccountSwitch's set-up: two accounts, A in force, this node."""

    def folders(self, table=True, line=None):
        """LOCAL.md with the line's checkout '/checkout' (no folder), a Repos table whose first row
        is project/alpha when TABLE, and '- Orchestrator folder: LINE' when LINE."""
        project = self.root / "project"
        self.alpha = project / "alpha"
        for d in (self.alpha, project / "alpha-tools"):
            d.mkdir(parents=True, exist_ok=True)
        text = self.local()
        if line is not None:
            text += f"- Orchestrator folder: `{line}`\n"
        if table:
            text += TABLE.format(alpha=self.alpha, tools=project / "alpha-tools")
        (self.state / "LOCAL.md").write_text(text)
        git(self.state, "commit", "-qam", "folders")

    def start_line(self, ok=True):
        return self.run_board("start", "--dry-run", ok=ok, env=self.env)

    def trust(self, account, *folders):
        (account / ".claude.json").write_text(json.dumps(
            {"projects": {str(f): {"hasTrustDialogAccepted": True} for f in folders},
             "mcpServers": {"m1": {}}}))


class TestStartFolder(FolderCase):
    def test_with_neither_table_nor_line_start_runs_in_the_checkout_line_as_before(self):
        checkout = self.root / "checkout"
        checkout.mkdir()
        (self.state / "LOCAL.md").write_text(self.local().replace("`/checkout`", f"`{checkout}`"))
        git(self.state, "commit", "-qam", "checkout")
        self.assertIn(f"cd {checkout} && CLAUDE_CONFIG_DIR={self.a} claude -n orchestrator ",
                      self.start_line().stdout)
        (self.state / "LOCAL.md").write_text(self.local().replace(f"`{checkout}`", "`/nowhere`"))
        r = self.start_line(ok=False)
        self.assertIn("LOCAL.md's 'Main checkout' is /nowhere: no folder", r.stderr)  # as before

    def test_the_tables_first_row_wins_over_the_line(self):
        self.folders()
        r = self.start_line()
        self.assertIn(f"cd {self.alpha} && ", r.stdout)
        self.assertNotIn("/checkout", r.stdout)

    def test_the_orchestrator_folder_line_wins_and_is_checked(self):
        seat = self.root / "project"
        self.folders(line=seat)
        r = self.start_line()
        self.assertIn(f"cd {seat} && CLAUDE_CONFIG_DIR={self.a} claude -n orchestrator "
                      "--remote-control orchestrator /orchestrator", r.stdout)
        self.run_board("start", env=self.env)  # really started: claude under A, the same argv
        self.assertEqual(self.calls(), [{"config": str(self.a), "args": [
            "-n", "orchestrator", "--remote-control", "orchestrator", "/orchestrator"]}])
        text = self.local().replace(f"`{seat}`", f"`{seat / 'gone'}`")
        (self.state / "LOCAL.md").write_text(text)
        r = self.start_line(ok=False)
        self.assertIn(f"LOCAL.md's 'Orchestrator folder' is {seat / 'gone'}: no folder", r.stderr)

    def test_a_trailing_slash_names_the_same_folder(self):
        seat = self.root / "project"
        self.folders(line=f"{seat}/")
        b = self.state / "BOARD.md"
        self.assertEqual(board.orchestrator_folder(b), str(seat))
        self.assertIn(f"cd {seat} && ", self.start_line().stdout)
        (self.state / "LOCAL.md").write_text(self.local().replace(f"`{self.alpha}`", f"`{self.alpha}/`"))
        self.assertEqual(board.main_checkout(b), str(self.alpha))
        self.assertEqual(board.project_folder(board.main_checkout(b)), board.project_folder(self.alpha))

    def test_the_folder_line_without_a_table_and_a_tilde(self):
        self.folders(table=False, line="~/seat")
        home = self.root / "home"
        (home / "seat").mkdir(parents=True)
        r = self.run_board("start", "--dry-run", env=dict(self.env, HOME=str(home)))
        self.assertIn(f"cd {home / 'seat'} && ", r.stdout)


class TestSwitchFolder(FolderCase):
    def test_the_new_account_must_trust_the_orchestrator_folder_too(self):
        seat = self.root / "project"
        self.folders(line=seat)
        self.trust(self.b, self.alpha)  # trusts the checkout only
        r = self.switch(self.b, "--dry-run", ok=False)
        self.assertIn(f"{self.b} has not trusted the orchestrator folder {seat}: run "
                      f"`cd {seat} && CLAUDE_CONFIG_DIR={self.b} claude`", r.stderr)
        self.trust(self.b, self.alpha, seat)
        r = self.switch(self.b, "--yes")
        self.assertIn(f"(without orc: cd {seat} && CLAUDE_CONFIG_DIR={self.b} claude -n orchestrator",
                      r.stdout)

    def test_without_the_line_only_the_checkout_is_checked(self):
        self.folders()
        self.trust(self.b, self.alpha)
        r = self.switch(self.b, "--yes")
        self.assertNotIn("orchestrator folder", r.stdout + r.stderr)
        self.assertIn(f"(without orc: cd {self.alpha} && ", r.stdout)


class TestHelpers(FolderCase):
    """main_checkout and orchestrator_folder read in this process (LOCAL.md beside BOARD.md)."""

    def test_main_checkout_and_orchestrator_folder(self):
        b = self.state / "BOARD.md"
        self.assertEqual(board.main_checkout(b), "/checkout")
        self.assertEqual(board.orchestrator_folder(b), "/checkout")
        self.folders()
        self.assertEqual(board.main_checkout(b), str(self.alpha))
        self.assertEqual(board.orchestrator_folder(b), str(self.alpha))
        self.assertEqual(board.main_checkout(b, "utf-8"), str(self.alpha))
        # An empty Checkout on the first row falls back to the line.
        (self.state / "LOCAL.md").write_text(self.local().replace(f"`{self.alpha}`", "—"))
        self.assertEqual(board.main_checkout(b), "/checkout")
        (self.state / "LOCAL.md").write_text(self.local().replace("- Main checkout: `/checkout`\n", ""))
        self.assertIsNone(board.main_checkout(b))
        self.assertIsNone(board.orchestrator_folder(b))

    def test_worker_paths_follow_the_table_when_it_differs_from_the_line(self):
        self.folders()  # the line says /checkout (no folder); the table says project/alpha
        inbox = self.alpha / ".claude" / "worktrees" / "alpha-orc-7" / "INBOX_alpha-orc-7.md"
        inbox.parent.mkdir(parents=True)
        inbox.write_text("## 2026-12-14 10:00\n\nUPDATE made-up.\n")
        self.assertIn(inbox, board.inbox_files(self.state / "BOARD.md"))

    def test_own_session_reads_the_orchestrator_folders_transcripts(self):
        seat = self.root / "project"
        self.folders(line=seat)
        saved = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(saved)))
        os.environ["BOARD_PROJECTS"] = str(self.root / "transcripts")
        sid, other = "abcdef01-2345-6789-abcd-ef0123456789", "fedcba01-2345-6789-abcd-ef0123456789"
        for folder, name, when in ((seat, sid, 1000), (self.alpha, other, 2000)):
            own = board.project_folder(folder)  # the checkout's is newer, yet the seat's is read
            own.mkdir(parents=True)
            (own / f"{name}.jsonl").write_text("{}\n")
            os.utime(str(own / f"{name}.jsonl"), (when, when))
        (self.state / "ADDRESS").write_text("uds:/nowhere.sock\n")
        found, how = board.own_session(self.state / "BOARD.md", set())
        self.assertEqual(found, sid)
        self.assertIn("orchestrator folder's project folder", how)


class TestMergeableRepo(test_repos.ReposCase):
    def test_with_a_table_mergeable_names_the_default_repo(self):
        self.github({"acme/mainrepo": {"graphql 789": pr_json()}})
        r = self.board_("mergeable", "789")
        self.assertIn("#789", r.stdout + r.stderr)
        graphql, rest = self.calls()
        self.assertIn("owner=acme", graphql)
        self.assertIn("repo=mainrepo", graphql)
        self.assertNotIn("owner={owner}", graphql)
        self.assertEqual(rest[:2], ["api", "repos/acme/mainrepo/pulls/789"])


class TestMergeableNoTable(without_tests(test_board.TestMergeable)):
    """Without a table, mergeable reads gh's {owner} and {repo} of the checkout, as before."""

    def test_without_a_table_mergeable_reads_the_checkouts_repo(self):
        calls = self.root / "calls"
        os.environ["BOARD_GH"] = f"{sys.executable} {self.root / 'log_gh.py'} {calls} {self.gh}"
        self.addCleanup(os.environ.pop, "BOARD_GH", None)  # tearDown pops it too
        n = len(self.gh.split())  # the stand-in's own words before gh's arguments
        (self.root / "log_gh.py").write_text(
            "import json, subprocess, sys\n"
            f"open(sys.argv[1], 'a').write(json.dumps(sys.argv[2 + {n}:]) + '\\n')\n"
            "sys.exit(subprocess.call(sys.argv[2:]))\n")
        self.mergeable({"graphql 789": pr_json()}, "789")
        graphql, rest = [json.loads(l) for l in calls.read_text().splitlines()]
        self.assertIn("owner={owner}", graphql)
        self.assertEqual(rest[:2], ["api", "repos/{owner}/{repo}/pulls/789"])


class TestAgyStartFolder(without_tests(test_agy.TestAgyOrchestrator)):
    """An agy orchestrator starts in the orchestrator folder and trusts it, and writes what a
    Claude seat writes: no write deny on a .git folder, the kit or account.env; a merge asks."""

    def test_agy_start_runs_in_the_orchestrator_folder(self):
        self._outside_claude()
        import socket as _sock
        seat = self.root / "seat"
        seat.mkdir()
        text = (self.state / "LOCAL.md").read_text().replace(
            "- Node: nodeA", f"- Node: {_sock.gethostname().split('.')[0]}")
        (self.state / "LOCAL.md").write_text(text + f"- Orchestrator folder: `{seat}`\n")
        git(self.state, "commit", "-qam", "seat")
        r = self.run_board("start", "--agent", "agy", "--dry-run", env=self.env)
        line = r.stdout.splitlines()[0]
        self.assertTrue(line.startswith(f"cd {shlex.quote(str(seat.resolve()))} && "), line)
        settings = json.loads(shlex.split(line)[shlex.split(line).index("--settings") + 1])
        self.assertEqual(settings["trustedWorkspaces"], [str(seat.resolve())])
        perms = settings["permissions"]
        self.assertIn("command(gh pr merge)", perms["ask"])
        self.assertNotIn("command(gh pr merge)", perms["deny"])
        self.assertIn("command(git push --force)", perms["deny"])  # the footguns stay
        self.assertTrue(all(".git" not in d and "account.env" not in d and str(KIT) not in d
                            and str(KIT.resolve()) not in d for d in perms["deny"]), perms["deny"])
        # With a Repos table too: no repo's .git is closed.
        other = self.root / "alpha-tools"
        other.mkdir()
        (self.state / "LOCAL.md").write_text((self.state / "LOCAL.md").read_text() + TABLE.format(
            alpha=self.checkout, tools=other))
        git(self.state, "commit", "-qam", "table")
        r = self.run_board("start", "--agent", "agy", "--dry-run", env=self.env)
        words = shlex.split(r.stdout.splitlines()[0])
        deny = json.loads(words[words.index("--settings") + 1])["permissions"]["deny"]
        self.assertEqual([d for d in deny if d.startswith("write_file(")],
                         [d for d in deny if str(self.agystate.resolve()) in d or str(self.agystate) in d])


if __name__ == "__main__":
    unittest.main()
