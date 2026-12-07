"""The owner's own lines of 7 Dec 2026: "call kiran" while an old question waits, "Which Kiran?" with two people of the same name, "call <new name> on <a listed number> and say hello" (Do-Not-Call), and
a real failure that must not ask again for what was already said."""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any, get_args

import pytest

from app.agents.llm.interface import LlmRateLimited
from app.assistant.models import OpenType, SourceType
from app.assistant.runner import source_of
from app.assistant.tools import Item
from app.tasks.dialer import FakeDialer
from app.tasks.knowledge import FixedKnowledge
from app.tasks.models import PlanDraft
from app.tasks.planner import Myself, build_plan, destination_number, person_labels, which_options
from app.tasks.resolver import DbContactSource
from app.tasks.service import TasksService
from app.today.models import Target
from app.turns import words
from app.turns.intent import classify
from app.turns.service import is_fresh_instruction
from tests.dr_tasks_fakes import FakeDb, FakeOutbox, FakeTasksRepository, Scripted, plan_answer
from tests.ea_fakes import FakeTurnDb
from tests.fakes import make_client
from tests.test_ea_turns import done, events, turn

LISTED = {"n": 8, "name": "Gowtham Reddy", "phone": "+91 90000 12345", "status": "new", "age": 1, "wa": "granted", "suppressed": True}
OPEN = {"n": 9, "name": "Meena Shop", "phone": "+91 90000 55555", "status": "new", "age": 1, "wa": "granted"}
KIRANS = [
    {"n": 11, "name": "Swathi Kiran", "phone": "+91 90000 11101", "status": "new", "age": 1, "wa": "granted"},
    {"n": 12, "name": "Kiran Kumar", "phone": "+91 90000 22202", "status": "new", "age": 2, "wa": "granted"},
    {"n": 13, "name": "Kiran Kumar", "phone": "+91 90000 33303", "status": "new", "age": 3, "wa": "granted"},
]


def _call(name: str) -> dict[str, Any]:
    return plan_answer(template="custom", channel="call", selectors=[{"name": name}], goal="Say hello", questions=[])


@pytest.mark.parametrize("text", ["call kiran", "Call Kiran", "call kiran.", "ring ravi", "phone Meena", "call kiran kumar"])
def test_a_call_to_a_name_is_a_new_instruction_even_while_a_question_waits(text: str) -> None:
    assert is_fresh_instruction(text), text


@pytest.mark.parametrize("text", ["call them", "call tomorrow", "call him", "call now", "Kiran Kumar · …202", "Saved number · …123", "New number · …456", "Meena Shop · …555", "saved", "the new number", "tomorrow", "yes"])
def test_a_short_answer_stays_an_answer(text: str) -> None:
    assert not is_fresh_instruction(text), text


def _plan(people: list[dict[str, Any]], name: str, instruction: str, save: Any = None) -> Any:
    return build_plan(PlanDraft.model_validate(_call(name)), source=DbContactSource(FakeDb(people)), language="en", provided=None, school=False, instruction=instruction, save_person=save)


def test_which_kiran_gives_one_button_per_person_and_the_tapped_one_is_that_person() -> None:
    asked = _plan(KIRANS, "kiran", "call kiran")
    assert asked.question is not None
    parsed = which_options(asked.question)
    assert parsed is not None
    heading, options = parsed
    assert heading == "Which kiran?" and len(options) == 3 and len(set(options)) == 3, options
    assert sorted(options) == sorted(["Swathi Kiran · …101", "Kiran Kumar · …202", "Kiran Kumar · …303"])
    for label, n in (("Kiran Kumar · …303", 13), ("Kiran Kumar · …202", 12), ("Swathi Kiran · …101", 11)):
        for model_says in ("kiran", label):   # whatever name the model keeps, the tapped label decides
            planned = _plan(KIRANS, model_says, f"call kiran\n(The owner was asked: {asked.question} Answer: {label})")
            assert planned.question is None, (label, model_says, planned.question)
            assert [p.contact_id for p in planned.people] == [uuid.UUID(int=n)], (label, model_says)


def test_two_people_with_the_same_name_and_digits_still_get_two_labels() -> None:
    twins = [{**KIRANS[1], "n": 21}, {**KIRANS[1], "n": 22}]
    people = DbContactSource(FakeDb(twins)).by_name("kiran", 20)
    assert len(set(person_labels(people))) == 2 and person_labels(list(reversed(people))) == list(reversed(person_labels(people))), "the same person keeps the same label on the next turn"


def _chat(answers: list[Any], people: list[dict[str, Any]], repo: FakeTasksRepository | None = None) -> tuple[Any, FakeTasksRepository]:
    llm, db, tasks = Scripted(*answers), FakeTurnDb(people), repo or FakeTasksRepository()
    agents = SimpleNamespace(assistant_db=lambda token, run_id: db, assistant_llm=lambda: llm, llm_for=lambda job: (lambda: llm), unavailable=None)
    client, _ = make_client(agents=agents, tasks=TasksService(tasks, FakeDialer(), FixedKnowledge([])), outbox=FakeOutbox())  # type: ignore[arg-type]
    return client, tasks


