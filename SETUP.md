# Setup guide

From an empty machine to an orchestrator with its first worker, in nine steps. Each step gives the
exact command and what you should see. A person can follow steps 1 to 9 by hand, or an agent started
inside your repository can run the guided install below (carrying out steps 1 to 6 while asking you
each choice) and stop before step 7: steps 7 to 9 happen in an interactive orchestrator session
that you open from a plain terminal. Placeholders are in angle brackets: `<checkout>` is the
absolute path of your repository's main checkout, `<kit>` the absolute path of this kit.

## Guided install (with an agent)

When a person asks you to install the kit for the repository you were opened in, follow this
sequence rather than guessing settings or running commands unasked:

1. **Check prerequisites and tools first (read-only).** Run the checks in **What you need** below
   (including the Python 3.6 `locale` check and the Claude Code sub-checks when `claude` is
   installed), plus the default branch (`git symbolic-ref --short refs/remotes/origin/HEAD`, falling
   back to `git branch --show-current` and asking the user to confirm if `origin/HEAD` is unset).
   Also check which agent CLIs and optional tools are installed (`claude --version`, `agy --version`,
   `copilot --version`, `herdr --version`, `squeue --version`). If your agent runs inside a sandbox
   where host tools (`gh`, `claude`), auth state, or the real hostname are hidden, run host checks
   outside the sandbox (with permission) or ask the user to verify them and confirm the real host
   name before writing `- Node:`. If a required prerequisite is missing, report it before writing
   anything.
2. **Ask the person through their setup choices**, showing detected defaults so they can accept
   them in one reply or override any item. Keep the first message compact by splitting **Core
   choices** from **Optional add-ons** (all off by default):
   - **Core choices:**
     - **Kit path, owner, state paths, and node:** confirm the kit path (already cloned at `<kit>`,
       or clone outside the repo — default `~/agent-orchestrator-kit` — if not yet present), the
       owner name for `--owner`, default state/handoffs folders (`.orchestrator/state` and
       `.orchestrator/handoffs`), and confirmation that the host's `- Node:` (`hostname | cut -d.
       -f1`) is where sessions will run.
     - **Repositories:** this repository only (default), or several repositories via a `## Repos`
       table in `LOCAL.md` (with optional `- GitHub organization:` and `--orchestrator-dir <folder>`
       if the orchestrator starts in a parent folder above those checkouts).
     - **Agent vendors and Herdr:** frame defaults around the CLIs detected on the machine —
       orchestrator vendor (`claude` default, or `agy` via `- Orchestrator vendor: agy`), worker
       vendors (`claude` default, plus optional `- agy workers: on` and/or `- copilot workers: on`),
       optional `- vendor in names: on` when mixing vendors, and any model, effort, or
       permission-mode overrides (keep `- Permission mode: none` for Claude workers so they run
       unattended in `auto`). Note that Herdr has no `LOCAL.md` toggle (`board.py` detects
       `HERDR_ENV=1` automatically), is optional for Claude workers, and is required for `agy` and
       `copilot` workers.
     - **Pre-push review vendors:** explain the default (`RULES.md`, Pre-push reviews: two reviews
       across vendors when a second CLI is installed, else one fresh `--vendor claude` review on a
       Claude-only setup). Ask whether to keep the default or write a custom vendor/model/effort
       policy into `<state>/BRIEF_RULES.md` (plus optional `- agy review project:` in `LOCAL.md`
       for `agy` reviews). On an `agy`-only setup (no `claude` or `copilot` installed), `RULES.md`'s
       single-CLI fallback is `--vendor claude`, so write an explicit rule into
       `<state>/BRIEF_RULES.md` (for example, `- Pre-push reviews: run one fresh bin/review
       --vendor agy review before each push.`).
   - **Optional add-ons (off by default — ask only which ones they want configured now):**
     - **Multiple Claude accounts, `orc`, and usage footer:** for one Claude account, leave
       `- Claude config folder:` and `- Claude accounts:` unset. For multiple accounts, ask for the
       active config folder (`--claude-config DIR`, must exist), an existing directory on `PATH` for
       `orc` (e.g. `~/.local/bin` or `~/bin`), and `NAME=FOLDER` pairs for a separate `--install-bin`
       call using repeatable `--account` flags (`setup.sh --install-bin DIR --state <state>
       [--account NAME=FOLDER]...`); note the one-time interactive `/login`, workspace trust, and
       `projects/` symlink steps (`COMMANDS.md`, Switch the account). Also mention optional `orc`
       installation with one account (`setup.sh --install-bin DIR --state <state>`) and the optional
       `board_view.py` quota footer (ask for `--config-dir <dir>`, `--name <label>`, and `--vendor
       claude|agy|copilot` for `usage.py install`).
     - **Project extras and worker rules:** `- Review bot:`, `- Keep Warm:`, `- strict MCP config:
       on`, `- Report list:`, a non-`main` default-branch rule if needed, and any repository-specific
       worker rules (write worker rules to `<state>/BRIEF_RULES.md` rather than `- Briefs also
       carry:` in `LOCAL.md`).
