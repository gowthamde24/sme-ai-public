"""3 Dec 2026, the owner's second Bhavani call: the caller asked 'కాస్ట్ చెప్తారా?' (can you tell the cost?) after the one 'anything else?' and the reply was the answer + 'సరే, thank you, bye!' + the end mark, and the line hung
up. A goodbye is allowed only when the caller's last turn is not a question. Fakes only."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import pytest

from app.conversation import owner_note
from app.telephony import closing
from app.telephony.phone_llm import PhoneLlm

LOG_CASE_REPLY = "ధర ఈ call లో చెప్పలేనండీ, shop కి వస్తే అక్కడ చూడొచ్చు. సరే, thank you, bye! [END]"
ANSWER = "ధర ఈ call లో చెప్పలేనండీ, shop కి వస్తే అక్కడ చూడొచ్చు."


def run(coro: Any) -> Any:
    return asyncio.run(coro)


async def pieces_of(text: str, size: int) -> AsyncIterator[str]:
    for i in range(0, len(text), size):
        yield text[i : i + size]


async def collect(source: AsyncIterator[str]) -> str:
    return "".join([p async for p in source])


@pytest.mark.parametrize("text", ["కాస్ట్ చెప్తారా?", "కాస్ట్ చెప్తారా", "ధర ఎంత అండి", "what is the price", "what is the price?", "क्या दाम बताएंगे", "எவ்வளவு விலை", "എത്രയാണ് വില", "ఉందా", "Can you tell me the cost", "మీ దగ్గర ఉన్నాయా"])
def test_a_question_is_a_question_in_every_call_language(text: str) -> None:
    assert closing.is_question(text)


@pytest.mark.parametrize("text", ["ఓకే.", "సరే అండి", "అంతే", "no thanks, that's all", "okay", "ठीक है", "అవును, వస్తాను", "ఇంక చాలు అనుకుంటా", "వస్తా", ""])
def test_a_statement_or_an_ending_is_not_a_question(text: str) -> None:
    assert not closing.is_question(text)


@pytest.mark.parametrize("size", [1, 3, 7, 200])
def test_the_goodbye_and_the_end_mark_are_taken_out_whatever_size_the_pieces_arrive_in(size: int) -> None:
    stripper = closing.GoodbyeStripper()
    said = run(collect(stripper.run(pieces_of(LOG_CASE_REPLY, size))))
    assert stripper.stripped
    assert said.strip() == ANSWER, said   # the answer is whole; no 'thank you', no 'bye', no [END], no 'సరే,' left on its own
    assert "bye" not in said and "thank" not in said.lower() and "[END]" not in said and not said.rstrip().endswith("సరే,")


def test_a_reply_without_a_goodbye_passes_through_untouched() -> None:
    stripper = closing.GoodbyeStripper()
    text = "రెండు వందల యాభై రూపాయలు అండీ. ఏ రోజు రావచ్చు?"
    assert run(collect(stripper.run(pieces_of(text, 5)))) == text and not stripper.stripped


class Inner:
    def __init__(self, reply: str, size: int = 4) -> None:
        self.reply, self.size = reply, size
        self.systems: list[str] = []

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        async for piece in pieces_of(self.reply, self.size):
            yield piece


def phone(reply: str, events: list[str]) -> PhoneLlm:
    return PhoneLlm(Inner(reply), "Lakshmi Narasimha Silks", lambda: "te", on_event=events.append)


HISTORY = [
    {"role": "assistant", "content": "నమస్కారం అండీ."},
    {"role": "user", "content": "ఓకే."},
    {"role": "assistant", "content": "సరే అండీ, ఇంకేమైనా ఉంటే చెప్పండి."},
]


def reply_to(caller: str, reply: str, events: list[str]) -> str:
    llm = phone(reply, events)
    said: str = run(collect(llm.stream("SYSTEM", [*HISTORY, {"role": "user", "content": caller}], "m")))
    return said


def test_the_log_case_a_new_question_after_the_invitation_gets_its_answer_and_no_goodbye_and_no_hang_up() -> None:
    events: list[str] = []
    said = reply_to("కాస్ట్ చెప్తారా?", LOG_CASE_REPLY, events)
    assert ANSWER.rstrip(".") in said and "bye" not in said and "[END]" not in said
    assert "end" not in events, "the end mark is not acted on: the line is not armed to hang up"
    assert "invited" in events, "the call goes on: about five quiet seconds, then the one short goodbye (the same rule as after 'anything else?')"


def test_a_goodbye_after_a_statement_still_closes_the_call() -> None:
    events: list[str] = []
    said = reply_to("సరే, అలాగే వస్తాను.", "సరే అండీ, thank you, bye! [END]", events)
    assert "bye" in said and "end" in events


def test_saying_there_is_nothing_more_still_gets_the_one_short_goodbye() -> None:
    events: list[str] = []
    said = reply_to("అంతే", "ఏదో [END]", events)
    assert "end" in events and said.strip()


def test_the_owners_one_reply_note_is_not_the_callers_words() -> None:
    note = owner_note.MARK + " The caller cannot hear it. ... saying you are an AI. The instruction:\n- ask how he is]"
    assert owner_note.caller_text("కాస్ట్ చెప్తారా?\n\n" + note) == "కాస్ట్ చెప్తారా?"
    assert owner_note.caller_text("ఓకే.") == "ఓకే."
    events: list[str] = []
    # the note names the AI, a refusal-like word and a question: none of it may reach the phone's triggers or the question test
    said = reply_to("సరే అలాగే.\n\n" + note, "సరే అండీ, thank you, bye! [END]", events)
    assert "end" in events and "bye" in said


def test_a_goal_prompt_asked_for_twice_is_the_same_text_so_the_provider_cache_still_hits() -> None:
    from app.telephony import persona

    calls: list[str] = []

    @persona.stable_per_language
    def build(lang: str) -> str:
        calls.append(lang)
        return f"{lang}-" + "x" * 8   # (the real builder carries a random delimiter: a second build would differ)

    assert build("te") == build("te") and build("en") != build("te") and calls == ["te", "en"]
    raw = persona.outbound_goal_prompt(business="B", assistant="A", language="te", goal="g")
    again = persona.outbound_goal_prompt(business="B", assistant="A", language="te", goal="g")
    assert raw != again, "the builder itself is random per call: that is why the call must build it once"
