# ruff: noqa: E501
"""The VoiceLink WebSocket-bot route (24 Nov 2026; docs/contracts/ and reports/voicelink-adapter-notes.md). VoiceLink connects to the bot's `websocket_url` when a call reaches one of our DIDs; the line then speaks base64 A-law (app/telephony/voicelink.py).

What decides a call, in order (a refusal is a closed word, as for Exotel and Plivo): the address token in the path (a secret of ours that sits only in the bot's URL: VoiceLink signs nothing) -> `start` (a codec we read) -> telephony not off -> the DID VoiceLink says it dialled is
one of OUR lines and a VoiceLink one (a row of public.phone_numbers, provider voicelink, written by the operator) -> sandbox: the caller is on the list -> the gate says yes (hours, concurrency) -> the shared pipeline (`run_admitted`, provider `voicelink`).

Off by default: the route answers nothing unless VOICELINK_WS_TOKEN is set (at least 32 characters, in Secret Manager). A call VoiceLink places for us (`add_lead`, from the task dialer through `PlivoOutbound` + `VoicelinkCaller`) opens the same socket with our row id in `custom_parameters`: it is admitted only if that row is a VoiceLink call of ours that
is still waiting. VoiceLink also posts call events (call.initiated / answered / ended / completed) to `/webhook/{token}`: an outbound call nobody picked up is closed from there. UNVERIFIED until the first real call: the shape of the
events (from VoiceLink's public documentation), whether our marks come back as `mark`, `transfer`, and which of `from` / `to` the start of a call we placed carries."""

from __future__ import annotations

import asyncio
import dataclasses
import hmac
import json
import logging
import re
import uuid
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Request, WebSocket
from fastapi.responses import JSONResponse

from app.connectors.phone import normalise, normalise_line
from app.errors import not_found
from app.telephony import closed_line, gate, inbound, return_words, voicelink
from app.telephony.inbound_routes import (
    InboundService,
    OutboundCall,
    StarletteWire,
    _close,
    _number_keeper,
    _prepare,
    _prepare_for,
    _service,
    caller_marks,
    run_admitted,
)
from app.telephony.plivo_outbound import (
    LANGUAGES,
    PENDING,
    TEST_GOAL,
    finish_after_hangup,
    frame_goal,
    opening_for,
)
from app.telephony.refused_calls import RefusedCall
from app.telephony.wire import VOICELINK

log = logging.getLogger("app.telephony.voicelink")
router = APIRouter(prefix="/v1/telephony/voicelink", tags=["telephony"])
PROVIDER = "voicelink"
MIN_TOKEN = 32
PURPOSES = ("sales_followup", "payment_reminder", "admission_followup", "visit_reminder", "event_reminder")
MAX_WEBHOOK_BYTES = 64_000
END_EVENTS = ("call.ended", "call.failed", "call.completed")
END_FIELDS = ("hangupCause", "hangupReason", "sipStatus", "status", "durationSec", "ringDurationSec")   # the ONLY webhook values ever logged (1 Dec 2026): why and when a call ended
MAX_LEGS = 4
LEG_TIMES = ("ringTime", "answerTime", "endTime")   # with `legType`: which leg is which, and which one ended first. A leg's `targetNumber` is never read


@dataclass(frozen=True)
class VoicelinkConfig:
    ws_token: str   # the secret address token of our WebSocket bot (VOICELINK_WS_TOKEN)
    public_base: str = ""   # PUBLIC_BASE_URL: the address VoiceLink is told in the dynamic inbound-call answer

    def accepts(self, token: str) -> bool:
        return len(self.ws_token) >= MIN_TOKEN and hmac.compare_digest(self.ws_token.encode(), token.encode())

    def fingerprint_key(self) -> bytes:
        return self.ws_token.encode()