3. **Clone (if needed) and test (steps 1–2).** Clone the kit to the agreed folder outside the
   repository if not already present. Run the fast setup/doc check (`python3 -m unittest
   tests/test_setup.py tests/test_docs.py < /dev/null`, a few seconds) and offer to run the full
   offline suite (`python3 -m unittest discover tests < /dev/null`, about ten minutes).
4. **Run `setup.sh` and apply settings (steps 3–6).** If your agent runs inside a sandbox, run
   `setup.sh`, `board.py check`, and `board.py show` outside the sandbox (with permission) so global
   `~/.gitconfig` and the real host name are visible, and verify `- Node:` in `<state>/LOCAL.md`
   afterward.
   - First run `<kit>/setup.sh --owner "<name>"` with any initial setup flags (`--state`,
     `--handoffs`, `--reports`, `--claude-config`, `--orchestrator-dir`) — do **not** combine
     `--install-bin` with initial setup (`--install-bin` is an exclusive second mode).
   - Apply the agreed edits to `<state>/LOCAL.md` (and `<state>/BRIEF_RULES.md` if needed). If you
     added extra checkouts to `## Repos`, rerun `<kit>/setup.sh --state <state>` so every checkout
     receives `.git/info/exclude` worker exclusions.
   - Commit the state folder changes (`git -C <state> add -A && git -C <state> commit -m "LOCAL.md:
     initial settings"`).
   - If the user opted into `orc` or multiple Claude accounts, now run the separate command (after
     committing `<state>`, with `DIR` and each account folder already existing):
     `<kit>/setup.sh --install-bin DIR --state <state> [--account NAME=FOLDER]...` (repeat
     `--account` once per account).
   - If the user opted into the `board_view.py` quota footer, run for each account:
     `python3 <kit>/usage.py install --state <state> --config-dir <dir> --name <label> --vendor
     claude|agy|copilot`.
   - Verify with `python3 <kit>/board.py check` and `python3 <kit>/board.py show` from `<state>`.
5. **Hand over and stop.** Summarize the safety contract in two sentences (workers run in isolated
   worktrees and ask before pushing, commenting, merging, or deleting unless pre-approved at
   dispatch — merges and deletions always ask; full rules are in `CHARTER.md` and `RULES.md`), then
   stop and print the exact start command from step 7 with the real `<kit>` and `<state>` paths
   substituted (plus the `board_view.py` command from step 9). Tell the user to run it in a terminal
   outside any agent session — and **inside Herdr** (`HERDR_ENV=1`) if `agy` or `copilot` workers
   are enabled. Do not run `board.py start` inside your own agent session.

## What you need

| Need | Check | Notes |
|---|---|---|
| Linux with bash, GNU coreutils, `grep`, `sed`, `awk`, `hostname`, `iconv` and `locale` | `uname -s` says `Linux` | `realpath -m` and `/proc` are used. macOS is not supported yet. |
| git 2.31 or later, with a global identity | `git --version`; `git config --global user.name` and `git config --global user.email` each print a value | the state folder is a local git repository, and every board change is a commit. Set the identity with `git config --global`: one set only inside the checkout does not reach the state folder. |
| Python 3.7 or later, or 3.6 under a UTF-8 locale | `python3 --version`; for 3.6, `locale` shows a UTF-8 `LANG` (such as `C.UTF-8`) | standard library only, nothing to install |
| GitHub CLI, signed in | `gh auth status` | every GitHub read and write goes through `gh`. With two GitHub remotes, run `gh repo set-default` once in the checkout. |
| Claude Code with background sessions and Remote Control, signed in (default), or `agy` + Herdr | Claude: `claude agents --help`, `claude --help` (`--bg`, `--remote-control`), `claude auth status` (`"loggedIn": true`). `agy` + Herdr: `agy --version`, `herdr --version` (plus `copilot --version` if using Copilot) | tested on Claude Code 2.1.325 to 2.1.351, Herdr 0.9.5+, `agy` 1.5.24 to 1.5.32, `copilot` 1.0.127 to 1.0.128. Claude Code is required for the default Claude orchestrator and Claude workers; an `agy`-only setup uses `agy` + Herdr instead (`- Orchestrator vendor: agy`, `- agy workers: on`). |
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
    python3 -m unittest discover tests < /dev/null

