"""The code's own fixed lines on a goal call (24 Dec 2026). The goal call's guard took "we will not
call you again" for a promise and dropped a question asked a second time: the caller heard "I can't
arrange that on this call." or silence. The code's lines pass as they are; the model's words never
do."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import pytest

from app.conversation.chunker import ClauseBuffer
from app.conversation.fakes import FakeLlm
from app.talk_training.guard import GuardedTts
from app.telephony import apology, persona, promises, tone
from app.telephony.call_session import CallAgain, CallPlan, _asked_and_left
from app.telephony.outcome import CallOutcome
from app.telephony.phone_llm import PhoneLlm
from tests.test_dv_browser_voice import arun, until
from tests.test_ph_call import CALL, TENANT, Call, parts_for

LANGUAGES = tuple(persona.DNC_CONFIRM)
REFUSED = "don't call me again"
MAYBE = "WhatsApp వద్దు, call చేయండి"
ROBOT = "are you a robot?"
PERSON = "connect me to a person"
ANYTHING_ELSE = {
    **persona.ANYTHING_ELSE,
    "ta": "வேற ஏதாவது இருந்தா சொல்லுங்க.",
    "ml": "വേറെ എന്തെങ്കിലും ഉണ്ടോ?",
    "mr": "आणखी काही असेल तर सांगा.",
}


class Voice:
    sample_rate = 24000

    def __init__(self) -> None:
        self.said: list[str] = []

    async def stream(self, text: str, language: str, *a: Any, **k: Any) -> AsyncIterator[bytes]:
        self.said.append(text)
        yield b"\x00\x00"


def _heard(guard: GuardedTts, llm: PhoneLlm, language: str, said: str, ours: str = "") -> str:
    """One turn the way the call runs it: the reply is cut in pieces, each goes to the voice."""
    voice = guard._inner  # noqa: SLF001
    before = len(voice.said)

    async def go() -> None:
        guard.note_caller(said)
        buf = ClauseBuffer()
        pieces: list[str] = []
        before = [{"role": "assistant", "content": ours}] if ours else []
        async for delta in llm.stream("s", [*before, {"role": "user", "content": said}], "m"):
            pieces += buf.feed(delta)
        for piece in [*pieces, *buf.flush()]:
            async for _ in guard.stream(piece, language):
                pass

    asyncio.run(go())
    return " ".join(voice.said[before:])


def _call(language: str, goal_tone: str | None, *, model: str = "x") -> tuple[GuardedTts, PhoneLlm]:
    guard = GuardedTts(Voice(), [], goal_tone=goal_tone)
    llm = PhoneLlm(FakeLlm((model,)), "Padma Silks", lambda: language,
                   honest_line=lambda lang: tone.honest_line(lang, goal_tone or "friendly"))
    llm.code_says = guard.code_says
    return guard, llm


@pytest.mark.parametrize("goal_tone", [*tone.ALL_TONES, None])
@pytest.mark.parametrize("language", LANGUAGES)
def test_every_fixed_reply_is_heard_as_written_twice_in_one_call(
    language: str, goal_tone: str | None
) -> None:
    assert len(LANGUAGES) == 7
    guard, llm = _call(language, goal_tone)
    honest = tone.honest_line(language, goal_tone or "friendly") or persona.HONEST_AI[language]
    for _ in range(2):
        llm.awaiting_confirm = False
        assert _heard(guard, llm, language, REFUSED) == persona.STOP_ACK[language]
        assert _heard(guard, llm, language, MAYBE) == persona.DNC_CONFIRM[language]
        assert _heard(guard, llm, language, "yes") == persona.STOP_ACK[language]
        assert _heard(guard, llm, language, ROBOT) == honest
        assert _heard(guard, llm, language, PERSON) == persona.HANDOVER_ACK[language]
        bye = _heard(guard, llm, language, "no, nothing else", ANYTHING_ELSE[language])
        assert bye == persona.CALL_BYE[language]
    assert guard.promises_blocked == guard.repeats_blocked == 0


@pytest.mark.parametrize("goal_tone", [*tone.ALL_TONES, None])
@pytest.mark.parametrize("language", LANGUAGES)
def test_the_lines_the_call_itself_says_are_heard_twice(
    language: str, goal_tone: str | None
) -> None:
    guard = GuardedTts(Voice(), [], goal_tone=goal_tone)
    voice = guard._inner  # noqa: SLF001
    lines = [
        persona.CALL_CHECK_IN[language], persona.CALL_BYE_QUIET[language],
        *apology.lines_of(language), persona.STOP_ACK[language],
    ]

    async def go() -> None:
        for line in [*lines, *lines]:
            guard.code_says(line)
            async for _ in guard.stream(line, language):
                pass

    asyncio.run(go())
    assert voice.said == [*lines, *lines]


def test_the_models_own_words_are_still_checked() -> None:
    promise = "Someone from the team will call you back soon."
    guard, llm = _call("en", "friendly", model=promise)
    assert _heard(guard, llm, "en", "what is the price?") == promises.SAFE_EN
    # after a fixed line was said, and also when the fixed line itself held the same words
    assert _heard(guard, llm, "en", PERSON) == persona.HANDOVER_ACK["en"]
    assert _heard(guard, llm, "en", "what is the price?") == promises.SAFE_EN
    # behind the code's sentence in one reply
    both = _heard(guard, llm, "en", "are you a robot? what is the price?")
    assert both.endswith(promises.SAFE_EN) and promise not in both


@pytest.mark.parametrize("goal_tone", tone.ALL_TONES)
@pytest.mark.parametrize("language", LANGUAGES)
def test_the_model_may_ask_the_same_question_and_promise_the_same_silence(
    language: str, goal_tone: str
) -> None:
    question = persona.DNC_CONFIRM[language]
    # (a "thank you" the model adds is taken out before the voice when the caller has not closed)
    promise = persona.STOP_ACK[language].removesuffix(" Thank you.")
    for words in (question, "Okay. " + question, promise):
        guard, llm = _call(language, goal_tone, model=words)
        for _ in range(2):
            heard = _heard(guard, llm, language, "what is the price?")
            if (language, goal_tone) == ("te", "casual"):   # (this tone says no అండీ)
                heard, words = heard.replace(" అండీ", ""), words.replace(" అండీ", "")
            assert heard == words
    # the topic tag the model writes before a question is not spoken and hides nothing
    guard, llm = _call(language, goal_tone, model="{q_dnc} " + question)
    for _ in range(2):
        heard = _heard(guard, llm, language, "what is the price?")
        assert heard.endswith(question.split(",", 1)[1].strip()) and "{" not in heard
    # one word more and it is the model's own sentence again
    guard, llm = _call("en", goal_tone, model="Someone will call you, shall we not call you again?")
    assert promises.SAFE["en"]["friendly"] in _heard(guard, llm, "en", "what is the price?")


def test_a_line_that_was_cut_off_opens_nothing_in_the_next_turn() -> None:
    guard, _ = _call("en", "friendly")
    guard.code_says(persona.HANDOVER_ACK["en"])   # never spoken: the caller talked over it
    guard.note_caller("what is the price?")
    voice = guard._inner  # noqa: SLF001

    async def go() -> None:
        async for _ in guard.stream(persona.HANDOVER_ACK["en"], "en"):
            pass

    asyncio.run(go())
    assert voice.said == [promises.SAFE_EN]


@pytest.mark.parametrize("goal_tone", ["friendly", None])
@pytest.mark.parametrize("language", LANGUAGES)
def test_only_the_answer_to_a_refusal_is_spoken_against_the_never_say_list(
    language: str, goal_tone: str | None
) -> None:
    """Who asks not to be called hears a clear answer. Everything else follows the shop's list."""
    def words(line: str) -> list[str]:
        return [w.strip(".,?!।") for w in line.split()]

    guard, llm = _call(language, goal_tone)
    guard._never = words(persona.STOP_ACK[language]) + words(persona.DNC_CONFIRM[language])  # noqa: SLF001
    assert _heard(guard, llm, language, REFUSED) == persona.STOP_ACK[language]
    assert _heard(guard, llm, language, MAYBE) == persona.DNC_CONFIRM[language]
    assert _heard(guard, llm, language, "yes") == persona.STOP_ACK[language]
    assert guard.blocked == 0
    for said, line in ((PERSON, persona.HANDOVER_ACK[language]), (ROBOT, llm._honest(language))):  # noqa: SLF001
        guard._never = words(line)  # noqa: SLF001
        assert _heard(guard, llm, language, said) != line
    assert guard.blocked >= 2


