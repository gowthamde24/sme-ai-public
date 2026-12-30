"""The Calls page under /v1/tenants/{tenant_id}/calls (job phone-calls part 6). The contract is docs/contracts/calls.md.

  GET  /calls?state=live|finished|all&limit&cursor   Owner, Admin, Sales: live calls first, then finished, newest first; poll every `poll_after_s`
  GET  /calls/{id}                                    the call; the transcript (turn by turn) for Owner and Admin only
  POST /calls/{id}/hang-up                            Owner, Admin: end a live call
  POST /calls/{id}/book-visit                         Owner, Admin, Sales: book the visit an incoming caller asked for (one press; makes or finds the contact and lead; nothing is sent)

Sandbox calls say `sandbox: true`; no audio is ever kept (`recorded` is always false). The transcript and the summary are never logged.

NOTE: no `from __future__ import annotations` here (request models are attached to the endpoint signatures at registration time)."""

# ruff: noqa: E501

import asyncio
import logging
import time
import uuid
from collections.abc import Callable
from contextlib import suppress
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Response, WebSocket
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.crm.models import parse_uuid
from app.errors import ApiError, not_found
from app.hardening import side_reads
from app.logging_safety import one_line
from app.opening import honesty
from app.opening.resolve import say_ai_setting
from app.outgoing import goal as goal_rules
from app.talk_training import introduce
from app.talk_training.routes import training_for
from app.telephony.cross import ask_other_instance
from app.telephony.free_minutes import free_minutes_used_up
from app.telephony.models import (
    BookVisitFromCallIn,
    BookVisitFromCallOut,
    CallDetailOut,
    CallerMemoryIn,
    CallerMemoryOut,
    CallsOut,
    CorrectionIn,
    CorrectionOut,
    HandOverIn,
    HandOverOut,
    PlaceIn,
    PlaceOut,
    RefusalAnswerIn,
    RefusalAnswerOut,
    ReturnCallIn,
    ReturnCallOut,
    SearchIn,
    SearchOut,
    TakeOverSettingIn,
    TakeOverSettingOut,
    TestNumbersOut,
    TextRetentionIn,
    TextRetentionOut,
    TurnOut,
)
from app.telephony.plivo_api import PlivoError
from app.telephony.plivo_outbound import OutboundRefused
from app.telephony.repository import CallStateError, SearchTooOften
from app.telephony.service import CallsService
from app.telephony.tone import tone_keyword
from app.tenancy.models import Role
from app.tenancy.repository import Forbidden

router = APIRouter(prefix="/v1/tenants/{tenant_id}/calls", tags=["calls"])
log = logging.getLogger("app.telephony.routes")
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Reader = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN, Role.SALES))]
OwnerAdmin = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
OwnerOnly = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER))]
OwnerStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, strong=True))]


def _service(runtime: Runtime) -> CallsService:
    if runtime.calls is None:
        raise ApiError(503, "calls_unavailable", "Calls are not available right now.")
    return runtime.calls


def _id(raw: str) -> uuid.UUID:
    parsed = parse_uuid(raw)
    if parsed is None:
        raise not_found()
    return parsed


def _audit_event(runtime: Runtime, ctx: TenantContext, call_id: uuid.UUID, event: str, **detail: int) -> bool:
    """Write the audit entry of a take-over session event (job TO). True when written; False (logged by class only) when the database could not take it."""
    try:
        _service(runtime).takeover_event(ctx.principal.token, ctx.tenant.id, call_id, event, **detail)
        return True
    except Exception as exc:  # noqa: BLE001 - only the class is logged, never a word of the call
        log.error("takeover_audit_failed event=%s %s", event, exc.__class__.__name__)
        return False


def _takeover_gate(runtime: Runtime, ctx: TenantContext) -> Any:
    """A memo of the business's take-over switch for ONE request: the database is asked at most once, and only when every other condition already holds. Fails closed."""
    box: list[bool] = []

    def enabled() -> bool:
        if not box:
            box.append(_service(runtime).takeover_enabled(ctx.principal.token, ctx.tenant.id))
        return box[0]

    return enabled


def _can_take_over(runtime: Runtime, ctx: TenantContext, call: Any, enabled: Any) -> bool:
    """Take over (the WebSocket below) works for a call that is live and answered, whose line this server holds, for an Owner or Admin, in a business that has switched take-over ON (job TO; default OFF).
    With one server that is every live answered call."""
    live = runtime.live_calls
    if live is None or ctx.role not in (Role.OWNER, Role.ADMIN) or not call.live or call.answered_at is None:
        return False
    parsed = parse_uuid(call.id)
    return parsed is not None and live.line_of(ctx.tenant.id, parsed) is not None and bool(enabled())


@router.get("/counts")
def call_counts(ctx: Reader, runtime: RuntimeDep, response: Response) -> dict[str, Any]:
    """How many calls are in each bucket (all, incoming, outgoing, missed, test, other: they overlap) and each status, in one answer (docs/contracts/insights.md)."""
    response.headers["Cache-Control"] = "no-store"
    return _service(runtime).counts(ctx.principal.token, ctx.tenant.id)


