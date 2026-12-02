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

from app.conversation.voices import CatalogueVoice, VoiceConfig
from app.integrations.ratelimit import SlidingWindow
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
SUPPORTED: dict[str, tuple[str, ...]] = {"cartesia": ("speed", "volume"), "sarvam": ("speed", "volume", "pitch", "variation")}
STYLES = ("friendly", "respectful", "quick", "professional", "calm_caring", "cheerful", "confident")
ADDRESSES = ("andi", "sir", "madam")   # `auto` is also valid everywhere; only Telugu has the three words
SAVEABLE_ADDRESSES = ("auto", "andi")   # sir and madam are for listening: a call never calls everybody sir or everybody madam (the owner's rule of 1 Dec 2026)
RUNAWAY_PER_MINUTE = 30   # renders a minute per workspace (cache hits do not count): a bug loop or a script, never a person
CACHE_SIZE = 256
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

    def numbers(self) -> dict[str, float]:
        return {k: v for k in ("speed", "volume", "pitch", "variation") if (v := getattr(self, k)) is not None}

    def canonical(self) -> dict[str, Any]:
        return {**self.numbers(), "address": self.address, "style": self.style}

    @property
    def empty(self) -> bool:
        return not self.numbers()


def _round(value: float, step: float) -> float:
    return round(round(value / step) * step, 4)


def supported_for(provider: str) -> tuple[str, ...]:
    return SUPPORTED.get(provider, ())


def controls_for(voice: CatalogueVoice) -> dict[str, Any]:
    """The `controls` object of a voice in the list (a control is drawn only if it is a key here)."""
    out: dict[str, Any] = {name: {"min": lo, "max": hi, "step": step, "default": default} for name, (lo, hi, step, default) in CONTROLS.items() if name in supported_for(voice.provider)}
    if voice.language == "te":
        out["address"] = ["auto", *ADDRESSES]
    out["style"] = ["auto", *STYLES]
    return out


def no_controls(voice: CatalogueVoice) -> list[str]:
    return [name for name in CONTROLS if name not in supported_for(voice.provider)]


def parse(raw: Mapping[str, Any], voice: CatalogueVoice, *, saving: bool = False) -> Options:
    """Validate what the screen sent for `voice`: a control the voice does not have is refused (never ignored), a number is rounded to its step and then range-checked."""
    unknown = sorted(set(raw) - set(CONTROLS) - {"address", "style"})
    if unknown:
        raise OptionError("option_not_supported", "This option does not exist.", unknown)
    values: dict[str, float | None] = {}
    for name, (lo, hi, step, _default) in CONTROLS.items():
        value = raw.get(name)
        if value is None:
            values[name] = None
            continue
        if name not in supported_for(voice.provider):
            raise OptionError("option_not_supported", f"This voice has no {name} setting.", [name])
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise OptionError("option_out_of_range", f"{name} must be a number.", [name], {"min": lo, "max": hi})
        rounded = _round(float(value), step)
        if not lo - 1e-9 <= rounded <= hi + 1e-9:
            raise OptionError("option_out_of_range", f"{name} must be between {lo:g} and {hi:g}.", [name], {"min": lo, "max": hi})
        values[name] = rounded
    address = raw.get("address")
    address = "auto" if address is None else address
    if address not in ("auto", *ADDRESSES) or (address != "auto" and voice.language != "te"):
        raise OptionError("option_not_supported", "This voice has no such way to address the caller.", ["address"])
    if saving and address not in SAVEABLE_ADDRESSES:
        raise OptionError("address_not_saveable", "Sir and madam are used only when the call knows who is speaking.", ["address"])
    style = raw.get("style")
    style = "auto" if style is None else style
    if style not in ("auto", *STYLES):
        raise OptionError("option_not_supported", "This is not one of the speaking styles.", ["style"])
    return Options(values["speed"], values["volume"], values["pitch"], values["variation"], address, style)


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
    return applied, not_applied


