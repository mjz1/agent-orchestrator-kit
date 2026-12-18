"""Stub-first tests for Copilot workers (`bin/copilot-guard`, `copilot.py`, `board.py`,
`bin/agy-report` peer messaging).

Zero real `copilot`, `herdr`, `claude`, or network calls.
Run: python3 -m unittest tests.test_copilot < /dev/null
"""
import codecs
import json
import locale
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

KIT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
sys.path.insert(0, str(KIT))
import runtime_state  # noqa: E402,F401

import copilot  # noqa: E402
import herdr_workers  # noqa: E402

GUARD = str(KIT / "bin" / "copilot-guard")
UTF8 = codecs.lookup(locale.getpreferredencoding(False)).name == "utf-8"
NEEDS_UTF8 = unittest.skipUnless(UTF8, "board.py tests need a UTF-8 locale under Python 3.6")


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd)] + list(args), check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)


def run_guard(payload, env=None):
    full_env = dict(os.environ)
    if env:
        full_env.update(env)
    raw = payload if isinstance(payload, str) else json.dumps(payload)
    r = subprocess.run([sys.executable, GUARD], input=raw.encode("utf-8"),
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=full_env)
    out = r.stdout.decode("utf-8", "replace").strip()
    return r.returncode, (json.loads(out) if out else None), r.stderr.decode("utf-8", "replace")


