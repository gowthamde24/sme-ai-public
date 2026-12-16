"""An Indian tax invoice carries the India date (found 16 Dec 2026: a payment at 04:02 IST was dated 15 Dec in the receipt e-mail, which printed the UTC day).
The financial year of the number already comes from Asia/Kolkata in the database (pricing.fy_of); these tests pin the rendering side, around midnight IST (18:30 UTC)."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest

from app.credits.india_time import india_day
from app.credits.receipt_email import compose_receipt
from app.credits.service import invoice_out
from tests.test_invoice_layout_and_receipts import SELLER, row

TENANT = uuid.UUID("63e9ce7f-1343-45c3-b3d4-2c1f59253aae")


@pytest.mark.parametrize(("utc", "india"), [
    ("2026-12-15T18:29:59+00:00", "2026-12-15"),   # one second before midnight IST
    ("2026-12-15T18:30:00+00:00", "2026-12-16"),   # midnight IST: the next India day
    ("2026-12-15T22:32:25+00:00", "2026-12-16"),   # the first live top-up (04:02 IST)
    ("2026-03-31T18:30:00+00:00", "2026-04-01"),   # the first day of the financial year in India
    ("2026-03-31T18:29:59+00:00", "2026-03-31"),
    ("2026-12-15T00:00:00", "2026-12-15"),   # no zone is read as UTC
])
def test_the_india_day_turns_over_at_18_30_utc(utc: str, india: str) -> None:
    assert india_day(datetime.fromisoformat(utc)).isoformat() == india


def test_the_receipt_mail_text_and_html_carry_the_india_date_for_the_invoice_and_the_payment() -> None:
    inv = invoice_out(row(**SELLER, buyer_state_code="37", issued_at="2026-12-15T22:32:25+00:00", paid_at="2026-12-15T22:32:25+00:00", number="S19-2627-000001"))
    mail = compose_receipt(inv, "owner@example.test", TENANT, "https://app.stack19.com")
    assert "dated 2026-12-16" in mail.body and "Paid on: 2026-12-16" in mail.body
    assert mail.html is not None and "16 Dec 2026" in mail.html and "15 Dec 2026" not in mail.html


def test_a_credit_note_is_dated_by_the_india_day_too() -> None:
    note: dict[str, Any] = row(**SELLER, kind="credit_note", number="C19-2627-000001", against_number="S19-2627-000001", payment_ref=None, order_id=None, paid_at=None, issued_at="2026-12-15T19:00:00+00:00")
    mail = compose_receipt(invoice_out(note), "owner@example.test", TENANT, "https://app.stack19.com")
    assert "dated 2026-12-16" in mail.body
    assert mail.html is not None and "16 Dec 2026" in mail.html


def test_an_invoice_just_before_midnight_india_keeps_its_day() -> None:
    inv = invoice_out(row(**SELLER, buyer_state_code="37", issued_at="2026-12-15T18:29:00+00:00", paid_at="2026-12-15T18:29:00+00:00"))
    mail = compose_receipt(inv, "owner@example.test", TENANT, "https://app.stack19.com")
    assert "dated 2026-12-15" in mail.body and mail.html is not None and "15 Dec 2026" in mail.html and "16 Dec 2026" not in mail.html


def test_the_zone_is_a_fixed_offset_with_no_database_of_zones_needed() -> None:
    assert india_day(datetime(2026, 7, 1, 18, 30, tzinfo=UTC)).isoformat() == "2026-07-02"   # no daylight saving in India


def test_the_pdf_sheet_carries_the_india_date_too() -> None:
    from app.credits import invoice_pdf

    inv = invoice_out(row(**SELLER, buyer_state_code="37", issued_at="2026-12-15T22:32:25+00:00", paid_at="2026-12-15T22:32:25+00:00"))
    page = invoice_pdf.sheet_html(inv)
    assert page.count("16 Dec 2026") >= 2 and "15 Dec 2026" not in page   # the invoice date and "Paid on"
