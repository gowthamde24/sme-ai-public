"""At a shop one simply walks into, which time to visit is asked at most twice (a simulated call of 24 Dec 2026: "noon or one o'clock?" three times to somebody who said "okay" and was not heard well). "Okay" to a choice chooses nothing, so
it is asked once more; after that the call lets it go. Whoever names or chooses a time, a day or a visit starts the count again, and a question with ONE time in it ("Sunday at four, shall I note it?") is a confirmation: never counted, never
replaced. A delivery, a call back or somebody coming to THEIR home is no visit. Every other business type is not touched. Pure functions and one stream filter; nothing is logged."""

# ruff: noqa: E501

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from datetime import datetime

from app.conversation import owner_note
from app.telephony import clock_words, closing, hours_guard
from app.telephony.clock_words import nfc
from app.telephony.shop_hours import IST

# te, hi and kn are DRAFTS for a native reader
LET_GO = {
    "en": "No problem, just come whenever suits you while we are open.",
    "te": "పర్వాలేదు అండీ, షాప్ తెరిచి ఉన్నప్పుడు మీకు వీలైనప్పుడు రండి.",
    "hi": "कोई बात नहीं जी, दुकान खुली हो तब अपनी सुविधा से आ जाइए।",
    "kn": "ಪರವಾಗಿಲ್ಲ ರೀ, ಅಂಗಡಿ ತೆರೆದಿದ್ದಾಗ ನಿಮಗೆ ಅನುಕೂಲ ಆದಾಗ ಬನ್ನಿ.",
}
MOST = 2


def _rx(text: str) -> re.Pattern[str]:
    return re.compile(nfc(text), re.IGNORECASE)


_COMES = _rx(r"\bvisit(?:ing)?\b|\bcom(?:e|ing)\b|\bdrop (?:in|by)\b|విజిట్|రావడ|రావాల|రావచ్చ|రాగల|వస్తారా|వస్తారు|వస్తే|विज़िट|विजिट|(?<![\u0900-\u097f])आ(?:ना|एंगे|एँगे|ने|इए|ओगे)|ವಿಸಿಟ್|ಬರ್ತೀರ|ಬರುತ್ತೀರ|ಬರಬೇಕು|ಬರಲು|ಬರೋ")
_SUITS = _rx(r"\bsuits?\b|\bconvenient\b|\bworks? for you\b|\bgood for you\b|బాగుంటుంది|వీలవు|వీలు|కుదురు|కుదిరి|ठीक रहे|सही रहे|सुविधा|ಸರಿ ಹೋಗ|ಅನುಕೂಲ")
_WHICH = _rx(r"\b(?:what|which) (?:time|day)\b|\bwhen\b|ఏ\s*(?:రోజు|టైమ్|టైం|time|సమయ)|ఎప్పుడు|ఎన్ని గంటల|(?:किस|कौन\s*सा|कौनसा) (?:दिन|समय|टाइम|वक्त)|(?<![\u0900-\u097f])कब(?![\u0900-\u097f])|कितने बजे|ಯಾವ (?:ದಿನ|ಸಮಯ|ಟೈಮ್)|ಯಾವಾಗ|ಎಷ್ಟು ಗಂಟೆ")
_OR = _rx(r"\bor\b|\bbetween\b|లేదా|లేక|మధ్య(?!ా)|के बीच|ಮಧ್ಯೆ|(?<![\u0900-\u097f])या(?![\u0900-\u097f])|ಅಥವಾ|ಇಲ್ಲಾ")
# not a visit to the shop: a call, a visit in the past, somebody of ours who goes to the caller
_ELSEWHERE = _rx(r"\bcall(?:s|ed|ing)?\b(?! at (?:our|the) (?:shop|store))|కాల్|ఫోన్|कॉल|फोन|फ़ोन|ಕಾಲ್|ಫೋನ್|\b(?:last|previous|earlier) (?:visit|time)\b|\bdid you\b|పోయినసారి|గతసారి|ఇంతకు ముందు|पिछली बार|आखिरी बार|ಕಳೆದ ಬಾರಿ|ಹಿಂದಿನ ಬಾರಿ|"
                 r"\b(?:we|he|she|they|someone|somebody|technician|mechanic|tailor|carpenter|our (?:man|men|person|people|team|staff|boy))\b[^,.?!]{0,25}\b(?:come|visit|drop|reach)|\b(?:come|visit)\b[^,.?!]{0,12}\b(?:your|my) (?:home|house|place|site)|"
                 r"\bmeasur|\binstall|\brepair|\bpick[\s-]?up\b|కొలత|మీ ఇంటి|మా ఇంటి|రిపేర్|ఇన్‌?స్టా|(?:మేము|మేం|మా వాళ్ళు|మా వాళ్లు|మా టీమ్|మనిషి)[^,.?!]{0,25}(?:రా[వమ]|వస్)|"
                 r"(?<![\u0900-\u097f])नाप|घर (?:पर|आ|प)|रिपेयर|(?<![\u0900-\u097f])(?:हम|आदमी|टेक्नीशियन)(?![\u0900-\u097f])[^,.?!।]{0,25}(?<![\u0900-\u097f])(?:आए|आएँ|आएं|आ जा|आना)|ಅಳತೆ|ನಿಮ್ಮ ಮನೆ|ನಮ್ಮ ಮನೆ|ರಿಪೇರಿ|(?:ನಾವು|ನಮ್ಮವರು|ನಮ್ಮ ಟೀಮ್)[^,.?!]{0,25}ಬರ")
