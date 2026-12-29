"""The one line that goes with the photos (send-on-request). English, Telugu, Hindi and Kannada; the rest get English. Spoken Telugu with English business words (the owner pre-approved Telugu wording, 25 Nov);
no price, no promise, no "available": only that the photos are here. The item name is the business's own catalogue name."""

# ruff: noqa: E501

from __future__ import annotations

PHOTOS = {
    "en": "Here are the photos of {item}.",
    "te": "{item} photos పంపిస్తున్నాం అండీ.",
    "hi": "{item} की photos ये रहीं।",
    "kn": "{item} ಫೋಟೋಸ್ ಇಲ್ಲಿವೆ.",
}
CATALOGUE = {
    "en": "Here is a look at our catalogue. Tell us which one you like.",
    "te": "మా catalogue ఇదిగో అండీ. ఏది నచ్చిందో చెప్పండి.",
    "hi": "ये रहा हमारा catalogue। बताइए कौन सा पसंद आया।",
    "kn": "ನಮ್ಮ ಕ್ಯಾಟಲಾಗ್ ಇಲ್ಲಿದೆ. ಯಾವುದು ಇಷ್ಟ ಆಯ್ತು ಹೇಳಿ.",
}


def language_of(language: str) -> str:
    return language if language in PHOTOS else "en"


def caption(kind: str, language: str, item_name: str) -> tuple[str, str, str]:
    """(the line, its language, its English gloss or '' when it is English)."""
    lang = language_of(language)
    table = PHOTOS if kind == "photos" else CATALOGUE
    text = table[lang].replace("{item}", item_name)
    gloss = "" if lang == "en" else table["en"].replace("{item}", item_name)
    return text, lang, gloss
