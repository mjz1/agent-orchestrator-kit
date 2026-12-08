"""Tests that the kit's documents agree with each other. Run: python3 tests/test_docs.py"""
import pathlib
import re
import unittest

KIT = pathlib.Path(__file__).resolve().parent.parent


def read(name):
    return (KIT / name).read_text()


def flat(name):
    """NAME's text with every run of whitespace made one space, so a phrase may wrap."""
    return " ".join(read(name).split())


class TestTested(unittest.TestCase):
    def test_every_pointer_names_a_section_of_tested_md(self):
        sections = set(re.findall(r"^## (.+)$", read("TESTED.md"), re.M))
        pointers = re.findall(r"`TESTED\.md`, ([A-Z][a-z-]+(?: `?[A-Za-z]+`?)*)", read("COMMANDS.md"))
        self.assertTrue(pointers)
        for p in pointers:
            self.assertIn(p, sections)
        # Each section is pointed at, and is one of COMMANDS.md's own sections.
        commands = set(re.findall(r"^## (.+)$", read("COMMANDS.md"), re.M))
        self.assertEqual(sections, set(pointers))
        self.assertLessEqual(sections, commands)


class TestResultField(unittest.TestCase):
    def test_brief_template_charter_and_board_template_agree(self):
        brief, charter, board = flat("BRIEF_TEMPLATE.md"), flat("CHARTER.md"), flat("BOARD.template.md")
        self.assertIn("- **How the result reaches the owner**:", brief)
        for answer in ("attach", "files plus a decision row", "post pre-approved"):
            self.assertIn(answer, brief)
            self.assertIn(answer, charter)
        for word in ("`result: attach`", "`result: files`", "`result: post`"):
            self.assertIn(word, charter)
            self.assertIn(word, board)
        self.assertIn('"How the result reaches the owner"', charter)
        self.assertIn("relayed word for word", brief)
        rules = flat("RULES.md")
        self.assertIn("When your own permission check refuses a relayed go, report `BLOCKED`", rules)
        self.assertIn("relayed word for word, is a go for the worker; the default is yes", charter)


class TestParts(unittest.TestCase):
    def test_rules_template_and_charter_say_inbox_per_part(self):
        rules = flat("RULES.md")
        self.assertIn("Do not message per part", rules)
        self.assertIn("only when the owner must act, when you are blocked, and when you are done", rules)
        self.assertIn("message only when the owner must act, you are blocked, or you are done",
                      flat("BRIEF_TEMPLATE.md"))
        self.assertIn("do not ask it for a message per part", flat("CHARTER.md"))


class TestAfterTheResult(unittest.TestCase):
    def test_charter_says_a_command_happened_only_after_its_result(self):
        self.assertIn("that a command happened (a stop, a merge, a post) only after reading its result",
                      flat("CHARTER.md"))


class TestDifferentReading(unittest.TestCase):
    def test_rules_and_charter_ask_for_a_different_reading(self):
        self.assertIn("use a different reading than the one the claim rests on, and say which", flat("RULES.md"))
        self.assertIn("use a different reading than the one it used, and say which", flat("CHARTER.md"))


class TestNoWakeAtAStart(unittest.TestCase):
    def test_skill_and_charter_mark_rows_stopped_and_wake_on_work(self):
        # After a machine move no row needs a wake at the start.
        skill, charter = flat("skill/SKILL.template.md"), flat("CHARTER.md")
        for text in (skill, charter):
            self.assertNotIn("wake the workers the board still needs", text)
            self.assertNotIn("wake only the ones the board still needs", text)
        self.assertIn("Wake no worker at the start: a row is woken when work arrives for it or the owner "
                      "is about to attach.", skill)
        self.assertIn("Set each row whose session ran on the old node to `stopped (node <old node>)`.", charter)
        self.assertIn("Stop each stale entry `board.py alive` prints", charter)
        self.assertIn("Wake a row (`board.py wake <name>`) when work arrives for it or the owner is about "
                      "to attach to it, not before.", charter)


class TestSetupGuide(unittest.TestCase):
    def test_every_local_md_key_board_py_reads_is_in_the_guide(self):
        code = read("board.py")
        keys = set(re.findall(r'local_value\(board, "([^"]+)"', code))
        keys |= set(re.findall(r'^(?:EARLIER|ACCOUNTS) = "([^"]+)"', code, re.M))
        keys.discard("Earlier Claude config folders")  # written by `account switch`, never by hand
        self.assertIn("Main checkout", keys)
        guide = read("SETUP.md")
        for key in sorted(keys):
            self.assertIn(f"`- {key}", guide, key)


if __name__ == "__main__":
    unittest.main()
