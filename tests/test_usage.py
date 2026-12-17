"""Tests for passive usage writers, install, undo, and board_view footer integration.

Run: python3 -m unittest discover -s tests -p test_usage.py -v
"""
import datetime
import json
import os
import pathlib
import shlex
import subprocess
import sys
import tempfile
import time
import unittest

KIT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(KIT))
import runtime_state  # noqa: E402,F401

import agy  # noqa: E402
import board_view  # noqa: E402
import usage  # noqa: E402

USAGE_CLI = str(KIT / "usage.py")
USAGE_STATUS = str(KIT / "bin" / "usage-status")
AGY_STATUS = str(KIT / "bin" / "agy-status")

GIT_ID = {
    "GIT_AUTHOR_NAME": "tester",
    "GIT_AUTHOR_EMAIL": "tester@example.com",
    "GIT_COMMITTER_NAME": "tester",
    "GIT_COMMITTER_EMAIL": "tester@example.com",
}


def c_locale_env(**extra):
    env = dict(os.environ, LC_ALL="C", LANG="C")
    for key in (
        "PYTHONUTF8", "PYTHONIOENCODING", "CLAUDE_CONFIG_DIR",
        "BOARD_AGY_SETTINGS", "BOARD_CLAUDE", "BOARD_COPILOT", "COPILOT_HOME",
    ):
        env.pop(key, None)
    env.update(extra)
    return env


class UsageFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(os.path.realpath(self.tmp.name))
        self.state = self.root / "state"
        self.state.mkdir()
        self.claude_a = self.root / "claude-a"
        self.claude_a.mkdir()
        self.claude_b = self.root / "claude-b"
        self.claude_b.mkdir()
        self.agy_dir = self.root / "agy-cli"
        self.agy_dir.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args, ok=True, env=None):
        r = subprocess.run(
            [sys.executable, USAGE_CLI, *args],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            universal_newlines=True, env=c_locale_env(**(env or {})),
        )
        if ok:
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        return r

    def run_wrapper(self, payload, *args, env=None):
        raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        r = subprocess.run(
            [sys.executable, USAGE_STATUS, *args],
            input=raw, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=c_locale_env(**(env or {})), timeout=30,
        )
        return r


class TestParsingAndWriteOnChange(UsageFixture):
    def test_claude_and_agy_parsing_and_weekly_only_filter(self):
        usage.save_accounts(str(self.state), [
            {"name": "work-cld", "vendor": "claude", "config_dir": str(self.claude_a), "five_hour": False},
            {"name": "alt-cld", "vendor": "claude", "config_dir": str(self.claude_b), "five_hour": True},
            {"name": "agy", "vendor": "agy", "config_dir": str(self.agy_dir), "five_hour": True},
        ])
        (self.state / "account.env").write_text(
            "CLAUDE_CONFIG_DIR='%s'\n" % str(self.claude_a), encoding="utf-8"
        )
        now = 1797000000.0
        # Before first API response (no rate_limits): writes nothing, does not create usage.json.
        self.assertFalse(usage.record_usage(
            str(self.state), {"model": {"display_name": "Opus"}}, vendor="claude",
            config_dir=str(self.claude_a), now_epoch=now,
        ))
        self.assertFalse((self.state / "usage.json").exists())

        # Weekly-only Claude account drops five_hour even when payload includes one.
        work_payload = {
            "rate_limits": {
                "five_hour": {"used_percentage": 40.0, "resets_at": 1797010000},
                "seven_day": {"used_percentage": 89.0, "resets_at": 1797400000},
            }
        }
        self.assertTrue(usage.record_usage(
            str(self.state), work_payload, vendor="claude",
            config_dir=str(self.claude_a), now_epoch=now,
        ))
        upath = self.state / "usage.json"
        doc = json.loads(upath.read_text(encoding="utf-8"))
        self.assertEqual(len(doc["accounts"]), 1)
        work_acc = doc["accounts"][0]
        self.assertEqual(work_acc["name"], "work-cld")
        self.assertTrue(work_acc["active"])
        self.assertNotIn("five_hour", work_acc)
        self.assertEqual(work_acc["seven_day"], {"used_percentage": 89.0, "resets_at": 1797400000})

        # Identical refresh does NOT rewrite usage.json (same inode and mtime_ns).
        st_before = upath.stat()
        self.assertFalse(usage.record_usage(
            str(self.state), work_payload, vendor="claude",
            config_dir=str(self.claude_a), now_epoch=now + 30,
        ))
        st_after = upath.stat()
        self.assertEqual((st_before.st_ino, st_before.st_mtime_ns), (st_after.st_ino, st_after.st_mtime_ns))

        # Small resets_at jitter (<=60s) and sub-percent noise that keeps the displayed int % cause zero writes.
        jitter_payload = {
            "rate_limits": {"seven_day": {"used_percentage": 89.3, "resets_at": 1797400060}}
        }
        self.assertFalse(usage.record_usage(
            str(self.state), jitter_payload, vendor="claude",
            config_dir=str(self.claude_a), now_epoch=now + 40,
        ))

        # Second Claude account writes both 5h and 7d, marked inactive while claude-a is in account.env.
        alt_payload = {
            "rate_limits": {
                "five_hour": {"used_percentage": 55.4, "resets_at": 1797009000},
                "seven_day": {"used_percentage": 22.0, "resets_at": 1797500000},
            }
        }
        self.assertTrue(usage.record_usage(
            str(self.state), alt_payload, vendor="claude",
            config_dir=str(self.claude_b), now_epoch=now,
        ))

        # agy with gemini-5h, gemini-weekly, and 3p-* picks gemini-* by default.
        agy_payload = {
            "quota": {
                "3p-5h": {"remaining_fraction": 0.10, "reset_time": "2026-12-11T15:00:00.000Z", "reset_in_seconds": 3600},
                "gemini-5h": {"remaining_fraction": 0.82, "reset_time": "2026-12-11T16:00:00.000Z", "reset_in_seconds": 7200},
                "gemini-weekly": {"remaining_fraction": 0.88, "reset_time": "2026-12-17T00:00:00.000Z", "reset_in_seconds": 400000},
            }
        }
        self.assertTrue(usage.record_usage(
            str(self.state), agy_payload, vendor="agy",
            config_dir=str(self.agy_dir), now_epoch=now,
        ))

        # agy idle refresh where reset_in_seconds ticks and remaining_fraction shifts below 0.5%: zero write.
        st_before = upath.stat()
        agy_tick = {
            "quota": {
                "gemini-5h": {"remaining_fraction": 0.822, "reset_time": "2026-12-11T16:00:00.000Z", "reset_in_seconds": 7195},
                "gemini-weekly": {"remaining_fraction": 0.879, "reset_time": "2026-12-17T00:00:00.000Z", "reset_in_seconds": 399995},
            }
        }
        self.assertFalse(usage.record_usage(
            str(self.state), agy_tick, vendor="agy",
            config_dir=str(self.agy_dir), now_epoch=now + 5,
        ))
        st_after = upath.stat()
        self.assertEqual((st_before.st_ino, st_before.st_mtime_ns), (st_after.st_ino, st_after.st_mtime_ns))

        # Ordering follows usage-accounts.json, not write order.
        doc = json.loads(upath.read_text(encoding="utf-8"))
        self.assertEqual([a["name"] for a in doc["accounts"]], ["work-cld", "alt-cld", "agy"])
        self.assertEqual([a["active"] for a in doc["accounts"]], [True, False, True])
        self.assertEqual(doc["accounts"][2]["five_hour"]["used_percentage"], 18.0)
        self.assertEqual(doc["accounts"][2]["seven_day"]["used_percentage"], 12.0)

        # Switching account.env moves active=* on the next refresh even if quota numbers did not change.
        (self.state / "account.env").write_text(
            "CLAUDE_CONFIG_DIR='%s'\n" % str(self.claude_b), encoding="utf-8"
        )
        self.assertTrue(usage.record_usage(
            str(self.state), agy_tick, vendor="agy",
            config_dir=str(self.agy_dir), now_epoch=now + 10,
        ))
        doc = json.loads(upath.read_text(encoding="utf-8"))
        self.assertEqual([a["active"] for a in doc["accounts"]], [False, True, True])

    def test_explicit_config_dir_beats_ambient_claude_config_dir(self):
        usage.save_accounts(str(self.state), [
            {"name": "work-cld", "vendor": "claude", "config_dir": str(self.claude_a), "five_hour": True},
            {"name": "alt-cld", "vendor": "claude", "config_dir": str(self.claude_b), "five_hour": True},
        ])
        old = os.environ.get("CLAUDE_CONFIG_DIR")
        os.environ["CLAUDE_CONFIG_DIR"] = str(self.claude_b)
        try:
            self.assertTrue(usage.record_usage(
                str(self.state),
                {"rate_limits": {"five_hour": {"used_percentage": 15, "resets_at": 1797010000}}},
                vendor="claude", config_dir=str(self.claude_a), now_epoch=1797000000.0,
            ))
        finally:
            if old is None:
                os.environ.pop("CLAUDE_CONFIG_DIR", None)
            else:
                os.environ["CLAUDE_CONFIG_DIR"] = old
        doc = json.loads((self.state / "usage.json").read_text(encoding="utf-8"))
        self.assertEqual([a["name"] for a in doc["accounts"]], ["work-cld"])

    def test_active_flag_without_account_env_never_marks_two_claude_accounts_active(self):
        usage.save_accounts(str(self.state), [
            {"name": "work-cld", "vendor": "claude", "config_dir": str(self.claude_a), "five_hour": True},
            {"name": "alt-cld", "vendor": "claude", "config_dir": str(self.claude_b), "five_hour": True},
            {"name": "agy", "vendor": "agy", "config_dir": str(self.agy_dir), "five_hour": True},
        ])
        now = 1797000000.0
        self.assertTrue(usage.record_usage(
            str(self.state),
            {"rate_limits": {"five_hour": {"used_percentage": 10, "resets_at": 1797010000}}},
            vendor="claude", config_dir=str(self.claude_a), now_epoch=now,
        ))
        # Pre-first-response refresh from a not-yet-recorded Claude account does not clear work-cld's active.
        self.assertFalse(usage.record_usage(
            str(self.state), {"model": {"display_name": "Opus"}},
            vendor="claude", config_dir=str(self.claude_b), now_epoch=now + 0.5,
        ))
        doc_mid = json.loads((self.state / "usage.json").read_text(encoding="utf-8"))
        self.assertTrue(doc_mid["accounts"][0]["active"])

        self.assertTrue(usage.record_usage(
            str(self.state),
            {"rate_limits": {"five_hour": {"used_percentage": 20, "resets_at": 1797010000}}},
            vendor="claude", config_dir=str(self.claude_b), now_epoch=now + 1,
        ))
        doc = json.loads((self.state / "usage.json").read_text(encoding="utf-8"))
        by_name = {a["name"]: a for a in doc["accounts"]}
        # Second Claude writer cleared active on the first.
        self.assertFalse(by_name["work-cld"]["active"])
        self.assertTrue(by_name["alt-cld"]["active"])
        # agy writing does not clear alt-cld's active state.
        self.assertTrue(usage.record_usage(
            str(self.state),
            {"quota": {"gemini-5h": {"remaining_fraction": 0.9, "reset_time": "2026-12-11T16:00:00Z"}}},
            vendor="agy", config_dir=str(self.agy_dir), now_epoch=now + 2,
        ))
        doc2 = json.loads((self.state / "usage.json").read_text(encoding="utf-8"))
        by_name2 = {a["name"]: a for a in doc2["accounts"]}
        self.assertFalse(by_name2["work-cld"]["active"])
        self.assertTrue(by_name2["alt-cld"]["active"])
        self.assertTrue(by_name2["agy"]["active"])

    def test_agy_exhausted_full_fallback_seconds_jitter_and_zero_time(self):
        # True reset sits right at :30 into a minute so any 60s pre-rounding would jitter by 60s.
        now = 1797000029.6
        w5, w7 = usage.parse_agy_windows({
            "quota": {
                "gemini-5h": {"remaining_fraction": 0.0, "reset_time": "0001-01-01T00:00:00Z", "reset_in_seconds": 3600},
                "gemini-weekly": {"remaining_fraction": 1.0, "reset_in_seconds": 0, "reset_time": ""},
            }
        }, now_epoch=now)
        self.assertEqual(w5["used_percentage"], 100.0)
        # Go zero time rejected; stored unrounded epoch.
        self.assertEqual(w5["resets_at"], int(round(now + 3600)))
        self.assertEqual(w7, {"used_percentage": 0.0})

        # Repeated refreshes across the :30 boundary with <=1s jitter produce zero rewrites.
        usage.save_accounts(str(self.state), [
            {"name": "agy", "vendor": "agy", "config_dir": str(self.agy_dir), "five_hour": True},
        ])
        self.assertTrue(usage.record_usage(
            str(self.state), {"quota": {"gemini-5h": {"remaining_fraction": 0.5, "reset_in_seconds": 3600}}},
            vendor="agy", config_dir=str(self.agy_dir), now_epoch=now,
        ))
        for delta, secs in ((0.8, 3600), (1.4, 3599), (10.2, 3590), (25.0, 3575)):
            self.assertFalse(usage.record_usage(
                str(self.state), {"quota": {"gemini-5h": {"remaining_fraction": 0.5, "reset_in_seconds": secs}}},
                vendor="agy", config_dir=str(self.agy_dir), now_epoch=now + delta,
            ))

        # Single agy account fallback matches when config_dir=None even for a non-default folder.
        self.assertTrue(usage.record_usage(
            str(self.state), {"quota": {"gemini-5h": {"remaining_fraction": 0.4, "reset_in_seconds": 3500}}},
            vendor="agy", config_dir=None, now_epoch=now + 100,
        ))

        # Explicit quota_prefix selects 3p buckets.
        w5p, w7p = usage.parse_agy_windows({
            "quota": {
                "gemini-5h": {"remaining_fraction": 0.9},
                "3p-5h": {"remaining_fraction": 0.25},
                "3p-weekly": {"remaining_fraction": 0.6},
            }
        }, account={"quota_prefix": "3p"}, now_epoch=now)
        self.assertEqual(w5p["used_percentage"], 75.0)
        self.assertEqual(w7p["used_percentage"], 40.0)

    def test_bad_numbers_and_epoch_zero_rejected(self):
        w5, w7 = usage.parse_claude_windows({
            "rate_limits": {
                "five_hour": {"used_percentage": True, "resets_at": 1797010000},
                "seven_day": {"used_percentage": 42.0, "resets_at": 0},
            }
        })
        self.assertIsNone(w5)
        self.assertEqual(w7, {"used_percentage": 42.0})

        w5b, w7b = usage.parse_claude_windows({
            "rate_limits": {
                "five_hour": {"used_percentage": float("nan"), "resets_at": 1797010000},
                "seven_day": {"used_percentage": float("inf")},
            }
        })
        self.assertIsNone(w5b)
        self.assertIsNone(w7b)

    def test_partial_window_update_preserves_other_window(self):
        usage.save_accounts(str(self.state), [
            {"name": "alt-cld", "vendor": "claude", "config_dir": str(self.claude_b), "five_hour": True},
        ])
        self.assertTrue(usage.record_usage(
            str(self.state),
            {"rate_limits": {
                "five_hour": {"used_percentage": 30.0, "resets_at": 1797010000},
                "seven_day": {"used_percentage": 15.0, "resets_at": 1797400000},
            }},
            vendor="claude", config_dir=str(self.claude_b), now_epoch=1797000000.0,
        ))
        self.assertTrue(usage.record_usage(
            str(self.state),
            {"rate_limits": {"seven_day": {"used_percentage": 20.0, "resets_at": 1797400000}}},
            vendor="claude", config_dir=str(self.claude_b), now_epoch=1797020000.0,
        ))
        doc = json.loads((self.state / "usage.json").read_text(encoding="utf-8"))
        acc = doc["accounts"][0]
        self.assertEqual(acc["five_hour"], {"used_percentage": 30.0, "resets_at": 1797010000})
        self.assertEqual(acc["seven_day"], {"used_percentage": 20.0, "resets_at": 1797400000})

    def test_heartbeat_refreshes_updated_at_without_thrashing_or_touching_idle_accounts(self):
        usage.save_accounts(str(self.state), [
            {"name": "work-cld", "vendor": "claude", "config_dir": str(self.claude_a), "five_hour": False},
            {"name": "alt-cld", "vendor": "claude", "config_dir": str(self.claude_b), "five_hour": True},
        ])
        (self.state / "account.env").write_text("CLAUDE_CONFIG_DIR='%s'\n" % str(self.claude_b), encoding="utf-8")
        now = 1797000000.0
        p_work = {"rate_limits": {"seven_day": {"used_percentage": 50.0, "resets_at": 1797400000}}}
        p_alt = {"rate_limits": {"five_hour": {"used_percentage": 20.0, "resets_at": 1797010000}}}
        self.assertTrue(usage.record_usage(str(self.state), p_work, "claude", str(self.claude_a), now_epoch=now))
        self.assertTrue(usage.record_usage(str(self.state), p_alt, "claude", str(self.claude_b), now_epoch=now))
        upath = self.state / "usage.json"
        doc0 = json.loads(upath.read_text(encoding="utf-8"))
        ts0 = {a["name"]: a["updated_at"] for a in doc0["accounts"]}

        # Before HEARTBEAT_SECS: unchanged refresh does zero writes.
        st_before = upath.stat()
        self.assertFalse(usage.record_usage(
            str(self.state), p_alt, "claude", str(self.claude_b), now_epoch=now + usage.HEARTBEAT_SECS - 1,
        ))
        st_after = upath.stat()
        self.assertEqual((st_before.st_ino, st_before.st_mtime_ns), (st_after.st_ino, st_after.st_mtime_ns))

        # At HEARTBEAT_SECS: unchanged live reading refreshes ONLY the writer's updated_at.
        self.assertTrue(usage.record_usage(
            str(self.state), p_alt, "claude", str(self.claude_b), now_epoch=now + usage.HEARTBEAT_SECS,
        ))
        doc1 = json.loads(upath.read_text(encoding="utf-8"))
        ts1 = {a["name"]: a["updated_at"] for a in doc1["accounts"]}
        self.assertEqual(ts1["work-cld"], ts0["work-cld"])
        self.assertNotEqual(ts1["alt-cld"], ts0["alt-cld"])

        # Immediate follow-up after heartbeat does zero writes again.
        self.assertFalse(usage.record_usage(
            str(self.state), p_alt, "claude", str(self.claude_b), now_epoch=now + usage.HEARTBEAT_SECS + 10,
        ))

        # Payload with NO matching window (e.g. weekly-only account receiving only five_hour) never heartbeats.
        self.assertFalse(usage.record_usage(
            str(self.state), {"rate_limits": {"five_hour": {"used_percentage": 10.0}}},
            "claude", str(self.claude_a), now_epoch=now + 7200,
        ))
        doc2 = json.loads(upath.read_text(encoding="utf-8"))
        self.assertEqual({a["name"]: a["updated_at"] for a in doc2["accounts"]}["work-cld"], ts0["work-cld"])

        # Expired incoming window (resets_at <= now_epoch) never heartbeats, including exact
        # equality (resets_at == now_epoch) and mixed payloads (expired 5h + future 7d).
        self.assertTrue(ts1["alt-cld"].endswith("Z"))
        self.assertFalse(usage.record_usage(
            str(self.state), p_alt, "claude", str(self.claude_b), now_epoch=1797010000.0,
        ))
        self.assertFalse(usage.record_usage(
            str(self.state), p_alt, "claude", str(self.claude_b), now_epoch=1797010000.0 + 3600,
        ))
        doc_exp = json.loads(upath.read_text(encoding="utf-8"))
        self.assertEqual({a["name"]: a["updated_at"] for a in doc_exp["accounts"]}["alt-cld"], ts1["alt-cld"])
        p_mixed = {"rate_limits": {
            "five_hour": {"used_percentage": 20.0, "resets_at": 1797010000},
            "seven_day": {"used_percentage": 15.0, "resets_at": 1797400000},
        }}
        self.assertTrue(usage.record_usage(
            str(self.state), p_mixed, "claude", str(self.claude_b), now_epoch=now + usage.HEARTBEAT_SECS + 20,
        ))
        ts_mixed = {a["name"]: a["updated_at"] for a in json.loads(upath.read_text(encoding="utf-8"))["accounts"]}["alt-cld"]
        self.assertFalse(usage.record_usage(
            str(self.state), p_mixed, "claude", str(self.claude_b), now_epoch=1797010000.0 + 3600,
        ))
        doc3 = json.loads(upath.read_text(encoding="utf-8"))
        self.assertEqual({a["name"]: a["updated_at"] for a in doc3["accounts"]}["alt-cld"], ts_mixed)

        # Stale threshold constant stays in sync with board_view.py.
        self.assertEqual(usage.STALE_AFTER_SECS, board_view.USAGE_STALE_SECS)


