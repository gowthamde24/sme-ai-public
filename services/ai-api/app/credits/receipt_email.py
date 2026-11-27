"""The receipt e-mail after a payment (27 Nov 2026, owner: "send the receipt to e-mail as well"), like the receipts of Claude, ChatGPT or PhonePe.

Sent ONCE per invoice from the worker (never in the request that settled the payment), to the Owners' CONFIRMED sign-in addresses only (no address is typed in, so the mail cannot be pointed at a stranger).
The words are English (a legal document). It carries the amount, what was bought, the GST lines, the invoice number and date, the payment reference and a link to the invoice page (the page needs a login);
it never carries a card, UPI or bank number (none exists in this system). Phase 1 has no PDF attachment: no PDF library is shipped (Pillow only draws pictures), and adding one is the owner's call (phase 2).
RECEIPT_EMAIL is off by default; the owner switches it on with the payment go-live."""

# ruff: noqa: E501

from __future__ import annotations

import html
import logging
import uuid
from typing import Any, Protocol

from app.billing.mail import ACCENT, LOGO_URL, Email, EmailSender
from app.credits.models import InvoiceDetailOut
from app.credits.service import invoice_out
from app.tenancy.repository import RepositoryError

logger = logging.getLogger("app.credits.receipt_email")
SUPPORT_EMAIL = "support@stack19.com"


def invoice_link(base_url: str | None, tenant_id: uuid.UUID | str, number: str) -> str | None:
    if not base_url or not base_url.startswith("https://"):
        return None
    return f"{base_url.rstrip('/')}/app/tenants/{tenant_id}/billing/invoices/{number}"


def compose_receipt(inv: InvoiceDetailOut, to: str, tenant_id: uuid.UUID | str, base_url: str | None, *, support_email: str = SUPPORT_EMAIL) -> Email:
    """Subject "Receipt from Stack19: ₹590 paid, invoice S19-2627-000019". A credit note is not a receipt: it gets its own subject."""
    paid = inv.kind != "credit_note"
    subject = f"Receipt from Stack19: {inv.total_text} paid, invoice {inv.number}" if paid else f"Credit note from Stack19: {inv.total_text}, {inv.number}"
    headline = f"Paid {inv.total_text}" if paid else f"Credit note {inv.total_text}"
    link = invoice_link(base_url, tenant_id, inv.number)
    rows: list[tuple[str, str]] = []
    if inv.lines:
        rows.append(("For", inv.lines[0].description))
    if inv.totals:
        rows.append(("Amount before GST" if inv.document != "bill_of_supply" else "Amount", inv.totals.taxable_text))
        for t in inv.totals.tax_lines:
            rows.append((f"{t.name} {t.percent:g}%", t.amount_text))
        if inv.totals.tax_paise and not inv.totals.tax_lines:
            rows.append((f"GST {inv.gst_percent:g}%", inv.totals.tax_text))
        rows.append(("Total", inv.totals.total_text))
    rows.append(("Invoice", f"{inv.number}, dated {inv.issued_at.date().isoformat()}"))
    if inv.payment is not None:
        how = " ".join(x for x in (inv.payment.method, "via " + inv.payment.provider if inv.payment.provider else None) if x)
        if how:
            rows.append(("Paid by", how))
        rows.append(("Payment reference", inv.payment.reference))
        if inv.payment.paid_at is not None:
            rows.append(("Paid on", inv.payment.paid_at.date().isoformat()))
    if inv.buyer and inv.buyer.name:
        rows.append(("Billed to", inv.buyer.name + (f", GSTIN {inv.buyer.gstin}" if inv.buyer.gstin else "")))
    note = "This is not yet a tax invoice: the seller's company details are still to be entered. We will send the final invoice when they are." if inv.document == "draft" else None
    text_lines = [headline, "", *(f"{k}: {v}" for k, v in rows)]
    if note:
        text_lines += ["", note]
    if link:
        text_lines += ["", f"View the invoice (sign-in needed): {link}"]
    text_lines += ["", f"Questions? Write to {support_email}.", "", "Stack19"]
    return Email(to=to, subject=subject, body="\n".join(text_lines) + "\n", html=_html(headline, rows, note, link, support_email), idempotency_key=f"receipt:{tenant_id}:{inv.number}")


