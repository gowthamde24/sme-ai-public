"""The billing provider interface (job DI, ADR 0092). Only a FAKE provider exists; a real one (Razorpay Subscriptions with UPI AutoPay) is added later behind this same interface, and nothing here calls a network.

The shape follows how subscription providers actually work, so that the real one is an adapter and not a rewrite:
  * the browser's checkout (the provider's own page) collects the payment method and returns a REFERENCE (`checkout_ref`); our servers never see a card or a UPI detail;
  * `create_subscription` registers the subscription at the provider; it charges NOTHING during the trial and refuses a payment method that cannot be authorised. The trial is 14 days counted from the day the
    workspace's WhatsApp is connected, so the day of the first charge is told later with `set_trial_end` (the worker does it);
  * the provider then runs the schedule (the first charge at the end of the trial, one every month, retries after a failure) and TELLS US with events: `charge_succeeded`, `charge_failed`, `halted`
    (it gave up) and `cancelled`. A real provider delivers them by webhook (`verify_webhook` checks the signature of the raw body); the fake provider produces the same events from a clock (`events_until`);
  * every event has an id; applying an event twice changes nothing (the database keeps the ids);
  * `cancel_subscription` stops the schedule at the provider: at once during the trial, or at the end of the paid period.
Prices come from the plans catalogue and are null today: a charge with no price is never made up (`price_paise` None means the provider produces no charge event)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

from app.billing.errors import NotSupportedError

EventKind = Literal["charge_succeeded", "charge_failed", "halted", "cancelled", "order_paid", "payment_failed", "refund_seen"]


@dataclass(frozen=True)
class RefundState:
    """What the provider says about a refund we asked for: `done` (SUCCESS: the money went), `pending` (accepted, not final: PENDING, ONHOLD or a word we do not know) or `failed` (FAILED or CANCELLED: nothing went)."""

    state: Literal["done", "pending", "failed"]
    provider_ref: str | None = None


@dataclass(frozen=True)
class CreateSubscription:
    tenant_id: str
    plan_id: str
    checkout_ref: str
    trial_days: int
    # the plan's monthly price in paise, or None while the owner of the product has not set it
    price_paise: int | None
    started_at: datetime
    # billing v2: the plan is billed every month or every year (the final pricing has no card trial: trial_days 0 means the first charge is at checkout)
    interval: str = "monthly"


@dataclass(frozen=True)
class ProviderSubscription:
    provider: str
    reference: str
    # None = the provider does not know yet when the trial ends: the 14 days count from the day the workspace's WhatsApp is connected (`set_trial_end` tells it then)
    trial_ends_at: datetime | None = None


@dataclass(frozen=True)
class ProviderEvent:
    event_id: str
    tenant_id: str
    kind: EventKind
    amount_paise: int | None
    occurred_at: datetime
    # an order the provider says was paid (kind order_paid): which order and which payment
    order_id: str | None = None
    payment_id: str | None = None
    # a payment_failed event: the provider's reason as a plain word (payment_failed, payment_cancelled, ...)
    reason: str | None = None
    # a refund_seen event: the provider's id of a refund that went through (it needs a credit note)
    refund_id: str | None = None
    # a subscription charge (kind charge_succeeded): the provider's subscription the money was taken for (the payment is `payment_id`)
    subscription_id: str | None = None


@dataclass(frozen=True)
class OrderRequest:
    """A one-time payment the customer makes on the provider's own page: a wallet top-up, the pay-as-you-go fee, the prorated amount of an upgrade. `amount_paise` is what the provider charges (GST included)."""

    tenant_id: str
    purpose: str
    amount_paise: int
    receipt: str
    customer_email: str | None = None   # the payer's own address and mobile, passed on to the provider's page only (never stored, never logged); none = the provider's neutral placeholder
    customer_phone: str | None = None


@dataclass(frozen=True)
class OrderCreated:
    provider: str
    order_id: str
    key_id: str | None
    # Cashfree: the session id the hosted checkout opens with (None for the other providers)
    payment_session_id: str | None = None


@dataclass(frozen=True)
class OneOffCharge:
    """A single payment outside the monthly schedule (a top-up pack, the pro-rata of an upgrade). `idempotency_key` makes a retry harmless at the provider."""

    tenant_id: str
    checkout_ref: str
    amount_paise: int
    description: str
    idempotency_key: str


@dataclass(frozen=True)
class ChargeResult:
    provider: str
    reference: str


