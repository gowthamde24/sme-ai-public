"""Billing v2 (the owner's final pricing of 13 Nov 2026), all in rupees: GET /v1/pricing (any signed-in user), GET /billing/balance (any member), POST /billing/free-start (Owner), POST /billing/estimate (Owner, Admin).
Off (404) unless PRICING_V2 is on: on in staging, off in production. NOTE: no `from __future__ import annotations` here (request models are attached at registration time)."""

# ruff: noqa: E501

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path

from app.auth.deps import PrincipalDep, Runtime, TenantContext, get_runtime, require_tenant_role
from app.billing.errors import NotSupportedError
from app.businessprofile.routes import require_billing_state
from app.errors import ApiError, not_found
from app.hardening import side_reads
from app.pricing.inr import inr
from app.pricing.models import (
    AutoRepliesOut,
    BalanceOut,
    CatalogueOut,
    ChangeQuoteIn,
    ChangeQuoteOut,
    EstimateIn,
    EstimateOut,
    FreeStartOut,
    InvoicesOut,
    OrderConfirmIn,
    OrderIn,
    OrderOut,
    OrdersCheckOut,
    PaymentsDueOut,
    PromoRedeemIn,
    PromoRedeemOut,
    SubscribeIn,
    SubscriptionCheckoutIn,
    SubscriptionCheckoutOut,
)
from app.pricing.payments_due import payments_due
from app.pricing.rent_outlook import rent_outlook
from app.pricing.service import (
    OrderRefusedError,
    PaymentNotVerifiedError,
    PricingService,
    SellerDetailsMissingError,
)
from app.tenancy.models import Role

public_router = APIRouter(prefix="/v1/pricing", tags=["pricing"])
router = APIRouter(prefix="/v1/tenants/{tenant_id}/billing", tags=["pricing"])
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
AnyMember = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN, Role.SALES, Role.VIEWER))]
OwnerAdmin = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, Role.ADMIN))]
Owner = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER))]
OwnerStrong = Annotated[TenantContext, Depends(require_tenant_role(Role.OWNER, strong=True))]


def _service(runtime: Runtime) -> PricingService:
    if runtime.pricing is None:
        raise not_found()
    return runtime.pricing  # type: ignore[no-any-return]


@public_router.get("", response_model=CatalogueOut)
def catalogue(principal: PrincipalDep, runtime: RuntimeDep) -> CatalogueOut:
    return _service(runtime).catalogue(principal.token)


def _billing_exempt(runtime: Runtime, token: str, tenant_id: uuid.UUID) -> bool:
    """tenants.billing_exempt, read as GET /billing/access reads it (public.lapse_erasure_status, any member). False when it cannot be read: the balance then shows `low` as before, never a failed page."""
    return _exempt_known(runtime, token, tenant_id) is True


def _exempt_known(runtime: Runtime, token: str, tenant_id: uuid.UUID) -> bool | None:
    """The same flag; None when the read failed (a payment is then not called due: the shop may be a free one)."""
    dpdp = getattr(runtime, "dpdp", None)
    if dpdp is None:
        return False
    try:
        return bool(dpdp.repository.lapse_status(token, tenant_id).get("exempt"))
    except Exception:  # noqa: BLE001 - a flag for the screen only; nothing is charged or held on it
        return None


@router.get("/balance", response_model=BalanceOut)
def balance(ctx: AnyMember, runtime: RuntimeDep) -> BalanceOut:
    """`exempt` (audit 9, 22 Dec 2026): a billing-exempt workspace is never `low`, as pricing.is_low already says for the "Needs you" card and the low-balance notification."""
    service = _service(runtime)
    token, tenant_id = ctx.principal.token, ctx.tenant.id
    # every payment with its price and day is for the people who see Billing; and a system without phone numbers has no such payments: null in both cases
    sees_payments = ctx.role in (Role.OWNER, Role.ADMIN) and getattr(getattr(runtime, "number_listing", None), "rent_rows", None) is not None
    # fast-reads (30 Dec 2026): two steps of side-by-side reads instead of four reads one after another. First the free-shop flag and the numbers' rent rows (each swallows its own failure, as
    # before); then the balance and, only when the flag says they count (a paying shop whose flag could be read), the extra channels. A free shop never reads the channels, as before. Nothing is remembered.
    known_o, numbers_o = side_reads.together(lambda: _exempt_known(runtime, token, tenant_id), lambda: _numbers(runtime, token, tenant_id))
    known, numbers = known_o.value(), numbers_o.value()
    exempt = known is True
    wants_lines = sees_payments and not exempt and known is not None
    out_o, channels_o = side_reads.together(lambda: service.balance(token, tenant_id, exempt=exempt), lambda: _channels(runtime, token, tenant_id) if wants_lines else [])
    out: BalanceOut = out_o.value()
    if numbers is not None:
        for key, value in rent_outlook(numbers, out.balance_paise, exempt=exempt, owed_paise=out.owed_paise).items():
            setattr(out, key, value)
    if sees_payments:
        lines = channels_o.value() if wants_lines else []
        out.payments_due = PaymentsDueOut.model_validate(payments_due(None if known is None else numbers, lines, out.balance_paise, exempt=exempt, owed_paise=out.owed_paise))
    return out


