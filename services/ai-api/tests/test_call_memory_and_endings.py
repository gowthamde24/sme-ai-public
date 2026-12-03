"""What a call remembers and how it ends (first real rehearsals, 30 Nov 2026): the assistant's
fixed lines are part of the history, an interrupted sentence is heard to its end, a goodbye closes
the call, and nothing claims to be checking while nothing is."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
from typing import Any

from app.conversation.fakes import (
    FakeAudioSource,
    FakeLlm,
    FakePlayout,
    FakeTts,
    ScriptedStt,
    Segment,
)
from app.conversation.parts import Session, TurnTimings
from app.conversation.pipeline import Conversation
from app.talk_training import guard
from app.telephony import persona
from app.telephony.phone_llm import PhoneLlm
from tests.test_dv_browser_voice import FakeSocket, fake_parts, session_of


def test_a_fixed_line_is_part_of_what_was_said() -> None:
    async def run() -> list[dict[str, str]]:
        session = session_of(FakeSocket(), fake_parts())
        history = session.conv.session.history
        await session._say("Hello, are you there?")  # noqa: SLF001 - before the caller spoke
        # a history starts with the caller: the opening is in the instructions
        assert history == []
        history += [
            {"role": "user", "content": "call me within one hour"},
            {"role": "assistant", "content": "Sure, within the hour."},
        ]
        await session._say("Hello, are you there?")  # noqa: SLF001
        history.append({"role": "user", "content": "I'm not there"})
        await session._say("Sorry, could you say that again?")  # noqa: SLF001
        return history

    assert asyncio.run(run()) == [
        {"role": "user", "content": "call me within one hour"},
        {"role": "assistant", "content": "Sure, within the hour. Hello, are you there?"},
        {"role": "user", "content": "I'm not there"},
        {"role": "assistant", "content": "Sorry, could you say that again?"},
    ]


def _conversation(stt: Any) -> Conversation:
    return Conversation(
        stt=stt,
        llm=FakeLlm(),
        tts=FakeTts(),
        playout=FakePlayout(),
        session=Session(system="s", language="en"),
        models={"fast": "m", "strong": "m"},
        semantic_turns=True,
    )


def _finish(heard: str, *segments: Segment) -> str:
    async def run() -> str:
        conv = _conversation(ScriptedStt(list(segments), scale=0.05))
        nothing_more = FakeAudioSource(speech_ms=0, trailing_ms=0)
        return await conv.finish_turn(nothing_more, TurnTimings(), heard)

    return asyncio.run(run())


def test_the_rest_of_an_interrupting_sentence_is_joined_to_its_first_words() -> None:
    whole = _finish("No, okay. Change my", Segment("phone number to the other one."))
    assert whole == "No, okay. Change my phone number to the other one."
    # words that already look finished still get a short wait for more
    more = _finish("I already said you", Segment("to call within one hour."))
    assert more == "I already said you to call within one hour."


def test_when_nothing_more_comes_the_first_words_are_the_turn() -> None:
    assert _finish("Stop, I have a question.") == "Stop, I have a question."


def _events(*pieces: str, caller: str = "okay") -> list[str]:
    seen: list[str] = []
    llm = PhoneLlm(FakeLlm(pieces), "Padma Silks", lambda: "en", on_event=seen.append)

    async def run() -> None:
        async for _ in llm.stream("s", [{"role": "user", "content": caller}], "m"):
            pass

    asyncio.run(run())
    return seen


def test_a_goodbye_without_the_word_bye_still_closes_the_call() -> None:
    for line in ("Have a good day.", "Okay, have a nice evening, Ravi!", "Sure. Take care."):
        assert _events("Sure, noted. ", line, caller="no, that's all") == ["end"], line   # (closing caller turn, 3 Dec 2026)
    for line in ("What day is good for you?", "Do you have a good day in mind?"):
        assert _events(line) == [], line


def _prompt(purpose: str) -> str:
    return persona.system_prompt(
        business="Padma Silks", assistant="Meera", language="en", purpose=purpose, facts=[],
        customer_first_name=None,
    )


def test_the_instructions_forbid_claiming_to_check_and_asking_again() -> None:
    inbound = _prompt("inbound")
    rules = ("NOTHING HAPPENS WHILE YOU SPEAK", "EARLIER TURNS ARE ABOVE", "WHY THEY WERE CALLED")
    for rule in rules:
        assert rule in inbound, rule
    assert "WHY THEY WERE CALLED" not in _prompt("callback")
    assert "check" not in guard.SAFE["en"].lower()


def test_wrong_number_no_and_busy_end_politely_and_no_line_claims_a_broken_line() -> None:
    prompt = _prompt("inbound")
    for words in ("wrong number", "not interested", "busy", "Never end without a goodbye"):
        assert words in prompt, words
    from app.telephony import apology, backchannel

    claims = ("line is", "లైన్", "लाइन", "ಲೈನ್", "லைன்", "ലൈൻ")
    for language, lines in apology.LINES.items():
        assert len(lines) == 2 and lines[0] != lines[1], language
        assert not any(word in line for line in lines for word in claims), language
    assert {"అవునండీ.", "సరేనండీ.", "అలాగేనండీ.", "అవును అండీ."} == set(backchannel.words_of("te"))  # noqa: E501
    assert {"ఆ.", "హా.", "అవును అండీ.", "సరే."} == set(backchannel.words_of("te", respectful=False))
