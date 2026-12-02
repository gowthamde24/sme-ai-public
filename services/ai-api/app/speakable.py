"""Words that are only a label are never spoken, shown or sent as the assistant's own words (2 Dec 2026, the first staging call: the voice said "ask variety", "ask visit", "ask more" before its lines).

The goal-call prompt asks the model to put a topic tag such as {q_parent} before each question and promises "the tag is removed before anything is spoken". The model made up its own tags
({ask_silk}, {ask_type_again}, ...), and every remover only knew `q_...`. So this is the rule for EVERY voice and every text the assistant writes: any {...} segment, a stray brace, a
snake_case key in [square] brackets and a plain <tag> are removed, whatever they are called. It is a counter and a log line (never the words); if nothing real is left the caller says its safe line.

Used by: the conversation loop (phone and browser voice) on the model's stream, the transcript, every text-to-speech adapter (the last stop before a voice engine), the replies of the
automatic WhatsApp answer and the assistant's chat answers. Real text never needs these characters: a business's own words are never touched anywhere else.
"""

# ruff: noqa: E501
from __future__ import annotations

import hashlib
import logging
import re
import threading
from collections.abc import AsyncIterator

log = logging.getLogger("app.speakable")

# {tag} and {{tag}}: anything between a pair of braces on one line (a tag is short; 80 keeps a runaway brace from eating a paragraph)
_CURLY = re.compile(r"\{\{?[^{}\n]{0,80}\}\}?")
# [q_parent], [ask_more]: a snake_case key in square brackets (it needs an underscore, so the call's own end mark [END] is never touched)
_SQUARE = re.compile(r"\[[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]{0,60}\]")
# <tag> and </tag>: a bare lower-case word (an HTML or XML tag the model drifted into), never "<3" or "a < b"
_ANGLE = re.compile(r"</?[a-z][a-z0-9_]{0,40}/?>")
_STRAY = re.compile(r"[{}]")
_SPACES = re.compile(r"[ \t ]{2,}")
# the start of a tag that may be finished by the next piece
_OPEN = re.compile(r"[{\[<][^}\]>\n]{0,80}$")

_lock = threading.Lock()
_counts = {"removed": 0}


def removed_so_far() -> int:
    """How many label segments this process has taken out (a counter for tests and the log)."""
    return _counts["removed"]


def has_label(text: str) -> bool:
    return bool(_CURLY.search(text) or _SQUARE.search(text) or _ANGLE.search(text) or _STRAY.search(text))


def without_labels(text: str, *, channel: str = "", curly_only: bool = False) -> str:
    """The text without any label segment or brace. Other characters and line breaks stay as they are; the gap a tag leaves is closed. No customer word is logged.
    `curly_only`: for written text (chat, WhatsApp drafts), where a [link](label) or a <word> can be real: only {labels} and stray braces go."""
    if not text or not (("{" in text) or ("}" in text) or (not curly_only and (("[" in text) or ("<" in text)))):
        return text
    original, n = text, 0
    for pattern in ((_CURLY,) if curly_only else (_CURLY, _SQUARE, _ANGLE)):
        text, k = pattern.subn("", text)
        n += k
    text, k = _STRAY.subn("", text)
    n += k
    if n:
        with _lock:
            _counts["removed"] += n
        log.warning("speakable: %d label segment(s) removed channel=%s", n, channel or "-")
    text = _SPACES.sub(" ", text)
    return text.lstrip(" \t") if text[:1] in " \t" and original[:1] not in " \t" else text   # a tag at the very start leaves no gap in front of the words


def clean(text: str, *, channel: str = "") -> str:
    """For speech: `without_labels`, then one line, single spaces."""
    return " ".join(without_labels(text, channel=channel).split())


def fingerprint(text: str) -> str:
    """Eight hex characters that say whether two texts are the same, without saying what they are (for the per-turn log line)."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


async def filtered(source: AsyncIterator[str], *, channel: str = "") -> AsyncIterator[str]:
    """The model's stream with every label taken out, also one that arrives in pieces ("{ask_" then "silk} Hello"): an open tag is held until it is closed, a run-away one is dropped."""
    held = ""
    async for piece in source:
        text = held + piece
        held = ""
        match = _OPEN.search(text)
        if match is not None:
            held, text = text[match.start():], text[: match.start()]
        out = without_labels(text, channel=channel)
        if out:
            yield out
    if held:
        # a tag that never closed ("{ask_mo" at the end): its letters are the label, so all of it goes; anything else that was held keeps its words
        out = "" if re.fullmatch(r"[{\[<]/?[A-Za-z_][A-Za-z0-9_]*", held) else without_labels(held, channel=channel)
        if out:
            yield out
