# Commands

The commands the orchestrator runs, in the form they were tested. The orchestrator runs in
`LOCAL.md`'s `- Orchestrator folder:`, else the main checkout (the `## Repos` table's first row,
else `- Main checkout:`); `orc start` and `board.py start` go there themselves. Run `board.py`
from the state folder; `board.py launch` runs `claude` in the right folder itself. With several
repositories or a separate orchestrator folder, every `gh` command names its repository
(`-R owner/name`, `--repo`, or `repos/owner/name/` in an API path). `board.py` below stands for
`python3 <kit>/board.py`; with no arguments (or `--help`) it lists every command.
When a command misbehaves, read its section in `TESTED.md` before changing it.

## Start a worker

Add the worker's row first (`board.py row`), write its brief (`board.py brief`), then, from the
state folder:

    board.py launch <name> --brief briefs/<name>.md -w [--model M] [--effort E]
    board.py launch <name>-2 --brief briefs/<name>-2.md --in <worktree> --row <name>

- `-w` makes a new worktree, `.claude/worktrees/<name>` on branch `worktree-<name>`, from the main
  checkout's current HEAD. That HEAD may be behind, so the brief tells the worker to
  `git fetch origin` and branch from `origin/main` first.
- `--in DIR` starts the session in DIR: a replacement session in an existing worktree, or a
  folder for a task with no worktree. With neither flag, the session starts in the main checkout.
- Defaults: `LOCAL.md`'s `- Worker model:`, `- Worker effort:` and `- Permission mode:`, else
  `--model claude-opus-5-5 --effort medium --permission-mode auto`. Workers run unattended, so
  `auto` is the default (`SETUP.md`, step 6). With `- strict MCP config: on` in `LOCAL.md` (off by
  default), `board.py start` and `board.py launch` pass `--strict-mcp-config` to Claude, skipping
  all MCP servers and connectors (`TESTED.md`, Start a worker). With `- vendor in names: on`,
  `<name>` ends in `-cld`, `-agy` or `-cop` before any replacement number `-N`.
- `--dry-run` prints the commands and starts nothing. `launch` writes only the row's Session id
  cell and the worker's log. A failed step stops it and says what to look at.

What it runs:

    claude --bg -n <name> -w <name> --model claude-opus-5-5 --effort medium \
      --permission-mode auto --remote-control <name> \
      --settings <runtime_state>/claude-hooks/<name>.json "<the message below>"
    # read the full id from `claude agents --all --json` and record it in the row
    # with HERDR_ENV=1: open the worktree's workspace and attach the session (Herdr, below)
    # print the session's socket

The message names the brief, and the worker's one-line reply confirms the brief landed:

    your brief is the file <brief path>; read it in full and follow it as your starting prompt.
    You are <name>, in the worktree <worktree> (enter it first). Reply to <ADDRESS's first line>
    (also the first line of the ADDRESS file the brief names) with one line once you have read it.

With Keep Warm on (next section), the launch prompt is `/keepwarm 8h` instead, and `launch` ends
by printing the socket and a `message:` line: send that line with `SendMessage` to the socket,
from a Claude session (the orchestrator; from an `agy` seat, `launch` arms Keep Warm, stops, waits
for settle, and resumes with the brief automatically). A slash command and a message cannot share
one prompt, and `claude` has no command that sends a message to a session.

- `<name>` is `orc-<issue>` or `orc-<topic>` (`CHARTER.md`, Workers).
- `claude --bg` prints a short id. `claude attach` and `claude logs` take the name too;
  `claude stop` and `claude rm` take only the short id, which `board.py claude stop <name>` looks
  up for you. The full id, for the Session id cell, is `sessionId` in `claude agents --all --json`.
- The worker loads the main checkout's `CLAUDE.md` and `CLAUDE.local.md` and sees its skills.

Why the brief is never sent by an unguarded stop and resume: `TESTED.md`, Start a worker.

## Keep Warm

Optional, and only with a plugin that provides a `/keepwarm` command; none ships with this kit.
It keeps a worker's prompt cache warm for a fixed window (8 hours from launch) by pinging after
each idle stretch, so a worker woken during the day reads its cache instead of re-writing it. Turn
it on with `- Keep Warm: yes` in `LOCAL.md`, or per launch with `--keepwarm`; `--no-keepwarm`
turns it off for one launch. `launch` then waits for `keepwarm on for` in the transcript before
printing the message. What the window survives: `TESTED.md`, Keep Warm.

## Wake a worker

    board.py wake <name> [--message-file FILE]

It resumes the row's session with the line `board.py resume` prints (without FILE, the message
asks for one line back), reads the transcript for a turn (or starts an `agy` or `copilot` row
again in its Herdr workspace with its saved flags), attaches the session in Herdr when
`HERDR_ENV=1`, and prints its socket. A live row is only attached; a stale entry is refused, with
its stop line.

A plugin hook may drop the first prompt sent to a cold cache. If the worker's transcript shows such
a hook (lines starting `cache-tax:`), `resume` and `wake` say so first, with the tokens and price
of re-writing the cache, and `wake` then prints the `message:` line and sends nothing: paying for
the re-write is the owner's call. A message by socket is not dropped (`TESTED.md`, Wake a worker).

