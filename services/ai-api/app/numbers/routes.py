# ruff: noqa: E501
"""The number picker (28 Nov 2026; contract: reports/number-picker-contract-note.md). Numbers are shown as +91 XXXXX XXXXX with their type and NEVER a price.
  GET  /v1/tenants/{t}/numbers             the workspace's VoiceLink numbers and any claim in progress (any member)
  GET  /v1/tenants/{t}/numbers/{number_id}/history   one number: when it was bought, its rent and until when it is paid, the calls it handled (any member; counts and dates only)
  GET  /v1/tenants/{t}/numbers/available   numbers for sale: ?type=mobile|landline&prefix=98&page=1 (Owner or Admin); 409 numbers_unavailable with a `reason` when the picker is off for this workspace
  PUT  /v1/tenants/{t}/numbers/stock-alert   {type: "mobile", enabled}: "tell me when mobile numbers are available" (Owner or Admin); GET /numbers carries `stock_alerts: {mobile}`
  POST /v1/tenants/{t}/numbers/claim       {number}: buys it (OUR money), connects it, attaches it with calls OFF (Owner + second factor)
  POST /v1/tenants/{t}/numbers/{id}/renewal   {renew}: stops or keeps the automatic monthly renewal (Owner + second factor; number renewal part 4)
  POST /v1/tenants/{t}/numbers/{id}/renew-now : takes the month now from the credits, a held number works again at once (Owner + second factor)
NOTE: no `from __future__ import annotations` here (request objects are attached at registration time)."""

import logging
import re
import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict

from app.auth.deps import Runtime, TenantContext, get_runtime, require_tenant_role
from app.errors import ApiError
from app.hardening import side_reads
from app.numbers.service import NumberService, PickerBlocked, RenewalRefused, display
from app.tenancy.models import Role

log = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/tenants/{tenant_id}/numbers", tags=["numbers"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
AnyMember = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN, Role.SALES, Role.VIEWER))]
OwnerOrAdmin = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
OwnerStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, strong=True))]
Kind = Literal["mobile", "landline"]
WORDS = {
    "paused": "We cannot add numbers right now.", "not_on_plan": "This workspace has reached its number limit. Tell us if you need more.", "credits_needed": "Add credits to get another number: the first month is taken from your credits now.", "already_has_number": "Your plan includes one number, and you have it.",
    "kyc_required": "Verify your business first to get a number in its name.", "daily_limit": "We cannot add numbers right now, we have told our team.", "wallet_low": "We cannot add numbers right now, we have told our team.", "number_taken": "That number was just taken. Please pick another.", "unavailable": "We cannot add numbers right now.",
}


class NumberOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: uuid.UUID | None = None   # the phone line's own id (an AI employee is given a line by it); none while the number is still getting ready
    number: str
    display: str
    type: str
    state: str | None = None
    monthly_price_paise: int | None = None   # what the number costs a month before GST (Rs 499 = 49900), from the credits
    paid_until: str | None = None   # until when the rent is paid (set by the monthly rent job once NUMBER_RENT is on), else null
    ready_hint: str | None = None   # why a number is not ready yet: activation_pending (bought, the phone network is switching it on), setting_up, we_are_on_it (the team is looking at it)
    renews: bool = True   # false = Stack19 stopped renewing this number (staff console, 18 Dec 2026): it is held at paid_until and not charged again
    label: str | None = None
    takes_real_calls: bool | None = False   # the number is READY for calls: TELEPHONY_MODE=live, its calls on, the business not waiting for KYC (app/numbers/service.real_calls); null = KYC not readable for this role. It does NOT say calls are answered: low credit can still stop answering, which is its own line (GET /billing/balance low/owed); never word it as "calls are answered" (planner, 23 Dec 2026)
    takes_real_calls_reason: Literal["not_live", "kyc_pending", "calls_off"] | None = None   # why not, when takes_real_calls is false
    # (number renewal part 2) only for a number with a monthly rent row: what the web's renewal card reads (lib/phone-picker/renewal.ts)
    lifecycle: Literal["active", "ending", "held"] | None = None
    renewal: Literal["on", "off"] | None = None
    renews_on: str | None = None
    ends_on: str | None = None
    rent_text: str | None = None
    rent_state: Literal["active", "due_soon", "grace", "held", "released"] | None = None   # (number renewal) only with a rent row; `state` stays the calls' state
    release_on: str | None = None


class StockAlertsOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mobile: bool = False


class NumberLimitOut(BaseModel):
    """(number renewal part 2) how many numbers the workspace may hold and whether one more can be added now; only for the Owner or an Admin."""

    model_config = ConfigDict(extra="forbid")
    max_numbers: int
    count: int
    can_add: bool
    reason: str | None = None


class NumbersOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    numbers: list[NumberOut]
    limit: NumberLimitOut | None = None
    stock_alerts: StockAlertsOut | None = None   # null when it cannot be read: the screen then shows no tick
    # audit 22 Dec (item 12), display only (app/pricing/rent_outlook.py): the next rent, when it falls due (India, YYYY-MM-DD) and what the balance lacks for it; null / 0 when no number renews on a known
    # date, the workspace is billing-exempt, or the balance cannot be read
    next_rent_paise: int | None = None
    next_rent_due_on: str | None = None
    rent_shortfall_paise: int = 0
    rent_overdue: bool = False   # the due day is already past (India): grace days or the number is held


class OfferOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    number: str
    display: str
    type: str


class AvailableOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    numbers: list[OfferOut]
    page: int
    more: bool
    reason: Literal["none_in_stock"] | None = None   # an empty first page is the calm normal case ("numbers come and go"), never an error


class ClaimIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    number: str
    type: Kind = "mobile"


class ClaimedOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    number: str
    display: str
    type: str
    state: str


def _service(runtime: Runtime) -> NumberService:
    if getattr(runtime, "numbers", None) is None:
        raise ApiError(503, "numbers_unavailable", "This is not available right now.", extra={"reason": "paused", "fields": ["paused"]})
    return runtime.numbers  # type: ignore[no-any-return]


def _blocked(exc: PickerBlocked) -> ApiError:
    code = "number_taken" if exc.reason == "number_taken" else "numbers_unavailable"
    if exc.reason == "credits_needed":
        return ApiError(402, "credits_needed", WORDS["credits_needed"], extra={"reason": exc.reason, "fields": [exc.reason]})
    return ApiError(409, code, WORDS.get(exc.reason, WORDS["unavailable"]), extra={"reason": exc.reason, "fields": [exc.reason]})


@router.get("", response_model=NumbersOut)
def my_numbers(ctx: AnyMember, runtime: RuntimeDep) -> NumbersOut:
    # reading the workspace's own numbers needs no VoiceLink login and no picker: it has its own reader (buying, /available and /claim, still needs the service)
    reader = getattr(runtime, "number_listing", None) or _service(runtime)
    # fast-reads (30 Dec 2026): the stock tick, the numbers and the balance for the rent line do not depend on each other: side by side, looked at in the old order (the tick and the balance swallow
    # their own failure as before; a failing numbers read fails the answer as before)
    alerts_o, rows_o, money_o = side_reads.together(lambda: _stock_tick(reader, ctx), lambda: reader.numbers(ctx.principal.token, ctx.tenant.id), lambda: _rent_money(runtime, ctx))
    alerts = alerts_o.value()
    rows = rows_o.value()
    return NumbersOut(numbers=[NumberOut(**n) for n in rows], stock_alerts=alerts, limit=_limit(reader, ctx, rows), **_rent_line(rows, money_o.value()))


def _limit(reader: Any, ctx: TenantContext, rows: list[dict[str, Any]]) -> NumberLimitOut | None:
    """The number limit for the renewal card (Owner or Admin): the database's own claim rule (app.number_claim_reason: 1 number before a paid plan, 5 with one)."""
    if ctx.role not in (Role.OWNER, Role.ADMIN) or not hasattr(reader, "claim_check"):
        return None
    try:
        reason = reader.claim_check(ctx.principal.token, ctx.tenant.id)
    except Exception:  # noqa: BLE001 - the limit is extra; the numbers answer stands without it
        return None
    count = sum(1 for n in rows if n.get("id"))
    return NumberLimitOut(max_numbers=count if reason == "already_has_number" else 5, count=count, can_add=reason is None, reason=reason)


