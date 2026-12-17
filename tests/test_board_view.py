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
| D1 | `orc-10-cld` | Merge PR #101 now or wait? | 2026-12-10 07:00 |
| D2 | `orc-20-agy` | Run array \\| or smoke test? | 2026-12-09 10:00 |

## Active

| Session | Kind | Model / effort | Worktree / branch | Issues / PRs | Handoff | State | Waits on | In contact with | Jobs (ID, output) | Next action | Session id | PRs owned |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `orc-10-cld` | issue-bound | Opus / high | `.claude/worktrees/10`; `fix/a` | #10, PR #101 | active/a.md | waiting-merge since 2026-12-10 07:00 | owner: D1 | — | — | Merge #101 | id-10 | #101 open head abc1234 approved bot1 |
| `orc-20-agy` | issue-bound | agy gemini-4-neon xhigh | `.claude/worktrees/20`; `feat/b` | #20, PR #102 | active/b.md | blocked since 2026-12-09 10:00; past 400k | owner: D2 | — | — | Relay D2 (435k tokens) | id-20 | #102 draft head def5678 |
| `orc-30-cld` | issue-bound | Opus / medium | `.claude/worktrees/30`; `fix/c` | #30, PR #103 | none | blocked since 2026-12-09 16:00 | upstream #107 | — | — | Rebase after #107 | id-30 | #103 open head 111222a failing |
| `orc-40-agy` | issue-bound | agy gemini-4-neon high | `.claude/worktrees/40`; `fix/d` | #40, PR #104 | none | waiting-review since 2026-12-09 18:00 | reviewer1 | — | — | Address comments | id-40 | #104 open head 333444b changes requested reviewer1 |
| `orc-50` | issue-bound | Opus / medium | `.claude/worktrees/50`; `feat/e` | #50, PR #105 | none | running since 2026-12-10 09:20; 418k ctx | Slurm job 12345 | — | slurm 12345 -> out.log | Inspect peak mem | id-50 | #105 open head 555666c |
| `orc-60-cld` | issue-bound | Opus / medium | `.claude/worktrees/60`; `old/f` | #60, PR #106 | active/f.md | stopped (node a; 2026-12-07 10:00) | reviewer2 | — | — | Wake later | id-60 | #106 open head 777888d |
| `orc-70-agy` | issue-bound | agy gemini-4-neon xhigh | `.claude/worktrees/70`; `old/g` | #70, PR #107 | active/g.md | stopped (2026-12-08 10:00) | owner merge of #107 | — | — | Retire after merge | id-70 | #100 merged; #107 open head 999000e approved bot1 |

## Watching

