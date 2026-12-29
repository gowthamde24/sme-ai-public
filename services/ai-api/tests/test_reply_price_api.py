"""The price of automatic WhatsApp replies (docs/contracts/reply-price.md): the answer for the web and the five notices. A fake repository; the rules are pgTAP 522."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any, cast

import httpx
import pytest

from app.pricing.service import PostgrestPricingRepository, PricingService
from app.tenancy.repository import Forbidden
from app.today.morning import HEADS_UP_OF
from app.today.service import needs_item
from tests.fakes import TENANT_A, TENANT_B, auth, make_client

URL = f"/v1/tenants/{TENANT_A.id}/billing/auto-replies"
DOC = {"enabled": True, "used": 301, "free_limit": 300, "has_paid_number": True, "resets_on": "2027-01-21", "price_paise_per_100": 1500, "charged_paise": 15, "balance_paise": 9985, "low_credits": False}


class FakeRepo:
    def __init__(self, error: Exception | None = None, **doc: Any) -> None:
        self.doc, self.error, self.asked = {**DOC, **doc}, error, []   # type: ignore[var-annotated]

    def auto_replies(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self.asked.append(tenant_id)
        if self.error:
            raise self.error
        return dict(self.doc)


def world(repo: FakeRepo) -> Any:
    return make_client(pricing=PricingService(cast(Any, repo)))[0]


def test_the_answer_has_exactly_the_agreed_fields_in_credits() -> None:
    repo = FakeRepo()
    r = world(repo).get(URL, headers=auth("a_owner"))
    assert r.status_code == 200
    assert r.json() == {"enabled": True, "used": 301, "free_limit": 300, "has_paid_number": True, "resets_on": "2027-01-21", "price_credits_per_100": 15, "charged_credits": 0.15, "wallet_credits": 99.85, "low_credits": False}
    assert repo.asked == [TENANT_A.id]


def test_off_is_an_answer_too() -> None:
    r = world(FakeRepo(enabled=False, used=0, charged_paise=0)).get(URL, headers=auth("a_owner")).json()
    assert r["enabled"] is False and r["used"] == 0 and r["charged_credits"] == 0


@pytest.mark.parametrize("who", ["a_owner", "a_admin", "a_sales", "a_viewer"])
def test_every_member_reads_it(who: str) -> None:
    assert world(FakeRepo()).get(URL, headers=auth(who)).status_code == 200


def test_another_business_never_does() -> None:
    repo = FakeRepo()
    client = world(repo)
    assert client.get(URL, headers=auth("b_owner")).status_code in (403, 404)
    assert client.get(f"/v1/tenants/{TENANT_B.id}/billing/auto-replies", headers=auth("a_owner")).status_code in (403, 404)
    assert client.get(URL).status_code == 401
    assert repo.asked == []


def test_a_refusal_of_the_database_is_not_an_answer() -> None:
    assert world(FakeRepo(error=Forbidden("no"))).get(URL, headers=auth("a_owner")).status_code in (403, 404)


def test_without_billing_v2_it_does_not_exist() -> None:
    assert make_client()[0].get(URL, headers=auth("a_owner")).status_code == 404


def test_the_repository_asks_the_database_for_this_workspace() -> None:
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=DOC)

    repo = PostgrestPricingRepository("http://db", "anon", client=httpx.Client(base_url="http://db", transport=httpx.MockTransport(answer)))
    assert repo.auto_replies("token", TENANT_A.id) == DOC
    assert seen[0].url.path.endswith("/rpc/auto_reply_usage") and str(TENANT_A.id) in seen[0].content.decode()


@pytest.mark.parametrize(
    ("kind", "words"),
    [
        ("reply_free_80", "240 of your 300 free automatic replies"),
        ("reply_free_used", "From now on 100 replies cost 15 credits, taken from your credits. You have 99.85 credits."),
        ("reply_free_used_add_credits", "Add credits, or your customers' messages wait for you."),
        ("reply_credits_low", "99.85 are left. Automatic replies and calls use them."),
        ("reply_credits_empty", "does not answer on WhatsApp by itself"),
        ("reply_paid_from_first", "Automatic WhatsApp replies cost 15 credits per 100, taken from your credits. You have 99.85 credits."),
    ],
)
def test_each_notice_is_one_plain_item_with_its_numbers(kind: str, words: str) -> None:
    item = needs_item({"kind": kind, "id": str(uuid.uuid4()), "customer": "WhatsApp", "city": None, "agent": "followup_desk", "ref": "240|300|15|99.85|2027-01-21", "amount_paise": None, "at": "2026-12-29T10:00:00+00:00",
                       "target": {"type": "billing", "id": str(TENANT_A.id)}})
    assert words in item.summary and "{" not in item.summary
    assert item.ref == "240|300|15|99.85|2027-01-21" and item.target.type == "billing"


def test_the_cards_that_replace_the_low_balance_keep_its_line_on_the_morning_page() -> None:
    assert {k for k, v in HEADS_UP_OF.items() if k.startswith("reply_") and v == "credits_low"} == {"reply_free_used_add_credits", "reply_credits_low", "reply_credits_empty"}
