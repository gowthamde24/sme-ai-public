"""Before a payment starts, the buyer's state is known (30 Nov 2026): it decides the tax on an
invoice, and an issued invoice is never changed. A payment already made is never held up."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from app.billing.fake import FakeBillingProvider
from app.credits.service import CreditsService
from app.pricing.service import PricingService
from tests.fakes import TENANT_A, auth, make_client
from tests.test_ca_gstin import FakeProfile
from tests.test_credits_topup import Ledger, razorpay, sign

T = f"/v1/tenants/{TENANT_A.id}/billing"
STARTS = (
    (f"{T}/orders", {"purpose": "topup", "amount_paise": 100_000}),
    (f"{T}/credits/topups", {"amount_rupees": 1000}),
    (f"{T}/subscription-checkout", {"plan_id": "growth", "interval": "monthly"}),
)


def world(profile: FakeProfile) -> tuple[Any, Ledger, list[str]]:
    ledger, asked = Ledger(), []

    def handler(request: Any) -> Any:
        asked.append(request.url.path)
        return httpx.Response(200, json={"id": "order_RZP000001"})

    provider = razorpay(handler)
    pricing = PricingService(ledger, provider)  # type: ignore[arg-type]
    client, _ = make_client(
        pricing=pricing, credits=CreditsService(ledger, pricing),
        billing=SimpleNamespace(provider=provider, apply=lambda *a: None),
        billing_webhook=SimpleNamespace(token=lambda: "hook-token"), mail_sender=None,
        connectors=SimpleNamespace(receiver=SimpleNamespace(token=lambda: "scheduler-token")),
        business_profile=profile,
    )
    return client, ledger, asked


@pytest.mark.parametrize(("path", "body"), STARTS)
def test_without_a_state_nothing_starts_and_the_provider_is_not_asked(
    path: str, body: dict[str, Any]
) -> None:
    client, _, asked = world(FakeProfile())
    answer = client.post(path, headers=auth("a_owner"), json=body)
    assert answer.status_code == 409, answer.text
    assert answer.json()["error"]["code"] == "billing_state_required"
    assert asked == []


@pytest.mark.parametrize("known", ["state", "gstin"])
def test_a_chosen_state_or_a_gstin_is_enough(known: str) -> None:
    profile = FakeProfile()
    if known == "state":
        profile.billing[TENANT_A.id] = {"state_code": "36"}
    else:
        profile.gstin[TENANT_A.id] = "27AAPFU0939F1ZV"
    client, _, asked = world(profile)
    answer = client.post(f"{T}/credits/topups", headers=auth("a_owner"),
                         json={"amount_rupees": 1000})
    assert answer.status_code == 200, answer.text
    assert asked == ["/v1/orders"]


def test_a_payment_already_made_is_confirmed_whatever_the_profile_says() -> None:
    profile = FakeProfile()
    profile.billing[TENANT_A.id] = {"state_code": "36"}
    client, _, _ = world(profile)
    made = client.post(f"{T}/credits/topups", headers=auth("a_owner"), json={"amount_rupees": 1000})
    order = made.json()["order_id"]
    profile.billing.clear()
    answer = client.post(f"{T}/credits/topups/{order}/confirm", headers=auth("a_owner"),
                         json={"payment_id": "pay_1", "signature": sign(order, "pay_1")})
    assert answer.status_code == 200, answer.text


def test_the_fake_provider_follows_the_same_rule() -> None:
    client, _ = make_client(pricing=PricingService(Ledger(), FakeBillingProvider()),  # type: ignore[arg-type]
                            business_profile=FakeProfile())
    answer = client.post(f"{T}/orders", headers=auth("a_owner"),
                         json={"purpose": "topup", "amount_paise": 100_000})
    assert answer.status_code == 409