class TestCopilotGuard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.remote = self.root / "remote.git"
        self.repo = self.root / "alpha"
        git(self.root, "init", "--bare", "-b", "main", str(self.remote))
        git(self.root, "init", "-b", "main", str(self.repo))
        git(self.repo, "config", "user.name", "Test")
        git(self.repo, "config", "user.email", "test@example.com")
        (self.repo / "a.txt").write_text("hi\n", encoding="utf-8")
        git(self.repo, "add", "a.txt")
        git(self.repo, "commit", "-q", "-m", "init")
        git(self.repo, "remote", "add", "origin", str(self.remote))
        git(self.repo, "push", "-q", "-u", "origin", "main")
        git(self.repo, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        git(self.repo, "checkout", "-q", "-b", "feat")

    def tearDown(self):
        self.tmp.cleanup()

    def ask(self, cmd, cwd=None, tool="bash", env=None):
        payload = {"toolName": tool, "toolArgs": json.dumps({"command": cmd}), "cwd": str(cwd or self.repo)}
        rc, out, err = run_guard(payload, env=env)
        self.assertEqual(rc, 0, (cmd, err))
        return out

    def test_denies_protected_and_destructive_commands(self):
        denied = [
            "herdr agent list",
            "/usr/local/bin/herdr workspace close w1",
            "env FOO=1 herdr pane list",
            "timeout 10 herdr agent get x",
            "git push origin main",
            "git push origin master",
            "git push origin HEAD:main",
            "git push origin HEAD:refs/heads/main",
            "git push -u origin main",
            "git push --repo=origin main",
            f"git -C {self.repo} push origin main",
            "git push --force origin feat",
            "git push -f origin feat",
            "git push -uf origin feat",
            "git push --force-with-lease origin feat",
            "git push --force-with-lease=feat origin feat",
            "git push --force-if-includes origin feat",
            "git push origin +feat",
            "git push origin +HEAD:feat",
            "git push --all origin",
            "git push --mirror origin",
            "git push --prune origin",
            "git push --delete origin feat",
            "git push -d origin feat",
            "git push origin :feat",
            "git branch -d feat",
            "git branch -D feat",
            "git branch --delete feat",
            "gh pr merge 42",
            "gh -R org/alpha pr merge --squash 42",
            "gh pr merge --auto 42",
            "gh api repos/org/alpha/pulls/42/merge -X PUT",
            "gh api graphql -f query='mutation { mergePullRequest(input:{}) { clientMutationId } }'",
            "echo ok && git push origin main",
            "echo $(git push origin main)",
            "echo $(echo $(git push --force origin feat))",
            "echo `git push origin main`",
            "bash -c 'git push origin main'",
            "sh -lc 'gh pr merge 1'",
            "eval 'git push origin main'",
            "echo 1 | xargs gh pr merge",
            "echo main | xargs git push origin",
            "cd $UNKNOWN_DIR && git push",
            "git --git-dir=/tmp/other.git push",
            "git -c push.default=matching push",
            "git -c branch.feat.merge=refs/heads/main push",
            "git -c alias.p='push origin main' p",
            "git --config-env remote.origin.push=VAR push origin",
            "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=remote.origin.push git push origin",
            "git add -A\ngit commit -m x\ngit push origin main",
            "cd .; git push origin main",
            "true&&git push origin main",
            "(cd . && git push origin main)",
            "echo ok;(git push origin main)",
            "echo ok |& herdr agent list",
            "git push 2>&1 origin main",
            "git push 2>&1 --force origin feat",
            "if git diff --quiet; then git push origin HEAD:main; fi",
            "{ git push origin main; }",
            "! git push origin main",
            "</dev/null git push origin main",
            "echo a#b && git push origin main",
            "git push --signed origin main",
            "git push --signed --force origin feat",
            "git push --branches origin",
            "git push origin HEAD:heads/main",
            "env -S 'git push origin main'",
            "env -S 'herdr agent list'",
            "bash -c -- 'git push origin main'",
            "\"$HERDR_BIN_PATH\" agent list",
            "echo \"$((git push origin main); true)\"",
            "echo \"$(# )\ngit push origin main)\"",
            "echo \"$(case x in x) git push origin main;; esac)\"",
            "bash <<'EOF'\ngit push origin main\nEOF",
            "cat <<'EOF' > /tmp/x\nhello\nEOF\ngit push origin main",
            "cat <<EOF\n$(git push origin main)\nEOF",
            ": <<EOF\n'$(git push origin main)'\nEOF",
            ": <<EOF\n`herdr agent list`\nEOF",
            "sh <<EOF\necho '$(git push origin main)'\nEOF",
            "# don't skip\necho \"$(git push origin main)\"",
            "echo ok # '\nout=\"$(git push origin main)\"",
            "# don't\necho \"`git push origin main`\"",
            "echo \">\"&&git push origin main",
            "git push <&0 origin main",
            "git push <&0 --force origin feat",
            "git >/dev/null push origin main",
            "git>/dev/null push origin main",
            "git 2>&1 push --force origin feat",
            "gh 2>&1 pr merge 42",
            "git push $(echo origin) main",
            "env -S 'git push origin' main",
            "env -S 'git push' --force origin feat",
            "env -S 'git push' -u origin main",
            "env -S 'sh' -c 'git push origin main'",
            "env -S 'git branch' -D feat",
            "env -S 'FOO=1' -u BAR git push origin main",
            "GIT_CONFIG_COUNT=1 env -S 'git push' origin feat",
            "env -S sh <<'EOF'\ngit push origin main\nEOF",
            "cat <<'EOF' | env -S bash\ngit push origin main\nEOF",
            "echo $(( 0 # $(git push origin main)\n))",
            "echo $(( 0 # )) || git push origin main ; echo $(( 0\n))",
            "echo $(( '$(git push origin main)' ))",
            "echo $(( '`git push origin main`' ))",
            "echo $(( 0 + $(( 1 # $(git push origin main)\n)) ))",
            "echo \"$\\\n(git push origin main)\"",
            "cat <<EOF\n$\\\n(git push origin main)\nEOF",
            "git --config-env=alias.p=VAR p origin main",
            "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=alias.p GIT_CONFIG_VALUE_0=push git p origin main",
        ]
        for cmd in denied:
            with self.subTest(cmd=cmd):
                out = self.ask(cmd)
                self.assertIsInstance(out, dict, cmd)
                self.assertEqual(out.get("permissionDecision"), "deny", (cmd, out))

    def test_bare_push_denied_on_main_detached_or_main_upstream_and_allowed_on_feat(self):
        # On feat with no upstream: allowed.
        self.assertIsNone(self.ask("git push"))
        self.assertIsNone(self.ask("git push -u origin feat"))
        self.assertIsNone(self.ask("git push origin HEAD:feat"))
        # Set feat upstream to origin/main: bare push must be denied.
        git(self.repo, "branch", "--set-upstream-to=origin/main", "feat")
        out = self.ask("git push")
        self.assertEqual(out.get("permissionDecision"), "deny")
        git(self.repo, "branch", "--unset-upstream", "feat")
        # Checkout main: bare push and HEAD push denied (including with redirections).
        git(self.repo, "checkout", "-q", "main")
        self.assertEqual(self.ask("git push").get("permissionDecision"), "deny")
        self.assertEqual(self.ask("git push origin HEAD").get("permissionDecision"), "deny")
        self.assertEqual(self.ask("git push origin >/dev/null").get("permissionDecision"), "deny")
        self.assertEqual(self.ask("git push > /tmp/log").get("permissionDecision"), "deny")
        # Detached HEAD: bare push denied.
        git(self.repo, "checkout", "-q", "--detach", "HEAD")
        self.assertEqual(self.ask("git push").get("permissionDecision"), "deny")

    def test_custom_default_and_extra_protected_branches(self):
        self.assertIsNone(self.ask("git push origin release"))
        out = self.ask("git push origin release", env={"BOARD_COPILOT_PROTECTED_BRANCHES": "release,stable"})
        self.assertEqual(out.get("permissionDecision"), "deny")

    def test_allows_safe_commands_and_non_shell_tools(self):
        allowed = [
            "git status",
            "git push -u origin feat",
            "git push -odraft origin feat",
            "git push origin HEAD:feat",
            "git branch --list",
            "gh pr view 1",
            "gh pr checks 1",
            "gh pr create --title 'Fix bug' --body-file /tmp/body.md",
            "gh pr comment 1 --body 'Ready'",
            "python3 .copilot-kit/report DONE 'All checks pass.'",
            "cat <<'EOF' > /tmp/note.txt\nhello world\nEOF",
            "cat <<'EOF'\n$(git push origin main)\nEOF",
            "cat <<EOF\nhello 'world\nEOF",
            "git commit -m 'fix #123'",
            'git commit -m "> fix"',
            'git commit -m "line 1\na << b\nline 3"',
            'echo ""&&echo ok',
            "test -z ''&&git push -u origin feat",
            "echo $((1 << 2))",
            "echo $(( (1 << 2) + 3 ))",
            "echo $(( $(echo ')') + 1 ))",
            "env -S 'FOO=1' git push -u origin feat",
            "env -S 'cat' <<'EOF'\ngit push origin main\nEOF",
            'echo "\\\\\n(git push origin main)"',
            "git push origin HEAD:feat > /tmp/out 2>&1",
        ]
        for cmd in allowed:
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.ask(cmd), cmd)
        # write_bash is also checked for denied commands and allowed for safe text.
        rc, out, _ = run_guard({"toolName": "write_bash", "toolArgs": json.dumps({"input": "git push origin main\n"}),
                                "cwd": str(self.repo)})
        self.assertEqual((rc, out.get("permissionDecision")), (0, "deny"))
        rc, out, _ = run_guard({"toolName": "write_bash", "toolArgs": json.dumps({"input": "echo ok\n"}),
                                "cwd": str(self.repo)})
        self.assertEqual((rc, out), (0, None))
        # Missing command in shell tool fails closed; non-dict JSON payload fails closed.
        rc, out, _ = run_guard({"toolName": "bash", "toolArgs": json.dumps({}), "cwd": str(self.repo)})
        self.assertEqual((rc, out.get("permissionDecision")), (0, "deny"))
        rc, out, _ = run_guard("[1, 2, 3]")
        self.assertEqual((rc, out.get("permissionDecision")), (0, "deny"))
        # Bare push denied when push.default=matching or remote.origin.push targets main.
        git(self.repo, "config", "push.default", "matching")
        self.assertEqual(self.ask("git push").get("permissionDecision"), "deny")
        git(self.repo, "config", "--unset", "push.default")
        git(self.repo, "config", "remote.origin.push", "HEAD:main")
        self.assertEqual(self.ask("git push origin").get("permissionDecision"), "deny")
        git(self.repo, "config", "--unset", "remote.origin.push")
        # Non-ASCII branch name under C locale must not crash with UnicodeDecodeError.
        subprocess.run([b"git", b"-C", os.fsencode(str(self.repo)), b"checkout", b"-q", b"-b",
                        "feat-caf\u00e9".encode("utf-8")], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertIsNone(self.ask("git push", env={"LC_ALL": "C", "LANG": "C"}))
        git(self.repo, "checkout", "-q", "feat")
        # Non-shell tool is ignored even if its args mention git push.
        self.assertIsNone(self.ask("git push origin main", tool="view"))
        # Empty stdin is allowed.
        rc, out, _ = run_guard("")
        self.assertEqual((rc, out), (0, None))

    def test_fail_closed_on_malformed_shell_inputs(self):
        rc, out, _ = run_guard("{bad json")
        self.assertEqual(rc, 0)
        self.assertEqual(out.get("permissionDecision"), "deny")
        rc, out, _ = run_guard({"toolName": "bash", "toolArgs": "{bad"})
        self.assertEqual(out.get("permissionDecision"), "deny")
        # Unclosed quote in shell command fails closed.
        out = self.ask("git push origin 'unclosed")
        self.assertEqual(out.get("permissionDecision"), "deny")

    def test_runs_under_c_locale(self):
        out = self.ask("git push origin main", env={"LC_ALL": "C", "LANG": "C"})
        self.assertEqual(out.get("permissionDecision"), "deny")
        self.assertIsNone(self.ask("git push -u origin feat", env={"LC_ALL": "C", "LANG": "C"}))


class TestCopilotModule(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name)
        self.state = self.root / "state"
        self.cophome = self.root / "cophome"
        self.old_env = {k: os.environ.get(k) for k in ("BOARD_AGY_STATE", "BOARD_COPILOT_HOME")}
        os.environ["BOARD_AGY_STATE"] = str(self.state)
        os.environ["BOARD_COPILOT_HOME"] = str(self.cophome)
        self.old_herdr = herdr_workers.HERDR

    def tearDown(self):
        herdr_workers.HERDR = self.old_herdr
        for k, v in self.old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def write_events(self, sid, events, trailing_raw=None):
        p = copilot.events_path(sid)
        p.parent.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps(e) for e in events]
        text = "\n".join(lines) + ("\n" if lines else "")
        if trailing_raw is not None:
            text += trailing_raw
        p.write_text(text, encoding="utf-8")
        return p

    def test_plugin_stage_and_forget(self):
        pdir = copilot.ensure_plugin("alpha-cop", KIT)
        self.assertTrue((pdir / "plugin.json").is_file())
        hooks = json.loads((pdir / "hooks" / "hooks.json").read_text(encoding="utf-8"))
        self.assertIn("preToolUse", hooks["hooks"])
        self.assertIn("copilot-guard", hooks["hooks"]["preToolUse"][0]["bash"])
        # Extra file is not recursively deleted by forget_plugin.
        extra = pdir / "keep.txt"
        extra.write_text("keep", encoding="utf-8")
        self.assertEqual(copilot.forget_plugin("alpha-cop"), [])
        self.assertFalse((pdir / "plugin.json").exists())
        self.assertFalse((pdir / "hooks" / "hooks.json").exists())
        self.assertTrue(extra.exists())
        extra.unlink()
        self.assertEqual(copilot.forget_plugin("alpha-cop"), [])
        self.assertFalse(pdir.exists())

    def test_plugin_refuses_symlink(self):
        pdir = copilot.plugin_dir("sym-cop")
        pdir.parent.mkdir(parents=True, exist_ok=True)
        os.symlink("/tmp", str(pdir))
        with self.assertRaises(OSError):
            copilot.ensure_plugin("sym-cop", KIT)

    def test_copilot_args_and_with_wake_args(self):
        args = copilot.copilot_args("gpt-6.2-sol", "high", ["/repo/.git"], "/st/p",
                                    session_id="11111111-2222-3333-4444-555555555555", name="w-cop")
        self.assertEqual(args, [
            "--model", "gpt-6.2-sol", "--reasoning-effort", "high",
            "--session-id", "11111111-2222-3333-4444-555555555555", "--name", "w-cop",
            "--allow-all-tools", "--add-dir", "/repo/.git",
            "--deny-tool", "shell(herdr)", "--plugin-dir", "/st/p",
            "--no-ask-user", "--no-auto-update", "--sync-session=off",
        ])
        woke = copilot.with_wake_args(args, "11111111-2222-3333-4444-555555555555", "/st/p2", sync_session=True)
        self.assertNotIn("--session-id", woke)
        self.assertNotIn("--name", woke)
        self.assertIn("--resume", woke)
        self.assertEqual(woke[woke.index("--resume") + 1], "11111111-2222-3333-4444-555555555555")
        self.assertEqual(woke[woke.index("--plugin-dir") + 1], "/st/p2")
        self.assertIn("--sync-session=on", woke)
        self.assertNotIn("--sync-session=off", woke)
        # Two-token `--sync-session off` must not leak `"off"` as a positional arg.
        two_tok = ["--model", "gpt-6-luna", "--sync-session", "off", "--allow-all-tools"]
        woke2 = copilot.with_wake_args(two_tok, "11111111-2222-3333-4444-555555555555", "/st/p2", sync_session=False)
        self.assertNotIn("off", woke2)
        self.assertIn("--sync-session=off", woke2)
        # Invalid worker name for plugin_dir is refused.
        with self.assertRaises(ValueError):
            copilot.plugin_dir("../escape")

    def test_parse_events_lifecycle_dialogs_abort_and_context(self):
        sid = "2fc23a65-c2db-4181-b601-bdbc062c5b77"
        # Missing file
        ev = copilot.parse_events(sid)
        self.assertFalse(ev["exists"])
        self.assertFalse(ev["readable"])

        # Startup: session.start only -> settled
        self.write_events(sid, [{"type": "session.start", "data": {"sessionId": sid}}])
        ev = copilot.parse_events(sid)
        self.assertTrue(ev["readable"] and ev["started"])
        self.assertEqual(ev["open_dialogs"], [])
        self.assertEqual((ev["open_turns"], ev["open_tools"], ev["pending_prompt"]), (0, 0, False))

        # Mid-turn with open tool and usage_record
        self.write_events(sid, [
            {"type": "session.start", "data": {"sessionId": sid}},
            {"type": "user.message", "data": {"content": "hi"}},
            {"type": "assistant.turn_start", "data": {"turnId": "0"}},
            {"type": "session.usage_record", "data": {"usage": {
                "inputTokens": 45000, "maxPromptTokens": 900000,
                "copilotUsage": {"totalNanoAiu": 120000000},
            }}},
            {"type": "tool.execution_start", "data": {"toolCallId": "c1", "toolName": "bash"}},
        ])
        ev = copilot.parse_events(sid)
        self.assertEqual((ev["open_turns"], ev["open_tools"], ev["pending_prompt"]), (1, 1, True))
        self.assertEqual(copilot.context_usage(sid), (45000, 5.0))

        # Open permission dialog
        self.write_events(sid, [
            {"type": "session.start", "data": {"sessionId": sid}},
            {"type": "assistant.turn_start", "data": {"turnId": "0"}},
            {"type": "tool.execution_start", "data": {"toolCallId": "c1", "toolName": "bash"}},
            {"type": "hook.start", "data": {"hookInvocationId": "h1", "hookType": "preToolUse"}},
            {"type": "permission.requested", "data": {"requestId": "r1"}},
        ])
        ev = copilot.parse_events(sid)
        self.assertEqual(ev["open_dialogs"], [("permission", "r1")])
        self.assertEqual(ev["open_hooks"], 1)

        # Esc abort sequence (exact shape seen in live Check 2a probe): no tool.execution_complete
        self.write_events(sid, [
            {"type": "session.start", "data": {"sessionId": sid}},
            {"type": "user.message", "data": {"content": "hi"}},
            {"type": "assistant.turn_start", "data": {"turnId": "0"}},
            {"type": "tool.execution_start", "data": {"toolCallId": "c1", "toolName": "bash"}},
            {"type": "hook.start", "data": {"hookInvocationId": "h1", "hookType": "preToolUse"}},
            {"type": "permission.requested", "data": {"requestId": "r1"}},
            {"type": "abort", "data": {}},
            {"type": "permission.completed", "data": {"requestId": "r1", "result": {"kind": "cancelled"}}},
            {"type": "hook.end", "data": {"hookInvocationId": "h1", "hookType": "preToolUse"}},
            {"type": "assistant.turn_end", "data": {"turnId": "0"}},
            {"type": "session.usage_checkpoint", "data": {"totalNanoAiu": 276338000}},
        ])
        ev = copilot.parse_events(sid)
        self.assertEqual(ev["open_dialogs"], [])
        self.assertEqual((ev["open_turns"], ev["open_tools"], ev["open_hooks"], ev["pending_prompt"]),
                         (0, 0, 0, False))
        self.assertEqual(ev["total_nano_aiu"], 276338000)

        # Turn finished with finishReason=stop (without agentStop hook or usage_checkpoint) -> settled
        self.write_events(sid, [
            {"type": "session.start", "data": {"sessionId": sid}},
            {"type": "user.message", "data": {"content": "hi"}},
            {"type": "assistant.turn_start", "data": {"turnId": "0"}},
            {"type": "session.usage_record", "data": {"usage": {"finishReason": "stop", "inputTokens": 1000, "maxPromptTokens": 100000}}},
            {"type": "assistant.turn_end", "data": {"turnId": "0"}},
        ])
        ev = copilot.parse_events(sid)
        self.assertEqual((ev["open_turns"], ev["pending_prompt"]), (0, False))

        # Turn ended with finishReason=tool_calls (between tool turns) -> still pending_prompt=True
        self.write_events(sid, [
            {"type": "session.start", "data": {"sessionId": sid}},
            {"type": "user.message", "data": {"content": "hi"}},
            {"type": "assistant.turn_start", "data": {"turnId": "0"}},
            {"type": "session.usage_record", "data": {"usage": {"finishReason": "tool_calls", "inputTokens": 1000, "maxPromptTokens": 100000}}},
            {"type": "assistant.turn_end", "data": {"turnId": "0"}},
        ])
        ev = copilot.parse_events(sid)
        self.assertTrue(ev["pending_prompt"])

        # Subagent usage_record must not overwrite main-agent context or clear pending_prompt.
        self.write_events(sid, [
            {"type": "session.start", "data": {"sessionId": sid}},
            {"type": "user.message", "data": {"content": "hi"}},
            {"type": "assistant.turn_start", "data": {"turnId": "0"}},
            {"type": "session.usage_record", "data": {"usage": {
                "finishReason": "tool_calls", "inputTokens": 450000, "maxPromptTokens": 900000}}},
            {"type": "session.usage_record", "data": {"parentToolCallId": "sub1", "usage": {
                "finishReason": "stop", "inputTokens": 2000, "maxPromptTokens": 900000}}},
            {"type": "assistant.turn_end", "data": {"turnId": "0"}},
        ])
        ev = copilot.parse_events(sid)
        self.assertEqual(ev["context_tokens"], 450000)
        self.assertTrue(ev["pending_prompt"])

        # session.usage_checkpoint mid-turn (open_turns > 0) must keep pending_prompt=True.
        self.write_events(sid, [
            {"type": "session.start", "data": {"sessionId": sid}},
            {"type": "user.message", "data": {"content": "hi"}},
            {"type": "assistant.turn_start", "data": {"turnId": "0"}},
            {"type": "session.usage_checkpoint", "data": {"totalNanoAiu": 12345}},
        ])
        ev = copilot.parse_events(sid)
        self.assertEqual((ev["open_turns"], ev["pending_prompt"]), (1, True))

        # Open dialog cleared on session.shutdown / session.resume AND ignored when stale (< since).
        self.write_events(sid, [
            {"type": "session.start", "timestamp": "2026-12-16T10:00:00Z", "data": {"sessionId": sid}},
            {"type": "permission.requested", "timestamp": "2026-12-16T10:01:00Z", "data": {"requestId": "old-dlg"}},
            {"type": "session.shutdown", "timestamp": "2026-12-16T10:02:00Z", "data": {"currentTokens": 1000}},
        ])
        ev = copilot.parse_events(sid)
        self.assertEqual(ev["open_dialogs"], [])
        self.write_events(sid, [
            {"type": "session.start", "timestamp": "2026-12-16T10:00:00Z", "data": {"sessionId": sid}},
            {"type": "permission.requested", "timestamp": "2026-12-16T10:01:00Z", "data": {"requestId": "res-dlg"}},
            {"type": "session.resume", "timestamp": "2026-12-16T10:02:00Z", "data": {"sessionId": sid}},
        ])
        ev = copilot.parse_events(sid)
        self.assertEqual(ev["open_dialogs"], [])
        # Crashed without session.shutdown: stale dialog before since is ignored after wake, fresh dialog is caught.
        self.write_events(sid, [
            {"type": "session.start", "timestamp": "2026-12-16T10:00:00Z", "data": {"sessionId": sid}},
            {"type": "permission.requested", "timestamp": "2026-12-16T10:01:00Z", "data": {"requestId": "crashed-dlg"}},
        ])
        t_wake = copilot._parse_event_epoch("2026-12-16T10:05:00Z")
        self.assertEqual(copilot.parse_events(sid, since=t_wake)["open_dialogs"], [])
        self.assertEqual(copilot.parse_events(sid)["open_dialogs"], [("permission", "crashed-dlg")])

        # Partial trailing line (no trailing newline) -> partial_tail=True, esc=False in typing_read.
        self.write_events(sid, [{"type": "session.start", "data": {"sessionId": sid}}],
                          trailing_raw='{"type":"assistant.turn_st')
        ev = copilot.parse_events(sid)
        self.assertTrue(ev["readable"] and ev["partial_tail"])
        real_find = copilot.find
        try:
            copilot.find = lambda name: ({"agent": "copilot", "agent_status": "idle", "pane_id": "w9:p1"}, None)
            self.assertEqual(copilot.typing_read("w-cop", 100.0, session_id=sid)[2], False)
        finally:
            copilot.find = real_find

        # Newline-terminated corrupt final line -> corrupt=True, NOT partial_tail!
        self.write_events(sid, [{"type": "session.start", "data": {"sessionId": sid}}],
                          trailing_raw='{"type":"bad\n')
        ev = copilot.parse_events(sid)
        self.assertFalse(ev["readable"])
        self.assertTrue(ev["corrupt"])
        self.assertFalse(ev["partial_tail"])

        # Earlier corrupt line -> unreadable
        p = copilot.events_path(sid)
        p.write_text('{"type":"session.start","data":{"sessionId":"' + sid + '"}}\n{corrupt\n{"type":"session.idle"}\n',
                     encoding="utf-8")
        ev = copilot.parse_events(sid)
        self.assertFalse(ev["readable"])
        self.assertTrue(ev["corrupt"])

    def test_typing_read_and_live_line(self):
        sid = "3fc23a65-c2db-4181-b601-bdbc062c5b77"
        self.write_events(sid, [
            {"type": "session.start", "data": {"sessionId": sid}},
            {"type": "session.usage_info", "data": {"currentTokens": 450000, "tokenLimit": 900000}},
        ])
        real_find = copilot.find
        try:
            # Settled idle
            copilot.find = lambda name: ({"agent": "copilot", "agent_status": "idle", "pane_id": "w9:p1",
                                          "interactive_ready": True}, None)
            self.assertEqual(copilot.typing_read("w-cop", 100.0, session_id=sid), (None, None, False, None))
            live, line = copilot.live_line("w-cop", session_id=sid)
            self.assertTrue(live)
            self.assertIn("context 450k (50%)", line)
            self.assertIn("past 400k", line)

            # Startup folder-trust dialog (launch_pending=True)
            copilot.find = lambda name: ({"agent": "copilot", "agent_status": "blocked", "pane_id": "w9:p1",
                                          "launch_pending": True}, None)
            kind, why, esc, word = copilot.typing_read("w-cop", 100.0, session_id=sid)
            self.assertEqual((kind, esc, word), ("no", False, copilot.WORD_DIALOG))
            self.assertIn("blocked during startup", why)

            # Open dialog in events.jsonl even when Herdr says done (fail-closed)
            self.write_events(sid, [
                {"type": "session.start", "data": {"sessionId": sid}},
                {"type": "user_input.requested", "data": {"requestId": "u1"}},
            ])
            copilot.find = lambda name: ({"agent": "copilot", "agent_status": "done", "pane_id": "w9:p1"}, None)
            kind, why, esc, word = copilot.typing_read("w-cop", 100.0, session_id=sid)
            self.assertEqual((kind, esc, word), ("no", True, copilot.WORD_DIALOG))
            self.assertIn("user_input", why)
            live, line = copilot.live_line("w-cop", session_id=sid)
            self.assertIn("A PERMISSION DIALOG IS OPEN", line)

            # Agent gone
            copilot.find = lambda name: ({}, None)
            self.assertEqual(copilot.typing_read("w-cop", 100.0, session_id=sid)[3], copilot.STOPPED)
        finally:
            copilot.find = real_find


