"""Google Ads leads end to end, through the real app and the real database (28 Dec 2026; part 1 of the connect checks, release A).

With JOBS on and LEAD_FORM_TEMPLATES absent, as in production: the Google Ads card connects only with the tick and stores who, when and the card's own sentence word; a lead posted to the
address in Google's documented form (developers.google.com/google-ads/webhook/docs/implementation: int64 ids may come as strings, no consent field of Google's own) becomes ONE lead with its name,
number and city; Google's retry of the same lead_id adds nothing; Google's test lead is marked; no campaign is claimed and no "[removed]" appears (the ids get own fields with migration
20261231998862, release B); no answer of the form is taken as consent (ask first); a wrong or replaced address is refused. Made-up people, +00 numbers.

Run with the rest of the suite (`make test-integration`); a scheduler account receives the posts, as in production (SCHEDULER_EMAIL)."""

from __future__ import annotations

import secrets
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest import mock

import httpx
import operator_sql
import pytest
from app.config import Settings
from app.hardening import ratelimit
from app.lead_sources import form_templates
from app.main import create_app
from conftest import TEST_SUPPRESSION_KEY, Stack, User, bearer
from fastapi.testclient import TestClient
from pydantic import SecretStr

BASE = "http://testserver"
WORDING = "Yes, I agree to be called and messaged on WhatsApp by this shop about my enquiry"   # a consent question of the shop's own words that mention a call (phone and WhatsApp); NOT our hosted form's sentence


@dataclass
class Shop:
    client: TestClient
    stack: Stack
    owner: User
    tenant: str

    def api(self, method: str, path: str, **kw: Any) -> httpx.Response:
        r: httpx.Response = self.client.request(method, f"/v1/tenants/{self.tenant}{path}", headers=bearer(self.owner), **kw)
        return r

    def rest(self, table: str, params: dict[str, str]) -> list[dict[str, Any]]:
        r = httpx.get(f"{self.stack.rest}/{table}", headers=self.stack.headers(self.owner.token), params={"tenant_id": f"eq.{self.tenant}", **params}, timeout=15)
        assert r.status_code == 200, (table, r.text)
        return r.json()  # type: ignore[no-any-return]

    def card(self, kind: str) -> dict[str, Any]:
        r = self.api("GET", "/lead-sources/cards")
        assert r.status_code == 200, r.text
        return next(c for c in r.json()["items"] if c["kind"] == kind)

    def address(self, connected: dict[str, Any]) -> str:
        url = str(connected["connect"]["fields"][0]["value"])
        assert url.startswith(f"{BASE}/v1/lead-intake/"), url
        return url[len(BASE):]

    def arrivals(self) -> list[dict[str, Any]]:
        return self.rest("lead_arrivals", {"select": "lead_id,message,source_tag,kind", "source_tag": "eq.google_ads", "order": "received_at.asc"})


@pytest.fixture(scope="module")
def shop(stack: Stack, signup: Any) -> Iterator[Shop]:
    scheduler = signup("gads-scheduler", mfa=False)
    operator_sql.sql(f"select app.operator_register_scheduler('{scheduler.email}')")
    settings = Settings(  # type: ignore[call-arg]
        _env_file=None,
        api_env="development",
        supabase_url=stack.url,
        supabase_anon_key=stack.anon_key,
        suppression_hmac_key=SecretStr(TEST_SUPPRESSION_KEY),
        jobs="on",   # as in production; LEAD_FORM_TEMPLATES stays absent (off) until release B
        public_base_url=BASE,
        scheduler_email=scheduler.email,
        scheduler_password=SecretStr(scheduler.password),
    )
    roomy = tuple(replace(rule, limit=100_000) for rule in ratelimit.ACCOUNT_RULES)   # as conftest's client: these are tests, not people
    owner = signup("gads-owner")
    try:
        with mock.patch.object(ratelimit, "ACCOUNT_RULES", roomy), TestClient(create_app(settings), headers={"x-request-id": "integration-test-gads"}) as client:
            created = client.post("/v1/tenants", json={"name": "Ravi's Silks", "slug": f"gads-{uuid.uuid4().hex[:10]}"}, headers=bearer(owner))
            assert created.status_code == 200, created.text
            yield Shop(client, stack, owner, created.json()["id"])
    finally:
        operator_sql.sql(f"select app.operator_remove_scheduler('{scheduler.email}')")


