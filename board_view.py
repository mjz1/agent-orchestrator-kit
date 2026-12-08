#!/usr/bin/env python3
"""A read-only view of BOARD.md for a terminal pane: open decisions first, then one or two lines
per Active row, then Watching.

  board_view.py [--board PATH] [--plain]

In a terminal it scrolls: arrows or j/k a line, PgUp/PgDn or space/b a page, g/G top/bottom,
r reload, q quit. It reloads by itself when BOARD.md changes. --plain, or output that is not a
terminal (a pipe, `watch`), prints the view once. The board is BOARD.md in the current folder
unless --board names it. Standard library only; never writes.
"""
import os
import sys
import textwrap

ORDER = ["blocked", "waiting-merge", "waiting-review", "running", "idle", "stopped"]
NONE = ("", "—", "-")


def sections(text):
    out, name = {}, None
    for line in text.splitlines():
        if line.startswith("## "):
            name = line[3:].strip()
            out[name] = []
        elif name:
            out[name].append(line)
    return out


def split_row(line):
    cells, cur, i = [], "", 0
    body = line.strip()[1:-1] if line.strip().endswith("|") else line.strip()[1:]
    while i < len(body):
        if body[i] == "\\" and body[i + 1:i + 2] == "|":
            cur, i = cur + "|", i + 2
            continue
        if body[i] == "|":
            cells.append(cur.strip())
            cur = ""
        else:
            cur += body[i]
        i += 1
    return cells + [cur.strip()]


def table(body):
    rows = [l for l in body if l.startswith("|")]
    if len(rows) < 2:
        return []
    head = split_row(rows[0])
    return [dict(zip(head, split_row(r))) for r in rows[2:]]


def plain(text):
    return " ".join(text.replace("`", "").replace("**", "").split())


def fit(text, width):
    return text if len(text) <= width else text[:max(0, width - 1)] + "…"


def render(text, width, done_count=None):
    """The view as (lines, kinds): kind "head" for a section heading, else "text"."""
    width = max(30, width)
    secs = sections(text)
    out = []

    def head(s):
        out.append(("head", s))

    def add(s):
        out.append(("text", s))

    waiting = table(secs.get("Waiting on owner", []))
    head(f"WAITING ON YOU ({len(waiting)})")
    for r in waiting:
        words = f"{r.get('#', '')} {plain(r.get('Session', ''))}: {plain(r.get('Question', ''))}"
        for l in textwrap.wrap(words, width, initial_indent="  ", subsequent_indent="      ") or [""]:
            add(l)
        add("")

    active = table(secs.get("Active", []))
    head(f"ACTIVE ({len(active)})")
    word = lambda r: (plain(r.get("State", "")).split(" ") or ["?"])[0].split("(")[0].rstrip(";,") or "?"
    rank = lambda r: ORDER.index(word(r)) if word(r) in ORDER else len(ORDER)
    for r in sorted(active, key=rank):
        name = plain(r.get("Session", ""))
        name = name[len("orc-"):] if name.startswith("orc-") else name
        waits = plain(r.get("Waits on", ""))
        add(fit(f"  {name:<16} {word(r):<14} {waits if waits not in NONE else plain(r.get('Issues / PRs', ''))}", width))
        nxt = plain(r.get("Next action", ""))
        if nxt not in NONE:
            add(fit(f"  {'':<16} next: {nxt}", width))
    add("")

    watching = table(secs.get("Watching", []))
    head(f"WATCHING ({len(watching)})")
    for r in watching:
        add(fit(f"  {plain(r.get('Item', ''))}: when {plain(r.get('Condition', ''))}", width))
    if done_count is not None:
        add("")
        add(f"done: {done_count} (DONE.md)")
    return [l for _, l in out], [k for k, _ in out]


def done_count(board):
    path = os.path.join(os.path.dirname(os.path.abspath(board)), "DONE.md")
    try:
        with open(path) as fh:
            return sum(1 for line in fh if line.startswith("| `"))
    except OSError:
        return None


def read(board):
    try:
        with open(board) as fh:
            return fh.read(), os.stat(board).st_mtime
    except OSError as exc:
        return f"## Waiting on owner\n\ncannot read {board}: {exc}\n", None


def clamp(top, total, height):
    return max(0, min(top, total - height))


KEYS = {"j": 1, "k": -1, " ": "page", "b": "-page", "g": "top", "G": "bottom"}


def step(top, key, total, height):
    """The new top line after KEY ("down", "up", "npage", "ppage" or a letter)."""
    move = {"down": 1, "up": -1, "npage": "page", "ppage": "-page"}.get(key, KEYS.get(key, 0))
    if move == "page":
        top += max(1, height - 1)
    elif move == "-page":
        top -= max(1, height - 1)
    elif move == "top":
        top = 0
    elif move == "bottom":
        top = total
    else:
        top += move
    return clamp(top, total, height)


def interactive(board):
    import curses
    import time

    def run(scr):
        curses.curs_set(0)
        scr.timeout(1000)  # wake every second to look for a change on disk
        top, text, mtime, loaded = 0, None, None, ""
        names = {curses.KEY_DOWN: "down", curses.KEY_UP: "up", curses.KEY_NPAGE: "npage",
                 curses.KEY_PPAGE: "ppage", curses.KEY_HOME: "g", curses.KEY_END: "G"}
        force = True
        while True:
            try:
                current = os.stat(board).st_mtime
            except OSError:
                current = None
            if force or current != mtime:
                text, mtime = read(board)
                loaded, force = time.strftime("%H:%M:%S"), False
            h, w = scr.getmaxyx()
            lines, kinds = render(text, w - 1, done_count(board))
            body = max(1, h - 1)
            top = clamp(top, len(lines), body)
            scr.erase()
            for y, (line, kind) in enumerate(zip(lines[top:top + body], kinds[top:top + body])):
                scr.addnstr(y, 0, line, w - 1, curses.A_BOLD if kind == "head" else 0)
            status = (f" {top + 1}-{min(top + body, len(lines))} of {len(lines)} · read {loaded}"
                      " · j/k PgUp/PgDn g/G r q ")
            scr.addnstr(h - 1, 0, status.ljust(w - 1), w - 1, curses.A_REVERSE)
            scr.refresh()
            c = scr.getch()
            if c == -1 or c == curses.KEY_RESIZE:
                continue
            key = names.get(c) or (chr(c) if 0 <= c < 256 else "")
            if key in ("q", "Q"):
                return
            if key == "r":
                force = True
                continue
            top = step(top, key, len(lines), body)

    curses.wrapper(run)


def main(argv):
    board, want_plain = "BOARD.md", False
    while argv:
        a = argv.pop(0)
        if a == "--board" and argv:
            board = argv.pop(0)
        elif a == "--plain":
            want_plain = True
        else:
            sys.exit(__doc__)
    if want_plain or not (sys.stdout.isatty() and sys.stdin.isatty()):
        import shutil
        text, _ = read(board)
        print("\n".join(render(text, shutil.get_terminal_size((90, 40)).columns - 1,
                               done_count(board))[0]))
        return 0
    try:
        interactive(board)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
