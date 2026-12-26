"""At a shop one simply walks into, which time to visit is asked at most twice (a simulated call of 24 Dec 2026: "noon or one o'clock?" three times to somebody who said "okay" and was not heard well). "Okay" to a choice chooses nothing, so
it is asked once more; after that the call lets it go. ONLY plain acknowledgements count ("okay", "hmm", "yes", nothing heard): whatever else the caller says, understood by us or not, starts the count again. A question with ONE time in it ("Sunday at four, shall I note it?") is a confirmation: never counted, never
replaced. A delivery, a call back or somebody coming to THEIR home is no visit. Every other business type is not touched. Pure functions and one stream filter; nothing is logged."""

# ruff: noqa: E501

from __future__ import annotations

import re
from collections.abc import AsyncIterator

from app.conversation import owner_note, turntaking
from app.telephony import clock_words, closing, hours_guard
from app.telephony.clock_words import nfc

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
# a call, or a visit in the past: that question is not ours, and "what time suits you?" after a call may be about the call
_CALL = _rx(r"\bcall(?:s|ed|ing)?\b(?! at (?:our|the) (?:shop|store))|కాల్|ఫోన్|कॉल|फोन|फ़ोन|ಕಾಲ್|ಫೋನ್")
_PAST = _rx(r"\b(?:last|previous|earlier) (?:visit|time)\b|\bdid you\b|పోయినసారి|గతసారి|ఇంతకు ముందు|पिछली बार|आखिरी बार|ಕಳೆದ ಬಾರಿ|ಹಿಂದಿನ ಬಾರಿ")
# not at our shop: a delivery, or somebody of ours who goes to the caller ("our team will confirm your visit" is neither). Only this turns the whole call away from a visit
_AWAY = _rx(r"\b(?:we|he|she|they|someone|somebody|technician|mechanic|tailor|carpenter|our (?:man|men|person|people|team|staff|boy))\b(?:(?!\byou\b|\bconfirm)[^,.?!]){0,25}\b(?:come|(?<!the )(?<!your )(?<!a )visit|drop|reach)|"
            r"\b(?:come|visit)\b[^,.?!]{0,12}\b(?:your|my) (?:home|house|place|site)|\bmeasur|\binstall|\brepair|\bpick[\s-]?up\b|\bcourier|\bdeliver|\bdispatch|\bship(?:s|ped|ping)?\b|"
            r"కొలత|మీ ఇంటి|మా ఇంటి|రిపేర్|ఇన్‌?స్టా|డెలివరీ|కొరియర్|(?:మేము|మేం|మా వాళ్ళు|మా వాళ్లు|మా టీమ్|మనిషి)(?:(?!మీరు|కన్ఫర్మ్)[^,.?!]){0,25}(?:రా[వమ]|వస్)|"
            r"(?<![\u0900-\u097f])नाप|घर (?:पर|आ|प)|आपके घर|रिपेयर|डिलीवरी|डिलिवरी|कूरियर|(?<![\u0900-\u097f])(?:हम|आदमी|टेक्नीशियन)(?![\u0900-\u097f])(?:(?!आप(?!के)|कन्फर्म)[^,.?!।]){0,25}(?<![\u0900-\u097f])(?:आए|आएँ|आएं|आ जा|आना)|"
            r"ಅಳತೆ|ನಿಮ್ಮ ಮನೆ|ನಮ್ಮ ಮನೆ|ರಿಪೇರಿ|ಡೆಲಿವರಿ|ಕೊರಿಯರ್|(?:ನಾವು|ನಮ್ಮವರು|ನಮ್ಮ ಟೀಮ್)(?:(?!ನೀವು|ಕನ್ಫರ್ಮ್)[^,.?!]){0,25}ಬರ")
