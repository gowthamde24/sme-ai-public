# ruff: noqa: E501
"""Cashfree Payment Gateway as a second billing provider (owner, 27 Nov 2026), behind the same interface as Razorpay: orders for a plan purchase, a credit top-up and the pay-as-you-go fee.
Written from Cashfree's documentation (PG API version 2023-08-01: Create Order, Get Order, Get Payments for an Order, Create Refund, Webhooks v3) and tested against recorded-shape fixtures: it has NOT yet run against Cashfree's sandbox (the owner stores the sandbox keys first).

  * Keys: `CASHFREE_APP_ID` + `CASHFREE_SECRET_KEY`. A sandbox secret (`cfsk_ma_test_...`) uses https://sandbox.cashfree.com/pg; a production secret (`cfsk_ma_prod_...`) stops the process at start unless CASHFREE_LIVE_OK is true.
    Production on the SERVER side still takes payments only from a live account (the ClosedBilling guard in app/main.py).
  * An ORDER is created on the server: Cashfree answers a `payment_session_id`; the browser opens Cashfree's hosted checkout with it (the web: Cashfree JS `checkout({paymentSessionId})`). Our servers never see a card or a UPI detail.
    The order's tenant and purpose travel as `order_tags`, so the webhook can tell whose payment it is.
  * PAID only on proof from Cashfree, never on the browser's return: the signed WEBHOOK (PAYMENT_SUCCESS_WEBHOOK) or a server-side fetch of the order (`paid_payment_id`: the order is PAID and one payment is SUCCESS).
  * The webhook: POST /v1/webhooks/cashfree-billing; header `x-webhook-signature` = base64 HMAC-SHA256 over `x-webhook-timestamp` + the RAW body, with the webhook secret (Cashfree signs with the merchant's secret key unless a separate one is set);
    constant-time compare; a timestamp older than five minutes is refused. The event id is the payment's id (a repeated delivery changes nothing: the database applies each event id once).
  * A payment reference is `<order_id>.<cf_payment_id>`: a refund is made on the order, so the one reference carries both.
  * Subscriptions (UPI AutoPay) are a separate Cashfree product that needs its own activation: `create_subscription` says so; the final pricing renews by orders (a plan purchase each month), not by a mandate.

Logging: closed words only (never a key, a secret, a body or an amount with a name)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import re
import time
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

import httpx

from app.billing.errors import (
    NotSupportedError,
    PaymentCheckUnavailableError,
    PaymentMethodDeclinedError,
    RefundPendingError,
)
from app.billing.provider import (
    ChargeResult,
    CreateSubscription,
    EventKind,
    OneOffCharge,
    OrderCreated,
    OrderRequest,
    ProviderEvent,
    ProviderSubscription,
    RefundState,
)
from app.billing.razorpay import WebhookRejected

logger = logging.getLogger("app.billing.cashfree")
SANDBOX = "https://sandbox.cashfree.com/pg"
PRODUCTION = "https://api.cashfree.com/pg"
API_VERSION = "2023-08-01"
MAX_BODY = 64 * 1024
MAX_AGE_S = 300   # a signed delivery older than this is refused (a replayed one)
_ID = re.compile(r"^[A-Za-z0-9_-]{3,50}$")
_PAY = re.compile(r"^[0-9]{3,30}$")
_REF = re.compile(r"^([A-Za-z0-9_-]{3,50})\.([0-9]{3,30})$")
_TENANT = re.compile(r"^[0-9a-f-]{36}$")
CUSTOMER_PHONE = "9999999999"   # Cashfree requires a phone on every order; when the payer gives none, a neutral placeholder (its checkout shows it with "Change")
_MOBILE = re.compile(r"^(?:\+91|91|0)?([6-9][0-9]{9})$")
_MAIL = re.compile(r"^[^@\s]{1,64}@[^@\s.]{1,190}\.[^@\s]{1,60}$")


def _customer(request: OrderRequest) -> dict[str, str]:
    """The buyer on Cashfree's page: the workspace as the id, the payer's own mobile and e-mail when we were given a plausible one (never stored, never logged), else the placeholder phone and no e-mail."""
    phone = _MOBILE.match(re.sub(r"[ -]", "", request.customer_phone or ""))
    mail = (request.customer_email or "").strip()
    out = {"customer_id": request.tenant_id.replace("-", "")[:50], "customer_phone": phone.group(1) if phone else CUSTOMER_PHONE}
    if _MAIL.match(mail):
        out["customer_email"] = mail
    return out


def _rupees(paise: int) -> str:
    return f"{paise // 100}.{paise % 100:02d}"


def _paise(value: object) -> int | None:
    """Cashfree amounts are rupees (a number or a string with decimals): whole paise, never a float's error."""
    try:
        text = str(value).strip()
        whole, _, frac = text.partition(".")
        if not whole.isdigit() or (frac and not frac.isdigit()):
            return None
        return int(whole) * 100 + int((frac + "00")[:2])
    except (TypeError, ValueError):
        return None