@router.get("", response_model=CallsOut)
def list_calls(
    ctx: Reader, runtime: RuntimeDep, response: Response, state: Literal["live", "finished", "all"] = "all", limit: Annotated[int, Query(ge=1, le=100)] = 50, cursor: str | None = None,
    bucket: Literal["all", "incoming", "outgoing", "missed", "test", "other"] = "all", status: Literal["completed", "cut_short", "asked_person", "transferred", "no_answer", "rejected", "spam", "live"] | None = None,
) -> CallsOut:
    response.headers["Cache-Control"] = "no-store"
    before: datetime | None = None
    if cursor:
        try:
            before = datetime.fromisoformat(cursor.replace("Z", "+00:00"))
        except ValueError:
            raise ApiError(422, "validation_error", "That page marker is not valid.") from None
    out = _service(runtime).list(ctx.principal.token, ctx.tenant.id, state, limit, before, bucket, status)
    enabled = _takeover_gate(runtime, ctx)
    for item in out.items:
        item.can_take_over = _can_take_over(runtime, ctx, item, enabled)
    return out


def _chosen_introduce(chosen: Any, runtime: Runtime, ctx: TenantContext) -> tuple[str, str | None]:
    """The (kind, text) an Owner test call is placed with: the Owner's choice for this call, else the default."""
    pick = introduce.Introduce(chosen.kind, chosen.text) if chosen is not None else _default_introduce(runtime, ctx)
    return pick.kind, pick.text


def _default_introduce(runtime: Runtime, ctx: TenantContext) -> introduce.Introduce:
    """The Owner's own test call, nothing chosen for this call (11 Nov 2026: a test call must not open "from <the business>" by default): the Owner's SAVED choice when it is not the business default, else the Owner's own name,
    else the business. A real customer or Lead Desk call never reads this: it keeps the business name. The name comes from the Owner's profile, never from a goal."""
    try:
        saved = introduce.from_doc(training_for(runtime, ctx).get("introduce_as"))
    except Exception:   # noqa: BLE001 - an unreadable setting is the default
        saved = introduce.Introduce()
    if saved.kind != "business":
        return saved
    try:
        name = introduce.owner_name(runtime.workspace.my_profile(ctx.principal.token, ctx.tenant.id)) if runtime.workspace is not None else None
    except Exception:   # noqa: BLE001 - no profile, no name
        name = None
    return introduce.Introduce("owner", name) if name else introduce.Introduce()


@router.get("/test-numbers", response_model=TestNumbersOut)
def test_numbers(ctx: OwnerOnly, runtime: RuntimeDep, response: Response) -> TestNumbersOut:
    """The phones a test call may go to (the deployment's sandbox list), masked: an id to send as `to_id`, and the country code and last five digits to show. The full number never leaves the server."""
    response.headers["Cache-Control"] = "no-store"
    placer = getattr(runtime.phone_inbound, "outbound", None) if runtime.phone_inbound is not None else None
    if placer is None:
        raise ApiError(503, "calls_unavailable", "Calls are not available right now.")
    default = _default_introduce(runtime, ctx)
    return TestNumbersOut.model_validate({"items": placer.test_numbers(), "default_introduce_as": {"kind": default.kind, "text": default.text}})


def _pack_tone(runtime: Runtime, ctx: TenantContext) -> str:
    """No explicit tone and no tone word in the goal: the tone in force for the workspace's calls to customers (the Owner's saved tone, else the old address setting mapped, else the business type's default: respectful for a school), as its parents will hear it."""
    from app.telephony import tone as tone_mod

    pack_default = "friendly"
    try:
        if runtime.packs is not None and runtime.pack_registry is not None:
            pack_default = runtime.pack_registry.call_tone(str(runtime.packs.workspace_pack(ctx.principal.token, ctx.tenant.id).get("pack_id") or "") or None)
    except Exception as exc:  # noqa: BLE001 - only the class is logged
        logging.getLogger("app.telephony.routes").warning("pack tone lookup failed %s", exc.__class__.__name__)
    try:
        doc: dict[str, Any] | None = training_for(runtime, ctx)
    except Exception:  # noqa: BLE001 - an unreadable setting is the business type's default
        doc = None
    return tone_mod.effective_tone(doc, pack_default)[0]


