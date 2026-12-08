# Setup guide

From an empty machine to an orchestrator with its first worker, in nine steps. Each step gives the
exact command and what you should see. A person can read it top to bottom. An agent can carry out
steps 1 to 6 literally and then stops: steps 7 to 9 happen in an interactive Claude Code session
that the owner opens and talks to. Placeholders are in angle brackets: `<checkout>` is the
absolute path of your repository's main checkout, `<kit>` the absolute path of this kit.

## What you need

| Need | Check | Notes |
|---|---|---|
| Linux with bash, GNU coreutils, `grep`, `sed`, `awk`, `hostname`, `iconv` and `locale` | `uname -s` says `Linux` | `realpath -m` and `/proc` are used. macOS is not supported yet. |
| git 2.31 or later, with a global identity | `git --version`; `git config --global user.name` and `git config --global user.email` each print a value | the state folder is a local git repository, and every board change is a commit. Set the identity with `git config --global`: one set only inside the checkout does not reach the state folder. |
| Python 3.7 or later, or 3.6 under a UTF-8 locale | `python3 --version`; for 3.6, `locale` shows a UTF-8 `LANG` (such as `C.UTF-8`) | standard library only, nothing to install |
| GitHub CLI, signed in | `gh auth status` | every GitHub read and write goes through `gh`. With two GitHub remotes, run `gh repo set-default` once in the checkout. |
| Claude Code with background sessions and Remote Control, signed in | `claude agents --help` prints help; `claude --help` lists `--bg` and `--remote-control`; `claude auth status` shows `"loggedIn": true` | tested on 2.1.325 to 2.1.337 |
| A clone of your GitHub repository | `git -C <checkout> remote -v` lists `github.com` | its main checkout, not a worktree. The texts assume the default branch is `main`; if yours is another, read `origin/main` as `origin/<yours>`, and tell the workers in step 6. |

Optional parts, each skippable without breaking anything:

- **Herdr**, a terminal multiplexer: nests each worker's workspace under the orchestrator's
  (`COMMANDS.md`, Herdr).
- **A second Claude account**: switch every session between accounts (`COMMANDS.md`, Switch the
  account).
- **A second vendor's CLI** (tested with Google's `agy`): a second review beside the Claude one
  (`COMMANDS.md`, Second-vendor review).
- **A Keep Warm plugin**, one that provides a `/keepwarm` command; none ships with this kit. It
  keeps idle workers' prompt caches warm (`COMMANDS.md`, Keep Warm).
- **Slurm**: when `squeue` exists, the sweep lists your jobs that no board row names.

## 1. Clone the kit

Anywhere outside your repository:

    git clone https://github.com/mjz1/agent-orchestrator-kit.git ~/agent-orchestrator-kit

`<kit>` is now that folder's absolute path, which `realpath ~/agent-orchestrator-kit` prints.

## 2. Run the kit's tests

    cd <kit>
    for t in tests/test_*.py; do python3 -I "$t" || echo "FAILED: $t"; done

They need no network and no Claude Code, and take about two minutes: give the command a timeout
of five minutes or more. Each file ends with `OK`;
no `FAILED:` line may appear. A failure here means the
machine lacks something from the table above: fix that before going on.

## 3. Run setup

From inside your main checkout:

    cd <checkout>
    <kit>/setup.sh --owner "<your name>"

It prints each file it writes, then a paragraph that begins `Done. Check LOCAL.md first` and gives
two start lines for step 7. It creates, all untracked:

- `.orchestrator/state/`: your state folder, a local git repository that is never pushed, with
  `LOCAL.md` (your settings) and an empty `BOARD.md`;
- `.orchestrator/handoffs/`: your handoffs folder, with `INDEX.md`, `active/` and `archive/`;
- `.claude/skills/orchestrator/SKILL.md`: the `/orchestrator` skill, which points at the state folder.

It adds those folders, and the files workers leave at their worktree's root (`/INBOX_*.md`,
`/DECISIONS_*.md`, `/HANDOFF*.md`), to `.git/info/exclude`, so they never show in `git status`.
`--state DIR` and `--handoffs DIR` put the folders elsewhere. A rerun keeps an existing board,
`LOCAL.md` and handoff index (it commits any uncommitted edits to the board and `LOCAL.md`), and
rewrites only the skill.

## 4. Check the board

    cd <checkout>/.orchestrator/state
    python3 <kit>/board.py show

You should see `BOARD.md: no open decisions, no Active rows, nothing watched.`: a working, empty
board. `python3 <kit>/board.py` with no arguments prints every command.

## 5. Read the rules

The orchestrator follows `CHARTER.md`; every worker follows `RULES.md`. Read both before the first
start: they are the contract between you, the orchestrator and the workers (who asks whom, for
what, and where each thing is written). Anything you want different for yourself goes in
`LOCAL.md` (next step), not in the kit.

## 6. Fill in LOCAL.md