## Maps

Optional. A map is a parent issue whose sub-issues are the tickets of one larger piece of work.
List each in `LOCAL.md` as `- #<number> [map] <a few words>`; the sweep then prints each map's
frontier: open sub-issues with no assignee and no open blocker, with their labels. By hand:

    gh api graphql -F owner='{owner}' -F repo='{repo}' -F map=<map> \
      -f query='query($owner:String!,$repo:String!,$map:Int!){repository(owner:$owner,name:$repo){
      issue(number:$map){subIssues(first:60){nodes{number title state
      assignees(first:3){nodes{login}} labels(first:5){nodes{name}}
      blockedBy(first:10){nodes{number state}}}}}}}' \
      --jq '.data.repository.issue.subIssues.nodes[] | select(.state=="OPEN")
        | select((.assignees.nodes|length)==0)
        | select(([.blockedBy.nodes[]|select(.state=="OPEN")]|length)==0)
        | "\(.number)\t\([.labels.nodes[].name]|join(","))\t\(.title)"'

`<map>` is the only value to fill in when run inside the checkout (`gh` fills `{owner}` and
`{repo}`); outside a checkout, pass `-f owner=<owner> -f repo=<name>`. No output means no ticket
is takeable (a claimed ticket has an assignee).

## Follow a worker

- `board.py alive`: each row's session, live or dead, any open permission prompt, and its socket.
  It finds a Claude session by the folder its process holds open, then by a process with a socket
  in the row's worktree ("found by its folder"), then in `claude agents --json`. A listed entry
  that no process holds, woken over 10 minutes ago, is stale: it is printed with its stop line,
  not counted as live. Stop it before a wake.
- `claude agents --json`: `id`, `sessionId`, `name`, `cwd`, `kind`, `state`, `startedAt` for
  sessions working or waiting on input. `--all` adds idle and stopped ones until `claude rm`.
- Workers message when they need a go-ahead, are blocked or are done, so leave
  `notify_when_idle` off. A worker that has gone quiet is caught by the watcher (Notices) and
  shows at a sweep as live but idle.
- `claude logs <id>` prints raw terminal drawing; ask the worker instead.
- The owner opens a Claude worker with `claude attach <name>` or through Remote Control, and an
  `agy` or `copilot` worker by opening its Herdr workspace pane.

## Address a worker

Send by socket address first, and by name only when that fails.

- To the orchestrator: the `uds:` line of `ADDRESS` in the state folder, which `board.py here`
  writes at every start and move (when line 1 starts with `agy:`, the orchestrator is an `agy`
  session and workers report through their inbox files instead).
- To a Claude worker: the `uds:<socket dir>/<pid>.sock` that `board.py alive` prints for each live
  row (or `board.py send <name>` from an `agy` orchestrator). A worker replies to the address a
  message came from.

A send by socket needs nothing else. A send by name works only through Remote Control, and only
under the session's Remote Control name. So start every Claude session, the orchestrator included,
with `--remote-control` set to the same name as `-n`:

    claude -n orchestrator --remote-control orchestrator

`board.py start` runs that line in the orchestrator folder (else the checkout), with `LOCAL.md`'s
permission mode, model, effort and optional `--strict-mcp-config`, and types `/orchestrator`. It
refuses inside a Claude or `agy` session, on a machine other than `LOCAL.md`'s node, and while the
process that `ADDRESS` names is alive. After a reboot or a move to another machine, `board.py
start --restarted` skips the last two checks.

When `ListAgents` says Remote Control is off, the sweep report says so in one line and work goes
on by socket. The owner turns it on (`/remote-control`) only to attach from elsewhere. What
names, Remote Control and sockets did in tests: `TESTED.md`, Address a worker.

## Sweep

    board.py sweep [--since "YYYY-MM-DD HH:MM"]

