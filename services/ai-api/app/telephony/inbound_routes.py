"""Exotel's Voicebot applet -> our phone assistant, INBOUND only (app/telephony/inbound.py has the rules). Two public addresses (no sign-in: Exotel cannot sign in; the token and Exotel's own confirmation are the
fence):

  GET|POST /v1/telephony/exotel/stream-url   -> 200 {"url": "wss://.../v1/telephony/exotel/stream?sample-rate=8000&t=<token>"}; 403 {"error": ...} while inbound is off or the caller is not on the sandbox list
  WS       /v1/telephony/exotel/stream?t=...  the call itself

NOTE: no `from __future__ import annotations` here (FastAPI reads the endpoint signatures at registration)."""

# ruff: noqa: E501

import asyncio
import logging
import time
import uuid
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field, replace
from datetime import timedelta, timezone
from functools import lru_cache, partial
from typing import Any, cast

from fastapi import APIRouter, Request, WebSocket
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from starlette.websockets import WebSocketDisconnect

from app.agents.register import address as address_mod
from app.agents.register.address import call_titles
from app.browser_voice.audio import OUT_RATE
from app.browser_voice.limits import Ledger
from app.browser_voice.routes import OWNER_SILENCE_MS, stt_mode_for
from app.browser_voice.runtime import BrowserVoice
from app.browser_voice.session import Parts
from app.commerce import facts as commerce_facts
from app.connectors.phone import normalise, normalise_line
from app.conversation import voice_options
from app.conversation.fallback import FallbackTts
from app.conversation.pronounce import default_pronunciations
from app.conversation.providers import (
    REPLY_MAX_TOKENS,
    STT_OPENS,
    V3,
    V4,
    AnthropicStream,
    Fell,
    SarvamChatStream,
    SarvamRealtimeStt,
)
from app.conversation.sound import Stored, clamp_speed, resolve_sound, tone_of
from app.employees import apply as employees_apply
from app.employees import copies
from app.errors import ApiError
from app.logging_safety import one_line
from app.opening import greeting
from app.opening.source_phrase import number_from
from app.packs.registry import walk_in
from app.qualification import calls as qualification_calls
from app.talk_training import follow_up as follow_up_mod
from app.talk_training import introduce as introduce_mod
from app.telephony import (
    ambience,
    backchannel,
    call_back_number,
    call_samples,
    caller_guard,
    caller_memory,
    exotel,
    fact_pack,
    gate,
    hand_over,
    hours_guard,
    inbound,
    line_language,
    persona,
    return_words,
    shop_hours,
    visit_change,
    visit_message,
    visit_week,
    word_hints,
)
from app.telephony.call_opening import call_opening
from app.telephony.call_session import CallPlan, run_call
from app.telephony.fact_pack import FactPack
from app.telephony.greeting_audio import GREETINGS
from app.telephony.inbound_store import InboundStore
from app.telephony.language_ear import (
    DETECTOR_SILENCE_MS,
    EAR_MODEL,
    LanguageEar,
    allowed_languages,
)
from app.telephony.model import FirstTokenFallback
from app.telephony.opening_store import OpeningStore, opening_path
from app.telephony.refused_calls import CapacityAlarm, MissedCalls
from app.telephony.spoken_amounts import bare_paise, numbers_in
from app.voice.budget import PER_CALL, Hold, VoiceBudget

log = logging.getLogger("app.telephony.inbound")
router = APIRouter(prefix="/v1/telephony/exotel", tags=["telephony"])


@dataclass
class InboundService:
    """Built by app/main.py only when TELEPHONY_MODE is sandbox or live AND the stream secret, the public address and the scheduler account are configured; None otherwise (both addresses answer 'off')."""

    secret: bytes
    public_base: str
    gate_settings: gate.Settings
    store: InboundStore
    calls: inbound.ExotelCalls | None
    cost_paise_per_minute: int
    cost_pulse_s: int = 60
    cost_paise_per_minute_inbound: int | None = None   # an inbound call's own rate when it differs from the outbound one
    language: str = "en"
    llm_choice: str = "haiku"
    recording_notice: bool = False   # VOICELINK_RECORDING_EXPECTED: VoiceLink records these calls (owner, 28 Nov 2026), so the opening says so
    monitor_allowed: bool = False   # TAKEOVER_ALLOWED: listening in is available on this deployment; a workspace whose Owner switched it on says "this call may be monitored" (lawyer's opinion, 25 Nov 2026)
    listen_turns: int = 0   # TELEPHONY_LANGUAGE_LISTEN_TURNS: how many caller turns a second recogniser listens for another language (0: off)
    first_token_s: float = 1.2   # TELEPHONY_FIRST_TOKEN_MS: with Sarvam speaking, the longest it may stay silent before the same turn goes to Haiku
    business: str = "the business"   # what the opening line names (TELEPHONY_INBOUND_BUSINESS; the scheduler account does not read workspace names)
    max_call_s: int = 300
    call_summaries: bool = False   # the short summary, outcome and name after each call (owner, 7 Nov 2026): on in the real wiring; off in tests, so no test ever asks a real model
    english_lines: bool = False   # the English line under each non-English caption (owner, 7 Nov 2026): on in the real wiring; off in tests, so no test ever asks a real model
    url_format: str = "json"   # EXOTEL_STREAM_URL_FORMAT: json ({"url": ...}, the documented form) | text (the bare wss address)
    parts_for: Callable[[Any, str, str, str], tuple[Parts, str]] | None = None   # tests: fake recogniser, voice and model
    last_numbers: dict[str, Any] | None = None   # the numbers of the last call (the log line's), for the sandbox report
    our_sid: str | None = None   # EXOTEL_SID: the start message's account_sid is compared with it (yes / no in the log, never the value)
    trial: inbound.TrialRule | None = None   # the shared trial number's rule (sandbox only; app/telephony/inbound.py TrialRule)
    trial_count: inbound.DayCount = field(default_factory=inbound.DayCount)
    budget: VoiceBudget | None = None   # our cap on Cartesia (app/voice/budget.py); None only where no database is wired (tests that do not test it)
    opening_store: OpeningStore | None = None   # the opening kept across restarts (Supabase Storage, `call-openings`); None: memory only
    outbound: Any = None   # app/telephony/plivo_outbound.PlivoOutbound: places a call (phase B); None: this deployment places none
    outbound_repo: Any = None   # app/telephony/plivo_outbound.PostgrestOutboundRepo: ends a placed call nobody answered (phase B)
    voicelink: Any = None   # app/telephony/voicelink_routes.VoicelinkConfig when VoiceLink calls are switched on here (VOICELINK_WS_TOKEN); None: the VoiceLink address answers nothing
    plivo: Any = None   # app/telephony/plivo_routes.PlivoConfig when Plivo calls are switched on here; None: the Plivo addresses answer "off"
    charge: Any = None   # app/billing/call_charge.CallCharger: the wallet's charge at the end of a call (BILLING_CHARGE_CALLS); None: no charge
    percent_guard: bool = False   # PERCENT_GUARD (9 Dec 2026): a percent figure the owner never wrote (notes, FAQ answers) is never spoken (app/percent_guard.py); off: as before
    employees_on: bool = False   # EMPLOYEES (26 Nov 2026): a call reads the AI employee that answers it (app/employees/apply.py); off: the single business assistant, as before
    call_samples: bool = False   # CALL_SAMPLES (25 Dec 2026): photos on WhatsApp while the caller is on the phone, for a business that chose it (app/telephony/call_samples.py); off: as before
    visit_confirm: bool = False   # VISIT_CONFIRM_WHATSAPP (25 Dec 2026): after a visit time is agreed, one question about the details on WhatsApp (app/telephony/visit_message.py); off: as before
    keep_questions: bool = False   # COULD_NOT_ANSWER: questions the assistant had no answer to are written down for the shop (app/not_answered); off: the summary is asked exactly what it was asked before
    employee_copies: bool = False   # EMPLOYEE_COPY (25 Dec 2026): a copy of the main assistant answers its own numbers (app/employees/copies.py); off: the main assistant answers them
    qualification_on: bool = False   # QUALIFICATION (docs/contracts/qualification.md): the job's own questions are asked on its calls and their answers and the rule's result are stored; off: nothing of it
    hand_over_on: bool = False   # CALL_HAND_OVER: a shop may have a caller who asks for a person connected to the owner's phone (app/telephony/hand_over.py); off: nothing is read, somebody calls back
    key_ring: Any = None   # app/suppression/keys.KeyRing: the keyed hash a do-not-call number without a saved contact is listed by
    hung_up_call_back: bool = False   # HUNG_UP_CALL_BACK: a caller who hung up before they were helped (or whom we could not take) is an entry in "Needs you" with the number, 7 days, for a person to call; off: nothing about it is written
    visit_changes: bool = False   # CALL_VISIT_CHANGES: a caller moves or cancels a visit they have on the call (visit_change.py). Off: nothing is asked and the instructions are those of before
    caller_memory: bool = False   # CALLER_MEMORY: the assistant knows a returning caller (caller_memory.py). Off: nothing is asked and the instructions are those of before
    history_match: bool = False   # CALL_HISTORY_MATCH: at the end of an incoming call its number is compared with the saved contacts, so the call is in that person's history; the number is not stored. Off: not asked
    missed: MissedCalls | None = None   # REFUSED_CALLS_RECORD: an incoming call refused because every line was busy is written as a missed call (app/telephony/refused_calls.py); None: nothing about it is written
    capacity: CapacityAlarm | None = None   # tells the staff that the lines are nearly full or that calls were refused; None: nobody is told (tests)
    backchannels: bool = True   # the assistant's small listening sounds; off with TELEPHONY_FAKE_PROVIDERS (the real voice makes them)
    usage: Any = None   # app/ops/usage.UsageRecorder: what each provider was used for at the end of a call (the usage ledger); None: nothing is recorded



