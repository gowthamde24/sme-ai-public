"""The WhatsApp confirmation after a booking, as it goes into a chat the customer has open (VISIT_CONFIRM_WHATSAPP, 25 Dec 2026; docs/contracts/appointments.md "The confirmation on WhatsApp").

The Telugu confirmation is the owner's own text (owner approved, 27 Dec 2026); the other te, hi and kn sentences are owner approved unread, 24 Dec 2026, and read by no native speaker.
Every sentence is also one of app/visits/texts.py or booking_texts.py (tests hold them to it): only the business's own name, address and map link are added, each on a line of its own, so they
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
    "te": {   # owner approved, 27 Dec 2026 (his own words); "moved" is a draft in the same style
        "confirmed": "మీ visit confirm అయింది అండి 👍\n{when}.",
        "moved": "మీ visit time మార్చాం అండి 👍\n{when}.",
        "change": "Time మార్చాలంటే RESCHEDULE అని, వద్దనుకుంటే CANCEL అని reply చేయండి.",
    },
    "hi": {
        "confirmed": "आपकी विज़िट कन्फ़र्म हो गई है 👍\n{when}।",
        "moved": "आपकी विज़िट का टाइम बदल दिया है 👍\n{when}।",
        "change": "टाइम बदलना हो तो RESCHEDULE, कैंसल करना हो तो CANCEL लिखकर भेजिए।",
    },
    "kn": {
        "confirmed": "ನಿಮ್ಮ ವಿಸಿಟ್ ಕನ್ಫರ್ಮ್ ಆಗಿದೆ 👍\n{when}.",
        "moved": "ನಿಮ್ಮ ವಿಸಿಟ್ ಟೈಮ್ ಬದಲಿಸಿದ್ದೀವಿ 👍\n{when}.",
        "change": "ಟೈಮ್ ಬದಲಿಸಬೇಕು ಅಂದ್ರೆ RESCHEDULE ಅಂತ, ಬೇಡ ಅಂದ್ರೆ CANCEL ಅಂತ ರಿಪ್ಲೈ ಮಾಡಿ.",
    },
}  # fmt: skip

# the promise in the chat's own "booked" and "moved" answers: with this feature on the message itself follows, or cannot go: either way nothing is promised
BY_MESSAGE: dict[str, str] = {
    "en": " We will confirm it by message.",
    "te": " Message లో confirm చేస్తాం.",
    "hi": " हम मैसेज से कन्फ़र्म करेंगे।",
    "kn": " ಮೆಸೇಜ್‌ನಲ್ಲಿ ಕನ್ಫರ್ಮ್ ಮಾಡ್ತೀವಿ.",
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
