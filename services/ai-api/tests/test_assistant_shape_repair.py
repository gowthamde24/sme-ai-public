"""14 Dec 2026: the owner's live talk answered a plain "just book the visit" with the general "I couldn't complete this now" because the model's reply was not in the required shape on every try.

What is proven, through the real routes and the real runner with a scripted model: the ONE repair of a reply that was not usable forces the `reply` tool (no plain text, no other tool) and says WHAT was wrong
(cut off / plain text / no answer); the log line carries closed words only (stop reason, whether text was written, field names) and no text; when the repair fails too, the person reads a sentence that says what
to do next and is specific to the case (a visit asked, anything else), never the general one; and the Anthropic adapter forces the tool and reports how the call ended."""

# ruff: noqa: E501

from __future__ import annotations

import json
import logging
from typing import Any

import httpx
import pytest

from app.agents.llm.anthropic import AnthropicClient, AnthropicConfig
from app.agents.llm.interface import (
    Block,
    LlmRequest,
    LlmResponse,
    TaskClass,
    ToolCall,
    Trust,
    Usage,
)
from app.assistant import prompts
from app.assistant.language import (
    COULD_NOT_ANSWER,
    SHAPE_FAILED_DRAFTS,
    SHAPE_FAILED_PLAIN,
    SHAPE_FAILED_VISIT,
)
from tests.test_ea_turns import done, events, text_of, turn, world


class Resp:
    """One scripted model call: how it ended, whether it wrote plain text, what the reply tool got."""

    def __init__(self, structured: dict[str, Any] | None = None, *, stop: str = "end_turn", text: bool = False, calls: tuple[ToolCall, ...] = ()) -> None:
        self.structured, self.stop, self.text, self.calls = structured, stop, text, calls


class Model:
    model_id = "fake-selftest"

    def __init__(self, *script: Resp) -> None:
        self.script = list(script)
        self.requests: list[LlmRequest] = []

    def complete(self, request: LlmRequest) -> LlmResponse:
        self.requests.append(request)
        r = self.script.pop(0)
        return LlmResponse(tool_calls=r.calls, structured=r.structured, usage=Usage(200, 100, 0), stop=r.stop, wrote_text=r.text)


def run(model: Model, question: str) -> list[tuple[str, dict[str, Any]]]:
    client, llm, _, _ = world()
    llm.complete = model.complete   # type: ignore[method-assign]
    return events(turn(client, question))


GOOD = {"kind": "answer", "answer": "Two enquiries came today.", "language": "en", "sources": []}
LOOK = Resp(calls=(ToolCall("get_today", {}),))


def test_the_repair_forces_the_reply_tool_and_names_what_went_wrong_when_the_answer_was_cut_off() -> None:
    model = Model(LOOK, Resp({}, stop="max_tokens"), Resp({"kind": "clarify", "answer": "Which customer, and what day and time?", "language": "en"}))
    evs = run(model, "just book the visit")
    assert [r.force_final for r in model.requests] == [False, False, True], "only the repair is forced"
    assert prompts.NOTE_REPAIR_CUT_OFF in " ".join(b.text for b in model.requests[2].blocks)
    assert text_of(evs) == "Which customer, and what day and time?" and done(evs)["kind"] == "clarify"


def test_plain_text_without_the_reply_tool_is_told_so_and_then_forced() -> None:
    model = Model(LOOK, Resp(None, text=True), Resp(GOOD))
    run(model, "how many enquiries today?")
    assert prompts.NOTE_REPAIR_NO_TOOL in " ".join(b.text for b in model.requests[2].blocks)
    assert model.requests[2].force_final is True


def test_the_log_says_what_shape_failed_in_closed_words_and_never_what_the_model_wrote(caplog: pytest.LogCaptureFixture) -> None:
    secret = "Ravi Kumar Saturday 2:30"
    model = Model(LOOK, Resp({"kind": "answer", "note": secret}, stop="max_tokens", text=True), Resp({"kind": "answer", "note": secret}))
    with caplog.at_level(logging.WARNING, logger="app.assistant.runner"):
        run(model, "how many enquiries today?")
    lines = [r.getMessage() for r in caplog.records if "gave no usable reply" in r.getMessage()]
    assert len(lines) == 2 and "stop=max_tokens text=yes reply_tool=yes fields=kind other_fields=1 answer=missing" in lines[0]
    assert secret not in caplog.text and "Ravi" not in caplog.text


