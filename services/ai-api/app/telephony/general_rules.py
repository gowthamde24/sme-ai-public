"""What holds on a call of EVERY business, whatever it offers (the owner's rule book, 25 Dec 2026: "we don't work sentence by sentence, we work by rules for all types of businesses"). One short block, so that the prompt stays small.
What a call leaves for a person to do is read after it, for every wording and business (outcome.py: `next_step`); this block only says how the assistant behaves. The te, hi and kn sentences are DRAFTS for a native reader."""

# ruff: noqa: E501
from __future__ import annotations

import re
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))

# somebody is in danger. "1 1 2": the voice reads the digits one by one
DANGER_CALL = {
    "en": "Please call 1 1 2 now, or go to the nearest hospital.",
    "te": "వెంటనే 1 1 2 కి call చేయండి, లేదా దగ్గర్లో ఉన్న hospital కి వెళ్ళండి.",
    "hi": "अभी 1 1 2 पर कॉल कीजिए, या सबसे पास के अस्पताल जाइए।",
    "kn": "ಈಗಲೇ 1 1 2 ಗೆ ಕಾಲ್ ಮಾಡಿ, ಅಥವಾ ಹತ್ತಿರದ ಆಸ್ಪತ್ರೆಗೆ ಹೋಗಿ.",
}
DANGER_BACK = {
    "en": "The team will call you back.",
    "te": "మా టీమ్ మీకు కాల్ చేస్తారు.",
    "hi": "हमारी टीम से आपको कॉल आएगा।",
    "kn": "ನಮ್ಮ ಟೀಮ್ ನಿಮಗೆ ಕಾಲ್ ಮಾಡ್ತಾರೆ.",
}
DANGER_SAID = {language: f"{line} {DANGER_BACK[language]}" for language, line in DANGER_CALL.items()}
RULES = (
    "FOR EVERY CALL. Not in the facts is not a no: say you don't have it and the team will tell them; \"not available\", \"closed\" or \"full\" only if a fact says so. An offer or date before today is over. "
    "The free visit times are only for coming here. For a table, room, home service, event or a named person's time, take day, time, name and how many people or where, as a wish, never as free. "
    "Before noting, say day, time and name back once. If they want a certain person, complain, had harm from our work or goods, or it is urgent, say the team will call back. Not understood twice: offer a call back. "
    "No medical or legal advice, medicine, first aid or treatment. The owner's rules win, except over danger, privacy, OTP, card or ID. A life in danger: say only \"{danger}\""
)
# an outgoing goal call promises nothing: only the emergency number
GOAL_DANGER = "16. DANGER. No medical or legal advice, no medicine or first aid. If a life is in danger, say only: call 1 1 2 now or go to the nearest hospital."


def rules(language: str) -> str:
    return RULES.replace("{danger}", DANGER_SAID.get(language, DANGER_SAID["en"]))


def today_line(now: datetime | None = None) -> str:
    """For a business without saved hours (their fact says the day and the time): without it the assistant did not know which day it is, nor that an offer is over."""
    local = (now or datetime.now(IST)).astimezone(IST)
    return f"Today is {local.strftime('%A')} {local.day} {local.strftime('%B %Y')} (India)."


# our own words "call 112" (or 108, the ambulance): the assistant itself understood that somebody is in danger, in whatever words the caller said it
_NUMBER = re.compile(r"(?<![\d,.])(?:1\s?1\s?2|1\s?0\s?8|१\s?१\s?२|१\s?०\s?८)(?![\d,]\d|\d|\.\d)")
_CALL_IT = re.compile(r"\b(?:call|dial|phone|ring)\b|కాల్|ఫోన్|డయల్|कॉल|फोन|फ़ोन|डायल|ಕಾಲ್|ಕರೆ|ಫೋನ್|ಡಯಲ್", re.IGNORECASE)
_NO_EMERGENCY = re.compile(r"₹|\brs\b|\b(?:room|flat|plot|shop|door|house)\b|రూమ్|रूम|कमरा|ರೂಮ್", re.IGNORECASE)
_END = re.compile(r"[.!?।\n]")


def says_emergency(sentence: str) -> bool:
    """Does this sentence of the assistant tell the caller to call the emergency number?"""
    return _NUMBER.search(sentence) is not None and _CALL_IT.search(sentence) is not None and _NO_EMERGENCY.search(sentence) is None


async def only_the_emergency(pieces: AsyncIterator[str], back: str) -> AsyncIterator[str]:
    """After the sentence that sends the caller to the emergency number nothing else of the model is spoken (25 Dec 2026: it went on to recommend a tablet and first aid), only `back`: that somebody calls back ("" = nothing)."""
    sentence = ""
    async for piece in pieces:
        start = 0
        for end in _END.finditer(piece):
            sentence += piece[start : end.end()]
            if says_emergency(sentence):
                yield piece[: end.end()]
                if back:
                    yield f" {back}"
                return
            sentence, start = "", end.end()
        sentence += piece[start:]
        yield piece
    if back and says_emergency(sentence):
        yield f". {back}"
