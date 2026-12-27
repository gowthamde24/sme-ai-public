"""A caller moves or cancels a visit they already have (CALL_VISIT_CHANGES, off by default, 27 Dec 2026; docs/contracts/call-visit-changes.md, migration 20261231998855). For every business type.

The model speaks, code decides. At the start of an incoming call the visits to come of the calling number are read (public.phone_caller_visits) and stand at the end of the instructions, with one ready question for each, from the moment the caller speaks of coming, a day or a change. Nothing is
changed while the caller is on the phone. When the call is over the lines are read here: a visit is moved or cancelled only when WE asked one question that named its day and time (for a move also the new one) and the caller's
answer to it was a clear yes that nothing they said later takes back. A wrong cancel is far worse than one question more: "okay", "maybe", "I'll call again", a no, a question or another time cancel nothing.

What is clear goes to public.phone_visit_change, which moves or cancels it as the WhatsApp chat does, or, where the business confirms visits by hand, writes the request for Today; the old visit stays until a person says yes. What is not clear
is a request marked "ask them". A new time agreed with a caller who has a visit is that visit's new time, never a second visit. Somebody who gives another name, or a number with two people on it: no visit is told and none is changed.

The logs carry counts and closed words: never a day, a name or a number. The te, hi and kn sentences are DRAFTS for a native reader."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import logging
import re
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from typing import Any, Literal

from app.autoreply import visit_intent
from app.autoreply.visit_intent import _any, _plain
from app.send_on_request import matcher
from app.telephony import caller_memory, clock_words, closing, hours_guard, persona
from app.telephony.clock_words import nfc
from app.telephony.shop_hours import IST

log = logging.getLogger("app.telephony.visit_change")

READ_S = 0.3     # the call never waits longer for the read; later it is simply there from the next answer on
SETTLE_S = 4.0   # one database call after the caller hung up
MOST = 4         # visits told to the model
LONG = 300       # letters: a longer answer is neither a plain yes nor a goodbye

Wish = Literal["move", "cancel"]


@dataclass(frozen=True)
class Visit:
    """A visit that stands (`asked`: only asked for on an earlier call, nobody has booked it yet)."""

    id: uuid.UUID
    at: datetime = field(repr=False)
    asked: bool = False
    confirmed: bool = False


@dataclass(frozen=True)
class Change:
    visit: Visit
    wish: Wish
    to: datetime | None = field(default=None, repr=False)
    clear: bool = True


# ---- 1. what the assistant says -----------------------------------------------------------------------------------------------------------------------
ASK_CANCEL = {"en": "Shall I cancel your visit on {old}?", "te": "{old} ఉన్న మీ విజిట్ క్యాన్సిల్ చేయమంటారా అండీ?", "hi": "{old} वाली आपकी विज़िट कैंसल कर दूँ?", "kn": "{old} ಇರೋ ನಿಮ್ಮ ವಿಸಿಟ್ ಕ್ಯಾನ್ಸಲ್ ಮಾಡ್ಲಾ ರೀ?"}
ASK_MOVE = {"en": "Shall I move your visit from {old} to <new day and time>?", "te": "{old} ఉన్న మీ విజిట్‌ని <కొత్త రోజు, టైమ్‌కి> మార్చమంటారా అండీ?", "hi": "{old} वाली आपकी विज़िट <नया दिन, समय> कर दूँ?",
            "kn": "{old} ಇರೋ ನಿಮ್ಮ ವಿಸಿಟ್ ಅನ್ನು <ಹೊಸ ದಿನ, ಟೈಮ್‌ಗೆ> ಬದಲಾಯಿಸ್ಲಾ ರೀ?"}
WILL_CANCEL = {"en": "Okay, I'll cancel it.", "te": "సరే అండీ, క్యాన్సిల్ చేస్తాను.", "hi": "ठीक है जी, विज़िट कैंसल हो जाएगी।", "kn": "ಸರಿ ರೀ, ಕ್ಯಾನ್ಸಲ್ ಮಾಡ್ತೀನಿ."}
WILL_MOVE = {"en": "Okay, I'll change it to <new day and time>.", "te": "సరే అండీ, <కొత్త రోజు, టైమ్‌కి> మారుస్తాను.", "hi": "ठीक है जी, विज़िट <नया दिन, समय> हो जाएगी।", "kn": "ಸರಿ ರೀ, <ಹೊಸ ದಿನ, ಟೈಮ್‌ಗೆ> ಬದಲಾಯಿಸ್ತೀನಿ."}
BY_HAND = {"en": "I've noted it. Our team will confirm it; until then your visit stays as it is.", "te": "నోట్ చేసుకున్నాను అండీ. మా టీమ్ కన్ఫర్మ్ చేస్తారు, అప్పటివరకు పాత టైమే ఉంటుంది.",
           "hi": "नोट कर लिया जी। हमारी टीम कन्फ़र्म करेगी, तब तक पुराना समय ही रहेगा।", "kn": "ನೋಟ್ ಮಾಡ್ಕೊಂಡೆ ರೀ. ನಮ್ಮ ಟೀಮ್ ಕನ್ಫರ್ಮ್ ಮಾಡ್ತಾರೆ, ಅಲ್ಲಿವರೆಗೆ ಹಳೇ ಟೈಮೇ ಇರುತ್ತೆ."}

# not settled: a person asks. Said by the code before a goodbye too
UNCLEAR = {"en": "Our team will confirm about your visit on WhatsApp or with a call.", "te": "మీ విజిట్ గురించి మా టీమ్ వాట్సాప్‌లో గానీ కాల్‌లో గానీ కన్ఫర్మ్ చేస్తారు అండీ.", "hi": "आपकी विज़िट के बारे में हमारी टीम व्हाट्सऐप या कॉल पर कन्फ़र्म करेगी जी।",
           "kn": "ನಿಮ್ಮ ವಿಸಿಟ್ ಬಗ್ಗೆ ನಮ್ಮ ಟೀಮ್ ವಾಟ್ಸಾಪ್‌ನಲ್ಲಿ ಅಥವಾ ಕಾಲ್‌ನಲ್ಲಿ ಕನ್ಫರ್ಮ್ ಮಾಡ್ತಾರೆ ರೀ."}

WHOSE = (
    "MOVING OR CANCELLING A VISIT. You do not know whose visit it is, and must never say whether there is one, on which day, or whose. If they want to move or cancel one, ask for the name it is under and its day and time, "
    "say those back once, and say that the team will confirm. Never say that it is changed or cancelled."
)


def spoken(at: datetime, language: str, today: date) -> str:
    """The day and time of a visit as said in the call's language: "Monday at 11 in the morning", with its date where the weekday alone could be another day."""
    local = at.astimezone(IST)
    minute, ahead = local.hour * 60 + local.minute, (local.date() - today).days
    if language == "en":
        return (f"{local:%A}" if 0 < ahead < 7 else f"{local:%A}, {local.day} {local:%B},") + f" {clock_words.at(minute, 'en')}"
    day = _own(hours_guard._DAY_WORDS[local.weekday()], language)
    return (day if 0 < ahead < 7 else f"{day}, {_own(clock_words._MONTH_WORDS[local.month - 1], language)} {local.day},") + f" {clock_words.at(minute, language)}"


def _own(words: Sequence[str], language: str) -> str:
    return next((w for w in words if _script(w) == language), words[0])


def _script(word: str) -> str:
    code = ord(word[0])
    return "te" if 0x0C00 <= code < 0x0C80 else "kn" if 0x0C80 <= code < 0x0D00 else "hi" if 0x0900 <= code < 0x0980 else "en"


def rules(visits: Sequence[Visit], may: bool, language: str, today: date) -> str:
    """The block at the end of the instructions."""
    words = language if language in ASK_MOVE else "en"
    lines = ["THIS CALLER ALREADY HAS " + ("A VISIT" if len(visits) == 1 else "VISITS") + " (data; all you can see). Speak of it only when they do, or when they want to come:"]
    for v in visits[:MOST]:
        old = spoken(v.at, words, today)
        lines.append(f"- {caller_memory._day(v.at)} ({'asked for, the team has not booked it yet' if v.asked else 'confirmed' if v.confirmed else 'booked'}). To cancel ask: \"{ASK_CANCEL[words].format(old=old)}\" To move ask: \"{ASK_MOVE[words].format(old=old)}\"")
    lines += [
        "MOVING OR CANCELLING. " + ("Not clear which visit? Ask which one, by day and time. " if len(visits) > 1 else "")
        + "First agree the new time by the rules for visits (only a free time of your list). Then ask that ONE question EXACTLY as it is written above, as the last sentence of your reply and nothing else asked in it" + (
            ", with the new day and time in place of <...>" if words == "en" else ", with the new day and time in place of <...>, in the caller's language")
        + ". Never ask it in other words, with \"or\", or whether to keep it: then nobody can act on the answer. Also when you think you know: the line may be bad and a day or an hour misheard.",
        "Only a plain yes counts, and when it has come you are told below what to say. Until you are told so, NEVER say that you will cancel, move or change it. No: say that the visit stays.",
        "Never say that it is already done, or that a message was sent. A new time for this caller is a MOVE of their visit, never a second one. Another person's visit: never say anything about it; take the name, the day and the time, the team will confirm.",
    ]
    return "\n".join(lines)