From the state folder, it runs the charter's sweep in one read and prints a line or two per
source: unread notices and whether the watcher is armed (Notices), this session's address against
`ADDRESS`, `alive` (with open prompts), `context`, the agents listing, `inbox`, `sync`'s
differences, bot reviews not on a PR's head (in the default repository), `reviews` (in the default
repository), Slurm jobs (only where `squeue` exists),
each map's frontier, each Watching row as a checklist line with the issues and PRs it names read
from GitHub, each open decision that names a closed or merged `#N`, and each worktree handoff
(`HANDOFF*.md` at the worktree's root or up to two folders down) that is not placed or is newer
than its placed copy. Details come only for what needs a look. A source that fails prints one line
and the rest runs. It writes nothing; an address that differs from `ADDRESS` is reported, and
running `here` stays the orchestrator's call.

## Notices

`board.py wait-notice`, run in the background from the start, is the watcher. It queues in
`sends/`, once each: a permission prompt open a minute, a `running` row idle 30 minutes with no
report (unless it waits on the owner, a review or a merge), a failed send, and this session past
400k (and, for an `agy` seat or with `--inboxes`, wakes on unread non-`UPDATE` inbox entries).
For every worker kind the watcher detects (`agy`, `copilot`, and Claude via `prompts_now`),
`watcher.json` holds each open prompt's opening time and pane/attach target (`open`, plus
`open_unread` for entries whose source was not checked on the latest look), and the watcher itself
appends one open/gone pair per notified prompt to `log/<worker>.md` (open with pane/attach target
and second-resolution opening time when the notice is raised; gone with when it was first seen gone
and duration when the prompt clears or its Claude transcript token changes). `watch_look` persists
`said` and `prompt_pending` to `watcher.json` before queueing notices or flushing git commits
(alerting the owner before flushing and refreshing `beat` afterwards). Those log commits share a
fail-closed, thread-safe per-repo commit lock (`<git common dir>/board-commit.lock`, fallback
`sends/.log-commit.lock`) with `board.py`'s own clean-checks and atomic `BOARD.md`/`DONE.md`
commits, skip already-dirty log files, git-discovery errors, and untracked scratch boards inside
enclosing repos, commit tracked log files without mutating the shared index beforehand, retry
failed open/gone events durably on later looks with original timestamps and idempotent
deduplication, reap git cleanly on timeout or `KeyboardInterrupt`, check `HEAD` before rolling
back, and roll back cleanly on failure so the state repo is never left dirty. Inside Herdr each
notice also shows a notification (sound for a prompt or a `DECISION`): that is what the owner
hears. The watcher exits while one is unacknowledged: that is what this session hears. By default
it has no quiet exit — it stays up while nothing is unread (`--timeout SECONDS` stays for tests).
Read (`board.py sends`), act, `board.py sends --ack ID|--all` (and `board.py inbox --ack` when
applicable), then start `wait-notice` again. On an empty wake (a quiet exit with `--timeout`, or
Claude Code checking in on a silent background task after 30 min, then 1 h, 2 h, 4 h — not fixable
in the kit), restart `wait-notice` only if it exited and send no report to the owner. The sweep
lists unread notices first, says when no watcher is armed, and names open prompts with their waited
minutes from watcher state when a watcher is armed (never showing stale prompts when unarmed). What
a live notification showed: `TESTED.md`, Notices.

## Read PRs

Each is one `gh api graphql` read against the default repository, prints facts and changes nothing.
Use them instead of loops of `gh pr view` (in another repository from `## Repos`, pass `-R <repo>`
to `gh pr view` / `gh pr list`).

    board.py pr 12 15 18      # one line per PR, then one per PR whose bot review is not on its head
    board.py reviews          # every open PR that requests your review

`pr` gives state, base, head, `behind` or `clean`, the review decision, each reviewer's latest
review and the commit it is on, the requested reviewers and the failing checks. The review bot is
`LOCAL.md`'s `- Review bot:`, if any; its review counts only when it was not dismissed and not
posted as a comment because the head moved. `reviews` reads every open PR, page by page; "your"
is the login `gh` runs as.

## Merge a PR

Only for a merge the owner approved. `<repo>` is the PR's repository as `owner/name` (from the
`## Repos` table when used; omit `-R <repo>` in a single-repo checkout). `mergeable` reads the
default repository; in another repository read the same facts with `gh pr view <n> -R <repo>
--json state,isDraft,baseRefName,headRefOid,mergeStateStatus,reviewDecision,reviews`, `gh pr checks
<n> -R <repo> --required`, `gh pr list -R <repo> --state open --head <baseRefName> --json
number,headRefName,baseRefName` (walking each lower `baseRefName`) for any stacked PRs below
`baseRefName`, and `gh api graphql` on
`pullRequest(number:<n>){reviewThreads(first:100,after:$cursor){pageInfo{hasNextPage endCursor} nodes{isResolved}}}`
(paginating while `hasNextPage` is true).

1. `board.py mergeable <n>` prints what to read: state, behind or clean, the review bot's latest
   review (when `LOCAL.md` names one) and whether it approves the head or says a person must
   approve, each person's latest review, required checks, unresolved threads, the stack. Go on
   only when the PR is approved, green and every thread is resolved. A required check that has not
   started is not listed, so "none reported" is not "pass".
2. If the merge state is `BEHIND`, update the branch once: `gh pr update-branch <n> [-R <repo>]`.
3. Wait for the checks on the new head (`gh pr checks <n> [-R <repo>] --watch`), then read
   `headRefOid` again: the merge is pinned to that full sha.
4. Merge: `gh pr merge <n> [-R <repo>] --squash --match-head-commit <full sha>` (or `--merge` or
   `--rebase`, as your repository merges).
5. After a second server error (502, "Something went wrong while executing your query"), stop
   retrying and merge asynchronously:

       gh api -X PUT repos/<repo>/pulls/<n>/merge-async -f merge_method=squash -f sha=<full sha>

   (In a single-repo checkout, `{owner}/{repo}` works in place of `<repo>`.) It returns a `uuid`;
   poll `gh api repos/<repo>/pulls/<n>/merge-async/<uuid>` until `status` is `merged`.
6. Confirm on GitHub (`gh pr view <n> [-R <repo>] --json state,mergeCommit`) and record the commit
   on the board.