@dataclass(frozen=True)
class OutboundCall:
    """What makes a call OUTBOUND (job 3 phase B): its row already exists (it was begun when the call was placed), the words of its purpose, and the opening the business chose. Everything else is the same pipeline."""

    row_id: uuid.UUID
    language: str
    purpose: str                    # one of the gate's purposes (visit_reminder, payment_reminder, ...)
    goal: str | None = None         # the sentence the assistant is given as the goal of the call (None: the purpose's own)
    opening_line: str | None = None # the opening with placeholders ({assistant} {business}), or None: the standard outbound opening
    questions: tuple[dict[str, str], ...] = ()   # a Lead Desk task call: the plan's questions ({key, type, text}); the end-of-call record answers exactly these
    owner_test: bool = False         # the Owner's own test call (not a Lead Desk call to a customer): the only call on which casual and "Introduce as" can apply
    introduce: tuple[str, str | None] | None = None   # the Owner's per-call "Introduce as" (kind, text) on a test call; None: the workspace's saved setting
    person_name: str | None = None   # the called person's name when the contact record has one (Lead Desk): the Respectful tone says "Name గారు"
    person_gender: str | None = None # "male" | "female" only when the contact or the goal says so: it decides whether a title may be used
    job: str | None = None          # the job that placed the call (speed_to_lead, followups, store_visits, offers) or None: its own "say AI when greeting" override applies (app/opening/greeting.py)
    employee_id: uuid.UUID | None = None   # the AI employee that does this call (None: the default one)
    kind: str = "goal"              # test | goal | task: which opening the call has (plivo_outbound.opening_for), so the answer can rebuild it with or without the AI words
    tone: str = "friendly"           # respectful | friendly | casual (app/telephony/tone.py): the register of a goal call; casual only on the Owner's own test call
    source_tag: str | None = None    # a speed-to-lead call: where the enquiry was sent (a source tag); the opening says "the enquiry you sent on our website" (app/opening/source_phrase.py)

class StarletteWire:
    """Exotel's WebSocket as the phone line's wire (text frames)."""

    def __init__(self, ws: WebSocket) -> None:
        self._ws = ws
        self.close_code: int | None = None   # the WebSocket close code when the provider closed it (for the end-of-call log)
        self.close_reason: str | None = None   # the text of the provider's close frame as a closed word (never free text); None when it sent none (code 1005)
        self.opened = time.monotonic()   # when the stream was opened: Exotel counts the call from here, our own duration from admission

    async def send_text(self, data: str) -> None:
        await self._ws.send_text(data)

    async def receive_text(self) -> str | None:
        try:
            message = await self._ws.receive()
        except (WebSocketDisconnect, RuntimeError):
            return None
        if message.get("type") == "websocket.disconnect":
            code = message.get("code")
            self.close_code = code if isinstance(code, int) else None
            self.close_reason = exotel.closed_word(message.get("reason") if isinstance(message.get("reason"), str) else None)
            return None
        text = message.get("text")
        if text is None and message.get("bytes") is not None:
            text = bytes(message["bytes"]).decode("utf-8", "replace")
        return text if isinstance(text, str) else ""

    async def close(self) -> None:
        with suppress(Exception):
            await self._ws.close()


def _service(app: Any) -> InboundService | None:
    runtime = getattr(app.state, "runtime", None)
    return getattr(runtime, "phone_inbound", None) if runtime is not None else None


async def _params(request: Request) -> dict[str, str]:
    params = {k: str(v) for k, v in request.query_params.items()}
    if request.method == "POST":
        with suppress(Exception):
            form = await request.form()
            params.update({k: str(v) for k, v in form.items()})
    return params


@router.get("/stream-url")
@router.post("/stream-url")
async def stream_url(request: Request) -> Response:
    """Exotel asks once per call. A caller who is named and is not on the sandbox list never gets a token (the gate decides again on the stream, with Exotel's own confirmation).
    The answer is `{"url": "wss://..."}` (JSON, the documented form) unless EXOTEL_STREAM_URL_FORMAT=text, which answers the bare address as text/plain (the other reading of Exotel's docs)."""
    service = _service(request.app)
    params = await _params(request)
    # what Exotel sends, NAMES only (never a value: a caller's number is in there): to learn the request's shape on the first real calls
    log.info("exotel_stream_url request method=%s headers=%s params=%s", request.method, one_line(",".join(sorted(k.lower() for k in request.headers.keys())), 400), one_line(",".join(sorted(params)), 400) or "-")
    flow_ms = inbound.exotel_flow_ms(params.get("Created"), params.get("CurrentTime"))
    log.info("exotel_flow_timing flow_ms=%s", "unknown" if flow_ms is None else flow_ms)   # Exotel's own time from the call's start to asking us (its connect and its flow)
    if service is None or service.gate_settings.mode == "off" or not service.secret:   # (no Exotel secret: this deployment answers Plivo only)
        log.info("exotel_stream_url refused=off")
        raise ApiError(403, "telephony_off", "Phone calls are not answered here.")
    raw_caller = inbound.first(params, "CallFrom", "From", "from")
    caller = normalise(raw_caller)
    ours = service.trial.caller if service.trial is not None and service.trial.caller else next(iter(sorted(service.gate_settings.sandbox_numbers)), None)
    log.info("exotel_stream_url %s from_vs_callfrom=%s", inbound.caller_diagnosis(raw_caller, ours),
             "same" if normalise(params.get("From", "")) == normalise(params.get("CallFrom", "")) else "differ")
    # the shared trial number may pass on an altered caller number (the stream decides there, without the caller); every other number: a named caller off the sandbox list gets no address
    if caller is not None and service.trial is None and service.gate_settings.mode == "sandbox" and caller not in service.gate_settings.sandbox_numbers:
        log.info("exotel_stream_url refused=not_on_sandbox_list")
        raise ApiError(403, "not_on_sandbox_list", "This number is not answered here.")
    call_sid = inbound.first(params, "CallSid", "call_sid", "CallSID")
    log.info("exotel_stream_url call_sid_fp=%s", inbound.fingerprint(service.secret, call_sid))
    # the shared trial number is in `To` here, while the start message's `to` is the line the call landed on (5 Nov 2026): the token carries "this call came in on the trial number", signed
    to_trial = service.trial is not None and normalise_line(inbound.first(params, "To", "to")) == service.trial.number
    log.info("exotel_stream_url to_is_trial=%s callto_is_trial=%s", "yes" if to_trial else "no",
             "yes" if service.trial is not None and normalise_line(params.get("CallTo", "")) == service.trial.number else "no")
    token = inbound.mint(service.secret, inbound.monotonic(), call_sid, inbound.TRIAL_MARK if to_trial else "")
    url = inbound.stream_url(service.public_base, token)
    log.info("exotel_stream_url issued format=%s token_in=path url_chars=%d", service.url_format, len(url))
    if service.url_format == "text":
        return PlainTextResponse(url)
    return JSONResponse({"url": url})


