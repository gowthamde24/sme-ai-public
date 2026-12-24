"""The shop's own opening hours on a call (24 Dec 2026): a caller never hears a wrong opening time or day.

Two parts. (1) `facts`: the saved hours READY TO SAY in the call's language ("Monday నుంచి Saturday వరకు, ఉదయం పదిన్నర నుంచి రాత్రి ఎనిమిదిన్నర వరకు తెరిచి ఉంటాం అండీ"), written by code from store_settings.weekly_hours and
closed_dates, with today and tomorrow worked out in India time. (2) `Guard`: a sentence that states another opening or closing time, or says that a closed day is open, is replaced by the ready sentence; and when the caller asked
about nothing but the hours, "I will ask the owner" is replaced by it too.

A wrong replacement is worse than none: the guard speaks up only when a sentence itself says that WE open, close or are open at those times. A visit, a call-back, a booking, a delivery, another business, a quiet time, a question, a "not",
a time the owner wrote in the notes or a time the caller just named are left as they are. THE SAVED HOURS WIN over the notes in the instructions; the guard still leaves a time from the notes alone (it may be a festival or a lunch break).

Pure, except for the clock. The te, hi and kn words are DRAFTS for a native reader."""

# ruff: noqa: E501
from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from app.telephony import clock_words
from app.telephony.clock_words import nfc

IST = ZoneInfo("Asia/Kolkata")
KEYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
READY = "OPENING HOURS (saved by the owner, so they are KNOWN)."   # how the fact begins; `rule` looks for it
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
    """One valid saved week. `closed_dates`: the coming closed days (YYYY-MM-DD). `noted`: the times (twelve-hour clock) the owner's own notes and answers hold; `noted_open`: the days those say are open."""

    spans: tuple[tuple[int, int] | None, ...]
    closed_dates: frozenset[str] = frozenset()
    noted: frozenset[int] = frozenset()
    noted_open: frozenset[int] = frozenset()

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

    def week(self, language: str) -> str:
        """The whole week, ready to say."""
        groups = self.groups()
        shut = [_DAYS[language][i] for i, span in enumerate(self.spans) if span is None]
        parts = [f"{_EVERY[language] if (a, b) == (0, 6) else _range(a, b, language)}{' ' if language == 'en' else ', '}{clock_words.span(*span, language)}" for a, b, span in groups]
        if language == "en":
            return f"We are open {_list(parts, 'en')}." + (f" We are closed on {_list(shut, 'en')}." if shut else "")
        if language == "te":
            return f"{', '.join(parts)} తెరిచి ఉంటాం అండీ." + (f" {_list(shut, 'te')} సెలవు." if shut else "")
        if language == "hi":
            return nfc(f"{_list(parts, 'hi')} खुला रहता है जी।" + (f" {_list(shut, 'hi')} को बंद रहता है।" if shut else ""))
        return f"{', '.join(parts)} ತೆರೆದಿರುತ್ತೆ ರೀ." + (f" {_list(shut, 'kn')} ರಜೆ." if shut else "")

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
    lines = [nfc(line) for text in own for line in _sentences(text.replace("\n", ". "))]
    return ShopHours(tuple(spans), closed, frozenset(t.minute for line in lines for t in clock_words.read(line)),
                     frozenset(d for line in lines if _OPEN.search(line) and not _SHUT.search(line) for d in _days_named(line)))


# ------------------------------------------------------------------------------------------------ the instructions
def facts(plain: Sequence[dict[str, str]], hours: ShopHours | None, language: str, now: datetime | None = None) -> list[dict[str, str]]:
    """The pack's facts for a call in `language`: its hours lines (English, 24-hour digits) are replaced by the ready ones. Another language, or no saved hours: the facts as they are."""
    if hours is None or language not in _DAYS:
        return [dict(f) for f in plain]
    local = (now or datetime.now(IST)).astimezone(IST)
    today, minute = local.date(), local.hour * 60 + local.minute
    lines = [
        f"{READY} Ready to say in {_LANGUAGE[language]}, already in words: \"{hours.week(language)}\"",
        f"Now it is {_EN_DAYS[today.weekday()]} {today.day} {_MONTHS['en'][today.month - 1]}, {minute // 60}:{minute % 60:02d} India time, and the business is {'OPEN' if hours.is_open(local) else 'CLOSED'}. "
        f"About today say: \"{hours.one_day(today, _TODAY[language], language)}\" About tomorrow ({_EN_DAYS[(today.weekday() + 1) % 7]}) say: \"{hours.one_day(today + timedelta(days=1), _TOMORROW[language], language)}\"",
    ]
    if minute >= MIDNIGHT_NEAR:   # a call that goes on after midnight: "today" has become tomorrow
        lines.append(f"It is almost midnight: after 0:00 today is {_EN_DAYS[(today.weekday() + 1) % 7]}. Near midnight say the name of the day, not \"today\" or \"tomorrow\".")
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
    return out


