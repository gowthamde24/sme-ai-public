# ruff: noqa: E501
"""The built-in "assistant is away" sentences: what is sent when the Owner switched the reply on and saved no text for the language (docs/contracts/away-reply.md). Plain, no price, no promise of a time,
no name. Everyday spoken words since 27 Dec 2026: te, hi and kn are DRAFTS (owner approved unread, 24 Dec 2026) until a native reader has read them."""

from __future__ import annotations

from typing import Any

# DRAFT te, hi, kn: these words were not yet read by a native speaker.
DEFAULTS: dict[str, str] = {
    "en": "Thank you for your message. We are not available right now; we will reply as soon as we open.",
    "te": "Message చేసినందుకు thank you అండి. ఇప్పుడు మేము reply ఇవ్వలేకపోతున్నాం. Open అవ్వగానే మీకు reply ఇస్తాం.",
    "hi": "मैसेज करने के लिए थैंक्यू। अभी हम जवाब नहीं दे पा रहे हैं। खुलते ही आपको रिप्लाई करेंगे।",
    "kn": "ಮೆಸೇಜ್ ಮಾಡಿದ್ದಕ್ಕೆ ಥ್ಯಾಂಕ್ಸ್. ಈಗ ನಮಗೆ ರಿಪ್ಲೈ ಮಾಡೋಕೆ ಆಗ್ತಿಲ್ಲ. ಓಪನ್ ಆದ ತಕ್ಷಣ ನಿಮಗೆ ರಿಪ್ಲೈ ಮಾಡ್ತೀವಿ.",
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