def visit_label(slot: dict[str, Any]) -> str:
    """A slot as the assistant says it: "Tue 3 Nov 10:00" (India time); a day without a free time: "Sun 8 Nov CLOSED"."""
    from datetime import date

    try:
        day = date.fromisoformat(str(slot.get("date")))
        return f"{day.strftime('%a')} {day.day} {day.strftime('%b')} {slot.get('start') or visit_week.NONE.get(str(slot.get('none')), visit_week.NONE['full'])}"
    except ValueError:
        return str(slot.get("start") or "")


def goal_amounts(text: str) -> frozenset[int]:
    """The amounts a goal says ("tell them the saree is 14,000") or a shop's name holds ("Rs 499 Sarees"), in paise: the call may say them. What cannot be read is not allowed."""
    return frozenset(a for a in (*fact_pack.all_amounts_paise(text, price_context=True), *bare_paise(text, price_context=True)) if a > 0)


def phone_parts(bv: BrowserVoice, business: str, language: str, llm_choice: str, training: dict[str, Any] | None = None, visit_labels: tuple[str, ...] = (), assistant: str | None = None,
                corrections: tuple[str, ...] = (), outbound: OutboundCall | None = None, mention_ai: bool | None = None, stored: Stored | None = None, first_token_s: float = 1.2, pack: FactPack | None = None, percent_guard: bool = False, recording_notice: bool = False, monitor_notice: bool = False, employee: str = "", listen_turns: int = 0, languages: frozenset[str] = frozenset(), goal_pack: FactPack | None = None, own: copies.Own | None = None, hints_for: Callable[[str], tuple[str, ...]] | None = None) -> tuple[Parts, str]:
    """The Live-talk parts for a phone caller: the recogniser in the CALL's language (te-IN on a Telugu line; owner, 6 Nov 2026: "auto" let a caller's "hello" turn a Telugu call English),
    following the call when it switches (app/telephony/language_rule.py), the workspace's default voices, the phone model (Haiku unless TELEPHONY_LLM=sarvam),
    the phone persona's system prompt (approved facts only: none yet for an inbound sandbox call, so it answers what it can and offers to pass on the rest) and the inbound opening line, which says it is an AI."""
    if llm_choice == "sarvam":
        # Sarvam speaks ONLY behind the first-token deadline (docs/runbooks/phone-model.md): if it sends no first piece within `first_token_s` (about one request in ten hangs for 30 s on its own), the SAME turn
        # goes to Haiku at once. `model` is the fallback's model id (the primary uses its own).
        llm: Any = FirstTokenFallback(SarvamChatStream(bv.sarvam_key, max_tokens=REPLY_MAX_TOKENS, client=bv.client), AnthropicStream(bv.anthropic_key or "", max_tokens=REPLY_MAX_TOKENS, client=bv.client),
                                      primary_model="sarvam-105b", first_token_s=first_token_s)
        model = bv.fast_model
    else:
        llm, model = AnthropicStream(bv.anthropic_key or "", max_tokens=REPLY_MAX_TOKENS, client=bv.client), bv.fast_model
    from app.talk_training.guard import GuardedTts

    def introduction() -> introduce_mod.Introduce | None:
        """"Introduce as" for this call: only the Owner's OWN test call reads it (their per-call choice, else the workspace setting); a Lead Desk call to a customer keeps the business name."""
        if outbound is None or not outbound.owner_test:
            return None
        if outbound.introduce is not None:
            return introduce_mod.from_doc({"kind": outbound.introduce[0], "text": outbound.introduce[1]})
        return introduce_mod.from_doc((training or {}).get("introduce_as"))

    # the RESOLVED setting "Say 'AI assistant' when greeting" for the job this call belongs to (default ON; app/opening/greeting.py): an inbound call is the answer-my-calls job, a call we placed is the job that placed it (None: no job, the business
    # setting); `mention_ai` False only when a caller forces it
    job = outbound.job if outbound is not None else "answer_calls"
    say_ai = mention_ai if mention_ai is not None else greeting.resolved_for_job(training if isinstance(training, dict) else None, job)
    if not say_ai:   # the lawyer's opinion (25 Nov 2026): every call that does not open with the AI mention is logged (a closed line; the call row keeps ai_disclosed = false)
        log.info("telephony ai_mention_off direction=%s job=%s", "outbound" if outbound is not None else "inbound", job)

    school = _they_rang(outbound) and stored is not None and employees_apply.school_fees(stored.pack_id)
    no_prices = not employees_apply.may_say_prices(employee)   # the owner's switch (25 Dec 2026): no listed price reaches the model, and the voice says no amount at all (a goal call: only the goal's own)

    def opening_for(lang: str) -> str:
        def made(words: dict[str, Any] | None, placed: OutboundCall | None) -> str:
            return call_opening(lang, business=business, assistant=assistant, training=words, say_ai=say_ai, outbound=placed, introduction=introduction(), recording_notice=recording_notice, monitor_notice=monitor_notice)

        said = made(training, outbound)
        amounts = [a for a in fact_pack.amounts_said(said.replace(business, " ")) if outbound is None or a not in goal_amounts(outbound.goal or "")] if no_prices else []   # (the goal's own amount may be said)
        if amounts:   # an opening with a price: the standard one, chosen before a kept recording is looked up (that is played without the voice's check)
            said = made({k: v for k, v in (training or {}).items() if k != "greeting"}, replace(outbound, opening_line=None) if outbound is not None else None)
        if own is not None:   # a copy of the main assistant says its own name, and a man speaks as a man
            said = copies.named_opening(said, lang, business, own.name)
            return copies.as_a_man(said) if own.man else said
        return said

    @persona.stable_per_language
    def goal_prompt(lang: str) -> str:
        """An outbound GOAL call is not an enquiry call (11 Nov 2026): its own prompt, the goal first and the hard rules above everything. Built once per language: asking again must give the same text (the provider's prompt cache)."""
        assert outbound is not None and outbound.goal is not None  # noqa: S101 - the caller checks
        return persona.outbound_goal_prompt(business=business, assistant=assistant or persona.DEFAULT_ASSISTANT, language=lang, goal=outbound.goal, tone=outbound.tone, opening=opening_for(lang),
                                           introduced_as=introduce_mod.phrase(lang, introduction()), person_name=outbound.person_name, person_gender=outbound.person_gender,
                                           caller_address=(training or {}).get("caller_address"))

    if no_prices:
        pack, goal_pack = (fact_pack.without_prices(p) if p is not None else None for p in (pack, goal_pack))
    # the never-say list is a HARD rule: every sentence is checked by code before the voice speaks it; on an outbound goal call a sentence that PROMISES an action is replaced by a true line, and the tone's particles are taken out
    stored = stored or Stored(training=training)
    base_tts = FallbackTts(bv.config, bv.factory, chosen=dict(stored.choices), gender=stored.gender, pronunciations=default_pronunciations(), strict=True)   # the workspace's chosen voice and gender (before 21 Nov 2026 a call always spoke the default woman's voice)
    address_choice = (training or {}).get("caller_address")   # the business's choice for Telugu calls: సార్ / మేడం once clear (default), or only అండీ
    titles = () if outbound is not None and outbound.goal and outbound.tone == "casual" else call_titles(address_choice)
    respectful = not (outbound is not None and outbound.goal and outbound.tone == "casual")   # no bare ఆ / ఆహా / ఓహో in front of a reply or between the replies (app/telephony/reactions.py), unless the business chose the casual tone
    base_tts.address_allow = titles   # a Telugu call may say సార్ / మేడం once it is clear (the call's instructions say when); no other word of address is ever spoken
    base_tts.pace = clamp_speed(stored.speed)
    base_tts.options = voice_options.saved_for(training, stored.choices)   # what the workspace set beside its voice (speed, volume, pitch, variation): the same function as the preview
    base_tts.style = tone_of(stored)[0]   # the speaking style's real voice settings (pitch, loudness, volume ...; friendly sends nothing extra)
    # who the assistant says will follow up: the job's own choice, else the business's, else the business type's default (docs/contracts/follow-up.md)
    follow_up = follow_up_mod.effective(training, stored.pack_id, job)
    allowed_paise = (pack.allowed_paise if pack is not None else frozenset()) | goal_amounts(business) if pack is not None or no_prices else None   # (the greeting says the shop's name: "Rs 499 Sarees")
    goal_call = bool(outbound is not None and outbound.goal)
    if outbound is not None and outbound.goal:   # a goal call's model gets no price list, but its voice is checked too (24 Dec 2026): the listed prices, and what the goal itself says
        allowed_paise = (goal_pack.allowed_paise if goal_pack is not None else frozenset()) | goal_amounts(outbound.goal) | goal_amounts(business)
    tts: Any = GuardedTts(base_tts, (training or {}).get("never_say") or [],
                          goal_tone=outbound.tone if outbound is not None and outbound.goal else None,
                          addressed_name=outbound.person_name if outbound is not None else None, titles_gender=outbound.person_gender if outbound is not None and not outbound.person_name else None,
                          allowed_paise=allowed_paise, allowed_percents=frozenset() if own is not None and own.no_discounts else pack.allowed_percents if pack is not None and percent_guard else None, call_titles=titles, respectful_reactions=respectful, fixed_title=address_mod.fixed_title(address_choice))   # with a fact pack, an amount that is not a price-list amount is never spoken
    tts.follow_up = follow_up
    tts.speaks_as_a_man = own is not None and own.man
    tts.no_prices = no_prices
    tts.school = school
    tts.hours_guard = hours_guard.guard_for(pack, visit_labels)   # a wrong opening time or day is never spoken (None on a call without the shop's saved hours)
    tts.knows(goal_pack or fact_pack.build(None) if goal_call else pack or (fact_pack.build(None) if no_prices else None))   # a bare "14,000" said as a price is checked like "Rs 14,000"
    if outbound is not None and outbound.goal:
        tts.own_numbers |= numbers_in(outbound.goal)   # an order number in the goal is no invented price
    # the words of the business (STT_WORD_HINTS). Only for saaras:v3-realtime: on saaras:v4 they made it write words nobody had said, or did nothing (measured 26 Dec 2026), so v4 is never sent any, and neither is the second recogniser
    hints = hints_for if hints_for is not None and bv.stt_word_hints and bv.stt_model == V3 else lambda lang: ()
    fell = Fell()   # one failure of the newer request, and the rest of the call is heard as before (providers.SarvamRealtimeStt)
    phone = getattr(bv, "stt_phone_request", "today")   # (STT_PHONE_REQUEST)

    def line_stt(lang: str) -> SarvamRealtimeStt:
        """A call over an 8 kHz telephone line: saaras:v4 with the line's own sound, English words in Latin letters (codemix), no words of the business; its spare is the old whole request (v3-realtime, 16 kHz, the language's own mode)."""
        return SarvamRealtimeStt(bv.sarvam_key, language=lang, model=V4, silence_ms=OWNER_SILENCE_MS, mode="codemix", line=True, spare=V3, spare_mode=stt_mode_for(lang, bv.stt_modes), fell=fell)

    parts = Parts(
        line_stt_for=line_stt if phone == "v4-line-codemix" else None,
        follow_up=follow_up,
        stt_for=lambda lang: SarvamRealtimeStt(bv.sarvam_key, language=lang, model=bv.stt_model, silence_ms=OWNER_SILENCE_MS, mode=stt_mode_for(lang, bv.stt_modes), hints=hints(lang), spare=V3, fell=fell),
        language_ear=(lambda home: LanguageEar(lambda: SarvamRealtimeStt(bv.sarvam_key, language="auto", model=EAR_MODEL, silence_ms=DETECTOR_SILENCE_MS, end=True, counted=True), languages, home, turns=listen_turns, decides=True, opens=STT_OPENS)) if listen_turns > 0 else None,   # (its own model whatever the calls use: language_ear.EAR_MODEL)
        tts=tts,
        llm=llm,
        system_for=lambda lang: goal_prompt(lang) if outbound is not None and outbound.goal else persona.system_prompt(business=business, assistant=assistant or persona.DEFAULT_ASSISTANT, language=lang, purpose=outbound.purpose if outbound else "inbound", goal=outbound.goal if outbound else None, facts=shop_hours.facts_for(pack, lang) if pack is not None else [], allow_prices=bool(pack is not None and pack.has_prices), school=school, customer_first_name=None, training=training, visit_slots=visit_labels,
                                                      corrections=corrections, opening=opening_for(lang), opening_says_ai=gate.has_ai_disclosure(opening_for(lang)), tone=tone_of(stored)[0], employee=employee, follow_up=follow_up),
        greeting_for=opening_for,
        models={"fast": model, "strong": model},
        voice_for=lambda lang: resolve_sound(bv.config, stored, lang).voice.id,
        voice_name=lambda lang: resolve_sound(bv.config, stored, lang).voice.name,
        fillers=bv.fillers,
    )
    return parts, model


