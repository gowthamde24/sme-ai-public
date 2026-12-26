"""The word "WhatsApp" as recognisers write it in Telugu, Hindi, Kannada and Latin letters, written one way (26 Dec 2026). A rule for the sounds, not a list: "వాట్స్ యాప్", "వాట్సాప్కి", "व्हाट्सअप", "वाट्स ऐप", "ವಾಟ್ಸ್ ಆಪ್", "watsapp".
A case ending written onto it is parted from it ("వాట్సాప్లో" is "whatsapp లో")."""

# ruff: noqa: E501

from __future__ import annotations

import re

_FORMS = re.compile(
    r"\b(?:wh?att?s?app?|wh?att? ?s app?)(?=\b|[^a-z])"
    r"|వా?ట్[సస]్? ?(?:్?యా|ా?అ|ఆ|ా)?ప్?(?:ప్)?ు?(?![\u0c3e-\u0c4d])"
    r"|व(?:्ह)?[ाॉ]?ट्?स्? ?(?:ए|ऐ|अ|आ|ऍ|ॅ|ै|े|ा|्?या)?प(?:्प)?(?![\u0900-\u0963])"
    r"|ವಾ?ಟ್ಸ್? ?(?:್?ಯಾ|ಆ|ಅ|ಾ)?ಪ್?(?:ಪ್)?ು?(?![\u0cbe-\u0ccd])",
    re.IGNORECASE,
)


def one_way(text: str) -> str:
    """The same text with every spelling of it written "whatsapp"."""
    return " ".join(_FORMS.sub(" whatsapp ", text).split()) if text else text


# ---- what else goes by WhatsApp: a request or a promise about one of these is not about photos ----------------------------------------------------------------
def _words(latin: str, te: str, hi: str, kn: str) -> str:
    return rf"\b(?:{latin})s?\b|(?<![\u0c00-\u0c7f])(?:{te})|(?<![\u0900-\u0963])(?:{hi})|(?<![\u0c80-\u0cff])(?:{kn})"