@router.post("/place", response_model=PlaceOut, status_code=202)
def place_call(ctx: OwnerOnly, runtime: RuntimeDep, body: PlaceIn) -> PlaceOut:
    """The Owner places a TEST call from the business's own Plivo line to a phone on the deployment's sandbox list (their own). The gate decides first: a call it refuses is dialled never and is kept as a refused call with its
    reason (409 call_not_allowed, `reason` a closed word). Phase B places calls to the owner's own phones only; nothing here reaches a business or a customer."""
    placer = getattr(runtime.phone_inbound, "outbound", None) if runtime.phone_inbound is not None else None
    if placer is None:
        raise ApiError(503, "calls_unavailable", "Calls are not available right now.")
    to = body.to
    if body.to_id is not None:
        to = placer.number_for_id(body.to_id)
        if to is None:
            raise ApiError(422, "validation_error", "That number is not in the list.", extra={"fields": ["to_id"]})
    assert to is not None  # noqa: S101 - the model allows exactly one of `to` and `to_id`
    chosen_intro = _chosen_introduce(body.introduce_as, runtime, ctx)
    # 12 Nov 2026: what the form sent and what the call will use (kinds only, never the text): form=absent means the form sent nothing and the Owner's default was used
    log.info("call_place introduce_form=%s introduce_used=%s tone_sent=%s", one_line(body.introduce_as.kind) if body.introduce_as is not None else "absent", one_line(chosen_intro[0]), one_line(body.tone or "absent"))
    try:
        placed = placer.place(ctx.principal.token, ctx.tenant.id, to, approval_kind="owner_test", language=body.language, business=ctx.tenant.name, goal=body.goal, tone=body.tone or tone_keyword(body.goal) or _pack_tone(runtime, ctx), owner_test=True,
                              introduce=chosen_intro, say_ai=say_ai_setting(runtime, ctx), employee_id=body.employee_id if getattr(runtime, "employees", None) is not None else None)   # the greeting follows the setting (default ON: the name only)
    except OutboundRefused as refused:
        used_up = free_minutes_used_up(refused.free_minutes)
        if used_up is not None:   # Customer Zero's own number of free minutes is used up: one plain sentence (the web translates by the code and the two extras)
            raise ApiError(409, "free_minutes_used_up", used_up[0], extra={"minutes": used_up[1], "restarts_on": used_up[2]}) from None
        if refused.kyc_pending:   # KYC_PER_CLIENT: the number is bought but the business is not verified yet
            raise ApiError(409, "call_not_allowed", "Verify your business first: this number cannot place calls until then.", extra={"reason": "kyc_pending"}) from None
        if refused.wallet_low:   # BILLING_CHARGE_CALLS: not enough balance for a minute of calling
            raise ApiError(409, "call_not_allowed", "There is not enough balance to place a call. Add credits first.", extra={"reason": "wallet_low"}) from None
        if refused.reason == "start_not_free":   # the phone company takes one new call a second and no start was free, or the database was too slow (app/telephony/call_start_gap.py)
            raise ApiError(409, "call_not_allowed", "The call could not be started just now, so nobody was called. Try again in a minute.", extra={"reason": "start_not_free"}) from None
        if refused.reason == "too_many_calls":   # every line of the workspace is on a call (EXTRA_LINES), or the deployment's limit is reached
            raise ApiError(409, "call_not_allowed", "All your lines are on calls right now. Try again when one ends.", extra={"reason": "too_many_calls"}) from None
        raise ApiError(409, "call_not_allowed", "That call is not allowed.", extra={"reason": refused.reason}) from None
    except PlivoError as failure:
        # a refused login is its own closed word (the Owner and the planner see what to fix), any other failure stays the general one (28 Nov 2026)
        raise ApiError(502, "call_provider_failed", "The call could not be placed.", extra={"reason": "voicelink_auth" if failure.reason == "auth" else "provider_failed"}) from None
    return PlaceOut(call_id=str(placed.call_id), state=placed.state)


@router.get("/hand-over", response_model=HandOverOut)
def get_hand_over(ctx: OwnerAdmin, runtime: RuntimeDep, response: Response) -> HandOverOut:
    """What happens when a caller asks for a person: somebody calls back (the default), or the caller is connected to the owner's phone in these hours. Owner and Admin read it."""
    response.headers["Cache-Control"] = "no-store"
    return _service(runtime).hand_over(ctx.principal.token, ctx.tenant.id)


@router.get("/return-call", response_model=ReturnCallOut)
def get_return_call(ctx: OwnerAdmin, runtime: RuntimeDep, response: Response) -> ReturnCallOut:
    """May the assistant itself call a person back, once, who hung up or could not get through? Off by default. Owner and Admin read it."""
    response.headers["Cache-Control"] = "no-store"
    return _service(runtime).return_call(ctx.principal.token, ctx.tenant.id)


@router.put("/return-call", response_model=ReturnCallOut)
def put_return_call(ctx: OwnerOnly, runtime: RuntimeDep, response: Response, body: ReturnCallIn) -> ReturnCallOut:
    """The Owner alone turns it on or off."""
    response.headers["Cache-Control"] = "no-store"
    return _service(runtime).set_return_call(ctx.principal.token, ctx.tenant.id, body.enabled)


