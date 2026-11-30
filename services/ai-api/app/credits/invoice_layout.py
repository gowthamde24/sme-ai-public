"""What a printed Indian tax invoice shows, worked out from one invoice row (27 Nov 2026). Pure: no clock, no network, no invented value.

* Draft, tax invoice or bill of supply: while the seller's legal name, address or SAC is not entered, or the seller has no GSTIN and the owner of the product has not chosen "bill of supply",
  the document is a DRAFT and says so. Entering the values (pricing.settings) turns it into the real document: nothing else changes.
* The split: the seller's state is its GSTIN's first two digits (else `seller_state_code`). The same state as the buyer's (GSTIN, else billing address), or a buyer whose state is not known: CGST + SGST
  of half the rate each; another state: IGST. A figure the invoice stored when it was issued is kept as it was.
* A bill of supply has no GST lines: the whole amount paid is the one figure."""

# ruff: noqa: E501

from __future__ import annotations

from datetime import datetime
from typing import Any

from app.credits.words import rupees_in_words
from app.gstin import STATE_NAMES
from app.pricing.inr import inr

PROVIDER_NAMES = {"cashfree": "Cashfree", "razorpay": "Razorpay"}
METHOD_NAMES = {"card": "Card", "upi": "UPI", "netbanking": "Net banking", "wallet": "Wallet", "emi": "EMI", "paylater": "Pay later", "other": "Online payment"}
KIND_TEXT = {"topup": "Call balance top-up (prepaid, usable for calls and messages)", "credit_note": "Credit note for a refund", "payg_fee": "Pay as you go monthly fee", "subscription": "Plan subscription"}


def _lines(text: str | None) -> list[str]:
    return [y for y in (x.strip().rstrip(",").strip() for x in (text or "").replace("\r", "").split("\n")) if y]


def _provider_of(reference: str | None, order_id: str | None) -> str | None:
    ref = reference or ""
    if (order_id or "").startswith("cf_") or ref.startswith("cf_"):
        return "cashfree"
    if ref.startswith("pay_") or (order_id or "").startswith("order_"):
        return "razorpay"
    return None


