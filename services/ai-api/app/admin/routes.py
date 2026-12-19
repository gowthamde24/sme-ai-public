# ruff: noqa: E501
"""Admin console API, phase 1 (Stack19 staff only; off = 404 unless ADMIN_CONSOLE is on).
  GET  /v1/admin/me                                     who am I (role), proves the staff row, the second factor and the session
  GET  /v1/admin/businesses?q=&limit=&cursor=           the businesses: plan, rupee balance, status, signup date, last activity (no end-customer data, no reason needed)
  POST /v1/admin/access                                 ask to look at ONE business with a REASON (15 minutes); the shop owner sees it in their activity log
  GET  /v1/admin/businesses/{tenant_id}?access_id=      the support view (read-only, end-customer names and numbers masked)
  GET  /v1/admin/audit?tenant_id=&staff_id=&limit=&cursor=&action=&from=&to=&target_kind=   the audit trail (owner only); /audit.csv the same rows as CSV
  GET  /v1/admin/early-access-requests?limit=&cursor=   who asked for early access (owner, support; read only, no phone or e-mail; every read logged)
  GET/PUT /v1/tenants/{t}/support-access, POST .../approve   the SHOP OWNER's "Require my OK before support views my account" (default off)
Refusals: 403 not_staff / second_factor_required / forbidden, 401 session_ended (sign in again), 403 access_required, 409 owner_ok_required, 422 reason_required.
NOTE: no `from __future__ import annotations` here (request objects are attached at registration time)."""

import uuid
from collections.abc import Callable
from datetime import date
from typing import Annotated, Any, Literal, TypeVar

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import PlainTextResponse, Response
from pydantic import StringConstraints

from app.admin.service import (
    AccessIn,
    AccessOut,
    AccessRequiredError,
    AdminService,
    AiLimitIn,
    AiLimitOut,
    AiWatchOut,
    AlertAckOut,
    AlertsOut,
    AssistantHoldIn,
    AuditFilter,
    AuditOut,
    BadCursorError,
    BusinessDetailOut,
    BusinessesOut,
    BusinessRowOut,
    CannedIn,
    CannedListOut,
    CannedOut,
    CreditNoteIn,
    CreditNoteOut,
    CreditNoteTooLargeError,
    EarlyAccessOut,
    FailedPaymentsOut,
    GoodwillIn,
    GoodwillLimitError,
    GoodwillOut,
    GoogleUsageOut,
    InvoiceKind,
    MeOut,
    MoneyInvoicesOut,
    MoneySummaryOut,
    NoteIn,
    NoteOut,
    NotesOut,
    NotStaffError,
    OverviewOut,
    OwnerOkRequiredError,
    ReasonRequiredError,
    RefundInProgressError,
    ResendIn,
    SearchOut,
    SecondConfirmRequiredError,
    SecondFactorRequiredError,
    SessionEndedError,
    SupportAccessIn,
    SupportAccessOut,
    TicketAssignIn,
    TicketClosedError,
    TicketIn,
    TicketOut,
    TicketReplyIn,
    TicketsOut,
    TicketStatusIn,
    TicketThreadOut,
    TooManyInvoicesError,
    UnmaskIn,
    UnmaskOut,
    UsageSummaryOut,
)
from app.auth.deps import PrincipalDep, Runtime, TenantContext, get_runtime, require_tenant_role
from app.billing.errors import NotSupportedError
from app.credits import invoice_pdf
from app.credits.receipt_mail import send_invoice
from app.credits.service import invoice_out
from app.errors import ApiError, not_found
from app.tenancy.models import Role

router = APIRouter(prefix="/v1/admin", tags=["admin"])
tenant_router = APIRouter(prefix="/v1/tenants/{tenant_id}/support-access", tags=["admin"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Owner = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER))]
OwnerStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, strong=True))]
T = TypeVar("T")


def _service(runtime: Runtime) -> AdminService:
    if runtime.admin is None:
        raise not_found()   # the console does not exist unless ADMIN_CONSOLE is on
    return runtime.admin  # type: ignore[no-any-return]


