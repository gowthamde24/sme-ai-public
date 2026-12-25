"""The routes of send-on-request (docs/contracts/send-on-request.md) with a fake repository: 404 while the flag is off, who may do what, the second factor for saving, the patch shape, the sending line, the log page and its cursor."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

from tests.fakes import TENANT_A, auth, make_client

URL = f"/v1/tenants/{TENANT_A.id}/send-on-request"
OFF = {"types": {k: {"on": False} for k in ("photos", "catalogue", "booking_details", "quote")}, "daily_limit_per_customer": 5}
LEAD = str(uuid.uuid4())


class Repo:
    def __init__(self, connected: bool = True) -> None:
        self.state: dict[str, Any] = {"types": {k: {"on": False} for k in OFF["types"]}, "daily_limit_per_customer": 5}  # type: ignore[attr-defined]
        self.connected = connected
        self.calls: list[tuple[str, Any]] = []
        self.rows = [{"id": str(uuid.uuid4()), "at": f"2026-12-01T10:0{i}:00+00:00", "lead_id": LEAD, "name": "Contact a", "type": "photos", "what": ["Kanjivaram maroon"], "outcome": "sent", "reason": None} for i in range(5)]

    def get(self, token: str, tenant: uuid.UUID) -> dict[str, Any]:
        return self.state

    def save(self, token: str, tenant: uuid.UUID, patch: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(("save", patch))
        for k, v in (patch.get("types") or {}).items():
            self.state["types"][k] = {"on": v["on"]}
        if "daily_limit_per_customer" in patch:
            self.state["daily_limit_per_customer"] = patch["daily_limit_per_customer"]
        return self.state

    def whatsapp_connected(self, token: str, tenant: uuid.UUID) -> bool:
        return self.connected

    def log(self, token: str, tenant: uuid.UUID, limit: int, before: Any) -> dict[str, Any]:
        self.calls.append(("log", (limit, before)))
        start = 0
        if before is not None:
            start = next(i for i, r in enumerate(self.rows) if r["id"] == str(before[1])) + 1
        page = self.rows[start : start + limit]
        more = start + limit < len(self.rows)
        return {"items": page, "next": {"at": page[-1]["at"], "id": page[-1]["id"]} if more else None}


def world(connected: bool = True) -> tuple[Any, Repo]:
    repo = Repo(connected)
    client, _ = make_client(send_on_request=repo)
    return client, repo


def test_while_the_flag_is_off_every_route_is_404() -> None:
    client, _ = make_client()
    assert client.get(URL, headers=auth("a_owner")).status_code == 404
    assert client.put(URL, json={"daily_limit_per_customer": 3}, headers=auth("a_owner")).status_code == 404
    assert client.get(f"{URL}/log", headers=auth("a_owner")).status_code == 404


def test_who_reads_the_settings_and_who_the_log() -> None:
    client, _ = world()
    assert client.get(URL, headers=auth("a_owner")).status_code == 200
    assert client.get(URL, headers=auth("a_admin")).status_code == 200
    assert client.get(URL, headers=auth("a_sales")).status_code == 403
    assert client.get(URL, headers=auth("a_viewer")).status_code == 403
    for user in ("a_owner", "a_admin", "a_sales"):
        assert client.get(f"{URL}/log", headers=auth(user)).status_code == 200, user
    assert client.get(f"{URL}/log", headers=auth("a_viewer")).status_code == 403
    assert client.get(URL, headers=auth("b_owner")).status_code in (403, 404)


def test_the_sending_line_says_why_nothing_is_sent() -> None:
    client, repo = world(connected=False)
    got = client.get(URL, headers=auth("a_owner")).json()
    assert got["sending"] == {"connected": False, "reason": "whatsapp_not_connected"} and got["types"]["photos"] == {"on": False}
    repo2 = Repo(connected=True)
    client2, _ = make_client(send_on_request=repo2)
    assert client2.get(URL, headers=auth("a_owner")).json()["sending"] == {"connected": False, "reason": "sending_off"}, "connected but every switch off"
    client2.put(URL, json={"types": {"photos": {"on": True}}}, headers=auth("a_owner"))
    assert client2.get(URL, headers=auth("a_owner")).json()["sending"] == {"connected": True, "reason": None}


def test_only_the_owner_saves_and_only_with_a_second_factor() -> None:
    client, repo = world()
    body = {"types": {"photos": {"on": True}}, "daily_limit_per_customer": 3}
    assert client.put(URL, json=body, headers=auth("a_owner", aal="aal1")).status_code == 403
    for user in ("a_admin", "a_sales", "a_viewer"):
        assert client.put(URL, json=body, headers=auth(user)).status_code == 403, user
    assert not [c for c in repo.calls if c[0] == "save"]
    got = client.put(URL, json=body, headers=auth("a_owner"))
    assert got.status_code == 200 and got.json()["types"]["photos"] == {"on": True} and got.json()["daily_limit_per_customer"] == 3
    assert repo.calls[-1] == ("save", {"types": {"photos": {"on": True}}, "daily_limit_per_customer": 3})


def test_a_patch_cannot_name_money_or_anything_else() -> None:
    client, repo = world()
    for bad in ({"types": {"payments": {"on": True}}}, {"types": {"photos": {"on": True, "x": 1}}}, {"types": {"photos": {"on": "yes"}}}, {"other": 1},
                {"daily_limit_per_customer": 0}, {"daily_limit_per_customer": 21}, {"daily_limit_per_customer": 2.5}, {"daily_limit_per_customer": "5"}):
        assert client.put(URL, json=bad, headers=auth("a_owner")).status_code == 422, bad
    assert not [c for c in repo.calls if c[0] == "save"]


def test_the_log_pages_with_a_cursor_to_the_end() -> None:
    client, repo = world()
    first = client.get(f"{URL}/log?limit=2", headers=auth("a_sales")).json()
    assert len(first["items"]) == 2 and first["next_cursor"] and first["items"][0]["name"] == "Contact a"
    assert set(first["items"][0]) == {"id", "at", "lead_id", "name", "type", "what", "outcome", "reason"}
    second = client.get(f"{URL}/log?limit=2&cursor={first['next_cursor']}", headers=auth("a_sales")).json()
    assert [i["id"] for i in second["items"]] == [r["id"] for r in repo.rows[2:4]]
    last = client.get(f"{URL}/log?limit=2&cursor={second['next_cursor']}", headers=auth("a_sales")).json()
    assert len(last["items"]) == 1 and last["next_cursor"] is None


def test_a_bad_cursor_or_limit_is_refused() -> None:
    client, _ = world()
    assert client.get(f"{URL}/log?cursor=not-a-cursor", headers=auth("a_owner")).status_code == 422
    assert client.get(f"{URL}/log?limit=0", headers=auth("a_owner")).status_code == 422
    assert client.get(f"{URL}/log?limit=101", headers=auth("a_owner")).status_code == 422


def test_today_shows_one_server_sentence_only_when_something_went_and_only_to_the_right_roles() -> None:
    class Counting(Repo):
        n = 0

        def today_count(self, token: str, tenant: uuid.UUID) -> int:
            if self.n < 0:
                raise RuntimeError("down")
            return self.n

    from tests.test_today_routes import world as today_world

    _, today_repo = today_world()
    repo = Counting()
    client, _ = make_client(today=today_repo, send_on_request=repo)
    today = f"/v1/tenants/{TENANT_A.id}/today"
    assert client.get(today, headers=auth("a_owner")).json()["sent_on_request"] is None, "nothing went: no line"
    repo.n = 3
    got = client.get(today, headers=auth("a_owner")).json()["sent_on_request"]
    assert got == {"count": 3, "sentence": "3 sent on request today"}
    assert client.get(today, headers=auth("a_sales")).json()["sent_on_request"] == got
    assert client.get(today, headers=auth("a_viewer")).json()["sent_on_request"] is None, "a Viewer sees no line"
    repo.n = -1
    assert client.get(today, headers=auth("a_owner")).status_code == 200, "a failing count never breaks Today"
    off, _ = make_client(today=today_repo)
    assert off.get(today, headers=auth("a_owner")).json()["sent_on_request"] is None, "flag off: no line"


def test_what_happens_when_a_caller_asks_for_photos_on_a_call() -> None:
    """25 Dec 2026: shown and saved only while CALL_SAMPLES is on; two words, the Owner only."""
    client, repo = world()
    repo.state["on_call"] = {"samples": "todo", "blocked_by": "whatsapp_not_connected"}
    assert client.get(URL, headers=auth("a_owner")).json()["on_call"] is None, "the switch is off"
    off = client.put(URL, json={"on_call": {"samples": "whatsapp"}}, headers=auth("a_owner", aal="aal2"))
    assert off.status_code == 422 and repo.calls == []
    repo = Repo()
    repo.state["on_call"] = {"samples": "todo", "blocked_by": "whatsapp_not_connected"}
    client, _ = make_client(send_on_request=repo, call_samples=True)
    assert client.get(URL, headers=auth("a_owner")).json()["on_call"] == {"samples": "todo", "blocked_by": "whatsapp_not_connected"}
    assert client.put(URL, json={"on_call": {"samples": "whatsapp"}}, headers=auth("a_owner", aal="aal2")).status_code == 200
    assert repo.calls[0] == ("save", {"on_call": {"samples": "whatsapp"}})
    for bad in ({"samples": "always"}, {"samples": "whatsapp", "blocked_by": None}, "whatsapp", {}):
        assert client.put(URL, json={"on_call": bad}, headers=auth("a_owner", aal="aal2")).status_code == 422, bad
    assert client.put(URL, json={"on_call": {"samples": "whatsapp"}}, headers=auth("a_admin", aal="aal2")).status_code == 403