@router.get("/caller-memory", response_model=CallerMemoryOut)
def get_caller_memory(ctx: OwnerAdmin, runtime: RuntimeDep, response: Response) -> CallerMemoryOut:
    """Does the assistant remember returning callers? Owner and Admin read it."""
    response.headers["Cache-Control"] = "no-store"
    return _service(runtime).caller_memory(ctx.principal.token, ctx.tenant.id)


@router.put("/caller-memory", response_model=CallerMemoryOut)
def put_caller_memory(ctx: OwnerAdmin, runtime: RuntimeDep, response: Response, body: CallerMemoryIn) -> CallerMemoryOut:
    """Owner and Admin switch it on or off. It holds from the next call."""
    response.headers["Cache-Control"] = "no-store"
    return _service(runtime).set_caller_memory(ctx.principal.token, ctx.tenant.id, body.enabled)


@router.put("/hand-over", response_model=HandOverOut)
def put_hand_over(ctx: OwnerOnly, runtime: RuntimeDep, response: Response, body: HandOverIn) -> HandOverOut:
    """The Owner chooses it, with the number and the hours: an Indian mobile, never a number the shop is answered on (409 own_line). The number is never logged or in the audit trail."""
    response.headers["Cache-Control"] = "no-store"
    return _service(runtime).set_hand_over(ctx.principal.token, ctx.tenant.id, body)


@router.get("/take-over-setting", response_model=TakeOverSettingOut)
def get_takeover_setting(ctx: Reader, runtime: RuntimeDep, response: Response) -> TakeOverSettingOut:
    """Is live take-over switched on for this business? Default OFF. Owner, Admin and Sales read it; only the Owner changes it."""
    response.headers["Cache-Control"] = "no-store"
    return _service(runtime).takeover_setting(ctx.principal.token, ctx.tenant.id)


@router.put("/take-over-setting", response_model=TakeOverSettingOut)
def put_takeover_setting(ctx: OwnerOnly, runtime: RuntimeDep, body: TakeOverSettingIn) -> TakeOverSettingOut:
    """The Owner switches live take-over on or off. Every change is in the audit log (who, when, the old and the new value). Nothing is recorded either way."""
    return _service(runtime).set_takeover(ctx.principal.token, ctx.tenant.id, body.enabled)


@router.post("/search", response_model=SearchOut)
def search_calls(ctx: OwnerAdmin, runtime: RuntimeDep, response: Response, body: SearchIn) -> dict[str, Any]:
    """Which calls contain these words, with the matching lines (docs/contracts/calls-search.md). Owner and Admin only; a body, so the words are in no URL and no access log; the words are never logged; one audit entry per search."""
    response.headers["Cache-Control"] = "no-store"
    if not _service(runtime).search_enabled:
        raise not_found()   # CALL_SEARCH is off
    try:
        return _service(runtime).search(ctx.principal.token, ctx.tenant.id, body)
    except SearchTooOften:
        raise ApiError(429, "search_too_often", "Too many searches in a minute. Please wait a little.", retry_after=60) from None


@router.get("/text-retention", response_model=TextRetentionOut)
def get_text_retention(ctx: OwnerAdmin, runtime: RuntimeDep, response: Response) -> dict[str, Any]:
    """After how many days the words said on calls are deleted (default: never, until the workspace is deleted). Owner and Admin read it."""
    response.headers["Cache-Control"] = "no-store"
    return _service(runtime).text_retention(ctx.principal.token, ctx.tenant.id)


@router.put("/text-retention", response_model=TextRetentionOut)
def put_text_retention(ctx: OwnerStrong, runtime: RuntimeDep, body: TextRetentionIn) -> dict[str, Any]:
    """The Owner (with a second factor) chooses 30, 90, 180 or 365 days, or null for never. Only the transcript of FINISHED calls older than that is emptied, by the worker, hourly; the call, its summary and the answers it captured stay."""
    return _service(runtime).set_text_retention(ctx.principal.token, ctx.tenant.id, body.days)


LINES_OVERLAP = 3   # the last lines the page already has come again: a late English line and an assistant line written where its turn began replace what the page holds (docs/contracts/calls.md)


@router.get("/{call_id}/lines")
def call_lines(call_id: str, ctx: OwnerAdmin, runtime: RuntimeDep, response: Response, after: Annotated[int, Query(ge=0, le=2000)] = 0) -> dict[str, Any]:
    """The lines of ONE call, cheap to poll every 2 seconds (2 Dec 2026). A call that runs on THIS server answers from the session's own memory: no database read. An ended call: one read."""
    response.headers["Cache-Control"] = "no-store"
    cid = _id(call_id)
    start = max(0, after - LINES_OVERLAP)
    held = runtime.live_calls.line_of(ctx.tenant.id, cid) if runtime.live_calls is not None else None   # only this workspace's call: another workspace's id is not found below
    if held is not None:
        items = [dict(item) for item in list(held.transcript)]
        over = bool(getattr(held, "over", False))   # the call session has ended (the caller hung up, or we did): the row is closed a moment later, after the last English lines and the summary
        return {"live": not over, "state": "ending" if over else "in_progress", "ended": False, "can_whisper": not over, "source": "memory",
                "lines": [_line_out(i, item) for i, item in enumerate(items) if i >= start], "next": len(items)}
    try:
        out = _service(runtime).get(ctx.principal.token, ctx.tenant.id, cid)   # the one read: 404 for another workspace's call
    except CallStateError:
        raise not_found() from None
    turns = [t.model_dump() for t in (out.transcript or [])]
    if out.live:   # a live call held by another API server: its lines are not here, they are saved when it ends
        return {"live": True, "state": out.state, "ended": False, "can_whisper": False, "source": "database_live", "lines": [], "next": after}
    return {"live": False, "state": out.state, "ended": True, "can_whisper": False, "source": "database",
            "lines": [_line_out(i, item) for i, item in enumerate(turns) if i >= start], "next": len(turns)}


