"""Settings > AI assistant > "How I talk to customers" (docs/contracts/talk-training.md; owner, 5 Nov 2026).

  GET  /talk-training        Owner, Admin    the training in force (saved, else the business type's defaults), the defaults, the platform's own rules
  PUT  /talk-training        Owner (second factor; the database checks it)   the whole document -> the same answer. 422 talk_training_invalid {reason}
  GET  /talk-training/greeting/{en|te|hi|kn}          Owner, Admin   the greeting of incoming calls in one language: {language, text, spoken, line_language}
  POST /talk-training/greeting/{language}/check       Owner, Admin   {text}: the same answer for words not saved yet, by the rules of a save; nothing is saved
  PUT  /talk-training/greeting/{language}             Owner (second factor)   {text | null}: saves that one greeting, everything else stays
  POST /talk-training/reset  Owner (second factor)   back to the defaults
  POST /talk-training/practice  Owner, Admin   a TEXT practice call (app v4, owner 6 Nov 2026): the owner plays the customer, the assistant answers with the same call prompt and the same rules as a
                                real call (honesty, stop, hand-over, bye); `training` may be an unsaved draft. Nothing is stored, nothing is sent, no voice. 503 practice_unavailable without a model;
                                429 practice_busy past PRACTICE_PER_HOUR turns in a workspace.

NOTE: no `from __future__ import annotations` here (FastAPI reads the endpoint signatures at registration)."""

# ruff: noqa: E501

import asyncio
import logging
import time
import uuid
from collections import defaultdict, deque
from typing import Annotated, Any, Literal, get_args

from fastapi import APIRouter, Body, Depends
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.auth.deps import OwnerOrAdmin, Runtime, TenantContext, get_runtime, require_tenant_role
from app.errors import ApiError, not_found
from app.leadspack.models import PRICE_OR_PROMISE
from app.opening import greeting
from app.opening.render import braces_ok
from app.talk_training import follow_up as follow_up_mod
from app.talk_training.defaults import RULES, defaults_for
from app.talk_training.models import (
    CallGreetingDraft,
    CallGreetingIn,
    CallGreetingOut,
    CallLanguage,
    DraftIn,
    DraftOut,
    Language,
    PracticeIn,
    PracticeOut,
    TalkTraining,
    TalkTrainingOut,
)
from app.telephony.line_language import line_language
from app.tenancy.models import Role

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/tenants/{tenant_id}", tags=["talk-training"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Owner = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER))]
OwnerStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, strong=True))]
REASONS = ("price_or_promise", "too_many_questions", "too_many_never_say", "too_many_say_like", "too_many_objections", "too_many_examples", "duplicate", "invalid")


def _repo(runtime: Runtime) -> Any:
    repo = getattr(runtime, "talk_training", None)
    if repo is None:
        raise ApiError(503, "talk_training_unavailable", "This is not available right now.")
    return repo


def training_for(runtime: Runtime, ctx: TenantContext) -> dict[str, Any]:
    """The workspace's saved training (or its pack's defaults): what a practice call (text or voice) talks with."""
    row = _repo(runtime).get(ctx.principal.token, ctx.tenant.id)
    training = TalkTraining.model_validate(row["doc"]) if row is not None and isinstance(row.get("doc"), dict) else _defaults(runtime, ctx)
    return training.model_dump(mode="json")


def _defaults(runtime: Runtime, ctx: TenantContext) -> TalkTraining:
    pack: str | None = None
    packs = getattr(runtime, "packs", None)
    if packs is not None:
        try:
            pack = str(packs.workspace_pack(ctx.principal.token, ctx.tenant.id).get("pack_id") or "") or None
        except Exception:   # noqa: BLE001 - the generic defaults are fine when the pack cannot be read
            pack = None
    return defaults_for(pack)


def _out(runtime: Runtime, ctx: TenantContext, row: dict[str, Any] | None) -> TalkTrainingOut:
    defaults = _defaults(runtime, ctx)
    saved = row is not None and isinstance(row.get("doc"), dict)
    training = TalkTraining.model_validate(row["doc"]) if saved and row is not None else defaults
    return TalkTrainingOut(training=training, saved=saved, defaults=defaults, rules=list(RULES), updated_at=row.get("updated_at") if saved and row is not None else None, line_language=line_language(runtime, ctx.tenant.id))


