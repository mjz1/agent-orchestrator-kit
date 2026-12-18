#!/usr/bin/env bash
# Set up (or refresh) an orchestrator for one repository's main checkout (or an orchestrator
# folder above several repositories). Safe to rerun: it never overwrites BOARD.md, LOCAL.md or a
# handoffs INDEX.md that already exist, and never touches tracked files.
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: setup.sh --owner NAME [--repo DIR] [--state DIR] [--handoffs DIR] [--reports FILE]
                [--claude-config DIR] [--orchestrator-dir DIR]
       setup.sh --install-bin DIR [--state DIR] [--account NAME=FOLDER]...

  --owner       Your name, as workers should address you (needed on first setup).
  --repo        The repository's main checkout. Default: the checkout an existing --state folder's
                LOCAL.md names (its Repos table's first row, else its '- Main checkout:' line),
                else the main checkout of the current directory.
  --state       Your state folder (board + LOCAL.md). Default: <repo>/.orchestrator/state
  --handoffs    Your handoffs folder. Default: <state>/../handoffs
  --reports     Optional: a YAML file listing reports you publish, as `file:` entries.
                `board.py retire` then refuses a worktree the list still names a file in.
                Without it, no such check.
  --claude-config  Optional: the Claude config folder (the account) every session runs under,
                written to account.env in a new state folder. Without it, each call keeps its
                caller's. To change it later: board.py account switch DIR (COMMANDS.md,
                Switch the account).
  --orchestrator-dir  Optional: the folder the orchestrator runs in, when it is not the checkout
                (for example the folder that holds several repos' checkouts). Both start skills
                are written under it (.claude/skills/ and .agents/skills/), not under the
                checkout; it need not be a git checkout. A new LOCAL.md gets its
                '- Orchestrator folder:' line; for an existing one, the line to add is printed.
                Default: LOCAL.md's '- Orchestrator folder:' line, so a rerun keeps the skills
                there.

  --install-bin  Only this: write DIR/orc, the command for switching accounts and starting the
                orchestrator from any folder (COMMANDS.md, Switch the account). It names the kit
                and the state folder and runs the kit's bin/orc; it replaces only an orc it wrote.
                With --account NAME=FOLDER (repeatable) and no '- Claude accounts:' line in
                LOCAL.md, it adds that line (and commits it). Nothing else is written.

Run it from inside the repository's checkout, or pass --repo (or --state of an existing state
folder).
EOF
}

OWNER="" REPO_ROOT="" STATE="" HANDOFFS="" REPORTS="" CLAUDE_CONFIG="" INSTALL_BIN="" ORCH_DIR="" ACCOUNTS=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --owner) OWNER="$2"; shift 2 ;;
    --repo) REPO_ROOT="$2"; shift 2 ;;
    --state) STATE="$2"; shift 2 ;;
    --handoffs) HANDOFFS="$2"; shift 2 ;;
    --reports) REPORTS="$(realpath -m "$2")"; shift 2 ;;
    --claude-config) CLAUDE_CONFIG="$(realpath -m "$2")"; shift 2 ;;
    --install-bin) INSTALL_BIN="$(realpath -m "$2")"; shift 2 ;;
    --orchestrator-dir) ORCH_DIR="$(realpath -m "$2")"; shift 2 ;;
    --account) ACCOUNTS+=("$2"); shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage >&2; exit 1 ;;
  esac
done

KIT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
MARK="# written by the orchestrator kit's setup.sh --install-bin"

