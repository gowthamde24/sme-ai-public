"""Staff console P1, PR-9: POST /v1/admin/businesses/{t}/profile. Off (ADMIN_ACTIONS) = 404; only the fields sent reach the database; billing is all five; the database's refusals as API errors.
The rules themselves (role, reason, closed keys, the shop's own checks, the same rows as the shop's functions, the staff-log row) are proved by supabase/tests/database/425_console_profile_fix.test.sql."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.admin.plus import AdminPlusService
from app.admin.service import AccessRequiredError, ReasonRequiredError
from app.crm.repository import NotFoundError
from tests.fakes import auth, make_client

T1 = uuid.UUID(int=1)
OK = {"reason_code": "customer_asked", "reason_text": "The owner asked us on the phone"}
BILLING = {"legal_name": "Lakshmi Silks Pvt Ltd", "address": "12 Brodipet", "city": "Guntur", "state_code": "37", "pin": "522002"}
PATH = f"/v1/admin/businesses/{T1}/profile"


class FakePlus:
    def __init__(self, fail: Exception | None = None) -> None:
        self.fail = fail
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def call(self, token: str, function: str, args: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((function, args))
        if self.fail:
            raise self.fail
        return {"changed": ["name"]}


def world(fail: Exception | None = None, *, actions: bool = True) -> tuple[Any, FakePlus]:
    repo = FakePlus(fail)
    client, _ = make_client(admin_plus=AdminPlusService(repo), admin_actions=actions, admin_analysis=True)  # type: ignore[arg-type]
    return client, repo


def test_off_means_the_route_does_not_exist() -> None:
    client, repo = world(actions=False)
    assert client.post(PATH, json={**OK, "name": "Lakshmi Silks"}, headers=auth("a_owner")).status_code == 404
    assert repo.calls == []


def test_only_the_fields_sent_reach_the_database() -> None:
    client, repo = world()
    h = auth("a_owner")
    assert client.post(PATH, json={**OK, "name": "Lakshmi Silks", "city": "Guntur"}, headers=h).status_code == 200
    assert repo.calls[-1] == ("admin_profile_fix", {"p_tenant_id": str(T1), "p_patch": {"name": "Lakshmi Silks", "city": "Guntur"}, "p_reason_code": "customer_asked", "p_reason_text": OK["reason_text"]})
    assert client.post(PATH, json={**OK, "gstin": None, "city": None}, headers=h).status_code == 200   # null clears, as the shop's own
    assert repo.calls[-1][1]["p_patch"] == {"gstin": None, "city": None}
    assert client.post(PATH, json={**OK, "billing": {**BILLING, "pin": None}}, headers=h).status_code == 200
    assert repo.calls[-1][1]["p_patch"] == {"billing": {**BILLING, "pin": None}}


@pytest.mark.parametrize(
    "body",
    [
        OK,   # nothing to change
        {**OK, "name": None},   # a business always has a name
        {**OK, "name": ""},
        {**OK, "type": "salon"},   # the business type is P2
        {**OK, "phone": "+00 90000 20001"},
        {**OK, "billing": None},
        {**OK, "billing": {k: v for k, v in BILLING.items() if k != "pin"}},   # all five at once
        {**OK, "billing": {**BILLING, "gstin": "x"}},
        {**OK, "billing": {**BILLING, "state_code": "40"}},
        {"reason_code": "whim", "reason_text": "The owner asked", "name": "A"},
        {"reason_code": "other", "reason_text": "ab", "name": "A"},
    ],
)
def test_bad_bodies_never_reach_the_database(body: dict[str, Any]) -> None:
    client, repo = world()
    assert client.post(PATH, json=body, headers=auth("a_owner")).status_code == 422
    assert repo.calls == []


@pytest.mark.parametrize(
    ("err", "status", "code"),
    [
        (ReasonRequiredError("SM946"), 422, "reason_required"),
        (NotFoundError("23503"), 404, "not_found"),
    ],
)
def test_the_databases_refusals_become_api_errors(err: Exception, status: int, code: str) -> None:
    client, _ = world(err)
    got = client.post(PATH, json={**OK, "name": "Lakshmi Silks"}, headers=auth("a_owner"))
    assert (got.status_code, got.json()["error"]["code"]) == (status, code)


# ---- the prefill read (P1 follow-up, migration 20261231998520): GET /v1/admin/businesses/{t}/billing-details?access_id=
# The grant, the roles, another business and the one read row are proved by supabase/tests/database/429_console_p1_followup.test.sql.
READ = f"/v1/admin/businesses/{T1}/billing-details"


def test_the_billing_read_is_off_with_the_buttons() -> None:
    client, repo = world(actions=False)
    assert client.get(f"{READ}?access_id={uuid.uuid4()}", headers=auth("a_owner")).status_code == 404
    assert repo.calls == []


def test_the_billing_read_needs_the_business_access_and_passes_it_on() -> None:
    client, repo = world()
    acc = uuid.uuid4()
    assert client.get(f"{READ}?access_id={acc}", headers=auth("a_owner")).status_code == 200
    assert repo.calls[-1] == ("admin_business_billing_details", {"p_tenant_id": str(T1), "p_access_id": str(acc)})
    assert client.get(READ, headers=auth("a_owner")).status_code == 422   # the access is required
    assert client.get(f"{READ}?access_id=not-an-id", headers=auth("a_owner")).status_code == 422
    assert len(repo.calls) == 1


def test_the_billing_read_without_a_live_access_is_403() -> None:
    client, _ = world(AccessRequiredError("SM944"))
    got = client.get(f"{READ}?access_id={uuid.uuid4()}", headers=auth("a_owner"))
    assert (got.status_code, got.json()["error"]["code"]) == (403, "access_required")
