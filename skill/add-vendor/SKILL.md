---
name: add-vendor
disable-model-invocation: true
description: Add a new agent CLI vendor to the orchestrator kit, from zero-spend capability audit through pre-push reviews and pull-request commands.
---

Read from `<live-kit>/skill/add-vendor/SKILL.md` via a worker brief (not installed by `setup.sh`). Placeholders: `<live-kit>` (`LOCAL.md` `- Kit:`), `<worktree>` (worktree root), `<job>` (job folder in `<worktree>`), `<worker>` (session name), `<topic>`, `<branch>` (`<vendor>-vendor` or a role branch like `<vendor>-usage`). Edit only `<job>/kit` on `<branch>`; target Python 3.6+ stdlib and made-up repos (`alpha`, `alpha-tools`). Follow `RULES.md` for owner reports (`DECISION`/`BLOCKED` unattended; direct attached) and `HANDOFFS.md` for handoffs.

## Roles and build order

Build the smallest workable role first; read the listed files as templates.

| Order | Role | Entry point | Role-specific kit files |
|---|---|---|---|
| 1 | Pre-push reviewer | `bin/review --vendor <vendor>` | `bin/review`, `RULES.md`, `tests/test_review.py` |
| 2 | Usage footer | `usage.py`, `board_view.py` | `usage.py`, `board_view.py`, `bin/usage-status` (if `statusLine` emits quota), `tests/test_usage.py`, `tests/test_board_view.py` |
| 3 | Worker in a Herdr pane | `board.py` worker verbs | `herdr_workers.py`, `vendors.py`, `board.py`, `<vendor>.py`, `<VENDOR>_WORKER.md`, `bin/agy-report`, `board_view.py`, optional `bin/<vendor>-guard`/`bin/<vendor>-status`/`bin/<vendor>-here`, `setup.sh`, `tests/test_vendors.py`, `tests/test_board.py`, `tests/test_<vendor>.py`, `tests/test_board_view.py`, `tests/test_watcher.py` |
| 4 | Orchestrator's seat | `board.py start --agent <vendor>` | `board.py`, `<vendor>.py`, `bin/orc`, `bin/agy-report`, `RULES.md`, `skill/SKILL.<vendor>.template.md`, `setup.sh`, `tests/test_board.py`, `tests/test_<vendor>.py`, `tests/test_setup.py`, `tests/test_folder.py` |

Every role updates `COMMANDS.md`, `TESTED.md`, `REFERENCE.md`, `SETUP.md` (when adding `LOCAL.md` settings), and `tests/test_docs.py` (plus `CHARTER.md` when adding commands or seats). `tests/test_docs.py` enforces: `TESTED.md` `## ` headings equal the `` `TESTED.md`, <Section> `` pointers in `COMMANDS.md` and are a subset of `COMMANDS.md` `## ` sections; every `COMMANDS.md` `## ` section has a `CHARTER.md` pointer (`CHARTER.md` <= 3,500 words; appending to existing sections avoids new pointers); `AGY_WORKER.md` and `COPILOT_WORKER.md` <= 400 words; `RULES.md` and `REVIEW.md` match `bin/review`; and literal anchors in `agy.py` and `bin/agy-report` (such as no `import board` before `def message(argv):`). When adding modules imported by `agy.py` or `bin/agy-report`, also add them to `tests/test_agy.py`'s mini-kit copy tuples.

Add the vendor word and non-Claude model prefixes to `vendors.py` `VENDOR_LIKE` so `<vendor> <model>` is not misread as Claude when wiring `vendors.py` (Role 3, or earlier if the vendor already appears in `Model` cells; keep Role 2 off `vendors.py` when Role 3 runs in parallel). Build Role 4 only when the CLI supports fail-closed command allow/ask/deny rules, passive wakeup from `board.py wait-notice`, and sustainable all-day cost.

## 1. Zero-spend CLI audit

Audit `--help`, offline catalogs, schemas, and the CLI's config folder (e.g., `~/.gemini`, `~/.copilot`) at zero spend:

