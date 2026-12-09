# ruff: noqa: E501
"""The built-in "assistant is away" sentences: what is sent when the Owner switched the reply on and saved no text for the language (docs/contracts/away-reply.md). Plain, no price, no promise of a time,
no name. Telugu is checked by a native reader through the owner; Hindi and Kannada are DRAFTS marked here until a native reader has read them (the owner's rule for those languages)."""

from __future__ import annotations

from typing import Any

# DRAFT hi, kn: not yet read by a native speaker.
DEFAULTS: dict[str, str] = {
    "en": "Thank you for your message. We are not available right now; the shop will reply as soon as it opens.",
    "te": "మీ మెసేజ్ కి ధన్యవాదాలు అండీ. ప్రస్తుతం మేము అందుబాటులో లేము. షాప్ తెరిచిన వెంటనే మీకు రిప్లై ఇస్తాం.",
    "hi": "आपके संदेश के लिए धन्यवाद। अभी हम उपलब्ध नहीं हैं। दुकान खुलते ही हम आपको जवाब देंगे।",
    "kn": "ನಿಮ್ಮ ಸಂದೇಶಕ್ಕೆ ಧನ್ಯವಾದಗಳು. ಈಗ ನಾವು ಲಭ್ಯವಿಲ್ಲ. ಅಂಗಡಿ ತೆರೆದ ತಕ್ಷಣ ನಿಮಗೆ ಉತ್ತರಿಸುತ್ತೇವೆ.",
}
LANGUAGES = ("en", "te", "hi", "kn", "ta", "ml", "mr")
MAX_CHARS = 500


def choose(texts: Any, main_language: str | None) -> tuple[str, str]:
    """(text, language) to send: the Owner's text in the workspace's main language, else the Owner's English text, else the built-in sentence for the main language, else the built-in English one."""
    saved: dict[str, str] = {k: v.strip() for k, v in texts.items() if isinstance(v, str) and v.strip()} if isinstance(texts, dict) else {}
    main = main_language if main_language in LANGUAGES else "en"
    if main in saved:
        return saved[main], main
    if "en" in saved:
        return saved["en"], "en"
    if main in DEFAULTS:
        return DEFAULTS[main], main
    return DEFAULTS["en"], "en"
