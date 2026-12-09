# ruff: noqa: E501
"""Pay per use (9 Dec 2026): the default plan has no monthly fee. The plan reads "No monthly fee", the number rent is stated, and an order for the monthly fee is refused (a provider cannot take a Rs 0 order).
The database half is pgTAP 361."""

from __future__ import annotations

import copy
from typing import Any

from app.billing.fake import FakeBillingProvider
from app.pricing.service import PricingService, catalogue_out
from tests.fakes import TENANT_A, auth, make_client
from tests.test_pricing_v2_api import CATALOGUE
from tests.test_pricing_v2_payments import URL, PayRepo


def free_catalogue() -> dict[str, Any]:
    doc: dict[str, Any] = dict(copy.deepcopy(CATALOGUE))
    for p in doc["plans"]:
        if p["id"] == "payg":
            p.update(name="Pay per use", monthly_paise=0)
    doc["extra_number_paise"] = 49900
    return doc


def test_the_default_plan_reads_as_no_monthly_fee() -> None:
    plans = {p.id: p for p in catalogue_out(free_catalogue()).plans}
    payg = plans["payg"]
    assert payg.name == "Pay per use" and payg.monthly_text == "No monthly fee" and payg.monthly_paise == 0
    assert payg.lines[0] == "No monthly fee: pay only for talk time"
    assert "A business number is ₹499 a month, taken from your credits" in payg.lines and "₹5 a minute for calls" in payg.lines
    assert plans["sales_assistant"].monthly_text == "₹1,999 a month" and "1 business number included, ₹499 a month for each extra one" in plans["sales_assistant"].lines   # the bundles read as before


class FreeRepo(PayRepo):
    def catalogue(self, token: str) -> dict[str, Any]:
        return free_catalogue()


def test_an_order_for_a_monthly_fee_that_does_not_exist_is_refused() -> None:
    repo = FreeRepo()
    client, _ = make_client(pricing=PricingService(repo, FakeBillingProvider()))
    r = client.post(f"{URL}/orders", json={"purpose": "payg_fee"}, headers=auth("a_owner"))
    assert r.status_code == 422 and repo.orders == {}
    ok = client.post(f"{URL}/orders", json={"purpose": "topup", "amount_paise": 100000}, headers=auth("a_owner"))
    assert ok.status_code == 200 and TENANT_A.id is not None   # a top-up (the way a pay-per-use business pays) is not affected
