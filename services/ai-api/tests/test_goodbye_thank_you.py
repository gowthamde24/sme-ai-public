"""The call ends with a calm thank-you and no "bye" (owner, 21 Dec 2026: "సరే అండి, thank you."). The hang-up is armed by the code or by the end mark, never by a thank-you said in the middle of a call. Fakes only."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator

import pytest

from app.conversation import turntaking, voice_options
from app.telephony import closing, persona, tone
from app.telephony.phone_llm import PhoneLlm

LANGUAGES = ("en", "te", "hi", "kn", "ta", "ml", "mr")
BYE = re.compile(r"\b(?:good)?bye\b|బై|బాయ్|बाय|अलविदा|ಬೈ|ಬಾಯ್|(?<!\w)பை|பாய்|ബൈ|ബായ്", re.IGNORECASE)
TITLE = re.compile(r"\b(?:sir|madam|ma'am)\b|సార్|సర్|మేడ|सर(?!\w)|मैडम|मैम|ಸರ್(?!\w)|ಮೇಡ|சார்|மேடம்|സർ|മാഡം|मॅडम", re.IGNORECASE)


def closing_lines() -> list[str]:
    fixed = [*persona.CALL_BYE.values(), *persona.CALL_BYE_QUIET.values(), *tone.BYE_TE.values(), *tone.BYE_EN.values(), *tone.REFUSED_CLOSE_TE.values(), tone.REFUSED_CLOSE_EN]
    return [*fixed, *(line for by_style in voice_options._CLOSING.values() for line in by_style.values())]


@pytest.mark.parametrize("line", closing_lines())
def test_no_fixed_closing_line_says_bye_or_a_title_or_shouts(line: str) -> None:
    assert not BYE.search(line) and not TITLE.search(line) and "!" not in line, line
    assert line.endswith("."), line


def test_the_owners_line_and_the_same_languages_as_before() -> None:
    assert persona.CALL_BYE["te"] == tone.BYE_TE["friendly"] == tone.BYE_TE["respectful"] == "సరే అండి, thank you."
    assert set(persona.CALL_BYE) == set(persona.CALL_BYE_QUIET) == set(LANGUAGES)
    assert not any("అండి" in tone.BYE_TE[t] for t in ("casual", tone.QUICK))   # these tones never use the particle
    assert not any(BYE.search(line) for line in turntaking.GOODBYE_REPLY.values())


def test_a_title_the_business_chose_is_not_in_the_closing_of_the_sample() -> None:
    for address in ("sir", "madam"):
        last = voice_options.script_for("te", "friendly", address, "నమస్కారం అండీ.")[-1]
        assert last.part == "closing" and last.text == "సరే అండి, thank you."


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_instructions_ask_for_the_line_and_the_end_mark_and_never_for_bye(language: str) -> None:
    rules = "\n".join(persona.conversation_rules(language, "Shop"))
    assert persona.CALL_BYE[language] in rules and 'never the word "bye"' in rules and persona.END_MARK in rules
    assert not BYE.search(rules.replace('never the word "bye"', "").replace("(bye, ok bye, thanks bye, that's all)", "").replace("goodbye", ""))


class Model:
    def __init__(self, reply: str, step: int) -> None:
        self.reply, self.step, self.asked = reply, step, 0

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        self.asked += 1
        for i in range(0, len(self.reply), self.step):
            yield self.reply[i : i + self.step]


def turn(language: str, caller: str, reply: str, *, before: str = "Okay.", step: int = 4) -> tuple[str, list[str], int]:
    events: list[str] = []
    model = Model(reply, step)
    llm = PhoneLlm(model, "Shop", lambda: language, on_event=events.append)

    async def go() -> str:
        return "".join([p async for p in llm.stream("S", [{"role": "assistant", "content": before}, {"role": "user", "content": caller}], "m")])

    return asyncio.run(go()), events, model.asked


MIDDLE = [   # (language, what the caller said in the middle, our reply that thanks them and goes on)
    ("te", "నా పేరు రవి", "సరే అండి, thank you. మీకు ఏ సైజు కావాలి?"), ("en", "My name is Ravi", "Okay, thank you. Which size do you need?"), ("hi", "मेरा नाम रवि है", "ठीक है जी, thank you. आपको कौन सा size चाहिए?")]


@pytest.mark.parametrize("step", [1, 5, 200])
@pytest.mark.parametrize(("language", "caller", "reply"), MIDDLE)
def test_our_thank_you_in_the_middle_is_said_whole_and_ends_nothing(language: str, caller: str, reply: str, step: int) -> None:
    said, events, _ = turn(language, caller, reply, step=step)
    assert said == reply and events == [], "before, the question behind the thank-you was cut and the call closed after five quiet seconds"


@pytest.mark.parametrize(("language", "caller"), [("te", "నా పేరు రవి"), ("en", "My name is Ravi"), ("hi", "मेरा नाम रवि है")])
def test_a_reply_that_is_only_our_thank_you_ends_nothing_without_the_mark(language: str, caller: str) -> None:
    said, events, _ = turn(language, caller, persona.CALL_BYE[language])
    assert said == persona.CALL_BYE[language] and events == []


@pytest.mark.parametrize(("language", "caller", "answer"), [
    ("te", "థాంక్స్ అండి", "పర్లేదు అండి. ఇంకో విషయం, మీకు ఏ రోజు వీలవుతుంది?"), ("en", "Thank you", "You are welcome. Which day suits you?"), ("hi", "धन्यवाद", "कोई बात नहीं जी। आपको कौन सा दिन ठीक रहेगा?")])
def test_the_callers_thank_you_in_the_middle_ends_nothing(language: str, caller: str, answer: str) -> None:
    said, events, _ = turn(language, caller, answer)
    assert said == answer and events == []
    said, events, _ = turn(language, caller, persona.CALL_BYE[language])   # the model only thanks them back: (24 Dec 2026) the one "anything else?" instead, the call stays open
    assert said == persona.ANYTHING_ELSE[language] and events == ["invited"]


@pytest.mark.parametrize(("language", "caller"), [("te", "ఇంకేం లేదు"), ("te", "ok bye"), ("en", "no, that's all"), ("en", "bye"), ("hi", "बस इतना ही"), ("kn", "ಅಷ್ಟೇ"), ("ta", "அவ்ளோதான்"), ("ml", "അത്രേ ഉള്ളൂ"), ("mr", "काही नाही")])
def test_a_caller_who_closed_gets_the_line_once_and_the_call_ends_once_with_or_without_the_mark(language: str, caller: str) -> None:
    line = persona.CALL_BYE[language]
    for reply in (f"{line} {persona.END_MARK}", line):
        said, events, _ = turn(language, caller, reply)
        assert events == ["end"] and said.count("thank you") == 1 and said.strip() == line, (reply, said, events)


@pytest.mark.parametrize("language", LANGUAGES)
def test_nothing_more_after_the_invitation_is_our_fixed_line_and_one_end(language: str) -> None:
    ask = {"te": "ఇంకేమైనా ఉంటే చెప్పండి.", "hi": "और कुछ बताना है?", "kn": "ಇನ್ನೇನಾದರೂ ಇದ್ರೆ ಹೇಳಿ.", "ta": "வேற ஏதாவது இருந்தா சொல்லுங்க.", "ml": "വേറെ എന്തെങ്കിലും ഉണ്ടോ?", "mr": "आणखी काही असेल तर सांगा."}.get(language, "Is there anything else?")
    said, events, asked = turn(language, "no", "never asked", before=ask)
    assert said == persona.CALL_BYE[language] and events == ["end"] and asked == 0


def test_an_answer_with_the_closing_line_behind_it_keeps_the_answer_only() -> None:
    for tail in (" సరే అండి, thank you.", " సరే అండి, thank you. [END]"):
        said, events, _ = turn("te", "ధర ఎంత?", "ధర shop లో చెప్తారు అండి." + tail)
        assert said.strip() == "ధర shop లో చెప్తారు అండి. " + persona.ANYTHING_ELSE["te"] and events == ["invited"], (said, events)   # (24 Dec 2026: the answer, then "anything else?" instead of a silent wait for the goodbye)


def test_a_glued_closing_line_is_cut_from_the_invitation() -> None:
    said, events, _ = turn("te", "సరే అండి", "సరే అండి, ఇంకేమైనా ఉంటే చెప్పండి, thank you. [END]")
    assert "thank you" not in said and events == ["invited"]


def test_a_second_invitation_with_our_line_behind_it_thanks_once() -> None:
    said, events, _ = turn("te", "ఇంకేం లేదు", "ఇంకేమైనా ఉంటే చెప్పండి. సరే, thank you.", before="ఇంకేమైనా ఉన్నాయా అని అడిగాను. సరే.")
    assert said.count("thank you") <= 1 and events in (["end"], ["invited"])


def test_do_not_call_me_ends_once_and_says_no_bye() -> None:
    said, events, asked = turn("en", "do not call me again", "never asked")
    assert said == persona.STOP_ACK["en"] and events == ["stop"] and asked == 0
    assert not any(BYE.search(v) or "!" in v for v in [*persona.STOP_ACK.values(), *persona.HANDOVER_ACK.values()])


def test_a_caller_who_says_bye_is_still_understood() -> None:
    for text in ("bye", "ok bye", "థాంక్స్, బై", "ठीक है बाय", "ಓಕೆ ಬೈ"):
        assert turntaking.is_goodbye(text) and closing.clearly_closed(text, asked_more=False)
    assert not closing.clearly_closed("thank you", asked_more=False) and closing.clearly_closed("thank you", asked_more=True)
