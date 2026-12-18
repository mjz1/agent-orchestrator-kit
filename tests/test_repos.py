"""Tests for a board over several repos: LOCAL.md's Repos table and GitHub organization line, the
Repo column, and refs ('#N' in the default repo, 'alpha#N' in another). No network: gh is a
stand-in that keeps a JSON file of GitHub per repo.

Run: python3 tests/test_repos.py   (or python3 -m unittest discover tests)
"""
import json
import os
import pathlib
import re
import socket
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import runtime_state  # noqa: E402
from test_board import BoardCase, FAKE_CLAUDE, FAKE_HERDR, FAKE_RM, INDEX, NO_PROC, SID_T, git  # noqa: E402

# gh per repo: the data file is {where: test_board's FAKE_GH data}, WHERE being the repo the call
# names ('-R acme/alpha', or owner= and repo= in GraphQL), or "local" for a call that names none
# (gh reads the repo of its working folder). Each call is logged, then answered by FAKE_GH.
REPO_GH = """import json, runpy, sys
data = json.load(open(sys.argv[1]))
args = sys.argv[2:]
with open(sys.argv[1] + ".calls", "a") as fh:
    fh.write(json.dumps(args) + "\\n")
if "-R" in args:
    i = args.index("-R")
    where, args = args[i + 1], args[:i] + args[i + 2:]
else:
    owner = next((a[6:] for a in args if a.startswith("owner=")), "{owner}")
    name = next((a[5:] for a in args if a.startswith("repo=")), "{repo}")
    where = "local" if owner == "{owner}" else owner + "/" + name
if data.get("STRICT") and where not in data and "graphql" in args:  # a repo GitHub does not know
    print(json.dumps({"data": {"repository": None}, "errors": [{"message": "Could not resolve to a Repository"}]}))
    sys.exit(1)
sel = sys.argv[1] + ".sel"
with open(sel, "w") as fh:
    json.dump(data.get(where, {}), fh)
sys.argv = [sys.argv[0], sel] + args
runpy.run_path(%r, run_name="__main__")
"""

REPOS = """
- GitHub organization: acme

## Repos

| Name | Checkout | GitHub | Notes |
|---|---|---|---|
| mainrepo | `{mainrepo}` | acme/mainrepo | the default |
| alpha | `{alpha}` |  | GitHub name from the organization |
| alpha-tools | `{tools}` | acme/alpha-tools | a name that starts with another |
"""

PR_OPEN = {"state": "OPEN", "isDraft": False, "headRefOid": "abc1234ffff", "reviewDecision": "",
           "reviewRequests": [], "statusCheckRollup": []}
PR_MERGED = dict(PR_OPEN, state="MERGED")


class ReposCase(BoardCase):
    TABLE = True

    def setUp(self):
        super().setUp()
        project = self.root / "project"
        self.checkout = project / "mainrepo"
        for name in ("mainrepo", "alpha", "alpha-tools"):
            (project / name).mkdir(parents=True)
        (self.handoffs / "active").mkdir(parents=True)
        local = (self.state / "LOCAL.md").read_text().replace("`/checkout`", f"`{self.checkout}`")
        if self.TABLE:
            local += REPOS.format(mainrepo=self.checkout, alpha=project / "alpha",
                                  tools=project / "alpha-tools")
        (self.state / "LOCAL.md").write_text(local)
        git(self.state, "commit", "-qam", "repos")
        (self.root / "repo_gh.py").write_text(REPO_GH % str(self.root / "fake_gh.py"))
        self.data = self.root / "github.json"
        self.github({})
        self.env = NO_PROC(self.root)
        self.env["BOARD_GH"] = f"{sys.executable} {self.root / 'repo_gh.py'} {self.data}"
        (self.state / "ADDRESS").write_text(f"uds:{self.env['CLAUDE_CODE_MESSAGING_SOCKET']}\n")
        (self.root / "fake_squeue.py").write_text("")
        self.env["BOARD_SQUEUE"] = f"{sys.executable} {self.root / 'fake_squeue.py'}"

    def board_(self, *args, ok=True):
        return self.run_board(*args, ok=ok, env=self.env)

    def github(self, data):
        self.data.write_text(json.dumps(data))
        calls = pathlib.Path(str(self.data) + ".calls")
        if calls.exists():
            calls.unlink()

    def calls(self):
        path = pathlib.Path(str(self.data) + ".calls")
        return [json.loads(l) for l in path.read_text().splitlines()] if path.exists() else []

    def header(self):
        return next(l for l in self.board().splitlines() if l.startswith("| Session | Kind"))


class TestRepoColumn(ReposCase):
    def test_the_column_comes_only_with_a_row_in_a_repo(self):
        self.board_("row", "orc-7", "state=running", "repo=—")
        self.assertNotIn("Repo", self.header())
        self.board_("row", "alpha-orc-3-cld", "kind=issue-bound", "repo=alpha")
        self.assertTrue(self.header().endswith("| Repo |"), self.header())
        row = next(l for l in self.board().splitlines() if l.startswith("| `alpha-orc-3-cld`"))
        self.assertTrue(row.endswith("| alpha |"), row)
        seven = next(l for l in self.board().splitlines() if l.startswith("| `orc-7`"))
        self.assertTrue(seven.endswith("| — |"), seven)

    def test_a_name_not_in_the_table_is_refused_in_the_cell_and_in_refs(self):
        r = self.board_("row", "orc-7", "repo=nope", ok=False)
        self.assertIn("repo: No repo named 'nope' in LOCAL.md's Repos table (known: mainrepo, alpha, "
                      "alpha-tools; a bare #N means mainrepo).", r.stderr)
        r = self.board_("row", "orc-7", "repo=Alpha", ok=False)  # names match exactly
        self.assertIn("No repo named 'Alpha'", r.stderr)
        r = self.board_("row", "orc-7", "next=merge alpha-tool#4", ok=False)
        self.assertIn("next: No repo named 'alpha-tool'", r.stderr)
        r = self.board_("row", "orc-7", "issues=acme/beta#4", ok=False)
        self.assertIn("issues: No repo named 'acme/beta'", r.stderr)
        self.assertNotIn("nope", self.board() + self.board_("show", "orc-7").stdout)
        # PR#45 and issue#3 are bare refs; '#70-#71' and '#30/#31' are two bare refs each.
        self.board_("row", "orc-7", "issues=PR#45, issue#3, #70-#71, #30/#31",
                    "next=review alpha-tools#4 and acme/alpha#5")

    def test_apply_checks_the_same(self):
        ops = self.root / "ops.json"
        ops.write_text(json.dumps([{"op": "row", "session": "alpha-orc-9-cld", "repo": "beta"}]))
        r = self.board_("apply", str(ops), ok=False)
        self.assertIn("No repo named 'beta'", r.stderr)
        ops.write_text(json.dumps([{"op": "row", "session": "alpha-orc-9-cld", "repo": "alpha",
                                    "prs": "alpha#9 open head abc1234"}]))
        self.board_("apply", str(ops))
        self.assertIn("| alpha |", self.board())

    def test_show_names_the_repo_only_when_set(self):
        self.board_("row", "alpha-orc-3-cld", "state=running", "repo=alpha")
        out = self.board_("show").stdout
        self.assertIn("`alpha-orc-3-cld` (alpha)  [running]", out)
        self.assertIn("`orc-7`  [waiting-review]", out)
        start = self.board_("show", "--start").stdout
        self.assertIn("  alpha-orc-3-cld (alpha)  [running]", start)
        self.assertIn("  orc-7  [waiting-review]", start)
        self.assertIn("Repo: alpha", self.board_("show", "alpha-orc-3-cld").stdout)
        self.assertNotIn("Repo:", self.board_("show", "orc-7").stdout)


class TestRefs(ReposCase):
    def test_the_same_number_in_two_repos_is_read_in_each(self):
        self.github({"acme/mainrepo": {"item 70": {"__typename": "PullRequest", "state": "MERGED"}},
                     "acme/alpha": {"item 70": {"__typename": "PullRequest", "state": "OPEN"}}})
        r = self.board_("ask", "orc-7", "Merge alpha#70 after #70?", ok=False)
        self.assertIn("Not asked: the question names PR #70 merged.", r.stderr)
        graphql = [c for c in self.calls() if "graphql" in c]
        self.assertEqual(sorted((c[c.index("-f") + 1], c[c.index("-f") + 3]) for c in graphql),
                         [("owner=acme", "repo=alpha"), ("owner=acme", "repo=mainrepo")])
        self.github({"acme/mainrepo": {"item 70": {"__typename": "PullRequest", "state": "OPEN"}},
                     "acme/alpha": {"item 70": {"__typename": "PullRequest", "state": "MERGED"}}})
        r = self.board_("ask", "orc-7", "Merge alpha#70 after #70?", ok=False)
        self.assertIn("Not asked: the question names PR alpha#70 merged.", r.stderr)

    def test_a_bare_ref_is_the_default_repo_from_every_row(self):
        self.board_("row", "alpha-orc-3-cld", "repo=alpha")
        self.github({"acme/mainrepo": {"item 12": {"__typename": "Issue", "state": "CLOSED"}},
                     "acme/alpha": {"item 12": {"__typename": "Issue", "state": "OPEN"}}})
        r = self.board_("ask", "alpha-orc-3-cld", "Close #12?", ok=False)
        self.assertIn("names issue #12 closed", r.stderr)
        self.assertRegex(self.board_("ask", "alpha-orc-3-cld", "Close alpha#12?").stdout.strip(), r"^D\d+$")

    def test_hyphenated_and_full_names(self):
        self.github({"acme/alpha-tools": {"item 46": {"__typename": "Issue", "state": "CLOSED"}},
                     "acme/alpha": {"item 46": {"__typename": "Issue", "state": "OPEN"}}})
        r = self.board_("ask", "orc-7", "Close alpha-tools#46?", ok=False)
        self.assertIn("names issue alpha-tools#46 closed", r.stderr)
        r = self.board_("ask", "orc-7", "Close acme/alpha-tools#46?", ok=False)
        self.assertIn("names issue alpha-tools#46 closed", r.stderr)
        self.assertRegex(self.board_("ask", "orc-7", "Close alpha#46?").stdout.strip(), r"^D\d+$")
        r = self.board_("ask", "orc-7", "Close other/alpha#46?", ok=False)
        self.assertIn("No repo named 'other/alpha'", r.stderr)
        r = self.board_("ask", "orc-7", "Close nope#5 and PR#45?", ok=False)
        self.assertIn("No repo named 'nope'", r.stderr)
        self.assertNotIn("PR", r.stderr.split("known")[0])

    def test_sync_names_each_prs_repo(self):
        self.board_("row", "alpha-orc-3-cld", "repo=alpha", "prs=alpha#70 open head abc1234")
        self.board_("row", "orc-7", "prs=#70 open head abc1234")
        self.github({"acme/mainrepo": {"70": PR_MERGED}, "acme/alpha": {"70": PR_OPEN}})
        out = self.board_("sync").stdout
        self.assertIn("alpha-orc-3-cld  PR alpha#70: open, head abc1234f", out)
        self.assertIn("orc-7  PR #70: merged, head abc1234f", out)
        self.assertIn("differs: state is merged", out)
        self.assertEqual(out.count("differs:"), 1, out)
        views = sorted(c[:5] for c in self.calls() if "view" in c)
        self.assertEqual(views, [["pr", "view", "70", "-R", "acme/alpha"],
                                 ["pr", "view", "70", "-R", "acme/mainrepo"]])

    def test_sync_reports_a_name_written_by_hand(self):
        # A cell edited by hand is not checked by `row`: sync names it and goes on.
        self.board_("row", "orc-7", "prs=#70 open head abc1234")
        (self.state / "BOARD.md").write_text(self.board().replace("#70 open head", "beta#5 open, #70 open head"))
        self.github({"acme/mainrepo": {"70": PR_OPEN}})
        out = self.board_("sync").stdout
        self.assertIn("orc-7  PR beta#5: not checked: No repo named 'beta'", out)
        self.assertIn("orc-7  PR #70: open", out)

    def test_sweep_reads_watching_and_decisions_in_their_repos(self):
        self.board_("row", "alpha-orc-3-cld", "repo=alpha", "prs=alpha#70 open head abc1234")
        self.board_("watch", "alpha-tools#9 release", "it ships", "tell the owner")
        self.board_("watch", "#9 note", "reviewer replies", "tell the owner")
        self.board_("ask", "alpha-orc-3-cld", "Approve alpha#44?")
        watch = lambda state: {"__typename": "Issue", "state": state, "updatedAt": "2026-12-03T10:00:00Z",
                               "comments": {"nodes": []}}
        self.github({"acme/mainrepo": {"watch 9": watch("OPEN"), "watch 44": watch("OPEN")},
                     "acme/alpha-tools": {"watch 9": watch("CLOSED")},
                     "acme/alpha": {"70": PR_OPEN,
                                    "watch 44": {"__typename": "PullRequest", "state": "MERGED"}}})
        out = self.board_("sweep").stdout
        self.assertIn("| alpha-tools#9 closed, updated 2026-12-03", out)
        self.assertIn("| #9 open, updated 2026-12-03", out)
        self.assertIn("(alpha-orc-3-cld): names PR alpha#44 merged; is it still a question?", out)
        self.assertIn("Sync: 1 owned PRs, 0 differences.", out)
        self.assertNotIn("could not be read", out)


    def test_bare_forms_are_read_in_the_default_repo(self):
        self.github({})
        self.board_("ask", "orc-7", "Merge PR#45, issue#3, #70-#71 and #30/#31?")
        graphql = [c for c in self.calls() if "graphql" in c]
        self.assertEqual(len(graphql), 1, graphql)
        self.assertIn("repo=mainrepo", graphql[0])
        self.assertEqual(sorted(re.findall(r"n(\d+):", graphql[0][-1]), key=int),
                         ["3", "30", "31", "45", "70", "71"])

    def test_a_ref_glued_to_other_text_is_refused(self):
        for text, name in (("Close .github#3?", ".github"), ("See github.com/other/alpha#3", "other/alpha"),
                           ("Close _x#3?", "_x")):
            r = self.board_("ask", "orc-7", text, ok=False)
            self.assertIn(f"No repo named {name!r}", r.stderr)
        r = self.board_("watch", "nope#3 release", "it ships", "tell", ok=False)
        self.assertIn("No repo named 'nope'", r.stderr)
        r = self.board_("watch", "release", "it ships", "close beta#4", ok=False)
        self.assertIn("No repo named 'beta'", r.stderr)

    def test_sync_reads_a_bare_ref_from_a_row_in_another_repo_in_the_default_repo(self):
        self.board_("row", "alpha-orc-3-cld", "repo=alpha", "prs=#70 open head abc1234")
        self.github({"acme/mainrepo": {"70": PR_OPEN}})
        self.assertIn("alpha-orc-3-cld  PR #70: open", self.board_("sync").stdout)
        self.assertEqual([c[:5] for c in self.calls()], [["pr", "view", "70", "-R", "acme/mainrepo"]])

    def test_sweep_says_what_it_could_not_read(self):
        self.board_("watch", "alpha-tools#9 release", "it ships", "tell the owner")
        self.board_("ask", "orc-7", "Merge alpha#4?")
        board = self.board().replace("Merge alpha#4?", "Merge alpha#4 and beta#2?")
        (self.state / "BOARD.md").write_text(board)  # an edit by hand: no check on write
        self.github({"acme/alpha-tools": {"FAIL": 1}})
        out = self.board_("sweep").stdout
        self.assertIn("| alpha-tools#9 not read (gh failed: gh: no network)", out)
        self.assertIn("Open decisions with refs not checked: 1:", out)
        self.assertIn("beta#2 names no repo in LOCAL.md's Repos table", out)
        board = self.board().replace("alpha-tools#9 release", "_x#9 release")
        (self.state / "BOARD.md").write_text(board)
        self.assertIn("_x#9 names no repo", self.board_("sweep").stdout)

    def test_sweep_says_when_the_default_repos_github_name_is_wrong(self):
        self.board_("watch", "#9 note", "a reply", "tell the owner")
        self.board_("ask", "orc-7", "Close #9?")
        self.github({"STRICT": 1})  # GitHub knows none of the repos: "repository": null
        out = self.board_("sweep").stdout
        self.assertIn("| #9 not read (GitHub found no repo acme/mainrepo)", out)
        self.assertIn("Open decisions with refs not checked: 1:", out)

    def test_refs_joined_by_slash_or_dash_keep_their_repos(self):
        self.github({})
        self.board_("ask", "orc-7", "Merge #70/alpha#71 and alpha#72-alpha-tools#73?")
        asked = {c[c.index("-f") + 3]: re.findall(r"n(\d+):", c[-1]) for c in self.calls() if "graphql" in c}
        self.assertEqual(asked, {"repo=mainrepo": ["70"], "repo=alpha": ["71", "72"], "repo=alpha-tools": ["73"]})
        for text, name in (("Close #70/nope#71?", "nope"), ("Close a/b/nope#3?", "b/nope"), ("Close -nope#3?", "nope"),
                           ("Close _other/alpha#3?", "_other/alpha"), ("Close _other-alpha#3?", "_other-alpha")):
            self.assertIn(f"No repo named {name!r}", self.board_("ask", "orc-7", text, ok=False).stderr)

    def test_one_cell_owning_the_same_number_in_two_repos(self):
        self.board_("row", "alpha-orc-3-cld", "repo=alpha", "prs=alpha#70 open head abc1234; #70 merged")
        self.github({"acme/mainrepo": {"70": PR_MERGED}, "acme/alpha": {"70": PR_OPEN}})
        out = self.board_("sync").stdout
        self.assertIn("alpha-orc-3-cld  PR alpha#70: open", out)
        self.assertIn("alpha-orc-3-cld  PR #70: merged", out)
        self.assertIn("0 differences", out)
        # Each ref keeps its own part of the cell, even beside an unknown name with the same number.
        (self.state / "BOARD.md").write_text(self.board().replace("alpha#70 open head abc1234; #70 merged",
                                                                  "_x#70 open; #70 merged"))
        out = self.board_("sync").stdout
        self.assertIn("PR _x#70: not checked", out)
        self.assertIn("0 differences", out)

    def test_an_empty_or_placeholder_repo_adds_no_column_and_does_not_fail(self):
        self.board_("row", "orc-7", "state=running")  # the fixture board gains its standard columns
        r = self.board_("row", "orc-7", "repo=—")
        self.assertIn("Nothing changed", r.stderr)
        self.board_("row", "orc-7", "repo=`—`", "state=running")
        self.assertNotIn("Repo", self.header())

    def test_apply_refuses_before_anything_runs(self):
        ops = self.root / "ops.json"
        ops.write_text(json.dumps([{"op": "ask", "session": "orc-7", "question": "Merge #70?"},
                                   {"op": "watch", "item": "beta#1", "condition": "x", "action": "y"},
                                   {"op": "row", "session": "orc-7", "next": "see gamma#2"}]))
        r = self.board_("apply", str(ops), ok=False)
        self.assertEqual(r.stdout, "")
        self.assertIn("change 2: No repo named 'beta'", r.stderr)
        self.assertIn("change 3: next: No repo named 'gamma'", r.stderr)
        self.assertEqual(self.calls(), [])

    def test_the_bot_review_check_reads_only_the_default_repo(self):
        self.board_("row", "orc-7", "prs=#70 open head abc1234")
        self.board_("row", "alpha-orc-3-cld", "repo=alpha", "prs=alpha#71 open head abc1234")
        self.github({"acme/mainrepo": {"70": PR_OPEN, "pr 70": dict(PR_OPEN, number=70, title="x", baseRefName="main",
                                                                 mergeStateStatus="CLEAN", author={"login": "a"},
                                                                 reviewRequests={"nodes": []},
                                                                 reviews={"totalCount": 0, "nodes": []},
                                                                 commits={"nodes": []})},
                     "acme/alpha": {"71": PR_OPEN}})
        out = self.board_("sweep").stdout
        self.assertIn("Sync: 2 owned PRs, 0 differences.", out)
        pr_calls = [c for c in self.calls() if "graphql" in c and "board.py pr" in c[-1]]
        self.assertEqual(len(pr_calls), 1, pr_calls)
        self.assertIn("repo=mainrepo", pr_calls[0])
        self.assertEqual(re.findall(r"p(\d+):", pr_calls[0][-1]), ["70"])

    def test_apply_emptying_the_repo_adds_no_column(self):
        ops = self.root / "ops.json"
        ops.write_text(json.dumps([{"op": "row", "session": "orc-7", "repo": "—", "state": "running"}]))
        self.board_("apply", str(ops))
        self.assertNotIn("Repo", self.header())

    def test_a_bad_table_is_refused(self):
        local = (self.state / "LOCAL.md").read_text()
        (self.state / "LOCAL.md").write_text(local.replace("| acme/alpha-tools |", "| https://github.com/acme/alpha-tools |"))
        r = self.board_("ask", "orc-7", "Close #3?", ok=False)
        self.assertIn("the GitHub name of alpha-tools is 'https://github.com/acme/alpha-tools'; write it as owner/name", r.stderr)
        (self.state / "LOCAL.md").write_text(local.replace("| alpha-tools |", "| alpha |"))
        r = self.board_("ask", "orc-7", "Close #3?", ok=False)
        self.assertIn("'alpha' cannot name a repo", r.stderr)
        (self.state / "LOCAL.md").write_text(local.replace("| Name | Checkout |", "| Repo | Checkout |"))
        r = self.board_("ask", "orc-7", "Close #3?", ok=False)
        self.assertIn("needs a Name column", r.stderr)


