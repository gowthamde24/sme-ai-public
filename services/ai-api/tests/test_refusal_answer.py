"""27 Dec 2026: "Did they ask not to be called?" (docs/contracts/refusal-to-check.md): the call's page says it, the Owner or an Admin answers it, and Today has an item of its own. The database's side is pgTAP 510."""

# ruff: noqa: E501

from __future__ import annotations

import json
import uuid
from typing import Any

import httpx
import pytest

from app.crm.repository import NotFoundError, StoppedByCustomerError
from app.telephony.live import LiveCalls
from app.telephony.repository import CallStateError, PostgrestCallsRepository
from app.telephony.service import CallsService
from app.today import service as today
from tests.fakes import TENANT_A, auth, make_client
from tests.suppression_fakes import RING
from tests.test_ph_calls_api import DONE_ID, NOW, FakeCallsRepo, row
from tests.test_today_service import today_raw

NUMBER = "+919000000001"
URL = f"/v1/tenants/{TENANT_A.id}/calls/{DONE_ID}"
AT = "2026-12-27T10:30:00+00:00"


def made(number: str) -> dict[str, Any]:
    keys, also = RING.keys_of(None, number)
    assert keys["phone"]
    return {"number": number, "keys": keys, "also": also}


class Repo(FakeCallsRepo):
    def __init__(self) -> None:
        super().__init__()
        self.state: Any = {"state": "open", "line": 1, "answered_at": None, "holds_calls": True, "calls_now": "held", "people": ["Lakshmi", "Ravi"], "numbers": [NUMBER]}
        self.by_key: str | None = None
        self.keyed: list[Any] = []
        self.asked: list[tuple[Any, ...]] = []
        self.raises: Exception | None = None
        self.rows[DONE_ID] = row(DONE_ID, contact_phone=None)

    def refusal_state(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, keys: Any = None) -> Any:
        self.keyed.append(keys)
        if isinstance(self.state, Exception):
            raise self.state
        return {**self.state, "calls_now": self.by_key} if keys and self.by_key else self.state

    def refusal_answer(self, token: str, tenant_id: uuid.UUID, call_id: uuid.UUID, answer: str, keys: Any) -> dict[str, Any]:
        self.asked.append((call_id, answer, keys))
        if self.raises is not None:
            raise self.raises
        return {"call_id": str(call_id), "answer": answer, "answered_at": AT, "on_do_not_call": answer == "asked", "calls_now": "listed" if answer == "asked" else "free", "replayed": False}


def client(repo: Repo) -> Any:
    return make_client(calls=CallsService(repo, clock=lambda: NOW, takeover_allowed=True), live_calls=LiveCalls(), key_ring=RING)[0]


def test_the_calls_page_has_the_question_and_who_may_answer() -> None:
    c = client(Repo())
    assert c.get(URL, headers=auth("a_owner")).json()["refusal_check"] == {"state": "open", "line": 1, "holds_calls": True, "calls_now": "held", "people": ["Lakshmi", "Ravi"], "can_answer": True, "answered_at": None}
    assert c.get(URL, headers=auth("a_admin")).json()["refusal_check"]["can_answer"] is True
    assert c.get(URL, headers=auth("a_sales")).json()["refusal_check"]["can_answer"] is False


@pytest.mark.parametrize("state", [None, RuntimeError("down")])
def test_no_question_or_no_answer_from_the_database_is_the_page_as_before(state: Any) -> None:
    repo = Repo()
    repo.state = state
    r = client(repo).get(URL, headers=auth("a_owner"))
    assert r.status_code == 200 and r.json()["refusal_check"] is None


def test_a_number_that_is_on_the_list_by_itself_is_said_on_the_page_too() -> None:
    repo = Repo()
    repo.by_key = "listed"
    assert client(repo).get(URL, headers=auth("a_owner")).json()["refusal_check"]["calls_now"] == "listed" and repo.keyed == [None, [made(NUMBER)]]
    repo = Repo()
    del repo.state["numbers"]   # as Sales are answered
    repo.state["calls_now"] = "no_consent"
    assert client(repo).get(URL, headers=auth("a_sales")).json()["refusal_check"]["calls_now"] == "no_consent" and repo.keyed == [None]