FAKE_HERDR = r'''#!/usr/bin/env python3
"""Stand-in herdr for tests/test_copilot.py: handles worktree open/list, workspace close,
pane list/process-info/run, agent start/get/list/prompt/send-keys. Records every call."""
import json, os, pathlib, re, subprocess, sys

state_file = pathlib.Path(sys.argv[1])
args = sys.argv[2:]
st = json.loads(state_file.read_text(encoding="utf-8"))
st.setdefault("calls", []).append(args)
st.setdefault("agents", {})
st.setdefault("workspaces", {})
st.setdefault("prompts", [])
st.setdefault("keys", [])
st.setdefault("pane_runs", [])
st.setdefault("next_ws", 1)

def save():
    state_file.write_text(json.dumps(st, indent=1, sort_keys=True), encoding="utf-8")

def out(obj, code=0):
    save()
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.exit(code)

if st.get("fail_all"):
    out({"error": {"code": "server_unavailable", "message": "down"}}, 1)

if args[:2] == ["worktree", "list"]:
    wts = []
    for ws_id, w in st["workspaces"].items():
        if not w.get("closed"):
            wts.append({"path": w["path"], "open_workspace_id": ws_id, "is_linked_worktree": True})
    out({"result": {"worktrees": wts}})

if args[:2] == ["worktree", "open"]:
    path = args[args.index("--path") + 1]
    label = args[args.index("--label") + 1] if "--label" in args else "wt"
    ws_id = f"w{st['next_ws']}"
    st["next_ws"] += 1
    pane_id = f"{ws_id}:p1"
    st["workspaces"][ws_id] = {"path": os.path.realpath(path), "pane": pane_id, "label": label, "closed": False}
    out({"result": {
        "workspace": {"workspace_id": ws_id, "worktree": {"is_linked_worktree": True}},
        "root_pane": {"pane_id": pane_id},
    }})

if args[:2] == ["workspace", "close"]:
    ws_id = args[2]
    if ws_id in st["workspaces"]:
        st["workspaces"][ws_id]["closed"] = True
    out({"result": {"type": "ok"}})

if args[:2] == ["pane", "list"]:
    ws_id = args[args.index("--workspace") + 1]
    w = st["workspaces"].get(ws_id)
    panes = [{"pane_id": w["pane"]}] if w and not w.get("closed") else []
    out({"result": {"panes": panes}})

if args[:2] == ["pane", "process-info"]:
    pane = args[args.index("--pane") + 1]
    busy = any(a.get("pane_id") == pane for a in st["agents"].values())
    fg = [{"pid": 100, "argv": ["bash"]}] + ([{"pid": 200, "argv": ["copilot"]}] if busy else [])
    out({"result": {"process_info": {"pane_id": pane, "shell_pid": 100, "foreground_processes": fg}}})

if args[:2] == ["pane", "run"]:
    pane, line = args[2], args[3]
    st["pane_runs"].append({"pane": pane, "line": line})
    m = re.search(r": > (\S+)$", line)
    if m:
        marker = m.group(1).strip("'\"")
        pathlib.Path(marker).parent.mkdir(parents=True, exist_ok=True)
        pathlib.Path(marker).write_text("", encoding="utf-8")
    out({"result": {"type": "ok"}})

if args[:2] == ["agent", "list"]:
    out({"result": {"agents": list(st["agents"].values())}})

if args[:2] == ["agent", "get"]:
    name = args[2]
    if name in st["agents"]:
        out({"result": {"agent": st["agents"][name]}})
    out({"error": {"code": "agent_not_found", "message": f"agent target {name} not found"}}, 1)

if args[:2] == ["agent", "start"]:
    name = args[2]
    kind = args[args.index("--kind") + 1]
    pane = args[args.index("--pane") + 1]
    cli_args = args[args.index("--") + 1:] if "--" in args else []
    if st.get("start_fail"):
        out({"error": {"code": st["start_fail"], "message": "blocked during startup"}}, 1)
    st["agents"][name] = {
        "name": name, "agent": kind, "pane_id": pane,
        "agent_status": st.get("start_status", "idle"),
        "interactive_ready": True, "cli_args": cli_args,
    }
    if kind == "copilot" and "--session-id" in cli_args:
        sid = cli_args[cli_args.index("--session-id") + 1]
        cophome = os.environ.get("BOARD_COPILOT_HOME") or os.environ.get("COPILOT_HOME")
        if cophome:
            evp = pathlib.Path(cophome) / "session-state" / sid / "events.jsonl"
            evp.parent.mkdir(parents=True, exist_ok=True)
            evp.write_text(json.dumps({"type": "session.start", "data": {"sessionId": sid}}) + "\n", encoding="utf-8")
    out({"result": {"agent": st["agents"][name], "type": "agent_started"}})

if args[:2] == ["agent", "prompt"]:
    name, text = args[2], args[3]
    st["prompts"].append({"name": name, "text": text})
    if text.strip() == "/exit":
        st["agents"].pop(name, None)
    elif not st.get("no_hook_ack") and not text.startswith("/rename "):
        astate = os.environ.get("BOARD_AGY_STATE")
        if astate:
            agent_kind = st["agents"].get(name, {}).get("agent")
            if agent_kind == "copilot":
                hj = pathlib.Path(astate) / "copilot-plugins" / name / "hooks" / "hooks.json"
                if hj.is_file():
                    try:
                        hdata = json.loads(hj.read_text(encoding="utf-8"))
                        hcmd = hdata["hooks"]["userPromptSubmitted"][0]["bash"]
                        ev = {"sessionId": st["agents"].get(name, {}).get("session_id", ""), "prompt": text}
                        hr = subprocess.run(["/bin/sh", "-c", hcmd],
                                            input=json.dumps(ev).encode("utf-8"),
                                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                        hout = json.loads(hr.stdout.decode("utf-8", "replace") or "{}")
                        st.setdefault("hook_outputs", []).append({"name": name, "event": "userPromptSubmitted", "out": hout})
                    except Exception:
                        pass
            elif agent_kind == "agy":
                hj = pathlib.Path(astate) / "agy-hooks" / name / ".agents" / "hooks.json"
                if hj.is_file():
                    try:
                        hdata = json.loads(hj.read_text(encoding="utf-8"))
                        hcmd = hdata["kit-mailbox"]["PreInvocation"][0]["command"]
                        ev = {"hookEventName": "PreInvocation", "invocationNum": 0}
                        hr = subprocess.run(["/bin/sh", "-c", hcmd],
                                            input=json.dumps(ev).encode("utf-8"),
                                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                        hout = json.loads(hr.stdout.decode("utf-8", "replace") or "{}")
                        st.setdefault("hook_outputs", []).append({"name": name, "event": "PreInvocation", "out": hout})
                    except Exception:
                        pass
    out({"result": {"type": "agent_prompted"}})

if args[:2] == ["agent", "send-keys"]:
    name, key = args[2], args[3]
    st["keys"].append({"name": name, "key": key})
    if key == "esc" and name in st["agents"]:
        st["agents"][name]["agent_status"] = "done"
        sid = st.get("esc_abort_sid")
        cophome = os.environ.get("BOARD_COPILOT_HOME") or os.environ.get("COPILOT_HOME")
        if sid and cophome:
            evp = pathlib.Path(cophome) / "session-state" / sid / "events.jsonl"
            if evp.exists():
                with open(str(evp), "a", encoding="utf-8") as f:
                    f.write(json.dumps({"type": "abort", "data": {}}) + "\n")
                    f.write(json.dumps({"type": "assistant.turn_end", "data": {"turnId": "0"}}) + "\n")
                    f.write(json.dumps({"type": "session.usage_checkpoint", "data": {"totalNanoAiu": 1000}}) + "\n")
    out({"result": {"type": "ok"}})

out({"error": {"code": "unknown_cmd", "message": " ".join(args)}}, 1)
'''