class TestNoGitHubName(ReposCase):
    TABLE = False

    def setUp(self):
        super().setUp()
        project = self.root / "project"
        (self.state / "LOCAL.md").write_text((self.state / "LOCAL.md").read_text() + (
            "\n## Repos\n\n| Name | Checkout | GitHub | Notes |\n|---|---|---|---|\n"
            f"| mainrepo | `{self.checkout}` |  | |\n| alpha | `{project / 'alpha'}` |  | |\n"))
        git(self.state, "commit", "-qam", "no GitHub names")

    def test_the_default_repo_reads_its_checkout_and_another_is_not_checked(self):
        self.board_("row", "alpha-orc-3-cld", "repo=alpha", "prs=alpha#5 open head abc1234")
        self.board_("row", "orc-7", "prs=#70 open head abc1234")
        self.github({"local": {"70": PR_OPEN}})
        out = self.board_("sync").stdout
        self.assertIn("PR alpha#5: not checked: LOCAL.md gives no GitHub name for alpha", out)
        self.assertIn("orc-7  PR #70: open", out)
        self.assertEqual([c[:3] for c in self.calls()], [["pr", "view", "70"]])
        r = self.board_("ask", "orc-7", "Close alpha#5 and #70?")
        self.assertIn("no GitHub name for alpha; states of alpha#5 not checked", r.stderr)
        self.board_("watch", "alpha#5 release", "it ships", "tell the owner")
        out = self.board_("sweep").stdout
        self.assertIn("| alpha#5 not read (LOCAL.md gives no GitHub name for alpha)", out)
        self.assertIn("Open decisions with refs not checked: 1:", out)

    def test_a_placeholder_github_cell_takes_the_organization(self):
        local = (self.state / "LOCAL.md").read_text()
        (self.state / "LOCAL.md").write_text(local.replace("|  | |\n", "| — | |\n") + "\n- GitHub organization: acme\n")
        self.board_("row", "alpha-orc-3-cld", "repo=alpha", "prs=alpha#5 open head abc1234")
        self.github({"acme/alpha": {"5": PR_OPEN}})
        self.assertIn("PR alpha#5: open", self.board_("sync").stdout)
        self.assertIn(["pr", "view", "5", "-R", "acme/alpha"], [c[:5] for c in self.calls()])


class TestNoTable(ReposCase):
    """A board whose LOCAL.md has no Repos table works as before the table existed."""
    TABLE = False

    def test_rows_refs_and_gh_calls_as_before(self):
        r = self.board_("row", "orc-7", "repo=alpha", ok=False)
        self.assertIn("LOCAL.md has no Repos table", r.stderr)
        self.board_("row", "orc-7", "prs=#70 open head abc1234", "next=see alpha#70 and nope#3")
        self.assertNotIn("Repo", self.header())
        self.github({"local": {"70": PR_OPEN, "item 70": {"__typename": "PullRequest", "state": "MERGED"}}})
        self.assertIn("orc-7  PR #70: open", self.board_("sync").stdout)
        r = self.board_("ask", "orc-7", "Merge nope#70?", ok=False)  # read as a bare #70
        self.assertIn("names PR #70 merged", r.stderr)
        for c in self.calls():
            self.assertNotIn("-R", c)
            if "graphql" in c:
                self.assertIn("owner={owner}", c)
        self.assertNotIn("(", self.board_("show", "--start").stdout.split("Active")[1].split("\n")[1])
        self.board_("watch", "#9 note", "a reply", "tell the owner")
        self.github({"local": {"watch 9": {"__typename": "Issue", "state": "OPEN", "updatedAt": "2026-12-03T10:00:00Z",
                                           "comments": {"nodes": []}}}})
        self.assertIn("| #9 open, updated 2026-12-03", self.board_("sweep").stdout)
        for c in self.calls():
            self.assertNotIn("-R", c)
            if "graphql" in c:
                self.assertIn("owner={owner}", c)


