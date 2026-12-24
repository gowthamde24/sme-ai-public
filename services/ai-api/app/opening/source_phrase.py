"""The opening line of a call about an ENQUIRY says where the enquiry was sent (owner, 15 Dec 2026, Release C): "about the enquiry you sent on our website / on our Facebook form / on IndiaMART".
A person who remembers where they asked is more likely to stay on the line, and the call is honest about why it happens. Pure: no database, no network.

Rules, kept by tests/test_opening_source_phrase.py:
  * the phrase names the PLACE only; an enquiry call carries NO offer wording (no price, discount, offer, scheme, "free", "limited time"): that is a separate call with a separate consent;
  * a source with no phrase here (a sheet, a list, a typed-in lead, an unknown tag) gets the plain "your enquiry" line, never a guess;
  * en, te, hi and kn have phrases; the other languages keep the plain line. Telugu is pre-approved by the owner; Hindi and Kannada are for a native reader's wording check (C2 asked).
The Owner's own opening line is never changed: this only fills the DEFAULT line."""

# ruff: noqa: E501

from __future__ import annotations

# the tag of a sandbox call-back to the owner's own phone, which reads no lead facts: the line says "your enquiry"
ANY_ENQUIRY = "enquiry"
# the sources where the PERSON wrote to the business (the same closed list as the database's app.call_back_proof, and `webhook`, a website's own form): for these "your enquiry" is true when there is no phrase for the
# place or the language. A sheet, a file or a typed-in lead is not here: we cannot say they enquired.
WRITTEN_ENQUIRY = frozenset({ANY_ENQUIRY, "website_form", "webhook", "meta_lead_ads", "google_ads", "indiamart", "justdial", "99acres", "magicbricks", "housing", "sulekha", "tradeindia", "email_forward",
                             "click_to_whatsapp", "whatsapp"})

# source tags (lead_sources) -> the place the person sent the enquiry from
PLACE_OF_TAG = {
    "website_form": "website",
    "webhook": "website",
    "meta_lead_ads": "facebook",
    "indiamart": "indiamart",
    "justdial": "justdial",
}

# "I'm calling about the enquiry you sent on <place>. Is this a good time to talk?" per language
PHRASES: dict[str, dict[str, str]] = {
    "en": {
        "website": "I'm calling about the enquiry you sent on our website. Is this a good time to talk?",
        "facebook": "I'm calling about the enquiry you sent on our Facebook form. Is this a good time to talk?",
        "indiamart": "I'm calling about the enquiry you sent on IndiaMART. Is this a good time to talk?",
        "justdial": "I'm calling about the enquiry you sent on JustDial. Is this a good time to talk?",
    },
    "te": {
        "website": "మా website లో మీరు పంపిన ఎంక్వైరీ గురించి కాల్ చేశాను, ఇప్పుడు మాట్లాడొచ్చా?",
        "facebook": "మా Facebook form లో మీరు పంపిన ఎంక్వైరీ గురించి కాల్ చేశాను, ఇప్పుడు మాట్లాడొచ్చా?",
        "indiamart": "IndiaMART లో మీరు పంపిన ఎంక్వైరీ గురించి కాల్ చేశాను, ఇప్పుడు మాట్లాడొచ్చా?",
        "justdial": "JustDial లో మీరు పంపిన ఎంక్వైరీ గురించి కాల్ చేశాను, ఇప్పుడు మాట్లాడొచ్చా?",
    },
    "hi": {
        "website": "हमारी website पर आपने जो पूछताछ भेजी थी, उसके बारे में बात करनी थी, क्या अभी बात कर सकते हैं?",
        "facebook": "हमारे Facebook form पर आपने जो पूछताछ भेजी थी, उसके बारे में बात करनी थी, क्या अभी बात कर सकते हैं?",
        "indiamart": "IndiaMART पर आपने जो पूछताछ भेजी थी, उसके बारे में बात करनी थी, क्या अभी बात कर सकते हैं?",
        "justdial": "JustDial पर आपने जो पूछताछ भेजी थी, उसके बारे में बात करनी थी, क्या अभी बात कर सकते हैं?",
    },
    "kn": {
        "website": "ನಮ್ಮ website ನಲ್ಲಿ ನೀವು ಕಳಿಸಿದ ವಿಚಾರಣೆ ಬಗ್ಗೆ ಕರೆ ಮಾಡಿದ್ದೆ, ಈಗ ಮಾತಾಡಬಹುದಾ?",
        "facebook": "ನಮ್ಮ Facebook form ನಲ್ಲಿ ನೀವು ಕಳಿಸಿದ ವಿಚಾರಣೆ ಬಗ್ಗೆ ಕರೆ ಮಾಡಿದ್ದೆ, ಈಗ ಮಾತಾಡಬಹುದಾ?",
        "indiamart": "IndiaMART ನಲ್ಲಿ ನೀವು ಕಳಿಸಿದ ವಿಚಾರಣೆ ಬಗ್ಗೆ ಕರೆ ಮಾಡಿದ್ದೆ, ಈಗ ಮಾತಾಡಬಹುದಾ?",
        "justdial": "JustDial ನಲ್ಲಿ ನೀವು ಕಳಿಸಿದ ವಿಚಾರಣೆ ಬಗ್ಗೆ ಕರೆ ಮಾಡಿದ್ದೆ, ಈಗ ಮಾತಾಡಬಹುದಾ?",
    },
}