def rule(told: Sequence[Mapping[str, Any]]) -> str | None:
    """What to do with ready hours, for the end of the instructions; None when they are not in the facts."""
    if not any(str(f.get("text") or "").startswith(READY) for f in told):
        return None
    return ("OPENING HOURS are KNOWN (see the facts). When the customer asks when the business opens or closes, or whether it is open on a day, ANSWER AT ONCE with the ready words from the facts: copy the times letter by letter, never "
            "change, round, translate or work out a time, and never say that you will ask the owner or that the team will call about the hours. If the customer asks for only one day or only the opening time, you may say only that part, with "
            "the same time words. If the owner's notes say other ordinary hours, the saved hours in the facts are right.")


# ------------------------------------------------------------------------------------------------ reading a sentence
_L = r"[\w\u0900-\u0DFF]"
_B, _E = rf"(?<!{_L})", rf"(?!{_L})"
_DAY_WORDS: tuple[tuple[str, ...], ...] = (
    ("monday", "సోమవారం", "మండే", "सोमवार", "ಸೋಮವಾರ"), ("tuesday", "మంగళవారం", "ట్యూస్డే", "मंगलवार", "ಮಂಗಳವಾರ"), ("wednesday", "బుధవారం", "बुधवार", "ಬುಧವಾರ"), ("thursday", "గురువారం", "गुरुवार", "गुरूवार", "ಗುರುವಾರ"),
    ("friday", "శుక్రవారం", "ఫ్రైడే", "शुक्रवार", "ಶುಕ್ರವಾರ"), ("saturday", "శనివారం", "సాటర్డే", "शनिवार", "ಶನಿವಾರ"), ("sunday", "ఆదివారం", "సండే", "रविवार", "इतवार", "संडे", "ಭಾನುವಾರ", "ಸಂಡೇ"),
)
_DAY = re.compile("|".join(f"(?P<d{i}>{'|'.join(words)})" for i, words in enumerate(_DAY_WORDS)), re.IGNORECASE)
_DAY_RANGE = re.compile(r"^(?:s|ల)?\s*(?:to|till|until|through|-|–|నుంచి|నుండి|से|ದಿಂದ|ರಿಂದ)\s*$", re.IGNORECASE)
_EVERY_DAY = re.compile(r"every\s*day|all days|seven days|7 days|daily|ప్రతి\s*రోజ|రోజూ|అన్ని రోజులు|हर दिन|हर रोज|रोज़|रोज\b|सातों दिन|ಪ್ರತಿದಿನ|ಪ್ರತಿ ದಿನ|ದಿನಾ|ಎಲ್ಲಾ ದಿನ", re.IGNORECASE)
_IS_TODAY = re.compile(rf"\btoday\b|ఈ\s*రోజు|ఇవాళ|ఇవ్వాళ|{_B}आज{_E}|ಇವತ್ತು|ಇಂದು", re.IGNORECASE)
_IS_TOMORROW = re.compile(rf"\btomorrow\b|రేపు|{_B}कल{_E}|ನಾಳೆ", re.IGNORECASE)

