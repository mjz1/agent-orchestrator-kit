# Setup guide

From an empty machine to an orchestrator with its first worker, in nine steps. Each step gives the
exact command and what you should see. A person can read it top to bottom. An agent can carry out
steps 1 to 6 literally and then stops: steps 7 to 9 happen in an interactive orchestrator session
that the owner opens and talks to. Placeholders are in angle brackets: `<checkout>` is the
absolute path of your repository's main checkout, `<kit>` the absolute path of this kit.

## What you need

| Need | Check | Notes |
|---|---|---|
| Linux with bash, GNU coreutils, `grep`, `sed`, `awk`, `hostname`, `iconv` and `locale` | `uname -s` says `Linux` | `realpath -m` and `/proc` are used. macOS is not supported yet. |
| git 2.31 or later, with a global identity | `git --version`; `git config --global user.name` and `git config --global user.email` each print a value | the state folder is a local git repository, and every board change is a commit. Set the identity with `git config --global`: one set only inside the checkout does not reach the state folder. |
| Python 3.7 or later, or 3.6 under a UTF-8 locale | `python3 --version`; for 3.6, `locale` shows a UTF-8 `LANG` (such as `C.UTF-8`) | standard library only, nothing to install |
| GitHub CLI, signed in | `gh auth status` | every GitHub read and write goes through `gh`. With two GitHub remotes, run `gh repo set-default` once in the checkout. |
| Claude Code with background sessions and Remote Control, signed in | `claude agents --help` prints help; `claude --help` lists `--bg` and `--remote-control`; `claude auth status` shows `"loggedIn": true` | tested on 2.1.325 to 2.1.351 |
| A clone of your GitHub repository | `git -C <checkout> remote -v` lists `github.com` | its main checkout, not a worktree. The texts assume the default branch is `main`; if yours is another, read `origin/main` as `origin/<yours>`, and tell the workers in step 6. |

Optional parts, each skippable without breaking anything:

- **Herdr**, a terminal multiplexer: nests each worker's workspace under the orchestrator's
  (`COMMANDS.md`, Herdr) and hosts `agy` and `copilot` workers (`COMMANDS.md`, Workers in `agy`).
- **Additional agent CLIs** (`agy` and/or GitHub Copilot CLI `copilot`): cross-vendor pre-push
  reviews via `bin/review` (`RULES.md`, Pre-push reviews; without a second CLI, `RULES.md`
  defaults to one fresh `--vendor claude` review; `COMMANDS.md`, Cross-review with `agy`),
  workers in Herdr panes (`- agy workers: on`, `- copilot workers: on`), an `agy` orchestrator
  seat (`board.py start --agent agy`), and an account usage footer in `board_view.py` (`usage.py`).
- **A second Claude account**: switch every Claude session between accounts (`COMMANDS.md`, Switch
  the account).
- **A Keep Warm plugin**, one that provides a `/keepwarm` command; none ships with this kit. It
  keeps idle Claude workers' prompt caches warm (`COMMANDS.md`, Keep Warm).
- **Slurm**: when `squeue` exists, the sweep lists your jobs that no board row names.

## 1. Clone the kit

Anywhere outside your repository:

    git clone https://github.com/mjz1/agent-orchestrator-kit.git ~/agent-orchestrator-kit

`<kit>` is now that folder's absolute path, which `realpath ~/agent-orchestrator-kit` prints.

## 2. Run the kit's tests

    cd <kit>
    python3 -m unittest discover tests

(Or per file: `for t in tests/test_*.py; do python3 -I "$t" || echo "FAILED: $t"; done`.) They
need no network and no live agent CLIs, and take about ten minutes across the full cross-vendor
suite: give the command a timeout of fifteen minutes or more. The run ends with `OK`. A failure
here means the machine lacks something from the table above: fix that before going on.

## 3. Run setup

From inside your main checkout:

    cd <checkout>
    <kit>/setup.sh --owner "<your name>"

It prints each file it writes, then a paragraph that begins `Done. Check LOCAL.md first` and gives
the start lines for step 7. It creates, all untracked:

- `.orchestrator/state/`: your state folder, a local git repository that is never pushed, with
  `LOCAL.md` (your settings), an empty `BOARD.md`, and `.git/info/exclude` entries keeping
  `bin/review`'s local `review-usage.jsonl` log untracked;
