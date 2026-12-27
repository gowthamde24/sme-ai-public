"""Portal e-mails end to end, through the real app and the real database (28 Dec 2026; part 3 of the connect checks, release A).

With JOBS on, as in production, and the inbound mail address set up (LEAD_INBOUND_DOMAIN, LEAD_INBOUND_SECRET): the Portal e-mails card connects only with the tick and stores who, when and
lead-tick-portal-1; a JustDial lead mail forwarded to the shown address (the global inbound route a mail worker calls, with the shared secret) becomes ONE lead with its name and number; the same
mail again (same Message-ID) adds nothing; a portal lead is never taken as consent (ask first); a mail that is no portal lead creates no lead; a wrong secret, an unknown address and a replaced
address are refused. Made-up people, +00 numbers."""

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
from pydantic import SecretStr

TAG = "email_forward"
DOMAIN = "leads.example.test"
SECRET = "synthetic-inbound-secret-for-the-integration-tests"   # not a secret


@pytest.fixture(scope="module")
def shop(stack: Stack, signup: Any) -> Iterator[Shop]:
    with shop_for(stack, signup, "portal", lead_inbound_domain=DOMAIN, lead_inbound_secret=SecretStr(SECRET)) as s:
        yield s


def justdial(to: str, name: str, phone: str, message_id: str) -> dict[str, str]:
    return {"from": "noreply@justdial.com", "to": to, "subject": "JD Lead", "message_id": message_id, "text": f"Name\n{name}\nMobile\n{phone}\nLooking for: silk sarees\nArea: Guntur\n"}


def send(shop: Shop, mail: dict[str, str], secret: str = SECRET) -> Any:
    return shop.client.post("/v1/lead-intake/mail", json=mail, headers={"X-Inbound-Secret": secret})


def test_without_the_tick_nothing_is_connected(shop: Shop) -> None:
    connect_needs_the_tick(shop, TAG)


@pytest.fixture(scope="module")
def address(shop: Shop) -> str:
    connected = connect_with_the_tick(shop, TAG, "lead-tick-portal-1")
    mail = str(connected["connect"]["fields"][0]["value"])
    assert mail.startswith("leads+") and mail.endswith(f"@{DOMAIN}"), mail
    return mail


def test_with_the_tick_it_connects_and_stores_who_when_and_the_portal_sentence(shop: Shop, address: str) -> None:
    assert "@" in address


def test_one_lead_from_a_justdial_mail_and_the_same_mail_again_adds_nothing(shop: Shop, address: str) -> None:
    phone, message_id = plus00(), f"<{uuid.uuid4().hex}@justdial.test>"
    before = len(shop.arrivals(None))
    r = send(shop, justdial(address, "Meena Kumari", phone, message_id))
    assert r.status_code == 202 and r.json()["status"] == "received", r.text
    arrived = shop.arrivals(None)[before:]
    assert len(arrived) == 1, arrived
    assert "[removed]" not in (arrived[0]["message"] or "")
    (lead,) = shop.rest("leads", {"select": "id,contact:contacts(full_name,phone)", "id": f"eq.{arrived[0]['lead_id']}"})
    assert lead["contact"]["full_name"] == "Meena Kumari"
    assert lead["contact"]["phone"].replace(" ", "").endswith(phone[-7:])
    assert send(shop, justdial(address, "Meena Kumari", phone, message_id)).status_code == 202
    assert len(shop.arrivals(None)) == before + 1, "the same mail is stored once"
    shop.asks_first(arrived[0]["lead_id"])


def test_a_mail_that_is_no_portal_lead_creates_no_lead(shop: Shop, address: str) -> None:
    before = len(shop.arrivals(None))
    r = send(shop, {"from": "friend@example.test", "to": address, "subject": "Lunch?", "text": "See you at one.", "message_id": f"<{uuid.uuid4().hex}@example.test>"})
    assert r.status_code == 202 and r.json()["status"] == "unrecognised", r.text
    assert len(shop.arrivals(None)) == before


def test_a_wrong_secret_an_unknown_or_a_replaced_address_is_refused(shop: Shop, address: str) -> None:
    mail = justdial(address, "Meena Kumari", plus00(), f"<{uuid.uuid4().hex}@justdial.test>")
    assert send(shop, mail, secret="not-the-secret").status_code == 401
    unknown = f"leads+{secrets.token_hex(12)}@{DOMAIN}"
    assert send(shop, {**mail, "to": unknown}).status_code == 404
    r = shop.api("POST", f"/lead-sources/cards/{TAG}/rotate")
    assert r.status_code == 200, r.text
    new = str(r.json()["connect"]["fields"][0]["value"])
    assert new != address
    before = len(shop.arrivals(None))
    assert send(shop, mail).status_code == 404, "the old address stops at once"
    assert len(shop.arrivals(None)) == before
    assert send(shop, {**mail, "to": new}).status_code == 202
    assert len(shop.arrivals(None)) == before + 1
