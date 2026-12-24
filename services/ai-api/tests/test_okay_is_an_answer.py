"""24 Dec 2026, after the review of the "no early goodbye" change: an "okay" that means YES was thrown away and our question came again, for ever. The rules now, after a bare polite word of the caller:
what the reply really says is spoken without its goodbye, then "anything else?" once; a reply that is only a goodbye gives our real question once more (once), then "anything else?", then one short goodbye.
"Anything else?" counts as asked only when it was heard, is never said after a refusal, and follows the language of the reply. All words are invented."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import pytest

from app.talk_training.guard import GuardedTts
from app.telephony import apology, closing, persona, tone
from app.telephony.phone_llm import PhoneLlm

LANGS = ("te", "hi", "kn", "en")
OKAY = {"te": "సరే", "hi": "ठीक है", "kn": "ಸರಿ", "en": "okay"}
BYE = {"te": "సరే అండి, thank you. [END]", "hi": "ठीक है जी, धन्यवाद। [END]", "kn": "ಸರಿ ರೀ, thank you. [END]", "en": "Okay, thank you. [END]"}
YES_NO = {"te": "ఆదివారం నాలుగు గంటలకు రాసుకోనా?", "hi": "क्या मैं रविवार चार बजे लिख लूँ?", "kn": "ಭಾನುವಾರ ನಾಲ್ಕು ಗಂಟೆಗೆ ಬರೆದುಕೊಳ್ಳಲಾ?", "en": "Shall I note your visit for Sunday at 4?"}
DONE = {"te": "ఆదివారం నాలుగు గంటలకు రాసుకున్నాను.", "hi": "लिख लिया जी, रविवार चार बजे।", "kn": "ಬರೆದುಕೊಂಡೆ, ಭಾನುವಾರ ನಾಲ್ಕು ಗಂಟೆ.", "en": "Done, I noted Sunday at 4."}
WHICH_DAY = {"te": "మీరు ఏ రోజు వస్తారు?", "hi": "आप किस दिन आना चाहेंगे?", "kn": "ನೀವು ಯಾವ ದಿನ ಬರ್ತೀರಾ?", "en": "Which day will you come?"}
PRICE = {"te": "ఈ చీర 15,000 రూపాయలు అండి.", "hi": "यह साड़ी 15,000 रुपये की है जी।", "kn": "ಈ ಸೀರೆ 15,000 ರೂಪಾಯಿ.", "en": "This saree is Rs 15,000."}
MORE = persona.ANYTHING_ELSE


class Talk:
    """One call: every reply goes into the history as it was heard (`cut`: only so much of it was)."""

    def __init__(self, language: str, first: str = "") -> None:
        self.language, self.reply = language, ""
        self.events: list[str] = []
        self.history: list[dict[str, str]] = [{"role": "assistant", "content": first}] if first else []
        self.llm = PhoneLlm(self, "Shop", lambda: self.language, on_event=self.events.append)
        self.guard: GuardedTts | None = None

    async def stream(self, system: str, messages: list[dict[str, str]], model: str) -> AsyncIterator[str]:
        for i in range(0, len(self.reply), 3):
            yield self.reply[i : i + 3]

    def says(self, caller: str, reply: str, *, cut: str | None = None) -> str:
        self.reply = reply
        self.events.clear()
        self.history.append({"role": "user", "content": caller})

        async def go() -> str:
            return "".join([p async for p in self.llm.stream("S", self.history, "m")])

        said = asyncio.run(go()).strip()
        heard = said if cut is None else cut
        if heard:
            self.history.append({"role": "assistant", "content": heard})
        return said


@pytest.mark.parametrize("language", LANGS)
@pytest.mark.parametrize("glue", [" {bye}", "\n[END]", " Have a good day!"])
def test_okay_that_means_yes_hears_the_answer_then_anything_else_once(language: str, glue: str) -> None:
    talk = Talk(language, YES_NO[language])
    assert talk.says(OKAY[language], DONE[language] + glue.format(bye=BYE[language])) == f"{DONE[language]} {MORE[language]}"
    assert talk.events == ["invited"]
    said = talk.says(OKAY[language], BYE[language])
    assert "end" in talk.events and YES_NO[language] not in said and MORE[language] not in said


@pytest.mark.parametrize(("language", "reply", "want"), [
    ("te", "ఆదివారం నాలుగు గంటలకు రాసుకున్నాను, thank you, bye!", "ఆదివారం నాలుగు గంటలకు రాసుకున్నాను."), ("hi", "रविवार चार बजे लिख लिया, धन्यवाद। [END]", "रविवार चार बजे लिख लिया."),
    ("te", "ఆదివారం రాసుకున్నాను, thank you.", "ఆదివారం రాసుకున్నాను."), ("kn", "ಭಾನುವಾರ ಬರೆದುಕೊಂಡೆ, bye!", "ಭಾನುವಾರ ಬರೆದುಕೊಂಡೆ."), ("en", "I noted Sunday at 4 [END]", "I noted Sunday at 4."), ("en", "The silk one is in stock today only. Thank you for calling. [END]", "The silk one is in stock today only.")])
def test_the_news_survives_a_goodbye_glued_to_it(language: str, reply: str, want: str) -> None:
    assert Talk(language, YES_NO[language]).says(OKAY[language], reply) == f"{want} {MORE[language]}"


@pytest.mark.parametrize("language", LANGS)
def test_a_reply_that_asks_something_itself_gets_nothing_added(language: str) -> None:
    talk = Talk(language, PRICE[language])
    assert talk.says(OKAY[language], f"{WHICH_DAY[language]} [END]") == WHICH_DAY[language] and talk.events == []


@pytest.mark.parametrize("language", LANGS)
def test_our_question_comes_back_once_then_anything_else_then_the_goodbye(language: str) -> None:
    talk = Talk(language, f"{PRICE[language]} {WHICH_DAY[language]}")
    said = [talk.says(OKAY[language], BYE[language]) for _ in range(2)]
    assert said == [WHICH_DAY[language], MORE[language]]
    talk.says(OKAY[language], BYE[language])
    assert talk.events == ["end"]


@pytest.mark.parametrize("language", LANGS)
def test_a_check_in_or_an_apology_is_not_a_question_of_ours(language: str) -> None:
    for small in (persona.CALL_CHECK_IN[language], *apology.lines_of(language)):
        assert Talk(language, f"{PRICE[language]} {small}").says(OKAY[language], BYE[language]) == MORE[language]
        assert Talk(language, f"{WHICH_DAY[language]} {small}").says(OKAY[language], BYE[language]) == WHICH_DAY[language], "the real question before it"


@pytest.mark.parametrize(("language", "line"), [("en", "The owner will tell you when it is ready."), ("en", "We have a saree which is maroon."), ("hi", "मालिक बताएँगे कि कितना समय लगेगा।"),
                                                ("te", "ఎంత అవుతుందో owner గారు చెప్తారు."), ("kn", "ಎಷ್ಟು ಆಗುತ್ತೆ ಅಂತ owner ಹೇಳ್ತಾರೆ.")])
def test_a_statement_with_a_question_word_is_not_repeated(language: str, line: str) -> None:
    assert Talk(language, line).says(OKAY[language], BYE[language]) == MORE[language]
    assert Talk(language, PRICE[language]).says(OKAY[language], f"{line} {BYE[language]}") == f"{line} {MORE[language]}"


@pytest.mark.parametrize("language", LANGS)
def test_anything_else_that_was_cut_off_before_it_was_heard_was_not_asked(language: str) -> None:
    talk = Talk(language)
    assert talk.says("Sunday?", f"{DONE[language]} {BYE[language]}", cut=DONE[language][:-3]).endswith(MORE[language])
    assert talk.says(OKAY[language], BYE[language]) == MORE[language] and talk.events == ["invited"], "asked now, no hang-up"
    talk.says(OKAY[language], BYE[language])
    assert talk.events == ["end"]


@pytest.mark.parametrize("language", LANGS)
def test_asked_before_and_only_a_goodbye_left_ends_at_once(language: str) -> None:
    talk = Talk(language, PRICE[language])
    talk.says(OKAY[language], BYE[language])
    talk.says("Sunday open?", DONE[language])
    assert talk.says(OKAY[language], BYE[language]) == persona.CALL_BYE[language] and talk.events == ["end"]


@pytest.mark.parametrize("reply", LANGS)
@pytest.mark.parametrize("line", LANGS)
def test_the_added_line_follows_the_language_of_the_reply_not_of_the_line(line: str, reply: str) -> None:
    assert Talk(line).says("Sunday?", f"{DONE[reply]} Thank you. [END]") == f"{DONE[reply]} {MORE[reply]}"
    talk = Talk(line, PRICE[reply])
    assert talk.says("okay", "Okay, thank you. [END]") == MORE[reply]
    assert talk.says({"te": "లేదు", "hi": "नहीं", "kn": "ಇಲ್ಲ", "en": "no"}[reply], "") == persona.CALL_BYE[reply] and talk.events == ["end"]


@pytest.mark.parametrize(("language", "words"), [
    ("te", ("ఓ.కే.", "అలాగే", "అలాగే అండి", "సరేనండి", "ఓకేనండి")), ("hi", ("ठीक", "अच्छा", "अच्छा ठीक है", "ओ.के.")), ("kn", ("ಆಯ್ತು", "ಸರಿ ಆಯ್ತು", "ಓ.ಕೆ.")), ("en", ("alright", "all right", "fine", "okay fine"))])
def test_more_ways_to_say_okay(language: str, words: tuple[str, ...]) -> None:
    for word in words:
        assert Talk(language, WHICH_DAY[language]).says(word, BYE[language]) == WHICH_DAY[language], word
        assert Talk(language, PRICE[language]).says(word, BYE[language]) == MORE[language], word


# ---- goal calls: what the code repeats or adds is looked at like the model's own words -----------------------------------------------------------
class Voice:
    sample_rate = 24000

    def __init__(self) -> None:
        self.said: list[str] = []

    async def stream(self, text: str, language: str, *a: Any, **k: Any) -> AsyncIterator[bytes]:
        self.said.append(text)
        yield b"\x00\x00"


def goal_call(language: str, first: str) -> tuple[Talk, Any]:
    talk, voice = Talk(language, first), Voice()
    guard = GuardedTts(voice, [], goal_tone="friendly")
    talk.llm.code_says, talk.llm.asks_again = guard.code_says, guard.asks_again

    def speak(text: str) -> str:
        async def go() -> None:
            async for _ in guard.stream(text, language):
                pass

        before = len(voice.said)
        asyncio.run(go())
        return " ".join(voice.said[before:])

    return talk, speak


def test_a_promise_the_guard_replaced_is_not_spoken_when_the_question_is_repeated() -> None:
    promise = "I will call you again tomorrow, is that okay?"
    talk, speak = goal_call("en", promise)
    first = speak(promise)
    assert "call you again" not in first
    assert "call you again" not in speak(talk.says("okay", BYE["en"]))


@pytest.mark.parametrize("language", LANGS)
def test_a_goal_calls_question_is_heard_again_once(language: str) -> None:
    talk, speak = goal_call(language, WHICH_DAY[language])
    assert speak("{q_day} " + WHICH_DAY[language]) == WHICH_DAY[language]
    assert speak(talk.says(OKAY[language], BYE[language])) == WHICH_DAY[language], "not dropped as a repeat"
    assert speak(talk.says(OKAY[language], BYE[language])) == MORE[language]


@pytest.mark.parametrize(("language", "line"), [("te", tone.ONLY_PARENTS_TE["friendly"]), ("en", tone.ONLY_PARENTS_EN), ("hi", "{refusal} यह बात सिर्फ़ उनसे हो सकती है।"), ("kn", "{refusal} ಇದನ್ನು ಅವರ ಜೊತೆ ಮಾತ್ರ ಮಾತಾಡಬಹುದು.")])
def test_nobody_who_was_refused_is_asked_anything_else(language: str, line: str) -> None:
    talk = Talk(language)
    heard = line.replace("{refusal} ", "")   # (the tag is taken out before the history and the voice)
    said = talk.says("What is it about?", f"{line} {BYE[language]}", cut=heard)
    assert MORE[language] not in said
    assert talk.says(OKAY[language], BYE[language]) == persona.CALL_BYE[language] and talk.events == ["end"]


def test_what_a_reply_says_without_its_goodbye() -> None:
    assert closing.without_goodbye("సరే అండి, thank you.") == "" and not closing.has_substance("ठीक है जी।")
    assert closing.without_goodbye("Thank you, I noted Sunday at 4.") == "Thank you, I noted Sunday at 4."
    assert closing.without_goodbye("It is Rs. 900. Thank you.") == "It is Rs. 900."