def _html(headline: str, rows: list[tuple[str, str]], note: str | None, link: str | None, support_email: str) -> str:
    e = html.escape
    body_rows = "".join(f'<tr><td style="padding:6px 0;color:#78716c;font-size:14px;vertical-align:top;">{e(k)}</td><td style="padding:6px 0 6px 16px;font-size:14px;text-align:right;color:#1c1917;">{e(v)}</td></tr>' for k, v in rows)
    button = f'<p style="margin:22px 0 0 0;"><a href="{e(link)}" style="display:inline-block;background:{ACCENT};color:#ffffff;text-decoration:none;padding:10px 18px;border-radius:6px;font-size:14px;">View invoice</a></p>' if link else ""
    warn = f'<p style="margin:16px 0 0 0;font-size:13px;line-height:19px;color:#78716c;">{e(note)}</p>' if note else ""
    return (
        '<!doctype html><html><body style="margin:0;padding:24px 12px;background:#faf7f2;"><div style="max-width:480px;margin:0 auto;background:#ffffff;border:1px solid #eadfd3;border-radius:8px;'
        'padding:24px 28px;font-family:Arial,Helvetica,sans-serif;color:#1c1917;">'
        f'<div style="margin-bottom:16px;"><img src="{e(LOGO_URL)}" width="36" height="36" alt="Stack19" style="vertical-align:middle;"> <span style="font-size:18px;font-weight:bold;vertical-align:middle;margin-left:8px;">Stack19</span></div>'
        f'<h1 style="margin:0 0 14px 0;font-size:24px;line-height:30px;">{e(headline)}</h1>'
        f'<table role="presentation" style="width:100%;border-collapse:collapse;border-top:1px solid #eadfd3;">{body_rows}</table>{warn}{button}'
        f'<p style="margin:22px 0 0 0;font-size:13px;line-height:19px;color:#78716c;">Questions? Write to <a href="mailto:{e(support_email)}" style="color:{ACCENT};">{e(support_email)}</a>.</p>'
        "</div></body></html>"
    )


class ReceiptRepository(Protocol):
    def receipts_due(self, token: str, limit: int) -> list[dict[str, Any]]: ...
    def receipt_invoice(self, token: str, tenant_id: uuid.UUID, number: str) -> dict[str, Any]: ...
    def receipt_mark(self, token: str, tenant_id: uuid.UUID, number: str) -> None: ...


class ReceiptMails:
    """One pass of the worker: the invoices whose receipt has not gone out, sent to the Owners' confirmed addresses and then marked (a failed send is NOT marked, and is tried again on the next pass for 7 days)."""

    def __init__(self, repository: ReceiptRepository, sender: EmailSender, base_url: str | None, *, limit: int = 20) -> None:
        self._repo, self._sender, self._base, self._limit = repository, sender, base_url, limit

    def run(self, token: str) -> int:
        sent = 0
        for item in self._repo.receipts_due(token, self._limit):
            try:
                tenant = uuid.UUID(str(item["tenant_id"]))
                number = str(item["number"])
                emails = [str(x) for x in item.get("emails") or [] if isinstance(x, str) and "@" in x]
                if not emails:
                    continue   # no confirmed address: nothing is sent and nothing is marked
                inv = invoice_out(self._repo.receipt_invoice(token, tenant, number))
                ok = True
                for address in emails:
                    ok = bool(self._sender.send(compose_receipt(inv, address, tenant, self._base))) and ok
                if ok:
                    self._repo.receipt_mark(token, tenant, number)
                    sent += 1
            except (KeyError, ValueError):
                logger.error("receipt e-mails: an unexpected item was skipped")
            except RepositoryError:
                raise
        return sent