async def admit(start: Any, settings: gate.Settings, *, find_line: Any, active_calls: int, now: Any, hours: Any = None, tenant_active: Any = None) -> inbound.Admitted | gate.Refused:
    """The VoiceLink counterpart of inbound.admit (which confirms the call with Exotel's own record: VoiceLink has none we can ask, so the secret address token is the confirmation)."""
    if settings.mode == "off":
        return gate.Refused("telephony_off")
    caller, line_no = normalise(start.from_number), normalise_line(start.to_number)
    if caller is None or line_no is None:
        return gate.Refused("bad_number")
    if settings.mode == "sandbox" and caller not in settings.sandbox_numbers:
        return gate.Refused("not_on_sandbox_list")
    found = await inbound.find_line_quick(find_line, line_no)
    if not found or found.get("provider") != PROVIDER:
        return gate.Refused("no_such_line")
    if found.get("kyc_blocked") is True:   # buy first, verify after: until the business is approved the number takes no real call ("not active yet")
        return gate.Refused("workspace_paused")
    if found.get("wallet_inbound_blocked") is True:   # BILLING_CHARGE_CALLS: the wallet is past its floor: no AI conversation until credits are added (migration 991700)
        return gate.Refused("billing_blocked")
    tenant = uuid.UUID(str(found["tenant_id"]))
    lines = found.get("lines")   # EXTRA_LINES: how many calls this workspace may have at once (absent: only the deployment's limit)
    per_workspace = isinstance(lines, int) and not isinstance(lines, bool) and tenant_active is not None
    decision = gate.check_inbound(settings, gate.InboundFacts(to_number=line_no, now=now, line_known=True, inbound_on=bool(found.get("inbound_on")), hours=hours, active_calls_total=active_calls, from_number=caller,
                                                              workspace_lines=lines if per_workspace else None, active_calls_workspace=int(tenant_active(tenant)) if per_workspace else 0))
    if isinstance(decision, gate.Refused):
        return decision
    return inbound.Admitted(tenant_id=tenant, talk=decision.talk, rule="voicelink_token")


@router.websocket("/ws/{token}")
async def stream(ws: WebSocket, token: str) -> None:
    runtime = getattr(ws.app.state, "runtime", None)
    log.info("voicelink_stream open")
    await ws.accept()
    await handle(_service(ws.app), getattr(runtime, "browser_voice", None) if runtime is not None else None, getattr(runtime, "live_calls", None) if runtime is not None else None, token, StarletteWire(ws))


async def handle(service: InboundService | None, bv: Any, live: Any, token: str, wire: Any, *, open_timeout: float = 10.0) -> None:
    """One VoiceLink call, from the address token to the last log line."""
    config = getattr(service, "voicelink", None) if service is not None else None
    if service is None or config is None or bv is None or not config.accepts(token):
        log.info("voicelink_inbound refused=%s", "off" if service is None or config is None or bv is None else "bad_token")
        return await _close(wire)
    line = inbound.TimedLine(wire, proto=VOICELINK)
    start = await line.open(open_timeout)
    if start is None:
        log.info("voicelink_inbound refused=no_start end_how=%s events=%s", getattr(line, "end_how", None), ",".join(f"{k}:{v}" for k, v in sorted(getattr(line, "events", {}).items())) or "none")   # which events VoiceLink sent before it closed (names and counts only): a reachability test sends none
        return await _close(wire)
    key = config.fingerprint_key()
    log.info("voicelink_stream start call_fp=%s stream_fp=%s rate=%d", inbound.fingerprint(key, start.call_sid), inbound.fingerprint(key, start.stream_sid), start.sample_rate)
    # the shape of VoiceLink's start event, as NAMES only (never a value, a number or an id): what the first real call must tell us (reports/voicelink-first-call-checklist.md)
    log.info("voicelink_start_shape fields=%s custom_keys=%s encoding=%s has_from=%s has_to=%s", ",".join(start.fields), ",".join(sorted(start.custom)), start.encoding, bool(start.from_number), bool(start.to_number))
    if start.encoding != voicelink.ENCODING:
        await asyncio.to_thread(_audio_refused, service, start.to_number)
        return await _refuse(wire, line, "unsupported_encoding")
    began = inbound.monotonic()
    if start.custom.get("call") or start.custom.get("tenant"):   # a call WE placed (add_lead)
        return await _outbound(service, bv, live, wire, line, start, began)
    decision = await admit(start, service.gate_settings, find_line=service.store.line_find, active_calls=live.count() if live is not None else 0, now=inbound.now_utc(),
                           tenant_active=getattr(live, "count_for_tenant", None))
    if isinstance(decision, gate.Refused):
        if decision.reason == "too_many_calls":
            _missed(service, start, key)
            _lines_full(service, live)
        if decision.reason in closed_line.REASONS:
            await _say_closed(service, bv, live, line, start)
        return await _refuse(wire, line, decision.reason)
    if service.missed is not None:
        service.missed.answered(_call_key(key, start))
    _call_taken(service, live)
    preparing = asyncio.ensure_future(_prepare(service, bv, start))
    line.admitted_ms = round((inbound.monotonic() - began) * 1000)
    _background(asyncio.to_thread(_activate_numbers, service, start.to_number))   # an admitted inbound call on this line: the phone network has switched the number on (never delays the first sound)
    await run_admitted(service, bv, live, wire, line, start, decision, preparing, provider=PROVIDER)