@dataclass
class CallInputs:
    """Everything a call is built from, read once. A real call and a rehearsal in the browser (app/browser_voice) read it with the same function, so they cannot drift apart."""

    training: Any
    slots: list[dict[str, Any]]
    corrections: list[Any]
    stored: Stored
    pack_raw: Any
    monitored: bool
    assistant: str | None
    employee: dict[str, Any] | None
    start_language: str = ""   # the language an incoming call of this shop starts in (app/telephony/line_language.py)
    main_prices_off: bool = False   # the owner turned "Answer prices" off for the main assistant


async def gather_call_inputs(service: InboundService, tenant: uuid.UUID, *, assistant: str | None = None, outbound: OutboundCall | None = None, caller: str | None = None, line: str | None = None, employee_id: Any = None) -> CallInputs:
    """Reads only: the training, the free visit slots, the owner's corrections, the voice, the approved facts, whether the workspace can be listened to, the AI employee and (for a known caller) their store orders.
    `employee_id` names the AI employee when there is no outbound task to name it (a rehearsal)."""
    async def read(name: str, default: Any) -> Any:
        fn = getattr(service.store, name, None)
        if fn is None:
            return default
        try:
            return await asyncio.to_thread(fn, tenant)
        except Exception as exc:  # noqa: BLE001 - a call without the training or the slots still follows every platform rule
            log.warning("exotel_inbound %s_unreadable %s", name, exc.__class__.__name__)
            return default

    training, week, corrections, sound_row, pack_raw, monitored_raw = await asyncio.gather(read("talk_training", None), read("visit_week", None), read("call_corrections", []), read("call_sound", None), read("fact_pack", None), read("monitored", False))
    slots, over_the_day = week, None
    if week is None:   # a database without the whole week (before migration 20261231998820), or a read that failed: the short lists as before, both at once (whether it is a walk-in shop is known, but one may fail)
        slots, over_the_day = await asyncio.gather(read("visit_slots", []), read("visit_slots_over_the_day", None))
    start_language = line_language.shop_language(sound_row, service.language)   # before an AI employee's own voices replace the row: the shop's choice is for the whole line
    main_prices_off = employees_apply.prices_off(sound_row)
    employee: dict[str, Any] | None = None
    if service.employees_on:   # (26 Nov 2026) the AI employee that answers this line or does this task; the default employee when none is named; None when it cannot be read (the call is then the single assistant as before)
        try:
            employee = await asyncio.to_thread(service.store.employee_runtime, tenant, getattr(outbound, "employee_id", None) or employee_id, line)
        except Exception as exc:  # noqa: BLE001
            log.warning("exotel_inbound employee_unreadable %s", exc.__class__.__name__)
        if not service.employee_copies:
            employee = copies.main_again(employee)
        sound_row, training, assistant = employees_apply.apply(employee, sound_row if isinstance(sound_row, dict) else None, training if isinstance(training, dict) else None, assistant)
    monitored = bool(service.monitor_allowed and monitored_raw is True)   # only a workspace that can be listened to says so
    if commerce_facts.ENABLED and outbound is None and caller and isinstance(pack_raw, dict):   # the caller's own store orders (COMMERCE=on), looked up by their number
        try:
            orders = await asyncio.to_thread(service.store.order_facts, tenant, caller)
        except Exception as exc:  # noqa: BLE001 - a call without order facts is the call as before
            log.warning("exotel_inbound order_facts_unreadable %s", exc.__class__.__name__)
            orders = []
        if orders:
            pack_raw = {**pack_raw, "orders": orders}
    stored = Stored.from_call_row(sound_row if isinstance(sound_row, dict) else None, training if isinstance(training, dict) else None)   # the workspace's voice, tone and speed: the SAME values and the same function as the previews (app/conversation/sound.py)
    if week is None and slots and walk_in(stored.pack_id):   # the evening too; when it cannot be read, the earliest times stay
        slots = over_the_day or slots
    return CallInputs(training=training, slots=list(slots or []), corrections=list(corrections or []), stored=stored, pack_raw=pack_raw, monitored=monitored, assistant=assistant, employee=employee, start_language=start_language, main_prices_off=main_prices_off)


