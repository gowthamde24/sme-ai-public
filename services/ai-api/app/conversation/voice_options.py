"""Options beside each voice, and ONE preview that plays all of them (docs/contracts/voice-options-preview.md, owner 2 Dec 2026).

Everything that turns "what the person set" into "what the engine is sent" is here, and a call and a preview both go through it (`FallbackTts.options`), so what is heard is what a call says.
Pure except `VoiceOptionsPreview.render`, which speaks through the product's own engine path. No model call, no customer word: the sentences are fixed."""

# ruff: noqa: E501

from __future__ import annotations

import hashlib
import io
import json
import logging
import threading
import time
import uuid
import wave
from collections import OrderedDict
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from app.agents.register import address as address_mod
from app.conversation import voice_styles
from app.conversation.voices import CatalogueVoice, VoiceConfig
from app.integrations.ratelimit import SlidingWindow
from app.voice import phone_band
from app.voice.interface import VoiceError

if TYPE_CHECKING:
    from app.conversation.fallback import EngineFactory

log = logging.getLogger("app.voice_options")

# name: (min, max, step, default). The same names for every provider; the server maps them to what each engine really has.
CONTROLS: dict[str, tuple[float, float, float, float]] = {
    "speed": (0.75, 1.25, 0.05, 1.0),
    "volume": (0.5, 1.5, 0.1, 1.0),
    "pitch": (-0.3, 0.3, 0.05, 0.0),
    "variation": (0.3, 0.9, 0.05, 0.5),
}
# 2 Dec 2026 (owner: buttons, simpler): FIXED steps. Whatever number arrives is snapped to the nearest step, so the same few sounds repeat and the cache is hit. The ids are stable (the screen translates the labels).
# The same factors for both providers: Sarvam's `pace` and Cartesia's `speed` are factors on the voice's own pace; each is well inside the engine's documented range (Sarvam 0.5 to 2.0, Cartesia 0.6 to 1.5).
# "Normal" is NULL: the voice's own value (never a number), so the default sound is ONE cache entry and the workspace's own speed still applies. Every value is on the grid of section 1 (speed 0.05 ... ), so nothing is rounded.
STEPS: dict[str, tuple[tuple[str, str, float | None], ...]] = {
    "speed": (("slow", "Slow", 0.85), ("slower", "A bit slower", 0.90), ("normal", "Normal", None), ("faster", "A bit faster", 1.10), ("fast", "Fast", 1.20)),
    "volume": (("softer", "Softer", 0.8), ("normal", "Normal", None), ("louder", "Louder", 1.2)),
    "pitch": (("lower", "Lower", -0.15), ("normal", "Normal", None), ("higher", "Higher", 0.15)),
    "variation": (("calmer", "Calmer", 0.4), ("normal", "Normal", None), ("livelier", "More lively", 0.7)),
}
SUPPORTED: dict[str, tuple[str, ...]] = {"cartesia": ("speed", "volume"), "sarvam": ("speed", "volume", "pitch", "variation")}
STYLES = ("friendly", "respectful", "quick", "professional", "calm_caring", "cheerful", "confident")
ADDRESSES = ("andi", "sir", "madam")   # `auto` is also valid everywhere; only Telugu has the three words
# (2 Dec 2026, owner: sir and madam are SAVABLE: a business may fix the title for every caller; `auto` stays the default: the call decides once the person's gender is clear)
CALLER_ADDRESS_OF = {"andi": "andi_only", "sir": "sir", "madam": "madam"}   # address option -> the workspace's `caller_address`; `auto` = null (when_clear)
ADDRESS_OF_CALLER = {value: key for key, value in CALLER_ADDRESS_OF.items()}
RUNAWAY_PER_MINUTE = 30   # renders a minute per workspace (cache hits do not count): a bug loop or a script, never a person
CACHE_SIZE = 256
PHONE_CACHE_BYTES = 16 * 1024 * 1024   # a sample of 15 to 25 s at 24 kHz is 0.7 to 1.2 MB, so the filtered copies are bounded by size, not by number
HEARD_HOURS = 24
SENTENCE_VERSION = 1
CARTESIA_CREDITS_PER_CHAR = 1.0   # Cartesia's credit is one character of text
SARVAM_INR_PER_1000_CHARS = 3.0   # Sarvam's own price list for Bulbul (app/voice/sarvam.py); an estimate, the invoice is theirs


