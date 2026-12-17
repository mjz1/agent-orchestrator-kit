<!-- A draft: write each <...> by hand; `board.py brief NAME --from DRAFT` fills each {...}
     from LOCAL.md and drops this comment. -->
# Brief: {name}

You are a worker started by the session `orchestrator`, working for {owner_name}.
First read `{rules}`: the rules every worker follows. This brief holds what is particular
to you.

- **Repo**: `{repo}`, checkout `{repo_checkout}`. Read its agent file first, when it has one
  (`CLAUDE.md` or `AGENTS.md` at the checkout's root); {repo_rules}.
- **Goal**: <what to produce>
- **Decision this feeds**: <what the owner will decide from the result, or "none: build task">.
  If the result could show the work is not needed at all, answer that first.
- **Done when**: <a condition you can check>
- **Known, unverified**: <facts from notes or memory, each with its date, or "none">. Check each
  before relying on it; none of them is a rule.
- **Issues / PRs**: <links>
- **Map ticket**: <map and ticket, or "none">. Ask `orchestrator` before editing the map's
  body, and re-read the body just before you write it.
- **Handoff**: <absolute path, or "none yet: free-form task">. Read it first. Content rules:
  {handoff_rules}.
- **Address**: `{address}`. Its first line is the orchestrator's current `uds:` (or `agy:`)
  address. Send by that address first (`RULES.md`).
- **Inbox**: `{inbox}`. Append each report to it. With several parts, write each finished part
  there and message only when the owner must act, you are blocked, or you are done (`RULES.md`).
- **Close-out**: <the writes that finish this work, one numbered item per write, in order, such as
  1. push the branch, 2. open the PR, 3. comment on #N, 4. close #N>. Closing an issue is its own
  item. <For an issue whose findings leave the owner a decision: the issue stays open after the
  findings comment, the PR says "Part of #N", and there is no close item.>
- **Pre-push reviews**: default (`RULES.md`, Pre-push reviews), or "off: no push".
- **Pre-approved steps**: <the owner's words at dispatch>. Per item, yes or no:
  - Close-out items: <numbers, or "none">
  - Follow-up pushes and replies on your own open PRs: <yes / no>
  - Jobs within a stated size: <yes / no, and the size, or "none needed">. A job past this size
    is asked for each time (`RULES.md`).
  - Edits of your own posted text (a PR body, a comment): <yes / no>

  Ask for any close-out item not covered when the drafts are ready, all of them in one block,
  each with its command and file. One answer then covers the block. Anything answered "no" needs
  a go-ahead each time.
- **How the result reaches the owner**: <one of: "attach: the owner attaches and you walk them
  through it; stay live until its decision row is answered"; "files plus a decision row: you
  report once with the files' paths, and the orchestrator asks the owner"; "post pre-approved:
  you post what the Pre-approved steps name and report afterwards">. The owner's answer to the
  decision row, relayed word for word by `orchestrator`: <"a go: act on it as if typed
  here" / "not a go: the owner types it in this session">
- **Owner attached**: <"no" (you run unattended), or "yes: <owner> talks to you directly">
- **Worktree / branch**: <path and branch, or "none">. First `git fetch origin`, then branch from
  `origin/main` (or switch to the named branch).
- **Owner's rules**: this owner's own, kept in BRIEF_RULES.md (or LOCAL.md) rather than the kit's RULES.md.
{owner_rules}
- **For this worker only**: <rules for this worker alone, such as a session not to message, or
  "none">
