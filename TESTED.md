# What testing showed

The behaviour of Claude Code and the other tools behind the commands in `COMMANDS.md`: the
reasons the commands take the form they do. Read a section when its command misbehaves, before
changing it. Sections follow `COMMANDS.md`'s order.

Tested on Linux with Claude Code 2.1.325 to 2.1.345, `gh` 2.106.0, Python 3.6 and 3.11, Herdr
0.9.5, `agy` 1.5.24 to 1.5.29, and `copilot` 1.0.127 to 1.0.128. Newer versions may behave
differently; check `--version` first.

## Start a worker

- A launch reaches its printed socket in a few seconds. A session's process may not yet hold its
  session folder open, so `launch` takes the one socket that appeared in its folder, and only
  when exactly one did.
- Stopping a session and immediately resuming it with the brief is unsafe without waiting for the
  daemon stop to settle: a resume that lands milliseconds before the daemon finishes the stop
  starts a copy, and the brief goes to the copy. Hence from a Claude orchestrator the brief goes as
  the launch prompt, or by socket after Keep Warm (from an `agy` orchestrator with Keep Warm on,
  `launch` waits for the stop to settle before resuming).
- `claude stop` takes the short id; the full id gives "No session matching". After it,
  `claude agents --all --json` says `stopped`, later `done`.
- A `-w` session is resumed in its saved folder, the main checkout, so its transcript can be split
  across two project folders. `board.py` searches every project folder for an id.
- Under Herdr: closing a worker's workspace ended only the attach, and the session kept running. A
  Herdr restart is expected to do the same, but that was not tested.
- Bare `--strict-mcp-config` (with no `--mcp-config`) on a one-turn `claude -p
  --no-session-persistence` call dropped MCP servers and account connectors, cutting baseline
  startup input tokens roughly in half (`- strict MCP config: on` in `LOCAL.md`).

## Keep Warm

- `"/keepwarm 8h"` as the launch prompt arms the window; the transcript shows "keepwarm on for
  8h00m".
- Text after a slash command in the same prompt is dropped and no turn runs, so the brief cannot
  follow the command.
- The window survives a stop and a resume, and the resumed session keeps its saved `-n`,
  `--remote-control` and `--model`.
- `claude --bg --resume` on a session that is still running or still stopping starts a copy under
  a new id; wait for the stop to finish, and `claude rm` any copy.

## Wake a worker

- A resume of a session idle for days wakes it. A plugin hook that guards the prompt cache
  (`cache-tax:`) can drop the first prompt of a cold resume (`dropped_by_hook`): no turn runs, and
  the session stays woken.
- The same text sent by `SendMessage` to the socket goes through, and pays for re-writing the
  cache.
- `claude agents --json` gives a woken session's `startedAt` as the minute of its last resume;
  woken entries may carry no pid at first.
- Under Herdr, a plain shell pane shows one foreground process, the shell, in
  `herdr pane process-info`.

## Address a worker

- `ListAgents` lists only Remote Control peers, even on the same machine.
- A session started with `-n X --remote-control X` answers to `X`, also after a stop and a
  resume. Started with `--remote-control Y`, it answers only to `Y`.
- A session started without Remote Control cannot be reached by name ("No agent named ... is
  reachable"), but a send to its `uds:` socket arrives. When Remote Control was off in the
  orchestrator, three workers' sends by name failed ("No agent named ... is reachable") while
  their sends to `ADDRESS` all arrived.

## Notices

- `herdr notification show "<title>" --body "..." --sound request` returns
  `{"reason":"shown","shown":true}` on Herdr 0.9.5 and displays a desktop/client banner; audio
  playback requires `[ui.sound] enabled = true` in Herdr's config and an mp3 player (`paplay`,
  `pw-play`, `ffplay`, `mpg123` or `mpv`) on the client machine.

## Merge a PR

- During a GitHub incident, `gh pr merge` and `gh pr update-branch` can fail with 502 errors for
  half an hour while reads work and the status page shows no incident.
- `merge-async` pinned to the full head sha merged in that window, at times only after a retry.
- In place of a failing update call, a local `git merge --no-edit origin/main` in the PR's
  worktree and a plain push work. That push is the update step done by hand and needs the same
  go-ahead.

## Cross-review with `agy`

- **`bin/review --vendor agy` (`agy` 1.5.24–1.5.27)**:
  - A review from a run folder outside any git repository ran in about 75 seconds and read only the
    folder's files. Print mode needs the file list and "do not run shell commands" in the prompt;
    `--mode plan` with URL, command, `write_file` and `mcp` denies is the guard that held
    (`agy --sandbox` alone allowed web requests and home-folder reads where tried), and `-p` comes
    last.
  - Headless `--mode plan -p` skips LLM title generation and stores `state.summary` as `"/plan "`
    plus the prompt's first line; `--title "<label>"` prepends one line so Remote Control shows it.
  - `--project <name or id>` resolves against `~/.gemini/config/projects/*.json` and silently falls
    back to `CLI Project` when missing. Because a project's `projectResources` and permission
    grants widen workspace access, `bin/review --project` (and `$BOARD_AGY_REVIEW_PROJECT`) checks
    the project file read-only, passes its resolved id, and refuses any project holding non-empty
    resources or permission grants.
