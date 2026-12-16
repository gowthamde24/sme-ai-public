"""The staff side of privacy requests and grievances (docs/contracts/admin-privacy-requests.md; migration 998270). The database decides who may and what a step can follow (pgTAP 410); this tests the door:
shapes, the cursor, the refusals as plain answers, that the masked detail carries no clear contact, and that a reason is required to open a case."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from app.admin.service import NotStaffError, ReasonRequiredError, SecondConfirmRequiredError
from app.privacy_requests.service import PrivacyService, StepNotPossibleError
from tests.fakes import auth, make_client

NOW = datetime.now(UTC)
G1, G2, G3 = uuid.UUID(int=1), uuid.UUID(int=2), uuid.UUID(int=3)


def row(i: uuid.UUID, days: int, status: str = "received") -> dict[str, Any]:
    return {"id": str(i), "reference": f"GR-2026-00000{i.int}", "kind": "erasure", "status": status, "language": "te", "received_at": (NOW - timedelta(days=30 - days)).isoformat(),
            "due_at": (NOW + timedelta(days=days)).isoformat(), "days_left": days, "overdue": days < 0}


class Repo:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.staff = True
        self.step_error = False
        self.confirm_error = False

    def _need(self) -> None:
        if not self.staff:
            raise NotStaffError("SM941")

    def queue(self, token: str, limit: int) -> dict[str, Any]:
        self._need()
        return {"grievances": [row(G1, -2)], "workspace_grievances": [], "deletions": [{"id": str(G2), "kind": "account", "status": "scheduled", "tenant_id": None, "business_name": None, "requested_at": NOW.isoformat(), "execute_after": (NOW + timedelta(days=6)).isoformat(), "days_left": 6, "blocked_reason": None}],
                "exports": [{"id": str(G3), "scope": "person", "status": "queued", "tenant_id": None, "requested_at": NOW.isoformat()}], "erasures": [],
                "counts": {"grievances_open": 1, "grievances_overdue": 1, "workspace_grievances_open": 0, "deletions_waiting": 1, "exports_running": 1, "erasures_open": 0}}

    def grievances(self, token: str, status: str, after: tuple[str, uuid.UUID] | None, limit: int) -> dict[str, Any]:
        self._need()
        self.calls.append(("grievances", (status, after, limit)))
        if after is None:
            return {"items": [row(G1, -2), row(G2, 5)], "next": {"after_due": (NOW + timedelta(days=5)).isoformat(), "after_id": str(G2)}}
        return {"items": [row(G3, 20)], "next": None}

    def get(self, token: str, grievance_id: uuid.UUID) -> dict[str, Any]:
        self._need()
        self.calls.append(("get", grievance_id))
        return {**row(grievance_id, 5), "name": "R••••", "contact": "r•••@example.test", "details": "please delete me", "closed_at": None, "resolution_note": None, "events": [{"at": NOW.isoformat(), "kind": "opened", "note": None}]}

    def open(self, token: str, grievance_id: uuid.UUID, reason_text: str) -> dict[str, Any]:
        self._need()
        self.calls.append(("open", reason_text))
        return {**row(grievance_id, 5), "name": "Ravi", "contact": "ravi@example.test", "details": "please delete me", "closed_at": None, "resolution_note": None}

    def outcome(self, token: str, grievance_id: uuid.UUID, status: str, note: str | None) -> dict[str, Any]:
        self._need()
        if self.step_error:
            raise StepNotPossibleError("SM950")
        self.calls.append(("outcome", (status, note)))
        return {"id": str(grievance_id), "reference": "GR-2026-000001", "status": status, "due_at": NOW.isoformat(), "days_left": 5, "closed_at": NOW.isoformat() if status in ("resolved", "rejected") else None, "changed": True}

    def waitlist_remove(self, token: str, contact: str, reason_text: str) -> dict[str, Any]:
        self._need()
        if self.confirm_error:
            raise SecondConfirmRequiredError("SM948")
        self.calls.append(("remove", (contact, reason_text)))
        return {"removed": 1}


def world() -> tuple[Any, Repo]:
    repo = Repo()
    client, _ = make_client(privacy_requests=PrivacyService(repo))
    return client, repo


def test_the_list_is_a_page_with_days_left_and_a_cursor_that_leads_to_the_next_page() -> None:
    client, repo = world()
    h = auth("a_owner")
    first = client.get("/v1/admin/privacy/grievances?status=overdue&limit=2", headers=h).json()
    assert [i["overdue"] for i in first["items"]] == [True, False] and first["items"][0]["days_left"] == -2 and first["next_cursor"]
    assert set(first["items"][0]) == {"id", "reference", "kind", "status", "language", "received_at", "due_at", "days_left", "overdue"}, "no name, no contact, no text in the list"
    second = client.get(f"/v1/admin/privacy/grievances?cursor={first['next_cursor']}", headers=h).json()
    assert [i["reference"] for i in second["items"]] == ["GR-2026-000003"] and second["next_cursor"] is None
    assert repo.calls[0][1][0] == "overdue" and repo.calls[1][1][1] is not None and repo.calls[1][1][1][1] == G2
    assert client.get("/v1/admin/privacy/grievances?cursor=nonsense", headers=h).status_code == 422
    assert client.get("/v1/admin/privacy/grievances?status=weird", headers=h).status_code == 422


def test_the_detail_is_masked_and_opening_a_case_needs_a_reason_and_shows_it_in_clear() -> None:
    client, repo = world()
    h = auth("a_owner")
    d = client.get(f"/v1/admin/privacy/grievances/{G1}", headers=h).json()
    assert d["name"] == "R••••" and "•" in d["contact"] and d["events"][0]["kind"] == "opened" and d["details"]
    assert client.post(f"/v1/admin/privacy/grievances/{G1}/open", json={}, headers=h).status_code == 422
    assert client.post(f"/v1/admin/privacy/grievances/{G1}/open", json={"reason_text": "ab"}, headers=h).status_code == 422
    ok = client.post(f"/v1/admin/privacy/grievances/{G1}/open", json={"reason_text": "To answer the person by e-mail"}, headers=h)
    assert ok.status_code == 200 and ok.json()["contact"] == "ravi@example.test" and ("open", "To answer the person by e-mail") in repo.calls


def test_a_status_step_needs_a_note_to_close_and_a_wrong_order_is_a_plain_409() -> None:
    client, repo = world()
    h = auth("a_owner")
    url = f"/v1/admin/privacy/grievances/{G1}/status"
    assert client.post(url, json={"status": "in_progress"}, headers=h).json()["status"] == "in_progress"
    assert client.post(url, json={"status": "bogus"}, headers=h).status_code == 422
    for bad_note in ("ok", "x" * 301):   # the staff log keeps 3 to 300 characters: a note outside it is a clean 422, never a failure inside the log
        assert client.post(url, json={"status": "resolved", "note": bad_note}, headers=h).status_code == 422, len(bad_note)
    assert client.post(url, json={"status": "acknowledged", "note": "x" * 300}, headers=h).status_code == 200
    done = client.post(url, json={"status": "resolved", "note": "Erased on 16 Dec and told them by e-mail"}, headers=h).json()
    assert done["status"] == "resolved" and done["closed_at"] and ("outcome", ("resolved", "Erased on 16 Dec and told them by e-mail")) in repo.calls
    repo.step_error = True
    bad = client.post(url, json={"status": "acknowledged"}, headers=h)
    assert bad.status_code == 409 and bad.json()["error"]["code"] == "step_not_possible"


def test_the_requests_overview_carries_the_waiting_period_and_never_a_way_to_cut_it_short() -> None:
    client, _ = world()
    r = client.get("/v1/admin/privacy/requests", headers=auth("a_owner")).json()
    assert r["deletions"][0]["days_left"] == 6 and r["exports"][0]["status"] == "queued" and r["counts"]["grievances_overdue"] == 1
    paths = {route.path for route in client.app.routes if "/admin/privacy" in getattr(route, "path", "")}
    assert not any("execute" in p or "erase" in p for p in paths), "nothing here executes a deletion early"


def test_the_waitlist_removal_asks_the_step_up_when_it_is_on_and_a_non_staff_user_is_refused_everywhere() -> None:
    client, repo = world()
    h = auth("a_owner")
    ok = client.post("/v1/admin/privacy/waitlist/remove", json={"contact": "person@example.test", "reason_text": "They asked on the grievance form"}, headers=h)
    assert ok.status_code == 200 and ok.json() == {"removed": 1}
    repo.confirm_error = True
    assert client.post("/v1/admin/privacy/waitlist/remove", json={"contact": "person@example.test", "reason_text": "They asked on the grievance form"}, headers=h).json()["error"]["code"] == "second_confirm_required"
    repo.staff = False
    for call in (client.get("/v1/admin/privacy/requests", headers=h), client.get("/v1/admin/privacy/grievances", headers=h), client.get(f"/v1/admin/privacy/grievances/{G1}", headers=h)):
        assert call.status_code == 403 and call.json()["error"]["code"] == "not_staff"
    assert client.get("/v1/admin/privacy/requests").status_code == 401


def test_a_reason_the_database_refuses_is_a_422_with_its_plain_words() -> None:
    client, repo = world()

    def refuse(token: str, grievance_id: uuid.UUID, reason_text: str) -> dict[str, Any]:
        raise ReasonRequiredError("SM946")

    repo.open = refuse  # type: ignore[method-assign]
    r = client.post(f"/v1/admin/privacy/grievances/{G1}/open", json={"reason_text": "valid reason here"}, headers=auth("a_owner"))
    assert r.status_code == 422 and r.json()["error"]["code"] == "reason_required"
