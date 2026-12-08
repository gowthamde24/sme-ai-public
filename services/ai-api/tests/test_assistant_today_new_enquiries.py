"""8 Dec 2026 (owner, staging): "What needs me today?" named the price item, orders and money and left out the 14 new enquiries the Today screen showed. The assistant's list is the screen's "needs you"; the
new enquiries are a separate number (nav_counts.new_leads), now read with it."""

# ruff: noqa: E501
from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.assistant import prompts
from app.assistant.language import PLAIN_WORDS
from app.assistant.runner import AssistantRunner, Reply
from app.assistant.tools import NoArgs, State, get_today


class Repo:
    def __init__(self, new_leads: Any, waiting: int = 0) -> None:
        self.new_leads, self.waiting = new_leads, waiting

    def today_summary(self, token: str, tenant_id: uuid.UUID) -> Any:
        needs = [{"kind": "quote_approval", "id": str(uuid.uuid4()), "customer": "SYNTHETIC Textiles", "city": None, "agent": "quote_writer", "ref": "7", "amount_paise": 100_00,
                  "at": "2026-12-08T05:00:00Z", "target": {"type": "quote", "id": str(uuid.uuid4())}} for _ in range(self.waiting)]
        return {"cards": {"waiting": self.waiting, "money_held_paise": 0, "orders_open": 0}, "needs_you": needs, "recent": []}

    def nav_counts(self, token: str, tenant_id: uuid.UUID) -> Any:
        if isinstance(self.new_leads, Exception):
            raise self.new_leads
        return {"new_leads": self.new_leads}


def run(repo: Repo) -> tuple[Any, State]:
    state = State()
    ctx = SimpleNamespace(runtime=SimpleNamespace(today=repo), token="t", tenant=uuid.uuid4(), run_id=uuid.uuid4(), state=state)
    return get_today(ctx, NoArgs()), state  # type: ignore[arg-type]


def test_the_new_enquiries_are_part_of_what_needs_you() -> None:
    out, state = run(Repo(14, waiting=1))
    assert out.items[0].label == "New enquiries to look at: 14"
    assert dict(out.facts)["new_enquiries_to_look_at"] == "14" and dict(out.facts)["waiting_for_you"] == "1"
    assert len(state.waiting) == 2 and out.items[0].handle in state.waiting


def test_an_answer_that_leaves_them_out_is_asked_again() -> None:
    out, state = run(Repo(14, waiting=1))
    runner = AssistantRunner(db=None, llm=None, ctx=SimpleNamespace(run_id=uuid.uuid4(), state=state))  # type: ignore[arg-type]
    only_the_quote = {"kind": "answer", "answer": PLAIN_WORDS["en"], "language": "en", "sources": [out.items[1].handle]}
    assert runner._judge(only_the_quote, "en", set(), 2) == prompts.NOTE_REPAIR_COMPLETE
    again = runner._judge(only_the_quote, "en", {"complete"}, 2)
    assert isinstance(again, Reply) and "New enquiries to look at: 14" in again.text


def test_the_count_is_not_shown_as_a_source_because_it_is_not_a_record() -> None:
    out, state = run(Repo(14, waiting=1))
    runner = AssistantRunner(db=None, llm=None, ctx=SimpleNamespace(run_id=uuid.uuid4(), state=state))  # type: ignore[arg-type]
    both = {"kind": "answer", "answer": PLAIN_WORDS["en"], "language": "en", "sources": [i.handle for i in out.items]}
    reply = runner._judge(both, "en", set(), 2)
    assert isinstance(reply, Reply) and [s.id for s in reply.sources] == [out.items[1].id]


def test_with_nothing_else_waiting_they_are_still_there() -> None:
    out, state = run(Repo(3))
    assert [i.label for i in out.items] == ["New enquiries to look at: 3"] and len(state.waiting) == 1


def test_none_new_is_said_as_a_fact_and_adds_no_item() -> None:
    out, state = run(Repo(0))
    assert not out.items and not state.waiting and dict(out.facts)["new_enquiries_to_look_at"] == "none"


@pytest.mark.parametrize("new_leads", [None, RuntimeError("down")])
def test_a_number_that_is_not_for_this_person_or_cannot_be_read_does_not_lose_the_list(new_leads: Any) -> None:
    out, state = run(Repo(new_leads, waiting=1))
    assert len(out.items) == 1 and len(state.waiting) == 1 and "new_enquiries_to_look_at" not in dict(out.facts)