def _they_rang(outbound: OutboundCall | None) -> bool:
    """An incoming call, or our one call back to a person who hung up (HUNG_UP_AUTO_CALL): they may ask anything, so the assistant has the approved facts."""
    return outbound is None or outbound.kind == return_words.KIND


async def _return_call_ended(service: InboundService, tenant: uuid.UUID, start: Any, result: Any) -> None:
    """The person we called back was helped, or asked us not to call: the "hung up" entry goes by itself. Nobody answered, they hung up again, or somebody still owes them something: it stays, for a person of the business."""
    owed = result.do_not_call_unsure or call_back_number.owes_a_call_back(result.captured, handover=result.handover, do_not_call=False)
    if not result.do_not_call and (owed or call_back_number.not_helped(result.end_reason, result.transcript, call_back_number.EARLY_S) is not None or not call_back_number.was_helped(result.transcript)):
        return
    number = normalise(getattr(start, "from_number", None))
    try:
        if number is not None:
            await asyncio.to_thread(service.store.close_hung_up, tenant, number)
    except Exception as exc:  # noqa: BLE001 - only the class is kept
        log.error("return_call close_failed why=%s", exc.__class__.__name__)


def _hints_for(business: str, inputs: CallInputs) -> Callable[[str], tuple[str, ...]]:
    """The words the recognisers are told, per language of the call; made once each, when first asked for."""
    own = copies.own(inputs.employee)
    name = own.name if own is not None else inputs.assistant or persona.DEFAULT_ASSISTANT
    return lru_cache(maxsize=None)(lambda lang: word_hints.words(inputs.pack_raw, lang, business=business, assistant=name))


def build_call_parts(service: InboundService, bv: Any, business: str, language: str, inputs: CallInputs, outbound: OutboundCall | None = None) -> tuple[Any, str]:
    """The call's recogniser, voice, model, instructions and opening line from its inputs (the same for a real call and a rehearsal)."""
    labels = tuple(visit_label(sl) for sl in inputs.slots)
    pack = fact_pack.build(inputs.pack_raw, own_fees=inputs.stored is not None and employees_apply.school_fees(inputs.stored.pack_id)) if _they_rang(outbound) and inputs.pack_raw is not None else None
    goal_pack = fact_pack.build(inputs.pack_raw) if outbound is not None and outbound.goal and inputs.pack_raw is not None else None   # for the voice's price check only
    return phone_parts(bv, business, language, service.llm_choice, inputs.training, labels, listen_turns=int(getattr(service, "listen_turns", 0)), languages=allowed_languages(inputs.employee), goal_pack=goal_pack, hints_for=_hints_for(business, inputs) if _they_rang(outbound) else None, first_token_s=service.first_token_s, recording_notice=service.recording_notice, monitor_notice=inputs.monitored, percent_guard=bool(getattr(service, "percent_guard", False)), pack=pack, assistant=inputs.assistant, employee=employees_apply.block(inputs.employee, main_prices_off=inputs.main_prices_off), own=copies.own(inputs.employee), corrections=tuple(inputs.corrections), stored=inputs.stored, **cast(Any, {"outbound": outbound} if outbound is not None else {}))


@dataclass
class Prepared:
    tenant_id: uuid.UUID | None
    parts: Any
    model: str
    slots: list[dict[str, Any]]
    text: str | None = None
    rendering: "asyncio.Future[bytes | None] | None" = None
    background: str = "quiet_office"   # the quiet bed under our voice (app/telephony/ambience.py): one of ambience.BACKGROUNDS
    background_volume: int | None = None   # the business's volume for it, in dB (None: the default level)
    title: str | None = None   # the business's fixed title for every caller (సార్ or మేడం), Telugu only
    respectful: bool = True   # the reactions and the listening sounds are respectful full words (the casual tone is the only exception)
    ai_disclosed: bool = True   # whether the opening this call speaks really says it is an AI (stored on the call row, truthfully)
    employee_id: str | None = None   # the AI employee that took this call (None: the flag is off)
    may_send_media: bool = True   # False: the owner said that this AI employee sends no photos
    copy_name: str | None = None   # a copy of the main assistant takes this call: its name, for the live bar and the call's record from the first second (None: anybody else, as before)
    listening_tts: Any = None   # the separate voice object for the listening sounds (None: no listening sounds on this call)
    language: str = ""   # the language everything above was made in: the call starts in it, and nothing else decides it again


def _listening_voice(bv: Any, stored: Stored) -> Any:
    """A SEPARATE voice object for the assistant's small listening sounds (app/telephony/backchannel.py): the call's own voice and speed, so it sounds like her, and it never shares a turn with the voice that talks. None when it cannot be built (no listening sounds, never a failed call)."""
    try:
        tts = FallbackTts(bv.config, bv.factory, chosen=dict(stored.choices), gender=stored.gender, pronunciations=default_pronunciations(), strict=True)
        tts.pace = clamp_speed(stored.speed)
        return tts
    except Exception:  # noqa: BLE001
        return None


async def _prepare(service: InboundService, bv: Any, start: Any, outbound: OutboundCall | None = None) -> Prepared | None:
    """While the call is checked: which workspace the line is (a read), its training and visit slots (reads), the voice, and the greeting's rendering started. Never writes, never sends audio."""
    line_no = normalise_line(start.to_number)
    if line_no is None:
        return None
    found = await inbound.find_line_quick(service.store.line_find, line_no)
    if not found or not found.get("tenant_id"):
        return None
    return await _prepare_for(service, bv, uuid.UUID(str(found["tenant_id"])), business=found.get("business"), assistant=found.get("assistant"), outbound=outbound, caller=getattr(start, "from_number", None), line=line_no)


