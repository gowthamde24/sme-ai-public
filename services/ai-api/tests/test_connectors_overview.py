"""One list over every connector (docs/contracts/connectors-v2.md): the pure mapping of each family's words to one state and one closed reason word, and the route over three stub services (no network, no database)."""

# ruff: noqa: E501

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from app.connectors_overview import mapping
from app.crm_push.registry import build_registry
from app.crm_push.service import CrmPush
from app.workspace_secrets import FakeSecretStore
from tests.fakes import TENANT_A, auth, make_client

URL = f"/v1/tenants/{TENANT_A.id}/connectors/overview"


# ---------------------------------------------------------------------------------------------------------- the mapping
@pytest.mark.parametrize(
    ("card", "state", "reason", "received"),
    [
        ({"kind": "website", "status": "connected", "state": "connected", "received_7d": 4}, "connected", None, 4),
        ({"kind": "meta", "status": "connected", "state": "waiting", "received_7d": 0}, "connected", None, 0),
        ({"kind": "sheets", "status": "not_connected", "state": "off", "received_7d": 0}, "not_connected", None, 0),
        ({"kind": "meta", "status": "needs_attention", "state": "needs_attention", "received_7d": 1, "problem": {"code": "meta_token"}}, "needs_attention", "signin_again", 1),
        ({"kind": "meta", "status": "needs_attention", "state": "needs_attention", "received_7d": 1, "problem": {"code": "meta_leads_waiting"}}, "needs_attention", "signin_again", 1),
        ({"kind": "sheets", "status": "needs_attention", "state": "needs_attention", "problem": {"code": "sheet_needs_attention"}}, "needs_attention", "not_shared", None),
        ({"kind": "indiamart", "status": "needs_attention", "state": "needs_attention", "problem": {"code": "key_expired"}}, "needs_attention", "key_rejected", None),
        ({"kind": "website", "status": "needs_attention", "state": "paused", "problem": {"code": "source_paused"}}, "needs_attention", "paused", None),
        ({"kind": "website", "status": "needs_attention", "state": "needs_attention", "problem": {"code": "some_new_word"}}, "needs_attention", "other", None),
        ({"kind": "website", "status": "needs_attention", "state": "needs_attention"}, "needs_attention", "other", None),
    ],
)
def test_a_lead_card_becomes_one_state_and_one_closed_reason(card: dict[str, Any], state: str, reason: str | None, received: int | None) -> None:
    row = mapping.lead_item(card)
    assert (row["state"], row["reason"], row["received_7d"], row["group"], row["available"]) == (state, reason, received, "in", True)
    assert row["id"] == f"in:{card['kind']}"


def test_a_coming_soon_or_unavailable_lead_card_is_marked_not_drawn() -> None:
    assert mapping.lead_item({"kind": "indiamart", "status": "coming_soon"})["available"] is False
    assert mapping.lead_item({"kind": "files", "status": "connected", "available": False})["available"] is False


def crm_card(state: str, *, health: str = "ok", reason: str | None = None) -> dict[str, Any]:
    connection = None if state != "connected" else {"health": {"status": health}, "last_test": None if reason is None else {"ok": False, "reason": reason}}
    return {"type": "hubspot", "state": state, "connection": connection}


@pytest.mark.parametrize(
    ("card", "state", "reason", "available"),
    [
        (crm_card("not_connected"), "not_connected", None, True),
        (crm_card("needs_setup"), "not_connected", None, False),
        (crm_card("connected"), "connected", None, True),
        (crm_card("connected", health="failing", reason="auth"), "needs_attention", "key_rejected", True),
        (crm_card("connected", health="failing", reason="rejected"), "needs_attention", "key_rejected", True),
        (crm_card("connected", health="failing", reason="timeout"), "needs_attention", "slow", True),
        (crm_card("connected", health="failing", reason="rate_limited"), "needs_attention", "slow", True),
        (crm_card("connected", health="failing", reason="something_new"), "needs_attention", "other", True),
        (crm_card("connected", health="failing"), "needs_attention", "other", True),
    ],
)
def test_a_results_card_says_why_it_is_failing_without_pressing_test(card: dict[str, Any], state: str, reason: str | None, available: bool) -> None:
    row = mapping.crm_item(card)
    assert (row["state"], row["reason"], row["available"], row["received_7d"], row["group"], row["id"]) == (state, reason, available, None, "out", "out:hubspot")


def test_the_calendars() -> None:
    off = mapping.google_calendar_item({"configured": False, "connected": False})
    assert (off["available"], off["state"]) == (False, "not_connected")
    assert mapping.google_calendar_item({"configured": True, "connected": False})["state"] == "not_connected"
    assert mapping.google_calendar_item({"configured": True, "connected": True, "status": "connected"})["state"] == "connected"
    again = mapping.google_calendar_item({"configured": True, "connected": True, "status": "needs_reconnect"})
    assert (again["state"], again["reason"]) == ("needs_attention", "signin_again")
    errored = mapping.google_calendar_item({"configured": True, "connected": True, "status": "connected", "last_error_code": "sync_failed"})
    assert (errored["state"], errored["reason"]) == ("needs_attention", "other")
    assert mapping.calendar_in_item({"kind": "outlook", "state": "needs_setup"})["available"] is False
    assert mapping.calendar_in_item({"kind": "calcom", "state": "not_connected"})["state"] == "not_connected"
    assert mapping.calendar_in_item({"kind": "calcom", "state": "connected", "health": "ok"})["state"] == "connected"
    assert mapping.calendar_in_item({"kind": "outlook", "state": "connected", "health": "needs_reconnect"})["reason"] == "signin_again"
    assert mapping.calendar_in_item({"kind": "calendly", "state": "connected", "health": "attention", "last_error_code": "calendar_plan_refused"})["reason"] == "other"