# the four things a sentence may say about the shop. The verbs of opening ("we open at") want an opening time; "open" as a state takes from / until; and the same for closing
_OPENS = re.compile(r"\bopens\b|\bwe open\b|\bshop open\b|\bopening (?:time|at)\b|తెరుస్తా|తెరుచుకుం|తెరుచుకొ|(?:ఓపెన్|open)\s*(?:చేస్తా|అవుతు|అవ్వు)|खुलत|खोलत|खुलेग|खोलेंग|(?:ओपन|open)\s*(?:होत|करत)|ತೆರೆಯು|ತೆರೀ|ತೆಗೆಯು|ತೆಗೀ|ತೆಗಿತ|(?:ಓಪನ್|open)\s*(?:ಮಾಡ|ಆಗ)", re.IGNORECASE)
_STATE = re.compile(rf"\bopen\b|\b(?:timings?|opening hours|business hours|working hours)\b|తెరిచ|తెరచి|ఓపెన్|టైమింగ్|{_B}खुल(?:ा|ी|े){_E}|ओपन|टाइमिंग|ತೆರೆದಿ|ತೆರೆದೇ|ತೆಗೆದಿರ|ಓಪನ್|ಟೈಮಿಂಗ್", re.IGNORECASE)
_CLOSES = re.compile(r"\bcloses\b|\bwe close\b|\bclosing (?:time|at)\b|మూస్తా|మూసేస్తా|(?:క్లోజ్|close|బంద్)\s*(?:చేస్తా|అవుతు)|(?:बंद|क्लोज|close)\s*(?:होत|करत|हो जात|कर देत)|ಮುಚ್ಚುತ್ತ|ಮುಚ್ತ|(?:ಬಂದ್|ಕ್ಲೋಸ್|close)\s*(?:ಮಾಡ|ಆಗ)", re.IGNORECASE)
_SHUT = re.compile(r"\bclosed\b|\bshut\b|\bholiday\b|మూసి|మూసే|సెలవు|క్లోజ్|బంద్|बंद|छुट्टी|ಮುಚ್ಚಿ|ಬಂದ್|ರಜೆ|ಕ್ಲೋಸ್", re.IGNORECASE)
_OPEN = re.compile(f"{_OPENS.pattern}|{_STATE.pattern}", re.IGNORECASE)

# not about our own hours, or not a plain statement of them: such a sentence is never touched
_ABOUT_OTHERS = re.compile(
    r"\bbanks?\b|courier|deliver|dispatch|post office|\bmarket\b|\bmall\b|temple|\bschool\b|hospital|parking|\bbranch|(?:other|another|next|nearby) (?:shop|store)|their (?:shop|store)|neighbou?r|website|online|\bsale\b|\boffer|registration|admission|\bdoctor|\bdr\b|exhibition|\bclass|\bbatch|\bkitchen|\bcounter|\bpick(?: it| them)? up|\bcollect|\bnew (?:shop|store|showroom)|సేల్|ఆఫర్|రిజిస్ట్రేషన్|అడ్మిషన్|డాక్టర్|ఎగ్జిబిషన్|క్లాస్|కొత్త షాప్|బ్యాంక|కొరియర్|డెలివరీ|మార్కెట్|గుడి|దేవాలయ|స్కూల్|హాస్పిటల్|పార్కింగ్|"
    r"బ్రాంచ్|పక్క|వేరే|ఇంకో|వాళ్ళ|వాళ్ల|బస్|बैंक|कूरियर|डिलीवरी|डिलिवरी|मार्केट|बाज़ार|बाजार|मंदिर|स्कूल|अस्पताल|पार्किंग|ब्रांच|सेल\b|ऑफर|रजिस्ट्रेशन|एडमिशन|डॉक्टर|क्लास|नई दुकान|दूसर|बगल|पड़ोस|उनकी|ಬ್ಯಾಂಕ್|ಕೊರಿಯರ್|ಡೆಲಿವರಿ|ಮಾರ್ಕೆಟ್|ಮಾರುಕಟ್ಟೆ|ದೇವಸ್ಥಾನ|ಶಾಲೆ|ಆಸ್ಪತ್ರೆ|ಪಾರ್ಕಿಂಗ್|ಬ್ರಾಂಚ್|ಸೇಲ್|ಆಫರ್|ರಿಜಿಸ್ಟ್ರೇಷನ್|ಅಡ್ಮಿಷನ್|ಡಾಕ್ಟರ್|ಕ್ಲಾಸ್|ಹೊಸ ಅಂಗಡಿ|ಪಕ್ಕ|ಬೇರೆ|ಅವರ ಅಂಗಡಿ|"
    r"festival|diwali|dasara|ugadi|పండగ|పండుగ|దీపావళి|దసరా|ఉగాది|त्योहार|दिवाली|दशहरा|ಹಬ್ಬ|ದೀಪಾವಳಿ|ದಸರಾ|ಯುಗಾದಿ", re.IGNORECASE)
