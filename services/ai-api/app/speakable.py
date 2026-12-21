"""Words that are only a label are never spoken, shown or sent as the assistant's own words (2 Dec 2026, the first staging call: the voice said "ask variety", "ask visit", "ask more" before its lines).

The goal-call prompt asks the model to put a topic tag such as {q_parent} before each question and promises "the tag is removed before anything is spoken". The model made up its own tags
({ask_silk}, {ask_type_again}, ...), and every remover only knew `q_...`. So this is the rule for EVERY voice and every text the assistant writes: any {...} segment (nested ones too), a stray
brace, and everything that LOOKS like a label is removed, whatever it is called. A label looks like: a snake_case word, a word that starts with ask / q_ / q1..q9 / end_, `ask` and up to three words
or hyphenated ("ask visit", "ask-visit", "askVisit"). Where they stand: [square], <angle>, (round, snake_case only: "(ask the shop)" is a sentence and stays), **bold**, #hash, bare ("ask_visit: hello",
"q_parent hello"), full-width and CJK brackets ({ [ ( 【 〔 「 « ... are folded to plain ones first, with the NFKC rule of the character), a zero-width character inside a label, [[double]] brackets.
Real text is never touched: "price < 5000", "5 < 7 and 9 > 3", "I <3 it", "[ok]", "(see below)", the call's own end mark [END] (exactly upper case).

Written text (`curly_only`: the chat answer and the WhatsApp draft) keeps links and markup that can be real ([price_list](https://x), <b>), but a snake_case [label] that is not a link and an <ask_visit> tag
are removed too: a customer never receives a bracketed label.

It is a counter and a log line (never the words); if nothing real is left the caller says its safe line.

Used by: the conversation loop (phone and browser voice) on the model's stream, the transcript, every text-to-speech adapter (the last stop before a voice engine), the replies of the
automatic WhatsApp answer and the assistant's chat answers. Real text never needs these characters: a business's own words are never touched anywhere else.
"""

# ruff: noqa: E501
from __future__ import annotations

import hashlib
import logging
import re
import threading
import unicodedata
from collections.abc import AsyncIterator, Callable

log = logging.getLogger("app.speakable")

_ZW = "​‌‍⁠﻿­"
_ZW_RE = re.compile(f"[{_ZW}]")


def _fold_table() -> dict[int, int]:
    """One character to one character (so a position never moves): full-width forms and the maths letters by their NFKC form, CJK brackets and guillemets to square brackets."""
    table: dict[int, int] = {cp: cp - 0xFEE0 for cp in range(0xFF01, 0xFF5F)}   # ｛ ｝ ［ ］ （ ） ＜ ＞ ＿ and the full-width letters (what NFKC makes of them)
    for cp in range(0x1D400, 0x1D800):   # 𝐚𝐬𝐤 and the other mathematical letters and digits
        folded = unicodedata.normalize("NFKC", chr(cp))
        if len(folded) == 1 and folded.isascii():
            table[cp] = ord(folded)
    for ch in "【〔〖「『«‹〈《［":
        table[ord(ch)] = ord("[")
    for ch in "】〕〗」』»›〉》］":
        table[ord(ch)] = ord("]")
    return table


_FOLD = _fold_table()

# {tag}: anything between a pair of braces (a tag is short; 80 keeps a runaway brace from eating a paragraph). The innermost pair goes first and the removal repeats, so {ask{x}} and {a{b}c} leave nothing.
_CURLY = re.compile(r"\{[^{}]{0,80}\}")
_STRAY = re.compile(r"[{}]")
_SQUARE = re.compile(r"(\[+)([^\[\]\n]{1,80})(\]+)")
_ANGLE = re.compile(r"<(/?)([A-Za-z][^<>\n]{0,60}?)(/?)>")
_ROUND = re.compile(r"(\(+)([^()\n]{1,64})(\)+)")
_BOLD = re.compile(r"(?<![\w*])\*{1,3}([A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]{0,60})\*{1,3}(?![\w*])")
_HASH = re.compile(r"(?<![\w#&/])#{1,3}[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]{0,60}(?!\w)")
_BARE = re.compile(r"(?<![\w@/.:#*-])(?:(?:[Aa][Ss][Kk]|[Ee][Nn][Dd]|[Qq]\d{0,2})_[A-Za-z0-9_]+|[Aa][Ss][Kk](?:[A-Z][a-z0-9]+)+)(?![\w@])[:;]?")
_EMPTY_PAIRS = re.compile(r"\[\s*\]|\(\s*\)")
_SPACES = re.compile(r"[ \t ]{2,}")
_SNAKE = re.compile(r"[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]{0,60}")
_ASK = re.compile(r"(?i:ask)(?:(?:[ _-]+[A-Za-z0-9]+){0,3}|[A-Z][A-Za-z0-9]*)")
_QN = re.compile(r"[qQ][1-9][0-9]?")
_END_WORD = re.compile(r"[Ee][Nn][Dd]")
_PLAIN_WORD = re.compile(r"[A-Za-z][A-Za-z0-9_]*")
_MAYBE = re.compile(r"[{}\[<(_]|(?i:ask)")

