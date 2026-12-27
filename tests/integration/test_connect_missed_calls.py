"""Missed calls end to end, through the real app and the real database (28 Dec 2026; part 2 of the connect checks, release A).

With JOBS on, as in production: the Missed calls card connects only with the tick and stores who, when and lead-tick-missed-1; the phone company's missed-call callback (form-encoded, as
Exotel-style providers send it: CallSid, CallFrom, CallTo, Direction) becomes ONE lead with the caller's number; the same call posted again adds nothing; a missed call is never taken as
consent (ask first: the business decides whether and how to contact them); a wrong or replaced address is refused. Made-up numbers (+00)."""

from __future__ import annotations

import secrets
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from conftest import Stack
from connect_support import (
    Shop,
    connect_needs_the_tick,
    connect_with_the_tick,
    plus00,
    shop_for,
)

TAG = "missed_calls"


@pytest.fixture(scope="module")
def shop(stack: Stack, signup: Any) -> Iterator[Shop]:
    with shop_for(stack, signup, "missed") as s:
        yield s


def missed_call(call_id: str, caller: str) -> dict[str, str]:
    return {"CallSid": call_id, "CallFrom": caller, "CallTo": "+00981230000", "Direction": "incoming", "DialCallStatus": "no-answer", "StartTime": "2026-12-28 10:15:00"}


def post(shop: Shop, address: str, form: dict[str, str]) -> dict[str, Any]:
    before = len(shop.arrivals(TAG))
    r = shop.client.post(address, data=form)   # application/x-www-form-urlencoded
    assert r.status_code == 202, r.text
    arrived = shop.arrivals(TAG)[before:]
    assert len(arrived) == 1, arrived
    return arrived[0]


def test_without_the_tick_nothing_is_connected(shop: Shop) -> None:
    connect_needs_the_tick(shop, TAG)


@pytest.fixture(scope="module")
def address(shop: Shop) -> str:
    return shop.address(connect_with_the_tick(shop, TAG, "lead-tick-missed-1"))


def test_with_the_tick_it_connects_and_stores_who_when_and_the_missed_call_sentence(shop: Shop, address: str) -> None:
    assert address.startswith("/v1/lead-intake/")


def test_one_lead_with_the_callers_number_and_the_same_call_again_adds_nothing(shop: Shop, address: str) -> None:
    caller, call_id = plus00(), f"call-{uuid.uuid4().hex}"
    arrived = post(shop, address, missed_call(call_id, caller))
    assert "[removed]" not in (arrived["message"] or "")
    (lead,) = shop.rest("leads", {"select": "id,contact:contacts(phone)", "id": f"eq.{arrived['lead_id']}"})
    assert lead["contact"]["phone"].replace(" ", "").endswith(caller[-7:])
    before = len(shop.arrivals(TAG))
    assert shop.client.post(address, data=missed_call(call_id, caller)).status_code == 202
    assert len(shop.arrivals(TAG)) == before, "the same call is stored once"


def test_a_missed_call_is_never_taken_as_consent(shop: Shop, address: str) -> None:
    shop.asks_first(post(shop, address, missed_call(f"call-{uuid.uuid4().hex}", plus00()))["lead_id"])


def test_a_wrong_or_replaced_address_is_refused(shop: Shop, address: str) -> None:
    wrong = "/v1/lead-intake/" + secrets.token_hex(12)
    assert shop.client.post(wrong, data=missed_call(f"call-{uuid.uuid4().hex}", plus00())).status_code == 404
    r = shop.api("POST", f"/lead-sources/cards/{TAG}/rotate")
    assert r.status_code == 200, r.text
    new = shop.address(r.json())
    assert new != address
    before = len(shop.arrivals(TAG))
    assert shop.client.post(address, data=missed_call(f"call-{uuid.uuid4().hex}", plus00())).status_code == 404, "the old address stops at once"
    assert len(shop.arrivals(TAG)) == before
    post(shop, new, missed_call(f"call-{uuid.uuid4().hex}", plus00()))