def test_the_model_is_not_excused_from_the_never_say_list() -> None:
    guard, llm = _call("en", None, model="Sorry to disturb you.")
    guard._never = ["disturb"]  # noqa: SLF001
    assert "disturb" not in _heard(guard, llm, "en", "what is the price?")


def _plan() -> CallPlan:
    return CallPlan(call_id=CALL, tenant_id=TENANT, direction="outbound", language="en",
                    business="Sri Textiles", max_call_s=60, goal="Ask about the order",
                    goal_tone="friendly")


async def _whole_call(said: str | None) -> tuple[str, CallOutcome]:
    guard = GuardedTts(Voice(), [], goal_tone="friendly")
    parts = parts_for(said or "hmm")
    parts.tts = guard
    call = await Call(parts, _plan()).start()
    await call.after_opening()
    if said is None:
        await call.sim.press("2")
    else:
        await call.say()
    out = await call.result()
    return " ".join(guard._inner.said), out  # noqa: SLF001


@arun
async def test_a_whole_goal_call_says_we_will_not_call_again_in_those_words() -> None:
    # said to the model's rules, said together with a goodbye, and key 2
    for said in ("please do not call me again", "do not call me again, bye", None):
        heard, out = await _whole_call(said)
        assert persona.STOP_ACK["en"] in heard and promises.SAFE_EN not in heard, said
        assert out.do_not_call, said


