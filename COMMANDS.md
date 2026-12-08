# Commands

The commands the orchestrator runs, in the form they were tested. Run `claude` and `gh` from the
main checkout (path in `LOCAL.md`) and `board.py` from the state folder; `board.py launch` runs
`claude` in the right folder itself. `board.py` below stands for `python3 <kit>/board.py`; with
no arguments it lists every command.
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
  `auto` is the default (`SETUP.md`, step 6). A worker cannot see its own effort level; trust
  the flag.
- `--dry-run` prints the commands and starts nothing. `launch` writes only the row's Session id
  cell and the worker's log. A failed step stops it and says what to look at.

What it runs:

    claude --bg -n <name> -w <name> --model claude-opus-5-5 --effort medium \
      --permission-mode auto --remote-control <name> "<the message below>"
    # read the full id from `claude agents --all --json` and record it in the row
    # with HERDR_ENV=1: open the worktree's workspace and attach the session (Herdr, below)
    # print the session's socket

The message names the brief, and the worker's one-line reply confirms the brief landed:

    your brief is the file <brief path>; read it in full and follow it as your starting prompt.
    You are <name>, in the worktree <worktree> (enter it first). Reply to <ADDRESS's first line>
    (also the first line of the ADDRESS file the brief names) with one line once you have read it.

With Keep Warm on (next section), the launch prompt is `/keepwarm 8h` instead, and `launch` ends
by printing the socket and a `message:` line: send that line with `SendMessage` to the socket,
from a Claude session (the orchestrator). A slash command and a message cannot share one prompt, and `claude` has no command that
sends a message to a session.

- `<name>` is `orc-<issue>` or `orc-<topic>` (`CHARTER.md`, Workers).
- `claude --bg` prints a short id. `claude attach` and `claude logs` take the name too;
  `claude stop` and `claude rm` take only the short id, which `board.py claude stop <name>` looks
  up for you. The full id, for the Session id cell, is `sessionId` in `claude agents --all --json`.
- The worker loads the main checkout's `CLAUDE.md` and `CLAUDE.local.md` and sees its skills.

Why the brief is never sent by a stop and a resume: `TESTED.md`, Start a worker.

## Keep Warm

Optional, and only with a plugin that provides a `/keepwarm` command; none ships with this kit.
It keeps a worker's prompt
cache warm for a fixed window (8 hours from launch) by pinging after each idle stretch, so a worker
woken during the day reads its cache instead of re-writing it. Turn it on with `- Keep Warm: yes`
in `LOCAL.md`, or per launch with `--keepwarm`; `--no-keepwarm` turns it off for one launch.
`launch` then waits for `keepwarm on for` in the transcript before printing the message. What
the window survives: `TESTED.md`, Keep Warm.

## Wake a worker

    board.py wake <name> [--message-file FILE]

It resumes the row's session with the line `board.py resume` prints (without FILE, the message
asks for one line back), reads the transcript for a turn, attaches the session in Herdr when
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

`<map>` is the only value to fill in: `gh` fills `{owner}` and `{repo}` from the checkout it runs
in. No output means no ticket is takeable (a claimed ticket has an assignee).

## Follow a worker

- `board.py alive`: each row's session, live or dead, and its socket. It finds a session by the
  folder its process holds open, then by a process with a socket in the row's worktree ("found by
  its folder"), then in `claude agents --json`. A listed entry that no process holds, woken over
  10 minutes ago, is stale: it is printed with its stop line, not counted as live. Stop it before
  a wake.
- `claude agents --json`: `id`, `sessionId`, `name`, `cwd`, `kind`, `state`, `startedAt` for
  sessions working or waiting on input. `--all` adds idle and stopped ones until `claude rm`.
- Workers message when they need a go-ahead, are blocked or are done, so leave
  `notify_when_idle` off. A worker that has gone quiet shows at a sweep as live but idle.
- `claude logs <id>` prints raw terminal drawing; ask the worker instead.
- The owner opens a worker with `claude attach <name>`, or through Remote Control.

## Address a worker

Send by socket address first, and by name only when that fails.

- To the orchestrator: the `uds:` line of `ADDRESS` in the state folder, which `board.py here`
  writes at every start.
- To a worker: the `uds:<socket dir>/<pid>.sock` that `board.py alive` prints for each live row.
  A worker replies to the address a message came from.

A send by socket needs nothing else. A send by name works only through Remote Control, and only
under the session's Remote Control name. So start every session, the orchestrator included, with
`--remote-control` set to the same name as `-n`:

    claude -n orchestrator --remote-control orchestrator

