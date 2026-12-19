# ruff: noqa: E501
"""Staff console P1, PR-12 "Numbers" (19 Dec 2026; reports/staff-console-p1p2-spec-19dec.md). Behind ADMIN_ACTIONS (an off switch answers 404), like every console button; a module of its own so the
P1 pull requests do not collide.
  POST /v1/admin/businesses/{t}/numbers/stock-tell   owner or support, a reason. "Tell waiting businesses now": staff confirm stock is back (the worker's VoiceLink stock check is skipped).
        DRY RUN unless STAFF_STOCK_TELL_SEND is true (default false): the answer says who WOULD be told (a count and masked addresses) and nothing is sent or changed. With the switch on, the
        worker's own stock e-mail (app.numbers.stock_poll.compose) goes from the support sender to each confirmed Owner address, and only when every send went is the tick cleared
        (public.admin_stock_alert_told, one staff-log row the shop sees). A failed send leaves the tick on.
  GET  /v1/admin/telephony/stock/waiting            owner, support or finance (the platform Numbers page; no business grant): which businesses wait for mobile numbers,
        {items: [{tenant_id, business_name, asked_at}]}, newest asked first, at most 100. Never an e-mail address or a phone number.
  POST /v1/admin/businesses/{t}/numbers/release      owner, confirm = the number's last 4 digits, a fresh code, a reason of 20 characters or more; force_word RELEASE-ACTIVE for a line used in the
        last 14 days. The database checks everything first (dry run); then VoiceLink's release_did; ONLY when VoiceLink released it, the database closes the line, holds the rent and marks the
        purchase released. A VoiceLink failure answers 502 and changes nothing. No refund (the refund policy is the owner's decision).
NOTE: no `from __future__ import annotations` (request objects are attached at registration time)."""

import logging
import time
from collections.abc import Callable
from typing import Any

from fastapi import APIRouter
from pydantic import Field

from app.admin.plus import (
    ActionIn,
    AdminPlusRepository,
    AdminPlusService,
    RuntimeDep,
    Tenant,
    _actions,
    _guard,
    _NumberRef,
    _reason,
)
from app.auth.deps import PrincipalDep
from app.billing.mail import EmailSender
from app.crm.repository import InvalidValueError
from app.errors import ApiError
from app.numbers.stock_poll import compose
from app.telephony.voicelink_api import VoicelinkError

log = logging.getLogger("app.admin.console_numbers")
router = APIRouter(prefix="/v1/admin", tags=["admin-console-numbers"])


class ConsoleNumbers:
    """What the two buttons need beyond the database: the support sender, the VoiceLink client (None without its login) and the send switch."""

    def __init__(self, sender: EmailSender | None, voicelink: Any | None, *, send: bool, base_url: str | None, today: Callable[[], str] = lambda: time.strftime("%Y-%m-%d", time.gmtime())) -> None:
        self.sender, self.voicelink, self.send, self.base_url, self.today = sender, voicelink, send, base_url, today


def build_console_numbers(settings: Any, sender: EmailSender | None) -> ConsoleNumbers:
    """The VoiceLink client is made exactly as the number finisher's wiring makes it (app/numbers/wiring.py): the login, else none (the release then answers 503 and changes nothing)."""
    user = settings.voicelink_username.get_secret_value() if settings.voicelink_username else ""
    password = settings.voicelink_password.get_secret_value() if settings.voicelink_password else ""
    api = None
    if user and password:
        from app.telephony.voicelink_api import VoicelinkApi

        api = VoicelinkApi(user, password, base_url=settings.voicelink_api_base)
    return ConsoleNumbers(sender, api, send=bool(getattr(settings, "staff_stock_tell_send", False)), base_url=settings.public_web_base_url)


class StockTellIn(ActionIn):
    """Staff confirm mobile numbers are for sale again and tell this waiting business now. No confirmation word."""


class NumberReleaseIn(_NumberRef):
    """Release one number at VoiceLink. confirm = its last 4 digits; force_word = RELEASE-ACTIVE when the line had a call in the last 14 days."""
    reason_text: str = Field(min_length=20, max_length=300)
    force_word: str | None = Field(default=None, max_length=20)


def _db(service: AdminPlusService) -> AdminPlusRepository:
    return service._repo   # the console's own repository: the caller's token, the database decides


def _console(runtime: Any) -> ConsoleNumbers | None:
    return getattr(runtime, "console_numbers", None)


