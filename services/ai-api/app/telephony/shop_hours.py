"""The shop's own opening hours on a call (24 Dec 2026): a caller never hears a wrong opening time or day.

Here: the saved week, the sentences that say it READY MADE in the call's language ("Monday నుంచి Saturday వరకు, ఉదయం పదిన్నర నుంచి రాత్రి ఎనిమిదిన్నర వరకు తెరిచి ఉంటాం అండీ"), written by code from
store_settings.weekly_hours and closed_dates, with today and tomorrow worked out in India time, and what the instructions say about them. app/telephony/hours_guard.py answers a question about the hours with these sentences and looks at
every other time the voice is about to say.

Pure, except for the clock. The te, hi and kn words are DRAFTS for a native reader."""

# ruff: noqa: E501
from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from app.telephony import clock_words
from app.telephony.clock_words import nfc

IST = ZoneInfo("Asia/Kolkata")
KEYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
READY = "OPENING HOURS (saved by the owner, so they are KNOWN)."   # how the fact begins; `rule` looks for it
NOW = "hours_now"   # the kind of the fact with today and tomorrow: persona.system_prompt says it last
CLOSED_SHOWN = 6         # closed dates said ready made, the nearest first
MIDNIGHT_NEAR = 23 * 60   # a call that starts after this may still run after midnight

_EN_DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_DAYS: dict[str, tuple[str, ...]] = {   # (Telugu says the days in English: the owner's rule, persona.SHOP_TALK_TE)
    "en": _EN_DAYS, "te": _EN_DAYS,
    "hi": ("सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"),
    "kn": ("ಸೋಮವಾರ", "ಮಂಗಳವಾರ", "ಬುಧವಾರ", "ಗುರುವಾರ", "ಶುಕ್ರವಾರ", "ಶನಿವಾರ", "ಭಾನುವಾರ"),
}
_MONTHS: dict[str, tuple[str, ...]] = {
    "en": ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"),
    "hi": ("जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"),
    "kn": ("ಜನವರಿ", "ಫೆಬ್ರವರಿ", "ಮಾರ್ಚ್", "ಏಪ್ರಿಲ್", "ಮೇ", "ಜೂನ್", "ಜುಲೈ", "ಆಗಸ್ಟ್", "ಸೆಪ್ಟೆಂಬರ್", "ಅಕ್ಟೋಬರ್", "ನವೆಂಬರ್", "ಡಿಸೆಂಬರ್"),
}
_AND = {"en": "and", "te": "మరియు", "hi": "और", "kn": "ಮತ್ತು"}
_EVERY = {"en": "every day", "te": "ప్రతి రోజూ", "hi": "हर दिन", "kn": "ಪ್ರತಿದಿನ"}
_TODAY = {"en": "today", "te": "ఈ రోజు", "hi": "आज", "kn": "ಇವತ್ತು"}
_TOMORROW = {"en": "tomorrow", "te": "రేపు", "hi": "कल", "kn": "ನಾಳೆ"}
_LANGUAGE = {"en": "English", "te": "Telugu", "hi": "Hindi", "kn": "Kannada"}


def _list(words: Sequence[str], language: str) -> str:
    if len(words) < 2:
        return "".join(words)
    if language == "te":   # ("మరియు" is written Telugu)
        return ", ".join(words)
    return f"{', '.join(words[:-1])} {_AND[language]} {words[-1]}"


def _range(first: int, last: int, language: str) -> str:
    names = _DAYS[language]
    if first == last:
        return names[first]
    if last == first + 1:
        return _list([names[first], names[last]], language)
    a, b = names[first], names[last]
    return {"en": f"{a} to {b}", "te": f"{a} నుంచి {b} వరకు", "hi": f"{a} से {b}", "kn": f"{a}ದಿಂದ {b}ದವರೆಗೆ"}[language]


def _day_and_month(day: date, language: str) -> str:
    n = clock_words.number(day.day, language)
    if language == "en":
        return f"{day.day} {_MONTHS['en'][day.month - 1]}"
    return f"{_MONTHS['en'][day.month - 1]} {n}" if language == "te" else f"{n} {_MONTHS['hi'][day.month - 1]}" if language == "hi" else f"{_MONTHS['kn'][day.month - 1]} {n}"