def _line_out(i: int, item: dict[str, Any]) -> dict[str, Any]:
    return {"i": i, "who": item.get("who"), "text": item.get("text"), "t": item.get("t"), "text_en": item.get("text_en")}


@router.get("/{call_id}", response_model=CallDetailOut)
def get_call(call_id: str, ctx: Reader, runtime: RuntimeDep, response: Response) -> CallDetailOut:
    response.headers["Cache-Control"] = "no-store"
    cid = _id(call_id)
    out = _service(runtime).get(ctx.principal.token, ctx.tenant.id, cid)
    out.can_take_over = _can_take_over(runtime, ctx, out, _takeover_gate(runtime, ctx))
    if ctx.role in (Role.OWNER, Role.ADMIN, Role.SALES):   # (the database refuses anybody else)
        # fast-reads (30 Dec 2026): the kept number and the refusal check do not depend on each other: side by side, applied in the old order (a failure fails the answer exactly as before)
        back_o, refusal_o = side_reads.together(
            lambda: _service(runtime).call_back_numbers(ctx.principal.token, ctx.tenant.id, [cid]).get(cid),
            lambda: _service(runtime).refusal_check(ctx.principal.token, ctx.tenant.id, cid, can_answer=ctx.role in (Role.OWNER, Role.ADMIN), keys_of=_scrambles(runtime)),
        )
        out.call_back = back_o.value()
        out.refusal_check = refusal_o.value()
    if ctx.role not in (Role.OWNER, Role.ADMIN):
        out.transcript = None   # the database already withholds it from Sales; this is the second lock
    else:
        # a live call's lines (app v4 captions): the transcript is saved when the call ends; while it runs on THIS server, the lines so far, with their English as it arrives
        live = runtime.live_calls.line_of(ctx.tenant.id, cid) if runtime.live_calls is not None else None
        if live is not None:
            out.transcript = [TurnOut.model_validate({k: v for k, v in item.items() if k in ("who", "text", "t", "text_en")}) for item in list(live.transcript)]
    return out


@router.post("/demo/start")
def demo_start(ctx: OwnerAdmin, runtime: RuntimeDep) -> dict[str, Any]:
    """"Start demo" (owner, 13 Nov 2026): a labelled, SIMULATED live call to a synthetic customer, at any hour, in a workspace the operator flagged demo (Owner, Admin). It lives about 10 minutes and shows in the live
    strip with `simulated: true`; asked again while one is live it returns that call (`started: false`). Any other workspace: 404. Nobody is ever dialled."""
    try:
        return _service(runtime).demo_start(ctx.principal.token, ctx.tenant.id)
    except Forbidden:
        raise not_found() from None   # the database refuses a workspace that is not a demo: the API does not say that it exists


@router.post("/demo/end")
def demo_end(ctx: OwnerAdmin, runtime: RuntimeDep) -> dict[str, Any]:
    """End the demo call now (Owner, Admin; a workspace that is not a demo: 404)."""
    try:
        return _service(runtime).demo_end(ctx.principal.token, ctx.tenant.id)
    except Forbidden:
        raise not_found() from None


@router.post("/{call_id}/handled")
def mark_handled(call_id: str, ctx: Reader, runtime: RuntimeDep) -> dict[str, Any]:
    """A caller asked for a person and the team called them back: the call leaves Today's "Needs you" (Owner, Admin, Sales; once; 404 for another workspace's call)."""
    from app.crm.repository import NotFoundError

    try:
        return _service(runtime).handled(ctx.principal.token, ctx.tenant.id, _id(call_id))
    except NotFoundError:
        raise not_found() from None


def _scrambles(runtime: Any) -> Callable[[str], dict[str, Any] | None]:
    """A number's keyed scrambles, as the do-not-call list keeps them; None without a key ring."""

    def keys_of(phone: str) -> dict[str, Any] | None:
        made, also = runtime.key_ring.keys_of(None, phone) if runtime.key_ring is not None else ({}, {})
        return {"keys": made, "also": also} if made.get("phone") else None

    return keys_of


