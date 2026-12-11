"""The voice picker (job voice-picker, owner decision of 28 Oct 2026): which voice a workspace's assistant uses on calls and in previews, per language (te, hi, kn, en).

  GET  /v1/tenants/{t}/ai-assistant/voices            any member: the catalogue per language with sample URLs, the language's default, the workspace's choice (null = the default) and which voice is active
  PUT  /v1/tenants/{t}/ai-assistant/voices            OWNER or ADMIN: {language, voice_id}  `voice_id` null clears the choice (back to the default). Only a LISTED voice OF THAT LANGUAGE, of EITHER gender, is accepted (422 otherwise); a voice of the other gender also sets the assistant's gender to the voice's (21 Nov 2026). Audited, old and new id.
  GET  /v1/tenants/{t}/ai-assistant/voices/preview?language=   OWNER or ADMIN: the SAVED opening line as a customer hears it, in the ACTIVE voice (audio/wav; the words spoken are in the header X-Spoken-Text, percent-encoded).
  POST /v1/tenants/{t}/ai-assistant/voices/preview {language, text|null, mention_ai|null, campaign_id|null, assistant_name|null}   "Hear it": the line AS ON THE SCREEN (unsaved edits included), placeholders filled and the AI sentence added as a call does; JSON {spoken_text (= resolved_opening_line), audio{mime, base64}, engine, voice_id}. 404 `no_preview` when the voice service is not configured on this system.
  GET  /v1/voice-samples/{voice_id}.mp3               NO sign-in (an <audio> tag cannot send one): the PRE-RENDERED sample of one catalogue voice, a static file. The provider is never called when someone clicks play.

The catalogue is data (app/conversation/data/voices.json); a voice stored for a workspace that is no longer in it is ignored (the default speaks). A call uses `chosen -> default -> the Bulbul v4 Flash fallback of the same gender`
(voices.py, fallback.py). The preview (the only route here that spends characters) is limited per account and per workspace and day, and cached by voice and text."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import base64
import uuid
from typing import Annotated, Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import FileResponse
from pydantic import (
    BaseModel,
    ConfigDict,
    StrictFloat,
    StrictInt,
    StringConstraints,
    model_validator,
)

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.conversation import voice_options, voice_styles
from app.conversation.preview import PREVIEW_DAILY_CHARS as PREVIEW_DAILY_CHARS  # noqa: F401
from app.conversation.sound_read import sound_of
from app.conversation.voices import (
    CALL_LANGUAGES,
    ID_FORMAT,
    SAMPLES,
    CatalogueVoice,
    VoiceConfig,
    catalogue_for,
    default_config,
    sample_text_of,
)
from app.errors import ApiError
from app.telephony import ambience, background_samples
from app.telephony import tone as tone_mod
from app.tenancy.models import Role
from app.voice.interface import VoiceError
from app.workspace.repository import WorkspaceRepository

router = APIRouter(prefix="/v1/tenants/{tenant_id}/ai-assistant", tags=["ai-assistant"])
public_router = APIRouter(prefix="/v1/voice-samples", tags=["ai-assistant"])
style_public_router = APIRouter(prefix="/v1/voice-style-samples", tags=["ai-assistant"])
STYLE_SAMPLES = SAMPLES / "styles"   # <voice>.<style>.<language>.mp3 (docs/contracts/voice-styles.md): pre-recorded, one file per recommended voice x style x language
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
AnyMember = Annotated[TenantContext, Depends(require_tenant_role())]
OwnerAdmin = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
Language = Literal["en", "te", "hi", "kn", "ta", "ml", "mr"]
Gender = Literal["female", "male"]
SAMPLE_URL = "/v1/voice-samples/{id}.mp3"
TUNED_NOTE = "Settings chosen and tested by Stack19 for phone calls: speech preparation, opening style, address rules."   # the voice itself is the provider's (cartesia or sarvam): never say or imply it is ours
NEUTRAL = {"pace": 1.0, "speed": 1.0, "volume": 1.0}   # a number equal to this is the provider's own: it is not listed as a custom setting


def tuned_note(c: CatalogueVoice) -> str | None:
    """What "tuned" truly is for THIS voice: the fixed sentence, and, only where a number differs from the provider's own, that number (a Cartesia voice at speed 1.0 claims no custom pace)."""
    if not c.tuned:
        return None
    custom = [f"{k} {v:g}" for settings in c.delivery.values() for k, v in settings.items() if k != "emotion" and v != NEUTRAL.get(k)]
    return TUNED_NOTE + (f" Delivery: {', '.join(custom)}." if custom else "")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class VoiceIn(_Strict):
    """Two forms: `{gender}` flips the workspace (its per-language choices go back to the new gender's defaults); `{language, voice_id}` picks (or, with null, clears) one language's voice."""

    gender: Gender | None = None
    language: Language | None = None
    voice_id: str | None = None
    # (2 Dec 2026, docs/contracts/voice-options-preview.md) the options set beside the voice and the id of the preview that was heard with them; `options: null` clears them
    options: dict[str, Any] | None = None
    heard: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{16}$")] | None = None

    @model_validator(mode="after")
    def _one_form(self) -> VoiceIn:
        picks = self.language is not None or "voice_id" in self.model_fields_set
        if (self.gender is not None) == picks or (picks and self.language is None):
            raise ValueError("send either {gender} or {language, voice_id}")
        return self


