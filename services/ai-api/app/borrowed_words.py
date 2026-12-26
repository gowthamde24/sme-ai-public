"""English words inside a Telugu, Hindi or Kannada sentence, read the same in either script. Pure; nothing is spoken from here."""

# ruff: noqa: E501

from __future__ import annotations

import re

# English words a caller says inside a Telugu, Hindi or Kannada sentence. A recogniser (or a person typing) writes them in either script: "ఓనర్ తో మాట్లాడాలి", "owner తో మాట్లాడాలి".
_BORROWED = {
    "call": ("కాల్", "कॉल", "ಕಾಲ್"), "phone": ("ఫోన్", "फोन", "ಫೋನ್"), "number": ("నంబర్", "नंबर", "ನಂಬರ್"), "owner": ("ఓనర్", "ओनर", "ಓನರ್"), "manager": ("మేనేజర్", "मैनेजर", "ಮ್ಯಾನೇಜರ್"),
    "address": ("అడ్రస్", "एड्रेस", "ಅಡ್ರೆಸ್"), "location": ("లొకేషన్", "लोकेशन", "ಲೊಕೇಶನ್"), "shop": ("షాప్", "शॉप", "ಶಾಪ್"), "store": ("స్టోర్", "स्टोर", "ಸ್ಟೋರ್"), "share": ("షేర్", "शेयर", "ಶೇರ್"),
    "report": ("రిపోర్ట్", "रिपोर्ट", "ರಿಪೋರ್ಟ್"),
    "calls": ("కాల్స్", "कॉल्स", "ಕಾಲ್ಸ್"),
    "photo": ("ఫోటో", "फोटो", "ಫೋಟೋ"), "photos": ("ఫోటోస్", "फोटोज", "ಫೋಟೋಸ್"), "whatsapp": ("వాట్సాప్", "व्हाट्सएप", "ವಾಟ್ಸಾಪ್"), "message": ("మెసేజ్", "मैसेज", "ಮೆಸೇಜ್"), "catalogue": ("కేటలాగ్", "कैटलॉग", "ಕ್ಯಾಟಲಾಗ್"),
    "price": ("ప్రైస్", "प्राइस", "ಪ್ರೈಸ್"), "rate": ("రేట్", "रेट", "ರೇಟ್"), "discount": ("డిస్కౌంట్", "डिस्काउंट", "ಡಿಸ್ಕೌಂಟ್"), "offer": ("ఆఫర్", "ऑफर", "ಆಫರ್"), "order": ("ఆర్డర్", "ऑर्डर", "ಆರ್ಡರ್"),
    "delivery": ("డెలివరీ", "डिलीवरी", "ಡೆಲಿವರಿ"), "available": ("అవైలబుల్", "अवेलेबल", "ಅವೈಲಬಲ್"), "booking": ("బుకింగ్", "बुकिंग", "ಬುಕಿಂಗ್"), "book": ("బుక్", "बुक", "ಬುಕ್"), "appointment": ("అపాయింట్‌మెంట్", "अपॉइंटमेंट", "ಅಪಾಯಿಂಟ್‌ಮೆಂಟ್"),
    "colour": ("కలర్", "कलर", "ಕಲರ್"), "color": ("కలర్", "कलर", "ಕಲರ್"), "saree": ("శారీ", "साड़ी", "ಸಾರಿ"), "sarees": ("సారీస్", "साड़ी", "ಸಾರೀಸ್"), "tomorrow": ("టుమారో", "टुमारो", "ಟುಮಾರೋ"), "back": ("బ్యాక్", "बैक", "ಬ್ಯಾಕ್"),
}
_BORROWED_RE = re.compile(rf"(?<![A-Za-z])(?:{'|'.join(_BORROWED)})(?![A-Za-z])", re.IGNORECASE)
_SCRIPTS = (re.compile("[\u0c00-\u0c7f]"), re.compile("[\u0900-\u097f]"), re.compile("[\u0c80-\u0cff]"))


_JOINED = re.compile("(?<=[A-Za-z0-9])[-\u2010\u2011\u2013](?=[\u0900-\u097f\u0c00-\u0cff])")


def without_hyphens(text: str) -> str:
    """A recogniser joins an Indian ending to an English word or a number with a hyphen ("manager-తో", "11-కి", "color-ನಲ್ಲಿದೆಯಾ"): a space instead, as every rule of a call reads it."""
    return _JOINED.sub(" ", text)


def in_its_letters(text: str) -> str:
    """The text with those English words in the letters of the rest of the sentence, so that a word list written for them finds them ("call मत करना" -> "कॉल मत करना"). A sentence without Telugu, Hindi or Kannada letters stays as it is."""
    counts = [len(script.findall(text)) for script in _SCRIPTS]
    if not any(counts):
        return text
    at = counts.index(max(counts))
    return _BORROWED_RE.sub(lambda m: _BORROWED[m.group().casefold()][at], text)