@dataclass(frozen=True)
class ShopHours:
    """One valid saved week. `closed_dates`: the coming closed days (YYYY-MM-DD). `noted`: the lines of the owner's notes and answers that hold a time or a day (app/telephony/hours_guard.py reads them for a festival, lunch or a special
    day; ordinary hours there may be old ones, and the saved ones win)."""

    spans: tuple[tuple[int, int] | None, ...]
    closed_dates: frozenset[str] = frozenset()
    noted: tuple[str, ...] = ()

    # ---- what is said
    def groups(self) -> list[tuple[int, int, tuple[int, int]]]:
        out: list[tuple[int, int, tuple[int, int]]] = []
        for i, span in enumerate(self.spans):
            if span is None:
                continue
            if out and out[-1][1] == i - 1 and out[-1][2] == span:
                out[-1] = (out[-1][0], i, span)
            else:
                out.append((i, i, span))
        return out

    def week(self, language: str, today: date | None = None, *, only_open: bool = False) -> str:
        """The whole week, ready to say; with `today`, the closed dates of the next seven days as well; `only_open`: without the days it is closed."""
        groups = self.groups()
        shut = [_DAYS[language][i] for i, span in enumerate(self.spans) if span is None and not only_open]
        parts = [f"{_EVERY[language] if (a, b) == (0, 6) else _range(a, b, language)}{' ' if language == 'en' else ', '}{clock_words.span(*span, language)}" for a, b, span in groups]
        near = [d for d in (today + timedelta(days=n) for n in range(7)) if d.isoformat() in self.closed_dates and self.spans[d.weekday()] is not None] if today is not None else []
        also = f" {self.closed_on(near, language)}" if near else ""
        if language == "en":
            return f"We are open {_list(parts, 'en')}." + (f" We are closed on {_list(shut, 'en')}." if shut else "") + also
        if language == "te":
            return f"{', '.join(parts)} తెరిచి ఉంటాం అండీ." + (f" {_list(shut, 'te')} సెలవు." if shut else "") + also
        if language == "hi":
            return nfc(f"{_list(parts, 'hi')} खुला रहता है जी।" + (f" {_list(shut, 'hi')} को बंद रहता है।" if shut else "") + also)
        return f"{', '.join(parts)} ತೆರೆದಿರುತ್ತೆ ರೀ." + (f" {_list(shut, 'kn')} ರಜೆ." if shut else "") + also

    def span_on(self, day: date) -> tuple[int, int] | None:
        return None if day.isoformat() in self.closed_dates else self.spans[day.weekday()]

    def one_day(self, day: date, word: str, language: str) -> str:
        """Today or tomorrow, ready to say."""
        span = self.span_on(day)
        if span is None:
            return nfc({"en": f"We are closed {word}.", "te": f"{word} సెలవు అండీ.", "hi": f"{word} बंद है जी।", "kn": f"{word} ರಜೆ ರೀ."}[language])
        said = clock_words.span(*span, language)
        return nfc({"en": f"We are open {word} {said}.", "te": f"{word} {said} తెరిచి ఉంటాం అండీ.", "hi": f"{word} {said} खुला है जी।", "kn": f"{word} {said} ತೆರೆದಿರುತ್ತೆ ರೀ."}[language])

    def closed_on(self, days: Sequence[date], language: str) -> str:
        said = _list([_day_and_month(d, language) for d in days], language)
        return nfc({"en": f"We are closed on {said}.", "te": f"{said} సెలవు అండీ.", "hi": f"{said} को बंद रहेगा जी।", "kn": f"{said} ರಜೆ ರೀ."}[language])

    def is_open(self, now: datetime) -> bool:
        local = now.astimezone(IST)
        span = self.span_on(local.date())
        return span is not None and span[0] <= local.hour * 60 + local.minute < span[1]

    def coming_closed(self, now: datetime) -> list[date]:
        today = now.astimezone(IST).date()
        return [d for d in sorted(date.fromisoformat(x) for x in self.closed_dates) if today <= d <= today + timedelta(days=60)][:CLOSED_SHOWN]


def on_day(day: int, language: str) -> str:
    """"on Saturday", as `one_day` wants it."""
    name = _DAYS[language][day]
    return f"on {name}" if language == "en" else f"{name} को" if language == "hi" else name


def on_date(day: date, language: str) -> str:
    """"on 25 December", as `one_day` wants it."""
    said = _day_and_month(day, language)
    return f"on {said}" if language == "en" else f"{said} को" if language == "hi" else said