class VoiceOut(_Strict):
    id: str
    name: str
    label: str
    gender: Gender
    tags: list[str]
    recommended: bool
    default: bool   # the default of its gender in its language
    chosen: bool
    sample_url: str
    sample_text: str   # the exact words of the pre-rendered sample (the same sentence for every voice of a language, with the voice's own name)
    provider: Literal["cartesia", "sarvam"]   # who speaks it first; the other provider is its fallback (same language, same gender)
    sample_ready: bool   # a pre-rendered sample file exists (a new voice has none until the sample script has been run; the live "Hear it" preview always works)
    to_confirm: bool   # chosen by documented gender and style: no native listener has confirmed it yet
    sounds_like: str   # warm_friendly | calm_reassuring | bright_young | energetic | deep_confident (what it sounds like, for the picker's groups)
    best_for: list[str]   # the businesses it suits: real_estate, education, clinic, retail, auto, wholesale, finance
    # a NAMED TUNED VOICE (docs/contracts/tuned-voices.md): a Cartesia / Sarvam voice (see `provider`) with the delivery Stack19 tested by ear for phone calls; not a voice of our own
    tuned: bool = False
    base_voice_id: str | None = None   # the plain voice it is made from (a workspace that chose that one keeps it); the screen may show the tuned one in its place
    tuned_version: int | None = None
    tuned_note: str | None = None   # the one fixed sentence the badge may carry
    # docs/contracts/voice-options-preview.md (only when VOICE_OPTIONS is on): the controls this voice HAS (draw only these), the ones it has not, and what the workspace saved for it
    controls: dict[str, Any] | None = None
    no_controls: list[str] | None = None
    saved_options: dict[str, Any] | None = None
    sample_voice: bool | None = None   # (VOICE_STYLES) one of the voices of the approved website samples: Flat uses the numbers it was tuned with


class LanguageOut(_Strict):
    language: Language
    default_id: str   # the default voice of the workspace's gender
    chosen_id: str | None
    active_id: str
    voices: list[VoiceOut]   # the voices of this language that match the filters (all of them without any): women first, the default first; the screen shows the workspace's gender
    total: int = 0           # how many voices the language has before the filters (so the screen can say "12 of 80")


class VoicesOut(_Strict):
    gender: Gender
    languages: list[LanguageOut]
    option_presets: list[dict[str, Any]] | None = None   # quick presets that only FILL the controls: empty until the owner has approved each by ear (only when VOICE_OPTIONS is on)
    voice_styles: list[dict[str, Any]] | None = None   # (VOICE_STYLES, docs/contracts/voice-styles-ui.md) the ready-made styles: [{id, label{en,te,hi,kn}, blurb, default}]
    loudness: list[dict[str, Any]] | None = None   # the loudness choices: soft | normal | loud, each with its words and its gain in dB


def _repo(runtime: Runtime) -> WorkspaceRepository:
    if runtime.workspace is None:
        raise ApiError(503, "workspace_unavailable", "This is not available on this system.")
    return runtime.workspace


def _voice(c: CatalogueVoice, chosen: str | None) -> VoiceOut:
    return VoiceOut(id=c.id, name=c.name, label=c.label, gender=c.gender, tags=list(c.tags), recommended=c.recommended, default=c.default, chosen=c.id == chosen, sample_url=SAMPLE_URL.format(id=c.id), sample_text=sample_text_of(c), provider=c.provider, sample_ready=c.sample_ready, to_confirm=c.to_confirm, sounds_like=c.sounds_like, best_for=list(c.best_for), tuned=c.tuned, base_voice_id=c.base_id or None, tuned_version=c.tuned_version or None, tuned_note=tuned_note(c))  # type: ignore[arg-type]


