"""8 Dec 2026 (owner, staging): "mark send Test Two as contacted" asked which Test Two, with buttons; the tap was answered "I cannot change that". A button sends only its label and nothing remembered what had
been asked, for every record action (also "stop messaging"). The original request is now read again and applied to the one picked."""

# ruff: noqa: E501

from __future__ import annotations

import uuid
from typing import Any

import pytest

from app.assistant_work import router
from app.assistant_work.choices import tapped
from app.assistant_work.routed import WORDS
from tests.fakes import auth
from tests.test_aw_files import BASE, cards_of, events, text_of
from tests.test_aw_router import world
from tests.test_record_actions import FakeTools

LEADS = [
    {"id": "11111111-1111-4111-8111-00000000000a", "contact_id": "22222222-2222-4222-8222-00000000000a", "display_name": "Send Test Two", "status": "new", "source": "pasted_list", "created_at": "2026-12-07T10:00:00Z"},
    {"id": "11111111-1111-4111-8111-00000000000b", "contact_id": "22222222-2222-4222-8222-00000000000b", "display_name": "Test Customer Two", "status": "new", "source": "google_sheet", "created_at": "2026-12-02T10:00:00Z"},
]


def chat(monkeypatch: pytest.MonkeyPatch, action: str, **args: Any) -> tuple[Any, FakeTools, list[str]]:
    client, *_ = world()
    tools, routed_texts = FakeTools(), []
    monkeypatch.setattr("tests.test_record_actions.LEADS", LEADS)
    monkeypatch.setattr("app.assistant_work.service.Tools", lambda app: tools)

    def route(runtime: Any, token: str, tenant_id: uuid.UUID, text: str, language: str, history: list[str] | None = None) -> router.Routed:
        routed_texts.append(text)
        return router.Routed("do", action="record", args={"record_action": action, "target": "Test Two", **args})

    monkeypatch.setattr(router, "route", route)
    monkeypatch.setattr(router, "touches", lambda text: "mark" in str(text) or "stop" in str(text))
    return client, tools, routed_texts


def say(client: Any, conversation: str, text: str) -> list[tuple[str, dict[str, Any]]]:
    return events(client.post(f"{BASE}/turns", json={"message_id": str(uuid.uuid4()), "conversation_id": conversation, "text": text, "language": "en"}, headers=auth("a_owner")))


def writes(tools: FakeTools) -> list[Any]:
    return [c for c in tools.calls if c.tool != "leads.list_leads"]


@pytest.mark.parametrize(("action", "args", "request_", "tool"), [
    ("lead_status", {"status": "in_review"}, "mark Test Two as contacted", "leads.update_leads"),
    ("stop_messaging", {}, "stop messaging Test Two", "contacts.suppress"),
])
def test_a_tapped_button_does_what_was_asked_to_the_one_tapped(monkeypatch: pytest.MonkeyPatch, action: str, args: dict[str, Any], request_: str, tool: str) -> None:
    client, tools, routed = chat(monkeypatch, action, **args)
    conversation = str(uuid.uuid4())
    asked = say(client, conversation, request_)
    (card,) = [c for c in cards_of(asked) if c.get("kind") == "choose"]
    assert writes(tools) == [] and len(card["options"]) == 2
    value = next(o["value"] for o in card["options"] if o["value"].startswith("Send Test Two"))
    said = say(client, conversation, value)
    (write,) = writes(tools)
    assert write.tool == tool
    assert LEADS[0]["id"] in str(write.path) or LEADS[0]["contact_id"] in str(write.path), write
    assert LEADS[1]["id"] not in str(write.path) and LEADS[1]["contact_id"] not in str(write.path)
    assert routed == [request_, request_], "the owner's own earlier words are read again, not the label"
    assert "Done" in text_of(said)


def test_something_else_after_the_question_is_not_a_pick(monkeypatch: pytest.MonkeyPatch) -> None:
    client, tools, _ = chat(monkeypatch, "lead_status", status="in_review")
    conversation = str(uuid.uuid4())
    say(client, conversation, "mark Test Two as contacted")
    say(client, conversation, "thank you")
    assert writes(tools) == []


def history(question: str, request: str = "mark him as contacted") -> list[dict[str, Any]]:
    return [{"role": "user", "body": request}, {"role": "assistant", "body": question}]


@pytest.mark.parametrize("language", ["en", "te", "hi", "kn"])
def test_every_record_question_in_every_language_is_known(language: str) -> None:
    which = WORDS["which"][language].format(name="Test Two", options="Send Test Two · pasted list · 7 Dec; Test Customer Two · google sheet · 2 Dec")
    assert tapped(history(which), "Test Customer Two · google sheet · 2 Dec") == ("mark him as contacted", "Test Customer Two · google sheet · 2 Dec", 0)
    assert tapped(history(which), "lead Send Test Two · pasted list · 7 Dec") == ("mark him as contacted", "Send Test Two · pasted list · 7 Dec", 0)
    assert tapped(history(which), "Send Test Two") is not None and tapped(history(which), "yes") is None and tapped(history(which), "Test Two") is None
    for key in ("did_you_mean", "confirm_name"):
        one = WORDS[key][language].format(name="Kiran", options="Karan Singh · Guntur · 2 Dec")
        for reply in ("Karan Singh", "yes", "అవును"):
            assert tapped(history(one), reply) == ("mark him as contacted", "Karan Singh · Guntur · 2 Dec", 0), (key, reply)
        assert tapped(history(one), "no") is None


def test_a_pick_that_was_asked_about_again_still_finds_the_first_request() -> None:
    first = WORDS["which"]["en"].format(name="Ravi", options="Ravi · A; Ravi Kumar · B")
    second = WORDS["which"]["en"].format(name="Ravi", options="Ravi · A · 1; Ravi · A · 2")
    chain = [*history(first, "archive Ravi"), {"role": "user", "body": "Ravi · A"}, {"role": "assistant", "body": second}]
    assert tapped(chain, "Ravi · A · 2") == ("archive Ravi", "Ravi · A · 2", 0)


def test_an_ordinary_answer_is_not_a_question() -> None:
    assert tapped(history("Done: Anita Devi: status new -> in_review. Tap Undo to put it back."), "yes") is None
    assert tapped([], "yes") is None
