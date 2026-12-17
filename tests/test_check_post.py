"""Tests for check_post.py. Run: python3 tests/test_check_post.py"""
import pathlib
import subprocess
import sys
import tempfile
import os
import unittest

KIT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(KIT))
import runtime_state  # noqa: E402,F401
import check_post  # noqa: E402

GOOD = """## Summary

Adds a check for empty inputs. Nothing else changes.

<!-- template hint, not shown -->

## How verified

Ran the tests.

<details><summary>Evidence</summary>

""" + "word " * 500 + """
<details>nested</details> still inside
</details>
"""


class TestCheck(unittest.TestCase):
    def test_good_body_passes(self):
        failures, n = check_post.check(GOOD, title="Parser: reject empty input files", kind="pr")
        self.assertEqual(failures, [])
        self.assertEqual(n, 15)

    def test_each_rule(self):
        text = "Intro first.\n\n## Summary\n\nSee /shared/x and /tmp/y.\n\n" + "w " * 300 + \
               "\n\nGenerated with [Claude Code](https://claude.com)\n"
        home = os.path.expanduser("~")
        failures, _ = check_post.check(text, title="t" * 61 + " " + home + "/notes", kind="issue",
                                       paths=["/shared/"])
        joined = "\n".join(failures)
        self.assertIn("311 words outside <details>; aim for at most 250", joined)
        self.assertIn(f"title is {68 + len(home)} characters; the limit is 60", joined)
        mine = [x.rstrip("/") for x in check_post.path_prefixes() if home.startswith(x.rstrip("/"))][0]
        self.assertIn("title has a machine path (" + mine + ")", joined)
        self.assertIn("text has a machine path (/shared)", joined)
        self.assertIn("text has a machine path (/tmp)", joined)
        self.assertIn("generated-by footer", joined)
        self.assertIn("opens with '## Summary'", joined)

    def test_a_prefix_counts_only_at_the_start_of_a_path(self):
        pattern = check_post.path_pattern(["/users/", "/tmp/"])
        for clean in ("GET /users now loads", "see https://example.com/users/x", "src/users/index.ts",
                      "app/tmp/cache.py", "~/tmp/x", "the /tmp folder"):
            self.assertEqual(pattern.findall(clean), [], clean)
        for path in ("/users/u/x", "see /tmp/run.log", "(/users/u)", "`/tmp/x`"):
            self.assertTrue(pattern.findall(path), path)

    def test_the_opening_heading_is_a_setting(self):
        body = "## Description\n\nFixes the parser.\n"
        self.assertIn("opens with '## Summary'", "\n".join(check_post.check(body, kind="pr")[0]))
        self.assertEqual(check_post.check(body, kind="pr", heading="## Description")[0], [])
        self.assertEqual(check_post.check(body, kind="pr", heading="")[0], [])

    def test_default_aims_under_the_hard_limit(self):
        body = "## Summary\n\n" + "word " * 259  # 260 words ("##" is not one): under 300, over 250
        failures, n = check_post.check(body, kind="pr")
        self.assertEqual(n, 260)
        self.assertEqual(len(failures), 1)
        self.assertIn("260 words outside <details>; aim for at most 250. Tighten: do not trim to "
                      "the limit", failures[0])
        self.assertEqual(check_post.check(body, kind="pr", max_words=300)[0], [])
        self.assertEqual(check_post.check("## Summary\n\n" + "word " * 248, kind="pr")[0], [])
        over = check_post.check(body + "word " * 41, kind="pr", max_words=300)[0]
        self.assertEqual(over, ["301 words outside <details>; the limit is 300. Move evidence into "
                                "<details> or cut."])

    def test_comment_needs_no_summary_heading(self):
        self.assertEqual(check_post.check("Thanks, fixed in abc1234.", kind="comment")[0], [])

    def test_cli_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            f = pathlib.Path(d) / "body.md"
            f.write_text(GOOD)
            run = lambda *a: subprocess.run([sys.executable, str(KIT / "check_post.py"), str(f)] + list(a),
                                            stdout=subprocess.PIPE, universal_newlines=True)
            ok = run("--kind", "pr", "--title", "Short title")
            self.assertEqual(ok.returncode, 0)
            self.assertIn("ok: 15 words", ok.stdout)
            f2 = pathlib.Path(d) / "long.md"
            f2.write_text("## Summary\n\n" + "word " * 258)
            long = subprocess.run([sys.executable, str(KIT / "check_post.py"), str(f2)],
                                  stdout=subprocess.PIPE, universal_newlines=True)
            self.assertEqual(long.returncode, 1)
            self.assertIn("aim for at most 250", long.stdout)
            hard = subprocess.run([sys.executable, str(KIT / "check_post.py"), str(f2), "--max-words", "300"],
                                  stdout=subprocess.PIPE, universal_newlines=True)
            self.assertEqual(hard.returncode, 0, hard.stdout)
            bad = run("--max-words", "5")
            self.assertEqual(bad.returncode, 1)
            self.assertIn("15 words outside <details>; the limit is 5", bad.stdout)


if __name__ == "__main__":
    unittest.main()