A stacked PR refuses `gh pr merge` and always goes by step 5, which also merges every open PR
below it in the stack. Check that each of those is approved and meant to merge first. What
failed during a GitHub incident, and what worked: `TESTED.md`, Merge a PR.

The bot's wording that `mergeable` reads: a review whose text says "a person must approve" (or "a
person approves", "need a person's approval") asks for a person; a review that starts "> This
review is of <sha>, but the PR moved on" is not counted.

## Cross-review with `agy`

Every worker's pre-push review rule and `bin/review` recipe (`--vendor claude|agy|copilot`, run
from a clean folder outside any git repository using `REVIEW.md` or the repository's review skill)
live in `RULES.md`, Pre-push reviews. For `agy`, `--project` (or `$BOARD_AGY_REVIEW_PROJECT`)
keeps review runs out of the workers' project and requires empty `projectResources` and permission
grants; `--title` labels the run in Remote Control. `bin/review --vendor copilot` adds an optional
GitHub Copilot CLI reviewer (defaults: `gpt-6.2-sol`, `high` reasoning effort, `--context
long_context`; tools restricted to `view`, `grep` and `glob`, `--sync-session=off`, AI credits
reported via `--usage-output-file`; `$BOARD_COPILOT` overrides the binary; the project-config
guard refuses `.copilot`, `copilot-instructions.md` and Copilot subpaths under `.github/` for
every vendor while leaving `.github/workflows/` and templates reviewable). When an orchestrator
state folder is known (`--state`, `$BOARD_REVIEW_STATE`, or auto-discovered from
`.agy-kit/report.json`, `.copilot-kit/report.json` or `BOARD.md`+`LOCAL.md`), `bin/review` appends
one JSON line for each finished run — and any failed run whose output still reported usage or
credits (failed runs without reported usage, such as timeouts, are not logged) — to
`<state>/review-usage.jsonl` (git-excluded in `<state>/.git/info/exclude`, best-effort under a
lock) with date, row (`--row`, `$BOARD_REVIEW_ROW`, or auto-discovered from `report.json` or
`<state>/BOARD.md`'s Active worktree column), vendor, model, effort, status, verdict, and usage
(Claude turns, tokens in/out, cache reads/writes and `cost_usd`; Copilot `ai_credits`; `agy` token
counts when present), stripping `BOARD_REVIEW_*` from the reviewer's environment and refusing any
state folder inside `<D>` or `<D>.review`. What was seen: `TESTED.md`, Cross-review with `agy`.

## Workers in `agy`

Inside Herdr, with Antigravity's `agy` CLI; off until `LOCAL.md` says `- agy workers: on`. The
worker runs in a pane of its worktree's Herdr workspace; the owner attaches by opening it. Its
row's Model cell names it: `agy gemini-4-neon` (an effort may follow). Then:

    board.py launch <name> --agent agy -w --brief <brief>

makes the worktree, stages `.agy-kit/` (brief, `RULES.md`, `WORKER.md` from `AGY_WORKER.md`,
`report` script), starts `agy --mode auto` as Herdr agent `<name>`, and sends `/rename <name>`
before the brief. Optional `LOCAL.md` lines: `- agy remote control: on` (passes `--remote-control`
and `--remote-control-name <name>` on launch and wake), `- agy project: <name or id>`
(`--project`), `- agy review project: <name or id>` (exports `BOARD_AGY_REVIEW_PROJECT`). Its deny
rules (a push to `main`, `herdr`) are speed bumps, not guards: auto mode leaves its sandbox
without asking.

- The worker reports with `python3 .agy-kit/report TAG "text"`: an inbox entry and, for every tag
  but `UPDATE`, a notice (Notices). Nothing is typed into this session's pane.
- `board.py alive`, `send`, `stop` (`--interrupt` sends Esc first, never into a prompt) and `wake`
  (refreshes `statusLine`) reach the worker by name. Typed text answers an open dialog, so the kit
  types nothing while one shows. That narrows the race without closing it: a dialog may open after
  the check, or before `agy`'s status line shows it.
- Workers message each other with the same script, `--to <worker> --file FILE`: the body lands in
  its worktree (`.agy-kit/messages/` for `agy`, `.copilot-kit/messages/` for `copilot`,
  `.kit-messages/` for Claude). A Claude worker's brief ("For this worker only") gives:
  `python3 <kit>/bin/agy-report --as <name> --address <ADDRESS file> --to <worker> --file FILE`.
  Relay an inbox entry "notice not typed" (`board.py send`) or "pass it on" (SendMessage) in one
  line, naming the file: the kit never types into a Claude worker's pane.
- `board.py send` defaults to `--wait 3600` (run in background). Code stamps every message (`send`,
  `report --to` notices) with sender, recipient, written and delivered times; `sends/` holds
  outcomes and notices (`board.py sweep`, `board.py sends --ack ID|--all`).
- **Hook-backed mailbox (`agy`, `copilot`, and `claude` workers)**: at `launch` and `wake`,
  worker-scoped hooks and mailboxes live in the runtime worker-state folder `<runtime_state>`
  (`$BOARD_AGY_STATE`, else `${XDG_STATE_HOME:-~/.local/state}/orchestrator-kit/agy`, separate from
  the `BOARD.md` state folder `<state>`): `agy` workers stage
  `<runtime_state>/agy-hooks/<name>/.agents/hooks.json` (`PreInvocation` + `Stop`, passed via
  `--add-dir`, outside the worktree and sibling to `mailbox/`), `copilot` workers wire
  `postToolUse`, `agentStop`, and `userPromptSubmitted` inside
  `<runtime_state>/copilot-plugins/<name>/hooks/hooks.json`, and `claude` workers stage
  `<runtime_state>/claude-hooks/<name>.json` (`PostToolUse`, `PostToolUseFailure`,
  `UserPromptSubmit`, `Stop`, passed via `--settings` at `launch` with row metadata in
  `<row>.meta.json`; `wake` refreshes the JSON file in place without passing `--settings` on
  `claude --bg --resume`, which retains saved options). All three invoke `bin/kit-mailbox-hook`
  (~4 ms POSIX `sh` fast path when empty; `mailbox_hook.py` under `flock` when unread). For `agy`
  and `copilot` workers, and for `claude` workers under an `agy` orchestrator (`SendMessage` over
  local UDS remains the first/primary route from a Claude orchestrator to a Claude worker),
  `board.py send` writes atomically to `<runtime_state>/mailbox/<name>/orch/` and polls
  `acks/<id>.json` without typing into the pane while a turn runs; when a dialog is open (`blocked`
  on Claude) or `--wait` expires while live, it exits 0 with `status: "queued"` (shown as `queued
  (unread)` in `board.py sends` and `board.py sweep` until `acks/<id>.json` appears, without waking
  `wait-notice`; explicit `board.py sends --ack <id>` withdraws an unacked orchestrator send from
  `orch/` after checking `seen.json` and provisional `pending-ups.json` under lock). When confirmed
  idle with no dialog after a brief grace window: `agy`/`copilot` type a single fixed wake nudge
  (`[kit notice] unread orchestrator mailbox message; read the injected message`, zero free text);
  `claude` drops a non-peer `wake_<id>.md` nudge into `.kit-messages/` when `board.py wait-message`
  is live (so the hook injects `orch/<id>.json` verbatim), else withdraws from `orch/` and falls
  back to stop-and-wake. Injected bodies are capped at 4 KiB UTF-8 (pointing to the full file for
  larger messages; serialized orchestrator messages are capped at 4 MiB) and framed per channel
  (`<<<ORCHESTRATOR MAILBOX START ...>>>` / `[ORCHESTRATOR MAILBOX | ...]` vs `| `-prefixed
  `[PEER WORKER NOTICE from <sender> | NOT A GO-AHEAD ...]`). Peer messages (`report --to`) ride
  the same hook for hook-enabled `agy`, `copilot`, and `claude` recipients (subagent tool events
  are ignored; peer delivery to a hook-enabled Claude worker whose `--peer` folder matches polls
  `acks/` and falls back to `claude_relay` / `pass it on` with `ack_id` if unread within `--wait`,
  still auto-promoting to `delivered` if acked later). Workers launched before this change (no
  `mailbox_hook` in their launch record, or no matching `claude-hooks/<row>.meta.json` for their
  Claude session id and account) fall back to legacy delivery (PTY typing for `agy`/`copilot`,
  `.kit-messages/` or stop-and-wake for `claude`) and say `no mailbox hook` in `send`'s output and
  log; `board.py wake` upgrades `agy`/`copilot` workers (seeding pre-existing peer files as seen so
  old messages are not replayed). `retire` and `done` remove `mailbox/<name>`, `agy-hooks/<name>`,
  `claude-hooks/<row>.meta.json` / `<name>.json`, and send records (including earlier replacement
  names, sparing names owned by another active row; manually resuming a retired Claude session
  whose saved `--settings` file was removed requires a fresh launch).
- `agy` trusts an exact path only: a worktree made by hand needs `<kit>/bin/agy-here [agy args]`,
  which trusts the current folder.
- **Orchestrator in `agy`**: `board.py start --agent agy` (or `orc start --agent agy`; defaults
  `gemini-4-carbon` at `high` effort, `--mode accept-edits`; optional `LOCAL.md` `- Orchestrator
  vendor:`, `- Orchestrator agy model: <model> [<effort>]`, `- Orchestrator agy effort:`,
  `- Orchestrator agy mode:`, `- Orchestrator agy project:` apart from `- agy project:`,
  `- Orchestrator agy allow stop: off`, `- Orchestrator memory index: <path>` read in place via
  `read_file` allow + `write_file` ask, not `--add-dir`). Under `accept-edits`, `allow` covers
  reads, board edits, briefs (`--out` confined to state, handoffs or the row's worktree, and
  git-ignored whenever outside state), launches
  (pinned to `--permission-mode auto`), sends, wakes, `board.py stop`, `herdr workspace close`,
  `board.py retire`, `done` and `account --check`; `ask` holds back `account switch` and
  `gh pr merge` (and bare `account` is not allowed); `deny` blocks `herdr workspace close --group`,
  `write_file` on `agy` state, force pushes and footguns (the kit, `.git` folders and `account.env`
  are writable, as for a Claude seat); GitHub writes, `git push`, `sbatch` and deletes stop in the
  pane. Changing seats is by hand (`start` refuses while the other seat's `ADDRESS` process lives;
  `board.py here --notify` writes `agy:<id>` + `agy pid:` outside the sandbox and notifies live
  workers). `wait-notice` also wakes on unread non-`UPDATE` inboxes (`board.py inbox --ack`). For
  Claude workers: `launch` honors `- Keep Warm: yes` / `--keepwarm` (arm, stop, settle, resume with
  brief; off by default) and stages `--settings <runtime_state>/claude-hooks/<name>.json`; `board.py send`
  delivers mid-turn via the mailbox hook (`orch/` + `acks/`), queues on open dialogs, wakes idle
  `board.py wait-message` (exempt from `idle()` checks) with a non-peer nudge, and falls back to
  stop-when-idle + `wake` when no wait is running (legacy pre-hook Claude workers keep direct
  `.kit-messages/` or stop-and-wake delivery); `board.py stop` stops an idle Claude worker.
- **Workers in `copilot`**: GitHub Copilot CLI workers in Herdr panes, off until `LOCAL.md` says
  `- copilot workers: on`. Row Model cell: `copilot <model> [<effort>]` (explicit model required;
  suffix `-cop` under `- vendor in names: on`). Launch with:

      board.py launch <name> --agent copilot -w --brief <brief>

  Stages `.copilot-kit/` (`BRIEF.md`, `RULES.md`, `WORKER.md` from `COPILOT_WORKER.md`, `report`,
  `report.json`) and a worker-scoped `--plugin-dir` guard (`bin/copilot-guard`, outside the
  worktree in the runtime worker-state folder `<runtime_state>/copilot-plugins/<name>/` —
  `$BOARD_AGY_STATE`, else `${XDG_STATE_HOME:-~/.local/state}/orchestrator-kit/agy`, separate from
  the `BOARD.md` state folder and never in `~/.copilot` or `.github/`), generates a
  session UUID (`--session-id`), starts `copilot --allow-all-tools --add-dir <git common dir>
  --deny-tool shell(herdr) --no-ask-user --no-auto-update --sync-session=off` as Herdr agent
  `<name>`, sends `/rename <name>` then the brief, and records the session id. Optional `LOCAL.md`
  lines: `- copilot allow all: on` (exports `COPILOT_ALLOW_ALL=true` for untrusted scratch folders
  only) and `- copilot sync session: on`. The worker reports with `python3 .copilot-kit/report TAG
  "text"` and messages peers with `--to <worker> --file FILE`. `alive`, `context`, `send`, `stop`
  (`--interrupt`), `wake` (`--resume <uuid>`), `retire` (`--close-workspace`) and `done` reach it
  by name, using Herdr `agent get` plus `$COPILOT_HOME/session-state/<uuid>/events.jsonl` to fail
  closed on open dialogs or active turns (independent of `~/.copilot/hooks/herdr-agent-state.sh`).
  No orchestrator seat (`start --agent copilot` is refused).

What was seen: `TESTED.md`, Workers in `agy`.

## Edit the board

`board.py`, run from the state folder; each call commits. A Worktree cell's folder is its first
backticked path (`worktree=`.claude/worktrees/orc-12``). Use `apply FILE` (a JSON list of
operations; `python3 board.py` shows the format) whenever a value holds quotes, `$` or more than a
few words, or for several changes at once. `board.py show --start` prints the compact start view
(open decisions in full, one short line per Active row, Watching by item only), and
`board.py show <name>` prints one Active row in full. `board.py check` says whether the
orchestrator can be cleared. `board.py renumber` takes the open decisions back to D1..Dn.

To watch the board in a terminal pane: `python3 -I <kit>/board_view.py` from the state folder. It
shows open prompts (`PROMPTS OPEN`, read from `watcher.json` without polling Herdr or `claude
agents`, preserving waited minutes and wrapping long targets on narrow panes, suppressing
unverified `open_unread` entries into a separate unread note, hidden when armed with none open, and
showing `Prompts open: no watcher armed` when missing/stale/dead; `--watcher PATH` overrides the
file), unsettled messages (`MESSAGES`, foldable, vendor-filtered under `agy`/`claude`/`copilot` and
shown under `all`/`you`/`live`, hidden when empty: pending, `queued (unread)`, and unacknowledged
failed/unsure sends read strictly read-only via `herdr_workers.read_sends` from `sends/` and
mailbox `acks/`/`orch/`), open decisions, Active rows grouped by state (with ages, PR status,
dimmed stopped rows, clickable section folding, blue `#N` / `repo#N` / `org/repo#N` links resolved
from `LOCAL.md`'s `## Repos` table and `- GitHub organization:` ahead of fork worktree origins
(consistent with `board.py` and `BOARD.template.md`, bare `#N` always refers to the default
repository while `repo#N` and `org/repo#N` resolve to the named repository), `o` row inspection and
`f` state/vendor filtering across `all`/`you`/`live`/`agy`/`claude`/`copilot`), and Watching; clicking any row (`PROMPTS OPEN`,
`MESSAGES`, `WAITING ON YOU`, Active rows, or `WATCHING`) opens its full detail page with clickable
links (`Esc`/`q`/`Enter` or clicking outside closes it); scrolls and reloads automatically when
`BOARD.md`, `DONE.md`, `LOCAL.md`, `watcher.json`, `sends/`, mailbox `acks/`/`orch/`, or usage
files change (prints once under `watch` or a pipe). Populate its optional `usage.json` footer (one
account per line in aligned columns: % used and reset countdowns on `5h`, `wk`, and `mo` for
Copilot; `LOW` at `>= 85%`) via `usage.py install` / `undo` (`REFERENCE.md`); interactive mode refreshes
stale Claude and Copilot accounts in the background via zero-spend `usage.py poll` (Claude
`/usage`, Copilot `account.getQuota`; disabled with `--no-poll` or `"poll": false` in
`usage-accounts.json`). What was seen: `TESTED.md`, Edit the board.

Several repositories: `LOCAL.md` may hold a `## Repos` table (`| Name | Checkout | GitHub | Notes |`,
the first row the default repository) and `- GitHub organization: <org>`, which fills an empty
GitHub cell as `<org>/<Name>`. A bare `#N` is always the default repository; `alpha#N`, or
`owner/name#N`, names another, and `row`, `apply`, `ask` and `watch` refuse a name not in the
table (`PR#45` stays a bare ref). `row <name> repo=alpha` gives a row its repository; `show`
prints it. Without the table, refs and `gh` work as before.

## Stop and remove

- `claude stop <short id>` stops a Claude session and keeps its conversation and worktree (`board.py
  stop <name> [--interrupt]` stops an `agy` or `copilot` worker, or an idle Claude worker from an
  `agy` seat). A stopped session receives no messages. The full id gives "No session matching".
- The daemon stops idle background sessions by itself, usually after about an hour.
- Wake a stopped Claude session from its folder with `claude --bg --resume <full session id>
  "<message>"` and no other flag; `board.py resume [--message-file FILE]` prints that line for
  each dead row. A resume of a session that is still running or stopping, or one with any launch
  flag (`-n`, `--model`, `--effort`), starts a copy under a new id: wait for the stop, and
  `claude rm` any copy. The full id is in the row's Session id cell.
- `claude rm <id>` removes the session entry, and its worktree if that is safe. It can print
  "removed" and leave the worktree; `board.py done` checks both.
- `board.py retire <session> --to DIR [--outcome TEXT] [--owner-agreed] [--close-workspace]
  [--dry-run]` closes out a finished row (`CHARTER.md`, When a worker finishes). It finds a Claude
  row's session entries by session id, by folder and by name (`<name>-2` too, unless that is
  another row). With `--close-workspace` inside Herdr, it closes the linked-worktree workspace
  when every pane runs only its shell. It moves the worktree's untracked and non-cache ignored
  files into DIR with `mv -n`, runs `claude rm` (or cleans up `agy`/`copilot` records and guard
  plugins), removes the worktree without `--force`, archives the handoff and moves the row to
  `DONE.md`. `--dry-run` prints the plan; `--also <short id>` takes an extra entry. It refuses a
  worktree whose commits are on no remote; after a squash merge whose branch GitHub deleted, check
  the PR merged, get the owner's word, and pass `--owner-agreed`. With `- Report list:` in
  `LOCAL.md`, it refuses while an entry names a file inside the worktree. For an `agy` or `copilot`
  row (or any row with un-superseded Herdr launch log, runtime state, or staged `.agy-kit` /
  `.copilot-kit` files), it checks Herdr liveness even when the vendor switch is off: running
  outside Herdr or missing a valid launch record fails closed (relaunch, remove leftover
  staged/state files after confirming stopped in Herdr, or pass `--force` to `done`); moving a
  stopped Herdr row to Claude requires a fresh Claude `board.py launch` inside Herdr to clear the
  old Herdr state.

