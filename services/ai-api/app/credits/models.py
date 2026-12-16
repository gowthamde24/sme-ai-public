# ruff: noqa: E501
"""The answers of the credits top-up (docs/contracts/credits-topup.md). What a person pays is in rupees and paise; the wallet and the statement are read in credits (1 credit = ₹1; `*_paise` stay the exact numbers)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.pricing.models import BalanceOut

MIN_RUPEES = 100        # the database's pricing.settings.topup_min_paise / 100
MAX_RUPEES = 100_000    # the database's pricing.settings.topup_max_paise / 100
PRESET_RUPEES = (500, 1000, 2000, 5000)


class _Out(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AmountOut(_Out):
    """One amount the customer may choose: what is added to the balance, the GST on top, and what is charged."""

    added_paise: int
    gst_paise: int
    total_paise: int
    added_text: str
    gst_text: str
    total_text: str
    credits_text: str            # what the customer GETS for it, in credits ("500 credits"): the amounts paid stay in rupees


class TopupOptionsOut(_Out):
    gst_percent: float
    presets: list[AmountOut]
    custom_min_rupees: int
    custom_max_rupees: int
    mode: Literal["test", "live", "fake"]   # "test" or "fake": no real money moves; the web shows a visible test badge
    checkout_ready: bool                     # false when no provider key is set: the pay button stays off


class TopupOrderIn(_Out):
    amount_rupees: Annotated[int, Field(ge=MIN_RUPEES, le=MAX_RUPEES, strict=True)]   # the amount added to the balance, before GST
    payer_phone: Annotated[str, Field(pattern=r"^[+0-9 -]{10,16}$")] | None = None   # optional: the payer's own Indian mobile for the payment page; passed on, never stored or logged


class TopupOrderOut(_Out):
    """Checkout-ready: pass `key_id`, `order_id` and `amount_paise` to Razorpay Checkout; nothing secret is here."""

    provider: Literal["razorpay", "cashfree", "fake"]
    mode: Literal["test", "live", "fake"]
    order_id: str
    key_id: str | None
    payment_session_id: str | None = None   # Cashfree: what its hosted checkout opens with (null for the other providers)
    currency: Literal["INR"]
    amount_paise: int           # what Checkout charges (the total, GST included)
    added_paise: int
    gst_paise: int
    added_text: str
    gst_text: str
    total_text: str
    credits_text: str            # "500 credits": what the payment adds to the wallet
    name: str
    description: str


class TopupConfirmIn(_Out):
    payment_id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_.:-]{3,100}$")]
    signature: Annotated[str, Field(min_length=3, max_length=200, pattern=r"^[A-Za-z0-9_.:-]+$")]


class TopupConfirmOut(_Out):
    state: Literal["paid"]
    replayed: bool              # true when the order was settled before (by this call earlier or by the webhook)
    added_text: str
    balance: BalanceOut
    invoice_number: str | None


class TopupFailedIn(_Out):
    reason: Literal["failed", "dismissed", "cancelled"]


class TopupFailedOut(_Out):
    recorded: bool


class TopupRowOut(_Out):
    order_id: str
    state: Literal["paid", "failed", "pending", "abandoned"]
    added_paise: int
    gst_paise: int
    total_paise: int
    added_text: str
    total_text: str
    failure_code: str | None
    failure_text: str | None
    created_at: datetime
    paid_at: datetime | None
    invoice_number: str | None
    refunded: bool


class TopupsOut(_Out):
    items: list[TopupRowOut]


class StatementRowOut(_Out):
    at: datetime
    kind: Literal["credit", "usage", "refund", "expiry"]
    label: str
    amount_paise: int           # positive = added, negative = taken
    amount_text: str
    balance_after_paise: int
    balance_after_text: str
    ref: str
    invoice_number: str | None


class StatementOut(_Out):
    items: list[StatementRowOut]
    has_more: bool
    next_before: datetime | None
    opening_paise: int
    closing_paise: int
    opening_text: str
    closing_text: str
    balance_paise: int
    balance_text: str


class SellerOut(_Out):
    legal_name: str | None
    address_lines: list[str]
    state: str | None
    state_code: str | None
    gstin: str | None
    pan: str | None
    email: str | None
    sac: str | None
    udyam: str | None = None   # the Udyam registration number, printed as "Udyam Registration No. ..." under the GSTIN when set


class BuyerOut(_Out):
    name: str | None
    address_lines: list[str]
    city: str | None
    state: str | None
    state_code: str | None
    pin: str | None
    gstin: str | None


class PlaceOut(_Out):
    state: str | None
    state_code: str | None
    note: str | None   # e.g. "Taken as the seller's state: the billing state is not entered"


class InvoiceLineOut(_Out):
    description: str
    sac: str | None
    quantity: int
    rate_paise: int
    taxable_paise: int
    tax_percent: float
    tax_paise: int
    amount_paise: int
    rate_text: str
    taxable_text: str
    tax_text: str
    amount_text: str


class TaxLineOut(_Out):
    name: Literal["CGST", "SGST", "IGST"]
    percent: float
    amount_paise: int
    amount_text: str


class InvoiceTotalsOut(_Out):
    taxable_paise: int
    tax_lines: list[TaxLineOut]   # CGST + SGST (half the rate each) in the seller's state, IGST elsewhere; empty on a bill of supply or while the split is unknown
    tax_paise: int
    total_paise: int
    taxable_text: str
    tax_text: str
    total_text: str


class PaymentOut(_Out):
    status: Literal["paid"]
    method: str | None   # "Card", "UPI" ... never a card or account number
    provider: str | None   # "Cashfree", "Razorpay"
    reference: str   # the payment reference at the provider
    order_id: str | None
    paid_at: datetime | None


class InvoiceDetailOut(_Out):
    number: str
    kind: Literal["subscription", "topup", "payg_fee", "credit_note"]
    issued_at: datetime
    description: str
    subtotal_paise: int
    gst_paise: int
    total_paise: int
    subtotal_text: str
    gst_text: str
    total_text: str
    gst_percent: float
    tax_split: Literal["igst", "cgst_sgst"] | None
    cgst_paise: int
    sgst_paise: int
    igst_paise: int
    against_number: str | None
    buyer_name: str | None
    buyer_gstin: str | None
    buyer_state_code: str | None
    seller_name: str | None
    seller_gstin: str | None
    seller_address: str | None
    seller_sac: str | None
    seller_details_missing: bool   # true while the document is a draft: the company details the layout needs are not entered yet (never a valid tax invoice then)
    # ---- the professional layout (27 Nov 2026): everything a printed Indian tax invoice shows
    currency: Literal["INR"] = "INR"
    document: Literal["tax_invoice", "bill_of_supply", "credit_note", "draft"] = "draft"
    title: str = "Draft: not a tax invoice"   # the heading to print: "Tax invoice", "Bill of supply", "Credit note" or "Draft: not a tax invoice"
    missing_seller_fields: list[str] = Field(default_factory=list)   # which of name, address, gstin, sac keep it a draft (empty when it is a real document)
    seller: SellerOut | None = None
    buyer: BuyerOut | None = None
    place_of_supply_detail: PlaceOut | None = None
    lines: list[InvoiceLineOut] = Field(default_factory=list)
    totals: InvoiceTotalsOut | None = None
    amount_in_words: str = ""
    reverse_charge: bool | None = None   # "Tax payable on reverse charge: No" (CGST Rule 46): false on a tax invoice and its credit note, null on any other document
    payment: PaymentOut | None = None   # null on a credit note and on an invoice with no recorded payment
    resends_left: int = 3   # how many times the Owner may still e-mail this invoice again
    # ---- the same facts as flat words, for the invoice page (each null when not known)
    seller_pan: str | None = None
    seller_udyam: str | None = None
    seller_email: str | None = None
    seller_state: str | None = None
    buyer_address: str | None = None   # the address lines, then "City, PIN"
    buyer_state: str | None = None
    place_of_supply: str | None = None   # "Andhra Pradesh (37)"
    payment_method: str | None = None   # "UPI", "Card" ...
    payment_reference: str | None = None
    paid_at: datetime | None = None
    status: Literal["paid", "draft", "credit_note"] | None = None
    cgst_text: str | None = None
    sgst_text: str | None = None
    igst_text: str | None = None


class InvoiceMailOut(_Out):
    sent: bool


ReasonCode = Literal["support_ticket", "customer_asked", "privacy_request", "incident", "billing_dispute", "other"]


class RefundIn(_Out):
    reason_code: ReasonCode
    reason_text: str = Field(min_length=3, max_length=300)
    idempotency_key: str = Field(pattern=r"^[A-Za-z0-9_-]{8,64}$")


class RefundOut(_Out):
    refund_id: str
    status: Literal["done", "pending"]   # pending: the bank has not finished (Cashfree PENDING/ONHOLD): the unused balance is out, NO credit note yet; it settles itself when staff open the top-ups list
    refund_paise: int
    refund_text: str
    unused_paise: int           # the unused balance taken back
    gst_paise: int
    credit_note_number: str | None
    replayed: bool


class AdminTopupRowOut(_Out):
    """One paid top-up of a business, for the staff refund screen (GET /v1/admin/businesses/{t}/topups)."""

    order_id: str
    state: Literal["paid", "pending", "abandoned"]
    created_at: datetime
    paid_at: datetime | None
    total_paise: int
    total_text: str
    added_paise: int            # the credits added (before GST)
    invoice_number: str | None
    refunded: bool              # a refund is DONE
    refund_status: Literal["pending", "done", "failed"] | None
    unused_paise: int           # credits of this top-up still in the wallet
    refundable_paise: int       # what a refund would send back now (unused credits + their GST share); 0 when nothing is unused or a refund is pending or done
    refundable_text: str
    credit_note_number: str | None


class AdminTopupsOut(_Out):
    items: list[AdminTopupRowOut]


class ReleaseIn(_Out):
    reason_code: ReasonCode
    reason_text: str = Field(min_length=3, max_length=300)


class ReleaseOut(_Out):
    released: bool
    order_id: str