class TestMultiRepoLifecycle(ReposCase):
    """End-to-end worker lifecycle across two actual git repositories (`mainrepo` and `alpha`)."""

    def _init_git_repo(self, path):
        origin = self.root / f"{path.name}.origin.git"
        git(self.root, "init", "-q", "--bare", str(origin))
        for k, v in (("user.email", "t@example.com"), ("user.name", "t")):
            git(self.root, "-C", str(origin), "config", k, v)
        git(self.root, "init", "-q", str(path))
        for k, v in (("user.email", "t@example.com"), ("user.name", "t")):
            git(path, "config", k, v)
        git(path, "remote", "add", "origin", str(origin))
        (path / "README.md").write_text(f"# {path.name}\n")
        git(path, "add", ".")
        git(path, "commit", "-qm", "init")
        git(path, "push", "-q", "origin", "HEAD")

    def test_brief_launch_inbox_retire_and_done_across_two_actual_repos(self):
        alpha = self.root / "project" / "alpha"
        self._init_git_repo(self.checkout)
        self._init_git_repo(alpha)
        for d in ("active", "archive"):
            (self.handoffs / d).mkdir(parents=True, exist_ok=True)
        (self.handoffs / "INDEX.md").write_text(INDEX)

        self.board_("row", "orc-7", "worktree=`.claude/worktrees/orc-7`", "state=running")
        self.board_("row", "alpha-orc-3", "repo=alpha",
                    "worktree=`.claude/worktrees/alpha-orc-3`; `worktree-alpha-orc-3`",
                    "issues=alpha#3", "state=running")

        draft = self.root / "draft.md"
        draft.write_text("# Brief: {name}\nRepo: {repo} ({repo_github}) at {repo_checkout}\nInbox: {inbox}\n")
        b_main = self.board_("brief", "orc-7", "--from", str(draft)).stdout
        b_alpha = self.board_("brief", "alpha-orc-3", "--from", str(draft)).stdout
        self.assertIn(f"at {self.checkout}\nInbox: {self.checkout}/.claude/worktrees/orc-7/INBOX_orc-7.md", b_main)
        self.assertIn(f"Repo: alpha (acme/alpha) at {alpha}\n"
                      f"Inbox: {alpha}/.claude/worktrees/alpha-orc-3/INBOX_alpha-orc-3.md", b_alpha)

        # Launch -w dispatches into each row's own repo checkout.
        (self.root / "fake_launch.py").write_text(FAKE_CLAUDE)
        (self.root / "fake_herdr.py").write_text(FAKE_HERDR)
        st = self.root / "claude_state.json"
        hst = self.root / "herdr_state.json"
        st.write_text(json.dumps({"mode": "ok", "calls": [], "agents": []}))
        hst.write_text(json.dumps({"calls": [], "worktrees": [], "linked": True}))
        brief_file = self.root / "alpha_brief.md"
        brief_file.write_text(b_alpha)
        launch_env = dict(self.env,
                          BOARD_CLAUDE=f"{sys.executable} {self.root / 'fake_launch.py'} {st}",
                          BOARD_HERDR=f"{sys.executable} {self.root / 'fake_herdr.py'} {hst}",
                          BOARD_POLL="0.01")
        dry = self.run_board("launch", "alpha-orc-3", "-w", "--brief", str(brief_file), "--dry-run", env=launch_env)
        self.assertIn(f"(cd {alpha} &&", dry.stdout)
        self.run_board("launch", "alpha-orc-3", "-w", "--brief", str(brief_file), "--wait", "1", env=launch_env)
        started = [c for c in json.loads(st.read_text())["calls"] if c["args"][0] != "agents"]
        self.assertEqual(len(started), 1)
        self.assertEqual(started[0]["cwd"], str(alpha))

        # Linked worktrees in both repos: inbox reads both, retire and done resolve alpha's worktree.
        wt_main = self.checkout / ".claude" / "worktrees" / "orc-7"
        wt_alpha = alpha / ".claude" / "worktrees" / "alpha-orc-3"
        git(self.checkout, "worktree", "add", "-q", "-b", "worktree-orc-7", str(wt_main))
        git(alpha, "worktree", "add", "-q", "-b", "worktree-alpha-orc-3", str(wt_alpha))
        (wt_main / "INBOX_orc-7.md").write_text("## 2026-12-10 10:00\n\nUPDATE mainrepo note.\n")
        (wt_alpha / "INBOX_alpha-orc-3.md").write_text("## 2026-12-10 10:05\n\nDONE alpha finished.\n")
        (wt_alpha / "scratch.txt").write_text("leftover\n")

        inboxes = self.board_("inbox", "--since", "2026-12-10 00:00").stdout
        self.assertIn("orc-7", inboxes)
        self.assertIn("alpha-orc-3", inboxes)
        self.assertIn("DONE alpha finished.", inboxes)

        (self.root / "fake_rm.py").write_text(FAKE_RM)
        self.listed.write_text(json.dumps([
            {"id": SID_T[:8], "sessionId": SID_T, "name": "alpha-orc-3", "cwd": str(alpha), "state": "done"}
        ]))
        rm_env = dict(self.env, BOARD_CLAUDE=f"{sys.executable} {self.root / 'fake_rm.py'} {self.listed}")

        # `done` refuses while alpha's worktree exists.
        refused_done = self.run_board("done", "alpha-orc-3", "alpha#3", "shipped", ok=False, env=rm_env)
        self.assertIn(f"its worktree {wt_alpha} still exists", refused_done.stderr)

        dest = self.root / "retired_alpha"
        dry_ret = self.run_board("retire", "alpha-orc-3", "--to", str(dest), "--dry-run", env=rm_env)
        self.assertIn(f"git worktree remove {wt_alpha}", dry_ret.stdout)
        self.run_board("retire", "alpha-orc-3", "--to", str(dest), "--outcome", "shipped", env=rm_env)
        self.assertTrue((dest / "scratch.txt").is_file())
        self.assertFalse(wt_alpha.exists())
        self.assertIn("alpha-orc-3", (self.state / "DONE.md").read_text())
        alpha_excl = (alpha / ".git" / "info" / "exclude").read_text()
        for pat in (".claude/worktrees/", "/INBOX_*.md", "/DECISIONS_*.md", "/HANDOFF*.md"):
            self.assertIn(pat, alpha_excl)

        # Removing alpha from LOCAL.md while a row still names repo=alpha fails closed on done/retire/resume/wake,
        # and in `resume` does not hide wake lines for valid rows after the unmapped rows.
        self.board_("row", "orc-notes", "state=done")  # clear fixture row before reorder check
        self.run_board("done", "orc-notes", "none", "done", env=rm_env)
        self.run_board("done", "orc-7", "#7", "done", "--force", env=rm_env)
        self.board_("row", "alpha-orc-4", "repo=alpha", f"id={SID_T}",
                    "worktree=`.claude/worktrees/alpha-orc-4`", "state=stopped")
        wt_herdr = alpha / ".claude" / "worktrees" / "alpha-orc-5-agy"
        git(alpha, "worktree", "add", "-q", "-b", "worktree-alpha-orc-5-agy", str(wt_herdr))
        self.board_("row", "alpha-orc-5-agy", "repo=alpha", "model=agy gemini-4-neon high",
                    f"id={SID_T}", "worktree=`.claude/worktrees/alpha-orc-5-agy`", "state=stopped")
        self.board_("row", "orc-8", f"id={SID_T}",
                    "worktree=`.claude/worktrees/orc-8`", "state=stopped")
        agystate = self.root / "agystate"
        agystate.mkdir(exist_ok=True)
        (agystate / "alpha-orc-5-agy.json").write_text(json.dumps({
            "name": "alpha-orc-5-agy", "row": "alpha-orc-5-agy", "vendor": "agy",
            "worktree": str(wt_herdr), "pane": "w9:p1", "model": "gemini-4-neon", "effort": "high",
            "add_dirs": [str(alpha / ".git")], "args": ["--mode", "auto", "--model", "gemini-4-neon"],
            "conversation": SID_T, "started": True, "started_at": 1000.0,
        }))
        import socket
        local_p = self.state / "LOCAL.md"
        local_txt = local_p.read_text().replace("- Node: nodeA", f"- Node: {socket.gethostname().split('.')[0]}")
        local_p.write_text(
            "\n".join(l for l in local_txt.splitlines() if "| alpha |" not in l)
            + "\n- agy workers: on\n"
        )
        git(self.state, "commit", "-qam", "drop alpha")
        herdr_env = dict(rm_env, HERDR_ENV="1", BOARD_AGY_STATE=str(agystate),
                         BOARD_HERDR=f"{sys.executable} {self.root / 'fake_herdr.py'} {hst}")
        hst.write_text(json.dumps({"calls": [], "worktrees": [], "linked": True}))
        for verb_args in (("done", "alpha-orc-4", "alpha#4", "shipped"),
                          ("retire", "alpha-orc-4", "--to", str(self.root / "ret4"), "--dry-run"),
                          ("wake", "alpha-orc-4", "--dry-run"),
                          ("wake", "alpha-orc-5-agy", "--dry-run"),
                          ("wake", "alpha-orc-5-agy")):
            ref = self.run_board(*verb_args, ok=False, env=herdr_env)
            self.assertIn("No repo named 'alpha'", ref.stderr, verb_args)
        self.assertEqual(json.loads(hst.read_text())["calls"], [])
        self.assertFalse((wt_herdr / ".agy-kit").exists())

        res = self.run_board("resume", ok=False, env=herdr_env)
        self.assertIn("No repo named 'alpha'", res.stderr)
        self.assertIn("alpha-orc-4: not woken:", res.stdout)
        self.assertIn("alpha-orc-5-agy [agy]: not woken:", res.stdout)
        self.assertNotIn("board.py wake alpha-orc-5-agy", res.stdout)
        self.assertIn(f"orc-8: (cd {self.checkout}", res.stdout)

    def test_launch_in_secondary_worktree_installs_and_verifies_excludes(self):
        alpha = self.root / "project" / "alpha"
        self._init_git_repo(self.checkout)
        self._init_git_repo(alpha)
        wt_in = alpha / ".claude" / "worktrees" / "alpha-in"
        git(alpha, "worktree", "add", "-q", "-b", "worktree-alpha-in", str(wt_in))
        excl_file = alpha / ".git" / "info" / "exclude"
        if excl_file.exists():
            excl_file.unlink()
        self.board_("row", "alpha-in", "repo=alpha",
                    "worktree=`.claude/worktrees/alpha-in`", "state=running")
        (self.root / "fake_launch.py").write_text(FAKE_CLAUDE)
        st = self.root / "claude_in.json"
        st.write_text(json.dumps({"mode": "ok", "calls": [], "agents": []}))
        brief_file = self.root / "in_brief.md"
        brief_file.write_text("# Brief: alpha-in\n\nWork.\n")
        launch_env = dict(self.env,
                          BOARD_CLAUDE=f"{sys.executable} {self.root / 'fake_launch.py'} {st}",
                          BOARD_POLL="0.01")
        self.run_board("launch", "alpha-in", "--in", str(wt_in), "--brief", str(brief_file),
                       "--wait", "1", env=launch_env)
        alpha_excl = excl_file.read_text()
        for pat in (".claude/worktrees/", "/INBOX_*.md", "/DECISIONS_*.md", "/HANDOFF*.md"):
            self.assertIn(pat, alpha_excl)
        for probe in ("INBOX_alpha-in.md", "DECISIONS_alpha-in.md", "HANDOFF_alpha.md"):
            chk = subprocess.run(["git", "-C", str(wt_in), "check-ignore", "-q", probe])
            self.assertEqual(chk.returncode, 0, probe)

        # If effective exclusion fails (for example, `.gitignore` negates `INBOX_*.md`), launch fails
        # closed before starting Claude.
        tools = self.root / "project" / "alpha-tools"
        self._init_git_repo(tools)
        (tools / ".gitignore").write_text("!INBOX_*.md\n")
        git(tools, "add", ".gitignore")
        git(tools, "commit", "-qm", "negate inbox")
        wt_tools = tools / ".claude" / "worktrees" / "tools-in"
        git(tools, "worktree", "add", "-q", "-b", "worktree-tools-in", str(wt_tools))
        self.board_("row", "tools-in", "repo=alpha-tools",
                    "worktree=`.claude/worktrees/tools-in`", "state=running")
        st.write_text(json.dumps({"mode": "ok", "calls": [], "agents": []}))
        ref = self.run_board("launch", "tools-in", "--in", str(wt_tools), "--brief", str(brief_file),
                             "--wait", "1", ok=False, env=launch_env)
        self.assertIn("not ignored by git", ref.stderr)
        started = [c for c in json.loads(st.read_text())["calls"] if c["args"][0] != "agents"]
        self.assertEqual(started, [])

        # Worker-specific negation (`!INBOX_tools-in.md`) is also caught on actual worker names
        # (both `launch` and `wake`), while a non-ASCII / bracketed subfolder succeeds via `-z`.
        (wt_tools / ".gitignore").write_text("!INBOX_tools-in.md\n")
        git(wt_tools, "add", ".gitignore")
        git(wt_tools, "commit", "-qm", "negate specific worker inbox")
        ref_spec = self.run_board("launch", "tools-in", "--in", str(wt_tools), "--brief", str(brief_file),
                                  "--wait", "1", ok=False, env=launch_env)
        self.assertIn("INBOX_tools-in.md", ref_spec.stderr)
        import socket
        local_p = self.state / "LOCAL.md"
        local_p.write_text(local_p.read_text().replace("- Node: nodeA", f"- Node: {socket.gethostname().split('.')[0]}"))
        git(self.state, "commit", "-qam", "node")
        self.board_("row", "tools-in", f"id={SID_T}", "state=stopped")
        ref_wake = self.run_board("wake", "tools-in", "--wait", "1", ok=False, env=launch_env)
        self.assertIn("INBOX_tools-in.md", ref_wake.stderr)

        unicode_sub = alpha / "données_[1]"
        unicode_sub.mkdir()
        self.board_("row", "alpha-sub", "repo=alpha", "worktree=none", "state=running")
        st.write_text(json.dumps({"mode": "ok", "calls": [], "agents": []}))
        self.run_board("launch", "alpha-sub", "--in", str(unicode_sub), "--brief", str(brief_file),
                       "--wait", "1", env=launch_env)
        chk_sub = subprocess.run(["git", "-C", str(alpha), "check-ignore", "-q",
                                  "données_[1]/INBOX_alpha-sub.md"])
        self.assertEqual(chk_sub.returncode, 0)

        # `send --via-wake` to a Claude row whose repo mapping was removed fails closed before stopping it.
        local_p.write_text("\n".join(l for l in local_p.read_text().splitlines() if "| alpha |" not in l) + "\n")
        git(self.state, "commit", "-qam", "drop alpha for send")
        st.write_text(json.dumps({"mode": "ok", "calls": [], "agents": [
            {"id": SID_T[:8], "sessionId": SID_T, "name": "alpha-in", "cwd": str(wt_in), "state": "done"}
        ]}))
        ref_send = self.run_board("send", "alpha-in", "Hello.", "--via-wake", "--wait", "1", ok=False, env=launch_env)
        self.assertIn("No repo named 'alpha'", ref_send.stderr)
        stop_calls = [c for c in json.loads(st.read_text())["calls"] if c["args"][:1] == ["stop"]]
        self.assertEqual(stop_calls, [])

    def test_claude_wake_and_send_via_wake_check_worktree_exclusions_before_acting(self):
        import os
        import socket
        self._init_git_repo(self.checkout)
        local_p = self.state / "LOCAL.md"
        local_p.write_text(local_p.read_text().replace("- Node: nodeA", f"- Node: {socket.gethostname().split('.')[0]}"))
        git(self.state, "commit", "-qam", "node")

        wt12 = self.checkout / ".claude" / "worktrees" / "orc-12"
        git(self.checkout, "worktree", "add", "-q", "-b", "worktree-orc-12", str(wt12))
        self.board_("row", "orc-12", f"id={SID_T}",
                    "worktree=`.claude/worktrees/orc-12`", "state=stopped")

        # Put the session transcript under the main checkout's project folder (not wt12's) so
        # session_cwd() selects self.checkout while the row's worktree is wt12.
        claude_cfg = self.root / "claude_cfg12"
        proj_slug = "-" + re.sub(r"[^A-Za-z0-9]", "-", str(self.checkout)).lstrip("-")
        proj_dir = claude_cfg / "projects" / proj_slug
        proj_dir.mkdir(parents=True)
        (proj_dir / f"{SID_T}.jsonl").write_text(
            json.dumps({"type": "system", "subtype": "turn_duration", "uuid": "u1", "durationMs": 10}) + "\n"
        )

        # Unignore INBOX_orc-12.md in the linked worktree wt12 only (checkout stays clean).
        (wt12 / ".gitignore").write_text("!INBOX_orc-12.md\n")
        git(wt12, "add", ".gitignore")
        git(wt12, "commit", "-qm", "unignore inbox in linked worktree")

        (self.root / "fake_claude12.py").write_text(FAKE_CLAUDE)
        st = self.root / "claude12.json"
        st.write_text(json.dumps({"mode": "ok", "calls": [], "agents": []}))
        env12 = dict(self.env,
                     CLAUDE_CONFIG_DIR=str(claude_cfg),
                     BOARD_PROJECTS=str(claude_cfg / "projects"),
                     BOARD_CLAUDE=f"{sys.executable} {self.root / 'fake_claude12.py'} {st}",
                     BOARD_POLL="0.01",
                     BOARD_STOP_SETTLE="0",
                     BOARD_SWITCH_WAIT="0.1")

        # 1. Claude `wake` refuses because wt12 unignores INBOX_orc-12.md even though session_cwd() is checkout.
        ref_wake = self.run_board("wake", "orc-12", "--wait", "1", ok=False, env=env12)
        self.assertIn("INBOX_orc-12.md", ref_wake.stderr)
        self.assertIn("not ignored by git", ref_wake.stderr)
        resume_calls = [c for c in json.loads(st.read_text())["calls"] if "--resume" in c["args"]]
        self.assertEqual(resume_calls, [])

        # 2. `send --via-wake` (and agy-orchestrator fallback `send`) checks wake exclusions BEFORE stopping.
        st.write_text(json.dumps({"mode": "ok", "calls": [], "agents": [
            {"id": SID_T[:8], "sessionId": SID_T, "name": "orc-12", "cwd": str(self.checkout), "state": "done"}
        ]}))
        ref_via = self.run_board("send", "orc-12", "Hello.", "--via-wake", "--wait", "1", ok=False, env=env12)
        self.assertIn("INBOX_orc-12.md", ref_via.stderr)
        self.assertIn("not ignored by git", ref_via.stderr)
        stop_calls = [c for c in json.loads(st.read_text())["calls"] if c["args"][:1] == ["stop"]]
        self.assertEqual(stop_calls, [])

        agy_env = dict(env12, ANTIGRAVITY_AGENT="1")
        agy_env.pop("CLAUDE_CODE_SESSION_ID", None)
        agy_env.pop("CLAUDE_CODE_MESSAGING_SOCKET", None)
        ref_agy_send = self.run_board("send", "orc-12", "Hello.", "--wait", "1", ok=False, env=agy_env)
        self.assertIn("not ignored by git", ref_agy_send.stderr)
        stop_calls_agy = [c for c in json.loads(st.read_text())["calls"] if c["args"][:1] == ["stop"]]
        self.assertEqual(stop_calls_agy, [])

        # 3. Claude `launch` with `-w` into an existing worktree (or without `--in` when the row's
        # Worktree cell names wt12) also checks wt12's exclusions before starting Claude.
        brief_file = self.root / "b12.md"
        brief_file.write_text("# Brief: orc-12\n")
        st.write_text(json.dumps({"mode": "ok", "calls": [], "agents": []}))
        ref_launch_w = self.run_board("launch", "orc-12", "-w", "--brief", str(brief_file),
                                      "--wait", "1", ok=False, env=env12)
        self.assertIn("INBOX_orc-12.md", ref_launch_w.stderr)
        started_w = [c for c in json.loads(st.read_text())["calls"] if c["args"][0] != "agents"]
        self.assertEqual(started_w, [])

        # 4. `brief --out` into an unignored file inside a git worktree (or a broken git repo)
        # refuses before writing.
        draft = self.root / "d12.md"
        draft.write_text("# Brief: {name}\n")
        bad_brief_out = wt12 / "BRIEF_orc-12.md"
        ref_brief = self.run_board("brief", "orc-12", "--from", str(draft), "--out", str(bad_brief_out),
                                   ok=False, env=env12)
        self.assertIn("not ignored by git", ref_brief.stderr)
        self.assertFalse(bad_brief_out.exists())
        broken_repo = self.root / "broken_git"
        broken_repo.mkdir()
        (broken_repo / ".git").write_text("gitdir: /nonexistent/gitdir\n")
        broken_out = broken_repo / "BRIEF_orc-12.md"
        ref_broken = self.run_board("brief", "orc-12", "--from", str(draft), "--out", str(broken_out),
                                    ok=False, env=env12)
        self.assertIn("could not verify git exclusions", ref_broken.stderr)
        self.assertFalse(broken_out.exists())

        # 5. `send --via-wake` refuses before stopping when the selected resume folder is missing.
        gone_wt = self.checkout / ".claude" / "worktrees" / "orc-gone"
        self.board_("row", "orc-gone", f"id={SID_T}",
                    "worktree=`.claude/worktrees/orc-gone`", "state=running")
        empty_projs = self.root / "empty_projs"
        empty_projs.mkdir()
        st.write_text(json.dumps({"mode": "ok", "calls": [], "agents": [
            {"id": SID_T[:8], "sessionId": SID_T, "name": "orc-gone", "cwd": str(gone_wt), "state": "done"}
        ]}))
        (empty_projs / "p").mkdir()
        (empty_projs / "p" / f"{SID_T}.jsonl").write_text(
            json.dumps({"type": "system", "subtype": "turn_duration", "uuid": "ug", "durationMs": 10}) + "\n"
        )
        gone_env = dict(env12, BOARD_PROJECTS=str(empty_projs))
        ref_gone = self.run_board("send", "orc-gone", "Hello.", "--via-wake", "--wait", "1",
                                  ok=False, env=gone_env)
        self.assertIn("does not exist", ref_gone.stderr)
        self.assertEqual([c for c in json.loads(st.read_text())["calls"] if c["args"][:1] == ["stop"]], [])

        # 6. Non-ASCII git worktree under strict ASCII locale (PYTHONUTF8=0, PYTHONCOERCECLOCALE=0)
        # passes ensure_worker_excludes cleanly.
        c_env = dict(env12, LC_ALL="C", LANG="C", PYTHONUTF8="0", PYTHONCOERCECLOCALE="0")
        c_env.pop("PYTHONIOENCODING", None)
        wt_accent = self.root / "wt-\u00e9"
        self._init_git_repo(wt_accent)
        code = ("import os, sys; sys.path.insert(0, sys.argv[1]); import board; "
                "board.ensure_worker_excludes(os.fsdecode(os.fsencode(sys.argv[2])), worker_names=('orc-12',))")
        kit_dir = str(pathlib.Path(__file__).resolve().parent.parent)
        r_c = subprocess.run([sys.executable, "-c", code, kit_dir, os.fsencode(str(wt_accent))],
                             env=c_env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(r_c.returncode, 0, r_c.stderr)


    def test_brief_launch_inbox_retire_and_done_across_two_repos(self):
        alpha = self.root / "project" / "alpha"
        self._init_git_repo(self.checkout)
        self._init_git_repo(alpha)
        for d in ("active", "archive"):
            (self.handoffs / d).mkdir(parents=True, exist_ok=True)
        (self.handoffs / "INDEX.md").write_text(INDEX)

        self.board_("row", "orc-7", "worktree=`.claude/worktrees/orc-7`", "state=running")
        self.board_("row", "alpha-orc-3", "repo=alpha",
                    "worktree=`.claude/worktrees/alpha-orc-3`; `worktree-alpha-orc-3`",
                    "issues=alpha#3", "state=running")

        draft = self.root / "draft.md"
        draft.write_text("# Brief: {name}\nRepo: {repo} ({repo_github}) at {repo_checkout}\nInbox: {inbox}\n")
        b_main = self.board_("brief", "orc-7", "--from", str(draft)).stdout
        b_alpha = self.board_("brief", "alpha-orc-3", "--from", str(draft)).stdout
        self.assertIn(f"at {self.checkout}\nInbox: {self.checkout}/.claude/worktrees/orc-7/INBOX_orc-7.md",
                      b_main)
        self.assertIn(f"Repo: alpha (acme/alpha) at {alpha}\n"
                      f"Inbox: {alpha}/.claude/worktrees/alpha-orc-3/INBOX_alpha-orc-3.md", b_alpha)

        # Launch -w dispatches into alpha's checkout, not scope's.
        (self.root / "fake_launch.py").write_text(FAKE_CLAUDE)
        (self.root / "fake_herdr.py").write_text(FAKE_HERDR)
        st = self.root / "claude_state.json"
        hst = self.root / "herdr_state.json"
        st.write_text(json.dumps({"mode": "ok", "calls": [], "agents": []}))
        hst.write_text(json.dumps({"calls": [], "worktrees": [], "linked": True}))
        brief_file = self.root / "alpha_brief.md"
        brief_file.write_text(b_alpha)
        launch_env = dict(self.env,
                          BOARD_CLAUDE=f"{sys.executable} {self.root / 'fake_launch.py'} {st}",
                          BOARD_HERDR=f"{sys.executable} {self.root / 'fake_herdr.py'} {hst}",
                          BOARD_POLL="0.01")
        dry = self.run_board("launch", "alpha-orc-3", "-w", "--brief", str(brief_file), "--dry-run", env=launch_env)
        self.assertIn(f"(cd {alpha} &&", dry.stdout)
        self.run_board("launch", "alpha-orc-3", "-w", "--brief", str(brief_file), "--wait", "1", env=launch_env)
        started = [c for c in json.loads(st.read_text())["calls"] if c["args"][0] != "agents"]
        self.assertEqual(len(started), 1)
        self.assertEqual(started[0]["cwd"], str(alpha))

        # Linked worktrees in both repos: inbox reads both, retire and done resolve alpha's worktree.
        wt_main = self.checkout / ".claude" / "worktrees" / "orc-7"
        wt_alpha = alpha / ".claude" / "worktrees" / "alpha-orc-3"
        git(self.checkout, "worktree", "add", "-q", "-b", "worktree-orc-7", str(wt_main))
        git(alpha, "worktree", "add", "-q", "-b", "worktree-alpha-orc-3", str(wt_alpha))
        (wt_main / "INBOX_orc-7.md").write_text("## 2026-12-10 10:00\n\nUPDATE scope note.\n")
        (wt_alpha / "INBOX_alpha-orc-3.md").write_text("## 2026-12-10 10:05\n\nDONE alpha finished.\n")
        (wt_alpha / "scratch.txt").write_text("leftover\n")

        # kit_messages_dir and peer() resolve each row's worktree under its own repo checkout.
        kit_dir = pathlib.Path(__file__).resolve().parent.parent
        if str(kit_dir) not in sys.path:
            sys.path.insert(0, str(kit_dir))
        import board as kit_board
        self.board_("row", "alpha-agy", "repo=alpha", "model=agy gemini-4-neon high",
                    "worktree=`.claude/worktrees/alpha-agy`; `worktree-alpha-agy`", "state=running")
        wt_alpha_agy = alpha / ".claude" / "worktrees" / "alpha-agy"
        git(alpha, "worktree", "add", "-q", "-b", "worktree-alpha-agy", str(wt_alpha_agy))
        local_p = self.state / "LOCAL.md"
        local_p.write_text(local_p.read_text() + "\n- agy workers: on\n")
        git(self.state, "commit", "-qam", "agy on")
        b_lines = self.board().split("\n")
        alpha_row = kit_board.row_for(b_lines, "alpha-orc-3")
        self.assertEqual(kit_board.kit_messages_dir(self.state / "BOARD.md", alpha_row),
                         wt_alpha / ".kit-messages")
        pinfo = kit_board.peer(str(self.state / "BOARD.md"), "alpha-agy", "orc-7", str(wt_alpha_agy))
        self.assertEqual(pinfo["worktree"], os.path.realpath(str(wt_main)))
        self.assertEqual(pinfo["inbox"], f"{os.path.realpath(str(wt_alpha_agy))}/INBOX_alpha-agy.md")
        pinfo_rev = kit_board.peer(str(self.state / "BOARD.md"), "orc-7", "alpha-agy", str(wt_main))
        self.assertEqual(pinfo_rev["worktree"], os.path.realpath(str(wt_alpha_agy)))
        self.assertEqual(pinfo_rev["inbox"], f"{wt_main}/INBOX_orc-7.md")
        # launch --agent agy -w --dry-run targets alpha's checkout, not scope's.
        agy_herdr = self.root / "agy_herdr.py"
        agy_herdr.write_text(
            'import json, sys\n'
            'a = sys.argv[1:]\n'
            'if a[:2] == ["agent", "get"]:\n'
            '    print(json.dumps({"error": {"code": "agent_not_found"}})); sys.exit(1)\n'
            'print(json.dumps({"result": {"worktrees": [], "agents": []}}))\n'
        )
        agy_dry = self.run_board("launch", "alpha-agy", "--agent", "agy", "-w",
                                 "--brief", str(brief_file), "--dry-run",
                                 env=dict(launch_env, HERDR_ENV="1",
                                          BOARD_HERDR=f"{sys.executable} {agy_herdr}")).stdout
        self.assertIn(f"worktree {alpha}/.claude/worktrees/alpha-agy", agy_dry)

        inboxes = self.board_("inbox", "--since", "2026-12-10 00:00").stdout
        self.assertIn("orc-7", inboxes)
        self.assertIn("alpha-orc-3", inboxes)
        self.assertIn("DONE alpha finished.", inboxes)

        (self.root / "fake_rm.py").write_text(FAKE_RM)
        listed = self.root / "listed.json"
        listed.write_text(json.dumps([
            {"id": SID_T[:8], "sessionId": SID_T, "name": "alpha-orc-3", "cwd": str(alpha), "state": "done"}
        ]))
        rm_env = dict(self.env, BOARD_CLAUDE=f"{sys.executable} {self.root / 'fake_rm.py'} {listed}")

        refused_done = self.run_board("done", "alpha-orc-3", "alpha#3", "shipped", ok=False, env=rm_env)
        self.assertIn(f"its worktree {wt_alpha} still exists", refused_done.stderr)

        dest = self.root / "retired_alpha"
        dry_ret = self.run_board("retire", "alpha-orc-3", "--to", str(dest), "--dry-run", env=rm_env)
        self.assertIn(f"git worktree remove {wt_alpha}", dry_ret.stdout)
        self.run_board("retire", "alpha-orc-3", "--to", str(dest), "--outcome", "shipped", env=rm_env)
        self.assertTrue((dest / "scratch.txt").is_file())
        self.assertFalse(wt_alpha.exists())
        self.assertIn("alpha-orc-3", (self.state / "DONE.md").read_text())

    def test_missing_repo_mapping_refuses_strictly_without_falling_back_or_stopping(self):
        alpha = self.root / "project" / "alpha"
        self._init_git_repo(self.checkout)
        self._init_git_repo(alpha)
        wt_claude = alpha / ".claude" / "worktrees" / "alpha-orc-4"
        wt_herdr = alpha / ".claude" / "worktrees" / "alpha-orc-5-agy"
        git(alpha, "worktree", "add", "-q", "-b", "worktree-alpha-orc-4", str(wt_claude))
        git(alpha, "worktree", "add", "-q", "-b", "worktree-alpha-orc-5-agy", str(wt_herdr))

        self.board_("row", "orc-8", "worktree=`.claude/worktrees/orc-8`",
                    f"id={SID_T}", "state=running")
        self.board_("row", "alpha-orc-4", "repo=alpha",
                    "worktree=`.claude/worktrees/alpha-orc-4`; `worktree-alpha-orc-4`",
                    f"id={SID_T}", "state=running")
        self.board_("row", "alpha-orc-5-agy", "repo=alpha", "model=agy gemini-4-neon high",
                    "worktree=`.claude/worktrees/alpha-orc-5-agy`; `worktree-alpha-orc-5-agy`",
                    f"id={SID_T}", "state=running")

        agystate = self.root / "agy_state"
        agystate.mkdir(exist_ok=True)
        (agystate / "alpha-orc-5-agy.json").write_text(json.dumps({
            "name": "alpha-orc-5-agy", "row": "alpha-orc-5-agy", "vendor": "agy",
            "worktree": str(wt_herdr), "args": ["--mode", "auto", "--model", "gemini-4-neon"],
            "conversation": SID_T, "started": True, "started_at": 1000.0,
        }))

        # Drop alpha from LOCAL.md's Repos table; turn agy workers on; set Node to this host.
        local_p = self.state / "LOCAL.md"
        local_txt = local_p.read_text().replace("- Node: nodeA", f"- Node: {socket.gethostname().split('.')[0]}")
        local_p.write_text(
            "\n".join(l for l in local_txt.splitlines() if "| alpha |" not in l)
            + "\n- agy workers: on\n"
        )
        git(self.state, "commit", "-qam", "drop alpha")

        (self.root / "fake_herdr.py").write_text(FAKE_HERDR)
        hst = self.root / "herdr_state.json"
        hst.write_text(json.dumps({"calls": [], "worktrees": [], "linked": True}))
        (self.root / "fake_claude.py").write_text(FAKE_CLAUDE)
        cst = self.root / "claude_state.json"
        cst.write_text(json.dumps({
            "mode": "ok", "calls": [],
            "agents": [{"id": SID_T[:8], "sessionId": SID_T, "name": "alpha-orc-4", "cwd": str(alpha), "state": "done"}],
        }))
        env = dict(self.env, HERDR_ENV="1", BOARD_AGY_STATE=str(agystate),
                   BOARD_CLAUDE=f"{sys.executable} {self.root / 'fake_claude.py'} {cst}",
                   BOARD_HERDR=f"{sys.executable} {self.root / 'fake_herdr.py'} {hst}",
                   BOARD_POLL="0.01")

        for verb_args in (("done", "alpha-orc-4", "none", "shipped"),
                          ("retire", "alpha-orc-4", "--to", str(self.root / "ret4"), "--dry-run"),
                          ("wake", "alpha-orc-4", "--dry-run"),
                          ("wake", "alpha-orc-5-agy", "--dry-run"),
                          ("wake", "alpha-orc-5-agy"),
                          ("send", "alpha-orc-4", "ping", "--via-wake")):
            ref = self.run_board(*verb_args, ok=False, env=env)
            self.assertIn("No repo named 'alpha'", ref.stderr, verb_args)
        # Under an agy orchestrator, `stop` on a Claude row also refuses strictly without stopping.
        agy_orch_env = dict(env, ANTIGRAVITY_AGENT="1", CLAUDE_CODE_MESSAGING_SOCKET="",
                            CLAUDE_CODE_SESSION_ID="")
        ref_stop = self.run_board("stop", "alpha-orc-4", ok=False, env=agy_orch_env)
        self.assertIn("No repo named 'alpha'", ref_stop.stderr)
        # Neither Herdr nor `claude stop` was called on the refused verbs.
        self.assertEqual(json.loads(hst.read_text())["calls"], [])
        self.assertEqual([c for c in json.loads(cst.read_text())["calls"] if c["args"][0] == "stop"], [])
        self.assertFalse((wt_herdr / ".agy-kit").exists())

        # With sessions stopped, `resume` reports bad repos without falling back while keeping good rows.
        cst.write_text(json.dumps({"mode": "ok", "calls": [], "agents": []}))
        res = self.run_board("resume", ok=False, env=env)
        self.assertIn("No repo named 'alpha'", res.stderr)
        self.assertIn("alpha-orc-4: not woken:", res.stdout)
        self.assertIn("alpha-orc-5-agy [agy]: not woken:", res.stdout)
        self.assertNotIn("board.py wake alpha-orc-5-agy", res.stdout)
        self.assertIn(f"orc-8: (cd {self.checkout}", res.stdout)

        # `done --force` still allows closing a row whose repo was removed from LOCAL.md.
        self.run_board("done", "alpha-orc-4", "none", "dropped repo", "--force", env=env)
        self.assertIn("alpha-orc-4", (self.state / "DONE.md").read_text())

    def test_agy_wake_refuses_recorded_worktree_from_wrong_repo(self):
        alpha = self.root / "project" / "alpha"
        self._init_git_repo(self.checkout)
        self._init_git_repo(alpha)
        wt_scope = self.checkout / ".claude" / "worktrees" / "alpha-stale-agy"
        git(self.checkout, "worktree", "add", "-q", "-b", "worktree-alpha-stale-agy", str(wt_scope))
        self.board_("row", "alpha-stale-agy", "repo=alpha", "model=agy gemini-4-neon high",
                    "worktree=`.claude/worktrees/alpha-stale-agy`", f"id={SID_T}", "state=stopped")
        local_p = self.state / "LOCAL.md"
        local_p.write_text(local_p.read_text() + "\n- agy workers: on\n")
        git(self.state, "commit", "-qam", "agy on")
        agystate = self.root / "agy_state_wrong_wt"
        agystate.mkdir()
        (agystate / "alpha-stale-agy.json").write_text(json.dumps({
            "name": "alpha-stale-agy", "row": "alpha-stale-agy", "vendor": "agy",
            "worktree": str(wt_scope),
            "args": ["--mode", "auto", "--model", "gemini-4-neon", "--settings", json.dumps({})],
            "conversation": SID_T, "started": True, "started_at": 1000.0,
        }))
        agy_herdr = self.root / "agy_herdr_wrong.py"
        agy_herdr.write_text(
            'import json, sys\n'
            'if sys.argv[1:3] == ["agent", "get"]:\n'
            '    print(json.dumps({"error": {"code": "agent_not_found"}})); sys.exit(1)\n'
            'print(json.dumps({"result": {"worktrees": [], "agents": []}}))\n'
        )
        env = dict(self.env, HERDR_ENV="1", BOARD_AGY_STATE=str(agystate),
                   BOARD_HERDR=f"{sys.executable} {agy_herdr}")
        for extra in (("--dry-run",), ()):
            r = self.run_board("wake", "alpha-stale-agy", *extra, ok=False, env=env)
            self.assertIn("is not a linked worktree of", r.stderr)
        self.assertFalse((wt_scope / ".agy-kit").exists())
        # Also refuses a descendant directory (e.g. a nested checkout) inside a linked worktree of alpha.
        wt_alpha = alpha / ".claude" / "worktrees" / "alpha-stale-agy"
        git(alpha, "worktree", "add", "-q", "-b", "worktree-alpha-stale-agy", str(wt_alpha))
        nested = wt_alpha / "nested_repo"
        nested.mkdir()
        (agystate / "alpha-stale-agy.json").write_text(json.dumps({
            "name": "alpha-stale-agy", "row": "alpha-stale-agy", "vendor": "agy",
            "worktree": str(nested),
            "args": ["--mode", "auto", "--model", "gemini-4-neon", "--settings", json.dumps({})],
            "conversation": SID_T, "started": True, "started_at": 1000.0,
        }))
        r_nest = self.run_board("wake", "alpha-stale-agy", "--dry-run", ok=False, env=env)
        self.assertIn("is not a linked worktree of", r_nest.stderr)
        self.assertFalse((nested / ".agy-kit").exists())

    def test_unresolved_relative_worktree_refuses_while_no_worktree_row_succeeds(self):
        # Blank Repo cell and no default checkout: relative worktree must refuse in done and retire,
        # while a genuine no-worktree row still succeeds.
        local_p = self.state / "LOCAL.md"
        local_p.write_text("# Local\n\n- Owner: Tester\n")
        git(self.state, "commit", "-qam", "no checkout")
        self.board_("row", "rel-wt-row", "worktree=`.claude/worktrees/rel-wt-row`", "state=stopped")
        self.board_("row", "no-wt-row", "worktree=—", "state=stopped")
        for cmd in (("done", "rel-wt-row", "none", "finished"),
                    ("retire", "rel-wt-row", "--to", str(self.root / "ret_rel"), "--dry-run")):
            r = self.run_board(*cmd, ok=False, env=self.env)
            self.assertIn("LOCAL.md names no checkout", r.stderr, cmd)
        self.run_board("done", "no-wt-row", "none", "finished", env=self.env)
        self.assertIn("no-wt-row", (self.state / "DONE.md").read_text())

    def test_c_locale_non_ascii_secondary_checkout_in_done_and_retire(self):
        cafe = self.root / "project" / "caf\u00e9"
        cafe.mkdir(parents=True)
        self._init_git_repo(cafe)
        wt_c = cafe / ".claude" / "worktrees" / "cafe-orc-1"
        git(cafe, "worktree", "add", "-q", "-b", "worktree-cafe-orc-1", str(wt_c))
        reports = cafe / "reports.yaml"
        reports.write_text(f"- file: .claude/worktrees/cafe-orc-1/rep.html\n  issue: 1\n", encoding="utf-8")
        local_p = self.state / "LOCAL.md"
        local_p.write_text(
            local_p.read_text(encoding="utf-8")
            + f"| cafe | `{cafe}` | acme/cafe | |\n"
            + f"\n- Report list: `{reports}`\n",
            encoding="utf-8",
        )
        git(self.state, "commit", "-qam", "add non-ascii repo")
        self.board_("row", "cafe-orc-1", "repo=cafe", "worktree=`.claude/worktrees/cafe-orc-1`", "state=stopped")
        c_env = dict(self.env, LC_ALL="C", LANG="C", PYTHONUTF8="0", PYTHONCOERCECLOCALE="0")
        r_done = self.run_board("done", "cafe-orc-1", "none", "finished", ok=False, env=c_env)
        self.assertIn("still exists", r_done.stderr)
        self.assertNotIn("UnicodeEncodeError", r_done.stderr)
        (self.root / "fake_rm_c.py").write_text(FAKE_RM)
        listed = self.root / "listed_c.json"
        listed.write_text("[]")
        dest = self.root / "ret_cafe"
        # Report list naming a file inside the non-ASCII worktree refuses cleanly under C locale.
        r_rep = self.run_board("retire", "cafe-orc-1", "--to", str(dest), "--outcome", "done", ok=False,
                               env=dict(c_env, BOARD_CLAUDE=f"{sys.executable} {self.root / 'fake_rm_c.py'} {listed}"))
        self.assertIn("names 1 file(s) inside", r_rep.stderr)
        self.assertNotIn("UnicodeEncodeError", r_rep.stderr)
        reports.write_text("", encoding="utf-8")
        # --close-workspace exercises herdr_workspace_entry post-close check on the non-ASCII path.
        hst = self.root / "herdr_cafe.json"
        hst.write_text(json.dumps({"open": True}))
        fake_hc = self.root / "fake_herdr_cafe.py"
        fake_hc.write_text(
            "import json, pathlib, sys\n"
            f"p = pathlib.Path({str(hst)!r})\n"
            "st = json.loads(p.read_text())\n"
            "a = sys.argv[1:]\n"
            "if a[:2] == ['worktree', 'list']:\n"
            f"    ws = 'ws-cafe' if st['open'] else None\n"
            f"    print(json.dumps({{'result': {{'worktrees': [{{'path': {str(wt_c)!r}, 'is_linked_worktree': True, 'open_workspace_id': ws}}]}}}}))\n"
            "elif a[:2] == ['pane', 'list']:\n"
            "    print(json.dumps({'result': {'panes': [{'pane_id': 'p1'}]}}))\n"
            "elif a[:2] == ['pane', 'process-info']:\n"
            "    print(json.dumps({'result': {'process_info': {'pane_id': 'p1', 'shell_pid': 100, 'foreground_processes': [{'pid': 100, 'name': 'bash'}]}} }))\n"
            "elif a[:2] == ['workspace', 'close']:\n"
            "    st['open'] = False; p.write_text(json.dumps(st))\n"
            "    print(json.dumps({'result': {}}))\n"
            "else:\n"
            "    print(json.dumps({'result': {}}))\n"
        )
        self.run_board("retire", "cafe-orc-1", "--to", str(dest), "--close-workspace", "--outcome", "done",
                       env=dict(c_env, HERDR_ENV="1",
                                BOARD_HERDR=f"{sys.executable} {fake_hc}",
                                BOARD_CLAUDE=f"{sys.executable} {self.root / 'fake_rm_c.py'} {listed}"))
        self.assertFalse(wt_c.exists())


class TestRuntimeStateIsolation(ReposCase):
    def test_every_test_module_imports_runtime_state_and_isolates_state_dir(self):
        import os
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
        import herdr_workers
        tests_dir = pathlib.Path(__file__).resolve().parent
        test_files = sorted(tests_dir.glob("test_*.py"))
        self.assertTrue(test_files)
        for tf in test_files:
            self.assertIn("import runtime_state", tf.read_text(encoding="utf-8"), tf.name)

        self.assertTrue(runtime_state.FORBIDDEN_STATE_DIRS)
        cur_state = os.path.realpath(str(herdr_workers.state_dir()))
        env_state = os.path.realpath(self.env["BOARD_AGY_STATE"])
        cur_home = os.path.realpath(str(pathlib.Path.home()))
        for forbid in runtime_state.FORBIDDEN_STATE_DIRS:
            self.assertNotEqual(cur_state, forbid)
            self.assertFalse(cur_state.startswith(forbid + os.sep))
            self.assertNotEqual(env_state, forbid)
            self.assertFalse(env_state.startswith(forbid + os.sep))
            # HOME itself is isolated per test so ~/.claude and ~/.claude.json are never the user's real ones.
            self.assertFalse(forbid.startswith(cur_home + os.sep))

        # Positional `cwd` (`pos[8]`) and positional `env` (`pos[9]`) in subprocess.Popen both work cleanly.
        pos_env = {"PATH": os.environ.get("PATH", ""), "HOME": str(self.root)}
        p = subprocess.Popen(
            [sys.executable, "-c",
             "import os, sys; sys.stdout.write(os.getcwd() + '\\n' + os.environ.get('BOARD_FORBID_STATE_DIRS', ''))"],
            0, None, subprocess.DEVNULL, subprocess.PIPE, subprocess.PIPE,
            None, True, False, str(self.root), pos_env,
        )
        out_b, err_b = p.communicate(timeout=10)
        self.assertEqual(p.returncode, 0, err_b)
        lines = out_b.decode("utf-8", "replace").splitlines()
        self.assertEqual(os.path.realpath(lines[0]), os.path.realpath(str(self.root)))
        self.assertIn(runtime_state.FORBIDDEN_STATE_DIRS[0], lines[1])

    def test_done_in_repos_case_and_forbidden_state_guard_protect_real_state(self):
        import os
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
        import herdr_workers
        kit_dir = pathlib.Path(__file__).resolve().parent.parent

        # Simulate a real machine state directory registered in BOARD_FORBID_STATE_DIRS:
        # 1) Normal `done orc-7 --force` under ReposCase touches only isolated state, never real_like.
        real_like = self.root / "simulated_real_state"
        real_like.mkdir()
        live_rec = real_like / "orc-7.json"
        live_rec.write_text('{"name": "orc-7", "vendor": "agy"}\n', encoding="utf-8")
        self.board_("done", "orc-7", "#7", "done", "--force")
        self.assertTrue(live_rec.is_file())

        # 2) Direct in-process access to a forbidden state folder fails immediately.
        forbid_val = os.pathsep.join(list(runtime_state.FORBIDDEN_STATE_DIRS) + [str(real_like)])
        old_state = os.environ.get("BOARD_AGY_STATE")
        old_forbid = os.environ.get(runtime_state.FORBID_STATE_ENV)
        try:
            os.environ[runtime_state.FORBID_STATE_ENV] = forbid_val
            os.environ["BOARD_AGY_STATE"] = str(real_like)
            with self.assertRaisesRegex(RuntimeError, "Refusing to access real runtime state folder"):
                herdr_workers.state_dir()
            os.environ["BOARD_AGY_STATE"] = str(real_like / "nested")
            with self.assertRaisesRegex(RuntimeError, "Refusing to access real runtime state folder"):
                herdr_workers.state_dir()
        finally:
            if old_state is None:
                os.environ.pop("BOARD_AGY_STATE", None)
            else:
                os.environ["BOARD_AGY_STATE"] = old_state
            if old_forbid is None:
                os.environ.pop(runtime_state.FORBID_STATE_ENV, None)
            else:
                os.environ[runtime_state.FORBID_STATE_ENV] = old_forbid

        # 3) Subprocess `board.py` stripped of BOARD_AGY_STATE and XDG_STATE_HOME under a simulated
        # HOME registered in BOARD_FORBID_STATE_DIRS fails closed before touching simulated state.
        sim_home = self.root / "simulated_home"
        sim_state = sim_home / ".local" / "state" / "orchestrator-kit" / "agy"
        sim_state.mkdir(parents=True)
        sim_rec = sim_state / "orc-guard.json"
        sim_rec.write_text('{"name": "orc-guard", "vendor": "agy"}\n', encoding="utf-8")
        sim_forbid = os.pathsep.join(list(runtime_state.FORBIDDEN_STATE_DIRS) + [str(sim_state)])
        self.board_("row", "orc-guard", "state=done")
        stripped = {k: v for k, v in self.env.items()
                    if k not in ("BOARD_AGY_STATE", "XDG_STATE_HOME")}
        stripped["PATH"] = os.environ.get("PATH", "")
        stripped["HOME"] = str(sim_home)
        stripped[runtime_state.FORBID_STATE_ENV] = sim_forbid
        r_board = subprocess.run(
            [sys.executable, str(kit_dir / "board.py"), "done", "orc-guard", "none", "done"],
            cwd=str(self.state), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=stripped,
        )
        self.assertNotEqual(r_board.returncode, 0)
        self.assertIn("Refusing to access real runtime state folder", r_board.stderr)
        self.assertTrue(sim_rec.is_file())

        # 4) Subprocess `bin/agy-report` whose report.json names a forbidden state folder refuses before writing.
        stage_dir = self.root / "stage_guard"
        stage_dir.mkdir()
        inbox_p = self.root / "INBOX_orc-guard.md"
        report_copy = stage_dir / "report"
        report_copy.write_bytes((kit_dir / "bin" / "agy-report").read_bytes())
        (stage_dir / "report.json").write_text(json.dumps({
            "name": "orc-guard",
            "inbox": str(inbox_p),
            "address": str(self.state / "ADDRESS"),
            "kit": str(kit_dir),
            "state": str(real_like),
        }), encoding="utf-8")
        rep_env = dict(self.env)
        rep_env[runtime_state.FORBID_STATE_ENV] = forbid_val
        r_rep = subprocess.run(
            [sys.executable, str(report_copy), "DONE", "Finished."],
            cwd=str(stage_dir), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=rep_env,
        )
        self.assertNotEqual(r_rep.returncode, 0)
        self.assertIn("refusing to access real runtime state folder", r_rep.stderr)
        self.assertFalse(inbox_p.exists())
        self.assertTrue(live_rec.is_file())


class TestIdentityExclusionsAndFreshPreflight(ReposCase):
    def _init_repo(self, path):
        origin = self.root / f"{path.name}.origin.git"
        git(self.root, "init", "-q", "--bare", str(origin))
        git(self.root, "init", "-q", str(path))
        for k, v in (("user.email", "t@example.com"), ("user.name", "t")):
            git(path, "config", k, v)
        git(path, "remote", "add", "origin", str(origin))
        (path / "README.md").write_text(f"# {path.name}\n", encoding="utf-8")
        git(path, "add", ".")
        git(path, "commit", "-qm", "init")
        git(path, "push", "-q", "origin", "HEAD:main")
        git(self.root, "--git-dir", str(origin), "symbolic-ref", "HEAD", "refs/heads/main")
        git(path, "fetch", "-q", "origin")
        git(path, "remote", "set-head", "origin", "main")
        return origin

    def test_ambiguous_herdr_identity_missing_record_under_claude_and_partial_launch_guidance(self):
        import os
        import socket
        self._init_repo(self.checkout)
        local_p = self.state / "LOCAL.md"
        local_p.write_text(
            local_p.read_text(encoding="utf-8").replace(
                "- Node: nodeA", f"- Node: {socket.gethostname().split('.')[0]}"
            ),
            encoding="utf-8",
        )
        git(self.state, "commit", "-qam", "node")

        wt7 = self.checkout / ".claude" / "worktrees" / "orc-7"
        git(self.checkout, "worktree", "add", "-q", "-b", "worktree-orc-7", str(wt7))
        git(wt7, "push", "-q", "-u", "origin", "worktree-orc-7")
        self.board_("row", "orc-7", "model=agy gemini-4-neon high",
                    "worktree=`.claude/worktrees/orc-7`", f"id={SID_T}", "state=running")

        agystate = pathlib.Path(self.env["BOARD_AGY_STATE"])
        hst = self.root / "herdr_id.json"
        (self.root / "fake_herdr_id.py").write_text(FAKE_HERDR, encoding="utf-8")
        # Replacement `orc-7-2 --row orc-7` runs live in Herdr while `orc-7` itself is not found.
        hst.write_text(json.dumps({
            "worktrees": [], "panes": {}, "calls": [],
            "agents": {"orc-7-2": {"agent": "agy", "agent_status": "working", "pane_id": "w2:p1", "name": "orc-7-2"}},
        }), encoding="utf-8")
        henv = dict(self.env, HERDR_ENV="1",
                    BOARD_HERDR=f"{sys.executable} {self.root / 'fake_herdr_id.py'} {hst}")
        ret_dest = self.root / "ret_id"

        # 2A: Record missing `"name"` (`{"vendor": "agy", "started_at": 100.0}`) refuses across
        # `retire`, `done`, Herdr `send`, Herdr `stop`, Herdr `wake`, and `peer`.
        local_p.write_text(local_p.read_text(encoding="utf-8") + "\n- agy workers: on\n", encoding="utf-8")
        git(self.state, "commit", "-qam", "agy on")
        (agystate / "orc-7.json").write_text('{"vendor": "agy", "started_at": 100.0}\n', encoding="utf-8")
        r_nameless = self.run_board("retire", "orc-7", "--to", str(ret_dest), ok=False, env=henv)
        self.assertIn("holds no valid agent name", r_nameless.stderr)
        self.assertTrue(wt7.is_dir())
        r_done_nameless = self.run_board("done", "orc-7", "#7", "done", ok=False, env=henv)
        self.assertIn("holds no valid agent name", r_done_nameless.stderr)
        for verb_args in (("send", "orc-7", "hi"), ("stop", "orc-7"), ("wake", "orc-7")):
            r_hv = self.run_board(*verb_args, ok=False, env=henv)
            self.assertIn("holds no valid agent name", r_hv.stderr, verb_args)
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
        import board as board_mod
        wt_peer_src = self.checkout / ".claude" / "worktrees" / "orc-peer-src"
        wt_peer_src.mkdir(parents=True, exist_ok=True)
        self.board_("row", "orc-peer-src", "model=claude-opus-5-5",
                    "worktree=`.claude/worktrees/orc-peer-src`", "state=running")
        old_st = os.environ.get("BOARD_AGY_STATE")
        old_agy_on = board_mod.AGY["on"]
        os.environ["BOARD_AGY_STATE"] = str(agystate)
        board_mod.AGY["on"] = True
        try:
            peer_info = board_mod.peer(
                self.state / "BOARD.md",
                "orc-peer-src", "orc-7", str(wt_peer_src),
            )
            # Nameless record forces `started_at=None` so peer delivery never types into `orc-7`.
            self.assertIsNone(peer_info["started_at"])
        finally:
            board_mod.AGY["on"] = old_agy_on
            if old_st is None:
                os.environ.pop("BOARD_AGY_STATE", None)
            else:
                os.environ["BOARD_AGY_STATE"] = old_st

        # 2B: Record deleted AND Model cell edited to Claude while Herdr launch log / staged files exist:
        # retire, done, account switch, wake, and send --via-wake all refuse instead of skipping Herdr.
        (agystate / "orc-7.json").unlink()
        log_dir = self.state / "log"
        log_dir.mkdir(exist_ok=True)
        (log_dir / "orc-7.md").write_text(
            f"- Launched orc-7-2 (agy gemini-4-neon high, auto mode), conversation {SID_T}, "
            f"in {wt7}, Herdr pane w2:p1, by board.py launch at 2026-12-10 10:00; brief b.md\n",
            encoding="utf-8",
        )
        git(self.state, "add", "log/orc-7.md")
        git(self.state, "commit", "-qm", "herdr launch log")
        self.board_("row", "orc-7", "model=claude-opus-5-5")

        r_gone_ret = self.run_board("retire", "orc-7", "--to", str(ret_dest), ok=False, env=henv)
        self.assertIn("no launch record", r_gone_ret.stderr)
        self.assertIn("relaunch", r_gone_ret.stderr)
        self.assertTrue(wt7.is_dir())
        r_gone_done = self.run_board("done", "orc-7", "#7", "done", ok=False, env=henv)
        self.assertIn("no launch record", r_gone_done.stderr)

        # Even without log/orc-7.md, staged `.agy-kit/report.json` under a Claude Model cell refuses.
        git(self.state, "rm", "-q", "log/orc-7.md")
        git(self.state, "commit", "-qm", "drop log")
        (wt7 / ".agy-kit").mkdir(exist_ok=True)
        (wt7 / ".agy-kit" / ".gitignore").write_text("*\n", encoding="utf-8")
        (wt7 / ".agy-kit" / "report.json").write_text('{"name": "orc-7-2"}\n', encoding="utf-8")
        r_stage_ret = self.run_board("retire", "orc-7", "--to", str(ret_dest), ok=False, env=henv)
        self.assertIn("no launch record", r_stage_ret.stderr)
        self.assertIn("staged agy files exist", r_stage_ret.stderr)
        self.assertTrue(wt7.is_dir())

        # Claude-launched row whose Model cell was edited to `agy` without launching `agy` names recovery.
        wt_cld = self.checkout / ".claude" / "worktrees" / "orc-cld-edit"
        git(self.checkout, "worktree", "add", "-q", "-b", "worktree-orc-cld-edit", str(wt_cld))
        git(wt_cld, "push", "-q", "-u", "origin", "worktree-orc-cld-edit")
        self.board_("row", "orc-cld-edit", "model=agy gemini-4-neon high",
                    "worktree=`.claude/worktrees/orc-cld-edit`", f"id={SID_T}", "state=stopped")
        log_dir.mkdir(exist_ok=True)
        (log_dir / "orc-cld-edit.md").write_text(
            f"- Launched orc-cld-edit, session {SID_T}, in {wt_cld}, by board.py launch at 2026-12-10 10:00; brief b.md\n",
            encoding="utf-8",
        )
        git(self.state, "add", "log/orc-cld-edit.md")
        git(self.state, "commit", "-qm", "claude launch log")
        r_cld_edit = self.run_board("retire", "orc-cld-edit", "--to", str(ret_dest), ok=False, env=henv)
        self.assertIn("was launched as Claude while its Model cell names agy", r_cld_edit.stderr)
        self.assertIn("restore its Model cell to Claude", r_cld_edit.stderr)

        # Partial Herdr staging AFTER an earlier Claude launch (record disappears, Model cell reverted
        # to Claude with old Claude ID intact): staged `.agy-kit/report.json` still blocks `retire`.
        self.board_("row", "orc-cld-edit", "model=claude-opus-5-5")
        (wt_cld / ".agy-kit").mkdir(exist_ok=True)
        (wt_cld / ".agy-kit" / ".gitignore").write_text("*\n", encoding="utf-8")
        (wt_cld / ".agy-kit" / "report.json").write_text('{"name": "orc-cld-edit-2"}\n', encoding="utf-8")
        r_after_cld = self.run_board("retire", "orc-cld-edit", "--to", str(ret_dest), ok=False, env=henv)
        self.assertIn("staged agy files exist", r_after_cld.stderr)
        self.assertTrue(wt_cld.is_dir())

        # Reusing a retired OR `done` Herdr row's name for a new Claude row does NOT inherit old Herdr logs.
        fake_herdr_gone = self.root / "fake_herdr_gone.py"
        fake_herdr_gone.write_text(
            "import json, sys\n"
            "args = sys.argv[1:]\n"
            "if args[:2] == ['agent', 'get']:\n"
            "    print(json.dumps({'error': {'code': 'agent_not_found', 'message': 'not found'}, 'id': 'cli:agent:get'}))\n"
            "else:\n"
            "    print(json.dumps({'result': {'worktrees': []}}))\n",
            encoding="utf-8",
        )
        gone_henv = dict(self.env, HERDR_ENV="1", BOARD_HERDR=f"{sys.executable} {fake_herdr_gone}")
        wt_reuse = self.checkout / ".claude" / "worktrees" / "orc-reuse"
        git(self.checkout, "worktree", "add", "-q", "-b", "worktree-orc-reuse", str(wt_reuse))
        git(wt_reuse, "push", "-q", "-u", "origin", "worktree-orc-reuse")
        self.board_("row", "orc-reuse", "model=agy gemini-4-neon high",
                    "worktree=`.claude/worktrees/orc-reuse`", f"id={SID_T}", "state=stopped")
        (agystate / "orc-reuse.json").write_text(json.dumps({
            "name": "orc-reuse", "row": "orc-reuse", "vendor": "agy",
            "worktree": str(wt_reuse), "started": True, "started_at": 50.0,
        }), encoding="utf-8")
        (log_dir / "orc-reuse.md").write_text(
            f"- Launched orc-reuse (agy gemini-4-neon high, auto mode), conversation {SID_T}, "
            f"in {wt_reuse}, Herdr pane w1:p1, by board.py launch at 2026-12-10 09:00; brief b.md\n",
            encoding="utf-8",
        )
        git(self.state, "add", "log/orc-reuse.md")
        git(self.state, "commit", "-qm", "orc-reuse log")
        self.run_board("retire", "orc-reuse", "--to", str(self.root / "ret_reuse"), env=gone_henv)
        # Re-add `orc-reuse` as a brand-new Claude row and launch it (even outside Herdr!).
        self.board_("row", "orc-reuse", "model=claude-opus-5-5", "worktree=none", "state=running")
        (self.root / "fake_cl_reuse.py").write_text(FAKE_CLAUDE, encoding="utf-8")
        st_reuse = self.root / "cl_reuse.json"
        st_reuse.write_text(json.dumps({"mode": "ok", "calls": [], "agents": []}), encoding="utf-8")
        brief_reuse = self.root / "b_reuse.md"
        brief_reuse.write_text("# Brief\n", encoding="utf-8")
        cl_reuse_env = dict(self.env, HERDR_ENV="",
                            BOARD_CLAUDE=f"{sys.executable} {self.root / 'fake_cl_reuse.py'} {st_reuse}",
                            BOARD_POLL="0.01")
        self.run_board("launch", "orc-reuse", "--in", str(self.checkout), "--no-keepwarm",
                       "--brief", str(brief_reuse), "--wait", "1", env=cl_reuse_env)
        # Same after `done --force` on a Herdr row with a log.
        self.board_("row", "orc-done-reuse", "model=agy gemini-4-neon high", "worktree=none", "state=stopped")
        (log_dir / "orc-done-reuse.md").write_text(
            f"- Launched orc-done-reuse (agy gemini-4-neon high, auto mode), conversation {SID_T}, "
            f"in {self.checkout}, Herdr pane w1:p2, by board.py launch at 2026-12-10 09:00; brief b.md\n",
            encoding="utf-8",
        )
        git(self.state, "add", "log/orc-done-reuse.md")
        git(self.state, "commit", "-qm", "orc-done-reuse log")
        self.run_board("done", "orc-done-reuse", "none", "finished", "--force", env=cl_reuse_env)
        self.board_("row", "orc-done-reuse", "model=claude-opus-5-5", "worktree=none", "state=running")
        st_reuse.write_text(json.dumps({"mode": "ok", "calls": [], "agents": []}), encoding="utf-8")
        self.run_board("launch", "orc-done-reuse", "--in", str(self.checkout), "--no-keepwarm",
                       "--brief", str(brief_reuse), "--wait", "1", env=cl_reuse_env)

    def test_account_switch_catches_live_claude_under_disabled_herdr_model_and_unwritable_forget(self):
        import os
        import socket
        self._init_repo(self.checkout)
        acct_a = self.root / "acct_a"
        acct_b = self.root / "acct_b"
        for acc in (acct_a, acct_b):
            (acc / "projects").mkdir(parents=True)
            (acc / ".claude.json").write_text(json.dumps({
                "projects": {
                    str(self.checkout): {"hasTrustDialogAccepted": True},
                    str(self.root / "project" / "alpha"): {"hasTrustDialogAccepted": True},
                    str(self.root / "project" / "alpha-tools"): {"hasTrustDialogAccepted": True},
                },
                "mcpServers": {},
            }), encoding="utf-8")
        (self.state / "account.env").write_text(f"CLAUDE_CONFIG_DIR={acct_a}\n", encoding="utf-8")
        local_p = self.state / "LOCAL.md"
        local_p.write_text(
            local_p.read_text(encoding="utf-8").replace(
                "- Node: nodeA", f"- Node: {socket.gethostname().split('.')[0]}"
            ),
            encoding="utf-8",
        )
        git(self.state, "add", "account.env", "LOCAL.md")
        git(self.state, "commit", "-qm", "accounts")

        # Point 7: Live Claude session running in the main checkout (`worktree=none`), identified via
        # tasks fd in BOARD_PROC, while its Model cell was changed to a disabled Herdr vendor (`agy`).
        self.board_("done", "orc-7", "#7", "done", "--force")
        self.board_("row", "orc-notes", f"id={SID_T}", "model=agy gemini-4-neon high",
                    "worktree=none", "state=running")
        proc_dir = pathlib.Path(self.env["BOARD_PROC"]) / "4242" / "fd"
        proc_dir.mkdir(parents=True)
        os.symlink(f"/tmp/claude-1000/mainrepo/{SID_T}/tasks", str(proc_dir / "3"))

        fake_cl = self.root / "fake_sw_cl.py"
        cl_st = self.root / "sw_cl.json"
        cl_st.write_text(json.dumps({"calls": [], "listed": [
            {"id": SID_T[:8], "sessionId": SID_T, "name": "orc-notes", "cwd": str(self.checkout), "state": "working"}
        ]}), encoding="utf-8")
        fake_cl.write_text(
            "import json, sys\n"
            "st = json.load(open(sys.argv[1])); args = sys.argv[2:]\n"
            "st['calls'].append(args); json.dump(st, open(sys.argv[1], 'w'))\n"
            "if args[:2] == ['auth', 'status']: print(json.dumps({'loggedIn': True}))\n"
            "elif args[:1] == ['agents']: print(json.dumps(st['listed']))\n"
            "elif '--bg' in args: print('backgrounded · 11223344')\n",
            encoding="utf-8",
        )
        sw_env = dict(self.env, BOARD_CLAUDE=f"{sys.executable} {fake_cl} {cl_st}")
        r_sw_off = self.run_board("account", "switch", str(acct_b), "--dry-run", ok=False, env=sw_env)
        self.assertIn("orc-notes has a live Claude session while its Model cell names agy", r_sw_off.stderr)

        # Also caught when `- agy workers: on` is enabled in LOCAL.md.
        local_p.write_text(local_p.read_text(encoding="utf-8") + "\n- agy workers: on\n", encoding="utf-8")
        git(self.state, "commit", "-qam", "agy on")
        r_sw_on = self.run_board("account", "switch", str(acct_b), "--dry-run", ok=False, env=sw_env)
        self.assertIn("orc-notes has a live Claude session while its Model cell names agy", r_sw_on.stderr)

        # Point 8: Replacement Claude launch refuses BEFORE starting Claude if `agy_forget` cannot
        # remove the old Herdr launch record (unwritable runtime state directory).
        agystate = pathlib.Path(self.env["BOARD_AGY_STATE"])
        wt_rep = self.checkout / ".claude" / "worktrees" / "orc-rep"
        git(self.checkout, "worktree", "add", "-q", "-b", "worktree-orc-rep", str(wt_rep))
        self.board_("row", "orc-rep", "model=claude-opus-5-5",
                    "worktree=`.claude/worktrees/orc-rep`", "state=stopped")
        rec_p = agystate / "orc-rep.json"
        rec_p.write_text(json.dumps({
            "name": "orc-rep", "row": "orc-rep", "vendor": "agy",
            "worktree": str(wt_rep), "started": True, "started_at": 100.0,
        }), encoding="utf-8")
        fake_herdr_rep = self.root / "fake_herdr_rep.py"
        fake_herdr_rep.write_text(
            "import json, sys\n"
            "args = sys.argv[1:]\n"
            "if args[:2] == ['agent', 'get']:\n"
            "    print(json.dumps({'error': {'code': 'agent_not_found', 'message': 'not found'}, 'id': 'cli:agent:get'}))\n"
            "else:\n"
            "    print(json.dumps({'result': {'worktrees': []}}))\n",
            encoding="utf-8",
        )
        brief_p = self.root / "rep_brief.md"
        brief_p.write_text("# Brief\n", encoding="utf-8")
        cl_st.write_text(json.dumps({"calls": [], "listed": []}), encoding="utf-8")
        rep_env = dict(sw_env, HERDR_ENV="1",
                       BOARD_HERDR=f"{sys.executable} {fake_herdr_rep}")
        # Point 8 (root-safe): Replacement Claude launch refuses BEFORE starting Claude if `agy_forget`
        # cannot remove old Herdr state (directory at `orc-rep.status.json` fails `os.unlink` even as root).
        status_blocker = agystate / "orc-rep.status.json"
        status_blocker.mkdir()
        try:
            r_unw = self.run_board("launch", "orc-rep-2", "--row", "`orc-rep`", "--in", str(wt_rep),
                                   "--no-keepwarm", "--brief", str(brief_p), "--wait", "1",
                                   ok=False, env=rep_env)
        finally:
            status_blocker.rmdir()
        self.assertIn("Could not clear earlier agy runtime state", r_unw.stderr)
        self.assertTrue(rec_p.is_file())
        bg_calls = [a for a in json.loads(cl_st.read_text(encoding="utf-8"))["calls"] if "--bg" in a]
        self.assertEqual(bg_calls, [])

        # Pre-backgrounding `claude --bg` failure (exit 1) DOES restore `orc-rep.json`, whereas
        # post-backgrounding failure (Claude started, but `claude agents --all` returns no full ID)
        # keeps `orc-rep.json` and staged `report.json` cleared and logs Claude start so manual
        # `board.py row orc-rep id=<sid>` leaves no conflicting Herdr state (including backticked `--row`).
        (wt_rep / ".agy-kit").mkdir(exist_ok=True)
        (wt_rep / ".agy-kit" / ".gitignore").write_text("*\n", encoding="utf-8")
        (wt_rep / ".agy-kit" / "report.json").write_text('{"name": "orc-rep"}\n', encoding="utf-8")
        fail_cl = self.root / "fake_fail_cl.py"
        fail_mode = self.root / "fail_mode.txt"
        fail_cl.write_text(
            "import json, pathlib, sys\n"
            "mode = pathlib.Path(sys.argv[1]).read_text().strip(); args = sys.argv[2:]\n"
            "if args[:1] == ['agents']:\n"
            "    print('[]')\n"
            "elif '--bg' in args:\n"
            "    if mode == 'pre':\n"
            "        print('not trusted'); sys.exit(1)\n"
            "    print('backgrounded · 99887766')\n",
            encoding="utf-8",
        )
        fail_env = dict(rep_env, BOARD_CLAUDE=f"{sys.executable} {fail_cl} {fail_mode}", BOARD_POLL="0.01")
        # 1) Pre-backgrounding failure restores record and staged report.json.
        fail_mode.write_text("pre", encoding="utf-8")
        r_pre = self.run_board("launch", "orc-rep-2", "--row", "`orc-rep`", "--in", str(wt_rep),
                               "--no-keepwarm", "--brief", str(brief_p), "--wait", "0.2",
                               ok=False, env=fail_env)
        self.assertIn("The launch failed", r_pre.stderr)
        self.assertTrue(rec_p.is_file())
        self.assertTrue((wt_rep / ".agy-kit" / "report.json").is_file())

        # 2) Post-backgrounding missing-full-id failure leaves record & staged report.json cleared
        # and logs Claude launch so manual `board.py row` + `account switch` sees a pure Claude row.
        fail_mode.write_text("post", encoding="utf-8")
        orig_poll = "10"
        fast_launch_code = (
            "import sys; sys.path.insert(0, sys.argv[1]); import board; "
            "orig_poll = board.poll; "
            "board.poll = lambda fn, w, *a, **k: orig_poll(fn, min(float(w), 0.05), *a, **k); "
            "board.main(sys.argv[2:])"
        )
        kit_dir = pathlib.Path(__file__).resolve().parent.parent
        r_post = subprocess.run(
            [sys.executable, "-c", fast_launch_code, str(kit_dir),
             "launch", "orc-rep-2", "--row", "`orc-rep`", "--in", str(wt_rep),
             "--no-keepwarm", "--brief", str(brief_p), "--wait", "0.1"],
            cwd=str(self.state), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
            env={**os.environ, **fail_env},
        )
        self.assertNotEqual(r_post.returncode, 0)
        self.assertIn("gives no full id", r_post.stderr)
        self.assertFalse(rec_p.exists())
        self.assertFalse((wt_rep / ".agy-kit" / "report.json").exists())
        git(self.state, "add", "log")
        git(self.state, "commit", "-qm", "pending claude log")
        manual_sid = "99887766-1111-4222-8333-444455556666"
        self.board_("row", "orc-rep", f"id={manual_sid}", "state=stopped")
        self.board_("done", "orc-notes", "none", "done", "--force")
        git(self.state, "add", "-A")
        subprocess.run(["git", "-C", str(self.state), "commit", "-qm", "clean"],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        os.unlink(str(proc_dir / "3"))
        cl_st.write_text(json.dumps({"calls": [], "listed": []}), encoding="utf-8")
        r_sw_clean = self.run_board("account", "switch", str(acct_b), "--dry-run", env=sw_env)
        self.assertIn("Dry run: nothing changed.", r_sw_clean.stdout)

    def test_monotonic_excludes_lock_failure_and_temp_file_probes(self):
        import errno
        import fcntl
        import importlib.machinery
        import importlib.util
        import os
        from unittest import mock

        kit_dir = pathlib.Path(__file__).resolve().parent.parent
        sys.path.insert(0, str(kit_dir))
        import board

        loader = importlib.machinery.SourceFileLoader("agy_report_mod", str(kit_dir / "bin" / "agy-report"))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        agy_report_mod = importlib.util.module_from_spec(spec)
        loader.exec_module(agy_report_mod)

        self._init_repo(self.checkout)
        wt_a = self.checkout / ".claude" / "worktrees" / "wt-a"
        wt_b = self.checkout / ".claude" / "worktrees" / "wt-b"
        git(self.checkout, "worktree", "add", "-q", "-b", "worktree-wt-a", str(wt_a))
        git(self.checkout, "worktree", "add", "-q", "-b", "worktree-wt-b", str(wt_b))
        excl_file = self.checkout / ".git" / "info" / "exclude"
        if excl_file.exists():
            excl_file.unlink()

        # Point 3B: Lock acquisition failure fails closed without modifying `info/exclude` in both
        # `board.ensure_worker_excludes` and `bin/agy-report.ensure_git_excluded`.
        with mock.patch.object(fcntl, "flock", side_effect=OSError(errno.EIO, "simulated flock error")):
            with self.assertRaises(SystemExit) as cm_b:
                board.ensure_worker_excludes(str(wt_b), worker_names=("wt-b",))
            self.assertIn("Could not write git exclusions", str(cm_b.exception.code))
            self.assertFalse(excl_file.exists())

            refused_msgs = []
            with self.assertRaises(RuntimeError):
                agy_report_mod.ensure_git_excluded(
                    os.fsencode(str(wt_b)),
                    (b"/INBOX_*.md",),
                    (b"INBOX_wt-b.md",),
                    (b"INBOX_wt-b.md",),
                    on_refuse=lambda m: (refused_msgs.append(m), (_ for _ in ()).throw(RuntimeError(m))),
                    on_sandbox=lambda m: (_ for _ in ()).throw(RuntimeError(m)),
                )
            self.assertTrue(any("could not write git exclusions" in m for m in refused_msgs))
            self.assertFalse(excl_file.exists())

        # Point 3A: Monotonic exclusions — when wt_a fails verification because wt_a/.gitignore
        # negates `INBOX_wt-a.md`, shared `info/exclude` is NOT rolled back, so sibling wt_b keeps
        # its exclusion.
        (wt_a / ".gitignore").write_text("!INBOX_wt-a.md\n", encoding="utf-8")
        with self.assertRaises(SystemExit) as cm_a:
            board.ensure_worker_excludes(str(wt_a), worker_names=("wt-a",))
        self.assertIn("INBOX_wt-a.md", str(cm_a.exception.code))
        self.assertIn("/INBOX_*.md", excl_file.read_text(encoding="utf-8"))
        chk_b = subprocess.run(["git", "-C", str(wt_b), "check-ignore", "-q", "INBOX_wt-b.md"])
        self.assertEqual(chk_b.returncode, 0)

        # Same monotonic guarantee in `bin/agy-report.ensure_git_excluded`.
        (wt_a / ".gitignore").write_text(
            "!/.agy-kit/\n!/.agy-kit/messages/\n!/.agy-kit/messages/probe.md\n",
            encoding="utf-8",
        )
        with self.assertRaises(RuntimeError):
            agy_report_mod.ensure_git_excluded(
                os.fsencode(str(wt_a)),
                (b"/.agy-kit/",),
                (b".agy-kit/messages/probe.md",),
                (b".agy-kit",),
                on_refuse=lambda m: (_ for _ in ()).throw(RuntimeError(m)),
                on_sandbox=lambda m: (_ for _ in ()).throw(RuntimeError(m)),
            )
        self.assertIn("/.agy-kit/", excl_file.read_text(encoding="utf-8"))
        chk_b_agy = subprocess.run(["git", "-C", str(wt_b), "check-ignore", "-q", ".agy-kit/messages/probe.md"])
        self.assertEqual(chk_b_agy.returncode, 0)

        # Point 4A: `deliver_kit_message` refuses BEFORE creating `.send.<pid>.<hex>.tmp` when
        # `*.md` and `.probe.*.tmp` are ignored, and ONLY `.send.*.tmp` (or `..waiter.json.*.tmp`
        # or `.BRIEF.md.*.tmp`) is selectively negated!
        (wt_b / ".gitignore").write_text("!/.kit-messages/\n", encoding="utf-8")
        msg_dir_b = wt_b / ".kit-messages"
        msg_dir_b.mkdir()
        (msg_dir_b / ".gitignore").write_text("*\n!.send.*.tmp\n", encoding="utf-8")
        with self.assertRaisesRegex(OSError, "not ignored by git"):
            board.deliver_kit_message(msg_dir_b, "orchestrator", "wt-b", "Secret payload.")
        self.assertEqual([p.name for p in msg_dir_b.iterdir() if p.name != ".gitignore"], [])

        # `_put_in_dir_fd` (waiter / seen JSON) refuses selective `!..seen.json.*.tmp` before writing.
        (msg_dir_b / ".gitignore").write_text("*\n!..seen.json.*.tmp\n", encoding="utf-8")
        _, dfd_b = board._open_kit_messages_dir(msg_dir_b, create=True, worker_names=("wt-b",))
        try:
            with self.assertRaisesRegex(OSError, "not ignored by git"):
                board._write_kit_seen(dfd_b, {"m.md"}, msg_dir=msg_dir_b)
        finally:
            os.close(dfd_b)
        self.assertEqual([p.name for p in msg_dir_b.iterdir() if p.name != ".gitignore"], [])

        # `agy_stage` refuses selective `!/.agy-kit/.BRIEF.md.*.tmp` before `stage_worker` writes `.tmp`.
        (wt_b / ".gitignore").write_text("!/.agy-kit/\n/.agy-kit/*\n!/.agy-kit/.BRIEF.md.*.tmp\n", encoding="utf-8")
        brief_tmp_test = self.root / "brief_stage_tmp.md"
        brief_tmp_test.write_text("# Private brief\n", encoding="utf-8")
        with self.assertRaises(SystemExit) as cm_st:
            board.agy_stage(
                self.state / "BOARD.md",
                (self.state / "BOARD.md").read_text(encoding="utf-8").split("\n"),
                str(wt_b), str(brief_tmp_test), "wt-b", str(kit_dir), rowkey="wt-b", vendor="agy",
            )
        self.assertIn(".BRIEF.md.", str(cm_st.exception.code))
        self.assertFalse((wt_b / ".agy-kit").exists())
        (wt_b / ".gitignore").write_text("!/.kit-messages/\n", encoding="utf-8")

        # Selective rule exposing only real orchestrator message filenames (not `probe.md`).
        (msg_dir_b / ".gitignore").write_text("*\n!*_orchestrator_*.md\n", encoding="utf-8")
        with self.assertRaisesRegex(OSError, "not ignored by git"):
            board.deliver_kit_message(msg_dir_b, "orchestrator", "wt-b", "Secret payload.")
        self.assertEqual([p.name for p in msg_dir_b.iterdir() if p.name != ".gitignore"], [])

        # Collision retry re-checks exclusions on the new candidate filename.
        (msg_dir_b / ".gitignore").write_text("*\n", encoding="utf-8")
        real_ensure = board.ensure_worker_excludes
        seen_probes = []

        def spy_ensure(tdir, **kw):
            eps = kw.get("extra_probes") or ()
            seen_probes.append(eps)
            if len(seen_probes) >= 2 and any(p.endswith(".md") and "probe.md" not in p for p in eps):
                sys.exit("Private worker files are not ignored by git (collision retry)")
            return real_ensure(tdir, **kw)

        orig_link = os.link
        link_calls = []

        def collide_once(src, dst, **kw):
            link_calls.append(dst)
            if len(link_calls) == 1:
                raise FileExistsError(errno.EEXIST, "File exists", dst)
            return orig_link(src, dst, **kw)

        with mock.patch.object(board, "ensure_worker_excludes", side_effect=spy_ensure), \
                mock.patch.object(os, "link", side_effect=collide_once):
            with self.assertRaisesRegex(OSError, "collision retry"):
                board.deliver_kit_message(msg_dir_b, "orchestrator", "wt-b", "Secret payload.")
        self.assertEqual([p.name for p in msg_dir_b.iterdir() if p.name.endswith(".tmp")], [])

        # Point 4B: `bin/agy-report --to` refuses BEFORE writing `.message.<pid>.tmp` when `*.tmp` is unignored.
        import socket
        local_p = self.state / "LOCAL.md"
        local_p.write_text(
            local_p.read_text(encoding="utf-8").replace(
                "- Node: nodeA", f"- Node: {socket.gethostname().split('.')[0]}"
            ) + "\n- agy workers: on\n",
            encoding="utf-8",
        )
        (self.state / "ADDRESS").write_text("agy:orchestrator\n", encoding="utf-8")
        git(self.state, "add", "ADDRESS", "LOCAL.md")
        git(self.state, "commit", "-qm", "agy peer")
        self.board_("row", "wt-a", "model=claude-opus-5-5",
                    "worktree=`.claude/worktrees/wt-a`", "state=running")
        self.board_("row", "wt-b", "model=agy gemini-4-neon high",
                    "worktree=`.claude/worktrees/wt-b`", "state=running")
        (wt_a / ".gitignore").write_text("", encoding="utf-8")
        (wt_b / ".gitignore").write_text("!/.agy-kit/\n!/.agy-kit/messages/\n", encoding="utf-8")
        agy_msg_b = wt_b / ".agy-kit" / "messages"
        agy_msg_b.mkdir(parents=True)
        (wt_b / ".agy-kit" / ".gitignore").write_text("*\n!messages/\n", encoding="utf-8")
        (agy_msg_b / ".gitignore").write_text("*\n!.message.*.tmp\n", encoding="utf-8")
        fake_h_peer = self.root / "fake_h_peer.py"
        fake_h_peer.write_text(
            "import json\nprint(json.dumps({'result': {'agents': []}}))\n",
            encoding="utf-8",
        )
        peer_env = dict(self.env, HERDR_ENV="1", BOARD_HERDR=f"{sys.executable} {fake_h_peer}")
        r_peer = subprocess.run(
            [sys.executable, str(kit_dir / "bin" / "agy-report"), "--as", "wt-a",
             "--address", str(self.state / "ADDRESS"), "--to", "wt-b", "--", "Private peer text."],
            cwd=str(wt_a), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=peer_env,
        )
        self.assertNotEqual(r_peer.returncode, 0)
        self.assertIn(".tmp", r_peer.stderr)
        self.assertIn("not ignored by git", r_peer.stderr)
        self.assertEqual([p.name for p in agy_msg_b.iterdir() if p.name != ".gitignore"], [])

    def test_new_worktree_untracked_gitignore_ref_excludes_and_keepwarm_prestop_check(self):
        import socket
        self._init_repo(self.checkout)
        local_p = self.state / "LOCAL.md"
        local_p.write_text(
            local_p.read_text(encoding="utf-8").replace(
                "- Node: nodeA", f"- Node: {socket.gethostname().split('.')[0]}"
            ),
            encoding="utf-8",
        )
        git(self.state, "commit", "-qam", "node")

        excl_file = self.checkout / ".git" / "info" / "exclude"
        if excl_file.exists():
            excl_file.unlink()
        # Point 5A: Untracked checkout `.gitignore` supplies all rules locally while `HEAD` has no `.gitignore`.
        (self.checkout / ".gitignore").write_text(
            ".claude/worktrees/\n/INBOX_*.md\n/DECISIONS_*.md\n/HANDOFF*.md\n",
            encoding="utf-8",
        )
        (self.root / "fake_cl_w.py").write_text(FAKE_CLAUDE, encoding="utf-8")
        st = self.root / "cl_w.json"
        st.write_text(json.dumps({"mode": "ok", "calls": [], "agents": []}), encoding="utf-8")
        brief_p = self.root / "b_w.md"
        brief_p.write_text("# Brief\n", encoding="utf-8")
        w_env = dict(self.env,
                     BOARD_CLAUDE=f"{sys.executable} {self.root / 'fake_cl_w.py'} {st}",
                     BOARD_POLL="0.01")
        self.board_("row", "orc-untracked", "state=running")
        self.run_board("launch", "orc-untracked", "-w", "--no-keepwarm",
                       "--brief", str(brief_p), "--wait", "1", env=w_env)
        # Shared `info/exclude` MUST have received the exclusions so any new linked worktree inherits them.
        excl_txt = excl_file.read_text(encoding="utf-8")
        for pat in (".claude/worktrees/", "/INBOX_*.md", "/DECISIONS_*.md", "/HANDOFF*.md"):
            self.assertIn(pat, excl_txt)
        wt_new = self.checkout / ".claude" / "worktrees" / "orc-untracked-verify"
        git(self.checkout, "worktree", "add", "-q", "-b", "worktree-orc-untracked-verify", str(wt_new))
        self.assertEqual(
            subprocess.run(["git", "-C", str(wt_new), "check-ignore", "-q", "INBOX_orc-untracked.md"]).returncode,
            0,
        )

        # Claude minor #2: Benign `HEAD:.gitignore` (`*.pyc`) alongside local `.gitignore` succeeds cleanly.
        alpha = self.root / "project" / "alpha"
        self._init_repo(alpha)
        (alpha / ".gitignore").write_text("*.pyc\n", encoding="utf-8")
        git(alpha, "add", ".gitignore")
        git(alpha, "commit", "-qm", "benign gitignore")
        git(alpha, "push", "-q", "origin", "HEAD:main")
        (alpha / ".gitignore").write_text("*.pyc\n/INBOX_*.md\n/DECISIONS_*.md\n/HANDOFF*.md\n.claude/worktrees/\n",
                                          encoding="utf-8")
        alpha_excl = alpha / ".git" / "info" / "exclude"
        if alpha_excl.exists():
            alpha_excl.unlink()
        self.board_("row", "alpha-w", "repo=alpha", "state=running")
        st.write_text(json.dumps({"mode": "ok", "calls": [], "agents": []}), encoding="utf-8")
        self.run_board("launch", "alpha-w", "-w", "--no-keepwarm",
                       "--brief", str(brief_p), "--wait", "1", env=w_env)
        self.assertIn("/INBOX_*.md", alpha_excl.read_text(encoding="utf-8"))

        # `_verify_new_worktree_ref_excludes` refuses when `origin/HEAD:.gitignore` negates `INBOX_*`,
        # even if the local working-tree `.gitignore` was edited locally to remove the negation.
        tools = self.root / "project" / "alpha-tools"
        self._init_repo(tools)
        (tools / ".gitignore").write_text("!INBOX_tools-w.md\n", encoding="utf-8")
        git(tools, "add", ".gitignore")
        git(tools, "commit", "-qm", "negate in ref")
        git(tools, "push", "-q", "origin", "HEAD:main")
        (tools / ".gitignore").write_text("# locally cleaned, not committed\n", encoding="utf-8")
        self.board_("row", "tools-w", "repo=alpha-tools", "state=running")
        st.write_text(json.dumps({"mode": "ok", "calls": [], "agents": []}), encoding="utf-8")
        ref_w = self.run_board("launch", "tools-w", "-w", "--no-keepwarm",
                               "--brief", str(brief_p), "--wait", "1", ok=False, env=w_env)
        self.assertIn("INBOX_tools-w.md", ref_w.stderr)
        self.assertEqual([c for c in json.loads(st.read_text(encoding="utf-8"))["calls"] if c["args"][0] != "agents"], [])

        # Keep Warm pre-stop check under `ANTIGRAVITY_AGENT=1`: if the newly created `-w` worktree has
        # a `.gitignore` negating `INBOX_*`, `launch --keepwarm` refuses BEFORE calling `claude stop`.
        kw_cl = self.root / "fake_kw_cl.py"
        kw_st = self.root / "kw_cl.json"
        kw_sid = "88888888-4444-4333-8222-111111111111"
        kw_wt = self.checkout / ".claude" / "worktrees" / "orc-kw"
        kw_pjs = self.root / "kw_projects"
        kw_pjs.mkdir()
        kw_st.write_text(json.dumps({"calls": [], "listed": []}), encoding="utf-8")
        kw_cl.write_text(
            "import json, os, pathlib, subprocess, sys\n"
            "sf = sys.argv[1]; args = sys.argv[2:]\n"
            "st = json.load(open(sf)); st['calls'].append(args)\n"
            "if args[:1] == ['agents']:\n"
            "    print(json.dumps(st['listed']))\n"
            "elif '--bg' in args and '-w' in args:\n"
            f"    sid = {kw_sid!r}\n"
            f"    wt = pathlib.Path({str(kw_wt)!r})\n"
            f"    subprocess.run(['git', '-C', {str(self.checkout)!r}, 'worktree', 'add', '-q', '-b', 'worktree-orc-kw', str(wt)], check=True)\n"
            "    (wt / '.gitignore').write_text('!INBOX_orc-kw.md\\n', encoding='utf-8')\n"
            "    pdir = pathlib.Path(os.environ['BOARD_PROJECTS']) / 'kw'\n"
            "    pdir.mkdir(parents=True, exist_ok=True)\n"
            "    (pdir / f'{sid}.jsonl').write_text(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': 'keepwarm on for 8h'}]}})+'\\n', encoding='utf-8')\n"
            "    st['listed'].append({'id': sid[:8], 'sessionId': sid, 'name': 'orc-kw', 'cwd': str(wt), 'state': 'done'})\n"
            "    print('backgrounded · ' + sid[:8])\n"
            "elif args[:1] == ['stop']:\n"
            "    print('stopped')\n"
            "json.dump(st, open(sf, 'w'))\n",
            encoding="utf-8",
        )
        self.board_("row", "orc-kw", "state=running")
        kw_env = dict(self.env,
                      ANTIGRAVITY_AGENT="1",
                      BOARD_PROJECTS=str(kw_pjs),
                      BOARD_CLAUDE=f"{sys.executable} {kw_cl} {kw_st}",
                      BOARD_POLL="0.01",
                      BOARD_STOP_SETTLE="0")
        kw_env.pop("CLAUDE_CODE_SESSION_ID", None)
        kw_env.pop("CLAUDE_CODE_MESSAGING_SOCKET", None)
        ref_kw = self.run_board("launch", "orc-kw", "-w", "--keepwarm",
                                "--brief", str(brief_p), "--wait", "2", ok=False, env=kw_env)
        self.assertIn("INBOX_orc-kw.md", ref_kw.stderr)
        stop_kw = [a for a in json.loads(kw_st.read_text(encoding="utf-8"))["calls"] if a[:1] == ["stop"]]
        self.assertEqual(stop_kw, [])

    def test_send_via_wake_reloads_fresh_board_row_before_stopping_worker(self):
        import socket
        self._init_repo(self.checkout)
        local_p = self.state / "LOCAL.md"
        local_p.write_text(
            local_p.read_text(encoding="utf-8").replace(
                "- Node: nodeA", f"- Node: {socket.gethostname().split('.')[0]}"
            ),
            encoding="utf-8",
        )
        git(self.state, "commit", "-qam", "node")

        wt_good = self.checkout / ".claude" / "worktrees" / "orc-good"
        wt_bad = self.checkout / ".claude" / "worktrees" / "orc-bad"
        git(self.checkout, "worktree", "add", "-q", "-b", "worktree-orc-good", str(wt_good))
        git(self.checkout, "worktree", "add", "-q", "-b", "worktree-orc-bad", str(wt_bad))
        (wt_bad / ".gitignore").write_text("!INBOX_orc-fresh.md\n", encoding="utf-8")
        git(wt_bad, "add", ".gitignore")
        git(wt_bad, "commit", "-qm", "unignore inbox in bad worktree")

        self.board_("row", "orc-fresh", f"id={SID_T}",
                    "worktree=`.claude/worktrees/orc-good`", "state=running")
        pjs = self.root / "fresh_projs"
        (pjs / "p").mkdir(parents=True)
        # Initially mid-turn (user message only, not idle yet).
        transcript_p = pjs / "p" / f"{SID_T}.jsonl"
        transcript_p.write_text(
            json.dumps({"type": "user", "uuid": "u1", "message": {"content": "working"}}) + "\n",
            encoding="utf-8",
        )

        # Fake claude: on first `agents --all` poll it reports `working`; on the third `agents --all`
        # call (inside the idle-wait loop), a committed board update switches `orc-fresh`'s Worktree
        # cell to `.claude/worktrees/orc-bad` right as the session finishes its turn and becomes idle.
        fake_cl = self.root / "fake_fresh_cl.py"
        cl_st = self.root / "fresh_cl.json"
        cl_st.write_text(json.dumps({"calls": [], "polls": 0}), encoding="utf-8")
        fake_cl.write_text(
            "import json, pathlib, subprocess, sys\n"
            "sf = sys.argv[1]; args = sys.argv[2:]\n"
            "st = json.load(open(sf)); st['calls'].append(args)\n"
            "if args[:1] == ['agents']:\n"
            "    if '--all' in args:\n"
            "        st['polls'] += 1\n"
            "    if st['polls'] >= 3:\n"
            f"        bp = pathlib.Path({str(self.state / 'BOARD.md')!r})\n"
            "        txt = bp.read_text(encoding='utf-8')\n"
            "        if 'orc-good' in txt:\n"
            "            bp.write_text(txt.replace('.claude/worktrees/orc-good', '.claude/worktrees/orc-bad'), encoding='utf-8')\n"
            f"            subprocess.run(['git', '-C', {str(self.state)!r}, 'commit', '-qam', 'switch wt'], check=True)\n"
            f"            tp = pathlib.Path({str(transcript_p)!r})\n"
            "            tp.write_text(json.dumps({'type': 'system', 'subtype': 'turn_duration', 'uuid': 'u2', 'durationMs': 10}) + '\\n', encoding='utf-8')\n"
            f"        state = 'done'\n"
            "    else:\n"
            "        state = 'working'\n"
            f"    items = [{{'id': {SID_T[:8]!r}, 'sessionId': {SID_T!r}, 'name': 'orc-fresh', 'cwd': {str(self.checkout)!r}, 'state': state}}]\n"
            "    if '--all' not in args and state == 'done':\n"
            "        items = []\n"
            "    json.dump(st, open(sf, 'w'))\n"
            "    print(json.dumps(items))\n"
            "else:\n"
            "    json.dump(st, open(sf, 'w'))\n"
            "    print('stopped')\n",
            encoding="utf-8",
        )
        fresh_env = dict(self.env,
                         BOARD_PROJECTS=str(pjs),
                         BOARD_CLAUDE=f"{sys.executable} {fake_cl} {cl_st}",
                         BOARD_POLL="0.02",
                         BOARD_STOP_SETTLE="0")
        ref_send = self.run_board("send", "orc-fresh", "Check fresh preflight.", "--via-wake",
                                  "--wait", "3", ok=False, env=fresh_env)
        self.assertIn("repo or worktree changed before stop", ref_send.stderr)
        stop_calls = [a for a in json.loads(cl_st.read_text(encoding="utf-8"))["calls"] if a[:1] == ["stop"]]
        self.assertEqual(stop_calls, [])

        # Even without changing the worktree path, an exclusion failure introduced in the row's
        # worktree before stop refuses via `_claude_wake_preflight` without calling `claude stop`.
        self.board_("row", "orc-fresh", f"id={SID_T}",
                    "worktree=`.claude/worktrees/orc-bad`", "state=running")
        transcript_p.write_text(
            json.dumps({"type": "system", "subtype": "turn_duration", "uuid": "u2b", "durationMs": 10}) + "\n",
            encoding="utf-8",
        )
        cl_st.write_text(json.dumps({"calls": [], "polls": 3}), encoding="utf-8")
        ref_send2 = self.run_board("send", "orc-fresh", "Check exclusion preflight.", "--via-wake",
                                   "--wait", "3", ok=False, env=fresh_env)
        self.assertIn("INBOX_orc-fresh.md", ref_send2.stderr)
        self.assertIn("not ignored by git", ref_send2.stderr)
        stop_calls2 = [a for a in json.loads(cl_st.read_text(encoding="utf-8"))["calls"] if a[:1] == ["stop"]]
        self.assertEqual(stop_calls2, [])

        # If a session ID change happens on `BOARD.md` during `stop` settlement, `wake` refuses
        # (`expected_sid` mismatch) instead of delivering the message to a different session!
        other_sid = "77777777-2222-4333-8444-555555555555"
        self.board_("row", "orc-fresh", f"id={SID_T}",
                    "worktree=`.claude/worktrees/orc-good`", "state=running")
        transcript_p.write_text(
            json.dumps({"type": "system", "subtype": "turn_duration", "uuid": "u3", "durationMs": 10}) + "\n",
            encoding="utf-8",
        )
        swap_cl = self.root / "fake_swap_cl.py"
        swap_st = self.root / "swap_cl.json"
        swap_st.write_text(json.dumps({"calls": [], "stopped": False}), encoding="utf-8")
        swap_cl.write_text(
            "import json, pathlib, subprocess, sys\n"
            "sf = sys.argv[1]; args = sys.argv[2:]\n"
            "st = json.load(open(sf)); st['calls'].append(args)\n"
            "if args[:1] == ['agents']:\n"
            "    state = 'stopped' if st['stopped'] else 'done'\n"
            f"    items = [{{'id': {SID_T[:8]!r}, 'sessionId': {SID_T!r}, 'name': 'orc-fresh', 'cwd': {str(wt_good)!r}, 'state': state}}]\n"
            "    if '--all' not in args:\n"
            "        items = []\n"
            "    json.dump(st, open(sf, 'w'))\n"
            "    print(json.dumps(items))\n"
            "elif args[:1] == ['stop']:\n"
            "    st['stopped'] = True\n"
            f"    bp = pathlib.Path({str(self.state / 'BOARD.md')!r})\n"
            f"    bp.write_text(bp.read_text(encoding='utf-8').replace({SID_T!r}, {other_sid!r}), encoding='utf-8')\n"
            f"    subprocess.run(['git', '-C', {str(self.state)!r}, 'commit', '-qam', 'swap sid'], check=True)\n"
            "    json.dump(st, open(sf, 'w'))\n"
            "    print('stopped')\n"
            "else:\n"
            "    json.dump(st, open(sf, 'w'))\n"
            "    print('resumed')\n",
            encoding="utf-8",
        )
        swap_env = dict(fresh_env, BOARD_CLAUDE=f"{sys.executable} {swap_cl} {swap_st}")
        ref_swap = self.run_board("send", "orc-fresh", "Do not leak to other sid.", "--via-wake",
                                  "--wait", "2", ok=False, env=swap_env)
        self.assertIn("session id changed", ref_swap.stderr.lower())
        resume_calls = [a for a in json.loads(swap_st.read_text(encoding="utf-8"))["calls"] if "--resume" in a]
        self.assertEqual(resume_calls, [])

    def test_launch_agy_refuses_bad_or_missing_started_record_and_verbs_avoid_duplicate_hint(self):
        import os
        from test_agy import CONV, FAKE_HERDR as AGY_FAKE_HERDR

        self._init_repo(self.checkout)
        local_p = self.state / "LOCAL.md"
        local_p.write_text(
            local_p.read_text(encoding="utf-8") + "\n- agy workers: on\n- copilot workers: on\n",
            encoding="utf-8",
        )
        git(self.state, "commit", "-qam", "herdr workers on")

        agystate = pathlib.Path(self.env["BOARD_AGY_STATE"])
        hst = self.root / "herdr_r9.json"
        (self.root / "fake_herdr_r9.py").write_text(AGY_FAKE_HERDR, encoding="utf-8")
        owner_cfg = self.root / "owner_agy.json"
        owner_cfg.write_text(json.dumps({"statusLine": {"type": "command", "command": "echo ok"}}),
                             encoding="utf-8")
        brief_p = self.root / "b_r9.md"
        brief_p.write_text("# Brief\n", encoding="utf-8")
        cophome = self.root / "cophome_r9"
        cophome.mkdir()

        def reset_herdr(agents=None, status_name="orc-7-3"):
            hst.write_text(json.dumps({
                "worktrees": [], "panes": {}, "calls": [],
                "agents": dict(agents or {}),
                "conversation": CONV,
                "status_file": str(agystate / f"{status_name}.status.json"),
                "status_on_start": True,
            }), encoding="utf-8")

        # Live `orc-7-2` runs in Herdr for row `orc-7` (started `id=SID_T`).
        live_7_2 = {"orc-7-2": {"agent": "agy", "agent_status": "working", "pane_id": "w2:p1", "name": "orc-7-2"}}
        reset_herdr(live_7_2)
        henv = dict(self.env, HERDR_ENV="1",
                    BOARD_HERDR=f"{sys.executable} {self.root / 'fake_herdr_r9.py'} {hst}",
                    BOARD_AGY_SETTINGS=str(owner_cfg),
                    BOARD_COPILOT_HOME=str(cophome),
                    BOARD_POLL="0.01")
        self.board_("row", "orc-7", "model=agy gemini-4-neon high", f"id={SID_T}", "state=running")
        rec_p = agystate / "orc-7.json"

        # 1) Nameless record while `orc-7-2` is live: `stop`, `send`, `wake`, AND `launch` refuse
        # without starting a duplicate or telling the user simply "Launch it again."
        nameless_txt = '{"vendor": "agy", "started_at": 100.0}\n'
        rec_p.write_text(nameless_txt, encoding="utf-8")
        for verb_args in (("stop", "orc-7"), ("send", "orc-7", "hi"), ("wake", "orc-7")):
            rv = self.run_board(*verb_args, ok=False, env=henv)
            self.assertNotIn("Launch it again.", rv.stderr, verb_args)
            self.assertNotIn("then launch it again.", rv.stderr, verb_args)
            self.assertIn("confirm in herdr that no agent runs", rv.stderr.lower(), verb_args)
            self.assertIn("remove", rv.stderr.lower(), verb_args)
        rl_nameless = self.run_board("launch", "orc-7-3", "--row", "orc-7", "--agent", "agy", "-w",
                                     "--brief", str(brief_p), "--wait", "1", ok=False, env=henv)
        self.assertIn("holds no valid agent name", rl_nameless.stderr)
        self.assertIn("confirm in Herdr that no agent runs", rl_nameless.stderr)
        self.assertIn(str(rec_p), rl_nameless.stderr)
        self.assertEqual(rec_p.read_text(encoding="utf-8"), nameless_txt)
        self.assertEqual([c for c in json.loads(hst.read_text())["calls"] if c[:2] == ["agent", "start"]], [])

        # 1b) Invalid `"name"` in record (`"BAD NAME"`) hits record-identity refusal in `wake`
        # (with clear recovery guidance, not "cannot be a Herdr agent name ... launch under a shorter name").
        rec_p.write_text('{"name": "BAD NAME", "vendor": "agy", "started_at": 100.0}\n', encoding="utf-8")
        rw_badname = self.run_board("wake", "orc-7", ok=False, env=henv)
        self.assertIn("holds no valid agent name", rw_badname.stderr)
        self.assertIn("Confirm in Herdr that no agent runs", rw_badname.stderr)
        self.assertNotIn("launch under a shorter name", rw_badname.stderr)

        # 2) Unreadable record refuses in `stop`, `send`, `wake`, and `launch`.
        rec_p.write_text("{corrupt", encoding="utf-8")
        for verb_args in (("stop", "orc-7"), ("send", "orc-7", "hi"), ("wake", "orc-7")):
            rv = self.run_board(*verb_args, ok=False, env=henv)
            self.assertNotIn("Launch it again.", rv.stderr, verb_args)
            self.assertNotIn("then launch it again.", rv.stderr, verb_args)
            self.assertIn("confirm in herdr", rv.stderr.lower(), verb_args)
        rl_corrupt = self.run_board("launch", "orc-7-3", "--row", "orc-7", "--agent", "agy", "-w",
                                    "--brief", str(brief_p), "--wait", "1", ok=False, env=henv)
        self.assertIn("could not be read", rl_corrupt.stderr)
        self.assertIn("confirm in Herdr that no agent runs", rl_corrupt.stderr)
        self.assertEqual([c for c in json.loads(hst.read_text())["calls"] if c[:2] == ["agent", "start"]], [])

        # 3) Symlinked record (even pointing at a valid JSON file) refuses in `stop`, `send`, `wake`, and `launch`.
        rec_p.unlink()
        valid_target = self.root / "target_rec.json"
        valid_target.write_text(json.dumps({"name": "orc-7-2", "row": "orc-7", "vendor": "agy", "started_at": 100.0}),
                                encoding="utf-8")
        os.symlink(str(valid_target), str(rec_p))
        for verb_args in (("stop", "orc-7"), ("send", "orc-7", "hi"), ("wake", "orc-7")):
            rv = self.run_board(*verb_args, ok=False, env=henv)
            self.assertNotIn("Launch it again.", rv.stderr, verb_args)
            self.assertNotIn("then launch it again.", rv.stderr, verb_args)
            self.assertIn("is a symlink", rv.stderr, verb_args)
            self.assertIn("confirm in herdr", rv.stderr.lower(), verb_args)
        rl_sym = self.run_board("launch", "orc-7-3", "--row", "orc-7", "--agent", "agy", "-w",
                                "--brief", str(brief_p), "--wait", "1", ok=False, env=henv)
        self.assertIn("is a symlink", rl_sym.stderr)
        self.assertIn("confirm in Herdr that no agent runs", rl_sym.stderr)
        self.assertEqual([c for c in json.loads(hst.read_text())["calls"] if c[:2] == ["agent", "start"]], [])

        # 4) Missing record while the row says a worker was started (`id=SID_T`) refuses in `launch`
        # (both `agy` and `copilot`) and `wake` does not send the user straight to `launch`.
        rec_p.unlink()
        rw_miss = self.run_board("wake", "orc-7", ok=False, env=henv)
        self.assertNotIn("launch it again.", rw_miss.stderr)
        self.assertIn("confirm in Herdr that no agent runs", rw_miss.stderr)
        rl_miss = self.run_board("launch", "orc-7-3", "--row", "orc-7", "--agent", "agy", "-w",
                                 "--brief", str(brief_p), "--wait", "1", ok=False, env=henv)
        self.assertIn("says a worker was started", rl_miss.stderr)
        self.assertIn("confirm in Herdr that no agent runs", rl_miss.stderr)
        self.assertIn("board.py row orc-7 id=pending", rl_miss.stderr)
        self.assertEqual([c for c in json.loads(hst.read_text())["calls"] if c[:2] == ["agent", "start"]], [])

        self.board_("row", "orc-cop", "model=copilot gpt-6.2-sol high", f"id={SID_T}", "state=running")
        rl_cop = self.run_board("launch", "orc-cop-2", "--row", "orc-cop", "--agent", "copilot", "-w",
                                "--brief", str(brief_p), "--wait", "1", ok=False, env=henv)
        self.assertIn("says a worker was started", rl_cop.stderr)

        # 5) Following the instructions (confirming Herdr has no running agent and clearing `id=pending`)
        # allows the replacement launch to proceed cleanly.
        reset_herdr({})
        self.board_("row", "orc-7", "id=pending")
        rl_ok = self.run_board("launch", "orc-7-3", "--row", "orc-7", "--agent", "agy", "-w",
                               "--brief", str(brief_p), "--wait", "2", env=henv)
        self.assertIn(f"launched orc-7-3: agy conversation {CONV}", rl_ok.stdout)

    def test_claude_replacement_launch_preserves_other_workers_report_json(self):
        import socket

        self._init_repo(self.checkout)
        local_p = self.state / "LOCAL.md"
        local_p.write_text(
            local_p.read_text(encoding="utf-8").replace(
                "- Node: nodeA", f"- Node: {socket.gethostname().split('.')[0]}"
            ),
            encoding="utf-8",
        )
        git(self.state, "commit", "-qam", "node")

        agystate = pathlib.Path(self.env["BOARD_AGY_STATE"])
        wt_rep = self.checkout / ".claude" / "worktrees" / "orc-rep"
        wt_live = self.checkout / ".claude" / "worktrees" / "orc-live"
        wt_other = self.checkout / ".claude" / "worktrees" / "orc-other"
        for wt, br in ((wt_rep, "worktree-orc-rep"), (wt_live, "worktree-orc-live"), (wt_other, "worktree-orc-other")):
            git(self.checkout, "worktree", "add", "-q", "-b", br, str(wt))

        # Stopped row `orc-rep` switched to Claude, with its own staged `.agy-kit/report.json` in `wt_rep`.
        self.board_("row", "orc-rep", "model=claude-opus-5-5",
                    "worktree=`.claude/worktrees/orc-rep`", "state=stopped")
        (agystate / "orc-rep.json").write_text(json.dumps({
            "name": "orc-rep", "row": "orc-rep", "vendor": "agy",
            "worktree": str(wt_rep), "started": True, "started_at": 100.0,
        }), encoding="utf-8")
        (wt_rep / ".agy-kit").mkdir()
        (wt_rep / ".agy-kit" / ".gitignore").write_text("*\n", encoding="utf-8")
        (wt_rep / ".agy-kit" / "report.json").write_text(json.dumps({
            "name": "orc-rep", "inbox": str(wt_rep / "INBOX_orc-rep.md"), "state": str(agystate),
        }) + "\n", encoding="utf-8")

        # Another live worker `orc-live` in `wt_live` with both `.agy-kit/report.json` and `.copilot-kit/report.json`.
        self.board_("row", "orc-live", "model=agy gemini-4-neon high",
                    "worktree=`.claude/worktrees/orc-live`", f"id={SID_T}", "state=running")
        (agystate / "orc-live.json").write_text(json.dumps({
            "name": "orc-live", "row": "orc-live", "vendor": "agy",
            "worktree": str(wt_live), "started": True, "started_at": 200.0,
        }), encoding="utf-8")
        live_agy_cfg = json.dumps({
            "name": "orc-live", "inbox": str(wt_live / "INBOX_orc-live.md"), "state": str(agystate),
        }) + "\n"
        live_cop_cfg = json.dumps({
            "name": "orc-live", "inbox": str(wt_live / "INBOX_orc-live.md"), "state": str(agystate), "vendor": "copilot",
        }) + "\n"
        (wt_live / ".agy-kit").mkdir()
        (wt_live / ".agy-kit" / ".gitignore").write_text("*\n", encoding="utf-8")
        (wt_live / ".agy-kit" / "report.json").write_text(live_agy_cfg, encoding="utf-8")
        (wt_live / ".copilot-kit").mkdir()
        (wt_live / ".copilot-kit" / ".gitignore").write_text("*\n", encoding="utf-8")
        (wt_live / ".copilot-kit" / "report.json").write_text(live_cop_cfg, encoding="utf-8")

        # Also a folder `wt_other` holding another worker's `report.json` even without `orc-other.json` in agystate.
        other_cfg = json.dumps({
            "name": "orc-other", "inbox": str(wt_other / "INBOX_orc-other.md"), "state": str(agystate),
        }) + "\n"
        (wt_other / ".agy-kit").mkdir()
        (wt_other / ".agy-kit" / ".gitignore").write_text("*\n", encoding="utf-8")
        (wt_other / ".agy-kit" / "report.json").write_text(other_cfg, encoding="utf-8")

        fake_herdr = self.root / "fake_herdr_share.py"
        fake_herdr.write_text(
            "import json, sys\n"
            "args = sys.argv[1:]\n"
            "if args[:2] == ['agent', 'get'] and args[2] == 'orc-live':\n"
            "    print(json.dumps({'result': {'agent': {'name': 'orc-live', 'agent': 'agy', 'agent_status': 'working', 'pane_id': 'w3:p1'}}}))\n"
            "elif args[:2] == ['agent', 'get']:\n"
            "    print(json.dumps({'error': {'code': 'agent_not_found', 'message': 'not found'}, 'id': 'cli:agent:get'}))\n"
            "elif args[:2] == ['worktree', 'open']:\n"
            "    print(json.dumps({'result': {'workspace': {'workspace_id': 'w9', 'worktree': {'is_linked_worktree': True}}, 'root_pane': {'pane_id': 'w9:p1'}}}))\n"
            "elif args[:2] == ['pane', 'run']:\n"
            "    print(json.dumps({'result': {'type': 'ok'}}))\n"
            "else:\n"
            "    print(json.dumps({'result': {'worktrees': []}}))\n",
            encoding="utf-8",
        )
        (self.root / "fake_cl_share.py").write_text(FAKE_CLAUDE, encoding="utf-8")
        cl_st = self.root / "cl_share.json"
        cl_st.write_text(json.dumps({"mode": "ok", "calls": [], "agents": []}), encoding="utf-8")
        brief_p = self.root / "b_share.md"
        brief_p.write_text("# Brief\n", encoding="utf-8")
        env = dict(self.env, HERDR_ENV="1",
                   BOARD_HERDR=f"{sys.executable} {fake_herdr}",
                   BOARD_CLAUDE=f"{sys.executable} {self.root / 'fake_cl_share.py'} {cl_st}",
                   BOARD_POLL="0.01")

        # 1) Launching Claude replacement for `orc-rep` with `--in wt_live` clears `orc-rep`'s own
        # record and `wt_rep/.agy-kit/report.json`, leaving `orc-live`'s files in `wt_live` untouched.
        self.run_board("launch", "orc-rep-2", "--row", "orc-rep", "--in", str(wt_live),
                       "--no-keepwarm", "--brief", str(brief_p), "--wait", "1", env=env)
        self.assertFalse((agystate / "orc-rep.json").exists())
        self.assertFalse((wt_rep / ".agy-kit" / "report.json").exists())
        self.assertEqual((wt_live / ".agy-kit" / "report.json").read_text(encoding="utf-8"), live_agy_cfg)
        self.assertEqual((wt_live / ".copilot-kit" / "report.json").read_text(encoding="utf-8"), live_cop_cfg)

        # 2) Same when `--in wt_other` has no record in agystate but `report.json` belongs to `orc-other`,
        # OR belongs to another board sharing `agystate` with the same row key (`orc-rep2`).
        other_board = self.root / "other_board_state"
        other_board.mkdir()
        same_key_other_board_cfg = json.dumps({
            "name": "orc-rep2",
            "inbox": str(other_board / "inbox" / "orc-rep2.md"),
            "address": str(other_board / "ADDRESS"),
            "state": str(agystate),
        }) + "\n"
        (wt_other / ".copilot-kit").mkdir()
        (wt_other / ".copilot-kit" / ".gitignore").write_text("*\n", encoding="utf-8")
        (wt_other / ".copilot-kit" / "report.json").write_text(same_key_other_board_cfg, encoding="utf-8")
        self.board_("row", "orc-rep2", "model=claude-opus-5-5",
                    "worktree=`.claude/worktrees/orc-rep`", "state=stopped")
        (agystate / "orc-rep2.json").write_text(json.dumps({
            "name": "orc-rep2", "row": "orc-rep2", "vendor": "agy",
            "worktree": str(wt_rep), "started": True, "started_at": 100.0,
        }), encoding="utf-8")
        cl_st.write_text(json.dumps({"mode": "ok", "calls": [], "agents": []}), encoding="utf-8")
        self.run_board("launch", "orc-rep2-2", "--row", "orc-rep2", "--in", str(wt_other),
                       "--no-keepwarm", "--brief", str(brief_p), "--wait", "1", env=env)
        self.assertFalse((agystate / "orc-rep2.json").exists())
        self.assertEqual((wt_other / ".agy-kit" / "report.json").read_text(encoding="utf-8"), other_cfg)
        self.assertEqual((wt_other / ".copilot-kit" / "report.json").read_text(encoding="utf-8"), same_key_other_board_cfg)

        # 3) A worktree literally named `.claude/worktrees/inbox` has `<wt>/INBOX_<row>.md`, which IS
        # recognized as belonging to this board's row and cleaned up on replacement Claude launch.
        wt_inbox = self.checkout / ".claude" / "worktrees" / "inbox"
        git(self.checkout, "worktree", "add", "-q", "-b", "worktree-inbox", str(wt_inbox))
        self.board_("row", "orc-inb", "model=claude-opus-5-5",
                    "worktree=`.claude/worktrees/inbox`", "state=stopped")
        (agystate / "orc-inb.json").write_text(json.dumps({
            "name": "orc-inb", "row": "orc-inb", "vendor": "agy",
            "worktree": str(wt_inbox), "started": True, "started_at": 100.0,
        }), encoding="utf-8")
        (wt_inbox / ".agy-kit").mkdir()
        (wt_inbox / ".agy-kit" / ".gitignore").write_text("*\n", encoding="utf-8")
        (wt_inbox / ".agy-kit" / "report.json").write_text(json.dumps({
            "name": "orc-inb",
            "inbox": str(wt_inbox / "INBOX_orc-inb.md"),
            "address": str(self.state / "ADDRESS"),
            "state": str(agystate),
        }) + "\n", encoding="utf-8")
        cl_st.write_text(json.dumps({"mode": "ok", "calls": [], "agents": []}), encoding="utf-8")
        self.run_board("launch", "orc-inb-2", "--row", "orc-inb", "--in", str(wt_inbox),
                       "--no-keepwarm", "--brief", str(brief_p), "--wait", "1", env=env)
        self.assertFalse((agystate / "orc-inb.json").exists())
        self.assertFalse((wt_inbox / ".agy-kit" / "report.json").exists())

    def test_claude_replacement_launch_checks_folder_and_restores_on_startup_oserror(self):
        import socket

        self._init_repo(self.checkout)
        local_p = self.state / "LOCAL.md"
        local_p.write_text(
            local_p.read_text(encoding="utf-8").replace(
                "- Node: nodeA", f"- Node: {socket.gethostname().split('.')[0]}"
            ),
            encoding="utf-8",
        )
        git(self.state, "commit", "-qam", "node")

        agystate = pathlib.Path(self.env["BOARD_AGY_STATE"])
        wt_rep = self.checkout / ".claude" / "worktrees" / "orc-rep"
        git(self.checkout, "worktree", "add", "-q", "-b", "worktree-orc-rep", str(wt_rep))
        self.board_("row", "orc-rep", "model=claude-opus-5-5",
                    "worktree=`.claude/worktrees/orc-rep`", "state=stopped")

        rec_p = agystate / "orc-rep.json"
        status_p = agystate / "orc-rep.status.json"
        rep_cfg_p = wt_rep / ".agy-kit" / "report.json"
        rec_bytes = (json.dumps({
            "name": "orc-rep", "row": "orc-rep", "vendor": "agy",
            "worktree": str(wt_rep), "started": True, "started_at": 100.0,
        }) + "\n").encode("utf-8")
        cfg_bytes = (json.dumps({
            "name": "orc-rep", "inbox": str(wt_rep / "INBOX_orc-rep.md"), "state": str(agystate),
        }) + "\n").encode("utf-8")
        rec_p.write_bytes(rec_bytes)
        status_p.write_text('{"agent_state": "idle"}\n', encoding="utf-8")
        (wt_rep / ".agy-kit").mkdir()
        (wt_rep / ".agy-kit" / ".gitignore").write_text("*\n", encoding="utf-8")
        rep_cfg_p.write_bytes(cfg_bytes)

        fake_herdr = self.root / "fake_herdr_oserr.py"
        fake_herdr.write_text(
            "import json, sys\n"
            "args = sys.argv[1:]\n"
            "if args[:2] == ['agent', 'get']:\n"
            "    print(json.dumps({'error': {'code': 'agent_not_found', 'message': 'not found'}, 'id': 'cli:agent:get'}))\n"
            "else:\n"
            "    print(json.dumps({'result': {'worktrees': []}}))\n",
            encoding="utf-8",
        )
        (self.root / "fake_cl_oserr.py").write_text(FAKE_CLAUDE, encoding="utf-8")
        cl_st = self.root / "cl_oserr.json"
        cl_st.write_text(json.dumps({"mode": "ok", "calls": [], "agents": []}), encoding="utf-8")
        brief_p = self.root / "b_oserr.md"
        brief_p.write_text("# Brief\n", encoding="utf-8")
        env = dict(self.env, HERDR_ENV="1",
                   BOARD_HERDR=f"{sys.executable} {fake_herdr}",
                   BOARD_CLAUDE=f"{sys.executable} {self.root / 'fake_cl_oserr.py'} {cl_st}",
                   BOARD_POLL="0.01")

        # 1) Nonexistent `--in` folder is caught before anything is removed (record, status, and report.json stay).
        missing_dir = self.root / "does_not_exist"
        r_miss = self.run_board("launch", "orc-rep-2", "--row", "orc-rep", "--in", str(missing_dir),
                                "--no-keepwarm", "--brief", str(brief_p), "--wait", "1", ok=False, env=env)
        self.assertNotIn("Traceback", r_miss.stderr)
        self.assertEqual(rec_p.read_bytes(), rec_bytes)
        self.assertTrue(status_p.is_file())
        self.assertEqual(rep_cfg_p.read_bytes(), cfg_bytes)

        # 2) Even if `start_in` exists at precheck and `subprocess.run` raises `OSError` when starting
        # Claude (`BOARD_CLAUDE` binary disappears after `agents --all --json`), the record and staged
        # `report.json` are restored cleanly with no traceback.
        vanish_bin = self.root / "vanish_claude.sh"
        vanish_bin.write_text(
            "#!/bin/sh\n"
            "if [ \"$1\" = \"agents\" ]; then\n"
            "  rm -f \"$0\"\n"
            "  echo '[]'\n"
            "  exit 0\n"
            "fi\n"
            "exit 1\n",
            encoding="utf-8",
        )
        vanish_bin.chmod(0o755)
        vanish_env = dict(env, BOARD_CLAUDE=str(vanish_bin))
        r_oserr = self.run_board("launch", "orc-rep-2", "--row", "orc-rep", "--in", str(wt_rep),
                                 "--no-keepwarm", "--brief", str(brief_p), "--wait", "1", ok=False, env=vanish_env)
        self.assertNotIn("Traceback", r_oserr.stderr)
        self.assertIn("The launch failed", r_oserr.stderr)
        self.assertEqual(rec_p.read_bytes(), rec_bytes)
        self.assertEqual(rep_cfg_p.read_bytes(), cfg_bytes)

        # 3) Unreadable socket directory (`socket_pids`) neither raises `PermissionError` nor loses restored state.
        kit_dir = pathlib.Path(__file__).resolve().parent.parent
        sys.path.insert(0, str(kit_dir))
        import board as board_mod
        from unittest import mock
        with mock.patch("os.listdir", side_effect=PermissionError(13, "Permission denied")):
            self.assertEqual(board_mod.socket_pids(), {})


if __name__ == "__main__":
    unittest.main()