_ABOUT_A_VISIT = re.compile(
    r"\bvisit|\bcom(?:e|ing)\b|appointment|\bbook|\bslot|\bcall|\bphone|\bquiet|\bbusy\b|\bcrowd|\bfree\b|\bsuits?\b|\bconfirm|\bnoted?\b|\breserv|\bmeet|\byou said\b|\byou asked\b|విజిట్|రండి|రావ|రాగల|వస్తా|వచ్చ|వస్తే|అపాయింట్|బుక్|స్లాట్|కాల్|ఫోన్|రద్దీ|ఖాళీ|కన్ఫర్మ్|రాసుకు|అన్నారు|"
    rf"विज़िट|विजिट|{_B}आ(?:इए|इये|ना|ने|एँ|एं|ओ|कर|ते|ती|ऊँ){_E}|अपॉइंट|बुक|स्लॉट|कॉल|फोन|फ़ोन|भीड़|खाली|कन्फर्म|लिख ल|ವಿಸಿಟ್|ಬನ್ನಿ|ಬರಬಹು|ಬರ್ತ|ಬರುತ್ತ|ಬರೋ|ಬಂದ್ರೆ|ಬಂದರೆ|ಅಪಾಯಿಂಟ್|ಬುಕ್|ಸ್ಲಾಟ್|ಕಾಲ್|ಫೋನ್|ಕ್ವಿಯಟ್|ಶಾಂತ|ಜನ ಕಡಿಮೆ|ಖಾಲಿ|ಕನ್ಫರ್ಮ್|ಬರೆದುಕೊ", re.IGNORECASE)
_NOT_PLAIN = re.compile(rf"\?|\bnot\b|n['’]t\b|\bnever\b|\bif\b|\bunless\b|\bexcept\b|\bother\b|\bused to\b|కాదు|లేదు|ఉండదు|ఉండం|ఉండరు|తెరవ|అయితే|ఒకవేళ|తప్ప|కాకుండా|మిగతా|మిగిలిన|{_B}(?:नहीं|मत|अगर|यदि|छोड़कर|सिवा|सिवाय|अलावा|बाकी){_E}|ಇಲ್ಲ|ಇರಲ್ಲ|ಇರುವುದಿಲ್ಲ|ಅಲ್ಲ|ತೆರೆಯಲ್ಲ|ಬಿಟ್ಟು|ಉಳಿದ|ಹೊರತು", re.IGNORECASE)
_LUNCH = re.compile(r"\blunch|\bbreak\b|లంచ్|భోజన|बजे के बीच|लंच|खाने|ಊಟ|ಲಂಚ್", re.IGNORECASE)


_WE_EN = re.compile(r"\bwe\b|\bwe['’]re\b|\bshop\b|\bstore\b|\bshowroom\b|\bclinic\b|\bsalon\b|\brestaurant\b|\boffice\b|\bcent(?:re|er)\b|\btimings?\b|\bhours\b|^\W*(?:yes\W+)?(?:it['’]s |it is )?(?:open\b|opens\b)", re.IGNORECASE)   # an English sentence must say who is open


def _sentences(text: str) -> list[str]:
    """Whole sentences with their marks; a full stop inside 10.30 is not an end."""
    return [s for s in re.split(r"(?<=[!?।])\s*|(?<=\.)(?<!\b[ap]\.)(?<![ap]\.m\.)(?!\d)\s*", text) if s.strip()]


def _days_named(text: str) -> set[int]:
    """The days a sentence names; "Monday to Saturday" is the six of them."""
    found = [(m.start(), m.end(), next(i for i in range(7) if m.group(f"d{i}"))) for m in _DAY.finditer(text)]
    days = {d for _, _, d in found}
    for (_, end, a), (start, _, b) in zip(found, found[1:], strict=False):
        if _DAY_RANGE.match(text[end:start]):
            days |= {(a + k) % 7 for k in range((b - a) % 7 + 1)}
    return days


