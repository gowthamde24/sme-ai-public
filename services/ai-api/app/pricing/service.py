# ruff: noqa: E501
"""Billing v2 reads and the free start (the owner's final pricing of 13 Nov 2026). The database holds the rules (migration 20261231560000); here they are turned into the words and numbers a screen shows, all in rupees."""

from __future__ import annotations

import logging
import math
import uuid
from collections.abc import Callable
from typing import Any, Protocol, cast

from app.billing.errors import NotSupportedError
from app.billing.provider import BillingProvider, CreateSubscription, OrderRequest, ProviderEvent
from app.crm.repository import NotFoundError
from app.errors import ApiError
from app.pricing.inr import inr, minutes_text
from app.pricing.models import (
    AutoRepliesOut,
    BalanceOut,
    CatalogueOut,
    ChangeQuoteOut,
    EstimateIn,
    EstimateOut,
    FreeStartOut,
    InvoiceOut,
    InvoicesOut,
    OrderIn,
    OrderOut,
    PlanOut,
    PromoRedeemOut,
    SubscriptionCheckoutOut,
    SubscriptionOut,
)
from app.rpc_base import RpcClient
from app.scheduler.session import SignInError
from app.tenancy.repository import RepositoryError

LOW_MINUTES = 4   # a balance under about 4 minutes of calling (and no included minutes left) is "low": the database's pricing.settings.low_balance_minutes says the same (credits top-up, 24 Nov 2026)


logger = logging.getLogger("app.pricing")

PAYG = "payg"   # pay per use: the plan with no monthly fee


class FairUseError(RepositoryError):
    """SM992: a plan with Lead Finder is unlimited up to a fair-use number of searches a month."""


class OrderRefusedError(RepositoryError):
    """22023: the amount or the plan of an order is not allowed (a top-up outside Rs 100 to Rs 1,00,000, a change with nothing to pay, an unknown plan)."""


class SellerDetailsMissingError(Exception):
    """BILLING_NEEDS_SELLER_DETAILS: the invoice seller's legal name, address or SAC code is empty, so no payment order is made (an invoice is frozen when it is issued). `missing` holds the NAMES only."""

    def __init__(self, missing: list[str]) -> None:
        super().__init__("seller details missing")
        self.missing = missing


class PaymentNotVerifiedError(Exception):
    """The provider's signature on a payment did not check: nothing was credited."""


PROMO_WORDS = {
    "unknown_code": "That code is not right. Check it and try again.",
    "paused": "That code is not active right now.",
    "not_started": "That code cannot be used yet.",
    "expired": "That code has ended.",
    "used_up": "That code has been used up.",
    "already_used": "You have already used that code.",
    "not_for_this_business": "That code is not for this business.",
    "too_many_tries": "Too many tries. Please wait an hour and try again.",
}


