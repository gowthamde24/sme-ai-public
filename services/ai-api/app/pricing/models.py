# ruff: noqa: E501
"""The answers of billing v2, in rupees. Strict; no field says "credits"."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PlanOut(_Out):
    id: str
    name: str
    monthly_paise: int
    monthly_text: str            # "₹1,999 a month"
    included_minutes: int
    rate_paise_per_minute: int
    rate_text: str               # "₹4.50 a minute"
    numbers_included: int
    lead_finder: bool
    free_searches_month: int
    extra_search_paise: int
    lines: list[str]             # plain English lines for a plan card (drafts: the web may reword them)


class CatalogueOut(_Out):
    gst_percent: float
    gst_text: str                # "+18% GST on invoices"
    free_start_paise: int
    free_start_text: str         # "₹100 free to start, no card" (the amount comes from the database)
    extra_number_paise: int      # 49900: every extra business number, a month (a number with its first call line)
    extra_number_text: str       # "₹499 a month for each phone number"
    plans: list[PlanOut]


class SubscriptionOut(_Out):
    interval: Literal["monthly"]
    status: Literal["active", "past_due", "cancelled"]
    period_end: datetime
    cancel_at_period_end: bool
    price_locked_until: datetime | None


class PaymentDueOut(_Out):
    kind: Literal["number", "channel"]   # a phone number's month, or one more call at once
    due_on: str                          # the day in India (YYYY-MM-DD)
    amount_paise: int
    overdue: bool                        # the day is already past (India)


class PaymentsDueGroupOut(_Out):
    due_on: str                          # the first day of the group
    last_due_on: str
    amount_paise: int                    # everything in the group, added up
    shortfall_paise: int                 # what the balance lacks for everything due up to the end of the group, a debt included (a top-up pays it first); 0 = covered
    overdue: bool                        # something in the group is late
    kinds: list[Literal["number", "channel"]]


class PaymentsDueOut(_Out):
    """23 Dec 2026, display only (app/pricing/payments_due.py): every payment of the numbers and extra channels due within 31 days (late ones included), earliest first."""

    complete: bool                       # false: the numbers, the channels or whether the workspace is exempt (then no item at all) could not be read just now, so `items` may lack some; never say "covered" or "nothing due" then
    items: list[PaymentDueOut]
    soon: PaymentsDueGroupOut | None     # due up to 7 days from today; null = nothing
    later: PaymentsDueGroupOut | None    # the first day after that with a payment; null = none within 31 days, or something is late (then the following dates are not known yet)


class BalanceOut(_Out):
    balance_paise: int
    balance_text: str            # "₹1,550"
    minutes_estimate: int
    summary_text: str            # "₹1,550 · about 310 call minutes"
    plan_id: str
    plan_name: str
    low: bool
    topup_available: bool
    free_start_granted: bool
    owed_paise: int = 0          # whole paise owed after an inbound call ran past an empty wallet (0 otherwise); the next top-up pays it first
    free_start_left_paise: int
    free_start_left_text: str | None
    included_minutes: int
    included_minutes_left: int
    subscription: SubscriptionOut | None
    # audit 22 Dec (item 12), display only: the phone number's next rent next to the balance (app/pricing/rent_outlook.py). Null / 0 when no number renews on a known date, when exempt, or the numbers cannot be read
    next_rent_paise: int | None = None      # the rent that falls due next (the numbers renewing that day, added up), from the credits
    next_rent_due_on: str | None = None     # the day it falls due, in India (YYYY-MM-DD)
    rent_shortfall_paise: int = 0           # what the balance lacks for it: "Add Rs 411 before then to keep your number"; 0 when the balance covers it
    rent_overdue: bool = False              # the due day is already past (India): the rent is in its grace days or the number is held; the screen says "overdue", not "add before then"
    payments_due: PaymentsDueOut | None = None   # every payment of the next 31 days (numbers and extra channels); Owner and Admin only: null for Sales and Viewer, and on a system without phone numbers. The next_rent_* fields above stay as they were
    exempt: bool = False         # the workspace is billing-exempt (tenants.billing_exempt: Customer Zero, the demos; set by the operator only): never `low` (as pricing.is_low, migration 20261231998170)


class FreeStartOut(_Out):
    granted: bool
    reason: str | None   # the claim's closed word: already_granted, phone_used, closed, email_unconfirmed, email_blocked, phone_not_verified, consent_missing, email_used, daily_cap, rate
    balance_paise: int
    balance_text: str


class PromoRedeemIn(_Out):
    """A code the Owner types ("Have a code?"). Any case, spaces ignored; the database judges it."""

    code: Annotated[str, Field(min_length=1, max_length=40)]


class PromoRedeemOut(_Out):
    """`redeemed` true: the free credit is in the balance (`replayed` true when this business had already used the code: nothing more was given). False: `reason` is one plain closed word."""

    redeemed: bool
    replayed: bool | None = None
    reason: Literal["unknown_code", "paused", "not_started", "expired", "used_up", "already_used", "not_for_this_business", "too_many_tries"] | None = None
    credit_paise: int | None = None
    credit_text: str | None = None
    balance_paise: int | None = None
    balance_text: str | None = None
    text: str


class EstimateIn(_Out):
    calls: Annotated[int, Field(ge=1, le=100000)]
    avg_minutes: Annotated[float, Field(gt=0, le=120)]


class EstimateOut(_Out):
    calls: int
    avg_minutes: float
    total_minutes: float          # billed per 30 seconds: each call is rounded UP to the next half minute
    included_minutes_used: float
    paid_minutes: float
    rate_text: str
    cost_paise: int
    cost_text: str
    time_text: str                # "about 2 h 30 min of calling"
    balance_paise: int
    enough: bool
    shortfall_text: str | None


class ChangeQuoteIn(_Out):
    plan_id: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{1,30}$")]
    interval: Literal["monthly"]


class ChangeQuoteOut(_Out):
    """What changing plan costs RIGHT NOW (nothing changes until it is paid). A downgrade costs nothing: the unused share is credited to the balance."""

    from_plan: str
    to_plan: str
    days_left: int
    days_in_period: int
    amount_text: str             # "₹2,000" (before GST)
    gst_text: str
    total_text: str              # what is charged: "₹2,360"
    total_paise: int
    credit_text: str | None      # "₹2,000 goes to your balance" on a downgrade
    needs_payment: bool


class SubscriptionCheckoutIn(ChangeQuoteIn):
    pass


class SubscriptionCheckoutOut(_Out):
    """What the browser needs to open the provider's checkout for a plan. With the fake provider `key_id` and `subscription_id` are null."""

    provider: Literal["razorpay", "cashfree", "fake"]
    key_id: str | None
    subscription_id: str | None
    plan_id: str
    interval: Literal["monthly"]
    amount_text: str
    gst_text: str
    total_text: str
    # Cashfree: the plan is bought with an ORDER (its hosted checkout opens with `payment_session_id`); the browser then starts the plan with checkout_ref `cf:<order_id>`
    order_id: str | None = None
    payment_session_id: str | None = None
    mode: str | None = None
    amount_paise: int | None = None
    currency: str | None = None