- `.orchestrator/handoffs/`: your handoffs folder, with `INDEX.md`, `active/` and `archive/`;
- `.claude/skills/orchestrator/SKILL.md` and `.agents/skills/orchestrator/SKILL.md`: the
  `/orchestrator` start skills for Claude Code and `agy`, pointing at the state folder.

It adds those folders, and the files workers leave at their worktree's root (`/INBOX_*.md`,
`/DECISIONS_*.md`, `/HANDOFF*.md`), to `.git/info/exclude`, so they never show in `git status`.
`--state DIR` and `--handoffs DIR` put the folders elsewhere; `--orchestrator-dir DIR` puts the
start skills in a separate folder (such as a folder holding several repositories' checkouts). A
rerun keeps an existing board, `LOCAL.md` and handoff index, commits any uncommitted edits to the
board, `LOCAL.md`, `BRIEF_RULES.md` and `account.env`, refreshes the skills, and adds worker-file
exclusions to every checkout in `LOCAL.md`'s `## Repos` table.

## 4. Check the board

    cd <checkout>/.orchestrator/state
    python3 <kit>/board.py show

You should see `BOARD.md: no open decisions, no Active rows, nothing watched.`: a working, empty
board (`board.py show --start` prints the compact start view). `python3 <kit>/board.py` with no
arguments prints every command.

## 5. Read the rules

The orchestrator follows `CHARTER.md`; every worker follows `RULES.md`. Read both before the first
start: they are the contract between you, the orchestrator and the workers (who asks whom, for
what, and where each thing is written). Anything you want different for yourself goes in
`LOCAL.md` or `BRIEF_RULES.md` (next step), not in the kit.

## 6. Fill in LOCAL.md

`setup.sh` filled the required values. Open `<checkout>/.orchestrator/state/LOCAL.md` and check
them. Seven optional settings start with a line whose value is `none` (meaning off: replace `none`
with a value to turn one on); the remaining optional switches start with no line and are off until
you add `- <Name>: <value>`. `board.py` reads only lines that start with `- ` (plus an optional
`## Repos` table).

| Line | Needed | What it takes |
|---|---|---|
| `- Owner:` | yes | your name, as workers address you |
| `- Node:` | yes | `hostname \| cut -d. -f1` (the hostname up to its first dot) of the machine the sessions run on (`CHARTER.md`, Node and restart) |
| `- Main checkout:` | yes | `<checkout>` (or row 1 of `## Repos`); workers' worktrees go under its `.claude/worktrees/` |
| `- Kit:` | yes | `<kit>` |
| `- State folder (this one):` | yes | this folder |
| `- Handoffs folder:` | yes | where handoffs are placed (`HANDOFFS.md`) |
| `- Handoff rules:` | yes | `<kit>/HANDOFFS.md`, or your own rules file |
| `- Orchestrator folder:` | no | folder where `board.py start` runs and `setup.sh --orchestrator-dir` writes the start skills, when separate from the main checkout |
| `- GitHub organization:` | no | default GitHub owner/org filling empty `GitHub` cells in a `## Repos` table (`COMMANDS.md`, Edit the board) |
| `- Review bot:` | no | the GitHub login of a bot that reviews PRs. `mergeable` then reports its review apart from people's, and `pr` and the sweep flag a bot review that is not on the PR's head (`COMMANDS.md`, Merge a PR). |
| `- Keep Warm:` | no | `yes` to launch Claude workers with `/keepwarm 8h` (needs a plugin; `COMMANDS.md`, Keep Warm) |
| `- Permission mode:` | no | the permission mode `board.py launch` gives Claude workers and `board.py start` gives a Claude orchestrator (below the table); `none` gives workers `auto` and the orchestrator Claude Code's default |
| `- Worker model:`, `- Worker effort:` | no | `board.py launch`'s Claude worker defaults; `none` means `claude-opus-5-5` and `medium` |
| `- Orchestrator model:`, `- Orchestrator effort:` | no | the model and effort `board.py start` adds to a Claude orchestrator's start line |
| `- strict MCP config:` | no | `on` passes `--strict-mcp-config` to Claude sessions on `start` and `launch` (`COMMANDS.md`, Start a worker) |
| `- vendor in names:` | no | `on` requires worker names to end in `-cld`, `-agy` or `-cop` before any replacement `-N` |
| `- Report list:` | no | the absolute path of a YAML file of `file:` entries; `retire` refuses to remove a worktree an entry points into (`setup.sh --reports FILE`). |
| `- Claude config folder:`, `- Claude accounts:` | no | only with several Claude accounts; leave them out with one. Add `- Claude config folder: <abs path>` and commit to write `account.env`; run `setup.sh --install-bin DIR --account NAME=FOLDER` to install `orc`, and switch later with `board.py account switch` (`COMMANDS.md`, Switch the account). |
| `- agy workers:` | no | `on` enables Antigravity CLI (`agy`) workers in Herdr panes (`COMMANDS.md`, Workers in `agy`) |
| `- agy remote control:` | no | `on` passes `--remote-control` and `--remote-control-name <name>` to `agy` sessions |
| `- agy project:`, `- agy review project:` | no | optional `agy` project name or id for workers, and an empty-resource/grant `agy` project for `bin/review --vendor agy` |
| `- copilot workers:` | no | `on` enables GitHub Copilot CLI (`copilot`) workers in Herdr panes (`COMMANDS.md`, Workers in `agy`) |
| `- copilot allow all:`, `- copilot sync session:` | no | `on` exports `COPILOT_ALLOW_ALL=true` (untrusted scratch folders only) or passes `--sync-session=on` |
| `- Orchestrator vendor:` | no | `claude` (default) or `agy`, setting `board.py start`'s default orchestrator seat |
| `- Orchestrator agy model:`, `- Orchestrator agy effort:` | no | model (optionally ending with effort) and effort for `board.py start --agent agy`; defaults `gemini-4-carbon` and `high` |
| `- Orchestrator agy mode:` | no | `accept-edits` (fail-closed default) or `auto` for an `agy` orchestrator |
| `- Orchestrator agy project:` | no | `agy` project for the orchestrator seat, distinct from `- agy project:` |
| `- Orchestrator agy allow stop:` | no | `off` removes `board.py stop` from automatic allow rules under `accept-edits` (allowed by default) |
| `- Orchestrator memory index:` | no | path to an external memory index file for an `agy` orchestrator (granted `read_file` allow and `write_file` ask) |
| `- #<n> [map] <words>` | no | one line per parent issue whose sub-issues the sweep lists as ready to take (`COMMANDS.md`, Maps) |

**The permission mode.** Workers run unattended, in the background: a mode that asks before each
action (such as `manual` or `acceptEdits`) stops a Claude worker at its first prompt until you
attach to it. Hence `none` gives Claude workers `auto`. Set the line to another mode only if you
will answer workers' prompts.

Under `## Notes` in `LOCAL.md`, `- Briefs also carry: ...` bullets are copied into every brief (or
put worker rules in a separate `BRIEF_RULES.md` file beside `LOCAL.md`, where any top-level `- `
bullet is copied and kept out of the orchestrator's start context; `## Default repo only` sections
in `BRIEF_RULES.md` apply only to the default repository). If your default branch is not `main`,
add one:

    - Briefs also carry: the default branch is <yours>; read origin/main as origin/<yours>.

If you changed or added anything, stage and commit it:

    git -C <checkout>/.orchestrator/state add -A && git -C <checkout>/.orchestrator/state commit -m "LOCAL.md: my settings"

An agent following this guide stops here and hands over to the owner.

## 7. Start the orchestrator

In a terminal (not inside an agent session):

    python3 <kit>/board.py --board <checkout>/.orchestrator/state/BOARD.md start

It starts the Claude session named `orchestrator` in the orchestrator folder (else the main
checkout), with Remote Control on, `BOARD_REVIEW_STATE` exported for `bin/review`'s usage log, the
permission mode, model and effort from `LOCAL.md`, and `/orchestrator` typed for you (pass `--agent
agy` to start an `agy` orchestrator instead; `--dry-run` prints the line without starting).

Answer the workspace trust prompt if it appears. The skill checks `account.env`, reads `LOCAL.md`,
`CHARTER.md` and `board.py show --start`, writes this session's address to `ADDRESS`
(`board.py here`), runs the sweep, arms the background watcher (`board.py wait-notice`, no quiet
exit by default), and reports with tags such as `UPDATE`. Keep this session open: it is the one
you talk to.

## 8. Start the first worker

Tell the orchestrator what to do, for example: "Start a worker on issue #12: fix the failing test;
result by files plus a decision row; pre-approve pushing the branch." It asks what it needs (the
close-out items to pre-approve, how the result reaches you), then, from the state folder, with
`board.py` standing for `python3 <kit>/board.py`:

