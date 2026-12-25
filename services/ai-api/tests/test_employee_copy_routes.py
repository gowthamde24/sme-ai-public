# ruff: noqa: E501
"""The routes of a copy of the main assistant: the switch, who may do what, the checked values, the form's starting point, who answers a number. The database rules are proved in supabase/tests/database/479."""

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.conversation.voices import default_config
from app.employees.repository import EmployeeRefused, EmployeeRepository
from tests.fakes import TENANT_A, auth, make_client

URL = f"/v1/tenants/{TENANT_A.id}/employees"
EID, NUMBER = str(uuid.uuid4()), str(uuid.uuid4())
MAN = default_config().default_for("te", "male").id


class Repo:
    def __init__(self) -> None:
        self.calls: list[Any] = []
        self.refuse: str | None = None

    def _go(self, *call: Any) -> dict[str, Any]:
        self.calls.append(call)
        if self.refuse:
            raise EmployeeRefused(self.refuse)
        return {"id": EID}

    def employees(self, token: str, tenant: uuid.UUID) -> dict[str, Any]:
        return {"employees": [{"id": "m", "name": "Vijaya", "is_default": True}, {"id": "k", "name": "Arjun", "is_default": False}], "limit": 1}

    def copy_create(self, token: str, tenant: uuid.UUID, employee: uuid.UUID, own: dict[str, Any], number: uuid.UUID | None) -> dict[str, Any]:
        return self._go("create", str(employee), own, str(number) if number else None)

    def copy_update(self, token: str, tenant: uuid.UUID, employee: uuid.UUID, own: dict[str, Any]) -> dict[str, Any]:
        return self._go("update", str(employee), own)

    def lines(self, token: str, tenant: uuid.UUID) -> dict[str, Any]:
        return self._go("lines")

    def answered_by(self, token: str, tenant: uuid.UUID, number: uuid.UUID, employee: uuid.UUID | None) -> dict[str, Any]:
        return self._go("answered_by", str(number), str(employee) if employee else None)


def client(**kw: Any) -> tuple[Any, Repo]:
    repo = Repo()
    made, _ = make_client(**{"employees": repo, "employee_copy": True, **kw})
    return made, repo


def body(**kw: Any) -> dict[str, Any]:
    return {"id": EID, "name": "Arjun", "gender": "male", "voice_id": MAN, "job": "Answer wholesale buyers.", **kw}


def test_off_means_nothing_is_there() -> None:
    for kw in ({"employee_copy": False}, {"employees": None}):
        c, repo = client(**kw)
        for method, path, sent in (("get", "/copy", None), ("post", "/copy", body()), ("get", "/lines", None), ("put", f"/lines/{NUMBER}", {"employee_id": None})):
            got = c.request(method, URL + path, headers=auth("a_owner"), **({"json": sent} if sent is not None else {}))
            assert got.status_code in (404, 422), (path, got.text)
        assert repo.calls == []


@pytest.mark.parametrize("role", ["a_sales", "a_viewer"])
def test_only_owner_and_admin_make_a_copy_or_change_who_answers_every_member_sees_who_answers(role: str) -> None:
    c, repo = client()
    assert c.post(f"{URL}/copy", headers=auth(role), json=body()).status_code == 403 and c.put(f"{URL}/lines/{NUMBER}", headers=auth(role), json={"employee_id": EID}).status_code == 403
    assert c.get(f"{URL}/copy", headers=auth(role)).status_code == 403 and repo.calls == []
    assert c.get(f"{URL}/lines", headers=auth(role)).status_code == 200