def state(found: Read, may: bool, language: str, today: date) -> str:
    """What the code read in the talk so far, as the one thing to say now. Empty while nothing was asked."""
    words = language if language in ASK_MOVE else "en"
    if not found.asked:
        return ""
    last = found.last
    if last is not None and found.now == "yes" and any(c.clear and c.visit.id == last.visit.id for c in found.changes):
        if not may or last.visit.asked:
            line = BY_HAND[words]
        elif last.to is None:
            line = WILL_CANCEL[words]
        else:
            line = _SPLIT.sub(spoken(last.to, words, today), WILL_MOVE[words])
        return f"NOW: they said a clear yes. Say exactly this and no other word about the visit: \"{line}\""
    if last is not None and found.now == "okay":
        return "NOW: that was no clear yes. Ask the same question once more, exactly as it is written above."
    if found.now == "no":
        return "NOW: they said no. Say that their visit stays as it is."
    if found.changes and all(c.clear for c in found.changes):
        return "NOW: the change is noted. Say no more about the visit unless they do."
    if found.changes or found.open is not None:
        return f"NOW: it is NOT settled what they want with the visit. Do not say that you will cancel or move it. Ask the ready question once more, or say exactly: \"{UNCLEAR[words]}\""
    return ""


# ---- 2. days and times in a line ----------------------------------------------------------------------------------------------------------------------
_NEAR = 6   # letters between a day's name and its date that still belong together ("Monday, 28 December")


@dataclass(frozen=True)
class _Said:
    """The days and times a line names, in their order. A weekday without a date may be the coming one or, said today or with "next", the one after."""

    days: tuple[frozenset[date], ...]
    times: tuple[frozenset[int], ...]
    clash: bool = False

    def names(self, at: datetime) -> bool:
        """Is this day and this time among them, as one pair when there are as many of the one as of the other?"""
        day, minute = _day_minute(at)
        if len(self.days) == len(self.times):
            return any(day in d and minute in t for d, t in zip(self.days, self.times, strict=True))
        return any(day in d for d in self.days) and any(minute in t for t in self.times)

    def only(self, at: datetime) -> bool:
        day, minute = _day_minute(at)
        return all(day in d for d in self.days) and all(minute in t for t in self.times)


def _day_minute(at: datetime) -> tuple[date, int]:
    local = at.astimezone(IST)
    return local.date(), local.hour * 60 + local.minute


def said(text: str, today: date) -> _Said:
    text = nfc(text)
    days: list[tuple[int, frozenset[date]]] = []
    clash = False
    dates = [(a, b, d) for a, b, d in clock_words.dates(text, today)]
    blank = hours_guard._no_dates(text, today)
    days += [(a, frozenset({d})) for a, _, d in dates]
    for m in hours_guard._DAY.finditer(blank):
        weekday = next(i for i in range(7) if m.group(f"d{i}"))
        beside = next((d for a, b, d in dates if 0 <= a - m.end() <= _NEAR or 0 <= m.start() - b <= _NEAR), None)
        if beside is not None:
            clash = clash or beside.weekday() != weekday
            continue
        coming = hours_guard._coming(weekday, today)
        later = coming == today or hours_guard._NEXT_WEEK.search(blank[max(0, m.start() - 12): m.start()]) is not None
        days.append((m.start(), frozenset({coming, coming + timedelta(days=7)} if later else {coming})))
    for rx, n in ((hours_guard._IS_TODAY, 0), (hours_guard._IS_TOMORROW, 1), (hours_guard._IS_DAY_AFTER, 2)):
        for m in rx.finditer(blank):
            if not any(m.end() - _NEAR * 2 <= a <= m.end() + _NEAR * 2 and today + timedelta(days=n) in d for a, d in days):   # "tomorrow, Monday": one day
                days.append((m.start(), frozenset({today + timedelta(days=n)})))
    times = [frozenset(t.on_the_day()) for t in clock_words.read(blank)]
    return _Said(tuple(dict.fromkeys(d for _, d in sorted(days, key=lambda x: x[0]))) if len(times) != len(days) else tuple(d for _, d in sorted(days, key=lambda x: x[0])), tuple(times), clash)


# ---- 3. our question, and the caller's answer: two closed lists (27 Dec 2026, review) ------------------------------------------------------------------
# A visit is changed by itself only for OUR ready sentence, a plain yes, and nothing after it but thanks, goodbye or a question about something else. Whatever is not on these lists is a request for a person: no list has to
# know every way in which people change their mind.
_MOVE_WORD = re.compile(visit_intent._CHANGE.pattern + "|" + "|".join(map(nfc, (r"\b(?:move|moved|shift|instead|reschedul\w*|change it|change your)\b", r"మార్చ(?!ి\s*నెల)|మారుస్త|బదులు|షిఫ్ట్|రీషెడ్యూల్", r"की जगह|के बजाय|शिफ्ट|रीशेड्यूल|कर दूँ|कर दूं|कर दें", r"ಬದಲ|ಶಿಫ್ಟ್|ರೀಶೆಡ್ಯೂಲ್"))), re.IGNORECASE)
_NO = re.compile(nfc(r"\b(?:no|nope|not|don'?t|do not|never|can(?:no|')t|won'?t)\b|లేదు|వద్దు|ఒద్దు|కాదు|చేయకండి|చెయ్యకండి|మార్చకండి|(?<![\u0900-\u097f])(?:नहीं|नही|मत|ना)(?![\u0900-\u097f])|ಬೇಡ|ಇಲ್ಲ|ಅಲ್ಲ|\b(?:vaddu|oddu|kaadu|ledu|nahi|nahin|mat|beda|illa)\b"), re.IGNORECASE)
_KEEP = re.compile(nfc(r"\b(?:leave it|let it be|keep it|keep the|forget it|as it is)\b|ఉంచండి|ఉండనివ్వండి|ఉండనీ|అలాగే ఉండ|रहने दो|रहने दीजिए|रहने दें|वैसे ही|ಇರಲಿ|ಬಿಡಿ\s*(?:$|[.,])"), re.IGNORECASE)
_UNSURE = re.compile(nfc(r"\b(?:maybe|perhaps|may be|not sure|let me|i'?ll (?:see|check|think|tell|call|let)|i will (?:see|check|think|tell|call|let)|call (?:you )?(?:again|back|later)|later|think about|wait|hold on|actually|changed my mind)\b"
                         r"|చూస్తా|చూద్దాం|చూసి|ఆలోచి|తర్వాత|తరువాత|మళ్ళీ|మళ్లీ|చెప్తా|చెబుతా|ఏమో|ఆగండి|देखत|देखूँ|देखूं|सोच|शायद|बाद में|फिर |बताता|बताती|बताऊ|रुको|रुकिए|ನೋಡ್ತ|ನೋಡಿ ಹೇಳ|ಯೋಚ|ಬಹುಶಃ|ಆಮೇಲೆ|ಮತ್ತೆ|ಹೇಳ್ತ|ನಿಲ್ಲಿ"), re.IGNORECASE)
_OF_THINGS = re.compile(nfc(r"\b(?:order|delivery|parcel|payment|courier|subscription|ticket)\b|ఆర్డర్|డెలివరీ|ऑर्डर|डिलीवरी|ಆರ್ಡರ್|ಡೆಲಿವರಿ"), re.IGNORECASE)
# "do not call me again, and cancel my visit": the "do not" is about the calls
_NO_CALLS = re.compile(nfc(r"\b(?:do not|don'?t|never|stop|no more)\s+(?:ever\s+)?(?:call\w*|phon\w*|ring\w*)(?:\s+(?:me|us|again|any ?more|here|this number|please))*|\b(?:call|phone)\s*(?:cheyakandi|cheyyakandi|cheyoddu|cheyavaddu|vaddu|mat (?:karo|karna|kijiye)|madbedi|maadbedi)\b"
                           r"|(?:నాకు\s+)?(?:మళ్ళీ\s+|మళ్లీ\s+|ఇంకెప్పుడూ\s+)?(?:కాల్|ఫోన్)(?:్స్|స్)?\s*(?:చేయకండి|చెయ్యకండి|చేయొద్దు|చెయ్యొద్దు|చేయవద్దు|వద్దు)|(?:मुझे\s+)?(?:फिर\s+(?:से\s+)?|दोबारा\s+)?(?:कॉल|फोन|फ़ोन)\s*(?:मत|नहीं|ना)\s*(?:करो|करना|करें|कीजिए|कीजिएगा|करिए)?"
                           r"|(?:ನನಗೆ\s+)?(?:ಮತ್ತೆ\s+)?(?:ಕಾಲ್|ಫೋನ್)\s*(?:ಮಾಡಬೇಡಿ|ಮಾಡ್ಬೇಡಿ|ಮಾಡಬೇಡ|ಬೇಡ)"), re.IGNORECASE)