# a paper, a place, a link: once one of these was spoken of, "send it on WhatsApp" is about it
_PAPER = _words(
    r"add?ress?e?|location|map|route|direction|link|web ?site|bill|invoice|receipt|quotation|quote|estimate|detail|info|information|report|video|appointment|booking|document|pdf|form|certificate|prescription|syllabus|payment|upi|qr|scanner|"
    r"account|paper|plan|tracking|parcel|courier|chirunama|vivaralu|vilasa|jaa?nkari|visit details",
    "అడ్రస్|అడ్రెస్|చిరునామా|లొకేషన్|లోకేషన్|మ్యాప్|రూట్|లింక్|వెబ్|బిల్(?!్?డ)|ఇన్వాయిస్|రసీదు|రిసీట్|రిసిప్ట్|కొటేషన్|ఎస్టిమేట్|వివరా|డిటైల్|డీటైల్|డీటెయిల్|డిటెయిల్|సమాచార|రిపోర్ట్|వీడియో|అపాయింట్|బుకింగ్|డాక్యుమెంట్|ప్రిస్క్రిప్షన్|సిలబస్|పేమెంట్|అకౌంట్|స్కానర్|పేపర్|ప్లాన్|ట్రాకింగ్|పార్సెల్|పార్సిల్|కొరియర్",
    "एड्रेस|अड्रेस|पता(?! (?:नहीं|नही|है))|लोकेशन|मैप|रूट|लिंक|बिल(?!्?(?:कुल|ड))|रसीद|कोटेशन|एस्टीमेट|जानकारी|डिटेल|डीटेल|रिपोर्ट|वीडियो|विडियो|अपॉइंटमेंट|बुकिंग|डॉक्यूमेंट|फॉर्म|सिलेबस|पेमेंट|अकाउंट|स्कैनर|पेपर|कागज|प्लान|वजन|ट्रैक|पार्सल|कूरियर|कुरियर",
    "ಅಡ್ರೆಸ್|ಅಡ್ರಸ್|ವಿಳಾಸ|ಲೊಕೇಶನ್|ಲೊಕೇಷನ್|ಲೋಕೇಶನ್|ಮ್ಯಾಪ್|ಲಿಂಕ್|ಬಿಲ್(?!್?ಡ)|ರಸೀದಿ|ಕೊಟೇಶನ್|ವಿವರ|ಡೀಟೇಲ್|ಡಿಟೇಲ್|ಮಾಹಿತಿ|ರಿಪೋರ್ಟ್|ವಿಡಿಯೋ|ವೀಡಿಯೋ|ವೀಡಿಯೊ|ಅಪಾಯಿಂಟ್|ಬುಕಿಂಗ್|ಫಾರ್ಮ್|ಪೇಮೆಂಟ್|ಅಕೌಂಟ್|ಪೇಪರ್|ಪ್ಲಾನ್|ಪಾರ್ಸೆಲ್|ಕೊರಿಯರ್",
)
_ELSE = _PAPER + "|" + _words(
    r"price ?list|price|rate|cost|charge|emi|amount|fee|discount|offer|message|msg|sms|text message|voice note|audio|order|delivery|timing|time|weight|calendar|measurement|confirmation|token|ticket|resume|otp|password|reminder|marks|result|feedback|review|complaint|warranty|reply|name|contact|list|recipe|"
    r"dhara|dharalu|retu|retlu|daam|kee?mat|bhaav|bele|whatsapp (?:call|status|group|channel|story)",
    "ధర|ఛార్జ|చార్జ|రేటు|రేట్|ప్రైస్|ఖరీద|ఫీజ|ఫీస|డిస్కౌంట్|ఆఫర్|అమౌంట్|డబ్బు|మెసేజ|సందేశ|వాయిస్|ఆడియో|ఆర్డర్|డెలివరీ|టైమింగ్|టైమ్|టైం|సమయం|బరువు|వెయిట్|కొలత|కన్ఫర్మ్|టోకెన్|పేరు|లిస్ట్|రిప్లై|కాంటాక్ట్|స్టేటస్|గ్రూప్|మార్క్|రిమైండర్|హాయ్",
    "दाम|चार्ज|रेट|कीमत|प्राइस|भाव|फीस|ऑफर|डिस्काउंट|पैसे|मैसेज|मेसेज|संदेश|वॉइस|वॉयस|ऑडियो|ऑर्डर|डिलीवरी|टाइमिंग|टाइम|समय|नाप|कन्फर्म|टोकन|नाम|लिस्ट|रिप्लाई|स्टेटस|ग्रुप|हाय",
    "ಬೆಲೆ|ಚಾರ್ಜ್|ರೇಟ್|ದರ(?![\u0c80-\u0cff])|ಪ್ರೈಸ್|ಫೀಸ್|ಆಫರ್|ಹಣ|ಮೆಸೇಜ್|ಸಂದೇಶ|ಆಡಿಯೋ|ಆರ್ಡರ್|ಡೆಲಿವರಿ|ಟೈಮಿಂಗ್|ಟೈಮ್|ಟೈಂ|ಸಮಯ|ತೂಕ|ಅಳತೆ|ಕನ್ಫರ್ಮ್|ಟೋಕನ್|ಹೆಸರು|ಲಿಸ್ಟ್|ರಿಪ್ಲೈ|ಸ್ಟೇಟಸ್|ಗ್ರೂಪ್",
)
_NUMBER = r"(?:number|nambar|నంబర్|నెంబర్|नंबर|नम्बर|ನಂಬರ್)"
# a number that things go TO is no number that is asked for
_TO_A_NUMBER = re.compile(
    rf"(?:\b(?:this|same|my|that|ee|ide|naa?|maa?|is|isi|mere|nanna)|ఈ|ఇదే|నా|మా|इस|इसी|मेरे|हमारे|ಈ|ಇದೇ|ನನ್ನ|ನಮ್ಮ) (?:same |whatsapp |phone |mobile )*{_NUMBER}[\u0900-\u0dff]*|(?:\b(?:to|on) (?:the |your )?)?{_NUMBER}(?: ?(?:కి|కే|కు|లో|పై|पर|पे|ಗೆ|ಗೇ|ಗೇನೇ)(?![\u0900-\u0dff])| (?:ki|ke|ku|lo|par|pe|ge)\b)", re.IGNORECASE)
_ELSE_RX = re.compile(f"{_ELSE}|{_NUMBER}", re.IGNORECASE)
_PAPER_RX = re.compile(_PAPER, re.IGNORECASE)


def to_a_number(line: str) -> str:
    """The line without the number that things are to go to ("to this number", "నా నంబర్ కి"), and without "my" before WhatsApp."""
    return re.sub(r"(?:(?<!\S)(?:to )?(?:my|naa?|mere|nanna|నా|మా|मेरे|हमारे|ನನ್ನ|ನಮ್ಮ) )(?=whatsapp)", "", _TO_A_NUMBER.sub(lambda m: " whatsapp " if "whatsapp" in m[0] else " ", line))


def something_else(line: str) -> bool:
    """Is an address, a price, a message, a number ... named in this line (already in lower case and `one_way`)?"""
    return _ELSE_RX.search(_TO_A_NUMBER.sub(" ", line)) is not None


def a_paper(line: str) -> bool:
    return _PAPER_RX.search(line) is not None