# ---------------------------------------------------------------------------------------------------------------------------------- the sentences (fixed, human-checked, no model call)
_LEAD = {
    "te": {"friendly": "హలో, చెప్పండి.", "respectful": "నమస్కారం అండీ, చెప్పండి.", "quick": "ఆ, చెప్పండి.", "professional": "నమస్కారం, చెప్పండి.", "calm_caring": "ఏం పర్లేదు, చెప్పండి.", "cheerful": "ఆహా, చెప్పండి!", "confident": "హా, చెప్పండి."},
    "en": {"friendly": "Sure, go ahead.", "respectful": "Good day, how can I help?", "quick": "Yes, tell me.", "professional": "Hello, how may I help you?", "calm_caring": "No problem, take your time.", "cheerful": "Oh nice, go ahead!", "confident": "Yes, go ahead."},
    "hi": {"friendly": "हाँ जी, बताइए।", "respectful": "नमस्ते जी, बताइए।", "quick": "हाँ, बताइए।", "professional": "नमस्ते, कहिए।", "calm_caring": "कोई बात नहीं, आराम से बताइए।", "cheerful": "अरे वाह, बताइए!", "confident": "जी, बताइए।"},
    "kn": {"friendly": "ಹೇಳಿ.", "respectful": "ನಮಸ್ಕಾರ, ಹೇಳಿ.", "quick": "ಹಾ, ಹೇಳಿ.", "professional": "ನಮಸ್ಕಾರ, ಹೇಳಿ.", "calm_caring": "ಪರವಾಗಿಲ್ಲ, ಹೇಳಿ.", "cheerful": "ಓಹೋ, ಹೇಳಿ!", "confident": "ಹಾ, ಹೇಳಿ."},
}
_BODY = {
    "te": "రేపు Monday సాయంత్రం shop కి రావచ్చు{word}. Two years warranty కూడా ఉంటుంది.",
    "en": "You can come to the shop tomorrow, Monday evening. There is a two years warranty too.",
    "hi": "कल Monday शाम को shop आ सकते हैं, two years की warranty भी है।",
    "kn": "ನಾಳೆ Monday ಸಂಜೆ shop ಗೆ ಬರಬಹುದು, two years warranty ಕೂಡ ಇದೆ.",
}
_WORD = {"auto": " అండీ", "andi": " అండీ", "sir": " సార్", "madam": " మేడం"}


def sentence_for(language: str, style: str, address: str) -> str:
    """The preview sentence: a short lead for the style, a day of the week and a length of time in English (how a call speaks), and the polite word for Telugu. 60 to 120 characters."""
    lead = _LEAD.get(language, _LEAD["en"])[style if style in STYLES else "friendly"]
    body = _BODY.get(language, _BODY["en"])
    return f"{lead} {body.format(word=_WORD.get(address, _WORD['auto']))}" if language == "te" else f"{lead} {body}"