- **`bin/review --vendor claude`**: `--restricted`, `--tools Read,Grep,Glob`,
  `--setting-sources ""`, `--strict-mcp-config`, `--no-session-persistence` and `GIT_*` stripped
  confine reads to `<D>` and enforce identical inputs, forbid scans and verdict parsing across
  vendors (at the cost of copying callers, standards and READMEs into `<D>/files/`).
- **`bin/review --vendor copilot` (`copilot` 1.0.127)**:
  - Tested in a scratch folder under `/tmp` outside any git repository (including
    `files/.github/workflows/` to confirm non-Copilot `.github/` files remain readable and
    `--disallow-temp-dir` still allows reading `<D>`).
  - Setting `COPILOT_ALLOW_PROCESS_SPAWN=0` blocked user-level `PreToolUse` command hooks in
    `~/.copilot/hooks/`, causing Copilot to deny `view` calls; `bin/review` therefore strips
    ambient `COPILOT_ALLOW_PROCESS_SPAWN` and locks tools via `--available-tools view grep glob`,
    `--excluded-tools`, `--deny-tool shell write url memory`, `--disable-builtin-mcps`,
    `--no-custom-instructions`, `--disallow-temp-dir`, `--sync-session=off` and before/after
    SHA-256 directory snapshots.
  - `--output-format json --stream off` emits JSONL ending in a single `result` event and reports
    `totalNanoAiu` in `--usage-output-file` (converted to AI credits in `review_copilot.json` and
    on stdout).

## Workers in `agy`

- **Antigravity CLI workers (`agy` 1.5.26–1.5.27, Herdr 0.9.5)**, tested in scratch repositories:
  - **Trust & auto mode**: inline `--settings '{"trustedWorkspaces":["<real path>"]}'` starts with
    no trust dialog and leaves user settings untouched (`agy` matches the exact path). In `--mode
    auto`, `agy` leaves its sandbox on failed git/gh calls without asking; passing the git common
    folder via `--add-dir` lets git succeed inside the sandbox on the first try.
  - **Deny rules**: inline `command(herdr)` and `main`-push rules match word prefixes (speed bumps,
    not hard guards: a full path or `sh -c` passes them). The spellings of a push to `main` have
    not been run against `agy`: `tests/test_agy.py` (`TestDeny`) checks them against the kit's own
    prefix matcher.
  - **Status line & dialogs**: `statusLine` receives `conversation_id`, `agent_state`, `cwd`,
    `context_window`, and `tool_confirmation_pending`. When a permission dialog opens, Herdr can
    report `done` or `blocked` while `agent_state` is `tool_use`, and typed text answers the
    dialog; Esc cancels a dialog or interrupts a turn without approving. With
    `AGY_CLI_AUTO_COMPACT_OVERRIDE=95%`, auto-compaction waits until 95% of the window.
  - **Herdr's error answers & dash prompts**: `herdr pane get <gone>` printed
    `{"error":{"code":"pane_not_found","message":"pane <id> not found"},"id":"cli:pane:get"}` and
    exited 1; `herdr agent get <unknown name>` printed `{"error":{"code":"agent_not_found",...}}`
    and exited 0; `herdr agent prompt <name> -- "-x test"` failed with `unknown option` while
    omitting `--` succeeded. The kit treats any JSON `error` as a failure regardless of exit code
    and passes no `--` before prompt text.
  - **Remote Control & naming**: `--remote-control` and `--remote-control-name <name>` open a
    session-scoped Remote Control V2 connection with no systemd daemon; `/rename <name>` before the
    first prompt creates the conversation and sets a title that survives turns and `--conversation`
    wakes.
  - **Reports & peer messages (`report` and `report --to`)**: `"allow": ["command(python3
    .agy-kit/report)"]` runs without a dialog; inside the sandbox it exits 3 with nothing written
    and `agy` retries outside. Reports append to the inbox and queue a notice for `wait-notice` (no
    `agy` pane is typed into, and the notice holds no free text in the Herdr notification; the
    local `sends/` record keeps up to 200 characters of the first line as `preview`). End-to-end
    scratch trials tested:
    agy to agy: a 202,140-byte file arrived with the same size in `.agy-kit/messages/`; agy to a
    Claude row: the file arrived in `.kit-messages/`; Claude to agy with `--as`, run by hand by a
    Claude session: delivered and notice typed. Not tried: a recipient that is busy or at a dialog
    when a message arrives; `stop --interrupt`; a dialog during a report.
  - **Closed vs not closed**: closed, for a worker that has not edited its staged script or
    `report.json`: free text is never typed; the folder comes from the board; nothing is
    overwritten; no link is followed at the folder levels the script makes below the worktree or at
    the last part of `--file`; the same message is delivered once (`flock`); a temporary file left
    by a killed run is removed by the next run. Not closed: a worker that edits its staged script
    or `report.json` runs its own code and can name another sender or point the typing check at
    files the worker wrote, so a notice can then be typed into an agy pane that shows a dialog; the
    body is untrusted text; the check-then-type race; a message to a Claude worker waits for the
    orchestrator (unless `wait-message` runs).
