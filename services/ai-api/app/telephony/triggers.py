"""What a caller says that ends or changes a call, in code (job phone-calls part 3): "do not call me again", and the greeting of a voicemail or a phone menu. Plain word lists per language, matched on the lower-cased,
NFC-normalised text; a miss means the model's ordinary conversation goes on (the assistant is also told to stop when asked), a hit acts at once. The lists are data and every entry is pinned by a test."""

# ruff: noqa: E501
from __future__ import annotations

import re
import unicodedata

_STOP_LATIN = re.compile(
    r"\b(?:(?:do not|don't|dont|never|stop)\s+(?:call|phone|ring|disturb|contact)(?:ing)?(?:\s+me)?(?:\s+again)?|stop\s+calling|remove\s+(?:my|this)\s+(?:number|name)|take\s+me\s+off|"
    r"(?:call|phone)\s+(?:me\s+)?(?:again|back)\s+(?:never|no)|no\s+more\s+calls|(?:call|phone)\s+cheyakandi|call\s+cheyoddu|phone\s+mat\s+karo|call\s+mat\s+karo|disturb\s+mat\s+karo)\b"
)
_STOP_INDIAN = (
    "కాల్ చేయకండి", "కాల్ చేయొద్దు", "కాల్ చెయ్యొద్దు", "ఫోన్ చేయకండి", "ఫోన్ చేయొద్దు", "మళ్ళీ కాల్ చేయకండి", "మళ్లీ కాల్ చేయకండి", "నంబర్ తీసేయండి", "డిస్టర్బ్ చేయకండి",
    "कॉल मत करो", "कॉल मत करना", "फोन मत करो", "फोन मत करना", "दोबारा कॉल मत", "दुबारा फोन मत", "नंबर हटा", "परेशान मत करो", "कॉल नहीं करना",
    "ಕಾಲ್ ಮಾಡಬೇಡಿ", "ಫೋನ್ ಮಾಡಬೇಡಿ", "ಮತ್ತೆ ಕಾಲ್ ಮಾಡಬೇಡಿ", "ನಂಬರ್ ತೆಗೆದುಹಾಕಿ", "ತೊಂದರೆ ಕೊಡಬೇಡಿ",
    "அழைக்காதீர்கள்", "போன் பண்ணாதீங்க", "கால் பண்ணாதீங்க", "மீண்டும் அழைக்காதீர்கள்", "நம்பரை நீக்குங்க",
    "വിളിക്കരുത്", "വിളിക്കല്ലേ", "ഫോൺ ചെയ്യരുത്", "നമ്പർ ഒഴിവാക്കൂ",
    "कॉल करू नका", "फोन करू नका", "पुन्हा कॉल करू नका", "पुन्हा फोन करू नका", "नंबर काढून टाका", "त्रास देऊ नका",   # Marathi (job M1, drafts)
)
# the way it is said and written on calls, "call" in English letters inside Telugu (30 Nov 2026) ...
_STOP_MIXED = re.compile(r"(?:call|phone|కాల్|ఫోన్)\s*(?:చేయొద్దు|చెయ్యొద్దు|చేయద్దు|చేయవద్దు|చేయకండి|చెయ్యకండి)")
_NOT_NOW = ("ఇప్పుడు", "ఇప్పుడే", "తర్వాత", "తరువాత", "తరవాత", "later")   # ... but "not now, call later" is not "never again"
_VOICEMAIL_LATIN = re.compile(
    r"\b(?:leave\s+(?:a|your)\s+message|after\s+the\s+(?:tone|beep)|at\s+the\s+(?:tone|beep)|voice\s?mail|mail\s?box|(?:is|are)\s+(?:not\s+available|unavailable|switched\s+off|out\s+of\s+(?:coverage|reach))|"
    r"(?:number|subscriber)\s+you\s+(?:have\s+)?(?:dialled|dialed|called)|cannot\s+be\s+reached|not\s+reachable|please\s+record)\b"
)
_VOICEMAIL_INDIAN = (
    "బీప్ శబ్దం", "మీరు డయల్ చేసిన", "అందుబాటులో లేరు", "స్విచ్ ఆఫ్", "సందేశం వదలండి",
    "आपके द्वारा डायल किया गया", "उपलब्ध नहीं है", "स्विच ऑफ", "बीप के बाद", "संदेश छोड़ें", "पहुँच से बाहर",
    "ನೀವು ಡಯಲ್ ಮಾಡಿದ", "ಲಭ್ಯವಿಲ್ಲ", "ಸ್ವಿಚ್ ಆಫ್", "ಸಂದೇಶ ಬಿಡಿ",
    "நீங்கள் அழைத்த", "தொடர்பு கொள்ள முடியவில்லை", "ஸ்விட்ச் ஆஃப்", "ബീപ്പ്", "നിങ്ങൾ വിളിച്ച", "ലഭ്യമല്ല",
    "तुम्ही डायल केलेला", "उपलब्ध नाही", "संदेश ठेवा", "बीपनंतर", "संपर्क क्षेत्राबाहेर",   # Marathi (job M1, drafts; "स्विच ऑफ" is already above)
)
# "let me talk to a person" (owner, 5 Nov 2026; calls-like-a-pro part 4): the caller asks for a human, the owner or the manager; the call hands over (the team calls back)
_PERSON_LATIN = re.compile(
    r"\b(?:(?:talk|speak)\s+(?:to|with)\s+(?:a\s+|some\s?one\s+|an?\s+)?(?:real\s+)?(?:person|human|someone|somebody|owner|manager|staff|team|boss|sales\s?person)|"
    r"(?:connect|transfer|put)\s+me\s+(?:to|through|with)|(?:i\s+want|give\s+me|get\s+me)\s+(?:a\s+|the\s+)?(?:person|human|owner|manager)|"
    r"(?:manager|owner)\s+(?:ki|ko)\s+(?:phone|call)|(?:manager|owner|insaan)\s+se\s+baat|manishi\s+tho\s+matladali)\b"
)
_PERSON_INDIAN = (
    "మనిషితో మాట్లాడాలి", "మనిషితో మాట్లాడతాను", "ఓనర్ తో మాట్లాడాలి", "ఓనర్‌తో మాట్లాడాలి", "మేనేజర్ తో మాట్లాడాలి", "మేనేజర్‌తో మాట్లాడాలి", "ఎవరైనా మనిషి", "మీ ఓనర్ కి ఇవ్వండి",
    "किसी इंसान से बात", "इंसान से बात", "मैनेजर से बात", "मालिक से बात", "ओनर से बात", "किसी आदमी से बात",
    "ಮನುಷ್ಯರ ಜೊತೆ ಮಾತಾಡ", "ಮ್ಯಾನೇಜರ್ ಜೊತೆ ಮಾತಾಡ", "ಮಾಲೀಕರ ಜೊತೆ ಮಾತಾಡ", "ಓನರ್ ಜೊತೆ ಮಾತಾಡ",
    "மனிதரிடம் பேச", "மேனேஜரிடம் பேச", "ஓனரிடம் பேச", "മനുഷ്യനോട് സംസാരിക്കണം", "മാനേജരോട് സംസാരിക്കണം",
    "माणसाशी बोल", "मॅनेजरशी बोल", "मालकाशी बोल", "ओनरशी बोल",   # Marathi (job M1, drafts): "माणसाशी बोलायचं आहे", "मॅनेजरशी बोलायचं आहे" ...
)
_REAL_PERSON = re.compile(r"\b(?:real|actual)\s+(?:person|human)\b")   # "a real person": a request, unless it is the identity question ("are you a real person?")
_ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍⁠﻿"))


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text).translate(_ZERO_WIDTH).lower()


