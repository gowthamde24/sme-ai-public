"""An employee that calls people the owner chose (docs/contracts/outgoing-employee.md): the goal's refusals, the call list's roles and readiness, the Indian-mobile and do-not-call rules, the cap, the agreement, and that
nothing is ever started while calling is off (it is off, and not wired to a dialer)."""

# ruff: noqa: E501

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import pytest

from app.outgoing import goal as goals
from app.outgoing.repository import OutgoingRefused
from app.outgoing.service import OutgoingService
from app.suppression.keys import KeyRing, KeyVersion
from tests.fakes import TENANT_A, auth, make_client
from tests.test_employees_routes import FakeEmployees

EID = uuid.uuid4()
BASE = f"/v1/tenants/{TENANT_A.id}/employees/{EID}/call-list"
EMP = f"/v1/tenants/{TENANT_A.id}/employees/{EID}"
AGREED_ON = dt.date.today() - dt.timedelta(days=10)   # relative: an agreement older than a year or dated in the future is refused
AGREED = {"how": "in_person", "agreed_on": AGREED_ON.isoformat(), "words": "He said call him about the party"}


class Repo:
    def __init__(self) -> None:
        self.rows: dict[str, dict[str, Any]] = {}
        self.refuse: str | None = None
        self.added: list[tuple[Any, ...]] = []

    def people(self, token: str, tenant: uuid.UUID, employee: uuid.UUID) -> list[dict[str, Any]]:
        return list(self.rows.values())

    def add(self, token: str, tenant: uuid.UUID, employee: uuid.UUID, person: uuid.UUID, contact: uuid.UUID | None, name: str, phone: str, key: str, how: str | None, on: dt.date | None, words: str | None) -> dict[str, Any]:
        if self.refuse:
            raise OutgoingRefused({"too_many_people": "53400", "already_on_the_list": "23505"}[self.refuse])
        self.added.append((contact, name, phone, key, how, on, words))
        row = {"id": str(person), "contact_id": str(contact) if contact else None, "name": name, "phone_hint": "••••" + phone[-4:], "agreement": {"how": how, "agreed_on": str(on), "words": words} if how else None, "do_not_call": False, "no_phone": False, "result": None}
        self.rows[str(person)] = row
        return row

    def agree(self, token: str, tenant: uuid.UUID, employee: uuid.UUID, person: uuid.UUID, how: str | None, on: dt.date | None, words: str | None) -> dict[str, Any]:
        row = self.rows[str(person)]
        row["agreement"] = {"how": how, "agreed_on": str(on) if on else None, "words": words} if how or on or words else None
        return row

    def remove(self, token: str, tenant: uuid.UUID, employee: uuid.UUID, person: uuid.UUID) -> bool:
        return self.rows.pop(str(person), None) is not None


class RepoWithGoal(Repo):
    def goal(self, token: str, tenant: uuid.UUID, employee: uuid.UUID) -> str | None:
        return self.goal_value

    goal_value: str | None = None

    def set_goal(self, token: str, tenant: uuid.UUID, employee: uuid.UUID, goal: str | None) -> str | None:
        self.goal_value = goal
        return goal


CONTACTS = {"c1": {"full_name": "Ravi Kumar", "phone": "98480 12345"}, "c2": {"full_name": "Lakshmi", "phone": "+1 415 555 0100"}, "c3": {"full_name": "No Phone", "phone": None}}


_ids = {k: str(uuid.uuid4()) for k in CONTACTS}
CONTACTS_BY_ID = {_ids[k]: v for k, v in CONTACTS.items()}


def world2(calling_on: bool = False, ring: bool = True) -> tuple[Any, RepoWithGoal, FakeEmployees]:
    repo = RepoWithGoal()
    key_ring = KeyRing(current=KeyVersion(1, b"k" * 32)) if ring else None
    svc = OutgoingService(repo, key_ring, calling_on, lambda token, tenant, cid: CONTACTS_BY_ID.get(str(cid)))  # type: ignore[arg-type,return-value]
    emps = FakeEmployees()
    client, _ = make_client(employees=emps, outgoing=svc)
    return client, repo, emps


@pytest.mark.parametrize("goal,why", [("hi", "too_short"), ("x" * 301, "too_long"), ("tell him the price is cheaper today", "not_allowed"), ("remind him about the overdue dues", "not_allowed"), ("ask for his OTP", "not_allowed"),
                                      ("say we will go to the police", "not_allowed"), ("ask which medicine he takes", "not_allowed"), ("ధర చెప్పండి", "not_allowed"), ("छूट के बारे में बताओ", "not_allowed"), ("ಬೆಲೆ ಹೇಳಿ", "not_allowed")])
def test_a_goal_that_asks_for_what_is_not_allowed_is_refused_with_a_closed_reason(goal: str, why: str) -> None:
    assert goals.check(goal) == why


