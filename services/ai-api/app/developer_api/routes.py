"""The developer API over HTTP (ADR 0121; docs/contracts/developer-api.md), part D1. Test keys always; live keys (sk_live_) only with DEVELOPER_LIVE=on AND the database switch AND the workspace's live access.

  Settings -> Developers (a signed-in Owner or Admin; the second factor for changes):
  GET  /v1/tenants/{tenant_id}/developer/keys                    the keys (never the secret or its hash)
  POST /v1/tenants/{tenant_id}/developer/keys                    {name, scopes, ip_allow?, mode?} -> 201 {key, secret}: the secret is shown THIS ONCE
  POST /v1/tenants/{tenant_id}/developer/keys/{key_id}/rotate    -> {key, secret}: the old secret stops at once
  POST /v1/tenants/{tenant_id}/developer/keys/{key_id}/revoke    -> {key}
  GET  /v1/tenants/{tenant_id}/developer/usage                   requests and leads, today and this month
  GET  /v1/tenants/{tenant_id}/developer/live                    the workspace's live access: status, what is still needed (Owner or Admin)
  POST /v1/tenants/{tenant_id}/developer/live/enable             Owner, second factor: {contract_version, a2p_declared_on, a2p_operator, hours_end, promises: {the seven: true}}
  POST /v1/tenants/{tenant_id}/developer/live/disable            Owner or Admin, second factor: every live key is revoked

  The program (`Authorization: Bearer sk_test_...`; the workspace comes from the key):
  POST /api/v1/leads            leads:write   Idempotency-Key required; the lead goes to the workspace's SANDBOX
  GET  /api/v1/leads/{lead_id}  leads:read
  GET  /api/v1/leads            leads:read    ?updated_since=&limit=&after=
  GET  /api/v1/usage            usage:read
  (part D2, the rest of v1: GET /me, calls, campaigns and the activity log, are in app/developer_api/v1.py)
  GET  /v1/tenants/{tenant_id}/developer/activity   the API activity log (30 days; route, status, latency, key; no bodies)

The key is never logged, stored, echoed or put in an error. Off unless DEVELOPER_API=test (then every route answers 404).
NOTE: no `from __future__ import annotations` here (FastAPI reads the endpoint signatures at registration)."""

# ruff: noqa: E501

import asyncio
import base64
import binascii
import ipaddress
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Body, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    field_validator,
)

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.crm.repository import InvalidValueError
from app.developer_api import keys as K
from app.developer_api.activity import ActivityRoute
from app.developer_api.live import LiveLeadIn, number_hash, sensitive_fields
from app.developer_api.repository import (
    LiveNoOwnNumber,
    LiveNotAvailable,
    LiveNotVerified,
    LivePromiseMissing,
    LiveSuspended,
)
from app.errors import ApiError, not_found
from app.tenancy.models import Role
from app.tenancy.repository import Forbidden, UpstreamError

logger = logging.getLogger("app.developer_api")

router = APIRouter(prefix="/v1/tenants/{tenant_id}/developer", tags=["developer"])
api_router = APIRouter(prefix="/api/v1", tags=["developer-api"], route_class=ActivityRoute)
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Manager = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
MODE = {"Stack19-Mode": "test"}
LIMIT = 60
Text = Annotated[str, StringConstraints(strip_whitespace=True)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class KeyCreateIn(_Strict):
    name: Annotated[Text, StringConstraints(min_length=1, max_length=60)]
    scopes: Annotated[list[Literal["leads:write", "leads:read", "calls:read", "calls:write", "campaigns:write", "campaigns:read", "webhooks", "usage:read"]], Field(min_length=1, max_length=8)]
    ip_allow: Annotated[list[Annotated[str, StringConstraints(max_length=50)]], Field(max_length=10)] = []
    mode: Literal["test", "live"] = "test"


# The version of the live-access contract an Owner accepts NOW (the text the lawyer settles; bump it when that text changes). GET /live always carries it as `current_contract_version`, so the screen can send it with enable.
LIVE_CONTRACT_VERSION = "2026-12-05"
PROMISES = ("authorised", "contract_read", "leads_asked", "operator_told", "no_bad_data", "keys_secret", "hours_and_stop")


class LiveEnableIn(_Strict):
    contract_version: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._-]{1,40}$")]
    a2p_declared_on: date
    a2p_operator: Annotated[Text, StringConstraints(min_length=2, max_length=80)]
    hours_end: time
    promises: dict[str, bool]

    @field_validator("promises")
    @classmethod
    def _known_promises(cls, value: dict[str, bool]) -> dict[str, bool]:
        if not set(value) <= set(PROMISES):
            raise ValueError("unknown promise")
        return value

    @field_validator("hours_end")
    @classmethod
    def _hours(cls, value: time) -> time:
        if not time(10, 0) <= value <= time(21, 0):   # the 10:00 to 21:00 floor is the law's; the business may only shorten the day
            raise ValueError("between 10:00 and 21:00")
        return value