def _channels(runtime: Runtime, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]] | None:
    """The extra channels a workspace pays for each month (`extra_lines_get`, any member; one database read, never the phone company). [] while the switch EXTRA_LINES is off: none is sold or renewed then.
    None when the read fails: the answer then says that something is missing."""
    service = getattr(runtime, "extra_lines", None)
    if service is None:
        return []
    try:
        return [x for x in service.overview(token, tenant_id)["extra"] if isinstance(x, dict)]
    except Exception:  # noqa: BLE001 - the balance never fails for this; `complete` false says it
        return None


def _numbers(runtime: Runtime, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]] | None:
    """The numbers' rent facts for the next rent (display only): a plain database read (`NumberListing.rent_rows`), with no verification check and no VoiceLink call, because every page frame reads
    the balance. None when there is no reader or it fails: the balance is then the balance as before."""
    rent_rows = getattr(getattr(runtime, "number_listing", None), "rent_rows", None)
    if rent_rows is None:
        return None
    try:
        return list(rent_rows(token, tenant_id))
    except Exception:  # noqa: BLE001 - the balance never fails for the rent line
        return None


@router.get("/auto-replies", response_model=AutoRepliesOut)
def auto_replies(ctx: AnyMember, runtime: RuntimeDep) -> AutoRepliesOut:
    """This month's automatic WhatsApp replies: how many, how many are free, what the others cost (docs/contracts/reply-price.md). Any member, like the balance."""
    return _service(runtime).auto_replies(ctx.principal.token, ctx.tenant.id)


@router.post("/free-start", response_model=FreeStartOut)
def free_start(ctx: Owner, runtime: RuntimeDep) -> FreeStartOut:
    """The free start, only through the SAME checks as the sign-up claim (16 Dec 2026): the confirmed e-mail, the terms, privacy and acceptable-use ticks, the blocked domains, once per person, the phone (or the smaller
    e-mail-only credit while no phone is required) and the daily caps. This route used to call the grant as the server account with no phone at all, which gave any Owner the full amount and skipped every one of those
    checks. It answers like the claim (`POST /billing/trial-claim`); nothing here can grant money on its own."""
    signup = getattr(runtime, "signup", None)
    if signup is None:
        raise not_found()   # no sign-up claim on this system: nothing is granted
    got = signup.claim(ctx.principal.token, ctx.tenant.id, None)
    paise = got.get("balance_paise")
    if paise is None:
        try:
            paise = _service(runtime).balance(ctx.principal.token, ctx.tenant.id).balance_paise
        except NotSupportedError:
            paise = 0
    return FreeStartOut(granted=bool(got.get("granted")), reason=got.get("reason"), balance_paise=int(paise), balance_text=inr(int(paise)))


@router.post("/promo", response_model=PromoRedeemOut)
def promo_redeem(body: PromoRedeemIn, ctx: Owner, runtime: RuntimeDep) -> PromoRedeemOut:
    """"Have a code?" (14 Dec 2026): the Owner redeems a promo code; free credit goes into the same balance (spent before paid top-ups, shown as Free credit). A wrong, used or ended code is a 200 with `redeemed: false`
    and one plain closed `reason`; the database limits tries to 10 an hour per person."""
    return _service(runtime).promo_redeem(ctx.principal.token, ctx.tenant.id, body.code)


@router.post("/estimate", response_model=EstimateOut)
def estimate(body: EstimateIn, ctx: OwnerAdmin, runtime: RuntimeDep) -> EstimateOut:
    return _service(runtime).estimate(ctx.principal.token, ctx.tenant.id, body)


def _unavailable() -> ApiError:
    return ApiError(503, "billing_unavailable", "The payment page is not available. Try again in a minute.")


@router.post("/subscription-checkout", response_model=SubscriptionCheckoutOut)
def subscription_checkout(body: SubscriptionCheckoutIn, ctx: Owner, runtime: RuntimeDep) -> SubscriptionCheckoutOut:
    """Step 1 of subscribing to a plan: what the browser opens the provider's checkout with (nothing is charged). The fake provider answers no key and no subscription."""
    require_billing_state(runtime, ctx.principal.token, ctx.tenant.id)
    try:
        return _service(runtime).subscription_checkout(ctx.principal.token, ctx.tenant.id, body.plan_id, body.interval)
    except OrderRefusedError:
        raise ApiError(422, "plan_unknown", "That plan does not exist.") from None
    except SellerDetailsMissingError:
        raise ApiError(409, "seller_details_missing", "Payments are not open yet. Nothing was charged.") from None
    except NotSupportedError:
        raise _unavailable() from None