def _legacy_greetings(runtime: Runtime, ctx: TenantContext) -> dict[str, str]:
    """The workspace's old OPENING LINES (Settings > AI assistant, retired 13 Nov 2026: the greeting is written in Talk training only), per language, in the shape of a greeting: 2 to 200 characters, the four
    placeholders only, no price or promise. A line that does not fit stays where it is (it is still the fallback of the call's opening); nothing is written here."""
    workspace = getattr(runtime, "workspace", None)
    if workspace is None:
        return {}
    try:
        state = workspace.opening(ctx.principal.token, ctx.tenant.id)
    except Exception:   # noqa: BLE001 - optional: no old line is shown when it cannot be read
        return {}
    lines = state.get("lines") if isinstance(state, dict) else None
    out: dict[str, str] = {}
    for row in lines if isinstance(lines, list) else []:
        text = str(row.get("text") or "").strip() if isinstance(row, dict) else ""
        language = row.get("language") if isinstance(row, dict) else None
        if row.get("campaign_id") is None and language in get_args(Language) and 2 <= len(text) <= 200 and braces_ok(text) and not PRICE_OR_PROMISE.search(text):
            out[str(language)] = text
    return out


@router.get("/talk-training", response_model=TalkTrainingOut)
def get_talk_training(ctx: OwnerOrAdmin, runtime: RuntimeDep) -> TalkTrainingOut:
    """The training. A language with no greeting of its own shows the workspace's old opening line, if it fits (never over a greeting that is saved): the Owner sees what was written before and saves it
    with the next save."""
    out = _out(runtime, ctx, _repo(runtime).get(ctx.principal.token, ctx.tenant.id))
    legacy = _legacy_greetings(runtime, ctx)
    if legacy:
        out = out.model_copy(update={"training": out.training.model_copy(update={"greeting": {**legacy, **out.training.greeting}})})
    return out


def _follow_up_of(runtime: Runtime, ctx: TenantContext, training: TalkTraining) -> follow_up_mod.FollowUp:
    return follow_up_mod.effective(training.model_dump(mode="json"), _pack_id(runtime, ctx), "answer_calls")


def _pack_id(runtime: Runtime, ctx: TenantContext) -> str | None:
    try:
        if runtime.packs is not None:
            return str(runtime.packs.workspace_pack(ctx.principal.token, ctx.tenant.id).get("pack_id") or "") or None
    except Exception:  # noqa: BLE001 - no business type: the owner
        return None
    return None


def _checked(doc: dict[str, Any]) -> TalkTraining:
    """The ONE check of a training that is about to be saved: a broken rule is 422 talk_training_invalid with a closed `reason`."""
    try:
        return TalkTraining.model_validate(doc)
    except ValidationError as exc:
        words = " ".join(str(e.get("msg", "")) for e in exc.errors())
        reason = next((r for r in REASONS if r in words), "invalid")
        raise ApiError(422, "talk_training_invalid", "Something in the training can't be saved.", extra={"reason": reason}) from None
    except ValueError:
        raise ApiError(422, "talk_training_invalid", "Something in the training can't be saved.", extra={"reason": "invalid"}) from None


@router.put("/talk-training", response_model=TalkTrainingOut)
def put_talk_training(ctx: Owner, runtime: RuntimeDep, doc: Annotated[dict[str, Any], Body()]) -> TalkTrainingOut:
    """The whole document. A body that is not a JSON object is the standard 422 naming the field; a document that breaks a rule is 422 talk_training_invalid with a closed `reason`. A part of the document the body does NOT NAME
    keeps what is saved (1 Dec 2026: the training screen sends only its own parts, and every save put the tone, the background sound and the greeting choices back to their defaults)."""
    stored = _repo(runtime).get(ctx.principal.token, ctx.tenant.id)
    saved_doc = stored.get("doc") if isinstance(stored, dict) else None
    if isinstance(saved_doc, dict):
        doc = {**{k: v for k, v in saved_doc.items() if k in TalkTraining.model_fields and k != greeting.UNDERTAKING_KEY}, **doc}
    body = _checked(doc)
    row = _repo(runtime).save(ctx.principal.token, ctx.tenant.id, body.model_dump(mode="json"))
    return _out(runtime, ctx, row)


