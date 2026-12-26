"""Which of the four things a customer is clearly asking to be sent (send-on-request, step 1). Strict on purpose: a false positive would send media, a miss only leaves today's behaviour (a normal reply).

A kind is returned only when the message has BOTH the thing (photos, a catalogue, one's own booking details, a quote) AND a clear asking cue (send / show / please / want / need ... in English, Telugu, Hindi, Kannada),
and no refusal ("no need", "don't send", "వద్దు", "नहीं चाहिए"). Two kinds at once (photos AND a quote) is ambiguous: None, the normal reply and the Owner's eyes handle it. A plain question about a price is NOT a quote
request: only the words quote / quotation / estimate are. Nothing here reads state or sends; see gate.py and the plan in reports/send-on-request-wiring-plan-1dec.md."""

# ruff: noqa: E501

from __future__ import annotations

import re

from app.borrowed_words import in_its_letters
from app.outgoing import goal as goal_rules
from app.send_on_request.gate import Kind
from app.whatsapp import optout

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
_OFFER = re.compile(
    r"(\b(i('| a)?ll|i will|i can|i shall|i am going to|i'm going to|let me|we will|we'll) (also )?(send|share|show|give|forward)\b|"
    r"\b(i|we)\b(?:(?!\byou\b)[^.?!]){0,30}\b(send|sending|share|sharing|forward|forwarding|upload|attach)\b(?!(?:(?!\bme\b)[^.?!])*\b(to|for) me\b))",   # "I want to send you photos of my old saree": the customer's own photos, not a request to us
    _FLAGS,
)
# the customer says the last photos were wrong or asks for more / again / another: the usual reply (and the Owner) handle it, nothing is re-sent
_AGAIN = re.compile(
    r"(\b(wrong|incorrect|mistake|not the (right|correct|same)|different|another|other|more|again|resend|re-?send|once more|correct (one|ones|photos?|pic|pics)|"
    r"(?:not|\w*n'?t) match\w*|(was|were|is|are)(n'?t| not) (the )?(same|right|correct)|"
    r"aur (dikhao|dikhaiye|dikha|photo\w*|bhejo|bhejiye)|ek aur|inka|inka pampandi|marinni|inkoti|inkokati|marokati|vere|vere rangu|alag|alag dikhao|doosra|doosri|dusra|dusri|dusre|galat|galat photo|galat photo bheji|idi kadu|idi kaadu|ye nahi|ye nahin|ye wali nahi|ye wala nahi|photos? kadu|photos? kaadu|"
    r"bere|beroo|innondu|innashtu|idu alla|ide alla|beku bere)\b|"
    r"మళ్ళీ|మళ్లీ|మరొక|ఇంకా|ఇంకొక|తప్పు|వేరే|వేరెవి|మరిన్ని|ఇది కాదు|ఇవి కాదు|కాదు|"
    r"फिर से|दोबारा|और भेज|और दिखा|और फोटो|और फ़ोटो|दूसरा|दूसरी|दूसरे|कुछ और|अलग|ये नहीं|ये नही|यह नहीं|गलत|"
    r"ಮತ್ತೆ|ಇನ್ನೊಂದು|ಇನ್ನಷ್ಟು|ಬೇರೆ|ತಪ್ಪು|ಇದು ಅಲ್ಲ|ಇವು ಅಲ್ಲ)",
    _FLAGS,
)
# a second thing is being asked (a question about anything else): photos alone would drop it, so the usual reply (which reads the whole message) answers
_QUESTION = re.compile(
    r"(\b(what|when|where|which|who|why|how|do you|does it|does the|are you|is there|is it|will you|can you tell|could you tell|timing|timings|deliver\w*|available|availability|kitna|kya|kab|kahan|kaise|entha|enti|ela|ekkada|eppudu|yenthe)\b|"
    r"ఎంత|ఏమిటి|ఎక్కడ|ఎప్పుడు|ఎలా|कितना|क्या|कब|कहाँ|कहां|कैसे|ಎಷ್ಟು|ಏನು|ಎಲ್ಲಿ|ಯಾವಾಗ|ಹೇಗೆ)",
    _FLAGS,
)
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