def matches(c: CatalogueVoice, gender: str | None, provider: str | None, q: str | None, sounds_like: str | None = None, best_for: str | None = None, tuned: bool | None = None) -> bool:
    """The list filters of GET /voices: the voice's gender, its provider, what it sounds like, which business it suits, and a case-insensitive search over its id, name, label and tags."""
    if gender is not None and c.gender != gender:
        return False
    if provider is not None and c.provider != provider:
        return False
    if sounds_like is not None and c.sounds_like != sounds_like:
        return False
    if best_for is not None and best_for not in c.best_for:
        return False
    if tuned is not None and c.tuned != tuned:
        return False
    if q:
        needle = q.strip().lower()
        return needle in f"{c.id} {c.name} {c.label} {' '.join(c.tags)}".lower()
    return True


def out(config: VoiceConfig, choices: dict[str, str], gender: str = "female", *, only_gender: str | None = None, provider: str | None = None, q: str | None = None, sounds_like: str | None = None, best_for: str | None = None, tuned: bool | None = None, house: bool = False) -> VoicesOut:
    """The catalogue with this workspace's choices. A stored choice that is not (any longer) a catalogue voice of its language AND of the workspace's gender is reported as no choice."""
    rows: list[LanguageOut] = []
    for lang in CALL_LANGUAGES:
        if not config.has_voices(lang):
            continue   # a call language with no voice in the catalogue yet (job M1: Marathi): nothing to choose
        default = config.default_for(lang, gender)
        picked = config.get(choices.get(lang, ""))
        chosen = picked.id if picked is not None and picked.language == lang and picked.gender == gender and (picked.listed or picked.is_preset or picked.house) else None   # (a preset that is not shown still speaks for a workspace that chose it)
        active = config.resolve(lang, chosen, gender).id
        listed = config.voices_of(lang, listed_only=True, house=house)   # `house`: also the voices of the website samples (VOICE_STYLES)
        if not house and picked is not None and picked.house and chosen is not None:
            listed = [*listed, picked]   # the switch is off again: a workspace that chose a house voice still sees it
        rows.append(LanguageOut(language=lang, default_id=default.id, chosen_id=chosen, active_id=active, voices=[_voice(c, chosen) for c in listed if matches(c, only_gender, provider, q, sounds_like, best_for, tuned)], total=len(listed)))  # type: ignore[arg-type]
    return VoicesOut(gender=gender, languages=rows)  # type: ignore[arg-type]


def voice_state(runtime: Runtime, ctx: TenantContext) -> tuple[dict[str, str], str]:
    """The workspace's stored choices {language: voice id} and its voice gender (female unless the owner switched)."""
    raw = _repo(runtime).voice_choices(ctx.principal.token, ctx.tenant.id)
    choices = raw.get("choices", {})
    gender = raw.get("gender")
    return ({str(k): str(v) for k, v in choices.items()} if isinstance(choices, dict) else {}), (gender if gender in ("female", "male") else "female")


def choices_of(runtime: Runtime, ctx: TenantContext) -> dict[str, str]:
    return voice_state(runtime, ctx)[0]


def gender_of(runtime: Runtime, ctx: TenantContext) -> str:
    return voice_state(runtime, ctx)[1]


@router.get("/voices", response_model=VoicesOut)
def get_voices(
    ctx: AnyMember,
    runtime: RuntimeDep,
    voice_gender: Annotated[Gender | None, Query(alias="gender")] = None,
    provider: Annotated[Literal["cartesia", "sarvam"] | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=40)] = None,
    sounds_like: Annotated[Literal["warm_friendly", "calm_reassuring", "bright_young", "energetic", "deep_confident"] | None, Query()] = None,
    best_for: Annotated[str | None, Query(pattern="^[a-z_]{1,30}$")] = None,   # one of the file's best_for_words; any other word matches no voice
    tuned: Annotated[bool | None, Query()] = None,   # true: only the named tuned voices; false: only the plain ones
) -> VoicesOut:
    """`?gender=female|male&provider=cartesia|sarvam&q=text&sounds_like=warm_friendly&best_for=clinic` filter the voices of every language (a long list: 200+ voices); no filter returns them all. `gender` here is the voice filter, not the workspace's voice type. Every voice carries `sounds_like` (one of five) and `best_for` (the businesses it suits); `recommended` is exactly two women and two men in Telugu, Hindi, Kannada and English."""
    choices, gender = voice_state(runtime, ctx)
    listed = out(_config(runtime), choices, gender, only_gender=voice_gender, provider=provider, q=q, sounds_like=sounds_like, best_for=best_for, tuned=tuned, house=_styles_on(runtime))
    if _options_service(runtime) is not None:
        listed = _with_controls(runtime, ctx, listed)
    return listed


