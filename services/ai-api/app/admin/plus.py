# ruff: noqa: E501
"""Admin console, the buttons and the analysis pages (owner order 13 Dec 2026; docs/contracts/admin-console-plus.md).
Two switches, both off by default (an off switch answers 404) and both inside ADMIN_CONSOLE:
  ADMIN_ACTIONS   the business controls and what was terminal-only: billing exempt, limits, number rent, archive, real-data door, two-step reset, early-access delete and status, staff.
  ADMIN_ANALYSIS  sign-ups, funnel, usage per day, customer health, support numbers (numbers only: never message words, never audio).
The DATABASE proves everything (staff row, role, second factor, live session, fresh authenticator code, the typed confirmation); this file only shapes requests and answers.
NOTE: no `from __future__ import annotations` (request objects are attached at registration time)."""

import logging
import re
import uuid
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Any, Literal, TypeVar

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.admin.routes import _guard as _base_guard
from app.admin.service import ERRORS as BASE_ERRORS
from app.admin.service import GoodwillLimitError, SecondConfirmRequiredError
from app.auth.deps import PrincipalDep, Runtime, get_runtime
from app.billing.mail import Email, EmailSender
from app.errors import ApiError, not_found
from app.packs.errors import PackUnavailableError
from app.pricing.inr import inr
from app.rpc_base import RpcClient
from app.suppression import keys as suppression_keys
from app.tenancy.repository import RepositoryError

ReasonCode = Literal["support_ticket", "customer_asked", "privacy_request", "incident", "billing_dispute", "other"]
T = TypeVar("T")
logger = logging.getLogger("app.admin.plus")
IST = timezone(timedelta(hours=5, minutes=30))


class ConfirmMismatchError(RepositoryError):
    """SM901: the typed confirmation is not the business's name (or the word the screen shows)."""


class LastOwnerError(RepositoryError):
    """SM902: the owner's own staff row is not changed here."""


class NoLoginYetError(RepositoryError):
    """SM903: there is no login with that address yet (it is made in Supabase first)."""


class NothingToChangeError(RepositoryError):
    """SM904: the state is already what was asked."""


class NumberNotFoundError(RepositoryError):
    """A row id that is not a phone line or a purchase of this business (18 Dec 2026, PR-5)."""


class NoCallEvidenceError(RepositoryError):
    """SM964: a number is marked working only when the database finds an answered call of at least 10 seconds on it in the last 14 days."""


class RealDataOpenError(RepositoryError):
    """SM905: the real-data door is open: the business is not archived this way."""


class DemoWorkspaceError(RepositoryError):
    """SM906: a demo workspace is rebuilt by its own seed."""


class NotAllowedTargetError(RepositoryError):
    """SM907: that person or account is not a valid target (a staff login, or yourself)."""


class NoEmailError(RepositoryError):
    """SM908: the person gave no e-mail address (only a phone number)."""


class ChildrenReviewError(RepositoryError):
    """SM816: a workspace with protected records opens only after the special data review."""


class ErasureMissingError(RepositoryError):
    """SM402: the erasure workflow is not installed."""


class PromoExistsError(RepositoryError):
    """SM909: a promo code with that word already exists."""


PLUS_ERRORS: dict[str, type[RepositoryError]] = {
    **BASE_ERRORS,
    "SM948": SecondConfirmRequiredError, "SM949": GoodwillLimitError,
    "SM901": ConfirmMismatchError, "SM902": LastOwnerError, "SM903": NoLoginYetError, "SM904": NothingToChangeError, "SM905": RealDataOpenError,
    "SM906": DemoWorkspaceError, "SM907": NotAllowedTargetError, "SM908": NoEmailError, "SM816": ChildrenReviewError, "SM402": ErasureMissingError,
    "SM909": PromoExistsError, "SM964": NoCallEvidenceError,
    "SM702": PackUnavailableError,   # staff console P2-B: the business type is not one that can be chosen (422 on `pack`, as the shop's own PUT /pack)
}


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ActionIn(_In):
    reason_code: ReasonCode
    reason_text: str = Field(min_length=3, max_length=300)
    confirm: str | None = Field(default=None, max_length=200)


class ExemptIn(ActionIn):
    exempt: bool


class LimitsIn(_In):
    """Only the keys that are SENT change; null puts a number back to the plan's own."""
    reason_code: ReasonCode
    reason_text: str = Field(min_length=3, max_length=300)
    call_minutes: int | None = Field(default=None, ge=0, le=100000)
    lines: int | None = Field(default=None, ge=2, le=100)
    lead_finder_per_month: int | None = Field(default=None, ge=0, le=1000)


class NumberRentIn(ActionIn):
    on: bool


class PickerIn(ActionIn):
    """The number picker for the whole platform (18 Dec 2026). Owner; confirm = PICKER; fresh code."""
    enabled: bool
    daily_cap: int = Field(ge=1, le=50)


class OutboxIn(ActionIn):
    """All WhatsApp sending for the whole platform (18 Dec 2026). Owner; confirm = WHATSAPP-OFF to stop, WHATSAPP-ON to restart; fresh code."""
    enabled: bool


E164 = Annotated[str, Field(pattern=r"^\+[1-9][0-9]{7,14}$")]


class _NumberRef(ActionIn):
    """One number, given EITHER as its full E.164 number OR as the row id the support view shows (18 Dec 2026, PR-5): exactly one of the two."""
    number: E164 | None = None
    id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> "_NumberRef":
        if (self.number is None) == (self.id is None):
            raise ValueError("give exactly one of number or id")
        return self


class NumberStateIn(_NumberRef):
    """needs_team / retry (owner, support); ready (owner, confirm = READY, only with a real answered call on the number). Never a VoiceLink call."""
    state: Literal["needs_team", "retry", "ready"]


class KycResetIn(ActionIn):
    """A stuck or submitted verification back to in_progress, or a stuck one to created. Never a document, never a verified one."""
    to: Literal["in_progress", "created"]


