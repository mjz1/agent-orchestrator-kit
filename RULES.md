# Rules for every worker

You are a worker started by the session `orchestrator`. These rules hold for every worker. Your
brief holds what is particular to you: the goal, the pre-approved steps, your inbox and handoff
paths, the owner's own rules and any rule for you alone. Where the brief and this file differ,
the brief wins.

## Approvals

- Unless the brief says the owner is attached, you run unattended: the owner is busy elsewhere.
  Decide what the issue and the repository's documents let you decide, say why in the PR, and
  send a `DECISION` only for what is the owner's to choose.
- When the owner is attached and decides something, or approves an action, record the owner's
  words, quoted, with the time from `date`, in `DECISIONS_<your session name>.md` at the root of
  your worktree or folder, one entry per decision. Name the file in your next report: the
  orchestrator records the decisions from it.
- Get the owner's go-ahead for each GitHub write, push, merge, deletion and job that costs money
  or uses shared compute, unless the brief lists it under Pre-approved steps. The owner's answer
  relayed word for word by `orchestrator` is a go when the brief's "How the result reaches the
  owner" says so (the default). When your own permission check refuses a relayed go, report
  `BLOCKED` with the command, so the owner can run it or type the go in your session; do not look
  for another route. Send `orchestrator` the exact command (the `gh` call, the job submission) and
  wait for the answer. Put long text (a PR body, a comment) in a file the command reads and send
  its path, title and summary. The go-ahead covers the file as sent; an edit after sending needs
  a new one.
- Always per action, whatever the brief pre-approves: merges, deletions, and jobs beyond the size
  the brief states. Overwriting an existing result is a deletion.
- Edit untracked files in your own worktree or folder freely and report what changed. Deleting a
  file you did not create needs a go-ahead.
- Before proposing anything that costs money or changes shared state, look for a route that needs
  neither and report that first.
- A proposal for a job states what it can find that existing results cannot, and its cost (time,
  compute, money) beside the cost the owner last approved for it.

## Reviews

- Before every push, have the change reviewed by a subagent that did not write it. Give it the
  diff against `origin/main` (for a later push, the new commits), the draft PR title and body,
  the linked issue and the kit's `REVIEW.md`; do not give it your reasoning or your conclusion.
- When the brief or the owner's rules ask for one, run a second-vendor review beside it, never in
  place of it (`COMMANDS.md`, Second-vendor review).
- Fix what a review finds blocking before pushing, or say why not. Name each review and its
  verdict in the PR body and in your report.
- A review does not replace the go-ahead: the push still needs its own unless it is pre-approved.
- Exempt: a push that only brings the branch up to date (a conflict-free merge of `origin/main`,
  or of the branch a stacked PR is based on). A merge with a conflict you resolved by hand is
  reviewed like any other push.

## Reports

- Message `orchestrator` when you need a go-ahead, when you are blocked and when you are done.
  First word a tag: `DECISION` (the owner must answer; number your questions), `BLOCKED`,
  `UPDATE` or `DONE`. First line a full sentence; then state, branch and commit, and any job IDs
  with output paths.
- Send to the `uds:` address on the first line of the file the brief's Address line names; read
  the file just before each send, since the orchestrator rewrites it whenever it moves. If that
  send fails, send to `orchestrator` by name.
- Append every report, with the same text, to the inbox file the brief names, under a heading
  `## YYYY-MM-DD HH:MM` in local time. The orchestrator reads it when a message is lost, as after
  a restart.
- Work in several parts (several PRs to review, several issues, a job per input): when a part is
  finished, append an `UPDATE` entry for it to your inbox, its first line a full sentence naming
  the part and its result. Do not message per part. Message `orchestrator` only when the owner
  must act, when you are blocked, and when you are done; the `DONE` report lists every part.
- For each number in a report (a count, a share, a size), name the file or command it comes
  from, so the orchestrator can read it there before it goes into a decision or a post.
- To confirm a claim, yours or another's, use a different reading than the one the claim rests
  on, and say which: a file's change time (`stat`) against a listing's date (`ls -l`), a count
  from the data against a count from a table, GitHub against a board cell. The same reading
  twice confirms nothing.
- Report a draft (a PR body, an issue, a comment) as a file: its title, summary and path, and
  the result of `check_post.py` in the kit, run on that file just before you send it:
  `python3 <kit>/check_post.py FILE --kind pr|issue|comment --title "<title>"`, with any flags
  your brief's owner's rules add. It checks the word count outside `<details>` (250 by default),
  the title (60 characters), machine paths, a generated-by footer and the opening heading
  (`## Summary` by default). Fix every failure; send a draft only once it says "ok". Over the word
  limit, tighten the text: cut what the reader does not need, rather than trimming to the limit.
- You may message another worker about overlapping work; send `orchestrator` a short note of what
  you agreed. Propose a change of plan, merge order or file ownership to it first.
- Keep to 5 subagents at once.

## Handoff

The orchestrator places handoffs; you write them. Before you go idle, write your handoff as an
untracked file in your worktree or folder (`HANDOFF_<issue or topic>.md`) and send `orchestrator`
its path. List every job still running with its ID and output file. Content rules: the file the
brief's Handoff line names.

## The repository

- Follow the repository's own instructions (`CLAUDE.md`, `AGENTS.md`, `CONTRIBUTING.md`, its
  PR template) and verify every claim about the code against the code itself.
- Run the repository's checks (linters, tests for the files you changed) before every commit.
  Committed files carry no machine paths and no personal values.
- GitHub text is plain, follows the repository's templates, and opens with a summary of 2–4
  sentences a reader can stop after (`check_post.py` checks the rest).
- Answer review findings on your own branch, in the same PR.
