"""Staff console P1, PR-10: the terms gate, the two billing switches and a plan's allowances. Off (ADMIN_ACTIONS) = 404; bodies checked; what reaches the database; its refusals as API errors.
The rules themselves (owner only, the typed words, the step-up, the same rows as the operator's functions, the staff-log rows) are proved by supabase/tests/database/426_console_platform_settings.test.sql."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any

import pytest

from app.admin.plus import AdminPlusService, ConfirmMismatchError
from app.admin.service import ReasonRequiredError, SecondConfirmRequiredError
from app.crm.repository import NotFoundError
from tests.fakes import auth, make_client

OK = {"reason_code": "other", "reason_text": "The owner decided this today"}


class FakePlus:
    def __init__(self, fail: Exception | None = None) -> None:
        self.fail = fail
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def call(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((function, args))
        if self.fail:
            raise self.fail
        return {"ok": True}


def world(fail: Exception | None = None, *, actions: bool = True) -> tuple[Any, FakePlus]:
    repo = FakePlus(fail)
    client, _ = make_client(admin_plus=AdminPlusService(repo), admin_actions=actions, admin_analysis=True)  # type: ignore[arg-type]
    return client, repo


def test_off_means_the_routes_do_not_exist() -> None:
    client, repo = world(actions=False)
    h = auth("a_owner")
    for path, body in (("/v1/admin/settings/terms", {**OK, "enabled": True, "confirm": "TERMS"}),
                       ("/v1/admin/settings/billing-switch", {**OK, "key": "billing_enforced", "enabled": True, "confirm": "BILLING_ENFORCED"}),
                       ("/v1/admin/settings/plan-allowance", {**OK, "plan": "early_access", "call_minutes": 90, "messages": 400, "confirm": "ALLOWANCE"})):
        assert client.post(path, json=body, headers=h).status_code == 404, path
    assert repo.calls == []


def test_the_settings_send_what_the_database_checks() -> None:
    client, repo = world()
    h = auth("a_owner")
    assert client.post("/v1/admin/settings/terms", json={**OK, "enabled": True, "confirm": "TERMS"}, headers=h).status_code == 200
    assert repo.calls[-1] == ("admin_terms_required_set", {"p_enabled": True, "p_reason_code": "other", "p_reason_text": OK["reason_text"], "p_confirm": "TERMS"})
    assert client.post("/v1/admin/settings/billing-switch", json={**OK, "key": "lapse_erasure", "enabled": False, "confirm": "LAPSE_ERASURE"}, headers=h).status_code == 200
    assert repo.calls[-1] == ("admin_billing_switch_set", {"p_key": "lapse_erasure", "p_enabled": False, "p_reason_code": "other", "p_reason_text": OK["reason_text"], "p_confirm": "LAPSE_ERASURE"})
    assert client.post("/v1/admin/settings/plan-allowance", json={**OK, "plan": "early_access", "call_minutes": 90, "messages": 400, "confirm": "ALLOWANCE"}, headers=h).status_code == 200
    assert repo.calls[-1] == ("admin_plan_allowance_set", {"p_plan": "early_access", "p_call_minutes": 90, "p_messages": 400, "p_reason_code": "other", "p_reason_text": OK["reason_text"], "p_confirm": "ALLOWANCE"})


@pytest.mark.parametrize(
    ("path", "body"),
    [
        ("/v1/admin/settings/terms", {**OK, "confirm": "TERMS"}),   # on or off is needed
        ("/v1/admin/settings/terms", {"reason_code": "other", "reason_text": "ab", "enabled": True, "confirm": "TERMS"}),
        ("/v1/admin/settings/billing-switch", {**OK, "key": "outbox_enabled", "enabled": True, "confirm": "OUTBOX_ENABLED"}),   # only the two billing switches
        ("/v1/admin/settings/billing-switch", {**OK, "enabled": True, "confirm": "BILLING_ENFORCED"}),
        ("/v1/admin/settings/plan-allowance", {**OK, "plan": "early_access", "call_minutes": 100001, "messages": 400, "confirm": "ALLOWANCE"}),
        ("/v1/admin/settings/plan-allowance", {**OK, "plan": "early_access", "call_minutes": 90, "messages": -1, "confirm": "ALLOWANCE"}),
        ("/v1/admin/settings/plan-allowance", {**OK, "plan": "Early Access", "call_minutes": 90, "messages": 400, "confirm": "ALLOWANCE"}),
        ("/v1/admin/settings/plan-allowance", {**OK, "plan": "early_access", "call_minutes": 90, "messages": 400, "price": 1, "confirm": "ALLOWANCE"}),   # never a price
    ],
)
def test_bad_bodies_never_reach_the_database(path: str, body: dict[str, Any]) -> None:
    client, repo = world()
    assert client.post(path, json=body, headers=auth("a_owner")).status_code == 422
    assert repo.calls == []


@pytest.mark.parametrize(
    ("err", "status", "code"),
    [
        (SecondConfirmRequiredError("SM948"), 403, "second_confirm_required"),
        (ReasonRequiredError("SM946"), 422, "reason_required"),
        (ConfirmMismatchError("SM901"), 422, "confirm_mismatch"),
        (NotFoundError("23503"), 404, "not_found"),
    ],
)
def test_the_databases_refusals_become_api_errors(err: Exception, status: int, code: str) -> None:
    client, _ = world(err)
    got = client.post("/v1/admin/settings/billing-switch", json={**OK, "key": "billing_enforced", "enabled": True, "confirm": "BILLING_ENFORCED"}, headers=auth("a_owner"))
    assert (got.status_code, got.json()["error"]["code"]) == (status, code)
