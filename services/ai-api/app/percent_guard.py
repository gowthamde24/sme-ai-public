# ruff: noqa: E501
"""The percent guard (owner, 9 Dec 2026): a shop owner will not forgive a discount nobody promised. Any PERCENT FIGURE the assistant is about to say or send ("10 percent", "10 to 15%", "10 శాతం") must appear next to a percent word in what the owner wrote
(the notes, the FAQ answers, the approved facts). Pure: no I/O. It reads digits (any script), and English number words; a figure written in another language's number words is not seen (the model writes digits).
`allowed_from` collects the figures of the owner's texts; `violations` lists the figures of a line that are not among them. A line without a percent figure is never touched."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100,
}
_MARK = r"(?:%|per\s*cent|percent|pct\b|శాతం|శాతము|పర్సెంట్|प्रतिशत|फीसदी|फ़ीसदी|ಶೇಕಡಾ|ಪರ್ಸೆಂಟ್|ಶೇ\b)"
_WORD_NUM = r"(?:" + "|".join(sorted(_WORDS, key=len, reverse=True)) + r")(?:[\s-]+(?:" + "|".join(k for k, v in _WORDS.items() if 0 < v < 10) + r"))?"
_NUM = r"(?:\d+(?:\.\d+)?|" + _WORD_NUM + r")"
_JOIN = r"(?:\s*(?:to|and|or|-|–|—|up\s+to|నుండి|నుంచి|వరకు|से|और|या|ರಿಂದ|ಮತ್ತು)\s*)"
_LIST = re.compile(r"(?i)\b(" + _NUM + r"(?:" + _JOIN + _NUM + r")*)\s*" + _MARK)
_ONE = re.compile(r"(?i)\d+(?:\.\d+)?|" + _WORD_NUM)


def _ascii_digits(text: str) -> str:
    return "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in unicodedata.normalize("NFKC", text))


def _canon(token: str) -> str | None:
    token = token.strip().lower()
    if re.fullmatch(r"\d+(?:\.\d+)?", token):
        whole, _, frac = token.partition(".")
        frac = frac.rstrip("0")
        return str(int(whole)) + (f".{frac}" if frac else "")
    parts = re.split(r"[\s-]+", token)
    if parts and all(p in _WORDS for p in parts) and len(parts) <= 2:
        total = sum(_WORDS[p] for p in parts)
        return str(total)
    return None


def percent_figures(text: str) -> set[str]:
    """The numbers written next to a percent word in the text, as plain strings ("10", "12.5")."""
    found: set[str] = set()
    for m in _LIST.finditer(_ascii_digits(text or "")):
        for token in _ONE.findall(m.group(1)):
            figure = _canon(token)
            if figure is not None:
                found.add(figure)
    return found


def allowed_from(texts: Iterable[str]) -> frozenset[str]:
    """Every percent figure the owner's own texts hold."""
    out: set[str] = set()
    for text in texts:
        out |= percent_figures(str(text))
    return frozenset(out)


def violations(text: str, allowed: Iterable[str]) -> list[str]:
    """The percent figures of a line that the owner never wrote (sorted); empty when the line is fine."""
    ok = set(allowed)
    return sorted(f for f in percent_figures(text) if f not in ok)