# titles and polite words: they change nothing in a sentence of ours or theirs
_POLITE = re.compile("please|pls|sir|madam|mam|maam|andi|ji|garu|ri|అండి|అండీ|గారు|సార్|మేడం|మేడమ్|ప్లీజ్|जी|सर|मैडम|प्लीज़|प्लीज|ರೀ|ರಿ|ಸರ್|ಮೇಡಂ|ಪ್ಲೀಸ್")
_YES_WORDS = "yes|yeah|yep|yup|haan|haan ji|ji haan|avunu|avunandi|houdu|haudu|అవును|అవునండి|అవునండీ|ఔను|ఔనండి|హా|హాఁ|హాం|ఎస్|हाँ|हां|हाँजी|हांजी|जी हाँ|जी हां|यस|ಹೌದು|ಹೌದ್ರಿ|ಹೌದು ರೀ|ಹಾಂ|ಹಾ|ಹೂಂ|ಎಸ್"
_OKAY_WORDS = "ok|okay|sure|fine|alright|all right|సరే|సరేనండి|సరేనండీ|ఓకే|ఓకె|sare|ठीक है|ठीक|ओके|theek hai|thik hai|ಸರಿ|ಆಯ್ತು|ಓಕೆ|sari|aytu"
_DO_IT = visit_intent._DO
_ACTION = {
    "cancel": f"(?:{visit_intent._CANCEL}(?: (?:it|this|my|the|{visit_intent._VISIT}))*(?: {_DO_IT})?|(?:{visit_intent._MY} )?{visit_intent._VISIT} (?:{visit_intent._OBJECT} )?{visit_intent._CANCEL}(?: {_DO_IT})?)",
    "move": f"(?:(?:change|move|shift|reschedule|{_any('మార్చు|చేంజ్|షిఫ్ట్|రీషెడ్యూల్|चेंज|शिफ्ट|रीशेड्यूल|ಚೇಂಜ್|ಶಿಫ್ಟ್')})(?: (?:it|this|my|the|{visit_intent._VISIT}))*(?: {_DO_IT})?|{_any('మార్చండి|మార్చేయండి|మార్చెయ్యండి|marchandi|बदल दीजिए|बदल दो|badal do|badal dijiye|ಬದಲಾಯಿಸಿ|ಚೇಂಜ್ ಮಾಡಿ')})",
}
_THE_TIME = _any("time|timing|date|day|టైమ్|టైం|సమయం|తేదీ|డేట్|टाइम|समय|तारीख|डेट|ಟೈಮ್|ಟೈಂ|ಸಮಯ|ಡೇಟ್")
_ACTION["move"] = f"(?:change (?:the |my )?{_THE_TIME}|(?:{_THE_TIME} (?:{visit_intent._OBJECT} )?)?{_ACTION['move']})"
# "do it" after a yes, to our exact question only (alone it is no yes: "చేయండి" may be the end of another wish)
_GO = _any("చేయండి|చెయ్యండి|చేసేయండి|చేసెయ్యండి|చేసేయ్|చేయి|చెయ్యి|cheyandi|cheyyandi|cheseyandi|chesey|कर दो|कर दीजिए|कर दीजिये|कर दीजिएगा|कर दें|कर दे|कर देना|कीजिए|करिए|करो|kar do|kardo|kar dijiye|kar dijie|kar dena|kijiye|karo|ಮಾಡಿ|ಮಾಡಿಬಿಡಿ|ಮಾಡ್ಬಿಡಿ|ಮಾಡಿ ಬಿಡಿ|ಮಾಡು|madi|maadi|madbidi"
           "|do it|do that please|please do|go ahead|go ahead please|go on|please go ahead|go ahead and do it|you can do it|you can|do")
_THANKS = _any("thanks|thank you|thank u|thank you so much|thank you very much|thanks a lot|many thanks|థాంక్యూ|థాంక్స్|థ్యాంక్స్|థ్యాంక్యూ|థాంక్ యూ|థ్యాంక్ యూ|ధన్యవాదాలు|धन्यवाद|थैंक्यू|थैंक यू|थैंक्स|शुक्रिया|dhanyavad|shukriya|ಥ್ಯಾಂಕ್ಸ್|ಥ್ಯಾಂಕ್ಯೂ|ಥ್ಯಾಂಕ್ ಯೂ|ಧನ್ಯವಾದ|ಧನ್ಯವಾದಗಳು")
_P = f"(?>(?:{_any(_POLITE.pattern)} )*)"   # (atomic, here and below: a long line of the same words is read once, not in every way it can be cut)
_YES_ONCE = f"(?>(?:{_any(_YES_WORDS)} {_P})+)"
_OKAY_ONCE = f"(?>(?:{_any(_OKAY_WORDS)} {_P})+)"
_PLAIN_YES = {wish: re.compile(f"^{_P}(?:{_OKAY_ONCE})?{_YES_ONCE}(?:{_OKAY_ONCE})?(?:(?:(?:you can )?{act}|{_GO}(?: and {act})?) {_P})?(?>(?:{_THANKS} {_P})*)$|^{_P}{act} {_P}{_YES_ONCE}$") for wish, act in _ACTION.items()}
# "okay", "cancel it", "जी", "ఆ": only when we asked the same twice
_SECOND_YES = {wish: re.compile(f"^{_P}{_OKAY_ONCE}(?:(?:{act}|{_GO}) {_P})?$|^{_P}{act} {_P}$|^(?>(?:{_any('जी|जी जी|ji|ఆ|ఆఁ|ఆఁఆఁ|ఆ ఆ|आ|ಆ')} )+){_P}$") for wish, act in _ACTION.items()}
_ANY_YES = re.compile(f"(?:^| ){_any(_YES_WORDS)}(?= |$)")

# after a yes
_BYE_WORDS = ("thanks|thank you|thank you so much|thank you very much|thanks a lot|bye|bye bye|goodbye|good bye|good day|have a nice day|have a good day|have a great day|thank you for calling|thanks for calling|thats all|that is all|thats it|థాంక్యూ|థాంక్స్|థ్యాంక్స్|థ్యాంక్యూ|ధన్యవాదాలు|బై|అంతే|అంతేనండి|అంతే అండి|dhanyavadalu|anthe"
              "|धन्यवाद|थैंक्यू|थैंक यू|थैंक्स|शुक्रिया|बाय|बस|बस इतना ही|नमस्ते|dhanyavad|shukriya|bas|ಥ್ಯಾಂಕ್ಸ್|ಥ್ಯಾಂಕ್ಯೂ|ಥ್ಯಾಂಕ್ ಯೂ|ಧನ್ಯವಾದ|ಧನ್ಯವಾದಗಳು|ಬೈ|ಅಷ್ಟೇ|ನಮಸ್ಕಾರ|నమస్కారం|నమస్తే|ashte")
_NO_MORE = "no|nope|nothing|nothing else|nothing more|no nothing|not now|no thats all|లేదు|ఏమీ లేదు|ఏం లేదు|ఇంకేం లేదు|ఇంకేమీ లేదు|వద్దు|ఏమీ వద్దు|ledu|em ledu|లేదండి|లేదండీ|వద్దండి|నో|नहीं|नही|कुछ नहीं|और कुछ नहीं|nahi|nahin|kuch nahi|ಇಲ್ಲ|ಏನೂ ಇಲ್ಲ|ಬೇರೆ ಏನೂ ಇಲ್ಲ|ಬೇಡ|illa|beda"
# "సరే అండి ఉంటాను", "ठीक है रखता हूँ", "ಸರಿ ಇಡ್ತೀನಿ": they hang up. Only right after an okay or a thank you: "रखता हूँ" alone may be "I keep it", "ఉంటాను" "I will be there". Never "వస్తాను", "ಬರ್ತೀನಿ" (also "I will come")
_LEAVING = (f"(?:{_any(_OKAY_WORDS + '|अच्छा|चलो|चलिए|చాలా థాంక్స్')}|{_THANKS}) {_P}(?:{_any('अच्छा|ठीक है|तो|then')} )?"
            + _any("ఉంటాను|ఉంటానండి|ఉంటానండీ|ఉంటాం|ఉంటా|పెట్టేస్తాను|పెట్టేస్తున్నాను|ఫోన్ పెట్టేస్తాను|untanu|untanandi|रखता हूँ|रखती हूँ|रखता हूं|रखती हूं|फोन रखता हूँ|फोन रखती हूँ|rakhta hoon|rakhti hoon|rakhta hun|rakhti hun|ಇಡ್ತೀನಿ|ಇಡುತ್ತೇನೆ|ಫೋನ್ ಇಡ್ತೀನಿ|idtini|idthini"))