# an opt-out ANYWHERE in the message ("stop calling me. send photos ...", "... and STOP", "unsubscribe", "don't call", "call karna mat", "call చేయకండి", "कॉल मत करो", "ಕರೆ ಮಾಡಬೇಡಿ"). The ingest's own opt-out (app.whatsapp.optout) reads the WHOLE message only,
# so a photo request that carries a stop word would be answered with photos. Wide on purpose: a false hit only leaves the usual reply (and the drafter and the opt-out rules of the ingest) in charge.
_OPT_OUT_LATIN = re.compile(
    r"(?<![a-z0-9])(stop|stopp?ed|unsubscribe|unsub|opt ?-?out|optout|quit|remove me|remove my (number|name|contact|details)|delete my (number|name|contact|details|data)|block (me|you|this)|i will block|do ?n'?o?t (call|calling|message|messaging|text|texting|contact|disturb|whatsapp|bother|ring|send)|never (call|message|text|contact|ring)( me)?|no more (calls?|messages?|texts?|calling|messaging)|leave me alone|dnd|spam)(?![a-z0-9])|"
    r"(?<![a-z0-9])(call|phone|fon|fone|msg|message|whatsapp|sms|text|disturb|tang|pareshan|bother)( ?(karna|karo|kar|kijiye|karein|mat))? ?(mat|nahi|nahin|nako)(?![a-z0-9])|"
    r"(?<![a-z0-9])mat (call|phone|fon|msg|message|whatsapp|bhejo|bhej|karo|kar|karna|kijiye|disturb|tang|pareshan)(?![a-z0-9])|"
    r"(?<![a-z0-9])(band (karo|kar|kijiye|kardo|kar do|kijiyega|ho)|aapandi|aapeyandi|apandi|apeyandi|aapu|aapeyyandi|cheyakandi|cheyyakandi|cheyakunda|cheyakoodadu|cheyoddu|cheyyoddu|cheyodhu|pampakandi|pampoddu|pampakunda|matladakandi|matladoddu|vaddu|vaddandi|nillisi|nillisu|nilisi|maadabedi|madabedi|maadbedi|maadabeda|kalisabedi|kalisbedi|kaluhisabedi|kalsabedi|kareyabedi|mat karo|mat karna)(?![a-z0-9])|"
    r"కాల్ చేయకండి|కాల్ చెయ్యకండి|కాల్ చేయొద్దు|ఫోన్ చేయకండి|ఫోన్ చెయ్యకండి|ఫోన్ చేయొద్దు|మెసేజ్ చేయకండి|మెసేజ్ పంపకండి|పంపకండి|చేయకండి|చెయ్యకండి|చేయొద్దు|చెయ్యొద్దు|పంపొద్దు|ఆపండి|ఆపేయండి|ఆపెయ్యండి|స్టాప్|స్టాపు|అన్‌సబ్‌స్క్రైబ్|అన్సబ్స్క్రైబ్|ఇబ్బంది పెట్టకండి|విసిగించకండి|ఫోన్ చేయవద్దు|కాల్ చేయవద్దు|"
    r"(?<![\u0900-\u097f])मत(?![\u0900-\u097f])|मत करो|मत कीजिए|मत करें|मत करना|मत भेजो|मत भेजें|कॉल मत|कॉल ना|फोन मत|फ़ोन मत|मैसेज मत|मैसेज ना|बंद करो|बंद कीजिए|बंद कर दो|बंद करें|रोको|रुको|स्टॉप|स्टाप|अनसब्सक्राइब|परेशान मत|तंग मत|सदस्यता रद्द|(^|\s)मत(\s|$)|"
    r"ಕರೆ ಮಾಡಬೇಡಿ|ಕಾಲ್ ಮಾಡಬೇಡಿ|ಫೋನ್ ಮಾಡಬೇಡಿ|ಮೆಸೇಜ್ ಮಾಡಬೇಡಿ|ಮಾಡಬೇಡಿ|ಕಳಿಸಬೇಡಿ|ಕಳುಹಿಸಬೇಡಿ|ನಿಲ್ಲಿಸಿ|ನಿಲ್ಲಿಸು|ಸ್ಟಾಪ್|ತೊಂದರೆ ಕೊಡಬೇಡಿ|ಬೇಡಿ",
    re.IGNORECASE,
)


_SPACED = re.compile(r"(?<![a-z0-9])(?:[a-z][ ._-]){2,}[a-z](?![a-z0-9])")
_PUNCT = re.compile(r"[\s\.,!?;:'\"()\[\]{}\-_*/\\|~`^]+")   # the same separators as the ingest's own reader


def _optout_plain(text: str) -> str:
    return " ".join(goal_rules.normalise(text).replace("\u093c", "").replace("\u2019", "'").replace("\u2018", "'").split())


def mentions_opt_out(text: str | None) -> bool:
    """True when ANY part of the message says stop / unsubscribe / don't call / don't message (English, Telugu, Hindi, Kannada, script and Latin spellings). The whole-message words of the ingest (app.whatsapp.optout)
    count too when they stand as words anywhere in the message. Such a message is never answered with photos: the usual reply path (the ingest's opt-out rules and the drafter) handles it."""
    plain = _optout_plain(text or "")
    if not plain:
        return False
    joined = _SPACED.sub(lambda m: re.sub(r"[ ._-]", "", m.group(0)), plain)   # "s t o p", "s.t.o.p"
    if _OPT_OUT_LATIN.search(plain) or _OPT_OUT_LATIN.search(joined):
        return True
    padded = f" {_PUNCT.sub(' ', plain.casefold()).strip()} "
    return any(f" {phrase} " in padded for phrase in optout.PHRASES if phrase)


def request_kind(text: str) -> Kind | None:
    """The one kind clearly asked for, or None (nothing clear, a refusal, or two kinds at once)."""
    t = " ".join((text or "").split())
    t = goal_rules.normalise(t)   # NFKC, zero-width characters removed, lower case
    if not _PHOTOS.search(t) and _PHOTOS.search(own := in_its_letters(t)):
        t = own   # "photoలు పంపండి": an English word with a Telugu ending
    if not t or len(t) > 400 or _REFUSAL.search(t) or _OFFER.search(t) or _AGAIN.search(t):
        return None
    asks_more = _QUESTION.search(t) is not None   # media and quotes are sent only when that is ALL the message asks
    found: list[Kind] = []
    if not asks_more and _PHOTOS.search(t) and _near(t, _PHOTOS, _ASK):
        found.append("photos")
    if not asks_more and _CATALOGUE.search(t) and _near(t, _CATALOGUE, _ASK):
        found.append("catalogue")
    if not asks_more and _QUOTE.search(t) and _near(t, _QUOTE, _ASK):
        found.append("quote")
    if _MINE.search(t) and _BOOKING_WORD.search(t) and _DETAIL.search(t) and _near(t, _BOOKING_WORD, _MINE) and _near(t, _BOOKING_WORD, _DETAIL):
        found.append("booking_details")
    return found[0] if len(found) == 1 else None