class TestUsageStatusWrapper(UsageFixture):
    def setUp(self):
        super().setUp()
        usage.save_accounts(str(self.state), [
            {"name": "work-cld", "vendor": "claude", "config_dir": str(self.claude_a), "five_hour": False},
            {"name": "alt-cld", "vendor": "claude", "config_dir": str(self.claude_b), "five_hour": True},
            {"name": "agy", "vendor": "agy", "config_dir": str(self.agy_dir), "five_hour": True},
        ])

    def test_passes_raw_bytes_and_multiline_ansi_under_c_locale(self):
        raw = b'{"rate_limits":{"seven_day":{"used_percentage":25,"resets_at":1797400000}},"x":"\xff"}'
        owner = self.root / "owner.sh"
        captured = self.root / "captured.bin"
        owner.write_text(
            "#!/bin/sh\ncat > %s\nprintf '\\033[32mrow1\\033[0m\\nrow2\\n'\n" % shlex.quote(str(captured)),
            encoding="utf-8",
        )
        owner.chmod(0o755)
        r = self.run_wrapper(
            raw, "--state", str(self.state), "--vendor", "claude", "--then", str(owner),
            env={"CLAUDE_CONFIG_DIR": str(self.claude_a)},
        )
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stderr, b"")
        self.assertEqual(r.stdout, b"\033[32mrow1\033[0m\nrow2\n")
        self.assertEqual(captured.read_bytes(), raw)
        doc = json.loads((self.state / "usage.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["accounts"][0]["seven_day"]["used_percentage"], 25.0)

    def test_never_breaks_status_line_on_errors(self):
        (self.state / "usage.json").mkdir()
        for payload, st in (
            (b"not json at all", str(self.state)),
            (b"", str(self.state)),
            (b'{"rate_limits":{"seven_day":{"used_percentage":10}}}', str(self.state)),
            (b'{"rate_limits":{"seven_day":{"used_percentage":10}}}', str(self.root / "no-such-state")),
        ):
            r = self.run_wrapper(
                payload, "--state", st, "--vendor", "claude", "--then", "echo owner-ok",
                env={"CLAUDE_CONFIG_DIR": str(self.claude_a)},
            )
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"owner-ok\n", b""))

    def test_closed_stdout_and_hanging_owner_command(self):
        payload = json.dumps({"rate_limits": {"seven_day": {"used_percentage": 33, "resets_at": 1797400000}}}).encode()
        r = subprocess.run(
            ["bash", "-c", 'exec "$0" "$@" >&-', sys.executable, USAGE_STATUS,
             "--state", str(self.state), "--vendor", "claude", "--then", "echo hi"],
            input=payload, stderr=subprocess.PIPE,
            env=c_locale_env(CLAUDE_CONFIG_DIR=str(self.claude_a)),
        )
        self.assertEqual((r.returncode, r.stderr), (0, b""))
        doc = json.loads((self.state / "usage.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["accounts"][0]["seven_day"]["used_percentage"], 33.0)

        t0 = time.monotonic()
        r2 = self.run_wrapper(
            payload, "--state", str(self.state), "--vendor", "claude", "--then", "sleep 20 | cat",
            env={"CLAUDE_CONFIG_DIR": str(self.claude_a)},
        )
        self.assertEqual((r2.returncode, r2.stderr), (0, b""))
        self.assertLess(time.monotonic() - t0, 7.0)

    def test_tilde_owner_command_works(self):
        script = self.root / "tilde_status.sh"
        script.write_text("#!/bin/sh\ncat >/dev/null\necho from-tilde\n", encoding="utf-8")
        script.chmod(0o755)
        r = self.run_wrapper(
            {"rate_limits": {"seven_day": {"used_percentage": 10, "resets_at": 1797400000}}},
            "--state", str(self.state), "--vendor", "claude", "--then", "~/tilde_status.sh",
            env={"HOME": str(self.root), "CLAUDE_CONFIG_DIR": str(self.claude_a)},
        )
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"from-tilde\n", b""))

    def test_concurrent_writers_never_corrupt_or_lose_updates(self):
        procs = []
        jobs = [
            (str(self.claude_a), "claude", {"rate_limits": {"seven_day": {"used_percentage": 41, "resets_at": 1797400000}}}),
            (str(self.claude_b), "claude", {"rate_limits": {"five_hour": {"used_percentage": 12, "resets_at": 1797010000},
                                                            "seven_day": {"used_percentage": 35, "resets_at": 1797500000}}}),
            (str(self.agy_dir), "agy", {"quota": {"gemini-5h": {"remaining_fraction": 0.77, "reset_time": "2026-12-11T16:00:00Z"},
                                                  "gemini-weekly": {"remaining_fraction": 0.85, "reset_time": "2026-12-17T00:00:00Z"}}}),
        ]
        for _ in range(3):
            for cfg, vend, payload in jobs:
                argv = [sys.executable, USAGE_STATUS, "--state", str(self.state), "--vendor", vend]
                env = c_locale_env()
                if vend == "claude":
                    env["CLAUDE_CONFIG_DIR"] = cfg
                else:
                    argv += ["--config-dir", cfg]
                p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
                procs.append((p, json.dumps(payload).encode("utf-8")))
        for p, raw in procs:
            _, err = p.communicate(raw, timeout=20)
            self.assertEqual((p.returncode, err), (0, b""))
        doc = json.loads((self.state / "usage.json").read_text(encoding="utf-8"))
        by_name = {a["name"]: a for a in doc["accounts"]}
        self.assertEqual(set(by_name.keys()), {"work-cld", "alt-cld", "agy"})
        self.assertEqual(by_name["work-cld"]["seven_day"]["used_percentage"], 41.0)
        self.assertEqual(by_name["alt-cld"]["five_hour"]["used_percentage"], 12.0)
        self.assertEqual(by_name["agy"]["five_hour"]["used_percentage"], 23.0)
        leftovers = [p.name for p in self.state.iterdir() if p.name.endswith(".tmp")]
        self.assertEqual(leftovers, [])


