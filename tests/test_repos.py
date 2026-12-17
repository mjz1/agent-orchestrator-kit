"""Tests for a board over several repos: LOCAL.md's Repos table and GitHub organization line, the
Repo column, and refs ('#N' in the default repo, 'alpha#N' in another). No network: gh is a
stand-in that keeps a JSON file of GitHub per repo.

Run: python3 tests/test_repos.py   (or python3 -m unittest discover tests)
"""
import json
import pathlib
import re
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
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


if __name__ == "__main__":
    unittest.main()