class ConsentIn(_Strict):
    given: bool
    text: Annotated[str, StringConstraints(max_length=1000)] | None = None
    at: datetime | None = None


class LeadIn(_Strict):
    model_config = ConfigDict(extra="forbid", strict=True, json_schema_extra={"examples": [{
        "name": "Ravi Kumar", "phone": "+919800000001", "source": "website", "language": "te", "notes": "Wants 40 sarees for a wedding", "custom_fields": {"budget": "50000"},
        "consent": {"given": True, "text": "I agree to be called", "at": "2026-11-24T10:00:00Z"}}]})
    name: Annotated[Text, StringConstraints(min_length=1, max_length=120)]
    phone: Annotated[str, StringConstraints(pattern=r"^\+91[6-9][0-9]{9}$")] | None = None
    email: Annotated[str, StringConstraints(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")] | None = None
    source: Annotated[Text, StringConstraints(min_length=1, max_length=40)] | None = None
    language: Literal["en", "te", "hi", "kn", "ta", "ml", "mr"] | None = None
    notes: Annotated[str, StringConstraints(max_length=2000)] | None = None
    custom_fields: Annotated[dict[Annotated[str, StringConstraints(min_length=1, max_length=40)], Annotated[str, StringConstraints(max_length=500)]], Field(max_length=20)] = {}
    consent: ConsentIn


def _service(runtime: Runtime) -> Any:
    repo = getattr(runtime, "developer_api", None)
    if repo is None:   # DEVELOPER_API=off: as if it were not there
        raise not_found()
    return repo


def _ips(raw: list[str]) -> list[str]:
    out: list[str] = []
    for item in raw:
        try:
            net = ipaddress.ip_network(item.strip(), strict=False)
        except ValueError:
            raise ApiError(422, "invalid_ip", "Each allowed address must be an IP address or a range like 203.0.113.0/24.") from None
        out.append(str(net.network_address) if net.num_addresses == 1 else str(net))
    return out


# ============================================================================ Settings -> Developers
@router.get("/keys")
def list_keys(ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    return {"items": _service(runtime).repo.keys_list(ctx.principal.token, ctx.tenant.id)}


@router.post("/keys", status_code=201)
def create_key(body: KeyCreateIn, ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    service = _service(runtime)
    if body.mode == "live":
        if not service.live:
            raise _live_off()
        if not set(body.scopes) <= set(K.LIVE_SCOPES):
            raise ApiError(422, "live_scope_not_allowed", "A live key can read and add leads, read calls and read usage. It can never place a call or start a campaign.", extra={"allowed": list(K.LIVE_SCOPES)})
    new = K.new_key(body.mode)
    try:
        key = service.repo.key_create(ctx.principal.token, ctx.tenant.id, body.name, sorted(set(body.scopes)), _ips(body.ip_allow), new.hash, new.prefix, new.last4) if body.mode == "test" else service.repo.key_create(ctx.principal.token, ctx.tenant.id, body.name, sorted(set(body.scopes)), _ips(body.ip_allow), new.hash, new.prefix, new.last4, "live")
    except LiveNotAvailable:
        raise _live_off() from None
    if key is None:
        raise ApiError(409, "too_many_keys", "This workspace already has 10 active keys. Revoke one first.")
    return {"key": key, "secret": new.secret}


# ============================================================================ live access (Owner or Admin)
def _live_off() -> ApiError:
    return ApiError(422, "live_not_available", "Live keys are not available. Test keys work with simulated calls.")


def _live(runtime: Runtime) -> Any:
    service = _service(runtime)
    if not service.live:
        raise _live_off()
    return service


@router.get("/live")
def live_get(ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    service = _service(runtime)
    if not service.live:
        return {"status": "off", "available": False, "current_contract_version": LIVE_CONTRACT_VERSION, "promise_ids": list(PROMISES)}
    return {**service.repo.live_get(ctx.principal.token, ctx.tenant.id), "current_contract_version": LIVE_CONTRACT_VERSION, "promise_ids": list(PROMISES)}


@router.post("/live/enable")
def live_enable(body: LiveEnableIn, ctx: Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER))], runtime: RuntimeDep) -> dict[str, Any]:
    service = _live(runtime)
    missing = [k for k in PROMISES if body.promises.get(k) is not True]
    if missing:
        raise ApiError(422, "live_promise_missing", "Every promise must be ticked, each one on its own.", extra={"missing": missing})
    try:
        return dict(service.repo.live_enable(ctx.principal.token, ctx.tenant.id, body.contract_version, body.a2p_declared_on.isoformat(), body.a2p_operator, body.hours_end.strftime("%H:%M"), {k: True for k in PROMISES}))
    except LiveNotAvailable:
        raise _live_off() from None
    except LivePromiseMissing:
        raise ApiError(422, "live_promise_missing", "Every promise must be ticked, each one on its own.") from None
    except LiveNotVerified:
        raise ApiError(409, "live_not_verified", "We have not finished checking this business yet. We will tell you when live access can be switched on.") from None
    except LiveSuspended:
        raise ApiError(409, "live_suspended", "Live access was paused because of unusual traffic. Contact us to switch it on again.") from None
    except LiveNoOwnNumber:
        raise ApiError(409, "no_own_number", "Live access needs a calling number of your own. Add one first.") from None
    except InvalidValueError:
        raise ApiError(422, "invalid_live_access", "Some details are not valid: the operator's name, the date or the closing time (between 10:00 and 21:00).") from None


@router.post("/live/disable")
def live_disable(ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    return dict(_live(runtime).repo.live_disable(ctx.principal.token, ctx.tenant.id))


def _key_id(raw: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except ValueError:
        raise not_found() from None


@router.post("/keys/{key_id}/rotate")
def rotate_key(key_id: str, ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    new = K.new_key()
    key = _service(runtime).repo.key_rotate(ctx.principal.token, ctx.tenant.id, _key_id(key_id), new.hash, new.prefix, new.last4)
    if key is None:
        raise not_found()
    return {"key": key, "secret": new.secret}


@router.post("/keys/{key_id}/revoke")
def revoke_key(key_id: str, ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    key = _service(runtime).repo.key_revoke(ctx.principal.token, ctx.tenant.id, _key_id(key_id))
    if key is None:
        raise not_found()
    return {"key": key}


@router.get("/activity")
def activity(ctx: Manager, runtime: RuntimeDep, key_id: uuid.UUID | None = None, limit: Annotated[int, Query(ge=1, le=100)] = 50, before: Annotated[str | None, Query(max_length=200)] = None) -> dict[str, Any]:
    before_at, before_id = _cursor(before)
    rows = _service(runtime).repo.activity_for_settings(ctx.principal.token, ctx.tenant.id, key_id, before_at, before_id, limit + 1)
    return {"items": rows[:limit], "next_before": next_cursor(rows, limit, "at")}


@router.get("/usage")
def usage(ctx: Manager, runtime: RuntimeDep) -> dict[str, Any]:
    return dict(_service(runtime).repo.usage(ctx.principal.token, ctx.tenant.id))


# ============================================================================ the program's API
@dataclass(frozen=True)
class Caller:
    key_hash: str
    tenant_id: uuid.UUID
    key_id: uuid.UUID
    worker: str
    mode: str = "test"


def _refused(status: int, code: str, message: str, extra_headers: dict[str, str] | None = None, retry_after: int | None = None) -> ApiError:
    return ApiError(status, code, message, headers={**MODE, **(extra_headers or {})}, retry_after=retry_after)


def _authorize(request: Request, response: Response, runtime: Runtime, scope: str | None) -> Caller:
    service = _service(runtime)
    secret = K.bearer(request.headers.get("authorization"))
    if secret is None:
        raise _refused(401, "invalid_key", "Send a valid key: Authorization: Bearer sk_test_... (or sk_live_...)", {"WWW-Authenticate": "Bearer"})
    if K.mode_of(secret) == "live":
        request.state.stack19_mode = "live"
        if not service.live:   # the kill switch: nothing live is looked up, counted or answered
            raise ApiError(422, "live_not_available", "Live keys are not available.", headers={"Stack19-Mode": "live"})
    try:
        worker = service.worker()
    except Exception:   # noqa: BLE001 - the worker account could not sign in: unavailable, said plainly
        raise _refused(503, "developer_api_unavailable", "The API is not available right now. Try again in a minute.", retry_after=30) from None
    hashed = K.key_hash(secret)
    got = service.repo.auth(worker, hashed, scope, service.client_ip(request))
    if not got.get("ok"):
        code = str(got.get("code") or "invalid_key")
        if code == "rate_limited":
            raise _refused(429, "rate_limited", f"More than {LIMIT} requests a minute with this key. Wait and try again.", {"X-RateLimit-Limit": str(LIMIT), "X-RateLimit-Remaining": "0"},
                           retry_after=int(got.get("retry_after") or 60))
        if code == "live_not_available":
            raise ApiError(422, "live_not_available", "Live keys are not available for this workspace.", headers={"Stack19-Mode": "live"})
        if code == "live_suspended":
            raise ApiError(403, "live_suspended", "Live access for this workspace is paused. Contact the business that gave you this key.", headers={"Stack19-Mode": "live"})
        if code == "missing_scope":
            raise _refused(403, "missing_scope", f"This key does not have the {scope} scope.")
        if code == "ip_not_allowed":
            raise _refused(403, "ip_not_allowed", "This key may not be used from this address.")
        raise _refused(401, "invalid_key", "This key is not valid (unknown, rotated or revoked).", {"WWW-Authenticate": "Bearer"})
    mode = "live" if got.get("mode") == "live" else "test"
    request.state.stack19_mode = mode
    response.headers.update({"Stack19-Mode": mode, "X-RateLimit-Limit": str(LIMIT), "X-RateLimit-Remaining": str(int(got.get("remaining") or 0))})
    return Caller(key_hash=hashed, tenant_id=uuid.UUID(str(got["tenant_id"])), key_id=uuid.UUID(str(got["key_id"])), worker=worker, mode=mode)


def _lead_out(lead: dict[str, Any], duplicate: bool = False) -> dict[str, Any]:
    return {**lead, "duplicate": duplicate}


@api_router.post("/leads", status_code=201, operation_id="createLead", summary="Create a lead (idempotent)")
async def create_lead(request: Request, response: Response, runtime: RuntimeDep, body: Annotated[dict[str, Any], Body()],
                      idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None) -> Any:
    caller = await asyncio.to_thread(_authorize, request, response, runtime, "leads:write")
    if caller.mode == "live":   # the live intake is its own function in the database (migration 997820): a live key never reaches the sandbox
        return await _live_lead(response, runtime, caller, body, idempotency_key)
    idem = (idempotency_key or "").strip()
    if not 1 <= len(idem) <= 100 or not idem.isprintable():
        raise _refused(400, "idempotency_key_required", "Send an Idempotency-Key header (1 to 100 characters), the same one when you retry.")
    status, lead = await _test_item(runtime, caller, body, idem)
    headers = {k: v for k, v in response.headers.items() if k.lower().startswith(("x-ratelimit", "stack19"))}
    if status == "replayed":
        return JSONResponse(_lead_out(lead or {}), status_code=200, headers={**headers, "Idempotent-Replayed": "true"})
    if status == "duplicate":
        return JSONResponse(_lead_out(lead or {}, duplicate=True), status_code=200, headers=headers)
    return JSONResponse(_lead_out(lead or {}), status_code=201, headers=headers)


async def _test_item(runtime: Runtime, caller: Caller, body: dict[str, Any], idem: str) -> tuple[str, dict[str, Any] | None]:
    """One lead into the SANDBOX (a test key). (created | replayed | duplicate, the lead) or an ApiError. Shared by POST /leads and POST /leads/bulk."""
    try:
        lead = LeadIn.model_validate(body)
    except ValidationError as exc:
        fields = sorted({".".join(str(p) for p in e["loc"]) for e in exc.errors()})[:10]
        raise ApiError(422, "invalid_lead", "Some fields are missing or not valid: " + ", ".join(fields) + ".", headers=MODE, extra={"fields": fields}) from None
    if not lead.phone and not lead.email:
        raise ApiError(422, "invalid_lead", "Send a phone number or an e-mail address.", headers=MODE, extra={"fields": ["phone", "email"]})
    if not lead.consent.given:
        raise ApiError(422, "consent_required", "The lead must have agreed to be contacted (consent.given = true). We don't call or message without consent.", headers=MODE)
    data = lead.model_dump(mode="json")
    step = K.first_step(lead.phone, datetime.now(UTC))
    service = _service(runtime)
    try:
        got = await asyncio.to_thread(service.repo.lead_create, caller.worker, caller.key_hash, idem, K.body_sha(data), {**data, **step})
    except Forbidden:
        raise _refused(401, "invalid_key", "This key is not valid (unknown, rotated or revoked).", {"WWW-Authenticate": "Bearer"}) from None
    except InvalidValueError:
        raise ApiError(422, "invalid_lead", "Some fields are not valid.", headers=MODE) from None
    status = got.get("status")
    if status == "conflict":
        raise _refused(409, "idempotency_conflict", "This Idempotency-Key was used with a different body. Use a new key for a new lead.")
    if status in ("replayed", "duplicate"):
        return str(status), got["lead"]
    return "created", got["lead"]


async def _live_log(service: Any, caller: Caller, action: str, gate: str, lead: LiveLeadIn | None, bulk: bool = False) -> None:
    """The processing log of live keys: what happened, never the lead's data (a keyed hash of the number, the consent text version). It is a side note: a failure never changes the answer.
    A refusal inside a bulk request is logged with a `bulk_` word (the database does not count those towards the 30-a-minute suspension: a bad batch is one mistake)."""
    if bulk and action == "lead_refused":
        gate = ("bulk_" + gate)[:40]
    try:
        await asyncio.to_thread(service.repo.live_log_add, caller.worker, caller.key_hash, action, gate, lead.consent.text_version if lead and lead.consent else None, number_hash(service.hash_key, lead.phone if lead else None))
    except Exception:   # noqa: BLE001
        logger.warning("live developer log not written")


async def _live_lead(response: Response, runtime: Runtime, caller: Caller, body: dict[str, Any], idempotency_key: str | None) -> Any:
    live_mode = {"Stack19-Mode": "live"}
    idem = (idempotency_key or "").strip()
    if not 1 <= len(idem) <= 100 or not idem.isprintable():
        raise ApiError(400, "idempotency_key_required", "Send an Idempotency-Key header (1 to 100 characters), the same one when you retry.", headers=live_mode)
    status, out = await _live_item(runtime, caller, body, idem)
    headers = {k: v for k, v in response.headers.items() if k.lower().startswith(("x-ratelimit", "stack19"))}
    if status == "duplicate" and out is None:   # a double submit whose lead could not be shown: stored once, said plainly
        return JSONResponse({"duplicate": True, "mode": "live"}, status_code=200, headers=headers)
    if status == "replayed":
        return JSONResponse(_lead_out(out or {}), status_code=200, headers={**headers, "Idempotent-Replayed": "true"})
    if status == "duplicate":
        return JSONResponse(_lead_out(out or {}, duplicate=True), status_code=200, headers=headers)
    return JSONResponse(_lead_out(out or {}), status_code=201, headers=headers)


async def _live_item(runtime: Runtime, caller: Caller, body: dict[str, Any], idem: str, bulk: bool = False) -> tuple[str, dict[str, Any] | None]:
    """One REAL lead through the live intake. (created | replayed | duplicate, the lead or None) or an ApiError. Shared by POST /leads and POST /leads/bulk (bulk: refusals are logged with a `bulk_` word)."""
    live_mode = {"Stack19-Mode": "live"}
    service = _service(runtime)
    banned = sensitive_fields(body)
    if banned:
        await _live_log(service, caller, "lead_refused", "sensitive_field", None, bulk)
        raise ApiError(422, "sensitive_field_refused", "We do not accept health details, ID or card numbers, dates of birth or children's details. Remove: " + ", ".join(banned) + ".", headers=live_mode, extra={"fields": banned})
    try:
        lead = LiveLeadIn.model_validate(body)
    except ValidationError as exc:
        fields = sorted({".".join(str(p) for p in e["loc"]) for e in exc.errors()})[:10]
        await _live_log(service, caller, "lead_refused", "invalid", None, bulk)
        raise ApiError(422, "invalid_lead", "Some fields are missing or not valid: " + ", ".join(fields or ["phone", "email"]) + ".", headers=live_mode, extra={"fields": fields or ["phone", "email"]}) from None
    data = lead.model_dump(mode="json", exclude_none=True)
    # the person's do-not-contact keys travel with the lead (migration 997875): a listed number is stored nowhere. They are computed HERE, after the strict model (a client cannot send its own), and are not part of the
    # idempotency body. Without the key ring we cannot honour the list, so nothing is taken.
    ring = runtime.key_ring
    if ring is None:
        raise ApiError(503, "live_leads_unavailable", "Adding leads with a live key is not available right now. Try again in a minute.", headers=live_mode, retry_after=60)
    keys, also = ring.keys_of(lead.email, lead.phone)
    try:
        got = await asyncio.to_thread(service.repo.live_lead_create, caller.worker, caller.key_hash, idem, K.body_sha(data), {**data, "keys": keys, "also": also} if ring.has_keys(keys) else data)
    except Forbidden:
        raise ApiError(401, "invalid_key", "This key is not valid (unknown, rotated or revoked).", headers={**live_mode, "WWW-Authenticate": "Bearer"}) from None
    except UpstreamError:   # the data layer is unreachable: nothing was stored, so a retry with the same Idempotency-Key is safe
        raise ApiError(503, "live_leads_unavailable", "Adding leads with a live key is not available right now. Try again in a minute.", headers=live_mode, retry_after=60) from None
    except InvalidValueError:
        await _live_log(service, caller, "lead_refused", "invalid", lead, bulk)
        raise ApiError(422, "invalid_lead", "Some fields are not valid: check the times (not in the future) and the consent details.", headers=live_mode) from None
    status = got.get("status")
    if status == "not_available":
        raise ApiError(422, "live_not_available", "Live keys are not available for this workspace.", headers=live_mode)
    if status == "conflict":
        raise ApiError(409, "idempotency_conflict", "This Idempotency-Key was used with a different body. Use a new key for a new lead.", headers=live_mode)
    if status == "blocked" and got.get("reason") == "opted_out":
        await _live_log(service, caller, "lead_not_callable", "do_not_contact", lead)
        raise ApiError(409, "do_not_contact", "This person asked this business not to contact them. The lead was not stored.", headers=live_mode)
    if status == "blocked":
        await _live_log(service, caller, "lead_refused", "workspace_not_ready", lead, bulk)
        raise ApiError(409, "workspace_not_ready", "This workspace cannot take real leads yet.", headers=live_mode)
    if status == "duplicate" and not got.get("lead"):
        return "duplicate", None
    if status == "invalid" or not got.get("lead"):
        await _live_log(service, caller, "lead_refused", "invalid", lead, bulk)
        raise ApiError(422, "invalid_lead", "This lead could not be stored: check the phone number or e-mail address.", headers=live_mode)
    out = got["lead"]
    if status == "replayed":
        return "replayed", out
    await _live_log(service, caller, "lead_received" if out.get("callable") else "lead_not_callable", str(out.get("callable_reason") or "ok"), lead)
    return ("duplicate" if status == "duplicate" else "created"), out


# ---------------------------------------------------------------------------------------------------------------- bulk
BULK_MAX = 100
BULK_REF_MAX = 90   # "bulk:" + the reference must fit the 100 characters of an idempotency key


class BulkIn(BaseModel):
    model_config = ConfigDict(extra="forbid", json_schema_extra={"examples": [{"leads": [{"source_ref": "a-1", "name": "Ravi Kumar", "phone": "+919800000001", "consent": {"given": True, "text": "I agree to be called"}}]}]})
    leads: Annotated[list[dict[str, Any]], Field(min_length=1, max_length=BULK_MAX)]


def _item_error(exc: ApiError) -> dict[str, Any]:
    extra = getattr(exc, "extra", None) or {}
    out: dict[str, Any] = {"code": exc.code, "message": exc.message}
    if exc.code == "idempotency_conflict":
        out["message"] = "This source_ref was used before with different lead details. Use a new source_ref for a new lead."
    if isinstance(extra, dict) and extra.get("fields"):
        out["fields"] = list(extra["fields"])
    return out


@api_router.post("/leads/bulk", operation_id="createLeadsBulk", summary="Create up to 100 leads in one request (each idempotent by its source_ref)")
async def create_leads_bulk(request: Request, response: Response, runtime: RuntimeDep, body: BulkIn) -> Any:
    """Up to 100 leads. Every item is stored (or refused) exactly as `POST /leads` would, with the idempotency key `bulk:<source_ref>`: send the same batch again and what is stored comes back `replayed`.
    The budget (items a minute, per key) is taken for the WHOLE batch before anything is stored: 429 with Retry-After and nothing stored, or 422 bulk_too_large when the batch can never fit."""
    caller = await asyncio.to_thread(_authorize, request, response, runtime, "leads:write")
    service = _service(runtime)
    mode_header = {"Stack19-Mode": caller.mode}
    reserved = await asyncio.to_thread(service.repo.bulk_reserve, caller.worker, caller.key_hash, len(body.leads))
    if not reserved.get("ok"):
        code = str(reserved.get("code") or "invalid_key")
        if code == "rate_limited":
            raise ApiError(429, "rate_limited", "More leads a minute than this key may send in bulk. Wait and send the same batch again.", headers=mode_header, retry_after=int(reserved.get("retry_after") or 60))
        if code == "bulk_too_large":
            raise ApiError(422, "bulk_too_large", "A bulk request holds 1 to 100 leads, and no more than this key may send in a minute.", headers=mode_header, extra={"limit": int(reserved.get("limit") or BULK_MAX)})
        if code == "live_suspended":
            raise ApiError(403, "live_suspended", "Live access for this workspace is paused. Contact the business that gave you this key.", headers=mode_header)
        if code in ("live_not_available", "live_not_enabled"):
            raise ApiError(422, "live_not_available", "Live keys are not available for this workspace.", headers=mode_header)
        raise ApiError(401, "invalid_key", "This key is not valid (unknown, rotated or revoked).", headers={**mode_header, "WWW-Authenticate": "Bearer"})
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, item in enumerate(body.leads):
        ref = item.get("source_ref")
        row: dict[str, Any] = {"index": index, "source_ref": ref if isinstance(ref, str) else None, "status": "refused", "lead": None, "error": None}
        if not isinstance(ref, str) or not 1 <= len(ref) <= BULK_REF_MAX or not ref.isprintable():
            row["error"] = {"code": "invalid_lead", "message": f"Every lead needs a source_ref of 1 to {BULK_REF_MAX} characters: it is the key that makes a resend safe.", "fields": ["source_ref"]}
        elif ref in seen:
            row["error"] = {"code": "invalid_lead", "message": "This source_ref is used twice in the batch.", "fields": ["source_ref"]}
        else:
            seen.add(ref)
            idem = "bulk:" + ref
            try:
                if caller.mode == "live":
                    status, lead = await _live_item(runtime, caller, item, idem, bulk=True)
                else:
                    status, lead = await _test_item(runtime, caller, {k: v for k, v in item.items() if k != "source_ref"}, idem)   # the sandbox lead has no source_ref of its own: here it is only the batch's key
                row.update(status=status, lead=_lead_out(lead, duplicate=status == "duplicate") if lead else None)
            except ApiError as exc:
                if exc.status_code in (401, 403) or exc.code == "live_not_available":   # the key itself stopped working: the whole request fails
                    raise
                row["error"] = _item_error(exc)
        results.append(row)
    counts = {w: sum(1 for r in results if r["status"] == w) for w in ("created", "replayed", "duplicate", "refused")}
    headers = {k: v for k, v in response.headers.items() if k.lower().startswith(("x-ratelimit", "stack19"))}
    return JSONResponse({"results": results, "counts": counts}, status_code=200, headers=headers)


@api_router.get("/leads/{lead_id}", operation_id="getLead", summary="Get one lead")
async def get_lead(lead_id: str, request: Request, response: Response, runtime: RuntimeDep) -> dict[str, Any]:
    caller = await asyncio.to_thread(_authorize, request, response, runtime, "leads:read")
    try:
        parsed = uuid.UUID(lead_id)
    except ValueError:
        raise not_found() from None
    repo = _service(runtime).repo
    lead = await asyncio.to_thread(repo.live_lead_get if caller.mode == "live" else repo.lead_get, caller.worker, caller.key_hash, parsed)
    if lead is None:
        raise not_found()
    return _lead_out(lead)


def next_cursor(rows: list[dict[str, Any]], limit: int, field: str) -> str | None:
    """The `after` / `before` value for the next page: the last row of this page, when there is another page."""
    if len(rows) <= limit or not rows[:limit]:
        return None
    last = rows[limit - 1]
    return base64.urlsafe_b64encode(f"{last[field]}|{last['id']}".encode()).decode().rstrip("=")


def _cursor(raw: str | None) -> tuple[datetime | None, uuid.UUID | None]:
    if not raw:
        return None, None
    try:
        at, _, ident = base64.urlsafe_b64decode(raw.encode() + b"=" * (-len(raw) % 4)).decode().partition("|")
        return datetime.fromisoformat(at), uuid.UUID(ident)
    except (ValueError, binascii.Error, UnicodeDecodeError):
        raise ApiError(400, "invalid_cursor", "This `after` value is not one we gave you.", headers=MODE) from None


@api_router.get("/leads", operation_id="listLeads", summary="List leads, oldest change first")
async def list_leads(request: Request, response: Response, runtime: RuntimeDep, updated_since: datetime | None = None,
                     limit: Annotated[int, Query(ge=1, le=100)] = 50, after: Annotated[str | None, Query(max_length=200)] = None) -> dict[str, Any]:
    caller = await asyncio.to_thread(_authorize, request, response, runtime, "leads:read")
    after_at, after_id = _cursor(after)
    repo = _service(runtime).repo
    rows = await asyncio.to_thread(repo.live_leads_list if caller.mode == "live" else repo.leads_list, caller.worker, caller.key_hash, updated_since, after_at, after_id, limit + 1)
    page = rows[:limit]
    return {"items": [_lead_out(r) for r in page], "next_after": next_cursor(rows, limit, "updated_at")}


@api_router.get("/usage", operation_id="getUsage", summary="Requests, leads, calls and campaigns today and this month")
async def api_usage(request: Request, response: Response, runtime: RuntimeDep) -> dict[str, Any]:
    caller = await asyncio.to_thread(_authorize, request, response, runtime, "usage:read")
    return dict(await asyncio.to_thread(_service(runtime).repo.api_usage, caller.worker, caller.key_hash))
