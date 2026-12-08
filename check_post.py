#!/usr/bin/env python3
"""Check a text before it is posted to GitHub (a PR body, an issue, a comment).

  check_post.py FILE [--title T] [--kind pr|issue|comment] [--max-words N] [--max-title 60]
                [--path PREFIX]... [--summary-heading "## Summary"]

Checks: words outside <details> blocks and HTML comments (a word is a token with a letter or a
digit) at most 250, a level to write under, not to trim to; or at most N when --max-words is
given; the title at most --max-title characters; no machine paths in the text or the title
(/tmp/, the folder that holds your home folder, each --path PREFIX and each prefix in
$CHECK_POST_PATHS, colon-separated); no generated-by footer; for --kind pr or issue, the
first line of the body is --summary-heading (default `## Summary`; an empty value skips this).
The defaults are a house style: change them with the flags to suit your repository. Prints "ok" and the counts, or each failure on its own
line and exits 1. No dependencies; runs on Python 3.6.
"""
import argparse
import os
import re
import sys

AIM = 250  # words: the default; above it a text is tightened, not trimmed to a limit


def path_prefixes(extra=()):
    """Machine path prefixes: /tmp/, the folder holding the home folder (the home folder itself when
    that is directly under /, as /root is), $CHECK_POST_PATHS, EXTRA."""
    home = os.path.expanduser("~").rstrip("/")
    home_parent = os.path.dirname(home)
    mine = home_parent if home_parent not in ("", "/") else home
    found = ["/tmp/"] + ([mine + "/"] if mine else [])
    found += [p for p in os.environ.get("CHECK_POST_PATHS", "").split(":") if p] + list(extra)
    return sorted(set(found), key=len, reverse=True)


def path_pattern(prefixes):
    """A prefix counts at the start of a path (not inside a URL or a repository path such as
    src/users/) and followed by a further path part: /users/u is a machine path, GET /users is not."""
    return re.compile(r"(?<![\w.~/:-])(" + "|".join(re.escape(p.rstrip("/")) for p in prefixes)
                      + r")(?=/[^\s/)\]`'\"])")


FOOTER = re.compile(r"generated (with|by) .{0,40}claude|co-authored-by:.{0,40}claude|\U0001F916 generated",
                    re.IGNORECASE)


def visible(text):
    """TEXT without HTML comments and <details> blocks (nested ones included)."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    out, depth, pos = [], 0, 0
    for m in re.finditer(r"<(/?)details\b[^>]*>", text, flags=re.IGNORECASE):
        if depth == 0:
            out.append(text[pos:m.start()])
        depth = max(0, depth + (-1 if m.group(1) else 1))
        pos = m.end()
    if depth == 0:
        out.append(text[pos:])
    return "".join(out)


def words(text):
    return [w for w in text.split() if re.search(r"\w", w)]


def check(text, title=None, kind=None, max_words=None, max_title=60, paths=(), heading="## Summary"):
    """The list of failures, and the visible word count. With MAX_WORDS None, the count is
    held to AIM. PATHS adds machine path prefixes to path_prefixes()'s."""
    failures = []
    pattern = path_pattern(path_prefixes(paths))
    n = len(words(visible(text)))
    if max_words is None and n > AIM:
        failures.append(f"{n} words outside <details>; aim for at most {AIM}. Tighten: do not trim "
                        "to the limit. Cut what a reader deciding does not need, or move evidence "
                        "into <details>.")
    elif max_words is not None and n > max_words:
        failures.append(f"{n} words outside <details>; the limit is {max_words}. Move evidence into "
                        "<details> or cut.")
    if title is not None and len(title) > max_title:
        failures.append(f"title is {len(title)} characters; the limit is {max_title}.")
    for where, value in (("title", title or ""), ("text", text)):
        for path in sorted(set(pattern.findall(value))):
            failures.append(f"{where} has a machine path ({path}).")
    if FOOTER.search(text):
        failures.append("text has a generated-by footer: " + FOOTER.search(text).group(0) + ".")
    if kind in ("pr", "issue") and heading:
        lines = [l.strip() for l in re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).splitlines()]
        first = next((l for l in lines if l), "")
        if first != heading:
            failures.append(f"the first line is {first[:40]!r}; a {kind} body opens with '{heading}'.")
    return failures, n


def main(argv):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("file")
    p.add_argument("--title")
    p.add_argument("--kind", choices=["pr", "issue", "comment"])
    p.add_argument("--max-words", type=int)
    p.add_argument("--max-title", type=int, default=60)
    p.add_argument("--path", action="append", default=[], help="a machine path prefix (repeatable)")
    p.add_argument("--summary-heading", default="## Summary",
                   help="the line a PR or issue body opens with; empty: no check")
    a = p.parse_args(argv)
    with open(a.file, encoding="utf-8") as fh:
        text = fh.read()
    failures, n = check(text, a.title, a.kind, a.max_words, a.max_title, a.path, a.summary_heading)
    if failures:
        print("\n".join(failures))
        return 1
    print(f"ok: {n} words outside <details>" +
          (f", title {len(a.title)} characters" if a.title is not None else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