# the caller chose, or named when, in words that hold no day and no hour
_CHOSE = _rx(r"\b(?:first|1st|second|2nd|last|latter|former|either|whichever|whatever|any ?time|any|both|earlier|later|early|late|after|before|next|weekend|week|month|noon|midday|lunch|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b|\d|"
             r"మొదటి|మొదట|రెండో|రెండవ|రెండూ|రెండు|ఏదైనా|ఏదో ఒక|ఎప్పుడైనా|అయ్యాక|తర్వాత|తరువాత|తరవాత|ముందు|లేటు|లేట్|ఆఫీస్|వారం|నెల|మధ్యాహ్నం|ఒకటి|ఒంటి|మూడు|నాలుగు|ఐదు|ఆరు|ఏడు|ఎనిమిది|తొమ్మిది|పది|పదకొండు|పన్నెండు|"
             r"पहल|दूसर|कोई भी|कोई सा|जो भी|कभी भी|दोनों|के बाद|बाद में|से पहले|देर|अगल|हफ्त|हफ़्त|महीन|दोपहर|(?<![\u0900-\u097f])(?:एक|दो|तीन|चार|पाँच|पांच|छह|छः|सात|आठ|नौ|दस|ग्यारह|बारह)(?![\u0900-\u097f])|ಮೊದಲ|ಎರಡನ|ಎರಡೂ|ಯಾವುದಾದ|ಯಾವಾಗಲಾ|ಯಾವಾಗ ಬೇಕ|ಆದ್ಮೇಲೆ|ಆದ ಮೇಲೆ|ನಂತರ|ಮೇಲೆ|ಮುಂಚೆ|ಲೇಟ|ಮುಂದಿನ|ವಾರ|ತಿಂಗಳ|ಮಧ್ಯಾಹ್ನ|ಒಂದು|ಎರಡು|ಮೂರು|ನಾಲ್ಕು|ಐದು|ಆರು|ಏಳು|ಎಂಟು|ಒಂಬತ್ತು|ಹತ್ತು|ಹನ್ನೊಂದು|ಹನ್ನೆರಡು")


def _elsewhere(text: str) -> bool:
    return _ELSEWHERE.search(text) is not None or hours_guard._OTHERS.search(text) is not None


def _asks(sentence: str, visit: bool | None) -> bool:
    """Does this sentence of ours ask which day or time they will come? `visit`: what the call is about (None: not known yet)."""
    text = nfc(sentence)
    if visit is False or not closing.asks_something(text) or _elsewhere(text) or not (_COMES.search(text) or visit and _SUITS.search(text)):
        return False
    times = len(clock_words.read(text))
    return times > 1 or (times == 1 and _OR.search(text) is not None) or (times == 0 and _WHICH.search(text) is not None)


def _so_far(messages: list[dict[str, str]]) -> tuple[int, bool | None]:
    """How often it was asked since the caller last named or chose a time, and whether the call is about a visit to the shop."""
    count, visit = 0, None
    for message in messages:
        text = nfc(message.get("content", ""))
        if message.get("role") == "assistant":
            count += any(_asks(s, visit) for s in closing._sentences(text))
            visit = False if _elsewhere(text) else True if visit is None and _COMES.search(text) else visit
            continue
        text = nfc(owner_note.caller_text(text))
        said = hours_guard.asked(text, datetime.now(IST))
        visit = False if _elsewhere(text) else True if said.visit else visit
        if said.visit or said.about or said.named or _CHOSE.search(text) or clock_words.read(text) or _elsewhere(text):
            count = 0
    return count, visit


def asked_enough(messages: list[dict[str, str]]) -> bool:
    return _so_far(messages)[0] >= MOST


def of_a_visit(messages: list[dict[str, str]], question: str) -> bool:
    return _asks(question, _so_far(messages)[1])


async def let_go(messages: list[dict[str, str]], pieces: AsyncIterator[str], line: str) -> AsyncIterator[str]:
    """A reply after the second time: whole sentences, and `line` once in place of the question."""
    from app.telephony.phone_llm import first_sentence

    held, given, visit = "", False, _so_far(messages)[1]

    def of(sentence: str) -> str:
        nonlocal given, visit
        if not _asks(sentence, visit):
            visit = False if _elsewhere(nfc(sentence)) else visit
            return sentence
        news = ""
        for clause in re.split(r"(?<=[,;—])\s+", sentence.strip()):   # "We have silk sarees, what time will you come?": the answer in front of the question stays
            plain = nfc(clause)
            if _COMES.search(plain) or _SUITS.search(plain) or _WHICH.search(plain) or clock_words.read(plain):
                break
            news += clause + " "
        news = news.rstrip(" ,;—") + ". " if closing.has_substance(news) else ""
        out, given = (news + ("" if given else line)).strip(), True
        before, after = sentence[: len(sentence) - len(sentence.lstrip())], sentence[len(sentence.rstrip()):]
        return before + out + after if out else ""

    async for piece in pieces:
        held += piece
        while end := first_sentence(held):
            sentence, held = held[:end], held[end:]
            if out := of(sentence):
                yield out
    if held and (out := of(held)):
        yield out