## Daemon log

`daemon.log` in the Claude config folder (`~/.claude/daemon.log` by default) has one line per
background-session event, stamped in UTC. One `grep <short id>` answers "who woke this session,
and when":

- `bg claimed-spare <id> (shell)`: a new launch.
- `bg claimed-spare <id> (fleet)`: an existing session woken, as by `--resume`.
- `bg settled <id> (killed)`: stopped by `claude stop`.
- `bg retire <id>: <reason>, idle <time>`, then `bg settled <id> (done)`: the daemon stopped an
  idle session. `stale-spare` lines are the daemon's own spare processes; ignore them.
- `shutting down (cause=upgrade ...)`, then `daemon start`: a daemon restart (next section).

More on the log: `TESTED.md`, Daemon log.

## After a daemon restart

An update of Claude Code can restart the daemon and stop every background session. Shells and jobs
the workers started keep running (`agy` and `copilot` workers in Herdr panes are unaffected).
Signs: `board.py alive` opens with "MOST WORKERS ARE DEAD", a send fails with ENOENT, and `claude
agents --json` lists almost nothing.

As after a move to another machine (`CHARTER.md`, Node and restart), wake a worker only when work
arrives for it or the owner is about to attach: `board.py wake <name> --message-file FILE`, where
FILE carries the orchestrator's address. To keep updates from restarting the daemon mid-day, set
`"DISABLE_AUTOUPDATER": "1"` under `env` in `~/.claude/settings.json` and update at a quiet time
with `claude update`, then `claude respawn --all`. That setting covers every session of the user,
so it is the owner's choice.

