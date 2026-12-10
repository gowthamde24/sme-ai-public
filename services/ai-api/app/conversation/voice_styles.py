# ruff: noqa: E501
"""Ready-made voice styles and a loudness choice (10 Dec 2026; docs/contracts/voice-styles-ui.md). Behind the API flag `VOICE_STYLES` (off by default).

The owner (10 Dec 2026): no "Adjust" of pitch and the rest; instead a few styles NAMED BY US, and for every voice one more choice, how loud. A style is a closed word; the server turns it into the engine's own settings, per engine
(Sarvam, Cartesia) and per language, so the web never sends a pace, a pitch or a temperature. A style changes the VOICE's delivery only: the words the assistant says stay the workspace's own speaking tone ("How your assistant speaks").

The numbers are the ones already in use (`style_voice.STYLE_VOICE`, the three quick presets of voices.json) plus the NATURAL sound measured on the owner's landing samples of 10 Dec 2026 (see NATURAL_*). Every value is clamped to the
engine's documented range by `style_voice.clamp`. Loudness is NOT the engine's volume: `app/voice/loudness.py` levels every voice after the engine, so the choice is a gain on that level (`LOUDNESS_DB`)."""

from __future__ import annotations

from typing import Any

from app.conversation import style_voice

STYLE_IDS: tuple[str, ...] = ("natural", "warm", "calm", "brisk", "clear")
DEFAULT_STYLE = "natural"
LOUDNESS_IDS: tuple[str, ...] = ("soft", "normal", "loud")
LOUDNESS_DB: dict[str, float] = {"soft": -4.0, "normal": 0.0, "loud": 4.0}   # a gain after the one level every voice has (the limiter still holds every peak)

# The words on the screen: English, Telugu, Hindi, Kannada (drafts for a native read, like the other new words; the owner chooses the final names at review).
LABELS: dict[str, dict[str, str]] = {
    "natural": {"en": "Natural", "te": "నేచురల్", "hi": "नेचुरल", "kn": "ನ್ಯಾಚುರಲ್"},
    "warm": {"en": "Warm", "te": "వార్మ్", "hi": "वार्म", "kn": "ವಾರ್ಮ್"},
    "calm": {"en": "Calm", "te": "ప్రశాంతం", "hi": "शांत", "kn": "ಶಾಂತ"},
    "brisk": {"en": "Brisk", "te": "చురుకు", "hi": "तेज़", "kn": "ಚುರುಕು"},
    "clear": {"en": "Clear", "te": "క్లియర్", "hi": "साफ़", "kn": "ಕ್ಲಿಯರ್"},
}
BLURBS: dict[str, dict[str, str]] = {
    "natural": {"en": "The way the voice speaks on its own.", "te": "వాయిస్ సహజంగా మాట్లాడే తీరు.", "hi": "आवाज़ जैसे अपने आप बोलती है।", "kn": "ಧ್ವನಿ ತನ್ನಷ್ಟಕ್ಕೆ ಮಾತನಾಡುವ ರೀತಿ."},
    "warm": {"en": "Friendly and a little brighter.", "te": "స్నేహంగా, కొంచెం ఉత్సాహంగా.", "hi": "दोस्ताना और थोड़ी खिली हुई।", "kn": "ಸ್ನೇಹದಿಂದ, ಸ್ವಲ್ಪ ಉತ್ಸಾಹದಿಂದ."},
    "calm": {"en": "Slower and softer, for a worried caller.", "te": "నెమ్మదిగా, మృదువుగా.", "hi": "धीमी और नरम, घबराए हुए ग्राहक के लिए।", "kn": "ನಿಧಾನವಾಗಿ, ಮೃದುವಾಗಿ."},
    "brisk": {"en": "Quicker, to the point.", "te": "త్వరగా, విషయానికి.", "hi": "तेज़ और सीधी बात।", "kn": "ತ್ವರಿತವಾಗಿ, ವಿಷಯಕ್ಕೆ."},
    "clear": {"en": "Even and professional.", "te": "స్థిరంగా, ప్రొఫెషనల్‌గా.", "hi": "सधी हुई और प्रोफ़ेशनल।", "kn": "ಸ್ಥಿರವಾಗಿ, ವೃತ್ತಿಪರವಾಗಿ."},
}
LOUDNESS_LABELS: dict[str, dict[str, str]] = {
    "soft": {"en": "Softer", "te": "మెల్లగా", "hi": "धीमी", "kn": "ಮೆಲ್ಲಗೆ"},
    "normal": {"en": "Normal", "te": "సాధారణం", "hi": "सामान्य", "kn": "ಸಾಮಾನ್ಯ"},
    "loud": {"en": "Louder", "te": "గట్టిగా", "hi": "तेज़ आवाज़", "kn": "ಗಟ್ಟಿಯಾಗಿ"},
}