# ---- the greeting of one call language (25 Dec 2026): what the assistant in the app changes when the owner says "change what it says on calls". A door of its own because Undo reads the state here and puts exactly this back
def _saved_doc(runtime: Runtime, ctx: TenantContext) -> dict[str, Any]:
    stored = _repo(runtime).get(ctx.principal.token, ctx.tenant.id)
    doc = stored.get("doc") if isinstance(stored, dict) else None
    return doc if isinstance(doc, dict) else {}


def _with_greeting(doc: dict[str, Any], language: str, text: str | None) -> dict[str, Any]:
    kept = {k: v for k, v in dict(doc.get("greeting") or {}).items() if k != language}
    return {**doc, "greeting": {**kept, **({language: text} if text is not None else {})}}


def _call_greeting(runtime: Runtime, ctx: TenantContext, language: CallLanguage, doc: dict[str, Any], *, assistant: str | None = None) -> CallGreetingOut:
    """What a caller hears first with this training, from the function the live call uses, with this line's own notices (recorded, may be listened to)."""
    from app.opening.resolve import saved_assistant_name
    from app.telephony.call_opening import call_opening

    phone = getattr(runtime, "phone_inbound", None)
    monitored = False
    if getattr(phone, "monitor_allowed", False):
        try:
            monitored = phone.store.monitored(ctx.tenant.id) is True   # type: ignore[union-attr]
        except Exception as exc:   # noqa: BLE001 - as on a call: what cannot be read is not said
            logger.warning("call greeting: monitored unreadable %s", exc.__class__.__name__)
    spoken = call_opening(language, business=ctx.tenant.name, assistant=assistant or saved_assistant_name(runtime, ctx), training=doc, say_ai=greeting.resolved_for_job(doc, "answer_calls"),
                          recording_notice=bool(getattr(phone, "recording_notice", False)), monitor_notice=monitored)
    return CallGreetingOut(language=language, text=(doc.get("greeting") or {}).get(language), spoken=spoken, line_language=line_language(runtime, ctx.tenant.id))


@router.get("/talk-training/greeting/{language}", response_model=CallGreetingOut)
def get_call_greeting(language: CallLanguage, ctx: OwnerOrAdmin, runtime: RuntimeDep) -> CallGreetingOut:
    """The greeting incoming calls open with in one language: the Owner's own words, and the whole sentence a caller hears."""
    return _call_greeting(runtime, ctx, language, _saved_doc(runtime, ctx))


@router.post("/talk-training/greeting/{language}/check", response_model=CallGreetingOut)
def check_call_greeting(language: CallLanguage, body: CallGreetingDraft, ctx: OwnerOrAdmin, runtime: RuntimeDep) -> CallGreetingOut:
    """What a caller WOULD hear with these words, checked by the rules of a save (422 talk_training_invalid with the reason). Nothing is saved."""
    doc = _checked(_with_greeting(_saved_doc(runtime, ctx), language, body.text)).model_dump(mode="json")
    return _call_greeting(runtime, ctx, language, doc)


@router.put("/talk-training/greeting/{language}", response_model=CallGreetingOut)
def put_call_greeting(language: CallLanguage, body: CallGreetingIn, ctx: Owner, runtime: RuntimeDep) -> CallGreetingOut:
    """Saves the greeting of one language through PUT /talk-training (same rules, same rights); the other languages and every other part stay. null takes it away."""
    doc = _saved_doc(runtime, ctx)
    if (doc.get("greeting") or {}).get(language) != body.text:
        put_talk_training(ctx, runtime, {"greeting": _with_greeting(doc, language, body.text)["greeting"]})
        doc = _saved_doc(runtime, ctx)
    return _call_greeting(runtime, ctx, language, doc)