# RC-VISIT1 (21 Dec 2026): a person the shop met and who agreed to a call. The opening says why we call: what they asked at the shop. te, hi, kn, ta, ml, mr are drafts for a native reader.
_VISIT = "visit:"
VISIT_PHRASES: dict[str, str] = {
    "en": "You asked about {asked} at our shop, so I'm calling about that. Is this a good time to talk?",
    "te": "మీరు మా షాప్ లో {asked} గురించి అడిగారు కదా, దాని గురించి కాల్ చేశాను. ఇప్పుడు మాట్లాడొచ్చా?",
    "hi": "आपने हमारी shop पर {asked} के बारे में पूछा था, उसी के लिए कॉल किया है। क्या अभी बात कर सकते हैं?",
    "kn": "ನೀವು ನಮ್ಮ ಶಾಪ್‌ನಲ್ಲಿ {asked} ಬಗ್ಗೆ ಕೇಳಿದ್ರಿ, ಅದಕ್ಕೆ ಕಾಲ್ ಮಾಡಿದ್ದೀನಿ. ಈಗ ಮಾತಾಡಬಹುದಾ?",
    "ta": "நீங்க எங்க கடையில {asked} பத்தி கேட்டீங்க, அதுக்காக கால் பண்றேன். இப்போ பேசலாமா?",
    "ml": "നിങ്ങൾ ഞങ്ങളുടെ കടയിൽ {asked} കുറിച്ച് ചോദിച്ചിരുന്നു, അതിനാണ് വിളിക്കുന്നത്. ഇപ്പോൾ സംസാരിക്കാമോ?",
    "mr": "तुम्ही आमच्या दुकानात {asked} बद्दल विचारलं होतं, त्यासाठी फोन केला आहे. आता बोलता येईल का?",
}


def visit_tag(asked: str) -> str:
    """The source tag of a visit call: it carries what the person asked, to the opening only (memory of one server, never logged and never stored)."""
    return _VISIT + " ".join(asked.replace("{", " ").replace("}", " ").split())[:120]


def asked_of(source_tag: str | None) -> str | None:
    return (source_tag[len(_VISIT):] or None) if source_tag and source_tag.startswith(_VISIT) else None


def number_from(source_tag: str | None) -> str:
    """How the shop has the number of the person it calls: they wrote to it ("enquiry"), gave it at the shop ("visit"), or we cannot say ("unknown")."""
    return "visit" if asked_of(source_tag) is not None else "enquiry" if source_tag in WRITTEN_ENQUIRY else "unknown"


def phrase_for(language: str, source_tag: str | None) -> str | None:
    """The enquiry sentence for this source in this language, or None (the caller keeps the plain "your enquiry" sentence)."""
    asked = asked_of(source_tag)
    if asked is not None:
        return VISIT_PHRASES.get(language, VISIT_PHRASES["en"]).replace("{asked}", asked)
    place = PLACE_OF_TAG.get(source_tag or "")
    return PHRASES.get(language, {}).get(place) if place else None