`setup.sh` filled the required values. Open `<checkout>/.orchestrator/state/LOCAL.md` and check
them. Most optional settings are a line whose value is `none`, which means off: replace `none`
with a value to turn it on. A setting with no line (the report list, the account lines) is off
until you add the line, in the form `- <Name>: <value>`, such as `- Report list: /abs/reports.yaml`.
`board.py` reads only lines that start with `- `.

| Line | Needed | What it takes |
|---|---|---|
| `- Owner:` | yes | your name, as workers address you |
| `- Node:` | yes | `hostname \| cut -d. -f1` (the hostname up to its first dot) of the machine the sessions run on (`CHARTER.md`, Node and restart) |
| `- Main checkout:` | yes | `<checkout>`; workers' worktrees go under its `.claude/worktrees/` |
| `- Kit:` | yes | `<kit>` |
| `- State folder (this one):` | yes | this folder |
| `- Handoffs folder:` | yes | where handoffs are placed (`HANDOFFS.md`) |
| `- Handoff rules:` | yes | `<kit>/HANDOFFS.md`, or your own rules file |
| `- Review bot:` | no | the GitHub login of a bot that reviews PRs. `mergeable` then reports its review apart from people's, and `pr` and the sweep flag a bot review that is not on the PR's head; `mergeable` reads the bot's text as `COMMANDS.md`, Merge a PR, describes. |
| `- Keep Warm:` | no | `yes` to launch workers with `/keepwarm 8h` (needs the plugin; `COMMANDS.md`, Keep Warm) |
| `- Permission mode:` | no | the permission mode `board.py launch` gives workers and `board.py start` gives the orchestrator (below the table); `none` gives workers `auto` and the orchestrator Claude Code's default |
| `- Worker model:`, `- Worker effort:` | no | `board.py launch`'s defaults; `none` means `claude-opus-5-5` and `medium` |
| `- Orchestrator model:`, `- Orchestrator effort:` | no | the model and effort `board.py start` (step 7) adds to the orchestrator's start line |
| `- Report list:` | no | the absolute path of a YAML file of `file:` entries, such as reports you publish from worktrees; `retire` refuses to remove a worktree an entry points into. Write the path on the line (`setup.sh --reports FILE` does it only on a first setup). |
| `- Claude config folder:`, `- Claude accounts:` | no | only with several Claude accounts; leave them out with one. To pin the account you use now, add `- Claude config folder: <absolute path>` and commit: on its next run `board.py` writes `account.env` from it, and that file decides from then on (`setup.sh --claude-config DIR` does the same on a first setup). `setup.sh --install-bin DIR --account NAME=FOLDER`, with one `--account` per account in a single call, run after step 3 with `LOCAL.md` committed and `DIR` an existing folder on your `PATH`, writes `- Claude accounts:` and the `orc` command (`COMMANDS.md`, Switch the account). Every later change of account goes through `board.py account switch` (`COMMANDS.md`, Switch the account). |
| `- #<n> [map] <words>` | no | one line per parent issue whose sub-issues the sweep lists as ready to take (`COMMANDS.md`, Maps) |

**The permission mode.** Workers run unattended, in the background: a mode that asks before each
action (such as `manual` or `acceptEdits`) stops a worker at its first prompt until you attach to
it. Hence `none` gives workers `auto`. Set the line to another of the modes `claude --help` lists
for `--permission-mode` only if you will answer workers' prompts. The orchestrator, which you talk
to, gets the same value, or Claude Code's default when the line is `none`.

Under `## Notes`, a line that begins `- Briefs also carry` (at the start of the line) is copied
word for word into every brief, so every worker follows it, such as
`- Briefs also carry: run the linters before every commit.` If your default branch is not
`main`, add one, on a single line:

    - Briefs also carry: the default branch is <yours>; read origin/main as origin/<yours>.

Owners put there, for example, which reviews run before a push, the shell aliases to avoid, and
how `check_post.py` should run for this repository (`--summary-heading`, `--path`, the limits).

If you changed anything, commit it:

    git -C <checkout>/.orchestrator/state commit -am "LOCAL.md: my settings"

An agent following this guide stops here and hands over to the owner.

## 7. Start the orchestrator

In a terminal (not inside a Claude Code session):

    python3 <kit>/board.py --board <checkout>/.orchestrator/state/BOARD.md start

It starts the session named `orchestrator` in the main checkout, with Remote Control on, the
permission mode, model and effort from `LOCAL.md`, and `/orchestrator` typed for you; `--dry-run`
prints the line instead. By hand, the same is `cd <checkout>` then `claude -n orchestrator
--remote-control orchestrator`, plus `--permission-mode`, `--model` and `--effort` for each of
those `LOCAL.md` sets, with `CLAUDE_CONFIG_DIR=<folder>` in front when an account is pinned, then
`/orchestrator` typed in the session. `setup.sh` printed both lines at its end, with the values
`LOCAL.md` had then. After step 6, this prints the line with your values:

    python3 <kit>/board.py --board <checkout>/.orchestrator/state/BOARD.md start --dry-run