class AiPromiseOut(BaseModel):
    """The written promise as the screen shows it, and whether the Owner's acceptance of THIS wording stands."""

    version: str
    title: str
    lead: str
    points: list[str]
    accepted: bool
    accepted_at: str | None = None


class AiPromiseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    accepted: Literal[True]
    version: Annotated[str, Field(max_length=40)]   # the wording the screen showed


def check_promise_version(version: str) -> None:
    from app.opening import greeting

    if version != greeting.UNDERTAKING_VERSION:
        raise ApiError(409, "ai_promise_stale", "The wording has changed. Read the new one and accept it.")


@router.get("/talk-training/ai-undertaking", response_model=AiPromiseOut)
def get_ai_undertaking(ctx: OwnerOrAdmin, runtime: RuntimeDep) -> AiPromiseOut:
    from app.how_speaks.routes import _row_and_training
    from app.opening import greeting

    _, training = _row_and_training(runtime, ctx)
    doc = training.model_dump(mode="json")
    held = doc.get(greeting.UNDERTAKING_KEY) if greeting.has_undertaking(doc) else None
    return AiPromiseOut(version=greeting.UNDERTAKING_VERSION, title=greeting.PROMISE_TITLE, lead=greeting.PROMISE_LEAD, points=list(greeting.PROMISE_POINTS), accepted=held is not None,
                        accepted_at=str(held["at"]) if isinstance(held, dict) else None)


@router.post("/talk-training/ai-undertaking", response_model=TalkTrainingOut, status_code=201)
def accept_ai_undertaking(body: AiPromiseIn, ctx: OwnerStrong, runtime: RuntimeDep) -> TalkTrainingOut:
    """The Owner accepts the written undertaking that allows the greeting to stop saying it is an AI assistant (never claim to be a person, say so when asked, every call without the mention is logged). Stored with the
    date and who; it changes nothing else: the setting itself is still chosen on the "How I speak" screen."""
    from datetime import UTC, datetime

    from app.how_speaks.routes import _row_and_training
    from app.opening import greeting

    check_promise_version(body.version)
    row, training = _row_and_training(runtime, ctx)
    doc = training.model_dump(mode="json")
    saved = _repo(runtime).save_undertaking(ctx.principal.token, ctx.tenant.id, doc, str(ctx.principal.user_id), datetime.now(UTC).isoformat(timespec="seconds"), greeting.UNDERTAKING_VERSION)
    return _out(runtime, ctx, saved if isinstance(saved, dict) else row)


@router.post("/talk-training/reset", response_model=TalkTrainingOut)
def reset_talk_training(ctx: Owner, runtime: RuntimeDep) -> TalkTrainingOut:
    _repo(runtime).reset(ctx.principal.token, ctx.tenant.id)
    return _out(runtime, ctx, None)


DRAFT_PER_HOUR = 20
PRACTICE_PER_HOUR = 120
_practice_turns: dict[str, deque[float]] = defaultdict(deque)


def _practice_allowed(tenant: str, now: float) -> bool:
    turns = _practice_turns[tenant]
    while turns and now - turns[0] > 3600:
        turns.popleft()
    if len(turns) >= PRACTICE_PER_HOUR:
        return False
    turns.append(now)
    return True


_draft_turns: dict[str, deque[float]] = defaultdict(deque)