- **Isolate `--help`**: run under scratch `HOME`, `XDG_*`, and any vendor home-override var in `/tmp` (CLIs unpack caches or touch lock/log files on startup).
- **Config form only**: print keys, types, event types, and rate tables (JSONC-safe); leave tokens, emails, logins, and chats unread.
- **Output & skills**: check print flags, JSON/JSONL + stream-suppression flags, error/abort/denial events, usage files, session-sync flags, process-group exit, and which skill dir the CLI loads.
- **Models & billing**: inspect offline catalogs, billing unit, overage behavior, and context-tier pricing; list candidate authenticated zero-spend RPCs unexecuted.
- **Lockdown**: check schema tool names, allow/exclude/deny flags, shell-rule granularity (prefix vs first-subcommand), project-config paths for `bin/review` (direct children of shared dirs like `.github/`), inline-settings/hook-disable gaps, worktree trust, and ambient behavior-override env vars.
- **Observability & Herdr**: check schema and isolated runtime for quota, idle/dialog state, and context size. Inspect user hooks read-only (never modify them even if broken on Python 3.6); leave live `herdr` checks outside worker sessions (`AGY_WORKER.md`, staged as `.agy-kit/WORKER.md`, holds against any brief). Keep Step 1 zero-spend (wait for Q1 approval before any spend-bearing or authenticated probe); for live Herdr probes, write a safe self-contained script (`exec < /dev/null`, timeout on every step, fail if the scratch folder already exists rather than `rm -rf "$VAR"`, `EXIT` trap closing only its own scratch workspace, auto-update disabled e.g. `--no-auto-update`, stub side-effecting helper CLIs like `gh`) and report `BLOCKED` so the orchestrator runs it from its own shell and returns the log.

**Done when**: `<job>/<VENDOR>.md` records every item with its offline command/file, lists unexecuted candidate RPCs, rates each role's feasibility, and gives options + picks for Step 2—at zero spend.

## 2. Owner grilling in frontier rounds

Ask in **frontier** rounds per `RULES.md`, recording exact quotes and `date` timestamps in `<worktree>/DECISIONS_<worker>.md`:

- **Round 1**: (1) **Probe budget (always Q1)** + OK for authenticated zero-spend RPCs that may touch lock files; (2) **workable roles & order**; (3) **per-provider data policy** (kept in `LOCAL.md`/`BRIEF_RULES.md`, keeping the kit vendor-neutral); (4) **quota ceiling & overage stance**.
- **Between rounds**: if Q1 approved zero-spend RPCs, run them now (leaving settings/credentials untouched) so Round 2 cites live prices, models, and quota.
- **Round 2**: (5) **defaults, overrides & cadence per role** (check `vendors.py` `EFFORTS` so effort words do not fold into model names); (6) **3-letter suffix, vendor word, `Model` cell `<vendor> <model> [<effort>]`, Role 1 standalone first**; (7) **per-run caps or opt-out, spend reporting & Role 2 footer**; (8) **permission mode, lockdown & deny rules**.

**Done when**: decisions 1–8 are recorded with quotes and timestamps (or marked N/A) in `<worktree>/DECISIONS_<worker>.md`, and the owner confirms the build plan.

## 3. Build the approved role

Clone `<live-kit>` into `<job>/kit`, point its `origin` remote at the GitHub repository URL (`git -C <job>/kit remote set-url origin "$(git -C <live-kit> remote get-url origin)"`), and branch `<branch>` from `main`. Wire every two-vendor seam for the chosen role:

- **Role 1**: if Q1 approved probes, run one cheap-model raw lockdown probe against real user hooks/settings first and record its result in `<job>/<VENDOR>.md`. Mirror `bin/review`'s docstring and `copilot` path (`copilot_response_of`): strip `GIT_*` + ambient behavior overrides (keep auth/home vars), refuse vendor-only flags for other vendors, refuse direct project-config children under shared dirs, require one final `result` with integer `exitCode == 0` (`outcome == "success"` when present), zero denials, signal-blocked temp cleanup, and safe bounded usage reads.
- **Role 2**: prefer passive local reads plus a toggleable zero-spend poll (`usage.py`, `REFERENCE.md`). Update `usage.py` (`VALID_VENDORS`, `STATUS_LINE_VENDORS`, `POLLABLE_VENDORS`, basename-only `infer_vendor`, and `poll_accounts` lock/cooldown/log/halt reuse; when `statusLine` omits quota, leave `settings.json` untouched on `install`/`undo`/`status` and skip strict JSON parsing on non-wrapped JSONC files). Update `bin/usage-status` only if `statusLine` emits quota. Update `board_view.py` (`_USAGE_VENDORS`, `_POLLABLE_VENDORS`, `85%` `LOW`, aligned optional window columns like `mo` beside `5h`/`wk`; because it runs under `python3 -I` stdlib-only, keep any passive reader self-contained, symlink-safe via `dir_fd` + `O_NOFOLLOW`, per-file cached on `(ino, mtime_ns, size)`, cooldown-gated in `needs_usage_poll`, and parity-tested against `usage.py`). Passive log readers must require each event's own timestamp (never file mtime) and reject future timestamps (`> now + 300s`).
- **Role 3**: reuse `herdr_workers.py` (shared Herdr/state/staging/report/send plumbing extracted from `agy.py`), update `vendors.py` (`VENDORS`, matching `SUFFIX`, `EFFORTS`, `VENDOR_LIKE`, `adapter_for`—`Adapter` subclasses are markers only; real dispatch is in `board.py`), add a `LOCAL.md` gate (`- <vendor> workers: on`, mirroring `agy.SWITCH` / `copilot.SWITCH`), add `<vendor>` to `board.py`'s `HERDR_VENDORS` and vendor-dispatched worker paths (`launch`, `alive`, `wake`, `send`, `stop`, `context`, `retire`, `done`, `resume`, `account`/`switch`, `sweep`, `wait-notice`, `here --notify`, `peer()`), add `<vendor>` to `bin/agy-report`'s `peer["vendor"]` routing, update `setup.sh` if it lists vendor worker modes, and update `board_view.py` (`FILTERS`, `filter_board`, `_VENDOR_SUFFIX_RE`, `parse_vendor`, `_session_spans`, `build_detail_lines`, `build_help_lines`—or leave `board_view.py` untouched and report its exact edits when Role 2 runs in parallel). Mirror `copilot.py`, `COPILOT_WORKER.md`, and `bin/copilot-guard` as the worked Role 3 template.
- **Role 4**: update `setup.sh` (`.git/info/exclude` dotdir scoping outside `.claude/`/`.agents/`, printed start line), `bin/orc` usage, `RULES.md` (`agy:` prefix), `LOCAL.md` orchestrator keys (`agy.py`), `bin/agy-report` (`is_agy_orchestrator_address`), and every `is_agy_session`, `parse_address`, `START_USAGE`, and `agy:` check in `board.py` (grep across `start`, `here`, `alive`, `wait-notice`, `context`, `sweep`, `account`, `brief`/`wake`, `socket_dir`, `address_pid`, Claude-worker calls, `claude_env`).

**Done when**: any pre-code probe is recorded in `<job>/<VENDOR>.md`, and the role's code and docs are implemented in `<job>/kit`.

## 4. Stub-first tests and live verification

- **Stub-first tests** (zero real CLI/network calls): extend the role's test files using an executable stub `<vendor>` first on `PATH` (`$BOARD_<VENDOR>` unset) and `$BOARD_<VENDOR>` override (Role 1: mirror `TestCopilot` in `tests/test_review.py`).
- **Required runs** (from `<job>/kit`):
  - Locale-hardened CLI/script tests (`test_review`, `test_usage`, `test_board_view`, standalone `bin/<vendor>-*`): `LC_ALL=C LANG=C python3 -m unittest tests.test_<module> < /dev/null` (run `board.py`-based suites under UTF-8; `BOARD.md` uses `—`).
  - Docs: `python3 -m unittest tests.test_docs < /dev/null`
  - Full suite with a per-run `<stub-bin>` holding an executable stub `<vendor>` first on `PATH`, `stdin=subprocess.DEVNULL` (prevents `board.py account switch` from blocking on a TTY), and session env scrubbed:
    `python3 -c 'import os, subprocess, sys; env={k:v for k,v in os.environ.items() if not (k.startswith(("CLAUDE_CODE_","ANTIGRAVITY_","BOARD_","<VENDOR>_")) or k in ("CLAUDECODE","CLAUDE_CONFIG_DIR","HERDR_ENV"))}; env["PATH"]="<stub-bin>:"+env.get("PATH","/usr/bin:/bin"); sys.exit(subprocess.run([sys.executable,"-m","unittest","discover","-s","tests","-p","test_*.py"], env=env, stdin=subprocess.DEVNULL).returncode)'`
