"""Which of the four things a customer is clearly asking to be sent (send-on-request, step 1). Strict on purpose: a false positive would send media, a miss only leaves today's behaviour (a normal reply).

A kind is returned only when the message has BOTH the thing (photos, a catalogue, one's own booking details, a quote) AND a clear asking cue (send / show / please / want / need ... in English, Telugu, Hindi, Kannada),
and no refusal ("no need", "don't send", "వద్దు", "नहीं चाहिए"). Two kinds at once (photos AND a quote) is ambiguous: None, the normal reply and the Owner's eyes handle it. A plain question about a price is NOT a quote
request: only the words quote / quotation / estimate are. Nothing here reads state or sends; see gate.py and the plan in reports/send-on-request-wiring-plan-1dec.md."""

# ruff: noqa: E501

from __future__ import annotations

import re

from app.send_on_request.gate import Kind

_FLAGS = re.IGNORECASE

# the customer says no: "no need", "don't send", "not interested in photos"
_REFUSAL = re.compile(
    r"(\b(no need|not needed|don'?t (send|want|need)|do not (send|want|need)|dont (send|want|need)|stop sending|not interested|never mind|nevermind|cancel)\b|"
    r"వద్దు|అక్కర్లేదు|అవసరం లేదు|ఆపండి|"
    r"नहीं चाहिए|नही चाहिए|मत भेज|जरूरत नहीं|ज़रूरत नहीं|रहने दो|"
    r"ಬೇಡ|ಬೇಕಿಲ್ಲ|ಕಳಿಸಬೇಡಿ)",
    _FLAGS,
)
# the customer OFFERS to send: "I will send you my photos", "let me send", "I'll share" (not a request to us)
_OFFER = re.compile(r"\b(i('| a)?ll|i will|i can|i shall|i am going to|i'm going to|let me|we will|we'll) (also )?(send|share|show|give|forward)\b", _FLAGS)
# an asking cue: send / show / share / give / need / want / please, and the common Telugu, Hindi, Kannada forms
_ASK = re.compile(
    r"(\b(send|share|show|give|forward|whatsapp|can i (get|see|have)|could i (get|see|have)|may i (get|see|have)|i (want|need|would like)|want to see|need to see|please|pls|plz|kindly|pampandi|pampu|pampinchandi|bhejo|bhejiye|bhej do|dikhao|dikhaiye|chahiye|kavali|kaavali|kalisi|kaļisi|kodi|kodu)\b|"
    r"పంపండి|పంపించండి|పంపు|చూపించండి|చూపించు|కావాలి|కావాలండి|ఇవ్వండి|"
    r"भेजिए|भेजिये|भेजो|भेज दो|भेजें|दिखाइए|दिखाओ|दिखाएं|चाहिए|दीजिए|दे दो|"
    r"ಕಳಿಸಿ|ಕಳುಹಿಸಿ|ತೋರಿಸಿ|ಬೇಕು|ಕೊಡಿ)",
    _FLAGS,
)
_PHOTOS = re.compile(r"(\b(photos?|pics?|pictures?|images?|photographs?|foto)\b|ఫోటో\w*|ఫొటో\w*|పిక్చర్\w*|चित्र|फोटो|फ़ोटो|तस्वीर\w*|ಫೋಟೋ\w*|ಚಿತ್ರ\w*)", _FLAGS)
_CATALOGUE = re.compile(r"(\b(catalogues?|catalogs?|catlog|full collection|latest collection)\b|కేటలాగ్|కేటలాగ్\w*|कैटलॉग|कैटलोग|ಕ್ಯಾಟಲಾಗ್|ಕ್ಯಾಟಲಾಗ್\w*)", _FLAGS)
_QUOTE = re.compile(r"(\b(quotes?|quotations?|estimates?)\b|కొటేషన్\w*|కోటేషన్\w*|कोटेशन|कोट\b|अनुमान पत्र|ಕೊಟೇಶನ್\w*|ಕೋಟೇಶನ್\w*)", _FLAGS)
# one's OWN booking: "my" + a booking word, and a detail cue (when / where / details)
_MINE = re.compile(r"(\b(my|mine)\b|(?<![\u0C00-\u0C7F])నా(?![\u0C00-\u0C7F])|నాకు|मेरा|मेरी|मेरे|ನನ್ನ|ನನಗೆ)", _FLAGS)
_BOOKING_WORD = re.compile(r"(\b(bookings?|appointments?|visits?|slots?|reservations?|test ?drive)\b|బుకింగ్\w*|అపాయింట్‌?మెంట్\w*|విజిట్\w*|बुकिंग|अपॉइंटमेंट|अपॉइन्टमेंट|विज़िट|विजिट|ಬುಕಿಂಗ್\w*|ಅಪಾಯಿಂಟ್‌?ಮೆಂಟ್\w*|ವಿಸಿಟ್\w*)", _FLAGS)
_DETAIL = re.compile(
    r"(\b(details?|time|timing|when|what time|date|where|address|location|confirm(ation)?|reminder)\b|వివరాలు|ఎప్పుడు|ఎక్కడ|టైమ్|టైం|సమయం|తేదీ|అడ్రస్|చిరునామా|"
    r"विवरण|जानकारी|कब|कहाँ|कहां|समय|तारीख|पता|"
    r"ವಿವರ\w*|ಯಾವಾಗ|ಎಲ್ಲಿ|ಸಮಯ|ದಿನಾಂಕ|ವಿಳಾಸ)",
    _FLAGS,
)
_THING_AND_CUE_WINDOW = 60   # the cue and the thing must be within this many characters of each other


def _near(text: str, thing: re.Pattern[str], cue: re.Pattern[str]) -> bool:
    """True when some match of the thing has a match of the cue within the window (either side)."""
    cues = [m.span() for m in cue.finditer(text)]
    for t in thing.finditer(text):
        for start, end in cues:
            if start - t.end() <= _THING_AND_CUE_WINDOW and t.start() - end <= _THING_AND_CUE_WINDOW:
                return True
    return False


def request_kind(text: str) -> Kind | None:
    """The one kind clearly asked for, or None (nothing clear, a refusal, or two kinds at once)."""
    t = " ".join((text or "").split())
    if not t or len(t) > 400 or _REFUSAL.search(t) or _OFFER.search(t):
        return None
    found: list[Kind] = []
    if _PHOTOS.search(t) and _near(t, _PHOTOS, _ASK):
        found.append("photos")
    if _CATALOGUE.search(t) and _near(t, _CATALOGUE, _ASK):
        found.append("catalogue")
    if _QUOTE.search(t) and _near(t, _QUOTE, _ASK):
        found.append("quote")
    if _MINE.search(t) and _BOOKING_WORD.search(t) and _DETAIL.search(t) and _near(t, _BOOKING_WORD, _MINE) and _near(t, _BOOKING_WORD, _DETAIL):
        found.append("booking_details")
    return found[0] if len(found) == 1 else None