@router.post("/talk-training/draft", response_model=DraftOut)
async def draft_talk_training(ctx: OwnerOrAdmin, runtime: RuntimeDep, body: DraftIn) -> DraftOut:
    """A first DRAFT of the training from one sentence (C15): read it, change it, save it with PUT. Nothing is saved here. Every piece the model writes is checked by the rules of a saved training and laid
    over the pack's defaults; with no model (or an answer that cannot be used) the draft is the defaults, `source: template`."""
    from app.talk_training import draft

    now = time.monotonic()
    turns = _draft_turns[str(ctx.tenant.id)]
    while turns and now - turns[0] > 3600:
        turns.popleft()
    if len(turns) >= DRAFT_PER_HOUR:
        raise ApiError(429, "draft_busy", "That's a lot of drafts for one hour. Try again a little later.")
    turns.append(now)
    base = _defaults(runtime, ctx)
    bv = getattr(runtime, "browser_voice", None)
    if bv is not None:
        try:
            async def ask() -> str:
                system = draft.system_prompt(ctx.tenant.name, body.language)
                return "".join([piece async for piece in bv.fast_llm().stream(system, [{"role": "user", "content": body.description}], bv.model_ids()["fast"])]).strip()

            made = draft.assemble(await asyncio.wait_for(ask(), 30.0), base, body.language)
        except Exception:   # noqa: BLE001 - the model did not answer: the defaults, honestly labelled
            made = None
        if made is not None:
            return DraftOut(training=made[0], source="ai", dropped=made[1])
    return DraftOut(training=base, source="template", dropped=0)


@router.post("/talk-training/practice", response_model=PracticeOut, response_model_exclude_none=True)
async def practice_talk_training(ctx: OwnerOrAdmin, runtime: RuntimeDep, body: PracticeIn) -> PracticeOut:
    from app.conversation.sound import Stored, tone_of
    from app.conversation.turntaking import is_goodbye
    from app.employees import apply as employees_apply
    from app.employees import copies
    from app.telephony import fact_pack, persona, shop_hours
    from app.telephony.phone_llm import PhoneLlm

    bv = getattr(runtime, "browser_voice", None)
    if bv is None:
        raise ApiError(503, "practice_unavailable", "Practice is not available right now.")
    if not _practice_allowed(str(ctx.tenant.id), time.monotonic()):
        raise ApiError(429, "practice_busy", "That's a lot of practice for one hour. Try again a little later.")
    if body.training is not None:
        training = body.training
    else:
        row = _repo(runtime).get(ctx.principal.token, ctx.tenant.id)
        training = TalkTraining.model_validate(row["doc"]) if row is not None and isinstance(row.get("doc"), dict) else _defaults(runtime, ctx)
    chosen = await _chosen(runtime, ctx, body.employee_id)   # the chosen employee answers as itself, the same way as on a call; None: the main assistant
    own = copies.own(chosen)
    who: dict[str, Any] = {"assistant": own.name} if own is not None else {}
    if chosen is not None:
        row_of, doc, name = employees_apply.apply(chosen, None, training.model_dump(mode="json"), None)
        training = training.model_copy(update={"never_say": (doc or {}).get("never_say") or []})
        if own is None:   # (a copy has the shop's tone, like the main assistant)
            who = {"assistant": name or persona.DEFAULT_ASSISTANT, "tone": tone_of(Stored.from_call_row(row_of, doc))[0]}
    answered_by = body.employee_id if chosen is not None else None
    last = body.turns[-1].text
    language = _language_it_has(chosen, _typed_language(last, body.language), body.language)
    if is_goodbye(last):   # as on a call: a bye is answered by the fixed closing line, and the call ends
        bye = persona.CALL_BYE.get(language, persona.CALL_BYE["en"])
        return PracticeOut(reply=copies.as_a_man(bye) if own is not None and own.man else bye, ended=True, handover=False, employee_id=answered_by)
    business = ctx.tenant.name
    follow_up = _follow_up_of(runtime, ctx, training)
    school = employees_apply.school_fees(_pack_id(runtime, ctx))
    pack = _practice_pack(runtime, ctx, school=school)   # the same facts a real inbound call has (address, hours, prices, notes, questions): None only when they cannot be read
    employee = employees_apply.block(chosen, main_prices_off=_main_prices_off(runtime, ctx))   # the main assistant's prices switch, as on a call
    if not employees_apply.may_say_prices(employee):
        pack = fact_pack.without_prices(pack if pack is not None else fact_pack.build(None))
    system = persona.system_prompt(business=business, **{"assistant": persona.DEFAULT_ASSISTANT, **who}, language=language, purpose="inbound", facts=shop_hours.facts_for(pack, language) if pack is not None else [], customer_first_name=None,
                                   training=training.model_dump(mode="json"), follow_up=follow_up, allow_prices=bool(pack is not None and pack.has_prices), school=school, employee=employee)   # (as an inbound call: the listed prices may be said)
    messages = [{"role": "user" if t.who == "customer" else "assistant", "content": t.text} for t in body.turns]
    events: list[str] = []
    llm = PhoneLlm(bv.fast_llm(), business, lambda: language, on_event=events.append)
    llm.number_from = "hidden"   # (typed practice: there is no number)
    llm.photo_line = lambda lang: follow_up_mod.photo_line(lang, follow_up)

    async def reply() -> str:
        return "".join([piece async for piece in llm.stream(system, messages, bv.model_ids()["fast"])]).strip()

    try:
        said = await asyncio.wait_for(reply(), 25.0)
    except Exception:   # noqa: BLE001 - the model did not answer: a plain retry message, never a half reply
        raise ApiError(503, "practice_unavailable", "The assistant didn't answer just now. Try again.") from None
    said = _as_a_call_would_say(said, language, training, pack, follow_up, last, business, no_prices=not employees_apply.may_say_prices(employee), school=school, own=own)
    return PracticeOut(reply=said, ended=any(e in ("end", "stop") for e in events), handover="handover" in events, employee_id=answered_by)