@dataclass
class Asked:
    """What the caller's last words were about, as far as the hours go (never the words)."""

    only_hours: bool = False
    day: str | None = None                  # "today" | "tomorrow"
    times: frozenset[int] = frozenset()     # the times the caller named


# every word a question about nothing but the hours may hold (beginnings of words): one word that is not here and the question is about something else too
_ASKS = re.compile(r"\bopen|\bclos|\btimings?\b|\bhours\b|\bholiday\b|తెరి|తెరు|తెరవ|మూస|ఓపెన్|క్లోజ్|బంద్|సెలవు|టైమింగ్|खुल|खोल|बंद|टाइमिंग|छुट्टी|ओपन|ತೆರೆ|ತೆಗೆ|ತೆಗಿ|ಮುಚ್ಚ|ಬಂದ್|ಓಪನ್|ಕ್ಲೋಸ್|ರಜೆ|ಟೈಮಿಂಗ್", re.IGNORECASE)
_HOURS_WORDS = re.compile(
    r"^(?:open\w*|clos\w*|timings?|times?|hours?|holidays?|shop|store|showroom|your|you|the|a|is|are|do|does|will|be|it|on|at|in|of|for|from|till|until|to|and|or|what|when|which|day|days|today|tomorrow|tonight|now|morning|afternoon|evening|night|tell|me|please|can|could|hello|hi|ok|okay|"
    r"mon\w*|tue\w*|wed\w*|thu\w*|fri\w*|sat\w*|sun\w*|s|week\w*|every\w*|late|early|how|long|"
    r"షాప్\w*|షాపు|దుకాణం|అంగడి|మీ|మీరు|ఎప్పుడు|ఎప్పటి|ఎన్ని|ఎన్నింటికి|ఎంత|ఏ|ఏంటి|ఏమిటి|టైమ్|టైం|టైమింగ్స్|టైమింగ్|సమయం|గంటల.*|గంటలు|రోజు|రోజూ|రోజులు|ఈ|ఇవాళ|ఇవ్వాళ|రేపు|ఇప్పుడు|ఉదయం|సాయంత్రం|రాత్రి|మధ్యాహ్నం|ఉంటుంద.*|ఉంటుంది|ఉంటార.*|ఉంటారు|ఉందా|ఉంది|ఉంటాయి|ఉన్నారా|తెరి.*|తెరు.*|మూస.*|ఓపెన్|క్లోజ్|చేస్తార.*|బంద్|సెలవ.*|వరకు|నుంచి|నుండి|దాకా|కి|కు|లో|అండీ|అండి|చెప్పండి|చెప్తారా|హలో|మరి|కూడా|ఆ|"
    r"సోమవారం|మంగళవారం|బుధవారం|గురువారం|శుక్రవారం|శనివారం|ఆదివారం|సండే|సాటర్డే|మండే|"
    r"दुकान|शॉप|शोरूम|आपकी|आपका|आप|आपके|की|का|के|को|क्या|कब|कितने|बजे|किस|कौन|से|तक|दिन|समय|टाइम|टाइमिंग.*|खुल.*|खोल.*|बंद|छुट्टी|ओपन|क्लोज|होती|होता|होते|है|हैं|रहती|रहता|रहते|रहेगी|रहेगा|हो|करते|आज|कल|अभी|सुबह|शाम|रात|दोपहर|जी|बताइए|बताइये|हेलो|नमस्ते|और|में|सोमवार|मंगलवार|बुधवार|गुरुवार|शुक्रवार|शनिवार|रविवार|इतवार|संडे|"
    r"ಅಂಗಡಿ.*|ಶಾಪ್|ನಿಮ್ಮ|ನೀವು|ಎಷ್ಟು|ಎಷ್ಟೊತ್ತಿಗೆ|ಯಾವಾಗ|ಯಾವ|ಗಂಟೆ.*|ಸಮಯ.*|ಟೈಮ್.*|ಟೈಮಿಂಗ್.*|ದಿನ|ಇವತ್ತು|ಇಂದು|ನಾಳೆ|ಈಗ|ಬೆಳಿಗ್ಗೆ|ಬೆಳಗ್ಗೆ|ಸಂಜೆ|ರಾತ್ರಿ|ಮಧ್ಯಾಹ್ನ|ತೆರೆ.*|ತೆರೀ.*|ತೆಗೆ.*|ತೆಗಿ.*|ಮುಚ್ಚ.*|ಮುಚ್ತ.*|ಬಂದ್|ಓಪನ್|ಕ್ಲೋಸ್|ರಜೆ.*|ಇರುತ್ತ.*|ಇರ್ತ.*|ಇದೆಯಾ|ಇದೆ|ಆಗುತ್ತ.*|ಮಾಡ್ತ.*|ವರೆಗೆ|ಇಂದ|ರೀ|ಹೇಳಿ|ಹಲೋ|ಮತ್ತೆ|ಏನು|"
    r"ಸೋಮವಾರ.*|ಮಂಗಳವಾರ.*|ಬುಧವಾರ.*|ಗುರುವಾರ.*|ಶುಕ್ರವಾರ.*|ಶನಿವಾರ.*|ಭಾನುವಾರ.*|ಸಂಡೇ)$", re.IGNORECASE)


