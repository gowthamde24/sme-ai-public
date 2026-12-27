"""Settings, photos and history of one customer in the chat (27 Dec 2026, migration 20261231998852; docs/contracts/customer-chat-settings.md). What the database decides is pgTAP 496."""

# ruff: noqa: E501

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from typing import Any

import pytest

from app.config import Settings
from app.telephony.call_back_number import NumberKeeper
from app.telephony.inbound_store import InboundStore
from app.timeline.routes import PostgrestTimeline
from tests.catalogue_fakes import FakeStorage
from tests.fakes import TENANT_A, auth, make_client
from tests.test_call_back_number import NUMBER, NumberStore, inbound_plan
from tests.test_dv_browser_voice import arun
from tests.test_ph_call import CALL, TENANT, Call, parts_for
from tests.test_whatsapp_routes import LEAD, T, World

SETTINGS = T + f"/conversations/{LEAD}/settings"
MEDIA = T + f"/conversations/{LEAD}/media"


@pytest.fixture
def w() -> World:
    return World()


# ---- settings
def test_sales_reads_the_settings_and_only_an_owner_or_an_admin_changes_them(w: World) -> None:
    for user in ("a_owner", "a_admin", "a_sales"):
        assert w.call("GET", SETTINGS, user).json()["assistant"] == "usual", user
    assert w.call("GET", SETTINGS, "a_viewer").status_code == 403 and w.call("GET", SETTINGS, "outsider").status_code == 404
    for user in ("a_owner", "a_admin"):
        assert w.call("PATCH", SETTINGS, user, {"assistant": "off"}).status_code == 200, user
    before = len(w.repo.calls)
    for user, status in (("a_sales", 403), ("a_viewer", 403), ("outsider", 404)):
        assert w.call("PATCH", SETTINGS, user, {"assistant": "off"}).status_code == status, user
    assert len(w.repo.calls) == before, "the database is not even asked"
    assert w.call("PATCH", T + "/conversations/nope/settings", "a_owner", {"assistant": "off"}).status_code == 404


@pytest.mark.parametrize("body,asked", [
    ({"assistant": "off"}, ("off", None, None)),
    ({"assistant": "usual"}, ("usual", None, None)),
    ({"daily_limit": {"mode": "own", "value": 25}}, (None, "own", 25)),
    ({"daily_limit": {"mode": "none"}}, (None, "none", None)),
    ({"assistant": "off", "daily_limit": {"mode": "usual"}}, ("off", "usual", None)),
])
def test_only_what_was_sent_changes(w: World, body: dict[str, Any], asked: tuple[Any, ...]) -> None:
    assert w.call("PATCH", SETTINGS, "a_owner", body).status_code == 200
    assert w.repo.calls[-1][-1] == (LEAD, *asked)


@pytest.mark.parametrize("body", [
    {}, {"assistant": None}, {"assistant": "on"}, {"assistant": True}, {"daily_limit": 5}, {"daily_limit": {"mode": "own"}}, {"daily_limit": {"mode": "own", "value": 0}},
    {"daily_limit": {"mode": "own", "value": 1_000_001}}, {"daily_limit": {"mode": "own", "value": "5"}}, {"daily_limit": {"mode": "none", "value": 5}}, {"daily_limit": {"mode": "usual", "value": 5}},
    {"assistant": "off", "contact_id": LEAD},
])
def test_anything_else_is_refused(w: World, body: dict[str, Any]) -> None:
    assert w.call("PATCH", SETTINGS, "a_owner", body).status_code == 422


# ---- photos
def _photo(n: int, removed: bool = False) -> dict[str, Any]:
    return {"id": str(uuid.UUID(int=100 + n)), "message_id": str(uuid.UUID(int=n)), "at": "2026-10-05T10:00:00+00:00", "status": "sent", "name": "Green Kanchi", "bucket": f"catalogue-{TENANT_A.id}",
            "path": f"i/{n}.jpg", "thumb_path": f"i/{n}_t.jpg", "removed": removed}


def test_the_photos_come_in_pages_with_signed_addresses_and_no_path(w: World) -> None:
    w.repo.media_rows = [_photo(1), _photo(2, removed=True), _photo(3)]
    storage = FakeStorage()
    client, _ = make_client(whatsapp=w.runtime, catalogue_storage=storage)
    first = client.get(MEDIA + "?limit=2", headers=auth("a_sales")).json()
    assert [i["name"] for i in first["items"]] == ["Green Kanchi"] * 2 and first["next_cursor"] == first["items"][-1]["id"]
    assert set(first["items"][0]) == {"id", "kind", "message_id", "at", "status", "name", "thumb_url", "url"}
    assert "/object/sign/" in first["items"][0]["url"] and "_t.jpg?token=" in first["items"][0]["thumb_url"]
    assert first["items"][1]["url"] is None and first["items"][1]["thumb_url"] is None, "gone from the catalogue"
    last = client.get(MEDIA, params={"limit": 2, "cursor": first["next_cursor"]}, headers=auth("a_sales")).json()
    assert len(last["items"]) == 1 and last["next_cursor"] is None
    for bad in ("nope", str(uuid.UUID(int=5))):
        r = client.get(MEDIA, params={"cursor": bad}, headers=auth("a_sales"))
        assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_cursor"
    assert client.get(MEDIA, headers=auth("a_viewer")).status_code == 403 and client.get(MEDIA, headers=auth("outsider")).status_code == 404
    assert client.get(MEDIA + "?limit=101", headers=auth("a_owner")).status_code == 422