def mask(address: str) -> str:
    """x***@domain, as admin.mask_email shows it."""
    at = address.find("@")
    return address[:1] + "***" + address[at:] if at >= 1 else "***"


@router.get("/telephony/stock/waiting")
def stock_waiting(principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Which businesses wait for mobile numbers (owner, support, finance): business id, name and when they asked, newest first, at most 100. No e-mail, no phone number."""
    service = _actions(runtime)
    return _guard(lambda: _db(service).call(principal.token, "admin_stock_waiting", {}))


@router.post("/businesses/{tenant_id}/numbers/stock-tell")
def stock_tell(tenant_id: Tenant, body: StockTellIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Tell this waiting business that mobile numbers are for sale again (owner or support; a reason). A dry run unless STAFF_STOCK_TELL_SEND is on: then nothing is sent and nothing changes."""
    service = _actions(runtime)
    console = _console(runtime)
    item = _guard(lambda: _db(service).call(principal.token, "admin_stock_alert_owners", {"p_tenant_id": str(tenant_id)}))
    emails = [str(x) for x in item.get("emails") or [] if isinstance(x, str) and "@" in x]
    if console is None or not console.send:
        return {"dry_run": True, "would_tell": len(emails), "emails": [mask(e) for e in emails], "sent": 0}
    sender = console.sender
    if sender is None or getattr(sender, "name", "") == "fake":   # the stand-in sender sends nothing: never "told"
        raise ApiError(503, "mail_unavailable", "We cannot send e-mail right now. Nothing was sent and the business still waits.")
    if not emails:
        raise ApiError(409, "no_email", "This business has no confirmed owner e-mail address to write to. It still waits.")
    ok = True
    for address in emails:
        try:
            ok = bool(sender.send(compose(item, address, console.base_url, console.today()))) and ok
        except Exception as exc:  # noqa: BLE001 - any failure is "not sent": the tick stays and staff may try again
            log.error("stock tell: the e-mail sender failed (%s)", exc.__class__.__name__)
            ok = False
    if not ok:
        raise ApiError(502, "mail_failed", "Not every e-mail went. The business still waits; try again in a moment.")
    _guard(lambda: _db(service).call(principal.token, "admin_stock_alert_told", {"p_tenant_id": str(tenant_id), **_reason(body)}))
    return {"dry_run": False, "would_tell": len(emails), "emails": [mask(e) for e in emails], "sent": len(emails)}


@router.post("/businesses/{tenant_id}/numbers/release")
def number_release(tenant_id: Tenant, body: NumberReleaseIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Give one of this business's numbers back to VoiceLink (owner; last 4 digits; fresh code; a 20-character reason; RELEASE-ACTIVE for a line in use). VoiceLink first: only when it released the
    number is the line closed, the rent held and the purchase marked released here. No refund."""
    service = _actions(runtime)
    console = _console(runtime)
    number = _guard(lambda: service._number_of(principal.token, tenant_id, body))
    args = {"p_tenant_id": str(tenant_id), "p_number": number, **_reason(body), "p_confirm": body.confirm, "p_force_word": body.force_word}
    refused = ApiError(422, "number_release_refused", "This number cannot be released here: it is not an attached number of this business, or it had calls in the last 14 days (type RELEASE-ACTIVE to release it anyway). Nothing changed.")
    try:
        _guard(lambda: _db(service).call(principal.token, "admin_number_release", {**args, "p_dry_run": True}))   # every check, nothing written
    except InvalidValueError:
        raise refused from None
    if console is None or console.voicelink is None:
        raise ApiError(503, "number_provider_unavailable", "VoiceLink is not set up here. Nothing changed.")
    try:
        console.voicelink.release_did(number)
    except VoicelinkError as exc:
        log.warning("number release: VoiceLink did not release it (%s)", exc.reason)
        raise ApiError(502, "number_provider_unavailable", "VoiceLink did not release the number. Nothing changed; try again in a minute.") from None
    try:
        return _guard(lambda: _db(service).call(principal.token, "admin_number_release", {**args, "p_dry_run": False}))
    except Exception as exc:
        # VoiceLink has released it but the record was not closed (a race with another change): one closed line names it, so the team closes it by hand
        log.error("number release: released at VoiceLink but not recorded (%s) tenant=%s", exc.__class__.__name__, tenant_id)
        if isinstance(exc, InvalidValueError):
            raise refused from None
        raise
