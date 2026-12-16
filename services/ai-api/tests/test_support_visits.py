"""Support asks the Owner for a visit (16 Dec 2026): the staff request, the Owner's open list, Allow and Not now. The database decides who may and what is open (pgTAP 405); this tests the door: shapes,
who may call, the refusals and that the Today line exists."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from app.admin.service import AdminService
from app.support_visits.service import VisitService
from tests.fakes import TENANT_A, auth, make_client

NOW = datetime.now(UTC)
RID = uuid.UUID(int=77)


class Repo:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.not_staff = False
        self.required = True

    def request(self, token: str, tenant_id: uuid.UUID, reason_text: str) -> dict[str, Any]:
        if self.not_staff:
            from app.admin.service import NotStaffError

            raise NotStaffError("SM941")
        self.calls.append(("request", reason_text))
        if not self.required:
            return {"requested": False, "reason": "not_required"}
        return {"requested": True, "id": str(RID), "state": "open", "created_at": NOW.isoformat(), "expires_at": (NOW + timedelta(hours=24)).isoformat()}

    def open_requests(self, token: str, tenant_id: uuid.UUID) -> dict[str, Any]:
        self.calls.append(("open", tenant_id))
        return {"items": [{"id": str(RID), "reason": "Please look at the billing page", "requested_at": NOW.isoformat(), "expires_at": (NOW + timedelta(hours=24)).isoformat()}]}

    def decide(self, token: str, tenant_id: uuid.UUID, request_id: uuid.UUID, allow: bool) -> dict[str, Any]:
        self.calls.append(("decide", allow))
        return {"decided": "allowed" if allow else "declined", "require_ok": True, "approved_until": (NOW + timedelta(minutes=30)).isoformat() if allow else None}


def world() -> tuple[Any, Repo]:
    repo = Repo()
    client, _ = make_client(support_visits=VisitService(repo), admin=AdminService(object()))   # type: ignore[arg-type]
    return client, repo


STAFF = f"/v1/admin/businesses/{TENANT_A.id}/access-request"
OWNER = f"/v1/tenants/{TENANT_A.id}/support-access/requests"


def test_staff_ask_with_a_reason_and_the_answer_says_whether_it_was_needed() -> None:
    client, repo = world()
    got = client.post(STAFF, json={"reason_text": "  Please look at the billing page  "}, headers=auth("a_owner"))
    assert got.status_code == 201 and got.json()["requested"] is True and got.json()["state"] == "open" and ("request", "Please look at the billing page") in repo.calls
    repo.required = False
    assert client.post(STAFF, json={"reason_text": "Check billing"}, headers=auth("a_owner")).json() == {"requested": False, "reason": "not_required", "id": None, "state": None, "created_at": None, "expires_at": None}


def test_a_reason_is_needed_and_not_staff_is_the_consoles_own_403() -> None:
    client, repo = world()
    for bad in ({}, {"reason_text": ""}, {"reason_text": "ab"}, {"reason_text": "x" * 301}, {"reason_text": "ok reason", "extra": 1}):
        assert client.post(STAFF, json=bad, headers=auth("a_owner")).status_code == 422, bad
    assert repo.calls == []
    repo.not_staff = True
    got = client.post(STAFF, json={"reason_text": "Check billing"}, headers=auth("a_owner"))
    assert got.status_code == 403 and got.json()["error"]["code"] == "not_staff"
    assert client.post(STAFF, json={"reason_text": "Check billing"}).status_code == 401


def test_only_the_owner_reads_and_decides_and_allow_needs_the_second_factor() -> None:
    client, repo = world()
    got = client.get(OWNER, headers=auth("a_owner"))
    assert got.status_code == 200 and got.json()["items"][0]["reason"] == "Please look at the billing page"
    for user in ("a_admin", "a_sales", "a_viewer"):
        assert client.get(OWNER, headers=auth(user)).status_code == 403, user
        assert client.post(f"{OWNER}/{RID}/decline", headers=auth(user)).status_code == 403, user
    allowed = client.post(f"{OWNER}/{RID}/allow", headers=auth("a_owner"))
    assert allowed.status_code == 200 and allowed.json()["decided"] == "allowed" and allowed.json()["approved_until"] is not None and ("decide", True) in repo.calls
    no_second = client.post(f"{OWNER}/{RID}/allow", headers=auth("a_owner", aal="aal1"))
    assert no_second.status_code in (401, 403), "allowing needs the second factor, like the existing approval"
    declined = client.post(f"{OWNER}/{RID}/decline", headers=auth("a_owner"))
    assert declined.json()["decided"] == "declined" and declined.json()["approved_until"] is None and ("decide", False) in repo.calls
    assert client.post(f"{OWNER}/not-an-id/decline", headers=auth("a_owner")).status_code == 422
    assert client.get(f"/v1/tenants/{uuid.uuid4()}/support-access/requests", headers=auth("a_owner")).status_code == 404


def test_without_the_service_the_routes_are_404() -> None:
    client, _ = make_client()
    assert client.get(OWNER, headers=auth("a_owner")).status_code == 404
    assert client.post(STAFF, json={"reason_text": "Check billing"}, headers=auth("a_owner")).status_code == 404


def test_the_today_line_for_the_owner_is_in_plain_words() -> None:
    from app.today.service import _summary

    text = _summary("support_asks", "", None)
    assert "Stack19 support" in text and "30 minutes" in text and "Support visits" in text
