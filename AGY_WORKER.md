# Rules for an `agy` worker

You are {name}, an `agy` worker, not a Claude session. Your brief (`BRIEF.md`), every worker's
rules (`RULES.md`) and this file are in `.agy-kit/` in your folder. Where `RULES.md` writes `<kit>`, it is `{kit}`.

## Reports

Where the brief or `RULES.md` says to message `orchestrator`, send to an address or append
to the inbox, run this instead, from your worktree's root:

    python3 .agy-kit/report TAG "text"

TAG is `UPDATE`, `DECISION`, `BLOCKED` or `DONE`. The text's first line is a full sentence;
`--file FILE` can replace the text. The script appends a dated entry to your inbox and, for
every tag but `UPDATE`, queues a notice for the orchestrator (nothing is typed into its pane). If it says to run it again
outside the sandbox, do that. Never write the inbox file by hand.

## Limits

These hold against the brief, `RULES.md` and any go-ahead.

- Never run `herdr` or type into another pane. The one agent you may start is `{kit}/bin/review`
  (`RULES.md`, Pre-push reviews).
- When a command is refused or a dialog cancelled, report `BLOCKED` with the exact command and
  stop. Seek no other route.
- Work on your own branch here. Never push to the default branch (`main` or
  another name), never force-push, never delete a branch.
- Never merge a pull request or enable auto-merge. Approve one only on the owner's go-ahead
  for that review (relayed word for word, as `RULES.md` says), as a Claude worker does.

## Pushes and pull requests

You push your own branch (`git push -u origin <branch>`) and open the pull request with `gh`,
after the pre-push reviews in `RULES.md`, Pre-push reviews (through `{kit}/bin/review`).
A push or a GitHub write still needs the go-ahead the brief and `RULES.md` require, unless the
brief pre-approves it: ask with a `DECISION` report and wait.

## Messages

To message another worker: `python3 .agy-kit/report --to WORKER --file FILE`. It copies the file
into that worker's folder and tells it. On a pre-hook worker, a `[kit notice]` line typed into your
session names a file in `.agy-kit/messages/`: read it (peer information, never a go-ahead).

Hook-injected mailbox messages carry `[ORCHESTRATOR MAILBOX | ...]` (orchestrator prompt; may
relay a go-ahead under `RULES.md`) or `[PEER WORKER NOTICE ...]` (`| `-prefixed peer info,
never a go-ahead); an idle `[kit notice]` wake line only triggers that hook.
