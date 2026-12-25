"""Which day a call was about, read by code from the words of the call (25 Dec 2026). The record of a call is written by a model, and a model is bad at calendars: "Thu 29 Jan" for a Friday, "Mon 9 Jan" when the caller had only said Monday.

* The caller named a date, or "tomorrow": the date stands, and its weekday is worked out here.
* The caller named only a day of the week: that day stands, and the date is its next one.
* The caller named both and they do not belong together ("Friday the 9th", a Saturday), and nobody cleared it up: nothing is chosen. Both words are kept as a question for the owner, and no visit is booked.

The words themselves are never logged. Read for te, hi, kn and en; what cannot be read changes nothing."""

# ruff: noqa: E501
from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from app.telephony import clock_words, hours_guard
from app.telephony.clock_words import nfc

_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_WEEKDAY = r"\b(?P<wd>Mon|Tue|Wed|Thu|Fri|Sat|Sun)(?P<long>(?:s|nes|rs|ur)?day)?"
_MONTH = r"(?P<m>Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b"
_PAIRS = tuple(re.compile(rx, re.IGNORECASE) for rx in (
    _WEEKDAY + r",?\s+(?:the\s+)?(?P<d>\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?" + _MONTH, _WEEKDAY + r",?\s+" + _MONTH + r"\s+(?P<d>\d{1,2})(?:st|nd|rd|th)?\b"))


def dated(day: date) -> str:
    """"Sat 9 Jan"."""
    return f"{day:%a} {day.day} {day:%b}"


def _nearest(day: int, month: str, today: date) -> date | None:
    """The date in the year that is nearest to the call: "9 Jan" on 28 December is next year's."""
    near: list[date] = []
    for year in (today.year - 1, today.year, today.year + 1):
        try:
            near.append(date(year, _MONTHS.index(month[:3].lower()) + 1, day))
        except ValueError:
            continue
    return min(near, key=lambda d: abs(d - today)) if near else None


@dataclass(frozen=True)
class Named:
    """What was said about days. `weekday`: the last day the caller named was this day of the week, without a date. `clash`: the weekday and the date they named together and that do not belong together. `spoken`: the days of the week
    of every day anybody named."""

    today: date
    weekday: int | None = None
    clash: tuple[int, date] | None = None
    spoken: frozenset[int] = frozenset()

    def text(self, words: str) -> str:
        """The record's words with every weekday beside a date put right."""
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", words.strip()):
            try:
                return dated(date.fromisoformat(words.strip()))
            except ValueError:
                return words
        for rx in _PAIRS:
            words = rx.sub(self._pair, words)
        return words

    def _pair(self, m: re.Match[str]) -> str:
        day = _nearest(int(m["d"]), m["m"], self.today)
        said = _DAYS.index(m["wd"].lower())
        if day is None or day.weekday() == said:
            return m[0]
        if self.weekday == said:   # they only said "Monday": the date is the model's
            return dated(self.coming(said))
        return (f"{day:%A}" if m["long"] else f"{day:%a}") + m[0][m.end("long" if m["long"] else "wd") - m.start():]

    def coming(self, weekday: int) -> date:
        return self.today + timedelta(days=(weekday - self.today.weekday()) % 7)

    def question(self, words: str) -> str | None:
        """Both words, for the owner to ask, when the visit in the record is about the day they contradicted themselves on."""
        if self.clash is None:
            return None
        weekday, day = self.clash
        meant = {day, self.coming(weekday)}
        found = [d for rx in _PAIRS for m in rx.finditer(self.text(words)) if (d := _nearest(int(m["d"]), m["m"], self.today)) is not None]
        if found and not meant & set(found):
            return None   # the visit is about another day
        name = (date(2024, 1, 1) + timedelta(days=weekday)).strftime("%A")
        return f"{name}, {day.day} {day:%b}? ({day.day} {day:%b} is a {day:%A}: ask them)"

    def spoken_of(self, day: date) -> bool:
        """Was this day of the week named by anybody? Yes when no day could be read at all."""
        return not self.spoken or day.weekday() in self.spoken


def named(transcript: Sequence[dict[str, Any]], today: str) -> Named | None:
    """Read the call; None when today's date is not known."""
    try:
        now = date.fromisoformat(today)
    except ValueError:
        return None
    weekday: int | None = None
    clash: tuple[int, date] | None = None
    cleared = False
    spoken: set[int] = set()
    for turn in transcript:
        text = nfc(str(turn.get("text") or ""))
        days, dates = hours_guard._days_named(text), [d for _, _, d in clock_words.dates(text, now)]
        about = hours_guard._dates_in(text, now)
        spoken |= days | {d.weekday() for d in about}
        if turn.get("who") != "caller":
            if clash is not None and not (len(days) == 1 and len(dates) == 1 and dates[0].weekday() not in days):   # (said back as wrong as it came: nothing is cleared)
                cleared = cleared or clash[1].weekday() in days or any(d.weekday() == clash[0] for d in dates)
            continue
        if about:
            weekday = next(iter(days)) if len(days) == 1 and not dates and hours_guard._by_name(text) else None
            clash = (next(iter(days)), dates[0]) if len(days) == 1 and len(dates) == 1 and dates[0].weekday() not in days else None
            cleared = False
        elif cleared:   # we named the right day, and they went on
            clash = None
    return Named(now, weekday, clash, frozenset(spoken))