def test_the_two_answers() -> None:
    repo = Repo()
    c = client(repo)
    fine = c.post(f"{URL}/refusal-answer", json={"answer": "fine"}, headers=auth("a_admin"))
    assert fine.status_code == 200 and fine.json() == {"call_id": str(DONE_ID), "answer": "fine", "answered_at": AT.replace("+00:00", "Z"), "on_do_not_call": False, "calls_now": "free", "replayed": False}
    asked = c.post(f"{URL}/refusal-answer", json={"answer": "asked"}, headers=auth("a_owner"))
    assert asked.json()["on_do_not_call"] is True and NUMBER not in asked.text
    assert asked.json()["calls_now"] == "listed"
    assert repo.asked == [(DONE_ID, "fine", [made(NUMBER)]), (DONE_ID, "asked", [made(NUMBER)])], "with \"fine\" too: the database says when they are on the list all the same"


def test_every_number_the_question_is_about() -> None:
    for numbers, wanted in (([NUMBER, "+91 90000 00002"], [made(NUMBER), {**made("+919000000002"), "number": "+91 90000 00002"}]), (["111"], None), ([], None)):
        repo = Repo()
        repo.state["numbers"] = numbers
        assert client(repo).post(f"{URL}/refusal-answer", json={"answer": "asked"}, headers=auth("a_owner")).status_code == 200
        assert repo.asked[0][2] == wanted


def test_the_numbers_are_never_sent_on() -> None:
    c = client(Repo())
    assert "numbers" not in c.get(URL, headers=auth("a_owner")).json()["refusal_check"] and NUMBER not in c.get(URL, headers=auth("a_owner")).text


def test_who_may_not_and_what_is_no_answer() -> None:
    repo = Repo()
    c = client(repo)
    for who in ("a_sales", "a_viewer"):
        assert c.post(f"{URL}/refusal-answer", json={"answer": "fine"}, headers=auth(who)).status_code == 403
    assert c.post(f"{URL}/refusal-answer", json={"answer": "fine"}).status_code == 401
    for body in ({}, {"answer": "open"}, {"answer": "fine", "phone": NUMBER}):
        r = c.post(f"{URL}/refusal-answer", json=body, headers=auth("a_owner"))
        assert (r.status_code, r.json()["error"]["code"]) == (422, "validation_error")
    assert repo.asked == []


@pytest.mark.parametrize(("raised", "status", "code"), [(CallStateError(), 409, "nothing_to_check"), (StoppedByCustomerError("SM985"), 409, "already_on_list"), (NotFoundError("23503"), 404, "not_found")])
def test_refusals_of_the_database(raised: Exception, status: int, code: str) -> None:
    repo = Repo()
    repo.raises = raised
    r = client(repo).post(f"{URL}/refusal-answer", json={"answer": "fine"}, headers=auth("a_owner"))
    assert (r.status_code, r.json()["error"]["code"]) == (status, code)


@pytest.mark.parametrize(("sent", "error"), [("SM961", CallStateError), ("SM985", StoppedByCustomerError), ("23503", NotFoundError)])
def test_the_real_repository_reads_the_databases_codes(sent: str, error: type[Exception]) -> None:
    seen: list[Any] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path.rsplit("/", 1)[-1], json.loads(request.content)))
        return httpx.Response(400, json={"code": sent, "message": "x"})

    repo = PostgrestCallsRepository("http://db.test", "key", client=httpx.Client(base_url="http://db.test", transport=httpx.MockTransport(answer)))
    with pytest.raises(error):
        repo.refusal_answer("t", TENANT_A.id, DONE_ID, "fine", None)
    assert seen == [("call_refusal_answer", {"p_tenant_id": str(TENANT_A.id), "p_call_id": str(DONE_ID), "p_answer": "fine", "p_keys": None})]


def test_today_says_what_to_do_and_never_to_follow_up() -> None:
    raw = today_raw(needs_you=[{"kind": "refusal_to_check", "id": str(DONE_ID), "customer": "Ravi", "city": None, "agent": "followup_desk", "ref": "call", "amount_paise": None, "at": AT, "target": {"type": "phone_call", "id": str(DONE_ID)}}])
    item = today.shape_today(raw).model_dump(mode="json")["needs_you"][0]
    assert item["kind"] == "refusal_to_check" and item["target"] == {"type": "phone_call", "id": str(DONE_ID)} and item["call_back"] is None
    assert item["summary"].startswith("Perhaps they asked not to be called. Read that part of the call") and "follow up" not in item["summary"].lower()
    assert "refusal_to_check" not in today.CALL_BACK_KINDS
