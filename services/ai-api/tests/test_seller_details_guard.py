# ruff: noqa: E501
"""BILLING_NEEDS_SELLER_DETAILS (10 Dec 2026, migration 997950): a payment order is refused with the closed word `seller_details_missing` while the invoice seller's legal name, address or SAC code is empty
(an invoice is frozen when it is issued, so an empty one would keep its number for ever). Off by default; nothing is ordered at the provider, stored or charged when it refuses."""

from __future__ import annotations

from typing import Any, cast

import httpx

from app.pricing.service import PricingService
from tests.fakes import auth
from tests.test_credits_topup import CR, KEY, razorpay, world


def _arm(client: Any, ledger: Any, ready: dict[str, Any] | None, calls: list[str] | None = None) -> None:
    pricing: PricingService = client.app.state.runtime.pricing

    def seller_ready(token: str, tenant_id: Any) -> dict[str, Any]:
        if calls is not None:
            calls.append("asked")
        return ready or {"ready": True, "missing": []}

    ledger.seller_ready = seller_ready
    pricing._require_seller = ready is not None or calls is not None  # noqa: SLF001 - the switch is a constructor argument in the real wiring (main.py)


def test_off_by_default_the_database_is_not_even_asked() -> None:
    client, ledger, _ = world()
    calls: list[str] = []

    def seller_ready(token: str, tenant: Any) -> dict[str, Any]:
        calls.append("asked")
        return {"ready": False, "missing": ["legal_name"]}

    cast(Any, ledger).seller_ready = seller_ready
    r = client.post(f"{CR}/topups", json={"amount_rupees": 1000}, headers=auth("a_owner"))
    assert r.status_code == 200 and calls == []


def test_switched_on_and_the_details_missing_nothing_is_ordered_stored_or_charged() -> None:
    seen: list[httpx.Request] = []
    client, ledger, _ = world(razorpay(None, seen))
    calls: list[str] = []
    _arm(client, ledger, {"ready": False, "missing": ["legal_name", "sac"]}, calls)
    r = client.post(f"{CR}/topups", json={"amount_rupees": 1000}, headers=auth("a_owner"))
    assert r.status_code == 409 and r.json()["error"]["code"] == "seller_details_missing", r.text
    assert calls == ["asked"]
    assert not [x for x in seen if x.url.path == "/v1/orders"], "the provider was never asked for an order"
    assert ledger.orders == {}, "no order was stored"
    assert KEY not in r.text and "legal_name" not in r.text and "sac" not in r.text, "the answer carries a closed word and no field name"


def test_switched_on_and_the_details_there_the_order_is_made() -> None:
    client, ledger, _ = world()
    _arm(client, ledger, {"ready": True, "missing": []})
    r = client.post(f"{CR}/topups", json={"amount_rupees": 1000}, headers=auth("a_owner"))
    assert r.status_code == 200 and r.json()["order_id"] in ledger.orders


def test_only_the_owner_may_order_and_ask() -> None:
    client, ledger, _ = world()
    _arm(client, ledger, {"ready": False, "missing": ["address"]})
    assert client.post(f"{CR}/topups", json={"amount_rupees": 1000}, headers=auth("a_sales")).status_code == 403