def _said(evs: list[tuple[str, dict[str, Any]]]) -> str:
    return "".join(d["delta"] for n, d in evs if n == "text").strip()   # the stream is word by word


@pytest.mark.parametrize(("language", "text"), [("en", "call Ramesh Rao on 90000 12345 and say hello"), ("te", "call Ramesh Rao on 90000 12345 and say hello")])
def test_a_complete_request_for_a_listed_number_says_do_not_call_in_the_chats_language(language: str, text: str) -> None:
    client, tasks = _chat([_call("Ramesh Rao")], [LISTED, OPEN])
    evs = events(turn(client, text, language=language))
    expected = {str(key): sentence for key, sentence in words.DNC_REFUSED["call"].items()}[language]
    assert _said(evs) == expected
    assert done(evs)["kind"] == "answer" and not [n for n, _ in evs if n in ("confirm_action", "work_card", "clarify")], "no card, no question, nothing to say yes to"
    assert all(t["status"] == "cancelled" for t in tasks.tasks.values())


def test_naming_the_listed_contact_says_the_same_and_never_the_generic_line() -> None:
    client, _ = _chat([_call("Gowtham Reddy")], [LISTED, OPEN])
    assert _said(events(turn(client, "call Gowtham Reddy"))) == words.DNC_REFUSED["call"]["en"]


def test_a_new_name_with_someone_elses_number_says_whose_it_is_instead_of_asking_for_the_number() -> None:
    client, _ = _chat([_call("Ramesh Rao")], [LISTED, OPEN])
    said = _said(events(turn(client, "call Ramesh Rao on 90000 55555 and say hello")))
    assert said == 'That number is saved as Meena Shop, not Ramesh Rao. To go ahead, say "call Meena Shop".'


@pytest.mark.parametrize(("error", "expected"), [(RuntimeError("boom"), words.PLAN_FAILED["en"]), (LlmRateLimited(), words.PLAN_BUSY["en"])])
def test_a_real_failure_of_a_complete_request_says_why(error: Exception, expected: str) -> None:
    client, _ = _chat([error], [OPEN])
    said = _said(events(turn(client, "call Ramesh Rao on 90000 12345 and say hello")))
    assert said == expected and said != words.CANNOT_PLAN["en"]


# ------------------------------------------------------------------ the suggested questions ("What needs me today?" crashed on staging, 7 Dec 2026)
@pytest.mark.parametrize("kind", get_args(Target.model_fields["type"].annotation))
def test_every_kind_of_item_on_todays_list_can_be_a_source_of_an_answer(kind: str) -> None:
    record = uuid.uuid4()
    source = source_of(Item("h1", kind, record, "Something to look at", {}, (kind, record)))
    assert source.kind in get_args(SourceType) and (source.target is None or source.target.type in get_args(OpenType))
    assert source.label == "Something to look at"


def test_every_kind_a_tool_names_is_known() -> None:
    text = "".join(p.read_text() for p in (Path(__file__).resolve().parents[1] / "app/assistant").glob("*.py"))
    assert set(re.findall(r'state\.add\(\s*"([a-z_]+)"', text)) <= set(get_args(SourceType))


def _chips() -> list[tuple[str, str, str]]:
    found: dict[str, Any] = {}

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key.startswith("ask.chip."):
                    found[key] = value
                else:
                    walk(value)

    walk(json.loads((Path(__file__).resolve().parents[3] / "apps/web/i18n/strings/app.json").read_text(encoding="utf-8")))
    return [(key, language, value[language]) for key, value in sorted(found.items()) for language in ("en", "te", "hi", "kn")]


@pytest.mark.parametrize(("key", "language", "text"), _chips())
def test_a_suggested_question_is_never_general_chat_nor_an_outreach_order(key: str, language: str, text: str) -> None:
    intent = classify(text, None)
    if key.startswith("ask.chip.find"):
        assert intent.reason == "find_new_customers", (key, language, text, intent)
    else:
        assert intent.kind == "business", (key, language, text, intent)


# ------------------------------------------------------------------ a typed number that is not the saved one (a wrong phone would ring)
RAVI = {"n": 31, "name": "Ravi Teja", "phone": "+91 90000 44123", "status": "new", "age": 1, "wa": "granted"}


def _saver(people: list[dict[str, Any]], listed: tuple[str, ...] = ()) -> Any:
    def save(name: str, phone: str) -> str:
        digits = re.sub(r"\D", "", phone)[-10:]
        if not any(re.sub(r"\D", "", p["phone"] or "").endswith(digits) for p in people):
            people.append({"n": 900 + len(people), "name": name, "phone": "+91" + digits, "status": "new", "age": 0, "wa": "unknown", "suppressed": digits in listed})
        return ""

    return save