1. adds the row: ``board.py row orc-12 "kind=issue-bound; result: files" 'worktree=`.claude/worktrees/orc-12`' issues=#12 state=running``;
2. writes a draft from `BRIEF_TEMPLATE.md`, outside the state folder, and fills each `<...>`;
   `board.py brief orc-12 --from <draft> --out briefs/orc-12.md` then fills each `{...}` and
   warns about any `<...>` left;
3. launches it: `board.py launch orc-12 --brief briefs/orc-12.md -w`, with `--dry-run` first to
   print the exact command and start nothing (inside Herdr, `--agent agy` or `--agent copilot`
   launches a non-Claude row once `LOCAL.md` enables that vendor and the row's `model=` cell names
   its model);
4. waits for the worker's one-line reply (or `UPDATE` inbox entry), which confirms it read the
   brief.

The worker works in its own worktree (`<checkout>/.claude/worktrees/orc-12`), reports to the
orchestrator when it needs your go-ahead, is blocked or is done, and writes a handoff before it
goes idle. To talk to a Claude worker directly: `claude attach orc-12` (for an `agy` or `copilot`
worker, open its Herdr workspace pane).

## 9. Day to day

- Ask the orchestrator for a sweep whenever you want the state of things; it reports decisions
  first. Answer a decision by its number ("D3: yes").
