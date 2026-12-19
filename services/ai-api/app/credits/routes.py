# ruff: noqa: E501
"""The credits top-up routes (docs/contracts/credits-topup.md). On with PRICING_V2 (a 404 otherwise); what a person pays is in rupees and paise; the wallet and the statement are read in credits (1 credit = Rs 1).

  GET  /v1/tenants/{t}/billing/credits/topup-options              the four amounts (₹500 / ₹1,000 / ₹2,000 / ₹5,000), the custom range, GST, test or live mode (Owner, Admin)
  POST /v1/tenants/{t}/billing/credits/topups                     `{amount_rupees}` -> the checkout-ready order: order id, public key id, the total to charge (Owner)
  GET  /v1/tenants/{t}/billing/credits/topups                     the recent top-ups with their state: paid / failed / pending / abandoned (Owner, Admin)
  POST /v1/tenants/{t}/billing/credits/topups/{order}/confirm     `{payment_id, signature}` from the checkout: verified, then added once (Owner); safe to repeat
  POST /v1/tenants/{t}/billing/credits/topups/{order}/failed      `{reason}` the checkout failed or was closed (Owner); the order can still be paid later
  GET  /v1/tenants/{t}/billing/credits/statement                  every addition and deduction with the balance after each (Owner, Admin)
  GET  /v1/tenants/{t}/billing/gst-invoices/{number}              one GST invoice or credit note in full (a number like S19-2627-000001: 26-27 is the financial year) (Owner, Admin)
  POST /v1/tenants/{t}/billing/gst-invoices/{number}/email        mails that invoice to the signed-in person's own address -> {sent}; 503 mail_unavailable when no sender is set (Owner, Admin)
  POST /v1/admin/businesses/{t}/topups/{order}/refund             Stack19 staff (owner, finance): refund the UNUSED part of a top-up; needs a reason and an idempotency key (the per-action authenticator code is off since 14 Dec). Answers done, pending (the bank has not finished: no credit note yet), or 502 declined / unconfirmed
  GET  /v1/admin/businesses/{t}/topups?limit=20                   Stack19 staff (owner, finance; logged): the business's top-ups with what a refund would send back and the state of any refund; a refund the provider has not finished is asked about and settled first (docs/contracts/admin-topups-refund.md)
NOTE: no `from __future__ import annotations` here (request models are attached at registration time)."""

import logging
import uuid
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response

from app.admin.routes import _guard
from app.auth.deps import PrincipalDep, Runtime, TenantContext, get_runtime, require_tenant_role
from app.billing.errors import NotSupportedError
from app.businessprofile.routes import require_billing_state
from app.credits import invoice_pdf
from app.credits.errors import AlreadyRefundedError, NotAPaidTopupError, NothingUnusedError
from app.credits.models import (
    AdminTopupsOut,
    InvoiceDetailOut,
    InvoiceMailOut,
    RefundIn,
    RefundOut,
    ReleaseIn,
    ReleaseOut,
    StatementOut,
    TopupConfirmIn,
    TopupConfirmOut,
    TopupFailedIn,
    TopupFailedOut,
    TopupOptionsOut,
    TopupOrderIn,
    TopupOrderOut,
    TopupsOut,
)
from app.credits.receipt_email import compose_receipt
from app.credits.receipt_mail import send_invoice
from app.credits.service import (
    CreditsService,
    RefundDeclinedError,
    RefundKnownError,
    RefundNotPendingError,
    RefundTooNewError,
    RefundUnconfirmedError,
    TopupAmountInvalidError,
    TopupNotVerifiedError,
    TopupOrderUnknownError,
)
from app.errors import ApiError, not_found
from app.pricing.service import SellerDetailsMissingError
from app.tenancy.models import Role

logger = logging.getLogger("app.credits.routes")
router = APIRouter(prefix="/v1/tenants/{tenant_id}/billing", tags=["credits"])
admin_router = APIRouter(prefix="/v1/admin", tags=["admin"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
Owner = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER))]
OwnerAdmin = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
OrderId = Annotated[str, Path(pattern=r"^[A-Za-z0-9_.:-]{3,100}$")]


def _service(runtime: Runtime) -> CreditsService:
    if runtime.credits is None:
        raise not_found()
    return runtime.credits  # type: ignore[no-any-return]


def _unavailable() -> ApiError:
    return ApiError(503, "billing_unavailable", "The payment page is not available. Try again in a minute.")


@router.get("/credits/topup-options", response_model=TopupOptionsOut)
def topup_options(ctx: OwnerAdmin, runtime: RuntimeDep) -> TopupOptionsOut:
    return _service(runtime).options(ctx.principal.token)