class TestInstallUndoAndSymlinks(UsageFixture):
    def _init_git_state(self):
        subprocess.run(["git", "init", "-q", str(self.state)], check=True, env=dict(os.environ, **GIT_ID))
        (self.state / "BOARD.md").write_text("# Board\n", encoding="utf-8")
        (self.state / "LOCAL.md").write_text("# Local\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.state), "add", "BOARD.md", "LOCAL.md"], check=True)
        subprocess.run(["git", "-C", str(self.state), "commit", "-q", "-m", "init"], check=True,
                       env=dict(os.environ, **GIT_ID))

    def test_install_idempotent_backup_python3_default_and_exact_undo_plus_git_clean(self):
        self._init_git_state()
        orig_text = '{\n  "z_key": "café",\n  "a_key": 1,\n  "statusLine": {\n    "type": "command",\n    "command": "~/.claude/statusline.sh",\n    "padding": 0\n  }\n}\n'
        sp = self.claude_a / "settings.json"
        sp.write_text(orig_text, encoding="utf-8")
        sp.chmod(0o640)

        # Dry run writes nothing.
        r = self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.claude_a),
                         "--name", "work-cld", "--vendor", "claude", "--no-five-hour", "--dry-run")
        self.assertIn("[dry-run]", r.stdout)
        self.assertEqual(sp.read_text(encoding="utf-8"), orig_text)
        self.assertFalse((self.claude_a / "settings.json.usage-backup").exists())
        self.assertFalse((self.state / "usage-accounts.json").exists())

        # Real install defaults to `python3` (not sys.executable), preserves key order & Unicode & padding.
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.claude_a),
                     "--name", "work-cld", "--vendor", "claude", "--no-five-hour")
        backup = self.claude_a / "settings.json.usage-backup"
        self.assertEqual(backup.read_text(encoding="utf-8"), orig_text)
        self.assertEqual(sp.stat().st_mode & 0o777, 0o640)
        wrapped_text = sp.read_text(encoding="utf-8")
        self.assertIn('"café"', wrapped_text)
        self.assertLess(wrapped_text.index('"z_key"'), wrapped_text.index('"a_key"'))
        wrapped = json.loads(wrapped_text)
        self.assertEqual(wrapped["statusLine"]["padding"], 0)
        parsed = usage.parse_wrapper_command(wrapped["statusLine"]["command"])
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["python"], "python3")
        self.assertEqual(parsed["then"], "~/.claude/statusline.sh")
        self.assertIsNone(parsed["config_dir"])

        # Re-installing preserves custom bucket overrides and never clobbers backup.
        cfg_data = json.loads((self.state / "usage-accounts.json").read_text(encoding="utf-8"))
        cfg_data["accounts"][0]["seven_day_bucket"] = "custom-wk"
        (self.state / "usage-accounts.json").write_text(json.dumps(cfg_data), encoding="utf-8")
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.claude_a),
                     "--name", "work-cld-2", "--vendor", "claude", "--no-five-hour")
        self.assertEqual(usage.load_accounts(str(self.state))[0].get("seven_day_bucket"), "custom-wk")
        self.assertEqual(backup.read_text(encoding="utf-8"), orig_text)

        # Running the wrapper writes usage.json, and git status --porcelain in state stays clean!
        usage.record_usage(
            str(self.state),
            {"rate_limits": {"seven_day": {"used_percentage": 50, "resets_at": 1797400000}}},
            vendor="claude", config_dir=str(self.claude_a), now_epoch=1797000000.0,
        )
        self.assertTrue((self.state / "usage.json").is_file())
        git_st = subprocess.check_output(["git", "-C", str(self.state), "status", "--porcelain"]).decode()
        self.assertEqual(git_st, "")

        # Status CLI prints 'no data', fresh used%, stale age, and stale reset cleanly.
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.claude_b),
                     "--name", "alt-cld", "--vendor", "claude")
        st_out = self.run_cli("status", "--state", str(self.state)).stdout
        self.assertIn("work-cld-2 (claude, wk-only)", st_out)
        self.assertIn("wrapped, backup", st_out)
        self.assertIn("alt-cld (claude, 5h+wk):", st_out)
        self.assertIn("| no data", st_out)
        now_t = time.time()
        old_3h = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_t - 3 * 3600))
        old_2d = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_t - 48 * 3600))
        (self.state / "usage.json").write_text(json.dumps({"accounts": [
            {"name": "work-cld-2", "vendor": "claude", "active": True,
             "seven_day": {"used_percentage": 80.0, "resets_at": 1000000000}},
            {"name": "alt-cld", "vendor": "claude", "active": False,
             "five_hour": {"used_percentage": 90.0, "resets_at": int(now_t - 3600)},
             "seven_day": {"used_percentage": 40.0, "resets_at": int(now_t + 86400)},
             "updated_at": old_3h},
        ]}), encoding="utf-8")
        st_out2 = self.run_cli("status", "--state", str(self.state)).stdout
        self.assertIn("wk 0% used", st_out2)
        self.assertIn("5h reset, wk 40% used (1d) (3h old)", st_out2)
        (self.state / "usage.json").write_text(json.dumps({"accounts": [
            {"name": "work-cld-2", "vendor": "claude", "active": True,
             "seven_day": {"used_percentage": 80.0, "resets_at": int(now_t - 4 * 3600)},
             "updated_at": old_3h},  # resets_at (4h ago) < updated_at (3h ago) < now -> still prints 'reset'
        ]}), encoding="utf-8")
        st_out3 = self.run_cli("status", "--state", str(self.state)).stdout
        self.assertIn("wk reset (3h old)", st_out3)
        self.assertNotIn("wk 0% used", st_out3)
        (self.state / "usage.json").write_text(json.dumps({"accounts": [
            {"name": "work-cld-2", "vendor": "claude", "active": True,
             "seven_day": {"used_percentage": 80.0, "resets_at": int(now_t - 3600)},
             "updated_at": old_2d},
        ]}), encoding="utf-8")
        st_out4 = self.run_cli("status", "--state", str(self.state)).stdout
        self.assertIn("wk reset (2d old)", st_out4)
        self.run_cli("undo", "--config-dir", str(self.claude_b), "--state", str(self.state))

        # Undo restores exact original bytes and removes backup and account entry.
        self.run_cli("undo", "--config-dir", str(self.claude_a))
        self.assertEqual(sp.read_text(encoding="utf-8"), orig_text)
        self.assertFalse(backup.exists())
        self.assertEqual(usage.load_accounts(str(self.state)), [])
        self.assertEqual(json.loads((self.state / "usage.json").read_text(encoding="utf-8"))["accounts"], [])

    def test_shared_symlink_settings_keep_account_guard_and_board_view_footer(self):
        # Two accounts sharing one settings.json via symlink.
        owner_cld = self.root / "my_cld_status.sh"
        owner_cld.write_text("#!/bin/sh\ncat >/dev/null\necho cld-line\n", encoding="utf-8")
        owner_cld.chmod(0o755)
        owner_agy = self.root / "my_agy_status.sh"
        owner_agy.write_text("#!/bin/sh\ncat >/dev/null\necho agy-line\n", encoding="utf-8")
        owner_agy.chmod(0o755)

        a_sp = self.claude_a / "settings.json"
        orig_cld = json.dumps({"statusLine": {"type": "command", "command": str(owner_cld), "padding": 0}}, indent=2) + "\n"
        a_sp.write_text(orig_cld, encoding="utf-8")
        b_sp = self.claude_b / "settings.json"
        os.symlink(str(a_sp), str(b_sp))

        agy_sp = self.agy_dir / "settings.json"
        orig_agy = json.dumps({"statusLine": {"type": "command", "command": str(owner_agy)}}, indent=2) + "\n"
        agy_sp.write_text(orig_agy, encoding="utf-8")

        (self.state / "account.env").write_text("CLAUDE_CONFIG_DIR='%s'\n" % str(self.claude_a), encoding="utf-8")

        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.claude_a),
                     "--name", "work-cld", "--vendor", "claude", "--no-five-hour")
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.claude_b),
                     "--name", "alt-cld", "--vendor", "claude")
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.agy_dir),
                     "--name", "agy", "--vendor", "agy")

        self.assertTrue(os.path.islink(str(b_sp)))
        self.assertEqual(os.readlink(str(b_sp)), str(a_sp))
        self.assertFalse((self.claude_b / "settings.json.usage-backup").exists())
        self.assertTrue((self.claude_a / "settings.json.usage-backup").is_file())

        # Shared Claude statusLine routes each account dynamically via CLAUDE_CONFIG_DIR.
        cld_cmd = json.loads(a_sp.read_text(encoding="utf-8"))["statusLine"]["command"]
        now = datetime.datetime(2026, 12, 11, 11, 45)
        fut_5h = int(time.mktime(datetime.datetime(2026, 12, 11, 14, 20).timetuple()))
        fut_7d = int(time.mktime(datetime.datetime(2026, 12, 15, 0, 0).timetuple()))

        r1 = subprocess.run(
            ["/bin/sh", "-c", cld_cmd],
            input=json.dumps({"rate_limits": {
                "five_hour": {"used_percentage": 50, "resets_at": fut_5h},
                "seven_day": {"used_percentage": 89, "resets_at": fut_7d},
            }}).encode("utf-8"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=c_locale_env(CLAUDE_CONFIG_DIR=str(self.claude_a)),
        )
        self.assertEqual((r1.returncode, r1.stdout, r1.stderr), (0, b"cld-line\n", b""))

        r2 = subprocess.run(
            ["/bin/sh", "-c", cld_cmd],
            input=json.dumps({"rate_limits": {
                "five_hour": {"used_percentage": 20, "resets_at": fut_5h},
                "seven_day": {"used_percentage": 64, "resets_at": fut_7d},
            }}).encode("utf-8"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=c_locale_env(CLAUDE_CONFIG_DIR=str(self.claude_b)),
        )
        self.assertEqual((r2.returncode, r2.stdout, r2.stderr), (0, b"cld-line\n", b""))

        # agy via bin/agy-status unwraps in-process.
        agy_cmd = json.loads(agy_sp.read_text(encoding="utf-8"))["statusLine"]["command"]
        worker_status = self.root / "worker.status.json"
        r3 = subprocess.run(
            [sys.executable, AGY_STATUS, str(worker_status), "--then", agy_cmd],
            input=json.dumps({
                "agent_state": "idle",
                "context_window": {"used_percentage": 14.0},
                "quota": {
                    "gemini-5h": {"remaining_fraction": 0.82, "reset_time": "2026-12-11T19:00:00Z", "reset_in_seconds": 7200},
                    "gemini-weekly": {"remaining_fraction": 0.88, "reset_time": "2026-12-17T00:00:00Z", "reset_in_seconds": 400000},
                },
            }).encode("utf-8"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=c_locale_env(),
        )
        self.assertEqual((r3.returncode, r3.stdout, r3.stderr), (0, b"agy-line\n", b""))

        loaded = board_view.read_usage(str(self.state / "usage.json"))
        lines = board_view.build_usage_footer(loaded, 160, now=now)
        self.assertEqual(len(lines), 4)
        plain_lines = [board_view.spans_plain(l) for l in lines]
        self.assertTrue(plain_lines[0].startswith("LOW"))
        self.assertIn("5h", plain_lines[0])
        self.assertIn("wk", plain_lines[0])
        self.assertIn("*work-cld", plain_lines[1])
        self.assertIn("—", plain_lines[1])
        self.assertIn("89% (3d12h)", plain_lines[1])
        self.assertIn("alt-cld", plain_lines[2])
        self.assertIn("20% (2h35m)", plain_lines[2])
        self.assertIn("64% (3d12h)", plain_lines[2])
        self.assertIn("agy", plain_lines[3])
        self.assertIn("18% (", plain_lines[3])
        self.assertIn("12% (", plain_lines[3])

        # undo --keep-account STILL protects the shared file while the other account uses it.
        r_keep = self.run_cli("undo", "--config-dir", str(self.claude_b), "--state", str(self.state), "--keep-account")
        self.assertIn("kept shared", r_keep.stdout)
        self.assertIsNotNone(usage.parse_wrapper_command(
            json.loads(a_sp.read_text(encoding="utf-8"))["statusLine"]["command"]
        ))
        self.assertEqual(len(usage.load_accounts(str(self.state))), 3)

        # undo --all --dry-run while BOTH shared accounts are registered previews keep-shared then restore.
        r_dry_both = self.run_cli("undo", "--all", "--state", str(self.state), "--dry-run")
        self.assertIn("kept shared", r_dry_both.stdout)
        self.assertIn("restored %s" % str(a_sp), r_dry_both.stdout)
        self.assertIn("restored %s" % str(agy_sp), r_dry_both.stdout)
        self.assertTrue((self.claude_a / "settings.json.usage-backup").is_file())

        # undo --all --keep-account unwraps shared settings on the final sharing account while keeping registrations.
        r_all_keep = self.run_cli("undo", "--all", "--state", str(self.state), "--keep-account")
        self.assertIn("kept shared", r_all_keep.stdout)
        self.assertIn("restored %s" % str(a_sp), r_all_keep.stdout)
        self.assertEqual(a_sp.read_text(encoding="utf-8"), orig_cld)
        self.assertEqual(agy_sp.read_text(encoding="utf-8"), orig_agy)
        self.assertTrue(os.path.islink(str(b_sp)))
        self.assertEqual(len(usage.load_accounts(str(self.state))), 3)

        # Re-install all three, then real undo --all restores files and clears registrations.
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.claude_a),
                     "--name", "work-cld", "--vendor", "claude", "--no-five-hour")
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.claude_b),
                     "--name", "alt-cld", "--vendor", "claude")
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.agy_dir),
                     "--name", "agy", "--vendor", "agy")
        self.run_cli("undo", "--all", "--state", str(self.state))
        self.assertEqual(a_sp.read_text(encoding="utf-8"), orig_cld)
        self.assertEqual(agy_sp.read_text(encoding="utf-8"), orig_agy)
        self.assertTrue(os.path.islink(str(b_sp)))
        self.assertEqual(usage.load_accounts(str(self.state)), [])
        self.assertFalse((self.claude_a / "settings.json.usage-backup").exists())
        self.assertFalse((self.agy_dir / "settings.json.usage-backup").exists())

    def test_reinstall_without_backup_never_backs_up_wrapped_settings(self):
        # Brand-new config dir with no settings.json -> no backup created on install #1 or #2.
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.agy_dir),
                     "--name", "agy", "--vendor", "agy")
        sp = self.agy_dir / "settings.json"
        bkp = self.agy_dir / "settings.json.usage-backup"
        self.assertFalse(bkp.exists())
        self.assertTrue(json.loads(sp.read_text(encoding="utf-8"))["statusLine"]["stack_with_default"])

        # Second install must NOT write wrapped settings.json into .usage-backup.
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.agy_dir),
                     "--name", "agy-renamed", "--vendor", "agy")
        self.assertFalse(bkp.exists())

        # Undo cleanly removes statusLine instead of restoring a wrapped backup.
        self.run_cli("undo", "--config-dir", str(self.agy_dir))
        self.assertEqual(json.loads(sp.read_text(encoding="utf-8")), {})

    def test_undo_validates_backup_before_unregistering_and_preserves_later_edits(self):
        sp = self.claude_a / "settings.json"
        sp.write_text(json.dumps({
            "z_theme": "dark",
            "statusLine": {"type": "command", "command": "old-line", "padding": 0},
        }, indent=2) + "\n", encoding="utf-8")
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.claude_a),
                     "--name", "work-cld", "--vendor", "claude")

        # Corrupt backup -> undo fails BEFORE removing account from usage-accounts.json.
        bkp = self.claude_a / "settings.json.usage-backup"
        saved_bkp = bkp.read_bytes()
        bkp.write_text("{corrupt", encoding="utf-8")
        r_fail = self.run_cli("undo", "--config-dir", str(self.claude_a), ok=False)
        self.assertEqual(r_fail.returncode, 1)
        self.assertEqual([a["name"] for a in usage.load_accounts(str(self.state))], ["work-cld"])
        bkp.write_bytes(saved_bkp)

        # User edits an unrelated key after install -> undo keeps later edits and key order.
        cur = json.loads(sp.read_text(encoding="utf-8"))
        cur["a_model"] = "sonnet"
        sp.write_text(json.dumps(cur, indent=2, sort_keys=False) + "\n", encoding="utf-8")
        r = self.run_cli("undo", "--config-dir", str(self.claude_a))
        self.assertIn("kept later edits", r.stdout)
        restored_text = sp.read_text(encoding="utf-8")
        self.assertLess(restored_text.index('"z_theme"'), restored_text.index('"a_model"'))
        restored = json.loads(restored_text)
        self.assertEqual(restored["a_model"], "sonnet")
        self.assertEqual(restored["statusLine"], {"type": "command", "command": "old-line", "padding": 0})
        self.assertFalse(bkp.exists())

        # Re-install, then manually overwrite statusLine without undo -> undo refuses to clobber.
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.claude_a),
                     "--name", "work-cld", "--vendor", "claude")
        cur2 = json.loads(sp.read_text(encoding="utf-8"))
        cur2["statusLine"] = {"type": "command", "command": "brand-new-line"}
        sp.write_text(json.dumps(cur2, indent=2) + "\n", encoding="utf-8")
        r2 = self.run_cli("undo", "--config-dir", str(self.claude_a))
        self.assertIn("no longer wrapped", r2.stdout)
        self.assertIn("pass --state DIR", r2.stdout)
        self.assertEqual(json.loads(sp.read_text(encoding="utf-8"))["statusLine"]["command"], "brand-new-line")

        # Re-installing over the unwrapped settings refreshes backup to brand-new-line.
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.claude_a),
                     "--name", "work-cld", "--vendor", "claude")
        bkp_now = json.loads(bkp.read_text(encoding="utf-8"))
        self.assertEqual(bkp_now["statusLine"]["command"], "brand-new-line")

    def test_undo_all_continues_past_deleted_config_dir(self):
        gone = self.root / "gone-claude"
        gone.mkdir()
        (gone / "settings.json").write_text('{"statusLine":{"type":"command","command":"x"}}\n', encoding="utf-8")
        (self.agy_dir / "settings.json").write_text('{"statusLine":{"type":"command","command":"y"}}\n', encoding="utf-8")
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(gone),
                     "--name", "gone-cld", "--vendor", "claude")
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.agy_dir),
                     "--name", "agy", "--vendor", "agy")
        for f in list(gone.iterdir()):
            f.unlink()
        gone.rmdir()

        r = self.run_cli("undo", "--all", "--state", str(self.state))
        self.assertIn("no longer exists", r.stdout)
        self.assertEqual(json.loads((self.agy_dir / "settings.json").read_text(encoding="utf-8"))["statusLine"]["command"], "y")
        self.assertEqual(usage.load_accounts(str(self.state)), [])

    def test_paths_with_spaces_quotes_and_complex_owner_command(self):
        spaced_state = self.root / "state dir (1)"
        spaced_state.mkdir()
        spaced_cfg = self.root / "cfg's dir"
        spaced_cfg.mkdir()
        orig_cmd = 'cat >/dev/null; printf "%s\\n" "owner\'s $HOME ok"'
        sp = spaced_cfg / "settings.json"
        sp.write_text(json.dumps({"statusLine": {"type": "command", "command": orig_cmd}}), encoding="utf-8")
        self.run_cli("install", "--state", str(spaced_state), "--config-dir", str(spaced_cfg),
                     "--name", "agy", "--vendor", "agy")
        wrapped_cmd = json.loads(sp.read_text(encoding="utf-8"))["statusLine"]["command"]
        parsed = usage.parse_wrapper_command(wrapped_cmd)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["then"], orig_cmd)
        r = subprocess.run(
            ["/bin/sh", "-c", wrapped_cmd],
            input=json.dumps({"quota": {"gemini-5h": {"remaining_fraction": 0.7, "reset_time": "2026-12-11T16:00:00Z"}}}).encode(),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=c_locale_env(HOME="/example/home"),
        )
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"owner's /example/home ok\n", b""))
        doc = json.loads((spaced_state / "usage.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["accounts"][0]["five_hour"]["used_percentage"], 30.0)
        self.run_cli("undo", "--config-dir", str(spaced_cfg))
        self.assertEqual(json.loads(sp.read_text(encoding="utf-8"))["statusLine"]["command"], orig_cmd)

    def test_non_ascii_path_refused_under_c_locale_and_cli_validation(self):
        # Direct lone-surrogate check works on every Python version (3.6+).
        self.assertIsNotNone(usage.locale_refusal("/tmp/caf\udcc3\udca9"))
        # Non-ASCII folder refused under LC_ALL=C (with PEP 538 + PEP 540 disabled on 3.7+ Linux).
        if sys.platform != "darwin":
            non_ascii_bytes = os.fsencode(str(self.root)) + b"/caf\xc3\xa9"
            os.mkdir(non_ascii_bytes)
            r_loc = subprocess.run(
                [sys.executable, USAGE_CLI, "install", "--state", str(self.state),
                 "--config-dir", non_ascii_bytes, "--name", "alt-cld", "--vendor", "claude"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                env=c_locale_env(PYTHONCOERCECLOCALE="0", PYTHONUTF8="0"),
            )
            self.assertEqual(r_loc.returncode, 1)
            self.assertIn(b"UTF-8 locale", r_loc.stderr)
            self.assertFalse(os.path.exists(os.path.join(non_ascii_bytes, b"settings.json")))

        # Reject invalid subcommand flags and --all combined with --config-dir (even empty).
        for extra in (str(self.claude_a), ""):
            r_both = self.run_cli("undo", "--all", "--state", str(self.state), "--config-dir", extra, ok=False)
            self.assertEqual(r_both.returncode, 1)
            self.assertIn("not both", r_both.stderr)
        r_bad_flag = self.run_cli("status", "--state", str(self.state), "--no-five-hour", ok=False)
        self.assertEqual(r_bad_flag.returncode, 1)
        self.assertIn("unknown argument", r_bad_flag.stderr)

    def test_install_refuses_bad_inputs_and_duplicate_labels(self):
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.claude_a),
                     "--name", "work-cld", "--vendor", "claude")
        r = self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.claude_b),
                         "--name", "work-cld", "--vendor", "claude", ok=False)
        self.assertEqual(r.returncode, 1)
        self.assertIn("already registered", r.stderr)

        bad_dir = self.root / "bad-link"
        bad_dir.mkdir()
        os.symlink(str(self.root / "does-not-exist.json"), str(bad_dir / "settings.json"))
        r2 = self.run_cli("install", "--state", str(self.state), "--config-dir", str(bad_dir),
                          "--name", "bad", "--vendor", "claude", ok=False)
        self.assertEqual(r2.returncode, 1)
        self.assertIn("dangling symlink", r2.stderr)

        bad_json = self.root / "bad-json"
        bad_json.mkdir()
        (bad_json / "settings.json").write_text("{broken", encoding="utf-8")
        r3 = self.run_cli("install", "--state", str(self.state), "--config-dir", str(bad_json),
                          "--name", "bad2", "--vendor", "claude", ok=False)
        self.assertEqual(r3.returncode, 1)
        self.assertIn("invalid JSON", r3.stderr)


