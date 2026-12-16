"""The receipt e-mail after a payment (27 Nov 2026, owner: "send the receipt to e-mail as well"), like the receipts of Claude, ChatGPT or PhonePe.

Sent ONCE per invoice from the worker (never in the request that settled the payment), to the Owners' CONFIRMED sign-in addresses only (no address is typed in, so the mail cannot be pointed at a stranger).
The words are English (a legal document). It carries the amount, what was bought, the GST lines, the invoice number and date, the payment reference and a link to the invoice page (the page needs a login);
it never carries a card, UPI or bank number (none exists in this system). Phase 1 has no PDF attachment: no PDF library is shipped (Pillow only draws pictures), and adding one is the owner's call (phase 2).
RECEIPT_EMAIL is off by default; the owner switches it on with the payment go-live."""

# ruff: noqa: E501

from __future__ import annotations

import hashlib
import html
import logging
import uuid
from typing import Any, Protocol

from app.billing.mail import ACCENT, LOGO_URL, Email, EmailSender
from app.credits import invoice_pdf
from app.credits.india_time import india_day
from app.credits.models import InvoiceDetailOut
from app.credits.service import invoice_out
from app.tenancy.repository import RepositoryError

logger = logging.getLogger("app.credits.receipt_email")


def invoice_link(base_url: str | None, tenant_id: uuid.UUID | str, number: str) -> str | None:
    if not base_url or not base_url.startswith("https://"):
        return None
    return f"{base_url.rstrip('/')}/app/tenants/{tenant_id}/billing/invoices/{number}"


def compose_receipt(inv: InvoiceDetailOut, to: str, tenant_id: uuid.UUID | str, base_url: str | None, *, support_email: str | None = None, attempt: str = "") -> Email:
    """Subject "Receipt from Stack19: ₹590 paid, invoice S19-2627-000019". A credit note is not a receipt: it gets its own subject. The HTML is the invoice sheet of the web page, built for mail clients."""
    paid = inv.kind != "credit_note"
    subject = f"Receipt from Stack19: {inv.total_text} paid, invoice {inv.number}" if paid else f"Credit note from Stack19: {inv.total_text}, {inv.number}"
    link = invoice_link(base_url, tenant_id, inv.number)
    body, page = _text(inv, link, support_email), _html(inv, link, support_email)
    attachments: tuple[tuple[str, bytes], ...] = ()
    try:
        attachments = ((invoice_pdf.file_name(inv.number), invoice_pdf.render(inv, support_email)),)
    except invoice_pdf.PdfUnavailableError:
        logger.warning("the receipt goes without its PDF")   # never held back for the attachment
    return Email(to=to, subject=subject, body=body, html=page, idempotency_key=_key(str(tenant_id), inv.number, to, subject, body, page, attempt, *("pdf" for _ in attachments)), attachments=attachments)


def sheet(inv: InvoiceDetailOut, support_email: str | None) -> str:
    """The invoice sheet without the button that opens the app: what the PDF prints."""
    return _html(inv, None, support_email)


def _key(tenant_id: str, number: str, *content: str) -> str:
    """The sender's de-duplication key (Resend keeps it 24 hours: the same key with the same message is dropped, with a different one it is refused). So it covers WHO and WHAT: a retry of the same message
    after a failed mark is still sent once, while a second Owner's copy, a corrected receipt and the Owner's own "send again" (its own `attempt`) are separate messages."""
    digest = hashlib.sha256("\x1f".join(content).encode()).hexdigest()[:24]
    return f"receipt:{tenant_id}:{number}:{digest}"