def _guard(call: Callable[[], T]) -> T:
    """The database's coded refusals as the API's. Nothing about WHY a caller is not staff beyond the code."""
    try:
        return call()
    except NotStaffError:
        raise ApiError(403, "not_staff", "This is for Stack19 staff only.") from None
    except SecondFactorRequiredError:
        raise ApiError(403, "second_factor_required", "Staff sign in with a second factor every time.") from None
    except SessionEndedError:
        raise ApiError(401, "session_ended", "Your session ended after 30 minutes without activity. Sign in again.") from None
    except AccessRequiredError:
        raise ApiError(403, "access_required", "Open this business first, with a reason.") from None
    except OwnerOkRequiredError:
        raise ApiError(409, "owner_ok_required", "This business asked to be asked first. They have not said yes yet.") from None
    except SecondConfirmRequiredError:
        raise ApiError(403, "second_confirm_required", "Enter your authenticator code again to do this.") from None
    except GoodwillLimitError:
        raise ApiError(409, "goodwill_limit", "That is over the goodwill limit: ₹3,000 per business in 30 days.") from None
    except ReasonRequiredError:
        raise ApiError(422, "reason_required", "Say why you need to look at this business.") from None
    except CreditNoteTooLargeError:
        raise ApiError(422, "credit_note_too_large", "That is more than is left on this invoice after its earlier credit notes.") from None
    except RefundInProgressError:
        raise ApiError(409, "refund_in_progress", "A refund of this payment is in progress. It makes its own credit note.") from None
    except TicketClosedError:
        raise ApiError(409, "ticket_closed", "This ticket is closed. Reopen it to reply.") from None
    except BadCursorError:
        raise ApiError(422, "bad_cursor", "That page marker is not valid.") from None


@router.get("/me", response_model=MeOut)
def me(principal: PrincipalDep, runtime: RuntimeDep) -> MeOut:
    return _guard(lambda: _service(runtime).me(principal.token))


@router.get("/businesses", response_model=BusinessesOut)
def businesses(principal: PrincipalDep, runtime: RuntimeDep, q: Annotated[str | None, Query(max_length=80)] = None,
               limit: Annotated[int, Query(ge=1, le=100)] = 30, cursor: Annotated[str | None, Query(max_length=400)] = None,
               sort: Annotated[Literal["name", "last_activity"], Query()] = "name") -> BusinessesOut:
    return _guard(lambda: _service(runtime).businesses(principal.token, q, limit, cursor, sort))


