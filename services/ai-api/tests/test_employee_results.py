# ruff: noqa: E501
"""GET /employees/results: who reads it, the two switches, and that nothing is made up. The counting is proved in supabase/tests/database/487."""

from __future__ import annotations

import dataclasses
import uuid
from typing import Any

import pytest

from app.employees.repository import EmployeeRepository
from tests.fakes import TENANT_A, TENANT_B, auth, make_client

URL = f"/v1/tenants/{TENANT_A.id}/employees/results"
DAY = {"calls_answered": 4, "visits_booked": 1, "call_backs": 2, "not_answered": 3, "average_seconds": None}


def row(name: str, main: bool) -> dict[str, Any]:
    return {"employee_id": name, "is_default": main, "today": DAY, "days_7": DAY, "days_30": DAY}


ON = object()   # the service of the questions, when its switch is on


class Repo:
    def __init__(self) -> None:
        self.calls: list[tuple[str, ...]] = []

    def results(self, token: str, tenant: uuid.UUID) -> dict[str, Any]:
        self.calls.append((token, str(tenant)))
        return {"employees": [row("main", True), row("copy", False)]}


def client(*, asked: Any = ON, **kw: Any) -> tuple[Any, Repo]:
    repo = Repo()
    made, _ = make_client(**{"employees": repo, "employee_copy": True, **kw})
    app: Any = made.app
    app.state.runtime = dataclasses.replace(app.state.runtime, not_answered=asked)
    return made, repo


@pytest.mark.parametrize("role", ["a_owner", "a_admin", "a_sales", "a_viewer"])
def test_every_member_reads_it_with_their_own_token(role: str) -> None:
    c, repo = client()
    got = c.get(URL, headers=auth(role))
    assert got.status_code == 200 and got.json() == {"employees": [row("main", True), row("copy", False)]}
    assert got.headers["cache-control"] == "no-store" and len(repo.calls) == 1 and repo.calls[0][1] == str(TENANT_A.id)


def test_another_business_and_nobody_get_nothing() -> None:
    c, repo = client()
    assert c.get(URL).status_code == 401
    assert c.get(URL.replace(str(TENANT_A.id), str(TENANT_B.id)), headers=auth("a_owner")).status_code in (403, 404)
    assert repo.calls == []


def test_without_the_employees_it_is_not_there() -> None:
    c, repo = client(employees=None)
    assert c.get(URL, headers=auth("a_owner")).status_code == 404 and repo.calls == []


def test_without_the_copies_only_the_main_assistant_is_answered() -> None:
    c, _ = client(employee_copy=False)
    assert c.get(URL, headers=auth("a_owner")).json() == {"employees": [row("main", True)]}


def test_without_the_questions_their_number_is_null_and_not_0() -> None:
    c, _ = client(asked=None)
    for employee in c.get(URL, headers=auth("a_owner")).json()["employees"]:
        for period in ("today", "days_7", "days_30"):
            assert employee[period] == {**DAY, "not_answered": None}


def test_the_database_is_asked_for_this_business() -> None:
    asked: list[Any] = []

    class Rpc:
        def object(self, *args: Any) -> dict[str, Any]:
            asked.append(args)
            return {"employees": []}

    assert EmployeeRepository("", "", rpc=Rpc()).results("tok", TENANT_A.id) == {"employees": []}   # type: ignore[arg-type]
    assert asked == [("tok", "employee_results", {"p_tenant_id": str(TENANT_A.id)})]
