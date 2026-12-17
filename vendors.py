"""Which vendor runs a worker, read from the row's Model cell, and one adapter class per vendor.

The Model cell reads `[vendor] <model> [<effort>]`. Whitespace and a matched pair of backticks
around the whole cell are stripped first, then a matched Markdown emphasis pair (**, __, *, _)
around the whole cell, then surrounding backticks and emphasis from each word; words are matched
NFKC-normalised. Only a configured vendor word (VENDORS, any case) as the first word names the
vendor; any other text
is a Claude worker's free-text model, kept whole (every board made before vendors reads as
before). A first word that looks like a vendor but is not configured (`codex`, `agyy`,
`gemini-4-neon`, `openai/gpt-5`), or a model after `claude` that does, is for launch and wake
to refuse, not to send to Claude.

Python 3.6, standard library only: board.py imports it from its own folder.
"""
import re
import unicodedata

VENDORS = ("claude", "agy", "copilot")  # the configured vendor words; the first is the default
DEFAULT = VENDORS[0]
EFFORTS = ("low", "medium", "high", "xhigh", "max")
# Vendor-specific effort words accepted in a Model cell (`copilot` adds none/minimal).
VENDOR_EFFORTS = {
    "claude": EFFORTS,
    "agy": EFFORTS,
    "copilot": ("none", "minimal") + EFFORTS,
}
# The word a worker's name ends in, by vendor, before any replacement number: `orc-x-cld`,
# `orc-x-cld-2`. launch checks it only while LOCAL.md says `- vendor in names: on`.
SUFFIX = {"claude": "cld", "agy": "agy", "copilot": "cop"}
EMPTY = "—"  # the board's empty-cell marker
# Prefixes of a word, or of any "/"- or ":"-separated part of it, that name a vendor this kit
# has no adapter for (gpt5, Gemini2.5, codex_mini, openai/gpt-5, models/gemini-2.5); a word
# starting "agy" or "copilot" other than the exact vendor word is one too, and so is an OpenAI
# "o" model (o1, o3, o4-mini).
# A denylist cannot be complete: a vendor named nowhere here reads as a Claude free-text model.
VENDOR_LIKE = ("codex", "gemini", "openai", "gpt", "google", "antigravity", "grok", "deepseek",
               "llama", "mistral", "qwen", "chatgpt", "gemma", "ghcp", "mai", "kimi")
# Unicode hyphens and minus signs read as "-" when a word is matched; quotes and brackets around
# it are dropped. Only for matching: a cell is never rewritten.
HYPHENS = {ord(c): "-" for c in "\u2010\u2011\u2012\u2013\u2014\u2015\u2212\ufe58\ufe63\uff0d"}
WRAPPERS = "`\"'()[]{}<>\u201c\u201d\u2018\u2019\u00ab\u00bb"
# A word made only of these is a separator, not a model: "agy / high", "claude —".
SEPARATORS = "/|:,;-\u2010\u2011\u2012\u2013\u2014\u2015"


def clean(text):
    """TEXT without surrounding whitespace and without one matched pair of backtick runs around
    the whole of it (`agy gemini high`, ``x``); per-word backticks (`opus` / `medium`) are kept.
    The empty-cell marker reads as ""."""
    text = (text or "").strip()
    m = re.fullmatch(r"(`+)([^`]*)\1", text)
    text = m.group(2).strip() if m else text
    return "" if text == EMPTY else text


# A matched Markdown emphasis pair around a whole cell or a word: **x**, __x__, *x*, _x_.
EMPHASIS = re.compile(r"(\*\*|__|\*|_)([^*_]+)\1")


def unemphasize(text):
    """TEXT without one matched Markdown emphasis pair around the whole of it (`**agy gemini**`,
    `_gpt-5_`); text with none, or with emphasis on a part only (`**Opus** / high`, `opus_test`),
    is returned as given."""
    m = EMPHASIS.fullmatch(text)
    return m.group(2).strip() if m else text


def words_of(text):
    """The words of TEXT, without one matched emphasis pair around the whole cell, and each
    word without surrounding backticks and one matched emphasis pair (`*agy* gemini`); a word
    left empty is dropped. A Claude free-text cell is never rewritten: parse_model_cell keeps
    it whole."""
    text = unemphasize(clean(text))
    return [w for w in (unemphasize(x.strip("`").strip()).strip("`").strip() for x in text.split()) if w]


def norm(word):
    """WORD as vendor matching reads it: NFKC-normalised (full-width letters read as ASCII) and
    lowercased. Only for matching: a word is never rewritten."""
    return unicodedata.normalize("NFKC", word or "").lower()


def vendor_word(text):
    """The configured vendor word TEXT starts with (any case; returned lowercased), or None (a
    Claude free-text model)."""
    words = words_of(text)
    return norm(words[0]) if words and norm(words[0]) in VENDORS else None


def is_separator(word):
    """True for a word made only of separator characters ("/", "—", "|")."""
    return bool(word) and all(c in SEPARATORS for c in word)


def parse_model_cell(text):
    """(vendor, model, effort) of a Model cell. Without a configured vendor word first (any
    case; returned lowercased), the vendor is claude, the whole text is the model and the effort
    is None. After a vendor word, a last word that is an effort (any case; returned lowercased)
    is the effort when a model comes before it, and a separator word just before the effort is
    dropped; a model made only of separators is no model: "agy / high" and "claude —" have none."""
    text = clean(text)
    words = words_of(text)
    vendor = vendor_word(text)
    if not vendor:
        return DEFAULT, text, None
    rest = words[1:]
    efforts = VENDOR_EFFORTS.get(vendor, EFFORTS)
    effort = rest.pop().lower() if len(rest) >= 2 and rest[-1].lower() in efforts else None
    if effort and is_separator(rest[-1]):
        rest.pop()
    if all(is_separator(w) for w in rest):
        rest = []
    return vendor, " ".join(rest), effort