class OptionError(Exception):
    """A refused option: `code` is the API error code, `fields` the names, `extra` more for the answer."""

    def __init__(self, code: str, message: str, fields: list[str], extra: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code, self.message, self.fields, self.extra = code, message, fields, extra or {}


@dataclass(frozen=True)
class Options:
    """What the person set for ONE voice. None = the voice's own value."""

    speed: float | None = None
    volume: float | None = None
    pitch: float | None = None
    variation: float | None = None
    address: str = "auto"
    style: str = "auto"
    voice_style: str | None = None   # a ready-made voice style (app/conversation/voice_styles.py; VOICE_STYLES): the server turns it into the engine's settings
    loudness: str | None = None      # soft | normal | loud: a gain after the one level every voice has

    def numbers(self) -> dict[str, float]:
        return {k: v for k in ("speed", "volume", "pitch", "variation") if (v := getattr(self, k)) is not None}

    def canonical(self) -> dict[str, Any]:
        out: dict[str, Any] = {**self.numbers(), "address": self.address, "style": self.style}
        if self.voice_style is not None:
            out["voice_style"] = self.voice_style   # only when set: an options record without them keeps the id it always had
        if self.loudness is not None:
            out["loudness"] = self.loudness
        return out

    @property
    def empty(self) -> bool:
        return not self.numbers() and self.voice_style is None and self.loudness is None

    def styled(self) -> dict[str, str]:
        """The two choices of docs/contracts/voice-styles-ui.md that are set, for a saved document."""
        return {k: v for k in ("voice_style", "loudness") if (v := getattr(self, k)) is not None}


def _round(value: float, step: float) -> float:
    return round(round(value / step) * step, 4)


def snap(name: str, value: float) -> float | None:
    """The nearest fixed step of a control; None when the nearest is "Normal" (the voice's own value). A tie goes to the step nearer the normal one."""
    default = CONTROLS[name][3]
    anchors = [(default if v is None else v, v) for _i, _l, v in STEPS[name]]
    return min(anchors, key=lambda a: (round(abs(a[0] - value), 6), round(abs(a[0] - default), 6)))[1]


def supported_for(provider: str) -> tuple[str, ...]:
    return SUPPORTED.get(provider, ())


def controls_for(voice: CatalogueVoice) -> dict[str, Any]:
    """The `controls` object of a voice in the list (a control is drawn only if it is a key here)."""
    out: dict[str, Any] = {
        name: {"min": lo, "max": hi, "step": step, "default": default, "steps": [{"id": i, "label": label, "value": v} for i, label, v in STEPS[name]]}
        for name, (lo, hi, step, default) in CONTROLS.items() if name in supported_for(voice.provider)
    }
    if voice.language == "te":
        out["address"] = ["auto", *ADDRESSES]
    out["style"] = ["auto", *STYLES]
    return out


def no_controls(voice: CatalogueVoice) -> list[str]:
    return [name for name in CONTROLS if name not in supported_for(voice.provider)]


def parse(raw: Mapping[str, Any], voice: CatalogueVoice, *, saving: bool = False, styles: bool = False) -> Options:
    """Validate what the screen sent for `voice`: a control the voice does not have is refused (never ignored), a number is rounded to its step and then range-checked."""
    unknown = sorted(set(raw) - set(CONTROLS) - {"address", "style"} - ({"voice_style", "loudness"} if styles else set()))
    if unknown:
        raise OptionError("option_not_supported", "This option does not exist.", unknown)
    values: dict[str, float | None] = {}
    for name, (lo, hi, _step, _default) in CONTROLS.items():
        value = raw.get(name)
        if value is None:
            values[name] = None
            continue
        if name not in supported_for(voice.provider):
            raise OptionError("option_not_supported", f"This voice has no {name} setting.", [name])
        if isinstance(value, str) and value in {i for i, _l, _v in STEPS[name]}:   # a button's id ("faster") is as good as its number
            values[name] = next(v for i, _l, v in STEPS[name] if i == value)
            continue
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise OptionError("option_out_of_range", f"{name} must be a number or one of its buttons.", [name], {"min": lo, "max": hi})
        if not lo - 1e-9 <= float(value) <= hi + 1e-9:
            raise OptionError("option_out_of_range", f"{name} must be between {lo:g} and {hi:g}.", [name], {"min": lo, "max": hi})
        values[name] = snap(name, float(value))
    address = raw.get("address")
    address = "auto" if address is None else address
    if address not in ("auto", *ADDRESSES) or (address != "auto" and voice.language != "te"):
        raise OptionError("option_not_supported", "This voice has no such way to address the caller.", ["address"])
    style = raw.get("style")
    style = "auto" if style is None else style
    if style not in ("auto", *STYLES):
        raise OptionError("option_not_supported", "This is not one of the speaking styles.", ["style"])
    chosen: dict[str, str | None] = {}
    for key, allowed in (("voice_style", voice_styles.STYLE_IDS), ("loudness", voice_styles.LOUDNESS_IDS)):
        word = raw.get(key)
        if word is not None and word not in allowed:
            raise OptionError("option_not_supported", f"This is not one of the {key.replace('_', ' ')} choices.", [key])
        chosen[key] = word
    return Options(values["speed"], values["volume"], values["pitch"], values["variation"], address, style, chosen["voice_style"], chosen["loudness"])


# ---------------------------------------------------------------------------------------------------------------------------------- what an engine is sent
def engine_overrides(options: Options, family: str, *, language: str, model: str, style_is_plain: bool) -> tuple[float | None, dict[str, Any], tuple[str, ...]]:
    """(the speed to use in place of the workspace speed, the settings to add after the voice's own delivery and the style, the style keys that must go because the person set the number).
    An explicit option always wins over the voice's tuned numbers and the style's: with `speed` set, the style's speed factor is not applied on top."""
    extra: dict[str, Any] = {}
    drop: list[str] = []
    speed = options.speed
    if speed is not None:
        drop += ["speed", "pace"]
    if options.volume is not None:
        extra["volume" if family == "cartesia" else "loudness"] = options.volume
    if family == "sarvam":
        if options.pitch is not None:
            extra["pitch"] = options.pitch
        elif style_is_plain and language == "te" and "v4" in model and options.volume is not None:
            from app.conversation.providers import TE_PITCH

            extra["pitch"] = TE_PITCH   # the engine's friendly Telugu pitch stays when only another control was set (setting a style dict would otherwise drop it)
        if options.variation is not None:
            extra["temperature"] = options.variation
    return speed, extra, tuple(drop)


def applied_report(options: Options, voice: CatalogueVoice) -> tuple[dict[str, Any], list[str]]:
    """({the numbers really sent}, [controls the voice's engine could not do])."""
    ok = supported_for(voice.provider)
    applied: dict[str, Any] = {k: v for k, v in options.numbers().items() if k in ok}
    not_applied = [k for k in options.numbers() if k not in ok]
    applied["address"], applied["style"] = options.address, options.style
    applied.update(options.styled())
    return applied, not_applied


# ---------------------------------------------------------------------------------------------------------------------------------- the sample of a call (fixed, human-checked, no model call)
# The sample is four lines of the assistant (the opening, a reply with a reaction, a reply with a question about the visit and the time, a closing) and the two fixed lines of the caller that they answer.
# Everything is a template per language, style and (Telugu) address. A day of the week and a length of time are in English, a reaction is a full respectful word: how a call speaks.
_REACT = {
    "te": {"friendly": "అవునండీ", "respectful": "సరేనండీ", "quick": "అలాగేనండీ", "professional": "సరేనండీ", "calm_caring": "ఏం పర్లేదండీ", "cheerful": "అవునండీ", "confident": "అలాగేనండీ"},
    "en": {"friendly": "Sure", "respectful": "Certainly", "quick": "Yes", "professional": "Of course", "calm_caring": "No problem", "cheerful": "Great", "confident": "Yes"},
    "hi": {"friendly": "हाँ जी", "respectful": "जी बिल्कुल", "quick": "हाँ", "professional": "जी", "calm_caring": "कोई बात नहीं", "cheerful": "बहुत अच्छा", "confident": "जी"},
    "kn": {"friendly": "ಸರಿ", "respectful": "ಖಂಡಿತ", "quick": "ಹೌದು", "professional": "ಸರಿ", "calm_caring": "ಪರವಾಗಿಲ್ಲ", "cheerful": "ಒಳ್ಳೆಯದು", "confident": "ಸರಿ"},
}
_CLOSING = {
    "te": {"friendly": "సరే{w}, thank you, bye!", "respectful": "Thank you{w}, నమస్కారం!", "quick": "సరే{w}, bye!", "professional": "Thank you{w}, have a good day!", "calm_caring": "ఏం పర్లేదు{w}, thank you, bye!", "cheerful": "సరే{w}, thank you, bye bye!", "confident": "సరే{w}, thank you, bye!"},
    "en": {"friendly": "Okay, thank you, bye!", "respectful": "Thank you, have a good day!", "quick": "Okay, bye!", "professional": "Thank you, have a good day!", "calm_caring": "No problem, thank you, bye!", "cheerful": "Lovely, thank you, bye bye!", "confident": "Okay, thank you, bye!"},
    "hi": {"friendly": "ठीक है जी, thank you, bye!", "respectful": "Thank you जी, नमस्ते!", "quick": "ठीक है, bye!", "professional": "Thank you, have a good day!", "calm_caring": "कोई बात नहीं, thank you, bye!", "cheerful": "बढ़िया, thank you, bye bye!", "confident": "ठीक है, thank you, bye!"},
    "kn": {"friendly": "ಸರಿ, thank you, bye!", "respectful": "Thank you, ನಮಸ್ಕಾರ!", "quick": "ಸರಿ, bye!", "professional": "Thank you, have a good day!", "calm_caring": "ಪರವಾಗಿಲ್ಲ, thank you, bye!", "cheerful": "ಸರಿ, thank you, bye bye!", "confident": "ಸರಿ, thank you, bye!"},
}
_BODY = {   # (the caller's first line, the reply with the reaction, the caller's second line, the reply that asks about the visit and the time)
    "te": ("రేపు shop కి రావచ్చా?", "{r}, రేపు Monday సాయంత్రం shop కి రావచ్చు{w}. Two years warranty కూడా ఉంటుంది.", "ఏ time కి వస్తే బాగుంటుంది?", "Monday సాయంత్రం five కి రండి{w}. మీకు ఏ time కి వీలవుతుంది?"),
    "en": ("Can I come to the shop tomorrow?", "{r}, you can come tomorrow, Monday evening. There is a two years warranty too.", "What time is good?", "Monday evening at five works. What time suits you?"),
    "hi": ("क्या मैं कल shop आ सकता हूँ?", "{r}, कल Monday शाम को shop आ सकते हैं, two years की warranty भी है।", "कौन सा time ठीक रहेगा?", "Monday शाम five बजे आइए। आपको कौन सा time ठीक रहेगा?"),
    "kn": ("ನಾಳೆ shop ಗೆ ಬರಬಹುದಾ?", "{r}, ನಾಳೆ Monday ಸಂಜೆ shop ಗೆ ಬರಬಹುದು, two years warranty ಕೂಡ ಇದೆ.", "ಯಾವ time ಅನುಕೂಲ?", "Monday ಸಂಜೆ five ಗೆ ಬನ್ನಿ. ನಿಮಗೆ ಯಾವ time ಅನುಕೂಲ?"),
}
# Tamil and Malayalam (10 Dec 2026, VOICE_STYLES): so a voice of those languages is heard in its own language, not reading English. DRAFTS for a native read.
_MORE_REACT = {
    "ta": {"friendly": "ஆமாங்க", "respectful": "சரிங்க", "quick": "சரி", "professional": "கண்டிப்பா", "calm_caring": "பரவாயில்லைங்க", "cheerful": "நல்லது", "confident": "சரி"},
    "ml": {"friendly": "അതെ", "respectful": "തീർച്ചയായും", "quick": "ശരി", "professional": "ശരി", "calm_caring": "സാരമില്ല", "cheerful": "നല്ലത്", "confident": "ശരി"},
}
_MORE_CLOSING = {
    "ta": {"friendly": "சரிங்க, thank you, bye!", "respectful": "Thank you, வணக்கம்!", "quick": "சரி, bye!", "professional": "Thank you, have a good day!", "calm_caring": "பரவாயில்லைங்க, thank you, bye!", "cheerful": "சரிங்க, thank you, bye bye!", "confident": "சரி, thank you, bye!"},
    "ml": {"friendly": "ശരി, thank you, bye!", "respectful": "Thank you, നമസ്കാരം!", "quick": "ശരി, bye!", "professional": "Thank you, have a good day!", "calm_caring": "സാരമില്ല, thank you, bye!", "cheerful": "ശരി, thank you, bye bye!", "confident": "ശരി, thank you, bye!"},
}
_MORE_BODY = {
    "ta": ("நாளைக்கு shop-க்கு வரலாமா?", "{r}, நாளைக்கு Monday சாயங்காலம் shop-க்கு வரலாம். Two years warranty-யும் இருக்கு.", "எந்த time-ல வரலாம்?", "Monday சாயங்காலம் five-க்கு வாங்க. உங்களுக்கு எந்த time வசதியா இருக்கும்?"),
    "ml": ("നാളെ shop-ൽ വരാമോ?", "{r}, നാളെ Monday വൈകുന്നേരം shop-ൽ വരാം. Two years warranty-യും ഉണ്ട്.", "ഏത് time ആണ് നല്ലത്?", "Monday വൈകുന്നേരം five-ന് വരൂ. നിങ്ങൾക്ക് ഏത് time ആണ് സൗകര്യം?"),
}
_WORD = {"auto": " అండీ", "andi": " అండీ", "sir": " సార్", "madam": " మేడం"}
PAUSES_MS = {"reply": 450, "closing": 700}   # the natural pauses between the lines, in the one audio file


@dataclass(frozen=True)
class ScriptLine:
    who: str
    text: str
    spoken: bool
    part: str = ""


def script_for(language: str, style: str, address: str, opening: str, *, more: bool = False) -> list[ScriptLine]:
    """The sample of a call, in order: the opening as the business set it, two replies to two fixed caller lines, and a closing."""
    own = language in _BODY or (more and language in _MORE_BODY)
    lang = language if own else "en"
    body, react, closing = (_MORE_BODY, _MORE_REACT, _MORE_CLOSING) if lang in _MORE_BODY else (_BODY, _REACT, _CLOSING)
    style = style if style in STYLES else "friendly"
    word = _WORD.get(address, _WORD["auto"]) if lang == "te" else ""
    caller1, reply1, caller2, reply2 = body[lang]
    if lang == "te" and address in ("sir", "madam"):
        opening = address_mod.with_title(opening, address_mod.FIXED_TITLES[address][0])   # a fixed title is used from the first line
    return [
        ScriptLine("assistant", opening, True, "opening"),
        ScriptLine("caller", caller1, False),
        ScriptLine("assistant", reply1.format(r=react[lang][style], w=word), True, "reply_reaction"),
        ScriptLine("caller", caller2, False),
        ScriptLine("assistant", reply2.format(w=word), True, "reply_visit"),
        ScriptLine("assistant", closing[lang][style].format(w=word), True, "closing"),
    ]


def preview_id(voice_id: str, options: Options, style: str, script: list[ScriptLine]) -> str:
    """16 hex characters: the same voice, options (as rounded), resolved style and script give the same id, so the same sound is rendered and paid for once."""
    blob = json.dumps({"v": voice_id, "o": options.canonical(), "s": style, "t": [[x.who, x.text, x.part] for x in script], "n": SENTENCE_VERSION}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------------------------------------------------------------------------- saved options (the Talk training document)
def option_presets() -> list[dict[str, Any]]:
    """The quick presets the owner has approved BY EAR (DATA in voices.json: `approved`): Calm, Warm, Quick. They only FILL the buttons; each carries its numbers per provider (only values that are button steps) and a style. The owner's ear decides which stay and what they say."""
    from app.conversation.voices import DEFAULT_FILE

    raw = json.loads(DEFAULT_FILE.read_text(encoding="utf-8")).get("option_presets") or []
    out: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict) or item.get("approved") is not True:
            continue
        per: dict[str, dict[str, Any]] = {}
        for provider, options in (item.get("options") or {}).items():
            checked = {name: options[name] for name in CONTROLS if options.get(name) is not None and name in supported_for(provider) and options[name] in {v for _i, _l, v in STEPS[name]}}
            if options.get("style") in STYLES:
                checked["style"] = options["style"]
            per[provider] = checked
        out.append({"id": str(item["id"]), "label": str(item["label"]), "approved": True, "options": per})
    return out


def saved_for(training: Mapping[str, Any] | None, choices: Mapping[str, str]) -> dict[str, tuple[str, Options]]:
    """{language: (voice id, Options)} the workspace saved with a voice, kept only while that voice is still the chosen one for the language."""
    out: dict[str, tuple[str, Options]] = {}
    doc = (training or {}).get("voice_options") if isinstance(training, Mapping) else None
    if not isinstance(doc, Mapping):
        return out
    for language, one in doc.items():
        if not isinstance(one, Mapping) or choices.get(str(language)) != one.get("voice_id"):
            continue
        address = ADDRESS_OF_CALLER.get(str((training or {}).get("caller_address")), "auto")
        out[str(language)] = (str(one["voice_id"]), Options(one.get("speed"), one.get("volume"), one.get("pitch"), one.get("variation"), address if str(language) == "te" else "auto", "auto", one.get("voice_style"), one.get("loudness")))
    return out


# ---------------------------------------------------------------------------------------------------------------------------------- the preview service
@dataclass(frozen=True)
class Rendered:
    preview_id: str
    cached: bool
    script: list[dict[str, Any]]
    voice_id: str
    engine: str
    applied: dict[str, Any]
    not_applied: list[str]
    wav: bytes
    seconds: float
    chars: int


class VoiceOptionsPreview:
    """One render through the product's own engine path (`FallbackTts`, strict: only the chosen voice's engine speaks) with every option set, a cache by `preview_id`, a runaway guard, the credit ledger
    and the record of what each workspace has heard (so "Use this voice" can only save what was heard)."""

    def __init__(self, config: VoiceConfig, factory: EngineFactory, *, clock: Callable[[], float] = time.monotonic, today: Callable[[], str] | None = None, credits_total: int = 0, day_renders: int = 0, exempt_tenants: frozenset[uuid.UUID] = frozenset()) -> None:
        self._config, self._factory, self._clock = config, factory, clock
        self.styles = False   # VOICE_STYLES (set by the wiring): the voice list carries the styles and the loudness, and a request may send them
        self._day_renders, self._exempt = day_renders, exempt_tenants   # a daily limit per workspace (app/spend_limits.py); 0: none
        self._renders: dict[tuple[uuid.UUID, str], int] = {}   # (tenant, day) -> new renders; one API instance, back to 0 after a restart: a cap on a paid voice, not an audit
        self._today = today or (lambda: time.strftime("%Y-%m-%d"))
        self._cache: OrderedDict[str, Rendered] = OrderedDict()
        self._phone: OrderedDict[str, bytes] = OrderedDict()   # the same renders through the phone band, so replaying one costs no work
        self._phone_bytes = 0
        self._minute = SlidingWindow(RUNAWAY_PER_MINUTE, 60.0, clock=clock)
        self._heard: dict[tuple[str, str], tuple[float, str, str]] = {}   # (tenant, preview id) -> (when, voice id, the options as heard)
        self._ledger: dict[str, dict[str, dict[str, float]]] = {}
        self._lock = threading.Lock()
        self._credits_total = credits_total
        self._alerted: set[int] = set()
        self._used_cartesia = 0.0

    def phone_wav(self, pid: str, wav: bytes) -> bytes:
        """The render `pid` as a phone caller hears it (app/voice/phone_band.py), filtered once and kept: the filter is plain Python and a replay must not run it again."""
        with self._lock:
            kept = self._phone.get(pid)
            if kept is not None:
                self._phone.move_to_end(pid)
                return kept
        kept = phone_band.apply_wav(wav)
        with self._lock:
            self._phone_bytes += len(kept) - len(self._phone.pop(pid, b""))   # (two requests may filter the same render side by side)
            self._phone[pid] = kept
            while self._phone_bytes > PHONE_CACHE_BYTES and self._phone:
                self._phone_bytes -= len(self._phone.popitem(last=False)[1])
        return kept

    # ---- what was heard
    def heard(self, tenant_id: uuid.UUID, pid: str, voice_id: str, options: Options) -> bool:
        """True when THIS workspace rendered (or replayed) preview `pid` in the last 24 hours AND it was this voice with these options (the style and address words included)."""
        got = self._heard.get((str(tenant_id), pid))
        return got is not None and self._clock() - got[0] < HEARD_HOURS * 3600 and got[1] == voice_id and got[2] == json.dumps(options.canonical(), sort_keys=True)

    def _mark(self, tenant_id: uuid.UUID, pid: str, voice_id: str, options: Options) -> None:
        now = self._clock()
        self._heard = {k: v for k, v in self._heard.items() if now - v[0] < HEARD_HOURS * 3600}
        self._heard[(str(tenant_id), pid)] = (now, voice_id, json.dumps(options.canonical(), sort_keys=True))

    def _take_a_render(self, tenant_id: uuid.UUID) -> None:
        """Counts one new render against the workspace's day, BEFORE the voice engine is asked (requests side by side cannot pass the limit). Raises VoiceError('daily_limit')."""
        if not self._day_renders or tenant_id in self._exempt:
            return
        with self._lock:
            day = self._today()
            used = self._renders.get((tenant_id, day), 0)
            if used >= self._day_renders:
                raise VoiceError("daily_limit")
            if (tenant_id, day) not in self._renders:
                self._renders = {k: v for k, v in self._renders.items() if k[1] == day}
            self._renders[(tenant_id, day)] = used + 1

    # ---- the ledger
    def ledger(self) -> dict[str, Any]:
        with self._lock:
            return {"day": self._today(), "days": json.loads(json.dumps(self._ledger)), "credits_total": self._credits_total or None, "cartesia_credits_used_by_previews": round(self._used_cartesia, 1)}

    def _count(self, voice: CatalogueVoice, chars: int, pid: str) -> None:
        credits = chars * CARTESIA_CREDITS_PER_CHAR if voice.provider == "cartesia" else chars * SARVAM_INR_PER_1000_CHARS / 1000
        with self._lock:
            row = self._ledger.setdefault(self._today(), {}).setdefault(voice.provider, {"renders": 0, "chars": 0, "credits_or_inr": 0.0})
            row["renders"] += 1
            row["chars"] += chars
            row["credits_or_inr"] = round(row["credits_or_inr"] + credits, 3)
            if voice.provider == "cartesia":
                self._used_cartesia += credits
        log.info("voice_options_render provider=%s chars=%d estimate=%s fp=%s cached=false", voice.provider, chars, round(credits, 2), pid)   # no word, only the numbers
        if self._credits_total > 0 and voice.provider == "cartesia":
            left = 100 * (self._credits_total - self._used_cartesia) / self._credits_total
            for level in (20, 5):
                if left <= level and level not in self._alerted:
                    self._alerted.add(level)
                    log.warning("voice_credits_low level=%d left_percent=%.1f (previews only: calls use the same credits)", level, left)

    # ---- one preview: a short sample of a call, in ONE audio file
    async def render(self, tenant_id: uuid.UUID, voice: CatalogueVoice, options: Options, style: str, opening: str, *, workspace_speed: float = 1.0, gender: str = "female", never_say: tuple[str, ...] = (), said_address: str | None = None) -> Rendered:
        """`style` is the style in force (the workspace's when the person said auto). The lines go through the same guards a call uses (labels, bare interjections, never-say, the address words) and the same engine path.
        Raises VoiceError('rate_limited') over the runaway guard and VoiceError('tts_unavailable') when no engine could speak."""
        from app.conversation.fallback import (
            FallbackTts,  # (here, not at the top: the engine path imports this module)
        )
        from app.talk_training.guard import GuardedTts

        address = options.address if options.address != "auto" else (said_address or "auto")   # what is SAID; the options kept with the voice are as sent
        script = script_for(voice.language, style, address, opening, more=self.styles)
        pid = preview_id(voice.id, options, style, script)
        hit = self._cache.get(pid)
        if hit is not None:
            self._cache.move_to_end(pid)
            self._mark(tenant_id, pid, voice.id, options)
            log.info("voice_options_render provider=%s chars=%d estimate=0 fp=%s cached=true", voice.provider, hit.chars, pid)
            return Rendered(**{**hit.__dict__, "cached": True})
        if not self._minute.allow(str(tenant_id)):
            raise VoiceError("rate_limited")
        self._take_a_render(tenant_id)
        base = FallbackTts(self._config, self._factory, chosen={voice.language: voice.id}, gender=gender, clock=self._clock, strict=True)
        base.pace = workspace_speed
        base.style = style if style != "auto" else None
        base.options = {voice.language: (voice.id, options)}
        titles = address_mod.FIXED_TITLES.get(address, ())
        base.address_allow = titles
        tts = GuardedTts(base, list(never_say), call_titles=titles)   # no goal tone: the same guard an incoming call has
        rate = base.sample_rate
        pcm = b""
        spoken_chars = 0
        for line in script:
            if not line.spoken:
                continue
            base.begin_turn()
            part = b"".join([c async for c in tts.stream(line.text, voice.language)])
            if not part:
                continue
            if pcm:
                pcm += bytes(2 * int(rate * PAUSES_MS["closing" if line.part == "closing" else "reply"] / 1000))
            pcm += part
            spoken_chars += len(line.text)
        if not pcm:
            raise VoiceError("tts_unavailable")
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes(pcm[: len(pcm) // 2 * 2])
        applied, not_applied = applied_report(options, voice)
        done = Rendered(pid, False, [{"who": x.who, "text": x.text, "spoken": x.spoken, **({"part": x.part} if x.part else {})} for x in script], voice.id, base.served_engine, applied, not_applied, buf.getvalue(), round(len(pcm) / 2 / rate, 1), spoken_chars)
        self._cache[pid] = done
        while len(self._cache) > CACHE_SIZE:
            self._cache.popitem(last=False)
        self._mark(tenant_id, pid, voice.id, options)
        self._count(voice, spoken_chars, pid)
        return done