## Switch the account

Optional, for an owner with more than one Claude Code account. An account is a config folder,
chosen by `CLAUDE_CONFIG_DIR` (default `~/.claude`). One account owns every Claude session at a
time: `account.env` in the state folder names it in one line, `CLAUDE_CONFIG_DIR=/abs/path` (plain
or in single quotes), and `board.py` runs every `claude` call, and prints every command, with that
value (`agy` and `copilot` workers have no Claude account and keep running). Without the file,
calls keep the caller's environment; an empty value or extra text on the line is refused. To
create it for the account in use, add `- Claude config folder: <absolute path>` to `LOCAL.md` and
commit: `board.py` writes `account.env` from that line on its next run. Start a Claude
orchestrator under the same account; the start skill's first step, `board.py account --check`,
stops a start under another one with a single question.

Read `TESTED.md`, Switch the account, before a first switch. Once per account folder, log in and
trust the checkout (or a parent folder of it) under it: `cd <checkout> &&
CLAUDE_CONFIG_DIR=<folder> claude`, `/login` if asked, accept the trust prompt, `/exit` — and the
orchestrator folder too, when `LOCAL.md` names one apart.

Workers resume under another account only when both accounts read the same transcripts. Before the
first switch, with no session running, make the second account's `projects/` a link to the
first's: move any files it holds into the first's, then `rm -r <folder two>/projects && ln -s
<folder one>/projects <folder two>/projects`. Without the link, `switch` warns, and each worker
starts afresh from its handoff after the switch.

