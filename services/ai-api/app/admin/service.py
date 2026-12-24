# ruff: noqa: E501
"""Admin console, phase 1 (owner approved 13 Nov 2026, docs-private/plans/admin-console.md). The DATABASE proves everything (staff row, role, second factor, 30-minute session, access with a reason); this layer only shapes the answers and
turns the database's coded refusals into the API's. Money is rupees text next to paise; end-customer names and numbers arrive already masked."""

from __future__ import annotations

import base64
import io
import json
import logging
import uuid
import zipfile
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, timezone
from typing import Any, Literal, Protocol, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationError, computed_field, field_validator

from app.credits import invoice_pdf
from app.pricing.inr import inr
from app.rpc_base import RpcClient
from app.tenancy.repository import RepositoryError

log = logging.getLogger("app.admin.service")


class NotStaffError(RepositoryError):
    """SM941: the caller is not an active member of Stack19 staff."""


class SecondFactorRequiredError(RepositoryError):
    """SM942: staff always need a second factor in this session."""


class SessionEndedError(RepositoryError):
    """SM943: 30 minutes without activity (or no session id): sign in again."""


class AccessRequiredError(RepositoryError):
    """SM944: no valid access (with a reason) for this business."""


class OwnerOkRequiredError(RepositoryError):
    """SM945: the business asked to be asked first and has not said yes."""


class ReasonRequiredError(RepositoryError):
    """SM946: no reason, no data."""


class SecondConfirmRequiredError(RepositoryError):
    """SM948: a money action needs a second-factor code entered in the last 5 minutes."""


class GoodwillLimitError(RepositoryError):
    """SM949: Rs 3,000 of goodwill per business per 30 days."""


ERRORS = {"SM941": NotStaffError, "SM942": SecondFactorRequiredError, "SM943": SessionEndedError, "SM944": AccessRequiredError, "SM945": OwnerOkRequiredError, "SM946": ReasonRequiredError, "SM948": SecondConfirmRequiredError, "SM949": GoodwillLimitError}
class TicketClosedError(RepositoryError):
    """SM947: a closed ticket takes no reply; reopen it first."""


class CreditNoteTooLargeError(RepositoryError):
    """SM963: a credit note for more than is left on the invoice."""


class RefundInProgressError(RepositoryError):
    """SM937: this payment's refund is still in progress."""


ERRORS = {"SM941": NotStaffError, "SM942": SecondFactorRequiredError, "SM943": SessionEndedError, "SM944": AccessRequiredError, "SM945": OwnerOkRequiredError, "SM946": ReasonRequiredError, "SM947": TicketClosedError, "SM948": SecondConfirmRequiredError, "SM949": GoodwillLimitError, "SM963": CreditNoteTooLargeError, "SM937": RefundInProgressError}


class TooManyInvoicesError(Exception):
    """A period with more documents than one ZIP may hold."""

    def __init__(self, count: int, most: int) -> None:
        super().__init__(f"{count} > {most}")
        self.count, self.most = count, most


def _register(start: date, end: date, items: list[dict[str, Any]], live: bool) -> str:
    def cell(v: Any) -> str:
        t = "" if v is None else str(v)
        if t[:1] in ("=", "+", "-", "@"):   # a leading = + - @ would be a formula in a spreadsheet
            t = "'" + t
        return '"' + t.replace('"', '""') + '"'

    def rupees(p: Any) -> str:
        return f"{int(p or 0) // 100}.{int(p or 0) % 100:02d}"

    lines = [f'# Stack19 invoices {start.isoformat()} to {end.isoformat()}{"" if live else " (TEST MODE: not real payments)"}',
             "number,kind,business,shop_gstin,subtotal_inr,gst_inr,total_inr,issued_at,buyer_state_code,sac,cgst_inr,sgst_inr,igst_inr,against_invoice"]
    for x in items:
        lines.append(",".join([cell(x["number"]), cell(x["kind"]), cell(x.get("business_name")), cell(x.get("shop_gstin")), rupees(x["subtotal_paise"]), rupees(x["gst_paise"]), rupees(x["total_paise"]), cell(x["issued_at"]),
                               cell(x.get("buyer_state_code")), cell(x.get("sac")), rupees(x.get("cgst_paise")), rupees(x.get("sgst_paise")), rupees(x.get("igst_paise")), cell(x.get("against_number"))]))
    return "\n".join(lines) + "\n"


