"""Which day a call was about, read by code from the words of the call (25 Dec 2026). The record of a call is written by a model, and a model is bad at calendars: "Thu 29 Jan" for a Friday, "Mon 9 Jan" when the caller had only said Monday.

* The caller named a date, or "tomorrow": the date stands, and its weekday is worked out here.
* The caller named only a day of the week: that day stands, and the date is its next one.
* The caller named both and they do not belong together ("Friday the 9th", a Saturday), and nobody cleared it up: nothing is chosen. Both words are kept as a question for the owner, and no visit is booked.
* The model wrote a day nobody spoke of ("Fri 8 Jan" for "tomorrow", said on that Friday; exam, 25 Dec 2026): the day the call settled on stands. With a time that is really free on it, and that the caller agreed to, it is a visit
  (`agreed`); without a clear yes it stays a wish, with the right day.

The words themselves are never logged. Read for te, hi, kn and en; what cannot be read changes nothing."""

# ruff: noqa: E501
from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from app.telephony import clock_words, hours_guard, visit_question
from app.telephony.clock_words import nfc

_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_WEEKDAY = r"\b(?P<wd>Mon|Tue|Wed|Thu|Fri|Sat|Sun)(?P<long>(?:s|nes|rs|ur)?day)?"
_MONTH = r"(?P<m>Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b"
_PAIRS = tuple(re.compile(rx, re.IGNORECASE) for rx in (
    _WEEKDAY + r",?\s+(?:the\s+)?(?P<d>\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?" + _MONTH, _WEEKDAY + r",?\s+" + _MONTH + r"\s+(?P<d>\d{1,2})(?:st|nd|rd|th)?\b"))


# "ten is taken", "పది ఖాళీ లేదు": no agreement to that time
_REFUSED = re.compile(nfc(r"\b(?:no|full|taken|busy|unavailable|already booked)\b|లేదు|లేవు|కుదర|వద్దు|ఫుల్|फुल|फ़ुल|व्यस्त|ಫುಲ್|ಆಗಲ್ಲ|ಆಗೋದಿಲ್ಲ"), re.IGNORECASE)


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
    of every day named by its name, and `dates` every other day named. `day`: the one day the call settled on: the caller's last one, when nobody named another after it."""

    today: date
    weekday: int | None = None
    clash: tuple[int, date] | None = None
    spoken: frozenset[int] = frozenset()
    dates: frozenset[date] = frozenset()
    day: date | None = None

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
        """Was this day named by anybody? Yes when no day could be read at all."""
        return not (self.spoken or self.dates) or day in self.dates or day.weekday() in self.spoken

    def day_in(self, words: str) -> date | None:
        """The one date the record's words hold ("Sat 9 Jan")."""
        found = {_nearest(int(m["d"]), m["m"], self.today) for rx in _PAIRS for m in rx.finditer(words)}
        return next(iter(found)) if len(found) == 1 else None

    def settled(self, wrote: str) -> date | None:
        """The day of the visit when the record's own is not one of the call; None: the record's stands. A later date than the coming week is never touched: it may have been said in words that are not read here."""
        day = self.day_in(self.text(wrote))
        if self.day is None or self.day < self.today or day == self.day:
            return None
        if day is None:
            return self.day
        near = self.today <= day <= self.today + timedelta(days=7)
        return self.day if near and (day == self.today or not self.spoken_of(day)) else None


def _times(text: str, today: date) -> list[clock_words.Time]:
    return [t for t in clock_words.read(hours_guard._no_dates(text, today)) if t.role == "at"]


def minutes_of(words: str, today: date) -> tuple[int, ...]:
    """The minutes of the day the record's time may mean: "10:00" as written (24 hours), "7 pm"; none when it is not exactly one time."""
    if m := re.fullmatch(r"\s*([01]?\d|2[0-3]):([0-5]\d)\s*", words):
        return (int(m[1]) * 60 + int(m[2]),)
    times = _times(nfc(words), today)
    return times[0].on_the_day() if len(times) == 1 else ()


def agreed(transcript: Sequence[dict[str, Any]], minute: int, today: str) -> bool:
    """Did the caller clearly settle on this time of the day? The LAST time named in the call must be this one alone, and the caller must have said it (not only asked), or have said yes to it. A no behind it undoes it."""
    try:
        now = date.fromisoformat(today)
    except ValueError:
        return False
    turns = [(t.get("who") == "caller", nfc(str(t.get("text") or ""))) for t in transcript]
    said = [(i, caller, text, times) for i, (caller, text) in enumerate(turns) if (times := _times(text, now))]
    if not said:
        return False
    at, by_caller, words, times = said[-1]

    def this(found: list[clock_words.Time]) -> bool:
        return len({t.on_the_day() for t in found}) == 1 and minute in found[0].on_the_day()

    def no(text: str) -> bool:
        return bool(hours_guard._NOT.search(text) or _REFUSED.search(text))

    def yes(text: str) -> bool:
        return bool(text.strip()) and visit_question.acknowledges(text)

    if not this(times) or no(words) or any(no(text) for caller, text in turns[at + 1:] if caller):
        return False
    if by_caller:
        return "?" not in words and not any(no(text) for _, text in turns[at + 1: at + 2])
    if "?" in words:   # "Shall I note ten o'clock?" "Yes."
        return at + 1 < len(turns) and turns[at + 1][0] and yes(turns[at + 1][1])
    before = [(text, found) for i, caller, text, found in said[:-1] if caller]
    if before and this(before[-1][1]):   # the caller named it, and we said it back
        return True
    return at > 0 and turns[at - 1][0] and yes(turns[at - 1][1]) or at + 1 < len(turns) and turns[at + 1][0] and yes(turns[at + 1][1])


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
    every: set[date] = set()
    settled: date | None = None
    for turn in transcript:
        text = nfc(str(turn.get("text") or ""))
        days, dates = hours_guard._days_named(text), [d for _, _, d in clock_words.dates(text, now)]
        about = hours_guard._dates_in(text, now)
        spoken |= days
        every |= {d for d in about if d.weekday() not in days}
        if about:   # the caller's one day; another one named after it by either side, or several, leaves none. "Next Friday" may be either of two
            one = about[0] if len(about) == 1 and not (len(days) == 1 and not dates and hours_guard._NEXT_WEEK.search(text)) else None
            settled = one if turn.get("who") == "caller" else settled if settled in about else None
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
    return Named(now, weekday, clash, frozenset(spoken), frozenset(every), settled)