`board.py start` runs that line, with `LOCAL.md`'s permission mode, model and effort, and types
`/orchestrator`. It refuses inside a Claude session, on a machine other than `LOCAL.md`'s node, and
while the process that `ADDRESS` names still holds its socket. After a reboot or a move to another
machine, `board.py start --restarted` skips the last two checks.

When `ListAgents` says Remote Control is off, the sweep report says so in one line and work goes
on by socket. The owner turns it on (`/remote-control`) only to attach from elsewhere. What
names, Remote Control and sockets did in tests: `TESTED.md`, Address a worker.

## Sweep

    board.py sweep [--since "YYYY-MM-DD HH:MM"]

From the state folder, it runs the charter's sweep in one read and prints a line or two per
source: this session's socket against `ADDRESS`, `alive`, `context`, the agents listing, `inbox`,
`sync`'s differences, bot reviews not on a PR's head, `reviews`, Slurm jobs (only where `squeue`
exists), each map's frontier, each Watching row as a checklist line with the issues and PRs it
names read from GitHub, each open decision that names a closed or merged `#N`, and each worktree
handoff (`HANDOFF*.md` at the worktree's root or up to two folders down) that is not placed or is
newer than its placed copy. Details come only for what needs a look. A source that fails prints
one line and the rest runs. It writes nothing; a socket that differs from `ADDRESS` is reported,
and running `here` stays the orchestrator's call.

## Read PRs

Each is one `gh api graphql` read, prints facts and changes nothing. Use them instead of loops of
`gh pr view`.

    board.py pr 12 15 18      # one line per PR, then one per PR whose bot review is not on its head
    board.py reviews          # every open PR that requests your review

`pr` gives state, base, head, `behind` or `clean`, the review decision, each reviewer's latest
review and the commit it is on, the requested reviewers and the failing checks. The review bot is
`LOCAL.md`'s `- Review bot:`, if any; its review counts only when it was not dismissed and not
posted as a comment because the head moved. `reviews` reads every open PR, page by page; "your"
is the login `gh` runs as.

## Merge a PR

Only for a merge the owner approved. Run `gh` from the main checkout.

1. `board.py mergeable <n>` prints what to read: state, behind or clean, the review bot's latest
   review and whether it approves the head or says a person must approve, each person's latest
   review, required checks, unresolved threads, the stack. Go on only when the PR is approved,
   green and every thread is resolved. A required check that has not started is not listed, so
   "none reported" is not "pass".
2. If the merge state is `BEHIND`, update the branch once: `gh pr update-branch <n>`.
3. Wait for the checks on the new head (`gh pr checks <n> --watch`), then read `headRefOid`
   again: the merge is pinned to that full sha.
4. Merge: `gh pr merge <n> --squash --match-head-commit <full sha>` (or `--merge` or `--rebase`,
   as your repository merges).
5. After a second server error (502, "Something went wrong while executing your query"), stop
   retrying and merge asynchronously:

       gh api -X PUT repos/{owner}/{repo}/pulls/<n>/merge-async -f merge_method=squash -f sha=<full sha>

   It returns a `uuid`; poll `gh api repos/{owner}/{repo}/pulls/<n>/merge-async/<uuid>` until
   `status` is `merged`.
6. Confirm on GitHub (`gh pr view <n> --json state,mergeCommit`) and record the commit on the board.

A stacked PR refuses `gh pr merge` and always goes by step 5, which also merges every open PR
below it in the stack. Check that each of those is approved and meant to merge first. What
failed during a GitHub incident, and what worked: `TESTED.md`, Merge a PR.

The bot's wording that `mergeable` reads: a review whose text says "a person must approve" (or "a
person approves", "need a person's approval") asks for a person; a review that starts "> This
review is of <sha>, but the PR moved on" is not counted.

## Second-vendor review

Optional: a review by another vendor's model beside the independent Claude review, never in place
of it (`RULES.md`, Reviews). Tested with Google's Antigravity CLI, `agy`. A run sends the files of
its folder to that vendor, so:

1. Make the run folder outside any git repository (`git -C <folder> rev-parse` must fail).
2. Put in only the files the prompt names: `diff.patch` (`gh pr diff <n>`, or `git diff
   origin/main` before the PR exists), `pr.json` (the title and body), `issue.txt`, the changed
   files under `files/`, and the kit's `REVIEW.md`.
3. Read each file first: nothing private (a credential, a machine path, data that must not leave)
   goes in.
4. From the folder:

       D='{"permissions":{"deny":["command(gh)"]}}'
       agy --model <model> --mode plan --settings "$D" --output-format json --print-timeout 15m -p "Follow the
       review instructions in REVIEW.md. Review the pull request whose diff is diff.patch, whose
       title and body are in pr.json and whose issue is issue.txt; the changed files are under
       files/. Do not run shell commands. Return a verdict and your findings, most serious first." > review_agy.json

For a plan or a spec: the same flags, with the prompt "Read <files>. Do not run shell commands.
Say what is wrong, missing or risky in this plan, most serious first."

Keep plan mode, the named files, "Do not run shell commands", `-p` last and the `gh` deny: they are
the guards (`TESTED.md`, Second-vendor review). Another vendor's CLI works the same way if it has a
read-only mode.

## Edit the board

`board.py`, run from the state folder; each call commits. Use `apply FILE` (a JSON list of
operations; `python3 board.py` shows the format) whenever a value holds quotes, `$` or more than a
few words, or for several changes at once. `board.py check` says whether the orchestrator can be
cleared. `board.py renumber` takes the open decisions back to D1..Dn.

To watch the board in a terminal pane: `python3 -I <kit>/board_view.py` from the state folder.
It shows open decisions in full, then one or two lines per Active row, then Watching, scrolls
(j/k, PgUp/PgDn, g/G, q) and reloads when `BOARD.md` changes. `--plain` prints it once.

## Stop and remove

- `claude stop <short id>` stops a session and keeps its conversation and worktree. A stopped
  session receives no messages. The full id gives "No session matching".
- The daemon stops idle background sessions by itself, usually after about an hour.
- Wake a stopped session from its folder with `claude --bg --resume <full session id>
  "<message>"` and no other flag; `board.py resume [--message-file FILE]` prints that line for
  each dead row. A resume of a session that is still running or stopping, or one with any launch
  flag (`-n`, `--model`, `--effort`), starts a copy under a new id: wait for the stop, and
  `claude rm` any copy. The full id is in the row's Session id cell.
- `claude rm <id>` removes the session entry, and its worktree if that is safe. It can print
  "removed" and leave the worktree; `board.py done` checks both.
- `board.py retire <session> --to DIR [--outcome TEXT] [--owner-agreed] [--dry-run]` closes out a finished row
  (`CHARTER.md`, When a worker finishes). It finds the row's session entries by session id, by
  folder and by name (`<name>-2` too, unless that is another row). It moves the worktree's
  untracked and ignored files (caches aside) into DIR with `mv -n`, runs `claude rm`, removes the
  worktree without `--force`, archives the handoff and moves the row to `DONE.md`. `--dry-run`
  prints the plan, including entries named like the row's that it leaves; `--also <short id>`
  takes one. It stops at the first step that fails and says what is left. It refuses a worktree
  whose commits are on no remote; after a squash merge whose branch GitHub deleted, check the PR
  merged, get the owner's word, and pass `--owner-agreed` (the branch itself stays). With `- Report list:`
  in `LOCAL.md` (a YAML file of `file:` entries; `setup.sh --reports`), it refuses while an entry
  names a file inside the worktree.

## Daemon log

`daemon.log` in the Claude config folder (`~/.claude/daemon.log` by default) has one line per
background-session event, stamped in UTC. One
`grep <short id>` answers "who woke this session, and when":

- `bg claimed-spare <id> (shell)`: a new launch.
- `bg claimed-spare <id> (fleet)`: an existing session woken, as by `--resume`.
- `bg settled <id> (killed)`: stopped by `claude stop`.
- `bg retire <id>: <reason>, idle <time>`, then `bg settled <id> (done)`: the daemon stopped an
  idle session. `stale-spare` lines are the daemon's own spare processes; ignore them.
- `shutting down (cause=upgrade ...)`, then `daemon start`: a daemon restart (next section).

More on the log: `TESTED.md`, Daemon log.

## After a daemon restart

An update of Claude Code can restart the daemon and stop every background session. Shells and jobs
the workers started keep running. Signs: `board.py alive` opens with "MOST WORKERS ARE DEAD", a
send fails with ENOENT, and `claude agents --json` lists almost nothing.

As after a move to another machine (`CHARTER.md`, Node and restart), wake a worker only when work
arrives for it or the owner is about to attach: `board.py wake <name> --message-file FILE`, where
FILE carries the orchestrator's address. To keep updates from restarting the daemon mid-day, set
`"DISABLE_AUTOUPDATER": "1"` under `env` in `~/.claude/settings.json` and update at a quiet time
with `claude update`, then `claude respawn --all`. That setting covers every session of the user,
so it is the owner's choice.

## Switch the account

Optional, for an owner with more than one Claude Code account. An account is a config folder,
chosen by `CLAUDE_CONFIG_DIR` (default `~/.claude`). One account owns every session at a time:
`account.env` in the state folder names it in one line, `CLAUDE_CONFIG_DIR=/abs/path` (plain or in
single quotes), and `board.py` runs every `claude` call, and prints every command, with that value.
Without the file, calls keep the caller's environment. To create it for the account in use, add
`- Claude config folder: <absolute path>` to `LOCAL.md` and commit: `board.py` writes the file from
that line on its next run (`switch` refuses a move to the account already in use). Start the orchestrator under the same
account; the start skill's first step, `board.py account --check`, stops a start under another
one with a single question.

Read `TESTED.md`, Switch the account, before a first switch. Once per account folder, log in and
trust the checkout under it: `cd <checkout> &&
CLAUDE_CONFIG_DIR=<folder> claude`, `/login` if asked, accept the trust prompt, `/exit`.

Workers resume under another account only when both accounts read the same transcripts. Before
the first switch, with no session running, make the second account's `projects/` a link to the
first's: move any files it holds into the first's, then `rm -r <folder two>/projects && ln -s
<folder one>/projects <folder two>/projects`. Without the link, `switch` warns, and each worker
starts afresh from its handoff after the switch.

Put the `orc` command in a folder on your `PATH` (here `~/bin`, which must exist). `--account`
names each account and writes the `- Claude accounts:` line into `LOCAL.md`, in the form
``- Claude accounts: work `/abs/folder/one`, personal `/abs/folder/two` ``:

    <kit>/setup.sh --install-bin ~/bin --state <state folder> --account work=<folder one> --account personal=<folder two>

Then, at an idle time, from any folder:

    orc status                          # the account in force, each live row's, what is listed
    orc switch personal --dry-run       # the checks; nothing changes
    orc switch personal                 # asks first, at a terminal
    orc start                           # after /exit in the old orchestrator: the new one
    orc agents | attach ID | stop ID    # claude under the account that lists the session

The switch refuses while any check fails: not logged in, the checkout not trusted, another machine
than `LOCAL.md`'s node, uncommitted state, a worker that is not idle (a turn or a background task
still running), or a live session no account lists. Once agreed, it stops each idle worker, sets
its row to stopped, writes `LOCAL.md` and `account.env`, and prints what is left: `/exit` the
orchestrator, `orc start` from a plain terminal, then `board.py here` and `board.py alive` in the
new one. With a shared `projects/`, wake workers with `board.py resume`'s lines; each re-writes its
cache once. A session new
to an account comes back without Remote Control and at the default effort: type
`/remote-control <name>` in it to turn Remote Control on, and never send it `/effort`, which saves
a default for every session.