def _stock_tick(reader: Any, ctx: TenantContext) -> StockAlertsOut | None:
    try:
        return StockAlertsOut(mobile=bool(reader.stock_alerts(ctx.principal.token, ctx.tenant.id).get("mobile")))
    except Exception as exc:  # noqa: BLE001 - the list of numbers never fails for the tick; only the class is logged
        log.warning("numbers: the stock tick could not be read (%s)", exc.__class__.__name__)
        return None


def _rent_money(runtime: Runtime, ctx: TenantContext) -> tuple[bool, int, int] | None:
    """(exempt, balance, owed) for the rent line; None when billing v2 is off or the balance cannot be read."""
    from app.pricing.routes import _billing_exempt

    pricing = getattr(runtime, "pricing", None)
    if pricing is None:
        return None
    try:
        exempt = _billing_exempt(runtime, ctx.principal.token, ctx.tenant.id)
        bal = pricing.balance(ctx.principal.token, ctx.tenant.id, exempt=exempt)
        return exempt, bal.balance_paise, bal.owed_paise
    except Exception as exc:  # noqa: BLE001 - the numbers page never fails for the rent line
        log.warning("numbers: the balance could not be read (%s)", exc.__class__.__name__)
        return None


def _rent_line(rows: list[dict[str, Any]], money: tuple[bool, int, int] | None) -> dict[str, Any]:
    from app.pricing.rent_outlook import rent_outlook

    if money is None:
        return {}
    exempt, paise, owed = money
    return rent_outlook(rows, paise, exempt=exempt, owed_paise=owed)


