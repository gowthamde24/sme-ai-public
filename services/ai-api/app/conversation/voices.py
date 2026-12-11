"""The voices of a call (job natural-voice, job voice-picker; owner decisions of 28 Oct 2026): the CATALOGUE of voices a workspace owner may choose from, per language, with the default of each language and a Bulbul v4
Flash fallback voice of the SAME gender behind every Cartesia voice. All from data (data/voices.json, or any file given to `load_config`), never hard-coded, so a voice can be added, removed or swapped without code.

A workspace's choice (one voice id per language, in the database) is resolved here: the chosen voice if it is in the catalogue for that language, else the language's default. Pure: loads and checks a file; no network, no key."""

# ruff: noqa: E501

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from functools import cache, lru_cache
from pathlib import Path
from typing import Any

from app.conversation import style_voice
from app.voice.interface import VoiceError

ENGINES: tuple[str, ...] = ("cartesia", "sarvam_v4")
# the provider words of the data (owner, 20 Nov 2026: "we can use both"): the engine that speaks a voice FIRST; the other is its fallback of the same language and gender, in either direction
PROVIDERS: dict[str, str] = {"cartesia": "cartesia", "sarvam_v4": "sarvam"}
CALL_LANGUAGES: tuple[str, ...] = ("te", "en", "hi", "kn", "ta", "ml", "mr")
# The call languages that MUST have voices in the catalogue. Marathi (job M1, owner decision 5 Nov 2026) is a call language with no voice yet: the file may add its voices later (then, like every
# language, exactly one default per gender); until then GET /voices does not list it and `default_for("mr")` is "unsupported_language", the way any language without a voice was before.
VOICED_LANGUAGES: tuple[str, ...] = ("te", "en", "hi", "kn", "ta", "ml")
# where a language has no voice yet, the live talk listens and answers in the language of the same script that has voices (what a Marathi speaker got before Marathi was a language)
SPEAKS_INSTEAD: dict[str, str] = {"mr": "hi"}
TAGS: tuple[str, ...] = ("calm", "warm", "deep", "bright", "young", "mature", "energetic")
GENDERS: tuple[str, ...] = ("female", "male")
# the plain "what it sounds like" groups of the voice picker (planner brief 23 Nov 2026; scripts/voice_categories.py derives them from the tags); the "who it suits" words are DATA (voices.json `best_for_words`: no business word in code)
SOUNDS_LIKE: tuple[str, ...] = ("warm_friendly", "calm_reassuring", "bright_young", "energetic", "deep_confident")
DATA = Path(__file__).resolve().parent / "data"
DEFAULT_FILE = DATA / "voices.json"
SAMPLES = DATA / "samples"

# The words of every pre-rendered listening sample (scripts/voice_catalogue_samples.py renders them; GET /voices shows them as `sample_text`). No person's name: the voice says it is the assistant of a neutral business, and
# the lines avoid verbs that carry a gender, so the same words suit a woman's voice and a man's.
SAMPLE_BUSINESS = "Sample Stores"
SAMPLE_LINES: dict[str, str] = {
    "te": "నమస్కారం అండీ, నేను {b} నుంచి మాట్లాడుతున్నాను. ఒక్క నిమిషం అండీ, check చేసి చెప్తాను. సాయంత్రం ఆరు గంటలకి call చేయనా?",
    "hi": "नमस्ते जी, यह {b} की तरफ़ से कॉल है। एक मिनट जी, check करके बताते हैं। शाम छह बजे call करें?",
    "kn": "ನಮಸ್ಕಾರ, ನಾನು {b} ನಿಂದ ಮಾತಾಡ್ತಾ ಇದ್ದೀನಿ. ಒಂದು ನಿಮಿಷ, ನೋಡಿ ಹೇಳ್ತೀನಿ. ಸಂಜೆ ಆರು ಗಂಟೆಗೆ call ಮಾಡ್ಲಾ?",
    "en": "Hello, this is the assistant from {b}. One moment, I'll check and tell you. Shall I call you after six?",
    "ta": "வணக்கம், நான் {b} இலிருந்து பேசுகிறேன். ஒரு நிமிடம், check செய்து சொல்கிறேன். மாலை ஆறு மணிக்கு call செய்யலாமா?",
    "ml": "നമസ്കാരം, ഞാൻ {b} ൽ നിന്ന് സംസാരിക്കുന്നു. ഒരു നിമിഷം, check ചെയ്ത് പറയാം. വൈകുന്നേരം ആറ് മണിക്ക് call ചെയ്യട്ടെ?",
    "mr": "नमस्कार, {b} कडून बोलत आहे. एक मिनिट, check करून सांगू. संध्याकाळी सहा वाजता call करू का?",   # job M1 draft; no Marathi voice renders it yet
}