@arun
async def test_hanging_up_on_the_models_question_is_kept_for_the_owner() -> None:
    question = persona.DNC_CONFIRM["en"]
    for reply, unsure in (("{q_dnc} " + question, True), ("We open at nine.", False)):
        guard = GuardedTts(Voice(), [], goal_tone="friendly")
        parts = parts_for("who gave this", llm=FakeLlm((reply,)))
        parts.tts = guard
        call = await Call(parts, _plan()).start()
        await call.after_opening()
        await call.say()
        shown = reply.removeprefix("{q_dnc} ")

        def heard(text: str = shown, line: Any = call.line) -> bool:
            return any(text in t["text"] for t in line.transcript)

        await until(heard, 5)
        await call.sim.hang_up()
        out = await call.result()
        assert out.do_not_call_unsure is unsure and not out.do_not_call, reply
        assert not out.handover


@pytest.mark.parametrize(
    ("after", "left"),
    [([], True), (["hmm"], True), (["no, please call me"], False)],
)
def test_what_came_after_the_question_decides(after: list[str], left: bool) -> None:
    lines = [{"who": "assistant", "text": "Sorry. " + persona.DNC_CONFIRM["te"]}]
    lines += [{"who": "caller", "text": text} for text in after]
    assert _asked_and_left(lines) is left
    assert not _asked_and_left([*lines, {"who": "assistant", "text": "Okay."}])
    assert not _asked_and_left([])
    # what the call says into the silence does not take the question back
    quiet = [persona.CALL_CHECK_IN["te"], apology.lines_of("te")[0], persona.CALL_BYE_QUIET["te"]]
    said = [{"who": "assistant", "text": text} for text in quiet]
    assert _asked_and_left([*lines, *said]) is left and not _asked_and_left(said)


@arun
async def test_a_clear_please_call_from_the_second_recogniser_wins_over_the_question() -> None:
    """The call's own words are not clear; the other recogniser heard "please call me"."""
    for wished in (False, True):
        guard = GuardedTts(Voice(), [], goal_tone="friendly")
        parts = parts_for("who gave this", llm=FakeLlm((persona.DNC_CONFIRM["en"],)))
        parts.tts = guard
        call = Call(parts, _plan())

        def changed(_self: CallAgain, w: bool = wished) -> bool:
            return w

        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(CallAgain, "changed_their_mind", property(changed))
            await call.start()
            await call.after_opening()
            await call.say()

            def heard(line: Any = call.line) -> bool:
                return any(persona.DNC_CONFIRM["en"] in t["text"] for t in line.transcript)

            await until(heard, 5)
            await call.sim.hang_up()
            out = await call.result()
        assert out.do_not_call_unsure is not wished and not out.do_not_call