# ---- options beside each voice, and the preview that plays a short sample of the call with all of them (docs/contracts/voice-options-preview.md) ----------------------------------


def _options_service(runtime: Runtime) -> Any:
    service = runtime.call_voice
    return getattr(service, "options", None) if service is not None else None


def _styles_on(runtime: Runtime) -> bool:
    return bool(getattr(_options_service(runtime), "styles", False))


def _config(runtime: Runtime) -> VoiceConfig:
    """The list the picker shows: with VOICE_STYLES on, its own defaults (voices.json `house.defaults`), as the calls have."""
    return catalogue_for(True) if _styles_on(runtime) else default_config()


def _training(runtime: Runtime, ctx: TenantContext) -> dict[str, Any]:
    from app.talk_training.routes import training_for

    try:
        return training_for(runtime, ctx)
    except Exception:   # noqa: BLE001 - the list must come even when the training cannot be read: no saved options are shown
        return {}


def saved_options_of(training: dict[str, Any], voice: str, language: str) -> dict[str, Any] | None:
    """What the workspace saved for THIS voice: the numbers, the address word (andi when it chose "only అండీ") and the style (its tone); None when it saved nothing for it."""
    one = (training.get("voice_options") or {}).get(language)
    if not isinstance(one, dict) or one.get("voice_id") != voice:
        return None
    saved = {k: one[k] for k in ("speed", "volume", "pitch", "variation", "voice_style", "loudness") if one.get(k) is not None}
    if language == "te" and training.get("caller_address") in voice_options.ADDRESS_OF_CALLER:
        saved["address"] = voice_options.ADDRESS_OF_CALLER[training["caller_address"]]
    if training.get("tone"):
        saved["style"] = training["tone"]
    return saved or None


def _with_controls(runtime: Runtime, ctx: TenantContext, listed: VoicesOut) -> VoicesOut:
    config = default_config()
    training = _training(runtime, ctx)
    for lang in listed.languages:
        for item in lang.voices:
            voice = config.get(item.id)
            if voice is None:
                continue
            item.controls = voice_options.controls_for(voice)
            item.no_controls = voice_options.no_controls(voice)
            item.saved_options = saved_options_of(training, voice.id, lang.language)
            if _styles_on(runtime):
                item.sample_voice = voice.id in config.tuned   # one of the voices of the website samples (voices.json `house`)
            if item.saved_options is not None and not _styles_on(runtime):   # a screen without the styles must not send them back
                item.saved_options = {k: v for k, v in item.saved_options.items() if k not in ("voice_style", "loudness")} or None
    listed.option_presets = voice_options.option_presets()   # the quick presets the owner approved by ear (data in voices.json): they only fill the buttons
    if _styles_on(runtime):   # docs/contracts/voice-styles-ui.md: the ready-made styles and the loudness choice (the screen shows these in place of the raw controls)
        extra = voice_styles.listing()
        listed.voice_styles, listed.loudness = extra["voice_styles"], extra["loudness"]
    return listed


class OptionsPreviewIn(_Strict):
    language: Language
    voice_id: Annotated[str, StringConstraints(max_length=40)]
    speed: StrictFloat | StrictInt | None = None
    volume: StrictFloat | StrictInt | None = None
    pitch: StrictFloat | StrictInt | None = None
    variation: StrictFloat | StrictInt | None = None
    address: Annotated[str, StringConstraints(max_length=12)] | None = None
    style: Annotated[str, StringConstraints(max_length=16)] | None = None
    voice_style: Annotated[str, StringConstraints(max_length=16)] | None = None   # (VOICE_STYLES) flat | calm | warm | energetic | clear
    loudness: Annotated[str, StringConstraints(max_length=8)] | None = None   # (VOICE_STYLES) soft | normal | loud
    background: Annotated[str, StringConstraints(max_length=20)] | None = None   # (VOICE_STYLES) a background place to rehearse with: only the answer's `background` changes, never the audio
    background_volume_db: StrictInt | None = None