def test_after_a_failed_repair_a_visit_question_gets_the_visit_sentence_not_the_general_one() -> None:
    model = Model(LOOK, Resp(None, text=True), Resp(None, text=True))
    evs = run(model, "just book the visit for Saturday 2:30")
    assert text_of(evs) == SHAPE_FAILED_VISIT["en"] != COULD_NOT_ANSWER["en"]
    assert "Visits" in text_of(evs) and "nothing is booked" in text_of(evs)
    assert done(evs)["kind"] == "answer" and len(model.requests) == 3, "one repair, then the sentence"


def test_after_a_failed_repair_any_other_question_is_asked_to_be_split() -> None:
    model = Model(LOOK, Resp({}), Resp({}))
    assert text_of(run(model, "how many enquiries today?")) == SHAPE_FAILED_PLAIN["en"]


def test_every_language_has_every_sentence_and_none_is_the_general_one() -> None:
    for table in (SHAPE_FAILED_VISIT, SHAPE_FAILED_DRAFTS, SHAPE_FAILED_PLAIN):
        assert set(table) == {"en", "te", "hi", "kn", "ta", "ml", "mr"} and all(t.strip() for t in table.values())
        assert all(table[k] != COULD_NOT_ANSWER[k] for k in table)
    assert "Visits" in SHAPE_FAILED_VISIT["te"]


def test_a_visit_question_in_telugu_ends_in_the_telugu_visit_sentence() -> None:
    model = Model(LOOK, Resp(None, text=True), Resp(None, text=True))
    assert text_of(run(model, "ఆ visit book చేయండి")) == SHAPE_FAILED_VISIT["te"]


# ---- the Anthropic adapter ------------------------------------------------------------------------------------------------------------------------
def _client(content: list[dict[str, Any]], stop: str | None) -> tuple[AnthropicClient, list[dict[str, Any]]]:
    seen: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        body: dict[str, Any] = {"content": content, "usage": {"input_tokens": 10, "output_tokens": 5}}
        if stop:
            body["stop_reason"] = stop
        return httpx.Response(200, json=body)

    config = AnthropicConfig(api_key="k", model="m", input_micros_per_mtok=1, output_micros_per_mtok=1)
    return AnthropicClient(config, client=httpx.Client(transport=httpx.MockTransport(handler))), seen


def _request(force: bool) -> LlmRequest:
    return LlmRequest(blocks=(Block(Trust.SYSTEM, "s"), Block(Trust.TRUSTED, "q")), tools=(), max_output_tokens=100, task_class=TaskClass.HARD, final_result=prompts.FINAL_REPLY, force_final=force)


def test_the_adapter_forces_the_reply_tool_only_on_a_repair() -> None:
    client, seen = _client([{"type": "tool_use", "name": "reply", "input": {"answer": "x"}}], "tool_use")
    client.complete(_request(False))
    client.complete(_request(True))
    assert seen[0]["tool_choice"] == {"type": "auto"}
    assert seen[1]["tool_choice"] == {"type": "tool", "name": "reply"}


@pytest.mark.parametrize(("content", "stop", "words", "text"), [
    ([{"type": "text", "text": "Saturday"}], "end_turn", "end_turn", True),
    ([{"type": "text", "text": "  "}, {"type": "tool_use", "name": "reply", "input": {}}], "max_tokens", "max_tokens", False),
    ([], "something_new", "other", False),
    ([], None, "", False),
])
def test_the_adapter_reports_how_the_call_ended_in_closed_words(content: list[dict[str, Any]], stop: str | None, words: str, text: bool) -> None:
    client, _ = _client(content, stop)
    out = client.complete(_request(False))
    assert out.stop == words and out.wrote_text is text
