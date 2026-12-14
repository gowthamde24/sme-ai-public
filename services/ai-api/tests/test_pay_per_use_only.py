"""PAY_PER_USE_ONLY (docs/contracts/pricing-v2.md): only pay per use is listed and nobody new can take another plan; what a business already has goes on working."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any

import pytest

from app.billing.fake import FakeBillingProvider
from app.pricing.service import PricingService
from tests.fakes import TENANT_A, auth, make_client
from tests.test_pricing_v2_payments import PayRepo, razorpay

URL = f"/v1/tenants/{TENANT_A.id}/billing"
ON_PRO = {"plan_id": "sales_assistant", "plan_name": "Pro"}


def world(provider: Any = None, only: bool = True, balance: dict[str, str] | None = None) -> tuple[Any, PayRepo]:
    repo = PayRepo(**(balance or {}))
    client, _ = make_client(pricing=PricingService(repo, provider or FakeBillingProvider(), payg_only=only))
    return client, repo


def _attempts(client: Any, plan: str) -> list[Any]:
    body = {"plan_id": plan, "interval": "monthly"}
    return [client.post(f"{URL}/subscription-checkout", json=body, headers=auth("a_owner")), client.post(f"{URL}/subscribe", json={**body, "checkout_ref": "pm_fake_ok"}, headers=auth("a_owner")),
            client.post(f"{URL}/change-quote", json=body, headers=auth("a_owner")), client.post(f"{URL}/change", json=body, headers=auth("a_owner")),
            client.post(f"{URL}/orders", json={**body, "purpose": "plan_change"}, headers=auth("a_owner"))]


def test_off_by_default_all_three_plans_are_listed() -> None:
    client, _ = world(only=False)
    assert [p["id"] for p in client.get("/v1/pricing", headers=auth("a_owner")).json()["plans"]] == ["payg", "sales_assistant", "sales_lead_finder"]
    assert client.post(f"{URL}/subscription-checkout", json={"plan_id": "sales_assistant", "interval": "monthly"}, headers=auth("a_owner")).status_code == 200


def test_on_only_pay_per_use_is_listed() -> None:
    client, _ = world()
    got = client.get("/v1/pricing", headers=auth("a_owner")).json()
    assert [p["id"] for p in got["plans"]] == ["payg"] and got["gst_text"] and got["free_start_text"]


@pytest.mark.parametrize("plan", ["sales_assistant", "sales_lead_finder"])
def test_nobody_new_can_take_a_plan_that_is_not_offered(plan: str) -> None:
    client, repo = world()
    for got in _attempts(client, plan):
        assert got.status_code == 422 and got.json()["error"]["code"] == "plan_not_offered", got.text
    assert repo.calls == [] and repo.orders == {}


def test_a_business_on_pro_can_pay_for_it_again_but_not_move_to_business() -> None:
    client, repo = world(balance=ON_PRO)
    assert client.post(f"{URL}/subscription-checkout", json={"plan_id": "sales_assistant", "interval": "monthly"}, headers=auth("a_owner")).status_code == 200
    assert client.post(f"{URL}/subscribe", json={"plan_id": "sales_assistant", "interval": "monthly", "checkout_ref": "pm_fake_ok"}, headers=auth("a_owner")).status_code == 200
    assert [c[0] for c in repo.calls] == ["subscribe"]
    assert client.post(f"{URL}/change-quote", json={"plan_id": "sales_lead_finder", "interval": "monthly"}, headers=auth("a_owner")).json()["error"]["code"] == "plan_not_offered"
    assert client.post(f"{URL}/change-quote", json={"plan_id": "payg", "interval": "monthly"}, headers=auth("a_owner")).status_code == 200, "moving to pay per use stays open"


def test_a_checkout_the_provider_ties_to_a_plan_is_still_honoured() -> None:
    """Started before the switch: step 1 would now refuse it, so a valid signature can only be an earlier one, and the money is not left without its plan."""
    import hashlib
    import hmac

    client, repo = world(razorpay())
    ref = "sub_XYZ789.pay_ABC123." + hmac.new(b"key-secret-not-real", b"pay_ABC123|sub_XYZ789", hashlib.sha256).hexdigest()
    got = client.post(f"{URL}/subscribe", json={"plan_id": "sales_assistant", "interval": "monthly", "checkout_ref": ref}, headers=auth("a_owner"))
    assert got.status_code == 200, got.text
    assert [c[0] for c in repo.calls] == ["subscribe"]
