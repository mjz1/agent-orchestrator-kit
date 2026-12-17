"""Tests for briefs outside the default repo: BRIEF_RULES.md's "## Default repo only" sections, the
{repo}, {repo_github} and {repo_checkout} placeholders, and the kit's RULES.md and
BRIEF_TEMPLATE.md sections for work in any repo. No network: gh is the stand-in of test_repos.

Run: python3 tests/test_rules.py   (or python3 -m unittest discover tests)
"""
import pathlib
import re
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import runtime_state  # noqa: E402,F401
from test_board import BRIEF_LOCAL, KIT, git  # noqa: E402
from test_repos import ReposCase  # noqa: E402

# Two "Default repo only" sections in the middle, each closed by the next heading, so a brief for the
# default repo keeps every rule in its place.
RULES = """# Brief rules

Copied into every brief. A rule for the default repo alone goes under "## Default repo only".

- Briefs also carry: shell: `rm` is aliased; use `\\rm -f`.

## Default repo only

- Briefs also carry: after opening a PR, request a review from the bot,
  then a person.

## Every repo

- Briefs also carry: every post gets a readability pass.
- review cadence:
  | Push | Claude | agy |
  |---|---|---|
  | First | yes | yes |

## Default repo only

- Briefs also carry (synthetic example rule D): a report follows the site's style.

## Every repo

- Briefs also carry: a job that writes into the tree sets `umask 002` first.
"""

ALL_RULES = """  - shell: `rm` is aliased; use `\\rm -f`.
  - after opening a PR, request a review from the bot,
    then a person.
  - every post gets a readability pass.
  - review cadence:
    | Push | Claude | agy |
    |---|---|---|
    | First | yes | yes |
  - (synthetic example rule D): a report follows the site's style.
  - a job that writes into the tree sets `umask 002` first."""

EVERY_REPO_RULES = """  - shell: `rm` is aliased; use `\\rm -f`.
  - every post gets a readability pass.
  - review cadence:
    | Push | Claude | agy |
    |---|---|---|
    | First | yes | yes |
  - a job that writes into the tree sets `umask 002` first."""

DRAFT = ("# Brief: {name}\n\n- **Repo**: {repo} ({repo_github}) at `{repo_checkout}`.\n"
         "- **Owner's rules**:\n{owner_rules}\n- **For this worker only**: none\n")


class RulesCase(ReposCase):
    def setUp(self):
        super().setUp()
        with (self.state / "LOCAL.md").open("a") as fh:
            fh.write(BRIEF_LOCAL)
        git(self.state, "commit", "-qam", "brief values")
        self.project = self.root / "project"
        self.draft = self.root / "draft.md"
        self.draft.write_text(DRAFT)

    def rules_file(self, text=RULES):
        (self.state / "BRIEF_RULES.md").write_text(text)

    def brief(self, name, draft=None, ok=True):
        return self.board_("brief", name, "--from", str(draft or self.draft), ok=ok)

    @staticmethod
    def owner_rules(out):
        return out.split("- **Owner's rules**:\n")[1].split("\n- **For this worker only**")[0]


