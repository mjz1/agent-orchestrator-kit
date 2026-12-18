"""Tests for board_view.py: rendering, links, per-row worktree repos, usage footer,
scroll keys, Unicode/control-char safety, LC_ALL=C UTF-8, plain/colour/NO_COLOR CLI output,
and PTY interactive runs. No network.

Run: python3 tests/test_board_view.py   (or python3 -m unittest discover tests)
"""
import datetime
import json
import os
import pathlib
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest

KIT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(KIT))
import runtime_state  # noqa: E402,F401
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
| `orc-7` | blocked on the owner | owner: D1 | #7, PR #70 | relay his answer |

## Watching

| Item | Condition | Action when met | Added |
|---|---|---|---|
| #12 note | a reviewer replies | report it | 2026-11-16 |
"""

RICH_BOARD = """# Board

## Waiting on owner

Next decision number: D3

| # | Session | Question | Asked |
|---|---|---|---|
| D1 | `orc-10-cld` | Merge PR #412 now or wait? | 2026-12-10 07:00 |
| D2 | `orc-20-agy` | Run array \\| or smoke test? | 2026-12-09 10:00 |

## Active

| Session | Kind | Model / effort | Worktree / branch | Issues / PRs | Handoff | State | Waits on | In contact with | Jobs (ID, output) | Next action | Session id | PRs owned |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `orc-10-cld` | issue-bound | Opus / high | `.claude/worktrees/10`; `fix/a` | #10, PR #412 | active/a.md | waiting-merge since 2026-12-10 07:00 | owner: D1 | — | — | Merge #412 | id-10 | #412 open head abc1234 approved bot1 |
| `orc-20-agy` | issue-bound | agy gemini-4-neon xhigh | `.claude/worktrees/20`; `feat/b` | #20, PR #419 | active/b.md | blocked since 2026-12-09 10:00; past 400k | owner: D2 | — | — | Relay D2 (435k tokens) | id-20 | #419 draft head def5678 |
| `orc-30-cld` | issue-bound | Opus / medium | `.claude/worktrees/30`; `fix/c` | #30, PR #421 | none | blocked since 2026-12-09 16:00 | upstream #408 | — | — | Rebase after #408 | id-30 | #421 open head 111222a failing |
| `orc-40-agy` | issue-bound | agy gemini-4-neon high | `.claude/worktrees/40`; `fix/d` | #40, PR #415 | none | waiting-review since 2026-12-09 18:00 | reviewer1 | — | — | Address comments | id-40 | #415 open head 333444b changes requested reviewer1 |
| `orc-50` | issue-bound | Opus / medium | `.claude/worktrees/50`; `feat/e` | #50, PR #434 | none | running since 2026-12-10 09:20; 418k ctx | Slurm job 9181990 | — | slurm 9181990 -> out.log | Inspect peak mem | id-50 | #434 open head 555666c |
| `orc-60-cld` | issue-bound | Opus / medium | `.claude/worktrees/60`; `old/f` | #60, PR #399 | active/f.md | stopped (node a; 2026-12-07 10:00) | reviewer2 | — | — | Wake later | id-60 | #399 open head 777888d |
| `orc-70-agy` | issue-bound | agy gemini-4-neon xhigh | `.claude/worktrees/70`; `old/g` | #70, PR #408 | active/g.md | stopped (2026-12-08 10:00) | owner merge of #408 | — | — | Retire after merge | id-70 | #407 merged; #408 open head 999000e approved bot1 |

## Watching