class PricingRepository(Protocol):
    def catalogue(self, token: str) -> dict[str, Any]: ...
    def balance(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def free_start(self, token: str, tenant_id: uuid.UUID, phone_hash: str | None) -> dict[str, Any]: ...
    def subscribe(self, token: str, tenant_id: uuid.UUID, plan_id: str, interval: str, provider: str, provider_ref: str | None, payment_ref: str) -> dict[str, Any]: ...
    def change_quote(self, token: str, tenant_id: uuid.UUID, plan_id: str, interval: str) -> dict[str, Any]: ...
    def change_apply(self, token: str, tenant_id: uuid.UUID, plan_id: str, interval: str, ref: str) -> dict[str, Any]: ...
    def cancel(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]: ...
    def order_create(self, token: str, tenant_id: uuid.UUID, order_id: str, purpose: str, amount_paise: int | None, plan_id: str | None, interval: str | None) -> dict[str, Any]: ...
    def order_settle(self, token: str, tenant_id: uuid.UUID, order_id: str, payment_ref: str, paid_paise: int | None = None) -> dict[str, Any]: ...
    def order_note_method(self, token: str, tenant_id: uuid.UUID, order_id: str, method: str) -> dict[str, Any]: ...
    def order_failed(self, token: str, order_id: str, code: str) -> dict[str, Any]: ...
    def refund_seen(self, token: str, order_id: str, refund_id: str) -> dict[str, Any]: ...
    def plan_order_record(self, token: str, tenant_id: uuid.UUID, order_id: str, plan_id: str, interval: str, total_paise: int) -> dict[str, Any]: ...
    def orders_open(self, token: str, tenant_id: uuid.UUID | None, limit: int) -> list[dict[str, Any]]: ...
    def paid_unmatched(self, token: str, tenant_id: uuid.UUID, payment_ref: str) -> dict[str, Any]: ...
    def provider_event(self, token: str, tenant_id: uuid.UUID, event_id: str, kind: str, amount_paise: int | None, subscription_ref: str | None = None, payment_ref: str | None = None) -> dict[str, Any]: ...
    def invoices(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]: ...


class PostgrestPricingRepository:
    def __init__(
        self,
        rest_url: str,
        anon_key: str,
        *,
        client: Any = None,
        server_token: Callable[[], str] | None = None,
    ) -> None:
        self._rpc = RpcClient(rest_url, anon_key, {"SM992": FairUseError, "22023": OrderRefusedError}, client=client)
        self._server_token = server_token

    def close(self) -> None:
        self._rpc.close()

    def _server(self) -> str:
        """The billing server identity's token. The database records money for this identity only; the route has already proved that the caller is the workspace's Owner, and the payment is checked
        with the provider before anything is settled. Without that account (or when it cannot sign in) payments are unavailable: nothing is sent."""
        if self._server_token is None:
            raise NotSupportedError("the billing server account is not configured")
        try:
            return str(self._server_token())
        except SignInError:
            logger.error("billing: the server account could not sign in")
            raise NotSupportedError("the billing server account could not sign in") from None

    def catalogue(self, token: str) -> dict[str, Any]:
        return self._rpc.object(token, "pricing_catalogue", {})

    def balance(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "pricing_balance", {"p_tenant_id": str(tenant_id)})

    def free_start(self, token: str, tenant_id: uuid.UUID, phone_hash: str | None) -> dict[str, Any]:
        return self._rpc.object(self._server(), "pricing_free_start_grant", {"p_tenant_id": str(tenant_id), "p_phone_hash": phone_hash})

    def auto_replies(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "auto_reply_usage", {"p_tenant_id": str(tenant_id)})

    def promo_redeem(self, token: str, tenant_id: uuid.UUID, code: str) -> dict[str, Any]:
        return self._rpc.object(token, "promo_redeem", {"p_tenant_id": str(tenant_id), "p_code": code})

    def subscribe(self, token: str, tenant_id: uuid.UUID, plan_id: str, interval: str, provider: str, provider_ref: str | None, payment_ref: str) -> dict[str, Any]:
        return self._rpc.object(self._server(), "pricing_subscribe", {"p_tenant_id": str(tenant_id), "p_plan_id": plan_id, "p_interval": interval, "p_provider": provider, "p_provider_ref": provider_ref, "p_payment_ref": payment_ref})

    def change_quote(self, token: str, tenant_id: uuid.UUID, plan_id: str, interval: str) -> dict[str, Any]:
        return self._rpc.object(token, "pricing_change_quote", {"p_tenant_id": str(tenant_id), "p_plan_id": plan_id, "p_interval": interval})

    def change_apply(self, token: str, tenant_id: uuid.UUID, plan_id: str, interval: str, ref: str) -> dict[str, Any]:
        return self._rpc.object(self._server(), "pricing_change_apply", {"p_tenant_id": str(tenant_id), "p_plan_id": plan_id, "p_interval": interval, "p_payment_ref": ref})

    def cancel(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "pricing_cancel", {"p_tenant_id": str(tenant_id)})

    def order_create(self, token: str, tenant_id: uuid.UUID, order_id: str, purpose: str, amount_paise: int | None, plan_id: str | None, interval: str | None) -> dict[str, Any]:
        return self._rpc.object(self._server(), "pricing_order_create", {"p_tenant_id": str(tenant_id), "p_order_id": order_id, "p_purpose": purpose, "p_amount_paise": amount_paise, "p_plan_id": plan_id, "p_interval": interval})

    def order_settle(self, token: str, tenant_id: uuid.UUID, order_id: str, payment_ref: str, paid_paise: int | None = None) -> dict[str, Any]:
        args: dict[str, Any] = {"p_tenant_id": str(tenant_id), "p_order_id": order_id, "p_payment_ref": payment_ref}
        if paid_paise is not None:   # the webhook knows what was paid: the database refuses to credit a different amount than the order's total
            args["p_paid_paise"] = paid_paise
        return self._rpc.object(self._server(), "pricing_order_settle", args)

    def seller_ready(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        return self._rpc.object(token, "pricing_seller_ready", {"p_tenant_id": str(tenant_id)})

    def order_note_method(self, token: str, tenant_id: uuid.UUID, order_id: str, method: str) -> dict[str, Any]:
        return self._rpc.object(self._server(), "pricing_order_note_method", {"p_tenant_id": str(tenant_id), "p_order_id": order_id, "p_method": method})

    def plan_order_record(self, token: str, tenant_id: uuid.UUID, order_id: str, plan_id: str, interval: str, total_paise: int) -> dict[str, Any]:
        return self._rpc.object(self._server(), "pricing_plan_order_record", {"p_tenant_id": str(tenant_id), "p_order_id": order_id, "p_plan_id": plan_id, "p_interval": interval, "p_total_paise": total_paise})

    def orders_open(self, token: str, tenant_id: uuid.UUID | None, limit: int) -> list[dict[str, Any]]:
        got: Any = self._rpc.call(self._server(), "pricing_orders_open", {"p_tenant_id": str(tenant_id) if tenant_id else None, "p_limit": limit})
        return [x for x in got if isinstance(x, dict)] if isinstance(got, list) else []

    def paid_unmatched(self, token: str, tenant_id: uuid.UUID, payment_ref: str) -> dict[str, Any]:
        return self._rpc.object(token, "scheduler_billing_paid_unmatched", {"p_tenant_id": str(tenant_id), "p_payment_ref": payment_ref})

    def refund_seen(self, token: str, order_id: str, refund_id: str) -> dict[str, Any]:
        return self._rpc.object(token, "scheduler_billing_refund_seen", {"p_order_id": order_id, "p_refund_id": refund_id})

    def order_failed(self, token: str, order_id: str, code: str) -> dict[str, Any]:
        return self._rpc.object(token, "pricing_order_failed", {"p_order_id": order_id, "p_code": code})

    def provider_event(self, token: str, tenant_id: uuid.UUID, event_id: str, kind: str, amount_paise: int | None, subscription_ref: str | None = None, payment_ref: str | None = None) -> dict[str, Any]:
        args: dict[str, Any] = {"p_tenant_id": str(tenant_id), "p_event_id": event_id, "p_kind": kind, "p_amount_paise": amount_paise}
        if subscription_ref is not None:   # a charge is compared with the subscription this workspace holds, and counted once per payment
            args["p_subscription_ref"] = subscription_ref
        if payment_ref is not None:
            args["p_payment_ref"] = payment_ref
        return self._rpc.object(token, "pricing_provider_event", args)

    def invoices(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        return list(self._rpc.array(token, "pricing_invoices", {"p_tenant_id": str(tenant_id)}))


def _plan_lines(p: dict[str, Any], extra_number_paise: int = 49900) -> list[str]:
    free = int(p["monthly_paise"]) == 0   # pay per use: no monthly fee, talk time only
    lines = ["No monthly fee: pay only for talk time" if free else f"{inr(p['monthly_paise'])} a month" + (" for your business number and the app" if p["included_minutes"] == 0 else "")]
    lines.append(f"{p['included_minutes']:,} call minutes included, then {inr(p['rate_paise_per_minute'])} a minute" if p["included_minutes"] else f"{inr(p['rate_paise_per_minute'])} a minute for calls")
    lines.append(f"A business number is {inr(extra_number_paise)} a month, taken from your credits" if free else f"{p['numbers_included']} business number included, {inr(extra_number_paise)} a month for each extra one")
    lines.append("Lead Finder: unlimited searches (fair use)" if p["lead_finder"] else f"Lead Finder: {p['free_searches_month']} free searches a month, then {inr(p['extra_search_paise'])} each")
    lines.append("Billed per 30 seconds. Calls nobody answers are free.")
    return lines


def plan_out(p: dict[str, Any], extra_number_paise: int = 49900) -> PlanOut:
    return PlanOut(
        id=p["id"], name=p["name"], monthly_paise=p["monthly_paise"], monthly_text="No monthly fee" if int(p["monthly_paise"]) == 0 else f"{inr(p['monthly_paise'])} a month", included_minutes=p["included_minutes"], rate_paise_per_minute=p["rate_paise_per_minute"], rate_text=f"{inr(p['rate_paise_per_minute'])} a minute",
        numbers_included=p["numbers_included"], lead_finder=bool(p["lead_finder"]), free_searches_month=p["free_searches_month"], extra_search_paise=p["extra_search_paise"], lines=_plan_lines(p, extra_number_paise),
    )


def catalogue_out(doc: dict[str, Any]) -> CatalogueOut:
    gst = float(doc["gst_percent"])
    extra = int(doc.get("extra_number_paise") or 49900)
    return CatalogueOut(gst_percent=gst, gst_text=f"+{gst:g}% GST on invoices", free_start_paise=int(doc["free_start_paise"]), free_start_text=f"{inr(int(doc['free_start_paise']))} free to start, no card",
                        extra_number_paise=extra, extra_number_text=f"{inr(extra)} a month for each extra number", plans=[plan_out(p, extra) for p in doc["plans"]])


def balance_out(doc: dict[str, Any], rate: int | None = None, *, exempt: bool = False) -> BalanceOut:
    paise = int(doc["balance_paise"])
    minutes = int(doc.get("minutes_estimate") or 0)
    left_half = max(int(doc["included_minutes"]) * 2 - int(doc.get("included_half_used") or 0), 0)
    sub = doc.get("subscription")
    free_left = int(doc.get("free_start_left_paise") or 0)
    return BalanceOut(
        balance_paise=paise, balance_text=inr(paise), minutes_estimate=minutes, summary_text=f"{inr(paise)} · {minutes_text(minutes)}", plan_id=doc["plan_id"], plan_name=doc["plan_name"],
        low=not exempt and minutes < LOW_MINUTES and max(int(doc["included_minutes"]) * 2 - int(doc.get("included_half_used") or 0), 0) == 0, topup_available=True, free_start_granted=bool(doc.get("free_start_granted")), owed_paise=max(int(doc.get("owed_paise") or 0), 0), free_start_left_paise=free_left,
        free_start_left_text=inr(free_left) if free_left else None, included_minutes=int(doc["included_minutes"]), included_minutes_left=left_half // 2,
        subscription=SubscriptionOut.model_validate(sub) if isinstance(sub, dict) else None, exempt=exempt,
    )


class PricingService:
    def __init__(self, repository: PricingRepository, provider: BillingProvider | None = None, *, payg_only: bool = False, require_seller_details: bool = False) -> None:
        self._repo = repository
        self._provider = provider
        self._payg_only = payg_only   # PAY_PER_USE_ONLY: the other plans are not shown and nobody new can take one
        self._require_seller = require_seller_details   # BILLING_NEEDS_SELLER_DETAILS

    def _seller_ready(self, token: str, tenant_id: uuid.UUID) -> None:
        if not self._require_seller:
            return
        answer = cast(Any, self._repo).seller_ready(token, tenant_id)   # not part of the Protocol: only the database repository has it (the switch is off in every fake)
        if answer.get("ready") is not True:
            missing = answer.get("missing")
            raise SellerDetailsMissingError([str(m) for m in missing] if isinstance(missing, list) else [])

    def catalogue(self, token: str) -> CatalogueOut:
        doc = self._repo.catalogue(token)
        if self._payg_only:
            doc = {**doc, "plans": [p for p in doc["plans"] if p["id"] == PAYG]}
        return catalogue_out(doc)

    def _refuse_new(self, token: str, tenant_id: uuid.UUID, plan_id: str) -> None:
        """With PAY_PER_USE_ONLY the only plan anyone can move to is pay per use. A business may still pay again for the plan it is ON (a plan is bought month by month), so nothing that exists stops working."""
        if self._payg_only and plan_id != PAYG and self._repo.balance(token, tenant_id).get("plan_id") != plan_id:
            raise ApiError(422, "plan_not_offered", "That plan is not offered any more.")

    def balance(self, token: str, tenant_id: uuid.UUID, *, exempt: bool = False) -> BalanceOut:
        return balance_out(self._repo.balance(token, tenant_id), exempt=exempt)

    def auto_replies(self, token: str, tenant_id: uuid.UUID) -> AutoRepliesOut:
        """The count is the database's; this only turns paise into credits (1 credit = Rs 1)."""
        d = cast(Any, self._repo).auto_replies(token, tenant_id)   # (kept off the Protocol, like promo_redeem)
        return AutoRepliesOut(
            enabled=d["enabled"], used=d["used"], free_limit=d["free_limit"], has_paid_number=d["has_paid_number"], resets_on=d["resets_on"], price_credits_per_100=int(d["price_paise_per_100"]) / 100,
            charged_credits=int(d["charged_paise"]) / 100, wallet_credits=int(d["balance_paise"]) / 100, low_credits=d["low_credits"],
        )

    def free_start(self, token: str, tenant_id: uuid.UUID, phone_hash: str | None = None) -> FreeStartOut:
        got = self._repo.free_start(token, tenant_id, phone_hash)
        paise = int(got["balance_paise"])
        return FreeStartOut(granted=bool(got["granted"]), reason=got.get("reason"), balance_paise=paise, balance_text=inr(paise))

    def promo_redeem(self, token: str, tenant_id: uuid.UUID, code: str) -> PromoRedeemOut:
        """The Owner types a code. The database does everything (once per business and per person, dates, limit, tries an hour); this only turns its closed answer into plain words and rupees."""
        repo: Any = self._repo   # (kept off the Protocol so the older fakes of the tests need no change; the real repository has it)
        got = repo.promo_redeem(token, tenant_id, code)
        if got.get("redeemed") is True:
            credit, balance = int(got["credit_paise"]), int(got["balance_paise"])
            return PromoRedeemOut(redeemed=True, replayed=bool(got.get("replayed")), credit_paise=credit, credit_text=inr(credit), balance_paise=balance, balance_text=inr(balance),
                                  text=f"{inr(credit)} of free credit is in your balance." if not got.get("replayed") else "This code was already used for this business. Nothing more was added.")
        reason = str(got.get("reason"))
        if reason not in PROMO_WORDS:
            reason = "unknown_code"
        return PromoRedeemOut(redeemed=False, reason=reason, text=PROMO_WORDS[reason])  # type: ignore[arg-type]

    def estimate(self, token: str, tenant_id: uuid.UUID, body: EstimateIn) -> EstimateOut:
        """Time and rupees for a planned job: calls x average minutes x the rate of THIS business's plan, each call rounded up to the next half minute (billed per 30 seconds), the plan's included minutes used first."""
        doc = self._repo.balance(token, tenant_id)
        rate = int(doc["rate_paise_per_minute"])
        per_call_half = math.ceil(body.avg_minutes * 2 - 1e-9)
        total_half = per_call_half * body.calls
        left_half = max(int(doc["included_minutes"]) * 2 - int(doc.get("included_half_used") or 0), 0)
        included_half = min(total_half, left_half)
        paid_half = total_half - included_half
        cost = paid_half * (rate // 2)
        balance = int(doc["balance_paise"])
        hours, mins = divmod(int(round(total_half / 2)), 60)
        time_text = "about " + (f"{hours} h " if hours else "") + f"{mins} min of calling"
        return EstimateOut(
            calls=body.calls, avg_minutes=body.avg_minutes, total_minutes=total_half / 2, included_minutes_used=included_half / 2, paid_minutes=paid_half / 2, rate_text=f"{inr(rate)} a minute",
            cost_paise=cost, cost_text=inr(cost), time_text=time_text, balance_paise=balance, enough=balance >= cost, shortfall_text=None if balance >= cost else f"{inr(cost - balance)} more needed",
        )

    # ------------------------------------------------------------------------------------------------ paying: subscribe, change, cancel, orders, invoices
    def _plan(self, token: str, plan_id: str) -> dict[str, Any]:
        plan = next((p for p in self._repo.catalogue(token)["plans"] if p["id"] == plan_id), None)
        if plan is None:
            raise OrderRefusedError("22023")
        return dict(plan)

    def _need_provider(self) -> BillingProvider:
        if self._provider is None:
            raise NotSupportedError("no payment provider")
        return self._provider

    def _base(self, token: str, plan_id: str, interval: str) -> int:
        plan = self._plan(token, plan_id)
        return int(plan["monthly_paise"])   # monthly plans only (owner, 20 Nov 2026)

    def subscription_checkout(self, token: str, tenant_id: uuid.UUID, plan_id: str, interval: str) -> SubscriptionCheckoutOut:
        """Step 1 of subscribing: the subscription the provider's checkout will authorise (nothing is charged yet). The fake provider has no such step."""
        from datetime import UTC, datetime

        self._refuse_new(token, tenant_id, plan_id)
        base, provider = self._base(token, plan_id, interval), self._need_provider()
        if provider.name == "closed":   # the production guard (no live account): the door is closed, not an error of ours
            raise NotSupportedError("closed")
        self._seller_ready(token, tenant_id)   # BILLING_NEEDS_SELLER_DETAILS: no subscription is opened while the invoice seller's details are empty
        key_id: str | None = None
        sub_id: str | None = None
        begin = getattr(provider, "begin_checkout", None)
        if begin is not None:
            session = begin(CreateSubscription(tenant_id=str(tenant_id), plan_id=plan_id, checkout_ref="", trial_days=0, price_paise=base, started_at=datetime.now(UTC), interval=interval))
            key_id, sub_id = session.key_id, session.subscription_id
        gst = _gst(base, self._repo.catalogue(token))
        plan_order = getattr(provider, "plan_order", None)
        if plan_order is not None:   # Cashfree: a plan is paid by an order (no mandate); the order carries our workspace, the plan and the interval, and the total the checkout charges
            import uuid as _uuid

            made = plan_order(OrderRequest(tenant_id=str(tenant_id), purpose=f"plan:{plan_id}:{interval}", amount_paise=base + gst, receipt=_uuid.uuid4().hex[:30]))
            # written down BEFORE the customer can pay: the provider's report then finds it even when the browser never comes back
            self._repo.plan_order_record(token, tenant_id, made.order_id, plan_id, interval, base + gst)
            return SubscriptionCheckoutOut(provider=provider.name, key_id=None, subscription_id=None, plan_id=plan_id, interval=interval, amount_text=inr(base), gst_text=inr(gst), total_text=inr(base + gst),  # type: ignore[arg-type]
                                           order_id=made.order_id, payment_session_id=made.payment_session_id, mode=getattr(provider, "mode", None), amount_paise=base + gst, currency="INR")
        return SubscriptionCheckoutOut(provider=provider.name, key_id=key_id, subscription_id=sub_id, plan_id=plan_id, interval=interval, amount_text=inr(base), gst_text=inr(gst), total_text=inr(base + gst))  # type: ignore[arg-type]

    def subscribe(self, token: str, tenant_id: uuid.UUID, plan_id: str, interval: str, checkout_ref: str) -> BalanceOut:
        """Step 2: the checkout returned its reference; the provider checks it (a wrong signature refuses), then the plan is recorded and the first invoice written, once per payment."""
        from datetime import UTC, datetime

        base, provider = self._base(token, plan_id, interval), self._need_provider()
        verify_plan = getattr(provider, "verify_plan_payment", None)
        # a provider with a checkout step ties the payment below to this plan, and step 1 refuses a new one: what is proven here was started before the switch, and money already taken is honoured
        if verify_plan is None and not hasattr(provider, "begin_checkout"):
            self._refuse_new(token, tenant_id, plan_id)
        if verify_plan is not None:   # Cashfree: `cf:<order_id>`; the ORDER is looked up at Cashfree and must be PAID, for THIS workspace, THIS plan and the exact total: a top-up's or another plan's paid order never starts a plan
            if not checkout_ref.startswith("cf:"):
                raise PaymentNotVerifiedError(checkout_ref)
            total = base + _gst(base, self._repo.catalogue(token))
            proof = verify_plan(checkout_ref[3:], str(tenant_id), f"plan:{plan_id}:{interval}", total)
            if not proof:
                raise PaymentNotVerifiedError(checkout_ref)
            self._repo.subscribe(token, tenant_id, plan_id, interval, provider.name, checkout_ref[3:], str(proof)[:100])
            return self.balance(token, tenant_id)
        made = provider.create_subscription(CreateSubscription(tenant_id=str(tenant_id), plan_id=plan_id, checkout_ref=checkout_ref, trial_days=0, price_paise=base, started_at=datetime.now(UTC), interval=interval))
        parts = checkout_ref.split(".")
        payment_ref = parts[1] if provider.name == "razorpay" and len(parts) == 3 else f"pay_{made.reference}"[:100]
        self._repo.subscribe(token, tenant_id, plan_id, interval, provider.name, made.reference, payment_ref)
        return self.balance(token, tenant_id)

    def check_open_orders(self, token: str, tenant_id: uuid.UUID | None, *, limit: int = 50) -> dict[str, int]:
        """The catch-up for a payment neither the browser nor the provider's report settled: each order still open is looked up AT THE PROVIDER, and settled only when it is paid there (a plan: for this
        workspace, this plan and the exact total). Safe to repeat; one order's failure never stops the others."""
        provider = self._need_provider()
        proof, plan_proof = getattr(provider, "paid_payment_id", None), getattr(provider, "verify_plan_payment", None)
        counts = {"checked": 0, "settled": 0, "failed": 0}
        if not callable(proof):
            return counts
        for o in self._repo.orders_open(token, tenant_id, limit):
            counts["checked"] += 1
            try:
                order_id, tenant = str(o["order_id"]), uuid.UUID(str(o["tenant_id"]))
                if o.get("purpose") == "plan_start":
                    ref = plan_proof(order_id, str(tenant), f"plan:{o['plan_id']}:{o['interval']}", int(o["total_paise"])) if callable(plan_proof) else None
                else:
                    ref = proof(order_id)
                if ref and self._settled(token, tenant, order_id, str(ref), provider=provider).get("settled"):
                    counts["settled"] += 1
            except Exception:  # noqa: BLE001 - one order's trouble is counted and the rest go on
                logger.warning("an open order could not be checked")
                counts["failed"] += 1
        return counts

    def change_quote(self, token: str, tenant_id: uuid.UUID, plan_id: str, interval: str) -> ChangeQuoteOut:
        self._refuse_new(token, tenant_id, plan_id)
        q = self._repo.change_quote(token, tenant_id, plan_id, interval)
        due, gst, total, credit = int(q["amount_due_paise"]), int(q["gst_paise"]), int(q["total_due_paise"]), int(q["credit_paise"])
        return ChangeQuoteOut(from_plan=q["from_plan"], to_plan=q["to_plan"], days_left=int(q["days_left"]), days_in_period=int(q["days_in_period"]), amount_text=inr(due), gst_text=inr(gst), total_text=inr(total),
                              total_paise=total, credit_text=f"{inr(credit)} goes to your balance" if credit else None, needs_payment=total > 0)

    def downgrade(self, token: str, tenant_id: uuid.UUID, plan_id: str, interval: str) -> BalanceOut:
        """A change with nothing to pay: the plan changes now and the unused share is credited to the balance. Refused (OrderRefusedError) when something is due: that goes through an order."""
        import hashlib

        self._refuse_new(token, tenant_id, plan_id)
        quote = self._repo.change_quote(token, tenant_id, plan_id, interval)
        if int(quote["amount_due_paise"]) > 0:
            raise OrderRefusedError("22023")
        sub = self._repo.balance(token, tenant_id).get("subscription") or {}
        ref = "chg_" + hashlib.sha256(f"{tenant_id}|{plan_id}|{interval}|{sub.get('period_end')}".encode()).hexdigest()[:24]
        self._repo.change_apply(token, tenant_id, plan_id, interval, ref)
        return self.balance(token, tenant_id)

    def cancel(self, token: str, tenant_id: uuid.UUID) -> BalanceOut:
        """Cancel at the end of the paid period. The provider is told too (it stops charging); nothing is refunded; the data stays."""
        got = self._repo.cancel(token, tenant_id)
        self.tell_provider_cancel(got)
        return balance_out(got)

    def tell_provider_cancel(self, got: dict[str, Any]) -> None:
        """The provider half of a cancel: takes `provider` and `provider_ref` OUT of the database's answer (no screen is given the reference) and, when the subscription is this API's provider's, stops
        its schedule at the end of the paid period. The shop's own cancel and the staff console's cancel on the owner's request (app/admin/console_accounts.py) both come through here, so both make
        exactly the same provider call."""
        from datetime import UTC, datetime

        ref, name = got.pop("provider_ref", None), got.pop("provider", None)
        if self._provider is not None and ref and name == self._provider.name:
            self._provider.cancel_subscription(str(ref), at_period_end=True, now=datetime.now(UTC))

    def create_order(self, token: str, tenant_id: uuid.UUID, body: OrderIn, *, payer_email: str | None = None, payer_phone: str | None = None) -> OrderOut:
        import uuid as _uuid

        provider = self._need_provider()
        self._seller_ready(token, tenant_id)   # before the provider is asked for an order: nothing is made while the invoice seller's details are empty
        if body.purpose == "topup":
            if body.amount_paise is None:
                raise OrderRefusedError("22023")
            base = int(body.amount_paise)
        elif body.purpose == "payg_fee":
            base = int(self._plan(token, "payg")["monthly_paise"])
            if base <= 0:   # pay per use: there is no monthly fee to order (a provider cannot take a Rs 0 order)
                raise OrderRefusedError("22023")
        else:
            if body.plan_id is None or body.interval is None:
                raise OrderRefusedError("22023")
            self._refuse_new(token, tenant_id, body.plan_id)
            base = int(self._repo.change_quote(token, tenant_id, body.plan_id, body.interval)["amount_due_paise"])
        gst = _gst(base, self._repo.catalogue(token))
        made = provider.create_order(OrderRequest(tenant_id=str(tenant_id), purpose=body.purpose, amount_paise=base + gst, receipt=_uuid.uuid4().hex[:30], customer_email=payer_email, customer_phone=payer_phone))
        try:
            stored = self._repo.order_create(token, tenant_id, made.order_id, body.purpose, body.amount_paise, body.plan_id, body.interval)
        except Exception as exc:
            # the provider's order exists but ours was not written (15 Dec 2026: three such orders were left at Cashfree by a missing server account): one line names it, so an orphan can be traced and left to expire
            logger.error("billing order made at %s but not stored: %s (%s)", made.provider, made.order_id, exc.__class__.__name__)
            raise
        if int(stored["total_paise"]) != base + gst:   # the database's own sum differs from what the provider was asked: never let the customer pay a different amount
            raise OrderRefusedError("22023")
        return OrderOut(provider=made.provider, order_id=made.order_id, key_id=made.key_id, payment_session_id=made.payment_session_id, mode=getattr(provider, "mode", None), purpose=body.purpose, amount_text=inr(base), gst_text=inr(gst), total_paise=base + gst, total_text=inr(base + gst))  # type: ignore[arg-type]

    def confirm_order(self, token: str, tenant_id: uuid.UUID, order_id: str, payment_id: str, signature: str) -> BalanceOut:
        """The browser returned the payment id and its signature: checked here, then the stored order is settled once (the balance credited / the plan changed / the fee recorded)."""
        self.settle_checked(token, tenant_id, order_id, payment_id, signature)
        return self.balance(token, tenant_id)

    def settle_checked(self, token: str, tenant_id: uuid.UUID, order_id: str, payment_id: str, signature: str) -> dict[str, Any]:
        """Check the provider's signature over "<order>|<payment>", then settle the stored order once. Answers the database's word on it ({settled, replayed, purpose}); a wrong signature settles nothing."""
        provider = self._need_provider()
        proof = getattr(provider, "paid_payment_id_strict", None) or getattr(provider, "paid_payment_id", None)
        if callable(proof):   # a provider with no browser signature (Cashfree): the order is looked up at the provider, and ITS payment reference is the one stored. "Could not be asked" raises PaymentCheckUnavailableError: nothing is settled
            real = proof(order_id)
            if not real:
                raise PaymentNotVerifiedError(order_id)
            return self._settled(token, tenant_id, order_id, str(real), provider=provider)
        if not provider.verify_order_payment(order_id, payment_id, signature):
            raise PaymentNotVerifiedError(order_id)
        return self._settled(token, tenant_id, order_id, payment_id, provider=provider)

    def _settled(self, token: str, tenant_id: uuid.UUID, order_id: str, payment_ref: str, paid_paise: int | None = None, *, provider: BillingProvider | None = None) -> dict[str, Any]:
        """Settle the order, then note how it was paid (card, UPI ...) for the invoice. The note is best effort: a provider that cannot say, or a failing call, never undoes a payment."""
        done = self._repo.order_settle(token, tenant_id, order_id, payment_ref, paid_paise)
        method_of = getattr(provider or self.provider, "payment_method_of", None)
        if callable(method_of):
            try:
                method = method_of(order_id)
                if method:
                    self._repo.order_note_method(token, tenant_id, order_id, str(method))
            except Exception:   # noqa: BLE001 - never undo a settled payment for a label
                logger.warning("payment method was not noted for an order")
        return done

    @property
    def provider(self) -> BillingProvider | None:
        return self._provider

    def invoices(self, token: str, tenant_id: uuid.UUID) -> InvoicesOut:
        return InvoicesOut(items=[InvoiceOut(number=i["number"], kind=i["kind"], subtotal_text=inr(int(i["subtotal_paise"])), gst_text=inr(int(i["gst_paise"])), total_text=inr(int(i["total_paise"])),
                                             total_paise=int(i["total_paise"]), issued_at=i["issued_at"]) for i in self._repo.invoices(token, tenant_id)])

    def apply_events(self, worker_token: str, events: list[ProviderEvent]) -> int:
        """The provider's signed events, applied once each: a renewal, a halt, a cancel, a paid order (the browser may have settled it already: then nothing happens)."""
        done = 0
        for e in events:
            if e.kind == "refund_seen":   # the same: the database finds the workspace from the order
                if e.order_id and e.refund_id:
                    self._repo.refund_seen(worker_token, e.order_id, e.refund_id)
                done += 1
                continue
            if e.kind == "payment_failed":   # carries the order but not our workspace: the database finds it from the order
                if e.order_id:
                    self._repo.order_failed(worker_token, e.order_id, e.reason or "payment_failed")
                done += 1
                continue
            tenant = uuid.UUID(e.tenant_id)
            if e.kind == "order_paid":
                if e.order_id and e.payment_id:
                    try:
                        self._settled(worker_token, tenant, e.order_id, e.payment_id, e.amount_paise)
                    except NotFoundError:   # money for which nothing here matches: written down for the staff, and the provider is not asked to send it again for ever
                        logger.error("a payment matched no order")
                        self._repo.paid_unmatched(worker_token, tenant, e.payment_id)
            else:
                self._repo.provider_event(worker_token, tenant, e.event_id, e.kind, e.amount_paise, e.subscription_id, e.payment_id if e.kind == "charge_succeeded" else None)
            done += 1
        return done


def _gst(base: int, catalogue: dict[str, Any]) -> int:
    """GST added on top, rounded half up to the paisa: the same sum as the database's pricing.gst_of."""
    return int((base * round(float(catalogue["gst_percent"]) * 100) + 5000) // 10000)