def _refund_events(data: object) -> list[ProviderEvent]:
    """A refund that WENT THROUGH, wherever it was made (our staff screen or the provider's own dashboard): reported so that it never stands without a credit note. Our own refunds are matched by their id."""
    refund = data.get("refund") if isinstance(data, dict) else None
    if not isinstance(refund, dict) or str(refund.get("refund_status") or "").upper() != "SUCCESS":
        return []
    order = data.get("order") if isinstance(data, dict) else None
    order_id = refund.get("order_id") or (order.get("order_id") if isinstance(order, dict) else None)
    refund_id = str(refund.get("cf_refund_id") or "")
    if not isinstance(order_id, str) or not _ID.match(order_id) or not _PAY.match(refund_id):
        return []
    return [ProviderEvent(f"cashfree:refund:{refund_id}"[:120], "", "refund_seen", None, datetime.now(UTC), order_id, None, None, refund_id)]


def _refund_id(idempotency_key: str) -> str:
    """The refund id we send: derived from a hash of the WHOLE idempotency key, so two different keys can never share a Cashfree refund id (cutting the key to 40 characters could), the same key always gives the same id,
    and it fits Cashfree's limits (3 to 40 characters, letters and digits): 'r' + 38 hex characters."""
    return "r" + hashlib.sha256(idempotency_key.encode()).hexdigest()[:38]


# Cashfree's refund_status words (Create/Get Refund, API 2023-08-01 and the dashboard's own words): SUCCESS is the only done; these mean "nothing will go" (the balance comes back); these mean "accepted, not final"
_REFUND_DONE = frozenset({"SUCCESS"})
_REFUND_FAILED = frozenset({"FAILED", "CANCELLED", "REJECTED"})
_REFUND_PENDING = frozenset({"PENDING", "ONHOLD", "PENDING_APPROVAL", "QUEUED", "INITIATED", "PROCESSING"})


def _refund_state(doc: object) -> RefundState | None:
    """Cashfree's refund object as a state: SUCCESS is done; FAILED, CANCELLED and REJECTED are failed; PENDING, ONHOLD and PENDING_APPROVAL (and the other words of Cashfree's lifecycle) are pending, never done: no
    credit note until SUCCESS. A word we do not know, or no word at all, is NOT guessed: it is unclear (None), the refund stays for a person (the staff can release one Cashfree never saw)."""
    if not isinstance(doc, dict):
        return None
    status = str(doc.get("refund_status") or "").upper()
    rid = doc.get("cf_refund_id") or doc.get("refund_id")
    ref = str(rid) if isinstance(rid, str | int) and re.fullmatch(r"[A-Za-z0-9_-]{3,64}", str(rid)) else None
    if status in _REFUND_DONE:
        return RefundState("done", ref)
    if status in _REFUND_FAILED:
        return RefundState("failed", ref)
    if status in _REFUND_PENDING:
        return RefundState("pending", ref)
    return None