# "లేదండి అంతే", "no, that's all": nothing more, when we asked nothing else
_ALL = _any("no thats all|no that is all|no thats it|no nothing else|nothing else|లేదండి అంతే|లేదండీ అంతే|లేదు అంతే|లేదు అండి అంతే|లేదు అండీ అంతే|లేదండి అంతేనండి|ఏమీ లేదు అంతే|ఇంకేం లేదు|ఇంకేమీ లేదు|ledandi anthe|नहीं बस|नहीं जी बस|नहीं बस इतना ही|बस और कुछ नहीं|नहीं और कुछ नहीं|और कुछ नहीं|nahi bas|ಇಲ್ಲ ಅಷ್ಟೇ|ಇಲ್ಲ ರೀ ಅಷ್ಟೇ|ಇಲ್ಲ ಬೇರೆ ಏನೂ ಇಲ್ಲ|ಬೇರೆ ಏನೂ ಇಲ್ಲ|illa ashte")
# "no no" is never "nothing more": it is how one stops somebody
_BARE_NO = _any("no|nope|not now|లేదు|లేదండి|లేదండీ|కాదు|వద్దు|వద్దండి|ledu|vaddu|नहीं|नही|nahi|nahin|ಇಲ್ಲ|ಬೇಡ|illa|beda")
_NO_TWICE = re.compile(f"(?:^| ){_BARE_NO} {_P}{_BARE_NO}(?= |$)")
_CLOSED = re.compile(f"^(?>(?:(?:{_LEAVING}|{_any('|'.join((_POLITE.pattern, _BYE_WORDS)))})(?: |$))+)$")
_CLOSED_OKAY = re.compile(f"^(?>(?:(?:{_LEAVING}|{_ALL}|{_any('|'.join((_POLITE.pattern, _BYE_WORDS, _OKAY_WORDS, _YES_WORDS)))})(?: |$))+)$")
_CLOSED_NO = re.compile(f"^(?>(?:(?:{_LEAVING}|{_ALL}|{_any('|'.join((_POLITE.pattern, _BYE_WORDS, _OKAY_WORDS, _NO_MORE)))})(?: |$))+)$")
_ANYTHING_ELSE = re.compile(nfc(r"\b(?:any ?thing|something) (?:else|more)\b|ఇంకేమైనా|ఇంకా\s*ఏమైనా|ఇంకేమన్నా|ఇంకేదైనా|వేరే\s*ఏమైనా|और कुछ|कुछ और|ಇನ್ನೇನಾದ|ಇನ್ನೇನು ಬೇಕ|ಬೇರೆ\s*ಏನಾದ|ಮತ್ತೇನಾದ"), re.IGNORECASE)
# the questions that keep a yes are about goods. "How much delay is okay?", "कितने लोग ला सकते हैं?", "Do you have parking?" and "ఫీజు ఎంత తేవాలి?" say that they come after all (27 Dec 2026, second review). So: a real word for a
# price (never "fee"), and nothing of the visit in it; or "how much / how many / do you have" with nothing but known words for goods, one at least
_PRICE = re.compile(nfc(r"\b(?:price|prices|cost|costs|rate|rates|discount|dhara|daam|bele)\b|ధర|రేటు|ఖరీదు|డిస్కౌంట్|(?<![\u0900-\u097f])(?:दाम|कीमत|क़ीमत|रेट|डिस्काउंट)|ಬೆಲೆ|ರೇಟ್|ಡಿಸ್ಕೌಂಟ್"), re.IGNORECASE)
_GOODS = _any("|".join((" ".join(matcher._COLOUR_WORDS.values()).replace(" ", "|"), "|".join(matcher.COLOURS), "|".join(matcher._COLOUR_WORDS),
    "saree|sarees|sari|saris|silk|cotton|pattu|pure|linen|dress|dresses|shirt|shirts|suit|suits|blouse|blouses|lehenga|kurta|kurti|dupatta|cloth|fabric|jewellery|necklace|ring|rings|chain|earrings|bangles|cake|cakes|sweets|laddu|biryani|pizza|book|books|phone|phones|mobile|mobiles|charger|cover|laptop|tv|fridge|sofa|table|tables|chair|chairs|bed|beds|tile|tiles|paint|cement"
    "|sneakers|shoes|sandals|bag|bags|toy|toys|flowers|plants|medicine|medicines|cycle|cycles|bike|bikes|car|cars|tyre|tyres|design|designs|model|models|size|sizes|colour|colours|color|colors"
    "|చీర|చీరలు|పట్టు|కాటన్|డ్రెస్|డ్రెస్సులు|చొక్కా|షర్ట్|బ్లౌజ్|లెహంగా|కుర్తా|నెక్లెస్|గాజులు|కేక్|స్వీట్స్|లడ్డు|బిర్యానీ|పుస్తకం|పుస్తకాలు|సోఫా|టేబుల్|కుర్చీ|టైల్స్|డిజైన్|డిజైన్లు|మోడల్|మోడల్స్|కలర్|కలర్స్|రంగులు"
    "|साड़ी|साड़ियाँ|साड़ियां|सिल्क|कॉटन|रेशमी|सूट|ड्रेस|शर्ट|ब्लाउज|लहंगा|कुर्ता|कुर्ती|हार|अंगूठी|चूड़ी|केक|मिठाई|लड्डू|बिरयानी|किताब|किताबें|सोफा|टेबल|कुर्सी|टाइल|टाइल्स|डिज़ाइन|डिजाइन|मॉडल|कलर|रंग"
    "|ಸೀರೆ|ಸೀರೆಗಳು|ರೇಷ್ಮೆ|ಕಾಟನ್|ಡ್ರೆಸ್|ಶರ್ಟ್|ಬ್ಲೌಸ್|ಲೆಹೆಂಗಾ|ಬಳೆ|ಸರ|ಕೇಕ್|ಸ್ವೀಟ್ಸ್|ಲಡ್ಡು|ಬಿರಿಯಾನಿ|ಪುಸ್ತಕ|ಪುಸ್ತಕಗಳು|ಸೋಫಾ|ಟೇಬಲ್|ಕುರ್ಚಿ|ಟೈಲ್ಸ್|ಡಿಸೈನ್|ಮಾಡೆಲ್|ಕಲರ್|ಬಣ್ಣ")))
_ASK_GOODS = re.compile("(?:^| )(?:" + _any("how much|how many|do you have|do you sell|do you make|enta|kitna|kitne ki|kitne ka|kitni|eshtu|ఎంత|ఎంతండి|ఎంతండీ|ఉన్నాయా|ఉందా|कितने की|कितने का|कितना|कितनी|कितने|है क्या|हैं क्या|मिलेगी|मिलेगा|ಎಷ್ಟು|ಇದಾವಾ|ಇದಿಯಾ|ಇದೆಯಾ|ಇವೆಯಾ") + ")(?= |$)")
_BESIDE_GOODS = _any(_POLITE.pattern + "|the|a|an|one|is|are|for|of|in|do|does|you|your|have|any|and|also|pure|new|okay|ok|cost|costs|per|piece|ki|ka|hai|hain|kya|అండి|అండీ|ఒక|కలర్|మీ దగ్గర|జీ|है|हैं|क्या|की|का|वाली|वाला|जी|एक|आपके पास|ರೀ|ಒಂದು|ಕಲರ್")
_ONLY_GOODS = re.compile(f"^(?>(?:(?:{_ASK_GOODS.pattern.removeprefix('(?:^| )').removesuffix('(?= |$)')}|{_GOODS}|{_BESIDE_GOODS}) )+)$")
_A_THING = re.compile(f"(?:^| ){_GOODS}(?= |$)")


def _of_goods(question: str) -> bool:
    """Is this question only about something to buy?"""
    plain = _plain(question)
    if _PRICE.search(question):
        return True   # (what makes it a question about the visit is looked for by the caller)
    return _ASK_GOODS.search(plain) is not None and _A_THING.search(plain) is not None and _ONLY_GOODS.match(plain + " ") is not None