def google_lead(lead_id: str, phone: str, **more: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "lead_id": lead_id,
        "api_version": "1.0",
        "form_id": "40000000000",
        "campaign_id": "12345678901",   # int64: a JSON string in Google's JSON
        "google_key": "any-word",
        "is_test": False,
        "user_column_data": [
            {"column_id": "FULL_NAME", "string_value": "Lakshmi Devi"},
            {"column_id": "PHONE_NUMBER", "string_value": phone},
            {"column_id": "CITY", "string_value": "Guntur"},
        ],
    }
    body.update(more)
    return body


def submitted() -> str:
    """Google's lead_submit_time: an hour ago (a consent time must be recent and not in the future)."""
    return (datetime.now(UTC) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")


def plus00() -> str:
    return "+0098" + "".join(secrets.choice("0123456789") for _ in range(7))


def consent_of(shop: Shop, lead_id: str) -> dict[str, Any]:
    r = shop.api("GET", f"/leads/{lead_id}/consent")
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


# ---------------------------------------------------------------------------------------------- the card
def test_without_the_tick_nothing_is_connected(shop: Shop) -> None:
    r = shop.api("POST", "/lead-sources/cards/google_ads/connect", json={})
    assert r.status_code == 422 and r.json()["error"]["code"] == "consent_required", r.text
    r = shop.api("POST", "/lead-sources/cards/google_ads/connect", json={"consent_confirmed": False})
    assert r.status_code == 422 and r.json()["error"]["code"] == "consent_required", r.text
    assert shop.card("google_ads")["state"] not in ("connected", "waiting")
    assert not shop.rest("lead_sources", {"select": "id", "kind": "eq.google_ads"}), "no source was made"


@pytest.fixture(scope="module")
def address(shop: Shop) -> str:
    r = shop.api("POST", "/lead-sources/cards/google_ads/connect", json={"consent_confirmed": True})   # exactly what the web sends
    assert r.status_code == 200, r.text
    return shop.address(r.json())


def test_with_the_tick_it_connects_and_stores_who_when_and_the_google_sentence(shop: Shop, address: str) -> None:
    assert shop.card("google_ads")["state"] in ("connected", "waiting"), "connected; 'waiting' until its first lead"
    (source,) = shop.rest("lead_sources", {"select": "consent_confirmed_by,consent_confirmed_at,consent_text_version", "kind": "eq.google_ads"})
    assert source["consent_confirmed_by"] == str(shop.owner.id)
    assert source["consent_confirmed_at"] is not None
    assert source["consent_text_version"] == "lead-tick-google-1"


# ---------------------------------------------------------------------------------------------- a lead from Google
def test_one_lead_with_its_name_number_and_city_and_googles_retry_adds_nothing(shop: Shop, address: str) -> None:
    phone, lead_id = plus00(), f"gads-{uuid.uuid4().hex}"
    before = len(shop.arrivals())
    r = shop.client.post(address, json=google_lead(lead_id, phone, adgroup_id="555"))
    assert r.status_code == 202, r.text
    arrived = shop.arrivals()[before:]
    assert len(arrived) == 1, arrived
    message = arrived[0]["message"] or ""
    assert "[removed]" not in message, "a cleaned-away id must never reach the shop's screen"
    assert "campaign" not in message.lower() and "12345678901" not in message, "no campaign claim before release B"
    assert "Guntur" in message, arrived[0]
    (lead,) = shop.rest("leads", {"select": "id,contact:contacts(full_name,phone)", "id": f"eq.{arrived[0]['lead_id']}"})
    assert lead["contact"]["full_name"] == "Lakshmi Devi"
    assert lead["contact"]["phone"].replace(" ", "").endswith(phone[-7:])
    # Google may deliver a lead more than once; it says to de-duplicate on lead_id
    again = shop.client.post(address, json=google_lead(lead_id, phone, adgroup_id="555"))
    assert again.status_code == 202, again.text
    assert len(shop.arrivals()) == before + 1, "the same lead_id is stored once"
    assert len(shop.rest("leads", {"select": "id", "id": f"eq.{arrived[0]['lead_id']}"})) == 1


def test_a_lead_without_any_consent_answer_is_never_callable(shop: Shop, address: str) -> None:
    before = len(shop.arrivals())
    assert shop.client.post(address, json=google_lead(f"gads-{uuid.uuid4().hex}", plus00())).status_code == 202
    lead = shop.arrivals()[before]["lead_id"]
    got = consent_of(shop, lead)
    assert got["phone"] != "granted" and got["whatsapp"] != "granted" and got["words"] is None, got


def test_a_yes_with_wording_and_time_is_not_taken_as_consent_yet(shop: Shop, address: str) -> None:
    """Release A: the database does not store a Google consent (app.web_consent_apply takes website forms only); the lead is ask-first and nothing claims otherwise."""
    before = len(shop.arrivals())
    body = google_lead(f"gads-{uuid.uuid4().hex}", plus00(), lead_submit_time=submitted())
    body["user_column_data"].append({"column_id": "CONSENT_1", "column_name": WORDING, "string_value": "Yes"})
    assert shop.client.post(address, json=body).status_code == 202
    lead = shop.arrivals()[before]["lead_id"]
    got = consent_of(shop, lead)
    assert got["phone"] != "granted" and got["whatsapp"] != "granted" and got["words"] is None and got["via"] is None, got
    assert not shop.rest("lead_consent_evidence", {"select": "id", "lead_id": f"eq.{lead}"}), "no evidence row claims an agreement"


@pytest.mark.parametrize("variant", ["no time", "no wording", "answered no"])
def test_a_yes_without_its_evidence_grants_nothing(shop: Shop, address: str, variant: str) -> None:
    before = len(shop.arrivals())
    column: dict[str, Any] = {"column_id": "CONSENT_1", "column_name": WORDING, "string_value": "Yes"}
    extra: dict[str, Any] = {"lead_submit_time": submitted()}
    if variant == "no time":
        extra = {}
    elif variant == "no wording":
        column.pop("column_name")   # Google: column_name is deprecated and may not be populated
    else:
        column["string_value"] = "No"
    body = google_lead(f"gads-{uuid.uuid4().hex}", plus00(), **extra)
    body["user_column_data"].append(column)
    assert shop.client.post(address, json=body).status_code == 202
    lead = shop.arrivals()[before]["lead_id"]
    got = consent_of(shop, lead)
    assert got["phone"] != "granted" and got["whatsapp"] != "granted" and got["words"] is None, (variant, got)


def test_googles_test_lead_arrives_marked_as_a_test(shop: Shop, address: str) -> None:
    before = len(shop.arrivals())
    assert shop.client.post(address, json=google_lead(f"gads-{uuid.uuid4().hex}", plus00(), is_test=True)).status_code == 202
    assert form_templates.GOOGLE_TEST_NOTE in (shop.arrivals()[before]["message"] or "")


# ---------------------------------------------------------------------------------------------- wrong and old addresses
def test_a_wrong_or_replaced_address_is_refused(shop: Shop, address: str) -> None:
    wrong = "/v1/lead-intake/" + secrets.token_hex(12)
    assert shop.client.post(wrong, json=google_lead(f"gads-{uuid.uuid4().hex}", plus00())).status_code == 404
    r = shop.api("POST", "/lead-sources/cards/google_ads/rotate")
    assert r.status_code == 200, r.text
    new = shop.address(r.json())
    assert new != address
    before = len(shop.arrivals())
    assert shop.client.post(address, json=google_lead(f"gads-{uuid.uuid4().hex}", plus00())).status_code == 404, "the old address stops at once"
    assert len(shop.arrivals()) == before
    assert shop.client.post(new, json=google_lead(f"gads-{uuid.uuid4().hex}", plus00())).status_code == 202
    assert len(shop.arrivals()) == before + 1