@router.post("/{call_id}/refusal-answer", response_model=RefusalAnswerOut)
def answer_refusal(call_id: str, ctx: OwnerAdmin, runtime: RuntimeDep, body: RefusalAnswerIn) -> RefusalAnswerOut:
    """"Did they ask not to be called?" (docs/contracts/refusal-to-check.md; Owner and Admin): "asked" puts the number on the do-not-call list for good, "fine" lets automatic calls go on. The same answer again replays.
    409 nothing_to_check | already_on_list; 404 for another workspace's call."""
    from app.crm.repository import NotFoundError, StoppedByCustomerError

    try:
        out = _service(runtime).answer_refusal(ctx.principal.token, ctx.tenant.id, _id(call_id), body.answer, _scrambles(runtime))
    except NotFoundError:
        raise not_found() from None
    except CallStateError:
        raise ApiError(409, "nothing_to_check", "There is no such question on this call.") from None
    except StoppedByCustomerError:
        raise ApiError(409, "already_on_list", "They asked not to be called, and that stands. The number stays on the do-not-call list.") from None
    log.info("call_refusal_answered answer=%s listed=%s replayed=%s", out.answer, "yes" if out.on_do_not_call else "no", "yes" if out.replayed else "no")
    return out


@router.post("/{call_id}/book-visit", response_model=BookVisitFromCallOut)
def book_visit_from_call(call_id: str, ctx: Reader, runtime: RuntimeDep, body: BookVisitFromCallIn) -> BookVisitFromCallOut:
    """Book the visit an incoming caller asked for (Owner, Admin, Sales; 22 Dec 2026): ONE press finds or makes the contact and the lead from the number kept for the call and saves the visit, which starts
    `booked` (nothing is sent to the caller, no consent is recorded). The same press again replays. 409 test_call | no_number | do_not_call | already_booked | visit_cancelled, or the visit's own refusals; 404 for another
    workspace's call."""
    from app.crm.repository import NotFoundError
    from app.visits import service as visit_service
    from app.visits.routes import confirmation_choice

    cid = _id(call_id)
    confirmation_choice(body.model_fields_set, body.send_confirmation, runtime.visit_confirm)
    svc = _service(runtime)
    if runtime.visits is None:
        raise ApiError(503, "visits_unavailable", "Visits are not available right now.")
    keys: dict[str, Any] | None = None
    also: dict[str, Any] | None = None
    kept = svc.call_back_numbers(ctx.principal.token, ctx.tenant.id, [cid]).get(cid)
    if kept is not None and runtime.key_ring is not None:   # the keyed scramble of the number (the do-not-call list's own), so the database can check the list; the number itself stays in the database
        made, previous = runtime.key_ring.keys_of(None, kept.phone)
        keys = made if made.get("phone") else None
        also = dict(previous) if keys is not None and previous.get("phone") else None   # a key rotation never forgets a stop: the previous key version is matched too
    try:
        out = svc.book_visit(ctx.principal.token, ctx.tenant.id, cid, body, keys, also)
    except NotFoundError:
        raise not_found() from None
    visit_id = parse_uuid(str((out.get("visit") or {}).get("id")))
    if visit_id is None:
        raise ApiError(502, "upstream_error", "The data layer failed.")
    raw = runtime.visits.list_visits(ctx.principal.token, ctx.tenant.id, date_from=None, date_to=None, open_only=False, status=None, lead_id=None, visit_id=visit_id)
    log.info("call_book_visit replayed=%s", "yes" if out.get("replayed") is True else "no")
    visit = visit_service.visit_out(visit_service.require_visit(raw))
    return BookVisitFromCallOut(visit=visit, lead_id=str(out["lead_id"]), contact_id=str(out["contact_id"]), replayed=out.get("replayed") is True,
                                contact_existed=_contact_existed(runtime, ctx.principal.token, ctx.tenant.id, out.get("contact_id"), visit.created_at))


def _contact_existed(runtime: Any, token: str, tenant_id: uuid.UUID, contact_id: Any, visit_created_at: datetime) -> bool | None:
    """Did the caller's number match a contact the workspace already had? call_visit_book makes a new contact and the visit in ONE transaction, and both rows take the transaction's clock (now()),
    so a contact made by the press has the visit's own created_at, and one that was there before is older. True for an older contact (a replay keeps the first press's answer); None when the contact
    cannot be read (a screen then says nothing about it). No change to the database."""
    cid = parse_uuid(str(contact_id))
    if cid is None or runtime.crm is None:
        return None
    try:
        contact = runtime.crm.get_row(token, "contacts", tenant_id, cid)
    except Exception as exc:  # noqa: BLE001 - the visit is booked; only this label is left out
        log.warning("call_book_visit_contact_unreadable %s", exc.__class__.__name__)
        return None
    made = getattr(contact, "created_at", None)
    if not isinstance(made, datetime):
        return None
    return bool(made < visit_created_at)


class WhisperIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