def _text(inv: InvoiceDetailOut, link: str | None, support_email: str | None) -> str:
    paid = inv.kind != "credit_note"
    out = [f"{'Paid' if paid else 'Credit note'} {inv.total_text}", f"{inv.title} {inv.number}, dated {india_day(inv.issued_at).isoformat()}", ""]
    if inv.seller and inv.seller.legal_name:
        out += ["From: " + ", ".join(x for x in ("Stack19", inv.seller.legal_name, *inv.seller.address_lines) if x)]
        for k, v in (("GSTIN", inv.seller.gstin), ("PAN", inv.seller.pan)):
            if v:
                out.append(f"{k}: {v}")
        if inv.seller.udyam:
            out.append(f"Udyam Registration No. {inv.seller.udyam}")
    if inv.buyer and inv.buyer.name:
        out += ["", "Bill to: " + inv.buyer.name + (f", GSTIN {inv.buyer.gstin}" if inv.buyer.gstin else "")]
        if inv.buyer_address:
            out.append(inv.buyer_address.replace("\n", ", "))
    if inv.place_of_supply:
        out.append(f"Place of supply: {inv.place_of_supply}")
    out.append("")
    if inv.lines:
        ln = inv.lines[0]
        out.append(f"{ln.description}" + (f" (SAC {ln.sac})" if ln.sac else "") + f": {ln.taxable_text}")
    if inv.totals:
        for t in inv.totals.tax_lines:
            out.append(f"{t.name} {t.percent:g}%: {t.amount_text}")
        if inv.totals.tax_paise and not inv.totals.tax_lines:
            out.append(f"GST {inv.gst_percent:g}%: {inv.totals.tax_text}")
        out.append(f"Total: {inv.totals.total_text}")
    if inv.amount_in_words:
        out.append(inv.amount_in_words)
    if inv.reverse_charge is not None:
        out.append(f"Tax payable on reverse charge: {'Yes' if inv.reverse_charge else 'No'}")
    if inv.payment is not None:
        how = _how(inv)
        out += ["", f"Payment: {how}" if how else "Payment", f"Reference: {short_reference(inv)}"]
        if inv.payment.paid_at is not None:
            out.append(f"Paid on: {india_day(inv.payment.paid_at).isoformat()}")
    if inv.document == "draft":
        out += ["", "This is not yet a tax invoice: the seller's company details are still to be entered. We will send the final invoice when they are."]
    if link:
        out += ["", f"View the invoice (sign-in needed): {link}"]
    if support_email:
        out += ["", f"Questions? Write to {support_email}."]
    out += ["", "Stack19 - stack19.com"]
    return "\n".join(out) + "\n"


def short_reference(inv: InvoiceDetailOut) -> str | None:
    """The reference as a person reads it: the payment id only ("1479795127665141248"; the Method row already names the provider); the full value (with the order id) stays on the invoice page."""
    if inv.payment is None:
        return None
    ref = inv.payment.reference
    return ref.rsplit(".", 1)[-1] if "." in ref else ref


def _how(inv: InvoiceDetailOut) -> str | None:
    """"UPI via Cashfree"; with no method recorded just the provider, with neither nothing."""
    p = inv.payment
    if p is None:
        return None
    return f"{p.method} via {p.provider}" if p.method and p.provider else p.method or p.provider


INK, MUTED, LINE, GREEN = "#16181d", "#5f6672", "#e3e6ee", "#15803d"


def _p(text: str | None, style: str = "") -> str:
    return f'<div style="font-size:13px;line-height:19px;color:{MUTED};{style}">{html.escape(text)}</div>' if text else ""


