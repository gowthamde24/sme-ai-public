"""3 Dec 2026, the owner's second Bhavani call: the whisper 'ask how he is' was received, applied and in the system prompt of the next reply, and the model did not do it. Now (1) the note is ALSO added to the last user
message of that one request, and (2) the FIRST sentence of that reply is checked once against the note by a cheap model call, and if it does not do it the reply is asked for again once with a harder instruction.
Only a reply that carries a note is touched. Fakes only."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from typing import Any

import pytest

from app.conversation.fakes import FakeAudioSource, FakePlayout, FakeStt, FakeTts
from app.conversation.pipeline import Conversation
from app.telephony.call_session import CallVoiceSession
from tests.test_to_takeover_switch import Line
from tests.test_whisper_and_lines import NOTE, fake_session, run

CHECK = "You check ONE sentence"
BAD = "అవునండీ, next month బాగుంటుంది. ఏ రోజు వీలవుతుంది?"
GOOD = "మీరు ఎలా ఉన్నారు అండీ? ఏ రోజు వీలవుతుంది?"


class Seen:
    def __init__(self, replies: list[str], verdicts: list[str] | None = None, *, hang_check: bool = False) -> None:
        self.replies, self.verdicts, self.hang_check = list(replies), list(verdicts or []), hang_check
        self.systems: list[str] = []
        self.requests: list[list[dict[str, str]]] = []
        self.checks: list[str] = []
        self.fixed_reply = False

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        if system.startswith(CHECK):
            self.checks.append(messages[-1]["content"])
            if self.hang_check:
                await asyncio.sleep(5)
            yield self.verdicts.pop(0) if self.verdicts else "YES"
            return
        self.systems.append(system)
        self.requests.append(messages)
        yield self.replies.pop(0) if self.replies else "సరే అండీ."


def build(llm: Seen, line: Line) -> tuple[Conversation, Any]:
    me = fake_session(line)
    conv = Conversation(stt=FakeStt(), llm=llm, tts=FakeTts(), playout=FakePlayout(), session=me.conv.session, models={"fast": "f", "strong": "s"})
    me.conv = conv
    conv.before_reply = me.for_reply
    return conv, me


def turns(llm: Seen, n: int, *, whisper_at: int | None = None, caplog: pytest.LogCaptureFixture | None = None) -> list[str]:
    async def go() -> list[str]:
        line = Line()
        conv, _ = build(llm, line)
        said: list[str] = []
        for i in range(n):
            if i == whisper_at:
                line.whispers.append(NOTE)
            tm = await conv.run_turn(FakeAudioSource())
            said.append(tm.reply_text)
        return said

    if caplog is None:
        return run(go())  # type: ignore[no-any-return]
    with caplog.at_level(logging.INFO):
        return run(go())  # type: ignore[no-any-return]


def test_the_note_is_in_the_last_user_message_of_that_one_request_and_not_in_the_next_one_or_the_history() -> None:
    llm = Seen(["సరే అండీ.", GOOD, "సరే అండీ."], ["YES"])
    said = turns(llm, 3, whisper_at=1)
    first, second, third = llm.requests
    assert NOTE not in first[-1]["content"] and NOTE not in third[-1]["content"], "given to ONE reply"
    assert second[-1]["role"] == "user" and f"- {NOTE}" in second[-1]["content"] and CallVoiceSession.WHISPER_TURN in second[-1]["content"]
    assert second[-1]["content"].index(CallVoiceSession.WHISPER_TURN) > 0, "after the caller's own words"
    assert f"- {NOTE}" in llm.systems[1], "and still in the system prompt of that reply"
    assert said[1] == GOOD


def test_a_first_sentence_that_does_the_note_is_spoken_with_one_check_and_no_second_request(caplog: pytest.LogCaptureFixture) -> None:
    llm = Seen(["సరే అండీ.", GOOD, "సరే అండీ."], ["YES"])
    said = turns(llm, 3, whisper_at=1, caplog=caplog)
    assert len(llm.requests) == 3 and len(llm.checks) == 1, "one check, on the whispered reply only"
    assert "మీరు ఎలా ఉన్నారు అండీ?" in llm.checks[0] and "ask how is she" in llm.checks[0] and BAD not in llm.checks[0]
    assert said[1] == GOOD
    assert "phone_whisper_check result=followed try=1" in caplog.text and NOTE not in caplog.text, "a closed word in the log, never the note"


def test_a_first_sentence_that_does_not_is_asked_again_once_and_the_second_try_is_what_is_said(caplog: pytest.LogCaptureFixture) -> None:
    llm = Seen(["సరే అండీ.", BAD, GOOD, "సరే అండీ."], ["NO", "YES"])
    said = turns(llm, 3, whisper_at=1, caplog=caplog)
    assert len(llm.requests) == 4 and len(llm.checks) == 2
    retry = llm.requests[2][-1]["content"]
    assert "[RETRY:" in retry and NOTE in retry and "FIRST sentence" in retry, "the harder instruction names the note and the first sentence"
    assert said[1] == GOOD, "what is spoken is the second try; the first draft is not"
    assert "phone_whisper_check result=retry try=1" in caplog.text and "result=followed try=2" in caplog.text


def test_when_the_second_try_fails_too_it_is_spoken_anyway_and_logged_as_not_followed(caplog: pytest.LogCaptureFixture) -> None:
    llm = Seen(["సరే అండీ.", BAD, "సరే అండీ, next month.", "సరే అండీ."], ["NO", "NO"])
    said = turns(llm, 3, whisper_at=1, caplog=caplog)
    assert len(llm.requests) == 4 and said[1] == "సరే అండీ, next month."
    assert "result=whisper_not_followed try=2" in caplog.text


def test_a_check_that_is_late_never_holds_the_reply() -> None:
    async def go() -> list[str]:
        llm = Seen(["సరే అండీ.", GOOD], hang_check=True)
        line = Line()
        conv, _ = build(llm, line)
        conv.WHISPER_CHECK_S = 0.05
        said = []
        for i in range(2):
            if i == 1:
                line.whispers.append(NOTE)
            said.append((await conv.run_turn(FakeAudioSource())).reply_text)
        assert len(llm.requests) == 2
        return said

    assert run(go())[1] == GOOD, "a check that cannot be made counts as passed"


def test_a_fixed_line_of_the_phone_and_a_reply_with_no_note_are_never_checked() -> None:
    llm = Seen(["సరే అండీ.", "ఒక fixed line.", "సరే అండీ."])
    llm.fixed_reply = True
    turns(llm, 3, whisper_at=1)
    assert llm.checks == [] and len(llm.requests) == 3, "fixed line: no check, no second request"
    plain = Seen(["a", "b", "c"])
    turns(plain, 3)
    assert plain.checks == [] and len(plain.requests) == 3, "no note: no extra model call at all"


def test_the_turn_text_is_none_without_a_note_and_names_the_hard_rules() -> None:
    me = fake_session(Line())
    assert me.for_reply() is None
    text = CallVoiceSession.WHISPER_TURN
    assert "THIS REPLY ONLY" in text and "never read it out" in text and "VERY FIRST sentence" in text and "before any acknowledgement" in text and "how to talk" in text
    for word in ("truth", "promises", "personal data", "AI"):
        assert word in text


def test_the_note_says_plainly_it_is_about_the_person_on_the_phone_and_is_to_be_said_to_them_directly() -> None:
    """3 Dec 2026, the owner's third call: 'ask how is she?' (she = the mother on the line) came out as 'how is the girl?': the model took 'she' for a third person."""
    for text in (CallVoiceSession.WHISPER_HEAD, CallVoiceSession.WHISPER_TURN):
        assert "THE PERSON ON THE PHONE" in text and "mean THAT person" in text and "second person" in text and "never about them in the third person" in text
        assert "never use a gendered word for them because of it" in text
        assert "answer anything the caller just asked, using only facts you were given; add no other claim" in text
    assert "speaking TO the person on the phone" in Conversation.WHISPER_CHECK_SYSTEM and "third person" in Conversation.WHISPER_CHECK_SYSTEM
