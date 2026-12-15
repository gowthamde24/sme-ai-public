"""The real-data door, option A (app/real_data_door): the status for any member, the Owner's four ticks, the closed refusals; and the sign-up's optional ad-measurement tick."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

from app.crm.repository import DoorReviewRequired, DoorUnavailable, InvalidValueError
from tests.fakes import TENANT_A, TENANT_B, auth, make_client
from tests.today_fakes import FakeTodayRepository


class Door(FakeTodayRepository):
    def __init__(self) -> None:
        super().__init__()
        self.accepted: list[tuple[uuid.UUID, str, list[bool]]] = []
        self.refuse: Exception | None = None

    def door_status(self, token: str, tenant_id: uuid.UUID) -> Any:
        return {"open": bool(self.accepted), "available": True, "statements_version": "v1", "accepted_version": None, "accepted_at": None, "needs_special_review": False, "can_accept": True}

    def door_accept(self, token: str, tenant_id: uuid.UUID, version: str, ticks: list[bool]) -> Any:
        if self.refuse is not None:
            raise self.refuse
        self.accepted.append((tenant_id, version, ticks))
        return {"open": True, "available": True, "statements_version": version}


def url(tenant: Any = TENANT_A) -> str:
    return f"/v1/tenants/{tenant.id}/real-data-door"


def test_any_member_reads_the_status_and_a_stranger_gets_nothing() -> None:
    client, _ = make_client(today=Door())
    assert client.get(url(), headers=auth("a_owner")).json()["statements_version"] == "v1"
    assert client.get(url(), headers=auth("a_viewer")).status_code == 200
    assert client.get(url(TENANT_B), headers=auth("a_owner")).status_code == 404


def test_only_the_owner_ticks_and_all_four_are_needed() -> None:
    today = Door()
    client, _ = make_client(today=today)
    ok = {"version": "v1", "ticks": [True, True, True, True]}
    assert client.post(url() + "/accept", headers=auth("a_admin"), json=ok).status_code == 403
    assert client.post(url() + "/accept", headers=auth("a_owner"), json={"version": "v1", "ticks": [True, True, True, False]}).status_code == 422
    assert client.post(url() + "/accept", headers=auth("a_owner"), json={"version": "v1", "ticks": [True, True, True]}).status_code == 422
    assert not today.accepted
    done = client.post(url() + "/accept", headers=auth("a_owner"), json=ok)
    assert done.status_code == 200 and done.json()["open"] is True and today.accepted == [(TENANT_A.id, "v1", [True, True, True, True])]


def test_the_closed_refusals_have_their_own_words() -> None:
    today = Door()
    client, _ = make_client(today=today)
    ok = {"version": "v1", "ticks": [True, True, True, True]}
    for error, code in ((DoorUnavailable("SM402"), "door_unavailable"), (DoorReviewRequired("SM816"), "door_review_required"), (InvalidValueError("22023"), "door_words_changed")):
        today.refuse = error
        answer = client.post(url() + "/accept", headers=auth("a_owner"), json=ok)
        assert answer.status_code == 409 and answer.json()["error"]["code"] == code
