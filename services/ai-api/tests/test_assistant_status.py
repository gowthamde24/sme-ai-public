"""My assistant: the state and the lists made from the database's facts, the Owner's Go live / Pause, the closed refusal. A fake repository; the database rules are pgTAP 192."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.assistant_status.service import (
    AssistantStatusService,
    HeldBySupportError,
    NotReadyError,
    status_of,
)
from app.tenancy.repository import Forbidden
from tests.fakes import TENANT_A, auth, make_client

URL = f"/v1/tenants/{TENANT_A.id}/assistant"


class FakeRepo:
    def __init__(self, **facts: Any) -> None:
        self.f = {"live": False, "ever_changed": False, "business_name_ok": True, "phone_number_ok": True, "voice_saved": False, "rules_saved": False, **facts}
        self.calls: list[str] = []

    def facts(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self.calls.append("facts")
        return dict(self.f)

    def go_live(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self.calls.append("go_live")
        if not (self.f["business_name_ok"] and self.f["phone_number_ok"]):
            raise NotReadyError("SM991")
        self.f.update(live=True, ever_changed=True)
        return dict(self.f)

    def pause(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self.calls.append("pause")
        self.f.update(live=False, ever_changed=True)
        return dict(self.f)

    def knows(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self.calls.append("knows")
        return {"price_rows": 0, "catalogue_items": 3, "faq_answers": 0, "notes_lines": 2, "has_hours": True, **self.f.get("knows", {})}

    def fact_pack(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self.calls.append("fact_pack")
        pack = self.f.get("pack", {})
        if isinstance(pack, Exception):
            raise pack
        return dict(pack)


def world(**facts: Any) -> tuple[Any, FakeRepo]:
    repo = FakeRepo(**facts)
    client, _ = make_client(assistant_status=AssistantStatusService(repo))
    return client, repo


def test_the_state_is_made_from_the_facts() -> None:
    assert status_of({"business_name_ok": True, "phone_number_ok": True}).state == "not_live"
    assert status_of({"business_name_ok": True, "phone_number_ok": True, "voice_saved": True}).state == "in_training"
    assert status_of({"business_name_ok": True, "phone_number_ok": True, "rules_saved": True}).state == "in_training"
    live = status_of({"live": True, "business_name_ok": True, "phone_number_ok": True})
    assert live.state == "live" and live.can_go_live and live.missing == [] and live.using_defaults == ["voice", "rules"]
    lost = status_of({"live": True, "business_name_ok": True, "phone_number_ok": False})
    assert lost.state == "not_live" and lost.missing == ["phone_number"] and not lost.can_go_live, "a live assistant whose number is gone is not live"
    paused = status_of({"live": False, "ever_changed": True, "business_name_ok": True, "phone_number_ok": True, "voice_saved": True})
    assert paused.state == "paused", "a switch row says the assistant was turned off: paused, whatever was trained"
    assert status_of({"live": False, "ever_changed": False, "business_name_ok": True, "phone_number_ok": True}).state == "not_live"
    nothing = status_of({})
    assert nothing.missing == ["business_name", "phone_number"] and nothing.using_defaults == ["voice", "rules"]


def test_any_member_reads_the_status() -> None:
    client, _ = world(voice_saved=True, phone_number_ok=False)
    for user in ("a_owner", "a_admin", "a_sales", "a_viewer"):
        r = client.get(f"{URL}/status", headers=auth(user))
        assert r.status_code == 200 and r.json() == {"state": "in_training", "can_go_live": False, "missing": ["phone_number"], "using_defaults": ["rules"], "held_by_support": False, "phone_number_state": "none"}
    assert client.get(f"{URL}/status").status_code == 401
    assert client.get(f"{URL}/status", headers=auth("b_owner")).status_code == 404


def test_the_owner_goes_live_and_pauses() -> None:
    client, repo = world()
    r = client.post(f"{URL}/go-live", headers=auth("a_owner"))
    assert r.status_code == 200 and r.json()["state"] == "live"
    assert client.post(f"{URL}/pause", headers=auth("a_owner")).json()["state"] == "paused", "switched off by the Owner: paused, not 'never started' (28 Nov 2026)"
    assert repo.calls == ["go_live", "pause"]


def test_only_the_owner_changes_it() -> None:
    client, repo = world()
    for user in ("a_admin", "a_sales", "a_viewer"):
        assert client.post(f"{URL}/go-live", headers=auth(user)).status_code == 403
        assert client.post(f"{URL}/pause", headers=auth(user)).status_code == 403
    assert repo.calls == []


def test_going_live_without_a_name_or_a_number_is_a_closed_409_that_says_what_is_missing() -> None:
    client, _ = world(business_name_ok=False, phone_number_ok=False)
    r = client.post(f"{URL}/go-live", headers=auth("a_owner"))
    assert r.status_code == 409 and r.json()["error"]["code"] == "assistant_not_ready" and r.json()["error"]["missing"] == ["business_name", "phone_number"]


def test_support_holding_the_assistant_shows_and_refuses_going_live() -> None:
    class Held(FakeRepo):
        def go_live(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
            raise HeldBySupportError("SM992")

    repo = Held(staff_hold=True, ever_changed=True)
    client, _ = make_client(assistant_status=AssistantStatusService(repo))
    assert client.get(f"{URL}/status", headers=auth("a_owner")).json()["held_by_support"] is True
    r = client.post(f"{URL}/go-live", headers=auth("a_owner"))
    assert r.status_code == 409 and r.json()["error"]["code"] == "held_by_support" and "support" in r.json()["error"]["message"]


def test_not_available_without_the_service() -> None:
    client, _ = make_client()
    assert client.get(f"{URL}/status", headers=auth("a_owner")).json()["error"]["code"] == "assistant_status_unavailable"
    _ = pytest


def test_the_readiness_line_says_what_the_phone_assistant_can_answer_with_and_the_first_thing_to_add() -> None:
    """28 Nov 2026: before a real call the owner sees whether the phone assistant will answer prices or only deflect."""
    client, _ = world()
    r = client.get(f"{URL}/phone-knows", headers=auth("a_viewer"))
    assert r.status_code == 200 and r.json() == {"price_rows": 0, "catalogue_items": 3, "faq_answers": 0, "notes_lines": 2, "has_hours": True, "missing": ["price_list"], "ready": False, "message": "Add your prices so the assistant can answer them: a price on each item, or a price list.", "list_items": 0}
    client2, repo2 = world(knows={"price_rows": 12, "faq_answers": 4})
    done = client2.get(f"{URL}/phone-knows", headers=auth("a_owner")).json()
    assert done["ready"] is True and done["missing"] == [] and done["message"] is None
    empty, _ = world(knows={"price_rows": 0, "catalogue_items": 0, "faq_answers": 0, "notes_lines": 0, "has_hours": False})
    assert empty.get(f"{URL}/phone-knows", headers=auth("a_owner")).json()["missing"] == ["price_list", "catalogue", "answers"]


def test_priced_items_already_tell_what_you_sell() -> None:
    """19 Dec 2026 (C2's finding on Stack19 practice: 2 price rows, 0 catalogue items, the page said "Add what you sell"): the catalogue is missing only when there are no prices either."""
    from app.assistant_status.service import knows_of
    prices_only = knows_of({"price_rows": 2, "catalogue_items": 0, "faq_answers": 1, "notes_lines": 0})
    assert prices_only.missing == [] and prices_only.ready is True
    catalogue_only = knows_of({"price_rows": 0, "catalogue_items": 3, "faq_answers": 1, "notes_lines": 0})
    assert catalogue_only.missing == ["price_list"] and catalogue_only.ready is False
    nothing = knows_of({"price_rows": 0, "catalogue_items": 0, "faq_answers": 0, "notes_lines": 0})
    assert nothing.missing == ["price_list", "catalogue", "answers"]


NAMES = {"list_names": [{"list": "Sarees", "total": 19, "names": [f"Saree {n}" for n in range(19)]}]}


@pytest.mark.parametrize(("pack", "catalogue", "said"), [(NAMES, 0, 19), ({}, 3, 0), (NAMES, 3, 19), ({}, 0, 0), ({"items": [{"name": "Kanchi", "category": "Silk"}]}, 0, 1)],
                         ids=["only lists", "only catalogue", "both", "neither", "a database from before the names"])
def test_the_items_of_the_owners_lists_are_counted_as_a_call_gets_them(pack: dict[str, Any], catalogue: int, said: int) -> None:
    """24 Dec 2026: a shop with its items in its own lists was told "0 items"."""
    client, _ = world(knows={"price_rows": 2, "catalogue_items": catalogue}, pack=pack)
    got = client.get(f"{URL}/phone-knows", headers=auth("a_owner")).json()
    assert (got["list_items"], got["catalogue_items"], got["price_rows"]) == (said, catalogue, 2)


def test_a_pack_that_cannot_be_read_is_not_known_and_the_rest_is_still_said() -> None:
    for refused in (Forbidden("no"), RuntimeError("down")):
        client, _ = world(pack=refused)
        r = client.get(f"{URL}/phone-knows", headers=auth("a_viewer"))
        assert r.status_code == 200 and r.json()["list_items"] is None and r.json()["catalogue_items"] == 3


def test_items_in_the_lists_already_tell_what_you_sell() -> None:
    from app.assistant_status.service import knows_of
    raw = {"price_rows": 0, "catalogue_items": 0, "faq_answers": 1}
    assert knows_of(raw, 4).missing == ["price_list"]
    assert knows_of(raw, None).missing == ["price_list", "catalogue"]