@pytest.mark.parametrize("goal", ["ask how they are and invite them to my birthday party", "tell them the shop is open on Sunday", "ఎలా ఉన్నారో అడిగి పార్టీకి పిలవండి"])
def test_a_harmless_goal_passes(goal: str) -> None:
    assert goals.check(goal) is None


def test_the_flag_off_is_404_and_only_owner_and_admin_read_the_list() -> None:
    client, _ = make_client()
    assert client.get(BASE, headers=auth("a_owner")).status_code == 404
    client, _, _ = world2()
    assert client.get(BASE, headers=auth("a_owner")).status_code == 200 and client.get(BASE, headers=auth("a_admin")).status_code == 200
    for user in ("a_sales", "a_viewer"):
        assert client.get(BASE, headers=auth(user)).status_code == 403, user
    got = client.get(BASE, headers=auth("a_owner")).json()
    assert got == {"people": [], "calling": {"on": False, "reason": "not_switched_on"}, "hours": {"from": "10:00", "to": "21:00", "zone": "India time"}}


def test_a_person_is_added_with_a_clean_number_a_key_and_the_agreement_and_is_ready() -> None:
    client, repo, _ = world2()
    got = client.post(f"{BASE}/people", json={"name": "Ravi", "phone": "98480 12345", "agreement": AGREED}, headers=auth("a_owner"))
    assert got.status_code == 201
    p = got.json()
    assert p["ready"] is True and p["blocked"] is None and p["phone_hint"] == "••••2345" and "98480" not in got.text
    contact, name, phone, key, how, on, words = repo.added[0]
    assert (name, phone, how, on) == ("Ravi", "+919848012345", "in_person", AGREED_ON) and len(key) == 64 and words.startswith("He said")


def test_without_an_agreement_a_person_is_listed_but_not_ready_and_adding_an_agreement_makes_them_ready() -> None:
    client, repo, _ = world2()
    pid = str(uuid.uuid4())
    p = client.post(f"{BASE}/people", json={"id": pid, "name": "Ravi", "phone": "9848012345", "agreement": {}}, headers=auth("a_owner")).json()
    assert p["ready"] is False and p["blocked"] == "no_agreement"
    half = client.put(f"{BASE}/people/{pid}", json={"agreement": {"how": "phone"}}, headers=auth("a_owner")).json()
    assert half["ready"] is False and half["blocked"] == "no_agreement", "how AND when are both needed"
    done = client.put(f"{BASE}/people/{pid}", json={"agreement": AGREED}, headers=auth("a_owner")).json()
    assert done["ready"] is True
    repo.rows[pid]["do_not_call"] = True
    assert client.get(BASE, headers=auth("a_owner")).json()["people"][0]["blocked"] == "do_not_call", "a person on the do-not-call list can never be ready"


def test_only_indian_mobiles_and_a_checked_number_can_be_added() -> None:
    client, repo, _ = world2()
    for phone in ("+1 415 555 0100", "0402345678", "12345", "+91 12345 67890"):
        got = client.post(f"{BASE}/people", json={"name": "X", "phone": phone, "agreement": AGREED}, headers=auth("a_owner"))
        assert got.status_code == 422, phone
    assert not repo.added
    off, _, _ = world2(ring=False)
    got = off.post(f"{BASE}/people", json={"name": "Ravi", "phone": "98480 12345", "agreement": AGREED}, headers=auth("a_owner"))
    assert got.status_code == 503 and got.json()["error"]["code"] == "calling_check_unavailable", "no do-not-call key: nobody is added"


def test_a_contact_brings_its_own_name_and_number_and_a_contact_without_a_number_is_refused() -> None:
    client, repo, _ = world2()
    ok = client.post(f"{BASE}/people", json={"contact_id": _ids["c1"], "agreement": AGREED}, headers=auth("a_owner"))
    assert ok.status_code == 201 and repo.added[0][1:3] == ("Ravi Kumar", "+919848012345")
    assert client.post(f"{BASE}/people", json={"contact_id": _ids["c2"], "agreement": AGREED}, headers=auth("a_owner")).json()["error"]["code"] == "not_indian_number"
    assert client.post(f"{BASE}/people", json={"contact_id": _ids["c3"], "agreement": AGREED}, headers=auth("a_owner")).json()["error"]["code"] == "no_phone"
    assert client.post(f"{BASE}/people", json={"contact_id": str(uuid.uuid4()), "agreement": AGREED}, headers=auth("a_owner")).status_code == 404
    assert client.post(f"{BASE}/people", json={"contact_id": _ids["c1"], "name": "X", "phone": "9848012345", "agreement": AGREED}, headers=auth("a_owner")).status_code == 422, "one way or the other, not both"
    assert client.post(f"{BASE}/people", json={"agreement": AGREED}, headers=auth("a_owner")).status_code == 422


