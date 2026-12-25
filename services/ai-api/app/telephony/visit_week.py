"""The free visit times of the WHOLE coming week in a call (25 Dec 2026). A caller asked on a Friday evening for Monday and heard that it is not possible: only three days had been read, and the instructions forbade every other time.

public.visit_slots_for_call (migration 20261231998820) now gives today and the next seven days, and names each day without a free time (closed, full, over). This file says the list to the model, day by day, and what to do with a day
the caller names. A LATER date is never promised: it is taken as a wish, and somebody gets back to them (owner, 25 Dec 2026: "on WhatsApp or making one more call"). That sentence is a promise app/telephony/promises.py reads, so the
call is on Today with the caller's number.

Labels are the call's own ("Tue 3 Nov 10:00"; a day without a time: "Sun 8 Nov closed"); app/telephony/hours_guard.py reads the same ones. The te, hi and kn sentences are DRAFTS for a native reader."""

# ruff: noqa: E501
from __future__ import annotations

import re
from collections.abc import Sequence

DAYS = 8      # today and the next seven: "next Friday", said on a Friday, is in the list
LIMIT = 32    # four times a day at most (the first free one of each part of the day)
NONE = {"closed": "closed", "full": "no free time", "over": "no time left today"}   # the database's word for a day without a free time -> ours

LATER_SAID = {
    "en": "I can't promise that date yet. Our team will get back to you on WhatsApp or with a call.",
    "te": "ఆ డేట్ గురించి ఇప్పుడే చెప్పలేను అండీ. మా టీమ్ మీకు కాల్ చేస్తారు, లేదా WhatsApp లో చెప్తారు.",
    "hi": "उस तारीख का अभी पक्का नहीं कह सकती जी। हमारी टीम आपको कॉल करेगी या WhatsApp पर बताएगी।",
    "kn": "ಆ ದಿನದ ಬಗ್ಗೆ ಈಗಲೇ ಹೇಳೋಕೆ ಆಗಲ್ಲ ರೀ. ನಮ್ಮ ಟೀಮ್ ನಿಮಗೆ ಕಾಲ್ ಮಾಡ್ತಾರೆ, ಅಥವಾ ವಾಟ್ಸಾಪ್‌ನಲ್ಲಿ ಹೇಳ್ತಾರೆ.",
}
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


def rule(labels: Sequence[str], *, walk_in: bool, inbound: bool = True) -> str | None:
    """The instructions for a call that knows the whole week; None when these labels are not a whole week (an older database: the short list and its own rule stay).
    `inbound`: only an incoming call's promise becomes a to-do, so only there somebody is said to get back about a later date."""
    days = by_day(labels)
    if len(days) < DAYS:
        return None
    near = (" (today)", " (tomorrow)")
    said = "; ".join(f"{day}{near[i] if i < len(near) else ''}: {', '.join(times)}" for i, (day, times) in enumerate(days))
    part = " and of the part of the day they named (evening: 17:00 or later)" if walk_in else ""
    lines = [
        f"VISITS. The free visit times of today and the next 7 days: {said}.",
        ("If the customer wants to visit, FIRST answer what they asked in a few words (whether they can come then, and until when you are open). " if walk_in else "")
        + f"A day they name (\"Monday\", \"next Friday\") is the coming one in this list: answer about THAT day and say its date. If it has times, offer ONLY these free times, one or two at a time, of that day{part}. "
        "If it is closed, say you are closed that day; if it has no free time, say that day is full; then offer a time of the next day that has one. "
        "Never offer or agree to any other time; but the list holds only some times of a day, so never say that another hour of an open day is not available: note it as their wish" + (" and do not push another time." if walk_in else "."),
        *(["\"Okay\" to a choice of two times chooses neither. Ask which time suits at most twice; then say they can come whenever suits them while you are open."] if walk_in else []),
        "Say the team will confirm the visit.",
        f"A date AFTER {days[-1][0]} is not in your list: never say that it is free, full, closed or booked, and promise nothing. "
        + ("Take the date and the time they wish, then say that the team will get back to them about it on WhatsApp or with a call." if inbound else "Say that you can only speak about the days up to then."),
    ]
    return " ".join(lines)
