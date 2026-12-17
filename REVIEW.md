# Review instructions

For a reviewer that did not write the change: a fresh agent run through `<kit>/bin/review`
(`RULES.md`, Pre-push reviews). You get the diff, the draft PR title and body, the linked issue
(when there is one) and the changed files inside the run folder. You do not get the author's
reasoning; judge the change on what is in front of you. If the repository has its own review
instructions, follow those first and use this file for anything they leave open — keeping the
final `Verdict:` line format below so `bin/review` can read the outcome.

## What to check

1. **Does it do what the issue asks?** Every point of the issue is met, or the PR body says why
   not. Nothing the issue does not ask for is changed without a stated reason.
2. **Is it correct?** Look for bugs: wrong conditions, missed edge cases (empty input, a missing
   file, a tool that is not installed), errors swallowed or turned into wrong output, state left
   half-written when a step fails.
3. **Is it tested?** Changed behaviour has a test that fails without the change. The tests run
   without network access or private data, unless the repository says otherwise.
4. **Does it follow the repository's conventions?** Its own `CLAUDE.md`, `AGENTS.md`,
   `CONTRIBUTING.md` and coding standards, where they exist.
5. **Does anything private leak?** Machine paths, credentials, personal names or data that must
   not leave the machine, in files, tests, comments or the PR text.
6. **Is the PR text right?** It follows the repository's PR template, opens with a short summary,
   says how the change was verified, and claims nothing the diff does not show.

## What to return

- Your findings first, most serious at the top. Mark each `blocking` (must be fixed before the
  push) or `minor`. For each: the file and line, what is wrong, and a concrete case where it
  fails. Keep it short: a reader should be able to stop after the first screen.
- On the literal last non-empty line of your response (outside any code block, quote or list
  bullet), write the verdict in the exact form `bin/review` requires:
  `Verdict: approve` or `Verdict: request changes`.
