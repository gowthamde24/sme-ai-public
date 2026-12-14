"""14 Dec 2026: the owner's live talk answered a plain "just book the visit" with the general "I couldn't complete this now" because the model's reply was not in the required shape on every try.

What is proven, through the real routes and the real runner with a scripted model: the ONE repair of a reply that was not usable forces the `reply` tool (no plain text, no other tool) and says WHAT was wrong
(cut off / plain text / no answer); the log line carries closed words only (stop reason, whether text was written, field names) and no text; when the repair fails too, the person reads a sentence that says what
to do next and is specific to the case (a visit asked, anything else), never the general one; and the Anthropic adapter forces the tool and reports how the call ended."""

# ruff: noqa: E501

from __future__ import annotations

import json
import logging
from typing import Any, Literal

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


# ---- 14 Dec 2026: the owner's Telugu question "show me some contacts" was cut off by the output cap ----------------------------------------------------------
TE_LIST = "ఇవి మీ మొదటి ఐదు కాంటాక్ట్‌లు: 1. రవి (కొత్త) 2. సుమతి (సంప్రదించాం) 3. కృష్ణ (కొత్త) 4. లక్ష్మి (కొత్త) 5. వెంకట్ (సంప్రదించాం). మిగతావి కావాలంటే చెప్పండి."


def test_a_telugu_reply_cut_off_by_the_cap_is_repaired_with_more_room_a_shorter_ask_and_the_reply_tool_forced() -> None:
    cut = Resp({"kind": "answer"}, stop="max_tokens")   # what the owner's cut looked like: only `kind` survived
    good = {"answer": TE_LIST, "kind": "clarify", "language": "te", "sources": []}   # (no record is in the fake tool result, so a source is not asked for: the question form passes the checks)
    model = Model(LOOK, cut, Resp(good))
    evs = run(model, "కొన్ని కాంటాక్ట్‌లు చూపించు")
    assert [r.max_output_tokens for r in model.requests] == [2400, 2400, 3000], "the Telugu cap, then the repair of a cut with more room"
    assert [r.force_final for r in model.requests] == [False, False, True]
    assert prompts.NOTE_REPAIR_CUT_OFF in " ".join(b.text for b in model.requests[2].blocks)
    assert text_of(evs).startswith("ఇవి మీ మొదటి ఐదు") and done(evs)["kind"] == "clarify"


def test_the_answer_comes_first_in_the_reply_tool_so_a_cut_after_it_loses_nothing() -> None:
    props = list(prompts.FINAL_REPLY.input_schema["properties"])
    assert props[0] == "answer" and set(props) == {"answer", "kind", "language", "sources"}
    assert prompts.FinalReply.model_validate(prompts.coerce_reply(prompts.FinalReply, {"answer": "x"}, "en")).kind == "answer", "a reply cut after the answer is still read"


def test_the_prompt_asks_for_a_short_list_answer_first_and_more_so_in_indian_scripts() -> None:
    assert "FIVE items" in prompts.LENGTH_RULE[False] and "under about 400 characters" in prompts.LENGTH_RULE[False] and "at most five items" in prompts.LENGTH_RULE[True]
    model = Model(Resp(GOOD))
    run(model, "how many enquiries today?")
    assert any("Write the `answer` field first" in b.text for b in model.requests[0].blocks)


def test_a_repair_that_is_cut_again_ends_in_the_plain_specific_sentence_not_the_general_one() -> None:
    cut = Resp({"kind": "answer"}, stop="max_tokens")
    model = Model(LOOK, cut, cut)
    evs = run(model, "show me some contacts")
    assert text_of(evs) == SHAPE_FAILED_PLAIN["en"] != COULD_NOT_ANSWER["en"]