Put the `orc` command in a folder on your `PATH` (here `~/bin`, which must exist). `--account`
names each account and writes `- Claude accounts:` into `LOCAL.md`:

    <kit>/setup.sh --install-bin ~/bin --state <state folder> --account work=<folder one> --account personal=<folder two>

Then, at an idle time, from any folder:

    orc status                          # the account in force, each live row's, what is listed
    orc switch personal --dry-run       # the checks; nothing changes
    orc switch personal                 # asks first, at a terminal
    orc start                           # after /exit in a Claude orchestrator: the new one
    orc agents | attach ID | stop ID    # claude under the account that lists the session

The switch refuses while any check fails: not logged in, the checkout (or orchestrator folder) not
trusted, another machine than `LOCAL.md`'s node, uncommitted state, a worker that is not idle (a
turn, a queued message after the last turn, or a background task other than `wait-message` still
running), a live session no account lists, a Claude row still holding `agy`/`copilot` launch state,
or a live Claude session whose Model cell was changed to another or refused vendor. Once agreed, it
stops each idle Claude worker, sets its row to stopped, writes `LOCAL.md` and `account.env`, and
prints what is left.

## Herdr

Optional, for an owner who runs the orchestrator inside Herdr, a terminal multiplexer, and wants
each worker's workspace nested under the orchestrator's (required for `agy` and `copilot`
workers). Run `herdr <group>` with no subcommand for the installed syntax.

