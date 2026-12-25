"""24 Dec 2026, two synthetic calls of call-quality gate D ended after a plain "okay": the model answered with a thank-you and its end mark, the code refused the hang-up (an "okay" closes nothing)
but turned it into the wait after "anything else?" and said goodbye five quiet seconds later, though nobody had asked "anything else?". Now: after a bare okay, our last question again if our last line
ended with one, else the one "anything else?" of the call; a reply that tried to close after a statement gets "anything else?" behind it unless it asks a question itself; once it was asked, an okay ends the
call politely as before. Do-not-call, hand-over and a clear bye are unchanged. All words are invented."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

import pytest

from app.telephony import closing, persona
from app.telephony.phone_llm import PhoneLlm

OKAY = {"te": "ఓకే.", "hi": "ओके", "kn": "ಸರಿ", "en": "okay"}
THANKS_END = {"te": "సరే అండి, thank you. [END]", "hi": "ठीक है जी, thank you. [END]", "kn": "ಸರಿ ರೀ, thank you. [END]", "en": "Okay, thank you. [END]"}
STATEMENT = {"te": "Owner గారు మీకు call చేసి చెప్తారు.", "hi": "Owner आपको call करके बताएँगे।", "kn": "Owner ನಿಮಗೆ call ಮಾಡಿ ಹೇಳ್ತಾರೆ.", "en": "The owner will call you back."}
QUESTION = {"te": "Owner గారు call చేస్తారు. మీరు ఏ రోజు వస్తారు?", "hi": "Owner call करेंगे। आप किस दिन आना चाहेंगे?", "kn": "Owner call ಮಾಡ್ತಾರೆ. ನೀವು ಯಾವ ದಿನ ಬರ್ತೀರಾ?", "en": "The owner will call. Which day will you come?"}
LANGS = ("te", "hi", "kn", "en")


class Model:
    def __init__(self, reply: str) -> None:
        self.reply, self.asked = reply, 0

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        self.asked += 1
        for i in range(0, len(self.reply), 3):
            yield self.reply[i : i + 3]


def turn(language: str, before: str, caller: str, reply: str, llm: PhoneLlm | None = None, events: list[str] | None = None) -> tuple[str, list[str], PhoneLlm]:
    events = [] if events is None else events
    llm = llm or PhoneLlm(Model(reply), "Shop", lambda: language, on_event=events.append)
    llm._inner = Model(reply)

    async def go() -> str:
        return "".join([p async for p in llm.stream("S", [{"role": "assistant", "content": before}, {"role": "user", "content": caller}], "m")])

    return asyncio.run(go()), events, llm


@pytest.mark.parametrize("language", LANGS)
def test_a_plain_okay_after_a_statement_gets_anything_else_and_no_goodbye(language: str) -> None:
    said, events, _ = turn(language, STATEMENT[language], OKAY[language], THANKS_END[language])
    assert said == persona.ANYTHING_ELSE[language], said
    assert events == ["invited"] and "end" not in events
    assert said.count("thank you") == 0 and said.count("?") <= 1, "never a double thank-you or two questions"


@pytest.mark.parametrize("language", LANGS)
def test_a_plain_okay_after_our_question_asks_it_again_briefly_instead_of_thanking(language: str) -> None:
    said, events, llm = turn(language, QUESTION[language], OKAY[language], THANKS_END[language])
    assert said == closing.last_question(QUESTION[language]) and "thank you" not in said
    assert events == [] and not llm.awaiting_more, "their answer is waited for as after any question: no goodbye timer"


@pytest.mark.parametrize("language", LANGS)
def test_after_anything_else_another_okay_ends_politely_as_before(language: str) -> None:
    said, events, _ = turn(language, persona.ANYTHING_ELSE[language], OKAY[language], THANKS_END[language])
    assert "end" in events and persona.ANYTHING_ELSE[language] not in said, "asked once; an okay to it closes the call"


def test_anything_else_is_asked_once_in_a_call_the_second_time_one_short_goodbye() -> None:
    events: list[str] = []
    llm = PhoneLlm(Model(THANKS_END["te"]), "Shop", lambda: "te", on_event=events.append)
    history = [{"role": "assistant", "content": STATEMENT["te"]}, {"role": "user", "content": OKAY["te"]}, {"role": "assistant", "content": persona.ANYTHING_ELSE["te"]},
               {"role": "user", "content": "టైమింగ్స్ ఏంటి?"}, {"role": "assistant", "content": STATEMENT["te"]}, {"role": "user", "content": OKAY["te"]}]

    async def go() -> str:
        return "".join([p async for p in llm.stream("S", history, "m")])

    assert asyncio.run(go()) == persona.CALL_BYE["te"] and events == ["end"], "not asked twice, and no eight silent seconds"


@pytest.mark.parametrize("language", LANGS)
def test_a_reply_that_tried_to_close_after_a_statement_gets_anything_else_behind_it(language: str) -> None:
    said, events, _ = turn(language, "", {"te": "నా పేరు రవి, రేపు వస్తాను", "hi": "मेरा नाम रवि है, कल आऊँगा", "kn": "ನನ್ನ ಹೆಸರು ರವಿ, ನಾಳೆ ಬರ್ತೀನಿ", "en": "My name is Ravi, I will come tomorrow"}[language],
                          STATEMENT[language] + " " + THANKS_END[language])
    assert said.strip().endswith(persona.ANYTHING_ELSE[language]) and events == ["invited"]


@pytest.mark.parametrize("language", LANGS)
def test_a_reply_that_already_asks_a_question_gets_nothing_added_and_no_goodbye_timer(language: str) -> None:
    said, events, llm = turn(language, "", {"te": "నా పేరు రవి", "hi": "मेरा नाम रवि है", "kn": "ನನ್ನ ಹೆಸರು ರವಿ", "en": "My name is Ravi"}[language], QUESTION[language] + " [END]")
    assert persona.ANYTHING_ELSE[language] not in said and events == [] and not llm.awaiting_more


def test_the_invitation_lines_are_invitations_and_te_is_the_owners_own() -> None:
    from app.telephony import tone

    assert persona.ANYTHING_ELSE["te"] == tone.CLOSE_TE["friendly"]
    assert all(closing.has_invitation(line) for line in persona.ANYTHING_ELSE.values())


@pytest.mark.parametrize(("caller", "want"), [("నన్ను మళ్ళీ call చేయకండి", "stop"), ("ఎవరైనా మనిషితో మాట్లాడాలి", "handover"), ("సరే, bye", "end")])
def test_do_not_call_hand_over_and_a_clear_bye_are_unchanged(caller: str, want: str) -> None:
    said, events, _ = turn("te", STATEMENT["te"], caller, THANKS_END["te"])
    assert want in events and persona.ANYTHING_ELSE["te"] not in said