@router.post("/orders/check", response_model=OrdersCheckOut)
def check_orders(ctx: Owner, runtime: RuntimeDep) -> OrdersCheckOut:
    """Call it when the Owner is back from the payment page and the balance or plan has not moved: this workspace's open payments are looked up at the payment provider and any paid one is settled. Safe to repeat."""
    try:
        return OrdersCheckOut(**_service(runtime).check_open_orders(ctx.principal.token, ctx.tenant.id, limit=10))
    except NotSupportedError:
        raise _unavailable() from None


@router.post("/subscribe", response_model=BalanceOut)
def subscribe(body: SubscribeIn, ctx: OwnerStrong, runtime: RuntimeDep) -> BalanceOut:
    """Step 2: the checkout's reference. The provider checks it, then the plan starts for a month or a year and the first invoice (price + 18% GST) is written, once per payment. Owner, second factor."""
    try:
        return _service(runtime).subscribe(ctx.principal.token, ctx.tenant.id, body.plan_id, body.interval, body.checkout_ref)
    except PaymentNotVerifiedError:
        raise ApiError(402, "payment_not_verified", "The payment could not be verified. Nothing was started.") from None
    except OrderRefusedError:
        raise ApiError(422, "plan_unknown", "That plan does not exist.") from None
    except NotSupportedError:
        raise _unavailable() from None


@router.post("/change-quote", response_model=ChangeQuoteOut)
def change_quote(body: ChangeQuoteIn, ctx: Owner, runtime: RuntimeDep) -> ChangeQuoteOut:
    """What changing plan costs now (prorated by the days left; nothing changes). An upgrade is paid with an order (`purpose: plan_change`); a downgrade is free and POST /billing/change applies it."""
    try:
        return _service(runtime).change_quote(ctx.principal.token, ctx.tenant.id, body.plan_id, body.interval)
    except OrderRefusedError:
        raise ApiError(422, "plan_unknown", "That plan does not exist.") from None


@router.post("/change", response_model=BalanceOut)
def change_plan_free(body: ChangeQuoteIn, ctx: OwnerStrong, runtime: RuntimeDep) -> BalanceOut:
    """Apply a change that costs nothing (a downgrade): the plan changes now, the unused share goes to the balance, the data stays. 422 `payment_required` when something is due (use an order)."""
    try:
        return _service(runtime).downgrade(ctx.principal.token, ctx.tenant.id, body.plan_id, body.interval)
    except OrderRefusedError:
        raise ApiError(422, "payment_required", "This change has an amount to pay. Pay it first.") from None
    except NotSupportedError:
        raise _unavailable() from None


@router.post("/plan/cancel", response_model=BalanceOut)
def cancel_plan(ctx: OwnerStrong, runtime: RuntimeDep) -> BalanceOut:
    """Cancel at the end of the paid period (nothing is refunded; the data stays). Owner, second factor."""
    try:
        return _service(runtime).cancel(ctx.principal.token, ctx.tenant.id)
    except NotSupportedError:
        raise _unavailable() from None


@router.post("/orders", response_model=OrderOut)
def create_order(body: OrderIn, ctx: Owner, runtime: RuntimeDep) -> OrderOut:
    """A one-time payment on the provider's page: a balance top-up (₹100 to ₹1,00,000), the pay-as-you-go monthly fee, or the prorated amount of an upgrade. The amount is fixed by the stored order, never by the caller later."""
    require_billing_state(runtime, ctx.principal.token, ctx.tenant.id)
    try:
        return _service(runtime).create_order(ctx.principal.token, ctx.tenant.id, body)
    except OrderRefusedError:
        raise ApiError(422, "order_refused", "That amount or plan cannot be paid for.") from None
    except SellerDetailsMissingError:
        raise ApiError(409, "seller_details_missing", "Payments are not open yet. Nothing was charged.") from None
    except NotSupportedError:
        raise _unavailable() from None


@router.post("/orders/{order_id}/confirm", response_model=BalanceOut)
def confirm_order(order_id: Annotated[str, Path(pattern=r"^[A-Za-z0-9_.:-]{3,100}$")], body: OrderConfirmIn, ctx: OwnerStrong, runtime: RuntimeDep) -> BalanceOut:
    """The checkout returned its payment id and signature: checked, then the order is settled once (the balance credited, the fee recorded or the plan changed). Safe to repeat. Owner, second factor."""
    try:
        return _service(runtime).confirm_order(ctx.principal.token, ctx.tenant.id, order_id, body.payment_id, body.signature)
    except PaymentNotVerifiedError:
        raise ApiError(402, "payment_not_verified", "The payment could not be verified. Nothing was added.") from None
    except NotSupportedError:
        raise _unavailable() from None


@router.get("/gst-invoices", response_model=InvoicesOut)
def invoices(ctx: OwnerAdmin, runtime: RuntimeDep) -> InvoicesOut:
    return _service(runtime).invoices(ctx.principal.token, ctx.tenant.id)


_ = uuid