def layout(d: dict[str, Any], *, receipt_cap: int = 4) -> dict[str, Any]:
    kind = str(d["kind"])
    gst_percent = float(d["gst_percent"])
    subtotal, gst, total = int(d["subtotal_paise"]), int(d["gst_paise"]), int(d["total_paise"])
    seller_gstin = d.get("seller_gstin")
    missing = [name for name, key in (("legal_name", "seller_name"), ("address", "seller_address"), ("sac", "seller_sac")) if not d.get(key)]
    bill_of_supply = not seller_gstin and d.get("no_gstin_document") == "bill_of_supply"
    if not seller_gstin and not bill_of_supply:
        missing.append("gstin")
    if missing:
        document, title = "draft", "Draft: not a tax invoice"
    elif kind == "credit_note":
        document, title = "credit_note", "Credit note"
    elif bill_of_supply:
        document, title = "bill_of_supply", "Bill of supply"
    else:
        document, title = "tax_invoice", "Tax invoice"
    seller_code = str(seller_gstin)[:2] if seller_gstin else d.get("seller_state_code")
    seller_state = STATE_NAMES.get(seller_code) if seller_code else None
    buyer_gstin = d.get("buyer_gstin")
    buyer_code = d.get("buyer_state_code") or (str(buyer_gstin)[:2] if buyer_gstin else None)
    buyer_state = STATE_NAMES.get(buyer_code) if buyer_code else None
    # the split: what the invoice stored, else what the rule says today (a draft shows it too, so the layout is the same before and after the details are entered)
    split = d.get("tax_split")
    if bill_of_supply or gst <= 0:
        split = None
    elif split is None and seller_code:
        split = "cgst_sgst" if (not buyer_code or buyer_code == seller_code) else "igst"
    cgst, sgst, igst = int(d.get("cgst_paise") or 0), int(d.get("sgst_paise") or 0), int(d.get("igst_paise") or 0)
    if split == "igst" and not igst:
        igst, cgst, sgst = gst, 0, 0
    elif split == "cgst_sgst" and not (cgst or sgst):
        cgst = gst // 2
        sgst = gst - cgst
    tax_lines: list[dict[str, Any]] = []
    if split == "cgst_sgst":
        tax_lines = [{"name": "CGST", "percent": gst_percent / 2, "amount_paise": cgst, "amount_text": inr(cgst)}, {"name": "SGST", "percent": gst_percent / 2, "amount_paise": sgst, "amount_text": inr(sgst)}]
    elif split == "igst":
        tax_lines = [{"name": "IGST", "percent": gst_percent, "amount_paise": igst, "amount_text": inr(igst)}]
    if bill_of_supply:
        taxable, tax = total, 0   # no GST is shown: the whole amount paid is the one figure
    else:
        taxable, tax = subtotal, gst
    line_tax_percent = 0.0 if bill_of_supply else gst_percent
    line = {
        "description": KIND_TEXT.get(kind, "Stack19"), "sac": d.get("seller_sac"), "quantity": 1, "rate_paise": taxable, "taxable_paise": taxable, "tax_percent": line_tax_percent, "tax_paise": tax,
        "amount_paise": total, "rate_text": inr(taxable), "taxable_text": inr(taxable), "tax_text": inr(tax), "amount_text": inr(total),
    }
    seller = {
        "legal_name": d.get("seller_name"), "address_lines": _lines(d.get("seller_address")), "state": seller_state, "state_code": seller_code, "gstin": seller_gstin, "pan": d.get("seller_pan"),
        "email": d.get("seller_email"), "sac": d.get("seller_sac"), "udyam": d.get("seller_udyam"),
    }
    buyer = {
        "name": d.get("buyer_name"), "address_lines": _lines(d.get("buyer_address")), "city": d.get("buyer_city"), "state": buyer_state, "state_code": buyer_code, "pin": d.get("buyer_pin"), "gstin": buyer_gstin,
    }
    if buyer_state:
        place = {"state": buyer_state, "state_code": buyer_code, "note": None}
    else:
        place = {"state": seller_state, "state_code": seller_code, "note": "The billing state is not entered, so the seller's state is taken as the place of supply." if seller_state else None}
    payment = None
    if kind != "credit_note" and d.get("payment_ref") and d.get("paid_at"):
        paid_at = d["paid_at"]
        payment = {
            "status": "paid", "method": METHOD_NAMES.get(str(d.get("payment_method"))) if d.get("payment_method") else None, "provider": PROVIDER_NAMES.get(_provider_of(d.get("payment_ref"), d.get("order_id")) or ""),
            "reference": str(d["payment_ref"]), "order_id": d.get("order_id"), "paid_at": paid_at if isinstance(paid_at, datetime) else datetime.fromisoformat(str(paid_at)),
        }
    return {
        "currency": "INR", "document": document, "title": title, "missing_seller_fields": missing, "seller": seller, "buyer": buyer, "place_of_supply_detail": place, "lines": [line],
        "totals": {"taxable_paise": taxable, "tax_lines": tax_lines, "tax_paise": tax, "total_paise": total, "taxable_text": inr(taxable), "tax_text": inr(tax), "total_text": inr(total)},
        "amount_in_words": rupees_in_words(total), "reverse_charge": False if document in ("tax_invoice", "credit_note") and not bill_of_supply else None,
        "payment": payment, "resends_left": max(0, receipt_cap - int(d.get("receipt_sends") or 0)),
        # the effective split and the flat words (the stored figures win when the invoice has them; a draft shows the split it will have)
        "tax_split": split, "cgst_paise": cgst, "sgst_paise": sgst, "igst_paise": igst,
        "cgst_text": inr(cgst) if split == "cgst_sgst" else None, "sgst_text": inr(sgst) if split == "cgst_sgst" else None, "igst_text": inr(igst) if split == "igst" else None,
        "seller_pan": d.get("seller_pan"), "seller_udyam": d.get("seller_udyam"), "seller_email": d.get("seller_email"), "seller_state": seller_state, "buyer_state": buyer_state,
        "buyer_address": "\n".join([*_lines(d.get("buyer_address")), ", ".join(x for x in (d.get("buyer_city"), d.get("buyer_pin")) if x)]).strip() or None,
        "place_of_supply": f"{buyer_state} ({buyer_code})" if buyer_state else None,   # hidden (null) until the buyer's state is known; place_of_supply_detail still carries the seller-state fallback and its note
        "payment_method": payment["method"] if payment else None, "payment_reference": payment["reference"] if payment else None, "paid_at": payment["paid_at"] if payment else None,
        "status": "credit_note" if kind == "credit_note" else "draft" if document == "draft" else "paid" if payment else None,
    }