def test_an_answer_that_only_left_out_waiting_items_survives_a_repair_that_is_cut_off() -> None:
    """The first run of the owner's evening: an answer that left out two waiting items was asked again ("complete"); the second try was cut off; the person got the general failure sentence. Now the earlier good
    answer is shown, with the missing items added from the tool's own list."""
    import uuid
    from types import SimpleNamespace

    from app.assistant.language import PLAIN_WORDS, WAITING_ALSO
    from app.assistant.runner import AssistantRunner
    from app.assistant.tools import State

    state = State()
    for n in range(3):
        item = state.add("lead", uuid.uuid4(), f"Customer {n}: waits", {"waiting_for_you": "x"}, ("lead", uuid.uuid4()))
        state.waiting.append(item.handle)
    runner = AssistantRunner(db=None, llm=None, ctx=SimpleNamespace(run_id=uuid.uuid4(), state=state))  # type: ignore[arg-type]
    first = {"kind": "answer", "answer": PLAIN_WORDS["en"], "language": "en", "sources": state.waiting[:1]}
    assert runner._judge(first, "en", set(), 2) == prompts.NOTE_REPAIR_COMPLETE
    held = runner._held
    assert held is not None and held.text.startswith(PLAIN_WORDS["en"]) and WAITING_ALSO["en"] in held.text and "Customer 2" in held.text


def test_the_live_talk_reply_may_use_700_tokens_and_the_phone_keeps_400() -> None:
    from app.browser_voice.runtime import LIVE_TALK_REPLY_MAX_TOKENS
    from app.conversation.providers import REPLY_MAX_TOKENS

    assert LIVE_TALK_REPLY_MAX_TOKENS == 700 and REPLY_MAX_TOKENS == 400


# ---- 14 Dec 2026 (assistant matrix): a Kannada follow-up plan hit the cap once and recovered; the repair path is covered for every Indian language -------------
KN_LIST = "ಈ ವಾರ ಫಾಲೋ-ಅಪ್ ಮಾಡಬೇಕಾದವರು: ರವಿ, ಸುಮತಿ, ಕೃಷ್ಣ, ಲಕ್ಷ್ಮಿ, ವೆಂಕಟ್. ಉಳಿದವರು ಬೇಕಾದರೆ ಕೇಳಿ."
HI_LIST = "इस हफ़्ते इन्हें फ़ॉलो-अप करना है: रवि, सुमति, कृष्णा, लक्ष्मी, वेंकट। बाकी चाहिए तो पूछिए।"


@pytest.mark.parametrize(("language", "question", "answer"), [("kn", "ಈ ವಾರ ಯಾರನ್ನು ಫಾಲೋ-ಅಪ್ ಮಾಡಬೇಕು, ಹೇಗೆ?", KN_LIST), ("hi", "इस हफ़्ते मुझे किसे फ़ॉलो-अप करना चाहिए, और कैसे?", HI_LIST)])
def test_a_kannada_or_hindi_reply_cut_off_by_the_cap_is_repaired_with_more_room_and_the_reply_tool_forced(language: str, question: str, answer: str) -> None:
    cut = Resp({"kind": "answer"}, stop="max_tokens")
    good = {"answer": answer, "kind": "clarify", "language": language, "sources": []}
    model = Model(LOOK, cut, Resp(good))
    evs = run(model, question)
    assert [r.max_output_tokens for r in model.requests] == [2400, 2400, 3000], "the Indian-script cap, then the repair of a cut with more room"
    assert [r.force_final for r in model.requests] == [False, False, True]
    assert text_of(evs) == answer and done(evs)["language"] == language


@pytest.mark.parametrize(("language", "question"), [("kn", "ಈ ವಾರ ಯಾರನ್ನು ಫಾಲೋ-ಅಪ್ ಮಾಡಬೇಕು, ಹೇಗೆ?"), ("hi", "इस हफ़्ते मुझे किसे फ़ॉलो-अप करना चाहिए, और कैसे?")])
def test_a_second_cut_in_kannada_or_hindi_ends_in_the_plain_specific_sentence_in_that_language(language: Literal["kn", "hi"], question: str) -> None:
    cut = Resp({"kind": "answer"}, stop="max_tokens")
    model = Model(LOOK, cut, cut)
    evs = run(model, question)
    assert text_of(evs) == SHAPE_FAILED_PLAIN[language] != COULD_NOT_ANSWER[language]