def _call_key(key: bytes, start: Any) -> str:
    """One call of the provider, as a fingerprint. A start without a call id: the same caller on the same line."""
    return inbound.fingerprint(key, start.call_sid or f"{start.from_number}|{start.to_number}")


def _missed(service: InboundService, start: Any, key: bytes) -> None:
    """Every line is busy: the shop gets this call as a missed call (app/telephony/refused_calls.py). Only hands it over: it waits for nothing and never fails the refusal. Off (REFUSED_CALLS_RECORD, the default): nothing about the caller is written."""
    if service.missed is None:
        return
    try:
        line_no = normalise_line(start.to_number)
        if line_no is None:
            return
        ending, hidden = caller_marks(service.gate_settings, start, None)
        number = None if hidden else normalise(start.from_number)
        service.missed.record(service.store, RefusedCall(key=_call_key(key, start), line=line_no, provider=PROVIDER, language=service.language, ending=ending, hidden=hidden,
                                                         keeper_for=lambda tenant: _number_keeper(service, tenant, number)))
    except Exception as exc:  # noqa: BLE001 - only the class is logged
        log.error("missed_call not_recorded why=%s", exc.__class__.__name__)


def _lines_full(service: InboundService, live: Any) -> None:
    """Tells the team about a refused call: the platform's limit, or only that business's own lines. Never fails the refusal."""
    if service.capacity is None:
        return
    try:
        service.capacity.refused(platform=live is not None and live.count() >= service.gate_settings.max_concurrent)
    except Exception as exc:  # noqa: BLE001
        log.error("call_capacity not_told why=%s", exc.__class__.__name__)


def _call_taken(service: InboundService, live: Any) -> None:
    """Tells the team when this call brings the live calls within two of the limit (it is not in the live count yet, so it is added here). Never fails the call."""
    if service.capacity is None or live is None:
        return
    try:
        service.capacity.started(live.count() + 1)
    except Exception as exc:  # noqa: BLE001
        log.error("call_capacity not_told why=%s", exc.__class__.__name__)


def _uuid(value: Any) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value)) if value else None
    except ValueError:
        return None


def _known_call(service: InboundService, purpose: str, kind: str) -> bool:
    """A call back to a person who hung up is its own purpose AND its own kind, never one without the other, and only while HUNG_UP_AUTO_CALL is on."""
    if purpose == gate.RETURN_CALL or kind == return_words.KIND:
        return purpose == gate.RETURN_CALL and kind == return_words.KIND and service.gate_settings.return_calls
    return purpose in PURPOSES and kind in ("test", "goal", "task")