@router.get("/businesses/by-email")
def find_by_email(email: str, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Find a business by its Owner's e-mail (owner, support, finance; the exact address, or the start of one of at least four letters; logged)."""
    return _guard(lambda: _service(runtime).find_by_email(principal.token, email))


@router.get("/overview", response_model=OverviewOut)
def overview(principal: PrincipalDep, runtime: RuntimeDep) -> OverviewOut:
    """Everything the Overview screen draws, in ONE call: sidebar counts, the four KPIs, the support queue, health per component, the newest-active businesses, our costs per provider and the margin."""
    return _guard(lambda: _service(runtime).overview(principal.token))


@router.get("/search", response_model=SearchOut)
def search(principal: PrincipalDep, runtime: RuntimeDep, q: Annotated[str, Query(min_length=2, max_length=80)]) -> SearchOut:
    return _guard(lambda: _service(runtime).search(principal.token, q))


@router.get("/support/tickets", response_model=TicketsOut)
def tickets(principal: PrincipalDep, runtime: RuntimeDep, status: Annotated[Literal["open", "waiting", "closed", "active"], Query()] = "active",
            limit: Annotated[int, Query(ge=1, le=100)] = 30) -> TicketsOut:
    return _guard(lambda: _service(runtime).tickets(principal.token, status, limit))


@router.post("/support/tickets", response_model=TicketOut, status_code=201)
def create_ticket(body: TicketIn, principal: PrincipalDep, runtime: RuntimeDep) -> TicketOut:
    return _guard(lambda: _service(runtime).ticket_create(principal.token, body))


@router.get("/support/tickets/{ticket_id}", response_model=TicketThreadOut)
def ticket(ticket_id: uuid.UUID, principal: PrincipalDep, runtime: RuntimeDep) -> TicketThreadOut:
    """The thread: the ticket and its messages (replies and internal notes), oldest first."""
    return _guard(lambda: _service(runtime).ticket_get(principal.token, ticket_id))


@router.post("/support/tickets/{ticket_id}/reply", response_model=TicketThreadOut, status_code=201)
def ticket_reply(ticket_id: uuid.UUID, body: TicketReplyIn, principal: PrincipalDep, runtime: RuntimeDep) -> TicketThreadOut:
    """A reply to the shop (the ticket then waits for the shop) or `kind: note` for staff only. Not sent anywhere yet: every message says `delivered: false`."""
    return _guard(lambda: _service(runtime).ticket_reply(principal.token, ticket_id, body))


@router.post("/support/tickets/{ticket_id}/status", response_model=TicketThreadOut)
def ticket_status(ticket_id: uuid.UUID, body: TicketStatusIn, principal: PrincipalDep, runtime: RuntimeDep) -> TicketThreadOut:
    return _guard(lambda: _service(runtime).ticket_status(principal.token, ticket_id, body))


@router.post("/support/tickets/{ticket_id}/assign", response_model=TicketThreadOut)
def ticket_assign(ticket_id: uuid.UUID, body: TicketAssignIn, principal: PrincipalDep, runtime: RuntimeDep) -> TicketThreadOut:
    return _guard(lambda: _service(runtime).ticket_assign(principal.token, ticket_id, body))


@router.post("/access", response_model=AccessOut, status_code=201)
def open_access(body: AccessIn, principal: PrincipalDep, runtime: RuntimeDep) -> AccessOut:
    return _guard(lambda: _service(runtime).open_access(principal.token, body))


@router.get("/businesses/{tenant_id}", response_model=BusinessDetailOut)
def business(tenant_id: uuid.UUID, access_id: Annotated[uuid.UUID, Query()], principal: PrincipalDep, runtime: RuntimeDep) -> BusinessDetailOut:
    return _guard(lambda: _service(runtime).business(principal.token, tenant_id, access_id))


@router.post("/businesses/{tenant_id}/assistant/pause", response_model=BusinessRowOut)
def assistant_pause(tenant_id: uuid.UUID, body: AssistantHoldIn, principal: PrincipalDep, runtime: RuntimeDep) -> BusinessRowOut:
    """Pause this business's assistant (an incident, a request): it stops answering calls, the shop owner cannot go live again until support resumes, and they see "Stack19 support paused your assistant" with the reason in their activity log. A reason is required."""
    return _guard(lambda: _service(runtime).assistant_pause(principal.token, tenant_id, body))


@router.post("/businesses/{tenant_id}/assistant/resume", response_model=BusinessRowOut)
def assistant_resume(tenant_id: uuid.UUID, body: AssistantHoldIn, principal: PrincipalDep, runtime: RuntimeDep) -> BusinessRowOut:
    """Lift a pause that SUPPORT set (the shop owner's own pause is theirs). 422 when there is nothing of ours to lift."""
    return _guard(lambda: _service(runtime).assistant_resume(principal.token, tenant_id, body))


@router.get("/ai-watch", response_model=AiWatchOut)
def ai_watch(principal: PrincipalDep, runtime: RuntimeDep) -> AiWatchOut:
    """Owner and support. The workspaces that have used 80 percent or more of today's AI pause level, worst first (money and counts only)."""
    return _guard(lambda: _service(runtime).ai_watch(principal.token))


@router.put("/businesses/{tenant_id}/ai-limit", response_model=AiLimitOut)
def ai_limit(tenant_id: uuid.UUID, body: AiLimitIn, principal: PrincipalDep, runtime: RuntimeDep) -> AiLimitOut:
    """Owner and support. Sets this workspace's own AI day limit (whole rupees 0 to 500) or, with null, takes the override away. A reason in words is needed and the change is written to the staff log."""
    return _guard(lambda: _service(runtime).ai_limit(principal.token, tenant_id, body))


@router.post("/businesses/{tenant_id}/goodwill-credit", response_model=GoodwillOut, status_code=201)
def goodwill_credit(tenant_id: uuid.UUID, body: GoodwillIn, principal: PrincipalDep, runtime: RuntimeDep) -> GoodwillOut:
    """Owner and finance only. Adds ₹1 to ₹1,000 (₹3,000 per business per 30 days) to the business's balance as a gesture. Needs: the amount typed twice (`confirm_paise`), a reason in words, a fresh authenticator code (403 `second_confirm_required`: ask for the code, refresh the session, send again), and an `idempotency_key` per click (a retry answers `replayed: true`). The shop owner sees "Stack19 added a goodwill credit to your balance" in their activity log."""
    return _guard(lambda: _service(runtime).goodwill_credit(principal.token, tenant_id, body))


@router.post("/businesses/{tenant_id}/unmask", response_model=UnmaskOut)
def unmask(tenant_id: uuid.UUID, body: UnmaskIn, principal: PrincipalDep, runtime: RuntimeDep) -> UnmaskOut:
    """The real names and numbers of the same ten recent calls and chats the support view shows masked. Needs the business access (first reason) AND a second reason in words (422 `reason_required`). One call = one look = one audit row; the shop owner sees "Stack19 support looked at your customers' contact details" with the reason. No message text, no transcript."""
    return _guard(lambda: _service(runtime).unmask(principal.token, tenant_id, body))


# ------------------------------------------------------------------------------------------------ canned replies, notes on a business (owner and support)
@router.get("/support/canned", response_model=CannedListOut)
def canned_list(principal: PrincipalDep, runtime: RuntimeDep, include_archived: bool = False) -> CannedListOut:
    return _guard(lambda: _service(runtime).canned_list(principal.token, include_archived))


@router.put("/support/canned/{canned_id}", response_model=CannedOut)
def canned_save(canned_id: uuid.UUID, body: CannedIn, principal: PrincipalDep, runtime: RuntimeDep) -> CannedOut:
    """Create (a new id) or change a canned reply; `archived: true` instead of delete."""
    return _guard(lambda: _service(runtime).canned_save(principal.token, canned_id, body))


@router.get("/businesses/{tenant_id}/notes", response_model=NotesOut)
def notes_list(tenant_id: uuid.UUID, principal: PrincipalDep, runtime: RuntimeDep, limit: Annotated[int, Query(ge=1, le=200)] = 50) -> NotesOut:
    return _guard(lambda: _service(runtime).notes_list(principal.token, tenant_id, limit))


@router.post("/businesses/{tenant_id}/notes", response_model=NoteOut, status_code=201)
def note_add(tenant_id: uuid.UUID, body: NoteIn, principal: PrincipalDep, runtime: RuntimeDep) -> NoteOut:
    """An internal note about a business: append-only, never shown to the shop. Do not put customer data in it."""
    return _guard(lambda: _service(runtime).note_add(principal.token, tenant_id, body))


# ------------------------------------------------------------------------------------------------ Money (owner and finance)
@router.get("/money/summary", response_model=MoneySummaryOut)
def money_summary(principal: PrincipalDep, runtime: RuntimeDep, start: Annotated[date, Query(alias="from")], end: Annotated[date, Query(alias="to")]) -> MoneySummaryOut:
    """MRR, active subscriptions per plan, new / upgrades / downgrades / cancellations (recorded from `movement.recorded_since`), top-ups, subscription invoices, refunds, goodwill credits and failed payments for the period (India dates, at most a year)."""
    return _guard(lambda: _service(runtime).money_summary(principal.token, start, end))


@router.get("/money/invoices", response_model=MoneyInvoicesOut)
def money_invoices(principal: PrincipalDep, runtime: RuntimeDep, start: Annotated[date, Query(alias="from")], end: Annotated[date, Query(alias="to")],
                   limit: Annotated[int, Query(ge=1, le=200)] = 50, cursor: Annotated[str | None, Query(max_length=400)] = None,
                   kind: InvoiceKind | None = None, q: Annotated[str | None, Query(max_length=80)] = None) -> MoneyInvoicesOut:
    """The register of the period (at most 366 days), newest first, with the totals of the whole filtered period net of credit notes. `kind` and `q` (business name or invoice number) filter. Owner and finance staff; logged."""
    return _guard(lambda: _service(runtime).money_invoices(principal.token, start, end, limit, cursor, kind, q))


@router.get("/money/invoices.csv", response_class=PlainTextResponse)
def money_export(principal: PrincipalDep, runtime: RuntimeDep, start: Annotated[date, Query(alias="from")], end: Annotated[date, Query(alias="to")]) -> PlainTextResponse:
    """The invoices of the period as a CSV for the CA (at most 5,000; the first line says when they are test-mode invoices). Audited."""
    text = _guard(lambda: _service(runtime).money_export_csv(principal.token, start, end, live=_live_payments(runtime)))
    return PlainTextResponse(text, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="stack19-invoices-{start.isoformat()}-{end.isoformat()}.csv"'})


def _live_payments(runtime: Runtime) -> bool:
    billing = getattr(runtime, "billing", None)
    return getattr(getattr(billing, "provider", None), "mode", None) == "live"


@router.get("/money/invoices.zip", response_class=Response, responses={200: {"content": {"application/zip": {}}}})
def money_zip(principal: PrincipalDep, runtime: RuntimeDep, start: Annotated[date, Query(alias="from")], end: Annotated[date, Query(alias="to")]) -> Response:
    """The register (CSV) and a PDF of every invoice and credit note of the period (Owner and finance staff; audited). 422 `too_many_invoices` above 200: choose a shorter period. 503 `pdf_unavailable`."""
    try:
        data = _guard(lambda: _service(runtime).invoices_zip(principal.token, start, end, live=_live_payments(runtime), support_email=runtime.mail_reply_to))
    except TooManyInvoicesError as e:
        raise ApiError(422, "too_many_invoices", f"That period has {e.count} invoices and one download holds {e.most}. Choose a shorter period.") from None
    except invoice_pdf.PdfUnavailableError:
        raise ApiError(503, "pdf_unavailable", "The PDFs cannot be made right now. The CSV download still works.") from None
    return Response(content=data, media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="stack19-invoices-{start.isoformat()}-{end.isoformat()}.zip"', "Cache-Control": "no-store"})


@router.post("/money/payments-check")
def money_payments_check(principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, int]:
    """Owner and finance staff. Looks every payment still open (the last 7 days, at most 50) up at the payment provider and settles the paid ones. Answers {checked, settled, failed}. Logged. 503 when payments are not set up."""
    _guard(lambda: _service(runtime).payments_check_start(principal.token))
    pricing = getattr(runtime, "pricing", None)
    if pricing is None:
        raise ApiError(503, "billing_unavailable", "Payments are not set up here.")
    try:
        return dict(pricing.check_open_orders(principal.token, None))
    except NotSupportedError:
        raise ApiError(503, "billing_unavailable", "Payments are not set up here.") from None


@router.get("/money/failed-payments", response_model=FailedPaymentsOut)
def money_failed(principal: PrincipalDep, runtime: RuntimeDep) -> FailedPaymentsOut:
    return _guard(lambda: _service(runtime).money_failed(principal.token))


# ------------------------------------------------------------------------------------------------ Usage & cost, alerts (owner and finance; alerts also for support, without the money ones)
@router.get("/usage", response_model=UsageSummaryOut)
def usage_summary(principal: PrincipalDep, runtime: RuntimeDep, start: Annotated[date, Query(alias="from")], end: Annotated[date, Query(alias="to")],
                  limit: Annotated[int, Query(ge=1, le=500)] = 100) -> UsageSummaryOut:
    """What each provider cost US in the period against what we were paid (invoice subtotals, no GST), per provider and per business; a negative margin is flagged. Costs are recorded from 13 Nov 2026 on (`costs_recorded_since`)."""
    return _guard(lambda: _service(runtime).usage_summary(principal.token, start, end, limit))


@router.get("/usage/google", response_model=GoogleUsageOut)
def usage_google(principal: PrincipalDep, runtime: RuntimeDep) -> GoogleUsageOut:
    """One line per Google Maps SKU this month: requests used against the FREE monthly cap, the percentage, and a state (ok, warn at the alert percentage, over). The API stops asking Google at the cap."""
    return _guard(lambda: _service(runtime).usage_google(principal.token))


@router.get("/businesses/{tenant_id}/statement")
def business_statement(tenant_id: uuid.UUID, principal: PrincipalDep, runtime: RuntimeDep, start: str | None = None, end: str | None = None, limit: int = 100, before: str | None = None) -> dict[str, Any]:
    """A business's wallet statement (every credit and debit, with the balance after each; owner, support, finance; logged). Same shape as the Owner's own statement."""
    return _guard(lambda: _service(runtime).statement(principal.token, tenant_id, start, end, min(max(limit, 1), 200), before))


@router.post("/businesses/{tenant_id}/wallet-debit", status_code=201)
def wallet_debit(tenant_id: uuid.UUID, body: GoodwillIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Owner and finance only. Takes Rs 1 to Rs 3,000 back from the business's balance (never below zero); the same checks as the goodwill credit: the amount typed twice, a reason in words, a fresh authenticator code, one key per click."""
    return _guard(lambda: _service(runtime).wallet_debit(principal.token, tenant_id, body))


@router.post("/businesses/{tenant_id}/invoices/{number}/credit-note", response_model=CreditNoteOut, status_code=201)
def credit_note(tenant_id: uuid.UUID, number: Annotated[str, Path(pattern=r"^S19-[0-9]{4}-[0-9]{6}$")], body: CreditNoteIn, principal: PrincipalDep, runtime: RuntimeDep) -> CreditNoteOut:
    """Owner and finance only. Raises a credit note against one issued invoice (the total includes GST; its tax is the invoice's own share). It moves no money and no credits: the refund itself is made separately.
    The same `idempotency_key` answers the same note. Needs a reason (422 `reason_required`) and a fresh authenticator code (403 `second_confirm_required`). 422 `credit_note_too_large`, 409 `refund_in_progress`."""
    return _guard(lambda: _service(runtime).credit_note(principal.token, tenant_id, number, body))


@router.post("/businesses/{tenant_id}/invoices/{number}/resend")
def resend_invoice(tenant_id: uuid.UUID, number: Annotated[str, Path(pattern=r"^(S19|C19)-[0-9]{4}-[0-9]{6}$")], body: ResendIn, principal: PrincipalDep, runtime: RuntimeDep) -> dict[str, Any]:
    """Owner, support and finance. E-mails one invoice of THAT business to its Owner's address again. Needs a reason code and words (422 `reason_required`), and a fresh authenticator code (403 `second_confirm_required`). Audited; the shop owner's activity log says "Stack19 support sent you an invoice again". Answers `{sent, to_hint}`; 502 `mail_failed` when the e-mail did not go (the audit line stays: it was asked), 503 `mail_unavailable` with no sender."""
    done = _guard(lambda: _service(runtime).invoice_resend(principal.token, tenant_id, number, body))
    if runtime.mail_sender is None:
        raise ApiError(503, "mail_unavailable", "We cannot send e-mail right now.")
    to = str(done["to"])
    if not send_invoice(runtime.mail_sender, invoice_out(done["invoice"]), to):
        raise ApiError(502, "mail_failed", "The e-mail did not go. Try again in a moment.")
    name, _, domain = to.partition("@")
    return {"sent": True, "to_hint": f"{name[:1]}***@{domain}"}


@router.get("/webhook-failures")
def webhook_failures(principal: PrincipalDep, runtime: RuntimeDep, limit: int = 50) -> dict[str, Any]:
    """The businesses whose outbound webhook endpoints keep failing (owner, support; logged)."""
    return _guard(lambda: _service(runtime).webhook_failures(principal.token, min(max(limit, 1), 200)))


@router.get("/contact-requests")
def contact_requests(principal: PrincipalDep, runtime: RuntimeDep, limit: int = 50, status: Annotated[Literal["all", "new", "replied", "closed"], Query()] = "all",
                     before_at: Annotated[str | None, Query(max_length=40)] = None, before_id: Annotated[uuid.UUID | None, Query()] = None) -> dict[str, Any]:
    """The "Talk to us" messages (owner and support staff; the read is written to the staff log). While ADMIN_ACTIONS is on: with id, status, preview, counts and the person who handled it (docs/contracts/admin-console-inbox.md)."""
    if getattr(runtime, "admin_actions", False) and getattr(runtime, "admin_plus", None) is not None:
        from app.admin.plus import page_marker

        before = page_marker(before_at, str(before_id) if before_id else None)
        return _guard(lambda: runtime.admin_plus.contact_inbox(principal.token, status, min(max(limit, 1), 200), before))
    return _guard(lambda: _service(runtime).contact_requests(principal.token, min(max(limit, 1), 200)))


@router.get("/early-access-requests", response_model=EarlyAccessOut)
def early_access_requests(principal: PrincipalDep, runtime: RuntimeDep, limit: Annotated[int, Query(ge=1, le=50)] = 50, cursor: Annotated[str | None, Query(max_length=400)] = None) -> EarlyAccessOut:
    """The people who asked for early access on the public site (owner and support staff, second factor; every read is written to the staff log). Read only, newest first, 50 a page (`limit` 1 to 50, `cursor` from the last answer). Each entry: name, business type, town, language, date and whether
    the hello e-mail went; counters by business type and by language over all entries. NEVER a phone number or e-mail address (they are in the hello inbox); no search on personal fields."""
    return _guard(lambda: _service(runtime).early_access_requests(principal.token, limit, cursor))


@router.get("/alerts", response_model=AlertsOut)
def alerts(principal: PrincipalDep, runtime: RuntimeDep, include_acknowledged: bool = False) -> AlertsOut:
    return _guard(lambda: _service(runtime).alerts(principal.token, include_acknowledged))


@router.post("/alerts/{alert_id}/ack", response_model=AlertAckOut)
def alert_ack(alert_id: uuid.UUID, principal: PrincipalDep, runtime: RuntimeDep) -> AlertAckOut:
    return _guard(lambda: _service(runtime).alert_ack(principal.token, alert_id))


AuditAction = Annotated[list[Annotated[str, StringConstraints(pattern=r"^[a-z_]{2,40}$")]] | None, Query(alias="action", max_length=40)]
AuditFrom = Annotated[date | None, Query(alias="from")]
AuditTo = Annotated[date | None, Query(alias="to")]
AuditTarget = Annotated[str | None, Query(pattern=r"^[a-z_]{2,40}$")]


def _audit_filter(action: list[str] | None, start: date | None, end: date | None, target_kind: str | None) -> AuditFilter:
    """`action` may repeat (any of them); `from` and `to` are India days, both included."""
    if start is not None and end is not None and start > end:
        raise ApiError(422, "validation_error", "The start day is after the end day.", extra={"fields": ["from", "to"]})
    return AuditFilter(actions=tuple(dict.fromkeys(action or ())), start=start, end=end, target_kind=target_kind)


@router.get("/audit", response_model=AuditOut)
def audit(principal: PrincipalDep, runtime: RuntimeDep, tenant_id: Annotated[uuid.UUID | None, Query()] = None, staff_id: Annotated[uuid.UUID | None, Query()] = None,
          limit: Annotated[int, Query(ge=1, le=100)] = 50, cursor: Annotated[str | None, Query(max_length=400)] = None,
          action: AuditAction = None, start: AuditFrom = None, end: AuditTo = None, target_kind: AuditTarget = None) -> AuditOut:
    """The staff log (owner), newest first. Filters (19 Dec 2026): `action` (repeatable: any of these words), `from` and `to` (India days, both included), `target_kind`."""
    filters = _audit_filter(action, start, end, target_kind)
    return _guard(lambda: _service(runtime).audit(principal.token, tenant_id, staff_id, limit, cursor, filters))


@router.get("/audit.csv", response_class=PlainTextResponse)
def audit_csv(principal: PrincipalDep, runtime: RuntimeDep, tenant_id: Annotated[uuid.UUID | None, Query()] = None, staff_id: Annotated[uuid.UUID | None, Query()] = None,
              action: AuditAction = None, start: AuditFrom = None, end: AuditTo = None, target_kind: AuditTarget = None) -> PlainTextResponse:
    """The same filtered staff log as CSV (owner): the list's fields only, newest first, at most 5,000 rows (`X-Truncated: true` when there were more). One staff-log row per export."""
    filters = _audit_filter(action, start, end, target_kind)
    text, truncated = _guard(lambda: _service(runtime).audit_csv(principal.token, tenant_id, staff_id, filters))
    return PlainTextResponse(text, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": 'attachment; filename="stack19-staff-log.csv"', "X-Truncated": "true" if truncated else "false",
                                                                                  "Cache-Control": "no-store"})


# ------------------------------------------------------------------------------------------------ the shop owner's side
@tenant_router.get("", response_model=SupportAccessOut)
def support_get(ctx: Owner, runtime: RuntimeDep) -> SupportAccessOut:
    return _service(runtime).support_get(ctx.principal.token, ctx.tenant.id)


@tenant_router.put("", response_model=SupportAccessOut)
def support_set(body: SupportAccessIn, ctx: OwnerStrong, runtime: RuntimeDep) -> SupportAccessOut:
    return _service(runtime).support_set(ctx.principal.token, ctx.tenant.id, body.require_ok)


@tenant_router.post("/approve", response_model=SupportAccessOut)
def support_approve(ctx: OwnerStrong, runtime: RuntimeDep) -> SupportAccessOut:
    """Say yes to ONE support visit (valid 30 minutes). Needed only when 'Require my OK' is on."""
    return _service(runtime).support_approve(ctx.principal.token, ctx.tenant.id)


_ = Any