_lock = threading.Lock()
_counts = {"removed": 0}


def removed_so_far() -> int:
    """How many label segments this process has taken out (a counter for tests and the log)."""
    return _counts["removed"]


def _is_square_label(inner: str, written: bool) -> bool:
    s = _ZW_RE.sub("", inner).strip()
    if not s or len(s) > 64:
        return False
    if _SNAKE.fullmatch(s):
        return True
    if written:
        return False
    return bool(_ASK.fullmatch(s) or _QN.fullmatch(s) or (_END_WORD.fullmatch(s) and s != "END"))   # [END] (upper case) is the call's own mark


def _is_angle_label(inner: str, written: bool) -> bool:
    s = _ZW_RE.sub("", inner).strip().rstrip("/").strip()
    if not s:
        return False
    if _SNAKE.fullmatch(s) or _ASK.fullmatch(s) or _QN.fullmatch(s) or _END_WORD.fullmatch(s):
        return True
    return not written and bool(_PLAIN_WORD.fullmatch(s))   # spoken: any <word> is a tag that drifted in ("<break>", "</tag>"); written: <b> may be real


def _is_round_label(inner: str) -> bool:
    return bool(_SNAKE.fullmatch(_ZW_RE.sub("", inner).strip()))   # only a snake_case word: "(see below)" and "(ask the shop)" are sentences


def _sub(pattern: re.Pattern[str], text: str, drop: Callable[[re.Match[str]], bool]) -> tuple[str, int]:
    """`pattern` replaced by nothing where `drop(match)` says it is a label; the number removed."""
    count = 0

    def one(m: re.Match[str]) -> str:
        nonlocal count
        if drop(m):
            count += 1
            return ""
        return m.group(0)

    return pattern.sub(one, text), count


def _remove(text: str, curly_only: bool, kinds: dict[str, int] | None = None) -> tuple[str, int]:
    """The text (already folded) without its labels, and how many were removed. No logging, no whitespace work. `kinds` (3 Dec 2026): when given, how many of each CLASS of segment were removed
    (brace, square, angle, round, markup = bold/hash/bare snake_case, stray = a lone brace): a closed list, never a word, so the log can say what kind of label still reaches the speak step."""
    n = 0

    def note(kind: str, count: int) -> None:
        if kinds is not None and count:
            kinds[kind] = kinds.get(kind, 0) + count

    while True:   # nested braces: the innermost pair first, again until none is left
        text, k = _sub(_CURLY, text, lambda m: not re.search(r"\n[ \t]*\n", m.group(0)))
        if not k:
            break
        n += k
        note("brace", k)
    if curly_only:
        text, k = _sub(_SQUARE, text, lambda m: _is_square_label(m.group(2), True) and not m.string.startswith("(", m.end()))   # a [link](label) survives
        n += k
        note("square", k)
        text, k = _sub(_ANGLE, text, lambda m: _is_angle_label(m.group(2), True))
        n += k
        note("angle", k)
    else:
        for kind, pattern, drop in (
            ("square", _SQUARE, lambda m: _is_square_label(m.group(2), False)),
            ("angle", _ANGLE, lambda m: _is_angle_label(m.group(2), False)),
            ("round", _ROUND, lambda m: _is_round_label(m.group(2))),
            ("markup", _BOLD, lambda m: True),
            ("markup", _HASH, lambda m: True),
            ("markup", _BARE, lambda m: True),
        ):
            text, k = _sub(pattern, text, drop)
            n += k
            note(kind, k)
        if n:
            text, k = _sub(_EMPTY_PAIRS, text, lambda m: True)   # "[ {x} ]" leaves "[ ]": the empty pair goes too
    text, k = _STRAY.subn("", text)
    note("stray", k)
    return text, n + k