- Watch the board in a spare terminal: `cd <checkout>/.orchestrator/state && python3 -I
  <kit>/board_view.py` (shows open prompts from `watcher.json`, unsettled `MESSAGES`, decisions,
  Active rows, Watching, and an optional live quota footer via `usage.py install`; click any row
  to inspect its details and links).
- When a worker's PR has merged, the orchestrator retires the row (`board.py retire`), which moves
  the worktree's leftover files to a folder you name and removes the worktree.
- After a reboot, or on another machine, start the orchestrator again with `board.py start
  --restarted` (step 7): it skips the checks for a running orchestrator and for the machine named
  in `LOCAL.md`, and `/orchestrator` then moves the board to this machine (`CHARTER.md`, Node and
  restart).

## What is left for you to decide

The kit sets the mechanics. These choices are yours, and its defaults are only a starting point:

- which actions to pre-approve, per worker, at dispatch (`CHARTER.md`, Approvals);
- which vendor runs the orchestrator (`claude` or `agy`), which vendors run workers (`claude`,
  `agy`, `copilot`) and pre-push reviews (`bin/review`), and their models and efforts;
- the style of GitHub text: `check_post.py` defaults to at most 250 words outside `<details>`, a
  60-character title and `## Summary` as a PR's or issue's first line. Change these with its
  flags (`--max-words`, `--max-title`, `--summary-heading`) in `BRIEF_RULES.md` or `LOCAL.md`;
- how PRs merge (`COMMANDS.md`, Merge a PR, uses squash merges; use your repository's method);
- whether to use a review bot, Keep Warm, Herdr, `usage.py` or a second Claude account;
- how many workers run at once (the charter's guideline is 10) and what jobs they may start;
- your own rules for every worker (`BRIEF_RULES.md` or "Briefs also carry" notes in `LOCAL.md`).

## Not included yet

- **`agy` and `copilot` workers without Herdr, or a Copilot orchestrator seat.** Non-Claude
  workers run in Herdr panes (`HERDR_ENV=1`), and the orchestrator seat supports Claude Code or
  `agy` (`start --agent copilot` is not supported).
- **macOS and Windows.** Liveness and sockets are read from `/proc`, and `setup.sh` uses GNU
  `realpath -m`.
- **Several independent orchestrators on one machine.** The session name `orchestrator` and prefix
  `orc-` are fixed (one orchestrator can, however, manage several repositories via a `## Repos`
  table in `LOCAL.md`).
- **A team board.** The state folder is one person's, and is never pushed.
- **Caches of other languages.** `retire` leaves Python caches (`__pycache__`, `.pytest_cache`,
  `.ruff_cache`) to go with the worktree and moves every other ignored folder, such as
  `node_modules/` or `target/`, into the folder you name.
- **Other Keep Warm plugins.** `launch`, `resume` and `wake` work with one plugin's command and
  output (`/keepwarm 8h`, `keepwarm on for`, `cache-tax:`).
- **Other review bots' wording.** `mergeable` recognises a bot's "a person must approve" and
  "the PR moved on" only in the phrasing `COMMANDS.md`, Merge a PR, gives.