- **Live check** (when Q1 approved spend): verify the wrapper on a toy `/tmp` input (or, for Role 3 Herdr runs, via an orchestrator-run scratch script as in Step 1—testing the happy path before guard-refusal checks so a worker obeying `WORKER.md` does not stop before pushing its feature branch and reporting `DONE`), log commands/tokens/spend in `TESTED.md`, and confirm spend via an **independent cross-check** against a second quota source.

**Done when**: required test runs exit 0, any Q1-approved live check and cross-check are in `TESTED.md`, and changes are committed on `<branch>` with zero personal paths, names, or machine names in the diff.

## 5. Pre-push reviews

Follow `RULES.md` (Pre-push reviews) and the owner's cadence via `<live-kit>/bin/review`, including `diff.patch` (`git diff main..HEAD`) and `requirements.md` of settled decisions. `tests/test_docs.py` holds literal machine-path and home-directory guard regexes that can trip broad `--forbid-file` patterns. Run at most two fix rounds (re-testing, plus a minimal live check if runtime behavior changed); if blocking findings remain, report `BLOCKED` with open findings.

**Done when**: reviews return `approve` with zero blocking findings and tests pass on the final commit (or `BLOCKED` is reported after two rounds).

## 6. Build summary and pull-request commands

Write `<job>/<VENDOR>_BUILD.md` covering: changes, test counts + commands, live checks + spend + cross-check, review verdicts, open choices (and what later roles take), any post-merge `usage.py install` / `setup.sh` step, and the exact push and PR commands awaiting the owner's go-ahead:

```bash
git -C <job>/kit push -u origin <branch>
(cd <job>/kit && gh pr create --base main --head <branch> --title "<title>" --body-file <job>/PR_BODY.md)
```

List optional follow-up commits (e.g., a skill fix stacked on `<branch>`, or on a separate branch) under a separate PR command. Update `<worktree>/HANDOFF_<topic>.md` and report `DONE` with every item above plus paths to `<job>/<VENDOR>_BUILD.md`, `<worktree>/DECISIONS_<worker>.md`, and `<worktree>/HANDOFF_<topic>.md`.

**Done when**: build summary and handoff hold every item above, `DONE` is reported, `git -C <live-kit> status` is clean with unchanged `HEAD`, `git -C <job>/kit status` is clean, and this worker wrote nothing to the live state folder or host repos.

## Worked example: GitHub Copilot CLI (`copilot` 1.0.127–1.0.128)

See `TESTED.md` (`Cross-review with agy`, `Edit the board`, `Workers in agy`) and `bin/review`, `usage.py`, `board_view.py`, `herdr_workers.py`, `copilot.py`, `COPILOT_WORKER.md`, and `bin/copilot-guard` for Roles 1–3. Design notes:

- **Role 1**: defaults `--vendor copilot` to `gpt-6.2-sol` at `high` reasoning effort and `--context long_context` (lower per-run credit cost than larger reasoning tiers, while `--model` overrides per run).
- **Role 2**: leaves `~/.copilot/settings.json` untouched (because `statusLine` omits account quota), scans `events.jsonl` by event timestamp for older/persisted snapshots, and polls zero-spend `account.getQuota` because 1.0.127/1.0.128 mark `assistant.usage` / `session.quota_observation` `ephemeral: true` and no longer persist `quotaSnapshots` to `events.jsonl`.
- **Role 3**: extracts `herdr_workers.py`, enforces protected-branch/force-push, branch-delete, `gh pr merge`, and `herdr` guards via a worker-scoped `--plugin-dir` `preToolUse` hook (`bin/copilot-guard`, allowing normal feature-branch pushes and never touching `~/.copilot` or `.github/`), combines Herdr `agent get` with `$COPILOT_HOME/session-state/<uuid>/events.jsonl` for fail-closed idle/busy checks and context size (because `~/.copilot/hooks/herdr-agent-state.sh` fails on Python 3.6's missing `time.time_ns()`, `sessionStart` fires lazily on the first prompt, and `esc` abort skips `agentStop`), and keeps `COPILOT_ALLOW_ALL=true` opt-in (`- copilot allow all: on`) for disposable scratch folders (not yet in Copilot's trusted-folders list) only.
- **Role 4**: omitted because Copilot CLI's `shell(...)` permission rules match only the first subcommand, which is too coarse for an orchestrator seat.