async def _outbound(service: InboundService, bv: Any, live: Any, wire: Any, line: Any, start: Any, began: float) -> None:
    """A call WE placed: VoiceLink dialled the person and, now that they answered, opened our bot. Admitted only when its row is a VoiceLink call of ours that is still waiting (a replay or a stranger has no such row), the
    workspace's VoiceLink line is one of the two numbers of the call, and the sandbox/concurrency rules of the gate hold again (the gate decided when the call was placed; the answer is what opens the audio)."""
    custom = start.custom
    row, tenant = _uuid(custom.get("call")), _uuid(custom.get("tenant"))
    language, purpose, kind = custom.get("lang", ""), custom.get("p", ""), custom.get("k", "")
    if service.gate_settings.mode == "off":
        return await _refuse(wire, line, "telephony_off")
    if row is None or tenant is None or language not in LANGUAGES or not _known_call(service, purpose, kind):
        return await _refuse(wire, line, "bad_request")
    ours = None
    callee = None
    for mine, other in ((start.to_number, start.from_number), (start.from_number, start.to_number)):   # which of the two numbers is OUR line is not documented: the one that is a VoiceLink line of THIS workspace
        line_no = normalise_line(mine)
        if line_no is None:
            continue
        with suppress(Exception):
            found = await inbound.find_line_quick(service.store.line_find, line_no)
            if found and found.get("provider") == PROVIDER and str(found.get("tenant_id")) == str(tenant):
                ours, callee = line_no, normalise(other)
                log.info("voicelink_outbound ours_side=%s", "to" if mine == start.to_number else "from")   # which of the two VoiceLink calls our number: one of the first-call unknowns
                break
    if ours is None or callee is None:
        return await _refuse(wire, line, "no_such_line")
    if service.gate_settings.mode == "sandbox" and callee not in service.gate_settings.sandbox_numbers:
        return await _refuse(wire, line, "not_on_sandbox_list")
    repo, token = getattr(service, "outbound_repo", None), getattr(service.store, "scheduler_token", None)
    state = None
    if repo is not None and token is not None:
        with suppress(Exception):
            state = await asyncio.to_thread(repo.state, token(), tenant, row)
    if state is None or state.get("direction") != "outbound" or state.get("provider") != PROVIDER or state.get("state") not in ("queued", "ringing"):
        return await _refuse(wire, line, "no_admission")
    if live is not None and live.count() >= service.gate_settings.max_concurrent:
        _lines_full(service, live)
        return await _refuse(wire, line, "too_many_calls")
    limits = getattr(service.store, "workspace_lines", None)   # EXTRA_LINES: this workspace's own lines (the call is not in the live count yet; the database's count would hold its own ringing row, so only this process's own is read here)
    if live is not None and limits is not None:
        total = await asyncio.to_thread(limits.total, tenant)
        if total is not None and live.count_for(tenant) >= total:
            _lines_full(service, live)
            return await _refuse(wire, line, "too_many_calls")
    typed = PENDING.take(row) if kind in ("goal", "task") else None
    if kind == "goal" and typed is None:
        return await _refuse(wire, line, "goal_missing")   # a call that is meant to carry the owner's goal never runs without it
    goal = TEST_GOAL if kind == "test" else frame_goal(typed) if typed else None
    questions = PENDING.take_questions(row) if kind in ("goal", "task") else ()
    tone, owner_test, intro = PENDING.take_extras(row) if kind in ("goal", "task") else ("friendly", False, None)
    person = PENDING.take_person(row) if kind in ("goal", "task") else (None, None)
    employee_id = PENDING.take_employee(row)
    job = PENDING.take_job(row) if kind in ("goal", "task") else return_words.JOB if kind == return_words.KIND else None
    source = PENDING.take_source(row) if kind in ("goal", "task") else None   # speed to lead: where the enquiry behind this call was sent
    outbound = OutboundCall(row_id=row, language=language, purpose=purpose, goal=goal, opening_line=opening_for(kind, language, tone, source_tag=source), kind=kind, tone=tone, source_tag=source, owner_test=owner_test, introduce=intro, person_name=person[0], person_gender=person[1], questions=questions, job=job, employee_id=employee_id)
    full = dataclasses.replace(start, from_number=callee, to_number=ours)   # the pipeline reads the call as "the person -> our line", like every other provider
    decision = inbound.Admitted(tenant_id=tenant, talk=True, rule="voicelink_outbound")
    preparing = asyncio.ensure_future(_prepare(service, bv, full, outbound))
    line.admitted_ms = round((inbound.monotonic() - began) * 1000)
    log.info("voicelink_outbound admitted call_fp=%s", str(row)[:8])
    _call_taken(service, live)
    await run_admitted(service, bv, live, wire, line, full, decision, preparing, provider=PROVIDER, outbound=outbound)


