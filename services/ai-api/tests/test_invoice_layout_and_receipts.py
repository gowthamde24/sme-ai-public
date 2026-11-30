"""The professional invoice data (draft / tax invoice / bill of supply, CGST+SGST or IGST, the lines, the amount in words, the payment block) and the receipt e-mail (27 Nov 2026)."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.billing.mail import Email, FakeEmailSender
from app.credits.receipt_email import ReceiptMails, compose_receipt, invoice_link
from app.credits.service import invoice_out
from app.credits.words import number_in_words, rupees_in_words
from app.tenancy.repository import RepositoryError

SELLER = {"seller_name": "Example Seller Pvt Ltd", "seller_gstin": "29AAGCB7383J1Z4", "seller_address": "5 MG Road\nBengaluru", "seller_sac": "998439", "seller_pan": "AAGCB7383J", "seller_email": "billing@stack19.com"}
TENANT = uuid.UUID("63e9ce7f-1343-45c3-b3d4-2c1f59253aae")


def row(**kw: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "number": "S19-2627-000019", "kind": "topup", "issued_at": "2026-11-27T10:58:16+00:00", "subtotal_paise": 50000, "gst_paise": 9000, "total_paise": 59000, "cgst_paise": 0, "sgst_paise": 0, "igst_paise": 0,
        "tax_split": None, "against_number": None, "gst_percent": 18.0, "buyer_name": "Lakshmi Silks", "buyer_gstin": None, "buyer_state_code": None, "buyer_address": "12 Brodipet", "buyer_city": "Guntur", "buyer_pin": "522002",
        "seller_name": None, "seller_gstin": None, "seller_address": None, "seller_sac": None, "no_gstin_document": "draft", "payment_ref": "cf_ddeb7734.1479795127665141248", "order_id": "cf_ddeb7734",
        "paid_at": "2026-11-27T10:58:16+00:00", "payment_method": "upi", "receipt_sends": 1,
    }
    base.update(kw)
    return base


# ------------------------------------------------------------------------------------------------ the amount in words (Indian grouping)
@pytest.mark.parametrize(("paise", "words"), [
    (59000, "Rupees Five Hundred Ninety Only"),
    (118000, "Rupees One Thousand One Hundred Eighty Only"),
    (12345650, "Rupees One Lakh Twenty-Three Thousand Four Hundred Fifty-Six and Fifty Paise Only"),
    (10000000, "Rupees One Lakh Only"),
    (123456700, "Rupees Twelve Lakh Thirty-Four Thousand Five Hundred Sixty-Seven Only"),
    (1_00_00_000 * 100, "Rupees One Crore Only"),
])
def test_amounts_are_written_in_lakh_and_crore(paise: int, words: str) -> None:
    assert rupees_in_words(paise) == words


def test_the_words_refuse_what_they_cannot_say() -> None:
    assert number_in_words(0) == "Zero"
    with pytest.raises(ValueError):
        number_in_words(1_000_000_000)


# ------------------------------------------------------------------------------------------------ the three kinds of document
def test_without_the_seller_details_it_is_a_draft_that_names_what_is_missing() -> None:
    inv = invoice_out(row())
    assert inv.document == "draft" and inv.title == "Draft: not a tax invoice" and inv.seller_details_missing
    assert inv.missing_seller_fields == ["legal_name", "address", "sac", "gstin"]
    assert inv.totals is not None and inv.totals.total_paise == 59000 and inv.amount_in_words == "Rupees Five Hundred Ninety Only"
    assert inv.currency == "INR" and inv.lines[0].amount_paise == 59000 and inv.lines[0].taxable_paise == 50000 and inv.lines[0].tax_paise == 9000


def test_entering_the_seller_details_turns_the_draft_into_a_tax_invoice_with_the_split_of_the_place_of_supply() -> None:
    same_state = invoice_out(row(**SELLER, buyer_state_code="29"))   # the seller is in Karnataka (29)
    assert same_state.document == "tax_invoice" and same_state.title == "Tax invoice" and not same_state.seller_details_missing and same_state.missing_seller_fields == []
    assert same_state.totals is not None and [(t.name, t.percent, t.amount_paise) for t in same_state.totals.tax_lines] == [("CGST", 9.0, 4500), ("SGST", 9.0, 4500)]
    assert same_state.seller is not None and same_state.seller.state == "Karnataka" and same_state.seller.address_lines == ["5 MG Road", "Bengaluru"] and same_state.seller.pan == "AAGCB7383J"
    other = invoice_out(row(**SELLER, buyer_state_code="37"))   # the buyer is in Andhra Pradesh (37)
    assert other.totals is not None and [(t.name, t.percent, t.amount_paise) for t in other.totals.tax_lines] == [("IGST", 18.0, 9000)]
    assert other.place_of_supply_detail is not None and other.place_of_supply_detail.state == "Andhra Pradesh" and other.place_of_supply_detail.note is None
    unknown = invoice_out(row(**SELLER))   # no billing state: taken as the seller's state, and it says so
    assert unknown.totals is not None and [t.name for t in unknown.totals.tax_lines] == ["CGST", "SGST"]
    assert unknown.place_of_supply_detail is not None and unknown.place_of_supply_detail.state == "Karnataka" and "seller's state" in (unknown.place_of_supply_detail.note or "")


def test_an_odd_tax_amount_splits_without_losing_a_paisa() -> None:
    inv = invoice_out(row(**SELLER, subtotal_paise=10001, gst_paise=1801, total_paise=11802))
    assert inv.totals is not None and sum(t.amount_paise for t in inv.totals.tax_lines) == 1801


def test_what_the_invoice_stored_when_it_was_issued_is_kept() -> None:
    inv = invoice_out(row(**SELLER, tax_split="igst", igst_paise=9000, buyer_state_code="29"))
    assert inv.totals is not None and [t.name for t in inv.totals.tax_lines] == ["IGST"]


def test_a_seller_with_no_gstin_is_a_draft_or_a_bill_of_supply_as_the_setting_says() -> None:
    no_gstin = {**SELLER, "seller_gstin": None}
    assert invoice_out(row(**no_gstin)).document == "draft" and invoice_out(row(**no_gstin)).missing_seller_fields == ["gstin"]
    bos = invoice_out(row(**no_gstin, no_gstin_document="bill_of_supply"))
    assert bos.document == "bill_of_supply" and bos.title == "Bill of supply" and not bos.seller_details_missing
    assert bos.totals is not None and bos.totals.tax_lines == [] and bos.totals.tax_paise == 0 and bos.totals.taxable_paise == 59000 and bos.totals.total_paise == 59000
    assert bos.lines[0].tax_paise == 0 and bos.lines[0].tax_percent == 0.0 and bos.lines[0].amount_paise == 59000


def test_a_credit_note_is_titled_so_and_has_no_payment_block() -> None:
    note = invoice_out(row(**SELLER, kind="credit_note", number="C19-2627-000001", against_number="S19-2627-000019", payment_ref=None, order_id=None, paid_at=None))
    assert note.document == "credit_note" and note.title == "Credit note" and note.payment is None


def test_the_payment_block_names_the_method_provider_and_reference_and_never_a_card_number() -> None:
    inv = invoice_out(row(**SELLER))
    assert inv.payment is not None and (inv.payment.status, inv.payment.method, inv.payment.provider) == ("paid", "UPI", "Cashfree")
    assert inv.payment.reference == "cf_ddeb7734.1479795127665141248" and inv.payment.paid_at is not None
    razor = invoice_out(row(**SELLER, payment_ref="pay_ABC123", order_id="order_XYZ", payment_method="card"))
    assert razor.payment is not None and (razor.payment.method, razor.payment.provider) == ("Card", "Razorpay")
    unknown = invoice_out(row(**SELLER, payment_method=None))
    assert unknown.payment is not None and unknown.payment.method is None
    assert invoice_out(row(**SELLER, paid_at=None)).payment is None


def test_the_buyer_block_and_the_resends_left() -> None:
    inv = invoice_out(row(**SELLER, buyer_gstin="37AAPFU0939F1ZV", buyer_state_code=None, receipt_sends=3))
    assert inv.buyer is not None and (inv.buyer.name, inv.buyer.city, inv.buyer.pin, inv.buyer.state, inv.buyer.state_code) == ("Lakshmi Silks", "Guntur", "522002", "Andhra Pradesh", "37")
    assert inv.resends_left == 1 and invoice_out(row(receipt_sends=4)).resends_left == 0


# ------------------------------------------------------------------------------------------------ the receipt e-mail
def test_the_receipt_has_the_amount_the_gst_lines_the_invoice_the_payment_and_a_login_link() -> None:
    inv = invoice_out(row(**SELLER, buyer_state_code="37"))
    unset = compose_receipt(inv, "owner@example.test", TENANT, "https://staging.stack19.com")
    assert "Write to" not in unset.body and unset.html is not None and "mailto:" not in unset.html   # no address is built into the code
    mail = compose_receipt(inv, "owner@example.test", TENANT, "https://staging.stack19.com", support_email="help@example.test")
    assert mail.subject == "Receipt from Stack19: ₹590 paid, invoice S19-2627-000019"
    assert mail.html is not None and "mailto:help@example.test" in mail.html
    for text in ("Paid ₹590", "IGST 18%: ₹90", "S19-2627-000019", "UPI via Cashfree", "Reference: 1479795127665141248", "help@example.test", f"https://staging.stack19.com/app/tenants/{TENANT}/billing/invoices/S19-2627-000019"):
        assert text in mail.body, text
    assert mail.html is not None and "View invoice" in mail.html and "Paid ₹590" in mail.html and "not yet a tax invoice" not in mail.body
    assert "cf_ddeb7734" not in mail.html and "white-space:nowrap" in mail.html and ">SAC<" in mail.html   # the short reference, a stacked payment box, a SAC column when there is a SAC
    assert (mail.idempotency_key or "").startswith(f"receipt:{TENANT}:S19-2627-000019:")


def test_a_draft_receipt_says_it_is_not_yet_a_tax_invoice_and_no_link_without_an_https_base() -> None:
    inv = invoice_out(row())
    mail = compose_receipt(inv, "owner@example.test", TENANT, None)
    assert "not yet a tax invoice" in mail.body and "View the invoice" not in mail.body and mail.html is not None and "View invoice" not in mail.html
    assert invoice_link("http://insecure.test", TENANT, "S19-2627-000019") is None


def test_no_card_or_secret_detail_can_be_in_the_mail() -> None:
    inv = invoice_out(row(**SELLER))
    mail = compose_receipt(inv, "owner@example.test", TENANT, "https://staging.stack19.com")
    assert "4706" not in mail.body and "cfsk_" not in mail.body and "signature" not in mail.body.lower()


class FakeReceiptRepo:
    def __init__(self, due: list[dict[str, Any]]) -> None:
        self.due = due
        self.marked: list[tuple[str, str]] = []
        self.error: Exception | None = None

    def receipts_due(self, token: str, limit: int) -> list[dict[str, Any]]:
        if self.error:
            raise self.error
        return [d for d in self.due if (d["tenant_id"], d["number"]) not in self.marked][:limit]

    def receipt_invoice(self, token: str, tenant_id: uuid.UUID, number: str) -> dict[str, Any]:
        return row(**SELLER, number=number)

    def receipt_mark(self, token: str, tenant_id: uuid.UUID, number: str) -> None:
        self.marked.append((str(tenant_id), number))


def due(emails: list[str] | None = None) -> dict[str, Any]:
    return {"tenant_id": str(TENANT), "tenant_name": "Lakshmi Silks", "number": "S19-2627-000019", "emails": ["owner@example.test"] if emails is None else emails}


def test_the_worker_sends_each_receipt_once_to_the_confirmed_owners_and_marks_it() -> None:
    repo, sender = FakeReceiptRepo([due(["a@example.test", "b@example.test"])]), FakeEmailSender()
    runner = ReceiptMails(repo, sender, "https://staging.stack19.com")
    assert runner.run("t") == 1 and sorted(m.to for m in sender.sent) == ["a@example.test", "b@example.test"] and repo.marked == [(str(TENANT), "S19-2627-000019")]
    assert runner.run("t") == 0 and len(sender.sent) == 2   # the next pass finds nothing due: once per invoice


def test_a_failed_send_is_not_marked_and_is_tried_again_and_no_address_means_no_mail() -> None:
    class Failing:
        name = "failing"

        def send(self, message: Email) -> bool:
            return False

    repo = FakeReceiptRepo([due()])
    assert ReceiptMails(repo, Failing(), None).run("t") == 0 and repo.marked == []
    sender = FakeEmailSender()
    assert ReceiptMails(repo, sender, None).run("t") == 1 and len(sender.sent) == 1
    none = FakeReceiptRepo([due([])])
    assert ReceiptMails(none, sender, None).run("t") == 0 and none.marked == [] and len(sender.sent) == 1


def test_a_database_failure_is_raised_for_the_worker_to_log_and_a_bad_item_is_skipped() -> None:
    repo = FakeReceiptRepo([{"tenant_id": "not-a-uuid", "number": "x", "emails": ["o@example.test"]}])
    assert ReceiptMails(repo, FakeEmailSender(), None).run("t") == 0
    repo.error = RepositoryError("down")
    with pytest.raises(RepositoryError):
        ReceiptMails(repo, FakeEmailSender(), None).run("t")


def test_the_flat_words_the_invoice_page_reads_are_there_and_a_draft_shows_the_split_it_will_have() -> None:
    inv = invoice_out(row(buyer_state_code="37", seller_state_code="29", seller_pan="AAGCB7383J", seller_email="billing@stack19.com"))
    assert inv.document == "draft" and inv.status == "draft"
    assert (inv.tax_split, inv.igst_text, inv.cgst_text) == ("igst", "₹90", None) and inv.igst_paise == 9000
    assert inv.buyer_address == "12 Brodipet\nGuntur, 522002" and inv.buyer_state == "Andhra Pradesh" and inv.place_of_supply == "Andhra Pradesh (37)"
    assert (inv.payment_method, inv.payment_reference) == ("UPI", "cf_ddeb7734.1479795127665141248") and inv.paid_at is not None
    real = invoice_out(row(**SELLER))
    assert real.status == "paid" and real.seller_state == "Karnataka" and (real.cgst_text, real.sgst_text) == ("₹45", "₹45") and real.cgst_paise == 4500
    assert invoice_out(row(**SELLER, kind="credit_note", payment_ref=None, paid_at=None)).status == "credit_note"


def test_no_empty_sac_column_and_no_empty_place_of_supply_box() -> None:
    inv = invoice_out(row(**{**SELLER, "seller_sac": None}))   # no SAC entered
    mail = compose_receipt(inv, "owner@example.test", TENANT, "https://staging.stack19.com")
    assert mail.html is not None and ">SAC<" not in mail.html and "Place of supply" not in mail.html   # no billing state either
    with_state = compose_receipt(invoice_out(row(**SELLER, buyer_state_code="37")), "owner@example.test", TENANT, None)
    assert with_state.html is not None and "Place of supply" in with_state.html and "Andhra Pradesh (37)" in with_state.html


def test_the_udyam_number_is_printed_under_the_gstin_when_set_and_left_out_when_not() -> None:
    inv = invoice_out(row(**SELLER, seller_udyam="UDYAM-ZZ-00-0000000"))
    assert inv.seller is not None and inv.seller.udyam == "UDYAM-ZZ-00-0000000" and inv.seller_udyam == "UDYAM-ZZ-00-0000000"
    mail = compose_receipt(inv, "owner@example.test", TENANT, None)
    assert "Udyam Registration No. UDYAM-ZZ-00-0000000" in mail.body and mail.html is not None and "Udyam Registration No. UDYAM-ZZ-00-0000000" in mail.html
    plain = compose_receipt(invoice_out(row(**SELLER)), "owner@example.test", TENANT, None)
    assert "Udyam" not in plain.body and plain.html is not None and "Udyam" not in plain.html


def test_the_flat_place_of_supply_is_null_until_the_buyer_state_is_known() -> None:
    unknown = invoice_out(row(**SELLER))
    assert unknown.place_of_supply is None and unknown.place_of_supply_detail is not None and "seller's state" in (unknown.place_of_supply_detail.note or "")
    assert unknown.totals is not None and [t.name for t in unknown.totals.tax_lines] == ["CGST", "SGST"]   # the statutory fallback: the supplier's own state


def test_address_lines_lose_their_trailing_commas_and_an_unknown_method_names_only_the_provider() -> None:
    inv = invoice_out(row(**{**SELLER, "seller_address": "5 MG Road,\nBengaluru"}, payment_method=None))
    assert inv.seller is not None and inv.seller.address_lines == ["5 MG Road", "Bengaluru"]
    mail = compose_receipt(inv, "owner@example.test", TENANT, None)
    assert ",," not in mail.body and "Payment: Cashfree\n" in mail.body and "via Cashfree" not in mail.body and mail.html is not None and "via Cashfree" not in mail.html


def test_the_senders_dedup_key_drops_only_a_true_retry() -> None:
    inv = invoice_out(row(**SELLER))
    first = compose_receipt(inv, "owner@example.test", TENANT, None)
    assert compose_receipt(inv, "owner@example.test", TENANT, None).idempotency_key == first.idempotency_key   # the same message again (a retry after a failed mark): sent once
    assert compose_receipt(inv, "partner@example.test", TENANT, None).idempotency_key != first.idempotency_key   # a second Owner's copy is its own message
    assert compose_receipt(invoice_out(row(**SELLER, buyer_state_code="37")), "owner@example.test", TENANT, None).idempotency_key != first.idempotency_key   # a corrected receipt
    again = compose_receipt(inv, "owner@example.test", TENANT, None, attempt="a1").idempotency_key
    assert again != first.idempotency_key and again != compose_receipt(inv, "owner@example.test", TENANT, None, attempt="a2").idempotency_key   # "send again" really sends
    assert len(first.idempotency_key or "") <= 256


def test_the_reference_is_the_id_only_and_a_tax_invoice_says_the_tax_is_not_on_reverse_charge() -> None:
    inv = invoice_out(row(**SELLER))
    mail = compose_receipt(inv, "owner@example.test", TENANT, None)
    assert inv.reverse_charge is False and "Tax payable on reverse charge: No" in mail.body and mail.html is not None and "Tax payable on reverse charge: No" in mail.html
    assert "Cashfree · " not in mail.body and "Cashfree · " not in mail.html and "Reference: 1479795127665141248" in mail.body and "From: Stack19, " in mail.body
    note = invoice_out(row(**SELLER, kind="credit_note", payment_ref=None, paid_at=None))
    assert note.reverse_charge is False
    draft = compose_receipt(invoice_out(row()), "owner@example.test", TENANT, None)
    assert invoice_out(row()).reverse_charge is None and "reverse charge" not in draft.body
    assert invoice_out(row(**{**SELLER, "seller_gstin": None}, no_gstin_document="bill_of_supply")).reverse_charge is None