BOARD_MD = """# Orchestrator board

## Waiting on owner

| # | Session | Issue / PR | Question | Options / recommendation |
|---|---|---|---|---|

## Active

| Session | Kind | Model / effort | Worktree / branch | Issues / PRs | Handoff | State | Waits on | In contact with | Jobs (ID, output) | Next action | Session id | PRs owned |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `alpha-1-cop` | code | copilot gpt-6.2-sol high | `.claude/worktrees/alpha-1-cop` | #1 | — | running | — | — | — | work | — | — |
| `alpha-2-cop` | code | copilot gpt-6-luna low | `.claude/worktrees/alpha-2-cop` | #2 | — | running | — | — | — | work | — | — |
| `alpha-3-agy` | code | agy gemini-4-neon high | `.claude/worktrees/alpha-3-agy` | #3 | — | running | — | — | — | work | — | — |
| `alpha-4-cld` | code | Opus / medium | `.claude/worktrees/alpha-4-cld` | #4 | — | running | — | — | — | work | — | — |

## Watching

| Item | Condition | Action | Added |
|---|---|---|---|
"""


@NEEDS_UTF8
class CopilotBoardCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = pathlib.Path(self.tmp.name).resolve()
        self.remote = self.root / "alpha.git"
        self.checkout = self.root / "alpha"
        self.state = self.root / "state"
        self.handoffs = self.root / "handoffs"
        self.agystate = self.root / "agystate"
        self.cophome = self.root / "cophome"
        self.stubbin = self.root / "bin"
        for d in (self.state / "inbox", self.handoffs / "active", self.handoffs / "archive",
                  self.agystate, self.cophome, self.stubbin):
            d.mkdir(parents=True)
        # Stub copilot & gh first on PATH so zero real binaries run.
        for name in ("copilot", "gh", "claude"):
            p = self.stubbin / name
            p.write_text("#!/bin/sh\necho '[]'\n", encoding="utf-8")
            p.chmod(0o755)
        git(self.root, "init", "--bare", "-b", "main", str(self.remote))
        git(self.root, "init", "-b", "main", str(self.checkout))
        git(self.checkout, "config", "user.name", "Test")
        git(self.checkout, "config", "user.email", "test@example.com")
        (self.checkout / "README.md").write_text("# alpha\n", encoding="utf-8")
        git(self.checkout, "add", "README.md")
        git(self.checkout, "commit", "-q", "-m", "init")
        git(self.checkout, "remote", "add", "origin", str(self.remote))
        git(self.checkout, "push", "-q", "-u", "origin", "main")
        git(self.checkout, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")

        (self.state / "BOARD.md").write_text(BOARD_MD, encoding="utf-8")
        (self.state / "LOCAL.md").write_text(
            f"# Local\n\n- Owner: Tester\n- Main checkout: `{self.checkout}`\n"
            f"- Handoffs folder: `{self.handoffs}`\n- copilot workers: on\n- agy workers: on\n",
            encoding="utf-8",
        )
        (self.state / "ADDRESS").write_text("uds:/run/orc.sock\n", encoding="utf-8")
        git(self.state, "init", "-q")
        git(self.state, "config", "user.name", "Test")
        git(self.state, "config", "user.email", "test@example.com")
        git(self.state, "add", "BOARD.md", "LOCAL.md", "ADDRESS")
        git(self.state, "commit", "-q", "-m", "init")

        self.brief = self.root / "brief.md"
        self.brief.write_text("# Brief: alpha-1-cop\n\nTest brief.\n", encoding="utf-8")
        self.hst = self.root / "herdr_state.json"
        self.hst.write_text("{}", encoding="utf-8")
        self.fake_herdr = self.root / "fake_herdr.py"
        self.fake_herdr.write_text(FAKE_HERDR, encoding="utf-8")
        self.fake_herdr.chmod(0o755)
        self.fake_proc = self.root / "proc"
        self.fake_proc.mkdir()

        base_env = {k: v for k, v in os.environ.items()
                    if not (k.startswith(("CLAUDE_CODE_", "ANTIGRAVITY_", "BOARD_", "COPILOT_"))
                            or k in ("CLAUDECODE", "CLAUDE_CONFIG_DIR", "HERDR_BIN_PATH"))}
        base_env["PATH"] = f"{self.stubbin}:{base_env.get('PATH', '/usr/bin:/bin')}"
        base_env.update(
            BOARD_HERDR=f"{sys.executable} {self.fake_herdr} {self.hst}",
            BOARD_AGY_STATE=str(self.agystate),
            BOARD_COPILOT_HOME=str(self.cophome),
            BOARD_PROC=str(self.fake_proc),
            BOARD_CLAUDE=str(self.stubbin / "claude"),
            BOARD_GH=str(self.stubbin / "gh"),
            BOARD_POLL="0.01",
            BOARD_MAILBOX_IDLE_GRACE="0.01",
            BOARD_MAILBOX_ACK_WAIT="0.5",
            HERDR_ENV="1",
        )
        self.env = base_env

    def tearDown(self):
        self.tmp.cleanup()

    def hs(self):
        return json.loads(self.hst.read_text(encoding="utf-8"))

    def set_hs(self, data):
        self.hst.write_text(json.dumps(data, indent=1), encoding="utf-8")

    def run_board(self, *args, env=None, ok=True):
        e = dict(self.env)
        if env:
            e.update(env)
        r = subprocess.run([sys.executable, str(KIT / "board.py"), "--board", str(self.state / "BOARD.md"), *args],
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                           universal_newlines=True, env=e)
        if ok:
            self.assertEqual(r.returncode, 0, f"args={args}\nSTDOUT:\n{r.stdout}\nSTDERR:\n{r.stderr}")
        return r

    def launch_cop(self, name="alpha-1-cop", *extra, ok=True):
        return self.run_board("launch", name, "--agent", "copilot", "-w",
                              "--brief", str(self.brief), "--wait", "5", *extra, ok=ok)


class TestCopilotBoard(CopilotBoardCase):
    def test_switch_off_refuses_launch_and_tags_alive_resume_sweep(self):
        local = self.state / "LOCAL.md"
        local.write_text(local.read_text(encoding="utf-8").replace("- copilot workers: on\n", ""), encoding="utf-8")
        git(self.state, "commit", "-qam", "copilot off")
        r = self.launch_cop(ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("copilot workers are off", r.stderr)
        out = self.run_board("alive").stdout
        self.assertIn("alpha-1-cop [copilot]", out)
        self.assertIn("unknown (no session id in the row)", out)
        out_r = self.run_board("resume").stdout
        self.assertIn("alpha-1-cop [copilot]: not woken: not built yet for copilot", out_r)

    def test_refusals_start_seat_missing_model_claude_opts_and_name_suffix(self):
        # Orchestrator seat is not supported for copilot.
        r = self.run_board("start", "--agent", "copilot", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("claude or agy", r.stderr)
        # Claude-only flags refused.
        r = self.launch_cop("alpha-1-cop", "--model", "gpt-6-luna", ok=False)
        self.assertIn("Claude options; a copilot worker's model", r.stderr)
        # Bare copilot with no model refused.
        self.run_board("row", "alpha-1-cop", "model=copilot")
        r = self.launch_cop("alpha-1-cop", ok=False)
        self.assertIn("no model after the vendor word 'copilot'", r.stderr)
        self.run_board("row", "alpha-1-cop", "model=copilot gpt-6.2-sol high")
        # - vendor in names: on enforces -cop suffix.
        local = self.state / "LOCAL.md"
        local.write_text(local.read_text(encoding="utf-8") + "- vendor in names: on\n", encoding="utf-8")
        git(self.state, "commit", "-qam", "vendor in names")
        r = self.run_board("launch", "alpha-bad", "--row", "alpha-1-cop", "--agent", "copilot",
                           "-w", "--brief", str(self.brief), "--dry-run", ok=False)
        self.assertIn("does not end in -cop", r.stderr)

    def test_dry_run_and_full_launch_alive_context_send_stop_wake_retire(self):
        dry = self.launch_cop("alpha-1-cop", "--dry-run").stdout
        self.assertIn("dry run, nothing started", dry)
        self.assertIn(".copilot-kit/", dry)
        self.assertIn("preToolUse guard plugin", dry)
        self.assertIn("--kind copilot", dry)
        self.assertIn("--allow-all-tools", dry)
        self.assertIn("--deny-tool 'shell(herdr)'", dry)
        self.assertIn("--sync-session=off", dry)
        self.assertIn("COPILOT_AUTO_UPDATE=false COPILOT_BACKGROUND_COMPACTION_THRESHOLD=0.95", dry)
        self.assertIn(f"BOARD_REVIEW_STATE={self.state.resolve()}", dry)
        self.assertIn("BOARD_REVIEW_ROW=alpha-1-cop", dry)
        self.assertNotIn("COPILOT_ALLOW_ALL=true", dry)

        # Full launch
        out = self.launch_cop("alpha-1-cop").stdout
        self.assertIn("launched alpha-1-cop: copilot session ", out)
        rec = json.loads((self.agystate / "alpha-1-cop.json").read_text(encoding="utf-8"))
        sid = rec["session_id"]
        self.assertEqual(rec["vendor"], "copilot")
        self.assertTrue(rec["started"])
        wt = pathlib.Path(rec["worktree"])
        self.assertTrue((wt / ".copilot-kit" / "BRIEF.md").is_file())
        self.assertTrue((wt / ".copilot-kit" / "WORKER.md").is_file())
        self.assertIn(".copilot-kit/report", (wt / ".copilot-kit" / "WORKER.md").read_text(encoding="utf-8"))
        rconf = json.loads((wt / ".copilot-kit" / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(rconf["vendor"], "copilot")
        pdir = self.agystate / "copilot-plugins" / "alpha-1-cop"
        self.assertTrue((pdir / "plugin.json").is_file())
        self.assertTrue((pdir / "hooks" / "hooks.json").is_file())
        prompts = self.hs()["prompts"]
        self.assertEqual(prompts[0], {"name": "alpha-1-cop", "text": "/rename alpha-1-cop"})
        self.assertIn(".copilot-kit/WORKER.md", prompts[1]["text"])

        # Add usage record to events.jsonl -> alive and context read it.
        evp = self.cophome / "session-state" / sid / "events.jsonl"
        with open(str(evp), "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "session.usage_info",
                                "data": {"currentTokens": 450000, "tokenLimit": 900000}}) + "\n")
        alive_out = self.run_board("alive").stdout
        self.assertIn("alpha-1-cop [copilot]  live  herdr w1:p1  state idle  context 450k (50%)  past 400k", alive_out)
        ctx_out = self.run_board("context").stdout
        self.assertIn("alpha-1-cop", ctx_out)
        self.assertIn("450,000", ctx_out)
        self.assertIn("50% of its window", ctx_out)
        acct_out = self.run_board("account").stdout
        self.assertIn("alpha-1-cop [copilot]  live in Herdr; no Claude account", acct_out)
        res_out = self.run_board("resume").stdout
        self.assertIn("alpha-1-cop [copilot]: live in Herdr; not woken", res_out)
        # Outside Herdr: unread grouped by copilot
        off_herdr = dict(self.env, HERDR_ENV="0")
        sweep_off = self.run_board("sweep", env=off_herdr).stdout
        self.assertIn("not read outside Herdr (copilot): alpha-1-cop [copilot]", sweep_off)

        # Send when settled succeeds via mailbox (fixed idle nudge only; hook injects body).
        sent = self.run_board("send", "alpha-1-cop", "Check tests.", "--wait", "5").stdout
        self.assertIn("sent to alpha-1-cop via mailbox (mailbox_idle_nudge, userPromptSubmitted", sent)
        self.assertEqual(self.hs()["prompts"][-1]["text"], copilot.MAILBOX_IDLE_NUDGE)
        self.assertIn("[ORCHESTRATOR MAILBOX |", self.hs()["hook_outputs"][-1]["out"]["additionalContext"])
        self.assertIn("Check tests.", self.hs()["hook_outputs"][-1]["out"]["additionalContext"])

        # Open permission dialog in events.jsonl -> send queues (exit 0, zero typing!), stop --interrupt refuses!
        with open(str(evp), "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "permission.requested", "data": {"requestId": "dlg-1"}}) + "\n")
        self.assertIn("A PERMISSION DIALOG IS OPEN", self.run_board("alive").stdout)
        n_prompts_dlg = len(self.hs()["prompts"])
        r_send = self.run_board("send", "alpha-1-cop", "Should queue", "--wait", "2")
        self.assertIn("queued in mailbox for alpha-1-cop (unread, permission_dialog", r_send.stdout)
        self.assertEqual(len(self.hs()["prompts"]), n_prompts_dlg)
        r_stop_int = self.run_board("stop", "alpha-1-cop", "--interrupt", "--wait", "2", ok=False)
        self.assertNotEqual(r_stop_int.returncode, 0)
        self.assertIn("no Esc was sent", r_stop_int.stderr)
        self.assertEqual(self.hs()["keys"], [])

        # Clear dialog, simulate active turn -> plain stop refuses, stop --interrupt sends Esc then /exit!
        with open(str(evp), "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "permission.completed", "data": {"requestId": "dlg-1"}}) + "\n")
            f.write(json.dumps({"type": "assistant.turn_start", "data": {"turnId": "0"}}) + "\n")
        hst_cur = self.hs()
        hst_cur["agents"]["alpha-1-cop"]["agent_status"] = "working"
        hst_cur["esc_abort_sid"] = sid
        self.set_hs(hst_cur)
        r_stop = self.run_board("stop", "alpha-1-cop", "--wait", "2", ok=False)
        self.assertNotEqual(r_stop.returncode, 0)
        self.assertIn("stop --interrupt", r_stop.stderr)
        stop_out = self.run_board("stop", "alpha-1-cop", "--interrupt", "--wait", "5").stdout
        self.assertIn("alpha-1-cop: stopped", stop_out)
        self.assertIn(f"session {sid}", stop_out)
        self.assertEqual(self.hs()["keys"], [{"name": "alpha-1-cop", "key": "esc"}])
        self.assertEqual(self.hs()["prompts"][-1]["text"], "/exit")

        # Wake dry-run and full wake with --resume <sid> and optional allow-all / sync-session!
        local = self.state / "LOCAL.md"
        local.write_text(local.read_text(encoding="utf-8")
                         + "- copilot allow all: on\n- copilot sync session: on\n", encoding="utf-8")
        git(self.state, "commit", "-qam", "copilot opts")
        wdry = self.run_board("wake", "alpha-1-cop", "--dry-run").stdout
        self.assertIn(f"--resume {sid}", wdry)
        self.assertIn("COPILOT_ALLOW_ALL=true", wdry)
        self.assertIn(f"BOARD_REVIEW_STATE={self.state.resolve()}", wdry)
        self.assertIn("BOARD_REVIEW_ROW=alpha-1-cop", wdry)
        self.assertIn("--sync-session=on", wdry)
        wout = self.run_board("wake", "alpha-1-cop", "--wait", "5").stdout
        self.assertIn("alpha-1-cop: woken in pane", wout)
        self.assertIn("--resume", self.hs()["agents"]["alpha-1-cop"]["cli_args"])
        # Wake while live is a no-op.
        self.assertIn("live in Herdr", self.run_board("wake", "alpha-1-cop").stdout)

        # Retire refused while live; succeeds once stopped with --close-workspace!
        dest = self.root / "retired"
        dest.mkdir()
        r_ret = self.run_board("retire", "alpha-1-cop", "--to", str(dest), ok=False)
        self.assertIn("copilot worker alpha-1-cop is live in Herdr", r_ret.stderr)
        # Even when `- copilot workers: on` is turned off in LOCAL.md, retire refuses outside Herdr
        # and while live inside Herdr rather than removing a live worker's worktree.
        git(wt, "push", "-q", "origin", "HEAD")
        local_before = (self.state / "LOCAL.md").read_text(encoding="utf-8")
        (self.state / "LOCAL.md").write_text(local_before.replace("- copilot workers: on\n", ""), encoding="utf-8")
        git(self.state, "commit", "-qam", "copilot off")
        r_off_out = self.run_board("retire", "alpha-1-cop", "--to", str(dest), ok=False,
                                   env=dict(self.env, HERDR_ENV=""))
        self.assertIn("copilot worker alpha-1-cop is not known to be stopped: run this inside Herdr",
                      r_off_out.stderr)
        self.assertTrue(wt.exists())
        r_off_live = self.run_board("retire", "alpha-1-cop", "--to", str(dest), ok=False)
        self.assertIn("copilot worker alpha-1-cop is live in Herdr", r_off_live.stderr)
        self.assertIn("/exit", r_off_live.stderr)
        (self.state / "LOCAL.md").write_text(local_before, encoding="utf-8")
        git(self.state, "commit", "-qam", "copilot on")
        self.run_board("stop", "alpha-1-cop", "--wait", "5")
        ret_dry = self.run_board("retire", "alpha-1-cop", "--to", str(dest),
                                 "--close-workspace", "--dry-run").stdout
        self.assertIn("remove its copilot launch record and guard plugin", ret_dry)
        self.assertNotIn("claude rm", ret_dry)
        ret_out = self.run_board("retire", "alpha-1-cop", "--to", str(dest), "--close-workspace").stdout
        self.assertIn("Retired alpha-1-cop:", ret_out)
        self.assertFalse((self.agystate / "alpha-1-cop.json").exists())
        self.assertFalse((pdir / "plugin.json").exists())
        self.assertFalse(wt.exists())


class TestCopilotPeerMessaging(CopilotBoardCase):
    def test_report_and_peer_messages_across_copilot_agy_and_claude(self):
        # Launch alpha-1-cop and alpha-2-cop, plus stage alpha-3-agy and alpha-4-cld worktrees.
        self.launch_cop("alpha-1-cop")
        self.launch_cop("alpha-2-cop")
        wt1 = self.checkout / ".claude" / "worktrees" / "alpha-1-cop"
        wt2 = self.checkout / ".claude" / "worktrees" / "alpha-2-cop"
        wt3 = self.checkout / ".claude" / "worktrees" / "alpha-3-agy"
        wt4 = self.checkout / ".claude" / "worktrees" / "alpha-4-cld"
        git(self.checkout, "worktree", "add", "-q", "-b", "wt-3", str(wt3), "main")
        git(self.checkout, "worktree", "add", "-q", "-b", "wt-4", str(wt4), "main")
        # Register fake live agy worker for alpha-3-agy with fresh idle status file.
        t0 = time.time() - 5
        (self.agystate / "alpha-3-agy.json").write_text(json.dumps({
            "name": "alpha-3-agy", "vendor": "agy", "worktree": str(wt3.resolve()), "started_at": t0,
        }), encoding="utf-8")
        (self.agystate / "alpha-3-agy.status.json").write_text(json.dumps({
            "agent_state": "idle", "tool_confirmation_pending": False, "written_at": time.time(),
        }), encoding="utf-8")
        hst = self.hs()
        hst["agents"]["alpha-3-agy"] = {"name": "alpha-3-agy", "agent": "agy", "pane_id": "w9:p1",
                                        "agent_status": "idle"}
        self.set_hs(hst)

        def run_rep(script, cwd, *args, ok=True):
            r = subprocess.run([sys.executable, str(script), *args], cwd=str(cwd),
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                               universal_newlines=True, env=self.env)
            if ok:
                self.assertEqual(r.returncode, 0, f"args={args}\nOUT:{r.stdout}\nERR:{r.stderr}")
            return r

        # 1. Plain UPDATE + DONE reports from alpha-1-cop via staged .copilot-kit/report
        out_u = run_rep(wt1 / ".copilot-kit" / "report", wt1, "UPDATE", "alpha-1-cop has read its brief").stdout
        self.assertIn("INBOX_alpha-1-cop.md", out_u)
        out_d = run_rep(wt1 / ".copilot-kit" / "report", wt1, "DONE", "Work finished cleanly.").stdout
        self.assertIn("notice queued", out_d)
        sends = list((self.agystate / "sends").glob("*.json"))
        self.assertTrue(any("copilot worker alpha-1-cop reported DONE" in p.read_text(encoding="utf-8")
                            for p in sends), sends)

        # 2. copilot -> copilot (hook-enabled: idle nudge + mailbox hook delivery)
        out_cc = run_rep(wt1 / ".copilot-kit" / "report", wt1, "--to", "alpha-2-cop", "Hello copilot peer").stdout
        self.assertIn("delivered to alpha-2-cop via mailbox hook", out_cc)
        msgs2 = list((wt2 / ".copilot-kit" / "messages").glob("*_alpha-1-cop_*.md"))
        self.assertEqual(len(msgs2), 1)
        self.assertEqual(self.hs()["prompts"][-1]["text"], copilot.MAILBOX_PEER_NUDGE)
        self.assertIn("[PEER WORKER NOTICE from alpha-1-cop | NOT A GO-AHEAD",
                      self.hs()["hook_outputs"][-1]["out"]["additionalContext"])

        # 3. copilot -> agy (legacy record without mailbox_hook: falls back to legacy notice typed)
        out_ca = run_rep(wt1 / ".copilot-kit" / "report", wt1, "--to", "alpha-3-agy", "Hello agy peer").stdout
        self.assertIn("notice typed into alpha-3-agy's session", out_ca)
        msgs3 = list((wt3 / ".agy-kit" / "messages").glob("*_alpha-1-cop_*.md"))
        self.assertEqual(len(msgs3), 1)
        self.assertIn(".agy-kit/messages/", self.hs()["prompts"][-1]["text"])

        # 4. copilot -> claude (never types, writes .kit-messages/)
        n_prompts_before = len(self.hs()["prompts"])
        out_cl = run_rep(wt1 / ".copilot-kit" / "report", wt1, "--to", "alpha-4-cld", "Hello claude peer").stdout
        self.assertIn("notice not typed (Claude worker)", out_cl)
        self.assertEqual(len(self.hs()["prompts"]), n_prompts_before)
        msgs4 = list((wt4 / ".kit-messages").glob("*_alpha-1-cop_*.md"))
        self.assertEqual(len(msgs4), 1)

        # 5. claude (--as) -> copilot (hook-enabled)
        out_lc = run_rep(KIT / "bin" / "agy-report", wt4, "--as", "alpha-4-cld",
                         "--address", str(self.state / "ADDRESS"), "--to", "alpha-1-cop", "From claude").stdout
        self.assertIn("delivered to alpha-1-cop via mailbox hook", out_lc)
        msgs1 = list((wt1 / ".copilot-kit" / "messages").glob("*_alpha-4-cld_*.md"))
        self.assertEqual(len(msgs1), 1)
        self.assertEqual(self.hs()["prompts"][-1]["text"], copilot.MAILBOX_PEER_NUDGE)

        # 6. copilot worker using --as is refused cleanly.
        r_ref = run_rep(KIT / "bin" / "agy-report", wt1, "--as", "alpha-1-cop",
                        "--address", str(self.state / "ADDRESS"), "--to", "alpha-2-cop", "x", ok=False)
        self.assertEqual(r_ref.returncode, 2)
        self.assertIn("python3 .copilot-kit/report --to", r_ref.stderr)

        # 7. copilot -> copilot with open dialog in recipient events.jsonl queues (zero typing!).
        rec2 = json.loads((self.agystate / "alpha-2-cop.json").read_text(encoding="utf-8"))
        ev2 = self.cophome / "session-state" / rec2["session_id"] / "events.jsonl"
        with open(str(ev2), "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "permission.requested", "data": {"requestId": "peer-dlg"}}) + "\n")
        n_before = len(self.hs()["prompts"])
        out_dlg = run_rep(wt1 / ".copilot-kit" / "report", wt1, "--to", "alpha-2-cop", "Dialog test msg").stdout
        self.assertIn("queued for alpha-2-cop's mailbox hook (dialog)", out_dlg)
        self.assertEqual(len(self.hs()["prompts"]), n_before)

    def test_worktree_exclusivity_done_and_here_notify(self):
        self.launch_cop("alpha-1-cop")
        wt1 = self.checkout / ".claude" / "worktrees" / "alpha-1-cop"
        # Another row (agy or copilot) trying to launch into alpha-1-cop's worktree is refused.
        r_dup = self.run_board("launch", "alpha-2-cop", "--agent", "copilot", "--in", str(wt1),
                               "--brief", str(self.brief), "--dry-run", ok=False)
        self.assertNotEqual(r_dup.returncode, 0)
        self.assertIn("worktree of alpha-1-cop's copilot worker", r_dup.stderr)
        # board.py done refuses while live; once stopped and worktree removed, forgets record & plugin.
        r_done = self.run_board("done", "alpha-1-cop", "#1", "finished", ok=False)
        self.assertIn("copilot worker alpha-1-cop is live in Herdr", r_done.stderr)
        # board.py here --notify mentions active copilot rows.
        here_env = dict(self.env, CLAUDE_CODE_MESSAGING_SOCKET="/tmp/test-orc.sock")
        here_out = self.run_board("here", "--notify", env=here_env).stdout
        self.assertIn("Active copilot row(s)", here_out)
        self.assertIn(".copilot-kit/report", here_out)
        # Stop, remove worktree, and run done -> cleans record and guard plugin.
        self.run_board("stop", "alpha-1-cop", "--wait", "5")
        git(self.checkout, "worktree", "remove", "--force", str(wt1))
        self.run_board("done", "alpha-1-cop", "#1", "finished")
        self.assertFalse((self.agystate / "alpha-1-cop.json").exists())
        self.assertFalse((self.agystate / "copilot-plugins" / "alpha-1-cop" / "plugin.json").exists())

    def test_replacement_launch_masks_old_session_id_and_wake_rejects_wrong_vendor_record(self):
        self.launch_cop("alpha-1-cop")
        rec1 = json.loads((self.agystate / "alpha-1-cop.json").read_text(encoding="utf-8"))
        old_sid = rec1["session_id"]
        self.run_board("stop", "alpha-1-cop", "--wait", "5")
        # Simulate a second launch into the SAME worktree where start fails after writing the new record
        # (so BOARD.md still holds old_sid while rec holds new_sid and earlier_conversation=old_sid).
        hst = self.hs()
        hst["start_fail"] = "agent_not_ready"
        self.set_hs(hst)
        r = self.launch_cop("alpha-1-cop", ok=False)
        self.assertNotEqual(r.returncode, 0)
        rec2 = json.loads((self.agystate / "alpha-1-cop.json").read_text(encoding="utf-8"))
        self.assertEqual(rec2["earlier_conversation"], old_sid)
        self.assertNotEqual(rec2["session_id"], old_sid)
        # board.peer() must resolve to the new session_id, never the masked old_sid!
        sys.path.insert(0, str(KIT))
        import board as board_mod
        with mock.patch.dict(os.environ, {"BOARD_AGY_STATE": str(self.agystate)}):
            wt2 = self.checkout / ".claude" / "worktrees" / "alpha-2-cop"
            wt2.mkdir(parents=True, exist_ok=True)
            p = board_mod.peer(str(self.state / "BOARD.md"), "alpha-2-cop", "alpha-1-cop", str(wt2))
            self.assertEqual(p["session"], rec2["session_id"])
        # Wake refuses when launch record's vendor mismatches the row's Model cell.
        (self.agystate / "alpha-1-cop.json").write_text(json.dumps(dict(rec2, vendor="agy")), encoding="utf-8")
        hst["start_fail"] = None
        self.set_hs(hst)
        rw = self.run_board("wake", "alpha-1-cop", ok=False)
        self.assertIn("is for agy, but the row's Model cell names copilot", rw.stderr)

    def test_stop_interrupt_does_not_drop_old_timestamped_turn_and_await_settled(self):
        # Regression: advancing `since` to `esc_at` dropped timestamped events >2s old so an ignored Esc
        # would let `ready()` return True and type `/exit` into a still-active turn.
        self.launch_cop("alpha-1-cop")
        rec = json.loads((self.agystate / "alpha-1-cop.json").read_text(encoding="utf-8"))
        sid = rec["session_id"]
        # Backdate launch record and write an ISO-8601 timestamped active turn started 10s ago.
        t_start = time.time() - 12.0
        t_turn = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 10.0))
        rec["started_at"] = t_start
        (self.agystate / "alpha-1-cop.json").write_text(json.dumps(rec), encoding="utf-8")
        evp = self.cophome / "session-state" / sid / "events.jsonl"
        with open(str(evp), "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "session.start", "timestamp": t_turn, "data": {"sessionId": sid}}) + "\n")
            f.write(json.dumps({"type": "user.message", "timestamp": t_turn, "data": {"content": "work"}}) + "\n")
            f.write(json.dumps({"type": "assistant.turn_start", "timestamp": t_turn, "data": {"turnId": "0"}}) + "\n")
        # Herdr says "done" (as if PTY flickered) and Esc is IGNORED (esc_abort_sid is None).
        hst = self.hs()
        hst["agents"]["alpha-1-cop"]["agent_status"] = "done"
        hst["esc_abort_sid"] = None
        self.set_hs(hst)
        n_prompts = len(self.hs()["prompts"])
        r = self.run_board("stop", "alpha-1-cop", "--interrupt", "--wait", "1", ok=False)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("interrupted (Esc), but /exit could not be typed", r.stderr)
        self.assertEqual(len(self.hs()["prompts"]), n_prompts)  # /exit was NOT typed!

        # await_copilot_events(require_settled=True) waits on a pre-existing unsettled events.jsonl
        # and reports "before events.jsonl settled" if the agent disappears.
        sys.path.insert(0, str(KIT))
        import board as board_mod
        with mock.patch.dict(os.environ, {"BOARD_AGY_STATE": str(self.agystate),
                                          "BOARD_COPILOT_HOME": str(self.cophome)}), \
             mock.patch.object(copilot, "find", return_value=({"agent": "copilot", "agent_status": "done",
                                                               "pane_id": "w1:p1"}, None)):
            with self.assertRaises(SystemExit) as cm:
                board_mod.await_copilot_events("alpha-1-cop", sid, "w1:p1", 0.2, "wake",
                                               started_at=t_start, require_settled=True)
            self.assertIn("did not settle", str(cm.exception))
        with mock.patch.dict(os.environ, {"BOARD_AGY_STATE": str(self.agystate),
                                          "BOARD_COPILOT_HOME": str(self.cophome)}), \
             mock.patch.object(copilot, "find", return_value=({}, None)):
            with self.assertRaises(SystemExit) as cm2:
                board_mod.await_copilot_events("alpha-1-cop", sid, "w1:p1", 0.2, "wake",
                                               started_at=t_start, require_settled=True)
            self.assertIn("before events.jsonl settled", str(cm2.exception))

    def test_copilot_shell_line_always_unsets_allow_all_when_off(self):
        self.run_board("row", "alpha-clean-cop", "kind=issue-bound", "model=copilot gpt-6.2-sol high",
                       "worktree=`.claude/worktrees/alpha-clean-cop`; `worktree-alpha-clean-cop`", "state=running")
        dry = self.launch_cop("alpha-clean-cop", "--dry-run").stdout
        self.assertIn("unset COPILOT_ALLOW_ALL", dry)
        self.assertNotIn("COPILOT_ALLOW_ALL=true", dry)


    def test_unset_allow_all_and_refuse_tracked_staging_before_writing(self):
        self.run_board("row", "alpha-clean-cop", "kind=issue-bound", "model=copilot gpt-6.2-sol high",
                       "worktree=`.claude/worktrees/alpha-clean-cop`; `worktree-alpha-clean-cop`", "state=running")
        dry = self.launch_cop("alpha-clean-cop", "--dry-run").stdout
        self.assertIn("unset COPILOT_ALLOW_ALL", dry)
        self.assertNotIn("COPILOT_ALLOW_ALL=true", dry)

        # If `.copilot-kit/report.json` is tracked in git, launch refuses before overwriting it.
        wt_tr = self.checkout / ".claude" / "worktrees" / "alpha-tr-cop"
        git(self.checkout, "worktree", "add", "-q", "-b", "worktree-alpha-tr-cop", str(wt_tr))
        tracked_cfg = wt_tr / ".copilot-kit" / "report.json"
        tracked_cfg.parent.mkdir(parents=True, exist_ok=True)
        tracked_cfg.write_text('{"tracked": true}\n', encoding="utf-8")
        git(wt_tr, "add", "-f", ".copilot-kit/report.json")
        git(wt_tr, "commit", "-qm", "track report.json")
        self.run_board("row", "alpha-tr-cop", "kind=issue-bound", "model=copilot gpt-6.2-sol high",
                       "worktree=`.claude/worktrees/alpha-tr-cop`; `worktree-alpha-tr-cop`", "state=running")
        r = self.run_board("launch", "alpha-tr-cop", "--agent", "copilot", "--in", str(wt_tr),
                           "--brief", str(self.brief), "--wait", "2", ok=False)
        self.assertIn("tracked by git", r.stderr)
        self.assertEqual(tracked_cfg.read_text(encoding="utf-8"), '{"tracked": true}\n')
        self.assertFalse((wt_tr / ".copilot-kit" / "BRIEF.md").exists())


if __name__ == "__main__":
    unittest.main()