def _custom(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        with suppress(ValueError):
            value = json.loads(value)
    return value if isinstance(value, dict) else {}


_NESTED = ("data", "call", "payload", "call_details", "details")


def _pick(body: dict[str, Any], *names: str) -> Any:
    """The first of these fields, at the top level of the webhook or inside a nested object (data, call, payload). VoiceLink's webhook is documented with camelCase names (event, callId, callStatus, duration, customParameters) while its
    call record uses snake_case (call_id, unique_id, call_status, call_duration): both are read (28 Nov 2026)."""
    for source in (body, *(body[k] for k in _NESTED if isinstance(body.get(k), dict))):
        for name in names:
            if source.get(name) not in (None, ""):
                return source[name]
    return None


# VoiceLink's words for how a call ended, as the ones `finish_after_hangup` knows (an unknown word is a failure, never a success): its Reports page says "Answered" and "NoAnswered"
_STATUS_WORDS = {"noanswered": "no-answer", "noanswer": "no-answer", "unanswered": "no-answer", "ringtimeout": "no-answer", "timeout": "timeout", "busy": "busy", "userbusy": "busy", "failed": "failed", "failure": "failed",
                 "congestion": "failed", "unreachable": "failed", "unavailable": "failed", "switchedoff": "failed", "rejected": "failed", "cancelled": "cancel", "canceled": "cancel", "cancel": "cancel",
                 "answered": "completed", "answer": "completed", "completed": "completed"}


def _status_word(value: Any) -> str:
    compact = "".join(ch for ch in str(value or "").lower() if ch.isalnum())
    return _STATUS_WORDS.get(compact, str(value or "").strip().lower().replace("_", "-").replace(" ", "-")[:30])


# The carrier's own reasons (Q.850) for a call that never reached a phone: no route, the far network out of order, no line free, network out of order, a temporary failure, congestion, no resource
_CARRIER_CAUSES = frozenset({2, 3, 27, 34, 38, 41, 42, 44, 47})


def _number_in_front(value: Any) -> int | None:
    found = re.match(r"\s*(\d{1,3})(?!\d)", str(value if value is not None else "")[:40])
    return int(found.group(1)) if found else None


def carrier_failed(event: str, body: dict[str, Any]) -> bool:
    """Did the CARRIER drop the call before it reached a phone? VoiceLink then says `no-answer`, but nobody's phone rang (18, 19 and 21 Dec 2026: cause "38 - Network out of order", SIP 503 on the leg)."""
    if working_leg(event, body):
        return False
    legs = _pick(body, "legs")
    if isinstance(legs, dict):
        legs = [leg for leg in legs.values() if isinstance(leg, dict)] or [legs]
    sources = [leg for leg in legs[:MAX_LEGS] if isinstance(leg, dict)] if isinstance(legs, list) else []
    causes = [_pick(body, "hangupCause", "hangup_cause"), *(leg.get("hangupCause") or leg.get("hangup_cause") for leg in sources)]
    sips = [_pick(body, "sipStatus", "sip_status"), *(leg.get("sipStatus") or leg.get("sip_status") for leg in sources)]
    return any(_number_in_front(c) in _CARRIER_CAUSES for c in causes) or any(500 <= (_number_in_front(x) or 0) <= 599 for x in sips)


def closing_word(event: str, body: dict[str, Any], status: str) -> str | None:
    """How this event ends OUR row, as a word `finish_after_hangup` knows, or None when it does not end it. A call the carrier refuses never sends `call.ended`: only `call.failed` and, about 30 seconds later, `call.completed`
    (19 Dec 2026: the row stayed `ringing` until the sweep). `call.failed` ends it only when it names a carrier reason; otherwise `call.completed`, which always carries one, decides."""
    if event not in END_EVENTS:
        return None
    if carrier_failed(event, body):
        return "failed"
    return None if event == "call.failed" else status


def _finish_unanswered(service: InboundService, tenant: uuid.UUID, row: uuid.UUID, call_status: str) -> str | None:
    repo, token = getattr(service, "outbound_repo", None), getattr(service.store, "scheduler_token", None)
    if repo is None or token is None:
        return None
    try:
        return finish_after_hangup(repo, token(), tenant, row, call_status)
    except Exception as exc:  # noqa: BLE001 - only the class is logged; VoiceLink is answered 200 anyway
        log.error("voicelink_outbound finish_failed %s", exc.__class__.__name__)
        return None


def _mark_ringing(service: InboundService, tenant: uuid.UUID, row: uuid.UUID, provider_call_id: str) -> None:
    repo, token = getattr(service, "outbound_repo", None), getattr(service.store, "scheduler_token", None)
    if repo is None or token is None or not provider_call_id:
        return
    try:
        state = repo.state(token(), tenant, row)
        if state is not None and state.get("state") in ("queued", "ringing"):
            repo.ringing(token(), tenant, row, provider_call_id[:100])
    except Exception as exc:  # noqa: BLE001
        log.error("voicelink_outbound ringing_failed %s", exc.__class__.__name__)


def working_leg(event: str, body: dict[str, Any]) -> bool:
    """Does this webhook prove a WORKING call leg? Only an answered call, or a completed one with a leg that ended with SIP 200. A call that was only tried (initiated), failed, or ended with the carrier's 503 proves nothing:
    the number a customer bought is shown as switched on only after this (18 Dec 2026: a dead number produced initiated, failed and completed events)."""
    if event == "call.answered":
        return True
    if event != "call.completed":
        return False
    legs = _pick(body, "legs")
    if isinstance(legs, dict):
        legs = [leg for leg in legs.values() if isinstance(leg, dict)] or [legs]
    for leg in legs[:MAX_LEGS] if isinstance(legs, list) else []:
        if isinstance(leg, dict) and str(leg.get("sipStatus") or leg.get("sip_status") or "").strip() == "200":
            return True
    return False


_PENDING: set[asyncio.Future[Any]] = set()


def _background(work: Any) -> None:
    """Runs a small bookkeeping job without making the call wait for it; the task is kept until it ends."""
    task = asyncio.ensure_future(work)
    _PENDING.add(task)
    task.add_done_callback(_PENDING.discard)


def _audio_refused(service: InboundService, number: Any) -> None:
    """Audio that is not A-law on a line: the number stops taking calls and the team is told (the line's own state in the database; never fails the refusal)."""
    mark = getattr(getattr(service, "store", None), "number_audio_refused", None)
    line = normalise_line(number)
    if mark is None or line is None:
        return
    try:
        mark(line)
    except Exception as exc:  # noqa: BLE001
        log.warning("number_audio_refused failed %s", exc.__class__.__name__)


def _activate_numbers(service: InboundService, *numbers: Any) -> None:
    """Records, once, that a working leg used each of these numbers (the database ignores the ones that are not a line of ours or are already proven). Never fails a call or a webhook."""
    store = getattr(service, "store", None)
    mark = getattr(store, "number_activated", None)
    if mark is None:
        return
    for raw in {normalise_line(n) for n in numbers if n}:
        if raw is None:
            continue
        try:
            mark(raw)
        except Exception as exc:  # noqa: BLE001 - a bookkeeping write never touches a call
            log.warning("number_activation failed %s", exc.__class__.__name__)


@router.post("/webhook/{token}")
async def webhook(request: Request, token: str) -> JSONResponse:
    """VoiceLink's call events (call.initiated / answered / ended / failed / completed; they sign nothing, so the secret token in the address is the credential). A call WE placed carries our row in `customParameters`:
    `initiated` records VoiceLink's call id on it, the end events close it when nobody answered, our socket never took it or the carrier refused it (`closing_word`). An answered call is finished by its own call session, never from here."""
    service = _service(request.app)
    config = getattr(service, "voicelink", None) if service is not None else None
    if service is None or config is None or not config.accepts(token):
        raise not_found()
    raw = await request.body()
    if len(raw) > MAX_WEBHOOK_BYTES:
        return JSONResponse({"ok": False}, status_code=413)
    try:
        body = json.loads(raw)
    except ValueError:
        return JSONResponse({"ok": False}, status_code=400)
    if not isinstance(body, dict):
        return JSONResponse({"ok": False}, status_code=400)
    log.info("voicelink_webhook_shape keys=%s", _shape(body))   # field NAMES only (28 Nov 2026: the first real webhook read empty with the documented names), never a value
    event = str(_pick(body, "event", "event_type", "type") or "")[:30]
    call_id = str(_pick(body, "callId", "call_id", "unique_id", "uuid") or "")[:100]
    custom = _custom(_pick(body, "customParameters", "custom_parameters"))
    row, tenant = _uuid(custom.get("call")), _uuid(custom.get("tenant"))
    status = _status_word(_pick(body, "callStatus", "call_status", "status"))   # call.ended says `status`, call.completed also `callStatus` (seen 1 Dec 2026)
    kind = str(_pick(body, "direction", "call_type") or "")
    direction = "inbound" if kind.upper() in ("INBOUND", "VL-IN") else "outbound" if kind.upper() in ("OUTBOUND", "VL-OUT") else kind[:10].lower()
    seconds = str(_pick(body, "duration", "call_duration", "talk_duration") or "")[:8]
    key = config.fingerprint_key()
    log.info("voicelink_webhook event=%s call_fp=%s direction=%s status=%s duration=%s ours=%s", _log_safe(event), inbound.fingerprint(key, call_id), _log_safe(direction), _log_safe(status), _log_safe(seconds), row is not None and tenant is not None)
    if event in END_EVENTS:
        _log_how_it_ended(event, body)
    if working_leg(event, body):
        await asyncio.to_thread(_activate_numbers, service, _pick(body, "from", "from_number", "caller"), _pick(body, "to", "to_number", "callee"))
    if row is not None and tenant is not None:
        if event == "call.initiated":
            await asyncio.to_thread(_mark_ringing, service, tenant, row, call_id)
        elif (word := closing_word(event, body, status)) is not None:
            ended = await asyncio.to_thread(_finish_unanswered, service, tenant, row, word)
            if ended:
                log.info("voicelink_outbound ended call_fp=%s state=%s cause=%s", str(row)[:8], ended, _one_line(_end_value(_pick(body, "hangupCause", "hangup_cause"))))
    return JSONResponse({"ok": True})


def _log_safe(value: str) -> str:
    """A value from the carrier's request, made safe for one log line: no line breaks, only letters, digits and a few signs, at most 40 characters."""
    return re.sub(r"[^A-Za-z0-9_.:-]", "", value.replace("\r", "").replace("\n", ""))[:40]


def _end_value(value: Any) -> str:
    """One of END_FIELDS, safe to log: no phone number (7 or more digits, however spaced), no address, nothing shaped like a token; at most 60 characters of letters, digits and a few signs."""
    if value is None or value == "":
        return "-"
    if isinstance(value, int | float):
        return str(round(value, 2)) if abs(value) < 1_000_000 else "NUM"
    if not isinstance(value, str):
        return "OTHER"
    text = value[:200]
    if "://" in text or "@" in text or "www." in text.lower():
        return "HIDDEN"
    text = re.sub(r"[A-Za-z0-9_+=-]+", lambda m: ("LONG" if len(m.group()) >= 20 else m.group()) if any(c.isdigit() for c in m.group()) else m.group(), text)   # each run of word signs once (linear): a run with a digit in it is shortened to LONG when 20 or more
    text = re.sub(r"\+?\d(?:[\s().:_-]{0,6}\d){6,}", "NUM", text)   # at most 6 signs between two digits: bounded work on the 200 characters, and nobody spaces a number wider
    return re.sub(r"[^A-Za-z0-9_.:-]", "", re.sub(r"\s+", "_", text.strip()))[:60] or "-"


def _clock_time(value: Any) -> str:
    """A leg's time as the time of day only, and only for what is clearly a time: a written date and time, or an epoch number of 2023 to 2036 in seconds or milliseconds (no Indian number falls in either range)."""
    if value is None or value == "":
        return "-"
    if isinstance(value, str):
        found = re.fullmatch(r"\d{4}-\d\d-\d\d[ T](\d\d:\d\d:\d\d(?:\.\d{1,6})?)(?:Z|[+-]\d\d:?\d\d)?", value.strip())
        if found:
            return found.group(1)
    with suppress(ValueError, TypeError, OverflowError):
        number = float(value)
        seconds = number / 1000 if 1.7e12 <= number <= 2.1e12 else number
        if 1.7e9 <= seconds <= 2.1e9:
            return datetime.fromtimestamp(seconds, UTC).strftime("%H:%M:%S.%f")[:12] + "Z"
    return "OTHER"


def _one_line(text: str) -> str:
    """A log argument with no line break in it (a carrier's text must never start a line of its own in the log)."""
    return text.replace("\r", "").replace("\n", "")


def _end_words(source: Any) -> str:
    return " ".join(f"{name}={_end_value(source(name))}" for name in END_FIELDS)


def _log_how_it_ended(event: str, body: dict[str, Any]) -> None:
    """Why the carrier says the call ended: one line for the call and one for each leg (field NAMES of the leg, then the same few values). Logging only: it decides nothing and never fails the webhook."""
    try:
        log.info("voicelink_call_end event=%s %s", _one_line(event), _one_line(_end_words(lambda name: _pick(body, name))))
        legs = _pick(body, "legs")
        if isinstance(legs, dict):   # one leg as an object, or several under keys of their own (the keys are not logged: they could be numbers)
            nested = [leg for leg in legs.values() if isinstance(leg, dict)]
            legs = nested or [legs]
        for n, leg in enumerate(legs[:MAX_LEGS] if isinstance(legs, list) else []):
            if isinstance(leg, dict):
                names = re.sub(r"\d{7,}", "NUM", _shape(leg))[:300]
                times = " ".join(f"{name}={_clock_time(leg.get(name))}" for name in LEG_TIMES)
                log.info("voicelink_call_leg event=%s n=%d fields=%s %s type=%s %s", _one_line(event), n, _one_line(names), _one_line(_end_words(leg.get)), _one_line(_end_value(leg.get("legType"))), _one_line(times))
    except Exception as exc:  # noqa: BLE001 - a diagnosis line only
        log.warning("voicelink_call_end unread %s", exc.__class__.__name__)


def _shape(body: dict[str, Any], depth: int = 0) -> str:
    """The names of a webhook's fields, one level of nesting deep, as `a,b,c{x,y}`: no value is ever read into the log."""
    parts: list[str] = []
    for key in sorted(body)[:30]:
        name = "".join(ch for ch in str(key)[:40] if ch.isalnum() or ch in "_-.")
        child = body[key]
        parts.append(f"{name}{{{_shape(child, depth + 1)}}}" if isinstance(child, dict) and depth == 0 else name)
    return ",".join(parts)


@router.post("/inbound_call/{token}")
async def inbound_call(request: Request, token: str) -> JSONResponse:
    """VoiceLink's DYNAMIC inbound routing (their "Dynamic WebSocket & Webhook for Incoming Call"): asked once per call, we answer where to stream and where to report. The static bot address works without this;
    this is for a number that VoiceLink is told to ask us. The answer is the same two addresses, both carrying the secret token."""
    service = _service(request.app)
    config = getattr(service, "voicelink", None) if service is not None else None
    if service is None or config is None or not config.accepts(token) or not config.public_base:
        raise not_found()
    try:
        body = json.loads(await request.body())
    except ValueError:
        body = {}
    call_id = str(body.get("callId") or "")[:100] if isinstance(body, dict) else ""
    base = config.public_base.rstrip("/")
    ws_base = base.replace("https://", "wss://", 1).replace("http://", "ws://", 1)
    log.info("voicelink_inbound_call call_fp=%s", inbound.fingerprint(config.fingerprint_key(), call_id))
    return JSONResponse({"ws_url": f"{ws_base}/v1/telephony/voicelink/ws/{token}?call_id={call_id}", "webhook_url": f"{base}/v1/telephony/voicelink/webhook/{token}"})


async def _say_closed(service: InboundService, bv: Any, live: Any, line: Any, start: Any) -> None:
    """A paused business: one polite sentence in its own voice before the call ends (closed_line.py). Never fails the refusal."""
    number = normalise_line(start.to_number)
    if number is None or not closed_line.CAP.take(number, live.count() if live is not None else 0, service.gate_settings.max_concurrent):
        return log.info("closed_line said=no why=cap")
    try:
        found = await inbound.find_line_quick(service.store.line_find, number) or {}
        shop = str(found.get("business") or "").strip() or service.business
        prepared = await asyncio.wait_for(_prepare_for(service, bv, uuid.UUID(str(found["tenant_id"])), business=shop, line=number), closed_line.VOICE_WAIT_S)
        language = prepared.language or service.language
        said = await closed_line.say(line, prepared.parts.tts, closed_line.sentence(language, shop), language, service.budget)
        log.info("closed_line said=%s language=%s", "yes" if said else "no", language)
    except Exception as exc:  # noqa: BLE001 - only the class is logged
        log.warning("closed_line failed %s", exc.__class__.__name__)
    finally:
        closed_line.CAP.give_back()


async def _refuse(wire: Any, line: Any, reason: str) -> None:
    log.info("voicelink_inbound refused=%s", reason)
    with suppress(Exception):
        await line.hang_up("stopped")
    await _close(wire)


__all__ = ["router", "handle", "admit", "VoicelinkConfig"]