class OptionsPreviewOut(_Strict):
    preview_id: str
    cached: bool
    voice_id: str
    engine: str
    script: list[dict[str, Any]]
    applied: dict[str, Any]
    not_applied: list[str]
    audio: dict[str, Any]
    chars: int
    background: dict[str, Any] | None = None   # (VOICE_STYLES) the loop to play under the sample: {id, url, gain_db, speaking_gain_db}; null for Off or no place


def _background_for(body: OptionsPreviewIn, runtime: Runtime, ctx: TenantContext) -> dict[str, Any] | None:
    """The loop a rehearsal plays under the sample, with the gains that put it where a call has it (the same `browser_bed` the call rehearsal uses). A word that is not a place is a 422; Off or nothing sent: null.
    A volume that is not sent is the workspace's saved one, else the default level."""
    if body.background is None:
        return None
    if not _styles_on(runtime):
        raise ApiError(422, "option_not_supported", "This option does not exist.", extra={"fields": ["background"]})
    if body.background not in ambience.BACKGROUNDS:
        raise ApiError(422, "option_not_supported", "This is not one of the background places.", extra={"fields": ["background"]})
    if body.background_volume_db is not None and ambience.volume(body.background_volume_db) is None:
        raise ApiError(422, "option_out_of_range", "The background volume must be between -36 and -14.", extra={"fields": ["background_volume_db"], "min": ambience.VOLUME_MIN_DB, "max": ambience.VOLUME_MAX_DB})
    saved = body.background_volume_db if body.background_volume_db is not None else _training(runtime, ctx).get("background_volume_db")
    return ambience.browser_bed(body.background, background_samples.sample_url(body.background), saved, phone_band=True)


def voice_by_id(runtime: Runtime, voice_id: str) -> CatalogueVoice | None:
    """A voice a person may choose or hear now: one of the catalogue, or, while VOICE_STYLES is on, one of the house voices. Every route that takes a voice id asks here."""
    config = default_config()
    return config.catalogue.get(voice_id) or (config.house.get(voice_id) if _styles_on(runtime) else None)


def _offered(voice: CatalogueVoice | None, language: str, house: bool) -> bool:
    """Is this voice on the list for `language`? A house voice (the website samples) only while VOICE_STYLES is on."""
    return voice is not None and voice.language == language and (voice.listed or (voice.house and house))


def _listed_voice(voice_id: str, language: str, *, house: bool = False) -> CatalogueVoice:
    picked = default_config().get(voice_id) if ID_FORMAT.match(voice_id) else None
    if picked is None or not _offered(picked, language, house):
        raise ApiError(422, "unknown_voice", "That voice is not one of the voices on the list for this language.", extra={"fields": ["voice_id"]})
    return picked


def _parsed(raw: dict[str, Any], voice: CatalogueVoice, *, saving: bool = False, styles: bool = False) -> voice_options.Options:
    try:
        return voice_options.parse(raw, voice, saving=saving, styles=styles)
    except voice_options.OptionError as err:
        raise ApiError(422, err.code, err.message, extra={"fields": err.fields, **err.extra}) from None


