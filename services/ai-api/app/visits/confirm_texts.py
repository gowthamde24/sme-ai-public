"""The WhatsApp confirmation after a booking, as it goes into a chat the customer has open (VISIT_CONFIRM_WHATSAPP, 25 Dec 2026; docs/contracts/appointments.md "The confirmation on WhatsApp").

Every sentence is one the owner has approved already (app/visits/texts.py and booking_texts.py, tests hold them to it): only the business's own name, address and map link are added, each on a line of its own, so they
need no words in any language. No price, no advance. Any other language gets the English words. Outside the 24-hour window none of this is used: there the database fills an approved template."""

# ruff: noqa: E501

from __future__ import annotations

import re
from datetime import datetime

from app.visits import booking_texts, texts

SENTENCES: dict[str, dict[str, str]] = {
    "en": {
        "confirmed": "Your visit is confirmed for {when}.",
        "moved": "Your visit is moved to {when}.",
        "change": "To change it reply RESCHEDULE, to cancel reply CANCEL.",
    },
    "te": {
        "confirmed": "మీ సందర్శన {when} నిర్ధారించబడింది.",
        "moved": "మీ సందర్శన {when} కి మార్చబడింది.",
        "change": "మార్చడానికి RESCHEDULE, రద్దు చేయడానికి CANCEL అని జవాబు ఇవ్వండి.",
    },
    "hi": {
        "confirmed": "आपकी विज़िट {when} के लिए पक्की हो गई है।",
        "moved": "आपकी विज़िट {when} पर कर दी गई है।",
        "change": "बदलने के लिए RESCHEDULE, रद्द करने के लिए CANCEL लिखें।",
    },
    "kn": {
        "confirmed": "ನಿಮ್ಮ ಭೇಟಿ {when} ದೃಢಪಟ್ಟಿದೆ.",
        "moved": "ನಿಮ್ಮ ಭೇಟಿಯನ್ನು {when} ಕ್ಕೆ ಬದಲಿಸಲಾಗಿದೆ.",
        "change": "ಬದಲಿಸಲು RESCHEDULE, ರದ್ದುಮಾಡಲು CANCEL ಎಂದು ಉತ್ತರಿಸಿ.",
    },
}  # fmt: skip

# the promise in the chat's own "booked" and "moved" answers: with this feature on the message itself follows, or cannot go: either way nothing is promised
BY_MESSAGE: dict[str, str] = {
    "en": " We will confirm it by message.",
    "te": " సందేశం ద్వారా నిర్ధారిస్తాము.",
    "hi": " हम संदेश से पक्का करेंगे।",
    "kn": " ಸಂದೇಶದ ಮೂಲಕ ದೃಢಪಡಿಸುತ್ತೇವೆ.",
}  # fmt: skip


def language_of(language: str) -> str:
    return language if language in SENTENCES else "en"


def is_approved(language: str) -> bool:
    return texts.is_approved(language_of(language))


def _line(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def render(language: str, starts_at: datetime, *, business: object, address: object = None, maps_url: object = None, moved: bool = False) -> str:
    """Business, day and time, where, how to change it."""
    words = SENTENCES[language_of(language)]
    when = booking_texts.when_text(language_of(language), starts_at)
    lines = [_line(business), words["moved" if moved else "confirmed"].format(when=when), _line(address), _line(maps_url), words["change"]]
    return "\n".join(line for line in lines if line)


def without_promise(text: str, language: str) -> str:
    return text.replace(BY_MESSAGE[language_of(language)], "", 1)