- **Orchestrator in `agy` (`agy` 1.5.29, Herdr 0.9.5, Python 3.6.8)**:
  - `agy` loads `.agents/skills/` (ignoring `.claude/skills/`); `setup.sh` writes
    `.agents/skills/orchestrator/SKILL.md` and excludes only that subfolder.
  - Inside `agy`'s PID-namespaced sandbox, `/proc` hides the host `agy` ancestor; `board.py here`
    detects this and exits 3 so the agent re-runs outside the sandbox.
  - Under `--mode accept-edits`, `permissions.allow` clears safe `board.py` / `git` / `gh` /
    `herdr` reads and dispatches (even across `cd ... && ...` chains and `BypassSandbox: true`),
    while unlisted writes, `git push`, `gh pr merge` and `account switch` stop for the owner in the
    pane.
  - Background `board.py wait-notice` wakes an idle `agy` orchestrator automatically on `sends/`
    notices and unread non-`UPDATE` inbox entries; Claude workers running background `board.py
    wait-message` receive `.kit-messages/` deliveries with zero `claude stop` calls (and remain
    idle to `board.idle()`), falling back to stop + 2s settle + `--resume` wake otherwise.
  - **Pane-started Claude sessions**: `herdr agent start --kind claude` dies on pane close and is
    invisible to `claude agents`, `stop`, `rm` and `retire`; `retire --close-workspace` safely
    closes shell-only linked-worktree workspaces on Herdr 0.9.5.
- **Workers in `copilot` (`copilot` 1.0.128, Herdr 0.9.5, Python 3.6.8)**:
  - Worker-scoped `--plugin-dir <state>/copilot-plugins/<name>` loads `bin/copilot-guard` on
    `preToolUse` without touching `~/.copilot` or `.github/`, blocking `herdr`, force pushes,
    pushes to protected branches (`main`, `master`, `origin/HEAD`), branch deletes and
    `gh pr merge` while allowing feature-branch pushes.
  - Herdr's `~/.copilot/hooks/herdr-agent-state.sh` uses Python 3.7+ `time.time_ns()` and fails on
    Python 3.6.8, `sessionStart` fires lazily on the first prompt, and `esc` abort skips
    `agentStop`; Herdr's PTY tracking still reports `agent: "copilot"` and `idle`/`working`/
    `blocked`/`done`, and the kit combines Herdr `agent get` with
    `$COPILOT_HOME/session-state/<uuid>/events.jsonl` for fail-closed typing checks and context
    usage. Subfolders of a trusted checkout inherit trust; `- copilot allow all: on`
    (`COPILOT_ALLOW_ALL=true`, enabling `--allow-all`) is opt-in for untrusted scratch folders
    only.

## Edit the board

- **Copilot monthly credits in `usage.py` and `board_view.py` (`copilot` 1.0.128)**: Copilot
  1.0.127–1.0.128 mark `assistant.usage`, `model.call_failure` and `session.quota_observation`
  `ephemeral: true` and no longer persist `quotaSnapshots` in `session-state/*/events.jsonl`
  (unlike older session logs). Passive reading therefore requires each event's own `timestamp` so
  older logs stay stale, `usage.py install --vendor copilot` leaves `~/.copilot/settings.json`
  untouched, and `usage.py poll` runs zero-credit `copilot --headless --stdio` JSON-RPC
  `account.getQuota` to populate the `mo` column (`LOW` at `>= 85%`).

## Daemon log

- A launch logs `(shell)`, `claude stop` logs `settled (killed)`, a `--resume` logs `(fleet)`;
  `claude rm` logs nothing. Where machines share a home folder, `~/.claude/daemon.log` holds lines
  from every machine's daemon.
- Backgrounding a foreground Claude session via `/bg` logs `bg claimed-spare <id> (slash)` and
  writes `continued-in` in the parent transcript and `derived-from` in the new transcript while
  Herdr's pane keeps the old session id; `board.py here` writes only `uds:<socket>` to `ADDRESS`
  (omitting `herdr pane:` lines so nothing is ever typed into the orchestrator's pane).

## Switch the account

- Each config folder has its own login, daemon, `claude agents` listing and workspace trust (trust
  of a parent folder in `.claude.json` covers checkouts under it). `stop`, `rm` and `attach` find
  a session only under the folder that lists it.
- Sockets, Keep Warm and Remote Control work under either account, and messages by socket cross
  accounts both ways. `ListAgents` covers one account only.
- A session stopped under one folder resumes under the other with the same id and context when
  both read the same transcripts (`<folder>/projects`); the first turn re-writes its cache.
- Launch options are saved per account. Under an account it never ran under, a session comes back
  at the default effort and without Remote Control. Flags passed with `--resume` start a copy.
- A wake prompt of `/remote-control <name>` can stop at a dialog and hang the wake; type it in the
  session instead. `/effort <level>` saves a default for every new session, so never use it to
  wake a worker.
- A session's account shows as `CLAUDE_CONFIG_DIR` in `/proc/<pid>/environ` (unset means
  `~/.claude`).