def stop_requested(text: str) -> bool:
    """The caller asks not to be called again."""
    return refusal_kind(text) == "stop"


# ---- the safe side wins (30 Nov 2026) ----------------------------------------------------------------------------------------------------------
# The recogniser can turn "do NOT call again" into "call again" (one syllable). So a total refusal ("I don't want anything") said in the same breath as any word for calling counts as "do not call",
# and any weaker mix of a refusal and calling is asked about once. Every language the assistant speaks.
_TOTAL_REFUSAL = (
    r"నాకు?\s*(?:ఏ(?:మీ|మి|వీ|వి)?\s*|ఇక\s*)?వద్ద", r"నాకే(?:మీ|మి|వీ|వి)\s*వద్ద", r"నాకు\s*అక్కర్లేదు",
    r"\bnaaku?\s+(?:emi\s+|em\s+|evi\s+)?vadd",
    r"(?:मुझे\s+)?कुछ\s+(?:भी\s+)?नहीं\s+चाहिए", r"मुझे\s+नहीं\s+चाहिए", r"\bkuch\s+(?:bhi\s+)?nahin?\s+chahiye\b",
    r"\bnot\s+interested\b", r"\b(?:don't|dont|do\s+not)\s+(?:want|need)\s+(?:anything|any\s+of\s+(?:this|it))\b",
    r"ನನಗೆ\s*(?:ಏನೂ\s*)?(?:ಬೇಡ|ಬೇಕಾಗಿಲ್ಲ)", r"எனக்கு\s*(?:எதுவும்\s*|ஒன்றும்\s*)?(?:வேண்டாம்|தேவையில்லை)", r"எனக்குத்\s*தேவையில்லை",
    r"എനിക്ക്\s*(?:ഒന്നും\s*)?(?:വേണ്ട|ആവശ്യമില്ല)", r"मला\s*(?:काही\s*)?नको",
)
_REFUSAL = (
    r"వద్దు|వద్దండి|వద్దండీ|అక్కర్లేదు|అవసరం\s*లేదు", r"नहीं\s+चाहिए|ज़रूरत\s+नहीं|जरूरत\s+नहीं", r"\bnot\s+interested\b|\bno\s+need\b|\b(?:don't|dont|do\s+not)\s+(?:want|need)\b",
    r"ಬೇಡ|ಬೇಕಾಗಿಲ್ಲ", r"வேண்டாம்|தேவையில்லை", r"വേണ്ട|ആവശ്യമില്ല", r"नको|गरज\s+नाही",
)
_CALLING = r"\bcall|\bphone|\bring\b|కాల్|ఫోన్|कॉल|फोन|ಕಾಲ್|ಫೋನ್|கால்|போன்|அழை|കോൾ|ഫോൺ|വിളി"
_LATER = r"\b(?:later|tomorrow|evening|morning|afterwards|after|now|today|busy)\b|తర్వాత|తరువాత|తరవాత|రేపు|సాయంత్రం|ఇప్పుడు|अभी|बाद\s+में|कल|शाम|ನಂತರ|ನಾಳೆ|ಈಗ|அப்புறம்|நாளை|பிறகு|இப்போ|പിന്നെ|നാളെ|ഇപ്പോൾ|नंतर|उद्या|आत्ता"
_TOTAL_RE, _REFUSAL_RE = re.compile("|".join(_TOTAL_REFUSAL)), re.compile("|".join(_REFUSAL))
_CALLING_RE, _LATER_RE = re.compile(_CALLING), re.compile(_LATER)
# the assistant's own words that promise no more calls: what it said must be what is recorded
_WONT_CALL = re.compile(
    r"\b(?:we|i)(?:\s+will\s+not|\s+won't|\s+shall\s+not|'ll\s+not|\s+will\s+never)\s+(?:call|phone|ring|disturb|contact)\s+(?:you\b)?"
    r"|(?:call|phone|కాల్|ఫోన్)\s*(?:చేయం|చేయము|చెయ్యం|చెయ్యము|చేయను|చెయ్యను|చేయమండీ|చేయమండి)(?![\u0C00-\u0C7F])"
    r"|(?:call|phone|कॉल|फोन)\s*(?:नहीं\s*(?:करेंगे|करूँगी|करूंगी|करूँगा|करूंगा))|(?:नहीं)\s*(?:call|कॉल|फोन)\s*(?:करेंगे|करूँगी|करूंगी|करूँगा|करूंगा)"
    r"|(?:call|ಕಾಲ್|ಫೋನ್)\s*(?:ಮಾಡಲ್ಲ|ಮಾಡುವುದಿಲ್ಲ|ಮಾಡೋದಿಲ್ಲ)|(?:call|கால்|போன்)\s*(?:பண்ண\s*மாட்டோம்|பண்ண\s*மாட்டேன்)|அழைக்க\s*மாட்டோம்"
    r"|(?:call\s*ചെയ്യില്ല|വിളിക്കില്ല)|(?:call|कॉल|फोन)\s*(?:करणार\s*नाही|करत\s*नाही)",
    re.IGNORECASE,
)
# the answer to "shall we not call you again?"
_YES = re.compile(r"^\W*(?:yes|yeah|yep|correct|right|అవును|ఔను|हाँ|हां|जी\s+हाँ|ಹೌದು|ஆமா|ஆமாம்|അതെ|हो)(?![\w\u0900-\u0D7F])", re.IGNORECASE)
_DO_CALL = re.compile(r"(?:call|phone)\s*(?:me\b|చేయండి|చెయ్యండి|చేయొచ్చు|कीजिए|करिए|करो|ಮಾಡಿ|பண்ணுங்க)|\b(?:you\s+can|please)\s+call\b|కాల్\s*(?:చేయండి|చెయ్యండి|చేయొచ్చు)|कॉल\s*(?:कीजिए|करिए|करो|कर\s+सकते)|ಕಾಲ್\s*ಮಾಡಿ|விளிக்கலாம்|വിളിച്ചോളൂ", re.IGNORECASE)


