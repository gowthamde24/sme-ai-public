"""More views of a business (staff console P2-A, app/admin/console_more.py): behind ADMIN_ACTIONS (off = 404), the grant id checked, the database's refusals as API errors. The rules
themselves (role, second factor, the 15-minute grant, the groups and their keys, no e-mail or phone, one read row the shop does not see) are proved by
supabase/tests/database/429_console_p2_views.test.sql."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

from app.admin.plus import AdminPlusService
from app.admin.service import AccessRequiredError, NotStaffError
from app.logging_safety import redact_path
from app.tenancy.repository import Forbidden
from tests.fakes import auth, make_client

T1 = uuid.UUID(int=1)
ACCESS = uuid.UUID(int=9)
GROUPS = ("voices", "pronunciations", "jobs", "employees", "knowledge", "imports", "exports", "marketing_consent", "push", "live_takeover")


class FakePlus:
    def __init__(self, fail: Exception | None = None) -> None:
        self.fail = fail
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def call(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((function, args))
        if self.fail:
            raise self.fail
        return {g: {} for g in GROUPS}


def world(fail: Exception | None = None, *, actions: bool = True) -> tuple[Any, FakePlus]:
    repo = FakePlus(fail)
    client, _ = make_client(admin_plus=AdminPlusService(repo), admin_actions=actions, admin_analysis=True)  # type: ignore[arg-type]
    return client, repo


def test_the_more_views_are_read_under_the_reason_grant() -> None:
    client, repo = world()
    h = auth("a_owner")
    r = client.get(f"/v1/admin/businesses/{T1}/more", params={"access_id": str(ACCESS)}, headers=h)
    assert r.status_code == 200 and sorted(r.json()) == sorted(GROUPS)
    assert repo.calls == [("admin_business_more", {"p_tenant_id": str(T1), "p_access_id": str(ACCESS)})]


def test_no_grant_id_never_reaches_the_database() -> None:
    client, repo = world()
    h = auth("a_owner")
    assert client.get(f"/v1/admin/businesses/{T1}/more", headers=h).status_code == 422
    assert client.get(f"/v1/admin/businesses/{T1}/more", params={"access_id": "grant"}, headers=h).status_code == 422
    assert client.get("/v1/admin/businesses/shop/more", params={"access_id": str(ACCESS)}, headers=h).status_code == 422
    assert repo.calls == []


def test_the_databases_refusals_are_api_errors() -> None:
    h = auth("a_owner")
    no_grant, _ = world(AccessRequiredError("SM944"))
    got = no_grant.get(f"/v1/admin/businesses/{T1}/more", params={"access_id": str(ACCESS)}, headers=h)
    assert got.status_code == 403 and got.json()["error"]["code"] == "access_required"
    for exc in (Forbidden("42501"), NotStaffError("SM941")):
        client, _ = world(exc)
        assert client.get(f"/v1/admin/businesses/{T1}/more", params={"access_id": str(ACCESS)}, headers=h).status_code == 403, exc


def test_off_switch_means_the_route_does_not_exist() -> None:
    client, repo = world(actions=False)
    assert client.get(f"/v1/admin/businesses/{T1}/more", params={"access_id": str(ACCESS)}, headers=auth("a_owner")).status_code == 404
    assert repo.calls == []


def test_the_route_word_survives_log_redaction() -> None:
    assert redact_path(f"/v1/admin/businesses/{T1}/more") == f"/v1/admin/businesses/{T1}/more"