@router.post("/voices/options-preview", response_model=OptionsPreviewOut)
async def voice_options_preview(body: OptionsPreviewIn, ctx: OwnerAdmin, runtime: RuntimeDep) -> OptionsPreviewOut:
    """"Hear it": a short sample of a real call (the opening, a reply with a reaction, a reply about the visit and the time, a closing) with the chosen voice and EVERY chosen option, in one audio file."""
    service = _options_service(runtime)
    if service is None:
        raise ApiError(404, "no_preview", "There is no preview on this system.")
    from app.opening.routes import rendered_opening

    voice = _listed_voice(body.voice_id, body.language, house=_styles_on(runtime))
    raw = body.model_dump(exclude={"language", "voice_id", "background", "background_volume_db"})
    for key in ("voice_style", "loudness"):
        if raw.get(key) is None:
            raw.pop(key, None)   # not sent: nothing to check (sent while VOICE_STYLES is off: refused by parse)
    options = _parsed(raw, voice, styles=_styles_on(runtime))
    sound = sound_of(runtime, ctx, body.language, voice_id=voice.id)   # THE resolution a call uses: the workspace speed and its speaking style
    style = options.style if options.style != "auto" else sound.tone
    opening, _ = rendered_opening(runtime, ctx, body.language, None, None, None, line=None, mention_ai=None, name=None)   # the business's own opening, the introduction wording and the AI mention as it set them
    never_say = tuple(str(x) for x in (_training(runtime, ctx).get("never_say") or []))
    background = _background_for(body, runtime, ctx)   # checked BEFORE the render: a bad place or level costs nothing
    said_address = None
    if body.address is None and body.language == "te":   # the screen sends no address: say what a call says for this business (sir / madam), without changing the options that are saved
        said_address = voice_options.ADDRESS_OF_CALLER.get(str(_training(runtime, ctx).get("caller_address")))
    try:
        done = await service.render(ctx.tenant.id, voice, options, style, opening, workspace_speed=sound.pace, gender=voice.gender, never_say=never_say, said_address=said_address)
    except VoiceError as err:
        if err.code == "daily_limit":
            raise ApiError(429, "rate_limited", "Too many previews today. Please try again tomorrow.", retry_after=3600) from None
        if err.code == "rate_limited":
            raise ApiError(429, "rate_limited", "Too many previews just now. Please wait a minute and try again.", retry_after=60) from None
        raise ApiError(503, "preview_unavailable", "Voice preview is not available right now.") from None
    wav = done.wav
    if _styles_on(runtime):
        wav = await asyncio.to_thread(service.phone_wav, done.preview_id, wav)   # (VOICE_STYLES) "Hear it" sounds as the customer hears it on a call: the phone band (app/voice/phone_band.py), applied after the cache, so one stored render
    return OptionsPreviewOut(preview_id=done.preview_id, cached=done.cached, voice_id=done.voice_id, engine=done.engine, script=done.script, applied=done.applied, not_applied=done.not_applied,
                             audio={"mime": "audio/wav", "base64": base64.b64encode(wav).decode("ascii"), "seconds": done.seconds}, chars=done.chars,
                             background=background)


@router.get("/voices/options-ledger")
def voice_options_ledger(ctx: OwnerAdmin, runtime: RuntimeDep) -> dict[str, Any]:
    """What the previews spent today (provider, renders, characters, estimated credits): for the owner and for the staff alert. Never a word of any line."""
    service = _options_service(runtime)
    if service is None:
        raise ApiError(404, "no_preview", "There is no preview on this system.")
    ledger: dict[str, Any] = service.ledger()
    return ledger


def _save_options(runtime: Runtime, ctx: TenantContext, body: VoiceIn, voice: CatalogueVoice | None) -> None:
    """The options heard with a voice are saved with it (the workspace's Talk training document: no migration); the address word and the style go to the two settings that already exist."""
    from app.talk_training.models import TalkTraining
    from app.talk_training.routes import _repo as training_repo

    service = _options_service(runtime)
    if service is None:
        raise ApiError(404, "no_preview", "There is no preview on this system.")
    token, tenant = ctx.principal.token, ctx.tenant.id
    stored = training_repo(runtime).get(token, tenant)
    doc: dict[str, Any] = dict(stored["doc"]) if isinstance(stored, dict) and isinstance(stored.get("doc"), dict) else _training(runtime, ctx)
    saved: dict[str, Any] = dict(doc.get("voice_options") or {})
    language = str(body.language)
    if body.options is None:
        saved.pop(language, None)
    else:
        assert voice is not None  # noqa: S101 - the caller checks
        options = _parsed(body.options, voice, saving=True, styles=_styles_on(runtime))
        if not body.heard or not service.heard(ctx.tenant.id, body.heard, voice.id, options):
            raise ApiError(409, "options_not_heard", "Press Hear it, then use this voice.")
        saved[language] = {"voice_id": voice.id, **options.numbers(), **options.styled()}
        if language == "te" and options.address in voice_options.CALLER_ADDRESS_OF:
            doc["caller_address"] = voice_options.CALLER_ADDRESS_OF[options.address]   # andi, or the business's fixed title for every caller
        elif options.address == "auto" and language == "te" and "address" in body.options:
            doc["caller_address"] = None   # back to "the call decides"
        if options.style != "auto":
            doc["tone"] = options.style
    doc["voice_options"] = saved
    try:
        valid = TalkTraining.model_validate(doc)
    except Exception:  # noqa: BLE001
        raise ApiError(422, "talk_training_invalid", "Something in the settings can't be saved.", extra={"reason": "invalid"}) from None
    training_repo(runtime).save(token, tenant, valid.model_dump(mode="json"))


