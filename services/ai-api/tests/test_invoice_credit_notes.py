"""A refund never stands without a credit note (30 Nov 2026): the provider's report of a refund that
went through reaches the database, staff can raise a note against any invoice, and the staff alert
list can carry every kind the database sends."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.admin.service import AlertOut, CreditNoteTooLargeError, RefundInProgressError
from tests.fakes import auth
from tests.test_admin_console import T1, world
from tests.test_cashfree_billing import _world, provider, signed

PAID = {"cf_refund_id": 1553338, "order_id": "cf_order1234", "refund_status": "SUCCESS",
        "refund_amount": 118.0}
NOTE = {"total_paise": 118000, "reason_code": "customer_asked",
        "reason_text": "Refunded on request", "idempotency_key": "cf1553338"}


@pytest.mark.parametrize("data", [{"refund": PAID},
                                  {"order": {"order_id": "cf_order1234"},
                                   "refund": {**PAID, "order_id": None}}])
def test_a_refund_that_went_through_is_reported(data: dict[str, Any]) -> None:
    p, _ = provider()
    got = p.verify_webhook(*signed({"type": "REFUND_STATUS_WEBHOOK", "data": data}))
    assert [(e.kind, e.order_id, e.refund_id) for e in got] == [
        ("refund_seen", "cf_order1234", "1553338")]


@pytest.mark.parametrize("change", [{"refund_status": "PENDING"}, {"refund_status": "CANCELLED"},
                                    {"cf_refund_id": ""}, {"order_id": "bad id"}])
def test_an_unfinished_or_unreadable_refund_is_not(change: dict[str, Any]) -> None:
    p, _ = provider()
    body = {"type": "REFUND_STATUS_WEBHOOK", "data": {"refund": {**PAID, **change}}}
    assert p.verify_webhook(*signed(body)) == []


def test_the_signed_webhook_records_it() -> None:
    client, repo, _, _ = _world()
    headers, raw = signed({"type": "REFUND_STATUS_WEBHOOK", "data": {"refund": PAID}})
    answer = client.post("/v1/webhooks/cashfree-billing", headers=dict(headers), content=raw)
    assert answer.status_code == 200, answer.text
    assert ("refund_seen", ("cf_order1234", "1553338")) in repo.calls


def _url(number: str = "S19-2627-000004") -> str:
    return f"/v1/admin/businesses/{T1}/invoices/{number}/credit-note"


def test_staff_raise_a_note_against_an_invoice() -> None:
    client, fake = world()
    fake.credit_note = lambda token, tenant, number, total, code, text, key: {  # type: ignore[attr-defined]
        "number": "C19-2627-000001", "total_paise": total, "gst_paise": 18000,
        "against_number": number, "replayed": False}
    answer = client.post(_url(), headers=auth("a_owner"), json=NOTE)
    assert answer.status_code == 201, answer.text
    assert answer.json()["against_number"] == "S19-2627-000004"
    for bad in ({**NOTE, "total_paise": 0}, {**NOTE, "reason_code": "whim"},
                {**NOTE, "idempotency_key": "short"}):
        assert client.post(_url(), headers=auth("a_owner"), json=bad).status_code == 422, bad
    on_a_note = client.post(_url("C19-2627-000001"), headers=auth("a_owner"), json=NOTE)
    assert on_a_note.status_code == 422, "a note is never raised against a note"


@pytest.mark.parametrize(("error", "status", "code"), [
    (CreditNoteTooLargeError(), 422, "credit_note_too_large"),
    (RefundInProgressError(), 409, "refund_in_progress")])
def test_the_databases_refusals_are_said_plainly(error: Exception, status: int, code: str) -> None:
    client, fake = world()

    def refuse(*_: Any) -> dict[str, Any]:
        raise error

    fake.credit_note = refuse  # type: ignore[attr-defined]
    answer = client.post(_url(), headers=auth("a_owner"), json=NOTE)
    assert (answer.status_code, answer.json()["error"]["code"]) == (status, code)


@pytest.mark.parametrize("kind", ["webhooks_failing", "refund_without_credit_note"])
def test_the_alert_list_carries_the_databases_kinds(kind: str) -> None:
    AlertOut.model_validate({"id": str(uuid.uuid4()), "kind": kind, "severity": "warn",
                             "title": "t", "detail": None, "acknowledged": False,
                             "created_at": "2026-11-30T10:00:00+00:00"})


def test_the_register_carries_credit_notes_and_the_periods_totals() -> None:
    client, fake = world()
    zero = {"subtotal_paise": 0, "cgst_paise": 0, "sgst_paise": 0, "igst_paise": 0,
            "gst_paise": 0, "total_paise": 0}
    note = {"id": str(uuid.UUID(int=5)), "number": "C19-2627-000001", "kind": "credit_note",
            "tenant_id": str(T1), "business_name": "B", "shop_gstin": None,
            "subtotal_paise": 100, "gst_paise": 18, "total_paise": 118,
            "issued_at": "2026-11-30T10:00:00+00:00", "against_number": "S19-2627-000004"}
    asked: list[Any] = []

    def listing(*args: Any) -> dict[str, Any]:
        asked.append(args[-2:])
        return {"items": [note], "next": None,
                "totals": {"invoices": {**zero, "count": 0}, "credit_notes": {**zero, "count": 1},
                           "net": zero}}

    fake.money_invoices = listing  # type: ignore[assignment, method-assign]
    got = client.get("/v1/admin/money/invoices?from=2026-04-01&to=2027-03-31&kind=credit_note&q=B",
                     headers=auth("a_owner"))
    assert got.status_code == 200, got.text
    assert got.json()["items"][0]["kind"] == "credit_note" and asked == [("credit_note", "B")]
    assert got.json()["totals"]["credit_notes"]["count"] == 1
