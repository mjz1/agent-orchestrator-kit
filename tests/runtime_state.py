"""Shared runtime-state isolation for every test module in tests/.

Imported at the top of every tests/test_*.py file so both `python3 -m unittest discover tests`
and direct `python3 -I tests/test_*.py` runs:
1. Give every test method its own isolated temporary runtime-state environment (`BOARD_AGY_STATE`,
   `XDG_STATE_HOME`, `BOARD_COPILOT_HOME`, `BOARD_AGY_SETTINGS`, `BOARD_AGY_PROJECTS`, and cleared
   ambient session variables), restoring `os.environ` and cleaning up after each test.
2. Export `BOARD_FORBID_STATE_DIRS` (and propagate it through `subprocess.Popen` even when a test
   passes a custom `env` mapping) so `herdr_workers.state_dir()` and `bin/agy-report` fail
   immediately if any test or subprocess ever resolves to the machine's real worker state folder.
"""
import atexit
import os
import pwd
import shutil
import subprocess
import tempfile
import unittest

FORBID_STATE_ENV = "BOARD_FORBID_STATE_DIRS"

_CLEARED_SESSION_VARS = (
    "ANTIGRAVITY_AGENT",
    "ANTIGRAVITY_CONVERSATION_ID",
    "ANTIGRAVITY_ROOT_CONVERSATION_ID",
    "BOARD_AGY_REVIEW_PROJECT",
    "BOARD_REVIEW_ROW",
    "BOARD_REVIEW_STATE",
    "CLAUDE_CODE_MESSAGING_SOCKET",
    "CLAUDE_CODE_SESSION_ID",
    "CLAUDE_CONFIG_DIR",
    "COPILOT_HOME",
    "HERDR_BIN_PATH",
    "HERDR_PANE_ID",
)

_INSTALLED = False
FORBIDDEN_STATE_DIRS = ()
FORBID_VALUE = ""
_PROC_TMP = None


def _norm_real(path):
    return os.path.realpath(os.path.abspath(str(path)))


def _discover_real_state_dirs():
    dirs = []
    seen = set()

    def _add(p):
        if not p:
            return
        real = _norm_real(p)
        if real not in seen:
            seen.add(real)
            dirs.append(real)

    try:
        pw_home = pwd.getpwuid(os.getuid()).pw_dir
    except (KeyError, AttributeError):
        pw_home = ""
    if pw_home:
        _add(os.path.join(pw_home, ".local", "state", "orchestrator-kit", "agy"))
    exp_home = os.path.expanduser("~")
    if exp_home and exp_home != "~":
        _add(os.path.join(exp_home, ".local", "state", "orchestrator-kit", "agy"))
    ambient_xdg = os.environ.get("XDG_STATE_HOME") or ""
    if ambient_xdg:
        _add(os.path.join(ambient_xdg, "orchestrator-kit", "agy"))
    ambient_agy = os.environ.get("BOARD_AGY_STATE") or ""
    if ambient_agy:
        _add(ambient_agy)
    return tuple(dirs)


def apply_isolated_env(root, target_env=None):
    """Populate TARGET_ENV (default os.environ) with isolated runtime-state paths under ROOT."""
    env = os.environ if target_env is None else target_env
    agy_state = os.path.join(str(root), "agy-state")
    xdg_state = os.path.join(str(root), "xdg-state")
    os.makedirs(agy_state, exist_ok=True)
    os.makedirs(xdg_state, exist_ok=True)
    for key in _CLEARED_SESSION_VARS:
        env.pop(key, None)
    env["HERDR_ENV"] = ""
    env["BOARD_AGY_STATE"] = agy_state
    env["XDG_STATE_HOME"] = xdg_state
    env["BOARD_COPILOT_HOME"] = os.path.join(str(root), "copilot-home")
    env["BOARD_AGY_SETTINGS"] = os.path.join(str(root), "agy-settings.json")
    env["BOARD_AGY_PROJECTS"] = os.path.join(str(root), "agy-projects")
    if FORBID_VALUE:
        env[FORBID_STATE_ENV] = FORBID_VALUE
    return env


def _inject_forbid_env(env):
    if env is None or not FORBID_VALUE:
        return env
    is_bytes = any(isinstance(k, bytes) for k in env)
    if is_bytes:
        key = os.fsencode(FORBID_STATE_ENV)
        val = os.fsencode(FORBID_VALUE)
        sep = os.fsencode(os.pathsep)
    else:
        key = FORBID_STATE_ENV
        val = FORBID_VALUE
        sep = os.pathsep
    cur = env.get(key)
    if not cur:
        copied = dict(env)
        copied[key] = val
        return copied
    cur_parts = cur.split(sep)
    missing = [p for p in val.split(sep) if p and p not in cur_parts]
    if not missing:
        return env
    copied = dict(env)
    copied[key] = cur + sep + sep.join(missing)
    return copied


def install():
    global _INSTALLED, FORBIDDEN_STATE_DIRS, FORBID_VALUE, _PROC_TMP
    if _INSTALLED:
        return
    _INSTALLED = True

    FORBIDDEN_STATE_DIRS = _discover_real_state_dirs()
    FORBID_VALUE = os.pathsep.join(FORBIDDEN_STATE_DIRS)

    _PROC_TMP = tempfile.mkdtemp(prefix="kit-test-proc-")
    atexit.register(shutil.rmtree, _PROC_TMP, True)
    apply_isolated_env(_PROC_TMP, os.environ)

    orig_popen_init = subprocess.Popen.__init__

    def _guarded_popen_init(self, args, *pos, **kw):
        if "env" in kw and kw["env"] is not None:
            kw = dict(kw)
            kw["env"] = _inject_forbid_env(kw["env"])
        elif len(pos) >= 9 and pos[8] is not None:
            pos = list(pos)
            pos[8] = _inject_forbid_env(pos[8])
            pos = tuple(pos)
        return orig_popen_init(self, args, *pos, **kw)

    subprocess.Popen.__init__ = _guarded_popen_init

    orig_run = unittest.TestCase.run

    def _isolated_test_run(self, result=None):
        saved = dict(os.environ)
        test_tmp = tempfile.mkdtemp(prefix="kit-test-")
        try:
            apply_isolated_env(test_tmp, os.environ)
            return orig_run(self, result)
        finally:
            os.environ.clear()
            os.environ.update(saved)
            shutil.rmtree(test_tmp, ignore_errors=True)

    unittest.TestCase.run = _isolated_test_run


install()
