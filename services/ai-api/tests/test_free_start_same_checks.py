"""POST /billing/free-start went to the money function as the billing server account with NO phone, skipping every sign-up check: any Owner could take the full free start (16 Dec 2026, launch blocker found by C2). It is now the sign-up's own claim (`signup_trial_claim`) with the Owner's own token."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from typing import Any, cast

import httpx

from app.pricing.service import PostgrestPricingRepository, PricingService
from tests.fakes import TENANT_A, auth, make_client
from tests.test_pricing_v2_api import FakeRepo

TENANT = uuid.UUID("11111111-1111-4111-8111-111111111111")
URL = f"/v1/tenants/{TENANT_A.id}/billing/free-start"


def client_for(fake: FakeRepo) -> Any:
    client, _ = make_client(pricing=PricingService(cast(Any, fake)))
    return client


def test_the_free_start_calls_the_sign_up_claim_with_the_owners_own_token_and_never_the_money_function() -> None:
    seen: list[tuple[str, str, dict[str, Any]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path.rsplit("/", 1)[1], request.headers["authorization"], json.loads(request.content)))
        return httpx.Response(200, content=json.dumps({"granted": False, "reason": "phone_not_verified", "balance_paise": None}).encode(), headers={"content-type": "application/json"})

    client = httpx.Client(transport=httpx.MockTransport(handler), base_url="http://db.test/rest/v1")
    repo = PostgrestPricingRepository("http://db.test/rest/v1", "anon", client=client, server_token=lambda: "SERVER-TOKEN")
    got = repo.free_start("user-token", TENANT)
    assert got["reason"] == "phone_not_verified"
    assert seen == [("signup_trial_claim", "Bearer user-token", {"p_tenant_id": str(TENANT), "p_ip_hash": None})], "the caller's token, the sign-up claim, and the server account is never used"
    assert all(name != "pricing_free_start_grant" for name, _, _ in seen)


def test_an_owner_without_a_verified_phone_gets_nothing_while_a_phone_is_required() -> None:
    fake = FakeRepo()
    answers = {"granted": False, "reason": "phone_not_verified", "balance_paise": None}
    fake.free_start = lambda token, tenant_id: answers   # type: ignore[method-assign]
    r = client_for(fake).post(URL, headers=auth("a_owner"))
    assert r.status_code == 200 and r.json()["granted"] is False and r.json()["reason"] == "phone_not_verified" and isinstance(r.json()["balance_paise"], int)


def test_every_refusal_of_the_claim_is_a_plain_answer_and_an_unknown_one_is_a_refusal_too() -> None:
    for reason in ("closed", "email_unconfirmed", "email_blocked", "consent_missing", "email_used", "daily_cap", "rate", "already_granted", "phone_used"):
        fake = FakeRepo()
        fake.free_start = lambda token, tenant_id, reason=reason: {"granted": False, "reason": reason, "balance_paise": 0}   # type: ignore[method-assign,misc]
        r = client_for(fake).post(URL, headers=auth("a_owner"))
        assert r.status_code == 200 and r.json()["granted"] is False and r.json()["reason"] == reason, reason
    fake = FakeRepo()
    fake.free_start = lambda token, tenant_id: {"granted": False, "reason": "something_new", "balance_paise": 0}   # type: ignore[method-assign]
    r = client_for(fake).post(URL, headers=auth("a_owner"))
    assert r.json()["granted"] is False and r.json()["reason"] == "closed", "an answer nobody planned for is a refusal, never a grant"