def preview_id(voice_id: str, options: Options, style: str, sentence: str) -> str:
    """16 hex characters: the same voice, options (as rounded), resolved style and sentence give the same id, so the same sound is rendered and paid for once."""
    blob = json.dumps({"v": voice_id, "o": options.canonical(), "s": style, "t": sentence, "n": SENTENCE_VERSION}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


# ---------------------------------------------------------------------------------------------------------------------------------- saved options (the Talk training document)
def saved_for(training: Mapping[str, Any] | None, choices: Mapping[str, str]) -> dict[str, tuple[str, Options]]:
    """{language: (voice id, Options)} the workspace saved with a voice, kept only while that voice is still the chosen one for the language."""
    out: dict[str, tuple[str, Options]] = {}
    doc = (training or {}).get("voice_options") if isinstance(training, Mapping) else None
    if not isinstance(doc, Mapping):
        return out
    for language, one in doc.items():
        if not isinstance(one, Mapping) or choices.get(str(language)) != one.get("voice_id"):
            continue
        address = "andi" if (training or {}).get("caller_address") == "andi_only" else "auto"
        out[str(language)] = (str(one["voice_id"]), Options(one.get("speed"), one.get("volume"), one.get("pitch"), one.get("variation"), address if str(language) == "te" else "auto", "auto"))
    return out


# ---------------------------------------------------------------------------------------------------------------------------------- the preview service
@dataclass(frozen=True)
class Rendered:
    preview_id: str
    cached: bool
    spoken_text: str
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

    def __init__(self, config: VoiceConfig, factory: EngineFactory, *, clock: Callable[[], float] = time.monotonic, today: Callable[[], str] | None = None, credits_total: int = 0) -> None:
        self._config, self._factory, self._clock = config, factory, clock
        self._today = today or (lambda: time.strftime("%Y-%m-%d"))
        self._cache: OrderedDict[str, Rendered] = OrderedDict()
        self._minute = SlidingWindow(RUNAWAY_PER_MINUTE, 60.0, clock=clock)
        self._heard: dict[tuple[str, str], float] = {}
        self._ledger: dict[str, dict[str, dict[str, float]]] = {}
        self._lock = threading.Lock()
        self._credits_total = credits_total
        self._alerted: set[int] = set()
        self._used_cartesia = 0.0

    # ---- what was heard
    def heard(self, tenant_id: uuid.UUID, pid: str) -> bool:
        stamp = self._heard.get((str(tenant_id), pid))
        return stamp is not None and self._clock() - stamp < HEARD_HOURS * 3600

    def _mark(self, tenant_id: uuid.UUID, pid: str) -> None:
        now = self._clock()
        self._heard = {k: t for k, t in self._heard.items() if now - t < HEARD_HOURS * 3600}
        self._heard[(str(tenant_id), pid)] = now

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

    # ---- one preview
    async def render(self, tenant_id: uuid.UUID, voice: CatalogueVoice, options: Options, style: str, *, workspace_speed: float = 1.0, gender: str = "female") -> Rendered:
        """`style` is the style in force (the workspace's when the person said auto). Raises VoiceError('rate_limited') over the runaway guard and VoiceError('tts_unavailable') when no engine could speak."""
        from app.conversation.fallback import (
            FallbackTts,  # (here, not at the top: the engine path imports this module)
        )

        sentence = sentence_for(voice.language, style, options.address)
        pid = preview_id(voice.id, options, style, sentence)
        hit = self._cache.get(pid)
        if hit is not None:
            self._cache.move_to_end(pid)
            self._mark(tenant_id, pid)
            log.info("voice_options_render provider=%s chars=%d estimate=0 fp=%s cached=true", voice.provider, hit.chars, pid)
            return Rendered(**{**hit.__dict__, "cached": True})
        if not self._minute.allow(str(tenant_id)):
            raise VoiceError("rate_limited")
        tts = FallbackTts(self._config, self._factory, chosen={voice.language: voice.id}, gender=gender, clock=self._clock, strict=True)
        tts.pace = workspace_speed
        tts.style = style if style != "auto" else None
        tts.options = {voice.language: (voice.id, options)}
        tts.begin_turn()
        pcm = b"".join([c async for c in tts.stream(sentence, voice.language)])
        if not pcm:
            raise VoiceError("tts_unavailable")
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(tts.sample_rate)
            w.writeframes(pcm[: len(pcm) // 2 * 2])
        applied, not_applied = applied_report(options, voice)
        done = Rendered(pid, False, sentence, voice.id, tts.served_engine, applied, not_applied, buf.getvalue(), round(len(pcm) / 2 / tts.sample_rate, 1), len(sentence))
        self._cache[pid] = done
        while len(self._cache) > CACHE_SIZE:
            self._cache.popitem(last=False)
        self._mark(tenant_id, pid)
        self._count(voice, len(sentence), pid)
        return done
