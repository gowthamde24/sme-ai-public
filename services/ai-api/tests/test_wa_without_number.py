"""WhatsApp customers whose number Meta does not show (22 Dec 2026, migration 20261231998620). Since April 2026 a customer with a WhatsApp username may arrive with `from_user_id` only
(Meta, "Business-scoped user IDs"). Their message used to be dropped. Now it is kept on a lead, by a keyed hash of Meta's id, and nothing can be sent to them from here.
The database side is pgTAP 437_wa_inbound_without_number."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any

import pytest

from app.suppression.keys import PHONE, WA_USER, KeyRing, KeyVersion
from app.whatsapp import webhook
from app.whatsapp.ingest import WhatsAppIngest
from tests.test_whatsapp_units import PNI, Session
from tests.whatsapp_fakes import FakeWhatsAppRepo

RING = KeyRing(KeyVersion(1, b"k" * 32))
BSUID = "IN.13491208655302741918"


def meta(message: dict[str, Any], contact: dict[str, Any] | None = None) -> dict[str, Any]:
    """Meta's documented shape for a customer with a username (no `from`, no `wa_id`)."""
    value: dict[str, Any] = {"messaging_product": "whatsapp", "metadata": {"display_phone_number": "15550000000", "phone_number_id": PNI}, "messages": [message]}
    if contact is not None:
        value["contacts"] = [contact]
    return {"object": "whatsapp_business_account", "entry": [{"id": "100000000000001", "changes": [{"field": "messages", "value": value}]}]}


def no_number(text: str = "Does it come in red?", user_id: str = BSUID, wamid: str = "wamid.u1") -> dict[str, Any]:
    return meta({"from_user_id": user_id, "id": wamid, "timestamp": "1760000000", "type": "text", "text": {"body": text}},
                {"profile": {"name": "Asha", "username": "asha.sarees"}, "user_id": user_id})


def test_a_message_without_a_number_is_read_with_metas_user_id_and_the_profile_name() -> None:
    [event] = webhook.parse(no_number())
    assert isinstance(event, webhook.Inbound)
    assert event.user_id == BSUID and event.sender == "" and event.name == "Asha" and event.text == "Does it come in red?"
    assert "asha.sarees" not in repr(event) and BSUID not in repr(event), "neither the username nor the id is ever printed"


def test_a_message_with_a_number_is_read_as_before_even_when_meta_adds_the_user_id() -> None:
    [event] = webhook.parse(meta({"from": "919876543210", "from_user_id": BSUID, "id": "wamid.p1", "timestamp": "1760000000", "type": "text", "text": {"body": "hi"}},
                                 {"profile": {"name": "Ravi"}, "wa_id": "919876543210", "user_id": BSUID}))
    assert isinstance(event, webhook.Inbound) and event.sender == "919876543210" and event.user_id is None and event.name == "Ravi"


@pytest.mark.parametrize("message", [
    {"id": "wamid.x1", "type": "text", "text": {"body": "x"}},                                   # neither a number nor an id
    {"from_user_id": "13491208655302741918", "id": "wamid.x2", "type": "text", "text": {"body": "x"}},   # no country code: not Meta's id
    {"from_user_id": "IN.abc def", "id": "wamid.x3", "type": "text", "text": {"body": "x"}},
    {"from_user_id": "IN." + "9" * 129, "id": "wamid.x4", "type": "text", "text": {"body": "x"}},
])
def test_anything_that_is_not_metas_id_is_dropped_as_before(message: dict[str, Any]) -> None:
    assert webhook.parse(meta(message)) == []


def test_the_key_is_keyed_and_never_equals_a_phones_key() -> None:
    key = RING.key_for(WA_USER, BSUID)
    assert key is not None and len(key) == 64 and key == RING.key_for(WA_USER, BSUID)
    assert key != RING.key_for(PHONE, "13491208655302741918") and key != RING.key_for(WA_USER, "IN.13491208655302741919")
    assert key != KeyRing(KeyVersion(1, b"x" * 32)).key_for(WA_USER, BSUID), "keyed: another key gives another value"
    assert RING.key_for(WA_USER, "not an id") is None and RING.key_for(WA_USER, None) is None
    assert RING.key_for(WA_USER, "IN.ENT.11815799212886844830") is not None, "a parent id has the same shape"


def test_such_a_message_goes_to_its_own_door_with_the_key_and_never_the_id_or_the_username() -> None:
    repo = FakeWhatsAppRepo()
    result = WhatsAppIngest(repo, Session(), RING).handle(webhook.parse(no_number()))
    assert result.stored == 1
    [(name, args)] = repo.calls
    assert name == "ingest_inbound_user"
    assert args["p_user_hmac"] == RING.key_for(WA_USER, BSUID) and args["p_hmac_version"] == 1 and args["p_profile_name"] == "Asha" and args["p_text"] == "Does it come in red?"
    assert BSUID not in str(args) and "asha.sarees" not in str(args), "the database never sees Meta's id or the username"
    assert "p_from" not in args and "p_phone_hmac" not in args


def test_stop_without_a_number_stops_the_person_the_same_way() -> None:
    repo = FakeWhatsAppRepo()
    result = WhatsAppIngest(repo, Session(), RING).handle(webhook.parse(no_number("STOP", wamid="wamid.u2")))
    assert repo.calls[0][1]["p_optout"] is True and result.optouts == 1


def test_a_duplicate_or_a_closed_gate_is_counted_and_nothing_else_happens() -> None:
    repo = FakeWhatsAppRepo()
    repo.inbound_outcomes = [{"outcome": "duplicate"}, {"outcome": "gate_closed"}]
    ing = WhatsAppIngest(repo, Session(), RING)
    first = ing.handle(webhook.parse(no_number(wamid="wamid.u3")))
    second = ing.handle(webhook.parse(no_number(wamid="wamid.u4")))
    assert first.duplicates == 1 and second.ignored == 1 and second.outcomes == {"gate_closed": 1}