class BillingProvider(Protocol):
    name: str
    mode: str   # "test", "live" or "fake": what a payment on this provider really is (shown to the web so a test payment is never mistaken for a real one)

    def create_subscription(self, request: CreateSubscription) -> ProviderSubscription:
        """Register the subscription with a trial. Raises PaymentMethodDeclinedError when the payment method cannot be authorised. Charges nothing."""
        ...

    def set_trial_end(self, reference: str, trial_ends_at: datetime) -> None:
        """Tell the provider the day the trial ends, which is the day of the first charge. The trial counts from the day the workspace's WhatsApp is connected (owner decision 25 Oct 2026), so this is known
        only then. Safe to repeat for the same day."""
        ...

    def cancel_subscription(self, reference: str, *, at_period_end: bool, now: datetime) -> None:
        """Stop the schedule. Unknown or already cancelled: nothing happens (cancelling is safe to repeat)."""
        ...

    def charge_once(self, charge: OneOffCharge) -> ChargeResult:
        """Take one payment now. Raises PaymentMethodDeclinedError when the payment method is refused; then nothing was charged. The same idempotency key never charges twice."""
        ...

    def create_order(self, request: OrderRequest) -> OrderCreated:
        """A one-time payment (a top-up, the pay-as-you-go fee, the prorated amount of an upgrade) the customer pays on the provider's own page."""
        ...

    def verify_order_payment(self, order_id: str, payment_id: str, signature: str) -> bool:
        """The checkout's own answer for a paid order: true only when the signature is the provider's."""
        ...

    def refund_payment(self, payment_id: str, amount_paise: int, idempotency_key: str) -> str:
        """Send `amount_paise` of a payment back to the customer's payment method; answers the provider's refund id. Raises NotSupportedError when the provider could not do it (nothing was refunded)."""
        ...

    def refund_status(self, payment_id: str, idempotency_key: str) -> RefundState | None:
        """What the provider says about the refund made with this idempotency key, or None when it cannot be read (no such refund, the provider did not answer, a provider that cannot be asked)."""
        ...

    def refund_exists(self, payment_id: str, idempotency_key: str) -> bool | None:
        """Does the provider know the refund made with this key: True, False (it never saw it: no money went) or None (cannot be told). Only a provider that can answer False lets staff release a refund it never saw."""
        ...

    def change_plan(self, reference: str, price_paise: int | None) -> None:
        """From the next charge on, the subscription costs `price_paise` a month (an upgrade). Unknown reference: nothing happens."""
        ...

    def events_until(self, now: datetime) -> list[ProviderEvent]:
        """The events that fell due up to `now` and were not handed out before. Only a provider with its own clock (the fake one) answers; a real provider uses a webhook."""
        ...

    def verify_webhook(self, headers: Mapping[str, str], raw_body: bytes) -> list[ProviderEvent]:
        """Check the signature of the raw body and read the events. Raises NotSupportedError for a provider without webhooks."""
        ...


class ClosedBilling:
    """The provider of a PRODUCTION API that has no LIVE payment account (26 Nov 2026): nothing can be paid, so nothing can be credited or subscribed for. The fake provider accepts the signature `sig_fake_ok`
    and a Razorpay TEST payment carries a valid signature too: on a production wallet either would be free money. Every payment door answers "not available"; reads and cancels that touch no money are harmless."""

    name = "closed"
    mode = "fake"

    def create_subscription(self, request: CreateSubscription) -> ProviderSubscription:
        raise NotSupportedError("payments are not open")

    def set_trial_end(self, reference: str, trial_ends_at: datetime) -> None:
        return None

    def cancel_subscription(self, reference: str, *, at_period_end: bool, now: datetime) -> None:
        return None

    def charge_once(self, charge: OneOffCharge) -> ChargeResult:
        raise NotSupportedError("payments are not open")

    def create_order(self, request: OrderRequest) -> OrderCreated:
        raise NotSupportedError("payments are not open")

    def verify_order_payment(self, order_id: str, payment_id: str, signature: str) -> bool:
        return False

    def refund_payment(self, payment_id: str, amount_paise: int, idempotency_key: str) -> str:
        raise NotSupportedError("payments are not open")

    def refund_status(self, payment_id: str, idempotency_key: str) -> RefundState | None:
        return None

    def refund_exists(self, payment_id: str, idempotency_key: str) -> bool | None:
        return None

    def change_plan(self, reference: str, price_paise: int | None) -> None:
        return None

    def events_until(self, now: datetime) -> list[ProviderEvent]:
        return []

    def verify_webhook(self, headers: Mapping[str, str], raw_body: bytes) -> list[ProviderEvent]:
        raise NotSupportedError("payments are not open")


def build_provider(name: str, razorpay: tuple[str, str, str] | None = None, *, live_ok: bool = False, cashfree: tuple[str, str, str | None, str | None, str | None] | None = None, cashfree_live_ok: bool = False) -> BillingProvider:
    """The provider named by BILLING_PROVIDER: `fake` (default) or `razorpay` (key id, key secret, webhook secret; a LIVE key only with RAZORPAY_LIVE_OK). Anything else stops the process at start rather than silently choosing one."""
    if name == "fake":
        from app.billing.fake import FakeBillingProvider

        return FakeBillingProvider()
    if name == "razorpay":
        from app.billing.razorpay import RazorpayBilling

        if razorpay is None:
            raise ValueError("BILLING_PROVIDER=razorpay needs BILLING_RAZORPAY_KEY_ID, BILLING_RAZORPAY_KEY_SECRET and BILLING_RAZORPAY_WEBHOOK_SECRET")
        return RazorpayBilling(*razorpay, live_ok=live_ok)
    if name == "cashfree":
        from app.billing.cashfree import CashfreeBilling

        if cashfree is None:
            raise ValueError("BILLING_PROVIDER=cashfree needs CASHFREE_APP_ID and CASHFREE_SECRET_KEY (and CASHFREE_WEBHOOK_SECRET when it differs)")
        app_id, secret, webhook, return_url, notify_url = cashfree
        return CashfreeBilling(app_id, secret, webhook, live_ok=cashfree_live_ok, return_url=return_url, notify_url=notify_url)
    raise ValueError("BILLING_PROVIDER must be 'fake', 'razorpay' or 'cashfree'")
