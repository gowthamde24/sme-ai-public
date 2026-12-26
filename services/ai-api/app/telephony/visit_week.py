"""The free visit times of the WHOLE coming week in a call (25 Dec 2026). A caller asked on a Friday evening for Monday and heard that it is not possible: only three days had been read, and the instructions forbade every other time.

public.visit_slots_for_call (migration 20261231998820) now gives EVERY free time of today and the next seven days, and names each day without one (closed, full, over). This file says the list to the model as ranges ("09:00 to 12:30"), day by
day, and what to do with a day or a time the caller names: a time in the list is agreed to at once (a sample of four times a day turned a free ten o'clock into a wish; 25 Dec 2026). A LATER date is never promised: it is taken as a wish, and somebody gets back to them (owner, 25 Dec 2026: "on WhatsApp or making one more call"). That sentence is a promise app/telephony/promises.py reads, so the
call is on Today with the caller's number.

Labels are the call's own ("Tue 3 Nov 10:00"; a day without a time: "Sun 8 Nov CLOSED"); app/telephony/hours_guard.py reads the same ones. The te, hi and kn sentences are DRAFTS for a native reader."""

# ruff: noqa: E501
from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from datetime import datetime

DAYS = 8      # today and the next seven: "next Friday", said on a Friday, is in the list
LIMIT = 800   # every free time: open day and night with visits of 15 minutes is 768
PIECES = 8    # ranges and single times said for one day; a day in more pieces ends with MORE, and only the text is cut: every free time is still accepted
MORE = "and other times"
NONE = {"closed": "CLOSED", "full": "FULL", "over": "OVER for today"}   # the database's word for a day without a free time -> ours

LATER_SAID = {
    "en": "I can't promise that date yet. Our team will get back to you on WhatsApp or with a call.",
    "te": "ఆ డేట్ గురించి ఇప్పుడే చెప్పలేను అండీ. మా టీమ్ మీకు కాల్ చేస్తారు, లేదా WhatsApp లో చెప్తారు.",
    "hi": "उस तारीख का अभी पक्का नहीं कह सकती जी। हमारी टीम आपको कॉल करेगी या WhatsApp पर बताएगी।",
    "kn": "ಆ ದಿನದ ಬಗ್ಗೆ ಈಗಲೇ ಹೇಳೋಕೆ ಆಗಲ್ಲ ರೀ. ನಮ್ಮ ಟೀಮ್ ನಿಮಗೆ ಕಾಲ್ ಮಾಡ್ತಾರೆ, ಅಥವಾ ವಾಟ್ಸಾಪ್‌ನಲ್ಲಿ ಹೇಳ್ತಾರೆ.",
}
# who comes is asked for their name (owner, 26 Dec 2026): on every incoming call of every business, with or without a list of free times (persona.py). A closed day is said first by hours_guard.py too
ASK_NAME = (
    "THEIR NAME. When they want to come and you do not know their name, ask for it once, naturally, together with noting the day and time or right after; when that day or hour is closed or full, say that first. "
    "Never ask a second time: if they do not say it, note the visit just the same."
)
_DAY = re.compile(r"^([A-Z][a-z]{2} \d{1,2} [A-Z][a-z]{2}) (.+)$")


def day_of(label: str) -> str | None:
    """"Tue 3 Nov" of "Tue 3 Nov 10:00"."""
    m = _DAY.match(label)
    return m[1] if m else None


def by_day(labels: Sequence[str]) -> list[tuple[str, list[str]]]:
    """The labels grouped by their day, in order."""
    out: dict[str, list[str]] = {}
    for label in labels:
        if m := _DAY.match(label):
            out.setdefault(m[1], []).append(m[2])
    return list(out.items())


def _minute(clock: str) -> int | None:
    return int(clock[:2]) * 60 + int(clock[3:]) if re.fullmatch(r"\d{2}:\d{2}", clock) else None


def step_of(days: Iterable[Sequence[str]]) -> int:
    """The smallest distance between two free times of a day, in minutes; 0 when no day has two."""
    gaps: list[int] = []
    for times in days:
        minutes = [m for t in times if (m := _minute(t)) is not None]
        gaps += [b - a for a, b in zip(minutes, minutes[1:], strict=False) if b > a]
    return min(gaps, default=0)