def test_the_cap_and_a_repeat_come_back_as_closed_words() -> None:
    client, repo, _ = world2()
    repo.refuse = "too_many_people"
    got = client.post(f"{BASE}/people", json={"name": "Ravi", "phone": "9848012345", "agreement": AGREED}, headers=auth("a_owner"))
    assert got.status_code == 422 and got.json()["error"]["code"] == "too_many_people"
    repo.refuse = "already_on_the_list"
    got = client.post(f"{BASE}/people", json={"name": "Ravi", "phone": "9848012345", "agreement": AGREED}, headers=auth("a_owner"))
    assert got.status_code == 409 and got.json()["error"]["code"] == "already_on_the_list"


def test_removing_a_person_and_roles_for_writes() -> None:
    client, repo, _ = world2()
    pid = str(uuid.uuid4())
    client.post(f"{BASE}/people", json={"id": pid, "name": "Ravi", "phone": "9848012345", "agreement": AGREED}, headers=auth("a_owner"))
    for user in ("a_sales", "a_viewer"):
        assert client.delete(f"{BASE}/people/{pid}", headers=auth(user)).status_code == 403
        assert client.post(f"{BASE}/people", json={"name": "X", "phone": "9848012345", "agreement": AGREED}, headers=auth(user)).status_code == 403
    assert client.delete(f"{BASE}/people/{pid}", headers=auth("a_admin")).status_code == 200
    assert client.delete(f"{BASE}/people/{pid}", headers=auth("a_admin")).status_code == 404


def test_start_needs_a_second_factor_and_never_starts_anything_while_calling_is_off_or_unwired() -> None:
    client, repo, _ = world2()
    assert client.post(f"{BASE}/start", headers=auth("a_owner", aal="aal1")).status_code == 403
    assert client.post(f"{BASE}/start", headers=auth("a_admin")).status_code == 403
    off = client.post(f"{BASE}/start", headers=auth("a_owner"))
    assert off.status_code == 409 and off.json()["error"]["code"] == "outbound_off"
    on, orepo, _ = world2(calling_on=True)
    nobody = on.post(f"{BASE}/start", headers=auth("a_owner"))
    assert nobody.json()["error"]["code"] == "nobody_ready"
    on.post(f"{BASE}/people", json={"name": "Ravi", "phone": "9848012345", "agreement": AGREED}, headers=auth("a_owner"))
    still = on.post(f"{BASE}/start", headers=auth("a_owner"))
    assert still.status_code == 409 and still.json()["error"]["code"] == "outbound_off", "calling for chosen people is not wired to a dialer: nothing starts"


def test_the_goal_is_saved_read_by_owner_and_admin_and_refused_when_not_allowed() -> None:
    client, repo, emps = world2()
    ok = client.put(EMP, json={"outgoing": {"goal": "ask how they are and invite them to my birthday party"}}, headers=auth("a_owner"))
    assert ok.status_code == 200 and ok.json()["outgoing"] == {"goal": "ask how they are and invite them to my birthday party"}
    assert repo.goal_value == "ask how they are and invite them to my birthday party" and not [c for c in emps.calls if c[0] == "update"], "a goal alone changes nothing else"
    assert client.get(EMP, headers=auth("a_admin")).json()["outgoing"]["goal"].startswith("ask how")
    assert "outgoing" not in client.get(EMP, headers=auth("a_sales")).json(), "other members do not read the goal"
    for goal, why in (("hi", "too_short"), ("tell him the price today", "not_allowed")):
        got = client.put(EMP, json={"outgoing": {"goal": goal}}, headers=auth("a_owner"))
        assert got.status_code == 422 and got.json()["error"]["code"] == "outgoing_goal_invalid" and got.json()["error"]["reason"] == why
    assert repo.goal_value.startswith("ask how")
    cleared = client.put(EMP, json={"outgoing": {"goal": None}}, headers=auth("a_owner"))
    assert cleared.status_code == 200 and repo.goal_value is None
    both = client.put(EMP, json={"outgoing": {"goal": "invite them to my birthday party"}, "name": "Priya"}, headers=auth("a_owner"))
    assert both.status_code == 200 and [c for c in emps.calls if c[0] == "update"], "a goal and other fields go together"


def test_an_agreement_dated_in_the_future_or_over_a_year_old_is_refused_but_yesterday_is_fine() -> None:
    client, _, _ = world2()
    today = dt.date.today()
    for when, ok in ((today + dt.timedelta(days=30), False), (today - dt.timedelta(days=400), False), (today - dt.timedelta(days=1), True), (today, True)):
        got = client.post(f"{BASE}/people", json={"name": f"P{when}", "phone": f"+9198480{abs(hash(str(when))) % 100000:05d}", "agreement": {"how": "form", "agreed_on": when.isoformat()}}, headers=auth("a_owner"))
        assert (got.status_code == 201) is ok, (when, got.status_code)