async def _chosen(runtime: Any, ctx: Any, employee_id: uuid.UUID | None) -> dict[str, Any] | None:
    """The record of the AI employee to practise with. None (the main assistant answers, as before): none or the main one is named, or EMPLOYEE_COPY is off. The list of the business is read as the person who practises, so an
    employee of another business is not found. A copy is then read as a call reads it; any other employee also answers outside its hours: this is practice. One that is off, or that cannot be read, is an error: the owner
    must not take the main assistant's answers for the chosen one's."""
    from app.employees import copies

    service = getattr(runtime, "phone_inbound", None)
    if employee_id is None or service is None or not getattr(service, "employee_copies", False) or not service.employees_on:
        return None
    record: dict[str, Any] | None = None
    try:
        listed = (await asyncio.to_thread(runtime.employees.employees, ctx.principal.token, ctx.tenant.id)).get("employees") or []
        found = next((e for e in listed if str(e.get("id")) == str(employee_id)), None)
        if found is not None and found.get("status") == "on":
            record = await asyncio.to_thread(service.store.employee_runtime, ctx.tenant.id, employee_id, None) if found.get("copy_of_main") else dict(found)
    except Exception as exc:  # noqa: BLE001 - only the class is logged
        logger.warning("practice: the employee could not be read: %s", exc.__class__.__name__)
        raise ApiError(503, "practice_unavailable", "Practice is not available right now.") from None
    if found is None:
        raise not_found()
    if found.get("is_default"):
        return None
    if record is None or found.get("copy_of_main") and not copies.is_copy(record):   # (a copy switched off a moment ago: the runtime answers with the main one)
        raise ApiError(409, "practice_employee_off", "This AI employee is switched off. Switch it on to practise with it.")
    return record


def _language_it_has(chosen: Any, wanted: str, call: str) -> str:
    """The language an employee with languages of its own answers in, as on a call: one it does not have is never switched to. A practice in none of them is held in its first one."""
    has = chosen.get("languages") if chosen is not None and chosen.get("persona_in") != "my_assistant" else None
    if not isinstance(has, list) or not has:
        return wanted
    if wanted in has and (wanted == call or call not in has or chosen.get("auto_switch_language") is not False):
        return wanted
    return call if call in has else str(has[0])


def _typed_language(typed: str, chosen: str) -> str:
    """The language a typed practice turn is answered in: Telugu, Hindi or Kannada when the words are clearly in that script, whatever the picker says (24 Dec 2026: a Telugu question got the English safe line); else the
    chosen one. Marathi shares Hindi's script: a practice in Marathi stays in Marathi unless the words are clearly Hindi ones."""
    from app.assistant.language import detect_language, devanagari_scores

    written = detect_language(typed)
    if written not in ("te", "hi", "kn"):
        return chosen
    if written == "hi" and chosen == "mr" and devanagari_scores(typed)[1] == 0:
        return chosen
    return written