@router.put("/voices", response_model=VoicesOut)
def put_voices(body: VoiceIn, ctx: OwnerAdmin, runtime: RuntimeDep) -> VoicesOut:
    config = _config(runtime)
    if body.gender is not None:
        row = _repo(runtime).set_voice_gender(ctx.principal.token, ctx.tenant.id, body.gender)
    else:
        current = gender_of(runtime, ctx)
        if body.voice_id is not None:
            picked = config.get(body.voice_id) if ID_FORMAT.match(body.voice_id) else None
            if picked is None or not _offered(picked, str(body.language), _styles_on(runtime)):
                raise ApiError(422, "validation_error", "Choose one of the voices on the list for this language.", extra={"fields": ["voice_id"]})
            if picked.gender != current:
                # the owner picks the voice they like (planner, 21 Nov 2026): the assistant's gender becomes the voice's, in the same call (pronouns and wording follow it); the other languages go back to the new gender's defaults, as a gender switch always does
                _repo(runtime).set_voice_gender(ctx.principal.token, ctx.tenant.id, picked.gender)
        if "options" in body.model_fields_set and body.voice_id is not None:
            _save_options(runtime, ctx, body, picked if body.options is not None else None)   # (before the choice: options that were not heard stop the whole save)
        row = _repo(runtime).set_voice_choice(ctx.principal.token, ctx.tenant.id, str(body.language), body.voice_id)
    raw = row.get("choices", {})
    after = "male" if row.get("gender") == "male" else "female"
    listed = out(config, {str(k): str(v) for k, v in raw.items()} if isinstance(raw, dict) else {}, after, house=_styles_on(runtime))
    return _with_controls(runtime, ctx, listed) if _options_service(runtime) is not None else listed


# ---- the preview: the opening line in the active voice ------------------------------------------------------------------------------------------------


class PreviewIn(BaseModel):
    """"Hear it": the opening line AS ON THE SCREEN (unsaved edits included). `text` null = the saved line; `mention_ai` null = the saved switch; `campaign_id` null = the workspace's own line."""

    model_config = ConfigDict(extra="forbid")

    language: Language
    text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None   # (300 is checked by the same rule as the opening line itself: 422 invalid_text)
    mention_ai: bool | None = None
    campaign_id: uuid.UUID | None = None
    assistant_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=24)] | None = None   # a name typed on the screen and not yet saved; null = the saved name (none: no name is made up)
    # 21 Nov 2026 (owner picks voices on the voice card): speak THIS listed voice live, saved or not; null = the voice in use. 422 unknown_voice for an id that is not a listed voice of `language`.
    voice_id: Annotated[str, StringConstraints(max_length=40)] | None = None
    # the tone to resolve (friendly | respectful | quick); null = the saved tone. It changes the words a call says after its opening and the pace; the opening line itself is the owner's.
    tone: Literal["friendly", "respectful", "quick", "professional", "calm_caring", "cheerful", "confident"] | None = None