def _html(inv: InvoiceDetailOut, link: str | None, support_email: str | None) -> str:
    """Table layout, inline CSS, 600 px, explicit light colours (a mail client's dark mode keeps a readable sheet), a hosted logo with alt text, one orange accent, sharp corners."""
    e = html.escape
    paid = inv.kind != "credit_note" and inv.payment is not None
    seller, buyer, totals = inv.seller, inv.buyer, inv.totals
    seller_html = "".join([
        f'<div style="font-size:13px;line-height:19px;font-weight:bold;color:{INK};">{e(seller.legal_name)}</div>' if seller and seller.legal_name else "",
        *(_p(x) for x in (seller.address_lines if seller else [])),
        _p(f"GSTIN: {seller.gstin}" if seller and seller.gstin else None), _p(f"PAN: {seller.pan}" if seller and seller.pan else None),
        _p(f"Udyam Registration No. {seller.udyam}" if seller and seller.udyam else None), _p(seller.email if seller else None),
    ])
    mark = f'<div style="margin-top:8px;"><span style="display:inline-block;border:1px solid {GREEN};border-radius:4px;color:{GREEN};font-size:11px;font-weight:bold;letter-spacing:1px;padding:2px 8px;">PAID</span></div>' if paid else ""
    head = (
        f'<tr><td style="padding:0 0 18px 0;vertical-align:top;"><img src="{e(LOGO_URL)}" width="32" height="32" alt="Stack19" style="vertical-align:middle;border:0;"> '
        f'<span style="font-size:22px;font-weight:bold;vertical-align:middle;margin-left:6px;color:{INK};">Stack19</span><div style="margin-top:10px;">{seller_html}</div></td>'
        f'<td align="right" style="padding:0 0 18px 0;vertical-align:top;"><div style="font-size:22px;font-weight:bold;color:{INK};">{e(inv.title)}</div>'
        f'<div style="font-family:Menlo,Consolas,monospace;font-size:14px;color:{INK};margin-top:2px;">{e(inv.number)}</div>'
        f'{_p(india_day(inv.issued_at).strftime("%d %b %Y"))}{mark}</td></tr>'
    )
    headline = "Paid" if paid else ("Credit note" if inv.kind == "credit_note" else "Amount")
    summary = (
        f'<tr><td colspan="2" style="border-top:1px solid {LINE};border-bottom:1px solid {LINE};padding:16px 0;"><div style="font-size:11px;letter-spacing:1px;text-transform:uppercase;color:{MUTED};">{"Amount paid" if paid else "Total"}</div>'
        f'<div style="font-size:32px;line-height:40px;font-weight:bold;color:{INK};">{e(headline)} {e(inv.total_text)}</div>{_p(inv.lines[0].description if inv.lines else None)}</td></tr>'
    )
    bill = (
        f'<td width="50%" style="vertical-align:top;border:1px solid {LINE};border-radius:6px;padding:12px;"><div style="font-size:11px;letter-spacing:1px;text-transform:uppercase;color:{MUTED};">Bill to</div>'
        f'<div style="font-size:14px;font-weight:bold;color:{INK};margin-top:4px;">{e((buyer.name if buyer else None) or "-")}</div>'
        f'{_p(inv.buyer_address.replace(chr(10), ", ") if inv.buyer_address else None)}{_p(f"State: {inv.buyer_state}" if inv.buyer_state else None)}{_p(f"GSTIN: {buyer.gstin}" if buyer and buyer.gstin else None)}</td>'
    )
    place_note = {"igst": "Inter-state supply: IGST applies", "cgst_sgst": "Within the state: CGST and SGST apply"}.get(inv.tax_split or "", "")
    supply = (
        f'<td width="50%" style="vertical-align:top;border:1px solid {LINE};border-radius:6px;padding:12px;"><div style="font-size:11px;letter-spacing:1px;text-transform:uppercase;color:{MUTED};">Place of supply</div>'
        f'<div style="font-size:14px;font-weight:bold;color:{INK};margin-top:4px;">{e(inv.place_of_supply or "")}</div>{_p(place_note)}</td>'
    ) if inv.buyer_state and inv.place_of_supply else ""   # no box until the buyer's state is known
    bill = bill.replace('width="50%"', 'width="50%"' if supply else 'width="100%"', 1)
    gap = '<td width="12"></td>' if supply else ""
    parties = f'<tr><td colspan="2" style="padding-top:16px;"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:separate;border-spacing:0;"><tr>{bill}{gap}{supply}</tr></table></td></tr>'
    tax_col = " + ".join(t.name for t in totals.tax_lines) if totals and totals.tax_lines else "Tax"
    ln = inv.lines[0] if inv.lines else None
    def th(label: str, align: str = "right") -> str:
        return f'<th align="{align}" style="padding:8px 4px;font-size:11px;letter-spacing:1px;text-transform:uppercase;color:{MUTED};border-top:1px solid {INK};border-bottom:1px solid {INK};font-weight:bold;">{label}</th>'

    def td(text: str, align: str = "right", extra: str = "") -> str:
        return f'<td align="{align}" valign="top" style="padding:10px 4px;font-size:13px;color:{INK};border-bottom:1px solid {LINE};{extra}">{e(text)}</td>'

    items = ""
    if ln is not None:
        tax_text = " + ".join(t.amount_text for t in totals.tax_lines) if totals and totals.tax_lines else ln.tax_text
        sac_th, sac_td = (th("SAC"), td(ln.sac)) if ln.sac else ("", "")   # no empty column while the seller's SAC is not entered
        items = (
            f'<tr><td colspan="2" style="padding-top:16px;"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border-collapse:collapse;"><tr>{th("Description", "left")}{sac_th}{th("Qty")}{th("Rate")}{th("Taxable")}{th(e(tax_col))}{th("Amount")}</tr>'
            f'<tr>{td(ln.description, "left")}{sac_td}{td(str(ln.quantity))}{td(ln.rate_text)}{td(ln.taxable_text)}{td(tax_text)}{td(ln.amount_text, extra="font-weight:bold;")}</tr></table></td></tr>'
        )
    tot_rows = ""
    if totals:
        tot_rows += f'<tr><td style="padding:3px 0;font-size:13px;color:{MUTED};">Taxable value</td><td align="right" style="padding:3px 0;font-size:13px;color:{INK};">{e(totals.taxable_text)}</td></tr>'
        for t in totals.tax_lines:
            tot_rows += f'<tr><td style="padding:3px 0;font-size:13px;color:{MUTED};">{e(t.name)} {t.percent:g}%</td><td align="right" style="padding:3px 0;font-size:13px;color:{INK};">{e(t.amount_text)}</td></tr>'
        tot_rows += f'<tr><td style="padding:8px 0 0 0;border-top:1px solid {INK};font-size:15px;font-weight:bold;color:{INK};">Total</td><td align="right" style="padding:8px 0 0 0;border-top:1px solid {INK};font-size:15px;font-weight:bold;color:{INK};">{e(totals.total_text)}</td></tr>'
    charge = _p(f"Tax payable on reverse charge: {'Yes' if inv.reverse_charge else 'No'}", "margin-top:8px;") if inv.reverse_charge is not None else ""
    words = f'<div style="font-size:11px;letter-spacing:1px;text-transform:uppercase;color:{MUTED};">Amount in words</div><div style="font-size:13px;font-weight:bold;color:{INK};margin-top:4px;">{e(inv.amount_in_words)}</div>' if inv.amount_in_words else ""
    totals_block = (
        f'<tr><td colspan="2" style="padding-top:14px;"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td valign="top" width="55%" style="padding-right:12px;">{words}{charge}</td>'
        f'<td valign="top" width="45%"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border:1px solid {LINE};border-radius:6px;"><tr><td style="padding:10px 12px;"><table role="presentation" width="100%" cellpadding="0" cellspacing="0">{tot_rows}</table></td></tr></table></td></tr></table></td></tr>'
    )
    pay = ""
    if inv.payment is not None:
        how = _how(inv)
        rows_pay = [("Method", how), ("Reference", short_reference(inv)), ("Paid on", india_day(inv.payment.paid_at).strftime("%d %b %Y") if inv.payment.paid_at else None)]
        stacked = "".join(
            f'<tr><td valign="top" style="padding:3px 16px 3px 0;font-size:13px;color:{MUTED};white-space:nowrap;">{k}</td><td valign="top" style="padding:3px 0;font-size:13px;font-weight:bold;color:{INK};white-space:nowrap;">{e(v)}</td></tr>'
            for k, v in rows_pay if v
        )
        pay = (
            f'<tr><td colspan="2" style="padding-top:14px;"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border:1px solid {LINE};border-radius:6px;"><tr><td style="padding:12px;">'
            f'<div style="font-size:11px;letter-spacing:1px;text-transform:uppercase;color:{MUTED};margin-bottom:6px;">Payment</div><table role="presentation" cellpadding="0" cellspacing="0">{stacked}</table></td></tr></table></td></tr>'
        )
    draft = '<tr><td colspan="2" style="padding-top:14px;"><div style="border:1px solid #b45309;background:#fffbeb;color:#92400e;border-radius:6px;padding:10px 12px;font-size:13px;line-height:19px;">This is not yet a tax invoice: the seller\'s company details are still to be entered. We will send the final invoice when they are.</div></td></tr>' if inv.document == "draft" else ""
    button = f'<tr><td colspan="2" align="center" style="padding-top:22px;"><a href="{e(link)}" style="display:inline-block;background:{ACCENT};color:#ffffff;text-decoration:none;padding:11px 22px;border-radius:6px;font-size:14px;font-weight:bold;">View invoice</a></td></tr>' if link else ""
    contact = f' &middot; <a href="mailto:{e(support_email)}" style="color:{ACCENT};text-decoration:none;">{e(support_email)}</a>' if support_email else ""
    footer = (
        f'<tr><td colspan="2" align="center" style="padding-top:22px;border-top:1px solid {LINE};margin-top:22px;"><div style="padding-top:14px;font-size:12px;line-height:18px;color:{MUTED};">This is a computer-generated invoice and needs no signature.<br>'
        f'<b style="color:{INK};">Stack19</b> &middot; stack19.com{contact}</div></td></tr>'
    )
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light"><meta name="supported-color-schemes" content="light"></head>'
        f'<body style="margin:0;padding:0;background:#f4f5f8;" bgcolor="#f4f5f8"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" bgcolor="#f4f5f8"><tr><td align="center" style="padding:24px 12px;">'
        f'<table role="presentation" width="600" cellpadding="0" cellspacing="0" bgcolor="#ffffff" style="width:600px;max-width:100%;background:#ffffff;border:1px solid {LINE};border-radius:6px;font-family:Arial,Helvetica,sans-serif;color:{INK};"><tr><td style="padding:28px;">'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{head}{summary}{parties}{items}{totals_block}{pay}{draft}{button}{footer}</table></td></tr></table></td></tr></table></body></html>'
    )


class ReceiptRepository(Protocol):
    def receipts_due(self, token: str, limit: int) -> list[dict[str, Any]]: ...
    def receipt_invoice(self, token: str, tenant_id: uuid.UUID, number: str) -> dict[str, Any]: ...
    def receipt_mark(self, token: str, tenant_id: uuid.UUID, number: str) -> None: ...


class ReceiptMails:
    """One pass of the worker: the invoices whose receipt has not gone out, sent to the Owners' confirmed addresses and then marked (a failed send is NOT marked, and is tried again on the next pass for 7 days)."""

    def __init__(self, repository: ReceiptRepository, sender: EmailSender, base_url: str | None, *, support_email: str | None = None, limit: int = 20) -> None:
        self._repo, self._sender, self._base, self._limit = repository, sender, base_url, limit
        self._support = support_email   # MAIL_REPLY_TO: addresses live in the environment, not in code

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
                    ok = bool(self._sender.send(compose_receipt(inv, address, tenant, self._base, support_email=self._support))) and ok
                if ok:
                    self._repo.receipt_mark(token, tenant, number)
                    sent += 1
            except (KeyError, ValueError):
                logger.error("receipt e-mails: an unexpected item was skipped")
            except RepositoryError:
                raise
        return sent