## Herdr

Optional, for an owner who runs the orchestrator inside Herdr, a terminal multiplexer, and wants
each worker's workspace nested under the orchestrator's. Run `herdr <group>` with no subcommand
for the installed syntax.

- **Every worker gets a worktree.** Herdr nests a workspace only for a linked worktree of the same
  repository, so start every worker with `-w`.
- **Launch** as in Start a worker: with `HERDR_ENV=1`, `board.py launch` opens the worktree's
  workspace (`herdr worktree open --cwd <checkout> --path <worktree> --label <label> --no-focus`;
  label `--label`, default the worker's name), checks `is_linked_worktree`, and attaches the
  session in its pane (`herdr pane run <pane> "claude attach <short id>"`). A workspace already
  open on the worktree is kept. `board.py wake` attaches the same way. Closing the workspace ends
  only the attach; the session keeps running.
- **Prompts** go by socket, not by `herdr agent prompt`, which a dialog in the session can take.
- **A session started inside a pane** (`herdr agent start`) dies when its pane closes and is
  missing from `claude agents`, so `claude stop`, `claude rm` and `retire` do not find it. Start
  workers with `board.py launch` instead.
- **Close-out**: `herdr workspace close <id>`, then `board.py retire`, which refuses while a
  workspace is open on the worktree. `herdr workspace close` keeps the folder and the branch;
  `herdr worktree remove` deletes the folder with its untracked files.

## Shell gotchas

If `rm` or `cp` is aliased to prompt (`-i`), a non-interactive command hangs: use `\rm -f` and
`\cp`. Your own gotchas go in `LOCAL.md`.
