# What testing showed

The behaviour of Claude Code and the other tools behind the commands in `COMMANDS.md`: the
reasons the commands take the form they do. Read a section when its command misbehaves, before
changing it. Sections follow `COMMANDS.md`'s order.

Tested on Linux with Claude Code 2.1.325 to 2.1.337, `gh` 2.106.0, Python 3.6 and 3.11, Herdr
0.9.5 and `agy` 1.5.24. Newer versions may behave differently; check `claude --version` first.

## Start a worker

- A launch reaches its printed socket in a few seconds. A session's process may not yet hold its
  session folder open, so `launch` takes the one socket that appeared in its folder, and only
  when exactly one did.
- Stopping a session and resuming it with the brief is unsafe: a resume that lands before the
  daemon has finished the stop starts a copy, and the brief goes to the copy. Hence the brief goes
  as the launch prompt, or by socket after Keep Warm.
- `claude stop` takes the short id. After it, `claude agents --all --json` says `stopped`, later
  `done`.
- A `-w` session is resumed in its saved folder, the main checkout, so its transcript can be split
  across two project folders. `board.py` searches every project folder for an id.

## Keep Warm

- `"/keepwarm 8h"` as the launch prompt arms the window; the transcript shows "keepwarm on for
  8h00m".
- Text after a slash command in the same prompt is dropped and no turn runs, so the brief cannot
  follow the command.
- The window survives a stop and a resume, and the resumed session keeps its saved `-n`,
  `--remote-control` and `--model`.

## Wake a worker

- A resume of a session idle for days wakes it. A plugin hook that guards the prompt cache can
  drop the first prompt of a cold resume: no turn runs, and the session stays woken.
- The same text sent by `SendMessage` to the socket goes through, and pays for re-writing the cache.
- `claude agents --json` gives a woken session's `startedAt` as the minute of its last resume.

## Address a worker

- `ListAgents` lists only Remote Control peers, even on the same machine.
- A session started with `-n X --remote-control X` answers to `X`, also after a stop and a
  resume. Started with `--remote-control Y`, it answers only to `Y`.
- A session started without Remote Control cannot be reached by name ("No agent named ... is
  reachable"), but a send to its `uds:` socket arrives.

## Merge a PR

- During a GitHub incident, `gh pr merge` and `gh pr update-branch` can fail with 502 errors for
  half an hour while reads work and the status page shows no incident.
- `merge-async` pinned to the full head sha merged in that window, at times only after a retry.
- In place of a failing update call, a local `git merge --no-edit origin/main` in the PR's
  worktree and a plain push work. That push is the update step done by hand and needs the same
  go-ahead.

## Second-vendor review

- A review of a merged PR, with the files in a folder outside any repository, ran in about 75
  seconds and read only the folder's files. Its verdict matched the Claude review's.
- The prompt needs the file list and "Do not run shell commands": without them the CLI tried to
  search the disk, was denied, and gave no output.
- Plan mode was the guard that held: nothing ran and nothing was written. `agy --sandbox` had no
  effect where it was tried (a web request and a home-folder read went through).
- `-p` must come last, with its prompt.

## Daemon log

- A launch logs `(shell)`, `claude stop` logs `settled (killed)`, a `--resume` logs `(fleet)`;
  `claude rm` logs nothing.
- The log sits in the home folder. Where machines share a home folder, it holds the lines of
  every machine's daemon.

## Switch the account

- Each config folder has its own login, daemon, `claude agents` listing and workspace trust.
  `stop`, `rm` and `attach` find a session only under the folder that lists it.
- Sockets, Keep Warm and Remote Control work under either account, and messages by socket cross
  accounts both ways. `ListAgents` covers one account only.
- A session stopped under one folder resumes under the other with the same id and context when
  both read the same transcripts; the first turn re-writes its cache.
- Launch options are saved per account. Under an account it never ran under, a session comes back
  at the default effort and without Remote Control. Flags passed with `--resume` start a copy.
- A wake prompt of `/remote-control <name>` can stop at a dialog and hang the wake; type it in the
  session instead. `/effort <level>` saves a default for every new session, so never use it to
  wake a worker.
- A session's account shows as `CLAUDE_CONFIG_DIR` in `/proc/<pid>/environ` (unset means
  `~/.claude`).