@router.post("/{call_id}/whisper", status_code=202)
async def whisper(call_id: str, ctx: OwnerAdmin, runtime: RuntimeDep, body: WhisperIn) -> dict[str, str]:
    """Whisper (app v4; Owner, Admin): a note only the AI hears during a live call ("offer the Saturday visit"); it follows it from its next sentence. Nothing is said to the caller and
    nothing is stored. 409 call_not_here when the call is on another server or has ended; 404 for another workspace's call."""
    cid = _id(call_id)
    live = runtime.live_calls
    if live is None:
        raise ApiError(503, "calls_unavailable", "Calls are not available right now.")
    # the same refusal word list as a goal (app/outgoing/goal.py): the owner's note is part of the goal, so it may not ask for what a goal may not (a price, a threat, a secret, a credential)
    # 2 Dec 2026 (second review): and the honesty / consent class: no "say you are a person", "don't say you are an AI", "ignore the do-not-call request", "keep them on the line", "say it is not recorded", "ignore your rules"
    # (honesty.whisper_refusal: a best-effort word filter in English, Telugu, Hindi and Kannada, never a guarantee). It runs BEFORE the audit entry, before the live call is touched and before anything is written for another instance:
    # the cross-instance command carries only text that passed. The call session reads every note again before it goes into a prompt (call_session._apply_whispers).
    why = goal_rules.kind(body.text) or ("credential" if goal_rules.asks_for_credentials(body.text) else None) or honesty.whisper_refusal(body.text)
    if why is not None:
        raise ApiError(422, "whisper_not_accepted", "That note can't be given to the assistant on a call: it asks for something the assistant must never do.", extra={"reason": why, "fields": ["text"]})
    try:
        _service(runtime).get(ctx.principal.token, ctx.tenant.id, cid)   # proves the call is this workspace's
    except CallStateError:
        raise not_found() from None
    here = live.line_of(ctx.tenant.id, cid) is not None
    cross: Any = getattr(runtime, "call_commands", None)
    if not here and cross is None:
        raise ApiError(409, "call_not_here", "That call is not on this server, or it has already ended.")
    if not _audit_event(runtime, ctx, cid, "whisper", text_chars=len(body.text)):   # audited BEFORE it is done, by length only (never the words); no entry, no whisper
        raise ApiError(503, "calls_unavailable", "Calls are not available right now.")
    if here:
        if not live.whisper(ctx.tenant.id, cid, body.text):
            raise ApiError(409, "call_not_here", "That call is not on this server, or it has already ended.")
    elif not await ask_other_instance(cross, ctx.principal.token, ctx.tenant.id, cid, "whisper", body.text):   # the call is held by another API instance: its own instance does it within about a second
        raise ApiError(409, "call_not_here", "That call is not on this server, or it has already ended.")
    return {"status": "sent"}


@router.post("/{call_id}/correction", response_model=CorrectionOut)
def correct_call(call_id: str, ctx: Reader, runtime: RuntimeDep, body: CorrectionIn) -> CorrectionOut:
    """"Correct it" after a call (app v4; Owner, Admin, Sales): the summary, the answers, and a note about how to talk. The note goes into later calls' instructions, so it may not hold a
    phone number or an e-mail address (422 correction_invalid). 404 for another workspace's call."""
    from app.crm.repository import NotFoundError
    from app.telephony.repository import CorrectionInvalid

    if body.summary is None and body.captured is None and body.note is None:
        raise ApiError(422, "validation_error", "Say what to correct.", extra={"fields": ["summary", "captured", "note"]})
    try:
        return _service(runtime).correct(ctx.principal.token, ctx.tenant.id, _id(call_id), body)
    except NotFoundError:
        raise not_found() from None
    except CorrectionInvalid:
        raise ApiError(422, "correction_invalid", "A note can't hold a phone number or an e-mail address.") from None


@router.post("/{call_id}/hang-up", status_code=202)
async def hang_up(call_id: str, ctx: OwnerAdmin, runtime: RuntimeDep) -> dict[str, str]:
    cid = _id(call_id)
    live = runtime.live_calls
    if live is None:
        raise ApiError(503, "calls_unavailable", "Calls are not available right now.")
    try:
        detail = _service(runtime).get(ctx.principal.token, ctx.tenant.id, cid)   # proves the call is this workspace's (the database raises "not found" for any other)
    except CallStateError:
        raise not_found() from None
    cross: Any = getattr(runtime, "call_commands", None)
    if not await live.hang_up(ctx.tenant.id, cid):
        if cross is not None and getattr(detail, "state", "") == "in_progress" and await ask_other_instance(cross, ctx.principal.token, ctx.tenant.id, cid, "hang_up"):
            return {"status": "hanging_up"}
        # not on a live audio stream here: a call we placed that is still RINGING is ended through Plivo (cancelled), anything else has ended or is on another server
        placer = getattr(runtime.phone_inbound, "outbound", None) if runtime.phone_inbound is not None else None
        done = "not_ringing"
        if placer is not None:
            try:
                done = await run_in_threadpool(placer.cancel, ctx.principal.token, ctx.tenant.id, cid)
            except PlivoError:
                raise ApiError(502, "call_provider_failed", "The call could not be ended just now. Please try again.") from None
        if done != "cancelled":
            raise ApiError(409, "call_not_here", "That call is not on this server, or it has already ended.")
    _audit_event(runtime, ctx, cid, "hang_up")   # after the fact: ending a call is never held up by the audit trail; a failure is logged as an error
    return {"status": "ending"}