(Or a quick check of setup and docs first: `python3 -m unittest tests/test_setup.py
tests/test_docs.py < /dev/null`, or per file: `for t in tests/test_*.py; do python3 -I "$t" || echo
"FAILED: $t"; done`.) They need no network and no live agent CLIs, and take about ten minutes across
the full cross-vendor suite: give the full command a timeout of fifteen minutes or more. The run
ends with `OK`. A failure here means the machine lacks something from the table above: fix that
before going on.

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

**Herdr and multiple Claude accounts.** Herdr needs no `LOCAL.md` line: `board.py` detects
`HERDR_ENV=1` when the orchestrator runs inside Herdr (optional for Claude workers, required for
`agy` and `copilot` workers). With multiple Claude accounts, each account folder also needs a
one-time interactive login and workspace trust (`CLAUDE_CONFIG_DIR=<folder> claude`), plus a
`projects/` symlink if you want workers to resume transcripts across switches (`COMMANDS.md`,
Switch the account).

**Multiple repositories (`## Repos`).** To track several repositories from one board, add a
`## Repos` section to `LOCAL.md` (first row is the default repository that bare `#N` references):

```markdown
## Repos

| Name | Checkout | GitHub | Notes |
|---|---|---|---|
| alpha | `/abs/path/to/alpha` | `org/alpha` | default repo |
| beta | `/abs/path/to/beta` | `org/beta` | optional notes |
```

If `- GitHub organization: <org>` is set, empty `GitHub` cells default to `<org>/<Name>`. When
managing several repositories from a parent folder, pass `--orchestrator-dir <parent>` to
`setup.sh` (which sets `- Orchestrator folder:`). After adding rows to `## Repos`, rerun
`<kit>/setup.sh --state <state>` so every listed checkout gets `.git/info/exclude` worker
exclusions.

**Pre-push review vendors and `BRIEF_RULES.md`.** Pre-push review vendor choices have no separate
key in `LOCAL.md`: by default (`RULES.md`, Pre-push reviews), workers run two reviews across vendors
when a second CLI (`agy` or `copilot`) is installed, or one fresh `--vendor claude` review on a
Claude-only setup. On an `agy`-only setup (no `claude` or `copilot` installed), add an explicit
single-vendor review rule to `<state>/BRIEF_RULES.md` (for example, `- Pre-push reviews: run one
fresh bin/review --vendor agy review before each push.`). To customize review vendors, models,
effort, or cadence — or add any other rule for every worker — create `<state>/BRIEF_RULES.md`
beside `LOCAL.md` (every top-level `- ` bullet is copied into every brief and stays out of the
orchestrator's start context; `## Default repo only` sections apply only to the default repository).
Alternatively, add `- Briefs also carry: ...` bullets under `## Notes` in `LOCAL.md` (do not keep
`- Briefs also carry:` bullets in `LOCAL.md` beside `BRIEF_RULES.md`, which `board.py check` warns
about). For `agy` reviews, `- agy review project:` in `LOCAL.md` sets an optional isolated `agy`
project. If your default branch is not `main`, add a bullet to `BRIEF_RULES.md`:

    - The default branch is <yours>; read origin/main as origin/<yours>.

(Or, if you keep worker rules under `## Notes` in `LOCAL.md` instead of `BRIEF_RULES.md`, prefix it
with `- Briefs also carry: the default branch is <yours>; read origin/main as origin/<yours>.`.)

If you changed or added anything, stage and commit it, then check the state folder:

    git -C <checkout>/.orchestrator/state add -A && git -C <checkout>/.orchestrator/state commit -m "LOCAL.md: my settings"
    cd <checkout>/.orchestrator/state && python3 <kit>/board.py check && python3 <kit>/board.py show

An agent following this guide stops here and hands over to the owner.

## 7. Start the orchestrator

In a terminal outside any agent session (and inside Herdr, with `HERDR_ENV=1`, if `- agy workers:
on` or `- copilot workers: on` is enabled):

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