# NATURAL, measured: the 40 landing samples of 10 Dec 2026 (~/Desktop/stack19-samples/landing-10-per-language/manifest.json) used, for every voice, the engine's own sound: Cartesia speed 1.0 (one voice, te-pavan, 0.94), Sarvam pace 1.0
# with temperature 0.72 (Hindi) and 0.70 (Kannada), and nothing at all for the English Sarvam voices. Natural is therefore "the engine's own sound" with those few exceptions. 18 of the 40 files carry the owner's approval mark in the manifest.
NATURAL_TEMPERATURE: dict[str, float] = {"hi": 0.72, "kn": 0.70}   # Sarvam voices only, by language
NATURAL_VOICE_SPEED: dict[str, float] = {"te-pavan": 0.94}        # Cartesia, by voice: a factor on the workspace speed

# What each other style sends, in the keys of style_voice.STYLE_VOICE (pace/pitch/loudness/temperature for Sarvam, speed/volume/emotion for Cartesia). calm, brisk and clear are the existing speaking styles' delivery without their loudness
# numbers (the loudness is its own choice); warm is the approved "Warm" quick preset (pitch 0.15, temperature 0.7) with a slightly slower Cartesia pace.
_LOUDNESS_KEYS = ("loudness", "volume")


def _delivery_of(speaking_style: str) -> dict[str, dict[str, Any]]:
    return {family: {k: v for k, v in numbers.items() if k not in _LOUDNESS_KEYS} for family, numbers in style_voice.STYLE_VOICE[speaking_style].items()}


DELIVERY: dict[str, dict[str, dict[str, Any]]] = {
    "natural": {"sarvam": {}, "cartesia": {}},   # filled per language and voice by settings_for
    "warm": {"sarvam": {"pitch": 0.15, "temperature": 0.7}, "cartesia": {"speed": 0.97}},
    "calm": _delivery_of("calm_caring"),
    "brisk": _delivery_of("quick"),
    "clear": _delivery_of("professional"),
}


def settings_for(style: str | None, family: str, language: str, voice_id: str = "") -> dict[str, Any]:
    """The engine settings of `style` for `family` ("sarvam" | "cartesia"), clamped to the engine's range; empty for no style or an unknown one (nothing extra is sent)."""
    if style not in STYLE_IDS:
        return {}
    raw = dict(DELIVERY[style].get(family, {}))
    if style == "natural":
        if family == "sarvam" and language in NATURAL_TEMPERATURE:
            raw["temperature"] = NATURAL_TEMPERATURE[language]
        if family == "cartesia" and voice_id in NATURAL_VOICE_SPEED:
            raw["speed"] = NATURAL_VOICE_SPEED[voice_id]
    return {k: (v if k == "emotion" else style_voice.clamp(k, v)) for k, v in raw.items()}


def loudness_db(loudness: str | None) -> float:
    return LOUDNESS_DB.get(loudness or "normal", 0.0)


def listing() -> dict[str, Any]:
    """The part of the voice list that is new (only when VOICE_STYLES is on): `voice_styles` and `loudness`, each choice with its words in the four languages."""
    return {
        "voice_styles": [{"id": i, "label": dict(LABELS[i]), "blurb": dict(BLURBS[i]), "default": i == DEFAULT_STYLE} for i in STYLE_IDS],
        "loudness": [{"id": i, "label": dict(LOUDNESS_LABELS[i]), "db": LOUDNESS_DB[i], "default": i == "normal"} for i in LOUDNESS_IDS],
    }
