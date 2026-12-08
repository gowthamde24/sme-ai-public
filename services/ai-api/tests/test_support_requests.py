"""'Have us set it up' (app/support_requests, migration 20261231997830): who may ask, the closed tool list, the sensitive-data refusal on the note, one open request per tool, the 5-an-hour window, the answers
for exists/rate, the list without any note, and off = not there. A fake repository answers as the database functions do (pgTAP 343 pins the database side)."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from app.support_requests.service import TOOLS, SupportRequests
from app.tenancy.repository import Forbidden
from tests.aw_fakes import _uid
from tests.fakes import TENANT_A, auth, make_client

URL = f"/v1/tenants/{TENANT_A.id}/support/requests"


class FakeRepo:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []
        self.notes: list[str | None] = []
        self.refuse_unavailable = False

    @staticmethod
    def _manager(token: str) -> None:
        if _uid(token) not in ("a_owner", "a_admin"):
            raise Forbidden("42501")

    def create(self, token: str, tenant_id: uuid.UUID, tool: str, note: str | None) -> dict[str, Any]:
        self._manager(token)
        if self.refuse_unavailable:
            return {"status": "weird"}
        open_ = next((r for r in self.rows if r["tool"] == tool and r["state"] == "open"), None)
        if open_ is not None:
            return {"status": "exists", "id": open_["id"], "tool": tool, "state": "open", "created_at": open_["created_at"]}
        if len(self.rows) >= 5:
            return {"status": "rate"}
        row = {"id": str(uuid.uuid4()), "tool": tool, "state": "open", "created_at": datetime.now(UTC).isoformat(), "closed_at": None}
        self.rows.append(row)
        self.notes.append(note)
        return {"status": "created", **row}

    def list(self, token: str, tenant_id: uuid.UUID) -> list[dict[str, Any]]:
        self._manager(token)
        return list(self.rows)


def world(on: bool = True) -> tuple[Any, FakeRepo]:
    repo = FakeRepo()
    client, _ = make_client(support_requests=SupportRequests(repo) if on else None)
    return client, repo


def test_an_owner_or_admin_asks_and_the_answer_has_no_note_or_contact_data() -> None:
    client, repo = world()
    got = client.post(URL, json={"tool": "hubspot", "note": "  Please connect our HubSpot  "}, headers=auth("a_owner"))
    assert got.status_code == 201 and got.json()["request"]["tool"] == "hubspot" and got.json()["request"]["state"] == "open" and uuid.UUID(got.json()["request"]["id"])
    assert repo.notes == ["Please connect our HubSpot"] and "Please" not in got.text
    assert client.post(URL, json={"tool": "zoho_crm"}, headers=auth("a_admin")).status_code == 201 and repo.notes[-1] is None
    assert client.post(URL, json={"tool": "kylas", "note": "   "}, headers=auth("a_owner")).status_code == 201 and repo.notes[-1] is None


def test_others_and_signed_out_are_refused() -> None:
    client, repo = world()
    for who in ("a_sales", "a_viewer"):
        assert client.post(URL, json={"tool": "hubspot"}, headers=auth(who)).status_code == 403, who
        assert client.get(URL, headers=auth(who)).status_code == 403, who
    assert client.post(URL, json={"tool": "hubspot"}).status_code == 401 and client.get(URL).status_code == 401
    assert client.post(f"/v1/tenants/{uuid.uuid4()}/support/requests", json={"tool": "hubspot"}, headers=auth("a_owner")).status_code in (403, 404)
    assert repo.rows == []


def test_the_tool_is_a_closed_word_and_the_body_is_strict() -> None:
    client, repo = world()
    for bad in ({"tool": "not_a_tool"}, {"tool": "HubSpot"}, {}, {"tool": 5}, {"tool": "hubspot", "extra": 1}, {"tool": "hubspot", "note": "x" * 301}, {"tool": "hubspot", "note": 5}):
        assert client.post(URL, json=bad, headers=auth("a_owner")).status_code == 422, bad
    assert "hubspot" in TOOLS and "zoho_crm" in TOOLS and len(set(TOOLS)) == len(TOOLS)
    assert repo.rows == []


def test_a_note_that_shows_an_id_card_or_health_detail_is_refused_without_echoing_it() -> None:
    client, repo = world()
    for note in ("my aadhaar is 2345 6789 0123", "card 4111 1111 1111 1111", "pan ABCDE1234F", "diagnosis: diabetes"):
        got = client.post(URL, json={"tool": "hubspot", "note": note}, headers=auth("a_owner"))
        assert got.status_code == 422 and got.json()["error"]["code"] == "sensitive_field_refused" and got.json()["error"]["fields"] == ["note"], note
        assert "2345" not in got.text and "4111" not in got.text and "ABCDE" not in got.text and "diabetes" not in got.text
    assert repo.rows == []
    assert client.post(URL, json={"tool": "hubspot", "note": "Our HubSpot is in Europe. Call after 5 pm."}, headers=auth("a_owner")).status_code == 201


def test_one_open_request_per_tool_says_exists_and_makes_nothing_new() -> None:
    client, repo = world()
    first = client.post(URL, json={"tool": "hubspot"}, headers=auth("a_owner")).json()["request"]
    again = client.post(URL, json={"tool": "hubspot", "note": "again"}, headers=auth("a_admin"))
    assert again.status_code == 200 and again.json()["exists"] is True and again.json()["request"]["id"] == first["id"] and len(repo.rows) == 1


def test_five_an_hour_per_workspace_then_429_with_a_wait() -> None:
    client, repo = world()
    for tool in ("hubspot", "zoho_crm", "kylas", "pipedrive", "freshsales"):
        assert client.post(URL, json={"tool": tool}, headers=auth("a_owner")).status_code == 201, tool
    sixth = client.post(URL, json={"tool": "selldo"}, headers=auth("a_owner"))
    assert sixth.status_code == 429 and sixth.json()["error"]["code"] == "rate_limited" and sixth.headers["Retry-After"] == "3600" and len(repo.rows) == 5
    other = client.post(URL, json={"tool": "hubspot"}, headers=auth("a_owner"))
    assert other.status_code in (200, 429), "an existing open request is still answered while the window is full or not"


def test_the_database_saying_rate_or_something_odd_is_told_plainly() -> None:
    client, repo = world()
    repo.refuse_unavailable = True
    got = client.post(URL, json={"tool": "hubspot"}, headers=auth("a_owner"))
    assert got.status_code == 503 and got.json()["error"]["code"] == "support_requests_unavailable"


def test_the_list_is_the_workspaces_requests_without_notes_and_off_means_not_there() -> None:
    client, repo = world()
    client.post(URL, json={"tool": "hubspot", "note": "secret-ish note"}, headers=auth("a_owner"))
    listed = client.get(URL, headers=auth("a_admin"))
    assert listed.status_code == 200 and [i["tool"] for i in listed.json()["items"]] == ["hubspot"] and "note" not in listed.text and "secret-ish" not in listed.text
    off, _ = world(on=False)
    assert off.post(URL, json={"tool": "hubspot"}, headers=auth("a_owner")).status_code == 404 and off.get(URL, headers=auth("a_owner")).status_code == 404