class TestDefaultRepoOnly(RulesCase):
    def test_default_repo_keeps_every_rule_in_place(self):
        self.rules_file()
        self.board_("row", "orc-7-cld", "kind=issue-bound")
        out = self.brief("orc-7-cld").stdout
        self.assertEqual(self.owner_rules(out), ALL_RULES)
        self.assertIn(f"- **Repo**: mainrepo (acme/mainrepo) at `{self.checkout}`.\n", out)

    def test_headings_change_nothing_for_the_default_repo(self):
        # The same rules without any heading give the same brief: the sections are invisible there.
        self.board_("row", "orc-7-cld", "kind=issue-bound")
        self.rules_file()
        with_sections = self.brief("orc-7-cld").stdout
        self.rules_file("\n".join(l for l in RULES.splitlines() if not l.startswith("## ")) + "\n")
        self.assertEqual(self.brief("orc-7-cld").stdout, with_sections)

    def test_a_repo_cell_naming_the_default_keeps_them(self):
        self.rules_file()
        self.board_("row", "orc-8-cld", "repo=mainrepo")
        self.assertEqual(self.owner_rules(self.brief("orc-8-cld").stdout), ALL_RULES)

    def test_another_repo_leaves_default_repo_only_out(self):
        self.rules_file()
        self.board_("row", "alpha-orc-3-cld", "kind=issue-bound", "repo=alpha")
        self.board_("row", "alpha-tools-orc-4-cld", "repo=alpha-tools")
        out = self.brief("alpha-orc-3-cld").stdout
        self.assertEqual(self.owner_rules(out), EVERY_REPO_RULES)
        self.assertIn(f"- **Repo**: alpha (acme/alpha) at `{self.project / 'alpha'}`.\n", out)
        out = self.brief("alpha-tools-orc-4-cld").stdout
        self.assertEqual(self.owner_rules(out), EVERY_REPO_RULES)
        self.assertIn(f"- **Repo**: alpha-tools (acme/alpha-tools) at `{self.project / 'alpha-tools'}`.\n", out)

    def test_a_replacement_session_reads_its_rows_repo(self):
        self.rules_file()
        self.board_("row", "alpha-orc-3-cld", "repo=alpha")
        self.assertIn("- **Repo**: alpha (", self.brief("alpha-orc-3-cld-2").stdout)

    def test_only_the_exact_heading_starts_a_section(self):
        self.rules_file("- one\n\n## Default repo only, for now\n\n- two\n\n## default repo ONLY\n\n- three\n")
        self.board_("row", "alpha-orc-3-cld", "repo=alpha")
        self.assertEqual(self.owner_rules(self.brief("alpha-orc-3-cld").stdout), "  - one\n  - two")

    def test_only_a_level_two_heading_ends_a_section(self):
        self.rules_file("- one\n\n## Default repo only\n\n### the bot\n\n- two\n\n# Again\n\n- three\n\n"
                        "## Every repo\n\n- four\n")
        self.board_("row", "alpha-orc-3-cld", "repo=alpha")
        self.assertEqual(self.owner_rules(self.brief("alpha-orc-3-cld").stdout), "  - one\n  - four")

    def test_a_near_miss_heading_is_warned_of_and_kept(self):
        self.board_("row", "alpha-orc-3-cld", "repo=alpha")
        for heading in ("## Default-repo-only", "### Default repo only", "## Default repo only, for now", "##Default repo only"):
            self.rules_file(f"- one\n\n{heading}\n\n- two\n")
            r = self.brief("alpha-orc-3-cld")
            self.assertEqual(self.owner_rules(r.stdout), "  - one\n  - two")
            self.assertIn(f"BRIEF_RULES.md: '{heading}' is not '## Default repo only', so its rules go into "
                          "every brief.", r.stderr)
        self.rules_file("- one\n\n## Default repo only\n\n- two\n\n## Every repo\n")
        self.assertNotIn("is not '## Default repo only'", self.brief("alpha-orc-3-cld").stderr)

    def test_a_section_running_to_the_end_of_the_file(self):
        self.rules_file("- one\n\n## Default repo only\n\n- two\n  more of two\n")
        self.board_("row", "alpha-orc-3-cld", "repo=alpha")
        self.assertEqual(self.owner_rules(self.brief("alpha-orc-3-cld").stdout), "  - one")
        self.rules_file("## Default repo only\n\n- two\n")
        self.assertEqual(self.owner_rules(self.brief("alpha-orc-3-cld").stdout), "  - none")

    def test_local_md_notes_are_read_as_before_for_any_repo(self):
        # No BRIEF_RULES.md: LOCAL.md's "Briefs also carry" notes have no sections, so every repo
        # gets all of them, as before.
        self.board_("row", "alpha-orc-3-cld", "repo=alpha")
        self.assertEqual(self.owner_rules(self.brief("alpha-orc-3-cld").stdout), (
            "  - shell: `rm` is aliased; use `\\rm -f`.\n"
            "  - (synthetic example rule A): every post gets a pass\n"
            "    first (plain sentences); editing it is approved.\n"
            "  - (synthetic example rule B): a write into the tree\n"
            "    is approved in your own session."))


