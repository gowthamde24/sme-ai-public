"""1 Dec 2026: the business's choice of how Telugu calls address a caller: సార్ / మేడం once it is clear (the default), or only అండీ. Held in the instructions of every kind of call AND in the last filter before speech;
other languages are not touched; the casual goal tone keeps its own no-title rule."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator
from typing import Any

import pytest

from app.agents.register.address import (
    ANDI_ONLY_RULE,
    CALL_TITLES_TE,
    call_address_rule,
    call_titles,
    caller_address,
)
from app.conversation.fallback import FallbackTts
from app.conversation.voices import default_config
from app.pronunciation.speech import SpeechText
from app.talk_training.guard import GuardedTts
from app.talk_training.models import TalkTraining
from app.telephony import persona
from app.telephony import tone as tone_mod


def incoming(choice: str | None, language: str = "te") -> str:
    doc: dict[str, Any] = {"tone": "friendly", **({"caller_address": choice} if choice else {})}   # (a saved document, with or without the choice)
    return persona.system_prompt(business="Sri Varnika Silks", assistant="Asha", language=language, purpose="inbound", goal=None, facts=[], allow_prices=False, customer_first_name=None, training=doc)


def goal(choice: str | None, tone: str = "friendly", gender: str | None = None, name: str | None = None) -> str:
    return persona.outbound_goal_prompt(business="Navodaya Motors", assistant="Asha", language="te", goal="Ask how the test drive went", tone=tone, person_gender=gender, person_name=name, caller_address=choice)


@pytest.mark.parametrize("saved,expected", [(None, "when_clear"), ("when_clear", "when_clear"), ("andi_only", "andi_only"), ("always_sir", "when_clear"), (5, "when_clear")])
def test_the_choice_and_its_default(saved: object, expected: str) -> None:
    assert caller_address(saved) == expected
    assert call_titles(saved) == (CALL_TITLES_TE if expected == "when_clear" else ())


def test_the_choice_is_saved_in_the_document_and_only_these_four_words_are_accepted() -> None:
    assert TalkTraining.model_validate({"caller_address": "andi_only"}).caller_address == "andi_only" and TalkTraining().caller_address is None
    assert TalkTraining.model_validate({"caller_address": "sir"}).caller_address == "sir" and TalkTraining.model_validate({"caller_address": "madam"}).caller_address == "madam"   # 2 Dec 2026: a fixed title for every caller
    for bad in ("always_sir", "boss", "", 1):
        with pytest.raises(ValueError):
            TalkTraining.model_validate({"caller_address": bad})


def test_an_incoming_call_follows_the_choice_in_its_instructions() -> None:
    when_clear, andi = incoming(None), incoming("andi_only")
    assert "call a man సార్ and a woman మేడం, but ONLY when it is clear" in when_clear and ANDI_ONLY_RULE not in when_clear
    assert ANDI_ONLY_RULE in andi and "call a man సార్" not in andi


def test_other_languages_are_not_touched_by_the_choice() -> None:
    assert call_address_rule("en", "andi_only") is None and call_address_rule("hi", "andi_only") is None
    unmarked = lambda text: re.sub(r"[0-9a-f]{12}", "X", text)   # noqa: E731 - each prompt has its own random delimiter
    assert unmarked(incoming("andi_only", "hi")) == unmarked(incoming(None, "hi"))


@pytest.mark.parametrize("tone", ["friendly", "quick", "respectful"])
def test_a_goal_call_follows_the_choice_too(tone: str) -> None:
    default, andi = goal(None, tone), goal("andi_only", tone)
    assert "ONLY when it is clear" in default or tone == "respectful"
    assert "never call anybody సార్ or మేడం" in andi or "no సార్, no మేడం" in andi, tone


def test_the_business_record_makes_it_clear_on_a_goal_call_and_nothing_else_does() -> None:
    assert "record says the person you are calling is a man" in goal(None, "friendly", "male") and "సార్" in goal(None, "friendly", "male")
    assert "record says the person you are calling is a woman" in goal(None, "friendly", "female")
    assert "record says" not in goal(None, "friendly") and "record says" not in goal("andi_only", "friendly", "male"), "no record, or the business asked for అండీ only"
    assert "మేడం" not in goal(None, "casual", "female").split("ADDRESSING")[1], "casual keeps its own rule: no title"


class Spy:
    sample_rate = 24000

    def __init__(self) -> None:
        self.texts: list[str] = []

    async def prewarm(self) -> None: ...

    async def stream(self, text: str, language: str) -> AsyncIterator[bytes]:
        self.texts.append(text)
        yield b"\x00\x01" * 8


def spoken(choice: str | None, text: str) -> str:
    spy = Spy()
    tts = FallbackTts(default_config(), lambda choice_, language: spy)  # type: ignore[arg-type,return-value]
    tts.address_allow = call_titles(choice)

    async def run() -> None:
        tts.begin_turn()
        _ = [c async for c in tts.stream(text, "te")]

    asyncio.run(run())
    return " ".join(spy.texts)


def test_the_last_filter_before_speech_follows_the_choice() -> None:
    line = "సరే సార్, ఒక్క నిమిషం మేడం."
    assert spoken(None, line) == line, "the default lets the words through (the instructions decide when)"
    assert "సార్" not in spoken("andi_only", line) and "మేడం" not in spoken("andi_only", line)
    assert "sir" not in spoken(None, "okay sir, one minute").lower(), "English sir is never spoken"


def test_a_goal_calls_own_guard_keeps_the_words_only_when_the_business_allows_them() -> None:
    def said(titles: tuple[str, ...]) -> str:
        spy: Any = Spy()
        guard = GuardedTts(spy, [], goal_tone="friendly", call_titles=titles)

        async def run() -> None:
            guard.begin_turn() if hasattr(guard, "begin_turn") else None
            _ = [c async for c in guard.stream("సరే సార్, ఉంది మేడం.", "te")]

        asyncio.run(run())
        return " ".join(spy.texts)

    assert "సార్" in said(CALL_TITLES_TE) and "మేడం" in said(CALL_TITLES_TE)
    assert "సార్" not in said(()) and "మేడం" not in said(())


@pytest.mark.parametrize("written", ["హలో, అండీ", "హలో… అండీ", "హలో,అండీ", "అవును, సార్", "సరే.. మేడం", "నమస్కారం, అండీ"])
def test_a_greeting_and_its_andi_are_spoken_as_one_phrase(written: str) -> None:
    out = SpeechText().prepare(written, "te", "cartesia")
    assert "," not in out and "…" not in out and ".." not in out, out


@pytest.mark.parametrize("written", ["హలో, చెప్పండి", "సరే, ఉంది అండీ", "అవును, ఆ సార్ గారు", "Okay, అండీ"])
def test_other_commas_are_left_alone_and_other_languages_are_untouched(written: str) -> None:
    prepared = SpeechText().prepare(written, "te", "cartesia")
    if written.startswith(("Okay",)):
        assert "అండీ" in prepared
    else:
        assert "," in prepared or "చెప్పండి" in prepared
    assert SpeechText().prepare("Hello, andi", "en", "cartesia").count(",") == 1


def test_the_recording_notice_goes_before_the_invitation_to_speak() -> None:
    line = persona.with_recording_notice("te", persona.PLAIN_INBOUND_OPENING["te"].replace("{business}", "Sri Sai Homes"))
    assert line.index(persona.RECORDING_NOTICE["en"] if persona.RECORDING_NOTICE["en"] in line else persona.RECORDING_NOTICE["te"]) < line.index("చెప్పండి."), line
    assert line.endswith("చెప్పండి.")
    again = persona.with_monitoring_notice("te", line)
    assert again.endswith("చెప్పండి.") and again.count("చెప్పండి") == 1


def test_the_friendly_goal_tone_says_the_polite_word_about_once_a_reply_not_rarely() -> None:
    assert "about once in a reply" in tone_mod.RULES["friendly"] and "AT MOST once in every three or four" not in tone_mod.RULES["friendly"]


def test_the_telugu_call_prompts_tell_the_model_to_react_inside_the_answer_and_to_say_days_in_english() -> None:
    incoming_text = incoming(None)
    goal_text = goal(None)
    for text in (incoming_text, goal_text):
        assert "REACT RESPECTFULLY" in text and "INSIDE the same sentence" in text and "never a reaction as a sentence of its own" in text, text[:200]
        assert "Monday" in text and "Saturday" in text and "never సోమవారం or శనివారం" in text
    assert "REACT RESPECTFULLY" not in incoming(None, "hi") and "REACT RESPECTFULLY" not in incoming(None, "en"), "other languages are not changed"


@pytest.mark.parametrize("written,spoken", [("శనివారం పదకొండుకి", "Saturday పదకొండుకి"), ("సోమవారం నుంచి శుక్రవారం దాకా", "Monday నుంచి Friday దాకా"), ("ఆదివారం కలుద్దాం", "Sunday కలుద్దాం")])
def test_a_day_of_the_week_is_said_in_english_on_a_telugu_call(written: str, spoken: str) -> None:
    assert SpeechText().prepare(written, "te", "cartesia") == spoken
    assert SpeechText().prepare("శనివారంనాడు", "te", "cartesia") == "శనివారంనాడు", "a day glued to another word is left as written"
    assert SpeechText().prepare("शनिवार को", "hi", "cartesia") == "शनिवार को", "other languages are not changed"