class AdminRepository(Protocol):
    def me(self, token: str) -> dict[str, Any]: ...
    def businesses(self, token: str, q: str | None, limit: int, after: tuple[str, uuid.UUID] | None, sort: str = "name") -> dict[str, Any]: ...
    def open_access(self, token: str, tenant_id: uuid.UUID, scope: str, reason_code: str, reason_text: str | None) -> dict[str, Any]: ...
    def business(self, token: str, tenant_id: uuid.UUID, access_id: uuid.UUID) -> dict[str, Any]: ...
    def audit(self, token: str, tenant_id: uuid.UUID | None, staff_id: uuid.UUID | None, limit: int, before: tuple[datetime, uuid.UUID] | None, filters: AuditFilter | None = None) -> dict[str, Any]: ...
    def audit_export(self, token: str, tenant_id: uuid.UUID | None, staff_id: uuid.UUID | None, filters: AuditFilter) -> dict[str, Any]: ...
    def overview(self, token: str) -> dict[str, Any]: ...
    def search(self, token: str, q: str) -> dict[str, Any]: ...
    def tickets(self, token: str, status: str, limit: int) -> dict[str, Any]: ...
    def ticket_create(self, token: str, tenant_id: uuid.UUID, subject: str, channel: str, priority: str, assignee_id: uuid.UUID | None) -> dict[str, Any]: ...
    def assistant_pause(self, token: str, tenant_id: uuid.UUID, reason_code: str, reason_text: str | None) -> dict[str, Any]: ...
    def assistant_resume(self, token: str, tenant_id: uuid.UUID, reason_code: str, reason_text: str | None) -> dict[str, Any]: ...
    def ai_watch(self, token: str) -> list[dict[str, Any]]: ...
    def ai_limit(self, token: str, tenant_id: uuid.UUID, cap_paise: int | None, reason_code: str, reason_text: str) -> dict[str, Any]: ...
    def goodwill_credit(self, token: str, tenant_id: uuid.UUID, amount_paise: int, confirm_paise: int, reason_code: str, reason_text: str, key: str) -> dict[str, Any]: ...
    def unmask(self, token: str, tenant_id: uuid.UUID, access_id: uuid.UUID, reason_code: str, reason_text: str) -> dict[str, Any]: ...
    def ticket_get(self, token: str, ticket_id: uuid.UUID) -> dict[str, Any]: ...
    def ticket_reply(self, token: str, ticket_id: uuid.UUID, body: str, kind: str) -> dict[str, Any]: ...
    def ticket_status(self, token: str, ticket_id: uuid.UUID, status: str) -> dict[str, Any]: ...
    def ticket_assign(self, token: str, ticket_id: uuid.UUID, staff_id: uuid.UUID | None) -> dict[str, Any]: ...
    def canned_list(self, token: str, include_archived: bool) -> dict[str, Any]: ...
    def canned_save(self, token: str, canned_id: uuid.UUID, title: str, body: str, archived: bool) -> dict[str, Any]: ...
    def note_add(self, token: str, tenant_id: uuid.UUID, body: str) -> dict[str, Any]: ...
    def notes_list(self, token: str, tenant_id: uuid.UUID, limit: int) -> dict[str, Any]: ...
    def money_summary(self, token: str, start: str, end: str) -> dict[str, Any]: ...
    def money_invoices(self, token: str, start: str, end: str, limit: int, after: tuple[str, uuid.UUID] | None, kind: str | None = None, q: str | None = None) -> dict[str, Any]: ...
    def money_export(self, token: str, start: str, end: str) -> dict[str, Any]: ...
    def invoice_documents(self, token: str, start: str, end: str) -> dict[str, Any]: ...
    def payments_check_start(self, token: str) -> dict[str, Any]: ...
    def money_failed(self, token: str) -> dict[str, Any]: ...
    def usage_google(self, token: str) -> dict[str, Any]: ...
    def usage_summary(self, token: str, start: str, end: str, limit: int) -> dict[str, Any]: ...
    def alerts_list(self, token: str, include_acknowledged: bool) -> dict[str, Any]: ...
    def contact_requests(self, token: str, limit: int) -> dict[str, Any]: ...
    def early_access_requests(self, token: str, limit: int, after: tuple[str, uuid.UUID] | None) -> dict[str, Any]: ...
    def find_by_email(self, token: str, email: str) -> dict[str, Any]: ...
    def statement(self, token: str, tenant_id: uuid.UUID, start: str | None, end: str | None, limit: int, before: str | None) -> dict[str, Any]: ...
    def wallet_debit(self, token: str, tenant_id: uuid.UUID, amount_paise: int, confirm_paise: int, reason_code: str, reason_text: str, key: str) -> dict[str, Any]: ...
    def invoice_resend(self, token: str, tenant_id: uuid.UUID, number: str, reason_code: str, reason_text: str) -> dict[str, Any]: ...
    def credit_note(self, token: str, tenant_id: uuid.UUID, number: str, total_paise: int, reason_code: str, reason_text: str, key: str) -> dict[str, Any]: ...
    def webhook_failures(self, token: str, limit: int) -> dict[str, Any]: ...
    def alert_ack(self, token: str, alert_id: uuid.UUID) -> dict[str, Any]: ...
    def support_get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def support_set(self, token: str, tenant_id: uuid.UUID, require_ok: bool) -> dict[str, Any]: ...
    def support_approve(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...


class PostgrestAdminRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: Any = None) -> None:
        self._rpc = RpcClient(rest_url, anon_key, ERRORS, client=client)

    def close(self) -> None:
        self._rpc.close()

    def me(self, token: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_me", {})

    def businesses(self, token: str, q: str | None, limit: int, after: tuple[str, uuid.UUID] | None, sort: str = "name") -> dict[str, Any]:
        return self._rpc.object(token, "admin_businesses_list", {"p_q": q, "p_limit": limit, "p_after_name": after[0] if after else None, "p_after_id": str(after[1]) if after else None, "p_sort": sort})

    def overview(self, token: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_overview", {})

    def search(self, token: str, q: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_search", {"p_q": q})

    def tickets(self, token: str, status: str, limit: int) -> dict[str, Any]:
        return self._rpc.object(token, "admin_tickets_list", {"p_status": status, "p_limit": limit})

    def ticket_create(self, token: str, tenant_id: uuid.UUID, subject: str, channel: str, priority: str, assignee_id: uuid.UUID | None) -> dict[str, Any]:
        return self._rpc.object(token, "admin_ticket_create", {"p_tenant_id": str(tenant_id), "p_subject": subject, "p_channel": channel, "p_priority": priority, "p_assignee_id": str(assignee_id) if assignee_id else None})

    def assistant_pause(self, token: str, tenant_id: uuid.UUID, reason_code: str, reason_text: str | None) -> dict[str, Any]:
        return self._rpc.object(token, "admin_assistant_pause", {"p_tenant_id": str(tenant_id), "p_reason_code": reason_code, "p_reason_text": reason_text})

    def assistant_resume(self, token: str, tenant_id: uuid.UUID, reason_code: str, reason_text: str | None) -> dict[str, Any]:
        return self._rpc.object(token, "admin_assistant_resume", {"p_tenant_id": str(tenant_id), "p_reason_code": reason_code, "p_reason_text": reason_text})

    def ai_watch(self, token: str) -> list[dict[str, Any]]:
        return self._rpc.array(token, "admin_ai_watch", {})

    def ai_limit(self, token: str, tenant_id: uuid.UUID, cap_paise: int | None, reason_code: str, reason_text: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_ai_cap_raise", {"p_tenant_id": str(tenant_id), "p_cap_paise": cap_paise, "p_reason_code": reason_code, "p_reason_text": reason_text})

    def goodwill_credit(self, token: str, tenant_id: uuid.UUID, amount_paise: int, confirm_paise: int, reason_code: str, reason_text: str, key: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_goodwill_credit", {"p_tenant_id": str(tenant_id), "p_amount_paise": amount_paise, "p_confirm_paise": confirm_paise, "p_reason_code": reason_code, "p_reason_text": reason_text, "p_key": key})

    def unmask(self, token: str, tenant_id: uuid.UUID, access_id: uuid.UUID, reason_code: str, reason_text: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_business_unmask", {"p_tenant_id": str(tenant_id), "p_access_id": str(access_id), "p_reason_code": reason_code, "p_reason_text": reason_text})
    def ticket_get(self, token: str, ticket_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "admin_ticket_get", {"p_id": str(ticket_id)})

    def canned_list(self, token: str, include_archived: bool) -> dict[str, Any]:
        return self._rpc.object(token, "admin_canned_list", {"p_include_archived": include_archived})

    def canned_save(self, token: str, canned_id: uuid.UUID, title: str, body: str, archived: bool) -> dict[str, Any]:
        return self._rpc.object(token, "admin_canned_save", {"p_id": str(canned_id), "p_title": title, "p_body": body, "p_archived": archived})

    def note_add(self, token: str, tenant_id: uuid.UUID, body: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_note_add", {"p_tenant_id": str(tenant_id), "p_body": body})

    def notes_list(self, token: str, tenant_id: uuid.UUID, limit: int) -> dict[str, Any]:
        return self._rpc.object(token, "admin_notes_list", {"p_tenant_id": str(tenant_id), "p_limit": limit})

    def money_summary(self, token: str, start: str, end: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_money_summary", {"p_from": start, "p_to": end})

    def money_invoices(self, token: str, start: str, end: str, limit: int, after: tuple[str, uuid.UUID] | None, kind: str | None = None, q: str | None = None) -> dict[str, Any]:
        return self._rpc.object(token, "admin_money_invoices", {"p_from": start, "p_to": end, "p_limit": limit, "p_after_at": after[0] if after else None, "p_after_id": str(after[1]) if after else None, "p_kind": kind, "p_q": q})

    def money_export(self, token: str, start: str, end: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_money_export", {"p_from": start, "p_to": end})

    def payments_check_start(self, token: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_payments_check_start", {})

    def invoice_documents(self, token: str, start: str, end: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_invoice_documents", {"p_from": start, "p_to": end})

    def money_failed(self, token: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_money_failed", {})

    def usage_google(self, token: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_usage_google", {})

    def usage_summary(self, token: str, start: str, end: str, limit: int) -> dict[str, Any]:
        return self._rpc.object(token, "admin_usage_summary", {"p_from": start, "p_to": end, "p_limit": limit})

    def alerts_list(self, token: str, include_acknowledged: bool) -> dict[str, Any]:
        return self._rpc.object(token, "admin_alerts_list", {"p_include_acknowledged": include_acknowledged})

    def contact_requests(self, token: str, limit: int) -> dict[str, Any]:
        return self._rpc.object(token, "admin_contact_requests", {"p_limit": limit})

    def early_access_requests(self, token: str, limit: int, after: tuple[str, uuid.UUID] | None) -> dict[str, Any]:
        return self._rpc.object(token, "admin_early_access_requests", {"p_limit": limit, "p_after_at": after[0] if after else None, "p_after_id": str(after[1]) if after else None})

    def find_by_email(self, token: str, email: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_find_by_email", {"p_email": email})

    def statement(self, token: str, tenant_id: uuid.UUID, start: str | None, end: str | None, limit: int, before: str | None) -> dict[str, Any]:
        return self._rpc.object(token, "admin_statement", {"p_tenant_id": str(tenant_id), "p_from": start, "p_to": end, "p_limit": limit, "p_before": before})

    def wallet_debit(self, token: str, tenant_id: uuid.UUID, amount_paise: int, confirm_paise: int, reason_code: str, reason_text: str, key: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_wallet_debit", {"p_tenant_id": str(tenant_id), "p_amount_paise": amount_paise, "p_confirm_paise": confirm_paise, "p_reason_code": reason_code, "p_reason_text": reason_text, "p_key": key})

    def credit_note(self, token: str, tenant_id: uuid.UUID, number: str, total_paise: int, reason_code: str, reason_text: str, key: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_invoice_credit_note", {"p_tenant_id": str(tenant_id), "p_number": number, "p_total_paise": total_paise, "p_reason_code": reason_code, "p_reason_text": reason_text, "p_key": key})

    def invoice_resend(self, token: str, tenant_id: uuid.UUID, number: str, reason_code: str, reason_text: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_invoice_resend", {"p_tenant_id": str(tenant_id), "p_number": number, "p_reason_code": reason_code, "p_reason_text": reason_text})

    def webhook_failures(self, token: str, limit: int) -> dict[str, Any]:
        return self._rpc.object(token, "admin_webhook_failures", {"p_limit": limit})

    def alert_ack(self, token: str, alert_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "admin_alert_ack", {"p_id": str(alert_id)})

    def ticket_reply(self, token: str, ticket_id: uuid.UUID, body: str, kind: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_ticket_reply", {"p_id": str(ticket_id), "p_body": body, "p_kind": kind})

    def ticket_status(self, token: str, ticket_id: uuid.UUID, status: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_ticket_status", {"p_id": str(ticket_id), "p_status": status})

    def ticket_assign(self, token: str, ticket_id: uuid.UUID, staff_id: uuid.UUID | None) -> dict[str, Any]:
        return self._rpc.object(token, "admin_ticket_assign", {"p_id": str(ticket_id), "p_staff": str(staff_id) if staff_id else None})

    def open_access(self, token: str, tenant_id: uuid.UUID, scope: str, reason_code: str, reason_text: str | None) -> dict[str, Any]:
        return self._rpc.object(token, "admin_access_open", {"p_tenant_id": str(tenant_id), "p_scope": scope, "p_reason_code": reason_code, "p_reason_text": reason_text})

    def business(self, token: str, tenant_id: uuid.UUID, access_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "admin_business_get", {"p_tenant_id": str(tenant_id), "p_access_id": str(access_id)})

    def audit(self, token: str, tenant_id: uuid.UUID | None, staff_id: uuid.UUID | None, limit: int, before: tuple[datetime, uuid.UUID] | None, filters: AuditFilter | None = None) -> dict[str, Any]:
        args: dict[str, Any] = {"p_tenant_id": str(tenant_id) if tenant_id else None, "p_staff_id": str(staff_id) if staff_id else None, "p_limit": limit,
                                "p_before_at": before[0].isoformat() if before else None, "p_before_id": str(before[1]) if before else None}
        if filters is not None and not filters.empty:   # (19 Dec 2026) the four filters are sent only when one is used: the call stays the old five-parameter call otherwise
            args.update(filters.args())
        return self._rpc.object(token, "admin_audit_list", args)

    def audit_export(self, token: str, tenant_id: uuid.UUID | None, staff_id: uuid.UUID | None, filters: AuditFilter) -> dict[str, Any]:
        return self._rpc.object(token, "admin_audit_export", {"p_tenant_id": str(tenant_id) if tenant_id else None, "p_staff_id": str(staff_id) if staff_id else None, **filters.args()})

    def support_get(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "support_access_get", {"p_tenant_id": str(tenant_id)})

    def support_set(self, token: str, tenant_id: uuid.UUID, require_ok: bool) -> dict[str, Any]:
        return self._rpc.object(token, "support_access_set", {"p_tenant_id": str(tenant_id), "p_require_ok": require_ok})

    def support_approve(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "support_access_approve", {"p_tenant_id": str(tenant_id)})


IST = timezone(timedelta(hours=5, minutes=30))
AUDIT_CSV_COLUMNS = ["at", "staff_name", "staff_id", "action", "tenant_id", "scope", "reason_code", "reason_text", "target_kind", "target_id", "customer_visible"]


@dataclass(frozen=True)
class AuditFilter:
    """The staff log's filters (19 Dec 2026): any of these action words, India days from and to (both inclusive), one target kind. The database checks the words again."""
    actions: tuple[str, ...] = ()
    start: date | None = None
    end: date | None = None
    target_kind: str | None = None

    @property
    def empty(self) -> bool:
        return not self.actions and self.start is None and self.end is None and self.target_kind is None

    def args(self) -> dict[str, Any]:
        return {"p_actions": list(self.actions) or None,
                "p_from": datetime.combine(self.start, time(0), IST).isoformat() if self.start else None,
                "p_to": datetime.combine(self.end + timedelta(days=1), time(0), IST).isoformat() if self.end else None,   # the end day is included: the database's p_to is exclusive
                "p_target_kind": self.target_kind}


def _audit_csv(items: list[dict[str, Any]]) -> str:
    def cell(v: Any) -> str:
        t = "" if v is None else str(v)
        if t[:1] in ("=", "+", "-", "@"):   # a leading = + - @ would be a formula in a spreadsheet
            t = "'" + t
        return '"' + t.replace('"', '""') + '"'

    lines = [",".join(AUDIT_CSV_COLUMNS)]
    lines += [",".join(cell(x.get(c)) for c in AUDIT_CSV_COLUMNS) for x in items]
    return "\n".join(lines) + "\n"


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


Role = Literal["owner", "support", "finance", "viewer"]
BusinessStatus = Literal["not_live", "in_training", "live", "paused"]
ReasonCode = Literal["support_ticket", "customer_asked", "privacy_request", "incident", "billing_dispute", "other"]


class MeOut(_Out):
    staff_id: uuid.UUID
    name: str
    role: Role
    second_factor: bool
    session_idle_limit_minutes: int


class BusinessRowOut(_Out):
    tenant_id: uuid.UUID
    name: str
    demo: bool
    business_type: str | None
    plan: str                      # "none" | "payg" | "sales_assistant" | "sales_lead_finder"
    plan_name: str                 # "Sales Assistant + Lead Finder", or "No plan"
    town: str | None
    balance_paise: int
    balance_text: str              # "₹1,550"
    status: BusinessStatus
    signup_at: datetime
    last_activity_at: datetime | None
    held_by_support: bool = False  # Stack19 support paused the assistant (the shop cannot go live again until support resumes): "Paused by support" vs "paused by the shop"


class BusinessesOut(_Out):
    items: list[BusinessRowOut]
    next_cursor: str | None


TicketChannel = Literal["phone", "whatsapp", "chat", "email", "app"]   # `app`: the shop asked from inside the app (support_request_create)
StaffChannel = Literal["phone", "whatsapp", "chat", "email"]            # what staff may log by hand: `app` is only the shop's own
TicketPriority = Literal["urgent", "high", "normal"]
TicketStatus = Literal["open", "waiting", "closed"]
HealthState = Literal["healthy", "degraded", "down", "unknown"]


class AssigneeOut(_Out):
    id: uuid.UUID
    name: str | None
    role: Literal["owner", "support", "finance"] | None = None   # on a ticket's assignee and on thread / note authors


class TicketOut(_Out):
    id: uuid.UUID
    tenant_id: uuid.UUID
    business_name: str
    subject: str
    channel: TicketChannel
    priority: TicketPriority
    status: TicketStatus
    created_at: datetime
    last_message_at: datetime
    waiting_minutes: int           # since the last message: the screen draws "12 min", "1 h"
    assignee: AssigneeOut | None
    respond_by: datetime | None = None   # urgent 1 h, high 4 h, normal 24 h from the ticket's creation (migration 998022)
    respond_in_minutes: int | None = None   # negative = late; null for a closed ticket


class AssistantHoldIn(_Out):
    reason_code: ReasonCode
    reason_text: str | None = Field(default=None, min_length=3, max_length=300)


class AiWatchItemOut(_Out):
    tenant_id: uuid.UUID
    name: str
    payer: bool
    day_spend_paise: int
    day_pause_paise: int
    day_percent: int | None = None
    paused: bool
    has_override: bool


class AiWatchOut(_Out):
    items: list[AiWatchItemOut]


class AiLimitIn(_Out):
    """The workspace's own AI day limit in whole rupees (0 to 500), or null to go back to the plan's level; a reason in words is always needed."""
    day_rupees: int | None = Field(default=None, ge=0, le=500)
    reason_code: ReasonCode
    reason_text: str = Field(min_length=3, max_length=300)


class AiLimitOut(_Out):
    tenant_id: uuid.UUID
    day_pause_paise: int


class CannedIn(_Out):
    title: str = Field(min_length=3, max_length=60)
    body: str = Field(min_length=1, max_length=2000)
    archived: bool = False


class CannedOut(_Out):
    id: uuid.UUID
    title: str
    body: str
    archived: bool


class CannedListOut(_Out):
    items: list[CannedOut]


class NoteIn(_Out):
    body: str = Field(min_length=1, max_length=1000)


class NoteOut(_Out):
    id: uuid.UUID
    at: datetime
    staff: AssigneeOut
    body: str


class NotesOut(_Out):
    items: list[NoteOut]


class PlanCountOut(_Out):
    plan_id: str
    plan_name: str
    count: int
    mrr_paise: int
    mrr_text: str


class MovementOut(_Out):
    recorded_since: datetime | None   # plan changes are recorded from this moment on (no back-fill): before it the numbers are zero because nothing was written, not because nothing happened
    new: int
    upgrades: int
    downgrades: int
    cancellations: int
    mrr_delta_paise: int
    mrr_delta_text: str


class AmountsOut(_Out):
    count: int
    subtotal_paise: int = 0
    gst_paise: int = 0
    total_paise: int
    total_text: str


class FailedCountsOut(_Out):
    charges_failed: int
    halted: int
    past_due_now: int


class MoneySummaryOut(_Out):
    period_from: date
    period_to: date
    mrr_paise: int
    mrr_text: str
    active_by_plan: list[PlanCountOut]
    movement: MovementOut
    topups: AmountsOut
    subscription_invoices: AmountsOut
    refunds: AmountsOut
    goodwill: AmountsOut
    failed_payments: FailedCountsOut
    test_mode: bool = True   # payments are in provider test mode until the owner turns real billing on


InvoiceKind = Literal["subscription", "topup", "payg_fee", "credit_note"]


class MoneyInvoiceOut(_Out):
    id: uuid.UUID
    number: str
    kind: InvoiceKind
    tenant_id: uuid.UUID
    business_name: str
    shop_gstin: str | None
    buyer_state_code: str | None = None
    subtotal_paise: int
    cgst_paise: int = 0
    sgst_paise: int = 0
    igst_paise: int = 0
    gst_paise: int
    total_paise: int
    total_text: str
    issued_at: datetime
    against_number: str | None = None   # a credit note: the invoice it reduces
    credit_notes: list[str] = []   # an invoice: the notes raised against it
    credited_paise: int = 0
    creditable_paise: int = 0   # what a further credit note may be at most (including GST)


class MoneySumOut(_Out):
    subtotal_paise: int
    cgst_paise: int
    sgst_paise: int
    igst_paise: int
    gst_paise: int
    total_paise: int


class MoneyCountedSumOut(MoneySumOut):
    count: int


class MoneyTotalsOut(_Out):
    invoices: MoneyCountedSumOut
    credit_notes: MoneyCountedSumOut
    net: MoneySumOut


class MoneyInvoicesOut(_Out):
    items: list[MoneyInvoiceOut]
    next_cursor: str | None
    totals: MoneyTotalsOut | None = None   # of the whole filtered period, not of this page


class FailedPaymentOut(_Out):
    tenant_id: uuid.UUID
    business_name: str
    plan_name: str
    status: Literal["active", "past_due", "cancelled"]
    failures_30d: int
    last_failed_at: datetime | None
    period_end: datetime


class FailedPaymentsOut(_Out):
    items: list[FailedPaymentOut]


class GoogleSkuOut(_Out):
    unit: Literal["search_ids", "search_pro", "search_enterprise", "details_pro", "details_enterprise"]
    label: str
    tier: Literal["essentials", "pro", "enterprise"]
    used: int
    free_cap: int
    alert_percent: int
    percent: float
    state: Literal["ok", "warn", "over"]   # warn = the alert percentage reached; over = the free cap is used up (new requests of this kind are held until the 1st)
    estimated_overage_paise: int           # what the requests beyond the free cap WOULD cost (an estimate; the API stops at the cap, so this is normally 0)


class GoogleUsageOut(_Out):
    month_starts: date
    resets_on: date
    items: list[GoogleSkuOut]


class UsageProviderOut(_Out):
    provider: str
    role: str
    cost_paise: int
    cost_text: str
    units: dict[str, float]


class UsageBusinessOut(_Out):
    tenant_id: uuid.UUID
    name: str
    demo: bool
    revenue_paise: int
    cost_paise: int
    margin_paise: int
    negative_margin: bool
    minutes: float
    messages_sent: int
    lead_searches: int
    ai_tokens: int
    by_provider: dict[str, int]


class UsageTotalsOut(_Out):
    revenue_paise: int
    cost_paise: int
    margin_paise: int
    margin_percent: float | None
    revenue_text: str
    cost_text: str
    margin_text: str


class UsageSummaryOut(_Out):
    period_from: date
    period_to: date
    costs_recorded_since: datetime | None
    totals: UsageTotalsOut
    providers: list[UsageProviderOut]
    businesses: list[UsageBusinessOut]


AlertKind = Literal["google_cap", "credential_expiry", "plivo_balance", "worker_stale", "quiet_line", "wallet_low", "webhook_failing", "kyc_pending", "abandoned_calls", "complaints_paused", "no_free_channels", "number_setup_stuck", "channel_wait_long", "voicelink_supply", "webhooks_failing", "refund_without_credit_note", "paid_nothing_granted", "provider_expiring", "telephony_setting", "recording_deletion", "extra_channel", "other"]
ALERT_KINDS: frozenset[str] = frozenset(get_args(AlertKind))


class AlertOut(_Out):
    id: uuid.UUID
    kind: AlertKind   # "other": a kind this API does not know yet (a newer database); it never breaks the list
    severity: Literal["warn", "over"]
    title: str
    detail: str | None
    created_at: datetime
    acknowledged: bool


class AlertsOut(_Out):
    items: list[AlertOut]


class AlertAckOut(_Out):
    id: uuid.UUID
    acknowledged: bool


class UnmaskIn(_Out):
    access_id: uuid.UUID                                     # the business access opened with the FIRST reason
    reason_code: ReasonCode
    reason_text: str = Field(min_length=3, max_length=300)   # the SECOND reason, always in words


class UnmaskedCallOut(_Out):
    id: uuid.UUID
    customer: str | None
    customer_phone: str | None


class UnmaskedChatOut(_Out):
    lead_id: uuid.UUID
    customer: str | None
    customer_phone: str | None


class UnmaskOut(_Out):
    recent_calls: list[UnmaskedCallOut]
    recent_chats: list[UnmaskedChatOut]


class GoodwillIn(_Out):
    amount_paise: int = Field(ge=100, le=100_000)           # Rs 1 to Rs 1,000 a time
    confirm_paise: int                                       # the amount typed a second time: it must be the same
    reason_code: ReasonCode
    reason_text: str = Field(min_length=3, max_length=300)   # money always needs words
    idempotency_key: str = Field(pattern=r"^[A-Za-z0-9_-]{8,64}$")   # one per click: a retry never credits twice


class ResendIn(_Out):
    reason_code: ReasonCode
    reason_text: str = Field(min_length=3, max_length=300)


class CreditNoteIn(_Out):
    total_paise: int = Field(gt=0, le=100_000_000_00)   # the note's total INCLUDING GST
    reason_code: ReasonCode
    reason_text: str = Field(min_length=3, max_length=300)
    idempotency_key: str = Field(pattern=r"^[A-Za-z0-9_-]{8,64}$")   # one per note: a retry never raises a second one; for a refund made at the payment provider use "cf<its refund id>"


class CreditNoteOut(_Out):
    number: str
    total_paise: int
    gst_paise: int
    against_number: str
    replayed: bool


class GoodwillOut(_Out):
    credited_paise: int
    credited_text: str
    balance_paise: int
    balance_text: str
    replayed: bool


class TicketMessageOut(_Out):
    id: uuid.UUID
    kind: Literal["reply", "note", "request"]   # `request`: the shop's own words, with no staff behind them
    at: datetime
    staff: AssigneeOut | None
    body: str
    delivered: bool   # False until the shop-facing Help / e-mail delivery exists (E15): said honestly; a note is never delivered

    @field_validator("staff", mode="before")
    @classmethod
    def _nobody(cls, value: Any) -> Any:
        """The database sends {id: null, name: null, role: null} for a message no staff member wrote."""
        return None if isinstance(value, dict) and value.get("id") is None else value


class ReasonPrefillOut(_Out):
    reason_code: Literal["support_ticket"]
    reason_text: str


class TicketThreadOut(TicketOut):
    messages: list[TicketMessageOut]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def reason_prefill(self) -> ReasonPrefillOut:
        """What "Open business" asks as its reason, filled in from the ticket (the staff may change it)."""
        return ReasonPrefillOut(reason_code="support_ticket", reason_text=f"Ticket: {self.subject}"[:300])


class TicketReplyIn(_Out):
    body: str = Field(min_length=1, max_length=4000)
    kind: Literal["reply", "note"] = "reply"


class TicketStatusIn(_Out):
    status: TicketStatus


class TicketAssignIn(_Out):
    staff_id: uuid.UUID | None


class TicketsOut(_Out):
    items: list[TicketOut]
    total: int


class TicketIn(_Out):
    tenant_id: uuid.UUID
    subject: str = Field(min_length=3, max_length=140)
    channel: StaffChannel
    priority: TicketPriority = "normal"
    assignee_id: uuid.UUID | None = None


class BadgesOut(_Out):
    businesses: int
    support_open: int
    health_issues: int
    compliance_open: int
    alerts_open: int = 0   # alerts nobody has acknowledged (the menu's Alerts count)
    worker_stopped: bool = False   # the background worker has not reported for a while (the top bar shows it whether or not the alert was acknowledged; only the roles that may see that alert get true)


class MrrOut(_Out):
    paise: int
    text: str
    change_percent: float | None   # null until there is a month of history to compare with


class ActiveBusinessesOut(_Out):
    count: int
    added_this_week: int
    on_free_start: int             # businesses that only have the free start (the old "in trial")


class CallsTodayOut(_Out):
    count: int
    connected_percent: float | None


class GrossMarginOut(_Out):
    percent: float | None          # null while there is no revenue this month
    revenue_paise: int
    revenue_text: str
    cost_paise: int
    cost_text: str
    costs_recorded_since: datetime | None   # provider costs are recorded from this moment on (no back-fill)


class KpisOut(_Out):
    mrr: MrrOut | None             # owner and finance only
    active_businesses: ActiveBusinessesOut
    calls_today: CallsTodayOut
    gross_margin: GrossMarginOut | None


class SupportQueueOut(_Out):
    total_open: int
    items: list[TicketOut]


class HealthComponentOut(_Out):
    key: Literal["api", "phone_calls", "whatsapp", "voice", "database", "payments", "worker"]
    label: str
    state: HealthState             # "unknown" = not measured yet (never guessed)
    note: str | None


class HealthOut(_Out):
    components: list[HealthComponentOut]
    issues: int


class ProviderCostOut(_Out):
    provider: Literal["cartesia", "sarvam", "plivo", "voicelink", "anthropic", "meta", "google"]
    role: Literal["voice", "speech_to_text", "calls_and_numbers", "ai_model", "whatsapp", "lead_search"]
    cost_paise: int
    cost_text: str


class CostsOut(_Out):
    period_start: datetime
    revenue_paise: int
    revenue_text: str
    cost_paise: int
    cost_text: str
    margin_paise: int
    margin_text: str
    providers: list[ProviderCostOut]


class EnvironmentOut(_Out):
    key: Literal["staging", "production"]
    label: str                     # "Staging · test data"; empty in production


ENVIRONMENT_LABELS = {"staging": "Staging · test data", "production": ""}


class OverviewOut(_Out):
    generated_at: datetime
    role: Role
    environment: EnvironmentOut
    badges: BadgesOut
    kpis: KpisOut | None   # a viewer gets only the frame (role, environment, time): the pages they may open are the analysis ones
    support_queue: SupportQueueOut | None   # owner and support only
    health: HealthOut | None
    businesses: list[BusinessRowOut]
    costs_this_month: CostsOut | None       # owner and finance only


class InvoiceHitOut(_Out):
    number: str
    kind: str
    tenant_id: uuid.UUID
    business_name: str
    total_paise: int
    total_text: str
    issued_at: datetime


class SearchOut(_Out):
    businesses: list[BusinessRowOut]
    invoices: list[InvoiceHitOut]
    tickets: list[TicketOut]


class AccessIn(_Out):
    tenant_id: uuid.UUID
    scope: Literal["profile", "billing"] = "profile"
    reason_code: ReasonCode = Field(description="support_ticket: the shop wrote to support; customer_asked: the shop asked in the app or by phone; privacy_request: a data request; incident: a technical problem on our side; billing_dispute: ONLY a real disagreement about a charge (the shop sees 'a billing question'); other: anything else, explained in the text")
    reason_text: str = Field(min_length=3, max_length=300, description="Always required: the shop sees it next to 'Stack19 support viewed your account'")


class AccessOut(_Out):
    access_id: uuid.UUID
    tenant_id: uuid.UUID
    scope: Literal["profile", "billing"]
    expires_at: datetime


class SetupOut(_Out):
    business_name: bool
    phone_number: bool
    voice_saved: bool
    rules_saved: bool


class PhoneNumberOut(_Out):
    number: str
    label: str | None
    inbound_on: bool


class WhatsappOut(_Out):
    connected: bool
    status: str | None
    display_phone: str | None
    connected_at: datetime | None


class Numbers30dOut(_Out):
    calls: int
    call_minutes: float
    messages_sent: int
    leads: int
    quotes: int
    visits: int


class RecentCallOut(_Out):
    id: uuid.UUID
    at: datetime
    direction: str
    state: str | None
    duration_s: int | None
    outcome: str | None
    customer: str | None           # masked: "P•••••• N••••"
    customer_phone: str | None     # masked: "+•• ••••• ••210"


class RecentChatOut(_Out):
    lead_id: uuid.UUID
    last_at: datetime
    customer: str | None
    customer_phone: str | None


class BusinessDetailOut(_Out):
    business: BusinessRowOut
    setup: SetupOut
    phone_numbers: list[PhoneNumberOut]
    whatsapp: WhatsappOut
    numbers_30d: Numbers30dOut
    recent_calls: list[RecentCallOut]
    recent_chats: list[RecentChatOut]
    support_view: bool = True      # the screen shows a "support view" banner and no edit control


class AuditStaffOut(_Out):
    id: uuid.UUID
    name: str | None


class AuditItemOut(_Out):
    id: uuid.UUID
    at: datetime
    staff: AuditStaffOut
    action: str
    tenant_id: uuid.UUID | None
    scope: str | None
    reason_code: str | None
    reason_text: str | None
    target_kind: str | None
    target_id: str | None
    customer_visible: bool


class AuditOut(_Out):
    items: list[AuditItemOut]
    next_cursor: str | None


class SupportAccessOut(_Out):
    require_ok: bool
    approved_until: datetime | None


class SupportAccessIn(_Out):
    require_ok: bool


class EarlyAccessRowOut(_Out):
    """One person who asked for early access. By design there is NO phone number, e-mail address or contact key here (the database function never selects them)."""
    id: uuid.UUID
    name: str
    business_type: str
    city: str
    language: str
    created_at: datetime
    hello_sent: bool               # the hello e-mail to our own inbox went out for this entry
    status: Literal["new", "reached", "set_up", "closed"] = "new"   # the staff status (migration 20261231998020; "new" from an older database)


class EarlyAccessCountOut(_Out):
    key: str
    count: int


class EarlyAccessOut(_Out):
    items: list[EarlyAccessRowOut]
    next_cursor: str | None
    total: int
    hello_pending: int
    by_business_type: list[EarlyAccessCountOut]
    by_language: list[EarlyAccessCountOut]


def _enc(d: dict[str, Any]) -> str:
    return base64.urlsafe_b64encode(json.dumps(d, separators=(",", ":")).encode()).decode().rstrip("=")


def _dec(c: str) -> dict[str, Any]:
    try:
        d = json.loads(base64.urlsafe_b64decode(c + "=" * (-len(c) % 4)))
    except (ValueError, UnicodeDecodeError):
        raise BadCursorError(c) from None
    if not isinstance(d, dict):
        raise BadCursorError(c)
    return d


class BadCursorError(ValueError):
    """The cursor is not one this API made."""


def _row(r: dict[str, Any]) -> BusinessRowOut:
    return BusinessRowOut(tenant_id=r["tenant_id"], name=r["name"], demo=bool(r.get("demo")), business_type=r.get("business_type"), plan=r["plan"], plan_name=r.get("plan_name") or "No plan", town=r.get("town"), balance_paise=int(r["balance_paise"]),
                          balance_text=inr(int(r["balance_paise"])), status=r["status"], signup_at=r["signup_at"], last_activity_at=r.get("last_activity_at"), held_by_support=bool(r.get("held_by_support")))


class AdminService:
    def __init__(self, repo: AdminRepository, environment: str = "production") -> None:
        self._repo = repo
        self._environment: Literal["staging", "production"] = "staging" if environment == "staging" else "production"

    def me(self, token: str) -> MeOut:
        return MeOut.model_validate(self._repo.me(token))

    def businesses(self, token: str, q: str | None, limit: int, cursor: str | None, sort: str = "name") -> BusinessesOut:
        after: tuple[str, uuid.UUID] | None = None
        if cursor:
            d = _dec(cursor)
            try:
                after = (str(d["n"]), uuid.UUID(str(d["i"])))
            except (KeyError, ValueError):
                raise BadCursorError(cursor) from None
        got = self._repo.businesses(token, q, limit, after, sort)
        nxt = got.get("next")
        return BusinessesOut(items=[_row(r) for r in got["items"]], next_cursor=_enc({"n": nxt["after_name"], "i": nxt["after_id"]}) if nxt else None)

    def open_access(self, token: str, body: AccessIn) -> AccessOut:
        return AccessOut.model_validate(self._repo.open_access(token, body.tenant_id, body.scope, body.reason_code, body.reason_text))

    def business(self, token: str, tenant_id: uuid.UUID, access_id: uuid.UUID) -> BusinessDetailOut:
        d = self._repo.business(token, tenant_id, access_id)
        return BusinessDetailOut(business=_row(d["business"]), setup=SetupOut.model_validate(d["setup"]), phone_numbers=[PhoneNumberOut.model_validate(x) for x in d["phone_numbers"]],
                                 whatsapp=WhatsappOut.model_validate(d["whatsapp"]), numbers_30d=Numbers30dOut.model_validate(d["numbers_30d"]),
                                 recent_calls=[RecentCallOut.model_validate(x) for x in d["recent_calls"]], recent_chats=[RecentChatOut.model_validate(x) for x in d["recent_chats"]])

    def audit(self, token: str, tenant_id: uuid.UUID | None, staff_id: uuid.UUID | None, limit: int, cursor: str | None, filters: AuditFilter | None = None) -> AuditOut:
        before: tuple[datetime, uuid.UUID] | None = None
        if cursor:
            d = _dec(cursor)
            try:
                before = (datetime.fromisoformat(str(d["t"])), uuid.UUID(str(d["i"])))
            except (KeyError, ValueError):
                raise BadCursorError(cursor) from None
        got = self._repo.audit(token, tenant_id, staff_id, limit, before, filters)
        nxt = got.get("next")
        return AuditOut(items=[AuditItemOut.model_validate(x) for x in got["items"]], next_cursor=_enc({"t": nxt["before_at"], "i": nxt["before_id"]}) if nxt else None)

    def audit_csv(self, token: str, tenant_id: uuid.UUID | None, staff_id: uuid.UUID | None, filters: AuditFilter) -> tuple[str, bool]:
        """The filtered staff log as CSV (owner): the fields of the list and nothing more, newest first, at most 5,000 rows (the second value says there were more). Formula characters are defused."""
        got = self._repo.audit_export(token, tenant_id, staff_id, filters)
        return _audit_csv(got["items"]), bool(got.get("truncated"))

    def support_get(self, token: str, tenant_id: uuid.UUID) -> SupportAccessOut:
        return SupportAccessOut.model_validate(self._repo.support_get(token, tenant_id))

    def support_set(self, token: str, tenant_id: uuid.UUID, require_ok: bool) -> SupportAccessOut:
        return SupportAccessOut.model_validate(self._repo.support_set(token, tenant_id, require_ok))

    def support_approve(self, token: str, tenant_id: uuid.UUID) -> SupportAccessOut:
        return SupportAccessOut.model_validate(self._repo.support_approve(token, tenant_id))

    def _alerts_read(self, token: str) -> tuple[int, dict[str, Any] | None]:
        """One read for the Overview's two alert facts: how many alerts nobody has acknowledged, and the worker-stopped alert if there is one (acknowledged or not: a stopped worker stays on the top bar).
        A failure counts as none: the Overview never fails for a badge."""
        try:
            items = list(self._repo.alerts_list(token, True).get("items") or [])
        except RepositoryError:
            return 0, None
        return len([a for a in items if not a.get("acknowledged")]), next((a for a in items if a.get("kind") == "worker_stale"), None)

    def overview(self, token: str) -> OverviewOut:
        if self._repo.me(token)["role"] == "viewer":
            return OverviewOut(generated_at=datetime.now(UTC), role="viewer", environment=EnvironmentOut(key=self._environment, label=ENVIRONMENT_LABELS[self._environment]),
                               badges=BadgesOut(businesses=0, support_open=0, health_issues=0, compliance_open=0), kpis=None, support_queue=None, health=None, businesses=[], costs_this_month=None)
        d = self._repo.overview(token)
        k = d["kpis"]
        mrr = k.get("mrr")
        gm = k.get("gross_margin")
        q = d.get("support_queue")
        c = d.get("costs_this_month")
        alerts_open, stale = self._alerts_read(token)
        components = [HealthComponentOut.model_validate(x) for x in d["health"]["components"]]
        issues = int(d["health"]["issues"])
        if stale is not None:
            # the worker cannot warn about its own death, so the top bar says it (the same words as the alert's detail)
            components.append(HealthComponentOut(key="worker", label="Background worker", state="down", note=str(stale.get("detail") or "The background worker has stopped")))
            issues += 1
        return OverviewOut(
            generated_at=d["generated_at"], role=d["role"], environment=EnvironmentOut(key=self._environment, label=ENVIRONMENT_LABELS[self._environment]), badges=BadgesOut.model_validate({**d["badges"], "alerts_open": alerts_open, "worker_stopped": stale is not None}),
            kpis=KpisOut(
                mrr=MrrOut(paise=int(mrr["paise"]), text=inr(int(mrr["paise"])), change_percent=mrr.get("change_percent")) if mrr else None,
                active_businesses=ActiveBusinessesOut.model_validate(k["active_businesses"]), calls_today=CallsTodayOut.model_validate(k["calls_today"]),
                gross_margin=GrossMarginOut(percent=gm.get("percent"), revenue_paise=int(gm["revenue_paise"]), revenue_text=inr(int(gm["revenue_paise"])), cost_paise=int(gm["cost_paise"]),
                                            cost_text=inr(int(gm["cost_paise"])), costs_recorded_since=gm.get("costs_recorded_since")) if gm else None),
            support_queue=SupportQueueOut(total_open=int(q["total_open"]), items=[TicketOut.model_validate(x) for x in q["items"]]) if q else None,
            health=HealthOut(components=components, issues=issues),
            businesses=[_row(r) for r in d["businesses"]],
            costs_this_month=CostsOut(
                period_start=c["period_start"], revenue_paise=int(c["revenue_paise"]), revenue_text=inr(int(c["revenue_paise"])), cost_paise=int(c["cost_paise"]), cost_text=inr(int(c["cost_paise"])),
                margin_paise=int(c["margin_paise"]), margin_text=inr(int(c["margin_paise"])),
                providers=[ProviderCostOut(provider=x["provider"], role=x["role"], cost_paise=int(x["cost_paise"]), cost_text=inr(int(x["cost_paise"]))) for x in c["providers"]]) if c else None)

    def search(self, token: str, q: str) -> SearchOut:
        d = self._repo.search(token, q)
        return SearchOut(businesses=[_row(r) for r in d["businesses"]],
                         invoices=[InvoiceHitOut(number=i["number"], kind=i["kind"], tenant_id=i["tenant_id"], business_name=i["business_name"], total_paise=int(i["total_paise"]),
                                                 total_text=inr(int(i["total_paise"])), issued_at=i["issued_at"]) for i in d["invoices"]],
                         tickets=[TicketOut.model_validate(x) for x in d["tickets"]])

    def tickets(self, token: str, status: str, limit: int) -> TicketsOut:
        d = self._repo.tickets(token, status, limit)
        return TicketsOut(items=[TicketOut.model_validate(x) for x in d["items"]], total=int(d["total"]))

    def ticket_create(self, token: str, body: TicketIn) -> TicketOut:
        return TicketOut.model_validate(self._repo.ticket_create(token, body.tenant_id, body.subject, body.channel, body.priority, body.assignee_id))

    def assistant_pause(self, token: str, tenant_id: uuid.UUID, body: AssistantHoldIn) -> BusinessRowOut:
        return _row(self._repo.assistant_pause(token, tenant_id, body.reason_code, body.reason_text))

    def assistant_resume(self, token: str, tenant_id: uuid.UUID, body: AssistantHoldIn) -> BusinessRowOut:
        return _row(self._repo.assistant_resume(token, tenant_id, body.reason_code, body.reason_text))

    def ai_watch(self, token: str) -> AiWatchOut:
        return AiWatchOut(items=[AiWatchItemOut.model_validate(x) for x in self._repo.ai_watch(token)])

    def ai_limit(self, token: str, tenant_id: uuid.UUID, body: AiLimitIn) -> AiLimitOut:
        cap = None if body.day_rupees is None else body.day_rupees * 100
        return AiLimitOut.model_validate(self._repo.ai_limit(token, tenant_id, cap, body.reason_code, body.reason_text))

    def goodwill_credit(self, token: str, tenant_id: uuid.UUID, body: GoodwillIn) -> GoodwillOut:
        d = self._repo.goodwill_credit(token, tenant_id, body.amount_paise, body.confirm_paise, body.reason_code, body.reason_text, body.idempotency_key)
        return GoodwillOut(credited_paise=int(d["credited_paise"]), credited_text=inr(int(d["credited_paise"])), balance_paise=int(d["balance_paise"]), balance_text=inr(int(d["balance_paise"])), replayed=bool(d["replayed"]))

    def unmask(self, token: str, tenant_id: uuid.UUID, body: UnmaskIn) -> UnmaskOut:
        d = self._repo.unmask(token, tenant_id, body.access_id, body.reason_code, body.reason_text)
        return UnmaskOut(recent_calls=[UnmaskedCallOut.model_validate(x) for x in d["recent_calls"]], recent_chats=[UnmaskedChatOut.model_validate(x) for x in d["recent_chats"]])
    def ticket_get(self, token: str, ticket_id: uuid.UUID) -> TicketThreadOut:
        return TicketThreadOut.model_validate(self._repo.ticket_get(token, ticket_id))

    def ticket_reply(self, token: str, ticket_id: uuid.UUID, body: TicketReplyIn) -> TicketThreadOut:
        return TicketThreadOut.model_validate(self._repo.ticket_reply(token, ticket_id, body.body, body.kind))

    def ticket_status(self, token: str, ticket_id: uuid.UUID, body: TicketStatusIn) -> TicketThreadOut:
        return TicketThreadOut.model_validate(self._repo.ticket_status(token, ticket_id, body.status))

    def ticket_assign(self, token: str, ticket_id: uuid.UUID, body: TicketAssignIn) -> TicketThreadOut:
        return TicketThreadOut.model_validate(self._repo.ticket_assign(token, ticket_id, body.staff_id))

    def canned_list(self, token: str, include_archived: bool) -> CannedListOut:
        return CannedListOut(items=[CannedOut.model_validate(x) for x in self._repo.canned_list(token, include_archived)["items"]])

    def canned_save(self, token: str, canned_id: uuid.UUID, body: CannedIn) -> CannedOut:
        return CannedOut.model_validate(self._repo.canned_save(token, canned_id, body.title, body.body, body.archived))

    def note_add(self, token: str, tenant_id: uuid.UUID, body: NoteIn) -> NoteOut:
        return NoteOut.model_validate(self._repo.note_add(token, tenant_id, body.body))

    def notes_list(self, token: str, tenant_id: uuid.UUID, limit: int) -> NotesOut:
        return NotesOut(items=[NoteOut.model_validate(x) for x in self._repo.notes_list(token, tenant_id, limit)["items"]])

    def money_summary(self, token: str, start: date, end: date) -> MoneySummaryOut:
        d = self._repo.money_summary(token, start.isoformat(), end.isoformat())

        def amounts(x: dict[str, Any]) -> AmountsOut:
            return AmountsOut(count=int(x["count"]), subtotal_paise=int(x.get("subtotal_paise") or 0), gst_paise=int(x.get("gst_paise") or 0), total_paise=int(x["total_paise"]), total_text=inr(int(x["total_paise"])))

        m = d["movement"]
        return MoneySummaryOut(
            period_from=start, period_to=end, mrr_paise=int(d["mrr_paise"]), mrr_text=inr(int(d["mrr_paise"])),
            active_by_plan=[PlanCountOut(plan_id=x["plan_id"], plan_name=x["plan_name"], count=int(x["count"]), mrr_paise=int(x["mrr_paise"]), mrr_text=inr(int(x["mrr_paise"]))) for x in d["active_by_plan"]],
            movement=MovementOut(recorded_since=m.get("recorded_since"), new=int(m["new"]), upgrades=int(m["upgrades"]), downgrades=int(m["downgrades"]), cancellations=int(m["cancellations"]),
                                 mrr_delta_paise=int(m["mrr_delta_paise"]), mrr_delta_text=("-" if int(m["mrr_delta_paise"]) < 0 else "") + inr(abs(int(m["mrr_delta_paise"])))),
            topups=amounts(d["topups"]), subscription_invoices=amounts(d["subscription_invoices"]), refunds=amounts(d["refunds"]), goodwill=amounts(d["goodwill"]),
            failed_payments=FailedCountsOut.model_validate(d["failed_payments"]),
        )

    def money_invoices(self, token: str, start: date, end: date, limit: int, cursor: str | None, kind: str | None = None, q: str | None = None) -> MoneyInvoicesOut:
        after: tuple[str, uuid.UUID] | None = None
        if cursor:
            c = _dec(cursor)
            try:
                after = (str(c["t"]), uuid.UUID(str(c["i"])))
                datetime.fromisoformat(after[0])
            except (KeyError, ValueError):
                raise BadCursorError("bad cursor") from None
        d = self._repo.money_invoices(token, start.isoformat(), end.isoformat(), limit, after, kind, q)
        items = [MoneyInvoiceOut(**{**x, "total_text": inr(int(x["total_paise"]))}) for x in d["items"]]
        nxt = d.get("next")
        return MoneyInvoicesOut(items=items, next_cursor=_enc({"t": nxt["after_at"], "i": nxt["after_id"]}) if nxt else None, totals=d.get("totals"))

    def money_export_csv(self, token: str, start: date, end: date, *, live: bool) -> str:
        """A CSV for the CA (a comma file, one invoice a row, rupees with two decimals). Payments made with test keys say so in the first line."""
        d = self._repo.money_export(token, start.isoformat(), end.isoformat())
        return _register(start, end, d["items"], live)

    def invoices_zip(self, token: str, start: date, end: date, *, live: bool, support_email: str | None) -> bytes:
        """The register and a PDF of every invoice and credit note of the period, in one ZIP. All of the period or nothing."""
        from app.credits.service import invoice_out  # (the credits service imports this module)

        d = self._repo.invoice_documents(token, start.isoformat(), end.isoformat())
        if d.get("too_many"):
            raise TooManyInvoicesError(int(d.get("count") or 0), int(d.get("max") or 0))
        rows: list[dict[str, Any]] = []
        files: list[tuple[str, bytes]] = []
        for item in d["items"]:
            inv = invoice_out(item)
            files.append((invoice_pdf.file_name(inv.number), invoice_pdf.render(inv, support_email)))
            rows.append({**item, "sac": item.get("seller_sac"), "shop_gstin": item.get("buyer_gstin")})
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(f"stack19-invoices-{start.isoformat()}-{end.isoformat()}.csv", _register(start, end, rows, live))
            for name, data in files:
                z.writestr(f"pdf/{name}", data)
        return out.getvalue()

    def payments_check_start(self, token: str) -> None:
        self._repo.payments_check_start(token)

    def money_failed(self, token: str) -> FailedPaymentsOut:
        return FailedPaymentsOut(items=[FailedPaymentOut.model_validate(x) for x in self._repo.money_failed(token)["items"]])

    # ------------------------------------------------------------------------------------------------ Usage & cost, alerts
    def usage_google(self, token: str) -> GoogleUsageOut:
        d = self._repo.usage_google(token)
        return GoogleUsageOut(month_starts=d["month_starts"], resets_on=d["resets_on"], items=[GoogleSkuOut.model_validate(x) for x in d["items"]])

    def usage_summary(self, token: str, start: date, end: date, limit: int) -> UsageSummaryOut:
        d = self._repo.usage_summary(token, start.isoformat(), end.isoformat(), limit)
        t = d["totals"]
        return UsageSummaryOut(
            period_from=start, period_to=end, costs_recorded_since=d.get("costs_recorded_since"),
            totals=UsageTotalsOut(revenue_paise=int(t["revenue_paise"]), cost_paise=int(t["cost_paise"]), margin_paise=int(t["margin_paise"]), margin_percent=t.get("margin_percent"),
                                  revenue_text=inr(int(t["revenue_paise"])), cost_text=inr(int(t["cost_paise"])), margin_text=inr(int(t["margin_paise"]))),
            providers=[UsageProviderOut(provider=x["provider"], role=x["role"], cost_paise=int(x["cost_paise"]), cost_text=inr(int(x["cost_paise"])), units={k: float(v) for k, v in (x.get("units") or {}).items()}) for x in d["providers"]],
            businesses=[UsageBusinessOut.model_validate({**x, "minutes": float(x.get("minutes") or 0), "lead_searches": int(x.get("lead_searches") or 0), "ai_tokens": int(x.get("ai_tokens") or 0),
                                                         "by_provider": {k: int(v) for k, v in (x.get("by_provider") or {}).items()}}) for x in d["businesses"]],
        )

    def contact_requests(self, token: str, limit: int) -> dict[str, Any]:
        return self._repo.contact_requests(token, limit)

    def early_access_requests(self, token: str, limit: int, cursor: str | None) -> EarlyAccessOut:
        after: tuple[str, uuid.UUID] | None = None
        if cursor:
            d = _dec(cursor)
            try:
                after = (datetime.fromisoformat(str(d["t"])).isoformat(), uuid.UUID(str(d["i"])))
            except (KeyError, ValueError):
                raise BadCursorError(cursor) from None
        got = self._repo.early_access_requests(token, limit, after)
        nxt = got.get("next")
        return EarlyAccessOut(items=[EarlyAccessRowOut.model_validate(x) for x in got["items"]], next_cursor=_enc({"t": nxt["after_at"], "i": nxt["after_id"]}) if nxt else None, total=int(got["total"]), hello_pending=int(got["hello_pending"]),
                              by_business_type=[EarlyAccessCountOut.model_validate(x) for x in got["by_business_type"]], by_language=[EarlyAccessCountOut.model_validate(x) for x in got["by_language"]])

    def find_by_email(self, token: str, email: str) -> dict[str, Any]:
        return self._repo.find_by_email(token, email)

    def statement(self, token: str, tenant_id: uuid.UUID, start: str | None, end: str | None, limit: int, before: str | None) -> dict[str, Any]:
        return self._repo.statement(token, tenant_id, start, end, limit, before)

    def wallet_debit(self, token: str, tenant_id: uuid.UUID, body: GoodwillIn) -> dict[str, Any]:
        d = self._repo.wallet_debit(token, tenant_id, body.amount_paise, body.confirm_paise, body.reason_code, body.reason_text, body.idempotency_key)
        return {"debited_paise": int(d["debited_paise"]), "debited_text": inr(int(d["debited_paise"])), "balance_paise": int(d["balance_paise"]), "balance_text": inr(int(d["balance_paise"])), "replayed": bool(d.get("replayed"))}

    def credit_note(self, token: str, tenant_id: uuid.UUID, number: str, body: CreditNoteIn) -> CreditNoteOut:
        return CreditNoteOut.model_validate(self._repo.credit_note(token, tenant_id, number, body.total_paise, body.reason_code, body.reason_text, body.idempotency_key))

    def invoice_resend(self, token: str, tenant_id: uuid.UUID, number: str, body: ResendIn) -> dict[str, Any]:
        return self._repo.invoice_resend(token, tenant_id, number, body.reason_code, body.reason_text)

    def webhook_failures(self, token: str, limit: int) -> dict[str, Any]:
        return self._repo.webhook_failures(token, limit)

    def alerts(self, token: str, include_acknowledged: bool) -> AlertsOut:
        items: list[AlertOut] = []
        for raw in self._repo.alerts_list(token, include_acknowledged).get("items") or []:   # one alert the API does not understand never breaks the staff list
            if not isinstance(raw, dict):
                continue
            row = {**raw, "kind": raw.get("kind") if raw.get("kind") in ALERT_KINDS else "other", "severity": raw.get("severity") if raw.get("severity") in ("warn", "over") else "warn"}
            try:
                items.append(AlertOut.model_validate(row))
            except ValidationError:
                log.warning("admin alert_skipped kind=%s", row["kind"])
        return AlertsOut(items=items)

    def alert_ack(self, token: str, alert_id: uuid.UUID) -> AlertAckOut:
        return AlertAckOut.model_validate(self._repo.alert_ack(token, alert_id))