@router.post("/credits/topups", response_model=TopupOrderOut)
def create_topup(body: TopupOrderIn, ctx: Owner, runtime: RuntimeDep) -> TopupOrderOut:
    """The order the browser's checkout pays. The amount added to the balance is the amount before GST; 18% GST is added on top and is shown separately. The amount is fixed by the stored order: a later call cannot change it."""
    require_billing_state(runtime, ctx.principal.token, ctx.tenant.id)
    try:
        return _service(runtime).create_topup(ctx.principal.token, ctx.tenant.id, body.amount_rupees, payer_email=ctx.principal.email, payer_phone=body.payer_phone)
    except TopupAmountInvalidError:
        raise ApiError(422, "topup_amount_invalid", "Choose a whole number of rupees from ₹100 to ₹1,00,000.") from None
    except SellerDetailsMissingError:
        raise ApiError(409, "seller_details_missing", "Payments are not open yet. Nothing was charged.") from None
    except NotSupportedError:
        raise _unavailable() from None


@router.get("/credits/topups", response_model=TopupsOut)
def topups(ctx: OwnerAdmin, runtime: RuntimeDep, limit: Annotated[int, Query(ge=1, le=100)] = 20) -> TopupsOut:
    return _service(runtime).orders(ctx.principal.token, ctx.tenant.id, limit)


@router.post("/credits/topups/{order_id}/confirm", response_model=TopupConfirmOut)
def confirm_topup(order_id: OrderId, body: TopupConfirmIn, ctx: Owner, runtime: RuntimeDep) -> TopupConfirmOut:
    """The checkout returned its payment id and signature: checked here, then the balance is topped up once and the GST invoice written. Safe to repeat; the webhook may have done it already (`replayed: true`)."""
    try:
        done = _service(runtime).confirm_topup(ctx.principal.token, ctx.tenant.id, order_id, body.payment_id, body.signature)
        if not runtime.receipt_email and not done.replayed and done.invoice_number:   # (with RECEIPT_EMAIL on the worker sends it) the receipt, once, to the person who paid; a failure to mail never undoes the payment
            try:
                send_invoice(runtime.mail_sender, _service(runtime).invoice(ctx.principal.token, ctx.tenant.id, done.invoice_number), ctx.principal.email)
            except Exception:  # noqa: BLE001
                logger.warning("the receipt e-mail was not sent")
        return done
    except TopupOrderUnknownError:
        raise ApiError(404, "topup_order_unknown", "We could not find that payment.") from None
    except TopupNotVerifiedError:
        raise ApiError(402, "topup_not_verified", "We could not verify this payment, so nothing was added. If money left your account, wait a few minutes: it is added when the bank confirms.") from None
    except NotSupportedError:
        raise _unavailable() from None


@router.post("/credits/topups/{order_id}/failed", response_model=TopupFailedOut)
def topup_failed(order_id: OrderId, body: TopupFailedIn, ctx: Owner, runtime: RuntimeDep) -> TopupFailedOut:
    return _service(runtime).failed(ctx.principal.token, order_id, body.reason)


