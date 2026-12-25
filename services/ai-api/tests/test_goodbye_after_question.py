"""3 Dec 2026, the owner's second Bhavani call: the caller asked 'కాస్ట్ చెప్తారా?' (can you tell the cost?) after the one 'anything else?' and the reply was the answer + 'సరే, thank you, bye!' + the end mark, and the line hung
up. A goodbye is allowed only when the caller's last turn is not a question. Fakes only."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import pytest

from app.conversation import owner_note
from app.telephony import closing, persona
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


def test_a_request_or_a_new_fact_after_the_invitation_gets_its_answer_and_no_goodbye_the_fourth_call() -> None:
    """'అదే ప్రైస్ డీటెయిల్స్ కావాలి' is a REQUEST: no question mark, no question word. It still closed the call."""
    for caller in ("అదే ప్రైస్ డీటెయిల్స్ కావాలి", "విలు చూసుకొని వస్తాం లేండి", "సరే, శనివారం వస్తాను", "I need the price details", "నా నంబర్ మారింది"):
        events: list[str] = []
        said = reply_to(caller, "ప్రైస్ డీటెయిల్స్ ఈ కాల్ లో చెప్పలేనండీ, shop కి వస్తే అక్కడే చూడొచ్చు. సరే, thank you, bye! [END]", events)
        assert "bye" not in said and "thank you" not in said and "[END]" not in said, (caller, said)
        assert "shop కి వస్తే అక్కడే చూడొచ్చు" in said and "end" not in events and "invited" in events, (caller, events)


def test_a_caller_turn_that_closes_still_gets_the_goodbye_and_the_hang_up() -> None:
    for caller in ("ఏం లేదు మేడం.", "అంతే", "ఏం లేదండి", "no, that's all", "कुछ नहीं, बस", "ಇಲ್ಲ, ಅಷ್ಟೇ", "இல்ல, அவ்ளோதான்", "ഇല്ല, അത്രേ ഉള്ളൂ", "काही नाही, एवढंच", "thank you, bye"):
        events: list[str] = []
        said = reply_to(caller, "సరే అండీ, thank you, bye! [END]", events)
        assert "end" in events, (caller, said, events)


def test_a_bare_ok_closes_only_right_after_the_invitation() -> None:
    after = HISTORY   # the assistant has just asked 'anything else?'
    llm = phone("సరే అండీ, thank you, bye! [END]", [])
    events: list[str] = []
    llm = phone("సరే అండీ, thank you, bye! [END]", events)
    said: str = run(collect(llm.stream("SYSTEM", [*after, {"role": "user", "content": "ఓకే"}], "m")))
    assert "end" in events and "bye" in said, "right after 'anything else?' a bare ok is the answer 'no'"
    events2: list[str] = []
    llm2 = phone("సరే అండీ, thank you, bye! [END]", events2)
    no_invitation = [{"role": "assistant", "content": "ధర ఈ call లో చెప్పలేనండీ."}, {"role": "user", "content": "ఓకే"}]
    said2: str = run(collect(llm2.stream("SYSTEM", no_invitation, "m")))
    assert "end" not in events2 and "bye" not in said2 and "invited" in events2, "an ok with no invitation before it is not a closing signal"


def test_the_owners_one_reply_note_is_not_the_callers_words() -> None:
    note = owner_note.MARK + " The caller cannot hear it. ... saying you are an AI. The instruction:\n- ask how he is]"
    assert owner_note.caller_text("కాస్ట్ చెప్తారా?\n\n" + note) == "కాస్ట్ చెప్తారా?"
    assert owner_note.caller_text("ఓకే.") == "ఓకే."
    events: list[str] = []
    # the note names the AI, a refusal-like word and a question: none of it may reach the phone's triggers or the question test
    said = reply_to("అంతే\n\n" + note, "సరే అండీ, thank you, bye! [END]", events)
    assert events == ["end"] and said.strip() == persona.CALL_BYE["te"]   # (right after "anything else?": our own closing line)


def test_a_goal_prompt_asked_for_twice_is_the_same_text_so_the_provider_cache_still_hits() -> None:
    calls: list[str] = []

    @persona.stable_per_language
    def build(lang: str) -> str:
        calls.append(lang)
        return f"{lang}-" + "x" * 8   # (the real builder carries a random delimiter: a second build would differ)

    assert build("te") == build("te") and build("en") != build("te") and calls == ["te", "en"]
    raw = persona.outbound_goal_prompt(business="B", assistant="A", language="te", goal="g")
    again = persona.outbound_goal_prompt(business="B", assistant="A", language="te", goal="g")
    assert raw != again, "the builder itself is random per call: that is why the call must build it once"


@pytest.mark.parametrize("text", ["Do you have a good day in mind?", "ధన్యవాదాలు చెప్పాలి అంటే, మీ ఇష్టం. ఏ రోజు రావచ్చు?", "Okay. Is there anything else I can help with?", "Thank you for the details, the price starts at four thousand five hundred rupees.", "సరే అండీ. ఏ రోజు వీలవుతుంది?"])
def test_ordinary_speech_is_never_cut_by_the_goodbye_rule(text: str) -> None:
    for size in (1, 5, 400):
        stripper = closing.GoodbyeStripper()
        assert run(collect(stripper.run(pieces_of(text, size)))).strip() == text.strip() and not stripper.stripped, (text, size)


def test_the_goodbye_sentence_the_thanks_sentence_and_the_end_mark_go_and_a_bare_ok_stays() -> None:
    for text, kept in (("సరే అండీ. Thank you, bye!", "సరే అండీ."), ("ధర 4500. Thank you. [END]", "ధర 4500."), ("Okay. Have a good day! [END]", "Okay."), ("The price is on the shop board. Take care.", "The price is on the shop board.")):
        stripper = closing.GoodbyeStripper()
        assert run(collect(stripper.run(pieces_of(text, 3)))).strip() == kept and stripper.stripped, text


def test_a_goodbye_the_stripper_cannot_see_still_never_arms_the_hang_up_after_a_turn_that_does_not_close() -> None:
    """A goodbye clause inside one LONG sentence flows through the stripper (a long sentence is content); the end mark and a bye at the end of the reply must still not close the call."""
    long_sentence = "ధర ఈ call లో చెప్పలేనండీ, shop కి వస్తే అక్కడే అన్ని details చూడొచ్చు అండీ, మీరు వచ్చినప్పుడు అడగండి, సరే thank you bye!"
    events: list[str] = []
    said = reply_to("అదే ప్రైస్ డీటెయిల్స్ కావాలి", long_sentence, events)
    assert "end" not in events and "invited" in events, (said, events)
    events2: list[str] = []
    reply_to("కాస్ట్ చెప్తారా?", "ధర ఈ call లో చెప్పలేనండీ, shop కి వస్తే అక్కడే అన్ని details చూడొచ్చు అండీ, మీరు వచ్చినప్పుడు అడగండి [END]", events2)
    assert "end" not in events2 and "invited" in events2, events2


@pytest.mark.parametrize("size", [1, 2, 4, 9, 1000])
def test_a_goodbye_behind_a_long_answer_goes_whatever_size_the_pieces_arrive_in(size: int) -> None:
    """24 Dec 2026: a full stop that arrived without its blank made the goodbye look like a part of the long sentence before it."""
    llm = PhoneLlm(Inner(LONG_THEN_BYE, size), "Lakshmi Narasimha Silks", lambda: "te")
    said = run(collect(llm.stream("SYSTEM", [*HISTORY, {"role": "user", "content": "అదే ప్రైస్ డీటెయిల్స్ కావాలి"}], "m")))
    assert said.strip().endswith("అక్కడే చూడొచ్చు.") and "bye" not in said


@pytest.mark.parametrize("cut", ["చూడొచ్చు|. సరే", "చూడొచ్చు.| సరే", "చూడొచ్చు|.| |సరే"])
def test_the_stripper_itself_finds_the_goodbye_when_the_stop_comes_without_its_blank(cut: str) -> None:
    """26 Dec 2026: the emergency check (general_rules.only_the_emergency) hands a sentence on up to its full stop; the blank came in the next piece and the goodbye was spoken."""
    async def parts() -> AsyncIterator[str]:
        for piece in LONG_THEN_BYE.replace(cut.replace("|", ""), cut).split("|"):
            yield piece

    stripper = closing.GoodbyeStripper()
    said = run(collect(stripper.run(parts())))
    assert stripper.stripped and said.strip().endswith("అక్కడే చూడొచ్చు.") and "bye" not in said


@pytest.mark.parametrize("size", [1, 3, 50])
def test_a_long_reply_keeps_its_last_stop_and_its_decimals(size: int) -> None:
    text = "The blouse stitching takes three days and it is one of the things most people ask about, 4.5 metres of cloth is enough for it."
    stripper = closing.GoodbyeStripper()
    assert run(collect(stripper.run(pieces_of(text, size)))) == text and not stripper.stripped


LONG_THEN_BYE = "ప్రైస్ డీటెయిల్స్ ఈ కాల్ లో చెప్పలేనండీ, shop కి వస్తే అక్కడే చూడొచ్చు. సరే, thank you, bye! [END]"
