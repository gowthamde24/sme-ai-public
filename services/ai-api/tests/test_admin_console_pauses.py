"""Staff pauses (PR-6, app/admin/console_pauses.py): behind ADMIN_ACTIONS (off = 404), the body checked, the database's refusals as API errors. The rules themselves (role, second factor,
reason, the same writes as the shop's own pause, one staff-log row, the shop's resume) are proved by supabase/tests/database/422_console_staff_pauses.test.sql."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

from app.admin.plus import AdminPlusService
from app.admin.service import AccessRequiredError, NotStaffError
from app.crm.repository import NotFoundError
from app.tenancy.repository import Forbidden, InvalidInput
from tests.fakes import auth, make_client

T1 = uuid.UUID(int=1)
ROW = uuid.UUID(int=7)
BODY = {"kind": "outreach_batch", "id": str(ROW), "reason_code": "incident", "reason_text": "The list was calling the same people again and again"}
KINDS = ("lead_source", "sheet_link", "crm_push", "webhook", "campaign", "outreach_batch", "outreach_rule", "task")


class FakePlus:
    def __init__(self, fail: Exception | None = None) -> None:
        self.fail = fail
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def call(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((function, args))
        if self.fail:
            raise self.fail
        if function == "admin_business_pausable":
            return {k: [] for k in KINDS}
        return {"kind": args["p_kind"], "id": args["p_id"], "paused": True}


def world(fail: Exception | None = None, *, actions: bool = True) -> tuple[Any, FakePlus]:
    repo = FakePlus(fail)
    client, _ = make_client(admin_plus=AdminPlusService(repo), admin_actions=actions, admin_analysis=True)  # type: ignore[arg-type]
    return client, repo


def test_off_switch_means_the_route_does_not_exist() -> None:
    client, repo = world(actions=False)
    assert client.post(f"/v1/admin/businesses/{T1}/pause", json=BODY, headers=auth("a_owner")).status_code == 404
    assert repo.calls == []


def test_every_kind_is_sent_as_the_database_checks_it() -> None:
    client, repo = world()
    h = auth("a_owner")
    for kind in KINDS:
        r = client.post(f"/v1/admin/businesses/{T1}/pause", json={**BODY, "kind": kind}, headers=h)
        assert r.status_code == 200 and r.json() == {"kind": kind, "id": str(ROW), "paused": True}, kind
        assert repo.calls[-1] == ("admin_pause", {"p_tenant_id": str(T1), "p_kind": kind, "p_id": str(ROW), "p_reason_code": "incident", "p_reason_text": BODY["reason_text"]})


def test_bad_bodies_never_reach_the_database() -> None:
    client, repo = world()
    h = auth("a_owner")
    for bad in ({"kind": "resume"}, {"kind": "assistant"}, {"id": "row-7"}, {"reason_text": "x"}, {"reason_code": "whim"}, {"extra": 1}):
        assert client.post(f"/v1/admin/businesses/{T1}/pause", json={**BODY, **bad}, headers=h).status_code == 422, bad
    no_id = {k: v for k, v in BODY.items() if k != "id"}
    assert client.post(f"/v1/admin/businesses/{T1}/pause", json=no_id, headers=h).status_code == 422
    assert repo.calls == []


def test_the_databases_refusals_are_api_errors() -> None:
    h = auth("a_owner")
    for exc, status in ((NotFoundError("23503"), 404), (InvalidInput("22023"), 422), (Forbidden("42501"), 403), (NotStaffError("SM941"), 403)):
        client, _ = world(exc)
        assert client.post(f"/v1/admin/businesses/{T1}/pause", json=BODY, headers=h).status_code == status, exc


def test_the_list_of_what_can_be_paused_is_read_under_the_reason_grant() -> None:
    client, repo = world()
    h = auth("a_owner")
    access = uuid.UUID(int=9)
    r = client.get(f"/v1/admin/businesses/{T1}/pausable", params={"access_id": str(access)}, headers=h)
    assert r.status_code == 200 and sorted(r.json()) == sorted(KINDS)
    assert repo.calls[-1] == ("admin_business_pausable", {"p_tenant_id": str(T1), "p_access_id": str(access)})
    assert client.get(f"/v1/admin/businesses/{T1}/pausable", headers=h).status_code == 422   # no grant id, no read
    assert client.get(f"/v1/admin/businesses/{T1}/pausable", params={"access_id": "grant"}, headers=h).status_code == 422
    assert len(repo.calls) == 1
    no_grant, _ = world(AccessRequiredError("SM944"))
    got = no_grant.get(f"/v1/admin/businesses/{T1}/pausable", params={"access_id": str(access)}, headers=h)
    assert got.status_code == 403 and got.json()["error"]["code"] == "access_required"
    off, off_repo = world(actions=False)
    assert off.get(f"/v1/admin/businesses/{T1}/pausable", params={"access_id": str(access)}, headers=h).status_code == 404 and off_repo.calls == []
