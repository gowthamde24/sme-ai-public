"""A pick answers the question that offered it (owner, 8 Dec 2026: "mark ... as contacted" asked which one, and the tap was answered "I cannot change that"). A "which one?" about a record keeps nothing on the
server and its button sends only the label, so the request is read again from the conversation: the owner's own earlier words, applied to the one now picked."""

# ruff: noqa: E501

from __future__ import annotations

import re
from typing import Any

from app.assistant_work.routed import WORDS

_QUESTIONS = ("which", "did_you_mean", "confirm_name")
_KINDS = ("lead ", "campaign ")   # a "show the chat" button sends the kind with the label
_YES = re.compile(r"(?i)(?:yes|yeah|ok|okay|haan|avunu|అవును|ఔను|हाँ|हां|ಹೌದು)[\W_]*")


def _template(sentence: str) -> re.Pattern[str]:
    parts = re.split(r"(\{name\}|\{options\})", sentence)
    return re.compile("".join(r"(?P<name>.*?)" if p == "{name}" else r"(?P<options>.+?)" if p == "{options}" else re.escape(p) for p in parts) + r"\Z", re.DOTALL)


_PATTERNS = [(key, _template(sentence)) for key in _QUESTIONS for sentence in WORDS[key].values()]


def _offered(reply: str) -> tuple[str, list[str]] | None:
    """(which sentence it was, what it offered) when `reply` is one of the record "which one?" sentences."""
    text = reply.split("\n\n")[0].strip()   # a chain adds what is left to do after a blank line
    for key, pattern in _PATTERNS:
        found = pattern.match(text)
        if found:
            options = found.group("options")
            return key, options.split("; ") if key == "which" else [options]
    return None


def _pick(question: str, said: str) -> str | None:
    """The one thing offered that `said` picks: its button, its name typed, or a yes to the only one."""
    offered = _offered(question)
    if offered is None:
        return None
    key, options = offered
    reply = " ".join(said.split())
    for kind in _KINDS:
        if reply.startswith(kind) and "·" in reply:
            reply = reply[len(kind) :]
    hits = [o for o in options if o.casefold() == reply.casefold()] or [o for o in options if o.split("·")[0].strip().casefold() == reply.casefold()]
    if not hits and key != "which" and _YES.fullmatch(reply):
        hits = options
    return hits[0] if len(hits) == 1 else None


def tapped(history: list[dict[str, Any]], text: str) -> tuple[str, str, int] | None:
    """(the owner's original request, what is now picked, where that request is in the history) when `text` answers the record question just asked; else None."""

    def body(i: int, role: str) -> str | None:
        return str(history[i].get("body") or "") if 0 <= i < len(history) and history[i].get("role") == role else None

    at = len(history) - 2
    request, question = body(at, "user"), body(at + 1, "assistant")
    if request is None or question is None:
        return None
    picked = _pick(question, text)
    if picked is None:
        return None
    while True:   # the request may itself have been a pick that was asked about again
        before, earlier = body(at - 1, "assistant"), body(at - 2, "user")
        if before is None or earlier is None or _pick(before, request) is None:
            return request, picked, at
        at, request = at - 2, earlier