def _main_prices_off(runtime: Any, ctx: Any) -> bool:
    """Did the owner turn off "Answer prices" for the main assistant? The same rule as a call (app/employees/apply.prices_off); what cannot be read is not off."""
    from app.employees import apply as employees_apply

    settings = getattr(runtime, "assistant_settings", None)
    if settings is None:
        return False
    try:
        got = settings.get(ctx.principal.token, ctx.tenant.id)
        return bool(got.saved) and employees_apply.prices_off({"may_answer_prices": got.settings.may_answer_prices, "pack_id": got.business_type})
    except Exception as exc:  # noqa: BLE001 - only the class is logged; practice still answers
        logger.warning("practice: the assistant's settings could not be read: %s", exc.__class__.__name__)
        return False


def _practice_pack(runtime: Any, ctx: Any, *, school: bool = False) -> Any:
    """The fact pack a real inbound call is given (app/telephony/fact_pack.build over public.phone_fact_pack), read as this Owner or Admin. None when it cannot be read: practice then talks without facts, as before."""
    from app.telephony import fact_pack

    getter = getattr(_repo(runtime), "fact_pack", None)
    if getter is None:
        return None
    try:
        raw = getter(ctx.principal.token, ctx.tenant.id)
    except Exception as exc:  # noqa: BLE001 - only the class is logged; practice still answers
        logger.warning("practice: the fact pack could not be read: %s", exc.__class__.__name__)
        return None
    return fact_pack.build(raw, own_fees=school) if raw is not None else None


def _as_a_call_would_say(said: str, language: str, training: Any, pack: Any, follow_up: Any, caller_words: str, business: str = "", *, no_prices: bool = False, school: bool = False, own: Any = None) -> str:
    """The reply the way a real call would SPEAK it: the call's own voice guard (app/talk_training/guard.GuardedTts: never-say words, amounts that are not in the price list, percents with PERCENT_GUARD, the
    follow-up promise swap), run over a voice that only keeps the text. Practice is one written reply, so the whole reply is checked at once (a call checks it as it is spoken)."""
    from app.agents.register import address
    from app.talk_training.guard import GuardedTts
    from app.telephony import hours_guard
    from app.telephony.inbound_routes import goal_amounts

    kept: list[str] = []

    class _Keep:
        def stream(self, text: str, language: str, *args: Any, **kwargs: Any) -> Any:
            kept.append(text)

            async def _none() -> Any:
                if False:   # pragma: no cover - an empty stream
                    yield b""

            return _none()

    doc = training.model_dump(mode="json") if hasattr(training, "model_dump") else {}
    choice = doc.get("caller_address")   # సార్ / మేడం as on a call (app/telephony/inbound_routes.phone_parts)
    # (the free visit times are the one thing a call has and practice has not: the practice's instructions do not offer them either)
    tts = GuardedTts(_Keep(), doc.get("never_say") or [], call_titles=address.call_titles(choice), fixed_title=address.fixed_title(choice),
                     allowed_paise=pack.allowed_paise | goal_amounts(business) if pack is not None else None, allowed_percents=frozenset() if own is not None and own.no_discounts else pack.allowed_percents if pack is not None and _percent_guard_on() else None)
    tts.follow_up = follow_up
    tts.speaks_as_a_man = own is not None and own.man
    tts.no_prices = no_prices
    tts.school = school
    tts.hours_guard = hours_guard.guard_for(pack)
    tts.knows(pack)
    tts.note_caller(caller_words)
    if ours := tts.ready_answer(language):   # a clear question about the opening hours is answered by code, first and as a piece of its own, as on a call
        tts.stream(ours, language)
    tts.stream(said, language)
    if said.strip() and (line := tts.instead_of_silence(language)):   # nothing was left of it: the line a caller would hear, never the words that were taken out
        tts.stream(line, language)
    return " ".join(kept) if kept else said


def _percent_guard_on() -> bool:
    from app.config import get_settings

    return bool(getattr(get_settings(), "percent_guard", False))