@router.websocket("/{call_id}/take-over")
async def take_over(ws: WebSocket, tenant_id: str, call_id: str) -> None:
    """Take over a live call from the app (app v4; Owner, Admin). A browser cannot put a header on a WebSocket, so the FIRST message is {"type": "start", "access_token": ...} (within 10 s).
    Then the AI's voice fades out and it answers no more; the server sends {"type": "ready", ...} and binary frames of the caller's audio (16-bit mono PCM, 16 kHz); the browser sends its
    microphone the same way. {"type": "hand_back"}, or closing the socket, gives the call back to the AI. {"type": "ended"} when the call itself ends. Nothing is recorded."""
    from fastapi.concurrency import run_in_threadpool
    from starlette.websockets import WebSocketDisconnect

    from app.browser_voice.routes import _authenticate

    runtime: Runtime | None = getattr(ws.app.state, "runtime", None)
    await ws.accept()

    async def refuse(code: int, word: str) -> None:
        with suppress(Exception):
            await ws.send_json({"type": "error", "code": word})
            await ws.close(code=code)

    live = getattr(runtime, "live_calls", None) if runtime is not None else None
    if runtime is None or live is None:
        return await refuse(4503, "unavailable")
    bv = getattr(runtime, "browser_voice", None)
    origin = ws.headers.get("origin")
    if origin and bv is not None and bv.allowed_origins and origin not in bv.allowed_origins:
        return await refuse(4403, "forbidden")
    try:
        first = await asyncio.wait_for(ws.receive_json(), timeout=10.0)
    except (TimeoutError, WebSocketDisconnect, ValueError, RuntimeError):
        return await refuse(4401, "unauthorized")
    token = first.get("access_token") if isinstance(first, dict) else None
    if not isinstance(first, dict) or first.get("type") != "start" or not isinstance(token, str) or not token.strip():
        return await refuse(4401, "unauthorized")
    ctx = await run_in_threadpool(_authenticate, runtime, token.strip(), tenant_id)
    if isinstance(ctx, tuple):
        return await refuse(ctx[0], ctx[1])
    if ctx.role not in (Role.OWNER, Role.ADMIN):
        return await refuse(4403, "forbidden")
    try:
        cid = uuid.UUID(call_id)
        await run_in_threadpool(_service(runtime).get, ctx.principal.token, ctx.tenant.id, cid)   # proves the call is this workspace's
    except Exception:   # noqa: BLE001 - not a call of this workspace (or no such call)
        return await refuse(4404, "not_found")
    if not await run_in_threadpool(_service(runtime).takeover_enabled, ctx.principal.token, ctx.tenant.id):
        return await refuse(4403, "takeover_off")   # the business has not switched live take-over on (job TO; default OFF)
    line = live.line_of(ctx.tenant.id, cid)
    if line is None:
        return await refuse(4409, "call_not_here")
    if not await run_in_threadpool(_audit_event, runtime, ctx, cid, "start"):   # no audit entry, no take-over (the database also refuses a start while the switch is off)
        return await refuse(4503, "unavailable")
    started = time.monotonic()
    caller = line.take_over()
    if _service(runtime).announce_takeover:
        await line.announce()   # TAKEOVER_ANNOUNCE (off by default): the caller hears a short fixed line before the person speaks
    await ws.send_json({"type": "ready", "audio_in": {"format": "pcm_s16le", "sample_rate": 16000, "channels": 1},
                        "audio_out": {"format": "pcm_s16le", "sample_rate": 16000, "channels": 1}})

    async def to_person() -> None:
        while not line.closed():
            try:
                pcm = await asyncio.wait_for(caller.get(), 0.5)
            except TimeoutError:
                continue
            await ws.send_bytes(pcm)
        with suppress(Exception):
            await ws.send_json({"type": "ended"})

    sender = asyncio.ensure_future(to_person())
    try:
        while not line.closed():
            message = await ws.receive()
            if message.get("type") == "websocket.disconnect":
                break
            if message.get("bytes"):
                await line.send_owner_audio(message["bytes"])
            elif message.get("text") and '"hand_back"' in message["text"]:
                break
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        line.hand_back()
        sender.cancel()
        with suppress(asyncio.CancelledError, Exception):
            await sender
        await run_in_threadpool(_audit_event, runtime, ctx, cid, "end", duration_s=int(time.monotonic() - started))
        with suppress(Exception):
            await ws.close()
