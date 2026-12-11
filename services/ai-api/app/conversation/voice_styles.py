# ruff: noqa: E501
"""Ready-made voice styles and a loudness choice (10 Dec 2026; docs/contracts/voice-styles-ui.md). Behind the API flag `VOICE_STYLES` (off by default).

The owner (10 Dec 2026): no "Adjust" of pitch and the rest; instead a few styles NAMED BY US, and for every voice one more choice, how loud. A style is a closed word; the server turns it into the engine's own settings, per engine
(Sarvam, Cartesia) and per language, so the web never sends a pace, a pitch or a temperature. A style changes the VOICE's delivery only: the words the assistant says stay the workspace's own speaking tone ("How your assistant speaks").

The numbers are the ones already in use (`style_voice.STYLE_VOICE`, the three quick presets of voices.json) plus FLAT, the sound of the owner's accepted samples of 10 Dec 2026 (Divya-like: even, no emotion tags). Every value is clamped to the
engine's documented range by `style_voice.clamp`. Loudness is NOT the engine's volume: `app/voice/loudness.py` levels every voice after the engine, so the choice is a gain on that level (`LOUDNESS_DB`)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.conversation import style_voice

STYLE_IDS: tuple[str, ...] = ("flat", "calm", "warm", "energetic", "clear")   # the owner's names (10 Dec 2026): flat, calm, energetic, like that; the order is the order on the screen
DEFAULT_STYLE = "flat"
LOUDNESS_IDS: tuple[str, ...] = ("soft", "normal", "loud")
LOUDNESS_DB: dict[str, float] = {"soft": -4.0, "normal": 0.0, "loud": 4.0}   # a gain after the one level every voice has (the limiter still holds every peak)

# The words on the screen: English, Telugu, Hindi, Kannada (drafts for a native read, like the other new words; the owner chooses the final names at review).
LABELS: dict[str, dict[str, str]] = {
    "flat": {"en": "Flat", "te": "ఫ్లాట్", "hi": "फ़्लैट", "kn": "ಫ್ಲ್ಯಾಟ್"},
    "calm": {"en": "Calm", "te": "ప్రశాంతం", "hi": "शांत", "kn": "ಶಾಂತ"},
    "warm": {"en": "Warm", "te": "వార్మ్", "hi": "वार्म", "kn": "ವಾರ್ಮ್"},
    "energetic": {"en": "Energetic", "te": "ఎనర్జిటిక్", "hi": "एनर्जेटिक", "kn": "ಎನರ್ಜೆಟಿಕ್"},
    "clear": {"en": "Clear", "te": "క్లియర్", "hi": "साफ़", "kn": "ಕ್ಲಿಯರ್"},
}
BLURBS: dict[str, dict[str, str]] = {
    "flat": {"en": "Even and plain, like a person reading out the facts.", "te": "సమంగా, సాదాగా.", "hi": "सधी हुई और सादी।", "kn": "ಸಮವಾಗಿ, ಸರಳವಾಗಿ."},
    "calm": {"en": "Slower and softer, for a worried caller.", "te": "నెమ్మదిగా, మృదువుగా.", "hi": "धीमी और नरम, घबराए हुए ग्राहक के लिए।", "kn": "ನಿಧಾನವಾಗಿ, ಮೃದುವಾಗಿ."},
    "warm": {"en": "Friendly and a little brighter.", "te": "స్నేహంగా, కొంచెం ఉత్సాహంగా.", "hi": "दोस्ताना और थोड़ी खिली हुई।", "kn": "ಸ್ನೇಹದಿಂದ, ಸ್ವಲ್ಪ ಉತ್ಸಾಹದಿಂದ."},
    "energetic": {"en": "Quicker and livelier, to the point.", "te": "త్వరగా, చురుకుగా.", "hi": "तेज़ और जोशीली, सीधी बात।", "kn": "ತ್ವರಿತವಾಗಿ, ಚುರುಕಾಗಿ."},
    "clear": {"en": "Even and professional.", "te": "స్థిరంగా, ప్రొఫెషనల్‌గా.", "hi": "सधी हुई और प्रोफ़ेशनल।", "kn": "ಸ್ಥಿರವಾಗಿ, ವೃತ್ತಿಪರವಾಗಿ."},
}
LOUDNESS_LABELS: dict[str, dict[str, str]] = {
    "soft": {"en": "Softer", "te": "మెల్లగా", "hi": "धीमी", "kn": "ಮೆಲ್ಲಗೆ"},
    "normal": {"en": "Normal", "te": "సాధారణం", "hi": "सामान्य", "kn": "ಸಾಮಾನ್ಯ"},
    "loud": {"en": "Louder", "te": "గట్టిగా", "hi": "तेज़ आवाज़", "kn": "ಗಟ್ಟಿಯಾಗಿ"},
}

# FLAT (the default, 10 Dec 2026): the delivery of the owner's accepted samples (Divya-like): Cartesia speed 0.97 (the engine's own pace, a hair slower), Sarvam temperature 0.3 (little expression) and loudness 0.85, and NO emotion tag
# for any voice (`DROPS`: the speaking style's or the voice's own emotion is taken out as well).
# What each other style sends, in the keys of style_voice.STYLE_VOICE (pace/pitch/loudness/temperature for Sarvam, speed/volume/emotion for Cartesia). calm, energetic and clear are the existing speaking styles' delivery without their loudness
# numbers (the loudness is its own choice); warm is the approved "Warm" quick preset (pitch 0.15, temperature 0.7) with a slightly slower Cartesia pace.
_LOUDNESS_KEYS = ("loudness", "volume")


def _delivery_of(speaking_style: str) -> dict[str, dict[str, Any]]:
    return {family: {k: v for k, v in numbers.items() if k not in _LOUDNESS_KEYS} for family, numbers in style_voice.STYLE_VOICE[speaking_style].items()}


DELIVERY: dict[str, dict[str, dict[str, Any]]] = {
    "flat": {"sarvam": {"temperature": 0.3, "loudness": 0.85}, "cartesia": {"speed": 0.97}},
    "warm": {"sarvam": {"pitch": 0.15, "temperature": 0.7}, "cartesia": {"speed": 0.97}},
    "calm": _delivery_of("calm_caring"),
    "energetic": _delivery_of("quick"),
    "clear": _delivery_of("professional"),
}


def settings_for(style: str | None, family: str, language: str = "", voice_id: str = "") -> dict[str, Any]:
    """The engine settings of `style` for `family` ("sarvam" | "cartesia"), clamped to the engine's range; empty for no style or an unknown one (nothing extra is sent)."""
    if style not in STYLE_IDS:
        return {}
    raw = dict(DELIVERY[style].get(family, {}))
    return {k: (v if k == "emotion" else style_voice.clamp(k, v)) for k, v in raw.items()}


