# ruff: noqa: E501
"""The credits top-up (docs/contracts/credits-topup.md): amounts and options, the checkout-ready order, the signature-checked confirmation, a failed or closed payment, the statement, one GST invoice in full, and the
staff refund of what is unused. The rules (amounts, GST, once-per-payment, invoice numbers, refund maths) live in the database (migrations 20261231992200 and 20261231992210); here they become words and numbers."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Any, Literal, Protocol

from app.admin.service import ERRORS as ADMIN_ERRORS
from app.billing.errors import NotSupportedError, RefundPendingError
from app.billing.provider import BillingProvider
from app.credits.errors import AlreadyRefundedError, NotAPaidTopupError, NothingUnusedError
from app.credits.invoice_layout import layout
from app.credits.models import (
    MAX_RUPEES,
    MIN_RUPEES,
    PRESET_RUPEES,
    AdminTopupRowOut,
    AdminTopupsOut,
    AmountOut,
    InvoiceDetailOut,
    RefundIn,
    RefundOut,
    ReleaseIn,
    ReleaseOut,
    StatementOut,
    StatementRowOut,
    TopupConfirmOut,
    TopupFailedOut,
    TopupOptionsOut,
    TopupOrderOut,
    TopupRowOut,
    TopupsOut,
)
from app.pricing.inr import credits, inr
from app.pricing.models import OrderIn
from app.pricing.service import OrderRefusedError, PaymentNotVerifiedError, PricingService
from app.rpc_base import RpcClient
from app.tenancy.repository import RepositoryError

logger = logging.getLogger("app.credits")

_FAILURE_TEXT = {
    "payment_failed": "The payment did not go through. If money left your account, your bank returns it in 5 to 7 working days.",
    "bank_declined": "Your bank declined the payment. Try another UPI app, card or bank.",
    "payment_cancelled": "The payment was cancelled.",
    "dismissed": "The payment window was closed before paying.",
    "amount_mismatch": "The amount paid did not match this order, so nothing was added. Stack19 support will look at it: write to us with this order.",
}
_FAILED_REASON = {"failed": "payment_failed", "dismissed": "dismissed", "cancelled": "payment_cancelled"}
Mode = Literal["test", "live", "fake"]


class TopupAmountInvalidError(Exception):
    """The amount is not a whole number of rupees between the minimum and the maximum."""


class TopupNotVerifiedError(Exception):
    """The provider's signature on the payment did not check (or the payment belongs to another order): nothing was added."""


class TopupOrderUnknownError(Exception):
    """No top-up order with that id in this business."""


class RefundUnconfirmedError(Exception):
    """The provider was asked for the refund but the answer is unknown: the refund stays `pending` (the unused balance is already taken out) for a person to settle with the provider."""


class RefundKnownError(Exception):
    """The provider knows this refund (it may still complete or already did): it is not released by hand."""


class RefundTooNewError(Exception):
    """The refund is less than an hour old: the provider may simply not show it yet."""


class RefundNotPendingError(Exception):
    """This top-up has no pending refund to release."""


class RefundDeclinedError(Exception):
    """The provider refused the refund: the unused balance was given back, nothing was refunded."""


class CreditsRepository(Protocol):
    def topup_orders(self, token: str, tenant_id: uuid.UUID, limit: int) -> list[dict[str, Any]]: ...
    def order_failed(self, token: str, order_id: str, code: str) -> dict[str, Any]: ...
    def statement(self, token: str, tenant_id: uuid.UUID, date_from: str | None, date_to: str | None, limit: int, before: str | None) -> dict[str, Any]: ...
    def invoice_detail(self, token: str, tenant_id: uuid.UUID, number: str) -> dict[str, Any]: ...
    def resend_take(self, token: str, tenant_id: uuid.UUID, number: str) -> dict[str, Any]: ...
    def refund_begin(self, token: str, tenant_id: uuid.UUID, order_id: str, reason_code: str, reason_text: str, key: str) -> dict[str, Any]: ...
    def refund_finish(self, token: str, refund_id: str, ok: bool, provider_ref: str | None) -> dict[str, Any]: ...
    def refund_pending(self, token: str, refund_id: str, provider_ref: str) -> dict[str, Any]: ...
    def refund_release(self, token: str, refund_id: str, reason_code: str, reason_text: str) -> dict[str, Any]: ...
    def topups_list(self, token: str, tenant_id: uuid.UUID, limit: int) -> list[dict[str, Any]]: ...