# a question of theirs with one of these may be about the visit, or they did not follow us: a person asks. On purpose far too wide
_ABOUT_IT = re.compile(nfc(
    r"\b(?:i|we|me|us|free|place|space|room|chance|possible|available|anyway|long|it|this|that|them|one|other|another|same|again|still|back|undo|undone|instead|stop|leave|keep|kept|stay|hold|wait|sorry|pardon|sure|serious\w*|really|mean\w*|understand|understood|hear|heard|say|said|told|tell|did|done|do that|already|late|why|book\w*|slot|visit\w*|appointment\w*|confirm\w*"
    r"|come|comes|coming|came|there|time|times|timings?|o'?clock|day|days|date|week|month|today|tomorrow|tonight|morning|evening|afternoon|noon|night|hours?|open|close|closed|am|pm|\d+|my|mine|happen\w*|mistake|wrong|remind\w*|if|or|but"
    r"|late|delay\w*|minutes?|mins?|reach\w*|arriv\w*|bring\w*|people|persons?|members?|kids?|children|family|friends?|far|near|distance|kms?|kilomet\w*|park\w*|fees?|charges?|deposit|advance|address|location|map|route|way|bus|auto|cab|taxi|entry|entrance|show|showing|see|look|looking|try|trying|token|queue|consult\w*|lunch|carry|wear"
    r"|dooram|parkingu?|mandi|late ga|log|door|der|minat|janaru|doora|hottu|vast\w*|ravali|raavali|aana|aaun\w*|aayen\w*|bart\w*|barbeku|roju|taim|samay|din|dina|kal|repu|nale|adi|adhi|woh?|adu|malli|phir|fir|matte)\b"
    r"|విజిట్|అపాయింట్|బుక్|స్లాట్|కన్ఫర్మ్|వస్త|వచ్చ|రావ|రాల|రాక|టైమ్|టైం|సమయ|గంట|రోజు|వార|తేదీ|డేట్|రేపు|ఎల్లుండి|ఈరోజు|ఇవాళ|ఉదయ|సాయంత్ర|రాత్రి|మధ్యాహ్న|ఎప్పుడు|అది|దాన్ని|ఇది|ఇంకో|ఇంకొక|వేరే|మళ్ళీ|మళ్లీ|ఉంచ|ఉండన|ఆప|ఆగ|ఎందుకు|ఏమన్న|అన్నా|చెప్ప|అయిప|నాది|నా |పొరప|తప్పు|సేపు|ఖాళీ|లేట్|ఆలస్య|నిమిష|చేరు|తేవ|తీసుకు|తెచ్చ|మంది|పిల్లల|ఫ్యామిలీ|దూరం|పార్కింగ్|ఫీజు|ఛార్జ్|అడ్రస్|లొకేషన్|దారి|బస్|ఆటో|చూప|చూడ|చూస|టోకెన్|సీటు|ఛాన్స్|అవకాశ|మేము|మమ్మ"
    r"|विज़िट|विजिट|अपॉइ|बुक|स्लॉट|कन्फ|आऊ|आएँ|आएं|आना|आ रह|आ जा|आ सक|टाइम|समय|बजे|दिन|वार|तारीख|डेट|कल|परसों|आज|सुबह|शाम|रात|दोपहर|कब|वो|वह|उसे|ये|यह|इसे|दूसर|और |फिर|वापस|रख|रहन|रुक|क्यों|कहा |बोला|बोले|हो गय|मेर|गलत|ग़लत|लेट|मिनट|पहुँच|पहुंच|लोग|ला सक|लाना|लाऊ|लाएँ|लाएं|लेकर|बच्च|परिवार|दूर|पास में|पार्किंग|फीस|फ़ीस|चार्ज|पता |एड्रेस|लोकेशन|रास्त|बस |ऑटो|दिखा|देख|टोकन|चलेगा|देर|खाली|जगह|मौका|हम|मुझ"
    r"|ವಿಸಿಟ್|ಅಪಾಯಿಂಟ್|ಬುಕ್|ಸ್ಲಾಟ್|ಕನ್ಫರ್ಮ್|ಬರ್ತ|ಬರ|ಟೈಮ್|ಟೈಂ|ಸಮಯ|ಗಂಟೆ|ದಿನ|ವಾರ|ತಾರೀಖ|ಡೇಟ್|ನಾಳೆ|ನಾಡಿದ್ದು|ಇವತ್ತು|ಬೆಳಿಗ್ಗೆ|ಸಂಜೆ|ರಾತ್ರಿ|ಮಧ್ಯಾಹ್ನ|ಯಾವಾಗ|ಅದು|ಅದನ್ನ|ಇದು|ಇನ್ನೊಂದು|ಬೇರೆ|ಮತ್ತೆ|ಇರಲಿ|ಬಿಡಿ|ನಿಲ್ಲಿ|ಯಾಕೆ|ಏನಂದ್ರಿ|ಹೇಳಿದ|ಆಯ್ತಾ|ನನ್ನ|ತಪ್ಪು|ಲೇಟ್|ತಡ|ನಿಮಿಷ|ತಲುಪ|ತರ|ಜನ|ಮಕ್ಕಳ|ದೂರ|ಪಾರ್ಕಿಂಗ್|ಫೀಸ್|ಚಾರ್ಜ್|ವಿಳಾಸ|ಅಡ್ರೆಸ್|ಲೊಕೇಶನ್|ದಾರಿ|ಬಸ್|ಆಟೋ|ತೋರಿಸ|ನೋಡ|ಟೋಕನ್|ಹೊತ್ತು|ಖಾಲಿ|ಜಾಗ|ಅವಕಾಶ|ನಾವು|ನಾನು"), re.IGNORECASE)
# ... and a line of ours with one of these speaks of the visit
_OURS_ABOUT_IT = re.compile(_ABOUT_IT.pattern.replace("i|we|me|us|free|place|space|room|chance|possible|available|anyway|long|it|this|that|them|one|other|another|same|again|still|", "").replace("|there|", "|").replace("|my|mine|", "|").replace("|if|or|but", "") + nfc(r"|\b(?:see you|team|note[ds]?)\b|టీమ్|నోట్|टीम|नोट|ಟೀಮ್|ನೋಟ್"), re.IGNORECASE)


def _has_cancel(text: str) -> bool:
    return visit_intent._HAS_CANCEL.search(_plain(text)) is not None


_TITLES = re.compile(f"(?:^|(?<= )){_any(_POLITE.pattern)}(?= |$)")
_FIRST_OKAY = re.compile(f"^(?:{_any(_OKAY_WORDS)} )+")


def _bare(text: str) -> str:
    """A sentence of ours as it is compared: small letters, no punctuation, no titles (the voice's guards may take one out), no "okay," before it."""
    return _FIRST_OKAY.sub("", " ".join(_TITLES.sub(" ", _plain(text)).split()) + " ").strip()


_NEW_TIME = "\u241f"
_SPLIT = re.compile(r"<[^>]*>")


def _ends(template: str, old: str = "") -> tuple[str, str]:
    head, _, tail = _SPLIT.sub(_NEW_TIME, template.replace("{old}", old), count=1).partition(_NEW_TIME)
    return _bare(head), " ".join(_TITLES.sub(" ", _plain(tail)).split())


def _new_time(words: str, free: Sequence[datetime], today: date) -> datetime | None:
    """What stands where the new time belongs: one day and one time, nothing beside them, and it is one free time."""
    when = said(words, today)
    if when.clash or len(when.days) != 1 or len(when.times) != 1 or _without_times(words, today):
        return None
    hits = [f for f in free if _day_minute(f)[0] in when.days[0] and _day_minute(f)[1] in when.times[0]]
    return hits[0] if len(hits) == 1 else None


_BETWEEN = re.compile(f"(?:^|(?<= )){_any('at|on|the|of|in|to|for|కి|కు|న|లో|को|के|में|पर|ಗೆ|ಕ್ಕೆ|ನ')}(?= |$)")


def _without_times(words: str, today: date) -> str:
    """The words that are left when the days and times are taken out."""
    rest = hours_guard._no_dates(nfc(words), today)
    for t in reversed(clock_words.read(rest)):
        rest = rest[: t.start] + " " + rest[t.end:]
    for rx in (hours_guard._DAY, hours_guard._IS_TODAY, hours_guard._IS_TOMORROW, hours_guard._IS_DAY_AFTER):
        rest = rx.sub(" ", rest)
    return " ".join(_BETWEEN.sub(" ", _plain(rest)).split())


@dataclass(frozen=True)
class _Question:
    wish: Wish
    visit: Visit
    to: datetime | None = None


def _sentence(raw: str, visits: Sequence[Visit], free: Sequence[datetime], today: date) -> _Question | None:
    """Is this one sentence our ready question about one of these visits? Compared with the sentences rules() gave the model, in every language of the call."""
    found: list[_Question] = []
    text = _bare(raw)
    for language in ASK_CANCEL:
        for v in visits:
            old = spoken(v.at, language, today)
            if text == _bare(ASK_CANCEL[language].format(old=old)):
                found.append(_Question("cancel", v))
            head, tail = _ends(ASK_MOVE[language], old)
            if text.startswith(head + " ") and (not tail or text.endswith(" " + tail)):
                # the words between them are read as they were said (_plain has no ":" of "4:30")
                to = _new_time(_between(raw, ASK_MOVE[language].replace("{old}", old)), free, today)
                if to is not None and to != v.at and not any(o.at == to for o in visits):
                    found.append(_Question("move", v, to))
    if not found:
        found = _same_sentence(raw, visits, free, today)
    return found[0] if len(set(found)) == 1 else None


# "no problem": before our question, or as a sentence of its own, it says nothing about the visit
_NO_PROBLEM = re.compile(nfc(r"\b(?:no problem|no problems|no worries|not a problem|no issues?)\b|పర్లేదు|పర్వాలేదు|పర్వా\s*లేదు|ఫర్వాలేదు|कोई बात नहीं|कोई दिक्कत नहीं|ಪರವಾಗಿಲ್ಲ|ಪರ್ವಾಗಿಲ್ಲ"), re.IGNORECASE)
_WHEN = "\u241e"
# one way to write what is the same word in our own sentence
_SAME = tuple((re.compile(rx), to) for rx, to in (
    (r"(?:(?<![^\s])|(?<=^))" + visit_intent._CANCEL + r"(?=\s|$)", "cancel"), (_plain("చెయ్యమంటారా"), _plain("చేయమంటారా")), ("\u0901", "\u0902"), (_plain("ಮಾಡಲಾ"), _plain("ಮಾಡ್ಲಾ")), (_plain("ಬದಲಾಯಿಸಲಾ"), _plain("ಬದಲಾಯಿಸ್ಲಾ")),
    (rf"(?<= )(?:at|on|the) (?={_WHEN})", ""), (rf"{_WHEN}(?: ?(?:{_any('at|on|the|in|కి|కు|కే|ki|ku|ಗೆ|ಕ್ಕೆ|बजे')} ?)*{_WHEN})*(?: {_any('కి|కు|ki|ku|ಗೆ|ಕ್ಕೆ')}(?= |$))?", _WHEN)))


