"""8 Dec 2026 (owner, staging): "I'm calling Send Test Two right now" while only the pretend dialer ran. It made up an outcome and a transcript, recorded the person's consent, and a summary WhatsApp ("Thank you
for speaking with us") could go out after it. Where real calling is set up, a number that cannot be rung is said so and nothing else happens; a pretend call never leads to a message."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.tasks.dialer import CallResult, FakeDialer, NoDialer
from app.tasks.knowledge import FixedKnowledge
from app.tasks.runner import TaskRunner
from app.tasks.service import TasksService
from app.telephony.wiring import NamedCallDialer, build_tasks_dialer
from app.turns import act
from tests.dr_tasks_fakes import FakeOutbox, FakeTasksRepository, Scripted, plan_answer
from tests.ea_fakes import FakeTurnDb
from tests.fakes import make_client
from tests.test_call_limit_and_consent import assistant
from tests.test_ea_turns import done, events, text_of, turn


def settings(**kw: Any) -> Any:
    return SimpleNamespace(**{"tasks_dialer": "", "telephony_outbound": False, "api_env": "development", **kw})


@pytest.mark.parametrize(("kw", "pretend"), [({}, True), ({"tasks_dialer": "fake"}, True), ({"telephony_outbound": True}, False), ({"api_env": "production"}, False), ({"api_env": "production", "tasks_dialer": "fake"}, False)])
def test_a_pretend_dialer_exists_only_where_the_whole_setup_is_pretend(kw: dict[str, Any], pretend: bool) -> None:
    dialer = build_tasks_dialer(settings(**kw), None)
    assert isinstance(dialer, FakeDialer if pretend else NoDialer)


class _Real:
    def __init__(self) -> None:
        self.rang: list[str] = []

    def call(self, **kw: Any) -> CallResult:
        self.rang.append(str(kw.get("phone")))
        return CallResult("positive", None, {}, [], 1, simulated=False)


def staging_like(real: _Real) -> tuple[NoDialer, NamedCallDialer]:
    """Outbound on, TASKS_DIALER empty, one number on the list (staging's and production's declared shape)."""
    ordinary = NoDialer()
    return ordinary, NamedCallDialer(real, ordinary, lambda p: p.endswith("0001"))


def chat(real: _Real, selectors: list[dict[str, str]]) -> tuple[Any, FakeTasksRepository, FakeOutbox]:
    ordinary, named = staging_like(real)
    llm = Scripted(plan_answer(selectors=selectors, goal="Say hello", questions=[], template="custom", follow_up={"kind": "whatsapp_summary", "after_hours": 1}))
    db, repo, box = FakeTurnDb(None), FakeTasksRepository(), FakeOutbox()
    agents = SimpleNamespace(assistant_db=lambda token, run_id: db, assistant_llm=lambda: llm, llm_for=lambda job: (lambda: llm), unavailable=None)
    client, _ = make_client(agents=agents, tasks=TasksService(repo, ordinary, FixedKnowledge([]), named_dialer=named), outbox=box)  # type: ignore[arg-type]
    return client, repo, box


@pytest.mark.parametrize(("language", "words"), [("en", "I can't ring Babu Rao's number yet. Nothing was dialled or sent."), ("te", "Babu Rao నంబర్‌కి ఇంకా కాల్ చేయలేను. ఏ కాల్ వెళ్ళలేదు, ఏమీ పంపలేదు.")])
def test_a_number_that_cannot_be_rung_is_said_and_nothing_happens(language: str, words: str) -> None:
    real = _Real()
    client, repo, box = chat(real, [{"name": "Babu Rao"}])
    seen = events(turn(client, "call Babu Rao", language=language))
    assert done(seen)["kind"] == "answer" and text_of(seen) == words
    assert repo.consents == [] and real.rang == [] and box.sent == []
    assert not [n for n, _ in seen if n in ("confirm_action", "clarify")]
    (task,) = repo.tasks.values()
    assert task["status"] == "cancelled" and not task.get("approved_by")


def test_a_group_is_said_so_too_and_never_marked_done() -> None:
    real = _Real()
    client, repo, _ = chat(real, [{"segment": "all_leads"}])
    seen = events(turn(client, "call all the leads"))
    assert text_of(seen) == "I can't ring a group yet. Nothing was dialled or sent." and repo.consents == [] and real.rang == []
    assert [t["status"] for t in repo.tasks.values()] == ["cancelled"]


def test_the_named_dialer_rings_the_listed_number_and_nothing_else() -> None:
    real = _Real()
    _, named = staging_like(real)
    assert named.may_ring("+919876500001") and not named.may_ring("+919876500002") and not named.pretend
    refused = named.call(phone="+919876500002")
    assert refused == CallResult("failed", None, {}, [], 0, simulated=False) and real.rang == []
    assert named.call(phone="+919876500001").outcome == "positive" and real.rang == ["+919876500001"]


class _Says:
    def __init__(self, result: CallResult) -> None:
        self.result = result

    def call(self, **_: Any) -> CallResult:
        return self.result


def one_row(dialer: Any, channel: str, outbox: Any) -> dict[str, Any]:
    task = {"id": uuid.uuid4(), "plan": {"channel": channel, "follow_up": {"kind": "whatsapp_summary"}}, "language": "en", "template": "custom"}
    row = {"contact_id": uuid.uuid4(), "lead_id": uuid.uuid4(), "phone": "+91 98765 00002", "phone_consent": "granted", "whatsapp_consent": "granted", "name": "Babu"}
    return TaskRunner(FakeTasksRepository(), dialer, outbox)._one("t", uuid.uuid4(), "Shop", task, row)


@pytest.mark.parametrize("channel", ["call", "both"])
@pytest.mark.parametrize("outcome", ["positive", "unclear", "negative", "no_answer"])
def test_a_pretend_call_never_leads_to_a_message(channel: str, outcome: str) -> None:
    class Refuses:
        def submit(self, *a: Any) -> Any:
            raise AssertionError("a message after a pretend call")

    result = one_row(_Says(CallResult(outcome, None, {}, [{"who": "assistant", "text": "hi"}], 1)), channel, Refuses())
    assert "message_id" not in result and result["simulated"] is True


def test_a_call_with_no_dialer_leaves_no_outcome_story_cost_or_message() -> None:
    class Refuses:
        def submit(self, *a: Any) -> Any:
            raise AssertionError("a message")

    assert one_row(NoDialer(), "both", Refuses()) == {"status": "failed", "simulated": False, "cost_paise": 0, "outcome": "failed"}


def test_where_the_setup_is_pretend_the_chat_says_so() -> None:
    client, _, _ = assistant(plan_answer(selectors=[{"name": "Babu Rao"}], goal="Say hello", questions=[], template="custom"))
    said = text_of(events(turn(client, "call Babu Rao")))
    assert said.startswith("Test mode: a pretend call to") and said.endswith("Nobody is rung.") and act.CALLING["en"][:7] not in said
