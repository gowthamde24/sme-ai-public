"""Staff console "Staff and the log" (PR-11): the staff role route (app/admin/console_staff.py), the staff log's filters and its CSV (app/admin/routes.py), and the stuck-refund release passing the staff
reason through. The rules themselves (owner only, the typed name, fresh code, never the owner or yourself, the filter words, one log row) are proved by supabase/tests/database/424_console_staff_log.test.sql."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest

from app.admin.plus import (
    AdminPlusService,
    LastOwnerError,
    NotAllowedTargetError,
    NothingToChangeError,
)
from app.admin.service import AdminService, AuditFilter, PostgrestAdminRepository
from app.credits.models import ReleaseIn, ReleaseOut
from tests.fakes import auth, make_client

S1 = uuid.UUID(int=11)
T1 = uuid.UUID(int=1)
OK = {"reason_code": "other", "reason_text": "Moves to billing work from Monday"}
NOW = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)


class FakePlus:
    def __init__(self, fail: Exception | None = None) -> None:
        self.fail = fail
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def call(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((function, args))
        if self.fail:
            raise self.fail
        return {"staff_id": str(S1), "name": "Anu Support", "role": args.get("p_role"), "active": True}


def plus_world(fail: Exception | None = None, *, actions: bool = True) -> tuple[Any, FakePlus]:
    repo = FakePlus(fail)
    client, _ = make_client(admin_plus=AdminPlusService(repo), admin_actions=actions, admin_analysis=False)  # type: ignore[arg-type]
    return client, repo


# ---------------------------------------------------------------------------------------------------- the staff role
def test_the_role_route_is_off_with_the_switch() -> None:
    client, repo = plus_world(actions=False)
    assert client.post(f"/v1/admin/staff/{S1}/role", json={**OK, "role": "finance", "confirm": "Anu Support"}, headers=auth("a_owner")).status_code == 404
    assert repo.calls == []


def test_the_role_route_sends_what_the_database_checks() -> None:
    client, repo = plus_world()
    h = auth("a_owner")
    r = client.post(f"/v1/admin/staff/{S1}/role", json={**OK, "role": "finance", "confirm": "Anu Support"}, headers=h)
    assert r.status_code == 200 and r.json()["role"] == "finance"
    assert repo.calls[-1] == ("admin_staff_role_set", {"p_staff_id": str(S1), "p_role": "finance", "p_reason_code": "other", "p_reason_text": OK["reason_text"], "p_confirm": "Anu Support"})
    for bad in ({**OK, "role": "owner"}, {**OK, "role": "boss"}, {"reason_code": "other", "reason_text": "x", "role": "viewer"}, {**OK}):
        assert client.post(f"/v1/admin/staff/{S1}/role", json=bad, headers=h).status_code == 422, bad
    assert len(repo.calls) == 1


@pytest.mark.parametrize(("exc", "status", "code"), [(LastOwnerError("SM902"), 409, "last_owner"), (NotAllowedTargetError("SM907"), 409, "not_allowed_target"), (NothingToChangeError("SM904"), 409, "already")])
def test_the_role_refusals(exc: Exception, status: int, code: str) -> None:
    client, _ = plus_world(exc)
    r = client.post(f"/v1/admin/staff/{S1}/role", json={**OK, "role": "viewer", "confirm": "Anu Support"}, headers=auth("a_owner"))
    assert (r.status_code, r.json()["error"]["code"]) == (status, code)


# ---------------------------------------------------------------------------------------------------- the staff log's filters and CSV
ITEM = {"id": str(uuid.UUID(int=3)), "at": NOW.isoformat(), "staff": {"id": str(S1), "name": "Anu Support"}, "action": "refund", "tenant_id": str(T1), "scope": None,
        "reason_code": "other", "reason_text": "=HYPERLINK(\"x\")", "target_kind": "invoice", "target_id": "refund-1", "customer_visible": False}


class FakeAdminRepo:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []
        self.truncated = False

    def audit(self, token: str, tenant_id: uuid.UUID | None, staff_id: uuid.UUID | None, limit: int, before: Any, filters: AuditFilter | None = None) -> dict[str, Any]:
        self.calls.append(("audit", (tenant_id, staff_id, limit, before, filters)))
        return {"items": [ITEM], "next": None}

    def audit_export(self, token: str, tenant_id: uuid.UUID | None, staff_id: uuid.UUID | None, filters: AuditFilter) -> dict[str, Any]:
        self.calls.append(("audit_export", (tenant_id, staff_id, filters)))
        flat = {k: v for k, v in ITEM.items() if k != "staff"} | {"staff_id": str(S1), "staff_name": "Anu Support"}
        return {"items": [flat], "truncated": self.truncated}


def admin_world(credits: Any = None) -> tuple[Any, FakeAdminRepo]:
    repo = FakeAdminRepo()
    client, _ = make_client(admin=AdminService(repo), credits=credits)  # type: ignore[arg-type]
    return client, repo


def test_the_audit_filters_reach_the_database_as_india_days() -> None:
    client, repo = admin_world()
    r = client.get(f"/v1/admin/audit?tenant_id={T1}&action=credit&action=refund&action=credit&from=2026-12-01&to=2026-12-02&target_kind=invoice", headers=auth("a_owner"))
    assert r.status_code == 200 and r.json()["items"][0]["action"] == "refund"
    f = repo.calls[-1][1][4]
    assert f == AuditFilter(actions=("credit", "refund"), start=datetime(2026, 12, 1).date(), end=datetime(2026, 12, 2).date(), target_kind="invoice")
    assert f.args() == {"p_actions": ["credit", "refund"], "p_from": "2026-12-01T00:00:00+05:30", "p_to": "2026-12-03T00:00:00+05:30", "p_target_kind": "invoice"}   # the end day is included
    client.get("/v1/admin/audit", headers=auth("a_owner"))
    assert repo.calls[-1][1][4].empty


@pytest.mark.parametrize("query", ["action=Not%20a%20word", "action=x", "target_kind=Bad-Kind", "from=2026-12-05&to=2026-12-01", "from=yesterday"])
def test_bad_filters_are_refused_before_the_database(query: str) -> None:
    client, repo = admin_world()
    r = client.get(f"/v1/admin/audit?{query}", headers=auth("a_owner"))
    assert r.status_code == 422, query
    assert client.get(f"/v1/admin/audit.csv?{query}", headers=auth("a_owner")).status_code == 422
    assert repo.calls == []


def test_without_a_filter_the_database_call_is_the_old_five_parameter_call() -> None:
    seen: list[dict[str, Any]] = []

    class Rpc:
        def object(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
            seen.append(args)
            return {"items": [], "next": None}

    repo = PostgrestAdminRepository("http://db.invalid", "anon")
    repo._rpc = Rpc()  # type: ignore[assignment]
    repo.audit("t", None, None, 50, None)
    repo.audit("t", None, None, 50, None, AuditFilter())
    assert [set(a) for a in seen] == [{"p_tenant_id", "p_staff_id", "p_limit", "p_before_at", "p_before_id"}] * 2   # works before and after the migration
    repo.audit("t", None, None, 50, None, AuditFilter(actions=("refund",)))
    assert seen[-1]["p_actions"] == ["refund"] and seen[-1]["p_from"] is None


def test_the_csv_carries_the_list_fields_defused() -> None:
    client, repo = admin_world()
    r = client.get("/v1/admin/audit.csv?action=refund&from=2026-12-01", headers=auth("a_owner"))
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv") and r.headers["x-truncated"] == "false"
    lines = r.text.splitlines()
    assert lines[0] == "at,staff_name,staff_id,action,tenant_id,scope,reason_code,reason_text,target_kind,target_id,customer_visible"
    assert '"\'=HYPERLINK(""x"")"' in lines[1] and '"refund"' in lines[1]
    assert repo.calls[-1] == ("audit_export", (None, None, AuditFilter(actions=("refund",), start=datetime(2026, 12, 1).date())))
    repo.truncated = True
    assert client.get("/v1/admin/audit.csv", headers=auth("a_owner")).headers["x-truncated"] == "true"


# ---------------------------------------------------------------------------------------------------- the stuck-refund release
def test_the_release_route_passes_the_staff_reason_through() -> None:
    got: list[ReleaseIn] = []

    class Credits:
        def release_refund(self, token: str, tenant_id: uuid.UUID, order_id: str, body: ReleaseIn) -> ReleaseOut:
            got.append(body)
            return ReleaseOut(released=True, order_id=order_id)

    client, _ = admin_world(Credits())
    r = client.post(f"/v1/admin/businesses/{T1}/topups/order_SL0000001/refund/release", json={"reason_code": "billing_dispute", "reason_text": "Cashfree has no such refund"}, headers=auth("a_owner"))
    assert r.status_code == 200 and r.json()["released"] is True
    assert got == [ReleaseIn(reason_code="billing_dispute", reason_text="Cashfree has no such refund")]
