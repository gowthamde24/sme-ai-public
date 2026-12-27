"""27 Dec 2026: a "do not call me" that only the second recogniser understood is never lost, however late it is and however the turns fall: 35 of these 128 cases were, before. The waits are a fifth of the real ones, in the same
proportions; the result does not depend on which side of a wait a case falls."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import itertools
import json
import time
from collections.abc import AsyncIterator
from contextvars import ContextVar
from dataclasses import replace
from typing import Any

import pytest

from app.conversation.fakes import FakeLlm
from app.conversation.parts import SttEvent
from app.telephony import call_session, language_ear
from app.telephony.call_session import CallAgain
from app.telephony.language_ear import RATE, Heard, LanguageEar
from app.telephony.outcome import CallOutcome
from app.telephony.triggers import refusal_hint, refusal_kind
from tests.test_call_language_ear import arun
from tests.test_call_language_ear_v4 import SURE
from tests.test_dv_browser_voice import until
from tests.test_ph_call import Call, parts_for

SCALE = 0.2
STOP = "please do not call me again"
WHOSE: ContextVar[Any] = ContextVar("the turn that is being listened to")


@pytest.fixture(autouse=True)
def short_waits(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("WAIT_S", "FINISH_S", "LEFTOVER_S", "LEFTOVER_GONE_S"):
        monkeypatch.setattr(language_ear, name, getattr(language_ear, name) * SCALE)
    for name in ("LEFTOVER_S", "LEFTOVER_GONE_S"):
        monkeypatch.setattr(call_session, name, getattr(language_ear, name))


class Ear(LanguageEar):
    """The real one; a detector asks it which turn it is listening to."""

    async def _detect(self, piece: Any, turn: Any) -> None:
        WHOSE.set(turn)
        await super()._detect(piece, turn)


def slow_ear(lines: list[str], delays: list[float | None], *, alone: list[float | None] | None = None, sure_from: int = 99) -> LanguageEar:
    """Each turn's detector answers `delays` seconds (scaled) after its sound has ended; None: never. `alone`: the same for the second listening of a turn."""
    turns: list[Any] = []

    class Hears:
        sample_rate = RATE

        async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
            turn = WHOSE.get()
            again = turn in turns
            if not again:
                turns.append(turn)
            n, piece = turns.index(turn), turn.pieces[-1]
            async for _ in frames:
                pass
            delay = (alone or delays)[n] if again else delays[n]
            if delay is None:
                await asyncio.Event().wait()
            await asyncio.sleep((delay or 0.0) * SCALE)
            first = n if again or not piece.joined else n - len(piece.before)
            yield SttEvent("final", " ".join(lines[first : n + 1]), "en", SURE if n >= sure_from else None)

    return Ear(lambda: Hears(), ("te", "en"), "te", turns=6, wait_s=language_ear.WAIT_S, open_after_s=0.0, decides=True)


async def whole_call(ear: LanguageEar, own: str, turns: int) -> CallOutcome:
    """Through run_call, hung up right after the last turn. The summary's model says nothing of a refusal: only the ear's words can bring it."""
    said = json.dumps({"summary": "They spoke.", "outcome": "answered", "category": "other"})
    call = await Call(replace(parts_for(own), language_ear=lambda home: ear), outcome_llm=FakeLlm((said,)), model="m").start()
    await call.after_opening()
    for n in range(turns):
        if call.line.over:
            break
        await call.say()
        await until(lambda n=n: call.line.over or (sum(t["who"] == "caller" for t in call.line.transcript) > n and not call.line.playing()), 20)  # type: ignore[misc]
        await asyncio.sleep(0.4 * SCALE if n < turns - 1 else 0.0)
    if not call.line.over:
        await call.sim.hang_up()
    return await call.result(20)


@pytest.mark.parametrize("turns", [2, 3])
@pytest.mark.parametrize("delays", list(itertools.product([0.0, 0.5, 0.9, 2.0], [0.0, 0.5, 0.9, 2.0], [0.0, 0.9])))
@pytest.mark.parametrize("first", ["please call me", "sari"])
@arun
async def test_no_order_of_the_answers_loses_it(first: str, delays: tuple[float, float, float], turns: int) -> None:
    ear = slow_ear([first, STOP, "సరే అండి"], list(delays), sure_from=2)
    assert (await whole_call(ear, "what time do you open?", turns)).do_not_call is True


@pytest.mark.parametrize("alone", [[0.0, None], [0.0, 2.9]])
@arun
async def test_a_turn_that_cannot_be_heard_by_itself_in_time_is_for_the_team_to_check(alone: list[float | None]) -> None:
    result = await whole_call(slow_ear(["blue silk", STOP], [0.0, 0.2], alone=alone), "what time do you open?", 2)
    assert (result.do_not_call, result.do_not_call_unsure) == (True, True) and "check" in result.captured["do_not_call"]