def loudness_db(loudness: str | None) -> float:
    return LOUDNESS_DB.get(loudness or "normal", 0.0)


def listing() -> dict[str, Any]:
    """The part of the voice list that is new (only when VOICE_STYLES is on): `voice_styles` and `loudness`, each choice with its words in the four languages."""
    return {
        "voice_styles": [{"id": i, "label": dict(LABELS[i]), "blurb": dict(BLURBS[i]), "default": i == DEFAULT_STYLE} for i in STYLE_IDS],
        "loudness": [{"id": i, "label": dict(LOUDNESS_LABELS[i]), "db": LOUDNESS_DB[i], "default": i == "normal"} for i in LOUDNESS_IDS],
    }


DROPS: dict[str, tuple[str, ...]] = {"flat": ("emotion",)}   # settings the style takes OUT of what the voice and the speaking style would have sent


def drops(style: str | None) -> tuple[str, ...]:
    return DROPS.get(style or "", ())


def in_force(saved: str | None, *, sample_voice: bool) -> str | None:
    """The style a voice speaks with: the saved one. With none saved (a voice picked on the list without "Use this voice with these settings"), a voice of the website samples speaks Flat, so it sounds like its sample."""
    return saved if saved is not None else (DEFAULT_STYLE if sample_voice else None)


def tuned_for(tuned: Mapping[str, Any] | None, style: str | None, family: str) -> dict[str, Any]:
    """The numbers this VOICE was tuned to for the website samples (voices.json `house.tuned`), used by the Flat style on top of Flat's own; nothing for another style."""
    return dict(tuned.get(family, {})) if style == DEFAULT_STYLE and tuned else {}


def tuned_trim_db(tuned: Mapping[str, Any] | None, style: str | None) -> float:
    return float(tuned.get("trim_db", 0.0)) if style == DEFAULT_STYLE and tuned else 0.0