def _canon(text: str, today: date) -> str:
    """A sentence of ours with every day and time as one sign and the words that have two spellings in one: only to compare it with the ready one. Which day and which time it is, is looked at apart from this."""
    text = _NO_PROBLEM.sub(" ", nfc(text), count=1) if _NO_PROBLEM.match(text.strip()) else nfc(text)
    for a, b, _ in sorted(clock_words.dates(text, today), reverse=True):
        text = text[:a] + f" {_WHEN} " + text[b:]
    for t in reversed(clock_words.read(text)):
        text = text[: t.start] + f" {_WHEN} " + text[t.end:]
    for rx in (hours_guard._DAY, hours_guard._IS_TODAY, hours_guard._IS_TOMORROW, hours_guard._IS_DAY_AFTER):
        text = rx.sub(f" {_WHEN} ", text)
    words = f" {_FIRST_OKAY.sub('', ' '.join(_TITLES.sub(' ', ' '.join(_WHEN if w == _WHEN else _plain(w) for w in text.split())).split()) + ' ').strip()} "
    for same, to in _SAME:
        words = same.sub(to, words)
    return " ".join(words.split())


def _same_sentence(raw: str, visits: Sequence[Visit], free: Sequence[datetime], today: date) -> list[_Question]:
    """Our ready question with its days and times said in another way ("11 AM", "11 గంటలకి") or a word in its other spelling: every other word, the day, the time and the order of the two must be the same. A day that could be two is none."""
    canon, when = _canon(raw, today), said(raw, today)
    if when.clash or any(len(d) != 1 for d in when.days) or len(when.days) != len(when.times) or len(when.days) not in (1, 2):
        return []
    out = []
    for language in ASK_CANCEL:
        for v in visits:
            day, minute = _day_minute(v.at)
            if day not in when.days[0] or minute not in when.times[0]:
                continue
            old = spoken(v.at, language, today)
            if len(when.days) == 1:
                if canon == _canon(ASK_CANCEL[language].format(old=old), today):
                    out.append(_Question("cancel", v))
            elif canon == _canon(_SPLIT.sub(old, ASK_MOVE[language].replace("{old}", old)), today):
                hits = [f for f in free if _day_minute(f)[0] in when.days[1] and _day_minute(f)[1] in when.times[1]]
                if len(hits) == 1 and hits[0] != v.at and not any(o.at == hits[0] for o in visits):
                    out.append(_Question("move", v, hits[0]))
    return out


def _between(raw: str, template: str) -> str:
    """The new day and time in a sentence made from `template`, with its figures as they were written; empty when it cannot be cut out cleanly."""
    words = [(w, n) for w in nfc(raw).split() if (n := len(_TITLES.sub(" ", _plain(w)).split()))]   # (each with how many words it is once compared: "4:30" is two)
    total = sum(n for _, n in words)
    head, tail = (len(part.split()) for part in _ends(template))
    start, end = total - len(_bare(raw).split()) + head, total - tail
    out, at = [], 0
    for w, n in words:
        if at < start < at + n or at < end < at + n:
            return ""
        if start <= at and at + n <= end:
            out.append(w)
        at += n
    return " ".join(out)


def question(line: str, visits: Sequence[Visit], free: Sequence[datetime], today: date) -> _Question | None:
    """The ready question this turn of ours ends on. Whatever stands before it may not speak of the visit in another way, nor ask something."""
    sentences = closing._sentences(line)
    asked = _sentence(sentences[-1], visits, free, today) if sentences and "?" in sentences[-1] else None
    if asked is None:
        return None
    for before in sentences[:-1]:
        before = _NO_PROBLEM.sub(" ", nfc(before))
        if "?" in before or _has_cancel(before) or _NO.search(nfc(before)) or _KEEP.search(nfc(before)) or re.search(r"\b(?:or|if|unless|but|keep|stay\w*|confirm\w*)\b|లేదా|(?<![\u0900-\u097f])(?:अगर|या)(?![\u0900-\u097f])|ಅಥವಾ", nfc(before), re.IGNORECASE):
            return None
        when = said(before, today)
        if not when.only(asked.visit.at) and not (asked.to is not None and when.only(asked.to)):
            return None
    return asked


def answered(text: str, wish: Wish, twice: bool = False) -> str:
    """The caller's whole answer to our ready question: "yes", "okay" (never enough the first time), "no", or "other". `twice`: we have asked the same just before."""
    if "?" in text or "？" in text or len(text) > LONG:
        return "other"
    plain = _plain(text) + " "
    if _PLAIN_YES[wish].match(plain):
        return "yes"
    if _SECOND_YES[wish].match(plain):
        return "yes" if twice else "okay"
    words = nfc(text)
    if (_NO.search(words) or _KEEP.search(words)) and not _UNSURE.search(words) and not _ANY_YES.search(plain) and wishes(re.sub(r"^\W*(?:(?:no|nope|లేదు|కాదు|नहीं|ಇಲ್ಲ|ಅಲ್ಲ)\W+)+", "", words, flags=re.IGNORECASE)) is None and _MOVE_WORD.search(words) is None:
        return "no"
    return "other"


_CLAUSE = re.compile(nfc(r"[.!?।,;\n]+|\b(?:and|then)\b|మరియు|(?<![\u0900-\u097f])और(?![\u0900-\u097f])|ಮತ್ತು"), re.IGNORECASE)


def wishes(text: str) -> Wish | None:
    """Does the caller say that they want to cancel or move the visit? Only to know that something stays open: nothing is changed by it."""
    text = _NO_CALLS.sub(" . ", nfc(text))
    found: Wish | None = None
    for clause in [text, *_CLAUSE.split(text)]:
        found = found or _wish_of(clause)
    return found


def _wish_of(text: str) -> Wish | None:
    if _OF_THINGS.search(text) or "?" in text and not re.search(r"\bcan\b|చేయగల|చేస్తారా|सकते|ಮಾಡ್ತೀರಾ", text):
        return None
    read = visit_intent.read(text)
    if read in ("cancel", "not_wanted"):
        return "cancel"
    if read == "move":
        return "move"
    if _has_cancel(text) and not visit_intent._NEGATION.search(_plain(text)) and not _NO.search(text):
        return "cancel"
    return None


def _harmless(text: str, ours: str) -> bool:
    """The caller's line after a yes: thanks, goodbye, "no" to "anything else?", or a question about a price or a thing. Everything else may be a changed mind."""
    if len(text) > LONG:
        return False
    questions = [s for s in closing._sentences(ours) if "?" in s]
    more = len(questions) == 1 and _ANYTHING_ELSE.search(nfc(questions[0])) is not None and not _OURS_ABOUT_IT.search(_ANYTHING_ELSE.sub(" ", nfc(questions[0])))
    if _NO_TWICE.search(_plain(text)):
        return False
    closed = _CLOSED_NO if more else _CLOSED if questions else _CLOSED_OKAY
    if closed.match(_plain(text) + " ") or not _plain(text):
        return "?" not in text
    for part in re.findall(r"[^.!?।\n]+[.!?।\n]*", nfc(text)):
        plain = _plain(part)
        if not plain or "?" not in part and closed.match(plain + " "):
            continue
        if not _of_goods(part):
            return False
        if len(plain.split()) < 2 or _ABOUT_IT.search(part) or _NO.search(part) or _KEEP.search(part) or _UNSURE.search(part) or _MOVE_WORD.search(part) or _has_cancel(part) or hours_guard._DAY.search(part) or clock_words.read(part):
            return False
    return True


_OUR_BYES = frozenset(_bare(s) for line in (*persona.CALL_BYE.values(), *persona.CALL_BYE_QUIET.values()) for s in closing._sentences(line))


def _said_so(sentence: str, change: Change, by_hand: bool, free: Sequence[datetime], today: date) -> bool:
    """Our own ready line about this change."""
    text = _bare(sentence)
    if by_hand and any(text in {_bare(s) for s in closing._sentences(line)} for line in BY_HAND.values()):
        return True
    if change.wish == "cancel":
        return any(text == _bare(line) for line in WILL_CANCEL.values())
    for line in WILL_MOVE.values():
        head, tail = _ends(line)
        if text.startswith(head) and text.endswith(tail) and _new_time(_between(sentence, line), [*free, change.to] if change.to is not None and change.to not in free else free, today) == change.to:
            return True
    return False


def _ours_harmless(text: str, change: Change, by_hand: bool, free: Sequence[datetime], today: date) -> bool:
    """A line of ours after their yes: the ready one, "anything else?", or something that is not about a visit, a day or a change."""
    for s in closing._sentences(text):
        if _said_so(s, change, by_hand, free, today) or _bare(s) in _OUR_BYES or _CLOSED_OKAY.match(_plain(s) + " "):
            continue
        rest = _ANYTHING_ELSE.sub(" ", nfc(s))
        when = said(rest, today)
        if _OURS_ABOUT_IT.search(rest) or _has_cancel(rest) or _MOVE_WORD.search(rest) or _KEEP.search(rest) or when.days or when.times:
            return False
    return True