class TestRepoValues(RulesCase):
    def test_no_row_means_the_default_repo(self):
        out = self.brief("orc-new-cld").stdout
        self.assertIn(f"- **Repo**: mainrepo (acme/mainrepo) at `{self.checkout}`.\n", out)

    def test_a_repo_cell_the_table_does_not_know_is_refused(self):
        self.board_("row", "alpha-orc-3-cld", "repo=alpha")
        board = self.state / "BOARD.md"
        board.write_text(board.read_text().replace("| alpha |", "| gamma |"))
        r = self.brief("alpha-orc-3-cld", ok=False)
        self.assertIn("alpha-orc-3-cld's Repo cell: No repo named 'gamma'", r.stderr)
        self.assertEqual(r.stdout, "")

    def test_an_empty_checkout_is_refused_only_when_used(self):
        local = self.state / "LOCAL.md"
        local.write_text(re.sub(r"\| alpha \| `[^`]*` \|", "| alpha |  |", local.read_text()))
        self.board_("row", "alpha-orc-3-cld", "repo=alpha")
        r = self.brief("alpha-orc-3-cld", ok=False)
        self.assertIn("LOCAL.md gives no value for: {repo_checkout} (repo alpha: its row in the "
                      "Repos table).", r.stderr)
        self.draft.write_text("# Brief: {name} in {repo}\n")
        self.assertEqual(self.brief("alpha-orc-3-cld").stdout, "# Brief: alpha-orc-3-cld in alpha\n")

    def test_an_empty_github_cell_with_no_organization_has_no_repo_github(self):
        local = self.state / "LOCAL.md"
        local.write_text(local.read_text().replace("- GitHub organization: acme\n", ""))
        self.board_("row", "alpha-orc-3-cld", "repo=alpha")
        r = self.brief("alpha-orc-3-cld", ok=False)
        self.assertIn("LOCAL.md gives no value for: {repo_github} (repo alpha: its row in the Repos "
                      "table).", r.stderr)
        r = self.brief("alpha-orc-3-cld", draft=KIT / "BRIEF_TEMPLATE.md")  # the template needs none
        self.assertNotRegex(r.stdout, r"\{[a-z_]+\}")

    def test_the_kit_template_expands_fully_in_another_repo(self):
        self.rules_file()
        self.board_("row", "alpha-orc-3-cld", "repo=alpha")
        r = self.brief("alpha-orc-3-cld", draft=KIT / "BRIEF_TEMPLATE.md")
        self.assertNotRegex(r.stdout, r"\{[a-z_]+\}")
        self.assertNotIn("left as written", r.stderr)  # (LOCAL.md's leftover notes are warned of)
        self.assertIn(f"- **Repo**: `alpha`, checkout `{self.project / 'alpha'}`. Read its agent file",
                      r.stdout)
        self.assertIn("this is not the default repo (`BRIEF_RULES.md`'s \"## Default repo only\" rules are left out",
                      r.stdout)
        self.assertNotIn("request a review from the bot", r.stdout)

    def test_the_kit_template_in_the_default_repo_says_the_default_section_applies(self):
        self.board_("row", "orc-7-cld", "kind=issue-bound")
        out = self.brief("orc-7-cld", draft=KIT / "BRIEF_TEMPLATE.md").stdout
        self.assertIn("this is the default repo (`BRIEF_RULES.md`'s \"## Default repo only\" rules apply here)", out)

    def test_a_repo_cell_with_no_table_is_refused(self):
        self.board_("row", "alpha-orc-3-cld", "repo=alpha")
        local = self.state / "LOCAL.md"
        local.write_text(local.read_text().split("## Repos")[0] + "## Briefs also carry\n")
        r = self.brief("alpha-orc-3-cld", ok=False)
        self.assertIn("alpha-orc-3-cld's Repo cell is 'alpha', but LOCAL.md has no Repos table.", r.stderr)


class TestRepoValuesNoTable(RulesCase):
    """No Repos table: the default repo is the checkout line's folder, and the Default repo only
    sections stay in, as every row is in it."""
    TABLE = False

    def test_default_values_and_every_rule(self):
        self.rules_file()
        self.board_("row", "orc-7-cld", "kind=issue-bound")
        self.draft.write_text("{repo} at `{repo_checkout}`\n- **Owner's rules**:\n{owner_rules}\n"
                              "- **For this worker only**: none\n")
        out = self.brief("orc-7-cld").stdout
        self.assertTrue(out.startswith(f"mainrepo at `{self.checkout}`\n"), out[:120])
        self.assertEqual(self.owner_rules(out), ALL_RULES)

    def test_repo_github_has_no_value(self):
        r = self.brief("orc-7-cld", ok=False)
        self.assertIn("LOCAL.md gives no value for: {repo_github} (repo mainrepo: no Repos table to "
                      "give it).", r.stderr)

    def test_a_checkout_not_named_mainrepo_is_still_the_default(self):
        local = self.state / "LOCAL.md"
        other = self.root / "project" / "atlas-main"
        other.mkdir()
        local.write_text(local.read_text().replace(f"`{self.checkout}`", f"`{other}`"))
        self.rules_file()
        out = self.brief("orc-7-cld", draft=KIT / "BRIEF_TEMPLATE.md").stdout
        self.assertIn(f"- **Repo**: `atlas-main`, checkout `{other}`.", out)
        self.assertIn("this is the default repo (`BRIEF_RULES.md`'s \"## Default repo only\" rules apply here)", out)
        self.assertIn("request a review from the bot", out)

    def test_the_kit_template_expands_fully(self):
        r = self.brief("orc-7-cld", draft=KIT / "BRIEF_TEMPLATE.md")
        self.assertNotRegex(r.stdout, r"\{[a-z_]+\}")
        self.assertNotIn("left as written", r.stderr)


class TestKitDocs(unittest.TestCase):
    def test_rules_are_project_neutral(self):
        rules = " ".join((KIT / "RULES.md").read_text().split())
        for text in ("CLAUDE.md", "AGENTS.md", "no machine paths", "## Summary",
                     "Answer review findings on your own branch"):
            self.assertIn(text, rules)

    def test_template_points_at_the_repos_agent_file(self):
        template = (KIT / "BRIEF_TEMPLATE.md").read_text()
        self.assertIn("- **Repo**: `{repo}`, checkout `{repo_checkout}`. Read its agent file first, when it has one", template)
        self.assertIn("{repo_rules}", template)
        self.assertNotIn("{repo_github}", template)


if __name__ == "__main__":
    unittest.main()