def sample_text(language: str) -> str:
    """The long business sample line of a language (the older samples of Tamil, Malayalam and Marathi voices)."""
    return SAMPLE_LINES[language].replace("{b}", SAMPLE_BUSINESS)


# ONE fixed sentence per language, the same for every voice so voices compare fairly (owner 24 Nov 2026: previews are pre-recorded, never live AI for the listener); {name} is the voice's own name. No gendered verb forms.
# Telugu, Hindi and Kannada are DRAFTS for the owner's review (a regenerate costs a few rupees).
FIXED_SENTENCES: dict[str, str] = {
    "en": "Hello, I'm {name}, your assistant. How can I help you today?",
    "te": "నమస్కారం అండీ, నేను {name}, మీ assistant ని. ఈ రోజు మీకు ఎలా help చేయగలను?",
    "hi": "नमस्ते जी, मैं {name}, आपका assistant। आज मैं आपकी क्या help करूँ?",
    "kn": "ನಮಸ್ಕಾರ, ನಾನು {name}, ನಿಮ್ಮ assistant. ಇವತ್ತು ನಿಮಗೆ ಹೇಗೆ help ಮಾಡ್ಲಿ?",
}


def sample_text_of(voice: CatalogueVoice) -> str:
    """The exact words of this voice's pre-rendered sample: the fixed sentence with its name, or the older business line for a language without one."""
    fixed = FIXED_SENTENCES.get(voice.language)
    return fixed.replace("{name}", voice.name) if fixed else sample_text(voice.language)
LOWEST_TIMEOUT_MS, HIGHEST_TIMEOUT_MS = 200, 3000
ID_FORMAT = re.compile(r"^[a-z]{2}-[a-z0-9_]{2,40}$")  # the same pattern the database holds


@cache
def _sample_ready(voice_id: str) -> bool:
    return (SAMPLES / f"{voice_id}.mp3").is_file()


@dataclass(frozen=True)
class VoiceChoice:
    engine: str  # one of ENGINES
    model: str
    voice: str  # the provider's own id or name for the voice
    label: str = ""  # for people reading logs and reports; never used to pick
    gender: str = ""  # set on a fallback: it must equal its catalogue entry's gender


@dataclass(frozen=True)
class LanguageVoices:
    primary: VoiceChoice
    fallback: VoiceChoice


@dataclass(frozen=True)
class CatalogueVoice:
    id: str  # '<language>-<name>', what the workspace setting stores
    language: str
    name: str
    label: str  # "Calm", "Cheerful", "Male": plain words for the screen
    gender: str
    default: bool
    voices: LanguageVoices
    tags: tuple[str, ...] = ()  # plain style words for the screen (TAGS)
    recommended: bool = False
    provider: str = "cartesia"  # cartesia | sarvam: who speaks it first (always the engine of `voices.primary`)
    listed: bool = False        # offered to the owner (since 21 Nov 2026 every voice is); an unlisted voice is only kept so an old stored choice does not break
    to_confirm: bool = False    # chosen by documented gender and style: no native listener has confirmed it yet
    sounds_like: str = ""                # ONE of SOUNDS_LIKE ("" only in a small test file that does not say)
    best_for: tuple[str, ...] = ()       # businesses it suits, from the file's `best_for_words`
    # A NAMED TUNED VOICE (1 Dec 2026; docs/contracts/tuned-voices.md): the same Cartesia / Sarvam voice as `base_id`, with the delivery numbers Stack19 tested by ear for phone calls. `delivery` has the same shape as a
    # speaking style's settings (style_voice.STYLE_VOICE: {"sarvam": {...}, "cartesia": {...}}) and is the voice's own default; a speaking style other than friendly overrides the keys it sets. "" = a plain voice.
    base_id: str = ""
    tuned_version: int = 0
    delivery: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    # 2 Dec 2026 (owner): a preset is "tuned" only when its numbers differ audibly from the plain voice AND the owner approved it by ear: `approved` is DATA in voices.json, never decided by code. An unapproved
    # preset stays in the catalogue (a workspace that chose it keeps working, and its numbers still apply) but is not listed. The display name of a preset is data too (`name` in its entry: the owner names each tuned voice).
    approved: bool = False
    # offered only while VOICE_STYLES is on (voices.json `house`: a voice of the website samples in another language, or a variant); a workspace that chose it keeps it
    house: bool = False

    @property
    def is_preset(self) -> bool:
        """A preset in the file, approved or not (a plain voice is not one)."""
        return bool(self.base_id)

    @property
    def tuned(self) -> bool:
        """What the screen may call a tuned voice: a preset the owner approved by ear."""
        return bool(self.base_id) and self.approved

    @property
    def sample_file(self) -> Path:
        return SAMPLES / f"{self.id}.mp3"

    @property
    def sample_ready(self) -> bool:
        """Is there a pre-rendered sample file? Looked up once per voice for the life of the process (the files ship with the image), so a list of hundreds of voices costs no disk reads."""
        return _sample_ready(self.id)