async def _prepare_for(service: InboundService, bv: Any, tenant: uuid.UUID, *, business: str | None = None, assistant: str | None = None, outbound: OutboundCall | None = None, caller: str | None = None, line: str | None = None) -> Prepared:
    """`business` and `assistant` are the workspace's own names (the line lookup; owner, 6 Nov 2026); without them the deployment's TELEPHONY_INBOUND_BUSINESS and the default assistant name."""
    business = (business or "").strip() or service.business
    assistant = (assistant or "").strip() or None
    inputs = await gather_call_inputs(service, tenant, assistant=assistant, outbound=outbound, caller=caller, line=line)
    language = outbound.language if outbound else inputs.start_language or service.language
    training, stored, employee, assistant = inputs.training, inputs.stored, inputs.employee, inputs.assistant
    slots = inputs.slots
    if service.parts_for is None:
        parts, model = build_call_parts(service, bv, business, language, inputs, outbound)
    else:
        parts, model = service.parts_for(bv, business, language, service.llm_choice)
    text = parts.greeting_for(language)
    rendering: asyncio.Future[bytes | None] | None = None   # never rendered ahead (no credits spent outside a real call): the greeting this call speaks is kept for the next one
    voice_for = getattr(parts, "voice_for", None)

    def voice_of(spoken_in: str) -> str:
        return str(voice_for(spoken_in)) if callable(voice_for) else ""

    def kept_greeting(spoken_in: str, said: str) -> bytes | None:   # the saved opening of the voice this call speaks, never of another
        return GREETINGS.get(spoken_in, said, voice=voice_of(spoken_in))

    def keep_greeting(spoken_in: str, said: str, pcm: bytes, *, rate: int, engine: str = "") -> bool:
        return GREETINGS.keep(spoken_in, said, pcm, rate=rate, engine=engine, voice=voice_of(spoken_in))

    parts.greeting_audio = kept_greeting
    parts.greeting_keep = keep_greeting
    store = service.opening_store
    if text and store is not None:
        # the opening kept ready across restarts (owner, 6 Nov 2026; app/telephony/opening_store.py): read while the call is admitted (a read only), stored when a call has just spoken it
        path = opening_path(tenant, language, voice_of(language), text)
        if kept_greeting(language, text) is None:
            try:
                pcm = await asyncio.wait_for(asyncio.to_thread(store.get, path), OPENING_READ_S)
            except Exception:  # noqa: BLE001 - not ready in time: the opening is streamed
                pcm = None
            if pcm:
                keep_greeting(language, text, pcm, rate=OUT_RATE, engine="cartesia")

        def keep_and_store(language: str, said: str, pcm: bytes, *, rate: int, engine: str = "") -> bool:
            kept = keep_greeting(language, said, pcm, rate=rate, engine=engine)
            if kept and language == language and said == text:
                asyncio.ensure_future(asyncio.to_thread(store.put, path, pcm))   # after the call spoke it: never before admission
            return kept

        parts.greeting_keep = keep_and_store
    return Prepared(tenant_id=tenant, may_send_media=employees_apply.may_send_media(employee), language=language, parts=parts, model=model, slots=slots, text=text, rendering=rendering, title=address_mod.fixed_title((training or {}).get("caller_address")) if language == "te" else None, respectful=not (outbound is not None and outbound.goal and outbound.tone == "casual"), ai_disclosed=not text or gate.has_ai_disclosure(text),
                    background=ambience.valid((training or {}).get("background") if isinstance(training, dict) else None), background_volume=ambience.volume((training or {}).get("background_volume_db") if isinstance(training, dict) else None), listening_tts=_listening_voice(bv, stored), employee_id=str(employee.get("id")) if isinstance(employee, dict) and employee.get("id") else None,
                    copy_name=assistant if copies.is_copy(employee) else None)


def assistant_of(info: dict[str, Any] | None) -> str | None:
    """The name the workspace gave its assistant (the line lookup carries it); None when it has none, then the call says "Priya"."""
    name = str((info or {}).get("assistant") or "").strip()
    return name[:40] or None


def caller_ending(number: str | None) -> str | None:
    """The last three digits of the caller's number: all the Calls list ever shows of it."""
    digits = "".join(c for c in str(number or "") if c.isdigit())
    return digits[-3:] if len(digits) >= 6 else None


def caller_marks(settings: gate.Settings, start: Any, outbound: Any) -> tuple[str | None, bool]:
    """(the caller's last three digits for the Calls list, whether the call hid its real caller). An inbound call that shows the shop's own mobile or our own line as the caller was forwarded and lost the real number:
    no digits are kept (they would be the shop's), and the record says "caller number hidden by forwarding" (app/telephony/caller_guard.py)."""
    if outbound is None and caller_guard.hidden_by_forwarding(start.from_number, start.to_number, settings.shop_numbers):
        return None, True
    return caller_ending(start.from_number), False


