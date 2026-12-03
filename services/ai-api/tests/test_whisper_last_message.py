"""3 Dec 2026, the owner's second Bhavani call: the whisper 'ask how he is' was received, applied and in the system prompt of the next reply, and the model did not do it (a replay of that reply with the product's goal prompt: the
system prompt alone was followed in about 1 of 4; with the instruction also in the last user message of the request, about 5 of 6). So a whisper is ALSO added to the last user message of the one request. Fakes only."""

# ruff: noqa: E501
from __future__ import annotations

from collections.abc import AsyncIterator

from app.conversation.fakes import FakeAudioSource, FakePlayout, FakeStt, FakeTts
from app.conversation.pipeline import Conversation
from app.telephony.call_session import CallVoiceSession
from tests.test_to_takeover_switch import Line
from tests.test_whisper_and_lines import NOTE, fake_session, run


class Seen:
    def __init__(self) -> None:
        self.systems: list[str] = []
        self.requests: list[list[dict[str, str]]] = []

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        self.systems.append(system)
        self.requests.append(messages)
        yield "సరే అండీ."


def test_the_note_is_in_the_last_user_message_of_that_one_request_and_not_in_the_history_or_the_next_request() -> None:
    async def go() -> tuple[Seen, list[dict[str, str]]]:
        line = Line()
        me = fake_session(line)
        llm = Seen()
        conv = Conversation(stt=FakeStt(), llm=llm, tts=FakeTts(), playout=FakePlayout(), session=me.conv.session, models={"fast": "f", "strong": "s"})
        me.conv = conv
        conv.before_reply = me.for_reply
        await conv.run_turn(FakeAudioSource())   # reply 1: no note
        line.whispers.append(NOTE)
        await conv.run_turn(FakeAudioSource())   # reply 2: the note
        await conv.run_turn(FakeAudioSource())   # reply 3: gone again
        return llm, conv.session.history

    llm, history = run(go())
    first, second, third = llm.requests
    assert NOTE not in first[-1]["content"] and NOTE not in third[-1]["content"], "given to ONE reply"
    assert second[-1]["role"] == "user" and f"- {NOTE}" in second[-1]["content"] and CallVoiceSession.WHISPER_TURN in second[-1]["content"], "in the last user message of this request"
    assert second[-1]["content"].index(CallVoiceSession.WHISPER_TURN) > 0, "after the caller's own words, which stay first"
    assert all(NOTE not in m["content"] for m in history), "never kept in the conversation's history"
    assert f"- {NOTE}" in llm.systems[1], "and still in the system prompt of that reply"


def test_the_turn_text_is_none_without_a_note_and_says_how_to_do_it_without_overriding_the_hard_rules() -> None:
    me = fake_session(Line())
    assert me.for_reply() is None
    text = CallVoiceSession.WHISPER_TURN
    assert "THIS REPLY ONLY" in text and "never read it out" in text and "begin your reply with ONE short spoken sentence" in text and "how to talk" in text
    assert "truth" in text and "promises" in text and "personal data" in text and "AI" in text


def test_a_hook_that_returns_nothing_changes_no_request() -> None:
    async def go() -> list[list[dict[str, str]]]:
        llm = Seen()
        me = fake_session(Line())
        conv = Conversation(stt=FakeStt(), llm=llm, tts=FakeTts(), playout=FakePlayout(), session=me.conv.session, models={"fast": "f", "strong": "s"})
        conv.before_reply = lambda: None
        await conv.run_turn(FakeAudioSource())
        return llm.requests

    (request,) = run(go())
    assert request[-1]["role"] == "user" and "OWNER" not in request[-1]["content"]