class NumberRenewalIn(_NumberRef):
    """Stop (confirm = STOP) or keep (confirm = RENEW) renewing one number. Owner or finance; fresh code."""
    renew: bool


class DoNotCallIn(ActionIn):
    """Add one number to a business's do-not-call list after the person complained to Stack19. Owner or support; confirm = DO-NOT-CALL. Add only: staff never remove."""
    phone: str = Field(min_length=6, max_length=20, pattern=r"^\+?[0-9 ()-]{6,20}$")


class RealDataIn(ActionIn):
    on: bool
    erasure_ref: str | None = Field(default=None, max_length=120)
    hosting_ref: str | None = Field(default=None, max_length=120)
    dpdp_review_ref: str | None = Field(default=None, max_length=120)
    restore_drill_ref: str | None = Field(default=None, max_length=120)


class PromoCreateIn(_In):
    """A promo code (14 Dec 2026). `code` null = a random one; credit in rupees; `credit_days` null = the credit never ends."""
    code: str | None = Field(default=None, min_length=4, max_length=20, pattern=r"^[A-Za-z0-9]+$")
    credit_rupees: int = Field(ge=1, le=50000)
    credit_days: int | None = Field(default=None, ge=1, le=3650)
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    max_redemptions: int = Field(ge=1, le=1000000)
    lock_email: str | None = Field(default=None, min_length=5, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    lock_tenant_id: uuid.UUID | None = None
    note: str = Field(min_length=3, max_length=300)
    reason_code: ReasonCode = "other"


class PromoStatusIn(ActionIn):
    status: Literal["active", "paused"]


class EarlyStatusIn(_In):
    status: Literal["new", "reached", "set_up", "closed"]


class StaffInviteIn(_In):
    email: str = Field(min_length=5, max_length=200, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    name: str = Field(min_length=2, max_length=80)
    role: Literal["support", "finance", "viewer"]
    reason_code: ReasonCode
    reason_text: str = Field(min_length=3, max_length=300)


class StaffRemoveIn(ActionIn):
    pass


class ReplyIn(_In):
    subject: str = Field(min_length=3, max_length=140, pattern=r"^[^\r\n]*$")   # one line: no header can be smuggled in
    body: str = Field(min_length=1, max_length=4000)


class NoteIn(_In):
    body: str = Field(min_length=1, max_length=1000)


class CloseIn(_In):
    note: str = Field(min_length=1, max_length=1000)


class TicketFromIn(_In):
    tenant_id: uuid.UUID


class AdminPlusRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: Any = None) -> None:
        self._rpc = RpcClient(rest_url, anon_key, PLUS_ERRORS, client=client)

    def close(self) -> None:
        self._rpc.close()

    def call(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        return self._rpc.object(token, function, args)


def _reason(b: Any) -> dict[str, Any]:
    return {"p_reason_code": b.reason_code, "p_reason_text": b.reason_text}


# The WORKER's switches (NUMBER_FINISHER, VOICELINK_RENEWALS, ...) are not here: this process does not have them, and the page said "off" while the worker had them on (21 Dec 2026).
# The API's own switches staff may see on the platform settings page (18 Dec 2026): names with on/off or a closed word ONLY. A name that is not on this
# list is never shown, so a later secret, key or address can never leak through this page.
API_FLAG_NAMES = (
    "admin_actions", "admin_analysis", "admin_console", "billing_charge_calls", "crm_pull", "crm_push", "employees", "kyc_per_client", "lead_dnd_provider",
    "number_rent", "outbound_real", "outbox_adapter", "pay_per_use_only", "phone_picker", "receipt_email", "signup_bounces", "speech_provider",
    "staff_notices", "telephony_live_confirmed", "telephony_mode", "telephony_outbound", "telephony_provider", "welcome_mail",
    "whatsapp_graph_version",
)
_CLOSED_WORD = re.compile(r"^[a-z0-9_.-]{0,40}$")


def api_flags(settings: Any) -> dict[str, bool | str]:
    """The allow-listed switches of this API process: booleans as they are, strings only when they are a short closed word (never a URL or a secret)."""
    out: dict[str, bool | str] = {}
    for name in API_FLAG_NAMES:
        value = getattr(settings, name, None)
        if isinstance(value, bool) or (isinstance(value, str) and _CLOSED_WORD.match(value)):
            out[name] = value
    return out


class AdminPlusService:
    def __init__(self, repo: AdminPlusRepository, sender: EmailSender | None = None, *, flags: dict[str, bool | str] | None = None,
                 versions: dict[str, str] | None = None) -> None:
        self._repo = repo
        self._sender = sender   # sends as support@ (MAIL_REPLY_TO); None = replies are saved and not sent
        self._flags = dict(flags or {})          # api_flags(settings), computed once at start
        self._versions = dict(versions or {})    # the policy versions this API serves: {"terms": ..., "privacy": ...}

    # ----------------------------------------------------------------------------------------------- the settings pages (P0 reads, 18 Dec 2026)
    def business_settings(self, token: str, tenant_id: uuid.UUID, access_id: uuid.UUID) -> dict[str, Any]:
        return self._repo.call(token, "admin_business_settings", {"p_tenant_id": str(tenant_id), "p_access_id": str(access_id)})

    def platform_settings(self, token: str) -> dict[str, Any]:
        d = self._repo.call(token, "admin_platform_settings", {})
        signup = d.get("signup") or {}
        d["api_flags"] = dict(self._flags)
        d["versions"] = {kind: {"api": self._versions.get(kind), "database": signup.get(f"{kind}_version"),
                                "mismatch": self._versions.get(kind) is not None and signup.get(f"{kind}_version") is not None and self._versions.get(kind) != signup.get(f"{kind}_version")}
                         for kind in ("terms", "privacy")}
        return d

    # ----------------------------------------------------------------------------------------------- the buttons
    def controls(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._repo.call(token, "admin_business_controls", {"p_tenant_id": str(tenant_id)})

    def billing_exempt(self, token: str, tenant_id: uuid.UUID, b: ExemptIn) -> dict[str, Any]:
        return self._repo.call(token, "admin_business_billing_exempt", {"p_tenant_id": str(tenant_id), "p_exempt": b.exempt, **_reason(b), "p_confirm": b.confirm})

    def limits(self, token: str, tenant_id: uuid.UUID, b: LimitsIn) -> dict[str, Any]:
        sent = {k: getattr(b, k) for k in ("call_minutes", "lines", "lead_finder_per_month") if k in b.model_fields_set}
        return self._repo.call(token, "admin_business_limits_set", {"p_tenant_id": str(tenant_id), "p_set": sent, **_reason(b)})

    def do_not_call_add(self, token: str, tenant_id: uuid.UUID, b: DoNotCallIn, keys: dict[str, Any]) -> dict[str, Any]:
        return self._repo.call(token, "admin_do_not_call_add", {"p_tenant_id": str(tenant_id), "p_phone": b.phone, "p_keys": keys, **_reason(b), "p_confirm": b.confirm})

    def number_rent(self, token: str, b: NumberRentIn) -> dict[str, Any]:
        return self._repo.call(token, "admin_number_rent_set", {"p_on": b.on, **_reason(b), "p_confirm": b.confirm})

    def picker(self, token: str, b: PickerIn) -> dict[str, Any]:
        return self._repo.call(token, "admin_picker_set", {"p_enabled": b.enabled, "p_daily_cap": b.daily_cap, **_reason(b), "p_confirm": b.confirm})

    def outbox(self, token: str, b: OutboxIn) -> dict[str, Any]:
        return self._repo.call(token, "admin_outbox_set", {"p_enabled": b.enabled, **_reason(b), "p_confirm": b.confirm})

    def _number_of(self, token: str, tenant_id: uuid.UUID, b: _NumberRef) -> str:
        """The full number: as given, or the number of the row id when that row belongs to THIS business (else 404)."""
        if b.number is not None:
            return b.number
        found = self._repo.call(token, "admin_number_of", {"p_tenant_id": str(tenant_id), "p_id": str(b.id)}).get("number")
        if not isinstance(found, str) or not found:
            raise NumberNotFoundError("number_not_found")
        return found

    def number_state(self, token: str, tenant_id: uuid.UUID, b: NumberStateIn) -> dict[str, Any]:
        number = self._number_of(token, tenant_id, b)
        return self._repo.call(token, "admin_number_state_set", {"p_tenant_id": str(tenant_id), "p_number": number, "p_state": b.state, **_reason(b), "p_confirm": b.confirm})

    def kyc_reset(self, token: str, tenant_id: uuid.UUID, b: KycResetIn) -> dict[str, Any]:
        return self._repo.call(token, "admin_kyc_reset", {"p_tenant_id": str(tenant_id), "p_to": b.to, **_reason(b)})

    def number_renewal(self, token: str, tenant_id: uuid.UUID, b: NumberRenewalIn) -> dict[str, Any]:
        number = self._number_of(token, tenant_id, b)
        return self._repo.call(token, "admin_number_renewal_set", {"p_tenant_id": str(tenant_id), "p_number": number, "p_renew": b.renew, **_reason(b), "p_confirm": b.confirm})

    def archive(self, token: str, tenant_id: uuid.UUID, archive: bool, b: ActionIn) -> dict[str, Any]:
        return self._repo.call(token, "admin_business_archive", {"p_tenant_id": str(tenant_id), "p_archive": archive, **_reason(b), "p_confirm": b.confirm})

    def real_data(self, token: str, tenant_id: uuid.UUID, b: RealDataIn) -> dict[str, Any]:
        return self._repo.call(token, "admin_business_real_data", {"p_tenant_id": str(tenant_id), "p_on": b.on, "p_erasure_ref": b.erasure_ref, "p_hosting_ref": b.hosting_ref,
                                                                  "p_dpdp_review_ref": b.dpdp_review_ref, "p_restore_drill_ref": b.restore_drill_ref, **_reason(b), "p_confirm": b.confirm})

    def reset_two_step(self, token: str, tenant_id: uuid.UUID, user_id: uuid.UUID, b: ActionIn) -> dict[str, Any]:
        return self._repo.call(token, "admin_person_reset_mfa", {"p_tenant_id": str(tenant_id), "p_user_id": str(user_id), **_reason(b), "p_confirm": b.confirm})

    def early_delete(self, token: str, entry_id: uuid.UUID, b: ActionIn) -> dict[str, Any]:
        return self._repo.call(token, "admin_early_access_delete", {"p_id": str(entry_id), **_reason(b), "p_confirm": b.confirm})

    def early_status(self, token: str, entry_id: uuid.UUID, b: EarlyStatusIn) -> dict[str, Any]:
        return self._repo.call(token, "admin_early_access_status", {"p_id": str(entry_id), "p_status": b.status})

    def promo_list(self, token: str) -> dict[str, Any]:
        return self._repo.call(token, "admin_promo_list", {})

    def promo_create(self, token: str, b: PromoCreateIn) -> dict[str, Any]:
        return self._repo.call(token, "admin_promo_create", {
            "p_code": b.code, "p_credit_paise": b.credit_rupees * 100, "p_credit_days": b.credit_days, "p_valid_from": b.valid_from.isoformat() if b.valid_from else None,
            "p_valid_until": b.valid_until.isoformat() if b.valid_until else None, "p_max_redemptions": b.max_redemptions, "p_lock_email": b.lock_email,
            "p_lock_tenant_id": str(b.lock_tenant_id) if b.lock_tenant_id else None, "p_note": b.note, "p_reason_code": b.reason_code})

    def promo_status(self, token: str, code: str, b: PromoStatusIn) -> dict[str, Any]:
        return self._repo.call(token, "admin_promo_set_status", {"p_code": code, "p_status": b.status, **_reason(b)})

    def promo_redemptions(self, token: str, code: str) -> dict[str, Any]:
        return self._repo.call(token, "admin_promo_redemptions", {"p_code": code, "p_limit": 200})

    def staff_list(self, token: str) -> dict[str, Any]:
        return self._repo.call(token, "admin_staff_list", {})

    def staff_invite(self, token: str, b: StaffInviteIn) -> dict[str, Any]:
        return self._repo.call(token, "admin_staff_add", {"p_email": b.email, "p_name": b.name, "p_role": b.role, **_reason(b)})

    def staff_remove(self, token: str, staff_id: uuid.UUID, b: StaffRemoveIn) -> dict[str, Any]:
        return self._repo.call(token, "admin_staff_remove", {"p_staff_id": str(staff_id), **_reason(b), "p_confirm": b.confirm})

    # ----------------------------------------------------------------------------------------------- the business pages (an open access with a reason, like the support view)
    def calls(self, token: str, tenant_id: uuid.UUID, access_id: uuid.UUID, limit: int, before: tuple[str, str] | None, state: str | None, direction: str | None) -> dict[str, Any]:
        d = self._repo.call(token, "admin_business_calls", {"p_tenant_id": str(tenant_id), "p_access_id": str(access_id), "p_limit": limit, "p_before_at": before[0] if before else None,
                                                            "p_before_id": before[1] if before else None, "p_state": state, "p_direction": direction})
        for c in d["items"]:
            c["cost_text"] = inr(int(c["cost_paise"]))
        return d

    def call_get(self, token: str, tenant_id: uuid.UUID, access_id: uuid.UUID, call_id: uuid.UUID) -> dict[str, Any]:
        c = self._repo.call(token, "admin_business_call_get", {"p_tenant_id": str(tenant_id), "p_access_id": str(access_id), "p_call_id": str(call_id)})
        c["cost_text"] = inr(int(c["cost_paise"]))
        return c

    def diagnosis(self, token: str, tenant_id: uuid.UUID, access_id: uuid.UUID) -> dict[str, Any]:
        d = self._repo.call(token, "admin_business_diagnosis", {"p_tenant_id": str(tenant_id), "p_access_id": str(access_id)})
        for c in d["last_failures"]:
            c["cost_text"] = inr(int(c["cost_paise"]))
        return d

    def profile360(self, token: str, tenant_id: uuid.UUID, access_id: uuid.UUID) -> dict[str, Any]:
        return self._repo.call(token, "admin_business_profile360", {"p_tenant_id": str(tenant_id), "p_access_id": str(access_id)})

    def timeline(self, token: str, tenant_id: uuid.UUID, access_id: uuid.UUID, limit: int, before: tuple[str, str] | None) -> dict[str, Any]:
        d = self._repo.call(token, "admin_business_timeline", {"p_tenant_id": str(tenant_id), "p_access_id": str(access_id), "p_limit": limit,
                                                               "p_before_at": before[0] if before else None, "p_before_key": before[1] if before else None})
        for i in d["items"]:
            if i.get("amount_paise") is not None:
                i["amount_text"] = inr(int(i["amount_paise"]))
        return d
    # ----------------------------------------------------------------------------------------------- the inbox: contact messages and early-access entries
    def contact_inbox(self, token: str, status: str, limit: int, before: tuple[str, str] | None = None) -> dict[str, Any]:
        return self._repo.call(token, "admin_contact_inbox", {"p_status": status, "p_limit": limit, "p_before_at": before[0] if before else None, "p_before_id": before[1] if before else None})

    def contact_get(self, token: str, request_id: uuid.UUID) -> dict[str, Any]:
        return self._repo.call(token, "admin_contact_get", {"p_id": str(request_id)})

    def early_inbox(self, token: str, status: str, limit: int, before: tuple[str, str] | None = None) -> dict[str, Any]:
        return self._repo.call(token, "admin_early_access_inbox", {"p_status": status, "p_limit": limit, "p_before_at": before[0] if before else None, "p_before_id": before[1] if before else None})

    def early_get(self, token: str, entry_id: uuid.UUID) -> dict[str, Any]:
        return self._repo.call(token, "admin_early_access_get", {"p_id": str(entry_id)})

    def reply(self, token: str, kind: str, item_id: uuid.UUID, b: ReplyIn) -> dict[str, Any]:
        """Saved first, then sent from support@, then marked: a failure to send is kept and shown (`delivered: false`), never lost."""
        started = self._repo.call(token, "admin_inbox_reply_start", {"p_kind": kind, "p_id": str(item_id), "p_subject": b.subject, "p_body": b.body})
        sent = False
        # the stand-in sender (BILLING_EMAIL_SENDER=fake) sends nothing: a reply through it is never "delivered"
        if self._sender is not None and getattr(self._sender, "name", "") != "fake":
            text = str(started["body"]).rstrip() + "\n\n-- \nStack19 support\n"   # what the database stored, not what was typed
            try:
                sent = bool(self._sender.send(Email(to=str(started["to"]), subject=str(started["subject"]), body=text, idempotency_key=f"inbox-reply-{started['reply_id']}")))
            except Exception as exc:   # any failure is "not sent", and is written down below (never a reply left "being sent")
                logger.error("staff reply: the e-mail sender failed (%s)", exc.__class__.__name__)
        self._repo.call(token, "admin_inbox_reply_done", {"p_reply_id": started["reply_id"], "p_sent": sent})
        return self.contact_get(token, item_id) if kind == "contact" else self.early_get(token, item_id)

    def note(self, token: str, kind: str, item_id: uuid.UUID, b: NoteIn) -> dict[str, Any]:
        self._repo.call(token, "admin_inbox_note", {"p_kind": kind, "p_id": str(item_id), "p_body": b.body})
        return self.contact_get(token, item_id) if kind == "contact" else self.early_get(token, item_id)

    def contact_close(self, token: str, request_id: uuid.UUID, b: CloseIn) -> dict[str, Any]:
        self._repo.call(token, "admin_contact_close", {"p_id": str(request_id), "p_note": b.note})
        return self.contact_get(token, request_id)

    def contact_reopen(self, token: str, request_id: uuid.UUID) -> dict[str, Any]:
        self._repo.call(token, "admin_contact_reopen", {"p_id": str(request_id)})
        return self.contact_get(token, request_id)

    def contact_ticket(self, token: str, request_id: uuid.UUID, b: TicketFromIn) -> dict[str, Any]:
        return self._repo.call(token, "admin_contact_to_ticket", {"p_id": str(request_id), "p_tenant_id": str(b.tenant_id)})

    # ----------------------------------------------------------------------------------------------- the analysis
    def signups(self, token: str, start: date, end: date) -> dict[str, Any]:
        return self._repo.call(token, "admin_signups_report", {"p_from": start.isoformat(), "p_to": end.isoformat()})

    def signups_csv(self, token: str, start: date, end: date) -> str:
        items = self._repo.call(token, "admin_signups_export", {"p_from": start.isoformat(), "p_to": end.isoformat()})["items"]
        return _csv(["id", "created_at", "name", "business_type", "city", "language", "source", "ad_tick", "status", "reached", "set_up"], items)

    def funnel(self, token: str, start: date, end: date) -> dict[str, Any]:
        return self._repo.call(token, "admin_funnel", {"p_from": start.isoformat(), "p_to": end.isoformat()})

    def usage_daily(self, token: str, start: date, end: date) -> dict[str, Any]:
        d = self._repo.call(token, "admin_usage_daily", {"p_from": start.isoformat(), "p_to": end.isoformat()})
        for day in d["by_day"]:
            day["cost_text"] = inr(int(day["cost_paise"]))
            for p in day["providers"]:
                p["cost_text"] = inr(int(p["cost_paise"]))
        pm = d["per_minute"]
        pm["rate_text"] = inr(int(pm["rate_paise"]))
        pm["cost_text"] = inr(int(pm["cost_paise"])) if pm.get("cost_paise") is not None else None
        pm["margin_text"] = inr(int(pm["margin_paise"])) if pm.get("margin_paise") is not None else None
        return d

    def health(self, token: str) -> dict[str, Any]:
        d = self._repo.call(token, "admin_health", {})
        for key, text in (("quiet_7d", _quiet), ("low_credit", _low), ("paused", _paused), ("failed_payments", _failed)):
            for row in d[key]:
                row["detail_text"] = text(row)
        return d

    def support_numbers(self, token: str, start: date, end: date) -> dict[str, Any]:
        return self._repo.call(token, "admin_support_numbers", {"p_from": start.isoformat(), "p_to": end.isoformat()})


def _day(v: Any) -> str:
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00")).astimezone(IST)
        return f"{d.day} {d.strftime('%b')}"
    except ValueError:
        return ""


def _quiet(row: dict[str, Any]) -> str:
    return f"No calls since {_day(row.get('since'))}"


def _low(row: dict[str, Any]) -> str:
    return f"{inr(max(0, int(row['value'])))} left"


def _paused(row: dict[str, Any]) -> str:
    return f"Paused by support since {_day(row.get('since'))}"


def _failed(row: dict[str, Any]) -> str:
    n = int(row["value"])
    return f"{n} failed charge{'s' if n != 1 else ''} in 30 days"


def _csv(columns: list[str], items: list[dict[str, Any]]) -> str:
    def cell(v: Any) -> str:
        t = "" if v is None else str(v)
        if t[:1] in ("=", "+", "-", "@"):   # a leading = + - @ would be a formula in a spreadsheet
            t = "'" + t
        return '"' + t.replace('"', '""') + '"'

    lines = [",".join(columns)]
    lines += [",".join(cell(x.get(c)) for c in columns) for x in items]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------------------------------- the routes
router = APIRouter(prefix="/v1/admin", tags=["admin-plus"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Tenant = Annotated[uuid.UUID, Path()]


def _guard(call: Callable[[], T]) -> T:
    try:
        return _base_guard(call)
    except ConfirmMismatchError:
        raise ApiError(422, "confirm_mismatch", "What you typed is not the confirmation shown.") from None
    except LastOwnerError:
        raise ApiError(409, "last_owner", "The owner's own login is changed in the terminal, never here.") from None
    except NoLoginYetError:
        raise ApiError(409, "no_login_yet", "There is no login with that address yet. Create it in Supabase first, then add it here.") from None
    except NothingToChangeError:
        raise ApiError(409, "already", "That is already how it is.") from None
    except NumberNotFoundError:
        raise ApiError(404, "number_not_found", "That number is not one of this business's numbers.") from None
    except NoCallEvidenceError:
        raise ApiError(409, "no_call_evidence", "No answered call of at least 10 seconds on this number in the last 14 days. Make a real test call first.") from None
    except RealDataOpenError:
        raise ApiError(409, "real_data_open", "The real-data door of this business is open: close it first.") from None
    except DemoWorkspaceError:
        raise ApiError(409, "demo_workspace", "A demo workspace is rebuilt by its own seed.") from None
    except NotAllowedTargetError:
        raise ApiError(409, "not_allowed_target", "That person or login cannot be changed this way.") from None
    except NoEmailError:
        raise ApiError(409, "no_email", "This person gave only a phone number: there is no e-mail address to write to.") from None
    except ChildrenReviewError:
        raise ApiError(409, "children_review_needed", "A workspace with protected records opens only after the special data review.") from None
    except ErasureMissingError:
        raise ApiError(409, "erasure_not_installed", "The erasure workflow is not installed here.") from None
    except PromoExistsError:
        raise ApiError(409, "promo_exists", "A code with that word already exists.") from None


def _actions(runtime: Runtime) -> AdminPlusService:
    if getattr(runtime, "admin_plus", None) is None or not getattr(runtime, "admin_actions", False):
        raise not_found()   # off = the routes do not exist
    return runtime.admin_plus  # type: ignore[no-any-return]


def _analysis(runtime: Runtime) -> AdminPlusService:
    if getattr(runtime, "admin_plus", None) is None or not getattr(runtime, "admin_analysis", False):
        raise not_found()
    return runtime.admin_plus  # type: ignore[no-any-return]


def _period(start: date | None, end: date | None) -> tuple[date, date]:
    to = end or datetime.now(IST).date()
    return (start or to - timedelta(days=29), to)


Start = Annotated[date | None, Query(alias="from")]
End = Annotated[date | None, Query(alias="to")]


# ---- the buttons (ADMIN_ACTIONS)
@router.get("/businesses/{tenant_id}/controls")
def controls(tenant_id: Tenant, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """The business's current controls and its people with their two-step state (owner, support; audited)."""
    return _guard(lambda: _actions(runtime).controls(principal.token, tenant_id))


@router.post("/businesses/{tenant_id}/billing-exempt")
def billing_exempt(tenant_id: Tenant, body: ExemptIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Free for this business, never lapses (owner; confirm = the business's exact name; fresh authenticator code)."""
    return _guard(lambda: _actions(runtime).billing_exempt(principal.token, tenant_id, body))


@router.put("/businesses/{tenant_id}/limits")
def limits(tenant_id: Tenant, body: LimitsIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Call minutes a month, most lines, Lead Finder searches a month: only the keys sent change, null = the plan's own (owner; fresh code)."""
    return _guard(lambda: _actions(runtime).limits(principal.token, tenant_id, body))


@router.post("/settings/number-rent")
def number_rent(body: NumberRentIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Number rent for the WHOLE platform (there is no per-business flag). Owner; confirm = RENT; fresh code."""
    return _guard(lambda: _actions(runtime).number_rent(principal.token, body))


@router.post("/settings/picker")
def picker(body: PickerIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """The number picker for the WHOLE platform and its daily cap (was SQL only). Owner; confirm = PICKER; fresh code; one staff-log row."""
    return _guard(lambda: _actions(runtime).picker(principal.token, body))


@router.post("/settings/whatsapp-outbox")
def whatsapp_outbox(body: OutboxIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Stop or restart ALL WhatsApp sending (was SQL only). Owner; confirm = WHATSAPP-OFF / WHATSAPP-ON; fresh code; one staff-log row."""
    return _guard(lambda: _actions(runtime).outbox(principal.token, body))


@router.post("/businesses/{tenant_id}/numbers/state")
def number_state(tenant_id: Tenant, body: NumberStateIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """A number being set up goes to the team or is retried; an attached one is marked working only with a real answered call (owner, READY). The shop sees it."""
    return _guard(lambda: _actions(runtime).number_state(principal.token, tenant_id, body))


@router.post("/businesses/{tenant_id}/verification/reset")
def kyc_reset(tenant_id: Tenant, body: KycResetIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """A stuck verification goes back a step so the shop can continue (never a document, never a verified one). The shop sees it."""
    return _guard(lambda: _actions(runtime).kyc_reset(principal.token, tenant_id, body))


@router.post("/businesses/{tenant_id}/numbers/renewal")
def number_renewal(tenant_id: Tenant, body: NumberRenewalIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Stop or keep renewing one number (owner or finance, STOP / RENEW, fresh code). VoiceLink's own auto-renew is not changed. The shop sees it."""
    return _guard(lambda: _actions(runtime).number_renewal(principal.token, tenant_id, body))


@router.post("/businesses/{tenant_id}/do-not-call")
def do_not_call_add(tenant_id: Tenant, body: DoNotCallIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Add a number to this business's do-not-call list after a complaint to Stack19 (owner or support, DO-NOT-CALL, a reason). The key is made here exactly as the shop's own add makes it;
    the shop sees the entry as `stack19_complaint` and cannot remove it. There is no staff remove."""
    service = _actions(runtime)
    ring = getattr(runtime, "key_ring", None)
    if ring is None:
        raise ApiError(503, "suppression_key_not_configured", "The suppression key is not configured, so numbers cannot be added.")
    phone = suppression_keys.normalise_phone(body.phone)
    key = ring.key_for(suppression_keys.PHONE, body.phone)
    if phone is None or key is None:
        raise ApiError(422, "phone_invalid", "That is not a phone number we can use. Check the digits.")
    return _guard(lambda: service.do_not_call_add(principal.token, tenant_id, body, {"version": ring.current.version, "phone": key}))


@router.post("/businesses/{tenant_id}/archive")
def archive(tenant_id: Tenant, body: ActionIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Archive (owner; confirm = the exact name; reason of 20 characters or more; refused for a demo and while the real-data door is open)."""
    return _guard(lambda: _actions(runtime).archive(principal.token, tenant_id, True, body))


@router.post("/businesses/{tenant_id}/restore")
def restore(tenant_id: Tenant, body: ActionIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    return _guard(lambda: _actions(runtime).archive(principal.token, tenant_id, False, body))


@router.post("/businesses/{tenant_id}/real-data")
def real_data(tenant_id: Tenant, body: RealDataIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """The real-data door of ONE business. Turning it on needs the four typed references and the exact name; turning it off needs neither (owner; fresh code)."""
    return _guard(lambda: _actions(runtime).real_data(principal.token, tenant_id, body))


@router.post("/businesses/{tenant_id}/people/{user_id}/reset-two-step")
def reset_two_step(tenant_id: Tenant, user_id: Annotated[uuid.UUID, Path()], body: ActionIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Remove a member's two-step sign-in and end their sessions (owner; confirm = RESET; fresh code). Never a staff login."""
    return _guard(lambda: _actions(runtime).reset_two_step(principal.token, tenant_id, user_id, body))


@router.post("/early-access-requests/{entry_id}/delete", status_code=204, response_class=Response)
def early_delete(entry_id: Annotated[uuid.UUID, Path()], body: ActionIn, principal: PrincipalDep, runtime: RuntimeDep) -> Response:
    """Delete one early-access entry on the person's request (owner; confirm = DELETE; fresh code). The row and its contact fields go."""
    _guard(lambda: _actions(runtime).early_delete(principal.token, entry_id, body))
    return Response(status_code=204)


@router.post("/early-access-requests/{entry_id}/status")
def early_status(entry_id: Annotated[uuid.UUID, Path()], body: EarlyStatusIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    return _guard(lambda: _actions(runtime).early_status(principal.token, entry_id, body))


PromoCode = Annotated[str, Path(min_length=4, max_length=20, pattern=r"^[A-Za-z0-9]+$")]


@router.get("/promo-codes")
def promo_list(principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Every promo code with its counts (owner, support, finance). No client reads the table; this is the only read."""
    return _guard(lambda: _actions(runtime).promo_list(principal.token))


@router.post("/promo-codes", status_code=201)
def promo_create(body: PromoCreateIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Make a code (owner, support; a note of at least 3 characters is the reason; one audit row). `code` null = a random ten-character word. 409 promo_exists for a word that is taken."""
    return _guard(lambda: _actions(runtime).promo_create(principal.token, body))


@router.post("/promo-codes/{code}/status")
def promo_status(code: PromoCode, body: PromoStatusIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Pause or resume a code (owner, support; a reason; 409 already when it is already so)."""
    return _guard(lambda: _actions(runtime).promo_status(principal.token, code, body))


@router.get("/promo-codes/{code}/redemptions")
def promo_redemptions(code: PromoCode, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Who used a code: business and when (owner, support, finance)."""
    return _guard(lambda: _actions(runtime).promo_redemptions(principal.token, code))


@router.get("/staff")
def staff_list(principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    return _guard(lambda: _actions(runtime).staff_list(principal.token))


@router.post("/staff/invite", status_code=201)
def staff_invite(body: StaffInviteIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Add a login that ALREADY exists as staff (support, finance or viewer; owner only; fresh code). 409 no_login_yet if there is none."""
    return _guard(lambda: _actions(runtime).staff_invite(principal.token, body))


@router.post("/staff/{staff_id}/remove", status_code=204, response_class=Response)
def staff_remove(staff_id: Annotated[uuid.UUID, Path()], body: StaffRemoveIn, principal: PrincipalDep, runtime: RuntimeDep) -> Response:
    """Take staff access away (owner; confirm = the person's name; never the last owner, never yourself)."""
    _guard(lambda: _actions(runtime).staff_remove(principal.token, staff_id, body))
    return Response(status_code=204)


# ---- the business pages (ADMIN_ACTIONS): metadata only, an open access with a reason (`access_id`, as the support view)
Access = Annotated[uuid.UUID, Query()]


def _marker(at: str | None, key: str | None) -> tuple[str, str] | None:
    return page_marker(at, key)


@router.get("/businesses/{tenant_id}/calls")
def business_calls(tenant_id: Tenant, access_id: Access, principal: PrincipalDep, runtime: RuntimeDep, limit: Annotated[int, Query(ge=1, le=100)] = 30,
                   before_at: Annotated[str | None, Query(max_length=40)] = None, before_id: Annotated[uuid.UUID | None, Query()] = None,
                   state: Annotated[str | None, Query(pattern=r"^[a-z_]{2,20}$")] = None, direction: Annotated[Literal["inbound", "outbound"] | None, Query()] = None) -> dict[str, Any]:
    """The business's calls, newest first: how each went (state, end reason, outcome, minutes, cost), never what was said. Customers masked."""
    before = _marker(before_at, str(before_id) if before_id else None)
    return _guard(lambda: _actions(runtime).calls(principal.token, tenant_id, access_id, limit, before, state, direction))


@router.get("/businesses/{tenant_id}/calls/{call_id}")
def business_call(tenant_id: Tenant, call_id: Annotated[uuid.UUID, Path()], access_id: Access, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    return _guard(lambda: _actions(runtime).call_get(principal.token, tenant_id, access_id, call_id))


@router.get("/businesses/{tenant_id}/diagnosis")
def business_diagnosis(tenant_id: Tenant, access_id: Access, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """"Why is it not answering?": the checks in order, one sentence for the person, and the last failed or refused calls."""
    return _guard(lambda: _actions(runtime).diagnosis(principal.token, tenant_id, access_id))


@router.get("/businesses/{tenant_id}/settings")
def business_settings(tenant_id: Tenant, access_id: Access, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Every setting of one business the support view needs (masked, closed words and dates; never a document, key, token or message text), under the reason grant; one read row per look."""
    return _guard(lambda: _actions(runtime).business_settings(principal.token, tenant_id, access_id))


@router.get("/platform/settings")
def platform_settings(principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """The platform's switches, policy versions (with a mismatch flag) and charged prices, read-only, plus this API's allow-listed switches (names and on/off only)."""
    return _guard(lambda: _actions(runtime).platform_settings(principal.token))


@router.get("/businesses/{tenant_id}/profile360")
def business_profile360(tenant_id: Tenant, access_id: Access, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """The Customer 360 header: the business, its health strip, the setup checklist, counts and the controls."""
    return _guard(lambda: _actions(runtime).profile360(principal.token, tenant_id, access_id))


@router.get("/businesses/{tenant_id}/timeline")
def business_timeline(tenant_id: Tenant, access_id: Access, principal: PrincipalDep, runtime: RuntimeDep, limit: Annotated[int, Query(ge=1, le=100)] = 30,
                      before_at: Annotated[str | None, Query(max_length=40)] = None, before_key: Annotated[str | None, Query(max_length=60)] = None) -> dict[str, Any]:
    """One timeline: calls, tickets, invoices, staff notes and what support did, newest first."""
    before = _marker(before_at, before_key)
    return _guard(lambda: _actions(runtime).timeline(principal.token, tenant_id, access_id, limit, before))
# ---- the inbox (ADMIN_ACTIONS): the list of contact messages is the existing GET /contact-requests (richer while this switch is on)
def page_marker(at: str | None, key: str | None) -> tuple[str, str] | None:
    """A page marker is both parts, and the time must be a time: anything else is `bad_cursor`, never a data-layer error."""
    if (at is None) != (key is None):
        raise ApiError(422, "bad_cursor", "That page marker is not valid.")
    if at is None or key is None:
        return None
    try:
        datetime.fromisoformat(at.replace("Z", "+00:00"))
    except ValueError:
        raise ApiError(422, "bad_cursor", "That page marker is not valid.") from None
    return (at, key)


Status = Annotated[Literal["all", "new", "replied", "closed"], Query()]
EarlyStatus = Annotated[Literal["all", "new", "reached", "set_up", "closed"], Query()]


@router.get("/early-access-inbox")
def early_inbox(principal: PrincipalDep, runtime: RuntimeDep, status: EarlyStatus = "all", limit: Annotated[int, Query(ge=1, le=200)] = 50,
                before_at: Annotated[str | None, Query(max_length=40)] = None, before_id: Annotated[uuid.UUID | None, Query()] = None) -> dict[str, Any]:
    """Early-access entries with a status filter, counts and paging (`next_cursor` = the next before_at + before_id). Owner, support. Never a phone or e-mail: those are only in the detail."""
    before = page_marker(before_at, str(before_id) if before_id else None)
    return _guard(lambda: _actions(runtime).early_inbox(principal.token, status, limit, before))


@router.get("/contact-requests/{request_id}")
def contact_get(request_id: Annotated[uuid.UUID, Path()], principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    return _guard(lambda: _actions(runtime).contact_get(principal.token, request_id))


@router.post("/contact-requests/{request_id}/reply", status_code=201)
def contact_reply(request_id: Annotated[uuid.UUID, Path()], body: ReplyIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Reply by e-mail from support@: saved, sent, shown on the item (`delivered` per reply); the status becomes replied only when it was sent. 409 no_email."""
    return _guard(lambda: _actions(runtime).reply(principal.token, "contact", request_id, body))


@router.post("/contact-requests/{request_id}/notes", status_code=201)
def contact_note(request_id: Annotated[uuid.UUID, Path()], body: NoteIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    return _guard(lambda: _actions(runtime).note(principal.token, "contact", request_id, body))


@router.post("/contact-requests/{request_id}/close")
def contact_close(request_id: Annotated[uuid.UUID, Path()], body: CloseIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    return _guard(lambda: _actions(runtime).contact_close(principal.token, request_id, body))


@router.post("/contact-requests/{request_id}/reopen")
def contact_reopen(request_id: Annotated[uuid.UUID, Path()], principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    return _guard(lambda: _actions(runtime).contact_reopen(principal.token, request_id))


@router.post("/contact-requests/{request_id}/ticket", status_code=201)
def contact_ticket(request_id: Annotated[uuid.UUID, Path()], body: TicketFromIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Make a support ticket for a business from this message (the visitor's words are not copied; both point at each other). 409 already."""
    return _guard(lambda: _actions(runtime).contact_ticket(principal.token, request_id, body))


@router.get("/early-access-requests/{entry_id}")
def early_get(entry_id: Annotated[uuid.UUID, Path()], principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """The ONLY place where an early-access entry's phone and e-mail appear (an audited read)."""
    return _guard(lambda: _actions(runtime).early_get(principal.token, entry_id))


@router.post("/early-access-requests/{entry_id}/reply", status_code=201)
def early_reply(entry_id: Annotated[uuid.UUID, Path()], body: ReplyIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    return _guard(lambda: _actions(runtime).reply(principal.token, "early_access", entry_id, body))


@router.post("/early-access-requests/{entry_id}/notes", status_code=201)
def early_note(entry_id: Annotated[uuid.UUID, Path()], body: NoteIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    return _guard(lambda: _actions(runtime).note(principal.token, "early_access", entry_id, body))


# ---- the analysis (ADMIN_ANALYSIS)
@router.get("/analysis/signups")
def signups(principal: PrincipalDep, runtime: RuntimeDep, start: Start = None, end: End = None) -> dict[str, Any]:
    s, e = _period(start, end)
    return _guard(lambda: _analysis(runtime).signups(principal.token, s, e))


@router.get("/analysis/signups.csv", response_class=PlainTextResponse)
def signups_csv(principal: PrincipalDep, runtime: RuntimeDep, start: Start = None, end: End = None) -> PlainTextResponse:
    s, e = _period(start, end)
    text = _guard(lambda: _analysis(runtime).signups_csv(principal.token, s, e))
    return PlainTextResponse(text, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="stack19-signups-{s.isoformat()}-{e.isoformat()}.csv"'})


@router.get("/analysis/funnel")
def funnel(principal: PrincipalDep, runtime: RuntimeDep, start: Start = None, end: End = None) -> dict[str, Any]:
    s, e = _period(start, end)
    return _guard(lambda: _analysis(runtime).funnel(principal.token, s, e))


@router.get("/usage/daily")
def usage_daily(principal: PrincipalDep, runtime: RuntimeDep, start: Start = None, end: End = None) -> dict[str, Any]:
    """Calls, minutes and cost per day and per provider, the cost and margin per minute against the Rs 5 rate, and calls per business (owner, finance)."""
    s, e = _period(start, end)
    return _guard(lambda: _analysis(runtime).usage_daily(principal.token, s, e))


@router.get("/analysis/health")
def health(principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    return _guard(lambda: _analysis(runtime).health(principal.token))


@router.get("/analysis/support")
def support_numbers(principal: PrincipalDep, runtime: RuntimeDep, start: Start = None, end: End = None) -> dict[str, Any]:
    s, e = _period(start, end)
    return _guard(lambda: _analysis(runtime).support_numbers(principal.token, s, e))