def test_a_reason_is_only_ever_one_of_the_closed_set_and_only_with_needs_attention() -> None:
    assert mapping.item("x", "in", "connected", reason="slow")["reason"] is None
    assert mapping.item("x", "in", "needs_attention", reason="not_in_the_set")["reason"] == "other"
    assert mapping.item("x", "in", "needs_attention", reason="paused")["reason"] == "paused"


# ---------------------------------------------------------------------------------------------------------- the route
class StubLeads:
    def __init__(self, cards: list[dict[str, Any]] | None = None, boom: bool = False) -> None:
        self._cards, self._boom = cards or [], boom

    def cards(self, token: str, tenant_id: Any) -> list[dict[str, Any]]:
        if self._boom:
            raise RuntimeError("down")
        return self._cards


class StubCrmRepo:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = rows

    def connections_list(self, token: str, tenant_id: Any) -> list[dict[str, Any]]:
        return self.rows


class StubGoogle:
    def status(self, token: str, tenant_id: Any) -> dict[str, Any]:
        return {"configured": True, "connected": True, "status": "needs_reconnect"}


class StubCalendars:
    def connections(self, token: str, tenant_id: Any) -> dict[str, Any]:
        return {"items": [{"kind": "calendly", "state": "not_connected"}, {"kind": "outlook", "state": "needs_setup"}]}


def world(*, leads: Any = None, crm: Any = None, google: Any = None, calendars: Any = None) -> Any:
    client, _ = make_client(lead_sources=leads, crm_push=crm)
    runtime = client.app.state.runtime  # type: ignore[attr-defined]
    client.app.state.runtime = dataclasses.replace(runtime, google_calendar=google, calendar_in=calendars)  # type: ignore[attr-defined]
    return client


def crm_service(rows: list[dict[str, Any]]) -> CrmPush:
    return CrmPush(StubCrmRepo(rows), FakeSecretStore(), build_registry(), http=object())  # type: ignore[arg-type]


def test_the_overview_puts_the_three_families_in_one_answer() -> None:
    failing = {"type": "hubspot", "config": {}, "health": {"status": "failing"}, "last_test": {"ok": False, "reason": "auth"}}
    client = world(leads=StubLeads([{"kind": "meta", "status": "connected", "state": "connected", "received_7d": 3}]), crm=crm_service([failing]), google=StubGoogle(), calendars=StubCalendars())
    r = client.get(URL, headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["unavailable"] == []
    by_id = {i["id"]: i for i in body["items"]}
    assert by_id["in:meta"]["state"] == "connected" and by_id["in:meta"]["received_7d"] == 3
    assert (by_id["out:hubspot"]["state"], by_id["out:hubspot"]["reason"]) == ("needs_attention", "key_rejected")
    assert by_id["out:zoho_crm"]["available"] is False   # our own app is not registered: not drawn
    assert (by_id["calendar:google"]["state"], by_id["calendar:google"]["reason"]) == ("needs_attention", "signin_again")
    assert by_id["calendar:calendly"]["state"] == "not_connected" and by_id["calendar:outlook"]["available"] is False
    assert {i["group"] for i in body["items"]} == {"in", "out", "calendar"}
    assert all(set(i) == {"id", "group", "state", "received_7d", "reason", "available"} for i in body["items"])


def test_a_family_with_its_switch_off_is_simply_not_in_the_list_and_one_down_does_not_close_the_page() -> None:
    client = world(leads=StubLeads(boom=True), crm=None, google=None, calendars=StubCalendars())
    r = client.get(URL, headers=auth("a_owner"))
    assert r.status_code == 200
    body = r.json()
    assert body["unavailable"] == ["in"]
    assert [i["group"] for i in body["items"]] == ["calendar", "calendar"]


def test_only_an_owner_or_admin_may_read_it_and_a_stranger_gets_nothing() -> None:
    client = world(leads=StubLeads())
    assert client.get(URL).status_code == 401
    assert client.get(URL, headers=auth("a_viewer")).status_code == 403
    other = f"/v1/tenants/{'00000000-0000-0000-0000-00000000dead'}/connectors/overview"
    assert client.get(other, headers=auth("a_owner")).status_code in (403, 404)


def test_the_results_list_itself_says_why_a_failing_connector_needs_a_look() -> None:
    failing = {"type": "hubspot", "config": {}, "health": {"status": "failing"}, "last_test": {"ok": False, "reason": "timeout"}}
    fine = {"type": "pipedrive", "config": {}, "health": {"status": "ok"}, "last_test": None}
    client = world(crm=crm_service([failing, fine]))
    r = client.get(f"/v1/tenants/{TENANT_A.id}/connectors/crm", headers=auth("a_owner"))
    assert r.status_code == 200, r.text
    reasons = {c["type"]: c["reason"] for c in r.json()["items"]}
    assert reasons["hubspot"] == "slow" and reasons["pipedrive"] is None and reasons["notion"] is None