def looks_like_vendor(word):
    """True for a word that reads as a vendor but is not configured. The word is matched in any
    case, with Unicode hyphens read as "-" and quotes and brackets around it dropped: true when
    it, or any of its "/"- or ":"-separated parts, starts with one of VENDOR_LIKE ("gpt5",
    "(gpt-5)", "vertex_ai/gemini-2"), starts with "agy" but is not agy ("agyy"), or is an
    OpenAI "o" model ("o3", "o4-mini"). A configured vendor word in quotes or brackets ('"agy"')
    is true too: it is not the vendor word, so it must not read as Claude. Claude names (opus,
    sonnet, haiku, fable, claude-*) are false. A denylist cannot be complete: o-series, grok,
    deepseek, llama, mistral and qwen are listed as the obvious ones; any vendor not listed
    reads as a Claude free-text model."""
    raw = unemphasize(norm(word).strip().strip("`").strip())
    core = raw.translate(HYPHENS).strip(WRAPPERS + "*_").strip()
    if core in VENDORS:
        return raw != core
    for part in re.split(r"[/:]", core):
        if part.startswith(VENDOR_LIKE) or re.match(r"o\d", part) or part.startswith(("agy", "copilot")):
            return True
    return False


def vendor_of(row):
    """The vendor of a board row ({column key: cell}, as board.py's active_rows gives it): the
    first word when it is a configured vendor word in any case (`AGY gemini` is agy), else claude.
    Never raises: a vendor-like word that is not configured reads as claude here."""
    return parse_model_cell(row.get("model", ""))[0]


def missing_model(vendor, where="the model cell"):
    """The refusal for a vendor word with no model after it."""
    return f"no model after the vendor word '{vendor}' in {where}: name a model after the vendor word"


class NotBuilt(Exception):
    """A configured vendor whose adapter this kit does not have yet."""


class Adapter:
    """One worker vendor: the verbs board.py runs on a worker."""
    vendor = None

    def launch(self, *args, **kwargs):
        raise NotImplementedError

    def alive(self, *args, **kwargs):
        raise NotImplementedError

    def wake(self, *args, **kwargs):
        raise NotImplementedError

    def stop(self, *args, **kwargs):
        raise NotImplementedError

    def context(self, *args, **kwargs):
        raise NotImplementedError

    def send(self, *args, **kwargs):
        raise NotImplementedError


class ClaudeAdapter(Adapter):
    """Claude Code workers. A marker for now: board.py keeps its own Claude code paths."""
    vendor = "claude"


class AgyAdapter(Adapter):
    """Antigravity CLI (`agy`) workers in Herdr panes. A marker: board.py's agy paths and
    agy.py hold the verbs."""
    vendor = "agy"


class CopilotAdapter(Adapter):
    """GitHub Copilot CLI (`copilot`) workers in Herdr panes. A marker: board.py's Herdr worker
    paths and copilot.py hold the verbs."""
    vendor = "copilot"


def adapter_for(vendor):
    """An adapter instance for VENDOR; NotBuilt for a configured vendor not built yet."""
    if vendor == "claude":
        return ClaudeAdapter()
    if vendor == "agy":
        return AgyAdapter()
    if vendor == "copilot":
        return CopilotAdapter()
    if vendor in VENDORS:
        raise NotBuilt(f"{vendor} workers are not built yet in this kit; see the multi-agent design")
    raise ValueError(f"unknown vendor {vendor!r}")


def refusal(text, where="the model cell"):
    """Why launch or wake must refuse a worker whose model is TEXT, or None for a Claude one:
    an unconfigured vendor-like first word, a model word after `claude` that is vendor-like or a
    vendor word ("claude gemini-2.5-pro", "claude agy x"), a vendor other than claude with no
    model after it, or a vendor whose adapter is not built yet. (A bare `claude` is launch's to
    refuse in --model: in a row's cell it reads as before.)"""
    words = words_of(text)
    if words and looks_like_vendor(words[0]):
        return f"unknown vendor word '{words[0]}' in {where}"
    vendor, model, _ = parse_model_cell(text)
    if vendor == DEFAULT and vendor_word(text):
        other = next((w for w in model.split() if looks_like_vendor(w) or norm(w) in VENDORS), None)
        if other:
            return (f"the model '{other}' after the vendor word 'claude' in {where} names another vendor: "
                    "a claude worker takes a Claude model")
    if vendor != DEFAULT and not model:
        return missing_model(vendor, where)
    try:
        adapter_for(vendor)
    except NotBuilt as e:
        return str(e)
    return None


def _suffix_at_end(name, vendor):
    """The match of VENDOR's suffix at the end of NAME, before an optional replacement number."""
    return re.search(rf"-{re.escape(SUFFIX[vendor])}(-\d+)?\Z", name)


def name_vendor(name):
    """The vendor whose SUFFIX NAME ends in, before an optional replacement number (`x-cld`,
    `x-agy-2`), or None for a name without one (`orc-769`)."""
    return next((v for v in SUFFIX if _suffix_at_end(name, v)), None)


def name_for(name, vendor):
    """NAME with VENDOR's suffix: another vendor's suffix is swapped, keeping its replacement
    number (`x-agy-2` -> `x-cld-2`); a name without one gets it at the end (`orc-769` ->
    `orc-769-cld`: a trailing number may be an issue's, not a replacement's)."""
    has = name_vendor(name)
    if has:
        m = _suffix_at_end(name, has)
        return f"{name[:m.start()]}-{SUFFIX[vendor]}{m.group(1) or ''}"
    return f"{name}-{SUFFIX[vendor]}"