def _number_keeper(service: InboundService, tenant: uuid.UUID, number: str | None) -> call_back_number.NumberKeeper:
    """Keeps the number of an incoming call only if it raises a to-do (call_back_number.py). `number` None: it was hidden or not shown."""

    def keys(phone: str) -> dict[str, Any] | None:
        if service.key_ring is None:
            return None
        made, _ = service.key_ring.keys_of(None, phone)
        return made if made.get("phone") else None

    def with_older(phone: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
        made, also = service.key_ring.keys_of(None, phone) if service.key_ring is not None else ({}, {})
        return (made, dict(also)) if made.get("phone") else None

    return call_back_number.NumberKeeper(service.store, tenant, number, keys, hung_up_keys=with_older if getattr(service, "hung_up_call_back", False) else None,
                                         history_match=getattr(service, "history_match", False))


def _samples_for(service: InboundService, tenant: uuid.UUID, number: str | None, may_send_media: bool) -> call_samples.CallSamples | None:
    """Photos on WhatsApp during this incoming call; None while CALL_SAMPLES is off or the AI employee that answers may not send photos. Whether the business wants it is read by the object itself."""
    if not service.call_samples or not may_send_media:
        return None

    def keys(phone: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
        if service.key_ring is None:
            return None
        made, also = service.key_ring.keys_of(None, phone)
        return (made, also) if made.get("phone") else None

    return call_samples.CallSamples(service.store, tenant, number, keys)


def _visit_message_for(service: InboundService, tenant: uuid.UUID, number: str | None, slots: Any, goal: bool) -> visit_message.VisitMessage | None:
    """The one question about the visit's details on WhatsApp; None while VISIT_CONFIRM_WHATSAPP is off, for a hidden number, without free times and on a goal call."""
    if not service.visit_confirm or number is None or not slots or goal:
        return None

    def keys(phone: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
        if service.key_ring is None:
            return None
        made, also = service.key_ring.keys_of(None, phone)
        return (made, also) if made.get("phone") else None

    return visit_message.VisitMessage(service.store, tenant, number, keys)


def _do_not_call_recorder(service: InboundService, tenant: uuid.UUID, number: str, hidden: bool) -> Callable[[Any, uuid.UUID | None], Any]:
    """Puts the other person's number on the do-not-call list when the call says so (`start.from_number` is THE PERSON on every provider, also on a call we placed). A caller hidden by forwarding cannot be
    listed (the number shown is the shop's own): the call's row says do_not_call and the log says why nothing was listed."""

    async def record(result: Any, call_id: uuid.UUID | None) -> None:
        if hidden or not number or call_id is None:
            log.error("phone_do_not_call not_recorded reason=%s", "number_hidden" if hidden else ("no_number" if not number else "no_call_row"))
            return
        keys = None
        if service.key_ring is not None:
            made, _ = service.key_ring.keys_of(None, number)
            keys = made if made.get("phone") else None
        out = await asyncio.to_thread(service.store.do_not_call, tenant, call_id, number, keys, bool(result.do_not_call_unsure))
        log.info("phone_do_not_call recorded=%s unsure=%s", "yes" if out.get("recorded") else "NO", "yes" if result.do_not_call_unsure else "no")

    return record


def text_model(bv: Any, *, max_tokens: int) -> tuple[Any, str]:
    """A short text request after or beside a call (the record of the call, an English line), on the fast model. (None, "") when no key is set."""
    from app.conversation.providers import AnthropicStream, SarvamChatStream

    if getattr(bv, "turn_model", "") == "sarvam" and getattr(bv, "sarvam_key", ""):
        return SarvamChatStream(bv.sarvam_key, max_tokens=max_tokens, client=bv.client), "sarvam-105b"
    if not getattr(bv, "anthropic_key", ""):
        return None, ""
    return AnthropicStream(bv.anthropic_key, max_tokens=max_tokens, client=bv.client), bv.fast_model


def english_lines(bv: Any, *, inbound: bool = False) -> Any:
    """The English line under each non-English caption (owner, 7 Nov 2026), by the fast model; None when no model key is set. (No temperature setting: this model refuses one, "`temperature` is deprecated for this model", so the strict prompt and clean_translation do that job.)"""
    from app.telephony.translate import LineTranslator

    llm, model = text_model(bv, max_tokens=400)
    return LineTranslator(llm, model, inbound=inbound) if llm is not None else None   # inbound: the assistant's English says "speaking from" (audit 22 Dec, item 28)


GRACE_S = 0.25
OPENING_READ_S = 0.6


async def _greeting_ready(prepared: Prepared, language: str) -> bool:
    """After admission: is the greeting already in memory? A rendering still under way gets a short grace; past it the line speaks the greeting the usual way (streamed)."""
    if not prepared.text:
        return False
    if prepared.rendering is not None and not prepared.rendering.done():
        with suppress(Exception):
            await asyncio.wait_for(asyncio.shield(prepared.rendering), GRACE_S)
    ready = getattr(prepared.parts, "greeting_audio", None) or GREETINGS.get
    return ready(language, prepared.text) is not None


async def _close(wire: Any) -> None:
    with suppress(Exception):
        out = wire.close()
        if asyncio.iscoroutine(out):
            await out


async def _refuse(wire: Any, line: Any, reason: str) -> None:
    log.info("exotel_inbound refused=%s", reason)
    with suppress(Exception):
        await line.hang_up("stopped")
    await _close(wire)


@router.websocket("/stream")
async def stream(ws: WebSocket) -> None:
    await _stream(ws, "")


@router.websocket("/stream/{token}")
async def stream_with_token(ws: WebSocket, token: str) -> None:
    """The token in the path (the address the Voicebot URL answers): it survives a provider that drops the query string."""
    await _stream(ws, token)


async def _stream(ws: WebSocket, path_token: str) -> None:
    runtime = getattr(ws.app.state, "runtime", None)
    log.info("exotel_stream open headers=%s params=%s path_token=%s", one_line(",".join(sorted(k.lower() for k in ws.headers.keys())), 400), one_line(",".join(sorted(ws.query_params.keys())), 400) or "-",
             "yes" if path_token else "no")
    await ws.accept()
    await handle(_service(ws.app), getattr(runtime, "browser_voice", None) if runtime is not None else None, getattr(runtime, "live_calls", None) if runtime is not None else None,
                 path_token or ws.query_params.get("t") or "", StarletteWire(ws))


async def handle(service: InboundService | None, bv: Any, live: Any, token: str, wire: Any, *, open_timeout: float = 10.0) -> None:
    """One call, from the token to the last log line (the module note of app/telephony/inbound.py has the order of the checks)."""
    if service is None or bv is None or not service.secret or not inbound.fresh(token, inbound.monotonic()):
        log.info("exotel_inbound refused=%s", "off" if service is None or bv is None or not service.secret else "bad_token")
        return await _close(wire)
    line = inbound.TimedLine(wire)
    start = await line.open(open_timeout)
    if start is None:
        log.info("exotel_inbound refused=no_start")
        return await _close(wire)
    log.info("exotel_stream start call_sid_fp=%s stream_sid_fp=%s", inbound.fingerprint(service.secret, start.call_sid), inbound.fingerprint(service.secret, start.stream_sid))
    mark = inbound.verify_mark(service.secret, token, inbound.monotonic(), start.call_sid)
    if mark is None:
        return await _refuse(wire, line, "bad_token")
    # owner, 6 Nov 2026: the first sound within 1.5 s of pickup. Admission (our line and Exotel's own record, read together) and the PREPARATION of the call (the workspace's training and visit
    # slots, the voice, the greeting rendered into memory) run AT THE SAME TIME. Nothing is written and no audio is sent before the call is admitted.
    began_check = inbound.monotonic()
    admitting = asyncio.ensure_future(inbound.admit(start, service.gate_settings, find_line=service.store.line_find, calls=service.calls, active_calls=live.count() if live is not None else 0,
                                                    now=inbound.now_utc(), our_sid=service.our_sid, trial=service.trial, trial_count=service.trial_count, trial_by_url=mark == inbound.TRIAL_MARK))
    preparing = asyncio.ensure_future(_prepare(service, bv, start))
    decision = await admitting
    if isinstance(decision, gate.Refused):
        preparing.cancel()
        return await _refuse(wire, line, decision.reason)
    line.admitted_ms = round((inbound.monotonic() - began_check) * 1000)
    await run_admitted(service, bv, live, wire, line, start, decision, preparing, provider="exotel")


def _transfer_to(service: InboundService, tenant: uuid.UUID, start: Any, outbound: OutboundCall | None) -> Callable[[], str | None] | None:
    """Which phone a caller who asks for a person is connected to, asked when they ask. The shop's choice is read beside the call from its start: nobody waits for it, and a read that failed or is not back is a call-back."""
    if not service.hand_over_on or outbound is not None:
        return None
    reading = asyncio.ensure_future(asyncio.to_thread(service.store.hand_over, tenant))

    def target() -> str | None:
        if not reading.done() or reading.cancelled():
            return None
        if (exc := reading.exception()) is not None:
            log.warning("phone hand_over_unreadable %s", exc.__class__.__name__)
            return None
        phone = hand_over.target(reading.result(), inbound.now_utc(), caller=normalise(getattr(start, "from_number", None)), line=normalise_line(start.to_number))
        if phone is not None and not hand_over.RECENT.take(phone):   # somebody was just sent there: perhaps this very caller, forwarded back to us
            log.info("phone hand_over again_too_soon")
            return None
        return phone

    return target


async def _qualification_for(service: InboundService, tenant: uuid.UUID, outbound: OutboundCall | None) -> Any:
    """The questions of the job this call belongs to: an incoming call is the answer-calls job, a call a standing rule placed is speed to lead. A goal call, a Lead Desk task call and every other job's call have their own
    questions or none. Any failure is no questions: a call is never held up by this."""
    if not service.qualification_on:
        return None
    if outbound is None:
        job = "answer_calls"
    elif outbound.job == "speed_to_lead" and not outbound.goal and not outbound.questions:
        job = "speed_to_lead"
    else:
        return None
    try:
        raw = await asyncio.to_thread(service.store.qualification, tenant, job)
    except Exception as exc:  # noqa: BLE001 - a call without the questions is the call as before
        log.warning("phone qualification_unreadable %s", exc.__class__.__name__)
        return None
    return qualification_calls.from_store(raw)


def listening_sounds_of(line: Any, prepared: Prepared) -> Callable[[str], None]:
    """Makes the call's listening sounds in a language; called again when the call changes its language: the old language's sounds are dropped at once."""

    def make(spoken_in: str) -> None:
        line.backchannel_clips = backchannel.Clips()
        asyncio.ensure_future(backchannel.render(line.backchannel_clips, prepared.listening_tts, spoken_in, respectful=prepared.respectful, title=prepared.title))

    return make


async def run_admitted(service: InboundService, bv: Any, live: Any, wire: Any, line: Any, start: Any, decision: Any, preparing: "asyncio.Future[Prepared | None]", *, provider: str, outbound: OutboundCall | None = None) -> None:
    """Everything after a call is ADMITTED, for any provider: the voice allowance, the preparation (workspace, training, voice, greeting), the call's row, the call session, and the one line of numbers at the end.
    `provider` is the word the call's row carries (exotel | plivo | vobiz)."""
    if service.english_lines:
        line.translator = english_lines(bv, inbound=outbound is None)
    log.info("%s_inbound admitted rule=%s", provider, decision.rule)
    tenant = decision.tenant_id
    # who rings (CALLER_MEMORY): nobody waits for it, the first answer has it (caller_memory.py). Never for a call of ours, or a number that a forward has hidden
    memory = caller_memory.begin(service.caller_memory and outbound is None and not caller_marks(service.gate_settings, start, outbound)[1], service.store, tenant, normalise(getattr(start, "from_number", None)))
    # the visits this number has already (CALL_VISIT_CHANGES), beside the same reads: only for an incoming call with a number
    changing = visit_change.begin(service.visit_changes and outbound is None and not caller_marks(service.gate_settings, start, outbound)[1], service.store, tenant, normalise(getattr(start, "from_number", None)))
    # our cap on Cartesia (app/voice/budget.py): the call's allowance is reserved now, AFTER admission (a refused call writes nothing), while the call is being set up and the greeting starts
    budget = service.budget
    reserving: asyncio.Future[Hold] | None = asyncio.ensure_future(asyncio.to_thread(budget.reserve, PER_CALL, "call")) if budget is not None else None
    max_call_s = min(service.max_call_s, decision.max_call_s) if decision.max_call_s else service.max_call_s
    try:
        prepared = await preparing
    except Exception as exc:  # noqa: BLE001 - prepared the slow way below
        log.warning("phone_inbound prepare_failed %s", exc.__class__.__name__)
        prepared = None
    if prepared is None or prepared.tenant_id != tenant:
        again = await _prepare(service, bv, start, outbound)   # the workspace's names come with the line
        prepared = again if again is not None and again.tenant_id == tenant else await _prepare_for(service, bv, tenant, outbound=outbound)
    parts, model, slots = prepared.parts, prepared.model, prepared.slots
    language = outbound.language if outbound else prepared.language or service.language
    with suppress(Exception):   # never a failed call because of the bed (no file, no bed)
        line.ambience = ambience.load_bed(prepared.background, int(getattr(line, "rate", ambience.BED_RATE)), volume_db=prepared.background_volume)
        getattr(line, "start_bed", lambda: None)()   # the same bed goes on in the pauses
    if prepared.listening_tts is not None and service.backchannels:   # the assistant's small listening sounds (21 Nov 2026 audit): rendered once per call in the call's own voice, a few characters
        line.backchannel.enabled = True
        line.listening_sounds = listening_sounds_of(line, prepared)
        line.listening_sounds(language)
    if reserving is not None:
        held = reserving

        async def allowance() -> int:
            return (await held).granted

        set_budget = getattr(parts.tts, "set_primary_budget", None)
        if set_budget is not None:
            set_budget(asyncio.ensure_future(allowance()))
    line.greeting_ready = await _greeting_ready(prepared, language)
    # the call's row is written while the greeting already plays (no row, no call: run_call ends the call if it cannot be written)
    if outbound is not None:   # the row was begun when the call was placed: it only moves from ringing to in progress
        begin_row = asyncio.get_running_loop().create_future()
        begin_row.set_result(outbound.row_id)
    else:
        begin_row = asyncio.ensure_future(asyncio.to_thread(partial(service.store.begin, tenant, language, provider, ai_disclosed=prepared.ai_disclosed)))
    call_id = uuid.uuid4()   # replaced by the row's id for the database; only names this call in memory until then
    number = normalise_line(start.to_number)
    info: dict[str, Any] | None = None
    if number is not None:
        with suppress(Exception):
            info = await asyncio.to_thread(service.store.line_find, number)   # remembered from admission: no new wait
    ending, hidden = caller_marks(service.gate_settings, start, outbound)
    keeper = _number_keeper(service, tenant, None if outbound is not None or hidden else normalise(getattr(start, "from_number", None))) if outbound is None else None
    if keeper is not None and not keeper.known:   # an incoming call with no number to call back: the assistant promises no call-back
        shown = parts.system_for
        parts.system_for = lambda lang, _shown=shown: _shown(lang) + "\n\n" + call_back_number.NO_NUMBER_RULE
    qualify = await _qualification_for(service, tenant, outbound)   # the job's own questions (None when off or none are set): asked in this call and answered in its record
    if qualify is not None:
        shown_q = parts.system_for
        asked = qualification_calls.prompt_rule(qualify)
        parts.system_for = lambda lang, _shown=shown_q, _asked=asked: _shown(lang) + "\n\n" + _asked
    asks_whatsapp = _visit_message_for(service, tenant, None if hidden else normalise(getattr(start, "from_number", None)), slots, outbound is not None and bool(outbound.goal))
    if asks_whatsapp is not None:
        parts.system_for = asks_whatsapp.wrap(parts.system_for)
    if changing is not None:
        changing.tells(getattr(getattr(parts.tts, "hours_guard", None), "own_visits", None))
    plan = CallPlan(call_id=call_id, tenant_id=tenant, direction="outbound" if outbound else "inbound", language=language, business=service.business, max_call_s=max_call_s,
                    cost_paise_per_minute=(service.cost_paise_per_minute_inbound if outbound is None and service.cost_paise_per_minute_inbound is not None else service.cost_paise_per_minute), cost_pulse_s=service.cost_pulse_s, visit_slots=tuple(str(sl.get("starts_at")) for sl in slots if sl.get("starts_at")),
                    number_from=number_from(outbound.source_tag) if outbound is not None else "incoming", carrier=provider, caller_ending=ending, caller_hidden=hidden, keep_questions=service.keep_questions, goal=(outbound.goal if outbound is not None and outbound.goal else None), goal_tone=outbound.tone if outbound is not None and outbound.goal else None, task_questions=outbound.questions if outbound else (), qualify=qualify, assistant_name=prepared.copy_name or assistant_of(info), line_id=str(info.get("line_id")) if info and info.get("line_id") else None)
    if live is not None:
        live.add(tenant, call_id, line)
        registry, temp_id = live, call_id

        def known(fut: asyncio.Future[uuid.UUID]) -> None:   # (6 Nov 2026: since the row is written in the background, the live call was reachable only by a temporary id)
            if not fut.cancelled() and fut.exception() is None:
                registry.also_known_as(temp_id, fut.result())

        begin_row.add_done_callback(known)
    if prepared.copy_name and prepared.employee_id:   # the record names the copy while the call runs, not only after it (once: the mark at the end finds it there)
        employee_id = uuid.UUID(prepared.employee_id)

        def mark(fut: asyncio.Future[uuid.UUID]) -> None:
            if not fut.cancelled() and fut.exception() is None:
                marking = asyncio.ensure_future(asyncio.to_thread(service.store.employee_tag, tenant, fut.result(), employee_id))
                marking.add_done_callback(lambda done: done.cancelled() or done.exception())   # best effort

        begin_row.add_done_callback(mark)
    began = inbound.monotonic()
    outcome_name: str | None = None
    cost = 0
    try:
        summary_llm, summary_model = text_model(bv, max_tokens=1000) if service.call_summaries else (None, model)
        result = await run_call(plan, line, parts, service.store.for_call(tenant), ledger=Ledger(bv.limits), model=summary_model, call_id_ready=begin_row, outcome_llm=summary_llm,
                                today=lambda: inbound.now_utc().astimezone(timezone(timedelta(hours=5, minutes=30))).date().isoformat(), usage_recorder=service.usage, call_charger=service.charge,
                                on_do_not_call=_do_not_call_recorder(service, tenant, str(getattr(start, "from_number", "") or ""), hidden), number_keeper=keeper,
                                samples=_samples_for(service, tenant, None if hidden else normalise(getattr(start, "from_number", None)), prepared.may_send_media) if outbound is None else None,
                                visit_message=asks_whatsapp, memory=memory, visit_change=changing,
                                transfer_to=_transfer_to(service, tenant, start, outbound))
        outcome_name, cost = result.outcome or result.state, result.cost_paise
        if outbound is not None and outbound.kind == return_words.KIND:
            await _return_call_ended(service, tenant, start, result)
    except Exception as exc:  # noqa: BLE001 - only the class is kept
        log.error("phone_inbound crashed %s", exc.__class__.__name__)
    finally:
        if live is not None:
            live.remove(call_id)
        if begin_row.done() and not begin_row.cancelled() and begin_row.exception() is None:
            call_id = begin_row.result()
            if live is not None:
                live.remove(call_id)
            if prepared is not None and getattr(prepared, "employee_id", None):   # which AI employee took the call (best effort: the Calls list and the employee's activity read it)
                with suppress(Exception):
                    await asyncio.to_thread(service.store.employee_tag, tenant, call_id, uuid.UUID(str(prepared.employee_id)))
        if reserving is not None and budget is not None:   # what the call did not use goes back to the day
            with suppress(Exception):
                hold = await reserving
                used = int(getattr(parts.tts, "primary_chars", 0) or 0)
                back = await asyncio.to_thread(budget.release, hold, used)
                line.voice_budget = {"granted": hold.granted, "used": used, "day_used": (back or {}).get("day_used", hold.day_used), "day_limit": hold.day_limit}
        service.last_numbers = inbound.call_numbers(call_id, line, inbound.monotonic() - began, cost, outcome_name)
        inbound.log_call(service.last_numbers)
        await _close(wire)