@pytest.mark.parametrize(("own", "item"), [("ప్లీజ్ డోంట్ కాల్ మీ", True), ("what time do you open?", False)])
@arun
async def test_when_the_second_recogniser_never_answers_a_hint_in_the_first_one_is_for_the_team_too(own: str, item: bool) -> None:
    result = await whole_call(slow_ear([STOP], [None]), own, 1)
    assert (result.do_not_call, result.do_not_call_unsure) == (item, item)


@pytest.mark.parametrize("with_ear", [False, True])
@arun
async def test_words_that_the_call_itself_understood_count_when_they_hang_up_before_the_reply(with_ear: bool) -> None:
    """The summary's model says nothing of it, and with no second recogniser either."""
    if with_ear:
        result = await whole_call(slow_ear(["x"], [None]), STOP, 1)
    else:
        call = await Call(parts_for(STOP), outcome_llm=FakeLlm(("{}",)), model="m").start()
        await call.after_opening()
        await call.say()
        await until(lambda: any(t["who"] == "caller" for t in call.line.transcript), 8)
        await call.sim.hang_up()
        result = await call.result()
    assert (result.do_not_call, result.do_not_call_unsure) == (True, False)


@arun
async def test_a_hint_counts_only_when_the_second_recogniser_wrote_nothing() -> None:
    result = await whole_call(slow_ear(["a blue one please"], [0.0]), "ప్లీజ్ డోంట్ కాల్ మీ", 1)
    assert result.do_not_call is False


@arun
async def test_the_live_call_knows_nothing_of_an_unsettled_one_and_waits_no_longer() -> None:
    """Neither `needed()` (which makes the next turn wait) nor a reply sees it; leftover() gives it once, also while the second listening is still at work."""
    ear = slow_ear(["blue silk", "call, I do not need it"], [0.0, 0.0], alone=[0.0, None])
    piece, _ = ear.start()
    piece.speech()
    piece.put(b"\x10\x20" * 1600)
    piece.end()
    await asyncio.sleep(0.05)
    await ear.verdict("te", "a")
    piece, _ = ear.start()
    piece.speech()
    piece.put(b"\x10\x20" * 1600)
    piece.end()
    before = time.monotonic()
    await ear.verdict("te", "b")
    assert time.monotonic() - before < language_ear.WAIT_S + 0.15
    await asyncio.sleep(language_ear.FINISH_S + 0.1)
    assert not any(refusal_kind(text) for text in ear.unread), "the live call is not told"
    got = [one for one in await ear.leftover() if refusal_kind(one.heard.text)]
    assert [(one.n, one.heard.sure) for one in got] == [(2, False)] and not [one for one in await ear.leftover() if refusal_kind(one.heard.text)]
    await ear.close()


@arun
async def test_the_long_wait_is_only_for_a_caller_who_has_hung_up(monkeypatch: pytest.MonkeyPatch) -> None:
    """When we end the call the caller may still be on the line, and would hear silence."""
    asked: list[float] = []

    class Waits(Ear):
        async def leftover(self, wait_s: float = 0.0) -> Any:
            asked.append(wait_s)
            return ()

    def ear() -> LanguageEar:
        one = slow_ear(["sari"], [0.0])
        one.__class__ = Waits
        return one

    await whole_call(ear(), "what time do you open?", 1)
    assert asked == [language_ear.LEFTOVER_GONE_S]
    asked.clear()
    call = await Call(replace(parts_for("bye"), language_ear=lambda home: ear())).start()
    await call.after_opening()
    call.line._finish("goodbye")
    await call.result()
    assert asked == [language_ear.LEFTOVER_S]


def test_what_ends_a_hint_and_what_does_not() -> None:
    """A clear "please call" after it ends it; one before it does not."""
    again = CallAgain()
    again.said(1, "please call me")
    again.maybe(2)
    assert not again.changed_their_mind and again.take() == "unsure"
    again.maybe(3)
    again.said(4, "please call me")
    assert again.changed_their_mind and again.take() is None
    again.heard(5, "", Heard("en", None, STOP))
    assert again.take() == "unsure"


@pytest.mark.parametrize("text", ["ప్లీజ్ డు నాట్ కాల్ మీ అగైన్", "డోంట్ కాల్ మీ", "కాల్స్ ఆపండి", "कॉल बंद करो", "डोंट कॉल मी", "ಡೋಂಟ್ ಕಾಲ್ ಮಿ", "don't ever this phone number"])
def test_a_badly_written_refusal_is_a_hint(text: str) -> None:
    assert refusal_kind(text) is None and refusal_hint(text)


@pytest.mark.parametrize("text", [
    "", "నాకు గ్రీన్ చీర కావాలి", "నాకు కాల్ రాలేదు", "मेरा फोन नहीं आया", "ನನಗೆ ಕಾಲ್ ಬರಲಿಲ್ಲ", "please call me", "ఫోన్ చేయండి", "sorry to disturb you", "don't forget to call me", "I don't have your phone number",
    "I will wait at the bus stop, call me", "why did you not call me yesterday", "blue వద్దు green కావాలి", "do not call now, call me in the evening", "మీ ఫోన్ నంబర్ చెప్పండి", "ok thank you"])
def test_ordinary_words_are_no_hint(text: str) -> None:
    assert not refusal_hint(text)