Answer the workspace trust prompt if it appears. The skill reads `LOCAL.md`, `BOARD.md`,
`CHARTER.md` and `COMMANDS.md`, writes this session's address to `ADDRESS` (`board.py here`), runs
the sweep, and reports with tags such as `UPDATE`. Keep this session open: it is the one you talk
to.

## 8. Start the first worker

Tell the orchestrator what to do, for example: "Start a worker on issue #12: fix the failing test;
result by files plus a decision row; pre-approve pushing the branch." It asks what it needs (the
close-out items to pre-approve, how the result reaches you), then, from the state folder, with
`board.py` standing for `python3 <kit>/board.py`:

1. adds the row: `board.py row orc-12 "kind=issue-bound; result: files" worktree=.claude/worktrees/orc-12 issues=#12 state=running`;
2. writes a draft from `BRIEF_TEMPLATE.md`, outside the state folder, and fills each `<...>`;
   `board.py brief orc-12 --from <draft> --out briefs/orc-12.md` then fills each `{...}` and
   warns about any `<...>` left;
3. launches it: `board.py launch orc-12 --brief briefs/orc-12.md -w`, with `--dry-run` first to
   print the exact `claude --bg` line and start nothing;
4. waits for the worker's one-line reply, which confirms it read the brief.

You can run these commands yourself too, while the orchestrator is running: the worker replies to
the address in `ADDRESS`, which the running orchestrator wrote. With Keep Warm on, leave `launch`
to the orchestrator: the brief then goes by a message that only a Claude session can send. The
worker works in its own worktree (`<checkout>/.claude/worktrees/orc-12`), messages the orchestrator
when it needs your go-ahead, is blocked or is done, and writes a handoff before it goes idle. To
talk to it directly: `claude attach orc-12`.

## 9. Day to day

- Ask the orchestrator for a sweep whenever you want the state of things; it reports decisions
  first. Answer a decision by its number ("D3: yes").
- Watch the board in a spare terminal: `cd <checkout>/.orchestrator/state && python3 -I
  <kit>/board_view.py`.
- When a worker's PR has merged, the orchestrator retires the row (`board.py retire`), which moves
  the worktree's leftover files to a folder you name and removes the worktree.
- After a reboot, or on another machine, start the orchestrator again with `board.py start
  --restarted` (step 7): it skips the checks for a running orchestrator and for the machine named
  in `LOCAL.md`, and `/orchestrator` then moves the board to this machine (`CHARTER.md`, Node and
  restart). The board holds the state; workers are woken only when work arrives for them.

## What is left for you to decide

The kit sets the mechanics. These choices are yours, and its defaults are only a starting point:

- which actions to pre-approve, per worker, at dispatch (`CHARTER.md`, Approvals);
- the permission mode the sessions run in, and the model and effort per worker (`--model`,
  `--effort`);
- the style of GitHub text: `check_post.py` defaults to at most 250 words outside `<details>`, a
  60-character title and `## Summary` as a PR's or issue's first line. Change these with its
  flags (`--max-words`, `--max-title`, `--summary-heading`) in a "Briefs also carry" note, to
  match your repository's PR template. It always refuses a generated-by footer;
- how PRs merge: `COMMANDS.md`, Merge a PR, uses squash merges; use your repository's method;
- whether to use a review bot, a second-vendor review, Keep Warm, Herdr or a second account;
- how many workers run at once (the charter's guideline is 10) and what jobs they may start;
- your own rules for every worker ("Briefs also carry" notes in `LOCAL.md`).

## Not included yet

- **Workers from other vendors.** Every worker is a Claude Code session. A second vendor's model
  only reviews; it does not take work from the board.
- **macOS and Windows.** Liveness and sockets are read from `/proc`, and `setup.sh` uses GNU
  `realpath -m`.
- **Several orchestrators on one machine.** The session names `orchestrator` and `orc-<name>`
  are fixed, so two repositories on one machine would share names. Messages by socket still
  reach the right session, but sends by name and the sweep's listing of `orc-` sessions do not
  tell the two apart.
- **A team board.** The state folder is one person's, and is never pushed.
- **Caches of other languages.** `retire` leaves Python caches (`__pycache__`, `.pytest_cache`,
  `.ruff_cache`) to go with the worktree and moves every other ignored folder, such as
  `node_modules/` or `target/`, into the folder you name.
- **Other Keep Warm plugins.** `launch`, `resume` and `wake` work with one plugin's command and
  output: they send `/keepwarm 8h`, wait for `keepwarm on for` in the transcript, and read
  `cache-tax:` lines. A plugin that answers otherwise needs those strings changed in `board.py`.
- **Other review bots' wording.** `mergeable` recognises a bot's "a person must approve" and
  "the PR moved on" only in the phrasing `COMMANDS.md`, Merge a PR, gives.
