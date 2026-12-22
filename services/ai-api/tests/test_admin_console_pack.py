"""Staff console P2-B: POST /v1/admin/businesses/{t}/pack. Off (ADMIN_ACTIONS) = 404; what reaches the database (the screens' `other` as the generic pack); the answer in the screens' ids;
the database's refusals as API errors. The rules themselves (owner or support, PACK, the fresh code, the shop's own pack rules and refusals, the same rows as the shop's own change, the staff-log row)
are proved by supabase/tests/database/431_console_p2_pack.test.sql."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.admin.plus import AdminPlusService, ConfirmMismatchError
from app.admin.service import NotStaffError, ReasonRequiredError, SecondConfirmRequiredError
from app.crm.repository import NotFoundError
from app.packs.errors import PackUnavailableError
from tests.fakes import auth, make_client

T1 = uuid.UUID(int=1)
OK = {"reason_code": "customer_asked", "reason_text": "The owner asked us on the phone", "confirm": "PACK"}
PATH = f"/v1/admin/businesses/{T1}/pack"


class FakePlus:
    def __init__(self, fail: Exception | None = None, answer: dict[str, Any] | None = None) -> None:
        self.fail = fail
        self.answer = answer or {"changed": True, "pack": "clinic", "version": 3, "source": "owner", "from": "textiles"}
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def call(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((function, args))
        if self.fail:
            raise self.fail
        return self.answer


def world(fail: Exception | None = None, *, actions: bool = True, answer: dict[str, Any] | None = None) -> tuple[Any, FakePlus]:
    repo = FakePlus(fail, answer)
    client, _ = make_client(admin_plus=AdminPlusService(repo), admin_actions=actions, admin_analysis=True)  # type: ignore[arg-type]
    return client, repo


def test_off_means_the_route_does_not_exist() -> None:
    client, repo = world(actions=False)
    assert client.post(PATH, json={**OK, "pack": "clinic"}, headers=auth("a_owner")).status_code == 404
    assert repo.calls == []


def test_the_change_sends_what_the_database_checks() -> None:
    client, repo = world()
    got = client.post(PATH, json={**OK, "pack": "clinic"}, headers=auth("a_owner"))
    assert got.status_code == 200
    assert repo.calls[-1] == ("admin_business_pack_set", {"p_tenant_id": str(T1), "p_pack": "clinic", "p_reason_code": "customer_asked", "p_reason_text": OK["reason_text"], "p_confirm": "PACK"})
    assert got.json() == {"changed": True, "pack": "clinic", "from": "textiles", "version": 3}


def test_other_is_the_generic_pack_both_ways() -> None:
    client, repo = world(answer={"changed": True, "pack": "general_business", "version": 1, "source": "owner", "from": "general_business"})
    got = client.post(PATH, json={**OK, "pack": "other"}, headers=auth("a_owner"))
    assert repo.calls[-1][1]["p_pack"] == "general_business"
    assert (got.json()["pack"], got.json()["from"]) == ("other", "other")


def test_the_same_type_again_says_nothing_changed() -> None:
    client, _ = world(answer={"changed": False, "pack": "clinic", "version": 3, "source": "owner", "from": "clinic"})
    assert client.post(PATH, json={**OK, "pack": "clinic"}, headers=auth("a_owner")).json()["changed"] is False


@pytest.mark.parametrize(
    "body",
    [
        OK,   # no pack
        {**OK, "pack": "Clinic"},
        {**OK, "pack": "c"},
        {**OK, "pack": "clinic; drop"},
        {**OK, "pack": "clinic", "name": "x"},   # nothing else is changed here
        {"reason_code": "whim", "reason_text": "The owner asked", "confirm": "PACK", "pack": "clinic"},
        {"reason_code": "other", "reason_text": "ab", "confirm": "PACK", "pack": "clinic"},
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
        (PackUnavailableError("SM702"), 422, "validation_error"),
        (NotFoundError("23503"), 404, "not_found"),
    ],
)
def test_the_databases_refusals_become_api_errors(err: Exception, status: int, code: str) -> None:
    client, _ = world(err)
    got = client.post(PATH, json={**OK, "pack": "clinic"}, headers=auth("a_owner"))
    assert (got.status_code, got.json()["error"]["code"]) == (status, code)


def test_the_database_names_sm702_as_the_pack_refusal() -> None:
    from app.admin.plus import PLUS_ERRORS

    assert PLUS_ERRORS["SM702"] is PackUnavailableError