class PreviewAudio(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mime: Literal["audio/wav"]
    base64: str


class PreviewOut(BaseModel):
    """`spoken_text` is the EXACT string sent to the voice engine's pronunciation step (placeholders filled, the AI sentence added when the switch says so)."""

    model_config = ConfigDict(extra="forbid")

    spoken_text: str
    resolved_opening_line: str   # the same text, under the name the card reads (app/opening/resolve.py)
    audio: PreviewAudio
    engine: str
    voice_id: str   # the catalogue voice that spoke (also X-Voice-Id on the GET)


async def _speak_opening(runtime: Runtime, ctx: TenantContext, body: PreviewIn) -> tuple[str, bytes, str, str]:
    """(the spoken text, the sound, the engine): the line as sent (or the saved one), filled with the live names and given the AI sentence exactly as a call does (rendered_opening), spoken in the workspace's chosen
    voice of the line's language through the call voice's pronunciation map. Nothing is saved and no sample sentence is added."""
    from app.assistant.language import detect_language
    from app.opening import render
    from app.opening.routes import rendered_opening

    service = runtime.call_voice
    if service is None:
        raise ApiError(404, "no_preview", "There is no preview on this system.")
    if body.text is not None and not render.valid_line(body.text):
        raise ApiError(422, "invalid_text", "The opening line must be 10 to 300 characters and may use only {customer}, {assistant}, {business} and {agent_role}.", extra={"fields": ["text"]})
    spoken, _ = rendered_opening(runtime, ctx, body.language, str(body.campaign_id) if body.campaign_id else None, None, None, line=body.text, mention_ai=body.mention_ai, name=body.assistant_name)
    found = detect_language(spoken)
    if found != "en" and found != body.language and {found, body.language} != {"hi", "mr"}:   # Hindi and Marathi share a script: a short line cannot always tell them apart
        raise ApiError(422, "language_mismatch", "This line is written in a different language from the one chosen.", extra={"fields": ["language"]})
    picked = None
    if body.voice_id is not None:
        picked = default_config().get(body.voice_id) if ID_FORMAT.match(body.voice_id) else None
        if picked is None or not _offered(picked, body.language, _styles_on(runtime)):
            raise ApiError(422, "unknown_voice", "That voice is not one of the voices on the list for this language.", extra={"fields": ["voice_id"]})
    try:
        sound = sound_of(runtime, ctx, body.language, voice_id=body.voice_id, tone=body.tone)   # THE resolution a call uses (app/conversation/sound.py): the voice, and the speed
        # a picked voice speaks as itself, even when it is of the other gender from the one saved (the owner is listening to choose)
        speaking = picked.id if picked else sound.voice.id
        saved = voice_options.saved_for(_training(runtime, ctx), {body.language: speaking})
        wav, engine, voice_id = await service.speak(ctx.tenant.id, body.language, speaking, spoken, picked.gender if picked else sound.gender, sound.pace, saved)
    except VoiceError as err:
        if err.code == "rate_limited":
            raise ApiError(429, "rate_limited", "Too many previews today. Please try again tomorrow.", retry_after=3600) from None
        raise ApiError(404, "no_preview", "There is no preview on this system right now.") from None
    return spoken, wav, engine, voice_id


@router.get("/voices/preview")
async def voice_preview(ctx: OwnerAdmin, runtime: RuntimeDep, language: Annotated[Language, Query()]) -> Response:
    """The SAVED opening line as a customer hears it (audio/wav); the words spoken are in the header `X-Spoken-Text` (percent-encoded UTF-8). To hear an unsaved line use POST."""
    spoken, wav, engine, voice_id = await _speak_opening(runtime, ctx, PreviewIn(language=language))
    return Response(content=wav, media_type="audio/wav", headers={"Cache-Control": "private, max-age=3600", "X-Voice-Engine": engine, "X-Voice-Id": voice_id, "X-Spoken-Text": quote(spoken, safe="")})


@router.post("/voices/preview", response_model=PreviewOut)
async def voice_preview_line(body: PreviewIn, ctx: OwnerAdmin, runtime: RuntimeDep) -> PreviewOut:
    """"Hear it": the line as it is on the screen, unsaved edits included, in the workspace's chosen voice for its language. Returns the exact words spoken so the screen can show them."""
    spoken, wav, engine, voice_id = await _speak_opening(runtime, ctx, body)
    return PreviewOut(spoken_text=spoken, resolved_opening_line=spoken, audio=PreviewAudio(mime="audio/wav", base64=base64.b64encode(wav).decode("ascii")), engine=engine, voice_id=voice_id)


# ---- the pre-rendered sample (no sign-in) ----------------------------------------------------------------------------------------------------------------


@public_router.get("/{file_name}")
def sample(file_name: str) -> Response:
    voice_id = file_name[:-4] if file_name.endswith(".mp3") else ""
    voice = default_config().catalogue.get(voice_id) if ID_FORMAT.match(voice_id) else None  # only an id of the catalogue becomes a path: nothing the caller types reaches the file system
    if voice is None or not voice.sample_file.is_file():
        raise ApiError(404, "no_sample", "There is no sample for this voice.")
    return FileResponse(voice.sample_file, media_type="audio/mpeg", headers={"Cache-Control": "public, max-age=86400"})


@style_public_router.get("/{file_name}")
def style_sample(file_name: str) -> Response:
    """`<voice id>.<style>.<language>.mp3`. Only a voice of the catalogue, a known style and a call language become a path: nothing the caller types reaches the file system."""
    parts = file_name[:-4].split(".") if file_name.endswith(".mp3") else []
    voice_id, style, language = (parts + ["", "", ""])[:3] if len(parts) == 3 else ("", "", "")
    voice = default_config().catalogue.get(voice_id) if ID_FORMAT.match(voice_id) else None
    known = voice is not None and style in tone_mod.CHOICES and language in ("te", "hi", "kn", "en")
    # the path is taken from the folder's own listing, never built from what the caller typed
    path = {f.name: f for f in STYLE_SAMPLES.glob("*.mp3")}.get(f"{voice_id}.{style}.{language}.mp3") if known else None
    if path is None:
        raise ApiError(404, "no_sample", "There is no sample for this voice.")
    return FileResponse(path, media_type="audio/mpeg", headers={"Cache-Control": "public, max-age=86400"})