class TestAgyStatusIntegration(UsageFixture):
    def test_agy_status_unwraps_in_process_without_spawning_usage_status(self):
        usage.save_accounts(str(self.state), [
            {"name": "agy", "vendor": "agy", "config_dir": str(self.agy_dir), "five_hour": True},
        ])
        # Valid python3 basename under a nonexistent path: if bin/agy-status spawned the wrapper
        # instead of unwrapping in-process, it would fail!
        wrapped = usage.format_wrapper_command(
            str(self.state), "agy", config_dir=str(self.agy_dir),
            then="cat >/dev/null; echo direct-owner", kit_dir=str(KIT),
            python_exe="/nonexistent/python3",
        )
        worker_status = self.root / "w.status.json"
        payload = json.dumps({
            "agent_state": "idle",
            "context_window": {"used_percentage": 20},
            "quota": {"gemini-5h": {"remaining_fraction": 0.65, "reset_time": "2026-12-11T18:00:00Z"}},
        }).encode("utf-8")
        r = subprocess.run(
            [sys.executable, AGY_STATUS, str(worker_status), "--then", wrapped],
            input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=c_locale_env(),
        )
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"direct-owner\n", b""))
        doc = json.loads((self.state / "usage.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["accounts"][0]["five_hour"]["used_percentage"], 35.0)
        # Passing matching --usage-state alongside --then <wrapper> deduplicates without rewriting.
        st_before = (self.state / "usage.json").stat()
        r_dup = subprocess.run(
            [sys.executable, AGY_STATUS, str(worker_status),
             "--usage-state", str(self.state), "--usage-config-dir", str(self.agy_dir),
             "--then", wrapped],
            input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=c_locale_env(),
        )
        self.assertEqual((r_dup.returncode, r_dup.stdout, r_dup.stderr), (0, b"direct-owner\n", b""))
        st_after = (self.state / "usage.json").stat()
        self.assertEqual((st_before.st_ino, st_before.st_mtime_ns), (st_after.st_ino, st_after.st_mtime_ns))

    def test_agy_settings_command_records_usage_for_non_default_config_dir(self):
        usage.save_accounts(str(self.state), [
            {"name": "agy", "vendor": "agy", "config_dir": str(self.agy_dir), "five_hour": True},
        ])
        agy_settings = self.agy_dir / "settings.json"
        agy_settings.write_text(
            json.dumps({"statusLine": {"type": "command", "command": "cat >/dev/null; echo plain-owner"}}),
            encoding="utf-8",
        )
        old_env = {k: os.environ.get(k) for k in ("BOARD_AGY_SETTINGS", "BOARD_AGY_STATE")}
        os.environ["BOARD_AGY_SETTINGS"] = str(agy_settings)
        os.environ["BOARD_AGY_STATE"] = str(self.root / "agy-state")
        try:
            s_with = agy.settings("/w", "n", str(KIT), usage_state=str(self.state))
            s_without = agy.settings("/w", "n", str(KIT))
        finally:
            for k, v in old_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        toks_with = shlex.split(s_with["statusLine"]["command"])
        toks_without = shlex.split(s_without["statusLine"]["command"])
        self.assertIn("--usage-state", toks_with)
        self.assertIn("--usage-config-dir", toks_with)
        self.assertNotIn("--usage-state", toks_without)

        # Execute the ACTUAL command agy.settings() generated (with BOARD_AGY_SETTINGS unset in worker env).
        r = subprocess.run(
            ["/bin/sh", "-c", s_with["statusLine"]["command"]],
            input=json.dumps({
                "agent_state": "idle",
                "quota": {"gemini-weekly": {"remaining_fraction": 0.9, "reset_time": "2026-12-17T00:00:00Z"}},
            }).encode("utf-8"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=c_locale_env(),
        )
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"plain-owner\n", b""))
        doc = json.loads((self.state / "usage.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["accounts"][0]["seven_day"]["used_percentage"], 10.0)

    def test_parse_wrapper_command_validates_executable_and_rejects_shell_meta(self):
        base = usage.format_wrapper_command(str(self.state), "agy", config_dir=str(self.agy_dir), then="echo ok")
        self.assertIsNotNone(usage.parse_wrapper_command(base))
        # Direct shebang execution is also accepted.
        shebang = "%s --state %s --vendor agy --then 'echo ok'" % (shlex.quote(USAGE_STATUS), shlex.quote(str(self.state)))
        self.assertEqual(usage.parse_wrapper_command(shebang)["then"], "echo ok")
        for bad in (
            "echo %s --state %s --vendor agy --then 'echo bad'" % (shlex.quote(USAGE_STATUS), shlex.quote(str(self.state))),
            "env %s --state %s --vendor agy" % (shlex.quote(USAGE_STATUS), shlex.quote(str(self.state))),
            "PYTHON=/usr/bin/python3 %s --state %s --vendor agy" % (shlex.quote(USAGE_STATUS), shlex.quote(str(self.state))),
            "python3 %s --state /tmp/a\\\nb --vendor agy" % shlex.quote(USAGE_STATUS),
            base + " | tr a-z A-Z",
            base + " && echo extra",
            base + "; rm -rf /",
            "python3 %s --state /tmp/a#b --vendor agy" % shlex.quote(USAGE_STATUS),
            "python3 %s --state /tmp/* --vendor agy" % shlex.quote(USAGE_STATUS),
            "python3 %s --state ~/state --vendor agy" % shlex.quote(USAGE_STATUS),
            'python3 %s --state "$HOME" --vendor agy' % shlex.quote(USAGE_STATUS),
            'python3 %s --state `pwd` --vendor agy' % shlex.quote(USAGE_STATUS),
            'python3 %s --state "/tmp/a\\nb" --vendor agy' % shlex.quote(USAGE_STATUS),
        ):
            self.assertIsNone(usage.parse_wrapper_command(bad), bad)


def _usage_jsonl(limits, result_extra=None, assistant_extra=None, session_extra=None):
    """Build realistic `claude -p "/usage" --output-format stream-json --verbose` output."""
    rows = []
    for row in limits:
        item = {"scope": None, "severity": "normal", "is_active": False}
        item.update(row)
        rows.append(item)
    sess = {"total_cost_usd": 0, "model_usage": {}}
    if session_extra:
        sess.update(session_extra)
    assistant_msg = {
        "type": "assistant",
        "message": {"role": "assistant", "content": [{"type": "text"}]},
        "local_command_run": {"command": "usage", "args": ""},
        "usage_report": {
            "session": sess,
            "rate_limits": {"limits": rows, "extra_usage": None},
        },
    }
    if assistant_extra:
        assistant_msg.update(assistant_extra)
    res_msg = {"type": "result", "subtype": "success", "num_turns": 0, "is_error": False}
    if result_extra:
        res_msg.update(result_extra)
    lines = [{"type": "system", "subtype": "init"}, assistant_msg, res_msg]
    return "".join(json.dumps(line) + "\n" for line in lines)


class TestUsagePolling(UsageFixture):
    def setUp(self):
        super().setUp()
        self.stub_bin = self.root / "stub-bin"
        self.stub_bin.mkdir()
        self.calls_log = self.root / "stub_calls.jsonl"

    def _write_claude_stub(self, body):
        stub = self.stub_bin / "claude"
        stub.write_text("#!%s\n%s\n" % (sys.executable, body), encoding="utf-8")
        stub.chmod(0o755)
        return stub

    def _stub_path_env(self, **extra):
        path = str(self.stub_bin) + os.pathsep + os.environ.get("PATH", "/usr/bin:/bin")
        env = {"PATH": path, "BOARD_CLAUDE": ""}
        env.update(extra)
        return env

    def _init_git_state(self):
        subprocess.run(["git", "init", "-q", str(self.state)], check=True, env=dict(os.environ, **GIT_ID))
        (self.state / "BOARD.md").write_text("# Board\n", encoding="utf-8")
        (self.state / "LOCAL.md").write_text("# Local\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.state), "add", "BOARD.md", "LOCAL.md"], check=True)
        subprocess.run(["git", "-C", str(self.state), "commit", "-q", "-m", "init"], check=True,
                       env=dict(os.environ, **GIT_ID))

    def test_poll_runs_exact_flags_strips_env_marks_polled_skips_agy_and_keeps_git_clean(self):
        self._init_git_state()
        usage.ensure_state_git_exclude(str(self.state))
        usage.save_accounts(str(self.state), [
            {"name": "work-cld", "vendor": "claude", "config_dir": str(self.claude_a), "five_hour": False},
            {"name": "alt-cld", "vendor": "claude", "config_dir": str(self.claude_b), "five_hour": True},
            {"name": "agy", "vendor": "agy", "config_dir": str(self.agy_dir), "five_hour": True},
        ])
        now_t = time.time()
        old_2h = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_t - 7200))
        fresh_5m = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_t - 300))
        fut_5h = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_t + 4 * 3600))
        fut_7d = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_t + 4 * 86400))
        # work-cld is stale (2h old, inactive); alt-cld is fresh (5m old, active); no account.env.
        (self.state / "usage.json").write_text(json.dumps({"accounts": [
            {"name": "work-cld", "vendor": "claude", "active": False,
             "seven_day": {"used_percentage": 6.0, "resets_at": int(now_t + 86400)},
             "updated_at": old_2h},
            {"name": "alt-cld", "vendor": "claude", "active": True,
             "five_hour": {"used_percentage": 10.0, "resets_at": int(now_t + 7200)},
             "seven_day": {"used_percentage": 40.0, "resets_at": int(now_t + 86400)},
             "updated_at": fresh_5m},
        ]}), encoding="utf-8")

        self._write_claude_stub("""
import json, os, sys
rec = {
    "argv": sys.argv[1:],
    "cfg": os.environ.get("CLAUDE_CONFIG_DIR"),
    "disable_upd": os.environ.get("DISABLE_AUTOUPDATER"),
    "has_claudecode": "CLAUDECODE" in os.environ,
    "has_claude_code_var": any(k.startswith("CLAUDE_CODE_") for k in os.environ),
    "has_git_var": any(k.startswith("GIT_") for k in os.environ),
    "cwd_entries": os.listdir(os.getcwd()),
}
with open(%r, "a", encoding="utf-8") as fh:
    fh.write(json.dumps(rec) + "\\n")
limits = [
    {"kind": "session", "group": "session", "percent": 12.5, "resets_at": %r},
    {"kind": "weekly_all", "group": "weekly", "percent": 23.0, "resets_at": %r},
    {"kind": "weekly_scoped", "group": "weekly", "percent": 99.0, "resets_at": %r,
     "scope": {"model": {"display_name": "Special"}}},
]
sys.stdout.write(json.dumps({"type": "system", "subtype": "init"}) + "\\n")
sys.stdout.write(json.dumps({
    "type": "assistant",
    "message": {"role": "assistant", "content": [{"type": "text"}]},
    "local_command_run": {"command": "usage", "args": ""},
    "usage_report": {"session": {"total_cost_usd": 0, "model_usage": {}},
                     "rate_limits": {"limits": limits, "extra_usage": None}},
}) + "\\n")
sys.stdout.write(json.dumps({"type": "result", "subtype": "success", "num_turns": 0, "is_error": False}) + "\\n")
""" % (str(self.calls_log), fut_5h, fut_7d, fut_7d))

        # Dry run previews without spawning stub or creating poll files.
        r_dry = self.run_cli(
            "poll", "--state", str(self.state), "--dry-run",
            env=self._stub_path_env(),
        )
        self.assertIn("work-cld: would poll", r_dry.stdout)
        self.assertIn("alt-cld: skipped: fresh", r_dry.stdout)
        self.assertIn("agy: skipped: agy updates passively", r_dry.stdout)
        self.assertFalse(self.calls_log.exists())

        # Real poll with ambient CLAUDECODE / CLAUDE_CODE_* / GIT_* env vars set: all stripped.
        r = self.run_cli(
            "poll", "--state", str(self.state),
            env=self._stub_path_env(
                CLAUDECODE="1",
                CLAUDE_CODE_MESSAGING_SOCKET="/tmp/fake.sock",
                GIT_DIR="/tmp/fake.git",
            ),
        )
        self.assertIn("work-cld: polled (wk=23%)", r.stdout)
        self.assertIn("alt-cld: skipped: fresh", r.stdout)
        self.assertIn("agy: skipped: agy updates passively", r.stdout)

        calls = [json.loads(line) for line in self.calls_log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(calls), 1)
        c = calls[0]
        self.assertEqual(c["argv"], list(usage.CLAUDE_POLL_ARGS))
        self.assertEqual(c["cfg"], str(self.claude_a))
        self.assertEqual(c["disable_upd"], "1")
        self.assertFalse(c["has_claudecode"])
        self.assertFalse(c["has_claude_code_var"])
        self.assertFalse(c["has_git_var"])
        self.assertEqual(c["cwd_entries"], [])

        # usage.json updated work-cld (marked source="poll", five_hour dropped, active preserved on alt-cld).
        doc = json.loads((self.state / "usage.json").read_text(encoding="utf-8"))
        by_name = {a["name"]: a for a in doc["accounts"]}
        self.assertEqual(by_name["work-cld"]["source"], "poll")
        self.assertFalse(by_name["work-cld"]["active"])
        self.assertNotIn("five_hour", by_name["work-cld"])
        self.assertEqual(by_name["work-cld"]["seven_day"]["used_percentage"], 23.0)
        self.assertTrue(by_name["alt-cld"]["active"])
        self.assertNotIn("source", by_name["alt-cld"])

        # Status CLI shows (polled), countdown, and poll log; state git repo remains completely clean.
        st_out = self.run_cli("status", "--state", str(self.state)).stdout
        self.assertIn("wk 23% used (", st_out)
        self.assertIn("(polled)", st_out)
        self.assertIn("poll log:", st_out)
        git_st = subprocess.check_output(["git", "-C", str(self.state), "status", "--porcelain"]).decode()
        self.assertEqual(git_st, "")

        # Immediate second poll skips work-cld as fresh (zero extra calls).
        r2 = self.run_cli("poll", "--state", str(self.state), env=self._stub_path_env())
        self.assertIn("work-cld: skipped: fresh", r2.stdout)
        self.assertEqual(len(self.calls_log.read_text(encoding="utf-8").splitlines()), 1)

        # Live statusLine reading with identical percentage supersedes source="poll".
        live_ok = usage.record_usage(
            str(self.state),
            {"rate_limits": {"seven_day": {"used_percentage": 23.0, "resets_at": by_name["work-cld"]["seven_day"]["resets_at"]}}},
            vendor="claude", config_dir=str(self.claude_a), now_epoch=now_t + 60,
        )
        self.assertTrue(live_ok)
        doc2 = json.loads((self.state / "usage.json").read_text(encoding="utf-8"))
        by_name2 = {a["name"]: a for a in doc2["accounts"]}
        self.assertNotIn("source", by_name2["work-cld"])

    def test_poll_config_options_install_flags_and_live_race_guard(self):
        # Default for Claude accounts is poll=True; agy is poll=False.
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.claude_a),
                     "--name", "work-cld", "--vendor", "claude", "--no-poll")
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.claude_b),
                     "--name", "alt-cld", "--vendor", "claude")
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.agy_dir),
                     "--name", "agy", "--vendor", "agy")

        accs = {a["name"]: a for a in usage.load_accounts(str(self.state))}
        self.assertFalse(accs["work-cld"]["poll"])
        self.assertTrue(accs["alt-cld"]["poll"])
        self.assertFalse(accs["agy"]["poll"])

        # Re-installing without --poll preserves poll=False; --poll flips it back on.
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.claude_a),
                     "--name", "work-cld", "--vendor", "claude")
        self.assertFalse({a["name"]: a for a in usage.load_accounts(str(self.state))}["work-cld"]["poll"])
        st_off = self.run_cli("status", "--state", str(self.state)).stdout
        self.assertIn("work-cld (claude, 5h+wk, poll off)", st_off)

        # Invalid install flag combinations refused.
        r_both = self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.claude_a),
                              "--name", "work-cld", "--vendor", "claude", "--poll", "--no-poll", ok=False)
        self.assertEqual(r_both.returncode, 1)
        r_agy = self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.agy_dir),
                             "--name", "agy", "--vendor", "agy", "--poll", ok=False)
        self.assertEqual(r_agy.returncode, 1)

        # Poll skips work-cld (poll=False) and polls alt-cld (no data -> polled!).
        fut_5h = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 3600))
        fut_7d = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 86400))
        self._write_claude_stub("""
import json, os, sys
with open(%r, "a", encoding="utf-8") as fh:
    fh.write(os.environ.get("CLAUDE_CONFIG_DIR", "") + "\\n")
sys.stdout.write(%r)
""" % (str(self.calls_log), _usage_jsonl([
            {"kind": "session", "percent": 5.0, "resets_at": fut_5h},
            {"kind": "weekly_all", "percent": 15.0, "resets_at": fut_7d},
        ])))
        r = self.run_cli("poll", "--state", str(self.state), env=self._stub_path_env())
        self.assertIn("work-cld: skipped: polling disabled", r.stdout)
        self.assertIn("alt-cld: polled (5h=5% wk=15%)", r.stdout)
        self.assertEqual(self.calls_log.read_text(encoding="utf-8").splitlines(), [str(self.claude_b)])

        # Top-level "poll": false disables all accounts and is preserved across save_accounts.
        cfg_p = self.state / "usage-accounts.json"
        cfg_doc = json.loads(cfg_p.read_text(encoding="utf-8"))
        cfg_doc["poll"] = False
        cfg_p.write_text(json.dumps(cfg_doc, indent=2) + "\n", encoding="utf-8")
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.claude_a),
                     "--name", "work-cld", "--vendor", "claude", "--poll")
        self.assertFalse(usage.load_poll_enabled(str(self.state)))
        r_glob = self.run_cli("poll", "--state", str(self.state), "--dry-run", env=self._stub_path_env())
        self.assertIn("work-cld: skipped: polling disabled", r_glob.stdout)
        self.assertIn("alt-cld: skipped: polling disabled", r_glob.stdout)

        # --account agy refused.
        r_acc_agy = self.run_cli("poll", "--state", str(self.state), "--account", "agy", ok=False)
        self.assertEqual(r_acc_agy.returncode, 1)

        # Race guard: a fresher live statusLine write after poll_started_epoch — including within
        # the SAME integer second as fractional poll_started_epoch — is never clobbered.
        now = 1797000000.8
        usage.record_usage(
            str(self.state),
            {"rate_limits": {"seven_day": {"used_percentage": 55.0, "resets_at": 1797400000}}},
            vendor="claude", config_dir=str(self.claude_a), now_epoch=1797000000.9,
        )
        res = usage.record_polled_usage(
            str(self.state), "work-cld", None, {"used_percentage": 50.0, "resets_at": 1797400000},
            now_epoch=1797000004.0, poll_started_epoch=now,
        )
        self.assertEqual(res, "superseded")
        doc = json.loads((self.state / "usage.json").read_text(encoding="utf-8"))
        work_e = next(a for a in doc["accounts"] if a["name"] == "work-cld")
        self.assertEqual(work_e["seven_day"]["used_percentage"], 55.0)
        self.assertNotIn("source", work_e)

    def test_zero_model_tokens_guard_aborts_immediately_and_preserves_usage(self):
        # Unit-level checks for every model-turn signal.
        for label, payload in (
            ("plain assistant turn", json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "hi"}]}})),
            ("num_turns > 0", _usage_jsonl([{"kind": "weekly_all", "percent": 5}], result_extra={"num_turns": 1})),
            ("result tokens > 0", _usage_jsonl([{"kind": "weekly_all", "percent": 5}], result_extra={"usage": {"input_tokens": 10}})),
            ("result cost > 0", _usage_jsonl([{"kind": "weekly_all", "percent": 5}], result_extra={"total_cost_usd": 0.002})),
            ("session cost > 0", _usage_jsonl([{"kind": "weekly_all", "percent": 5}], session_extra={"total_cost_usd": 0.01})),
            ("session model_usage", _usage_jsonl([{"kind": "weekly_all", "percent": 5}], session_extra={"model_usage": {"m": {"output_tokens": 3}}})),
            ("assistant message usage", _usage_jsonl([{"kind": "weekly_all", "percent": 5}], assistant_extra={"message": {"role": "assistant", "usage": {"output_tokens": 1}}})),
        ):
            parsed = usage.parse_claude_poll_output(payload)
            self.assertTrue(parsed["model_turn"], label)
            self.assertIsNone(parsed["five_hour"], label)
            self.assertIsNone(parsed["seven_day"], label)

        # End-to-end streaming kill: stub emits an assistant turn then sleeps 30s -> killed immediately (< 3s),
        # exits 2, leaves usage.json untouched, does NOT poll account 2, and persists a lasting halt flag.
        usage.save_accounts(str(self.state), [
            {"name": "work-cld", "vendor": "claude", "config_dir": str(self.claude_a), "five_hour": False},
            {"name": "alt-cld", "vendor": "claude", "config_dir": str(self.claude_b), "five_hour": True},
        ])
        orig_usage = json.dumps({"accounts": [
            {"name": "work-cld", "vendor": "claude", "active": False,
             "seven_day": {"used_percentage": 6.0, "resets_at": 1797796800},
             "updated_at": "2026-12-10T00:00:00Z"},
        ]}, indent=2) + "\n"
        (self.state / "usage.json").write_text(orig_usage, encoding="utf-8")
        self._write_claude_stub("""
import json, os, sys, time
with open(%r, "a", encoding="utf-8") as fh:
    fh.write(os.environ.get("CLAUDE_CONFIG_DIR", "") + "\\n")
sys.stdout.write(json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "hello"}]}}) + "\\n")
sys.stdout.flush()
time.sleep(30)
""" % str(self.calls_log))
        t0 = time.monotonic()
        r = self.run_cli("poll", "--state", str(self.state), ok=False, env=self._stub_path_env())
        self.assertLess(time.monotonic() - t0, 3.0)
        self.assertEqual(r.returncode, usage.POLL_EXIT_MODEL_TURN)
        self.assertIn("model turn", r.stderr.lower())
        self.assertEqual((self.state / "usage.json").read_text(encoding="utf-8"), orig_usage)
        # Only account 1 ran; account 2 was aborted before running.
        self.assertEqual(self.calls_log.read_text(encoding="utf-8").splitlines(), [str(self.claude_a)])
        self.assertIn("MODEL_TURN", (self.state / usage.POLL_LOG_FILE).read_text(encoding="utf-8"))
        # Persistent halt flag blocks automatic polls even after >30m and surfaces in `usage.py status`.
        st_halted = self.run_cli("status", "--state", str(self.state)).stdout
        self.assertIn("Polling halted:", st_halted)
        res_later = usage.poll_accounts(
            str(self.state), now_epoch=time.time() + 7200, claude_cmd=[str(self.stub_bin / "claude")],
        )
        self.assertTrue(res_later["halted"])
        self.assertTrue(res_later["model_turn"])
        self.assertEqual(len(self.calls_log.read_text(encoding="utf-8").splitlines()), 1)
        r2 = self.run_cli("poll", "--state", str(self.state), ok=False, env=self._stub_path_env())
        self.assertEqual(r2.returncode, usage.POLL_EXIT_MODEL_TURN)
        self.assertIn("halted", r2.stderr.lower())
        self.assertEqual(len(self.calls_log.read_text(encoding="utf-8").splitlines()), 1)
        # Explicit --force with a clean zero-token stub clears the persisted halt flag.
        fut_7d = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + 86400))
        self._write_claude_stub("import sys\nsys.stdout.write(%r)\n" % _usage_jsonl([
            {"kind": "weekly_all", "percent": 12.0, "resets_at": fut_7d},
        ]))
        r_clear = self.run_cli("poll", "--state", str(self.state), "--account", "work-cld", "--force",
                               env=self._stub_path_env())
        self.assertIn("work-cld: polled (wk=12%)", r_clear.stdout)
        self.assertNotIn("Polling halted:", self.run_cli("status", "--state", str(self.state)).stdout)

    def test_failed_poll_timeout_cooldown_lock_and_sigterm_cleanup(self):
        usage.save_accounts(str(self.state), [
            {"name": "work-cld", "vendor": "claude", "config_dir": str(self.claude_a), "five_hour": False},
            {"name": "alt-cld", "vendor": "claude", "config_dir": str(self.claude_b), "five_hour": True},
        ])
        now = 1797000000.0
        old_ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 7200))
        orig_doc = {"accounts": [
            {"name": "work-cld", "vendor": "claude", "active": False,
             "seven_day": {"used_percentage": 6.0, "resets_at": int(now + 86400)},
             "updated_at": old_ts},
        ]}
        (self.state / "usage.json").write_text(json.dumps(orig_doc), encoding="utf-8")

        # 1. Account 1 fails (rc=1), account 2 succeeds; reading for account 1 stays intact, logged, and cooled down.
        fut_7d = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + 86400))
        self._write_claude_stub("""
import os, sys
cfg = os.environ.get("CLAUDE_CONFIG_DIR", "")
with open(%r, "a", encoding="utf-8") as fh:
    fh.write(cfg + "\\n")
if cfg == %r:
    sys.stderr.write("rate limit endpoint 429\\n")
    sys.exit(1)
sys.stdout.write(%r)
""" % (str(self.calls_log), str(self.claude_a), _usage_jsonl([
            {"kind": "weekly_all", "percent": 31.0, "resets_at": fut_7d},
        ])))

        res1 = usage.poll_accounts(
            str(self.state), now_epoch=now, claude_cmd=[str(self.stub_bin / "claude")],
        )
        self.assertTrue(res1["failed"])
        self.assertFalse(res1["model_turn"])
        by_st = {x["name"]: x["status"] for x in res1["results"]}
        self.assertEqual(by_st, {"work-cld": "error", "alt-cld": "ok"})
        # work-cld kept its old stale reading untouched; alt-cld got polled.
        doc = json.loads((self.state / "usage.json").read_text(encoding="utf-8"))
        by_n = {a["name"]: a for a in doc["accounts"]}
        self.assertEqual(by_n["work-cld"]["seven_day"]["used_percentage"], 6.0)
        self.assertEqual(by_n["work-cld"]["updated_at"], old_ts)
        self.assertEqual(by_n["alt-cld"]["seven_day"]["used_percentage"], 31.0)
        self.assertEqual(by_n["alt-cld"]["source"], "poll")
        self.assertIn("rate limit endpoint 429", (self.state / usage.POLL_LOG_FILE).read_text(encoding="utf-8"))

        # Retry within 30m -> skipped (cooldown), zero stub calls.
        res2 = usage.poll_accounts(
            str(self.state), now_epoch=now + usage.POLL_INTERVAL_SECS - 1,
            claude_cmd=[str(self.stub_bin / "claude")],
        )
        self.assertEqual({x["name"]: x["reason"] for x in res2["results"]},
                         {"work-cld": "cooldown", "alt-cld": "fresh"})
        self.assertEqual(len(self.calls_log.read_text(encoding="utf-8").splitlines()), 2)

        # At exactly 30m -> eligible again, and timeout kills hanging stub cleanly.
        self._write_claude_stub("import time; time.sleep(30)")
        t0 = time.monotonic()
        res_to = usage.poll_accounts(
            str(self.state), account_name="work-cld", timeout_secs=0.4,
            now_epoch=now + usage.POLL_INTERVAL_SECS, claude_cmd=[str(self.stub_bin / "claude")],
        )
        self.assertLess(time.monotonic() - t0, 3.0)
        self.assertEqual(res_to["results"][0]["status"], "timeout")
        self.assertIn("timeout work-cld", (self.state / usage.POLL_LOG_FILE).read_text(encoding="utf-8"))

        # 2. Exclusive lock ensures one poll at a time: gate file synchronizes overlap deterministically.
        lock_calls = self.root / "lock_calls.txt"
        started_flag = self.root / "lock_started.flag"
        release_flag = self.root / "lock_release.flag"
        self._write_claude_stub("""
import os, sys, time
with open(%r, "a", encoding="utf-8") as fh:
    fh.write(str(os.getpid()) + "\\n")
with open(%r, "w", encoding="utf-8") as fh:
    fh.write("ready")
deadline = time.monotonic() + 8.0
while not os.path.exists(%r) and time.monotonic() < deadline:
    time.sleep(0.02)
sys.stdout.write(%r)
""" % (str(lock_calls), str(started_flag), str(release_flag),
       _usage_jsonl([{"kind": "weekly_all", "percent": 11.0, "resets_at": fut_7d}])))
        env = c_locale_env(**self._stub_path_env())
        p1 = subprocess.Popen(
            [sys.executable, USAGE_CLI, "poll", "--state", str(self.state), "--account", "work-cld", "--force"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=env,
        )
        dl = time.monotonic() + 5.0
        while not started_flag.exists() and time.monotonic() < dl:
            time.sleep(0.02)
        self.assertTrue(started_flag.exists())
        p2 = subprocess.Popen(
            [sys.executable, USAGE_CLI, "poll", "--state", str(self.state), "--account", "work-cld", "--force"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=env,
        )
        o2, e2 = p2.communicate(timeout=10)
        release_flag.write_text("go", encoding="utf-8")
        o1, e1 = p1.communicate(timeout=10)
        self.assertEqual((p1.returncode, e1), (0, ""))
        self.assertEqual((p2.returncode, e2), (0, ""))
        self.assertIn("poll already running", o2)
        self.assertEqual(len(lock_calls.read_text(encoding="utf-8").splitlines()), 1)

        # 3. SIGTERM to usage.py poll kills child claude process group cleanly and exits non-zero.
        child_pid_file = self.root / "child.pid"
        self._write_claude_stub("""
import os, time
tmp = %r + ".tmp"
with open(tmp, "w", encoding="utf-8") as fh:
    fh.write(str(os.getpid()))
os.replace(tmp, %r)
time.sleep(30)
""" % (str(child_pid_file), str(child_pid_file)))
        p3 = subprocess.Popen(
            [sys.executable, USAGE_CLI, "poll", "--state", str(self.state), "--account", "work-cld", "--force"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=env,
        )
        deadline = time.monotonic() + 5.0
        while not child_pid_file.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertTrue(child_pid_file.exists())
        child_pid = int(child_pid_file.read_text(encoding="utf-8").strip())
        p3.terminate()
        p3.communicate(timeout=5)
        self.assertNotEqual(p3.returncode, 0)
        dead = False
        kill_dl = time.monotonic() + 3.0
        while time.monotonic() < kill_dl:
            try:
                os.kill(child_pid, 0)
                time.sleep(0.05)
            except OSError:
                dead = True
                break
        self.assertTrue(dead)

        # 4. Non-ENOENT spawn error (EACCES, chmod 0o644) logs cleanly with no traceback, no crash.
        # Isolate PATH strictly to self.stub_bin so POSIX execvp cannot fall through to a real claude.
        stub_p = self._write_claude_stub("print('never')")
        stub_p.chmod(0o644)
        r_eacces = self.run_cli("poll", "--state", str(self.state), "--account", "work-cld", "--force",
                                env={"PATH": str(self.stub_bin), "BOARD_CLAUDE": ""}, ok=False)
        self.assertEqual(r_eacces.returncode, 1)
        self.assertIn("failed to start claude", r_eacces.stdout.lower())

        # 5. result is_error=true fails cleanly and leaves usage.json untouched.
        self._write_claude_stub(
            "import sys\nsys.stdout.write(%r)\n"
            % _usage_jsonl([{"kind": "weekly_all", "percent": 99.0, "resets_at": fut_7d}],
                           result_extra={"is_error": True, "result": "auth expired"})
        )
        before_txt = (self.state / "usage.json").read_text(encoding="utf-8")
        r_iserr = self.run_cli("poll", "--state", str(self.state), "--account", "work-cld", "--force",
                               env=self._stub_path_env(), ok=False)
        self.assertEqual(r_iserr.returncode, 1)
        self.assertIn("auth expired", r_iserr.stdout)
        self.assertEqual((self.state / "usage.json").read_text(encoding="utf-8"), before_txt)

        # 6. Invalid --timeout values refused cleanly.
        for bad_to in ("0", "-5", "abc"):
            r_to = self.run_cli("poll", "--state", str(self.state), "--timeout", bad_to, ok=False)
            self.assertEqual(r_to.returncode, 1)
            self.assertIn("--timeout", r_to.stderr)

        # 7. Poll log trims when exceeding POLL_LOG_MAX_BYTES.
        plog = self.state / usage.POLL_LOG_FILE
        plog.write_text(("2026-12-15T00:00:00Z ok work-cld: " + ("x" * 100) + "\n") * 700, encoding="utf-8")
        self.assertGreater(plog.stat().st_size, usage.POLL_LOG_MAX_BYTES)
        usage._append_poll_log(str(self.state), "2026-12-15T00:01:00Z ok work-cld: tail-marker")
        trimmed = plog.read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(len(trimmed), usage.POLL_LOG_KEEP_LINES)
        self.assertIn("tail-marker", trimmed[-1])

        # 8. Missing claude binary puts all eligible accounts in cooldown cleanly.
        empty_bin = self.root / "empty-bin"
        empty_bin.mkdir()
        r_miss = self.run_cli(
            "poll", "--state", str(self.state), "--force",
            env={"PATH": str(empty_bin), "BOARD_CLAUDE": ""},
            ok=False,
        )
        self.assertEqual(r_miss.returncode, 1)
        self.assertIn("not found", r_miss.stdout.lower())


def _lsp_frame(obj):
    body = json.dumps(obj).encode("utf-8")
    return ("Content-Length: %d\r\n\r\n" % len(body)).encode("ascii") + body


class TestCopilotUsage(UsageFixture):
    def setUp(self):
        super().setUp()
        self.copilot_dir = self.root / ".copilot"
        self.copilot_dir.mkdir()
        self.stub_bin = self.root / "stub-bin"
        self.stub_bin.mkdir()
        self.calls_log = self.root / "copilot_calls.jsonl"

    def _write_copilot_stub(self, body, name="copilot"):
        stub = self.stub_bin / name
        stub.write_text("#!%s\n%s\n" % (sys.executable, body), encoding="utf-8")
        stub.chmod(0o755)
        return stub

    def _stub_path_env(self, **extra):
        path = str(self.stub_bin) + os.pathsep + os.environ.get("PATH", "/usr/bin:/bin")
        env = {"PATH": path, "BOARD_COPILOT": "", "BOARD_CLAUDE": ""}
        env.update(extra)
        return env

    def _init_git_state(self):
        subprocess.run(["git", "init", "-q", str(self.state)], check=True, env=dict(os.environ, **GIT_ID))
        (self.state / "BOARD.md").write_text("# Board\n", encoding="utf-8")
        (self.state / "LOCAL.md").write_text("# Local\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.state), "add", "BOARD.md", "LOCAL.md"], check=True)
        subprocess.run(["git", "-C", str(self.state), "commit", "-q", "-m", "init"], check=True,
                       env=dict(os.environ, **GIT_ID))

    def test_copilot_quota_snapshot_parsing_and_edge_cases(self):
        qs = {
            "chat": {"isUnlimitedEntitlement": True, "entitlementRequests": -1, "usedRequests": 0, "remainingPercentage": 100},
            "completions": {"isUnlimitedEntitlement": True, "entitlementRequests": -1, "usedRequests": 0, "remainingPercentage": 100},
            "premium_interactions": {
                "isUnlimitedEntitlement": False, "entitlementRequests": 10000, "usedRequests": 10,
                "remainingPercentage": 99.9, "overage": 0, "resetDate": "2027-01-01T00:00:00Z",
            },
        }
        w = usage.parse_copilot_quota_snapshots(qs)
        self.assertEqual(w, {"used_percentage": 0.1, "resets_at": "2027-01-01T00:00:00Z"})

        # Overage forces 100% used even if remainingPercentage is non-zero.
        qs_over = {"premium_interactions": {
            "isUnlimitedEntitlement": False, "entitlementRequests": 10000, "usedRequests": 10000,
            "remainingPercentage": 5.0, "overage": 50, "resetDate": "2027-01-01T00:00:00Z",
        }}
        self.assertEqual(usage.parse_copilot_quota_snapshots(qs_over)["used_percentage"], 100.0)

        # Fallback to usedRequests / entitlementRequests and resetDateEpochMs when remainingPercentage absent
        # or when resetDate is empty / zero-time.
        qs_fb = {"premium-interactions": {
            "isUnlimitedEntitlement": False, "entitlementRequests": 10000, "usedRequests": 8500,
            "resetDate": "", "resetDateEpochMs": 1798761600000,
        }}
        w_fb = usage.parse_copilot_quota_snapshots(qs_fb)
        self.assertEqual(w_fb, {"used_percentage": 85.0, "resets_at": 1798761600})
        qs_zero_fb = {"premium_interactions": {
            "remainingPercentage": 70.0, "resetDate": "0001-01-01T00:00:00Z",
            "resetDateEpochMs": 1798761600000,
        }}
        self.assertEqual(usage.parse_copilot_quota_snapshots(qs_zero_fb), {"used_percentage": 30.0, "resets_at": 1798761600})

        # Explicit monthly_bucket selects a custom bucket.
        qs_custom = {
            "premium_interactions": {"isUnlimitedEntitlement": False, "entitlementRequests": 10000, "remainingPercentage": 90.0},
            "custom_pool": {"isUnlimitedEntitlement": False, "entitlementRequests": 1000, "remainingPercentage": 12.5},
        }
        self.assertEqual(
            usage.parse_copilot_quota_snapshots(qs_custom, account={"monthly_bucket": "custom_pool"}),
            {"used_percentage": 87.5},
        )

        # All-unlimited, negative entitlement, NaN/bool, and zero-time reset are handled safely.
        self.assertIsNone(usage.parse_copilot_quota_snapshots({"chat": {"isUnlimitedEntitlement": True, "entitlementRequests": -1}}))
        self.assertIsNone(usage.parse_copilot_quota_snapshots({"premium_interactions": {"remainingPercentage": float("nan")}}))
        self.assertIsNone(usage.parse_copilot_quota_snapshots({"premium_interactions": {"remainingPercentage": True}}))
        self.assertIsNone(usage.parse_copilot_quota_snapshots({"premium_interactions": {"entitlementRequests": 0, "usedRequests": 5}}))
        w_bad_reset = usage.parse_copilot_quota_snapshots({"premium_interactions": {
            "remainingPercentage": 50.0, "resetDate": "0001-01-01T00:00:00Z",
        }})
        self.assertEqual(w_bad_reset, {"used_percentage": 50.0})

    def test_copilot_install_undo_status_and_settings_untouched(self):
        self._init_git_state()
        # JSONC settings.json in .copilot must NEVER be touched or parsed strictly.
        sp = self.copilot_dir / "settings.json"
        jsonc_text = '// Copilot settings comment\n{"model": "gpt-6.2-sol",}\n'
        sp.write_text(jsonc_text, encoding="utf-8")

        # Dry run writes nothing.
        r_dry = self.run_cli(
            "install", "--state", str(self.state), "--config-dir", str(self.copilot_dir),
            "--name", "copilot", "--dry-run",
        )
        self.assertIn("[dry-run] Installed copilot (copilot, monthly, poll on)", r_dry.stdout)
        self.assertNotIn("command:", r_dry.stdout)
        self.assertFalse((self.state / "usage-accounts.json").exists())

        # Real install infers vendor=copilot from dir name, leaves settings.json untouched, no backup.
        r_inst = self.run_cli(
            "install", "--state", str(self.state), "--config-dir", str(self.copilot_dir),
            "--name", "copilot", "--no-poll",
        )
        self.assertIn("Installed copilot (copilot, monthly, poll off)", r_inst.stdout)
        self.assertIn("settings.json not modified", r_inst.stdout)
        self.assertEqual(sp.read_text(encoding="utf-8"), jsonc_text)
        self.assertFalse((self.copilot_dir / "settings.json.usage-backup").exists())

        # Stored entry in usage-accounts.json is clean and minimal.
        raw_cfg = json.loads((self.state / "usage-accounts.json").read_text(encoding="utf-8"))
        self.assertEqual(raw_cfg["accounts"], [{
            "config_dir": str(self.copilot_dir),
            "name": "copilot",
            "poll": False,
            "vendor": "copilot",
        }])
        loaded = usage.load_accounts(str(self.state))
        self.assertEqual(len(loaded), 1)
        self.assertFalse(loaded[0]["five_hour"])
        self.assertFalse(loaded[0]["seven_day"])
        self.assertTrue(loaded[0]["monthly"])
        self.assertFalse(loaded[0]["poll"])

        # Re-install preserves poll=False; --poll flips it back on; rename syncs usage.json.
        (self.state / "usage.json").write_text(json.dumps({"accounts": [{
            "name": "copilot", "vendor": "copilot", "active": True,
            "monthly": {"used_percentage": 12.0, "resets_at": "2027-01-01T00:00:00Z"},
            "source": "poll", "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }]}), encoding="utf-8")
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.copilot_dir),
                     "--name", "copilot-main")
        self.assertFalse(usage.load_accounts(str(self.state))[0]["poll"])
        doc_renamed = json.loads((self.state / "usage.json").read_text(encoding="utf-8"))
        self.assertEqual(doc_renamed["accounts"][0]["name"], "copilot-main")
        self.assertEqual(doc_renamed["accounts"][0]["monthly"]["used_percentage"], 12.0)

        st_off = self.run_cli("status", "--state", str(self.state)).stdout
        self.assertIn("copilot-main (copilot, mo, poll off)", st_off)
        self.assertIn("[session-files]", st_off)
        self.assertIn("mo 12% used", st_off)
        self.assertIn("(polled)", st_off)

        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.copilot_dir),
                     "--name", "copilot", "--poll")
        self.assertTrue(usage.load_accounts(str(self.state))[0]["poll"])
        st_on = self.run_cli("status", "--state", str(self.state)).stdout
        self.assertIn("copilot (copilot, mo):", st_on)
        self.assertIn("[session-files + poll]", st_on)

        # Invalid flags for copilot refused.
        for bad_flags in (
            ("--no-five-hour",),
            ("--weekly-only",),
            ("--quota-prefix", "foo"),
        ):
            r_bad = self.run_cli(
                "install", "--state", str(self.state), "--config-dir", str(self.copilot_dir),
                "--name", "copilot", "--vendor", "copilot", *bad_flags, ok=False,
            )
            self.assertEqual(r_bad.returncode, 1, bad_flags)

        # parse_wrapper_command rejects --vendor copilot.
        self.assertIsNone(usage.parse_wrapper_command(
            "python3 %s --state %s --vendor copilot" % (shlex.quote(USAGE_STATUS), shlex.quote(str(self.state)))
        ))

        # State git repo stays clean.
        git_st = subprocess.check_output(["git", "-C", str(self.state), "status", "--porcelain"]).decode()
        self.assertEqual(git_st, "")

        # Undo unregisters from usage-accounts.json & usage.json without touching JSONC settings.json.
        r_undo = self.run_cli("undo", "--config-dir", str(self.copilot_dir), "--state", str(self.state))
        self.assertIn("settings.json not modified for copilot", r_undo.stdout)
        self.assertEqual(sp.read_text(encoding="utf-8"), jsonc_text)
        self.assertEqual(usage.load_accounts(str(self.state)), [])
        self.assertEqual(json.loads((self.state / "usage.json").read_text(encoding="utf-8"))["accounts"], [])

        # Idempotent second undo --state on already-unregistered copilot dir still leaves JSONC untouched.
        r_undo2 = self.run_cli("undo", "--config-dir", str(self.copilot_dir), "--state", str(self.state))
        self.assertIn("settings.json not modified for copilot", r_undo2.stdout)
        self.assertEqual(sp.read_text(encoding="utf-8"), jsonc_text)

        # infer_vendor matches basename, not ancestor directories; undo without --state still unwraps
        # a Claude dir inside a parent whose name contains 'copilot'.
        parent_cop = self.root / "copilot-work"
        nested_cld = parent_cop / ".claude"
        nested_agy = parent_cop / ".gemini" / "antigravity-cli"
        nested_cld.mkdir(parents=True)
        nested_agy.mkdir(parents=True)
        self.assertEqual(usage.infer_vendor(str(nested_cld)), "claude")
        self.assertEqual(usage.infer_vendor(str(nested_agy)), "agy")
        self.assertEqual(usage.infer_vendor(str(self.copilot_dir)), "copilot")
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(nested_cld),
                     "--name", "nested-cld")
        self.assertEqual(usage.load_accounts(str(self.state))[0]["vendor"], "claude")
        # Refuses registering an already-wrapped Claude dir as --vendor copilot.
        r_re = self.run_cli(
            "install", "--state", str(self.state), "--config-dir", str(nested_cld),
            "--name", "nested-cop", "--vendor", "copilot", ok=False,
        )
        self.assertEqual(r_re.returncode, 1)
        self.assertIn("wrapped by usage-status", r_re.stderr)
        # Undo without --state unwraps nested_cld even though its parent path contains 'copilot' and no backup exists.
        self.run_cli("undo", "--config-dir", str(nested_cld))
        self.assertEqual(json.loads((nested_cld / "settings.json").read_text(encoding="utf-8")), {})

        # Mixed undo --all cleans up Claude, agy, and Copilot together.
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.claude_a),
                     "--name", "work-cld", "--vendor", "claude")
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.agy_dir),
                     "--name", "agy", "--vendor", "agy")
        self.run_cli("install", "--state", str(self.state), "--config-dir", str(self.copilot_dir),
                     "--name", "copilot", "--vendor", "copilot")
        self.run_cli("undo", "--all", "--state", str(self.state))
        self.assertEqual(usage.load_accounts(str(self.state)), [])
        self.assertEqual(sp.read_text(encoding="utf-8"), jsonc_text)

    def test_copilot_passive_session_events_scan_and_safety(self):
        sess_root = self.copilot_dir / "session-state"
        sess_root.mkdir()
        now = 1797433000.0
        ts_old = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 3600))
        ts_new = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 120))
        fut_reset = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + 15 * 86400))

        # Session 1: older snapshot (1h ago).
        s1 = sess_root / "sess-old"
        s1.mkdir()
        (s1 / "events.jsonl").write_text(
            json.dumps({"type": "session.start", "timestamp": ts_old, "data": {}}) + "\n"
            + json.dumps({
                "type": "model.model_call_success", "timestamp": ts_old,
                "data": {"quotaSnapshots": {"premium_interactions": {
                    "isUnlimitedEntitlement": False, "entitlementRequests": 10000, "usedRequests": 500,
                    "remainingPercentage": 95.0, "resetDate": fut_reset,
                }}},
            }) + "\n",
            encoding="utf-8",
        )
        # Session 2: fresher snapshot (2m ago) with malformed lines mixed in.
        s2 = sess_root / "sess-fresh"
        s2.mkdir()
        (s2 / "events.jsonl").write_text(
            "{broken json line with quotaSnapshots\n"
            + json.dumps({
                "type": "assistant.usage", "timestamp": ts_new,
                "data": {"quotaSnapshots": {
                    "chat": {"isUnlimitedEntitlement": True, "entitlementRequests": -1},
                    "premium_interactions": {
                        "isUnlimitedEntitlement": False, "entitlementRequests": 10000, "usedRequests": 1200,
                        "remainingPercentage": 88.0, "resetDate": fut_reset,
                    },
                }},
            }) + "\n",
            encoding="utf-8",
        )
        # Session 3: newest mtime, NO quotaSnapshots (like Copilot 1.0.128 ephemeral behavior).
        s3 = sess_root / "sess-newest-no-quota"
        s3.mkdir()
        (s3 / "events.jsonl").write_text(
            json.dumps({"type": "session.shutdown", "timestamp": ts_new, "data": {"totalNanoAiu": 100}}) + "\n",
            encoding="utf-8",
        )
        # Session 4: symlinked events.jsonl must be ignored!
        secret = self.root / "symlink-target.jsonl"
        secret.write_text(
            json.dumps({
                "type": "assistant.usage",
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 5)),
                "data": {"quotaSnapshots": {"premium_interactions": {
                    "isUnlimitedEntitlement": False, "entitlementRequests": 10000, "remainingPercentage": 1.0,
                }}},
            }) + "\n",
            encoding="utf-8",
        )
        s4 = sess_root / "sess-symlink"
        s4.mkdir()
        os.symlink(str(secret), str(s4 / "events.jsonl"))

        # Session 5: missing timestamp and future timestamp (> now + 300s) MUST be skipped (never mtime fallback!).
        s5 = sess_root / "sess-bad-ts"
        s5.mkdir()
        ts_future = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + 3600))
        (s5 / "events.jsonl").write_text(
            json.dumps({
                "type": "model.model_call_success",
                "data": {"quotaSnapshots": {"premium_interactions": {
                    "isUnlimitedEntitlement": False, "entitlementRequests": 10000, "remainingPercentage": 2.0,
                }}},
            }) + "\n"
            + json.dumps({
                "type": "model.model_call_success", "timestamp": ts_future,
                "data": {"quotaSnapshots": {"premium_interactions": {
                    "isUnlimitedEntitlement": False, "entitlementRequests": 10000, "remainingPercentage": 3.0,
                }}},
            }) + "\n",
            encoding="utf-8",
        )
        # Session 6: symlinked session subdir must be ignored!
        ext_sub = self.root / "ext-sess-dir"
        ext_sub.mkdir()
        (ext_sub / "events.jsonl").write_text(
            json.dumps({
                "type": "assistant.usage",
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 2)),
                "data": {"quotaSnapshots": {"premium_interactions": {
                    "isUnlimitedEntitlement": False, "entitlementRequests": 10000, "remainingPercentage": 4.0,
                }}},
            }) + "\n",
            encoding="utf-8",
        )
        os.symlink(str(ext_sub), str(sess_root / "sess-symlink-dir"))

        os.utime(str(s1 / "events.jsonl"), (now - 3600, now - 3600))
        os.utime(str(s2 / "events.jsonl"), (now - 120, now - 120))
        os.utime(str(s3 / "events.jsonl"), (now - 10, now - 10))
        os.utime(str(s5 / "events.jsonl"), (now - 5, now - 5))

        snap = usage.read_copilot_session_quota(str(self.copilot_dir), now_epoch=now)
        self.assertIsNotNone(snap)
        self.assertEqual(snap["monthly"], {"used_percentage": 12.0, "resets_at": fut_reset})
        self.assertEqual(snap["updated_at"], ts_new)

        # Parity between usage.py and board_view.py on the exact same session-state tree.
        board_view._COPILOT_SESSION_FILE_CACHE.clear()
        bv_snap = board_view.read_copilot_session_quota(str(self.copilot_dir), now_epoch=now)
        self.assertEqual(bv_snap, snap)
        for sample_qs in (
            {"premium_interactions": {"remainingPercentage": 99.9, "resetDate": fut_reset}},
            {"premium_interactions": {"remainingPercentage": 5.0, "overage": 10, "resetDate": "", "resetDateEpochMs": 1798761600000}},
            {"chat": {"isUnlimitedEntitlement": True, "entitlementRequests": -1}},
        ):
            self.assertEqual(
                usage.parse_copilot_quota_snapshots(sample_qs),
                board_view._parse_copilot_quota_snapshots(sample_qs),
            )

        # Symlinked session-state root is rejected by both readers.
        sym_cfg = self.root / "sym-cop"
        sym_cfg.mkdir()
        os.symlink(str(sess_root), str(sym_cfg / "session-state"))
        self.assertIsNone(usage.read_copilot_session_quota(str(sym_cfg), now_epoch=now))
        self.assertIsNone(board_view.read_copilot_session_quota(str(sym_cfg), now_epoch=now))

        # >4 MiB tail truncation drops partial first line and still parses tail snapshot.
        big_cfg = self.root / "big-cop"
        big_s = big_cfg / "session-state" / "s-big"
        big_s.mkdir(parents=True)
        pad_line = ('{"type":"noise","pad":"' + ("x" * 1000) + '"}\n').encode("ascii")
        tail_ev = (json.dumps({
            "type": "assistant.usage", "timestamp": ts_new,
            "data": {"quotaSnapshots": {"premium_interactions": {
                "isUnlimitedEntitlement": False, "entitlementRequests": 10000,
                "remainingPercentage": 66.0, "resetDate": fut_reset,
            }}},
        }) + "\n").encode("utf-8")
        with open(str(big_s / "events.jsonl"), "wb") as fh:
            for _ in range(4400):
                fh.write(pad_line)
            fh.write(tail_ev)
        self.assertGreater((big_s / "events.jsonl").stat().st_size, usage.COPILOT_SESSION_TAIL_BYTES)
        big_snap = usage.read_copilot_session_quota(str(big_cfg), now_epoch=now)
        self.assertEqual(big_snap["monthly"]["used_percentage"], 34.0)
        self.assertEqual(board_view.read_copilot_session_quota(str(big_cfg), now_epoch=now), big_snap)

        # Older session snapshot NEVER overwrites a newer polled reading in usage.json.
        usage.save_accounts(str(self.state), [
            {"name": "copilot", "vendor": "copilot", "config_dir": str(self.copilot_dir)},
        ])
        res_poll = usage.record_polled_usage(
            str(self.state), "copilot", None, None,
            now_epoch=now, wmo={"used_percentage": 15.0, "resets_at": fut_reset}, source="poll",
        )
        self.assertEqual(res_poll, "written")
        res_older = usage.record_polled_usage(
            str(self.state), "copilot", None, None,
            now_epoch=now, wmo=snap["monthly"], source="session", updated_at=snap["updated_at"],
        )
        self.assertEqual(res_older, "superseded")
        doc = json.loads((self.state / "usage.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["accounts"][0]["monthly"]["used_percentage"], 15.0)
        self.assertEqual(doc["accounts"][0]["source"], "poll")

    def test_copilot_poll_rpc_env_passive_shortcut_and_board_copilot_override(self):
        self._init_git_state()
        usage.ensure_state_git_exclude(str(self.state))
        usage.save_accounts(str(self.state), [
            {"name": "copilot", "vendor": "copilot", "config_dir": str(self.copilot_dir)},
            {"name": "agy", "vendor": "agy", "config_dir": str(self.agy_dir), "five_hour": True},
        ])
        now_t = time.time()
        fut_reset = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_t + 15 * 86400))

        # Write stub copilot speaking Content-Length JSON-RPC 2.0 (sending an unsolicited notification first).
        self._write_copilot_stub("""
import json, os, sys
# Read Content-Length framed request without waiting for EOF!
hdrs = b""
while b"\\r\\n\\r\\n" not in hdrs:
    ch = sys.stdin.buffer.read(1)
    if not ch:
        sys.exit(2)
    hdrs += ch
cl = 0
for line in hdrs.split(b"\\r\\n"):
    if line.lower().startswith(b"content-length:"):
        cl = int(line.split(b":", 1)[1].strip())
body = sys.stdin.buffer.read(cl)
req = json.loads(body.decode("utf-8"))
rec = {
    "argv": sys.argv[1:],
    "copilot_home": os.environ.get("COPILOT_HOME"),
    "auto_update": os.environ.get("COPILOT_AUTO_UPDATE"),
    "plugin_dir_only": os.environ.get("COPILOT_PLUGIN_DIR_ONLY"),
    "has_git": any(k.startswith("GIT_") for k in os.environ),
    "has_node_opts": "NODE_OPTIONS" in os.environ,
    "has_stripped": any(k in os.environ for k in (
        "COPILOT_ALLOW_ALL", "COPILOT_ALLOW_PROCESS_SPAWN", "COPILOT_MODEL",
        "COPILOT_PLUGIN_DIR", "COPILOT_CLI", "COPILOT_AGENT_SESSION_ID", "COPILOT_FUTURE_VAR",
    )),
    "kept_token": os.environ.get("COPILOT_GITHUB_TOKEN"),
    "cwd_entries": os.listdir(os.getcwd()),
    "method": req.get("method"),
    "id": req.get("id"),
}
with open(%r, "a", encoding="utf-8") as fh:
    fh.write(json.dumps(rec) + "\\n")

def send(obj):
    b = json.dumps(obj).encode("utf-8")
    sys.stdout.buffer.write(("Content-Length: %%d\\r\\n\\r\\n" %% len(b)).encode("ascii") + b)
    sys.stdout.buffer.flush()

send({"jsonrpc": "2.0", "method": "server.ready", "params": {}})
send({"jsonrpc": "2.0", "id": req.get("id"), "result": {"quotaSnapshots": {
    "chat": {"isUnlimitedEntitlement": True, "entitlementRequests": -1},
    "premium_interactions": {
        "isUnlimitedEntitlement": False, "entitlementRequests": 10000, "usedRequests": 1450,
        "remainingPercentage": 85.5, "overage": 0, "resetDate": %r,
    },
}}})
# Wait for parent to close stdin before exiting cleanly (tests clean shutdown!).
sys.stdin.buffer.read()
""" % (str(self.calls_log), fut_reset))

        # 1. Dry run previews without spawning stub.
        r_dry = self.run_cli("poll", "--state", str(self.state), "--dry-run", env=self._stub_path_env())
        self.assertIn("copilot: would poll via COPILOT_HOME=", r_dry.stdout)
        self.assertIn("account.getQuota", r_dry.stdout)
        self.assertFalse(self.calls_log.exists())

        # 2. Real poll with ambient env vars set -> stripped, RPC succeeds, git stays clean.
        r = self.run_cli(
            "poll", "--state", str(self.state),
            env=self._stub_path_env(
                GIT_DIR="/tmp/fake.git",
                NODE_OPTIONS="--inspect",
                COPILOT_ALLOW_ALL="true",
                COPILOT_ALLOW_PROCESS_SPAWN="0",
                COPILOT_MODEL="gpt-5-mini",
                COPILOT_PLUGIN_DIR="/tmp/plugs",
                COPILOT_CLI="1",
                COPILOT_AGENT_SESSION_ID="abc",
                COPILOT_FUTURE_VAR="1",
                COPILOT_GITHUB_TOKEN="stub-token-kept",
            ),
        )
        self.assertIn("copilot: polled (mo=14%)", r.stdout)
        calls = [json.loads(l) for l in self.calls_log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(calls), 1)
        c = calls[0]
        self.assertEqual(c["argv"][:5], list(usage.COPILOT_POLL_ARGS))
        self.assertEqual(c["argv"][5], "--log-dir")
        self.assertEqual(c["copilot_home"], str(self.copilot_dir))
        self.assertEqual(c["auto_update"], "false")
        self.assertEqual(c["plugin_dir_only"], "true")
        self.assertFalse(c["has_git"])
        self.assertFalse(c["has_node_opts"])
        self.assertFalse(c["has_stripped"])
        self.assertEqual(c["kept_token"], "stub-token-kept")
        self.assertEqual(c["cwd_entries"], [])
        self.assertEqual((c["method"], c["id"]), ("account.getQuota", 1))

        doc = json.loads((self.state / "usage.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["accounts"][0]["name"], "copilot")
        self.assertEqual(doc["accounts"][0]["vendor"], "copilot")
        self.assertEqual(doc["accounts"][0]["source"], "poll")
        self.assertEqual(doc["accounts"][0]["monthly"], {"used_percentage": 14.5, "resets_at": fut_reset})
        self.assertNotIn("five_hour", doc["accounts"][0])
        self.assertNotIn("seven_day", doc["accounts"][0])
        self.assertEqual(
            subprocess.check_output(["git", "-C", str(self.state), "status", "--porcelain"]).decode(),
            "",
        )

        # 3. Immediate second poll skips as fresh (zero extra calls).
        r2 = self.run_cli("poll", "--state", str(self.state), env=self._stub_path_env())
        self.assertIn("copilot: skipped: fresh", r2.stdout)
        self.assertEqual(len(self.calls_log.read_text(encoding="utf-8").splitlines()), 1)

        # 4. Fresh passive session-state/*/events.jsonl snapshot avoids RPC call completely!
        (self.state / "usage.json").unlink()
        (self.state / usage.POLL_STATE_FILE).unlink()
        sdir = self.copilot_dir / "session-state" / "recent-sess"
        sdir.mkdir(parents=True)
        ts_recent = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now_t - 60))
        (sdir / "events.jsonl").write_text(json.dumps({
            "type": "model.model_call_success", "timestamp": ts_recent,
            "data": {"quotaSnapshots": {"premium_interactions": {
                "isUnlimitedEntitlement": False, "entitlementRequests": 10000,
                "remainingPercentage": 78.0, "resetDate": fut_reset,
            }}},
        }) + "\n", encoding="utf-8")
        r_dry_sess = self.run_cli("poll", "--state", str(self.state), "--dry-run", env=self._stub_path_env())
        self.assertIn("copilot: skipped: fresh session snapshot", r_dry_sess.stdout)
        r_sess = self.run_cli("poll", "--state", str(self.state), env=self._stub_path_env())
        self.assertIn("copilot: synced from session (mo=22%)", r_sess.stdout)
        self.assertEqual(len(self.calls_log.read_text(encoding="utf-8").splitlines()), 1)
        doc_sess = json.loads((self.state / "usage.json").read_text(encoding="utf-8"))
        self.assertEqual(doc_sess["accounts"][0]["source"], "session")
        self.assertEqual(doc_sess["accounts"][0]["updated_at"], ts_recent)

        # 5. $BOARD_COPILOT override works with --force even when PATH has no copilot binary.
        alt_stub = self._write_copilot_stub("""
import json, sys
hdrs = b""
while b"\\r\\n\\r\\n" not in hdrs:
    ch = sys.stdin.buffer.read(1)
    if not ch: break
    hdrs += ch
cl = 0
for line in hdrs.split(b"\\r\\n"):
    if line.lower().startswith(b"content-length:"):
        cl = int(line.split(b":", 1)[1].strip())
if cl: sys.stdin.buffer.read(cl)
b = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"quotaSnapshots": {
    "premium_interactions": {"isUnlimitedEntitlement": False, "entitlementRequests": 10000,
                             "remainingPercentage": 60.0, "resetDate": %r}
}}}).encode("utf-8")
sys.stdout.buffer.write(("Content-Length: %%d\\r\\n\\r\\n" %% len(b)).encode("ascii") + b)
sys.stdout.buffer.flush()
""" % fut_reset, name="alt-copilot")
        empty_bin = self.root / "empty-bin"
        empty_bin.mkdir()
        r_alt = self.run_cli(
            "poll", "--state", str(self.state), "--account", "copilot", "--force",
            env={"PATH": str(empty_bin), "BOARD_COPILOT": str(alt_stub)},
        )
        self.assertIn("copilot: polled (mo=40%)", r_alt.stdout)

    def test_copilot_poll_errors_timeout_sigterm_halt_and_vendor_isolation(self):
        usage.save_accounts(str(self.state), [
            {"name": "work-cld", "vendor": "claude", "config_dir": str(self.claude_a), "five_hour": False},
            {"name": "copilot", "vendor": "copilot", "config_dir": str(self.copilot_dir)},
        ])
        now = 1797433000.0
        old_ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now - 7200))
        fut_reset = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + 10 * 86400))
        (self.state / "usage.json").write_text(json.dumps({"accounts": [{
            "name": "copilot", "vendor": "copilot", "active": True,
            "monthly": {"used_percentage": 5.0, "resets_at": fut_reset},
            "updated_at": old_ts,
        }]}), encoding="utf-8")

        # 1. RPC error leaves existing reading intact and puts copilot in cooldown.
        err_stub = self._write_copilot_stub("""
import json, sys
b = json.dumps({"jsonrpc": "2.0", "id": 1, "error": {"code": -32603, "message": "Not authenticated"}}).encode("utf-8")
sys.stdout.buffer.write(("Content-Length: %d\\r\\n\\r\\n" % len(b)).encode("ascii") + b)
sys.stdout.buffer.flush()
""")
        res_err = usage.poll_accounts(
            str(self.state), account_name="copilot", now_epoch=now, copilot_cmd=[str(err_stub)],
        )
        self.assertTrue(res_err["failed"])
        self.assertEqual(res_err["results"][0]["status"], "error")
        self.assertIn("Not authenticated", res_err["results"][0]["reason"])
        doc_kept = json.loads((self.state / "usage.json").read_text(encoding="utf-8"))
        self.assertEqual(doc_kept["accounts"][0]["monthly"]["used_percentage"], 5.0)
        self.assertEqual(doc_kept["accounts"][0]["updated_at"], old_ts)

        # Within cooldown: skipped with zero calls.
        res_cool = usage.poll_accounts(
            str(self.state), account_name="copilot", now_epoch=now + 600, copilot_cmd=[str(err_stub)],
        )
        self.assertEqual(res_cool["results"][0]["reason"], "cooldown")

        # 2. Timeout kills hanging copilot process group cleanly.
        hang_stub = self._write_copilot_stub("import time; time.sleep(30)")
        t0 = time.monotonic()
        res_to = usage.poll_accounts(
            str(self.state), account_name="copilot", timeout_secs=0.4, force=True,
            now_epoch=now + 3600, copilot_cmd=[str(hang_stub)],
        )
        self.assertLess(time.monotonic() - t0, 3.0)
        self.assertEqual(res_to["results"][0]["status"], "timeout")

        # 3. SIGTERM to usage.py poll kills child copilot process group cleanly.
        child_pid_file = self.root / "cop_child.pid"
        self._write_copilot_stub("""
import os, time
tmp = %r + ".tmp"
with open(tmp, "w", encoding="utf-8") as fh:
    fh.write(str(os.getpid()))
os.replace(tmp, %r)
time.sleep(30)
""" % (str(child_pid_file), str(child_pid_file)))
        p_sig = subprocess.Popen(
            [sys.executable, USAGE_CLI, "poll", "--state", str(self.state), "--account", "copilot", "--force"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
            env=c_locale_env(**self._stub_path_env()),
        )
        dl = time.monotonic() + 5.0
        while not child_pid_file.exists() and time.monotonic() < dl:
            time.sleep(0.05)
        self.assertTrue(child_pid_file.exists())
        cpid = int(child_pid_file.read_text(encoding="utf-8").strip())
        p_sig.terminate()
        p_sig.communicate(timeout=5)
        self.assertNotEqual(p_sig.returncode, 0)
        dead = False
        kill_dl = time.monotonic() + 3.0
        while time.monotonic() < kill_dl:
            try:
                os.kill(cpid, 0)
                time.sleep(0.05)
            except OSError:
                dead = True
                break
        self.assertTrue(dead)

        # 4. Missing claude binary does NOT block polling copilot in the same run!
        ok_cop = self._write_copilot_stub("""
import json, sys
b = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"quotaSnapshots": {
    "premium_interactions": {"isUnlimitedEntitlement": False, "entitlementRequests": 10000,
                             "remainingPercentage": 91.0, "resetDate": %r}
}}}).encode("utf-8")
sys.stdout.buffer.write(("Content-Length: %%d\\r\\n\\r\\n" %% len(b)).encode("ascii") + b)
sys.stdout.buffer.flush()
""" % fut_reset)
        res_mix = usage.poll_accounts(
            str(self.state), force=True, now_epoch=now + 7200,
            claude_cmd=["/nonexistent/claude-bin"], copilot_cmd=[str(ok_cop)],
        )
        by_st = {x["name"]: x["status"] for x in res_mix["results"]}
        self.assertEqual(by_st, {"work-cld": "error", "copilot": "ok"})

        # 5. Unexpected credit/token spend in headless response triggers model_turn halt (exit 2).
        spend_stub = self._write_copilot_stub("""
import json, sys
b = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"totalNanoAiu": 5000000, "quotaSnapshots": {}}}).encode("utf-8")
sys.stdout.buffer.write(("Content-Length: %d\\r\\n\\r\\n" % len(b)).encode("ascii") + b)
sys.stdout.buffer.flush()
""", name="spend-copilot")
        r_spend = self.run_cli(
            "poll", "--state", str(self.state), "--account", "copilot", "--force",
            env={"PATH": str(self.stub_bin), "BOARD_COPILOT": str(spend_stub)}, ok=False,
        )
        self.assertEqual(r_spend.returncode, usage.POLL_EXIT_MODEL_TURN)
        pstate_doc = json.loads((self.state / usage.POLL_STATE_FILE).read_text(encoding="utf-8"))
        self.assertEqual(pstate_doc["halted"]["vendor"], "copilot")

        # 6. Legacy halt (no vendor key) and Claude-originated halt are NOT cleared by `--account copilot --force`.
        for hdoc in (
            {"reason": "legacy claude turn", "account": "work-cld", "at": old_ts},
            {"reason": "claude turn", "account": "work-cld", "vendor": "claude", "at": old_ts},
        ):
            pstate_doc["halted"] = hdoc
            (self.state / usage.POLL_STATE_FILE).write_text(json.dumps(pstate_doc), encoding="utf-8")
            res_no_clear = usage.poll_accounts(
                str(self.state), account_name="copilot", force=True, now_epoch=now + 10800,
                copilot_cmd=[str(ok_cop)],
            )
            self.assertEqual(res_no_clear["results"][0]["status"], "ok")
            pstate_after = json.loads((self.state / usage.POLL_STATE_FILE).read_text(encoding="utf-8"))
            self.assertIn("halted", pstate_after)

        # 7. Missing copilot binary does NOT block polling Claude in the same run, and unscoped --force
        # clears an orphaned copilot halt once copilot is removed.
        ok_cld = self._write_copilot_stub(
            "import sys\nsys.stdout.write(%r)\n"
            % _usage_jsonl([{"kind": "weekly_all", "percent": 17.0, "resets_at": fut_reset}]),
            name="ok-claude",
        )
        res_mix2 = usage.poll_accounts(
            str(self.state), force=True, now_epoch=now + 14400,
            claude_cmd=[str(ok_cld)], copilot_cmd=["/nonexistent/copilot-bin"],
        )
        self.assertEqual({x["name"]: x["status"] for x in res_mix2["results"]}, {"work-cld": "ok", "copilot": "error"})

        # Orphaned copilot halt cleared by unscoped --force when only Claude remains.
        usage.save_accounts(str(self.state), [
            {"name": "work-cld", "vendor": "claude", "config_dir": str(self.claude_a), "five_hour": False},
        ])
        pstate_doc["halted"] = {"reason": "copilot spend", "account": "copilot", "vendor": "copilot", "at": old_ts}
        (self.state / usage.POLL_STATE_FILE).write_text(json.dumps(pstate_doc), encoding="utf-8")
        res_orphan = usage.poll_accounts(
            str(self.state), force=True, now_epoch=now + 18000, claude_cmd=[str(ok_cld)],
        )
        self.assertEqual(res_orphan["results"][0]["status"], "ok")
        self.assertNotIn("halted", json.loads((self.state / usage.POLL_STATE_FILE).read_text(encoding="utf-8")))

    def test_copilot_lsp_framing_edge_cases_and_fast_failure(self):
        # Unit checks on _extract_lsp_frames: split reads, \n\n separator, invalid/oversized Content-Length.
        raw1 = _lsp_frame({"jsonrpc": "2.0", "id": 1, "result": {"quotaSnapshots": {}}})
        msgs_a, rem_a, err_a = usage._extract_lsp_frames(raw1[:10])
        self.assertEqual((msgs_a, err_a), ([], None))
        msgs_b, rem_b, err_b = usage._extract_lsp_frames(rem_a + raw1[10:])
        self.assertEqual((len(msgs_b), rem_b, err_b), (1, b"", None))
        body_lf = b'{"jsonrpc":"2.0","id":1,"result":{}}'
        msgs_lf, rem_lf, err_lf = usage._extract_lsp_frames(b"Content-Length: %d\n\n" % len(body_lf) + body_lf)
        self.assertEqual((len(msgs_lf), rem_lf, err_lf), (1, b"", None))
        _, _, err_bad = usage._extract_lsp_frames(b"Content-Length: nope\r\n\r\n{}")
        self.assertIn("invalid Content-Length", err_bad)
        _, _, err_big = usage._extract_lsp_frames(b"Content-Length: 999999999\r\n\r\n{}")
        self.assertIn("out-of-range", err_big)

        usage.save_accounts(str(self.state), [
            {"name": "copilot", "vendor": "copilot", "config_dir": str(self.copilot_dir)},
        ])
        now = 1797433000.0
        fut_reset = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now + 10 * 86400))

        # 1. Malformed LSP framing on a hanging child fails FAST (< 4s, not full 60s timeout) with frame_err.
        bad_frame_stub = self._write_copilot_stub(
            "import sys, time\nsys.stdout.buffer.write(b'Content-Length: nope\\r\\n\\r\\n')\nsys.stdout.buffer.flush()\ntime.sleep(30)\n",
            name="bad-frame-copilot",
        )
        t0 = time.monotonic()
        res_bf = usage.poll_accounts(
            str(self.state), account_name="copilot", force=True, timeout_secs=20.0,
            now_epoch=now, copilot_cmd=[str(bad_frame_stub)],
        )
        self.assertLess(time.monotonic() - t0, 4.0)
        self.assertEqual(res_bf["results"][0]["status"], "error")
        self.assertIn("invalid Content-Length", res_bf["results"][0]["reason"])

        # 2. Oversized framed stdout (> COPILOT_RPC_MAX_BYTES) surfaces size error, NOT 'copilot exited -9'.
        huge_stub = self._write_copilot_stub(
            "import json, sys\n"
            "b = json.dumps({'jsonrpc': '2.0', 'method': 'ping', 'params': {'pad': 'x' * 65536}}).encode('utf-8')\n"
            "frame = ('Content-Length: %d\\r\\n\\r\\n' % len(b)).encode('ascii') + b\n"
            "for _ in range(40):\n"
            "    try:\n"
            "        sys.stdout.buffer.write(frame)\n"
            "        sys.stdout.buffer.flush()\n"
            "    except BrokenPipeError:\n"
            "        break\n",
            name="huge-copilot",
        )
        res_huge = usage.poll_accounts(
            str(self.state), account_name="copilot", force=True, timeout_secs=10.0,
            now_epoch=now + 60, copilot_cmd=[str(huge_stub)],
        )
        self.assertEqual(res_huge["results"][0]["status"], "error")
        self.assertIn("exceeded", res_huge["results"][0]["reason"])
        self.assertNotIn("exited -9", res_huge["results"][0]["reason"])

        # 3. Valid id=1 response succeeds even if child exits non-zero on stdin close OR ignores stdin EOF.
        nz_ok_stub = self._write_copilot_stub("""
import json, sys
b = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"quotaSnapshots": {
    "premium_interactions": {"isUnlimitedEntitlement": False, "entitlementRequests": 10000,
                             "remainingPercentage": 75.0, "resetDate": %r}
}}}).encode("utf-8")
sys.stdout.buffer.write(("Content-Length: %%d\\r\\n\\r\\n" %% len(b)).encode("ascii") + b)
sys.stdout.buffer.flush()
sys.exit(1)
""" % fut_reset, name="nz-ok-copilot")
        res_nz = usage.poll_accounts(
            str(self.state), account_name="copilot", force=True, now_epoch=now + 120,
            copilot_cmd=[str(nz_ok_stub)],
        )
        self.assertEqual(res_nz["results"][0]["status"], "ok")
        self.assertEqual(res_nz["results"][0]["monthly"]["used_percentage"], 25.0)

        # Child ignores stdin EOF after sending valid id=1 response -> forced_close succeeds cleanly!
        linger_stub = self._write_copilot_stub("""
import json, sys, time
b = json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"quotaSnapshots": {
    "premium_interactions": {"isUnlimitedEntitlement": False, "entitlementRequests": 10000,
                             "remainingPercentage": 65.0, "resetDate": %r}
}}}).encode("utf-8")
sys.stdout.buffer.write(("Content-Length: %%d\\r\\n\\r\\n" %% len(b)).encode("ascii") + b)
sys.stdout.buffer.flush()
time.sleep(30)
""" % fut_reset, name="linger-copilot")
        t1 = time.monotonic()
        res_lin = usage.poll_accounts(
            str(self.state), account_name="copilot", force=True, timeout_secs=15.0,
            now_epoch=now + 180, copilot_cmd=[str(linger_stub)],
        )
        self.assertLess(time.monotonic() - t1, 5.0)
        self.assertEqual(res_lin["results"][0]["status"], "ok")
        self.assertEqual(res_lin["results"][0]["monthly"]["used_percentage"], 35.0)


if __name__ == "__main__":
    unittest.main()