@dataclass
class Read:
    """What a whole call says about the caller's visits."""

    changes: list[Change] = field(default_factory=list)
    open: Wish | None = None      # wished, and never answered clearly
    refused: bool = False         # asked, and they said no
    asked: bool = False           # one of our ready questions was said in this call
    now: str = ""                 # the caller's last line answered a ready question: "yes", "okay", "no", "other"
    last: Change | None = None    # ... and what it was about


def read(transcript: Sequence[dict[str, Any]], visits: Sequence[Visit], free: Sequence[datetime], today: date, by_hand: bool = False) -> Read:
    turns: list[tuple[bool, str]] = []   # (the caller, their words): lines of one side that follow each other are one
    for t in transcript:
        who, text = t.get("who"), str(t.get("text") or "").strip()
        if who in ("caller", "assistant") and text:
            if turns and turns[-1][0] == (who == "caller"):
                turns[-1] = (turns[-1][0], f"{turns[-1][1]} {text}")
            else:
                turns.append((who == "caller", text))
    agreed: dict[uuid.UUID, Change] = {}
    out = Read()
    pending: _Question | None = None
    before: _Question | None = None   # the ready question before, when all they said to it was "okay"
    waiting: Wish | None = None
    ours = ""

    def doubt() -> None:
        for key, change in agreed.items():
            agreed[key] = replace(change, clear=False)

    for caller, text in turns:
        if not caller:
            ours, pending = text, question(text, visits, free, today)
            if pending is not None:
                out.asked = True
                if pending.visit.id in agreed:   # the same visit once more: the older yes counts no longer, the answer to this one does
                    agreed[pending.visit.id] = replace(agreed[pending.visit.id], clear=False)
                continue
            for key, change in list(agreed.items()):
                if not _ours_harmless(text, change, by_hand, free, today):
                    agreed[key] = replace(change, clear=False)
            if "?" in text and (_has_cancel(text) or waiting is None and _MOVE_WORD.search(nfc(text))) and (_VISIT_WORD.search(_plain(text)) or said(text, today).days):
                waiting = "cancel" if _has_cancel(text) else "move"   # asked in other words: whatever they answer is for a person
            continue
        out.now, out.last = "", None
        now = wishes(text)
        if pending is not None:
            about, pending = pending, None
            answer = answered(text, about.wish, about == before)
            change = Change(about.visit, about.wish, about.to)
            out.now, out.last = answer, change
            before = about if answer == "okay" else None
            if answer == "yes":
                agreed[about.visit.id] = change
                waiting, out.refused = None, False
                continue
            doubt()
            if answer == "no":
                if about.visit.id in agreed and agreed[about.visit.id].wish == about.wish:
                    del agreed[about.visit.id]
                waiting, out.refused = None, True
            else:
                waiting, out.refused = now or about.wish, False
            continue
        before = None
        if not _harmless(text, ours):
            doubt()
        if now is None and _MOVE_WORD.search(nfc(text)) and not _NO.search(nfc(text)) and not _OF_THINGS.search(nfc(text)):
            when = said(text, today)
            now = "move" if when.days or when.times else None   # "Tuesday instead"
        if now is not None:
            waiting, out.refused = now, False
        elif waiting is not None and _KEEP.search(nfc(text)):
            waiting, out.refused = None, True
    out.changes = list(agreed.values())
    out.open = waiting if not out.changes else None
    return out


_VISIT_WORD = re.compile(visit_intent._VISIT)


# ---- 4. one call --------------------------------------------------------------------------------------------------------------------------------------
def _instant(raw: object) -> datetime | None:
    try:
        at = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    return at if at.tzinfo is not None else None


# a change in other words than visit_intent knows. Not a day alone ("are you open on Monday?")
_OPENS = re.compile(r"\b(?:chang(?:e|ing) (?:it|that|the|my|to)|mov(?:e|ing) (?:it|that|the|my|to)|shift (?:it|that|the|my|to)|(?:can'?t|cannot|won'?t|not able to) (?:make|come)|another day|some other day|marchu\w*|marchand\w*|badal\w*|kudara\w*|ravadam|aa pa+u?ng[ia]|agalla|barokk?e)\b"
                    r"|మార్చ|మారుస్త|వేరే రోజ|बदल|किसी और दिन|दूसरे दिन|ಬದಲ|ಬೇರೆ ದಿನ|ಬರಲ್ಲ|(?:ಬರೋಕೆ|ಬರಕ್ಕೆ|ಬರಲು) ಆಗ|రాలే|రావడం కుద|नहीं आ", re.IGNORECASE)