@dataclass(frozen=True)
class VoiceConfig:
    catalogue: dict[str, CatalogueVoice]
    first_audio_timeout_ms: int = 800  # no audio by then: the fallback speaks
    cooldown_s: float = 30.0  # after a primary failure, go straight to the fallback for this long (so a bad minute does not cost 800 ms on every sentence)
    best_for_words: tuple[str, ...] = ()  # the words `best_for` may use (data)
    house: dict[str, CatalogueVoice] = field(default_factory=dict)   # voices.json `house.voices` (kept apart from the catalogue: not offered unless VOICE_STYLES is on)
    tuned: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)   # voices.json `house.tuned`: {voice id: {engine: {setting: value}, "trim_db": number}} for the Flat style

    house_defaults: tuple[str, ...] = ()   # voices.json `house.defaults`: the voice a (language, gender) starts with while VOICE_STYLES is on (`with_house_defaults`)
    styles_on: bool = False   # True only in the list `catalogue_for(True)` gives: VOICE_STYLES is on

    def is_sample_voice(self, voice_id: str) -> bool:
        """With VOICE_STYLES on: is this one of the voices of the website samples (it has tuned numbers)? Always False with the switch off."""
        return self.styles_on and voice_id in self.tuned

    def with_house_defaults(self) -> VoiceConfig:
        """The same list with `house.defaults` as the defaults of their language and gender. A saved choice is not touched: only what speaks when nothing is chosen changes."""
        chosen = {(v.language, v.gender): v.id for v in (self.catalogue[i] for i in self.house_defaults)}
        return replace(self, styles_on=True, catalogue={i: replace(v, default=chosen[(v.language, v.gender)] == i) if (v.language, v.gender) in chosen else v for i, v in self.catalogue.items()})

    def get(self, voice_id: str) -> CatalogueVoice | None:
        """A voice by its id: the catalogue's, else one of the house voices."""
        return self.catalogue.get(voice_id) or self.house.get(voice_id)

    @property
    def languages(self) -> dict[str, LanguageVoices]:
        """The default (female) voices per language."""
        return {c.language: c.voices for c in self.catalogue.values() if c.default and c.gender == "female"}

    def has_voices(self, language: str) -> bool:
        """Does the catalogue have any voice of this language (job M1: Marathi has none yet)?"""
        return any(c.language == language for c in self.catalogue.values())

    def voices_of(self, language: str, gender: str | None = None, *, listed_only: bool = False, house: bool = False) -> list[CatalogueVoice]:
        """The catalogue of a language (of one gender when given): women's voices first, in each gender the default first, then the recommended ones. `listed_only`: the short list the owner sees."""
        pool = [*self.catalogue.values(), *(self.house.values() if house else ())]   # `house`: also the voices of the website samples (VOICE_STYLES)
        return sorted((c for c in pool if c.language == language and (gender is None or c.gender == gender) and (c.listed or c.house or not listed_only)), key=lambda c: (c.gender == "male", not c.default, not c.recommended, c.name))

    def default_for(self, language: str, gender: str = "female") -> CatalogueVoice:
        for c in self.catalogue.values():
            if c.language == language and c.gender == gender and c.default:
                return c
        raise VoiceError("unsupported_language")

    def resolve(self, language: str, chosen_id: str | None = None, gender: str = "female") -> CatalogueVoice:
        """The voice that speaks `language`: the workspace's choice when it is a catalogue voice OF THAT LANGUAGE and of the workspace's GENDER, else that gender's default (an id that was removed from the catalogue, is no longer on the short list, or is stale, is ignored)."""
        picked = self.get(chosen_id) if chosen_id else None
        return picked if picked is not None and picked.language == language and picked.gender == gender and (picked.listed or picked.is_preset or picked.house) else self.default_for(language, gender)   # (a preset that is not shown, because the owner has not approved it by ear, still speaks for a workspace that chose it)

    def for_language(self, language: str, chosen_id: str | None = None, gender: str = "female") -> LanguageVoices:
        return self.resolve(language, chosen_id, gender).voices