def test_a_number_that_differs_from_the_saved_one_is_asked_never_chosen() -> None:
    people = [dict(RAVI)]
    asked = _plan(people, "Ravi Teja", "call Ravi Teja on 90000 77456", save=_saver(people))
    assert asked.question == "Ravi Teja's saved number ends 123, and you typed one ending 456. Which should I call? Saved number · …123, New number · …456"
    assert asked.plan is None and len(people) == 1, "nothing planned and nobody saved until the owner says which"
    assert which_options(asked.question) == ("Ravi Teja's saved number ends 123, and you typed one ending 456. Which should I call?", ["Saved number · …123", "New number · …456"])


@pytest.mark.parametrize(("answer", "digits"), [("Saved number · …123", "123"), ("saved", "123"), ("123", "123"), ("New number · …456", "456"), ("the new number", "456"), ("456", "456")])
def test_the_answer_decides_which_phone(answer: str, digits: str) -> None:
    people = [dict(RAVI)]
    planned = _plan(people, "Ravi Teja", f"call Ravi Teja on 90000 77456\n(The owner was asked: which? Answer: {answer})", save=_saver(people))
    assert planned.question is None and [(p.phone or "")[-3:] for p in planned.people] == [digits], (answer, planned.question)


def test_do_not_call_is_checked_for_whichever_number_is_chosen() -> None:
    people = [{**RAVI, "suppressed": True}]
    new = _plan(people, "Ravi Teja", "call Ravi Teja on 90000 77456\n(The owner was asked: which? Answer: New number · …456)", save=_saver(people))
    assert new.plan is not None and new.plan["contacts_total"] == 1, "the new number is not listed"
    people = [dict(RAVI)]
    listed = _plan(people, "Ravi Teja", "call Ravi Teja on 90000 77456\n(The owner was asked: which? Answer: New number · …456)", save=_saver(people, listed=("9000077456",)))
    assert listed.plan is not None and listed.plan["contacts_total"] == 0 and listed.plan["consent"]["reason_counts"] == {"suppressed": 1}


def test_the_same_number_goes_ahead_and_several_namesakes_are_told_apart_by_it() -> None:
    assert _plan([dict(RAVI)], "Ravi Teja", "call Ravi Teja on +91 90000 44123").question is None
    one = _plan(KIRANS, "kiran", "call kiran on 90000 33303")
    assert one.question is None and [p.contact_id for p in one.people] == [uuid.UUID(int=13)]
    asked = _plan(KIRANS, "kiran", "call kiran on 90000 77456")
    assert asked.question is not None and which_options(asked.question) is not None and asked.question.endswith("New number · …456")


def test_calling_me_on_another_number_asks_too() -> None:
    people = [dict(RAVI)]
    asked = build_plan(PlanDraft.model_validate(_call("me")), source=DbContactSource(FakeDb(people)), language="en", provided=None, school=False,
                       instruction="call me on 90000 77456", save_person=_saver(people), myself=lambda: Myself("Ravi Teja", "+91 90000 44123"))
    assert asked.question is not None and "ends 123" in asked.question and "ending 456" in asked.question


@pytest.mark.parametrize("text", ["send Ravi: our shop number is 90000 77456", "call Ravi and tell him to call me on 90000 77456", "call Ravi and give him my number 90000 77456"])
def test_a_number_that_is_part_of_what_to_say_is_not_a_destination(text: str) -> None:
    assert destination_number(text, None) is None, text


def test_a_number_inside_the_message_is_not_a_destination_and_a_plain_one_is() -> None:
    assert destination_number("tell Ravi on WhatsApp 90000 77456 is the new line", "90000 77456 is the new line") is None
    assert destination_number("call Ravi on 90000 77456", None) == "9000077456"
    assert destination_number("Ravi 9000077456 ki call cheyyi", None) == "9000077456"


def test_in_the_chat_a_plain_call_with_another_number_asks_with_two_buttons_and_dials_nothing() -> None:
    client, tasks = _chat([_call("Meena Shop")], [LISTED, OPEN])
    evs = events(turn(client, "call Meena Shop on 90000 77456"))
    card = next(d["card"] for n, d in evs if n == "work_card")
    assert card["kind"] == "choose" and [o["value"] for o in card["options"]] == ["Saved number · …555", "New number · …456"]
    assert done(evs)["kind"] == "clarify" and not [n for n, _ in evs if n == "confirm_action"] and all(t["status"] == "needs_answer" for t in tasks.tasks.values())


def test_tapping_new_number_in_the_chat_answers_the_question_and_uses_it() -> None:
    client, tasks = _chat([_call("Meena Shop"), _call("Meena Shop")], [dict(LISTED), dict(OPEN)])
    first = events(turn(client, "call Meena Shop on 90000 12345"))   # the typed number is the one on the Do-Not-Call list
    conversation = next(d["conversation_id"] for n, d in first if "conversation_id" in d)
    evs = events(turn(client, "New number · …345", conversation=uuid.UUID(conversation)))
    assert _said(evs) == words.DNC_REFUSED["call"]["en"], _said(evs)