def _rent(runtime: Runtime, ctx: TenantContext, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The next rent against the balance (display only). Nothing when billing v2 is off or the balance cannot be read."""
    return _rent_line(rows, _rent_money(runtime, ctx))


class StockAlertIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["mobile"] = "mobile"
    enabled: bool


class RenewalIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    renew: bool


class PlannedOut(BaseModel):
    """One number's renewal, the shape the web reads (lib/phone-picker/renewal.ts, parsePlanned)."""

    model_config = ConfigDict(extra="forbid")
    id: uuid.UUID
    number: str
    type: Literal["mobile", "landline"]
    lifecycle: Literal["active", "ending", "held"]
    renewal: Literal["on", "off"]
    renews_on: str | None = None
    ends_on: str | None = None
    rent_paise: int
    rent_text: str
    paid_until: datetime
    rent_state: Literal["active", "due_soon", "grace", "held", "released"]   # the renewal state; `state` elsewhere is the number's calls
    release_on: str | None = None   # India date: held (the last day of the month at least 7 days after the hold) or stopped (the paid-until day)


RENEWAL_WORDS = {
    "held": "Add credits first: a number that is waiting for credits cannot stop renewing.",
    "no_rent": "This number has no monthly renewal yet.",
    "credits_short": "Add credits to renew this number now.",
    "released": "This number is no longer yours: it was released or its time has run out.",
}


def _renewal_error(exc: RenewalRefused) -> ApiError:
    if exc.reason == "credits_short":
        extra: dict[str, Any] = {"reason": "credits_short", "fields": ["credits"]}
        if exc.short_paise is not None:
            extra["add_paise"] = exc.short_paise
        return ApiError(402, "credits_needed", RENEWAL_WORDS["credits_short"], extra=extra)
    return ApiError(409, "renewal_refused", RENEWAL_WORDS.get(exc.reason, RENEWAL_WORDS["no_rent"]), extra={"reason": exc.reason, "fields": [exc.reason]})


def _renewer(runtime: Runtime) -> Any:
    return getattr(runtime, "number_listing", None) or _service(runtime)


@router.post("/{number_id}/renewal", response_model=PlannedOut)
def set_renewal(number_id: uuid.UUID, ctx: OwnerStrong, runtime: RuntimeDep, body: RenewalIn) -> PlannedOut:
    try:
        return PlannedOut.model_validate(_renewer(runtime).renewal_set(ctx.principal.token, ctx.tenant.id, number_id, body.renew))
    except RenewalRefused as exc:
        raise _renewal_error(exc) from None


@router.post("/{number_id}/renew-now", response_model=PlannedOut)
def renew_now(number_id: uuid.UUID, ctx: OwnerStrong, runtime: RuntimeDep) -> PlannedOut:
    try:
        return PlannedOut.model_validate(_renewer(runtime).renew_now(ctx.principal.token, ctx.tenant.id, number_id))
    except RenewalRefused as exc:
        raise _renewal_error(exc) from None


@router.put("/stock-alert", response_model=StockAlertsOut)
def set_stock_alert(ctx: OwnerOrAdmin, runtime: RuntimeDep, body: StockAlertIn) -> StockAlertsOut:
    reader = getattr(runtime, "number_listing", None) or _service(runtime)
    done = reader.stock_alert_set(ctx.principal.token, ctx.tenant.id, body.type, body.enabled)
    return StockAlertsOut(mobile=bool(done.get("mobile")))


class RentOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["active", "grace", "held"]
    price_paise: int
    paid_until: datetime
    grace_until: datetime | None = None


class CallsOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    total: int
    answered: int
    last_30_days: int
    inbound: int
    outbound: int
    last_at: datetime | None = None


class NumberHistoryOut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: uuid.UUID
    number: str
    display: str
    bought_on: datetime
    rent: RentOut | None = None
    calls: CallsOut


@router.get("/{number_id}/history", response_model=NumberHistoryOut)
def number_history(number_id: uuid.UUID, ctx: AnyMember, runtime: RuntimeDep) -> NumberHistoryOut:
    reader = getattr(runtime, "number_listing", None) or _service(runtime)
    got = reader.history(ctx.principal.token, ctx.tenant.id, number_id)
    return NumberHistoryOut(**{**got, "display": display(str(got["number"])), "calls": got.get("calls") or {"total": 0, "answered": 0, "last_30_days": 0, "inbound": 0, "outbound": 0}})


@router.get("/available", response_model=AvailableOut, response_model_exclude_none=True)   # `reason` is left out unless set: the answer keeps its old shape
def available(ctx: OwnerOrAdmin, runtime: RuntimeDep, type: Kind = "mobile", prefix: Annotated[str, Query(max_length=6)] = "", page: Annotated[int, Query(ge=1, le=50)] = 1) -> AvailableOut:
    if prefix and not re.fullmatch(r"[0-9]{1,6}", prefix):
        raise ApiError(422, "validation_error", "Use digits only.", extra={"fields": ["prefix"]})
    try:
        offers, more = _service(runtime).available(ctx.principal.token, ctx.tenant.id, type, prefix, page)
    except PickerBlocked as exc:
        raise _blocked(exc) from None
    return AvailableOut(numbers=[OfferOut(number=o.number, display=o.display, type=o.type) for o in offers], page=page, more=more, reason="none_in_stock" if page == 1 and not offers else None)


@router.post("/claim", response_model=ClaimedOut, status_code=201)
def claim(ctx: OwnerStrong, runtime: RuntimeDep, body: ClaimIn) -> ClaimedOut:
    if not re.fullmatch(r"\+91[0-9]{10}", body.number):
        raise ApiError(422, "validation_error", "That is not a phone number we can add.", extra={"fields": ["number"]})
    store = getattr(getattr(runtime, "phone_inbound", None), "store", None)
    service = _service(runtime)
    service_alert = getattr(store, "telephony_alert", None)
    if service_alert is not None:
        service._alert = lambda detail: service_alert(False, detail)  # noqa: SLF001 - the scheduler account raises the Needs-you item
    try:
        done = service.claim(ctx.principal.token, ctx.tenant.id, body.number, body.type, email=ctx.principal.email or "", name=getattr(ctx.tenant, "name", "") or "")
    except PickerBlocked as exc:
        raise _blocked(exc) from None
    return ClaimedOut(number=done.number, display=display(done.number) if not done.display else done.display, type=done.type, state=done.state)
