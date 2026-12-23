"""The day and time a customer would like to visit, read from their own words by closed words only (English, Telugu, Hindi, Kannada), for a business that saved no opening hours: no time can be offered, so the wish is
written down for the team. Pure: nothing is stored or sent here. What is written down is built from the words found ("Tuesday, 5 pm"), never the customer's raw text."""

# ruff: noqa: E501

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from app.autoreply import rules
from app.visits import booking_texts as bt

_LOOSE = ((rules._NEXT_WEEK, "next week"), (rules._THIS_WEEKEND, "this weekend"), (rules._THIS_WEEK, "this week"))  # noqa: SLF001 - the same words as the "needed by" day
_ANY_DAY = re.compile(r"\bany\s{0,3}day\b|ఏ రోజైనా|किसी भी दिन|ಯಾವ ದಿನವಾದರೂ", re.IGNORECASE)
_KAL = re.compile(r"(?<![\u0900-\u097f])कल(?![\u0900-\u097f])")   # "yesterday" or "tomorrow": for a visit that is still to come it is tomorrow
_PARTS = (
    ("in the morning", r"\bmorning\b|ఉదయ|పొద్దున|सुबह|ಬೆಳಿಗ್ಗೆ|ಬೆಳಗ್ಗೆ"),
    ("in the afternoon", r"\bafternoon\b|\bnoon\b|మధ్యాహ్న|दोपहर|ಮಧ್ಯಾಹ್ನ"),
    ("in the evening", r"\bevening\b|సాయంత్ర|शाम|ಸಂಜೆ"),
    ("at night", r"\bnight\b|రాత్రి|रात|ರಾತ್ರಿ"),
)
_PART = [(words, re.compile(pattern, re.IGNORECASE)) for words, pattern in _PARTS]
_ANY_TIME = re.compile(r"\bany\s{0,3}time\b|ఎప్పుడైనా|कभी भी|किसी भी समय|ಯಾವಾಗ ಬೇಕಾದರೂ", re.IGNORECASE)
_CLOCK = re.compile(r"(?<![\d:.])(\d{1,2})(?:[:.](\d{2}))?\s{0,2}(a\.?m\b|p\.?m\b|o'?clock\b|గంట|बजे|ಗಂಟೆ)", re.IGNORECASE)
_CLOCK_24 = re.compile(r"(?<![\d:.])([01]?\d|2[0-3]):([0-5]\d)(?![\d:])")
_AT = re.compile(r"\bat\s{1,3}(\d{1,2})\b(?!\s{0,2}(?:%|rs|rupees|km))", re.IGNORECASE)
_NUMBER = re.compile(r"^\s*(\d{1,2})\s*[.!]?\s*$")
_NEAR_PART = re.compile(r"(?<!\d)(\d{1,2})(?!\d)")
# "can I come" beside a day or a time, where the booking words of booking.py are not said
COMING = re.compile(r"\bcan (?:i|we) come\b|\b(?:i|we)(?:'ll| will| want to) come\b|రావచ్చా|రావొచ్చా|రావాలనుకుంటున్నా|వస్తాను|వస్తాం|आ सकता|आ सकती|आ सकते|आना चाहत|आऊंगा|आऊँगा|आऊंगी|ಬರಬಹುದಾ|ಬರಬಹುದೇ|ಬರಬೇಕು|ಬರುತ್ತೇನೆ|ಬರ್ತೀನಿ|ಭೇಟಿ")
ASKS = ("ask_time", "ask_only_time", "ask_only_day")


@dataclass(frozen=True)
class Wish:
    day: str | None = None
    time: str | None = None
    by: date | None = None   # the day as a date, for the team's list

    @property
    def complete(self) -> bool:
        return self.day is not None and self.time is not None

    def over(self, before: Wish) -> Wish:
        """What is said now counts; what is not said again stays as it was."""
        return Wish(day=self.day or before.day, time=self.time or before.time, by=self.by if self.day else before.by)


