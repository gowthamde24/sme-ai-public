"""Google Ads leads end to end, through the real app and the real database (28 Dec 2026; part 1 of the connect checks, release A).

With JOBS on and LEAD_FORM_TEMPLATES absent, as in production: the Google Ads card connects only with the tick and stores who, when and the card's own sentence word; a lead posted to the
address in Google's documented form (developers.google.com/google-ads/webhook/docs/implementation: int64 ids may come as strings, no consent field of Google's own) becomes ONE lead with its name,
number and city; Google's retry of the same lead_id adds nothing; Google's test lead is marked; no campaign is claimed and no "[removed]" appears (the ids get own fields with migration
20261231998862, release B); no answer of the form is taken as consent (ask first); a wrong or replaced address is refused. Made-up people, +00 numbers."""

from __future__ import annotations

import secrets
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from app.lead_sources import form_templates
from conftest import Stack
from connect_support import (
    Shop,
    connect_needs_the_tick,
    connect_with_the_tick,
    plus00,
    shop_for,
)

TAG = "google_ads"
WORDING = "Yes, I agree to be called and messaged on WhatsApp by this shop about my enquiry"   # the shop's own question, words that mention a call; NOT our hosted form's sentence


@pytest.fixture(scope="module")
def shop(stack: Stack, signup: Any) -> Iterator[Shop]:
    with shop_for(stack, signup, "gads") as s:
        yield s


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
    """Google's lead_submit_time: an hour ago."""
    return (datetime.now(UTC) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")


def post(shop: Shop, address: str, body: dict[str, Any]) -> dict[str, Any]:
    """One post; returns the one arrival it made."""
    before = len(shop.arrivals(TAG))
    r = shop.client.post(address, json=body)
    assert r.status_code == 202, r.text
    arrived = shop.arrivals(TAG)[before:]
    assert len(arrived) == 1, arrived
    return arrived[0]


def test_without_the_tick_nothing_is_connected(shop: Shop) -> None:
    connect_needs_the_tick(shop, TAG)


@pytest.fixture(scope="module")
def address(shop: Shop) -> str:
    return shop.address(connect_with_the_tick(shop, TAG, "lead-tick-google-1"))


def test_with_the_tick_it_connects_and_stores_who_when_and_the_google_sentence(shop: Shop, address: str) -> None:
    assert address.startswith("/v1/lead-intake/")


def test_one_lead_with_its_name_number_and_city_and_googles_retry_adds_nothing(shop: Shop, address: str) -> None:
    phone, lead_id = plus00(), f"gads-{uuid.uuid4().hex}"
    arrived = post(shop, address, google_lead(lead_id, phone, adgroup_id="555"))
    message = arrived["message"] or ""
    assert "[removed]" not in message, "a cleaned-away id must never reach the shop's screen"
    assert "campaign" not in message.lower() and "12345678901" not in message, "no campaign claim before release B"
    assert "Guntur" in message, arrived
    (lead,) = shop.rest("leads", {"select": "id,contact:contacts(full_name,phone)", "id": f"eq.{arrived['lead_id']}"})
    assert lead["contact"]["full_name"] == "Lakshmi Devi"
    assert lead["contact"]["phone"].replace(" ", "").endswith(phone[-7:])
    # Google may deliver a lead more than once; it says to de-duplicate on lead_id
    before = len(shop.arrivals(TAG))
    assert shop.client.post(address, json=google_lead(lead_id, phone, adgroup_id="555")).status_code == 202
    assert len(shop.arrivals(TAG)) == before, "the same lead_id is stored once"


def test_a_lead_without_any_consent_answer_is_never_callable(shop: Shop, address: str) -> None:
    shop.asks_first(post(shop, address, google_lead(f"gads-{uuid.uuid4().hex}", plus00()))["lead_id"])


@pytest.mark.parametrize("variant", ["yes with wording and time", "no time", "no wording", "answered no"])
def test_no_answer_of_the_form_is_taken_as_consent_yet(shop: Shop, address: str, variant: str) -> None:
    """Release A: the database stores no Google consent (app.web_consent_apply takes website forms only) and the reader is off: every Google lead is ask-first."""
    column: dict[str, Any] = {"column_id": "CONSENT_1", "column_name": WORDING, "string_value": "Yes"}
    extra: dict[str, Any] = {"lead_submit_time": submitted()}
    if variant == "no time":
        extra = {}
    elif variant == "no wording":
        column.pop("column_name")   # Google: column_name is deprecated and may not be populated
    elif variant == "answered no":
        column["string_value"] = "No"
    body = google_lead(f"gads-{uuid.uuid4().hex}", plus00(), **extra)
    body["user_column_data"].append(column)
    shop.asks_first(post(shop, address, body)["lead_id"])


def test_googles_test_lead_arrives_marked_as_a_test(shop: Shop, address: str) -> None:
    arrived = post(shop, address, google_lead(f"gads-{uuid.uuid4().hex}", plus00(), is_test=True))
    assert form_templates.GOOGLE_TEST_NOTE in (arrived["message"] or "")


def test_a_wrong_or_replaced_address_is_refused(shop: Shop, address: str) -> None:
    wrong = "/v1/lead-intake/" + secrets.token_hex(12)
    assert shop.client.post(wrong, json=google_lead(f"gads-{uuid.uuid4().hex}", plus00())).status_code == 404
    r = shop.api("POST", f"/lead-sources/cards/{TAG}/rotate")
    assert r.status_code == 200, r.text
    new = shop.address(r.json())
    assert new != address
    before = len(shop.arrivals(TAG))
    assert shop.client.post(address, json=google_lead(f"gads-{uuid.uuid4().hex}", plus00())).status_code == 404, "the old address stops at once"
    assert len(shop.arrivals(TAG)) == before
    post(shop, new, google_lead(f"gads-{uuid.uuid4().hex}", plus00()))