def _minute(clock: Any) -> int | None:
    if not isinstance(clock, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d|24:00", clock):
        return None
    return int(clock[:2]) * 60 + int(clock[3:])


def _iso(day: Any) -> str | None:
    try:
        return date.fromisoformat(str(day)[:10]).isoformat()
    except ValueError:
        return None


def of(raw: Mapping[str, Any]) -> ShopHours | None:
    """The hours in a fact pack's raw answer (public.phone_fact_pack), or None when the shop saved no usable week: then they are not known and nothing here says or checks anything."""
    hours = raw.get("hours")
    week = hours.get("weekly") if isinstance(hours, Mapping) else None
    if not isinstance(hours, Mapping) or not isinstance(week, Mapping):
        return None
    spans: list[tuple[int, int] | None] = []
    for key in KEYS:
        day = week.get(key)
        start, end = (_minute(day.get("open")), _minute(day.get("close"))) if isinstance(day, Mapping) else (None, None)
        spans.append((start, end) if start is not None and end is not None and start < end else None)
    if not any(spans):
        return None
    closed = frozenset(d for x in [*(raw.get("holidays") or []), *(hours.get("closed_dates") or [])] if (d := _iso(x)))
    own = [str(raw.get("notes") or ""), *(str(r.get(k) or "") for r in raw.get("faqs") or [] if isinstance(r, Mapping) for k in ("q", "a"))]
    return ShopHours(tuple(spans), closed, tuple(nfc(line) for text in own for line in _sentences(text.replace("\n", ". "))))


# ------------------------------------------------------------------------------------------------ the instructions
def _part_of_day(minute: int) -> str:
    """In words: "4:46" alone was said to callers as "4:46 in the afternoon", in three languages (gate C, 25 Dec 2026)."""
    return ("in the night, before dawn" if minute < 240 else "early in the MORNING, not the afternoon or evening" if minute < 420 else "in the MORNING" if minute < 720 else "in the AFTERNOON" if minute < 960 else "in the EVENING" if minute < 1200 else "at NIGHT")


def _state(hours: ShopHours, local: datetime) -> str:
    span, minute = hours.span_on(local.date()), local.hour * 60 + local.minute
    if span is None:
        return "CLOSED (all day today)"
    if minute < span[0]:
        return f"CLOSED now (by the saved hours it opens today at {span[0] // 60:02d}:{span[0] % 60:02d})"
    return "OPEN" if hours.is_open(local) else "CLOSED now (today's hours are over)"


def facts(plain: Sequence[dict[str, str]], hours: ShopHours | None, language: str, now: datetime | None = None) -> list[dict[str, str]]:
    """The pack's facts for a call in `language`: its hours lines (English, 24-hour digits) are replaced by the ready ones. Another language, or no saved hours: the facts as they are."""
    if hours is None or language not in _DAYS:
        return [dict(f) for f in plain]
    local = (now or datetime.now(IST)).astimezone(IST)
    today, minute = local.date(), local.hour * 60 + local.minute
    lines = [f"{READY} Ready to say in {_LANGUAGE[language]}, already in words: \"{hours.week(language, today)}\""]
    now_lines = [   # changes every minute: `NOW` puts it at the very end of the instructions, so that everything before it can be cached
        f"Now it is {_EN_DAYS[today.weekday()]} {today.day} {_MONTHS['en'][today.month - 1]} {today.year}, {minute // 60:02d}:{minute % 60:02d} India time, {_part_of_day(minute)}, and the business is {_state(hours, local)}. "
        f"About today say: \"{hours.one_day(today, _TODAY[language], language)}\" About tomorrow ({_EN_DAYS[(today.weekday() + 1) % 7]}) say: \"{hours.one_day(today + timedelta(days=1), _TOMORROW[language], language)}\"",
    ]
    if minute >= MIDNIGHT_NEAR:   # a call that goes on after midnight: "today" has become tomorrow
        now_lines.append(f"It is almost midnight: after 0:00 today is {_EN_DAYS[(today.weekday() + 1) % 7]}. Near midnight say the name of the day, not \"today\" or \"tomorrow\".")
    closed = hours.coming_closed(local)
    if closed:
        lines.append(f"Special closed dates ({', '.join(d.isoformat() for d in closed)}), whatever the week says: \"{hours.closed_on(closed, language)}\"")
    out: list[dict[str, str]] = []
    placed = False
    for fact in plain:
        if fact.get("kind") != "hours":
            out.append(dict(fact))
        elif not placed:
            placed = True
            out += [{"kind": "hours", "text": text} for text in lines]
    return [*out, {"kind": NOW, "text": " ".join(now_lines)}] if placed else out


def rule(told: Sequence[Mapping[str, Any]]) -> str | None:
    """What to do with ready hours, for the end of the instructions; None when they are not in the facts."""
    if not any(str(f.get("text") or "").startswith(READY) for f in told):
        return None
    return ("OPENING HOURS are KNOWN (see the facts). When the customer asks when the business opens or closes, or whether it is open on a day, ANSWER AT ONCE with the ready words from the facts: copy the times letter by letter, never "
            "change, round, translate or work out a time, and never say that you will ask the owner or that the team will call about the hours. If the customer asks for only one day or only the opening time, you may say only that part, with "
            "the same time words. If the owner's notes say other ordinary hours, the saved hours in the facts are right; but a break during the day that the notes name (closed in the afternoon) is true as well: say it with the hours.")


def facts_for(pack: Any, language: str) -> list[dict[str, str]]:
    """The facts of this pack for the instructions of a call in `language`."""
    return facts(pack.facts, getattr(pack, "shop_hours", None), language)


# ------------------------------------------------------------------------------------------------ the example calls
# a question about the hours, and an answer that is none
_ASKS = re.compile(r"\bopen|\bclos|\btimings?\b|\bhours\b|\bholiday\b|తెరి|తెరు|తెరవ|మూస|ఓపెన|క్లోజ|బంద్|సెలవ|టైమింగ్|खुल|खोल|बंद|टाइमिंग|छुट्टी|ओपन|ತೆರೆ|ತೆಗೆ|ತೆಗಿ|ಮುಚ್ಚ|ಬಂದ್(?!ರ)|ಓಪನ|ಕ್ಲೋಸ|ರಜೆ|ಟೈಮಿಂಗ್", re.IGNORECASE)
# "I will ask and tell you", "the team will call you" (also cut short: the voice gets a sentence in pieces)
_DODGE = re.compile(
    r"\bask (?:the|our)\b|\bcheck with\b|\bget back to you\b|\bcall you\b|\blet you know\b|\bdon['’]?t (?:have|know)\b|(?:owner|team|టీమ్|ఓనర్)[^.?!]{0,20}అడిగి(?!న)|అడిగి\s*(?:మీకు\s*)?(?:చెప్|చెబు)|కనుక్కు|(?:టీమ్|team|owner|ఓనర్)[^.?!]{0,30}(?:కాల్|call|ఫోన్)|నా దగ్గర లే|తెలియదు|తెలీదు|"
    r"पूछ\s*कर|पूछ\s*के|पता कर|(?:टीम|team|owner|ओनर)[^.?!।]{0,30}(?:कॉल|फोन|फ़ोन|call|बता)|मेरे पास नहीं|(?:owner|team|ಟೀಮ್|ಓನರ್)[^.?!]{0,20}ಕೇಳಿ|ಕೇಳಿ\s*(?:ನಿಮಗೆ\s*)?(?:ಹೇಳ|ತಿಳಿಸ)|(?:owner|team|ಟೀಮ್|ಓನರ್)[^.?!]{0,30}(?:ಕಾಲ್|ಫೋನ್|call)|ನನ್ನ ಹತ್ತಿರ ಇಲ್ಲ", re.IGNORECASE)


def _sentences(text: str) -> list[str]:
    """Whole sentences with their marks; a full stop inside 10.30 is not an end."""
    return [s for s in re.split(r"(?<=[!?।])\s*|(?<=\.)(?<!\b[ap]\.)(?<![ap]\.m\.)(?!\d)\s*", text) if s.strip()]


def example_turns(turns: Sequence[Mapping[str, str]], told: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    """An example call taught the opposite: "what time do you open?" -> "our team will call you with the timings". When the hours are in the facts, the example answers with them, and the caller's "yes, this number is fine" that
    belonged to the old answer is left out."""
    ready = next((m.group(1) for f in told if (m := re.search(r'^' + re.escape(READY) + r'[^"]*"(.+)"$', str(f.get("text") or "")))), None)
    out = [dict(t) for t in turns]
    if ready is None:
        return out
    for i in range(len(out) - 1):
        if _ASKS.search(nfc(out[i].get("caller", ""))) and _DODGE.search(nfc(out[i + 1].get("assistant", ""))):
            out[i + 1]["assistant"] = ready
            if i + 2 < len(out) and len(parts := _sentences(out[i + 2].get("caller", ""))) > 1:
                out[i + 2]["caller"] = " ".join(p.strip() for p in parts[1:])
    return out
