"""Which time to visit is asked at most twice (a simulated call of 24 Dec 2026: "noon or one o'clock?" three times to somebody who said "okay" and was not heard well). "Okay" to a choice chooses nothing, so it is asked once more;
after that the call lets it go. When the caller names a day, a time or a visit, the count starts again. Pure functions and one stream filter; nothing is logged."""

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
_SUITS = re.compile(nfc(r"\bsuits?\b|\bconvenient\b|\bworks? for you\b|\bgood for you\b|బాగుంటుంది|వీలవు|వీలు|కుదురు|కుదిరి|వస్తారు|వస్తారా|ठीक रहे|सही रहे|सुविधा|आएंगे|आएँगे|ಸರಿ ಹೋಗ|ಅನುಕೂಲ|ಬರ್ತೀರ|ಬರುತ್ತೀರ"), re.IGNORECASE)
_WHICH = re.compile(nfc(r"\b(?:what|which) (?:time|day)\b|\bwhen\b|ఏ\s*(?:రోజు|టైమ్|టైం|time|సమయ)|ఎప్పుడు|ఎన్ని గంటల|(?:किस|कौन\s*सा|कौनसा) (?:दिन|समय|टाइम|वक्त)|कब|कितने बजे|ಯಾವ (?:ದಿನ|ಸಮಯ|ಟೈಮ್)|ಯಾವಾಗ|ಎಷ್ಟು ಗಂಟೆ"), re.IGNORECASE)
_CALL = re.compile(r"\bcalls?\b|కాల్|ఫోన్|कॉल|फोन|फ़ोन|ಕಾಲ್|ಫೋನ್", re.IGNORECASE)


def _of_a_visit(text: str) -> bool:
    return hours_guard._COMES.search(text) is not None or _SUITS.search(text) is not None


def asks(sentence: str) -> bool:
    """Does this sentence of ours ask which day or time they will come?"""
    text = nfc(sentence)
    return closing.asks_something(text) and _CALL.search(text) is None and hours_guard._OTHERS.search(text) is None and _of_a_visit(text) and (_WHICH.search(text) is not None or bool(clock_words.read(text)))


def asked_enough(messages: list[dict[str, str]]) -> bool:
    """Was it asked twice since the caller last spoke of a visit, a day or a time?"""
    count = 0
    for message in messages:
        if message.get("role") == "assistant":
            count += asks(message.get("content", ""))
        else:
            said = hours_guard.asked(owner_note.caller_text(message.get("content", "")), datetime.now(IST))
            count = 0 if said.visit or said.about or said.named else count
    return count >= MOST


async def let_go(pieces: AsyncIterator[str], line: str) -> AsyncIterator[str]:
    """A reply after the second time: whole sentences, and `line` once in place of the question."""
    from app.telephony.phone_llm import first_sentence

    held, given = "", False

    def of(sentence: str) -> str:
        nonlocal given
        if not asks(sentence):
            return sentence
        news = ""
        for clause in re.split(r"(?<=[,;—])\s+", sentence):   # "We have silk sarees, what time will you come?": the answer in front of the question stays
            if _of_a_visit(nfc(clause)) or _WHICH.search(nfc(clause)) or clock_words.read(nfc(clause)):
                break
            news += clause + " "
        news = news.rstrip(" ,;—") + ". " if closing.has_substance(news) else ""
        out, given = news + ("" if given else line), True
        return out + " " if out and sentence[-1:].isspace() else out

    async for piece in pieces:
        held += piece
        while end := first_sentence(held):
            sentence, held = held[:end], held[end:]
            if out := of(sentence):
                yield out
    if held and (out := of(held)):
        yield out