| Item | Condition | Action when met | Added |
|---|---|---|---|
| PR #408 merge | PR #408 merges | wake 30-cld | 2026-12-08 |
"""


class TestRender(unittest.TestCase):
    def setUp(self):
        self.now = datetime.datetime(2026, 12, 10, 10, 0)

    def test_decisions_first_then_state_groups_then_watching(self):
        lines, kinds = board_view.render(BOARD, 60, done_count=3)
        text = "\n".join(lines)
        self.assertEqual(lines[0], "▾ WAITING ON YOU (2)")
        self.assertEqual(kinds[0], "head")
        self.assertIn("D1  7", text)
        self.assertIn("Merge #70 now that the bot approved it", text)
        self.assertTrue(all(board_view.str_width(l) <= 60 for l in lines))
        self.assertIn("Start the run | or not?", text)  # escaped pipe
        b_idx = lines.index("▾ Blocked (1)")
        r_idx = lines.index("▾ Running (1)")
        w_idx = lines.index("▾ WATCHING (1)")
        self.assertLess(b_idx, r_idx)
        self.assertLess(r_idx, w_idx)
        self.assertIn("next: relay his answer", lines[b_idx + 2])
        self.assertIn("#8", lines[r_idx + 1])
        self.assertIn("#12 note", text)
        self.assertEqual(lines[-1], "done: 3 (DONE.md)")

    def test_scroll_keys_stay_in_range_and_section_wrap(self):
        total, height = 50, 10
        self.assertEqual(board_view.step(0, "j", total, height), 1)
        self.assertEqual(board_view.step(0, "up", total, height), 0)
        self.assertEqual(board_view.step(0, "npage", total, height), 9)
        self.assertEqual(board_view.step(5, "b", total, height), 0)
        self.assertEqual(board_view.step(3, "G", total, height), 40)
        self.assertEqual(board_view.step(40, "down", total, height), 40)
        self.assertEqual(board_view.step(40, "g", total, height), 0)
        self.assertEqual(board_view.step(0, "G", 5, height), 0)
        entries = board_view.render_entries(RICH_BOARD, 62, now=self.now)
        max_top = max(0, len(entries) - 10)
        # Jumping past max_top wraps back to section 0 instead of stalling at bottom
        self.assertEqual(board_view.jump_section(max_top, entries, +1, max_top=max_top), 0)

    def test_rich_board_fits_tiny_narrow_and_wide_without_dashboard_clutter(self):
        for width in (15, 25, 40, 62, 115):
            entries = board_view.render_entries(RICH_BOARD, width, done_count=4, now=self.now)
            plain_lines = [board_view.spans_plain(e["spans"]) for e in entries]
            over = [l for l in plain_lines if board_view.str_width(l) > width]
            self.assertEqual(over, [], "width=%d" % width)
        entries = board_view.render_entries(RICH_BOARD, 90, now=self.now)
        text = "\n".join(board_view.spans_plain(e["spans"]) for e in entries)
        for heading in ("WAITING ON YOU (2)", "Blocked (2)", "Waiting to merge (1)",
                        "Waiting on review (1)", "Running (1)", "Stopped (2)", "WATCHING (1)"):
            self.assertIn(heading, text)
        for noisy in ("────", "×", "↑", "◎", "▶", "◈", "BLK", "MRG", "REV"):
            self.assertNotIn(noisy, text)
        self.assertIn("[435k]", text)
        self.assertIn("[418k]", text)
        self.assertIn("#412 approved", text)
        self.assertIn("#421 failing", text)
        self.assertIn("#415 changes req", text)
        self.assertNotIn("job 9181990  Slurm job 9181990", text)

    def test_ages_advance_when_clock_advances(self):
        t0 = datetime.datetime(2026, 12, 10, 10, 0)
        t1 = datetime.datetime(2026, 12, 10, 10, 25)
        txt0 = "\n".join(board_view.spans_plain(e["spans"]) for e in board_view.render_entries(RICH_BOARD, 80, now=t0))
        txt1 = "\n".join(board_view.spans_plain(e["spans"]) for e in board_view.render_entries(RICH_BOARD, 80, now=t1))
        self.assertIn("50  40m", txt0)
        self.assertIn("50  1h", txt1)

    def test_clipped_link_drops_url_and_hyphens_do_not_split_repo_refs(self):
        board = (
            "# Board\n\n## Waiting on owner\n\n"
            "| # | Session | Question | Asked |\n|---|---|---|---|\n"
            "| D1 | `orc-1` | Please inspect my-cool-org/my-repo#98765 today | 2026-12-10 09:00 |\n\n"
            "## Active\n\n"
            "| Session | State | Waits on | Next action |\n|---|---|---|---|\n"
            "| `orc-1` | running | a long waiting reason ending in #12345 | — |\n\n"
            "## Watching\n\n| Item | Condition |\n|---|---|\n"
        )
        # Clip right through #12345 at width 42 -> must NOT emit OSC 8 for #123!
        entries = board_view.render_entries(
            board, 42, now=self.now, default_repo_url="https://github.com/acme/atlas"
        )
        ansi = "\n".join(board_view.spans_to_ansi(e["spans"], use_color=True, use_links=True) for e in entries)
        self.assertNotIn("/issues/123\033\\", ansi)
        self.assertNotIn("/issues/1234\033\\", ansi)
        # Decision wrap must keep my-cool-org/my-repo#98765 intact on one line (not split at hyphen!)
        self.assertIn("my-cool-org/my-repo#98765", "\n".join(board_view.spans_plain(e["spans"]) for e in entries))
        self.assertIn("https://github.com/my-cool-org/my-repo/issues/98765", ansi)
        # Even in a 40-col pane where prefix + 18 <= 40 leaves only ~21 cols on line 1,
        # break_long_words=False keeps my-cool-org/my-repo#98765 unbroken (never split to #987 + 65!).
        narrow_dec = (
            "# Board\n\n## Waiting on owner\n\n"
            "| # | Session | Question | Asked |\n|---|---|---|---|\n"
            "| D1 | `orc-10-cld` | Check my-cool-org/my-repo#98765 | 2026-12-10 09:00 |\n\n"
            "## Active\n\n| Session | State |\n|---|---|\n\n"
            "## Watching\n\n| Item | Condition |\n|---|---|\n"
        )
        e40 = board_view.render_entries(
            narrow_dec, 40, now=self.now, default_repo_url="https://github.com/acme/atlas"
        )
        a40 = "\n".join(board_view.spans_to_ansi(e["spans"], use_color=True, use_links=True) for e in e40)
        self.assertNotIn("/issues/987\033\\", a40)
        self.assertIn("https://github.com/my-cool-org/my-repo/issues/98765", a40)

    def test_control_chars_stripped_and_wide_unicode_fits_columns(self):
        dirty_board = (
            "# Board\n\n## Waiting on owner\n\n"
            "| # | Session | Question | Asked |\n|---|---|---|---|\n"
            "| D1 | `orc-1` | Bad \x1b[31mesc\x07 and 漢字漢字漢字漢字漢字漢字 | 2026-12-10 09:00 |\n\n"
            "## Active\n\n| Session | State | Waits on |\n|---|---|---|\n"
            "| `orc-1` | running | 🚀🚀🚀🚀🚀🚀🚀🚀🚀🚀 |\n\n"
            "## Watching\n\n| Item | Condition |\n|---|---|\n"
        )
        entries = board_view.render_entries(dirty_board, 32, now=self.now)
        for e in entries:
            s = board_view.spans_plain(e["spans"])
            self.assertNotIn("\x1b", s)
            self.assertNotIn("\x07", s)
            self.assertLessEqual(board_view.str_width(s), 32, repr(s))

    def test_missing_board_shows_explicit_error_banner(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = os.path.join(tmp, "NO_SUCH_BOARD.md")
            out = subprocess.check_output(
                [sys.executable, "-I", str(KIT / "board_view.py"), "--board", missing, "--plain", "--width", "80"],
            ).decode("utf-8")
            self.assertIn("Error: cannot read", out)

    def test_lc_all_c_utf8_reading_and_printing(self):
        with tempfile.TemporaryDirectory() as tmp:
            bpath = pathlib.Path(tmp) / "BOARD.md"
            bpath.write_text(RICH_BOARD, encoding="utf-8")
            env = dict(os.environ, LC_ALL="C", LANG="C", BOARD_NOW="2026-12-10 10:00")
            res = subprocess.run(
                [sys.executable, "-I", str(KIT / "board_view.py"), "--board", str(bpath), "--plain", "--width", "62"],
                env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
            )
            decoded = res.stdout.decode("utf-8")
            self.assertIn("▾ WAITING ON YOU (2)", decoded)
            self.assertIn("▾ Stopped (2)", decoded)

    def test_filters_and_folding(self):
        for flt, must_have, must_not in (
            ("you", "10-cld", "60-cld"),
            ("live", "50  ", "60-cld"),
            ("agy", "20-agy", "30-cld"),
            ("claude", "30-cld", "20-agy"),
        ):
            entries = board_view.render_entries(RICH_BOARD, 80, flt=flt, now=self.now)
            text = "\n".join(board_view.spans_plain(e["spans"]) for e in entries)
            self.assertIn(must_have, text, flt)
            self.assertNotIn(must_not, text, flt)
        folded = board_view.render_entries(
            RICH_BOARD, 80, folds={"decisions", "stopped", "watching"}, now=self.now
        )
        ftxt = "\n".join(board_view.spans_plain(e["spans"]) for e in folded)
        self.assertIn("▸ WAITING ON YOU (2)  (click to show)", ftxt)
        self.assertIn("▸ Stopped (2)  (click or s)", ftxt)
        self.assertIn("▸ WATCHING (1)  (click or w)", ftxt)
        self.assertNotIn("60-cld", ftxt)

    def test_empty_and_malformed_board_do_not_crash(self):
        for text in ("", "just prose\nno headings\n",
                     "# Board\n\n## Waiting on owner\n\n| # | Session |\n|---|---|\n\n## Active\n\n| Session |\n"):
            lines, _ = board_view.render(text, 40)
            self.assertTrue(lines)

    def test_detail_panel_all_kinds(self):
        data = board_view.annotate_row_repos(
            board_view.parse_board(RICH_BOARD, now=self.now),
            default_repo_url="https://github.com/example/project",
        )
        kprs = data["known_prs"]
        d_text = "\n".join(board_view.spans_plain(s) for s in board_view.build_detail_lines(
            data["decisions"][0], 80, repo_url=data["default_repo_url"], known_prs=kprs))
        self.assertIn("Merge PR #412 now or wait?", d_text)
        self.assertIn("fix/a", d_text)
        self.assertIn("https://github.com/example/project/pull/412", d_text)
        a_text = "\n".join(board_view.spans_plain(s) for s in board_view.build_detail_lines(
            data["active"][4], 80, repo_url=data["default_repo_url"], known_prs=kprs))
        self.assertIn("slurm 9181990", a_text)
        self.assertIn("[418k]", a_text)
        self.assertIn("https://github.com/example/project/issues/50", a_text)
        self.assertIn("https://github.com/example/project/pull/434", a_text)
        w_text = "\n".join(board_view.spans_plain(s) for s in board_view.build_detail_lines(
            data["watching"][0], 80, repo_url=data["default_repo_url"], known_prs=kprs))
        self.assertIn("wake 30-cld", w_text)
        self.assertIn("https://github.com/example/project/pull/408", w_text)

    def test_repo_url_normalization_credentials_ports_and_worktree_gitdir(self):
        self.assertEqual(board_view.normalize_repo_url("git@github.com:org/repo.git"),
                         "https://github.com/org/repo")
        self.assertEqual(board_view.normalize_repo_url("git://github.com/org/repo.git"),
                         "https://github.com/org/repo")
        self.assertEqual(board_view.normalize_repo_url("ssh://git@github.com:22/org/repo.git"),
                         "https://github.com/org/repo")
        self.assertEqual(board_view.normalize_repo_url("https://x-access-token:ghp_secret@github.com/org/repo.git"),
                         "https://github.com/org/repo")
        self.assertEqual(board_view.normalize_repo_url('"https://github.com/org/repo/"'),
                         "https://github.com/org/repo")
        self.assertIsNone(board_view.normalize_repo_url("file:///srv/repos/project.git"))
        self.assertIsNone(board_view.normalize_repo_url("file:///etc/passwd"))
        self.assertIsNone(board_view.normalize_repo_url("foo:a/b"))
        self.assertIsNone(board_view.normalize_repo_url("user:secret@github.com:org/repo"))
        self.assertIsNone(board_view.normalize_repo_url("https://github.com/org/repo\x1b]8;;bad"))
        self.assertIsNone(board_view.normalize_repo_url("https://github.com/org/re po"))
        self.assertIsNone(board_view.normalize_repo_url("not-a-url"))
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            common = root / "common_git"
            common.mkdir()
            (common / "config").write_text('[remote "origin"]\n\turl = "https://tok:secret@github.com/acme/atlas.git"\n')
            wt_git = common / "worktrees" / "w1"
            wt_git.mkdir(parents=True)
            (wt_git / "commondir").write_text("../..\n")
            wt = root / "checkout"
            wt.mkdir()
            (wt / ".git").write_text("gitdir: %s\n" % wt_git)
            state = root / "state"
            state.mkdir()
            (state / "LOCAL.md").write_text("- Main checkout: `%s`\n" % wt)
            (state / "BOARD.md").write_text(RICH_BOARD, encoding="utf-8")
            self.assertEqual(board_view.detect_repo_url(str(state / "BOARD.md")),
                             "https://github.com/acme/atlas")

    def test_per_row_worktree_repo_prefix_and_blue_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            main_co = root / "atlas"
            (main_co / ".git").mkdir(parents=True)
            (main_co / ".git" / "config").write_text('[remote "origin"]\n\turl = git@github.com:acme/atlas.git\n')
            other_co = root / "toolkit"
            (other_co / ".git").mkdir(parents=True)
            (other_co / ".git" / "config").write_text('[remote "origin"]\n\turl = git@github.com:acme/toolkit.git\n')
            state = root / "state"
            state.mkdir()
            (state / "LOCAL.md").write_text("- Main checkout: `%s`\n" % main_co)
            btxt = (
                "# Board\n\n## Waiting on owner\n\n"
                "| # | Session | Question | Asked |\n|---|---|---|---|\n"
                "| D1 | `orc-2-agy` | Merge PR #99 (see ext/lib#5)? | 2026-12-10 09:00 |\n\n"
                "## Active\n\n"
                "| Session | Worktree / branch | State | Waits on | Next action | PRs owned |\n"
                "|---|---|---|---|---|---|\n"
                "| `orc-1-cld` | `%s`; `main` | running | — | Fix #99 | #412 open head aaa approved |\n"
                "| `orc-2-agy` | `%s`; `fix/tk` | waiting-merge | owner: D1 (#99) | Merge #99 | #99 open head bbb approved |\n\n"
                "## Watching\n\n"
                "| Item | Condition | Action when met | Added |\n|---|---|---|---|\n"
                "| ext/lib#5 release | tagged | bump | 2026-12-09 |\n"
            ) % (main_co, other_co)
            bpath = state / "BOARD.md"
            bpath.write_text(btxt, encoding="utf-8")
            env = dict(os.environ, BOARD_NOW="2026-12-10 10:00")
            env.pop("NO_COLOR", None)
            colored = subprocess.check_output(
                [sys.executable, "-I", str(KIT / "board_view.py"),
                 "--board", str(bpath), "--color", "--links", "--width", "90"],
                env=env,
            ).decode("utf-8")
            self.assertIn("\033[94m#412\033[0m", colored)
            self.assertNotIn("acme/atlas#412", colored)
            self.assertIn("\033[94macme/toolkit#99\033[0m", colored)
            self.assertIn("\033[94mext/lib#5\033[0m", colored)
            self.assertNotIn("acme/toolkitext/lib#5", colored)
            # Cross-repo collision check: #99 in atlas stays /issues/99, #99 in toolkit is /pull/99
            self.assertIn("\033]8;;https://github.com/acme/atlas/issues/99\033\\", colored)
            self.assertIn("\033]8;;https://github.com/acme/toolkit/pull/99\033\\", colored)
            self.assertIn("\033]8;;https://github.com/acme/atlas/pull/412\033\\", colored)
            self.assertIn("\033]8;;https://github.com/ext/lib/issues/5\033\\", colored)
            parsed = board_view.annotate_row_repos(board_view.parse_board(btxt), board_path=str(bpath))
            det = "\n".join(board_view.spans_plain(s) for s in board_view.build_detail_lines(
                parsed["active"][1], 90, repo_url=parsed["default_repo_url"],
                known_prs=parsed["known_prs"]))
            self.assertIn("https://github.com/acme/toolkit/pull/99", det)
            self.assertIn("https://github.com/ext/lib/issues/5", det)
            nl = subprocess.check_output(
                [sys.executable, "-I", str(KIT / "board_view.py"),
                 "--board", str(bpath), "--color", "--no-links", "--width", "90"],
                env=env,
            ).decode("utf-8")
            self.assertNotIn("\033[94m", nl)
            self.assertNotIn("\033]8;", nl)

    def test_usage_footer_colors_weekly_only_offsets_null_and_wrap(self):
        now = datetime.datetime(2026, 12, 11, 11, 45)
        future_epoch = time.mktime(datetime.datetime(2026, 12, 11, 13, 15).timetuple())
        usage = {
            "accounts": [
                {
                    "name": "team-cld", "vendor": "claude", "active": True,
                    "seven_day": {"used_percentage": 89, "resets_at": "2026-12-11T14:20:00"},
                },
                {
                    "name": "personal-cld", "vendor": "claude", "active": False,
                    "five_hour": {"used_percentage": 55, "resets_at": "2026-12-11T10:00:00"},
                    "seven_day": {"remaining_percentage": 36, "resets_at": future_epoch},
                },
                {
                    "name": "agy", "vendor": "agy", "active": True,
                    "five_hour": {"used_percentage": 18, "resets_at": "2026-12-12T20:30:00z"},
                    "seven_day": {"used_percentage": 12, "resets_at": "2026-12-17T00:00:00-05:00"},
                },
                {"name": None, "five_hour": {"used_percentage": 10}},
                {"name": "weird-vendor", "vendor": ["claude"], "five_hour": {"used_percentage": 25}},
                {"name": "extreme", "five_hour": {"used_percentage": 100, "resets_at": "9999-12-31T23:59:59-12:00"}},
                {"name": "bad-entry", "vendor": 123, "five_hour": {"used_percentage": float("nan")}},
            ]
        }
        wide = board_view.build_usage_footer(usage, 160, now=now)
        self.assertEqual(len(wide), 6)  # header + 5 valid accounts (None and bad-entry dropped)
        wide_plain_lines = [board_view.spans_plain(l) for l in wide]
        wide_plain = "\n".join(wide_plain_lines)
        self.assertTrue(wide_plain_lines[0].startswith("LOW"))
        self.assertIn("*team-cld", wide_plain_lines[1])
        self.assertIn("—", wide_plain_lines[1])
        self.assertIn("89% (2h35m)", wide_plain_lines[1])
        self.assertNotIn("None", wide_plain)
        self.assertIn("weird-vendor", wide_plain_lines[4])
        self.assertIn("25%", wide_plain_lines[4])
        self.assertNotIn("bad-entry", wide_plain)
        self.assertIn("extreme", wide_plain_lines[5])
        self.assertIn("100%", wide_plain_lines[5])
        wide_ansi = "\n".join(board_view.spans_to_ansi(l, use_color=True) for l in wide)
        self.assertIn("\033[1;31mLOW\033[0m", wide_ansi)
        self.assertIn("\033[1;31m89%\033[0m", wide_ansi)
        self.assertIn("\033[33m64%\033[0m", wide_ansi)
        self.assertIn("\033[32m0%\033[0m", wide_ansi)
        self.assertIn("\033[32m18%\033[0m", wide_ansi)
        # Verify exact colour and always-shown countdown boundaries (50 green, 51 yellow, 85 red + LOW).
        bounds = board_view.build_usage_footer({
            "accounts": [
                {"name": "b50", "five_hour": {"used_percentage": 50, "resets_at": future_epoch}},
                {"name": "b51", "five_hour": {"used_percentage": 51, "resets_at": future_epoch}},
                {"name": "b75", "five_hour": {"used_percentage": 75, "resets_at": future_epoch}},
                {"name": "b84", "five_hour": {"used_percentage": 84, "resets_at": future_epoch}},
            ]
        }, 200, now=now)
        b_plain = "\n".join(board_view.spans_plain(l) for l in bounds)
        b_ansi = "\n".join(board_view.spans_to_ansi(l, use_color=True) for l in bounds)
        self.assertNotIn("LOW", b_plain)
        self.assertIn("\033[32m50%\033[0m\033[2m (1h30m)\033[0m", b_ansi)
        self.assertIn("\033[33m51%\033[0m\033[2m (1h30m)\033[0m", b_ansi)
        self.assertIn("75% (1h30m)", b_plain)
        self.assertIn("\033[33m84%\033[0m\033[2m (1h30m)\033[0m", b_ansi)
        b85 = board_view.build_usage_footer({
            "accounts": [{"name": "b85", "five_hour": {"used_percentage": 85, "resets_at": future_epoch}}]
        }, 120, now=now)
        b85_ansi = "\n".join(board_view.spans_to_ansi(l, use_color=True) for l in b85)
        self.assertIn("\033[1;31mLOW\033[0m", b85_ansi)
        self.assertIn("\033[1;31m85%\033[0m\033[31m (1h30m)\033[0m", b85_ansi)
        # Low-usage windows on both agy and Claude always show reset countdowns in aligned columns.
        low_resets = board_view.build_usage_footer({
            "accounts": [{
                "name": "agy", "vendor": "agy", "active": True,
                "five_hour": {"used_percentage": 4, "resets_at": "2026-12-11T16:05:00"},
                "seven_day": {"used_percentage": 16, "resets_at": "2026-12-15T14:45:00"},
            }]
        }, 120, now=now)
        lr_plain = [board_view.spans_plain(l) for l in low_resets]
        self.assertEqual(len(lr_plain), 2)
        self.assertIn("5h", lr_plain[0])
        self.assertIn("wk", lr_plain[0])
        self.assertIn("4% (4h20m)", lr_plain[1])
        self.assertIn("16% (4d3h)", lr_plain[1])
        for w in (120, 80, 60, 45, 32, 15, 1):
            narrow = board_view.build_usage_footer(usage, w, now=now)
            self.assertEqual(len(narrow), 6, "width=%d" % w)
            self.assertTrue(all(board_view.spans_len(l) <= w for l in narrow), "width=%d" % w)
        # Non-list accounts and bad/missing files never crash
        self.assertEqual(board_view.build_usage_footer({"accounts": "oops"}, 80, now=now), [])
        with tempfile.TemporaryDirectory() as tmp:
            bad = pathlib.Path(tmp) / "usage.json"
            bad.write_text("{broken")
            self.assertIsNone(board_view.read_usage(str(bad)))
            self.assertIsNone(board_view.read_usage(str(pathlib.Path(tmp) / "missing.json")))

    def test_usage_footer_column_alignment_at_60_80_120_and_narrow_degradation(self):
        now = datetime.datetime(2026, 12, 15, 18, 20)
        cfg = {"accounts": [
            {"name": "work-bot-cld", "vendor": "claude", "config_dir": "/cfg/a", "five_hour": False},
            {"name": "personal-cld", "vendor": "claude", "config_dir": "/cfg/b", "five_hour": True},
            {"name": "agy", "vendor": "agy", "config_dir": "/cfg/c", "five_hour": True},
        ]}
        doc = {"accounts": [
            {"name": "work-bot-cld", "vendor": "claude", "active": False,
             "seven_day": {"used_percentage": 6.0, "resets_at": "2026-12-20T18:20:00"},
             "updated_at": "2026-12-14T16:18:00"},
            {"name": "personal-cld", "vendor": "claude", "active": True,
             "five_hour": {"used_percentage": 2.0, "resets_at": "2026-12-15T22:40:00"},
             "seven_day": {"used_percentage": 80.0, "resets_at": "2026-12-16T18:20:00"},
             "updated_at": "2026-12-15T18:16:00"},
            {"name": "agy", "vendor": "agy", "active": True,
             "five_hour": {"used_percentage": 4.0, "resets_at": "2026-12-15T22:40:00"},
             "seven_day": {"used_percentage": 16.0, "resets_at": "2026-12-19T21:20:00"},
             "updated_at": "2026-12-15T18:19:00"},
        ]}
        # At 60, 80, and 120 cols: one header + one account per line, vertically aligned columns, no trailing spaces.
        for width in (60, 80, 120):
            lines = board_view.build_usage_footer(
                doc, width, now=now, accounts_data=cfg, active_claude_dir="/cfg/b",
            )
            plain_lines = [board_view.spans_plain(l) for l in lines]
            self.assertEqual(len(plain_lines), 4, width)
            for pl in plain_lines:
                self.assertLessEqual(board_view.str_width(pl), width, (width, pl))
                self.assertEqual(pl, pl.rstrip(" "), (width, pl))
            hdr, r_bot, r_per, r_agy = plain_lines
            c5 = hdr.index("5h")
            c7 = hdr.index("wk")
            self.assertEqual(r_bot.index("—"), c5, width)
            self.assertEqual(r_per.index("2% (4h20m)"), c5, width)
            self.assertEqual(r_agy.index("4% (4h20m)"), c5, width)
            self.assertEqual(r_bot.index(" 6% (5d)"), c7, width)
            self.assertEqual(r_per.index("80% (1d)"), c7, width)
            self.assertEqual(r_agy.index("16% (4d3h)"), c7, width)
            self.assertIn("1d old", r_bot)
            self.assertGreater(r_bot.index("1d old"), c7 + len("16% (4d3h)"))
            # Account names align vertically with '*' placed in the left gutter.
            self.assertEqual(r_bot.index("work-bot-cld"), r_per.index("personal-cld"), width)
            self.assertEqual(r_bot.index("work-bot-cld"), r_agy.index("agy"), width)
            self.assertIn("*personal-cld", r_per)

        # At 40 cols (tight aligned with clipped names): all window percentages, reset times, and age stay intact & aligned.
        lines40 = [board_view.spans_plain(l) for l in board_view.build_usage_footer(
            doc, 40, now=now, accounts_data=cfg, active_claude_dir="/cfg/b",
        )]
        self.assertEqual(len(lines40), 4)
        self.assertTrue(all(board_view.str_width(l) <= 40 for l in lines40))
        self.assertEqual(lines40[0].index("5h"), lines40[2].index("2% (4h20m)"))
        self.assertEqual(lines40[0].index("wk"), lines40[2].index("80% (1d)"))
        self.assertIn("1d old", lines40[1])
        self.assertIn("16% (4d3h)", lines40[3])

        # At 30 cols (ultra-narrow Tier 3 fallback): still one account per line, fits strictly <= 30 cols.
        lines30 = [board_view.spans_plain(l) for l in board_view.build_usage_footer(
            doc, 30, now=now, accounts_data=cfg, active_claude_dir="/cfg/b",
        )]
        self.assertEqual(len(lines30), 4)
        self.assertTrue(all(board_view.str_width(l) <= 30 for l in lines30))
        self.assertEqual(lines30[0], "usage")

        # Wide/Unicode account names clip cleanly by display columns in Tier 2b without overflow.
        wide_uni = {"accounts": [
            {"name": "漢字漢字漢字漢字漢字", "vendor": "claude",
             "five_hour": {"used_percentage": 5, "resets_at": "2026-12-15T22:40:00"},
             "seven_day": {"used_percentage": 20, "resets_at": "2026-12-19T21:20:00"}},
        ]}
        for uw in (38, 42, 60):
            ulines = [board_view.spans_plain(l) for l in board_view.build_usage_footer(wide_uni, uw, now=now)]
            self.assertEqual(len(ulines), 2, uw)
            self.assertTrue(all(board_view.str_width(l) <= uw for l in ulines), (uw, ulines))

    def test_usage_footer_honest_no_data_stale_age_and_stale_reset(self):
        now = datetime.datetime(2026, 12, 11, 14, 0)
        cfg = {
            "accounts": [
                {"name": "work-cld", "vendor": "claude", "config_dir": "/cfg/work", "five_hour": False},
                {"name": "alt-cld", "vendor": "claude", "config_dir": "/cfg/alt", "five_hour": True},
                {"name": "agy", "vendor": "agy", "config_dir": "/cfg/agy", "five_hour": True},
            ]
        }
        # 1. Configured accounts with NO usage.json yet all show 'no data', with active '*' from config_dir.
        no_file = board_view.build_usage_footer(
            None, 160, now=now, accounts_data=cfg, active_claude_dir="/cfg/alt",
        )
        self.assertEqual(len(no_file), 4)
        p_none = "\n".join(board_view.spans_plain(l) for l in no_file)
        self.assertEqual(board_view.spans_plain(no_file[0]), "usage")
        self.assertNotIn("LOW", p_none)
        self.assertIn("work-cld  no data", p_none)
        self.assertIn("*alt-cld", p_none)
        self.assertIn("no data", board_view.spans_plain(no_file[2]))
        self.assertIn("agy", board_view.spans_plain(no_file[3]))
        self.assertIn("no data", board_view.spans_plain(no_file[3]))

        # 2. Only alt-cld has written usage.json: other two show 'no data' in configured order.
        partial = {
            "accounts": [{
                "name": "alt-cld", "vendor": "claude", "active": True,
                "five_hour": {"used_percentage": 42.0, "resets_at": "2026-12-11T17:00:00"},
                "seven_day": {"used_percentage": 17.0, "resets_at": "2026-12-16T00:00:00"},
                "updated_at": "2026-12-11T13:50:00",  # 10m old (< 30m): fresh, no age tag
            }]
        }
        part_lines = board_view.build_usage_footer(
            partial, 160, now=now, accounts_data=cfg, active_claude_dir="/cfg/alt",
        )
        p_part_rows = [board_view.spans_plain(l) for l in part_lines]
        self.assertEqual(len(p_part_rows), 4)
        self.assertIn("work-cld", p_part_rows[1])
        self.assertIn("no data", p_part_rows[1])
        self.assertIn("*alt-cld", p_part_rows[2])
        self.assertIn("42% (3h)", p_part_rows[2])
        self.assertIn("17% (4d10h)", p_part_rows[2])
        self.assertNotIn("old", "\n".join(p_part_rows))
        self.assertIn("agy", p_part_rows[3])
        self.assertIn("no data", p_part_rows[3])

        # 3. Stale readings (>= 30m) show age; stale readings past resets_at show 'reset' (not false 0%).
        stale_doc = {
            "accounts": [
                {
                    "name": "work-cld", "vendor": "claude", "active": False,
                    # 4h old, weekly not yet reset, 80% used -> shows countdown + age
                    "five_hour": {"used_percentage": 50.0, "resets_at": "2026-12-11T16:00:00"},  # dropped by five_hour=False
                    "seven_day": {"used_percentage": 80.0, "resets_at": "2026-12-12T15:00:00"},
                    "updated_at": "2026-12-11T10:00:00",
                },
                {
                    "name": "alt-cld", "vendor": "claude", "active": True,
                    # 6h old: 5h reset 2h ago (updated_at < resets_at <= now -> 'reset'), wk still 40% used
                    "five_hour": {"used_percentage": 90.0, "resets_at": "2026-12-11T12:00:00"},
                    "seven_day": {"used_percentage": 40.0, "resets_at": "2026-12-16T00:00:00"},
                    "updated_at": "2026-12-11T08:00:00",
                },
                {
                    "name": "agy", "vendor": "agy", "active": True,
                    # Fresh (5m old), 5h just reset 2m ago -> still shows green 0%
                    "five_hour": {"used_percentage": 50.0, "resets_at": "2026-12-11T13:58:00"},
                    "seven_day": {"used_percentage": 38.0, "resets_at": "2026-12-13T00:00:00"},
                    "updated_at": "2026-12-11T13:55:00",
                },
            ]
        }
        stale_lines = board_view.build_usage_footer(
            stale_doc, 200, now=now, accounts_data=cfg, active_claude_dir="/cfg/alt",
        )
        p_stale_rows = [board_view.spans_plain(l) for l in stale_lines]
        p_stale = "\n".join(p_stale_rows)
        a_stale = "\n".join(board_view.spans_to_ansi(l, use_color=True) for l in stale_lines)
        self.assertIn("work-cld", p_stale_rows[1])
        self.assertIn("—", p_stale_rows[1])
        self.assertIn("80% (1d1h)", p_stale_rows[1])
        self.assertIn("4h old", p_stale_rows[1])
        self.assertIn("*alt-cld", p_stale_rows[2])
        self.assertIn("reset", p_stale_rows[2])
        self.assertIn("40% (4d10h)", p_stale_rows[2])
        self.assertIn("6h old", p_stale_rows[2])
        self.assertNotIn("LOW", p_stale)  # pre-reset 90% used must not trigger LOW
        self.assertIn("agy", p_stale_rows[3])
        self.assertIn("0%", p_stale_rows[3])
        self.assertIn("38% (1d10h)", p_stale_rows[3])
        self.assertIn("\033[2mreset\033[0m", a_stale)
        self.assertIn("\033[32m0%\033[0m", a_stale)

        # 4. 30m boundary, multi-day age, future/invalid updated_at, and standalone no-data entry.
        edge_doc = {
            "accounts": [
                {
                    "name": "thirty-m", "vendor": "claude",
                    "seven_day": {"used_percentage": 10.0, "resets_at": "2026-12-15T00:00:00"},
                    "updated_at": "2026-12-11T13:30:00",  # exact 30m -> shown
                },
                {
                    "name": "two-days", "vendor": "claude",
                    "seven_day": {"used_percentage": 90.0, "resets_at": "2026-12-10T12:00:00"},
                    "updated_at": "2026-12-09T10:00:00",  # 2d old, reset since -> 'reset' + '2d old'
                },
                {
                    "name": "post-reset-stale", "vendor": "claude",
                    "five_hour": {"used_percentage": 80.0, "resets_at": "2026-12-11T09:00:00"},
                    "updated_at": "2026-12-11T10:00:00",  # updated_at >= resets_at AND 4h old -> still 'reset', not '0%'
                },
                {
                    "name": "future-ts", "vendor": "agy",
                    "five_hour": {"used_percentage": 20.0},
                    "updated_at": "2026-12-11T15:00:00",  # clock skew in future -> not stale
                },
                {
                    "name": "zero-ts", "vendor": "agy",
                    "five_hour": {"used_percentage": 25.0},
                    "updated_at": "0001-01-01T00:00:00Z",  # invalid zero-time -> ignored
                },
                {"name": "empty-ok", "vendor": "claude"},  # standalone no-data entry
                {"name": "corrupt-win", "vendor": "claude", "five_hour": {"used_percentage": float("nan")}},
            ]
        }
        p_edge_rows = [board_view.spans_plain(l) for l in board_view.build_usage_footer(edge_doc, 300, now=now)]
        by_acc = {r.strip().split()[0]: r for r in p_edge_rows[1:]}
        self.assertIn("10% (3d10h)", by_acc["thirty-m"])
        self.assertIn("30m old", by_acc["thirty-m"])
        self.assertIn("reset", by_acc["two-days"])
        self.assertIn("2d old", by_acc["two-days"])
        self.assertIn("reset", by_acc["post-reset-stale"])
        self.assertIn("4h old", by_acc["post-reset-stale"])
        self.assertNotIn("0%", by_acc["post-reset-stale"])
        self.assertIn("20%", by_acc["future-ts"])
        self.assertNotIn("old", by_acc["future-ts"])
        self.assertIn("25%", by_acc["zero-ts"])
        self.assertNotIn("old", by_acc["zero-ts"])
        self.assertIn("no data", by_acc["empty-ok"])
        self.assertNotIn("corrupt-win", "\n".join(p_edge_rows))

        # Invalid entries in usage-accounts.json (unknown vendor or missing config_dir) are dropped
        # to match usage.load_accounts().
        bad_cfg = {
            "accounts": [
                {"name": "ok-cld", "vendor": "claude", "config_dir": "/cfg/ok"},
                {"name": "bad-vendor", "vendor": "other", "config_dir": "/cfg/bad"},
                {"name": "no-dir", "vendor": "claude", "config_dir": "  "},
            ]
        }
        p_bad_cfg = "\n".join(board_view.spans_plain(l) for l in board_view.build_usage_footer(
            None, 160, now=now, accounts_data=bad_cfg,
        ))
        self.assertIn("ok-cld  no data", p_bad_cfg)
        self.assertNotIn("bad-vendor", p_bad_cfg)
        self.assertNotIn("no-dir", p_bad_cfg)

        # 5. Isolated CLI (-I) picks up usage-accounts.json + account.env beside BOARD.md, and
        #    explicit --usage custom.json does NOT merge unrelated usage-accounts.json.
        with tempfile.TemporaryDirectory() as tmp:
            tdir = pathlib.Path(tmp)
            bpath = tdir / "BOARD.md"
            bpath.write_text(BOARD, encoding="utf-8")
            (tdir / "usage-accounts.json").write_text(json.dumps(cfg), encoding="utf-8")
            (tdir / "account.env").write_text("CLAUDE_CONFIG_DIR='/cfg/work'\n", encoding="utf-8")
            env = dict(os.environ, BOARD_NOW="2026-12-11 14:00")
            out_nodata = subprocess.check_output(
                [sys.executable, "-I", str(KIT / "board_view.py"), "--board", str(bpath), "--plain", "--width", "160"],
                env=env,
            ).decode("utf-8")
            self.assertIn("*work-cld", out_nodata)
            self.assertIn("alt-cld", out_nodata)
            self.assertIn("agy", out_nodata)
            self.assertIn("no data", out_nodata)
            custom = tdir / "custom.json"
            custom.write_text(json.dumps({"accounts": [
                {"name": "only-this", "seven_day": {"used_percentage": 30}},
            ]}), encoding="utf-8")
            out_custom = subprocess.check_output(
                [sys.executable, "-I", str(KIT / "board_view.py"), "--board", str(bpath),
                 "--usage", str(custom), "--plain", "--width", "160"],
                env=env,
            ).decode("utf-8")
            self.assertIn("only-this", out_custom)
            self.assertIn("30%", out_custom)
            self.assertNotIn("work-cld", out_custom)

    def test_needs_usage_poll_rules(self):
        now = datetime.datetime(2026, 12, 11, 14, 0)
        with tempfile.TemporaryDirectory() as tmp:
            cfg_a = pathlib.Path(tmp) / "claude-a"
            cfg_a.mkdir()
            cfg_agy = pathlib.Path(tmp) / "agy"
            cfg_agy.mkdir()
            # agy alone never polls.
            agy_only = {"accounts": [{"name": "agy", "vendor": "agy", "config_dir": str(cfg_agy)}]}
            self.assertFalse(board_view.needs_usage_poll(None, agy_only, None, now=now))
            # Missing config_dir never triggers poll.
            missing_dir = {"accounts": [{"name": "c", "vendor": "claude", "config_dir": str(pathlib.Path(tmp) / "nope")}]}
            self.assertFalse(board_view.needs_usage_poll(None, missing_dir, None, now=now))
            # Poll disabled per-account or globally -> False.
            acc_off = {"accounts": [{"name": "c", "vendor": "claude", "config_dir": str(cfg_a), "poll": False}]}
            self.assertFalse(board_view.needs_usage_poll(None, acc_off, None, now=now))
            glob_off = {"poll": False, "accounts": [{"name": "c", "vendor": "claude", "config_dir": str(cfg_a)}]}
            self.assertFalse(board_view.needs_usage_poll(None, glob_off, None, now=now))
            # Both windows disabled -> False.
            no_win = {"accounts": [{"name": "c", "vendor": "claude", "config_dir": str(cfg_a),
                                    "five_hour": False, "seven_day": False}]}
            self.assertFalse(board_view.needs_usage_poll(None, no_win, None, now=now))
            # Enabled Claude with no data -> True.
            cfg = {"accounts": [{"name": "c", "vendor": "claude", "config_dir": str(cfg_a), "five_hour": False}]}
            self.assertTrue(board_view.needs_usage_poll(None, cfg, None, now=now))
            # Fresh reading (< 30m) -> False.
            fresh = {"accounts": [{"name": "c", "vendor": "claude", "seven_day": {"used_percentage": 5},
                                   "updated_at": "2026-12-11T13:45:00"}]}
            self.assertFalse(board_view.needs_usage_poll(fresh, cfg, None, now=now))
            # Stale reading (>= 30m) -> True unless in cooldown.
            stale = {"accounts": [{"name": "c", "vendor": "claude", "seven_day": {"used_percentage": 5},
                                   "updated_at": "2026-12-11T13:00:00"}]}
            self.assertTrue(board_view.needs_usage_poll(stale, cfg, None, now=now))
            pstate_cool = {"accounts": {"c": {"last_attempt_at": "2026-12-11T13:40:00"}}}
            self.assertFalse(board_view.needs_usage_poll(stale, cfg, pstate_cool, now=now))
            pstate_old = {"accounts": {"c": {"last_attempt_at": "2026-12-11T13:20:00"}}}
            self.assertTrue(board_view.needs_usage_poll(stale, cfg, pstate_old, now=now))
            # Persisted model-turn halt blocks polling even when readings are stale and cooldown elapsed.
            pstate_halted = {"halted": {"reason": "model turn detected"}, "accounts": {}}
            self.assertFalse(board_view.needs_usage_poll(stale, cfg, pstate_halted, now=now))
            # Strict vendor/name matching aligns with usage.py (non-lowercase vendor rejected).
            bad_case = {"accounts": [{"name": "c", "vendor": "Claude", "config_dir": str(cfg_a)}]}
            self.assertFalse(board_view.needs_usage_poll(None, bad_case, None, now=now))

    def test_usage_footer_copilot_monthly_column_alignment_low_and_widths(self):
        now = datetime.datetime(2026, 12, 16, 10, 0)
        cfg = {
            "accounts": [
                {"name": "work-cld", "vendor": "claude", "config_dir": "/cfg/a", "five_hour": False},
                {"name": "alt-cld", "vendor": "claude", "config_dir": "/cfg/b", "five_hour": True},
                {"name": "agy", "vendor": "agy", "config_dir": "/cfg/agy", "five_hour": True},
                {"name": "copilot", "vendor": "copilot", "config_dir": "/cfg/cop"},
            ]
        }
        doc = {
            "accounts": [
                {"name": "work-cld", "vendor": "claude", "active": False,
                 "seven_day": {"used_percentage": 21.0, "resets_at": "2026-12-20T10:00:00"},
                 "updated_at": "2026-12-16T09:50:00"},
                {"name": "alt-cld", "vendor": "claude", "active": True,
                 "five_hour": {"used_percentage": 22.0, "resets_at": "2026-12-16T12:15:00"},
                 "seven_day": {"used_percentage": 84.0, "resets_at": "2026-12-17T10:00:00"},
                 "updated_at": "2026-12-16T09:55:00"},
                {"name": "agy", "vendor": "agy", "active": True,
                 "five_hour": {"used_percentage": 12.0, "resets_at": "2026-12-16T12:15:00"},
                 "seven_day": {"used_percentage": 20.0, "resets_at": "2026-12-20T00:00:00"},
                 "updated_at": "2026-12-16T09:55:00"},
                {"name": "copilot", "vendor": "copilot", "active": True,
                 "monthly": {"used_percentage": 42.0, "resets_at": "2027-01-01T00:00:00"},
                 "updated_at": "2026-12-16T09:55:00"},
            ]
        }
        lines = board_view.build_usage_footer(
            doc, 160, now=now, accounts_data=cfg, active_claude_dir="/cfg/b",
        )
        plain_rows = [board_view.spans_plain(l) for l in lines]
        self.assertEqual(len(plain_rows), 5)
        self.assertTrue(plain_rows[0].startswith("usage"))
        self.assertNotIn("LOW", plain_rows[0])
        # Header columns 5h, wk, mo align exactly over the data columns.
        c5_idx = plain_rows[0].index("5h")
        c7_idx = plain_rows[0].index("wk")
        cmo_idx = plain_rows[0].index("mo")
        self.assertEqual(plain_rows[2].index("22% (2h15m)"), c5_idx)
        self.assertEqual(plain_rows[2].index("84% (1d)"), c7_idx)
        self.assertEqual(plain_rows[4].index("42% (15d14h)"), cmo_idx)
        self.assertIn("—", plain_rows[4][:cmo_idx])
        self.assertTrue(plain_rows[1].rstrip().endswith("—"))

        # Copilot at 85% triggers LOW in red.
        doc_low = json.loads(json.dumps(doc))
        doc_low["accounts"][3]["monthly"]["used_percentage"] = 85.0
        low_lines = board_view.build_usage_footer(
            doc_low, 160, now=now, accounts_data=cfg, active_claude_dir="/cfg/b",
        )
        self.assertTrue(board_view.spans_plain(low_lines[0]).startswith("LOW"))
        self.assertIn("\033[1;31mLOW\033[0m", board_view.spans_to_ansi(low_lines[0], use_color=True))
        self.assertIn("\033[1;31m85%\033[0m", board_view.spans_to_ansi(low_lines[4], use_color=True))

        # Stale past-reset Copilot shows 'reset' + age and NEVER triggers LOW.
        doc_stale = {"accounts": [{
            "name": "copilot", "vendor": "copilot", "active": True,
            "monthly": {"used_percentage": 93.9, "resets_at": "2026-11-01T00:00:00"},
            "updated_at": "2026-10-21T13:47:30",
        }]}
        stale_lines = [board_view.spans_plain(l) for l in board_view.build_usage_footer(doc_stale, 120, now=now)]
        self.assertTrue(stale_lines[0].startswith("usage"))
        self.assertIn("mo", stale_lines[0])
        self.assertNotIn("5h", stale_lines[0])
        self.assertNotIn("wk", stale_lines[0])
        self.assertIn("reset", stale_lines[1])
        self.assertIn("55d old", stale_lines[1])

        # Narrow widths: Tier 2a (54 cols) and Tier 2b (48 cols, clipped names) keep exact column alignment!
        for w in (54, 48):
            wlines = [board_view.spans_plain(l) for l in board_view.build_usage_footer(
                doc, w, now=now, accounts_data=cfg, active_claude_dir="/cfg/b",
            )]
            self.assertEqual(len(wlines), 5, w)
            self.assertTrue(all(board_view.str_width(l) <= w for l in wlines), (w, wlines))
            self.assertEqual(wlines[2].index("22% (2h15m)"), wlines[0].index("5h"), (w, wlines))
            self.assertEqual(wlines[2].index("84% (1d)"), wlines[0].index("wk"), (w, wlines))
            self.assertEqual(wlines[4].index("42% (15d14h)"), wlines[0].index("mo"), (w, wlines))
        # Ultra-narrow Tier 3 widths fit cleanly <= width.
        for w in (36, 26):
            wlines = [board_view.spans_plain(l) for l in board_view.build_usage_footer(
                doc, w, now=now, accounts_data=cfg, active_claude_dir="/cfg/b",
            )]
            self.assertEqual(len(wlines), 5, w)
            self.assertTrue(all(board_view.str_width(l) <= w for l in wlines), (w, wlines))
        narrow30 = [board_view.spans_plain(l) for l in board_view.build_usage_footer(
            doc, 30, now=now, accounts_data=cfg, active_claude_dir="/cfg/b",
        )]
        self.assertIn("copilot mo 42% (15d14h)", narrow30[4])

    def test_copilot_passive_session_merge_and_needs_usage_poll(self):
        now = datetime.datetime(2026, 12, 16, 14, 0)
        with tempfile.TemporaryDirectory() as tmp:
            cop_dir = pathlib.Path(tmp) / ".copilot"
            cop_dir.mkdir()
            cfg = {"accounts": [{"name": "copilot", "vendor": "copilot", "config_dir": str(cop_dir)}]}
            # No usage.json and no session files -> needs_usage_poll is True.
            self.assertTrue(board_view.needs_usage_poll(None, cfg, None, now=now))
            # Per-account poll: false -> False.
            cfg_off = {"accounts": [{"name": "copilot", "vendor": "copilot", "config_dir": str(cop_dir), "poll": False}]}
            self.assertFalse(board_view.needs_usage_poll(None, cfg_off, None, now=now))

            # Stale Oct session snapshot on disk -> still needs poll!
            s_old = cop_dir / "session-state" / "s-old"
            s_old.mkdir(parents=True)
            (s_old / "events.jsonl").write_text(json.dumps({
                "type": "model.model_call_success", "timestamp": "2026-10-21T13:47:30Z",
                "data": {"quotaSnapshots": {"premium_interactions": {
                    "isUnlimitedEntitlement": False, "entitlementRequests": 10000,
                    "remainingPercentage": 6.1, "resetDate": "2026-11-01T00:00:00Z",
                }}},
            }) + "\n", encoding="utf-8")
            self.assertTrue(board_view.needs_usage_poll(None, cfg, None, now=now))

            # Fresh session snapshot (< 30m before now, using local time equivalent via UTC) -> passive merge works & no poll needed!
            now_ep = time.mktime(now.timetuple())
            fresh_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ep - 300))
            fut_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ep + 15 * 86400))
            s_new = cop_dir / "session-state" / "s-new"
            s_new.mkdir(parents=True)
            (s_new / "events.jsonl").write_text(json.dumps({
                "type": "assistant.usage", "timestamp": fresh_iso,
                "data": {"quotaSnapshots": {"premium_interactions": {
                    "isUnlimitedEntitlement": False, "entitlementRequests": 10000,
                    "remainingPercentage": 73.0, "resetDate": fut_iso,
                }}},
            }) + "\n", encoding="utf-8")
            self.assertFalse(board_view.needs_usage_poll(None, cfg, None, now=now))
            merged = board_view.merge_copilot_session_usage(None, cfg, now=now)
            self.assertEqual(merged["accounts"][0]["monthly"]["used_percentage"], 27.0)
            self.assertEqual(merged["accounts"][0]["source"], "session")

            # Per-file cache skips re-reading unchanged files on subsequent scans, and cooldown
            # short-circuits needs_usage_poll BEFORE scanning session files.
            orig_read = board_view._read_bounded_tail
            read_count = [0]
            def _counting_read(*a, **kw):
                read_count[0] += 1
                return orig_read(*a, **kw)
            board_view._read_bounded_tail = _counting_read
            try:
                snap_cached = board_view.read_copilot_session_quota(str(cop_dir), now_epoch=now_ep)
                self.assertIsNotNone(snap_cached)
                self.assertEqual(read_count[0], 0)
                board_view._COPILOT_SESSION_FILE_CACHE.clear()
                cool_state = {"accounts": {"copilot": {"last_attempt_at": fresh_iso}}}
                self.assertFalse(board_view.needs_usage_poll(None, cfg, cool_state, now=now))
                self.assertEqual(read_count[0], 0)
            finally:
                board_view._read_bounded_tail = orig_read

            # Newer usage.json reading beats older events.jsonl snapshot.
            newer_iso = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_ep - 60))
            u_newer = {"accounts": [{
                "name": "copilot", "vendor": "copilot", "active": True,
                "monthly": {"used_percentage": 31.0, "resets_at": fut_iso},
                "updated_at": newer_iso, "source": "poll",
            }]}
            merged2 = board_view.merge_copilot_session_usage(u_newer, cfg, now=now)
            self.assertEqual(merged2["accounts"][0]["monthly"]["used_percentage"], 31.0)
            self.assertEqual(merged2["accounts"][0]["source"], "poll")

            # One-shot --plain renders passive Copilot session snapshot without polling.
            bpath = pathlib.Path(tmp) / "BOARD.md"
            bpath.write_text(BOARD, encoding="utf-8")
            (pathlib.Path(tmp) / "usage-accounts.json").write_text(json.dumps(cfg_off), encoding="utf-8")
            out = subprocess.check_output(
                [sys.executable, "-I", str(KIT / "board_view.py"), "--board", str(bpath), "--plain", "--width", "100"],
                env=dict(os.environ, BOARD_NOW="2026-12-16 14:00"),
            ).decode("utf-8")
            self.assertIn("copilot", out)
            self.assertIn("27% (", out)

    def test_read_key_pipe_sequences(self):
        r_fd, w_fd = os.pipe()
        try:
            for payload, expected in (
                (b"j", "j"),
                (b"\x1b[A", "up"),
                (b"\x1b[B", "down"),
                (b"\x1b[Z", "btab"),
                (b"\x1b[<0;12;4M", ("click", 3, 11)),
                (b"\x1b[<0;12;4m", None),
                (b"\x1b[<64;1;1M", "wheel_up"),
                (b"\x1b[<65;1;1M", "wheel_down"),
                (b"\x1b[I", None),  # focus-in ignored
                (b"\x1b[M !#", None),  # X10 mouse 3 payload bytes drained
                (b"q", "q"),
            ):
                os.write(w_fd, payload)
                self.assertEqual(board_view._read_key(r_fd, 0.2), expected, repr(payload))
        finally:
            os.close(r_fd)
            os.close(w_fd)

    def test_color_no_color_osc8_and_invalid_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            bpath = pathlib.Path(tmp) / "BOARD.md"
            bpath.write_text(RICH_BOARD, encoding="utf-8")
            env = dict(os.environ, BOARD_NOW="2026-12-10 10:00")
            env.pop("NO_COLOR", None)
            linked = subprocess.check_output(
                [sys.executable, "-I", str(KIT / "board_view.py"),
                 "--board", str(bpath), "--color", "--links",
                 "--repo-url", "https://github.com/acme/atlas", "--width", "62"],
                env=env,
            ).decode("utf-8")
            self.assertIn("\033[1;33m", linked)
            self.assertIn("\033[94m#412\033[0m", linked)
            self.assertIn("\033]8;;https://github.com/acme/atlas/pull/412\033\\", linked)
            plain = subprocess.check_output(
                [sys.executable, "-I", str(KIT / "board_view.py"),
                 "--board", str(bpath), "--plain",
                 "--repo-url", "https://github.com/acme/atlas", "--width", "62"],
                env=env,
            ).decode("utf-8")
            self.assertNotIn("\033[", plain)
            self.assertNotIn("\033]8;", plain)
            self.assertEqual(re.sub(r"\033\]8;;[^\033]*\033\\|\033\[[0-9;]*m", "", linked), plain)
            nc = subprocess.check_output(
                [sys.executable, "-I", str(KIT / "board_view.py"),
                 "--board", str(bpath), "--color", "--links",
                 "--repo-url", "https://github.com/acme/atlas", "--width", "62"],
                env=dict(env, NO_COLOR="1"),
            ).decode("utf-8")
            self.assertNotIn("\033[", nc)
            self.assertIn("\033]8;;https://github.com/acme/atlas/pull/412\033\\", nc)
            for bad_args in (["--filter", "bogus"], ["--width", "0"], ["--repo-url", "not-a-url"]):
                res = subprocess.run(
                    [sys.executable, "-I", str(KIT / "board_view.py"), "--board", str(bpath)] + bad_args,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                )
                self.assertNotEqual(res.returncode, 0, bad_args)

    def test_prompts_open_block_armed_empty_stale_absent_and_filters(self):
        now_dt = datetime.datetime(2026, 12, 10, 10, 0)
        now_ep = time.mktime(now_dt.timetuple())
        # 1. Missing/unarmed watcher state -> shows no-watcher-armed notice (never looks like armed-empty).
        p_abs = board_view.parse_watcher_prompts(None, now=now_dt, check_pid=False)
        self.assertEqual(p_abs["status"], "stale")
        self.assertEqual(p_abs["prompts"], [])
        lines_abs = [board_view.spans_plain(e["spans"]) for e in board_view.render_entries(
            RICH_BOARD, 80, now=now_dt, prompts=p_abs
        )]
        self.assertEqual(lines_abs[0], "Prompts open: no watcher armed")
        self.assertEqual(lines_abs[2], "▾ WAITING ON YOU (2)")

        # 2. Armed with empty open dict -> renders nothing extra.
        p_empty = board_view.parse_watcher_prompts(
            {"pid": os.getpid(), "beat": now_ep - 5, "open": {}}, now=now_dt, check_pid=False
        )
        self.assertEqual(p_empty["status"], "armed")
        self.assertEqual(p_empty["prompts"], [])
        lines_empty = [board_view.spans_plain(e["spans"]) for e in board_view.render_entries(
            RICH_BOARD, 80, now=now_dt, prompts=p_empty
        )]
        self.assertEqual(lines_empty[0], "▾ WAITING ON YOU (2)")

        # 3. Armed with open prompts (agy, copilot, claude, legacy 2-elem, control chars) -> longest-waiting first.
        entry = {
            "pid": os.getpid(),
            "beat": now_ep - 3,
            "open": {
                "orc-20-agy": [now_ep - 260, None, "Herdr pane w1:p2"],
                "orc-10-cld": [now_ep - 95, 100.0, "`claude attach abcd1234`"],
                "orc-88-cop": [now_ep - 3900, None, "Herdr pane w2:p3\x1b[31m"],
                "orc-legacy": [now_ep - 20, None],
                "bad-nan": [float("nan"), None, "x"],
                "bad-where": [now_ep - 10, None, 42],
            },
        }
        p_open = board_view.parse_watcher_prompts(entry, now=now_dt, check_pid=False)
        self.assertEqual(p_open["status"], "armed")
        self.assertEqual([x["session"] for x in p_open["prompts"]], [
            "orc-88-cop", "orc-20-agy", "orc-10-cld", "orc-legacy"
        ])
        for width in (15, 30, 60, 100):
            entries = board_view.render_entries(RICH_BOARD, width, now=now_dt, prompts=p_open)
            plain_lines = [board_view.spans_plain(e["spans"]) for e in entries]
            self.assertTrue(all(board_view.str_width(l) <= width for l in plain_lines), width)
            self.assertTrue(all("\x1b" not in l for l in plain_lines), width)
        entries80 = board_view.render_entries(RICH_BOARD, 80, now=now_dt, prompts=p_open)
        pl80 = [board_view.spans_plain(e["spans"]) for e in entries80]
        self.assertEqual(pl80[0], "▾ PROMPTS OPEN (4)")
        self.assertEqual(pl80[1], "  88-cop  1h05m  Herdr pane w2:p3[31m")
        self.assertEqual(pl80[2], "  20-agy  4m  Herdr pane w1:p2")
        self.assertEqual(pl80[3], "  10-cld  1m  claude attach abcd1234")
        self.assertEqual(pl80[4], "  legacy  0m")
        self.assertEqual(pl80[6], "▾ WAITING ON YOU (2)")

        # Narrow pane wraps long Claude attach target AND preserves waited minutes on long worker names.
        p_long = board_view.parse_watcher_prompts(
            {"pid": os.getpid(), "beat": now_ep - 2, "open": {
                "orc-very-long-worker-name-10-cld": [
                    now_ep - 260, 100.0,
                    "`CLAUDE_CONFIG_DIR=/cfg/account-long claude attach abcd1234`",
                ],
            }},
            now=now_dt, check_pid=False,
        )
        narrow_lines = [board_view.spans_plain(e["spans"]) for e in board_view.render_entries(
            RICH_BOARD, 26, now=now_dt, prompts=p_long
        )]
        self.assertTrue(all(board_view.str_width(l) <= 26 for l in narrow_lines))
        self.assertIn("4m", narrow_lines[1])
        self.assertIn("abcd1234", "\n".join(narrow_lines))

        # Unread open entries (open_unread) are suppressed from PROMPTS OPEN and noted as unread.
        p_unread = board_view.parse_watcher_prompts(
            {"pid": os.getpid(), "beat": now_ep - 2,
             "open": {"orc-20-agy": [now_ep - 300, None, "Herdr pane w1:p2"]},
             "open_unread": ["orc-20-agy"]},
            now=now_dt, check_pid=False,
        )
        self.assertEqual(p_unread["prompts"], [])
        self.assertEqual(p_unread["unread"], ["orc-20-agy"])
        ulines = [board_view.spans_plain(e["spans"]) for e in board_view.render_entries(
            RICH_BOARD, 80, now=now_dt, prompts=p_unread
        )]
        self.assertEqual(ulines[0], "Prompts unread (source not checked): 20-agy")
        self.assertFalse(any("PROMPTS OPEN" in l or "Herdr pane w1:p2" in l for l in ulines))

        # Folding prompts collapses to header.
        folded = [board_view.spans_plain(e["spans"]) for e in board_view.render_entries(
            RICH_BOARD, 80, now=now_dt, folds={"prompts"}, prompts=p_open
        )]
        self.assertEqual(folded[0], "▸ PROMPTS OPEN (4)  (click to show)")
        self.assertFalse(any("Herdr pane w1:p2" in l for l in folded))

        # Vendor filters: agy shows only agy, claude shows only claude, you/live keep all.
        agy_lines = "\n".join(board_view.spans_plain(e["spans"]) for e in board_view.render_entries(
            RICH_BOARD, 80, now=now_dt, flt="agy", prompts=p_open
        ))
        self.assertIn("▾ PROMPTS OPEN (1)", agy_lines)
        self.assertIn("20-agy  4m  Herdr pane w1:p2", agy_lines)
        self.assertNotIn("10-cld  1m", agy_lines)
        self.assertNotIn("88-cop", agy_lines)

        cld_lines = "\n".join(board_view.spans_plain(e["spans"]) for e in board_view.render_entries(
            RICH_BOARD, 80, now=now_dt, flt="claude", prompts=p_open
        ))
        self.assertIn("▾ PROMPTS OPEN (1)", cld_lines)
        self.assertIn("10-cld  1m  claude attach abcd1234", cld_lines)
        self.assertNotIn("20-agy  4m", cld_lines)
        self.assertNotIn("88-cop", cld_lines)

        # 4. Stale watcher (old beat, missing beat, future beat, dead PID, or zombie PID) shows warning and NO stale prompts!
        stale_cases = (
            ({"pid": os.getpid(), "beat": now_ep - 720,
              "open": {"orc-20-agy": [now_ep - 800, None, "Herdr pane w1:p2"]}},
             "Prompts open: no watcher armed (state 12m old)"),
            ({"pid": os.getpid(), "open": {"orc-20-agy": [now_ep - 800, None, "Herdr pane w1:p2"]}},
             "Prompts open: no watcher armed"),
            ({"pid": os.getpid(), "beat": now_ep + 3600,
              "open": {"orc-20-agy": [now_ep - 10, None, "Herdr pane w1:p2"]}},
             "Prompts open: no watcher armed"),
        )
        for raw_entry, expected_line in stale_cases:
            pst = board_view.parse_watcher_prompts(raw_entry, now=now_dt, check_pid=False)
            self.assertEqual(pst["status"], "stale")
            self.assertEqual(pst["prompts"], [])
            slines = [board_view.spans_plain(e["spans"]) for e in board_view.render_entries(
                RICH_BOARD, 80, now=now_dt, prompts=pst
            )]
            self.assertEqual(slines[0], expected_line)
            self.assertFalse(any("Herdr pane w1:p2" in l for l in slines))
        # Dead PID with fresh beat must also be treated as stale when check_pid=True.
        dead = board_view.parse_watcher_prompts(
            {"pid": 999999999, "pid_start": "1", "beat": now_ep - 2,
             "open": {"orc-20-agy": [now_ep - 60, None, "Herdr pane w1:p2"]}},
            now=now_dt, check_pid=True,
        )
        self.assertEqual(dead["status"], "stale")
        self.assertEqual(dead["prompts"], [])
        # Zombie PID ('Z' in /proc/<pid>/stat) with matching start time must also be treated as stale.
        with tempfile.TemporaryDirectory() as fproc:
            zdir = pathlib.Path(fproc) / "4242"
            zdir.mkdir()
            zfields = ["Z", "1"] + ["0"] * 17 + ["987654", "0"]
            (zdir / "stat").write_text("4242 (python3) " + " ".join(zfields) + "\n", encoding="utf-8")
            old_bp = os.environ.get("BOARD_PROC")
            os.environ["BOARD_PROC"] = fproc
            try:
                zombie = board_view.parse_watcher_prompts(
                    {"pid": 4242, "pid_start": "987654", "beat": now_ep - 2,
                     "open": {"orc-20-agy": [now_ep - 60, None, "Herdr pane w1:p2"]}},
                    now=now_dt, check_pid=True,
                )
            finally:
                if old_bp is None:
                    os.environ.pop("BOARD_PROC", None)
                else:
                    os.environ["BOARD_PROC"] = old_bp
        self.assertEqual(zombie["status"], "stale")
        self.assertEqual(zombie["prompts"], [])

    def test_prompts_open_cli_and_symlink_safety(self):
        with tempfile.TemporaryDirectory() as tmp:
            tdir = pathlib.Path(tmp)
            bpath = tdir / "BOARD.md"
            bpath.write_text(RICH_BOARD, encoding="utf-8")
            agystate = tdir / "agystate"
            agystate.mkdir()
            wfile = agystate / "watcher.json"
            bkey = os.path.realpath(str(bpath))
            now_ep = time.time()
            # Missing watcher.json -> prints no-watcher-armed warning.
            env = dict(os.environ, BOARD_AGY_STATE=str(agystate), BOARD_PROC="/proc")
            out_miss = subprocess.check_output(
                [sys.executable, "-I", str(KIT / "board_view.py"),
                 "--board", str(bpath), "--plain", "--width", "80"],
                env=env,
            ).decode("utf-8")
            self.assertTrue(out_miss.startswith("Prompts open: no watcher armed\n"))

            # Read our own /proc/<pid>/stat start time for live PID check.
            stat_raw = pathlib.Path("/proc", str(os.getpid()), "stat").read_text(encoding="utf-8")
            pstart = stat_raw[stat_raw.rfind(")") + 1:].split()[19]
            wfile.write_text(json.dumps({bkey: {
                "pid": os.getpid(), "pid_start": pstart, "beat": now_ep,
                "open": {"orc-20-agy": [now_ep - 190, None, "Herdr pane w1:p2"]},
            }}), encoding="utf-8")
            out = subprocess.check_output(
                [sys.executable, "-I", str(KIT / "board_view.py"),
                 "--board", str(bpath), "--plain", "--width", "80"],
                env=env,
            ).decode("utf-8")
            self.assertIn("▾ PROMPTS OPEN (1)", out)
            self.assertIn("20-agy  3m  Herdr pane w1:p2", out)

            # Stale beat via --watcher flag hides stale prompt and prints warning.
            wfile.write_text(json.dumps({bkey: {
                "pid": os.getpid(), "pid_start": pstart, "beat": now_ep - 900,
                "open": {"orc-20-agy": [now_ep - 1000, None, "Herdr pane w1:p2"]},
            }}), encoding="utf-8")
            out_stale = subprocess.check_output(
                [sys.executable, "-I", str(KIT / "board_view.py"),
                 "--board", str(bpath), "--watcher", str(wfile), "--plain", "--width", "80"],
                env=env,
            ).decode("utf-8")
            self.assertIn("Prompts open: no watcher armed (state 15m old)", out_stale)
            self.assertNotIn("Herdr pane w1:p2", out_stale)

            # Symlinked watcher.json is ignored safely -> treated as no watcher armed.
            sym = tdir / "watcher_link.json"
            sym.symlink_to(wfile)
            self.assertIsNone(board_view.read_watcher_entry(str(sym), str(bpath)))
            out_sym = subprocess.check_output(
                [sys.executable, "-I", str(KIT / "board_view.py"),
                 "--board", str(bpath), "--watcher", str(sym), "--plain", "--width", "80"],
                env=env,
            ).decode("utf-8")
            self.assertTrue(out_sym.startswith("Prompts open: no watcher armed\n"))
            self.assertNotIn("Herdr pane w1:p2", out_sym)

    def test_messages_block_states_filters_folding_and_widths(self):
        now_dt = datetime.datetime(2026, 12, 10, 10, 0)
        now_ep = time.mktime(now_dt.timetuple())
        # Empty / None -> hidden completely.
        lines_none = [board_view.spans_plain(e["spans"]) for e in board_view.render_entries(
            RICH_BOARD, 80, now=now_dt, messages=[]
        )]
        self.assertEqual(lines_none[0], "▾ WAITING ON YOU (2)")
        self.assertFalse(any("MESSAGES" in l for l in lines_none))

        # Settled / acknowledged / notice records only -> hidden completely.
        settled = [
            {"id": "d1", "kind": "send", "status": "delivered", "recipient": "orc-10-cld",
             "written_epoch": now_ep - 60, "preview": "already done", "acknowledged": False},
            {"id": "n1", "kind": "prompt", "status": "notice", "recipient": "orchestrator",
             "written_epoch": now_ep - 60, "reason": "prompt open", "acknowledged": False},
            {"id": "a1", "kind": "send", "status": "failed", "recipient": "orc-10-cld",
             "written_epoch": now_ep - 120, "preview": "acked fail", "acknowledged": True},
            {"id": "a2", "kind": "send", "status": "queued", "recipient": "orc-20-agy",
             "written_epoch": now_ep - 120, "preview": "acked queue", "acknowledged": True},
        ]
        self.assertEqual(board_view.parse_sends_messages(settled, now=now_dt), [])

        # Unsettled records across all four states + peer + malformed fields + control chars.
        raw_recs = [
            {"id": "q-new", "kind": "send", "status": "queued", "vendor": "agy",
             "sender": "orchestrator", "recipient": "orc-20-agy",
             "written_at": "2026-12-10 09:56", "written_epoch": now_ep - 240,
             "delivery_mode": "mailbox_hook", "reason_kind": "dialog",
             "reason": "dialog open", "preview": "Rebase #419 and run tests\x1b[31m",
             "acknowledged": False},
            {"id": "q-old", "kind": "peer", "status": "queued", "vendor": "claude",
             "sender": "orc-20-agy", "recipient": "orc-10-cld",
             "written_at": "2026-12-10 08:55", "written_epoch": now_ep - 3900,
             "delivery_mode": "mailbox_hook", "preview": ".kit-messages/peer.md",
             "acknowledged": False},
            {"id": "p-live", "kind": "send", "status": "pending", "vendor": "claude",
             "sender": "orchestrator", "recipient": "orc-10-cld",
             "written_at": "2026-12-10 09:59", "written_epoch": now_ep - 20,
             "preview": "Go ahead on PR #412", "acknowledged": False},
            {"id": "u-1", "kind": "send", "status": "unsure", "vendor": "copilot",
             "sender": "orchestrator", "recipient": "orc-88-cop",
             "written_at": "2026-12-08 09:00", "written_epoch": now_ep - 90000,
             "finished_at": "2026-12-08 09:01", "reason_kind": "no_answer",
             "reason": "no answer from Herdr", "preview": "Check status", "acknowledged": False},
            {"id": "f-1", "kind": "send", "status": "failed", "vendor": "agy",
             "sender": "orchestrator", "recipient": "orc-40-agy",
             "written_at": "2026-12-10 09:48", "written_epoch": float("nan"),
             "finished_at": "2026-12-10 09:48", "reason_kind": "stopped",
             "reason": "worker is stopped", "preview": "Address review on #415",
             "acknowledged": False},
            {"id": "bad-types", "kind": 123, "status": "queued", "recipient": ["bad"],
             "worker": "orc-50", "written_epoch": "bad", "waited_seconds": 600,
             "preview": 42, "reason": "fallback reason", "acknowledged": False},
            {"id": "list-status", "status": ["queued"], "recipient": "orc-10-cld"},
            {"id": "huge-ts", "status": "queued", "recipient": "orc-10-cld",
             "written_epoch": 10 ** 400, "preview": "huge int timestamp"},
            {"id": "nul-ack", "status": "queued", "recipient": "orc-10-cld",
             "worker": "orc-10-cld", "ack_id": "bad\x00id",
             "written_epoch": now_ep - 60, "preview": "nul ack safe"},
            "not-a-dict",
        ]
        msgs = board_view.parse_sends_messages(raw_recs, now=now_dt)
        # Urgency order: failed, unsure, pending, queued (longest waiting first, including
        # waited_seconds fallback: q-old 1h05m > bad-types 10m > q-new 4m > nul-ack 1m > huge-ts no wait).
        self.assertEqual(
            [m["id"] for m in msgs],
            ["f-1", "u-1", "p-live", "q-old", "bad-types", "q-new", "nul-ack", "huge-ts"],
        )
        # _sends_sig safely ignores embedded NUL in ack_id against a real temp sends/ folder.
        targets_with_nul = board_view._sends_watch_targets(raw_recs)
        with tempfile.TemporaryDirectory() as stmp:
            (pathlib.Path(stmp) / "sends").mkdir()
            old_state = os.environ.get("BOARD_AGY_STATE")
            os.environ["BOARD_AGY_STATE"] = stmp
            try:
                sig_res = board_view._sends_sig(targets_with_nul)
                self.assertIsNotNone(sig_res)
            finally:
                if old_state is None:
                    os.environ.pop("BOARD_AGY_STATE", None)
                else:
                    os.environ["BOARD_AGY_STATE"] = old_state

        # Distinct raw send IDs that normalize to identical display text still get distinct keys.
        same_disp = board_view.parse_sends_messages([
            {"id": "a b", "status": "queued", "recipient": "orc-10-cld", "written_epoch": now_ep - 60},
            {"id": "a  b", "status": "queued", "recipient": "orc-10-cld", "written_epoch": now_ep - 60},
        ], now=now_dt)
        sd_entries = [
            e for e in board_view.render_entries(RICH_BOARD, 80, now=now_dt, messages=same_disp)
            if (e.get("item") or {}).get("kind") == "message"
        ]
        self.assertEqual(len({e["item"]["key"] for e in sd_entries}), 2)

        # Duplicate Active / Decision rows get distinct stable keys so removing row 1 does not shift row 2's key.
        dup_act_md = (
            "# Board\n\n## Waiting on owner\n\n"
            "| # | Session | Question | Asked |\n|---|---|---|---|\n"
            "| D1 | `orc-10-cld` | Q one? | 2026-12-10 07:00 |\n"
            "| D1 | `orc-10-cld` | Q two? | 2026-12-10 08:00 |\n\n"
            "## Active\n\n"
            "| Session | State | Session id |\n|---|---|---|\n"
            "| `orc-10-cld` | running | id-a |\n"
            "| `orc-10-cld` | running | id-b |\n"
        )
        dup_data = board_view.parse_board(dup_act_md, now=now_dt)
        self.assertNotEqual(dup_data["active"][0]["key"], dup_data["active"][1]["key"])
        self.assertNotEqual(dup_data["decisions"][0]["key"], dup_data["decisions"][1]["key"])
        one_left_md = (
            "# Board\n\n## Waiting on owner\n\n"
            "| # | Session | Question | Asked |\n|---|---|---|---|\n"
            "| D1 | `orc-10-cld` | Q two? | 2026-12-10 08:00 |\n\n"
            "## Active\n\n"
            "| Session | State | Session id |\n|---|---|---|\n"
            "| `orc-10-cld` | running | id-b |\n"
        )
        one_left = board_view.parse_board(one_left_md, now=now_dt)
        self.assertNotEqual(dup_data["active"][0]["key"], one_left["active"][0]["key"])
        self.assertNotEqual(dup_data["decisions"][0]["key"], one_left["decisions"][0]["key"])

        for width in (15, 20, 28, 45, 60, 80, 120):
            entries = board_view.render_entries(RICH_BOARD, width, now=now_dt, messages=msgs)
            plain_lines = [board_view.spans_plain(e["spans"]) for e in entries]
            self.assertTrue(all(board_view.str_width(l) <= width for l in plain_lines), width)
            self.assertTrue(all("\x1b" not in l for l in plain_lines), width)

        # At width 28, full recipient ("20-agy"), state, wait time, and preview are all preserved.
        narrow28 = board_view.render_entries(RICH_BOARD, 28, now=now_dt, messages=[msgs[5]])
        n28_joined = "\n".join(
            board_view.spans_plain(e["spans"]) for e in narrow28 if (e.get("item") or {}).get("kind") == "message"
        )
        self.assertIn("20-agy", n28_joined)
        self.assertIn("4m", n28_joined)
        self.assertIn("queued (unread)", n28_joined)
        self.assertIn("Rebase", n28_joined)

        # Even at width 15, narrow wrapping preserves recipient, state (queued + unread), wait time, and preview
        # for both normal sends and peer sends (including the peer's message text, not only "from <sender>").
        narrow15 = board_view.render_entries(RICH_BOARD, 15, now=now_dt, messages=[msgs[5]])
        n15_items = [e for e in narrow15 if e.get("item") and e["item"]["kind"] == "message"]
        n15_joined = "\n".join(board_view.spans_plain(e["spans"]) for e in n15_items)
        self.assertTrue(all(e["item"]["key"] == ("message", "q-new") for e in n15_items))
        self.assertIn("20-agy", n15_joined)
        self.assertIn("4m", n15_joined)
        self.assertIn("queued", n15_joined)
        self.assertIn("(unread)", n15_joined)
        self.assertIn("Rebase", n15_joined)

        peer15 = board_view.render_entries(RICH_BOARD, 15, now=now_dt, messages=[msgs[3]])
        p15_joined = "\n".join(
            board_view.spans_plain(e["spans"]) for e in peer15 if (e.get("item") or {}).get("kind") == "message"
        )
        self.assertIn("10-cld", p15_joined)
        self.assertIn("1h05m", p15_joined)
        self.assertIn("queued", p15_joined)
        self.assertIn("(unread)", p15_joined)
        self.assertIn("from 20-agy", p15_joined)
        self.assertIn(".kit-", p15_joined)

        # A failed/unsure record that still has a live orch/ file shows Remove (withdraws unread).
        f_orch = dict(msgs[0], has_live_orch=True)
        f_orch_item = dict(f_orch, kind="message", rec_kind="send", base="40", suffix="-agy")
        f_orch_det = "\n".join(board_view.spans_plain(s) for s in board_view.build_detail_lines(f_orch_item, 80))
        self.assertIn("Remove:  board.py sends --ack f-1 (withdraws unread)", f_orch_det)

        entries90 = board_view.render_entries(
            RICH_BOARD, 90, now=now_dt, default_repo_url="https://github.com/acme/atlas", messages=msgs
        )
        pl90 = [board_view.spans_plain(e["spans"]) for e in entries90]
        self.assertEqual(pl90[0], "▾ MESSAGES (8)")
        self.assertEqual(entries90[0]["spans"][0][1], "blocked")
        self.assertEqual(pl90[1], "  40-agy  failed  12m  Address review on #415")
        self.assertEqual(pl90[2], "  88-cop  unsure  1d1h  Check status")
        self.assertEqual(pl90[3], "  10-cld  pending  <1m  Go ahead on PR #412")
        self.assertEqual(pl90[4], "  10-cld  queued (unread)  1h05m  from 20-agy: .kit-messages/peer.md")
        self.assertEqual(pl90[5], "  50  queued (unread)  10m  fallback reason")
        self.assertEqual(pl90[6], "  20-agy  queued (unread)  4m  Rebase #419 and run tests[31m")
        self.assertEqual(pl90[7], "  10-cld  queued (unread)  1m  nul ack safe")
        self.assertEqual(pl90[8], "  10-cld  queued (unread)  huge int timestamp")
        self.assertEqual(pl90[10], "▾ WAITING ON YOU (2)")

        # Non-urgent header uses "you" style (not "blocked").
        non_urgent = [m for m in msgs if m["status"] in ("pending", "queued")]
        nu_entries = board_view.render_entries(RICH_BOARD, 90, now=now_dt, messages=non_urgent)
        self.assertEqual(nu_entries[0]["spans"][0][1], "you")

        # Narrow pane wraps preview onto continuation line keeping the same clickable item.
        narrow = board_view.render_entries(RICH_BOARD, 34, now=now_dt, messages=[msgs[5]])
        n_items = [e for e in narrow if e.get("item") and e["item"]["kind"] == "message"]
        self.assertEqual(len(n_items), 2)
        self.assertEqual(n_items[0]["item"]["key"], n_items[1]["item"]["key"])
        self.assertIn("queued (unread)", board_view.spans_plain(n_items[0]["spans"]))
        self.assertIn("Rebase", board_view.spans_plain(n_items[1]["spans"]))

        # Folding collapses MESSAGES to header.
        folded = [board_view.spans_plain(e["spans"]) for e in board_view.render_entries(
            RICH_BOARD, 80, now=now_dt, folds={"messages"}, messages=msgs
        )]
        self.assertEqual(folded[0], "▸ MESSAGES (8)  (click to show)")
        self.assertFalse(any("queued (unread)" in l for l in folded))

        # Vendor filtering (agy / claude) and hiding when filter empties the block.
        agy_out = "\n".join(board_view.spans_plain(e["spans"]) for e in board_view.render_entries(
            RICH_BOARD, 90, now=now_dt, flt="agy", messages=msgs
        ))
        self.assertIn("▾ MESSAGES (2)", agy_out)
        self.assertIn("40-agy  failed", agy_out)
        self.assertIn("20-agy  queued (unread)", agy_out)
        self.assertNotIn("88-cop", agy_out)
        self.assertNotIn("10-cld  pending", agy_out)

        cld_only_hidden = "\n".join(board_view.spans_plain(e["spans"]) for e in board_view.render_entries(
            RICH_BOARD, 90, now=now_dt, flt="claude", messages=[msgs[0]]
        ))
        self.assertNotIn("MESSAGES", cld_only_hidden)

        # Detail lines for queued vs failed message and prompt items include fields, linked Active row, and URLs.
        msg_item = entries90[6]["item"]
        self.assertEqual(msg_item["kind"], "message")
        mdet = "\n".join(board_view.spans_plain(s) for s in board_view.build_detail_lines(
            msg_item, 80, repo_url="https://github.com/acme/atlas", known_prs={"419"}
        ))
        self.assertIn("queued (unread) (dialog)", mdet)
        self.assertIn("To:      orc-20-agy", mdet)
        self.assertIn("From:    orchestrator", mdet)
        self.assertIn("Kind:    send [mailbox_hook]", mdet)
        self.assertIn("Message: Rebase #419 and run tests[31m", mdet)
        self.assertIn("Reason:  dialog open", mdet)
        self.assertIn("Send id: q-new", mdet)
        self.assertIn("Remove:  board.py sends --ack q-new (withdraws unread)", mdet)
        self.assertIn("Handoff: active/b.md", mdet)
        self.assertIn("https://github.com/acme/atlas/pull/419", mdet)
        fdet = "\n".join(board_view.spans_plain(s) for s in board_view.build_detail_lines(
            entries90[1]["item"], 80, repo_url="https://github.com/acme/atlas", known_prs={"415"}
        ))
        self.assertIn("Ack:     board.py sends --ack f-1", fdet)

        # _messages_view_key detects vendor/worker/row/written_at changes.
        m_copy = dict(msgs[5], vendor="claude")
        self.assertNotEqual(board_view._messages_view_key([msgs[5]]), board_view._messages_view_key([m_copy]))
        m_copy2 = dict(msgs[5], written_at="2026-12-10 09:57")
        self.assertNotEqual(board_view._messages_view_key([msgs[5]]), board_view._messages_view_key([m_copy2]))

        p_open = board_view.parse_watcher_prompts(
            {"pid": os.getpid(), "beat": now_ep - 2,
             "open": {"orc-20-agy": [now_ep - 260, None, "Herdr pane w1:p2"]}},
            now=now_dt, check_pid=False,
        )
        p_entries = board_view.render_entries(
            RICH_BOARD, 80, now=now_dt, default_repo_url="https://github.com/acme/atlas", prompts=p_open
        )
        p_item = p_entries[1]["item"]
        self.assertEqual(p_item["kind"], "prompt")
        pdet = "\n".join(board_view.spans_plain(s) for s in board_view.build_detail_lines(
            p_item, 80, repo_url="https://github.com/acme/atlas", known_prs={"419"}
        ))
        self.assertIn("Waited:  4m", pdet)
        self.assertIn("Where:   Herdr pane w1:p2", pdet)
        self.assertIn("Handoff: active/b.md", pdet)
        self.assertIn("https://github.com/acme/atlas/pull/419", pdet)

        help_text = " ".join(
            " ".join(board_view.spans_plain(s) for s in board_view.build_help_lines(90)).split()
        )
        self.assertIn("click any row", help_text)
        self.assertIn("click outside", help_text)

    def test_messages_cli_reads_sends_acks_and_unreadable_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            tdir = pathlib.Path(tmp)
            bpath = tdir / "BOARD.md"
            bpath.write_text(RICH_BOARD, encoding="utf-8")
            other_board = tdir / "OTHER.md"
            other_board.write_text(RICH_BOARD, encoding="utf-8")
            agystate = tdir / "agystate"
            agystate.mkdir()
            stat_raw = pathlib.Path("/proc", str(os.getpid()), "stat").read_text(encoding="utf-8")
            pstart = stat_raw[stat_raw.rfind(")") + 1:].split()[19]
            bkey = os.path.realpath(str(bpath))
            now_ep = time.time()
            (agystate / "watcher.json").write_text(json.dumps({bkey: {
                "pid": os.getpid(), "pid_start": pstart, "beat": now_ep, "open": {},
            }}), encoding="utf-8")
            env = dict(os.environ, BOARD_AGY_STATE=str(agystate), BOARD_PROC="/proc")

            # 1. Missing sends/ folder -> hidden, exits 0.
            out_miss = subprocess.check_output(
                [sys.executable, "-I", str(KIT / "board_view.py"),
                 "--board", str(bpath), "--plain", "--width", "90"],
                env=env,
            ).decode("utf-8")
            self.assertTrue(out_miss.startswith("▾ WAITING ON YOU (2)\n"))
            self.assertNotIn("MESSAGES", out_miss)

            # 2. Symlinked sends/ folder -> safely ignored, hidden.
            real_else = tdir / "real_sends"
            real_else.mkdir()
            (real_else / "sym-rec.json").write_text(json.dumps({
                "id": "sym-rec", "kind": "send", "board": bkey, "status": "queued",
                "recipient": "orc-10-cld", "written_epoch": now_ep - 120,
                "preview": "should never show", "acknowledged": False,
            }), encoding="utf-8")
            sends_dir = agystate / "sends"
            sends_dir.symlink_to(real_else)
            out_symdir = subprocess.check_output(
                [sys.executable, "-I", str(KIT / "board_view.py"),
                 "--board", str(bpath), "--plain", "--width", "90"],
                env=env,
            ).decode("utf-8")
            self.assertNotIn("MESSAGES", out_symdir)
            self.assertNotIn("should never show", out_symdir)
            sends_dir.unlink()

            # 3. Real sends/ with every state + mailbox acks/ + orch/ + corrupt/unreadable files.
            sends_dir.mkdir()
            mb_w10 = agystate / "mailbox" / "orc-10-cld"
            mb_w20 = agystate / "mailbox" / "orc-20-agy"
            for d in (mb_w10 / "acks", mb_w10 / "orch", mb_w20 / "acks", mb_w20 / "orch"):
                d.mkdir(parents=True)

            def put_send(rec):
                p = sends_dir / ("%s.json" % rec["id"])
                p.write_text(json.dumps(rec), encoding="utf-8")
                return p

            # Live pending (this process PID).
            put_send({
                "id": "send-pend-live", "kind": "send", "board": bkey, "status": "pending",
                "vendor": "claude", "sender": "orchestrator", "recipient": "orc-10-cld",
                "worker": "orc-10-cld", "pid": os.getpid(), "pid_start": pstart,
                "written_at": "2026-12-17 10:00", "written_epoch": now_ep - 15,
                "preview": "Live pending text", "acknowledged": False,
            })
            # Dead pending whose file still sits in orch/ -> promoted to queued (unread).
            put_send({
                "id": "send-pend-orch", "kind": "send", "board": bkey, "status": "pending",
                "vendor": "agy", "sender": "orchestrator", "recipient": "orc-20-agy",
                "worker": "orc-20-agy", "pid": 999999999, "pid_start": "1",
                "written_at": "2026-12-17 09:55", "written_epoch": now_ep - 300,
                "preview": "Still in orch queue", "acknowledged": False,
            })
            (mb_w20 / "orch" / "send-pend-orch.json").write_text('{"id":"send-pend-orch"}', encoding="utf-8")
            # Dead pending with neither orch/ nor acks/ -> promoted to failed (process_died).
            put_send({
                "id": "send-pend-dead", "kind": "send", "board": bkey, "status": "pending",
                "vendor": "agy", "sender": "orchestrator", "recipient": "orc-40-agy",
                "worker": "orc-40-agy", "pid": 999999998, "pid_start": "1",
                "written_at": "2026-12-17 09:50", "written_epoch": now_ep - 600,
                "preview": "Sender died mid-flight", "acknowledged": False,
            })
            # Queued unread (no ack).
            put_send({
                "id": "send-q-unread", "kind": "send", "board": bkey, "status": "queued",
                "vendor": "agy", "sender": "orchestrator", "recipient": "orc-20-agy",
                "worker": "orc-20-agy", "delivery_mode": "mailbox_hook",
                "written_at": "2026-12-17 09:52", "written_epoch": now_ep - 480,
                "preview": "Queued unread message", "acknowledged": False,
            })
            # Queued WITH mailbox ack -> promoted to delivered by read_sends -> MUST NOT appear!
            put_send({
                "id": "send-q-acked", "kind": "send", "board": bkey, "status": "queued",
                "vendor": "claude", "sender": "orchestrator", "recipient": "orc-10-cld",
                "worker": "orc-10-cld", "delivery_mode": "mailbox_hook",
                "written_at": "2026-12-17 09:40", "written_epoch": now_ep - 1200,
                "preview": "Already acked via hook", "acknowledged": False,
            })
            (mb_w10 / "acks" / "send-q-acked.json").write_text(
                json.dumps({"id": "send-q-acked", "injected_epoch": now_ep - 1100, "event": "PostToolUse"}),
                encoding="utf-8",
            )
            # Failed unacknowledged and unsure unacknowledged -> shown.
            put_send({
                "id": "send-failed", "kind": "send", "board": bkey, "status": "failed",
                "vendor": "claude", "sender": "orchestrator", "recipient": "orc-30-cld",
                "written_at": "2026-12-17 09:45", "written_epoch": now_ep - 900,
                "reason": "worker stopped", "preview": "Failed send text", "acknowledged": False,
            })
            put_send({
                "id": "send-unsure", "kind": "send", "board": bkey, "status": "unsure",
                "vendor": "claude", "sender": "orchestrator", "recipient": "orc-50",
                "written_at": "2026-12-17 09:46", "written_epoch": now_ep - 840,
                "reason": "no answer from Herdr", "preview": "Unsure send text", "acknowledged": False,
            })
            # Acknowledged failed, notice, delivered, and another board -> MUST NOT appear!
            put_send({
                "id": "send-failed-ack", "kind": "send", "board": bkey, "status": "failed",
                "recipient": "orc-30-cld", "written_epoch": now_ep - 500,
                "preview": "Acked failure hidden", "acknowledged": True,
            })
            put_send({
                "id": "notice-1", "kind": "idle", "board": bkey, "status": "notice",
                "recipient": "orchestrator", "written_epoch": now_ep - 500,
                "reason": "Idle notice hidden", "acknowledged": False,
            })
            put_send({
                "id": "send-other-board", "kind": "send", "board": os.path.realpath(str(other_board)),
                "status": "queued", "recipient": "orc-10-cld",
                "written_epoch": now_ep - 100, "preview": "Other board hidden", "acknowledged": False,
            })

            # Unreadable, corrupt, deeply nested (send + ack), wrong-typed, NUL board/ack_id,
            # overflow ack delta, huge-int, FIFO, directory, and symlinked files.
            (sends_dir / "corrupt.json").write_text("{not valid json", encoding="utf-8")
            (sends_dir / "bad-utf8.json").write_bytes(b"\xff\xfe\x00")
            (sends_dir / "deep.json").write_text("[" * 3000 + "]" * 3000, encoding="utf-8")
            (sends_dir / "bad-board.json").write_text(
                json.dumps({"id": "bad-board", "board": 12345, "status": "queued"}), encoding="utf-8"
            )
            (sends_dir / "nul-board.json").write_text(
                json.dumps({"id": "nul-board", "board": "bad\x00path", "address": "bad\x00addr", "status": "queued"}),
                encoding="utf-8",
            )
            (sends_dir / "nul-ack-rec.json").write_text(
                json.dumps({
                    "id": "nul-ack-rec", "board": bkey, "status": "queued", "worker": "orc-10-cld",
                    "ack_id": "bad\x00ack", "written_epoch": now_ep - 60, "acknowledged": True,
                }),
                encoding="utf-8",
            )
            (sends_dir / "ovf-ack.json").write_text(
                json.dumps({
                    "id": "ovf-ack", "kind": "send", "board": bkey, "status": "queued",
                    "worker": "orc-10-cld", "delivery_mode": "mailbox_hook",
                    "written_epoch": -1e308, "acknowledged": False,
                }),
                encoding="utf-8",
            )
            (mb_w10 / "acks" / "ovf-ack.json").write_text(
                json.dumps({"id": "ovf-ack", "injected_epoch": 1e308, "event": "PostToolUse"}),
                encoding="utf-8",
            )
            (sends_dir / "list-status.json").write_text(
                json.dumps({"id": "list-status", "board": bkey, "status": ["queued"]}), encoding="utf-8"
            )
            (sends_dir / "huge-epoch.json").write_text(
                '{"id": "huge-epoch", "board": %s, "status": "delivered", "written_epoch": %s}'
                % (json.dumps(bkey), "9" * 450),
                encoding="utf-8",
            )
            (sends_dir / "mismatch.json").write_text(
                json.dumps({"id": "other-id", "board": bkey, "status": "queued"}), encoding="utf-8"
            )
            (sends_dir / "subdir.json").mkdir()
            (sends_dir / "link-rec.json").symlink_to(real_else / "sym-rec.json")
            os.mkfifo(str(sends_dir / "fifo.json"))
            # Deeply nested mailbox ack must fail safely without discarding all send records.
            (mb_w20 / "acks" / "send-q-unread.json").write_text("[" * 3000 + "]" * 3000, encoding="utf-8")
            unreadable = sends_dir / "unreadable.json"
            if os.geteuid() != 0:
                unreadable.write_text(json.dumps({
                    "id": "unreadable", "board": bkey, "status": "queued", "preview": "nope"
                }), encoding="utf-8")
                unreadable.chmod(0o000)

            before_files = sorted(os.listdir(str(sends_dir)))
            before_orch = (mb_w20 / "orch" / "send-pend-orch.json").read_text(encoding="utf-8")
            try:
                out = subprocess.check_output(
                    [sys.executable, "-I", str(KIT / "board_view.py"),
                     "--board", str(bpath), "--plain", "--width", "100"],
                    env=env, timeout=10,
                ).decode("utf-8")
            finally:
                if unreadable.exists():
                    unreadable.chmod(0o644)

            # 6 unsettled records: failed (send-failed, send-pend-dead), unsure (send-unsure),
            # pending (send-pend-live), queued (send-q-unread, send-pend-orch).
            self.assertIn("▾ MESSAGES (6)", out)
            self.assertIn("30-cld  failed  15m  Failed send text", out)
            self.assertIn("40-agy  failed  10m  Sender died mid-flight", out)
            self.assertIn("50  unsure  14m  Unsure send text", out)
            self.assertIn("10-cld  pending  <1m  Live pending text", out)
            self.assertIn("20-agy  queued (unread)  8m  Queued unread message", out)
            self.assertIn("20-agy  queued (unread)  5m  Still in orch queue", out)
            for hidden in ("Already acked via hook", "Acked failure hidden",
                           "Idle notice hidden", "Other board hidden", "should never show"):
                self.assertNotIn(hidden, out)

            # Zombie sender PID on a pending record is promoted to failed (never stuck pending).
            fproc = tdir / "fproc"
            zdir = fproc / "5555"
            zdir.mkdir(parents=True)
            zfields = ["Z", "1"] + ["0"] * 17 + ["777777", "0"]
            (zdir / "stat").write_text("5555 (python3) " + " ".join(zfields) + "\n", encoding="utf-8")
            zstate = tdir / "zstate"
            (zstate / "sends").mkdir(parents=True)
            (zstate / "sends" / "z-pend.json").write_text(json.dumps({
                "id": "z-pend", "kind": "send", "board": bkey, "status": "pending",
                "vendor": "agy", "recipient": "orc-20-agy", "worker": "orc-20-agy",
                "pid": 5555, "pid_start": "777777",
                "written_at": "2026-12-17 09:50", "written_epoch": now_ep - 600,
                "preview": "Zombie sender text", "acknowledged": False,
            }), encoding="utf-8")
            out_z = subprocess.check_output(
                [sys.executable, "-I", str(KIT / "board_view.py"),
                 "--board", str(bpath), "--plain", "--width", "100"],
                env=dict(os.environ, BOARD_AGY_STATE=str(zstate), BOARD_PROC=str(fproc)),
            ).decode("utf-8")
            self.assertIn("20-agy  failed  10m  Zombie sender text", out_z)

            # Strictly read-only: sends/ and orch/ untouched (never acknowledges or withdraws).
            self.assertEqual(sorted(os.listdir(str(sends_dir))), before_files)
            self.assertEqual((mb_w20 / "orch" / "send-pend-orch.json").read_text(encoding="utf-8"), before_orch)
            self.assertFalse(json.loads((sends_dir / "send-failed.json").read_text(encoding="utf-8"))["acknowledged"])

    def test_load_sends_snapshot_invalidates_on_mid_read_arrival(self):
        with tempfile.TemporaryDirectory() as tmp:
            tdir = pathlib.Path(tmp)
            bpath = tdir / "BOARD.md"
            bpath.write_text(RICH_BOARD, encoding="utf-8")
            agystate = tdir / "agystate"
            sdir = agystate / "sends"
            sdir.mkdir(parents=True)
            bkey = os.path.realpath(str(bpath))
            old_state = os.environ.get("BOARD_AGY_STATE")
            os.environ["BOARD_AGY_STATE"] = str(agystate)
            orig_read = board_view.read_sends_records
            orig_sig = board_view._sends_sig
            try:
                # 1. Stable empty snapshot makes exactly 2 _sends_sig calls (pre & post, no 3rd) and returns pre_sig.
                sig_calls = []

                def counting_sig(t=None):
                    res = orig_sig(t)
                    sig_calls.append((t, res))
                    return res

                board_view._sends_sig = counting_sig
                msgs0, targets0, sig0 = board_view._load_sends_snapshot(str(bpath), ())
                self.assertEqual(msgs0, [])
                self.assertEqual(targets0, ())
                self.assertEqual(len(sig_calls), 2)
                self.assertEqual(sig0, sig_calls[0][1])

                # 2. Mid-read arrival -> returns _SENDS_DIRTY (differs from next _sends_sig(targets)).
                board_view._sends_sig = orig_sig

                def racing_read(bp):
                    res = orig_read(bp)
                    (sdir / "arrived.json").write_text(json.dumps({
                        "id": "arrived", "kind": "send", "board": bkey, "status": "queued",
                        "recipient": "orc-20-agy", "written_epoch": time.time(),
                        "preview": "arrived mid-read", "acknowledged": False,
                    }), encoding="utf-8")
                    return res

                board_view.read_sends_records = racing_read
                msgs, targets, sig = board_view._load_sends_snapshot(str(bpath), ())
                self.assertEqual(msgs, [])
                self.assertIs(sig, board_view._SENDS_DIRTY)
                self.assertNotEqual(sig, orig_sig(targets))

                # 3. Targets changed (new send present in read) -> returns _SENDS_DIRTY once, then settles.
                board_view.read_sends_records = orig_read
                msgs1, targets1, sig1 = board_view._load_sends_snapshot(str(bpath), ())
                self.assertEqual(len(msgs1), 1)
                self.assertTrue(targets1)
                self.assertIs(sig1, board_view._SENDS_DIRTY)

                sig_calls[:] = []
                board_view._sends_sig = counting_sig
                msgs2, targets2, sig2 = board_view._load_sends_snapshot(str(bpath), targets1)
                self.assertEqual(len(msgs2), 1)
                self.assertEqual(targets2, targets1)
                self.assertEqual(len(sig_calls), 2)
                self.assertEqual(sig2, sig_calls[0][1])
            finally:
                board_view.read_sends_records = orig_read
                board_view._sends_sig = orig_sig
                if old_state is None:
                    os.environ.pop("BOARD_AGY_STATE", None)
                else:
                    os.environ["BOARD_AGY_STATE"] = old_state

        # _load_herdr_workers refuses an unrelated foreign herdr_workers in sys.modules without clobbering it.
        import types
        fake_mod = types.ModuleType("herdr_workers")
        fake_mod.__file__ = "/nonexistent/foreign/herdr_workers.py"
        orig_mod = sys.modules.get("herdr_workers")
        try:
            sys.modules["herdr_workers"] = fake_mod
            loaded = board_view._load_herdr_workers()
            self.assertIsNotNone(loaded)
            self.assertIsNot(loaded, fake_mod)
            self.assertEqual(
                os.path.realpath(loaded.__file__),
                os.path.realpath(str(KIT / "herdr_workers.py")),
            )
            self.assertIs(sys.modules["herdr_workers"], fake_mod)
        finally:
            if orig_mod is None:
                sys.modules.pop("herdr_workers", None)
            else:
                sys.modules["herdr_workers"] = orig_mod

    def test_local_repos_table_fork_override_repo_column_and_detail_repo_urls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            atlas_co = root / "atlas"
            (atlas_co / ".git").mkdir(parents=True)
            (atlas_co / ".claude" / "worktrees" / "w-atlas").mkdir(parents=True)
            # Fork origin MUST NOT override LOCAL.md's configured GitHub name.
            (atlas_co / ".git" / "config").write_text('[remote "origin"]\n\turl = git@github.com:alice/atlas-fork.git\n')
            kit_co = root / "kit"
            (kit_co / ".git" / "worktrees" / "ext-wt").mkdir(parents=True)
            (kit_co / ".git" / "config").write_text('[remote "origin"]\n\turl = git@github.com:alice/kit-fork.git\n')
            (kit_co / ".git" / "worktrees" / "ext-wt" / "commondir").write_text("../..\n")
            kit_wt = kit_co / ".claude" / "worktrees" / "w-kit"
            kit_wt.mkdir(parents=True)
            (kit_wt / ".git").write_text("gitdir: %s\n" % (kit_co / ".git"))
            # External linked worktree OUTSIDE kit_co with real gitdir + commondir -> exercises _git_common_parent.
            ext_kit_wt = root / "outside_worktree"
            ext_kit_wt.mkdir()
            (ext_kit_wt / ".git").write_text("gitdir: %s\n" % (kit_co / ".git" / "worktrees" / "ext-wt"))

            state = root / "state"
            state.mkdir()
            (state / "LOCAL.md").write_text(
                "- Fallback checkout: none\n"
                "- Main checkout: `%s`\n"
                "- GitHub organization: upstream\n\n"
                "## Repos\n\n"
                "| Name | Checkout | GitHub | Notes |\n"
                "|---|---|---|---|\n"
                "| atlas | `%s` | | default via org |\n"
                "| kit | `%s` | `upstream/kit` | fork checkout |\n"
                "| ext | | `other/ext` | remote only |\n"
                % (atlas_co, atlas_co, kit_co),
                encoding="utf-8",
            )
            btxt = (
                "# Board\n\n## Waiting on owner\n\n"
                "| # | Session | Question | Asked |\n|---|---|---|---|\n"
                "| D1 | `orc-1-cld` | Merge PR kit#10 and issue#10 after #10 and ext#5 (not nope#9)? | 2026-12-10 09:00 |\n\n"
                "## Active\n\n"
                "| Session | Repo | Worktree / branch | State | Waits on | Next action | PRs owned |\n"
                "|---|---|---|---|---|---|---|\n"
                "| `orc-1-cld` | — | `%s`; `main` | running | — | Fix #10, #77, #88, my-pr#88 and PR#42 | #11 open head aaa approved |\n"
                "| `orc-2-agy` | kit | `%s`; `feat/k` | waiting-merge | owner: D1 | Merge kit#10 and PR#42 | #10 open head bbb approved; kit#10 open; issue#77 |\n"
                "| `orc-3-cld` | — | `%s`; `feat/k2` | running | — | Check #10 | — |\n"
                "| `orc-4-cld` | unmapped | `%s`; `x` | running | — | Check #77 | #77 open head ccc |\n"
                "| `orc-5-cld` | atlas | `%s`; `main` | running | — | Check #11 | — |\n\n"
                "## Watching\n\n"
                "| Item | Condition | Action when met | Added |\n|---|---|---|---|\n"
                "| kit#10 merge | kit#10 merges | update ext#5 | 2026-12-09 |\n"
            ) % (atlas_co, kit_wt, ext_kit_wt, atlas_co, atlas_co)
            bpath = state / "BOARD.md"
            bpath.write_text(btxt, encoding="utf-8")

            # detect_repo_url uses LOCAL.md's configured upstream/atlas, NEVER fork alice/atlas-fork.
            self.assertEqual(board_view.detect_repo_url(str(bpath)), "https://github.com/upstream/atlas")
            # Placeholder "- Fallback checkout: none" before "- Main checkout:" is skipped on legacy boards.
            legacy_dir = root / "legacy"
            legacy_dir.mkdir()
            (legacy_dir / "LOCAL.md").write_text("- Fallback checkout: none\n- Main checkout: `%s`\n" % atlas_co)
            (legacy_dir / "BOARD.md").write_text("# Board\n")
            self.assertEqual(board_view.detect_checkout(str(legacy_dir / "BOARD.md")), str(atlas_co))

            parsed = board_view.annotate_row_repos(board_view.parse_board(btxt, now=self.now), board_path=str(bpath))
            self.assertEqual(parsed["default_repo_url"], "https://github.com/upstream/atlas")
            self.assertEqual(parsed["repo_urls"]["kit"], "https://github.com/upstream/kit")
            self.assertEqual(parsed["repo_urls"]["ext"], "https://github.com/other/ext")
            # Row 1 -> default upstream/atlas; Row 2 (Repo=kit) & Row 3 (external linked worktree of kit_co)
            # -> upstream/kit; Row 4 (unmapped non-default Repo even with relative .claude/worktrees/w-atlas)
            # -> None (must not inherit main_checkout or pollute known_prs for upstream/atlas#77!).
            self.assertEqual(parsed["active"][0]["repo_url"], "https://github.com/upstream/atlas")
            self.assertEqual(parsed["active"][1]["repo_url"], "https://github.com/upstream/kit")
            self.assertEqual(parsed["active"][2]["repo_url"], "https://github.com/upstream/kit")
            self.assertIsNone(parsed["active"][3]["repo_url"])
            self.assertTrue(parsed["active"][3]["repo_unresolved"])
            # Duplicate PR #10 + kit#10 on Row 2 deduplicates to 1 PR entry.
            self.assertEqual(len(parsed["active"][1]["prs"]), 1)
            # Unmapped row owning #77 must NOT mark upstream/atlas #77 as a PR, issue#10 / issue#77 must NOT
            # register as PRs, and my-pr#88 must NOT trigger PR#88 on the default repo!
            self.assertNotIn(("upstream/atlas", "77"), parsed["known_prs"])
            self.assertNotIn(("upstream/kit", "77"), parsed["known_prs"])
            self.assertNotIn(("upstream/atlas", "10"), parsed["known_prs"])
            self.assertNotIn(("upstream/atlas", "88"), parsed["known_prs"])
            self.assertIn(("upstream/kit", "10"), parsed["known_prs"])

            # Named non-default ## Repos entry with NO URL (no GitHub cell, no org, no checkout origin)
            # must NOT resolve to default repo even if its absolute worktree points at atlas_co or shares
            # the default repo's git origin!
            nourl_dir = root / "nourl_state"
            nourl_dir.mkdir()
            (nourl_dir / "LOCAL.md").write_text(
                "## Repos\n\n"
                "| Name | Checkout | GitHub | Notes |\n"
                "|---|---|---|---|\n"
                "| atlas | `%s` | `upstream/atlas` | default |\n"
                "| orphan | | | no github, no checkout |\n"
                % atlas_co,
                encoding="utf-8",
            )
            same_origin_co = root / "same_origin"
            (same_origin_co / ".git").mkdir(parents=True)
            (same_origin_co / ".git" / "config").write_text(
                '[remote "origin"]\n\turl = git@github.com:upstream/atlas.git\n'
            )
            nu_btxt = (
                "# Board\n\n## Waiting on owner\n\n## Active\n\n"
                "| Session | Repo | Worktree / branch | State |\n|---|---|---|---|\n"
                "| `orc-a` | orphan | `%s`; `x` | running |\n"
                "| `orc-b` | orphan | `%s`; `y` | running |\n"
            ) % (atlas_co, same_origin_co)
            nu_bpath = nourl_dir / "BOARD.md"
            nu_bpath.write_text(nu_btxt, encoding="utf-8")
            nu_parsed = board_view.annotate_row_repos(board_view.parse_board(nu_btxt, now=self.now), board_path=str(nu_bpath))
            self.assertIsNone(nu_parsed["active"][0]["repo_url"])
            self.assertTrue(nu_parsed["active"][0]["repo_unresolved"])
            self.assertIsNone(nu_parsed["active"][1]["repo_url"])
            self.assertTrue(nu_parsed["active"][1]["repo_unresolved"])

            # --repo-url override applies consistently to both unnamed default row and explicit Repo=atlas row.
            overridden = board_view.annotate_row_repos(
                board_view.parse_board(btxt, now=self.now),
                board_path=str(bpath), default_repo_url="https://github.com/custom/atlas",
            )
            self.assertEqual(overridden["active"][0]["repo_url"], "https://github.com/custom/atlas")
            self.assertEqual(overridden["active"][4]["repo_url"], "https://github.com/custom/atlas")

            env = dict(os.environ, BOARD_NOW="2026-12-10 10:00")
            env.pop("NO_COLOR", None)
            colored = subprocess.check_output(
                [sys.executable, "-I", str(KIT / "board_view.py"),
                 "--board", str(bpath), "--color", "--links", "--width", "120"],
                env=env,
            ).decode("utf-8")
            # Fork origins must NEVER appear!
            self.assertNotIn("alice/atlas-fork", colored)
            self.assertNotIn("alice/kit-fork", colored)
            # Same number #10 separates cleanly: issue in upstream/atlas, PR in upstream/kit.
            self.assertIn("\033]8;;https://github.com/upstream/atlas/issues/10\033\\", colored)
            self.assertNotIn("\033]8;;https://github.com/upstream/atlas/pull/10\033\\", colored)
            self.assertIn("\033]8;;https://github.com/upstream/kit/pull/10\033\\", colored)
            self.assertIn("\033]8;;https://github.com/other/ext/issues/5\033\\", colored)
            self.assertIn("\033]8;;https://github.com/upstream/atlas/pull/42\033\\", colored)
            # PR#42 on non-default kit row keeps space separator ("PR upstream/kit#42") and links to kit/pull/42.
            self.assertIn("\033]8;;https://github.com/upstream/kit/pull/42\033\\", colored)
            plain_colored = re.sub(r"\x1b\][^\x1b]*\x1b\\|\x1b\[[0-9;?]*[A-Za-z]", "", colored)
            self.assertIn("PR upstream/kit#42", plain_colored)
            self.assertNotIn("PRupstream/kit#42", plain_colored)
            # Row 1's #77 stays /issues/77 (NOT polluted to /pull/77 by unmapped Row 4's PR #77!).
            self.assertIn("\033]8;;https://github.com/upstream/atlas/issues/77\033\\", colored)
            self.assertNotIn("\033]8;;https://github.com/upstream/atlas/pull/77\033\\", colored)
            # Unknown nope#9 must NOT link.
            self.assertNotIn("nope/issues/9", colored)

            # Detail overlay receives repo_urls and resolves named refs kit#10 and ext#5 in Links: + inline.
            w_det_spans = board_view.build_detail_lines(
                parsed["watching"][0], 90, repo_url=parsed["default_repo_url"],
                known_prs=parsed["known_prs"], repo_urls=parsed["repo_urls"],
            )
            w_det = "\n".join(board_view.spans_plain(s) for s in w_det_spans)
            self.assertIn("https://github.com/upstream/kit/pull/10", w_det)
            self.assertIn("https://github.com/other/ext/issues/5", w_det)
            a_det = "\n".join(board_view.spans_plain(s) for s in board_view.build_detail_lines(
                parsed["active"][1], 90, repo_url=parsed["active"][1]["repo_url"],
                known_prs=parsed["known_prs"], repo_urls=parsed["repo_urls"],
            ))
            self.assertIn("Repo:    kit", a_det)
            self.assertIn("https://github.com/upstream/kit/pull/10", a_det)
            self.assertNotIn("alice/kit-fork", a_det)
            # Unmapped Repo row detail (Active, Prompt, AND Message) must NEVER fall back to default_repo_url!
            u_det = "\n".join(board_view.spans_plain(s) for s in board_view.build_detail_lines(
                parsed["active"][3], 90, repo_url=parsed["default_repo_url"],
                known_prs=parsed["known_prs"], repo_urls=parsed["repo_urls"],
            ))
            self.assertIn("Repo:    unmapped", u_det)
            self.assertNotIn("upstream/atlas/issues/77", u_det)
            self.assertNotIn("upstream/atlas/pull/77", u_det)

            now_ep = time.mktime(self.now.timetuple())
            p_unmap = board_view.parse_watcher_prompts(
                {"pid": os.getpid(), "beat": now_ep - 2,
                 "open": {"orc-4-cld": [now_ep - 60, None, "Herdr pane w9:p1"]}},
                now=self.now, check_pid=False,
            )
            m_unmap = board_view.parse_sends_messages([
                {"id": "m-u4", "status": "queued", "recipient": "orc-4-cld",
                 "written_epoch": now_ep - 60, "preview": "Check #77 and kit#10"},
            ], now=self.now)
            um_entries = board_view.build_view(
                parsed, 90, prompts=p_unmap, messages=m_unmap, blue_links=True,
            )
            p_u_item = next(e["item"] for e in um_entries if (e.get("item") or {}).get("kind") == "prompt")
            m_u_item = next(e["item"] for e in um_entries if (e.get("item") or {}).get("kind") == "message")
            self.assertTrue(p_u_item["repo_unresolved"])
            self.assertTrue(m_u_item["repo_unresolved"])
            p_u_det = "\n".join(board_view.spans_plain(s) for s in board_view.build_detail_lines(
                p_u_item, 90, repo_url=parsed["default_repo_url"],
                known_prs=parsed["known_prs"], repo_urls=parsed["repo_urls"],
            ))
            m_u_det = "\n".join(board_view.spans_plain(s) for s in board_view.build_detail_lines(
                m_u_item, 90, repo_url=parsed["default_repo_url"],
                known_prs=parsed["known_prs"], repo_urls=parsed["repo_urls"],
            ))
            for det_txt in (p_u_det, m_u_det):
                self.assertNotIn("upstream/atlas/issues/77", det_txt)
                self.assertNotIn("upstream/atlas/pull/77", det_txt)
            # Explicit named kit#10 on the unmapped row's message STILL resolves cleanly via repo_urls.
            self.assertIn("https://github.com/upstream/kit/pull/10", m_u_det)

    def test_copilot_vendor_classification_and_filter(self):
        self.assertIn("copilot", board_view.FILTERS)
        self.assertEqual(board_view.parse_vendor("orc-88-cop", ""), ("copilot", "88", "-cop"))
        self.assertEqual(board_view.parse_vendor("orc-88-cop-2", ""), ("copilot", "88", "-cop-2"))
        self.assertEqual(
            board_view.parse_vendor("orc-99", "copilot gpt-6.3-astra high"),
            ("copilot", "99", ""),
        )
        self.assertEqual(board_view.parse_vendor("orc-10-cld", ""), ("claude", "10", "-cld"))
        self.assertEqual(board_view.parse_vendor("orc-20-agy", ""), ("agy", "20", "-agy"))

        cop_board = (
            "# Board\n\n## Waiting on owner\n\n"
            "| # | Session | Question | Asked |\n|---|---|---|---|\n"
            "| D1 | `orc-10-cld` | Claude Q? | 2026-12-10 08:00 |\n"
            "| D2 | `orc-88-cop` | Copilot Q? | 2026-12-10 08:30 |\n\n"
            "## Active\n\n"
            "| Session | Model / effort | State | Waits on | Next action |\n"
            "|---|---|---|---|---|\n"
            "| `orc-10-cld` | Opus / high | running | — | work |\n"
            "| `orc-20-agy` | agy gemini-4-neon xhigh | running | — | work |\n"
            "| `orc-88-cop` | copilot gpt-6.3-astra high | running | — | work |\n"
            "| `orc-99` | copilot gpt-6.3-astra high | running | — | work |\n\n"
            "## Watching\n\n| Item | Condition |\n|---|---|\n"
        )
        now_ep = time.mktime(self.now.timetuple())
        p_open = board_view.parse_watcher_prompts(
            {"pid": os.getpid(), "beat": now_ep - 2, "open": {
                "orc-10-cld": [now_ep - 120, None, "claude attach a"],
                "orc-88-cop": [now_ep - 180, None, "Herdr pane w2:p3"],
            }},
            now=self.now, check_pid=False,
        )
        msgs = board_view.parse_sends_messages([
            {"id": "m-cld", "status": "queued", "vendor": "claude",
             "recipient": "orc-10-cld", "written_epoch": now_ep - 60, "preview": "to claude"},
            {"id": "m-cop", "status": "queued", "vendor": "copilot",
             "recipient": "orc-88-cop", "written_epoch": now_ep - 120, "preview": "to copilot"},
        ], now=self.now)

        # --filter claude must NOT include copilot rows, prompts, or messages!
        cld_text = "\n".join(board_view.spans_plain(e["spans"]) for e in board_view.render_entries(
            cop_board, 90, flt="claude", now=self.now, prompts=p_open, messages=msgs
        ))
        self.assertIn("10-cld", cld_text)
        self.assertIn("Claude Q?", cld_text)
        self.assertIn("to claude", cld_text)
        self.assertNotIn("88-cop", cld_text)
        self.assertNotIn("99 (copilot)", cld_text)
        self.assertNotIn("Copilot Q?", cld_text)
        self.assertNotIn("to copilot", cld_text)

        # --filter copilot includes ONLY copilot rows, decisions, prompts, and messages!
        cop_text = "\n".join(board_view.spans_plain(e["spans"]) for e in board_view.render_entries(
            cop_board, 90, flt="copilot", now=self.now, prompts=p_open, messages=msgs
        ))
        self.assertIn("88-cop", cop_text)
        self.assertIn("99 (copilot)", cop_text)
        self.assertIn("Copilot Q?", cop_text)
        self.assertIn("to copilot", cop_text)
        self.assertIn("Herdr pane w2:p3", cop_text)
        self.assertNotIn("10-cld", cop_text)
        self.assertNotIn("20-agy", cop_text)
        self.assertNotIn("Claude Q?", cop_text)
        self.assertNotIn("to claude", cop_text)

        # CLI accepts --filter copilot and help lists copilot.
        with tempfile.TemporaryDirectory() as tmp:
            bp = pathlib.Path(tmp) / "BOARD.md"
            bp.write_text(cop_board, encoding="utf-8")
            out = subprocess.check_output(
                [sys.executable, "-I", str(KIT / "board_view.py"),
                 "--board", str(bp), "--filter", "copilot", "--plain", "--width", "90"],
                env=dict(os.environ, BOARD_AGY_STATE=tmp),
            ).decode("utf-8")
            self.assertIn("88-cop", out)
            self.assertNotIn("10-cld", out)
        help_txt = "\n".join(board_view.spans_plain(s) for s in board_view.build_help_lines(90))
        self.assertIn("copilot", help_txt)


class TestRun(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.board = pathlib.Path(self.tmp.name) / "BOARD.md"
        self.board.write_text(BOARD, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def _fork_view(self, args, lines=14, cols=60, env_extra=None, allow_poll=False):
        import pty
        pid, fd = pty.fork()
        if pid == 0:
            os.environ.update(TERM="xterm-256color", LINES=str(lines), COLUMNS=str(cols))
            os.environ.pop("BOARD_CLAUDE", None)
            os.environ.pop("BOARD_COPILOT", None)
            if env_extra:
                for k, v in env_extra.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v
            full_args = list(args)
            if not allow_poll and "--no-poll" not in full_args:
                full_args.append("--no-poll")
            os.execv(sys.executable, [sys.executable, "-I", str(KIT / "board_view.py"),
                                      "--board", str(self.board)] + full_args)
        return pid, fd

    def _wait_pid_dead(self, pid, timeout=3.0):
        dl = time.monotonic() + timeout
        while time.monotonic() < dl:
            try:
                os.kill(pid, 0)
                time.sleep(0.05)
            except OSError:
                return True
        return False

    def _drain(self, fd, buf, seconds):
        import select
        end = time.time() + seconds
        while time.time() < end:
            if select.select([fd], [], [], 0.05)[0]:
                try:
                    chunk = os.read(fd, 65536)
                    if not chunk:
                        return
                    buf[0] += chunk
                except OSError:
                    return

    def _cleanup_child(self, pid, fd):
        try:
            os.close(fd)
        except OSError:
            pass
        try:
            wpid, status = os.waitpid(pid, os.WNOHANG)
            if wpid == 0:
                os.kill(pid, signal.SIGKILL)
                _, status = os.waitpid(pid, 0)
            return status
        except OSError:
            return None

    def _write_armed_empty_watcher(self, folder=None, now_ep=None):
        wdir = pathlib.Path(folder or (pathlib.Path(self.tmp.name) / "agystate_default"))
        wdir.mkdir(exist_ok=True)
        stat_raw = pathlib.Path("/proc", str(os.getpid()), "stat").read_text(encoding="utf-8")
        pstart = stat_raw[stat_raw.rfind(")") + 1:].split()[19]
        bkey = os.path.realpath(str(self.board))
        (wdir / "watcher.json").write_text(json.dumps({bkey: {
            "pid": os.getpid(), "pid_start": pstart,
            "beat": time.time() if now_ep is None else now_ep, "open": {},
        }}), encoding="utf-8")
        return wdir

    def test_plain_when_piped(self):
        # Without watcher state: reports no watcher armed before WAITING ON YOU.
        empty_state = pathlib.Path(self.tmp.name) / "empty_agystate"
        empty_state.mkdir()
        out_unarmed = subprocess.run(
            [sys.executable, "-I", str(KIT / "board_view.py"), "--board", str(self.board)],
            stdout=subprocess.PIPE, check=True,
            env=dict(os.environ, BOARD_AGY_STATE=str(empty_state)),
        ).stdout.decode("utf-8")
        self.assertTrue(out_unarmed.startswith("Prompts open: no watcher armed\n\n▾ WAITING ON YOU (2)\n"))
        self.assertIn("▾ WATCHING (1)", out_unarmed)
        self.assertNotIn("\033[", out_unarmed)
        # With an armed watcher and no open prompts: nothing shown above WAITING ON YOU.
        wdir = self._write_armed_empty_watcher()
        out = subprocess.run(
            [sys.executable, "-I", str(KIT / "board_view.py"), "--board", str(self.board)],
            stdout=subprocess.PIPE, check=True,
            env=dict(os.environ, BOARD_AGY_STATE=str(wdir), BOARD_PROC="/proc"),
        ).stdout.decode("utf-8")
        self.assertTrue(out.startswith("▾ WAITING ON YOU (2)\n"))
        self.assertIn("▾ WATCHING (1)", out)
        self.assertNotIn("\033[", out)

    def test_scrolls_reloads_and_quits_in_a_terminal(self):
        pid, fd = self._fork_view([], lines=10, cols=60, env_extra={"NO_COLOR": None})
        seen = [b""]
        try:
            self._drain(fd, seen, 0.9)
            self.assertIn(b"WAITING ON YOU", seen[0])
            os.write(fd, b"G")
            self._drain(fd, seen, 0.5)
            self.assertIn(b"WATCHING", seen[0])
            self.assertNotIn(b"#999", seen[0])
            before = len(seen[0])
            self._drain(fd, seen, 1.2)
            self.assertEqual(len(seen[0]), before)  # unchanged board redraws nothing
            self.board.write_text(BOARD + "| #999 new item | a reply | tell | 2026-11-25 |\n", encoding="utf-8")
            self._drain(fd, seen, 1.5)
            self.assertGreater(len(seen[0]), before)
            os.write(fd, b"G")
            self._drain(fd, seen, 0.5)
            self.assertIn(b"\x1b[94m#999\x1b[0m", seen[0])
            self.assertIn(b"#999 new item", re.sub(rb"\x1b\[[0-9;]*m", b"", seen[0]))
            os.write(fd, b"q")
            self._drain(fd, seen, 0.5)
            _, status = os.waitpid(pid, 0)
            self.assertTrue(os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0)
            self.assertIn(b"\x1b[?1006l\x1b[?1000l\x1b[?7h\x1b[0m\x1b[?25h\x1b[?1049l", seen[0])
        finally:
            self._cleanup_child(pid, fd)

    def test_click_fold_wheel_inspect_and_usage_reload(self):
        self.board.write_text(RICH_BOARD, encoding="utf-8")
        usage_p = pathlib.Path(self.tmp.name) / "usage.json"
        usage_p.write_text(json.dumps({
            "accounts": [{"name": "team-cld", "seven_day": {"used_percentage": 20}}]
        }))
        wdir = self._write_armed_empty_watcher(
            now_ep=time.mktime(datetime.datetime(2026, 12, 10, 10, 0).timetuple())
        )
        pid, fd = self._fork_view(
            ["--repo-url", "https://github.com/acme/atlas"],
            lines=16, cols=70, env_extra={
                "BOARD_NOW": "2026-12-10 10:00", "NO_COLOR": None,
                "BOARD_AGY_STATE": str(wdir), "BOARD_PROC": "/proc",
            },
        )
        seen = [b""]
        try:
            self._drain(fd, seen, 0.6)
            self.assertIn(b"team-cld", seen[0])
            self.assertIn(b"20%", seen[0])
            for k in (b"\x1b[<0;5;1M", b"\x1b[<0;5;1M", b"\x1b[<65;5;5M", b"k", b"k",
                      b"o", b"\r", b"\x1b", b"s", b"w", b"G", b"?", b"q"):
                os.write(fd, k)
                self._drain(fd, seen, 0.2)
            usage_p.write_text(json.dumps({
                "accounts": [{"name": "team-cld", "seven_day": {"used_percentage": 92}}]
            }))
            self._drain(fd, seen, 1.4)
            os.write(fd, b"q")
            self._drain(fd, seen, 0.5)
            _, status = os.waitpid(pid, 0)
            self.assertTrue(os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0)
            out = seen[0]
            self.assertIn(b"click to show", out)
            self.assertIn(b"4-16/", out)
            self.assertIn(b"2-14/", out)
            self.assertIn(b"INSPECT", out)
            self.assertIn(b"Links:", out)
            self.assertIn(b"https://github.com/acme/atlas/pull/412", out)
            self.assertIn(b"click or s", out)
            self.assertIn(b"click or w", out)
            self.assertIn(b"BOARD VIEW KEYS", out)
            self.assertIn(b"LOW", out)
            self.assertIn(b"92%", out)
        finally:
            self._cleanup_child(pid, fd)

    def test_pty_reloads_when_usage_json_appears_and_account_switches(self):
        self.board.write_text(BOARD, encoding="utf-8")
        tdir = pathlib.Path(self.tmp.name)
        (tdir / "usage-accounts.json").write_text(json.dumps({
            "accounts": [
                {"name": "work-cld", "vendor": "claude", "config_dir": "/cfg/a", "five_hour": False},
                {"name": "alt-cld", "vendor": "claude", "config_dir": "/cfg/b", "five_hour": True},
            ]
        }), encoding="utf-8")
        (tdir / "account.env").write_text("CLAUDE_CONFIG_DIR='/cfg/a'\n", encoding="utf-8")
        pid, fd = self._fork_view(
            [], lines=14, cols=80, env_extra={"BOARD_NOW": "2026-12-11 14:00", "NO_COLOR": "1"},
        )
        seen = [b""]
        try:
            self._drain(fd, seen, 0.7)
            self.assertIn(b"*work-cld  no data", seen[0])
            self.assertIn(b"alt-cld   no data", seen[0])
            (tdir / "account.env").write_text("CLAUDE_CONFIG_DIR='/cfg/b'\n", encoding="utf-8")
            (tdir / "usage.json").write_text(json.dumps({
                "accounts": [{
                    "name": "alt-cld", "vendor": "claude", "active": False,
                    "five_hour": {"used_percentage": 25.0, "resets_at": "2026-12-11T17:00:00"},
                    "updated_at": "2026-12-11T13:55:00",
                }]
            }), encoding="utf-8")
            self._drain(fd, seen, 1.8)
            os.write(fd, b"q")
            self._drain(fd, seen, 0.5)
            _, status = os.waitpid(pid, 0)
            self.assertTrue(os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0)
            self.assertIn(b"*alt-cld   25% (3h)", seen[0])
            self.assertIn(b"work-cld  no data", seen[0])
        finally:
            self._cleanup_child(pid, fd)

    def test_pty_interactive_polls_stale_claude_nonblocking_and_respects_no_poll_and_quit(self):
        self.board.write_text(BOARD, encoding="utf-8")
        tdir = pathlib.Path(self.tmp.name)
        cfg_a = tdir / "claude-a"
        cfg_a.mkdir()
        stub_bin = tdir / "stub-bin"
        stub_bin.mkdir()
        calls_file = tdir / "poll_calls.txt"
        now_t = time.time()
        old_2h = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_t - 7200))
        fut_7d = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_t + 3 * 86400))

        (tdir / "usage-accounts.json").write_text(json.dumps({
            "accounts": [
                {"name": "work-cld", "vendor": "claude", "config_dir": str(cfg_a), "five_hour": False},
            ]
        }), encoding="utf-8")
        (tdir / "usage.json").write_text(json.dumps({
            "accounts": [{
                "name": "work-cld", "vendor": "claude", "active": False,
                "seven_day": {"used_percentage": 6.0, "resets_at": int(now_t + 3 * 86400)},
                "updated_at": old_2h,
            }]
        }), encoding="utf-8")

        stub_started = tdir / "stub_started.flag"
        stub_release = tdir / "stub_release.flag"
        stub = stub_bin / "claude"
        stub.write_text(
            "#!%s\nimport json, os, sys, time\n"
            "with open(%r, 'a', encoding='utf-8') as fh:\n"
            "    fh.write(os.environ.get('CLAUDE_CONFIG_DIR', '') + '\\n')\n"
            "with open(%r, 'w', encoding='utf-8') as fh:\n"
            "    fh.write('running')\n"
            "dl = time.monotonic() + 8.0\n"
            "while not os.path.exists(%r) and time.monotonic() < dl:\n"
            "    time.sleep(0.02)\n"
            "sys.stdout.write(json.dumps({'type': 'assistant', 'local_command_run': {'command': 'usage', 'args': ''}, "
            "'usage_report': {'session': {'total_cost_usd': 0, 'model_usage': {}}, "
            "'rate_limits': {'limits': [{'kind': 'weekly_all', 'percent': 14, 'resets_at': %r}]}}}) + '\\n')\n"
            "sys.stdout.write(json.dumps({'type': 'result', 'subtype': 'success', 'num_turns': 0, 'is_error': False}) + '\\n')\n"
            % (sys.executable, str(calls_file), str(stub_started), str(stub_release), fut_7d),
            encoding="utf-8",
        )
        stub.chmod(0o755)
        stub_path = str(stub_bin) + os.pathsep + os.environ.get("PATH", "/usr/bin:/bin")

        # 1. One-shot --plain NEVER polls.
        plain_out = subprocess.check_output(
            [sys.executable, "-I", str(KIT / "board_view.py"), "--board", str(self.board), "--plain", "--width", "100"],
            env=dict(os.environ, PATH=stub_path, BOARD_CLAUDE=""),
        ).decode("utf-8")
        self.assertIn("work-cld", plain_out)
        self.assertIn("6% (", plain_out)
        self.assertIn("2h old", plain_out)
        self.assertFalse(calls_file.exists())

        # 2. Interactive --no-poll NEVER polls.
        pid0, fd0 = self._fork_view(
            ["--no-poll"], lines=14, cols=80,
            env_extra={"NO_COLOR": "1", "PATH": stub_path, "BOARD_CLAUDE": ""},
            allow_poll=True,
        )
        seen0 = [b""]
        try:
            self._drain(fd0, seen0, 0.8)
            os.write(fd0, b"q")
            self._drain(fd0, seen0, 0.4)
            _, st0 = os.waitpid(pid0, 0)
            self.assertTrue(os.WIFEXITED(st0) and os.WEXITSTATUS(st0) == 0)
            self.assertFalse(calls_file.exists())
        finally:
            self._cleanup_child(pid0, fd0)

        # 2b. Interactive --usage <other_dir>/usage.json NEVER polls even when filename is usage.json.
        other_dir = tdir / "other-state"
        other_dir.mkdir()
        (other_dir / "usage-accounts.json").write_text((tdir / "usage-accounts.json").read_text(encoding="utf-8"), encoding="utf-8")
        (other_dir / "usage.json").write_text((tdir / "usage.json").read_text(encoding="utf-8"), encoding="utf-8")
        pid_u, fd_u = self._fork_view(
            ["--usage", str(other_dir / "usage.json")], lines=14, cols=80,
            env_extra={"NO_COLOR": "1", "PATH": stub_path, "BOARD_CLAUDE": ""},
            allow_poll=True,
        )
        seen_u = [b""]
        try:
            self._drain(fd_u, seen_u, 0.8)
            os.write(fd_u, b"q")
            self._drain(fd_u, seen_u, 0.4)
            _, st_u = os.waitpid(pid_u, 0)
            self.assertTrue(os.WIFEXITED(st_u) and os.WEXITSTATUS(st_u) == 0)
            self.assertFalse(calls_file.exists())
        finally:
            self._cleanup_child(pid_u, fd_u)

        # 3. Interactive mode polls in background without blocking keys, redraws with polled reading once.
        pid, fd = self._fork_view(
            [], lines=10, cols=80,
            env_extra={"NO_COLOR": "1", "PATH": stub_path, "BOARD_CLAUDE": ""},
            allow_poll=True,
        )
        seen = [b""]
        try:
            # Wait until stub claude is actively running BEFORE testing scroll responsiveness.
            dl_start = time.monotonic() + 5.0
            while not stub_started.exists() and time.monotonic() < dl_start:
                self._drain(fd, seen, 0.05)
            self.assertTrue(stub_started.exists())
            os.write(fd, b"G")
            dl_key = time.monotonic() + 2.0
            while b"WATCHING" not in seen[0] and time.monotonic() < dl_key:
                self._drain(fd, seen, 0.05)
            self.assertIn(b"WATCHING", seen[0])
            # Release stub and wait with a deadline loop for board_view to reload usage.json.
            stub_release.write_text("go", encoding="utf-8")
            dl_poll = time.monotonic() + 6.0
            while b"14% (" not in seen[0] and time.monotonic() < dl_poll:
                self._drain(fd, seen, 0.1)
            os.write(fd, b"q")
            self._drain(fd, seen, 0.4)
            _, status = os.waitpid(pid, 0)
            self.assertTrue(os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0)
            self.assertIn(b"14% (", seen[0])
            self.assertEqual(calls_file.read_text(encoding="utf-8").splitlines(), [str(cfg_a)])
            udoc = json.loads((tdir / "usage.json").read_text(encoding="utf-8"))
            self.assertEqual(udoc["accounts"][0]["source"], "poll")
            self.assertEqual(udoc["accounts"][0]["seven_day"]["used_percentage"], 14.0)
        finally:
            self._cleanup_child(pid, fd)

        # 4. Quitting (q) and SIGTERM while a slow poll is running both terminate the poll child cleanly.
        for stop_how in ("q", "sigterm"):
            pid_file = tdir / ("slow_claude_%s.pid" % stop_how)
            stub.write_text(
                "#!%s\nimport os, time\ntmp = %r + '.tmp'\n"
                "with open(tmp, 'w', encoding='utf-8') as fh:\n"
                "    fh.write(str(os.getpid()))\nos.replace(tmp, %r)\ntime.sleep(30)\n"
                % (sys.executable, str(pid_file), str(pid_file)),
                encoding="utf-8",
            )
            stub.chmod(0o755)
            (tdir / "usage.json").write_text(json.dumps({
                "accounts": [{
                    "name": "work-cld", "vendor": "claude", "active": False,
                    "seven_day": {"used_percentage": 6.0, "resets_at": int(now_t + 3 * 86400)},
                    "updated_at": old_2h,
                }]
            }), encoding="utf-8")
            if (tdir / ".usage.json.poll.json").exists():
                (tdir / ".usage.json.poll.json").unlink()
            pid2, fd2 = self._fork_view(
                [], lines=10, cols=80,
                env_extra={"NO_COLOR": "1", "PATH": stub_path, "BOARD_CLAUDE": ""},
                allow_poll=True,
            )
            seen2 = [b""]
            try:
                deadline = time.monotonic() + 5.0
                while not pid_file.exists() and time.monotonic() < deadline:
                    self._drain(fd2, seen2, 0.05)
                self.assertTrue(pid_file.exists(), stop_how)
                stub_pid = int(pid_file.read_text(encoding="utf-8").strip())
                t_quit = time.monotonic()
                if stop_how == "q":
                    os.write(fd2, b"q")
                else:
                    os.kill(pid2, signal.SIGTERM)
                self._drain(fd2, seen2, 0.8)
                _, st2 = os.waitpid(pid2, 0)
                self.assertTrue(os.WIFEXITED(st2) and os.WEXITSTATUS(st2) == 0, stop_how)
                self.assertLess(time.monotonic() - t_quit, 3.0, stop_how)
                self.assertTrue(self._wait_pid_dead(stub_pid), stop_how)
            finally:
                self._cleanup_child(pid2, fd2)

        # 5. Model turn halts polling persistently across two separate board_view runs.
        mt_calls = tdir / "mt_calls.txt"
        stub.write_text(
            "#!%s\nimport json, os, sys\n"
            "with open(%r, 'a', encoding='utf-8') as fh:\n"
            "    fh.write('called\\n')\n"
            "sys.stdout.write(json.dumps({'type': 'assistant', 'message': {'role': 'assistant', 'content': [{'type': 'text', 'text': 'hi'}]}}) + '\\n')\n"
            % (sys.executable, str(mt_calls)),
            encoding="utf-8",
        )
        stub.chmod(0o755)
        if (tdir / ".usage.json.poll.json").exists():
            (tdir / ".usage.json.poll.json").unlink()
        # Run 1 detects the model turn and persists "halted" in .usage.json.poll.json.
        pid_m1, fd_m1 = self._fork_view(
            [], lines=10, cols=80,
            env_extra={"NO_COLOR": "1", "PATH": stub_path, "BOARD_CLAUDE": ""},
            allow_poll=True,
        )
        seen_m1 = [b""]
        try:
            dl_m1 = time.monotonic() + 5.0
            while time.monotonic() < dl_m1:
                self._drain(fd_m1, seen_m1, 0.1)
                ps = board_view.read_usage(str(tdir / ".usage.json.poll.json"))
                if isinstance(ps, dict) and isinstance(ps.get("halted"), dict):
                    break
            os.write(fd_m1, b"q")
            self._drain(fd_m1, seen_m1, 0.4)
            os.waitpid(pid_m1, 0)
        finally:
            self._cleanup_child(pid_m1, fd_m1)
        self.assertEqual(len(mt_calls.read_text(encoding="utf-8").splitlines()), 1)
        # Age last_attempt_at past 30m so ONLY the persistent "halted" flag prevents polling in Run 2.
        ps_doc = json.loads((tdir / ".usage.json.poll.json").read_text(encoding="utf-8"))
        ps_doc["accounts"]["work-cld"]["last_attempt_at"] = old_2h
        (tdir / ".usage.json.poll.json").write_text(json.dumps(ps_doc), encoding="utf-8")
        pid_m2, fd_m2 = self._fork_view(
            [], lines=10, cols=80,
            env_extra={"NO_COLOR": "1", "PATH": stub_path, "BOARD_CLAUDE": ""},
            allow_poll=True,
        )
        seen_m2 = [b""]
        try:
            self._drain(fd_m2, seen_m2, 1.0)
            os.write(fd_m2, b"q")
            self._drain(fd_m2, seen_m2, 0.4)
            os.waitpid(pid_m2, 0)
        finally:
            self._cleanup_child(pid_m2, fd_m2)
        self.assertEqual(len(mt_calls.read_text(encoding="utf-8").splitlines()), 1)

    def test_no_color_pty_and_sigterm_restores_terminal(self):
        pid, fd = self._fork_view([], lines=12, cols=22, env_extra={"NO_COLOR": "1"})
        seen = [b""]
        try:
            self._drain(fd, seen, 0.6)
            os.kill(pid, signal.SIGTERM)
            self._drain(fd, seen, 0.6)
            _, status = os.waitpid(pid, 0)
            self.assertTrue(os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0)
            # Zero SGR colour codes (30-37 / 90-97) under NO_COLOR=1
            self.assertIsNone(re.search(rb"\x1b\[[0-9;]*(?:3[0-7]|9[0-7])m", seen[0]))
            # Clean terminal teardown on SIGTERM
            self.assertIn(b"\x1b[?1006l\x1b[?1000l\x1b[?7h\x1b[0m\x1b[?25h\x1b[?1049l", seen[0])
        finally:
            self._cleanup_child(pid, fd)

    def test_pty_interactive_polls_stale_copilot_and_respects_no_poll(self):
        self.board.write_text(BOARD, encoding="utf-8")
        tdir = pathlib.Path(self.tmp.name)
        cop_dir = tdir / ".copilot"
        cop_dir.mkdir()
        stub_bin = tdir / "stub-bin"
        stub_bin.mkdir()
        calls_file = tdir / "cop_poll_calls.txt"
        now_t = time.time()
        fut_reset = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_t + 15 * 86400))

        (tdir / "usage-accounts.json").write_text(json.dumps({
            "accounts": [{"name": "copilot", "vendor": "copilot", "config_dir": str(cop_dir)}]
        }), encoding="utf-8")
        stub = stub_bin / "copilot"
        stub.write_text(
            "#!%s\nimport json, os, sys\n"
            "with open(%r, 'a', encoding='utf-8') as fh:\n"
            "    fh.write(os.environ.get('COPILOT_HOME', '') + '\\n')\n"
            "b = json.dumps({'jsonrpc': '2.0', 'id': 1, 'result': {'quotaSnapshots': {\n"
            "    'premium_interactions': {'isUnlimitedEntitlement': False, 'entitlementRequests': 10000,\n"
            "                             'remainingPercentage': 82.0, 'resetDate': %r}\n"
            "}}}).encode('utf-8')\n"
            "sys.stdout.buffer.write(('Content-Length: %%d\\r\\n\\r\\n' %% len(b)).encode('ascii') + b)\n"
            "sys.stdout.buffer.flush()\n"
            % (sys.executable, str(calls_file), fut_reset),
            encoding="utf-8",
        )
        stub.chmod(0o755)
        stub_path = str(stub_bin) + os.pathsep + os.environ.get("PATH", "/usr/bin:/bin")

        # 1. --no-poll never invokes stub copilot.
        pid0, fd0 = self._fork_view(
            ["--no-poll"], lines=12, cols=80,
            env_extra={"NO_COLOR": "1", "PATH": stub_path, "BOARD_COPILOT": ""},
            allow_poll=True,
        )
        seen0 = [b""]
        try:
            self._drain(fd0, seen0, 0.8)
            os.write(fd0, b"q")
            self._drain(fd0, seen0, 0.4)
            _, st0 = os.waitpid(pid0, 0)
            self.assertTrue(os.WIFEXITED(st0) and os.WEXITSTATUS(st0) == 0)
            self.assertFalse(calls_file.exists())
        finally:
            self._cleanup_child(pid0, fd0)

        # 2. Interactive mode polls Copilot once and redraws footer with 18% monthly reading.
        pid, fd = self._fork_view(
            [], lines=12, cols=80,
            env_extra={"NO_COLOR": "1", "PATH": stub_path, "BOARD_COPILOT": ""},
            allow_poll=True,
        )
        seen = [b""]
        try:
            dl = time.monotonic() + 6.0
            while b"18% (" not in seen[0] and time.monotonic() < dl:
                self._drain(fd, seen, 0.1)
            os.write(fd, b"q")
            self._drain(fd, seen, 0.4)
            _, st = os.waitpid(pid, 0)
            self.assertTrue(os.WIFEXITED(st) and os.WEXITSTATUS(st) == 0)
            self.assertIn(b"18% (", seen[0])
            self.assertEqual(calls_file.read_text(encoding="utf-8").splitlines(), [str(cop_dir)])
        finally:
            self._cleanup_child(pid, fd)

        # 3. Live passive events.jsonl update redraws footer in --no-poll mode when 'r' or throttle fires.
        if (tdir / "usage.json").exists():
            (tdir / "usage.json").unlink()
        pid_p, fd_p = self._fork_view(
            ["--no-poll"], lines=12, cols=80,
            env_extra={"NO_COLOR": "1", "PATH": stub_path, "BOARD_COPILOT": ""},
            allow_poll=True,
        )
        seen_p = [b""]
        try:
            self._drain(fd_p, seen_p, 0.8)
            self.assertIn(b"copilot  no data", seen_p[0])
            sdir = cop_dir / "session-state" / "live-sess"
            sdir.mkdir(parents=True)
            ts_now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 5))
            (sdir / "events.jsonl").write_text(json.dumps({
                "type": "assistant.usage", "timestamp": ts_now,
                "data": {"quotaSnapshots": {"premium_interactions": {
                    "isUnlimitedEntitlement": False, "entitlementRequests": 10000,
                    "remainingPercentage": 61.0, "resetDate": fut_reset,
                }}},
            }) + "\n", encoding="utf-8")
            dl_p = time.monotonic() + 7.5
            while b"39% (" not in seen_p[0] and time.monotonic() < dl_p:
                self._drain(fd_p, seen_p, 0.2)
            os.write(fd_p, b"q")
            self._drain(fd_p, seen_p, 0.4)
            _, st_p = os.waitpid(pid_p, 0)
            self.assertTrue(os.WIFEXITED(st_p) and os.WEXITSTATUS(st_p) == 0)
            self.assertIn(b"39% (", seen_p[0])
            # Zero extra RPC calls during passive --no-poll redraw!
            self.assertEqual(calls_file.read_text(encoding="utf-8").splitlines(), [str(cop_dir)])
        finally:
            self._cleanup_child(pid_p, fd_p)

    def test_pty_live_prompts_open_and_stale_reload(self):
        tdir = pathlib.Path(self.tmp.name)
        agystate = tdir / "agystate"
        agystate.mkdir()
        wfile = agystate / "watcher.json"
        bkey = os.path.realpath(str(self.board))
        stat_raw = pathlib.Path("/proc", str(os.getpid()), "stat").read_text(encoding="utf-8")
        pstart = stat_raw[stat_raw.rfind(")") + 1:].split()[19]

        def write_w(payload):
            tmp = wfile.with_name("watcher.tmp")
            tmp.write_text(json.dumps({bkey: payload}), encoding="utf-8")
            os.replace(str(tmp), str(wfile))

        # Start armed with no prompts open.
        write_w({"pid": os.getpid(), "pid_start": pstart, "beat": time.time(), "open": {}})
        pid, fd = self._fork_view(
            [], lines=16, cols=72,
            env_extra={"NO_COLOR": "1", "BOARD_AGY_STATE": str(agystate), "BOARD_PROC": "/proc"},
        )
        seen = [b""]
        try:
            self._drain(fd, seen, 0.7)
            self.assertIn(b"WAITING ON YOU", seen[0])
            self.assertNotIn(b"PROMPTS OPEN", seen[0])

            # Prompt opens in watcher.json -> PTY reloads and shows it without restarting.
            seen[0] = b""
            write_w({
                "pid": os.getpid(), "pid_start": pstart, "beat": time.time(),
                "open": {"orc-7": [time.time() - 130, None, "Herdr pane w1:p2"]},
            })
            dl = time.monotonic() + 4.0
            while b"PROMPTS OPEN (1)" not in seen[0] and time.monotonic() < dl:
                self._drain(fd, seen, 0.1)
            self.assertIn(b"PROMPTS OPEN (1)", seen[0])
            self.assertIn(b"7  2m  Herdr pane w1:p2", seen[0])

            # Watcher goes stale -> PTY replaces open prompt with no-watcher-armed warning.
            seen[0] = b""
            write_w({
                "pid": os.getpid(), "pid_start": pstart, "beat": time.time() - 600,
                "open": {"orc-7": [time.time() - 700, None, "Herdr pane w1:p2"]},
            })
            dl = time.monotonic() + 4.0
            while b"no watcher armed" not in seen[0] and time.monotonic() < dl:
                self._drain(fd, seen, 0.1)
            self.assertIn(b"Prompts open: no watcher armed (state 10m old)", seen[0])
            self.assertNotIn(b"Herdr pane w1:p2", seen[0])

            os.write(fd, b"q")
            self._drain(fd, seen, 0.4)
            _, st = os.waitpid(pid, 0)
            self.assertTrue(os.WIFEXITED(st) and os.WEXITSTATUS(st) == 0)
        finally:
            self._cleanup_child(pid, fd)

    def test_pty_click_rows_opens_detail_links_and_click_outside_closes(self):
        self.board.write_text(RICH_BOARD, encoding="utf-8")
        tdir = pathlib.Path(self.tmp.name)
        agystate = tdir / "agystate"
        (agystate / "sends").mkdir(parents=True)
        bkey = os.path.realpath(str(self.board))
        now_dt = datetime.datetime(2026, 12, 10, 10, 0)
        now_ep = time.mktime(now_dt.timetuple())
        stat_raw = pathlib.Path("/proc", str(os.getpid()), "stat").read_text(encoding="utf-8")
        pstart = stat_raw[stat_raw.rfind(")") + 1:].split()[19]
        (agystate / "watcher.json").write_text(json.dumps({bkey: {
            "pid": os.getpid(), "pid_start": pstart, "beat": now_ep,
            "open": {"orc-20-agy": [now_ep - 190, None, "Herdr pane w1:p2"]},
        }}), encoding="utf-8")
        (agystate / "sends" / "msg-click-1.json").write_text(json.dumps({
            "id": "msg-click-1", "kind": "send", "board": bkey, "status": "queued",
            "vendor": "claude", "sender": "orchestrator", "recipient": "orc-10-cld",
            "worker": "orc-10-cld", "delivery_mode": "mailbox_hook",
            "written_at": "2026-12-10 09:55", "written_epoch": now_ep - 300,
            "reason_kind": "busy", "reason": "worker busy",
            "preview": "Go ahead and merge PR #412", "acknowledged": False,
        }), encoding="utf-8")

        # Compute exact 1-based screen row positions for lines=24, cols=80 (usable_w=79, body_h=23).
        p_info = board_view.parse_watcher_prompts(
            board_view.read_watcher_entry(str(agystate / "watcher.json"), str(self.board)),
            now=now_dt, check_pid=False,
        )
        m_info = board_view.parse_sends_messages(
            [json.loads((agystate / "sends" / "msg-click-1.json").read_text(encoding="utf-8"))],
            now=now_dt,
        )
        ref_entries = board_view.render_entries(
            RICH_BOARD, 79, now=now_dt, default_repo_url="https://github.com/acme/atlas",
            prompts=p_info, messages=m_info,
        )

        def row1_of(pred):
            idx = next(i for i, e in enumerate(ref_entries) if pred(e))
            return idx + 1

        prompt_row = row1_of(lambda e: (e.get("item") or {}).get("kind") == "prompt")
        blank_row = row1_of(lambda e: not e.get("is_header") and e.get("item") is None and not board_view.spans_plain(e["spans"]))
        msg_hdr_row = row1_of(lambda e: e.get("is_header") and e.get("group") == "messages")
        msg_row = row1_of(lambda e: (e.get("item") or {}).get("kind") == "message")
        dec_row = row1_of(lambda e: (e.get("item") or {}).get("kind") == "decision")
        # Pick the "next:" continuation line of the first Blocked Active row (orc-20-agy).
        act_next_row = row1_of(
            lambda e: (e.get("item") or {}).get("key") == ("active", "orc-20-agy")
            and "next:" in board_view.spans_plain(e["spans"])
        )
        watch_idx = next(i for i, e in enumerate(ref_entries) if (e.get("item") or {}).get("kind") == "watching")
        watch_row_at_bottom = (watch_idx - max(0, len(ref_entries) - 23)) + 1

        def wait_for(fd, buf, needle, timeout=3.0):
            dl = time.monotonic() + timeout
            while needle not in buf[0] and time.monotonic() < dl:
                self._drain(fd, buf, 0.08)
            self.assertIn(needle, buf[0])

        pid, fd = self._fork_view(
            ["--repo-url", "https://github.com/acme/atlas"],
            lines=24, cols=80, env_extra={
                "BOARD_NOW": "2026-12-10 10:00", "NO_COLOR": None,
                "BOARD_AGY_STATE": str(agystate), "BOARD_PROC": "/proc",
            },
        )
        seen = [b""]
        try:
            wait_for(fd, seen, b"MESSAGES (1)")
            self.assertIn(b"PROMPTS OPEN (1)", seen[0])

            # 1. Click blank separator line -> no-op; click section header -> folds MESSAGES, click again -> unfolds.
            seen[0] = b""
            os.write(fd, ("\x1b[<0;5;%dM" % blank_row).encode("ascii"))
            self._drain(fd, seen, 0.25)
            self.assertEqual(seen[0], b"")
            os.write(fd, ("\x1b[<0;5;%dM" % msg_hdr_row).encode("ascii"))
            wait_for(fd, seen, b"click to show")
            seen[0] = b""
            os.write(fd, ("\x1b[<0;5;%dM" % msg_hdr_row).encode("ascii"))
            wait_for(fd, seen, b"queued (unread)")

            # 2. Click PROMPTS OPEN row -> opens detail with OSC 8 link; click inside keeps open;
            #    click outside (empty space below detail) closes.
            seen[0] = b""
            os.write(fd, ("\x1b[<0;5;%dM" % prompt_row).encode("ascii"))
            wait_for(fd, seen, b"DETAIL")
            self.assertIn(b"Herdr pane w1:p2", seen[0])
            self.assertIn(b"\x1b]8;;https://github.com/acme/atlas/pull/419\x1b\\", seen[0])
            # Click inside detail content (row 2) -> stays open (no redraw).
            seen[0] = b""
            os.write(fd, b"\x1b[<0;5;2M")
            self._drain(fd, seen, 0.25)
            self.assertEqual(seen[0], b"")
            # Click outside detail content (empty row 22 below detail) -> closes cleanly.
            os.write(fd, b"\x1b[<0;5;22M")
            wait_for(fd, seen, b"PROMPTS OPEN (1)")

            # 3. Click MESSAGES row -> opens message detail; Esc closes.
            seen[0] = b""
            os.write(fd, ("\x1b[<0;5;%dM" % msg_row).encode("ascii"))
            wait_for(fd, seen, b"Send id:")
            self.assertIn(b"msg-click-1", seen[0])
            self.assertIn(b"Remove:", seen[0])
            self.assertIn(b"board.py sends --ack msg-click-1 (withdraws unread)", seen[0])
            self.assertIn(b"\x1b]8;;https://github.com/acme/atlas/pull/412\x1b\\", seen[0])
            seen[0] = b""
            os.write(fd, b"\x1b")
            wait_for(fd, seen, b"MESSAGES (1)")

            # 4. Click WAITING ON YOU row -> opens decision detail; click bottom status bar closes.
            seen[0] = b""
            os.write(fd, ("\x1b[<0;5;%dM" % dec_row).encode("ascii"))
            wait_for(fd, seen, b"Question:")
            self.assertIn(b"\x1b]8;;https://github.com/acme/atlas/pull/412\x1b\\", seen[0])
            plain_dec = re.sub(rb"\x1b\][^\x1b]*\x1b\\|\x1b\[[0-9;?]*[A-Za-z]", b"", seen[0])
            self.assertIn(b"Merge PR #412 now or wait?", plain_dec)
            seen[0] = b""
            os.write(fd, b"\x1b[<0;5;24M")
            wait_for(fd, seen, b"WAITING ON YOU (2)")

            # 5. Click Active row (its "next:" continuation line) -> opens full 13-col detail.
            seen[0] = b""
            os.write(fd, ("\x1b[<0;5;%dM" % act_next_row).encode("ascii"))
            wait_for(fd, seen, b"active/b.md")
            self.assertIn(b"id-20", seen[0])
            self.assertIn(b"\x1b]8;;https://github.com/acme/atlas/pull/419\x1b\\", seen[0])
            seen[0] = b""
            os.write(fd, b"\x1b[<0;5;24M")
            wait_for(fd, seen, b"Blocked (2)")

            # 6. Wheel scrolling still scrolls; jump to bottom (G) and click WATCHING row.
            seen[0] = b""
            os.write(fd, b"\x1b[<65;5;5M")
            wait_for(fd, seen, b"4-26/")
            seen[0] = b""
            os.write(fd, b"G")
            wait_for(fd, seen, b"WATCHING (1)")
            seen[0] = b""
            os.write(fd, ("\x1b[<0;5;%dM" % watch_row_at_bottom).encode("ascii"))
            wait_for(fd, seen, b"wake 30-cld")
            plain_wtc = re.sub(rb"\x1b\][^\x1b]*\x1b\\|\x1b\[[0-9;?]*[A-Za-z]", b"", seen[0])
            self.assertIn(b"PR #408 merges", plain_wtc)
            seen[0] = b""
            os.write(fd, b"\x1b")
            wait_for(fd, seen, b"WATCHING (1)")

            # 7. Keyboard inspect (`o`, Enter, Esc) still works.
            seen[0] = b""
            os.write(fd, b"g")
            self._drain(fd, seen, 0.2)
            seen[0] = b""
            os.write(fd, b"o")
            wait_for(fd, seen, b"INSPECT")
            seen[0] = b""
            os.write(fd, b"\r")
            wait_for(fd, seen, b"DETAIL")
            seen[0] = b""
            os.write(fd, b"\x1b")
            wait_for(fd, seen, b"PROMPTS OPEN (1)")

            os.write(fd, b"q")
            self._drain(fd, seen, 0.4)
            _, st = os.waitpid(pid, 0)
            self.assertTrue(os.WIFEXITED(st) and os.WEXITSTATUS(st) == 0)
        finally:
            self._cleanup_child(pid, fd)

    def test_pty_live_messages_reload_ack_and_detail_close_on_delivery(self):
        self.board.write_text(RICH_BOARD, encoding="utf-8")
        tdir = pathlib.Path(self.tmp.name)
        agystate = tdir / "agystate"
        agystate.mkdir()
        bkey = os.path.realpath(str(self.board))
        stat_raw = pathlib.Path("/proc", str(os.getpid()), "stat").read_text(encoding="utf-8")
        pstart = stat_raw[stat_raw.rfind(")") + 1:].split()[19]
        (agystate / "watcher.json").write_text(json.dumps({bkey: {
            "pid": os.getpid(), "pid_start": pstart, "beat": time.time(), "open": {},
        }}), encoding="utf-8")
        (tdir / "usage.json").write_text(json.dumps({
            "accounts": [{"name": "team-cld", "seven_day": {"used_percentage": 25}}]
        }), encoding="utf-8")

        pid, fd = self._fork_view(
            [], lines=18, cols=80,
            env_extra={"NO_COLOR": "1", "BOARD_AGY_STATE": str(agystate), "BOARD_PROC": "/proc"},
        )
        seen = [b""]
        try:
            self._drain(fd, seen, 0.7)
            self.assertIn(b"WAITING ON YOU", seen[0])
            self.assertIn(b"team-cld", seen[0])
            self.assertNotIn(b"MESSAGES", seen[0])

            # Queued send appears in sends/ -> PTY live-reloads and shows MESSAGES (1).
            seen[0] = b""
            sdir = agystate / "sends"
            sdir.mkdir()
            rec_p = sdir / "live-q-1.json"
            rec_p.write_text(json.dumps({
                "id": "live-q-1", "kind": "send", "board": bkey, "status": "queued",
                "vendor": "agy", "sender": "orchestrator", "recipient": "orc-20-agy",
                "worker": "orc-20-agy", "delivery_mode": "mailbox_hook",
                "written_at": "2026-12-17 10:00", "written_epoch": time.time() - 120,
                "preview": "Check live reload", "acknowledged": False,
            }), encoding="utf-8")
            dl = time.monotonic() + 4.0
            while b"MESSAGES (1)" not in seen[0] and time.monotonic() < dl:
                self._drain(fd, seen, 0.1)
            self.assertIn(b"MESSAGES (1)", seen[0])
            self.assertIn(b"queued (unread)", seen[0])
            self.assertIn(b"Check live reload", seen[0])

            # Click the message row (derived from render_entries) -> opens detail.
            q_rec = json.loads(rec_p.read_text(encoding="utf-8"))
            ref_q = board_view.render_entries(RICH_BOARD, 79, messages=board_view.parse_sends_messages([q_rec]))
            q_row1 = next(i + 1 for i, e in enumerate(ref_q) if (e.get("item") or {}).get("kind") == "message")
            seen[0] = b""
            os.write(fd, ("\x1b[<0;5;%dM" % q_row1).encode("ascii"))
            dl = time.monotonic() + 3.0
            while b"live-q-1" not in seen[0] and time.monotonic() < dl:
                self._drain(fd, seen, 0.1)
            self.assertIn(b"Send id: live-q-1", seen[0])

            # Hook writes mailbox ack receipt -> message becomes delivered, detail closes cleanly,
            # MESSAGES disappears, and usage footer returns on the same reload.
            seen[0] = b""
            acks = agystate / "mailbox" / "orc-20-agy" / "acks"
            acks.mkdir(parents=True)
            ack_file = acks / "live-q-1.json"
            ack_file.write_text(json.dumps({
                "id": "live-q-1", "injected_epoch": time.time(), "event": "PreInvocation",
            }), encoding="utf-8")
            dl = time.monotonic() + 4.0
            while b"WAITING ON YOU" not in seen[0] and time.monotonic() < dl:
                self._drain(fd, seen, 0.1)
            self.assertIn(b"WAITING ON YOU", seen[0])
            self.assertIn(b"team-cld", seen[0])
            self.assertNotIn(b"MESSAGES", seen[0])
            self.assertNotIn(b"DETAIL", seen[0])

            # Removing the ack file (even while MESSAGES was empty) reloads and re-shows MESSAGES (1).
            seen[0] = b""
            ack_file.unlink()
            dl = time.monotonic() + 4.0
            while b"MESSAGES (1)" not in seen[0] and time.monotonic() < dl:
                self._drain(fd, seen, 0.1)
            self.assertIn(b"MESSAGES (1)", seen[0])

            # Remove queued send and test live pending PID exit -> orch/ -> failed transition in open detail.
            rec_p.unlink()
            dl = time.monotonic() + 4.0
            while b"WAITING ON YOU" not in seen[0] and time.monotonic() < dl:
                self._drain(fd, seen, 0.1)

            sleeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
            try:
                sp_raw = pathlib.Path("/proc", str(sleeper.pid), "stat").read_text(encoding="utf-8")
                sp_start = sp_raw[sp_raw.rfind(")") + 1:].split()[19]
                orch = agystate / "mailbox" / "orc-20-agy" / "orch"
                orch.mkdir(parents=True, exist_ok=True)
                orch_file = orch / "live-p-1.json"
                orch_file.write_text('{"id":"live-p-1"}', encoding="utf-8")
                seen[0] = b""
                (sdir / "live-p-1.json").write_text(json.dumps({
                    "id": "live-p-1", "kind": "send", "board": bkey, "status": "pending",
                    "vendor": "agy", "sender": "orchestrator", "recipient": "orc-20-agy",
                    "worker": "orc-20-agy", "pid": sleeper.pid, "pid_start": sp_start,
                    "written_at": "2026-12-17 10:00", "written_epoch": time.time() - 5,
                    "preview": "Live sender exit test", "acknowledged": False,
                }), encoding="utf-8")
                dl = time.monotonic() + 4.0
                while b"Live sender exit test" not in seen[0] and time.monotonic() < dl:
                    self._drain(fd, seen, 0.1)
                self.assertIn(b"pending", seen[0])

                # Open detail on the pending row (derived from render_entries), then terminate the sender.
                p_rec = json.loads((sdir / "live-p-1.json").read_text(encoding="utf-8"))
                ref_p = board_view.render_entries(RICH_BOARD, 79, messages=board_view.parse_sends_messages([p_rec]))
                p_row1 = next(i + 1 for i, e in enumerate(ref_p) if (e.get("item") or {}).get("kind") == "message")
                seen[0] = b""
                os.write(fd, ("\x1b[<0;5;%dM" % p_row1).encode("ascii"))
                dl = time.monotonic() + 3.0
                while b"Send id: live-p-1" not in seen[0] and time.monotonic() < dl:
                    self._drain(fd, seen, 0.1)

                seen[0] = b""
                sleeper.terminate()
                sleeper.wait(timeout=5)
                # Still in orch/ -> open detail live-updates from pending to queued (unread) (sender_exited).
                dl = time.monotonic() + 4.0
                while b"sender_exited" not in seen[0] and time.monotonic() < dl:
                    self._drain(fd, seen, 0.1)
                self.assertIn(b"queued (unread) (sender_exited)", seen[0])

                # Removing orch/ without ack -> open detail live-updates to failed (process_died).
                seen[0] = b""
                orch_file.unlink()
                dl = time.monotonic() + 4.0
                while b"process_died" not in seen[0] and time.monotonic() < dl:
                    self._drain(fd, seen, 0.1)
                self.assertIn(b"failed (process_died)", seen[0])
            finally:
                if sleeper.poll() is None:
                    sleeper.kill()
                    sleeper.wait()

            os.write(fd, b"\x1b")
            self._drain(fd, seen, 0.3)
            os.write(fd, b"q")
            self._drain(fd, seen, 0.4)
            _, st = os.waitpid(pid, 0)
            self.assertTrue(os.WIFEXITED(st) and os.WEXITSTATUS(st) == 0)
        finally:
            self._cleanup_child(pid, fd)

    def test_pty_duplicate_watching_names_click_and_remove(self):
        dup_board = (
            "# Board\n\n## Waiting on owner\n\n## Active\n\n## Watching\n\n"
            "| Item | Condition | Action when met | Added |\n"
            "|---|---|---|---|\n"
            "| PR #408 | cond-alpha | act-alpha | 2026-12-08 |\n"
            "| PR #408 | cond-beta | act-beta | 2026-12-09 |\n"
        )
        self.board.write_text(dup_board, encoding="utf-8")
        wdir = self._write_armed_empty_watcher()
        pid, fd = self._fork_view(
            [], lines=14, cols=70,
            env_extra={"NO_COLOR": "1", "BOARD_AGY_STATE": str(wdir), "BOARD_PROC": "/proc"},
        )
        seen = [b""]
        try:
            dl = time.monotonic() + 3.0
            while b"cond-beta" not in seen[0] and time.monotonic() < dl:
                self._drain(fd, seen, 0.1)
            ref = board_view.render_entries(dup_board, 69)
            beta_row1 = next(
                i + 1 for i, e in enumerate(ref)
                if (e.get("item") or {}).get("condition") == "cond-beta"
            )
            # Click the second duplicate Watching row -> opens cond-beta, NOT cond-alpha.
            seen[0] = b""
            os.write(fd, ("\x1b[<0;5;%dM" % beta_row1).encode("ascii"))
            dl = time.monotonic() + 3.0
            while b"act-beta" not in seen[0] and time.monotonic() < dl:
                self._drain(fd, seen, 0.1)
            self.assertIn(b"cond-beta", seen[0])
            self.assertNotIn(b"cond-alpha", seen[0])

            # Removing the inspected second row closes detail instead of silently switching to cond-alpha.
            seen[0] = b""
            self.board.write_text(
                "# Board\n\n## Waiting on owner\n\n## Active\n\n## Watching\n\n"
                "| Item | Condition | Action when met | Added |\n"
                "|---|---|---|---|\n"
                "| PR #408 | cond-alpha | act-alpha | 2026-12-08 |\n",
                encoding="utf-8",
            )
            dl = time.monotonic() + 4.0
            while b"WATCHING (1)" not in seen[0] and time.monotonic() < dl:
                self._drain(fd, seen, 0.1)
            self.assertIn(b"WATCHING (1)", seen[0])
            self.assertNotIn(b"DETAIL", seen[0])
            self.assertNotIn(b"act-alpha", seen[0])

            os.write(fd, b"q")
            self._drain(fd, seen, 0.4)
            _, st = os.waitpid(pid, 0)
            self.assertTrue(os.WIFEXITED(st) and os.WEXITSTATUS(st) == 0)
        finally:
            self._cleanup_child(pid, fd)


    def test_pty_detail_overlay_resolves_named_repo_urls(self):
        tdir = pathlib.Path(self.tmp.name)
        (tdir / "LOCAL.md").write_text(
            "- GitHub organization: upstream\n\n"
            "## Repos\n\n"
            "| Name | Checkout | GitHub | Notes |\n"
            "|---|---|---|---|\n"
            "| atlas | | `upstream/atlas` | default |\n"
            "| kit | | `upstream/kit` | secondary |\n",
            encoding="utf-8",
        )
        mboard = (
            "# Board\n\n## Waiting on owner\n\n## Active\n\n"
            "| Session | Repo | State | PRs owned |\n|---|---|---|---|\n"
            "| `orc-2-agy` | kit | running | #10 open head bbb |\n\n"
            "## Watching\n\n"
            "| Item | Condition | Action when met | Added |\n|---|---|---|---|\n"
            "| kit#10 merge | kit#10 merges | wake orc-2-agy | 2026-12-09 |\n"
        )
        self.board.write_text(mboard, encoding="utf-8")
        wdir = self._write_armed_empty_watcher()
        ref = board_view.render_entries(mboard, 79, board_path=str(self.board))
        w_row1 = next(i + 1 for i, e in enumerate(ref) if (e.get("item") or {}).get("kind") == "watching")

        pid, fd = self._fork_view(
            [], lines=18, cols=80,
            env_extra={"NO_COLOR": None, "BOARD_AGY_STATE": str(wdir), "BOARD_PROC": "/proc"},
        )
        seen = [b""]
        try:
            dl = time.monotonic() + 3.0
            while b"kit#10 merge" not in seen[0] and time.monotonic() < dl:
                self._drain(fd, seen, 0.1)
            self.assertIn(b"\x1b]8;;https://github.com/upstream/kit/pull/10\x1b\\", seen[0])

            # Click the Watching row -> detail overlay also resolves kit#10 via repo_urls!
            seen[0] = b""
            os.write(fd, ("\x1b[<0;5;%dM" % w_row1).encode("ascii"))
            dl = time.monotonic() + 3.0
            while b"Links:" not in seen[0] and time.monotonic() < dl:
                self._drain(fd, seen, 0.1)
            self.assertIn(b"\x1b]8;;https://github.com/upstream/kit/pull/10\x1b\\", seen[0])

            os.write(fd, b"\x1b")
            self._drain(fd, seen, 0.2)
            os.write(fd, b"q")
            self._drain(fd, seen, 0.4)
            _, st = os.waitpid(pid, 0)
            self.assertTrue(os.WIFEXITED(st) and os.WEXITSTATUS(st) == 0)
        finally:
            self._cleanup_child(pid, fd)


if __name__ == "__main__":
    unittest.main()