def _day_of(text: str, today: date) -> tuple[str | None, date | None]:
    by = rules.needed_by_of(text, today)
    if by is None:
        if _KAL.search(text):
            by = date.fromordinal(today.toordinal() + 1)
        else:
            return ("any day", None) if _ANY_DAY.search(text) else (None, None)
    elif not any(p.search(text) for p in (*rules._WEEKDAY_FULL, *rules._WEEKDAY_SHORT, rules._TOMORROW, rules._AFTER_TOMORROW)):  # noqa: SLF001
        for pattern, words in _LOOSE:
            if pattern.search(text):
                return words, by
    return bt.day_text(by), by


def _time_of(text: str) -> str | None:
    part = next((words for words, pattern in _PART if pattern.search(text)), None)
    found = _CLOCK.search(text)
    if found and 1 <= int(found[1]) <= 24:
        clock = f"{int(found[1])}{':' + found[2] if found[2] else ''}"
        half = found[3].lower().replace(".", "")
        return f"{clock} {half}" if half in ("am", "pm") else f"{clock} {part}" if part else f"{clock} o'clock"
    found = _CLOCK_24.search(text)
    if found:
        return found[0]
    found = _AT.search(text) or (_NEAR_PART.search(text) if part else None)
    if found and 1 <= int(found[1]) <= 12 and not rules._DAY_MONTH.search(text):  # noqa: SLF001
        return f"{int(found[1])} {part or 'o' + chr(39) + 'clock'}"
    return part or ("any time" if _ANY_TIME.search(text) else None)


def wish_of(text: str, today: date) -> Wish:
    day, by = _day_of(text, today)
    return Wish(day=day, time=_time_of(text), by=by)


def said_by_us(text: str) -> tuple[str, str] | None:
    """(kind, language) when a message of the business is one of our own about a visit wish."""
    words = " ".join(text.split())
    for language, templates in bt.TEMPLATES.items():
        for kind in (*ASKS, "wish_noted"):
            if templates[kind] in words:   # the sending may put a greeting or the assistant's name around it
                return kind, language
    return None


@dataclass(frozen=True)
class Talk:
    """The end of the conversation, as far as it is about a visit wish."""
    last: str | None = None       # the kind of our last message, when it was about the wish
    language: str | None = None
    before: Wish = Wish()         # what the customer said since the wish came up
    noted: bool = False           # a complete wish was already written down


def talk_of(history: Sequence[Any], today: date) -> Talk:
    turns = [t for t in history if isinstance(t, dict)]
    ours = [said_by_us(str(t.get("text") or "")) if t.get("who") != "customer" else None for t in turns]
    noted = any(o is not None and o[0] == "wish_noted" for o in ours)
    last = next((i for i in range(len(turns) - 1, -1, -1) if turns[i].get("who") != "customer"), None)
    if last is None or ours[last] is None:
        return Talk(noted=noted)
    # back to where the wish came up: the customer's messages between and before our own questions
    start = last
    while start > 0 and (turns[start - 1].get("who") == "customer" or ours[start - 1] is not None):
        start -= 1
    before = Wish()
    for turn in turns[start:]:
        if turn.get("who") == "customer":
            before = wish_of(str(turn.get("text") or ""), today).over(before)
    kind, language = ours[last] or ("", "en")
    return Talk(last=kind, language=language, before=before, noted=noted)


def bare_hour(text: str) -> str | None:
    """"5" as the answer to "Which time?"."""
    found = _NUMBER.match(text)
    return f"{int(found[1])} o'clock" if found and 1 <= int(found[1]) <= 12 else None


def item_text(wish: Wish, *, moving: bool) -> str:
    """The line on the team's list."""
    said = ", ".join(x for x in (wish.day, wish.time) if x)
    missing = "" if wish.complete else " (day not said yet)" if wish.time else " (time not said yet)" if wish.day else ""
    return f"{'Move the visit' if moving else 'Visit'}: {said or 'day and time not said yet'}{missing}"