def has_label(text: str) -> bool:
    folded = text.translate(_FOLD) if text else ""
    return bool(_MAYBE.search(folded)) and _remove(folded, False)[1] > 0


def _finish(text: str, *, channel: str, curly_only: bool, strip_front: bool) -> str:
    folded = text.translate(_FOLD) if text else ""
    if not _MAYBE.search(folded):
        return text
    kinds: dict[str, int] = {}
    removed, n = _remove(folded, curly_only, kinds)
    if not n:
        return text
    with _lock:
        _counts["removed"] += n
    zero_width = sum(1 for ch in text if ch in "\u200b\u200c\u200d\u2060\ufeff")   # a hidden character is how a label is smuggled past a plain look (counted, never shown)
    log.warning("speakable: %d label segment(s) removed channel=%s kinds=%s", n, channel or "-", ",".join(f"{k}:{v}" for k, v in sorted(kinds.items())) + (f",zero_width:{zero_width}" if zero_width else ""))   # classes and counts only, never a word
    out = _SPACES.sub(" ", removed)
    return out.lstrip(" \t") if strip_front and out[:1] in " \t" and text[:1] not in " \t" else out   # a tag at the very start leaves no gap in front of the words


def without_labels(text: str, *, channel: str = "", curly_only: bool = False) -> str:
    """The text without any label segment or brace. Other characters and line breaks stay as they are (a text with no label is returned as it came); the gap a tag leaves is closed. No customer word is logged.
    `curly_only`: for written text (chat, WhatsApp drafts), where a [link](label) or a <b> can be real: {labels}, stray braces, a snake_case [label] that is not a link and an <ask_visit> go."""
    return _finish(text, channel=channel, curly_only=curly_only, strip_front=True)


# the owner, 21 Dec 2026: "bye" is said in a normal, calm voice. The voice reads "!" as excitement (the same Telugu line: top pitch 364 Hz with it, 276 Hz with a full stop), so a goodbye or a thank-you is SPOKEN with a full
# stop, whoever wrote it (our fixed lines or the model). Only the sound: what is stored and shown keeps its own marks, and every other "!" stays.
_GOODBYE = re.compile(
    r"((?:\b(?:good)?bye\b|\bthank you\b|\bthanks\b|\bhave a (?:good|nice) day\b|బై|బాయ్|థాంక్స్|థ్యాంక్స్|థాంక్యూ|ధన్యవాదాలు|నమస్కారం|धन्यवाद|शुक्रिया|नमस्ते|बाय|ಧನ್ಯವಾದ|ಥ್ಯಾಂಕ್ಸ್|ನಮಸ್ಕಾರ|ಬೈ|நன்றி|பை|നന്ദി|ബൈ)[^.!?।]{0,25})!+",
    re.IGNORECASE)


def calm_goodbye(text: str) -> str:
    return _GOODBYE.sub(r"\1.", text)


def clean(text: str, *, channel: str = "") -> str:
    """For speech: `without_labels`, then one line, single spaces; on its way to a voice engine (`tts`) a goodbye loses its "!"."""
    out = " ".join(without_labels(text, channel=channel).split())
    return calm_goodbye(out) if channel == "tts" else out


