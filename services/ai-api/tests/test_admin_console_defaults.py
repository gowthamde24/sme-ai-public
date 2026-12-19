"""Staff console P2-C: GET/POST /v1/admin/platform/signup-plan. Off (ADMIN_ACTIONS) = 404; what reaches the database; bodies checked (never a price); the database's refusals as API errors.
The rules themselves (owner only, PLAN, the step-up, an existing offered plan, today's plan kept on release, one staff-log row, a new workspace follows the row) are proved by
supabase/tests/database/432_console_p2_defaults.test.sql."""

# ruff: noqa: E501

from __future__ import annotations

from typing import Any

import pytest

from app.admin.plus import AdminPlusService, ConfirmMismatchError
from app.admin.service import NotStaffError, ReasonRequiredError, SecondConfirmRequiredError
from app.crm.repository import NotFoundError
from tests.fakes import auth, make_client

OK = {"reason_code": "other", "reason_text": "The owner decided this today", "confirm": "PLAN"}
PATH = "/v1/admin/platform/signup-plan"


class FakePlus:
    def __init__(self, fail: Exception | None = None) -> None:
        self.fail = fail
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def call(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((function, args))
        if self.fail:
            raise self.fail
        if function == "admin_signup_default_plan_get":
            return {"plan": "early_access", "offered": ["early_access", "free_trial"]}
        return {"plan": args.get("p_plan"), "from": "free_trial"}


def world(fail: Exception | None = None, *, actions: bool = True) -> tuple[Any, FakePlus]:
    repo = FakePlus(fail)
    client, _ = make_client(admin_plus=AdminPlusService(repo), admin_actions=actions, admin_analysis=True)  # type: ignore[arg-type]
    return client, repo


def test_off_means_the_routes_do_not_exist() -> None:
    client, repo = world(actions=False)
    h = auth("a_owner")
    assert client.get(PATH, headers=h).status_code == 404
    assert client.post(PATH, json={**OK, "plan": "early_access"}, headers=h).status_code == 404
    assert repo.calls == []


def test_the_read_and_the_switch_send_what_the_database_checks() -> None:
    client, repo = world()
    h = auth("a_owner")
    got = client.get(PATH, headers=h)
    assert (got.status_code, got.json()) == (200, {"plan": "early_access", "offered": ["early_access", "free_trial"]})
    assert repo.calls[-1] == ("admin_signup_default_plan_get", {})
    got = client.post(PATH, json={**OK, "plan": "early_access"}, headers=h)
    assert (got.status_code, got.json()) == (200, {"plan": "early_access", "from": "free_trial"})
    assert repo.calls[-1] == ("admin_signup_default_plan_set", {"p_plan": "early_access", "p_reason_code": "other", "p_reason_text": OK["reason_text"], "p_confirm": "PLAN"})


@pytest.mark.parametrize(
    "body",
    [
        OK,   # no plan
        {**OK, "plan": "Early Access"},
        {**OK, "plan": "e"},
        {**OK, "plan": "early_access", "price": 0},   # never a price
        {**OK, "plan": "early_access", "monthly_paise": 0},
        {"reason_code": "whim", "reason_text": "The owner decided", "confirm": "PLAN", "plan": "early_access"},
        {"reason_code": "other", "reason_text": "ab", "confirm": "PLAN", "plan": "early_access"},
    ],
)
def test_bad_bodies_never_reach_the_database(body: dict[str, Any]) -> None:
    client, repo = world()
    assert client.post(PATH, json=body, headers=auth("a_owner")).status_code == 422
    assert repo.calls == []


@pytest.mark.parametrize(
    ("err", "status", "code"),
    [
        (NotStaffError("SM941"), 403, "not_staff"),
        (SecondConfirmRequiredError("SM948"), 403, "second_confirm_required"),
        (ReasonRequiredError("SM946"), 422, "reason_required"),
        (ConfirmMismatchError("SM901"), 422, "confirm_mismatch"),
        (NotFoundError("23503"), 404, "not_found"),   # an unknown or not offered plan
    ],
)
def test_the_databases_refusals_become_api_errors(err: Exception, status: int, code: str) -> None:
    client, _ = world(err)
    got = client.post(PATH, json={**OK, "plan": "early_access"}, headers=auth("a_owner"))
    assert (got.status_code, got.json()["error"]["code"]) == (status, code)