class OrdersCheckOut(_Out):
    checked: int
    settled: int
    failed: int = 0


class SubscribeIn(ChangeQuoteIn):
    # what the checkout returned for the payment method: "<subscription_id>.<payment_id>.<signature>" (Razorpay) or a fake test reference
    checkout_ref: Annotated[str, Field(min_length=3, max_length=200, pattern=r"^[A-Za-z0-9_.:-]+$")]


class OrderIn(_Out):
    purpose: Literal["topup", "payg_fee", "plan_change"]
    amount_paise: Annotated[int, Field(ge=10000, le=10000000)] | None = None   # a top-up: what the customer gets (Rs 100 to Rs 1,00,000), before GST
    plan_id: Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{1,30}$")] | None = None
    interval: Literal["monthly"] | None = None


class OrderOut(_Out):
    provider: Literal["razorpay", "cashfree", "fake"]
    order_id: str
    key_id: str | None
    payment_session_id: str | None = None   # Cashfree: what its hosted checkout opens with (null for the other providers)
    mode: str | None = None   # "test" or "live": which side of the provider this order is on (the web opens the sandbox checkout for a test one)
    purpose: str
    amount_text: str              # what the customer gets / pays before GST
    gst_text: str
    total_paise: int
    total_text: str               # what the provider charges


class OrderConfirmIn(_Out):
    payment_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_.:-]{3,100}$")]
    signature: Annotated[str, Field(min_length=3, max_length=200, pattern=r"^[A-Za-z0-9_.:-]+$")]


class InvoiceOut(_Out):
    number: str
    kind: Literal["subscription", "topup", "payg_fee"]
    subtotal_text: str
    gst_text: str
    total_text: str
    total_paise: int
    issued_at: datetime


class InvoicesOut(_Out):
    items: list[InvoiceOut]


class AutoRepliesOut(_Out):
    """GET /billing/auto-replies (docs/contracts/reply-price.md): the automatic WhatsApp replies of the running month and what they cost. `enabled` false: replies cost nothing, show no price."""

    enabled: bool
    used: int
    free_limit: int                # all paid numbers together: two = 600
    has_paid_number: bool
    resets_on: date                # the day in India on which the count starts again
    price_credits_per_100: float
    charged_credits: float         # this month
    wallet_credits: float
    low_credits: bool              # the threshold of the low-balance notice; never true for a billing-exempt workspace