# plain acknowledgements beside the polite words of closing.py; words that ask or tell something, or can mean no, are not among them
_ACK = (turntaking.BACKCHANNELS - {"saree", "ela", "cheppandi", "cheppu", "sollunga", "ఊహూ", "ఊహు", "అవునా", "చెప్పండి", "बोलिए", "ಹೇಳಿ", "சொல்லுங்க", "പറയൂ"}) | {"ಹಾಂ", "ಹಾ", "ಹ್ಮ್"}


# a caller or we speak of coming, a day or a time (wide on purpose: only an extra question is then left out)
_COMING = _rx(r"\b(?:to|this|next|on)?\s*(?:today|tomorrow|(?:mon|tues|wednes|thurs|fri|satur|sun)day)\b|\bappointment\b|\bbook(?:ing)?\b|వస్తా|వచ్చి|రేపు|ఎల్లుండి|ఇవాళ|ఈ\s*రోజు|(?:మం|మ)డే|సండే|ట్యూస్‌?డే|వెన్స్‌?డే|థర్స్‌?డే|ఫ్రైడే|సాటర్‌?డే|వారం"
              r"|(?<![\u0900-\u097f])(?:आऊ|आएं|आएँ|आता|आती|आते|कल|परसों|आज)|(?:सोम|मंगल|बुध|गुरु|शुक्र|शनि|रवि)वार|(?:मं|सं|फ्राइ|सैटर)डे|ಬರ್ತ|ಬರುತ್ತ|ನಾಳೆ|ನಾಡಿದ್ದು|ಇವತ್ತು|ವಾರ|(?:ಮಂ|ಸಂ|ಫ್ರೈ)ಡೇ|ಅಪಾಯಿಂಟ್|అపాయింట్|अपॉइंट|बुकिंग|బుకింగ్|ಬುಕಿಂಗ್")


def speaks_of_coming(text: str) -> bool:
    line = nfc(text)
    return bool(_COMES.search(line) or _SUITS.search(line) or _COMING.search(line) or clock_words.read(line))


def acknowledges(text: str) -> bool:
    """Nothing but "okay", "hmm", "yes", "హా సరే", or nothing that was heard."""
    rest = " ".join(w for w in closing._words(text).split() if w not in _ACK and not turntaking._is_filler_sound(w))
    return not rest or closing.polite_only(rest)


def _elsewhere(sentence: str) -> bool:
    return any(rx.search(sentence) for rx in (_CALL, _PAST, _AWAY, hours_guard._OTHERS))


def _topic(text: str, visit: bool | None, comes: bool) -> bool | None:
    """What the call is about after this text. A team, a wedding, a blouse or a new collection changes nothing: those belong to a visit to a shop."""
    if _AWAY.search(text):
        return False
    if _CALL.search(text):
        return False if visit is False else None
    return True if comes else visit


def _asks(sentence: str, visit: bool | None) -> bool:
    """Does this sentence of ours ask which day or time they will come? `visit`: what the call is about (None: not known yet)."""
    text = nfc(sentence)
    if visit is False or not closing.asks_something(text) or _elsewhere(text) or not (_COMES.search(text) or visit and _SUITS.search(text)):
        return False
    times = len(clock_words.read(text))
    return times > 1 or (times == 1 and _OR.search(text) is not None) or (times == 0 and _WHICH.search(text) is not None)


def _so_far(messages: list[dict[str, str]]) -> tuple[int, bool | None]:
    """How often it was asked while the caller only acknowledged, and whether the call is about a visit to the shop."""
    count, visit = 0, None
    for message in messages:
        text = nfc(message.get("content", ""))
        if message.get("role") == "assistant":
            asked = False
            for sentence in closing._sentences(text):
                asked = asked or _asks(sentence, visit)
                visit = _topic(sentence, visit, visit is None and _COMES.search(sentence) is not None)
            count += asked
            continue
        text = nfc(owner_note.caller_text(text))
        visit = _topic(text, visit, hours_guard._COMES.search(text) is not None)
        count = count if acknowledges(text) else 0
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
            visit = _topic(nfc(sentence), visit, False)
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