def refusal_kind(text: str) -> str | None:
    """"stop": do not call again (the stated forms, or a total refusal in the same breath as any word for calling); "unsure": a refusal and calling are mixed in a way that is not clear, so ask once;
    None: neither (a "not now, call later" without a refusal, an ordinary "no")."""
    t = _norm(text)
    if _STOP_LATIN.search(t) or any(w in t for w in _STOP_INDIAN) or (_STOP_MIXED.search(t) and not any(_norm(w) in t for w in _NOT_NOW)):
        return "stop"
    if not _CALLING_RE.search(t):
        return None
    if _TOTAL_RE.search(t):
        return "unsure" if _LATER_RE.search(t) else "stop"
    if _REFUSAL_RE.search(t) and not _LATER_RE.search(t):
        return "unsure"
    return None


def confirm_answer(text: str) -> str:
    """The caller's answer to "shall we not call you again?": "stop" (yes, or any refusal), "call_ok" (clearly asks to be called), "unsure" (anything else)."""
    t = _norm(text)
    if _DO_CALL.search(t) and not _REFUSAL_RE.search(t) and not _STOP_MIXED.search(t) and not _STOP_LATIN.search(t) and not _YES.search(t):
        return "call_ok"
    if _YES.search(t) or _REFUSAL_RE.search(t) or refusal_kind(t) == "stop":
        return "stop"
    return "unsure"


def says_wont_call(reply: str) -> bool:
    """The assistant's reply tells the caller that we will not call them again."""
    return bool(_WONT_CALL.search(_norm(reply)))


def voicemail_greeting(text: str) -> bool:
    """The "person" is a mailbox, a network message or a phone menu."""
    t = _norm(text)
    return bool(_VOICEMAIL_LATIN.search(t)) or any(w in t for w in _VOICEMAIL_INDIAN)


def person_asked_explicitly(text: str) -> bool:
    """The caller asks to TALK to a human (a person, the owner, the manager): always a hand-over, even when the sentence also says "human"."""
    t = _norm(text)
    return bool(_PERSON_LATIN.search(t)) or any(_norm(w) in t for w in _PERSON_INDIAN)


def person_requested(text: str) -> bool:
    """Any request for a person: the explicit ones, or "a real person" (the caller checks the identity question first for that one)."""
    return person_asked_explicitly(text) or bool(_REAL_PERSON.search(_norm(text)))