if [[ -n "$INSTALL_BIN" ]]; then
  if [[ -z "$STATE" ]]; then
    common="$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" || {
      echo "Not inside a git checkout; pass --state." >&2; exit 1; }
    STATE="$(dirname "$common")"
    # From inside the state folder (its own repository), that folder is the state; else the default.
    [[ -f "$STATE/LOCAL.md" && -f "$STATE/BOARD.md" ]] || STATE="$STATE/.orchestrator/state"
  fi
  STATE="$(realpath -m "$STATE")"
  [[ -f "$STATE/LOCAL.md" && -f "$STATE/BOARD.md" ]] || {
    echo "No orchestrator state folder at $STATE (LOCAL.md and BOARD.md); pass --state." >&2; exit 1; }
  [[ -d "$INSTALL_BIN" ]] || { echo "--install-bin: $INSTALL_BIN is no folder." >&2; exit 1; }
  target="$INSTALL_BIN/orc"
  if [[ -e "$target" ]] && ! grep -qF "$MARK" "$target"; then
    echo "$target exists and was not written by setup.sh: left as it is." >&2; exit 1
  fi
  line=""
  for a in "${ACCOUNTS[@]+"${ACCOUNTS[@]}"}"; do
    name="${a%%=*}" folder="${a#*=}"
    [[ "$a" == *=* && "$name" =~ ^[A-Za-z][A-Za-z0-9_-]*$ ]] || { echo "--account: NAME=FOLDER, not $a" >&2; exit 1; }
    folder="$(realpath -m "${folder/#\~/$HOME}")"
    [[ -d "$folder" ]] || { echo "--account: $folder is no folder." >&2; exit 1; }
    line+="${line:+, }$name \`$folder\`"
  done
  if [[ -n "$line" ]]; then
    if grep -qE '^- Claude accounts( \([^)]*\))?:' "$STATE/LOCAL.md"; then
      echo "  LOCAL.md has a '- Claude accounts:' line already: kept. It reads:"
      grep -E '^- Claude accounts( \([^)]*\))?:' "$STATE/LOCAL.md" | sed 's/^/    /'
    else
      [[ -z "$(git -C "$STATE" status --porcelain)" ]] || {
        echo "The state folder has uncommitted changes; commit them first." >&2; exit 1; }
      tmp="$STATE/.LOCAL.md.tmp"
      awk -v l="- Claude accounts: $line" '{print} /^- Claude config folder:/ && !d {print l; d=1}
        END {if (!d) print l}' "$STATE/LOCAL.md" > "$tmp"
      mv -f "$tmp" "$STATE/LOCAL.md"
      git -C "$STATE" commit -q -m "LOCAL.md: account names for orc" LOCAL.md
      echo "  added to LOCAL.md and committed: - Claude accounts: $line"
    fi
  fi
  tmp="$INSTALL_BIN/.orc.tmp"
  {
    echo '#!/usr/bin/env bash'
    echo "$MARK"
    echo "ORC_KIT=$(printf %q "$KIT") ORC_STATE=$(printf %q "$STATE") exec $(printf %q "$KIT/bin/orc") \"\$@\""
  } > "$tmp"
  chmod +x "$tmp"
  mv -f "$tmp" "$target"
  echo "  wrote $target (kit $KIT, state folder $STATE). Try: orc status"
  exit 0
fi

# A value board.py reads from an existing state folder's LOCAL.md: "checkout" (the Repos table's
# first row, else the '- Main checkout:' line) or "folder" (the '- Orchestrator folder:' line);
# empty when there is none.
named() {
  [[ -n "$STATE" && -f "$STATE/LOCAL.md" ]] || return 0
  python3 -I -c 'import os, pathlib, sys; sys.path.insert(0, sys.argv[1]); import board
b = pathlib.Path(sys.argv[2]) / "BOARD.md"
if sys.argv[3] == "repos":
    try:
        for r in board.repos_table(b):
            if r.checkout:
                print(os.path.expanduser(r.checkout))
    except SystemExit:
        pass
else:
    v = board.main_checkout(b) if sys.argv[3] == "checkout" else board.local_value(b, "Orchestrator folder")
    print(os.path.expanduser(v) if v else "")' "$KIT" "$(realpath -m "$STATE")" "$1"
}
named_checkout() { named checkout; }

# The orchestrator folder: --orchestrator-dir, else LOCAL.md's line. Read once STATE is known
# (here when --state is given, again below once STATE has its default), so a rerun from the
# checkout with neither flag keeps the skills where the line says.
FLAG_DIR="$ORCH_DIR"
seat() {
  NAMED_DIR="$(named folder)"
  [[ -n "$NAMED_DIR" ]] && NAMED_DIR="$(realpath -m "$NAMED_DIR")"
  [[ -n "$FLAG_DIR" ]] || ORCH_DIR="$NAMED_DIR"
  return 0
}
seat

EXPLICIT_REPO="$REPO_ROOT"
if [[ -z "$REPO_ROOT" && -n "$STATE" && -f "$STATE/LOCAL.md" ]]; then
  REPO_ROOT="$(named_checkout)"
fi
if [[ -z "$REPO_ROOT" && -n "$ORCH_DIR" ]]; then
  REPO_ROOT="$(named_checkout)"
fi
if [[ -z "$REPO_ROOT" ]]; then
  if common="$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)"; then
    REPO_ROOT="$(dirname "$common")"
    if [[ -f "$REPO_ROOT/LOCAL.md" && -f "$REPO_ROOT/BOARD.md" ]]; then
      echo "This is the orchestrator's state folder, not your checkout: run setup.sh from the main" \
           "checkout, or pass --repo." >&2; exit 1
    fi
    if [[ -z "$EXPLICIT_REPO" && "$(realpath "$REPO_ROOT")" == "$KIT" ]]; then
      echo "This is the orchestrator kit itself, not your project checkout: run setup.sh from your" \
           "checkout, or pass --repo (or --state of an existing state folder)." >&2; exit 1
    fi
  else
    REPO_ROOT="$(named_checkout)"
    [[ -n "$REPO_ROOT" ]] || {
      echo "Not inside a git checkout; pass --repo (or --state of an existing state folder)." >&2; exit 1; }
  fi
fi
REPO_ROOT="$(realpath "$REPO_ROOT")"
git -C "$REPO_ROOT" rev-parse --git-dir >/dev/null 2>&1 || { echo "$REPO_ROOT is not a git checkout." >&2; exit 1; }
GIT_COMMON="$(git -C "$REPO_ROOT" rev-parse --path-format=absolute --git-common-dir)"

STATE="$(realpath -m "${STATE:-$REPO_ROOT/.orchestrator/state}")"
HANDOFFS="$(realpath -m "${HANDOFFS:-$(dirname "$STATE")/handoffs}")"

seat
if [[ -n "$FLAG_DIR" ]]; then
  [[ -d "$FLAG_DIR" ]] || { echo "--orchestrator-dir: $FLAG_DIR is no folder." >&2; exit 1; }
  if [[ -n "$NAMED_DIR" && "$NAMED_DIR" != "$FLAG_DIR" ]]; then
    echo "  LOCAL.md's '- Orchestrator folder:' is $NAMED_DIR, not $FLAG_DIR: the skills go to"
    echo "  $FLAG_DIR, but board.py start runs in $NAMED_DIR until you change that line."
  fi
elif [[ -n "$ORCH_DIR" && ! -d "$ORCH_DIR" ]]; then
  echo "LOCAL.md's '- Orchestrator folder:' is $ORCH_DIR: no folder. Make it, or fix the line." >&2; exit 1
fi

if [[ -n "$CLAUDE_CONFIG" ]]; then
  [[ -d "$CLAUDE_CONFIG" ]] || { echo "--claude-config: $CLAUDE_CONFIG is no folder." >&2; exit 1; }
  if [[ "$CLAUDE_CONFIG" == *"'"* || "$CLAUDE_CONFIG" =~ [[:cntrl:]] ]] \
     || ! printf %s "$CLAUDE_CONFIG" | iconv -f UTF-8 -t UTF-8 >/dev/null 2>&1; then
    echo "--claude-config: the folder's name holds a single quote, a control character or bytes that are not UTF-8, which account.env cannot carry." >&2; exit 1
  fi
  if [[ -f "$STATE/LOCAL.md" ]]; then
    echo "LOCAL.md exists and is kept. To pin the account you use now, add the line" \
         "'- Claude config folder: $CLAUDE_CONFIG' to LOCAL.md and commit (board.py writes account.env" \
         "from it); to move to another account, run board.py account switch." >&2; exit 1
  fi
fi

if [[ ! -f "$STATE/LOCAL.md" && -z "$OWNER" ]]; then
  echo "First setup needs --owner." >&2; exit 1
fi

# Refuse symlinks (including parent skill folders), tracked paths or unrelated existing start
# skills before creating or overwriting anything.
SKILL_MARKER="<!-- generated by agent-orchestrator-kit/setup.sh -->"
is_generated_skill() {
  grep -qxF "$SKILL_MARKER" "$1" 2>/dev/null && return 0
  grep -qF "Written by the orchestrator" "$1" 2>/dev/null \
    && grep -qF "kit's \`setup.sh\`; rerun it rather than editing this file." "$1" 2>/dev/null
}
SEAT="${ORCH_DIR:-$REPO_ROOT}"
for rel_dir in ".claude/skills/orchestrator" ".agents/skills/orchestrator"; do
  skill_dir="$SEAT/$rel_dir"
  skill_file="$skill_dir/SKILL.md"
  cur="$SEAT"
  IFS=/ read -r -a parts <<< "$rel_dir"
  for part in "${parts[@]}"; do
    cur="$cur/$part"
    if [[ -L "$cur" ]]; then
      echo "$cur is a symlink; refusing to replace it (move it aside or pass --orchestrator-dir DIR)." >&2
      exit 1
    fi
    if [[ -e "$cur" && ! -d "$cur" ]]; then
      echo "$cur exists and is not a folder; refusing to overwrite it." >&2
      exit 1
    fi
  done
  if git -C "$SEAT" rev-parse --is-inside-work-tree >/dev/null 2>&1 \
     && { git -C "$SEAT" ls-files --error-unmatch "$skill_file" >/dev/null 2>&1 \
          || [[ -n "$(git -C "$SEAT" ls-files -- "$skill_dir" 2>/dev/null | head -1)" ]]; }; then
    echo "$skill_file is tracked by git; refusing to overwrite it (pass --orchestrator-dir DIR)." >&2
    exit 1
  fi
  if [[ -L "$skill_file" ]]; then
    echo "$skill_file is a symlink; refusing to overwrite it." >&2
    exit 1
  fi
  if [[ -e "$skill_file" ]] \
     && { [[ ! -f "$skill_file" ]] || ! is_generated_skill "$skill_file"; }; then
    echo "$skill_file already exists and was not written by setup.sh; move it aside or pass --orchestrator-dir DIR." >&2
    exit 1
  fi
done

# Keep personal folders out of any repository they sit in: add each to <common>/info/exclude unless
# already ignored, and verify that git ignores it before writing private files.
exclude_in_repo() {
  local repo_root="$1" git_common="$2" path="$3" rel top
  case "$path" in "$repo_root"/*) ;; *) return 0 ;; esac
  rel="${path#"$repo_root"/}"
  top="${rel%%/*}/"
  # The whole top folder only when the repository tracks nothing in it (as .orchestrator/);
  # otherwise just this folder, so a tracked folder such as docs/ or .agents/skills/ stays visible.
  local pattern="$top"
  if [[ "$rel" == .claude/* || "$rel" == .agents/* ]]; then
    top="$rel/" pattern="$rel/"
  elif [[ "$rel" == */.claude/* || "$rel" == */.agents/* ]]; then
    top="$rel/" pattern="/$rel/"
  elif [[ -n "$(git -C "$repo_root" ls-files -- "$top" | head -1)" ]]; then
    top="$rel/" pattern="/$rel/"
  fi
  if ! git -C "$repo_root" check-ignore -q "$top"; then
    mkdir -p "$git_common/info"
    if ! grep -qxF "$pattern" "$git_common/info/exclude" 2>/dev/null; then
      echo "$pattern" >> "$git_common/info/exclude"
      echo "  excluded from git: $pattern"
    fi
    if ! git -C "$repo_root" check-ignore -q "$top"; then
      echo "$path is not ignored by git in $repo_root after updating $git_common/info/exclude." >&2
      exit 1
    fi
  fi
}

exclude_path() {
  local path="$1" parent probe top common
  parent="$(dirname "$path")"
  probe="$parent"
  while [[ ! -d "$probe" && "$probe" != "/" ]]; do
    probe="$(dirname "$probe")"
  done
  [[ -d "$probe" ]] || return 0
  git -C "$probe" rev-parse --is-inside-work-tree >/dev/null 2>&1 || return 0
  top="$(realpath "$(git -C "$probe" rev-parse --show-toplevel)")"
  common="$(git -C "$probe" rev-parse --path-format=absolute --git-common-dir)"
  exclude_in_repo "$top" "$common" "$(realpath -m "$path")"
}

exclude_worker_repo() {
  local r_root="$1" r_top r_common pattern probe
  [[ -d "$r_root" ]] || return 0
  r_root="$(realpath "$r_root")"
  if ! git -C "$r_root" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    echo "$r_root is not a git worktree; cannot install worker exclusions." >&2
    exit 1
  fi
  r_top="$(realpath "$(git -C "$r_root" rev-parse --show-toplevel)")"
  r_common="$(git -C "$r_root" rev-parse --path-format=absolute --git-common-dir)"
  exclude_in_repo "$r_top" "$r_common" "$r_top/.claude/worktrees"
  for pattern in "/INBOX_*.md" "/DECISIONS_*.md" "/HANDOFF*.md"; do
    if ! grep -qxF "$pattern" "$r_common/info/exclude" 2>/dev/null; then
      mkdir -p "$r_common/info"
      echo "$pattern" >> "$r_common/info/exclude"
      echo "  excluded from git: $pattern"
    fi
  done
  for probe in "INBOX_orc-probe.md" "DECISIONS_orc-probe.md" "HANDOFF_orc-probe.md"; do
    if ! git -C "$r_top" check-ignore -q "$probe"; then
      echo "$probe is not ignored by git in $r_top after updating $r_common/info/exclude." >&2
      exit 1
    fi
  done
}

# The state folder and board.py commit, so git needs an identity (a local repository, never pushed).
# Checked outside any repository: the new state repository does not see the checkout's own config.
if ! git -C / var GIT_COMMITTER_IDENT >/dev/null 2>&1; then
  echo "git has no identity here: set one first (git config --global user.name \"<name>\";" \
       "git config --global user.email <email>)." >&2
  exit 1
fi

exclude_path "$STATE"
exclude_path "$HANDOFFS"
exclude_worker_repo "$REPO_ROOT"
while IFS= read -r extra_repo; do
  [[ -n "$extra_repo" ]] && exclude_worker_repo "$extra_repo"
done < <(named repos)
mkdir -p "$STATE/inbox" "$HANDOFFS/active" "$HANDOFFS/archive"

if [[ ! -f "$HANDOFFS/INDEX.md" ]]; then
  cat > "$HANDOFFS/INDEX.md" <<'EOF'
# Handoffs

Rules: `HANDOFFS.md` in the orchestrator kit.

## Active

| File | Topic | Issues / PRs | Written |
|---|---|---|---|

## Archived

| File | Topic | Issues / PRs | Written | Why archived |
|---|---|---|---|---|
EOF
  echo "  wrote $HANDOFFS/INDEX.md"
fi

if [[ ! -f "$STATE/BOARD.md" ]]; then
  command cp "$KIT/BOARD.template.md" "$STATE/BOARD.md"
  echo "  wrote $STATE/BOARD.md"
fi

if [[ ! -f "$STATE/LOCAL.md" ]]; then
  # The machine's name as board.py reads it (the kernel's hostname up to its first dot), so the
  # two never disagree; `hostname -s` may answer from /etc/hosts instead.
  NODE="$(python3 -I -c 'import socket; print(socket.gethostname().split(".")[0])')"
  [[ -n "$NODE" ]] || { echo "Could not read this machine's hostname." >&2; exit 1; }
  cat > "$STATE/LOCAL.md" <<EOF
# Local settings

Personal values for this orchestrator. The kit's files refer to these.

- Owner: $OWNER
- Node: $NODE
- Main checkout: \`$REPO_ROOT\`
${ORCH_DIR:+- Orchestrator folder: \`$ORCH_DIR\`
}${CLAUDE_CONFIG:+- Claude config folder: \`$CLAUDE_CONFIG\`
}- Kit: \`$KIT\`
- State folder (this one): \`$STATE\`
- Handoffs folder: \`$HANDOFFS\`
- Handoff rules: \`$KIT/HANDOFFS.md\`
${REPORTS:+- Report list (optional; \`board.py retire\` checks it): \`$REPORTS\`
}
## Optional settings

Each is off while its value is \`none\`. To turn one on, replace \`none\` with a value (SETUP.md,
step 6, says what each takes).

- Review bot: none
- Keep Warm: none
- Permission mode: none
- Worker model: none
- Worker effort: none
- Orchestrator model: none
- Orchestrator effort: none

## Maps

Parent issues whose open sub-issues the sweep lists as ready to take, one per line:
\`- #<number> [map] <a few words>\` (COMMANDS.md, Maps). None yet.

## Notes

Your own rules and gotchas go here. A bullet that starts with "- Briefs also carry" is copied, word
for word, into every brief under "Owner's rules" (or put worker rules in BRIEF_RULES.md beside
LOCAL.md), such as a line reading
\`- Briefs also carry: run the linters before every commit.\`
EOF
  echo "  wrote $STATE/LOCAL.md"
  if [[ -n "$CLAUDE_CONFIG" ]]; then
    # The one source of the account (COMMANDS.md, Switch the account); the LOCAL.md line is for people.
    # Single quotes, the form board.py reads and any POSIX shell sources the same way.
    printf "# The Claude account every orchestrator session runs under. Written by \`board.py account switch\`;\n# board.py reads it and shells may source it. One line only.\nCLAUDE_CONFIG_DIR='%s'\n" \
      "$CLAUDE_CONFIG" > "$STATE/account.env"
    echo "  wrote $STATE/account.env"
  fi
else
  if [[ -n "$REPORTS" ]] && ! grep -q '^- Report list' "$STATE/LOCAL.md"; then
    echo "  LOCAL.md exists, so it is left as it is. To have retire check the report list, add:"
    echo "    - Report list (optional; \`board.py retire\` checks it): \`$REPORTS\`"
  fi
  if [[ -n "$ORCH_DIR" ]] && ! grep -qE '^- Orchestrator folder( \([^)]*\))?:' "$STATE/LOCAL.md"; then
    echo "  LOCAL.md exists, so it is left as it is. To start the orchestrator in $ORCH_DIR, add:"
    echo "    - Orchestrator folder: \`$ORCH_DIR\`"
  fi
fi

if [[ ! -d "$STATE/.git" ]]; then
  git -C "$STATE" init -q
  echo "  started a local git repo in $STATE (never pushed)"
fi
# Keep bin/review's local usage log and lock untracked in the state folder's git repo
# (serialized with bin/review's lock inside .git/, byte-preserving, bounded wait, atomic replace).
STATE_GIT_COMMON="$(git -C "$STATE" rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)"
if [[ -n "$STATE_GIT_COMMON" && -d "$STATE_GIT_COMMON" ]]; then
  python3 -I -c '
import errno, fcntl, os, stat, sys, time
git_common = os.fsencode(sys.argv[1])
lock_path = os.path.join(git_common, b"review-usage.lock")
info_dir = os.path.join(git_common, b"info")
excl_path = os.path.join(info_dir, b"exclude")
wanted = (b"review-usage.jsonl", b".review-usage.jsonl.*")
lfd = None
try:
    lfd = os.open(lock_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o644)
    if not stat.S_ISREG(os.fstat(lfd).st_mode):
        print("setup.sh: warning: %s is not a regular file; state git exclude not updated"
              % lock_path.decode("utf-8", "replace"), file=sys.stderr)
        sys.exit(0)
    deadline = time.monotonic() + 1.0
    while True:
        try:
            fcntl.flock(lfd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError as exc:
            if exc.errno not in (errno.EAGAIN, errno.EACCES, errno.EWOULDBLOCK):
                raise
            if time.monotonic() >= deadline:
                print("setup.sh: warning: timed out waiting for %s; state git exclude not updated"
                      % lock_path.decode("utf-8", "replace"), file=sys.stderr)
                sys.exit(0)
            time.sleep(0.02)
    raw, mode = b"", 0o644
    try:
        st = os.lstat(excl_path)
    except FileNotFoundError:
        st = None
    if st is not None:
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
            print("setup.sh: warning: %s is not a regular file; state git exclude not updated"
                  % excl_path.decode("utf-8", "replace"), file=sys.stderr)
            sys.exit(0)
        mode = st.st_mode & 0o777
        with open(excl_path, "rb") as fh:
            raw = fh.read()
    present = set(line.rstrip(b"\r").strip() for line in raw.split(b"\n"))
    to_add = [e for e in wanted if e not in present]
    if to_add:
        os.makedirs(info_dir, exist_ok=True)
        prefix = raw + (b"\n" if raw and not raw.endswith(b"\n") else b"")
        out = prefix + b"\n".join(to_add) + b"\n"
        tmp = os.path.join(info_dir, (".exclude.%d.%s.tmp" % (os.getpid(), os.urandom(6).hex())).encode("ascii"))
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
        try:
            try:
                view = memoryview(out)
                while view:
                    view = view[os.write(fd, view):]
                os.fsync(fd)
            finally:
                os.close(fd)
            os.replace(tmp, excl_path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
except OSError as exc:
    print("setup.sh: warning: could not update state git exclude (%s)" % (exc.strerror or exc), file=sys.stderr)
finally:
    if lfd is not None:
        try:
            fcntl.flock(lfd, fcntl.LOCK_UN)
        except OSError:
            pass
        os.close(lfd)
' "$STATE_GIT_COMMON"
fi
# Free-form workers append their reports to inbox/; those files stay out of the board's commits.
if [[ ! -f "$STATE/.gitignore" ]]; then
  echo "inbox/" > "$STATE/.gitignore"
  echo "  wrote $STATE/.gitignore"
fi
git -C "$STATE" add LOCAL.md BOARD.md .gitignore
[[ -f "$STATE/BRIEF_RULES.md" ]] && git -C "$STATE" add BRIEF_RULES.md
[[ -f "$STATE/account.env" ]] && git -C "$STATE" add account.env
if ! git -C "$STATE" diff --cached --quiet; then
  git -C "$STATE" commit -q -m "Orchestrator setup"
  echo "  committed the state folder's files"
fi

render_skill() {
  local tpl="$1" out="$2"
  # Plain text replacement (no sed), so any character in a path is copied as it is; the command in
  # the skill gets the path shell-quoted.
  STATE_DIR="$STATE" KIT_DIR="$KIT" BOARD_PY="$(printf %q "$KIT/board.py")" python3 -I -c '
import os, sys
text = open(sys.argv[1], encoding="utf-8").read()
for key in ("STATE_DIR", "KIT_DIR", "BOARD_PY"):
    text = text.replace("{{" + key + "}}", os.environ[key])
open(sys.argv[2], "w", encoding="utf-8").write(text)
' "$tpl" "$out"
}

# The start skills go where the orchestrator starts: --orchestrator-dir, else the checkout.
SEAT="${ORCH_DIR:-$REPO_ROOT}"
SKILL_DIR="$SEAT/.claude/skills/orchestrator"
AGY_SKILL_DIR="$SEAT/.agents/skills/orchestrator"
exclude_path "$SKILL_DIR"
exclude_path "$AGY_SKILL_DIR"

mkdir -p "$SKILL_DIR"
render_skill "$KIT/skill/SKILL.template.md" "$SKILL_DIR/SKILL.md"
echo "  wrote $SKILL_DIR/SKILL.md"

mkdir -p "$AGY_SKILL_DIR"
render_skill "$KIT/skill/SKILL.agy.template.md" "$AGY_SKILL_DIR/SKILL.md"
echo "  wrote $AGY_SKILL_DIR/SKILL.md"

# The account, for the start line below: account.env, sourced in a subshell; a state folder made
# before it has only LOCAL.md's line (board.py writes account.env from it on its first run).
if [[ -f "$STATE/account.env" ]]; then
  CLAUDE_CONFIG="$(unset CLAUDE_CONFIG_DIR; . "$STATE/account.env" >/dev/null; printf %s "${CLAUDE_CONFIG_DIR:-}")"
else
  CLAUDE_CONFIG="$(sed -n 's/^- Claude config folder: *`\{0,1\}\([^`]*\)`\{0,1\} *$/\1/p' "$STATE/LOCAL.md" | head -1)"
fi
START=""
[[ -n "$CLAUDE_CONFIG" ]] && START="CLAUDE_CONFIG_DIR=$(printf %q "$CLAUDE_CONFIG") "
# The by-hand start line carries the flags board.py start would add from LOCAL.md.
MODE_FLAG=""
for pair in "Permission mode:--permission-mode" "Orchestrator model:--model" "Orchestrator effort:--effort"; do
  value="$(sed -n "s/^- ${pair%%:*}: *\`\{0,1\}\([^\`]*\)\`\{0,1\} *$/\1/p" "$STATE/LOCAL.md" | head -1)"
  # Unset as board.py reads it: none, off, no or -, in any case.
  case "${value,,}" in ""|none|off|no|-) ;; *) MODE_FLAG+=" ${pair#*:} $(printf %q "$value")" ;; esac
done

cat <<EOF

Done. Check LOCAL.md first (SETUP.md, step 6), then start the orchestrator (step 7) from $SEAT with
  python3 $(printf %q "$KIT/board.py") --board $(printf %q "$STATE/BOARD.md") start
or in agy with
  python3 $(printf %q "$KIT/board.py") --board $(printf %q "$STATE/BOARD.md") start --agent agy
or by hand, from $SEAT:
  cd $(printf %q "$SEAT") && ${START}claude -n orchestrator --remote-control orchestrator${MODE_FLAG}     then run /orchestrator
Worker sessions need Claude Code with 'claude --bg' and 'claude agents', or optional agy/copilot CLI workers inside Herdr (see $KIT/COMMANDS.md).
EOF