class PostgrestCreditsRepository:
    def __init__(self, rest_url: str, anon_key: str, *, client: Any = None) -> None:
        self._rpc = RpcClient(rest_url, anon_key, {**ADMIN_ERRORS, "SM936": NothingUnusedError, "SM937": AlreadyRefundedError, "SM938": NotAPaidTopupError, "22023": OrderRefusedError}, client=client)

    def close(self) -> None:
        self._rpc.close()

    def topup_orders(self, token: str, tenant_id: uuid.UUID, limit: int) -> list[dict[str, Any]]:
        return list(self._rpc.array(token, "pricing_topup_orders", {"p_tenant_id": str(tenant_id), "p_limit": limit}))

    def order_failed(self, token: str, order_id: str, code: str) -> dict[str, Any]:
        return self._rpc.object(token, "pricing_order_failed", {"p_order_id": order_id, "p_code": code})

    def statement(self, token: str, tenant_id: uuid.UUID, date_from: str | None, date_to: str | None, limit: int, before: str | None) -> dict[str, Any]:
        return self._rpc.object(token, "pricing_statement", {"p_tenant_id": str(tenant_id), "p_from": date_from, "p_to": date_to, "p_limit": limit, "p_before": before})

    def invoice_detail(self, token: str, tenant_id: uuid.UUID, number: str) -> dict[str, Any]:
        return self._rpc.object(token, "pricing_invoice_detail", {"p_tenant_id": str(tenant_id), "p_number": number})

    def resend_take(self, token: str, tenant_id: uuid.UUID, number: str) -> dict[str, Any]:
        return self._rpc.object(token, "pricing_invoice_resend_take", {"p_tenant_id": str(tenant_id), "p_number": number})

    def refund_begin(self, token: str, tenant_id: uuid.UUID, order_id: str, reason_code: str, reason_text: str, key: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_topup_refund_begin", {"p_tenant_id": str(tenant_id), "p_order_id": order_id, "p_reason_code": reason_code, "p_reason_text": reason_text, "p_key": key})

    def refund_finish(self, token: str, refund_id: str, ok: bool, provider_ref: str | None) -> dict[str, Any]:
        return self._rpc.object(token, "admin_topup_refund_finish", {"p_refund_id": refund_id, "p_ok": ok, "p_provider_ref": provider_ref})

    def refund_pending(self, token: str, refund_id: str, provider_ref: str) -> dict[str, Any]:
        return self._rpc.object(token, "admin_topup_refund_pending", {"p_refund_id": refund_id, "p_provider_ref": provider_ref})

    def refund_release(self, token: str, refund_id: str, reason_code: str, reason_text: str) -> dict[str, Any]:
        """(19 Dec 2026, migration 20261231998500) the release of a refund the provider never saw, with the staff member's reason: the database writes the staff-log row in the same transaction."""
        return self._rpc.object(token, "admin_topup_refund_release", {"p_refund_id": refund_id, "p_reason_code": reason_code, "p_reason_text": reason_text})

    def topups_list(self, token: str, tenant_id: uuid.UUID, limit: int) -> list[dict[str, Any]]:
        return list(self._rpc.array(token, "admin_topups_list", {"p_tenant_id": str(tenant_id), "p_limit": limit}))


def gst_of(paise: int, gst_bps: int = 1800) -> int:
    """GST added on top, rounded half up to the paisa: the same sum as the database's pricing.gst_of."""
    return (paise * gst_bps + 5000) // 10000


def amount_out(rupees: int, gst_bps: int = 1800) -> AmountOut:
    added = rupees * 100
    gst = gst_of(added, gst_bps)
    return AmountOut(added_paise=added, gst_paise=gst, total_paise=added + gst, added_text=inr(added), gst_text=inr(gst), total_text=inr(added + gst), credits_text=credits(added))


def _kind_text(kind: str) -> str:
    return {"topup": "Call balance top-up", "credit_note": "Credit note for a refund", "payg_fee": "Pay as you go monthly fee", "subscription": "Plan subscription"}.get(kind, "Stack19")


def _mode(provider: BillingProvider | None) -> Mode:
    mode = provider.mode if provider is not None else "fake"
    return "test" if mode == "test" else "live" if mode == "live" else "fake"


def invoice_out(d: dict[str, Any]) -> InvoiceDetailOut:
    """The invoice as the Owner's screen and the e-mail show it (also used by the staff resend)."""
    lay = layout(d)
    return InvoiceDetailOut(
        number=d["number"], kind=d["kind"], issued_at=d["issued_at"], description=_kind_text(d["kind"]), subtotal_paise=int(d["subtotal_paise"]), gst_paise=int(d["gst_paise"]), total_paise=int(d["total_paise"]),
        subtotal_text=inr(int(d["subtotal_paise"])), gst_text=inr(int(d["gst_paise"])), total_text=inr(int(d["total_paise"])), gst_percent=float(d["gst_percent"]),
        against_number=d.get("against_number"), buyer_name=d.get("buyer_name"), buyer_gstin=d.get("buyer_gstin"),
        buyer_state_code=d.get("buyer_state_code"), seller_name=d.get("seller_name"), seller_gstin=d.get("seller_gstin"), seller_address=d.get("seller_address"), seller_sac=d.get("seller_sac"),
        seller_details_missing=bool(lay["missing_seller_fields"]), **lay,
    )


class CreditsService:
    def __init__(self, repository: CreditsRepository, pricing: PricingService) -> None:
        self._repo = repository
        self._pricing = pricing

    def provider_label(self) -> str:
        """The payment provider's name as a person reads it ("Cashfree", "Razorpay"), or a neutral phrase when none is configured or it is the test double: used in the refund sentences staff read."""
        from app.credits.invoice_layout import PROVIDER_NAMES

        provider = self._pricing.provider
        return PROVIDER_NAMES.get(str(getattr(provider, "name", "")).lower(), "the payment provider")

    def _provider(self) -> BillingProvider:
        provider = self._pricing.provider
        if provider is None:
            raise NotSupportedError("no payment provider")
        return provider

    # ------------------------------------------------------------------------------------------------ what the customer may choose
    def options(self, token: str) -> TopupOptionsOut:
        cat = self._pricing.catalogue(token)
        bps = round(cat.gst_percent * 100)
        provider = self._pricing.provider
        return TopupOptionsOut(gst_percent=cat.gst_percent, presets=[amount_out(r, bps) for r in PRESET_RUPEES], custom_min_rupees=MIN_RUPEES, custom_max_rupees=MAX_RUPEES, mode=_mode(provider), checkout_ready=provider is not None and getattr(provider, "name", "") != "closed")   # 14 Dec 2026: production without a LIVE payment account has the closed provider: no pay button (it was true, and the payment then failed)

    # ------------------------------------------------------------------------------------------------ step 1: the order
    def create_topup(self, token: str, tenant_id: uuid.UUID, rupees: int, *, payer_email: str | None = None, payer_phone: str | None = None) -> TopupOrderOut:
        if not MIN_RUPEES <= rupees <= MAX_RUPEES:
            raise TopupAmountInvalidError(str(rupees))
        provider = self._provider()
        try:
            order = self._pricing.create_order(token, tenant_id, OrderIn(purpose="topup", amount_paise=rupees * 100), payer_email=payer_email, payer_phone=payer_phone)
        except OrderRefusedError:
            raise TopupAmountInvalidError(str(rupees)) from None
        added = rupees * 100
        gst = order.total_paise - added
        return TopupOrderOut(
            provider=order.provider, mode=_mode(provider), order_id=order.order_id, key_id=order.key_id, payment_session_id=order.payment_session_id, currency="INR", amount_paise=order.total_paise, added_paise=added, gst_paise=gst,
            added_text=inr(added), gst_text=inr(gst), total_text=inr(order.total_paise), credits_text=credits(added), name="Stack19", description=f"{credits(added)} + GST",
        )

    # ------------------------------------------------------------------------------------------------ step 2: the checkout's answer
    @staticmethod
    def _row(doc: dict[str, Any]) -> TopupRowOut:
        code = doc.get("failure_code")
        return TopupRowOut(
            order_id=doc["order_id"], state=doc["state"], added_paise=int(doc["credits_paise"]), gst_paise=int(doc["gst_paise"]), total_paise=int(doc["total_paise"]), added_text=inr(int(doc["credits_paise"])),
            total_text=inr(int(doc["total_paise"])), failure_code=code, failure_text=_FAILURE_TEXT.get(str(code), "The payment did not go through.") if code else None, created_at=doc["created_at"], paid_at=doc.get("paid_at"),
            invoice_number=doc.get("invoice_number"), refunded=bool(doc.get("refunded")),
        )

    def orders(self, token: str, tenant_id: uuid.UUID, limit: int = 20) -> TopupsOut:
        return TopupsOut(items=[self._row(d) for d in self._repo.topup_orders(token, tenant_id, limit)])

    def _find(self, token: str, tenant_id: uuid.UUID, order_id: str) -> dict[str, Any] | None:
        return next((d for d in self._repo.topup_orders(token, tenant_id, 100) if d["order_id"] == order_id), None)

    def confirm_topup(self, token: str, tenant_id: uuid.UUID, order_id: str, payment_id: str, signature: str) -> TopupConfirmOut:
        """The checkout returned its payment id and signature. Wrong signature: nothing happens. Right signature: the stored order is settled once, whoever gets there first (this call, the webhook); a repeat answers the same."""
        known = self._find(token, tenant_id, order_id)
        if known is None:
            raise TopupOrderUnknownError(order_id)
        try:
            done = self._pricing.settle_checked(token, tenant_id, order_id, payment_id, signature)
        except (PaymentNotVerifiedError, OrderRefusedError):   # a wrong signature, or a payment that already settled a different order
            raise TopupNotVerifiedError(order_id) from None
        after = self._find(token, tenant_id, order_id) or known
        return TopupConfirmOut(state="paid", replayed=bool(done.get("replayed")), added_text=credits(int(after["credits_paise"])), balance=self._pricing.balance(token, tenant_id), invoice_number=after.get("invoice_number"))

    def failed(self, token: str, order_id: str, reason: str) -> TopupFailedOut:
        """The checkout reported a failure or was closed. Recorded on the order so the customer (and support) can see it; a later successful payment of the same order still settles."""
        got = self._repo.order_failed(token, order_id, _FAILED_REASON.get(reason, "payment_failed"))
        return TopupFailedOut(recorded=bool(got.get("recorded")))

    # ------------------------------------------------------------------------------------------------ reads
    def statement(self, token: str, tenant_id: uuid.UUID, date_from: str | None, date_to: str | None, limit: int, before: str | None) -> StatementOut:
        d = self._repo.statement(token, tenant_id, date_from, date_to, limit, before)
        rows = [
            StatementRowOut(at=i["at"], kind=i["kind"], label=i["label"], amount_paise=int(i["amount_paise"]), amount_text=credits(int(i["amount_paise"]), signed=True), balance_after_paise=int(i["balance_after_paise"]),
                            balance_after_text=credits(int(i["balance_after_paise"]), whole=True), ref=str(i["ref"]), invoice_number=i.get("invoice_number"))
            for i in d["items"]
        ]
        return StatementOut(
            items=rows, has_more=bool(d["has_more"]), next_before=d.get("next_before"), opening_paise=int(d["opening_paise"]), closing_paise=int(d["closing_paise"]), opening_text=credits(int(d["opening_paise"]), whole=True),
            closing_text=credits(int(d["closing_paise"]), whole=True), balance_paise=int(d["balance_paise"]), balance_text=credits(int(d["balance_paise"]), whole=True),
        )

    def invoice(self, token: str, tenant_id: uuid.UUID, number: str) -> InvoiceDetailOut:
        return invoice_out(self._repo.invoice_detail(token, tenant_id, number))

    def resend_take(self, token: str, tenant_id: uuid.UUID, number: str) -> bool:
        """Count one more e-mailing of this invoice before it is sent: True while the Owner still has resends left (3 after the automatic receipt)."""
        return bool(self._repo.resend_take(token, tenant_id, number).get("allowed"))

    # ------------------------------------------------------------------------------------------------ the refund (staff)
    def refund(self, token: str, tenant_id: uuid.UUID, order_id: str, body: RefundIn) -> RefundOut:
        """Step 1 takes the unused balance out and records a pending refund; then the provider is asked; step 2 records the answer. The unused balance is never given back while money may have left, and the provider is
        never asked twice for one refund. The provider's answer has four meanings: SUCCESS (done: the credit note is made), PENDING (the bank has not finished: the balance stays out, NO credit note yet, the refund is
        settled when staff open the top-ups list), FAILED or CANCELLED (declined: the balance comes back, a retry is safe), and no clear answer (unconfirmed: a person checks the payment at the provider)."""
        begun = self._repo.refund_begin(token, tenant_id, order_id, body.reason_code, body.reason_text, body.idempotency_key)
        refund_id = str(begun["refund_id"])
        status = begun.get("status")
        if status == "done":
            done = self._repo.refund_finish(token, refund_id, True, "already_done")   # answers itself: the refund is finished, nothing is written
            return self._refund_out(begun, done, replayed=True)
        if status == "failed":
            raise RefundDeclinedError(refund_id)
        if begun.get("replayed"):   # pending from an earlier try: ask the provider what became of it (by our own refund id) instead of guessing
            return self._settle_replay(token, begun, body.idempotency_key)
        try:
            provider_ref = self._provider().refund_payment(str(begun["payment_ref"]), int(begun["refund_paise"]), body.idempotency_key)
        except RefundPendingError as pending:
            self._note_pending(token, refund_id, pending.provider_ref)
            return self._refund_pending_out(begun, replayed=False)
        except NotSupportedError as exc:
            if str(exc) in {"unreachable", "not json", "unclear answer"} or str(exc).startswith("status 5"):   # no clear answer: it may have been done
                raise RefundUnconfirmedError(refund_id) from None
            self._repo.refund_finish(token, refund_id, False, None)
            raise RefundDeclinedError(refund_id) from None
        except RepositoryError:   # the provider refused (or says the refund failed or was cancelled): nothing was refunded
            self._repo.refund_finish(token, refund_id, False, None)
            raise RefundDeclinedError(refund_id) from None
        done = self._repo.refund_finish(token, refund_id, True, provider_ref)
        return self._refund_out(begun, done, replayed=False)

    def _note_pending(self, token: str, refund_id: str, provider_ref: str) -> None:
        """Keep the provider's refund id on a pending refund (so the provider's own report matches it); a failure here changes nothing about the refund."""
        if provider_ref:
            try:
                self._repo.refund_pending(token, refund_id, provider_ref)
            except RepositoryError:
                logger.warning("the pending refund's provider id could not be kept")

    def _settle_replay(self, token: str, begun: dict[str, Any], key: str) -> RefundOut:
        refund_id = str(begun["refund_id"])
        state = self._provider().refund_status(str(begun["payment_ref"]), key)
        if state is None:
            raise RefundUnconfirmedError(refund_id)
        if state.state == "done":
            done = self._repo.refund_finish(token, refund_id, True, state.provider_ref or key)
            return self._refund_out(begun, done, replayed=True)
        if state.state == "failed":
            self._repo.refund_finish(token, refund_id, False, None)
            raise RefundDeclinedError(refund_id)
        self._note_pending(token, refund_id, state.provider_ref or "")
        return self._refund_pending_out(begun, replayed=True)

    @staticmethod
    def _refund_pending_out(begun: dict[str, Any], *, replayed: bool) -> RefundOut:
        return RefundOut(
            refund_id=str(begun["refund_id"]), status="pending", refund_paise=int(begun["refund_paise"]), refund_text=inr(int(begun["refund_paise"])), unused_paise=int(begun["credits_reversed_paise"]),
            gst_paise=int(begun["gst_refund_paise"]), credit_note_number=None, replayed=replayed,
        )

    def release_refund(self, token: str, tenant_id: uuid.UUID, order_id: str, body: ReleaseIn) -> ReleaseOut:
        """The way out of a refund the provider NEVER SAW (the API died between taking the balance out and asking, or the request never arrived): after an hour, when the provider itself answers "I do not know this refund"
        (a 404 on our own refund id), the unused balance goes back and the refund is closed as failed, so the top-up can be refunded again. Never while the provider knows the refund (it may still pay out), never while
        it cannot be asked (then the answer is unconfirmed): money must not be handed back while it may have left."""
        row = next((r for r in self._repo.topups_list(token, tenant_id, 50) if str(r.get("order_id")) == order_id), None)
        settle = row.get("settle") if isinstance(row, dict) else None
        if not isinstance(settle, dict):
            raise RefundNotPendingError(order_id)
        created = settle.get("created_at")
        try:
            made = datetime.fromisoformat(str(created).replace("Z", "+00:00"))
        except ValueError:
            made = None
        if made is None or (datetime.now(UTC) - made).total_seconds() < 3600:
            raise RefundTooNewError(order_id)
        known = self._provider().refund_exists(str(settle["payment_ref"]), str(settle["key"]))
        if known is True:
            raise RefundKnownError(order_id)
        if known is None:
            raise RefundUnconfirmedError(str(settle["refund_id"]))
        self._repo.refund_release(token, str(settle["refund_id"]), body.reason_code, body.reason_text)   # the staff reason goes to the staff log (19 Dec 2026)
        logger.warning("a refund the provider never saw was released by staff")
        return ReleaseOut(released=True, order_id=order_id)

    def topups(self, token: str, tenant_id: uuid.UUID, limit: int) -> AdminTopupsOut:
        """A business's top-ups for the staff refund screen. A refund the provider has not finished is asked about first (by our own refund id) and settled when it is SUCCESS (credit note) or FAILED/CANCELLED
        (the balance comes back); the list is read again after any change so it shows the truth."""
        rows = self._repo.topups_list(token, tenant_id, limit)
        changed = False
        for row in rows:
            settle = row.get("settle")
            if not isinstance(settle, dict):
                continue
            try:
                state = self._provider().refund_status(str(settle["payment_ref"]), str(settle["key"]))
            except (NotSupportedError, KeyError):
                continue
            if state is None or state.state == "pending":
                continue
            try:
                self._repo.refund_finish(token, str(settle["refund_id"]), state.state == "done", (state.provider_ref or str(settle["key"])) if state.state == "done" else None)
                changed = True
            except RepositoryError:
                logger.warning("a pending refund could not be settled")
        if changed:
            rows = self._repo.topups_list(token, tenant_id, limit)
        return AdminTopupsOut(items=[
            AdminTopupRowOut(
                order_id=str(r["order_id"]), state=r["state"], created_at=r["created_at"], paid_at=r.get("paid_at"), total_paise=int(r["total_paise"]), total_text=inr(int(r["total_paise"])),
                added_paise=int(r["added_paise"]), invoice_number=r.get("invoice_number"), refunded=bool(r.get("refunded")), refund_status=r.get("refund_status"), unused_paise=int(r.get("unused_paise") or 0),
                refundable_paise=int(r.get("refundable_paise") or 0), refundable_text=inr(int(r.get("refundable_paise") or 0)), credit_note_number=r.get("credit_note_number"),
            ) for r in rows
        ])

    @staticmethod
    def _refund_out(begun: dict[str, Any], done: dict[str, Any], *, replayed: bool) -> RefundOut:
        return RefundOut(
            refund_id=str(begun["refund_id"]), status="done", refund_paise=int(begun["refund_paise"]), refund_text=inr(int(begun["refund_paise"])), unused_paise=int(begun["credits_reversed_paise"]),
            gst_paise=int(begun["gst_refund_paise"]), credit_note_number=done.get("credit_note_number"), replayed=replayed,
        )