def ranges(times: Sequence[str], step: int) -> list[str]:
    """Free times of one day as they are written for the model: "09:00 to 12:30" for three or more that follow each other every `step` minutes, else each one. Every time in a range is really free."""
    out: list[str] = []
    run: list[str] = []

    def close() -> None:
        out.extend([f"{run[0]} to {run[-1]}"] if len(run) > 2 else run)
        run.clear()

    for t in times:
        now, last = _minute(t), _minute(run[-1]) if run else None
        if run and (now is None or last is None or now - last != step):
            close()
        run.append(t)
    close()
    return [*out[:PIECES], MORE] if len(out) > PIECES else out


def told(days: Sequence[tuple[str, Sequence[str]]]) -> tuple[str, int]:
    """All days in one line, and the step of the ranges (0: there is none)."""
    step = step_of(times for _, times in days)
    pieces = [(day, ranges(times, step)) for day, times in days]
    return "; ".join(f"{day}: {'' if times and times[0] in NONE.values() else 'FREE '}{', '.join(p)}" for (day, p), (_, times) in zip(pieces, days, strict=True)), step if any(" to " in x for _, p in pieces for x in p) else 0


def _every(step: int) -> str:
    return f" (\"09:00 to 12:00\" means a free start every {step} minutes, the first and the last included)" if step else ""


def instants(slots: Sequence[str]) -> str:
    """The free times (ISO instants) for the record of the call: "2027-01-09 (Sat): 09:00 to 12:30"."""
    from app.telephony.shop_hours import IST

    days: dict[str, list[str]] = {}
    for slot in slots:
        try:
            at = datetime.fromisoformat(slot).astimezone(IST)
        except ValueError:
            continue
        days.setdefault(f"{at.date().isoformat()} ({at:%a})", []).append(f"{at:%H:%M}")
    line, step = told(list(days.items()))
    return line + _every(step)


def rule(labels: Sequence[str], *, walk_in: bool, inbound: bool = True) -> str | None:
    """The instructions for a call that knows the whole week; None when these labels are not a whole week (an older database: the short list and its own rule stay).
    `inbound`: only an incoming call's promise becomes a to-do, so only there somebody is said to get back about a later date."""
    days = by_day(labels)
    if len(days) < DAYS:
        return None
    near = (" (today)", " (tomorrow)")
    said, step = told([(day + (near[i] if i < len(near) else ""), times) for i, (day, times) in enumerate(days)])
    part = " and of the part of the day they named (evening: 17:00 or later)" if walk_in else ", of the part of the day they named"
    night = any((m := _minute(t)) is not None and m < 360 for _, times in days for t in times)
    lines = [
        f"VISITS. ALL free visit times of today and the next 7 days: {said}{_every(step)}.",
        ("If the customer wants to visit, FIRST answer what they asked in a few words (whether they can come then, and until when you are open). " if walk_in else "")
        + "A day they name (\"Monday\", \"next Friday\") is the coming one in this list: answer about THAT day and say its date. "
        "A TIME THEY NAME that is in the list of that day is FREE: agree to it at once, also when you offered others, and never call it a wish. "
        f"When they name no time, offer two free times of that day{part}, three at most; never read out a range or the list.",
        *(["Offer a time before 06:00 only when they ask for the night."] if night else []),
        ("Never agree to a time that is not in the list: when you are open then, note it as their wish and do not push another time." if walk_in else
         "Never agree to a time that is not in the list: say it is not free, and offer the nearest free time of that day; if only that one suits them, note it as their wish."),
        *([f"A day that ends with \"{MORE}\" has more free times than are written here: there never say that a time is not free; note it as their wish."] if MORE in said else []),
        "A day marked FREE has free times: never say that it has none or is full. A day marked CLOSED: say you are closed that day; FULL: say that day is full; OVER: say it is too late for today; then offer a time of the next day marked FREE.",
        *(["\"Okay\" to a choice of two times chooses neither. Ask which time suits at most twice; then say they can come whenever suits them while you are open."] if walk_in else []),
        "If they name a weekday and a date that do not belong together, ask which of the two they mean.",
        "Say the team will confirm the visit.",
        f"A date AFTER {days[-1][0]} is not in your list: never say that it is free, full, closed or booked, and promise nothing. "
        + ("Take the date and the time they wish, then say that the team will get back to them about it on WhatsApp or with a call." if inbound else "Say that you can only speak about the days up to then."),
    ]
    return " ".join(lines)