class CashfreeBilling:
    name = "cashfree"
    mode = "test"   # set per instance from the secret key

    def __init__(self, app_id: str, secret_key: str, webhook_secret: str | None = None, *, live_ok: bool = False, client: httpx.Client | None = None, return_url: str | None = None,
                 notify_url: str | None = None, clock: Any = time.time) -> None:
        if not app_id or not secret_key:
            raise ValueError("BILLING_PROVIDER=cashfree needs CASHFREE_APP_ID and CASHFREE_SECRET_KEY")
        if secret_key.startswith("cfsk_ma_prod_"):
            if not live_ok:
                raise ValueError("BILLING_PROVIDER=cashfree was given a PRODUCTION key (cfsk_ma_prod_...): live payments need CASHFREE_LIVE_OK=true, which is off")
            self.mode = "live"
            self._base = PRODUCTION
        elif secret_key.startswith("cfsk_ma_test_"):
            self.mode = "test"
            self._base = SANDBOX
        else:
            raise ValueError("BILLING_PROVIDER=cashfree needs a Cashfree secret key (cfsk_ma_test_... or, with CASHFREE_LIVE_OK, cfsk_ma_prod_...)")
        self._headers = {"x-client-id": app_id, "x-client-secret": secret_key, "x-api-version": API_VERSION, "Content-Type": "application/json", "Accept": "application/json"}
        self._webhook_secret = (webhook_secret or secret_key).encode()   # Cashfree signs a webhook with the merchant's secret key unless a separate one is set
        self._client = client or httpx.Client(timeout=httpx.Timeout(15.0, connect=5.0))
        self._return_url, self._notify_url, self._clock = return_url, notify_url, clock

    def __repr__(self) -> str:   # no key, no secret in a log line or a traceback
        return "CashfreeBilling(<keys hidden>)"

    # ------------------------------------------------------------------ http
    def _send(self, method: str, path: str, body: dict[str, Any] | None = None) -> tuple[int, Any]:
        """One call: the HTTP status and the JSON answer (None when it is not JSON). A network failure is NotSupportedError("unreachable")."""
        try:
            response = self._client.request(method, f"{self._base}{path}", json=body, headers=self._headers)
        except httpx.HTTPError as exc:
            logger.error("cashfree billing unreachable: %s", exc.__class__.__name__)
            raise NotSupportedError("unreachable") from None
        try:
            return response.status_code, response.json()
        except ValueError:
            return response.status_code, None

    def _call(self, method: str, path: str, body: dict[str, Any] | None = None) -> Any:
        try:
            response = self._client.request(method, f"{self._base}{path}", json=body, headers=self._headers)
        except httpx.HTTPError as exc:
            logger.error("cashfree billing unreachable: %s", exc.__class__.__name__)
            raise NotSupportedError("unreachable") from None
        if response.status_code in (400, 402, 409):
            logger.warning("cashfree billing declined: %s %s", method, response.status_code)
            raise PaymentMethodDeclinedError("cashfree")
        if response.status_code >= 300:
            logger.error("cashfree billing refused: %s %s", method, response.status_code)
            raise NotSupportedError(f"status {response.status_code}")
        try:
            return response.json()
        except ValueError:
            raise NotSupportedError("not json") from None

    # ------------------------------------------------------------------ orders
    def create_order(self, request: OrderRequest) -> OrderCreated:
        """A one-time payment the customer makes on Cashfree's hosted checkout. `amount_paise` is what is charged (GST included); the order's tags carry our workspace and purpose for the webhook."""
        order_id = "cf_" + hashlib.sha256(f"{request.tenant_id}|{request.receipt}".encode()).hexdigest()[:32]
        meta: dict[str, str] = {}
        if self._return_url:
            meta["return_url"] = self._return_url
        if self._notify_url:
            meta["notify_url"] = self._notify_url
        body: dict[str, Any] = {
            "order_id": order_id, "order_amount": _rupees(request.amount_paise), "order_currency": "INR",
            "customer_details": _customer(request),
            "order_note": f"Stack19 {request.purpose}"[:200], "order_tags": {"tenant_id": request.tenant_id, "purpose": request.purpose[:40]},
        }
        if meta:
            body["order_meta"] = meta
        made = self._call("POST", "/orders", body)
        session = made.get("payment_session_id") if isinstance(made, dict) else None
        oid = made.get("order_id") if isinstance(made, dict) else None
        if not isinstance(oid, str) or not _ID.match(oid) or not isinstance(session, str) or not 10 <= len(session) <= 400 or not re.fullmatch(r"[A-Za-z0-9_=+/.:-]+", session):
            raise NotSupportedError("bad order answer")
        return OrderCreated(self.name, oid, None, session)

    def _payments(self, order_id: str) -> list[dict[str, Any]]:
        got = self._call("GET", f"/orders/{order_id}/payments")
        return [p for p in got if isinstance(p, dict)] if isinstance(got, list) else []

    def paid_payment_id_strict(self, order_id: str) -> str | None:
        """Like `paid_payment_id`, but it tells "Cashfree answered and the order is not paid" (None) apart from "Cashfree could not be asked" (PaymentCheckUnavailableError: unreachable, an error status, a refused read,
        an answer that is not an order). A confirmation never settles on the second and never says "not paid" for it (1 Dec 2026; review item)."""
        if not _ID.match(order_id):
            return None
        try:
            order = self._call("GET", f"/orders/{order_id}")
            status = order.get("order_status") if isinstance(order, dict) else None
            if not isinstance(status, str):
                raise PaymentCheckUnavailableError(self.name)
            if status != "PAID":
                return None   # Cashfree answered: this order is not paid
            got = self._call("GET", f"/orders/{order_id}/payments")
            if not isinstance(got, list):
                raise PaymentCheckUnavailableError(self.name)
            for p in got:
                pid = str(p.get("cf_payment_id") or "") if isinstance(p, dict) else ""
                if isinstance(p, dict) and p.get("payment_status") == "SUCCESS" and _PAY.match(pid):
                    return f"{order_id}.{pid}"
        except (NotSupportedError, PaymentMethodDeclinedError):
            raise PaymentCheckUnavailableError(self.name) from None
        return None

    def paid_payment_id(self, order_id: str) -> str | None:
        """The server-side proof that an order is paid (the browser's return proves nothing): the order is PAID and one payment is SUCCESS. Answers our payment reference `<order_id>.<cf_payment_id>`, else None. A
        Cashfree that cannot be asked is also None here (the sweeps and the webhook path try again later); a confirmation uses `paid_payment_id_strict`."""
        try:
            return self.paid_payment_id_strict(order_id)
        except PaymentCheckUnavailableError:
            return None

    def payment_method_of(self, order_id: str) -> str | None:
        """How the order was paid, for the invoice: card, upi, netbanking ... (the kind only: never a card or account number). None when Cashfree does not say."""
        if not _ID.match(order_id):
            return None
        try:
            for p in self._payments(order_id):
                if p.get("payment_status") == "SUCCESS" and isinstance(p.get("payment_method"), dict):
                    for key in p["payment_method"]:
                        return {"card": "card", "upi": "upi", "netbanking": "netbanking", "app": "wallet", "emi": "emi", "paylater": "paylater"}.get(str(key), "other")
        except (NotSupportedError, PaymentMethodDeclinedError):
            return None
        return None

    def plan_order(self, request: OrderRequest) -> OrderCreated:
        """A plan purchase is an order whose purpose is `plan:<plan>:<interval>` (the tag the proof below checks)."""
        return self.create_order(request)

    def verify_plan_payment(self, order_id: str, tenant_id: str, purpose: str, total_paise: int) -> str | None:
        """The proof for a plan: Cashfree says the order is PAID, it was made for THIS workspace and THIS plan, and its amount is exactly `total_paise`. Answers the payment reference, else None."""
        if not _ID.match(order_id):
            return None
        try:
            order = self._call("GET", f"/orders/{order_id}")
        except (NotSupportedError, PaymentMethodDeclinedError):
            return None
        if not isinstance(order, dict):
            return None
        raw_tags = order.get("order_tags")
        tags: dict[str, Any] = raw_tags if isinstance(raw_tags, dict) else {}
        if tags.get("tenant_id") != tenant_id or tags.get("purpose") != purpose[:40] or _paise(order.get("order_amount")) != total_paise:
            return None
        return self.paid_payment_id(order_id)

    def verify_order_payment(self, order_id: str, payment_id: str, signature: str) -> bool:
        """Cashfree has no browser signature: the order is looked up at Cashfree (`paid_payment_id`)."""
        return self.paid_payment_id(order_id) is not None

    def refund_payment(self, payment_id: str, amount_paise: int, idempotency_key: str) -> str:
        """A refund of `amount_paise` on the order of a payment (`POST /orders/<order_id>/refunds`); `refund_id` is our idempotency key, so a repeat is the same refund. Answers Cashfree's refund id when the refund is
        SUCCESS. PENDING, ONHOLD or a status we do not know raises RefundPendingError (accepted, not final: the money may still go out); FAILED or CANCELLED is declined (nothing went). A 400, 402 or 409 does NOT
        mean "nothing went" by itself (a 409 may be "this refund id exists"): the refund is read back by our own id first, and only a refund Cashfree does not know is declined (a 409 that cannot be read is unclear)."""
        found = _REF.match(payment_id)
        if found is None or amount_paise <= 0:
            raise NotSupportedError("bad refund request")
        refund_id = _refund_id(idempotency_key)
        code, doc = self._send("POST", f"/orders/{found.group(1)}/refunds", {"refund_amount": _rupees(amount_paise), "refund_id": refund_id, "refund_note": "Stack19 refund", "refund_speed": "STANDARD"})
        if code in (400, 402, 409):
            logger.warning("cashfree billing refund answered %s: reading the refund back by its id", code)
            read = self.refund_status(payment_id, idempotency_key)
            if read is None:
                if code == 409:
                    raise NotSupportedError("unclear answer")   # we cannot tell whether the money left: a person checks
                raise PaymentMethodDeclinedError("cashfree")
            return self._settle_answer(read)
        if code >= 300:
            logger.error("cashfree billing refund refused: %s", code)
            raise NotSupportedError(f"status {code}")
        state = _refund_state(doc)
        if state is None:
            raise NotSupportedError("unclear answer")   # a 2xx we cannot read: the refund may have been made
        return self._settle_answer(state)

    @staticmethod
    def _settle_answer(state: RefundState) -> str:
        if state.state == "done":
            if state.provider_ref is None:
                raise NotSupportedError("unclear answer")
            return state.provider_ref
        if state.state == "pending":
            raise RefundPendingError(state.provider_ref or "")
        raise PaymentMethodDeclinedError("cashfree")

    def refund_status(self, payment_id: str, idempotency_key: str) -> RefundState | None:
        """`GET /orders/<order_id>/refunds/<refund_id>` (API version 2023-08-01): what Cashfree says about the refund we made with this key, or None when it is not known or cannot be read."""
        found = _REF.match(payment_id)
        if found is None:
            return None
        try:
            code, doc = self._send("GET", f"/orders/{found.group(1)}/refunds/{_refund_id(idempotency_key)}")
        except NotSupportedError:
            return None
        if code != 200:
            return None
        return _refund_state(doc)

    def refund_exists(self, payment_id: str, idempotency_key: str) -> bool | None:
        """Does Cashfree know the refund made with this key? True (it answers the refund), False (it answers 404: it never saw it, so no money went for it), None (it cannot be told: unreachable, an error, anything else)."""
        found = _REF.match(payment_id)
        if found is None:
            return None
        try:
            code, _doc = self._send("GET", f"/orders/{found.group(1)}/refunds/{_refund_id(idempotency_key)}")
        except NotSupportedError:
            return None
        if code == 200:
            return True
        if code == 404:
            return False
        return None

    # ------------------------------------------------------------------ the rest of the interface
    def create_subscription(self, request: CreateSubscription) -> ProviderSubscription:
        raise NotSupportedError("Cashfree Subscriptions (UPI AutoPay) are a separate product that needs its own activation; plans renew by orders")

    def set_trial_end(self, reference: str, trial_ends_at: datetime) -> None:
        return None

    def cancel_subscription(self, reference: str, *, at_period_end: bool, now: datetime) -> None:
        return None   # no mandate here: there is nothing to cancel at Cashfree

    def charge_once(self, charge: OneOffCharge) -> ChargeResult:
        raise NotSupportedError("a one-off charge is an order: create_order")

    def change_plan(self, reference: str, price_paise: int | None) -> None:
        raise NotSupportedError("a plan change is a new order")

    def events_until(self, now: datetime) -> list[ProviderEvent]:
        return []   # Cashfree tells us by webhook

    # ------------------------------------------------------------------ the webhook
    def verify_webhook(self, headers: Mapping[str, str], raw_body: bytes) -> list[ProviderEvent]:
        if len(raw_body) > MAX_BODY:
            raise WebhookRejected
        given, stamp = headers.get("x-webhook-signature", ""), headers.get("x-webhook-timestamp", "")
        if not given or not stamp.isdigit():
            raise WebhookRejected
        seconds = int(stamp) / 1000 if len(stamp) > 11 else float(int(stamp))   # Cashfree sends epoch milliseconds
        if abs(self._clock() - seconds) > MAX_AGE_S:
            raise WebhookRejected   # stale (or from the future): a replay
        expected = base64.b64encode(hmac.new(self._webhook_secret, stamp.encode() + raw_body, hashlib.sha256).digest()).decode()
        if not hmac.compare_digest(given.encode(), expected.encode()):
            raise WebhookRejected
        try:
            doc = json.loads(raw_body)
            kind_word = str(doc["type"])
            data = doc["data"]
            if kind_word == "REFUND_STATUS_WEBHOOK":
                return _refund_events(data)
            order = data["order"]
        except (ValueError, KeyError, TypeError):
            return []   # signed, and not a shape we use
        order_id = order.get("order_id") if isinstance(order, dict) else None
        if not isinstance(order_id, str) or not _ID.match(order_id):
            return []
        pay = data.get("payment") if isinstance(data.get("payment"), dict) else {}
        payment_no = str(pay.get("cf_payment_id") or "")
        if not _PAY.match(payment_no):
            return []
        reference = f"{order_id}.{payment_no}"
        raw_tags = order.get("order_tags")
        tags: dict[str, Any] = raw_tags if isinstance(raw_tags, dict) else {}
        tenant = tags.get("tenant_id")
        occurred = datetime.now(UTC)
        if kind_word == "PAYMENT_SUCCESS_WEBHOOK":
            if not isinstance(tenant, str) or not _TENANT.match(tenant):
                return []
            paid = _paise(pay.get("payment_amount"))
            return [ProviderEvent(f"cashfree:{reference}"[:120], tenant, "order_paid", paid, occurred, order_id, reference)]
        if kind_word in ("PAYMENT_FAILED_WEBHOOK", "PAYMENT_USER_DROPPED_WEBHOOK"):
            reason = "payment_cancelled" if kind_word == "PAYMENT_USER_DROPPED_WEBHOOK" else "bank_declined" if "insufficient" in str(pay.get("payment_message") or "").lower() else "payment_failed"
            kind: EventKind = "payment_failed"
            return [ProviderEvent(f"cashfree:{kind_word}:{reference}"[:120], "", kind, None, occurred, order_id, reference, reason)]
        return []