- **Every worker gets a worktree.** Herdr nests a workspace only for a linked worktree of the same
  repository, so start every worker with `-w`.
- **Launch** as in Start a worker (or Workers in `agy`): with `HERDR_ENV=1`, `board.py launch`
  opens the worktree's workspace (`herdr worktree open --cwd <checkout> --path <worktree> --label
  <label> --no-focus`; label `--label`, default the worker's name), checks `is_linked_worktree`,
  and attaches a Claude session (`herdr pane run <pane> "claude attach <short id>"`) or starts an
  `agy`/`copilot` agent in its pane. A workspace already open on the worktree is kept. `board.py
  wake` attaches or restarts the same way. Closing a workspace ends only a Claude attach.
- **Prompts** to Claude go by socket, not by `herdr agent prompt`, which a dialog can take.
- **A Claude session started inside a pane** (`herdr agent start --kind claude`) dies when its
  pane closes and is missing from `claude agents`, so `claude stop`, `claude rm` and `retire` do
  not find it (`TESTED.md`, Workers in `agy`). Start workers with `board.py launch` instead.
- **Close-out**: `board.py retire <session> --to DIR --close-workspace` (which closes the
  linked-worktree workspace when every pane runs only its shell), or `herdr workspace close <id>`
  then `board.py retire`. `herdr workspace close` keeps the folder and the branch; `herdr worktree
  remove` deletes the folder with its untracked files.

## Shell gotchas

If `rm` or `cp` is aliased to prompt (`-i`), a non-interactive command hangs: use `\rm -f` and
`\cp`. Your own gotchas go in `LOCAL.md` or `BRIEF_RULES.md`.
