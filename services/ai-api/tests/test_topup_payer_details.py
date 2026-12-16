# ruff: noqa: E501

"""The payer on the payment page (16 Dec 2026): the first live top-up showed Cashfree's checkout with a fake number. The signed-in person's own e-mail and, when they give one, their own Indian mobile
are passed on with the order; nothing is stored here and nothing is logged. Without a mobile the neutral placeholder stays (the provider requires one)."""

from __future__ import annotations

from typing import Any

from app.billing.fake import FakeBillingProvider
from app.billing.provider import OrderRequest
from tests.fakes import auth
from tests.test_credits_topup import CR, world


class Spy(FakeBillingProvider):
    def __init__(self) -> None:
        super().__init__()
        self.seen: list[OrderRequest] = []

    def create_order(self, request: OrderRequest) -> Any:
        self.seen.append(request)
        return super().create_order(request)


def test_the_payers_mail_and_given_mobile_reach_the_provider_with_the_order() -> None:
    spy = Spy()
    client, _, _ = world(provider=spy)
    got = client.post(f"{CR}/topups", json={"amount_rupees": 500, "payer_phone": "+91 98480 12345"}, headers=auth("a_owner", email="owner@example.test"))
    assert got.status_code == 200, got.text
    assert (spy.seen[0].customer_email, spy.seen[0].customer_phone) == ("owner@example.test", "+91 98480 12345")


def test_without_a_mobile_only_the_mail_goes_and_a_malformed_mobile_is_refused() -> None:
    spy = Spy()
    client, _, _ = world(provider=spy)
    assert client.post(f"{CR}/topups", json={"amount_rupees": 500}, headers=auth("a_owner", email="owner@example.test")).status_code == 200
    assert (spy.seen[0].customer_email, spy.seen[0].customer_phone) == ("owner@example.test", None)
    for bad in ("12", "abc-def-ghij", "9" * 40, "<script>alert(1)</script>"):
        assert client.post(f"{CR}/topups", json={"amount_rupees": 500, "payer_phone": bad}, headers=auth("a_owner")).status_code == 422, bad


def test_the_answer_never_echoes_the_payers_mobile_or_mail() -> None:
    spy = Spy()
    client, _, _ = world(provider=spy)
    got = client.post(f"{CR}/topups", json={"amount_rupees": 500, "payer_phone": "9848012345"}, headers=auth("a_owner", email="owner@example.test"))
    assert "9848012345" not in got.text and "owner@example.test" not in got.text


def test_when_our_order_row_cannot_be_written_the_providers_order_id_is_logged_and_the_error_goes_on(caplog: Any) -> None:
    """15 Dec 2026: the missing billing server account left three unpaid orders at Cashfree and no trace on our side."""
    from app.billing.errors import NotSupportedError

    spy = Spy()
    client, ledger, _ = world(provider=spy)

    def refuse(*args: Any, **kwargs: Any) -> Any:
        raise NotSupportedError("the billing server account is not configured")

    ledger.order_create = refuse  # type: ignore[method-assign]
    with caplog.at_level("ERROR", logger="app.pricing"):
        got = client.post(f"{CR}/topups", json={"amount_rupees": 500}, headers=auth("a_owner", email="owner@example.test"))
    assert got.status_code == 503 and got.json()["error"]["code"] == "billing_unavailable"
    assert "made at fake but not stored: order_fake_" in caplog.text and "NotSupportedError" in caplog.text
    assert "owner@example.test" not in caplog.text