def asked(text: str) -> Asked:
    from app.agents.register.address import (
        gendered_words,  # (a caller's own word of address says nothing about the subject)
    )

    said = nfc(text)
    times = clock_words.read(said)
    rest = said
    for t in reversed(times):
        rest = rest[: t.start] + " " + rest[t.end:]
    words = re.findall(rf"{_L}+", rest.replace("\u200c", ""))
    only = bool(_ASKS.search(said)) and all(_HOURS_WORDS.match(w) or gendered_words(w) for w in words)
    return Asked(only, "today" if _IS_TODAY.search(said) else "tomorrow" if _IS_TOMORROW.search(said) else None, frozenset(t.minute for t in times))


# "I will ask and tell you", "the team will call you" (also cut short: the voice gets a sentence in pieces)
_DODGE = re.compile(
    r"\bask (?:the|our)\b|\bcheck with\b|\bget back to you\b|\bcall you\b|\blet you know\b|\bdon['’]?t (?:have|know)\b|(?:owner|team|టీమ్|ఓనర్)[^.?!]{0,20}అడిగి(?!న)|అడిగి\s*(?:మీకు\s*)?(?:చెప్|చెబు)|కనుక్కు|(?:టీమ్|team|owner|ఓనర్)[^.?!]{0,30}(?:కాల్|call|ఫోన్)|నా దగ్గర లే|తెలియదు|తెలీదు|"
    r"पूछ\s*कर|पूछ\s*के|पता कर|(?:टीम|team|owner|ओनर)[^.?!।]{0,30}(?:कॉल|फोन|फ़ोन|call|बता)|मेरे पास नहीं|(?:owner|team|ಟೀಮ್|ಓನರ್)[^.?!]{0,20}ಕೇಳಿ|ಕೇಳಿ\s*(?:ನಿಮಗೆ\s*)?(?:ಹೇಳ|ತಿಳಿಸ)|(?:owner|team|ಟೀಮ್|ಓನರ್)[^.?!]{0,30}(?:ಕಾಲ್|ಫೋನ್|call)|ನನ್ನ ಹತ್ತಿರ ಇಲ್ಲ", re.IGNORECASE)


_REPLACED = "\x00"   # stands for a sentence whose beginning was replaced: its end is not spoken