def fingerprint(text: str) -> str:
    """Eight hex characters that say whether two texts are the same, without saying what they are (for the per-turn log line)."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


# --------------------------------------------------------------------------------------------------------------------------- the stream
_HOLD_MAX = 120   # a label is short; an opener this far back is not waiting for its closer any more
_CHARS = f"A-Za-z0-9_\\-{_ZW}"
_ANGLE_START = re.compile(r"<(?:/?[A-Za-z]|/?\Z)")
_PLAUSIBLE: dict[str, re.Pattern[str]] = {   # what an opener's text may look like so far if it can still become a label
    "{": re.compile(r"(?s).*"),
    "[": re.compile(rf"\[[\[\]{_CHARS}]*(?: [\[\]{_CHARS}]*){{0,3}}\Z"),
    "(": re.compile(rf"\([()A-Za-z0-9_{_ZW}]*\Z"),
    "<": re.compile(rf"<(?:/?[{_CHARS}]*(?: [{_CHARS}]*){{0,3}})?/?\Z"),
}
_CLOSERS = {"}": "{", "]": "[", ")": "(", ">": "<"}
_TAIL = re.compile(r"(?<![A-Za-z0-9_@/.:\-])(\*{1,3}|#{1,3}|)([A-Za-z0-9_]*)(\**)\Z")
_ASK_PREFIX = re.compile(r"a(?:sk?)?")
_Q_PREFIX = re.compile(r"q\d{0,2}(?:_[a-z0-9_]*)?")
_END_PREFIX = re.compile(r"e(?:n(?:d(?:_[a-z0-9_]*)?)?)?")


def _could_be_bare(token: str) -> bool:
    """A word at the end of the buffer that may still grow into ask_visit / q_parent / end_call / askVisit."""
    lower = token.lower()
    if _ASK_PREFIX.fullmatch(lower):   # "a", "as", "ask"
        return True
    if lower.startswith("ask"):
        rest = token[3:]
        return rest[0] == "_" or rest[0].isupper()
    return bool(_Q_PREFIX.fullmatch(lower) or _END_PREFIX.fullmatch(lower))


def _hold_from(text: str) -> int | None:
    """Where the part of the buffer starts that a later piece may still change (an opener without its closer that can still become a label, a word that may still grow into one); None if all is settled."""
    f = text.translate(_FOLD)   # (one character to one character: the positions are the same)
    best: int | None = None
    stacks: dict[str, list[int]] = {"{": [], "[": [], "(": [], "<": []}
    for i, ch in enumerate(f):
        if ch in stacks:
            if ch == "<" and not _ANGLE_START.match(f, i):
                continue   # "price < 5000", "<3": not the start of a tag
            stacks[ch].append(i)
        elif ch in _CLOSERS and stacks[_CLOSERS[ch]]:
            stacks[_CLOSERS[ch]].pop()
    for ch, opened in stacks.items():
        for i in opened:
            if len(f) - i <= _HOLD_MAX and _PLAUSIBLE[ch].match(f, i):
                best = i if best is None else min(best, i)
                break
    start = max(0, len(f) - 80)
    m = _TAIL.search(f, start)
    if m is not None and (best is None or m.start() < best):
        lead, core, trail = m.group(1), m.group(2), m.group(3)
        if lead:   # **ask_visit** and #ask_visit: the stars or the hash and a word that may still become a snake_case one (or its closing stars)
            hold = (core == "" and not trail) or ("_" in core and len(trail) < 3) or ("_" not in core and core != "" and not trail)
        else:
            hold = not trail and _could_be_bare(core)
        if hold:
            best = m.start()
    return best


async def filtered(source: AsyncIterator[str], *, channel: str = "") -> AsyncIterator[str]:
    """The model's stream with every label taken out, also one that arrives in pieces ("{ask_" then "silk} Hello", "{ask{x" then "}} Hi"): an open tag is held until it is closed, a run-away one is dropped.
    The pieces joined say what `clean` says of the whole text (up to the spaces, which `clean` also closes)."""
    held = ""
    emitted = False
    async for piece in source:
        text = held + piece
        held = ""
        cut = _hold_from(text)
        if cut is not None:
            held, text = text[cut:], text[:cut]
        out = _finish(text, channel=channel, curly_only=False, strip_front=not emitted)
        if out:
            emitted = True
            yield out
    if held:
        # a tag that never closed ("{ask_mo" at the end): its letters are the label, so all of it goes; anything else that was held keeps its words
        unclosed_label = re.fullmatch(r"\{/?[A-Za-z_][A-Za-z0-9_]*", held) or re.fullmatch(r"[\[<(]/?(?:(?i:ask|end)|[Qq]\d|[A-Za-z][A-Za-z0-9]*_)[A-Za-z0-9_ -]*", held)
        out = "" if unclosed_label else _finish(held, channel=channel, curly_only=False, strip_front=not emitted)
        if out:
            yield out
