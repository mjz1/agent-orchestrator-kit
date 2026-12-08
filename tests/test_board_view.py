"""Tests for board_view.py: the view's lines, the scroll keys, plain output, and a run in a
pseudo-terminal. No network.

Run: python3 tests/test_board_view.py   (or python3 -m unittest discover tests)
"""
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest

KIT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KIT))
import board_view  # noqa: E402

BOARD = """# Board

## Waiting on owner

Next decision number: D3

| # | Session | Question | Asked |
|---|---|---|---|
| D1 | `orc-7` | Merge #70 now that the bot approved it, or wait for a person's review as well? A long question wraps onto further lines | 2026-11-25 12:00 |
| D2 | `orc-8` | Start the run \\| or not? | 2026-11-25 12:01 |

## Active

| Session | State | Waits on | Issues / PRs | Next action |
|---|---|---|---|---|
| `orc-8` | running | — | #8 | — |
| `orc-7` | blocked on the owner | owner: D1 | #7, PR #70 | relay the answer |

## Watching

| Item | Condition | Action when met | Added |
|---|---|---|---|
| #12 note | a reviewer replies | report it | 2026-11-16 |
"""


class TestRender(unittest.TestCase):
    def test_decisions_first_then_rows_then_watching(self):
        lines, kinds = board_view.render(BOARD, 60, done_count=3)
        text = "\n".join(lines)
        self.assertEqual(lines[0], "WAITING ON YOU (2)")
        self.assertEqual(kinds[0], "head")
        self.assertIn("  D1 orc-7: Merge #70 now that the bot approved it, or", text)
        self.assertTrue(all(len(l) <= 60 for l in lines), [l for l in lines if len(l) > 60])
        self.assertIn("D2 orc-8: Start the run | or not?", text)  # an escaped pipe
        a, w = lines.index("ACTIVE (2)"), lines.index("WATCHING (1)")
        self.assertLess(lines.index("ACTIVE (2)"), w)
        rows = lines[a + 1:w]
        self.assertTrue(rows[0].startswith("  7 "), rows)  # blocked before running
        self.assertIn("blocked", rows[0])
        self.assertIn("next: relay the answer", rows[1])
        self.assertTrue(rows[2].startswith("  8 ") and rows[2].endswith("#8"), rows)  # no next line
        self.assertIn("  #12 note: when a reviewer replies", lines)
        self.assertEqual(lines[-1], "done: 3 (DONE.md)")

    def test_scroll_keys_stay_in_range(self):
        total, height = 50, 10
        self.assertEqual(board_view.step(0, "j", total, height), 1)
        self.assertEqual(board_view.step(0, "up", total, height), 0)
        self.assertEqual(board_view.step(0, "npage", total, height), 9)
        self.assertEqual(board_view.step(5, "b", total, height), 0)
        self.assertEqual(board_view.step(3, "G", total, height), 40)
        self.assertEqual(board_view.step(40, "down", total, height), 40)
        self.assertEqual(board_view.step(40, "g", total, height), 0)
        self.assertEqual(board_view.step(0, "G", 5, height), 0)  # shorter than the pane


class TestRun(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.board = pathlib.Path(self.tmp.name) / "BOARD.md"
        self.board.write_text(BOARD)

    def tearDown(self):
        self.tmp.cleanup()

    def test_plain_when_piped(self):
        out = subprocess.run([sys.executable, str(KIT / "board_view.py"), "--board", str(self.board)],
                             stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout
        self.assertTrue(out.startswith("WAITING ON YOU (2)\n"))
        self.assertIn("WATCHING (1)", out)

    def test_scrolls_and_quits_in_a_terminal(self):
        import pty
        pid, fd = pty.fork()
        if pid == 0:
            os.environ.update(TERM="xterm", LINES="8", COLUMNS="60")
            os.execv(sys.executable, [sys.executable, str(KIT / "board_view.py"), "--board", str(self.board)])
        seen = b""

        def read_for(seconds):
            nonlocal seen
            end = time.time() + seconds
            while time.time() < end:
                import select
                if select.select([fd], [], [], 0.1)[0]:
                    try:
                        seen += os.read(fd, 65536)
                    except OSError:
                        return
        read_for(1.5)
        self.assertIn(b"WAITING ON YOU", seen)
        os.write(fd, b"G")
        read_for(1.0)
        self.assertIn(b"WATCHING", seen)
        self.assertNotIn(b"#999", seen)
        read_for(1.5)
        before = len(seen)  # an unchanged board redraws nothing
        self.board.write_text(BOARD + "| #999 new item | a reply | tell | 2026-11-25 |\n")
        read_for(2.0)
        self.assertGreater(len(seen), before)  # reloaded and redrawn without a key
        os.write(fd, b"G")
        read_for(1.0)
        self.assertIn(b"#999 new item", seen)
        os.write(fd, b"q")
        read_for(1.0)
        _, status = os.waitpid(pid, 0)
        self.assertEqual(os.WEXITSTATUS(status), 0)


if __name__ == "__main__":
    unittest.main()