@router.get("/credits/statement", response_model=StatementOut)
def statement(
    ctx: OwnerAdmin, runtime: RuntimeDep, date_from: Annotated[date | None, Query(alias="from")] = None, date_to: Annotated[date | None, Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50, before: Annotated[datetime | None, Query()] = None,
) -> StatementOut:
    if date_from is not None and date_to is not None and date_to < date_from:
        raise ApiError(422, "statement_dates_invalid", "The end date is before the start date.")
    return _service(runtime).statement(ctx.principal.token, ctx.tenant.id, date_from.isoformat() if date_from else None, date_to.isoformat() if date_to else None, limit, before.isoformat() if before else None)


@router.get("/gst-invoices/{number}", response_model=InvoiceDetailOut)
def invoice_detail(number: Annotated[str, Path(pattern=r"^(S19|C19)-[0-9]{4}-[0-9]{6}$")], ctx: OwnerAdmin, runtime: RuntimeDep) -> InvoiceDetailOut:
    return _service(runtime).invoice(ctx.principal.token, ctx.tenant.id, number)


@router.get("/gst-invoices/{number}/pdf", response_class=Response, responses={200: {"content": {"application/pdf": {}}}})
def invoice_pdf_download(number: Annotated[str, Path(pattern=r"^(S19|C19)-[0-9]{4}-[0-9]{6}$")], ctx: OwnerAdmin, runtime: RuntimeDep) -> Response:
    """The invoice or credit note as a PDF file. 503 `pdf_unavailable` when it cannot be made."""
    inv = _service(runtime).invoice(ctx.principal.token, ctx.tenant.id, number)
    try:
        data = invoice_pdf.render(inv, runtime.mail_reply_to)
    except invoice_pdf.PdfUnavailableError:
        raise ApiError(503, "pdf_unavailable", "The PDF cannot be made right now. The invoice is on the screen, and you can print it from there.") from None
    return Response(content=data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{invoice_pdf.file_name(inv.number)}"', "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@router.post("/gst-invoices/{number}/email", response_model=InvoiceMailOut)
def email_invoice(number: Annotated[str, Path(pattern=r"^(S19|C19)-[0-9]{4}-[0-9]{6}$")], ctx: OwnerAdmin, runtime: RuntimeDep) -> InvoiceMailOut:
    """The invoice goes to the address of the signed-in account only (never to an address typed into the request), so this cannot be used to send mail to a stranger."""
    inv = _service(runtime).invoice(ctx.principal.token, ctx.tenant.id, number)
    if runtime.mail_sender is None or not ctx.principal.email:
        raise ApiError(503, "mail_unavailable", "We cannot send e-mail right now. Download the invoice from the screen instead.")
    if not _service(runtime).resend_take(ctx.principal.token, ctx.tenant.id, number):   # the receipt itself is the first send; the Owner may ask for it again 3 times
        raise ApiError(429, "invoice_mail_limit", "This invoice was already e-mailed the most times allowed. Download it from the screen instead.")
    try:
        return InvoiceMailOut(sent=bool(runtime.mail_sender.send(compose_receipt(inv, ctx.principal.email, ctx.tenant.id, runtime.public_web_base_url, support_email=runtime.mail_reply_to, attempt=uuid.uuid4().hex))))
    except Exception:  # noqa: BLE001 - a sender's failure is logged by the sender
        logger.warning("the invoice e-mail was not sent")
        return InvoiceMailOut(sent=False)


@admin_router.get("/businesses/{tenant_id}/topups", response_model=AdminTopupsOut)
def admin_topups(tenant_id: uuid.UUID, principal: PrincipalDep, runtime: RuntimeDep, limit: Annotated[int, Query(ge=1, le=100)] = 20) -> AdminTopupsOut:
    """Owner and finance staff only; each look is in the staff log. Newest first. `refundable_paise` is what the refund would send back now (the same sum the refund uses)."""
    if runtime.admin is None:
        raise not_found()
    service = _service(runtime)
    try:
        return _guard(lambda: service.topups(principal.token, tenant_id, limit))
    except NotSupportedError:
        raise _unavailable() from None


@admin_router.post("/businesses/{tenant_id}/topups/{order_id}/refund/release", response_model=ReleaseOut)
def release_refund(tenant_id: uuid.UUID, order_id: OrderId, body: ReleaseIn, principal: PrincipalDep, runtime: RuntimeDep) -> ReleaseOut:
    """Owner and finance staff only (the database checks the role). The way out of a refund the provider NEVER SAW (the unused balance is out, the provider has no such refund): after an hour, and only when the
    provider itself answers that it does not know the refund, the balance goes back and the refund is closed as failed so it can be made again. 409 `refund_not_pending`, 409 `refund_too_new` (wait an hour), 409
    `refund_known_at_provider` (the provider has it: settle it by opening the top-ups list), 502 `refund_unconfirmed` (the provider cannot be asked right now)."""
    if runtime.admin is None:
        raise not_found()
    service = _service(runtime)
    try:
        return _guard(lambda: service.release_refund(principal.token, tenant_id, order_id, body))
    except RefundNotPendingError:
        raise ApiError(409, "refund_not_pending", "This top-up has no pending refund to release.") from None
    except RefundTooNewError:
        raise ApiError(409, "refund_too_new", "This refund is less than an hour old. Wait: the payment provider may just not show it yet.") from None
    except RefundKnownError:
        raise ApiError(409, "refund_known_at_provider", f"{service.provider_label()} knows this refund, so it is not released by hand. Open the top-ups list to settle it.") from None
    except RefundUnconfirmedError:
        raise ApiError(502, "refund_unconfirmed", f"{service.provider_label()} cannot be asked right now, so nothing was changed. Try again shortly.") from None
    except NotSupportedError:
        raise _unavailable() from None


@admin_router.post("/businesses/{tenant_id}/topups/{order_id}/refund", response_model=RefundOut)
def refund_topup(tenant_id: uuid.UUID, order_id: OrderId, body: RefundIn, principal: PrincipalDep, runtime: RuntimeDep) -> RefundOut:
    """Owner and finance staff only. Refunds the UNUSED part of one paid top-up (the unused balance plus its share of the GST) to the customer's payment method, takes it out of the balance and issues a credit note.
    Needs a reason in words and an idempotency key. A fresh authenticator code (403 `second_confirm_required`) is asked only while `admin.step_up_settings.required` is true; since 14 Dec 2026 it is false (the code is asked at sign-in only). Audited. 409 `refund_nothing_unused` / `refund_already_done`; 502 `refund_declined` (nothing changed) or `refund_unconfirmed` (do NOT retry: check the payment at the provider, named in the sentence: Cashfree in production)."""
    if runtime.admin is None:
        raise not_found()
    service = _service(runtime)
    try:
        return _guard(lambda: service.refund(principal.token, tenant_id, order_id, body))
    except NothingUnusedError:
        raise ApiError(409, "refund_nothing_unused", "Nothing is left to refund: the balance from that top-up was used.") from None
    except AlreadyRefundedError:
        raise ApiError(409, "refund_already_done", "That top-up already has a refund.") from None
    except NotAPaidTopupError:
        raise ApiError(404, "refund_not_a_topup", "That is not a paid top-up of this business.") from None
    except RefundDeclinedError:
        raise ApiError(502, "refund_declined", f"{service.provider_label()} did not refund. Nothing changed: the balance is back.") from None
    except RefundUnconfirmedError:
        raise ApiError(502, "refund_unconfirmed", f"The refund was asked for but not confirmed. Do not repeat it: check the payment at {service.provider_label()} first. The unused balance stays taken out until you do.") from None
    except NotSupportedError:
        raise _unavailable() from None