def _choice(raw: object, where: str, *, fallback: bool = False) -> VoiceChoice:
    if not isinstance(raw, dict):
        raise ValueError(f"{where}: not an object")
    engine, model, voice = raw.get("engine"), raw.get("model"), raw.get("voice")
    if engine not in ENGINES:
        raise ValueError(f"{where}: engine must be one of {ENGINES}")
    if not isinstance(model, str) or not model or not isinstance(voice, str) or not voice:
        raise ValueError(f"{where}: model and voice are required")
    gender = str(raw.get("gender", ""))
    if fallback and gender not in GENDERS:
        raise ValueError(f"{where}: a fallback names its gender ({GENDERS})")
    return VoiceChoice(str(engine), model, voice, str(raw.get("label", "")), gender)


_DELIVERY_KEYS: dict[str, tuple[str, ...]] = {"sarvam": ("pace", "pitch", "loudness", "temperature"), "cartesia": ("speed", "volume", "emotion")}


def _delivery(raw: object, where: str) -> dict[str, dict[str, Any]]:
    """The delivery numbers of a preset: {engine: {setting: value}}, only the settings the engine documents, every number inside its documented range (style_voice.RANGES). Nothing is clamped silently here: a number out of range is a mistake in the file."""
    if not isinstance(raw, dict) or not raw:
        raise ValueError(f"{where}: delivery must be a non-empty object of engines")
    out: dict[str, dict[str, Any]] = {}
    for engine, settings in raw.items():
        if engine not in _DELIVERY_KEYS or not isinstance(settings, dict):
            raise ValueError(f"{where}: delivery engines are {tuple(_DELIVERY_KEYS)}")
        clean: dict[str, Any] = {}
        for key, value in settings.items():
            if key not in _DELIVERY_KEYS[engine]:
                raise ValueError(f"{where}: {engine} delivery takes {_DELIVERY_KEYS[engine]}, not {key!r}")
            if key == "emotion":
                if not isinstance(value, str) or not value:
                    raise ValueError(f"{where}: emotion is a word")
                clean[key] = value
                continue
            low, high = style_voice.RANGES[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
                raise ValueError(f"{where}: {engine} {key} must be a number from {low} to {high}")
            clean[key] = float(value)
        out[engine] = clean
    return out


def parse_config(data: object) -> VoiceConfig:
    """Check a loaded file. Every call language that has voices (always the VOICED_LANGUAGES) has a catalogue with exactly one default per gender; ids are '<language>-<name>' and unique; a fallback is a DIFFERENT engine from its primary and has the SAME gender as the voice it backs up; the timeout is sane."""
    if not isinstance(data, dict) or not isinstance(data.get("catalogue"), list):
        raise ValueError("voices: 'catalogue' is required")
    timeout = int(data.get("first_audio_timeout_ms", 800))
    if not LOWEST_TIMEOUT_MS <= timeout <= HIGHEST_TIMEOUT_MS:
        raise ValueError(f"voices: first_audio_timeout_ms must be {LOWEST_TIMEOUT_MS} to {HIGHEST_TIMEOUT_MS}")
    best_for_words = tuple(str(w) for w in data.get("best_for_words", ()))   # the businesses a voice may suit: DATA, so no business word sits in code
    every_voice_listed = not any(isinstance(r, dict) and "listed" in r for r in data["catalogue"])   # a file that never says `listed` (a small test file) lists every voice
    catalogue: dict[str, CatalogueVoice] = {}
    plain = {str(r.get("id")): r for r in data["catalogue"] if isinstance(r, dict) and "preset" not in r}
    for raw in data["catalogue"]:
        if not isinstance(raw, dict):
            raise ValueError("voices: an entry is not an object")
        preset: dict[str, Any] | None = None
        if "preset" in raw:   # a named tuned voice: everything of its base voice, with its own id, name, label and delivery numbers
            where = f"voices[{raw.get('id')}].preset"
            preset = raw["preset"] if isinstance(raw["preset"], dict) else None
            base = plain.get(str(preset.get("of"))) if preset else None
            version = preset.get("version") if preset else None
            if preset is None or base is None or not isinstance(version, int) or isinstance(version, bool) or version < 1 or set(preset) - {"of", "version", "delivery"}:
                raise ValueError(f"{where}: a preset names a plain voice (`of`), a version from 1 and its delivery")
            if str(raw.get("id")) != f"{preset['of']}_call{version}":
                raise ValueError(f"{where}: the id of a preset is '<base id>_call<version>' (a changed delivery is a new version, never a changed one)")
            if not base.get("listed", every_voice_listed):
                raise ValueError(f"{where}: a preset is made from a listed voice")
            preset = {**preset, "delivery": _delivery(preset.get("delivery"), where)}
            if set(raw) - {"id", "name", "label", "approved", "preset"}:
                raise ValueError(f"{where}: a preset entry has only id, name, label, approved and preset")
            approved_by_ear = raw.get("approved", False)
            if not isinstance(approved_by_ear, bool):
                raise ValueError(f"{where}: `approved` is true or false")
            raw = {**base, "id": raw["id"], "name": raw.get("name", base.get("name")), "label": raw.get("label", base.get("label")), "default": False, "recommended": False, "listed": approved_by_ear, "approved": approved_by_ear}
        vid, lang = str(raw.get("id", "")), str(raw.get("language", ""))
        where = f"voices[{vid}]"
        if not ID_FORMAT.match(vid) or vid in catalogue:
            raise ValueError(f"{where}: the id must be '<language>-<name>' (lower case) and unique")
        if lang not in CALL_LANGUAGES or vid[:2] != lang:
            raise ValueError(f"{where}: the language must be one of {CALL_LANGUAGES} and the id must start with it")
        gender, label, name = str(raw.get("gender", "")), str(raw.get("label", "")), str(raw.get("name", ""))
        if gender not in GENDERS or not 0 < len(label) <= 20 or not name:
            raise ValueError(f"{where}: name, a label of at most 20 characters and a gender ({GENDERS}) are required")
        primary, fallback = _choice(raw.get("primary"), f"{where}.primary"), _choice(raw.get("fallback"), f"{where}.fallback", fallback=True)
        if primary.engine == fallback.engine:
            raise ValueError(f"{where}: the fallback must be a different engine from the primary")
        if fallback.gender != gender:
            raise ValueError(f"{where}: the fallback voice must be the same gender as the voice")
        provider, listed = str(raw.get("provider", PROVIDERS[primary.engine])), bool(raw.get("listed", every_voice_listed))
        if provider != PROVIDERS[primary.engine]:
            raise ValueError(f"{where}: the provider must be {PROVIDERS[primary.engine]} (the engine of its primary voice)")
        tags = tuple(str(t) for t in raw.get("tags", ()))
        if any(t not in TAGS for t in tags) or len(tags) > 3:
            raise ValueError(f"{where}: tags are at most three of {TAGS}")
        sounds_like = str(raw.get("sounds_like", ""))
        best_for = tuple(str(b) for b in raw.get("best_for", ()))
        if (sounds_like and sounds_like not in SOUNDS_LIKE) or any(b not in best_for_words for b in best_for):
            raise ValueError(f"{where}: sounds_like is one of {SOUNDS_LIKE}; best_for is any of {best_for_words}")
        catalogue[vid] = CatalogueVoice(vid, lang, name, label, gender, bool(raw.get("default", False)), LanguageVoices(primary, fallback), tags, bool(raw.get("recommended", False)), provider, listed, bool(raw.get("to_confirm_by_native_listener", False)), sounds_like, best_for,
            str(preset["of"]) if preset else "", int(preset["version"]) if preset else 0, dict(preset["delivery"]) if preset else {}, bool(raw.get("approved", False)) if preset else False)
    for lang in CALL_LANGUAGES:
        if lang not in VOICED_LANGUAGES and not any(c.language == lang for c in catalogue.values()):
            continue   # a language with no voice yet (job M1): nothing to check until the file gives it one
        for gender in GENDERS:
            defaults = [c for c in catalogue.values() if c.language == lang and c.gender == gender and c.default]
            if len(defaults) != 1:
                raise ValueError(f"voices: language {lang} needs exactly one {gender} default (has {len(defaults)})")
            if not defaults[0].listed:
                raise ValueError(f"voices: the {gender} default of {lang} must be on the short list")
    house, tuned = _house(data.get("house"), catalogue)
    starts = tuple(str(i) for i in (data.get("house") or {}).get("defaults", []))
    picked = [catalogue.get(i) for i in starts]
    if any(v is None or not v.listed or v.is_preset for v in picked) or len({(v.language, v.gender) for v in picked if v is not None}) != len(starts):
        raise ValueError("voices.house.defaults: listed plain voices, at most one for a language and gender")
    return VoiceConfig(catalogue, timeout, float(data.get("cooldown_s", 30.0)), best_for_words, house, tuned, starts)


def _house(raw: object, catalogue: dict[str, CatalogueVoice]) -> tuple[dict[str, CatalogueVoice], dict[str, dict[str, Any]]]:
    """The `house` section: voices offered in another language or as a variant, and each voice's tuned numbers. Checked as strictly as the catalogue: nothing is clamped or guessed."""
    if raw is None:
        return {}, {}
    if not isinstance(raw, dict):
        raise ValueError("voices: 'house' is an object")
    house: dict[str, CatalogueVoice] = {}
    for one in raw.get("voices", []):
        where = f"voices.house[{one.get('id') if isinstance(one, dict) else one}]"
        if not isinstance(one, dict) or set(one) - {"id", "of", "name", "delivery"}:
            raise ValueError(f"{where}: a house voice has id, of, and optionally name and delivery")
        vid, base = str(one.get("id", "")), catalogue.get(str(one.get("of", "")))
        lang = vid[:2]
        if not ID_FORMAT.match(vid) or vid in catalogue or vid in house or lang not in CALL_LANGUAGES or base is None or not base.listed or base.is_preset:
            raise ValueError(f"{where}: the id is a new '<language>-<name>' and `of` is a listed plain voice")
        usual = next((c for c in catalogue.values() if c.language == lang and c.gender == base.gender and c.default), None)
        other = None if usual is None else next((v for v in (usual.voices.fallback, usual.voices.primary) if v.engine != base.voices.primary.engine), None)   # the language's usual voice of this gender, on the other engine
        if other is None:
            raise ValueError(f"{where}: the language needs a default of this gender")
        voices = base.voices if lang == base.language else LanguageVoices(base.voices.primary, replace(other, gender=base.gender))
        delivery = _delivery(one["delivery"], where) if "delivery" in one else {}
        house[vid] = replace(base, id=vid, language=lang, name=str(one.get("name") or base.name), default=False, recommended=False, listed=False, house=True, voices=voices, delivery=delivery)
    tuned: dict[str, dict[str, Any]] = {}
    for vid, numbers in dict(raw.get("tuned", {})).items():
        where = f"voices.house.tuned[{vid}]"
        if vid not in catalogue and vid not in house or not isinstance(numbers, dict):
            raise ValueError(f"{where}: not a voice of the list")
        trim = numbers.get("trim_db", 0.0)
        if isinstance(trim, bool) or not isinstance(trim, (int, float)) or not -6.0 <= trim <= 6.0:
            raise ValueError(f"{where}: trim_db is a number from -6 to 6")
        engines = {k: v for k, v in numbers.items() if k != "trim_db"}
        tuned[vid] = {**_delivery(engines, where), "trim_db": float(trim)}
    return house, tuned


def load_config(path: str | Path | None = None) -> VoiceConfig:
    return parse_config(json.loads(Path(path or DEFAULT_FILE).read_text(encoding="utf-8")))


@lru_cache(maxsize=1)
def default_config() -> VoiceConfig:
    return load_config()


@lru_cache(maxsize=1)
def _house_default_config() -> VoiceConfig:
    return default_config().with_house_defaults()


def catalogue_for(styles_on: bool) -> VoiceConfig:
    """The list a call, a preview and the picker use: with VOICE_STYLES on, `house.defaults` are the defaults; with it off, a saved style or loudness choice is not applied (app/conversation/fallback.py)."""
    return _house_default_config() if styles_on else default_config()
