"""23 Dec 2026: "are there any orders?" named two waiting call-backs without saying which. Today's list now gives the assistant the time of each such call, in India time."""

# ruff: noqa: E501
from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.assistant import prompts
from app.assistant.runner import AssistantRunner, Reply
from app.assistant.tools import NoArgs, State, get_today

CALL = uuid.UUID(int=0xCA11)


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
    assert "call_ended_at_india_time: Wed 23 Dec, 10:05" in shown(out)


def test_a_late_evening_call_is_the_next_day_in_india() -> None:
    out, _ = run(need(at="2026-12-22T19:00:00Z"))
    assert "call_ended_at_india_time: Wed 23 Dec, 00:30" in shown(out)


def test_other_items_are_as_before() -> None:
    out, _ = run(need("quote_approval", target="quote", ref="7"))
    assert "call_ended_at_india_time" not in shown(out)


ANSWERS = [
    ("en", "A caller asked to talk to a person at 10:05 today."),
    ("te", "ఈ రోజు 10:05 కి ఒక కాలర్ మనిషితో మాట్లాడాలని అడిగారు."),
    ("hi", "आज 10:05 बजे एक कॉलर ने किसी व्यक्ति से बात करने को कहा।"),
    ("kn", "ಇವತ್ತು 10:05 ಕ್ಕೆ ಒಬ್ಬರು ಕಾಲ್ ಮಾಡಿ ವ್ಯಕ್ತಿಯ ಜೊತೆ ಮಾತಾಡಬೇಕು ಅಂತ ಕೇಳಿದರು."),
]


@pytest.mark.parametrize(("language", "answer"), ANSWERS)
def test_an_answer_with_the_time_is_accepted_only_with_its_source(language: Any, answer: str) -> None:
    out, state = run(need())
    runner = AssistantRunner(db=None, llm=None, ctx=SimpleNamespace(run_id=uuid.uuid4(), state=state))  # type: ignore[arg-type]
    final = {"kind": "answer", "answer": answer, "language": language, "sources": [out.items[0].handle]}
    reply = runner._judge(final, language, set(), 2)
    assert isinstance(reply, Reply) and reply.text == answer and [s.label for s in reply.sources] == [out.items[0].label]
    assert runner._judge({**final, "sources": []}, language, set(), 2) == prompts.NOTE_REPAIR_SOURCES, "an answer about records still needs its source"