| Item | Condition | Action when met | Added |
|---|---|---|---|
| PR #107 merge | PR #107 merges | wake 30-cld | 2026-12-08 |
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
        self.assertIn("#101 approved", text)
        self.assertIn("#103 failing", text)
        self.assertIn("#104 changes req", text)
        self.assertNotIn("job 12345  Slurm job 12345", text)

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
        cop_board = (
            "# Board\n\n## Waiting on owner\n\n| # | Session | Question | Asked |\n|---|---|---|---|\n"
            "| D1 | `orc-99-agy` | Unlinked decision? | 2026-12-10 09:00 |\n\n"
            "## Active\n\n| Session | Model / effort | State |\n|---|---|---|\n"
            "| `orc-80-cop` | copilot gpt-6.2-sol high | running |\n"
            "| `orc-81` | copilot gpt-6.2-sol | running |\n"
            "| `orc-12` | — | running |\n"
            "| `orc-13-agy` | — | running |\n"
            "| `orc-9-agy` | Opus / medium | running |\n"
            "| `orc-10-cld` | Opus / high | running |\n\n"
            "## Watching\n\n| Item | Condition |\n|---|---|\n"
        )
        cop_txt = "\n".join(board_view.spans_plain(e["spans"])
                            for e in board_view.render_entries(cop_board, 80, flt="copilot", now=self.now))
        self.assertIn("80-cop", cop_txt)
        self.assertIn("81 (cop)", cop_txt)
        self.assertNotIn("10-cld", cop_txt)
        self.assertNotIn("12", cop_txt)
        agy_txt = "\n".join(board_view.spans_plain(e["spans"])
                            for e in board_view.render_entries(cop_board, 80, flt="agy", now=self.now))
        self.assertIn("99-agy", agy_txt)
        self.assertNotIn("13-agy", agy_txt)
        cld_txt = "\n".join(board_view.spans_plain(e["spans"])
                            for e in board_view.render_entries(cop_board, 80, flt="claude", now=self.now))
        self.assertIn("10-cld", cld_txt)
        self.assertIn("12", cld_txt)
        self.assertIn("13-agy", cld_txt)
        self.assertIn("9-agy", cld_txt)
        self.assertNotIn("80-cop", cld_txt)
        self.assertNotIn("81", cld_txt)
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
        self.assertIn("Merge PR #101 now or wait?", d_text)
        self.assertIn("fix/a", d_text)
        self.assertIn("https://github.com/example/project/pull/101", d_text)
        a_text = "\n".join(board_view.spans_plain(s) for s in board_view.build_detail_lines(
            data["active"][4], 80, repo_url=data["default_repo_url"], known_prs=kprs))
        self.assertIn("slurm 12345", a_text)
        self.assertIn("[418k]", a_text)
        self.assertIn("https://github.com/example/project/issues/50", a_text)
        self.assertIn("https://github.com/example/project/pull/105", a_text)
        w_text = "\n".join(board_view.spans_plain(s) for s in board_view.build_detail_lines(
            data["watching"][0], 80, repo_url=data["default_repo_url"], known_prs=kprs))
        self.assertIn("wake 30-cld", w_text)
        self.assertIn("https://github.com/example/project/pull/107", w_text)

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

    def test_repos_table_bare_refs_stay_default_and_named_refs_link_per_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            main_co = root / "atlas"
            (main_co / ".git").mkdir(parents=True)
            (main_co / ".git" / "config").write_text('[remote "origin"]\n\turl = git@github.com:forkuser/atlas.git\n')
            other_co = root / "toolkit"
            (other_co / ".git").mkdir(parents=True)
            (other_co / ".git" / "config").write_text('[remote "origin"]\n\turl = git@github.com:acme/toolkit.git\n')
            state = root / "state"
            state.mkdir()
            (state / "LOCAL.md").write_text(
                "- GitHub organization: acme\n\n"
                "## Repos\n\n"
                "| Name | Checkout | GitHub | Notes |\n"
                "|---|---|---|---|\n"
                "| atlas | `%s` | acme/atlas | default |\n"
                "| toolkit | `%s` | | from organization |\n" % (main_co, other_co)
            )
            btxt = (
                "# Board\n\n## Waiting on owner\n\n"
                "| # | Session | Question | Asked |\n|---|---|---|---|\n"
                "| D1 | `orc-2-agy` | Merge PR toolkit#99 after #99 (see ext/lib#5)? | 2026-12-10 09:00 |\n\n"
                "## Active\n\n"
                "| Session | Worktree / branch | State | Waits on | Next action | PRs owned | Repo |\n"
                "|---|---|---|---|---|---|---|\n"
                "| `orc-1-cld` | `%s`; `main` | running | — | Fix #99 | #101 open head aaa approved | — |\n"
                "| `orc-2-agy` | `%s`; `fix/tk` | waiting-merge | owner: D1 (#99) | Merge toolkit#99 | toolkit#99 open head bbb approved | toolkit |\n\n"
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
            self.assertIn("\033[94m#101\033[0m", colored)
            self.assertNotIn("acme/atlas#101", colored)
            self.assertIn("\033[94mtoolkit#99\033[0m", colored)
            self.assertIn("\033[94mext/lib#5\033[0m", colored)
            # Bare #99 (even on orc-2-agy's row and D1!) always links to default repo atlas/issues/99;
            # toolkit#99 links to acme/toolkit/pull/99.
            self.assertIn("\033]8;;https://github.com/acme/atlas/issues/99\033\\", colored)
            self.assertNotIn("forkuser/atlas", colored)
            self.assertNotIn("https://github.com/acme/toolkit/issues/99", colored)
            self.assertIn("\033]8;;https://github.com/acme/toolkit/pull/99\033\\", colored)
            self.assertIn("\033]8;;https://github.com/acme/atlas/pull/101\033\\", colored)
            self.assertIn("\033]8;;https://github.com/ext/lib/issues/5\033\\", colored)
            parsed = board_view.annotate_row_repos(board_view.parse_board(btxt), board_path=str(bpath))
            det = "\n".join(board_view.spans_plain(s) for s in board_view.build_detail_lines(
                parsed["active"][1], 90, repo_url=parsed["default_repo_url"],
                known_prs=parsed["known_prs"], repo_urls=parsed["repo_urls"]))
            self.assertIn("https://github.com/acme/toolkit/pull/99", det)
            self.assertIn("https://github.com/acme/atlas/issues/99", det)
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
            self.assertIn("\033[94m#101\033[0m", linked)
            self.assertIn("\033]8;;https://github.com/acme/atlas/pull/101\033\\", linked)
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
            self.assertIn("\033]8;;https://github.com/acme/atlas/pull/101\033\\", nc)
            for bad_args in (["--filter", "bogus"], ["--width", "0"], ["--repo-url", "not-a-url"]):
                res = subprocess.run(
                    [sys.executable, "-I", str(KIT / "board_view.py"), "--board", str(bpath)] + bad_args,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                )
                self.assertNotEqual(res.returncode, 0, bad_args)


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

    def test_plain_when_piped(self):
        out = subprocess.run(
            [sys.executable, "-I", str(KIT / "board_view.py"), "--board", str(self.board)],
            stdout=subprocess.PIPE, check=True,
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
        pid, fd = self._fork_view(
            ["--repo-url", "https://github.com/acme/atlas"],
            lines=16, cols=70, env_extra={"BOARD_NOW": "2026-12-10 10:00", "NO_COLOR": None},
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
            self.assertIn(b"https://github.com/acme/atlas/pull/101", out)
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


if __name__ == "__main__":
    unittest.main()