def test_without_the_photo_store_the_list_still_answers(w: World) -> None:
    w.repo.media_rows = [_photo(1)]
    client, _ = make_client(whatsapp=w.runtime)
    assert client.get(MEDIA, headers=auth("a_owner")).json()["items"][0]["url"] is None


# ---- the history
class Timeline:
    def __init__(self) -> None:
        self.asked: list[dict[str, Any]] = []

    def timeline(self, token: str, tenant_id: Any, lead_id: uuid.UUID, before: datetime | None, limit: int, **more: Any) -> list[dict[str, Any]]:
        self.asked.append(more)
        return []


def test_the_history_can_be_asked_for_some_kinds_only() -> None:
    repo = Timeline()
    client, _ = make_client(timeline=repo)
    url = f"/v1/tenants/{TENANT_A.id}/customers/{LEAD}/timeline"
    assert client.get(url + "?kinds=visit,call,call", headers=auth("a_viewer")).status_code == 200 and client.get(url, headers=auth("a_viewer")).status_code == 200
    assert repo.asked == [{"kinds": ["call", "visit"]}, {}], "without kinds the question is the one of before"
    for bad in ("calls", "", "call,,visit"):
        r = client.get(url, params={"kinds": bad}, headers=auth("a_viewer"))
        assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_kinds", bad


def test_a_database_of_before_is_asked_as_before() -> None:
    asked: list[dict[str, Any]] = []

    class Rpc:
        def call(self, token: str, name: str, args: dict[str, Any]) -> Any:
            asked.append(args)
            return []

    repo = PostgrestTimeline("http://db", "key")
    repo._rpc = Rpc()   # type: ignore[assignment]
    repo.timeline("t", TENANT, uuid.UUID(LEAD), None, 5)
    repo.timeline("t", TENANT, uuid.UUID(LEAD), None, 5, ["call"])
    assert "p_kinds" not in asked[0] and asked[1]["p_kinds"] == ["call"]


# ---- the end of an incoming call: whose call was it (CALL_HISTORY_MATCH)
class Store(NumberStore):
    def __init__(self, fails: bool = False) -> None:
        super().__init__(fails)
        self.matched: list[tuple[uuid.UUID, str]] = []

    def match_person(self, tenant_id: uuid.UUID, call_id: uuid.UUID, phone: str) -> bool:
        if self.fails:
            raise RuntimeError(f"database down for {phone}")
        self.matched.append((call_id, phone))
        return True


async def _ordinary_call(store: Store, on: bool) -> None:
    call = await Call(parts_for("what time do you open?"), inbound_plan(), number_keeper=NumberKeeper(store, TENANT, NUMBER, history_match=on)).start()
    await call.after_opening()
    await call.say()
    await call.sim.hang_up()
    await call.result()


@arun
async def test_a_call_that_raised_nothing_is_asked_about_and_its_number_is_not_kept() -> None:
    store = Store()
    await _ordinary_call(store, True)
    assert [n for _, n in store.matched] == [NUMBER] and store.kept == []


@arun
async def test_with_the_switch_off_nobody_is_asked() -> None:
    store = Store()
    await _ordinary_call(store, False)
    assert store.matched == [] and store.kept == []


@arun
async def test_a_caller_who_asked_us_to_stop_is_not_looked_for() -> None:
    store = Store()
    call = await Call(parts_for("please do not call me again"), inbound_plan(), number_keeper=NumberKeeper(store, TENANT, NUMBER, history_match=True)).start()
    await call.after_opening()
    await call.say()
    assert (await call.result()).do_not_call and store.matched == []


def test_the_switch_is_off_by_default() -> None:
    assert Settings.model_fields["call_history_match"].default is False


def test_off_or_hidden_nothing_is_asked_and_a_failure_is_only_a_class_in_the_log(caplog: pytest.LogCaptureFixture) -> None:
    store = Store()
    NumberKeeper(store, TENANT, NUMBER).match(CALL)
    NumberKeeper(store, TENANT, None, history_match=True).match(CALL)
    assert not store.matched
    with caplog.at_level(logging.INFO):
        NumberKeeper(store, TENANT, NUMBER, history_match=True).match(CALL)
        NumberKeeper(Store(fails=True), TENANT, NUMBER, history_match=True).match(CALL)
    assert store.matched == [(CALL, NUMBER)] and not store.kept
    assert "matched=yes" in caplog.text and "why=RuntimeError" in caplog.text and NUMBER[4:] not in caplog.text


def test_the_store_asks_the_new_function() -> None:
    asked: list[tuple[str, dict[str, Any]]] = []

    class Fake(InboundStore):
        def __init__(self) -> None:
            pass

        def _call(self, name: str, args: dict[str, Any]) -> Any:
            asked.append((name, args))
            return {"tied": True}

    assert Fake().match_person(TENANT, CALL, NUMBER) is True
    assert asked == [("phone_call_match_person", {"p_tenant_id": str(TENANT), "p_call_id": str(CALL), "p_phone": NUMBER})]