class VisitChanges:
    """One incoming call. `store` is the phone server's database door (InboundStore: caller_visits, change_visit, close_visit_ask)."""

    def __init__(self, store: Any, tenant_id: uuid.UUID, phone: str) -> None:
        self._store, self._tenant, self._phone = store, tenant_id, phone
        self._learned: Callable[[Sequence[datetime]], None] | None = None
        self.visits: tuple[Visit, ...] = ()
        self.may = False
        self.other = False        # somebody else speaks, or two people share the number: nothing is told and nothing is changed by itself
        self.name: str | None = None
        self.no_booking = False   # the time agreed on this call must not be booked as a second visit
        self.seen = caller_memory.Lines()
        self.today: Callable[[], date] = lambda: datetime.now(IST).date()
        self.spoken_of = False    # the caller spoke of coming, a day or a change: before that the assistant knows of no visit
        self.free: tuple[datetime, ...] = ()   # the free times the model was given
        self.doubted = False      # the second recogniser heard a no where the first one wrote a yes
        self._reading: asyncio.Future[Any] | None = None

    # ---- before and during the call
    def begin(self) -> None:
        self._reading = asyncio.ensure_future(asyncio.to_thread(self._store.caller_visits, self._tenant, self._phone))
        self._reading.add_done_callback(self._came)

    async def loaded(self, seconds: float = READ_S) -> None:
        """Waits at most this long; a later answer is used from the next turn on."""
        if self._reading is not None:
            await asyncio.wait({self._reading}, timeout=seconds)

    def _came(self, done: asyncio.Future[Any]) -> None:
        if done.cancelled():
            return
        if done.exception() is not None:
            log.warning("visit_change not_read why=%s", done.exception().__class__.__name__)
            return
        self._take(done.result())
        log.info("visit_change visits=%d asked=%d one=%s may=%s", sum(not v.asked for v in self.visits), sum(v.asked for v in self.visits), "no" if self.other else "yes", "yes" if self.may else "no")
        self._tell()

    def free_times(self, slots: Sequence[str]) -> None:
        self.free = tuple(s for s in map(_instant, slots) if s is not None)

    def tells(self, learned: Callable[[Sequence[datetime]], None] | None) -> None:
        """Who else has to know the times of these visits: the guard that lets no wrong hour be spoken."""
        self._learned = learned
        self._tell()

    def _tell(self) -> None:
        if self._learned is not None and self.visits and not self.other:
            self._learned([v.at for v in self.visits])

    def _take(self, raw: object) -> None:
        if not isinstance(raw, dict):
            return
        found: list[Visit] = []
        for asked, key in ((False, "visits"), (True, "asked")):
            rows = raw.get(key)
            for row in rows if isinstance(rows, list) else []:
                at = _instant(row.get("at")) if isinstance(row, dict) else None
                if at is None or any(v.at == at for v in found):
                    continue
                try:
                    found.append(Visit(uuid.UUID(str(row.get("id"))), at, asked, row.get("status") == "confirmed"))
                except ValueError:
                    continue
                if asked and self.name is None:
                    self.name = caller_memory.clean_name(row.get("name"))
        self.visits = tuple(sorted(found, key=lambda v: v.at))
        self.may = raw.get("may") is True
        self.name = caller_memory.clean_name(raw.get("name")) or self.name
        self.other = self.other or raw.get("one") is not True

    def _look(self, heard: Sequence[str], ours: str) -> None:
        for text, before in self.seen.pairs(heard, ours):
            if not self.other and caller_memory.somebody_else(text, self.name, before):
                self.other = True
                log.info("visit_change somebody_else=yes")
            self.spoken_of = self.spoken_of or caller_memory.of_a_visit(text) or _OPENS.search(nfc(text)) is not None or wishes(text) is not None

    def for_turn(self, system: str, heard: Sequence[str], ours: str, language: str) -> str:
        """The instructions for the turn that is about to be answered. Without a visit of this number, or before the caller speaks of coming, a day or a change: the same text as before."""
        if not self.visits:   # (a late answer: the lines before it are looked at then)
            return system
        self._look(heard, ours)
        if not self.spoken_of:
            return system
        today = self.today()
        if self.other:
            block = WHOSE
        else:
            found = self._so_far(heard, ours, today)
            if any(_NO.search(nfc(h)) or _KEEP.search(nfc(h)) for h in heard[1:]) and (found.now == "yes" or any(c.clear for c in found.changes)):
                self.doubted = True   # (one ear heard a no: a person asks)
                log.info("visit_change two_ways=yes")
            now = state(replace(found, now="", changes=[replace(c, clear=False) for c in found.changes]) if self.doubted else found, self.may, language, today)
            block = rules(self.visits, self.may, language, today) + (f"\n{now}" if now else "")
        return system.replace(caller_memory.MOVING, "") + "\n\n" + block

    def _so_far(self, heard: Sequence[str], ours: str, today: date) -> Read:
        """The talk up to the caller's words that are answered now."""
        lines = [dict(t) for t in self.seen.lines()]
        if heard and heard[0]:
            last = next((str(t.get("text") or "") for t in reversed(lines)), "")
            if not lines and ours:
                lines.append({"who": "assistant", "text": ours})
            if _plain(last) != _plain(heard[0]) or lines[-1].get("who") != "caller":
                lines.append({"who": "caller", "text": heard[0]})
        return read(lines, self.visits, self.free, today, not self.may)

    def before_goodbye(self, language: str, text: str = "") -> str:
        """What the code says before the call's goodbye: we asked the ready question and it is not settled, so the caller hears that a person will confirm. Empty else, and when they have just heard it."""
        if self.other or not self.visits:
            return ""
        try:
            found = self._so_far([text] if text else [], "", self.today())
            line = UNCLEAR.get(language, UNCLEAR["en"])
            told = [str(t.get("text") or "") for t in self.seen.lines() if t.get("who") == "assistant"][-1:]
            known = {_bare(s) for x in (*UNCLEAR.values(), *BY_HAND.values()) for s in closing._sentences(x)}
            if not found.asked or not (found.open is not None or any(self.doubted or not c.clear for c in found.changes)) or any(_bare(s) in known for t in told for s in closing._sentences(t)):
                return ""
            return line
        except Exception as exc:  # noqa: BLE001 - a goodbye never fails for this
            log.warning("visit_change no_goodbye_line why=%s", exc.__class__.__name__)
            return ""

    # ---- after the call
    async def settle(self, result: Any, call_id: uuid.UUID, language: str, slots: Sequence[str], today: date | None = None) -> None:
        """Moves, cancels or asks the team, and puts it in the call's record. Never raises: what could not be written stays on Today as a question to answer."""
        try:
            await self._settle(result, call_id, language if language in ASK_MOVE else "en", today or self.today(), [s for s in map(_instant, slots) if s is not None])
        except Exception as exc:  # noqa: BLE001 - only the class: the call's record is written all the same
            log.warning("visit_change not_settled why=%s", exc.__class__.__name__)
            if self.visits or result.captured.get("visit_at"):
                self.no_booking = True
                self._owe(result, "Spoke about a visit they already have: ask them")

    async def _settle(self, result: Any, call_id: uuid.UUID, language: str, today: date, free: Sequence[datetime]) -> None:
        if self._reading is not None and not self._reading.done():
            await self.loaded(SETTLE_S)
        told = self.visits   # what stood while they spoke
        fresh = True
        try:   # as it stands now: the team, or the chat, may have changed it
            self._take(await asyncio.wait_for(asyncio.to_thread(self._store.caller_visits, self._tenant, self._phone), SETTLE_S))
        except Exception as exc:  # noqa: BLE001
            fresh = False
            log.warning("visit_change not_read_again why=%s", exc.__class__.__name__)
        agreed_at = _instant(result.captured.get("visit_at"))
        if not self.visits and not told:
            self.no_booking = not fresh and agreed_at is not None   # nobody could say whether they have a visit already: a person books it
            return
        standing = self.visits or told   # (also after "do not call me again": a wish about the visit is another matter, and both are written)
        self.seen.again()   # the whole call once more: a line may have grown after its answer began
        self.seen.lines = lambda: result.transcript
        self._look([], "")
        found = read(result.transcript, standing, free, today, not self.may)
        if self.doubted:
            found.changes = [replace(c, clear=False) for c in found.changes]
        if self.other:
            self.no_booking = True
            self._of_somebody(result, found, standing, today)
            return
        if agreed_at is not None and any(v.at == agreed_at for v in standing) and not any(c.to == agreed_at for c in found.changes):
            self._forget_time(result)   # the visit they have already was only spoken of
            agreed_at = None
        changes = found.changes
        left = [v for v in standing if not any(c.visit.id == v.id and c.wish == "cancel" for c in changes)]
        if agreed_at is not None:
            mine = [c for c in changes if c.wish == "move"]
            if mine:
                changes = [replace(c, clear=False) if c.wish == "move" and c.to != agreed_at else c for c in changes]   # the summary heard another time than we repeated
            elif len(changes) == 1 and not left:   # cancelled, and another time agreed: that is a move
                changes = [Change(changes[0].visit, "move", agreed_at, clear=False)]
            elif len(left) == 1:
                changes = [*changes, Change(left[0], "move", agreed_at, clear=False)]
            else:   # which of their visits it replaces is not known: a person asks
                self.no_booking = True
                result.captured = {**result.captured, "visit_change": "which"}
        elif found.open is not None and not changes:
            if len(standing) == 1 or result.do_not_call:   # (nobody may call them to ask which one: each is on Today)
                changes = [Change(v, found.open, None, clear=False) for v in standing[:MOST]]
            else:
                self._owe(result, f"Wants to {found.open} a visit: ask which one")
        for change in changes:
            await self._apply(result, change, call_id, language)

    async def _apply(self, result: Any, change: Change, call_id: uuid.UUID, language: str) -> None:
        self.no_booking = self.no_booking or not (change.visit.asked and change.clear)   # (a wish nobody booked yet: the new time may be booked as a first visit)
        moved = change.wish == "move"
        try:
            if change.visit.asked:
                status = await self._replace_ask(result, change, call_id)
            else:
                got = await asyncio.wait_for(asyncio.to_thread(self._store.change_visit, self._tenant, call_id, self._phone, change.visit.id, change.wish, change.visit.at, change.to, language, change.clear), SETTLE_S)
                status = str(got.get("status"))
        except Exception as exc:  # noqa: BLE001 - only the class
            log.warning("visit_change not_written why=%s", exc.__class__.__name__)
            status = "failed"
        log.info("visit_change wish=%s clear=%s status=%s", change.wish, "yes" if change.clear else "no", re.sub(r"[^a-z_]", "", status)[:20])
        if change.visit.asked and moved and status in ("closed", "kept", "gone"):
            return   # (the new time is on Today as this call's own wish)
        words = {("done", True): "moved", ("done", False): "cancelled", ("open", True): "wants_to_move", ("open", False): "wants_to_cancel", ("closed", False): "cancelled"}.get((status, moved))
        self._forget_time(result)
        result.captured = {**result.captured, "visit_change": words or "not_changed", "visit_before": _written(change.visit.at)} | ({"visit_after": _written(change.to)} if change.to is not None else {})
        if result.category == "visit_booked" and not moved:
            result.category = None
        if words is None and status != "same":   # gone, or not written: a person looks at it
            self._owe(result, f"Wants to {change.wish} a visit: {_written(change.visit.at)}" + (f" -> {_written(change.to)}" if change.to is not None else ""))
        elif words is not None and result.owed.get("reason") in ("visit", "booking"):
            result.owed = {}   # it is done, or it waits on Today by itself

    async def _replace_ask(self, result: Any, change: Change, call_id: uuid.UUID) -> str:
        """Nobody has booked the older wish yet: the new one takes its place on Today. Not without a clear yes."""
        if change.to is None and (change.wish == "move" or not change.clear):
            return "failed"
        got = await asyncio.wait_for(asyncio.to_thread(self._store.close_visit_ask, self._tenant, call_id, self._phone, change.visit.id), SETTLE_S)
        if change.wish == "move":
            if change.to is not None and _instant(result.captured.get("visit_at")) is None:
                result.captured = {**result.captured, "visit_at": change.to.isoformat()}
            result.captured = {**result.captured, "visit_before": _written(change.visit.at)}
        return str(got.get("status"))

    def _of_somebody(self, result: Any, found: Read, standing: Sequence[Visit], today: date) -> None:
        """Another person speaks on this number. No visit is touched; a wish is for the team, in the caller's own words."""
        wish = found.open or next((c.wish for c in found.changes), None) or next((w for t in result.transcript if t.get("who") == "caller" and (w := wishes(str(t.get("text") or ""))) is not None), None)
        if wish is not None and not found.refused:
            self._owe(result, f"Wants to {wish} a visit, another person than the number is saved for: ask them")

    @staticmethod
    def _owe(result: Any, what: str) -> None:
        if not result.owed or result.owed.get("reason") in ("visit", "booking", "question"):
            result.owed = {"what": what, "reason": "visit"}
            result.owed_anyway = True

    @staticmethod
    def _forget_time(result: Any) -> None:
        result.captured = {k: v for k, v in result.captured.items() if k not in ("visit_at", "visit_day", "visit_time")}
        result.visit_wish = False


def _written(at: datetime) -> str:
    local = at.astimezone(IST)
    return f"{local:%a} {local.day} {local:%b}, {local:%H:%M}"


def begin(on: bool, store: Any, tenant_id: uuid.UUID, phone: str | None) -> VisitChanges | None:
    """None while CALL_VISIT_CHANGES is off, or for a caller whose number is hidden: nothing is asked and nothing changes."""
    if not on or phone is None:
        return None
    changes = VisitChanges(store, tenant_id, phone)
    changes.begin()
    return changes
