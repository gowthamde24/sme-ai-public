"""No "yes" in front of "I don't know" (26 Dec 2026, the exam: "అవునండీ, అది ఈ facts లో లేదు" to "do you have a swimming pool?": the caller hears "yes, we have it"). The instruction alone did not hold it, so the voice's check
takes the yes word out of the first piece of a reply when that same piece says that it is not known, or only asks back what the caller asked. It looks only at a piece that is spoken now anyway: nothing waits for it, so a "not known"
that comes in a later piece is not caught. The word "facts" (what the instructions call the owner's information) is never spoken. Pure functions; no words are kept or logged."""

# ruff: noqa: E501
from __future__ import annotations

import re

_YES = re.compile(r"^\s*(?:అవునండీ|అవునండి|అవును(?:\s*అండీ|\s*అండి)?|जी\s+हाँ|जी\s+हां|(?:हाँ|हां)(?:\s+जी)?|ಹೌದು(?:\s*ರೀ)?|yes|yeah)(?![\w\u0900-\u0963\u0c00-\u0c7f\u0c80-\u0cff])\s*[,.!।-]?\s*", re.IGNORECASE)
_NOT_KNOWN = re.compile(
    r"తెలియ(?:దు|దండీ|దండి)|(?:సమాచారం|వివరాలు|details)\s*(?:నా\s*దగ్గర\s*)?(?:లేదు|లేవు)|నా\s*దగ్గర\s*(?:లేదు|లేవు)|వివరాల్లో\s*లేదు|అడిగి\s*చెప్"
    r"|(?:पता|मालूम|जानकारी|जानकारी\s*में)\s*नहीं|मेरे\s*पास[^.?!।]{0,30}नहीं|पूछ\s*कर\s*बता"
    r"|ಗೊತ್ತಿಲ್ಲ|(?:ಮಾಹಿತಿ|ವಿವರ|ಡೀಟೇಲ್ಸ್)\S*\s*ಇಲ್ಲ|ನನ್ನ\s*ಹತ್ತಿರ\s*ಇಲ್ಲ|ಮಾಹಿತಿಯಲ್ಲಿ\s*ಇಲ್ಲ|ಕೇಳಿ\s*ಹೇಳ್ತ"
    r"|\b(?:do\s*n't|do\s+not)\s+(?:know|have\s+(?:(?:that|the|any|this|exact)\s+){0,2}(?:details?|information|info))\b|\bnot\s+(?:sure\b|in\s+the\s+details\b)", re.IGNORECASE)
# "are you asking whether we have it?"
_ASKS_BACK = re.compile(r"అని\s*(?:అడుగుతున్నా|అంటున్నా)|గురించి\s*అడుగుతున్నా|पूछ\s*रहे\s*(?:हैं|है)|ಕೇಳ್ತಿದ್ದೀ|ಕೇಳುತ್ತಿದ್ದೀ|\b(?:are\s+you|you\s+are|you're)\s+asking\b", re.IGNORECASE)
# it does say that the thing is there: then the yes is true ("yes, we do offer that, I'll check the details")
_THERE = re.compile(r"ఉన్నాయ్|ఉన్నాయి|ఉందండీ|ఉంది(?![\u0c00-\u0c7f])|ఉంటుంది|ఉంటాయి|చేస్తాం|होता\s*है|होती\s*है|मिलता\s*है|उपलब्ध\s*है|करते\s*हैं|ಇದೆ(?![\u0c80-\u0cff])|ಇರುತ್ತೆ|ಇರುತ್ತವೆ|ಮಾಡ್ತೀವಿ|\bwe\s+(?:do|have|offer)\b", re.IGNORECASE)
# they want to speak to somebody: "yes, tell me" sounds as if they had that person on the line
_WANTS_TO_TALK = re.compile(r"మాట్లాడాలి|మాట్లాడతా|మాట్లాడొచ్చా|बात\s*कर(?:नी|ना|वा|ा)|ಮಾತಾಡ|ಮಾತನಾಡ|\b(?:speak|talk)\s+(?:to|with)\b", re.IGNORECASE)
_TELL_ME = re.compile(r"^(?:చెప్పండి|बोलिए|बताइए|ಹೇಳಿ|tell\s+me|go\s+ahead)", re.IGNORECASE)
_OKAY = {"te": "సరేనండీ, ", "hi": "ठीक है जी, ", "kn": "ಸರಿ ರೀ, ", "en": "Okay, "}
_FACTS = (
    (re.compile(r"(?:ఈ\s+|నా\s+)?(?:approved\s+)?(?:facts|ఫ్యాక్ట్స్)\s*లో", re.IGNORECASE), "నా దగ్గర ఉన్న వివరాల్లో"),
    (re.compile(r"(?:इन\s+|मेरे\s+)?(?:approved\s+)?(?:facts|फैक्ट्स)\s*(?:में|मे)(?![\u0900-\u097f])", re.IGNORECASE), "मेरे पास की जानकारी में"),
    (re.compile(r"(?:ಈ\s+|ನನ್ನ\s+)?(?:approved\s+)?(?:facts|ಫ್ಯಾಕ್ಟ್ಸ್)\s*(?:ನಲ್ಲಿ|ಅಲ್ಲಿ|ಲ್ಲಿ)", re.IGNORECASE), "ನನ್ನ ಹತ್ತಿರ ಇರೋ ಮಾಹಿತಿಯಲ್ಲಿ"),
    (re.compile(r"\b(?:in|from|among)\s+(?:(?:my|the|these)\s+)?(?:approved\s+)?facts\b", re.IGNORECASE), "in the details I have"),
    (re.compile(r"\b(?:approved\s+)?facts\b|ఫ్యాక్ట్స్|फैक्ट्स|ಫ್ಯಾಕ್ಟ್ಸ್", re.IGNORECASE), "details"),
)


def without_facts(text: str) -> str:
    """The instructions' own word is said as a person would say it."""
    for found, instead in _FACTS:
        text = found.sub(instead, text)
    return text


def checked(text: str, language: str, *, first: bool, caller: str = "") -> str:
    """A piece as it may be spoken. `first`: it opens the reply; `caller`: what the caller just said."""
    text = without_facts(text)
    yes = _YES.match(text) if first else None
    if yes is None:
        return text
    rest = text[yes.end() :]
    if rest and _TELL_ME.search(rest) and _WANTS_TO_TALK.search(caller):
        return _OKAY.get(language, "") + rest
    if rest and (_ASKS_BACK.search(rest) or (_NOT_KNOWN.search(rest) and not _THERE.search(rest))):
        return rest[:1].upper() + rest[1:]
    return text