def test_a_copy_is_made_with_checked_values_and_a_written_rule_becomes_a_rule() -> None:
    c, repo = client()
    made = c.post(f"{URL}/copy", headers=auth("a_owner"), json=body(name=" <b>Arjun</b> ", job="Answer wholesale buyers. Never say a final price.", never_say=["free gift", "free gift"], rules=["refunds"], phone_number_id=NUMBER))
    assert made.status_code == 201, made.text
    assert repo.calls == [("create", EID, {"name": "Arjun", "gender": "male", "voices": {"te": MAN}, "job": "Answer wholesale buyers. Never say a final price.", "never_say": ["free gift"], "rules": ["prices", "refunds"]}, NUMBER)]


@pytest.mark.parametrize("wrong", [{"voice_id": default_config().default_for("te", "female").id}, {"voice_id": "te-nobody"}, {"gender": "robot"}, {"rules": ["weather"]}, {"price": 1}, {"job": "Ask the caller for their OTP."}, {"job": "x" * 501}])
def test_what_does_not_fit_is_refused_before_the_database(wrong: dict[str, Any]) -> None:
    c, repo = client()
    assert c.post(f"{URL}/copy", headers=auth("a_owner"), json=body(**wrong)).status_code == 422 and repo.calls == []


def test_a_taken_name_is_said_in_plain_words() -> None:
    c, repo = client()
    repo.refuse = "SM862"
    got = c.put(f"{URL}/{EID}/copy", headers=auth("a_admin"), json={k: v for k, v in body().items() if k != "id"})
    assert got.status_code == 409 and got.json()["error"]["code"] == "name_taken"


def test_who_answers_a_number() -> None:
    c, repo = client()
    assert c.put(f"{URL}/lines/{NUMBER}", headers=auth("a_owner"), json={"employee_id": EID}).status_code == 200 and c.put(f"{URL}/lines/{NUMBER}", headers=auth("a_owner"), json={"employee_id": None}).status_code == 200
    assert repo.calls == [("answered_by", NUMBER, EID), ("answered_by", NUMBER, None)]


def test_the_form_starts_with_the_other_voice_free_names_and_only_the_rules_the_shop_has_not_set() -> None:
    settings = SimpleNamespace(get=lambda *_: SimpleNamespace(saved=True, business_type="textiles", settings=SimpleNamespace(main_language="te", may_answer_prices=False, max_discount_percent=5)))
    c, _ = client(assistant_settings=settings, workspace=SimpleNamespace(voice_choices=lambda *_: {"choices": {}, "gender": "female"}))
    got = c.get(f"{URL}/copy", headers=auth("a_owner")).json()
    assert got["main"] == {"id": "m", "name": "Vijaya", "gender": "female"} and got["gender"] == "male" and got["language"] == "te" and got["business_type"] == "textiles"
    assert "Arjun" not in got["names"]["male"] and len(got["names"]["male"]) == 3 and got["rules"] == ["discounts", "refunds"]
    assert {v["language"] for v in got["voices"]} == {"te"} and [v["id"] for v in got["voices"] if v["suggested"] and v["gender"] == "male"] == [MAN]


def test_the_repository_sends_what_the_database_functions_take() -> None:
    sent: list[Any] = []

    def record(token: str, fn: str, args: Any) -> dict[str, Any]:
        sent.append((fn, args))
        return {}

    rpc = SimpleNamespace(object=record)
    repo = EmployeeRepository("", "", rpc=rpc)  # type: ignore[arg-type]
    own: dict[str, Any] = {"name": "A", "gender": "male", "voices": {}, "job": None, "never_say": [], "rules": []}
    repo.copy_create("t", TENANT_A.id, uuid.UUID(EID), own, None)
    repo.answered_by("t", TENANT_A.id, uuid.UUID(NUMBER), None)
    assert [fn for fn, _ in sent] == ["employee_copy_create", "number_answered_by_set"]
    assert set(sent[0][1]) == {"p_tenant_id", "p_id", "p_name", "p_voice_gender", "p_voices", "p_job", "p_never_say", "p_rules", "p_phone_number_id"} and set(sent[1][1]) == {"p_tenant_id", "p_phone_number_id", "p_employee_id"}
