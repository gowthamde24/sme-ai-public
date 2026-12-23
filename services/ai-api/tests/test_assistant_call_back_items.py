"""23 Dec 2026: "are there any orders?" named two waiting call-backs without saying which. Today's list now gives the assistant the time of each such call, in India time, and the last four digits
of the number where the database lets this person read it: never the whole number, to the model or to a log."""

# ruff: noqa: E501
from __future__ import annotations

import logging
import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.assistant import prompts
from app.assistant.runner import AssistantRunner, Reply
from app.assistant.tools import NoArgs, State, get_today
from app.telephony.service import CallsService

CALL = uuid.UUID(int=0xCA11)
NUMBER = "+919876543210"


def need(kind: str = "person_requested", id_: uuid.UUID = CALL, target: str = "phone_call", at: str = "2026-12-23T04:35:00Z", ref: str = "call") -> dict[str, Any]:
    return {"kind": kind, "id": str(id_), "customer": "A caller", "city": None, "agent": "followup_desk", "ref": ref, "amount_paise": None, "at": at, "target": {"type": target, "id": str(id_)}}


class Today:
    def __init__(self, *needs: dict[str, Any]) -> None:
        self.needs = list(needs)

    def today_summary(self, token: str, tenant_id: uuid.UUID) -> Any:
        return {"cards": {"waiting": len(self.needs), "money_held_paise": 0, "orders_open": 0}, "needs_you": self.needs, "recent": []}

    def nav_counts(self, token: str, tenant_id: uuid.UUID) -> Any:
        return {"new_leads": 0}


def run(*needs: dict[str, Any], calls: Any = None) -> tuple[Any, State]:
    state = State()
    ctx = SimpleNamespace(runtime=SimpleNamespace(today=Today(*needs), calls=calls), token="t", tenant=uuid.uuid4(), run_id=uuid.uuid4(), state=state)
    return get_today(ctx, NoArgs()), state  # type: ignore[arg-type]


def shown(out: Any) -> str:
    """What the model reads."""
    return prompts.result_block("zq81-delimiter", "get_today", "ok", out.items, out.facts).text


@pytest.mark.parametrize(("kind", "ref"), [("person_requested", "call"), ("visit_requested", "2026-12-24T05:30:00+00:00"), ("follow_up_owed", "asked_to_be_called|")])
def test_a_call_to_return_says_when_it_came_in_india_time(kind: str, ref: str) -> None:
    out, _ = run(need(kind, ref=ref))
    assert "call_time_india: Wed 23 Dec, 10:05" in shown(out)


def test_a_late_evening_call_is_the_next_day_in_india() -> None:
    out, _ = run(need(at="2026-12-22T19:00:00Z"))
    assert "call_time_india: Wed 23 Dec, 00:30" in shown(out)


def test_other_items_are_as_before() -> None:
    out, _ = run(need("quote_approval", target="quote", ref="7"))
    assert "call_time_india" not in shown(out)


ANSWERS = [
    ("en", "A caller asked to talk to a person at 10:05 today. The number ends in 3210."),
    ("te", "ఈ రోజు 10:05 కి ఒక కాలర్ మనిషితో మాట్లాడాలని అడిగారు. నంబర్ చివర 3210."),
    ("hi", "आज 10:05 बजे एक कॉलर ने किसी व्यक्ति से बात करने को कहा। नंबर के आखिर में 3210 है।"),
    ("kn", "ಇವತ್ತು 10:05 ಕ್ಕೆ ಒಬ್ಬರು ಕಾಲ್ ಮಾಡಿ ವ್ಯಕ್ತಿಯ ಜೊತೆ ಮಾತಾಡಬೇಕು ಅಂತ ಕೇಳಿದರು. ನಂಬರ್ ಕೊನೆಯಲ್ಲಿ 3210."),
]


@pytest.mark.parametrize(("language", "answer"), ANSWERS)
def test_an_answer_with_the_time_and_the_ending_is_accepted_only_with_its_source(language: Any, answer: str) -> None:
    out, state = run(need())
    runner = AssistantRunner(db=None, llm=None, ctx=SimpleNamespace(run_id=uuid.uuid4(), state=state))  # type: ignore[arg-type]
    final = {"kind": "answer", "answer": answer, "language": language, "sources": [out.items[0].handle]}
    reply = runner._judge(final, language, set(), 2)
    assert isinstance(reply, Reply) and reply.text == answer and [s.label for s in reply.sources] == [out.items[0].label]
    assert runner._judge({**final, "sources": []}, language, set(), 2) == prompts.NOTE_REPAIR_SOURCES, "an answer about records still needs its source"


# ---- the last four digits -------------------------------------------------------------------------------------------------------------------------
class Refused(Exception):
    """What the database answers a role that may not read the numbers (42501)."""


class Numbers:
    """The database function `call_back_numbers_for`: it alone decides who reads; the token is the person."""

    def __init__(self, *, on_do_not_call: bool = False, kept: bool = True) -> None:
        self.on_do_not_call, self.kept = on_do_not_call, kept
        self.asked: list[list[uuid.UUID]] = []

    def call_back_numbers_for(self, token: str, tenant_id: uuid.UUID, call_ids: list[uuid.UUID]) -> list[dict[str, Any]]:
        self.asked.append(list(call_ids))
        if token != "t":
            raise Refused(f"not allowed for {NUMBER}")
        return [{"call_id": str(i), "phone": NUMBER, "on_do_not_call": self.on_do_not_call, "expires_at": "2027-01-06T00:00:00Z"} for i in call_ids if self.kept]


def service(repo: Numbers) -> CallsService:
    return CallsService(repo)


def test_the_model_gets_the_last_four_digits_and_never_the_number(caplog: pytest.LogCaptureFixture) -> None:
    repo = Numbers()
    with caplog.at_level(logging.DEBUG):
        out, state = run(need(), need("quote_approval", id_=uuid.UUID(int=7), target="quote", ref="7"), calls=service(repo))
    assert "phone_last_4_digits: 3210" in shown(out) and shown(out).count("3210") == 1
    for text in (shown(out), repr(out), repr(state), caplog.text):
        assert "543210" not in text and "98765" not in text
    assert "3210" not in caplog.text and repo.asked == [[CALL]], "only the calls to return are asked about"


def test_a_role_the_database_refuses_gets_the_time_and_no_digit(caplog: pytest.LogCaptureFixture) -> None:
    state = State()
    ctx = SimpleNamespace(runtime=SimpleNamespace(today=Today(need()), calls=service(Numbers())), token="viewer", tenant=uuid.uuid4(), run_id=uuid.uuid4(), state=state)
    with caplog.at_level(logging.DEBUG):
        out = get_today(ctx, NoArgs())  # type: ignore[arg-type]
    assert "call_time_india" in shown(out) and "phone_last_4_digits" not in shown(out) and "3210" not in shown(out) + caplog.text


@pytest.mark.parametrize("calls", [None, service(Numbers(kept=False)), service(Numbers(on_do_not_call=True))])
def test_no_number_kept_or_one_on_the_do_not_contact_list_adds_nothing(calls: Any) -> None:
    out, _ = run(need(), calls=calls)
    assert "call_time_india" in shown(out) and "phone_last_4_digits" not in shown(out)


def test_a_day_without_call_backs_asks_for_no_number() -> None:
    repo = Numbers()
    run(need("quote_approval", target="quote", ref="7"), calls=service(repo))
    assert repo.asked == []