class Guard:
    """Looks at what the voice is about to say, piece by piece, and never holds a piece back. One per call; `heard` is told the caller's words before each reply."""

    def __init__(self, hours: ShopHours, clock: Callable[[], datetime] = lambda: datetime.now(IST)) -> None:
        self._hours, self._clock = hours, clock
        self._asked = Asked()
        self._before = ""       # what was said of the sentence that is not finished yet
        self._corrected = False   # the ready sentence was said in this reply
        self._told = False        # the reply has said something about the hours that needed no correction
        self._listening = False   # nobody has spoken yet: the opening line is the owner's own and is never looked at
        self.wrong_times = 0     # counts only, never the words
        self.dodges = 0

    def heard(self, text: str) -> None:
        self._asked, self._before, self._corrected, self._told, self._listening = asked(text), "", False, False, True

    def check(self, piece: str, language: str) -> str:
        """The piece as it may be spoken: the same text, or with a wrong sentence replaced by the ready one ("" when that was already said in this reply)."""
        if language not in _DAYS or not self._listening:
            return piece
        out: list[str] = []
        changed = False
        for sentence in _sentences(piece):
            whole = nfc(f"{self._before} {sentence}".strip())
            unfinished = not re.search(r"[.!?।]\s*$", sentence)
            if whole.startswith(_REPLACED):   # the tail of a sentence that was replaced
                self._before, changed = _REPLACED if unfinished else "", True
                continue
            wrong = self._wrong(whole)
            dodge = not wrong and self._dodges(whole)
            self._before = whole if unfinished else ""
            if not (wrong or dodge):
                self._told = self._told or bool(clock_words.read(whole) or _SHUT.search(whole) or _OPEN.search(whole))
                out.append(sentence.strip())
                continue
            changed = True
            if wrong:
                self.wrong_times += 1
            else:
                self.dodges += 1
            if not self._corrected:
                self._corrected = True
                out.append(self._ready(whole, language))
            if unfinished:   # the rest of this sentence belongs to what was replaced
                self._before = _REPLACED
        return " ".join(out) if changed else piece

    def _ready(self, whole: str, language: str) -> str:
        today = self._clock().astimezone(IST).date()
        if self._asked.day == "tomorrow" or (self._asked.day is None and _IS_TOMORROW.search(whole)):
            return self._hours.one_day(today + timedelta(days=1), _TOMORROW[language], language)
        if self._asked.day == "today" or (self._asked.day is None and _IS_TODAY.search(whole)):
            return self._hours.one_day(today, _TODAY[language], language)
        return self._hours.week(language)

    def _dodges(self, whole: str) -> bool:
        return self._asked.only_hours and not self._told and bool(_DODGE.search(whole)) and not clock_words.read(whole)

    def _wrong(self, whole: str) -> bool:
        if _ABOUT_OTHERS.search(whole) or _LUNCH.search(whole):
            return False
        clauses = [c for c in re.split(r"[,;]|:(?!\d)", whole) if c.strip()]
        judged = False
        for i, clause in enumerate(clauses):
            if not (_OPEN.search(clause) or _CLOSES.search(clause) or _SHUT.search(clause)):
                continue
            judged = True
            # "Monday to Saturday, from 10 to 8 we are open": the clause before it without a verb of its own belongs to it
            start = i
            while start and self._only_days_and_times(clauses[start - 1]) and not (_OPEN.search(clauses[start - 1]) or _CLOSES.search(clauses[start - 1]) or _SHUT.search(clauses[start - 1]) or _ABOUT_A_VISIT.search(clauses[start - 1]) or _NOT_PLAIN.search(clauses[start - 1])):
                start -= 1
            end = i + 1
            while end < len(clauses) and clause.isascii() and self._only_days_and_times(clauses[end]) and not (_OPEN.search(clauses[end]) or _CLOSES.search(clauses[end]) or _SHUT.search(clauses[end]) or _ABOUT_A_VISIT.search(clauses[end]) or _NOT_PLAIN.search(clauses[end])):
                end += 1   # English puts the times after the verb: "we are open Monday to Saturday, 10 to 8"
            if self._wrong_statement(",".join(clauses[start:end])):
                return True
        # nothing says "open" yet, and the caller asked for the hours and nothing else: the first words of the answer are about them ("ఉదయం పది గంటల నుంచి రాత్రి ...")
        return not judged and self._asked.only_hours and not _ABOUT_A_VISIT.search(whole) and not _NOT_PLAIN.search(whole) and self._wrong_times_in(whole, "state")

    @staticmethod
    def _only_days_and_times(clause: str) -> bool:
        """"Monday to Saturday", "from 10 to 8", "yes": hardly a word of its own."""
        rest = clause
        for t in reversed(clock_words.read(clause)):
            rest = rest[: t.start] + " " + rest[t.end:]
        return len(re.findall(rf"{_L}+", _DAY.sub(" ", rest))) <= 4

    def _wrong_statement(self, text: str) -> bool:
        if _ABOUT_A_VISIT.search(text) or _NOT_PLAIN.search(text) or (text.isascii() and not _WE_EN.search(text)):
            return False
        opens, closes, state, shut = (bool(rx.search(text)) for rx in (_OPENS, _CLOSES, _STATE, _SHUT))
        if (opens or state) and (closes or shut):   # "opens at 10 and closes at 8", "open 10 to 8 and closed on Sunday" in one breath: each time beside its own verb
            cut = self._between_verbs(text)
            return self._wrong_statement(text[:cut]) or self._wrong_statement(text[cut:]) if 0 < cut < len(text) else False
        if closes:
            return self._wrong_times_in(text, "closes")
        if shut:   # "closed": a time beside it is a break or a late hour nobody can judge, and a day off may be one the owner wrote in the notes
            return False
        return (opens or state) and (self._wrong_times_in(text, "opens" if opens else "state") or self._wrong_day(text))

    @staticmethod
    def _between_verbs(text: str) -> int:
        a, b = _OPEN.search(text), re.search(f"{_CLOSES.pattern}|{_SHUT.pattern}", text, re.IGNORECASE)
        assert a is not None and b is not None  # noqa: S101 - the caller checks
        first = min(a, b, key=lambda m: m.start())
        if text[first.start():first.end()].isascii():   # English: verb, then its time
            return max(a.start(), b.start())
        end = first.end()
        while end < len(text) and not text[end].isspace():
            end += 1
        return end

    def _allowed_spans(self, text: str) -> set[tuple[int, int]]:
        days = _days_named(text)
        today = self._clock().astimezone(IST).date()
        if not days and _IS_TODAY.search(text) and not _IS_TOMORROW.search(text):
            span = self._hours.span_on(today)
        elif not days and _IS_TOMORROW.search(text):
            span = self._hours.span_on(today + timedelta(days=1))
        elif len(days) == 1:
            span = self._hours.spans[next(iter(days))]
        else:
            span = None
        return {span} if span is not None else {s for s in self._hours.spans if s is not None}

    def _wrong_times_in(self, text: str, verb: str) -> bool:
        """Is one of the times stated here not a saved one? A pair ("from .. to ..") must be the two ends of one saved day."""
        fine = self._hours.noted if self._asked.only_hours else self._hours.noted | self._asked.times
        spans = {(a % 720, b % 720) for a, b in self._allowed_spans(text)}
        opening, closing = {a for a, _ in spans}, {b for _, b in spans}
        times = clock_words.read(text)
        for i, t in enumerate(times):
            if t.role == "from" and i + 1 < len(times) and times[i + 1].role == "to" and verb != "closes":
                other = times[i + 1]
                own = (t.minute in opening | fine) and (other.minute in closing | fine) and (t.minute in fine or other.minute in fine)   # one end is the owner's or the caller's own time
                if (t.minute, other.minute) not in spans and not own:
                    return True
            elif t.minute in fine:
                continue
            elif (t.role == "from" and verb in ("opens", "state")) or (t.role == "at" and verb == "opens"):
                if t.minute not in opening:
                    return True
            elif (t.role == "to" and not (i and times[i - 1].role == "from")) or (t.role == "at" and verb == "closes"):
                if t.minute not in closing:
                    return True
        return False

    def _wrong_day(self, text: str) -> bool:
        """Does it say that a day is open which is closed?"""
        shut = {i for i, span in enumerate(self._hours.spans) if span is None} - self._hours.noted_open
        days = _days_named(text)
        if days:
            return bool(days & shut)
        if _EVERY_DAY.search(text):
            return bool(shut)
        today = self._clock().astimezone(IST).date()
        if _IS_TOMORROW.search(text):
            return self._hours.span_on(today + timedelta(days=1)) is None and (today + timedelta(days=1)).weekday() not in self._hours.noted_open
        return bool(_IS_TODAY.search(text)) and self._hours.span_on(today) is None and today.weekday() not in self._hours.noted_open


def guard_for(pack: Any) -> Guard | None:
    """The guard of a call or a practice with this fact pack; None when the shop saved no hours."""
    hours = getattr(pack, "shop_hours", None)
    return Guard(hours) if hours is not None else None


def facts_for(pack: Any, language: str) -> list[dict[str, str]]:
    """The facts of this pack for the instructions of a call in `language`."""
    return facts(pack.facts, getattr(pack, "shop_hours", None), language)


# ------------------------------------------------------------------------------------------------ the example calls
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
