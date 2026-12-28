"""27 Dec 2026: a "do not call me" that only the second recogniser understood is never lost, however late it is and however the turns fall: 35 of these 128 cases were, before. The waits are a fifth of the real ones, in the same
proportions; the result does not depend on which side of a wait a case falls."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import itertools
import json
import time
from collections.abc import AsyncIterator
from contextlib import suppress
from contextvars import ContextVar
from dataclasses import replace
from typing import Any

import pytest

from app.browser_voice.session import VoiceSession
from app.conversation.endpointing import EnergyEndpointer
from app.conversation.fakes import FakeLlm
from app.conversation.parts import SttEvent
from app.telephony import call_back_number, call_session, language_ear, outcome
from app.telephony.call_session import CallAgain
from app.telephony.language_ear import RATE, Heard, LanguageEar
from app.telephony.outcome import CallOutcome
from app.telephony.triggers import THEY_RANG, refusal_hint, refusal_kind, wants_call
from tests.test_call_language_ear import arun
from tests.test_call_language_ear_v4 import SURE
from tests.test_dv_browser_voice import until
from tests.test_ph_call import Call, FakeCallStore, parts_for

SCALE = 0.2
STOP = "please do not call me again"


@pytest.fixture(autouse=True)
def nobody_rang() -> None:
    THEY_RANG.set(False)


WHOSE: ContextVar[Any] = ContextVar("the turn that is being listened to")


@pytest.fixture(autouse=True)
def short_waits(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("WAIT_S", "FINISH_S", "LEFTOVER_S", "LEFTOVER_OPEN_S"):
        monkeypatch.setattr(language_ear, name, getattr(language_ear, name) * SCALE)
    monkeypatch.setattr(call_session, "LEFTOVER_S", language_ear.LEFTOVER_S)
    monkeypatch.setattr(call_session, "LEFTOVER_OPEN_S", language_ear.LEFTOVER_OPEN_S)


LISTENING: list[bool] = [False]


@pytest.fixture(autouse=True)
def told_when_it_listens(monkeypatch: pytest.MonkeyPatch) -> None:
    """The simulated caller says a whole sentence in one instant: on a busy machine it could fall before the session listened again after its reply, and was then no turn at all (a person speaks for a second or more)."""
    real = VoiceSession._listen_for_turn

    async def listens(self: Any, tm: Any) -> str | None:
        LISTENING[0] = True
        try:
            return await real(self, tm)
        finally:
            LISTENING[0] = False

    LISTENING[0] = False
    monkeypatch.setattr(VoiceSession, "_listen_for_turn", listens)


@pytest.fixture
def real_limits(monkeypatch: pytest.MonkeyPatch, short_waits: None) -> None:
    """The time after which the second recogniser is given up is the real one: no answer of these cases takes that long, but a busy machine stood still for longer than a fifth of it. (Giving up has tests of its own, below.)"""
    monkeypatch.setattr(language_ear, "FINISH_S", language_ear.FINISH_S / SCALE)
    monkeypatch.setattr(call_session, "LEFTOVER_S", language_ear.LEFTOVER_S / SCALE)


class Ear(LanguageEar):
    """The real one; a detector asks it which turn it is listening to."""

    async def _detect(self, piece: Any, turn: Any) -> None:
        WHOSE.set((turn, piece))
        await super()._detect(piece, turn)


def slow_ear(lines: list[str], delays: list[float | None], *, alone: list[float | None] | None = None, sure_from: int = 99, after: asyncio.Event | None = None) -> LanguageEar:
    """Each turn's detector answers `delays` seconds (scaled) after its sound has ended; None: never. `alone`: the same for the second listening of a turn."""
    turns: list[Any] = []

    class Hears:
        sample_rate = RATE

        async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
            turn, piece = WHOSE.get()
            again = turn in turns
            if not again:
                turns.append(turn)
            n = turns.index(turn)
            async for _ in frames:
                pass
            delay = (alone or delays)[n] if again else delays[n]
            if delay is None:
                await asyncio.Event().wait()
            if after is not None:   # the delay counts from this moment
                await after.wait()
            await asyncio.sleep((delay or 0.0) * SCALE)
            first = n if again or not piece.joined else n - len(piece.before)
            yield SttEvent("final", " ".join(lines[first : n + 1]), "en", SURE if n >= sure_from else None)

    return Ear(lambda: Hears(), ("te", "en"), "te", turns=6, wait_s=language_ear.WAIT_S, open_after_s=0.0, decides=True)


def replied(transcript: list[dict[str, Any]], n: int) -> bool:
    """Turn `n` (from 0) has been written down and our reply to it said. (Words that fall into the time in which we think of a reply are another matter: not what is tested here.)"""
    return sum(t["who"] == "caller" for t in transcript) > n and bool(transcript[-1]["who"] == "assistant")


async def whole_call(ear: LanguageEar, own: str, turns: int) -> CallOutcome:
    """Through run_call, hung up right after the last turn. The summary's model says nothing of a refusal: only the ear's words can bring it."""
    said = json.dumps({"summary": "They spoke.", "outcome": "answered", "category": "other"})
    call = await Call(replace(parts_for(own), language_ear=lambda home: ear), outcome_llm=FakeLlm((said,)), model="m").start()
    await call.after_opening()
    await until(lambda: call.line.over or LISTENING[0], 20)
    for n in range(turns):
        if call.line.over:
            break
        await call.say()
        with suppress(AssertionError):   # (once in some hundred calls on a busy machine a sentence that is all there in one instant gives no turn at all, for neither recogniser: then the person says it again, as people do)
            await until(lambda n=n: call.line.over or sum(t["who"] == "caller" for t in call.line.transcript) > n, 3)  # type: ignore[misc]
        if not call.line.over and sum(t["who"] == "caller" for t in call.line.transcript) <= n:
            await call.say()
        await until(lambda n=n: call.line.over or (replied(call.line.transcript, n) and not call.line.playing() and LISTENING[0]), 20)  # type: ignore[misc]
        await asyncio.sleep(0.4 * SCALE if n < turns - 1 else 0.0)
    if not call.line.over:
        await call.sim.hang_up()
    return await call.result(20)


def checked(result: CallOutcome) -> bool:
    """Not on the list; a normal record with one question of its own, which the database holds automatic calls back by, and nothing else to do."""
    return result.do_not_call_unsure and not result.do_not_call and result.summary == "They spoke." and bool(result.captured["refusal_to_check"]) and not {"next_step", "do_not_call", "follow_up"} & set(result.captured)


@pytest.mark.parametrize("turns", [2, 3])
@pytest.mark.parametrize("delays", list(itertools.product([0.0, 0.5, 0.9, 2.0], [0.0, 0.5, 0.9, 2.0], [0.0, 0.9])))
@pytest.mark.parametrize("first", ["please call me", "sari"])
@pytest.mark.usefixtures("real_limits")
@arun
async def test_no_order_of_the_answers_loses_it(first: str, delays: tuple[float, float, float], turns: int) -> None:
    ear = slow_ear([first, STOP, "సరే అండి"], list(delays), sure_from=2)
    result = await whole_call(ear, "what time do you open?", turns)
    assert result.do_not_call or checked(result)


@pytest.mark.parametrize("alone", [[0.0, None], [0.0, 2.9]])
@arun
async def test_a_turn_that_cannot_be_heard_by_itself_in_time_is_for_the_team_to_check(alone: list[float | None]) -> None:
    result = await whole_call(slow_ear(["blue silk", STOP], [0.0, 0.2], alone=alone), "what time do you open?", 2)
    assert checked(result)


@pytest.mark.parametrize(("own", "item"), [("ప్లీజ్ డోంట్ కాల్ మీ", True), ("what time do you open?", False)])
@arun
async def test_when_the_second_recogniser_never_answers_a_hint_in_the_first_one_is_for_the_team_too(own: str, item: bool) -> None:
    result = await whole_call(slow_ear([STOP], [None]), own, 1)
    assert not result.do_not_call and checked(result) is item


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


@pytest.mark.parametrize("text", ["ప్లీజ్ డు నాట్ కాల్ మీ అగైన్", "డోంట్ కాల్ మీ", "ఒక్క నిమిషం కాల్ ఆపండి", "फोन बंद करो", "डोंट कॉल मी", "ಡೋಂಟ್ ಕಾಲ್ ಮಿ", "don't ever this phone number"])
def test_a_badly_written_refusal_is_a_hint(text: str) -> None:
    assert refusal_kind(text) is None and refusal_hint(text)


@pytest.mark.parametrize("text", [
    "", "నాకు గ్రీన్ చీర కావాలి", "నాకు కాల్ రాలేదు", "मेरा फोन नहीं आया", "ನನಗೆ ಕಾಲ್ ಬರಲಿಲ್ಲ", "please call me", "ఫోన్ చేయండి", "sorry to disturb you", "don't forget to call me", "I don't have your phone number",
    "I will wait at the bus stop, call me", "why did you not call me yesterday", "blue వద్దు green కావాలి", "do not call now, call me in the evening", "మీ ఫోన్ నంబర్ చెప్పండి", "ok thank you"])
def test_ordinary_words_are_no_hint(text: str) -> None:
    assert not refusal_hint(text)


# ---- the second review (27 Dec 2026) -------------------------------------------------------------------------------------------------------------


class Own:
    """The call's own recogniser: `partial` is as far as it gets with the words, `final` (None: never) what it writes in the end. `notices` False: it does not even notice that somebody speaks."""

    sample_rate = RATE

    def __init__(self, partial: str = "", final: str | None = None, notices: bool = True) -> None:
        self.partial, self.final, self.notices = partial, final, notices

    async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
        endpointer = EnergyEndpointer(silence_ms=300)
        async for frame in frames:
            for name in endpointer.feed(frame) if self.notices else ():
                if name == "speech_start":
                    yield SttEvent("speech_start")
                    if self.partial:
                        yield SttEvent("partial", self.partial)
                elif self.final is not None:
                    yield SttEvent("speech_end")
                    yield SttEvent("final", self.final)
                    return


async def hung_up_on(own: Own, ear: LanguageEar | None, model: str = "") -> CallOutcome:
    """They speak once and hang up at once, before a reply."""
    parts = replace(parts_for(), stt_for=lambda lang: own)
    if ear is not None:
        parts = replace(parts, language_ear=lambda home: ear)
    call = await Call(parts, outcome_llm=FakeLlm((model or json.dumps({"summary": "They spoke."}),)), model="m").start()
    await call.after_opening()
    await call.say(900)
    await asyncio.sleep(0.15)
    await call.sim.hang_up()
    result = await call.result()
    assert call.hooks["dnc"] == int(result.do_not_call), "only a clear refusal goes to the list"
    return result


def looked_at(result: CallOutcome) -> bool:
    return result.do_not_call_unsure and not result.do_not_call and bool(result.captured["refusal_to_check"])


@pytest.mark.parametrize("own", [Own(), Own("please do"), Own(final=""), Own("please", final=""), Own(notices=False)], ids=["started", "partial", "empty", "partial-empty", "unnoticed"])
@pytest.mark.parametrize("sure", [True, False])
@arun
async def test_only_the_second_recogniser_understood_and_they_hang_up(own: Own, sure: bool) -> None:
    """The reported call (L1) and a recogniser that wrote nothing at all (L4)."""
    result = await hung_up_on(own, slow_ear([STOP], [0.5], sure_from=0 if sure else 99))
    assert result.do_not_call or looked_at(result)


@pytest.mark.parametrize("own", [Own(), Own("what is the"), Own(final=""), Own(notices=False)], ids=["started", "partial", "empty", "unnoticed"])
@pytest.mark.parametrize("words", ["please call me", "a green saree for a wedding", "ok bye"])
@arun
async def test_and_ordinary_words_that_only_it_understood_are_nothing(own: Own, words: str) -> None:
    result = await hung_up_on(own, slow_ear([words], [0.2]))
    assert not result.do_not_call and not result.do_not_call_unsure


@pytest.mark.parametrize("with_ear", [True, False])
@arun
async def test_words_it_had_not_finished_are_read_too(with_ear: bool) -> None:
    for words, wanted in ((STOP, True), ("ప్లీజ్ డోంట్ కాల్ మీ", True), ("please call me", False), ("I want a blue", False)):
        result = await hung_up_on(Own(words), slow_ear(["x"], [None]) if with_ear else None)
        assert not result.do_not_call and result.do_not_call_unsure is wanted, words


@arun
async def test_a_listening_with_no_words_holds_up_no_reply() -> None:
    """The detector works on beside the turn: the next turn neither waits for it nor takes its words."""
    answers = iter([(0.4, STOP), (0.0, "blue silk")])

    class Hears:
        sample_rate = RATE

        async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
            wait, words = next(answers)
            async for _ in frames:
                pass
            await asyncio.sleep(wait)
            yield SttEvent("final", words, "en", SURE)

    ear = LanguageEar(lambda: Hears(), ("te", "en"), "te", turns=6, open_after_s=0.0, decides=True)
    ear.needed, ear._wait_s = lambda: True, 5.0   # (the most patient case)
    for own_wrote in (False, True):
        piece, drop = ear.start()
        piece.speech()
        piece.put(b"\x10\x20" * 1600)
        if own_wrote:
            piece.end()
        else:
            drop()
    before = time.monotonic()
    verdict = await ear.verdict("te", "blue silk")
    assert time.monotonic() - before < 0.3 and not any(refusal_kind(h.text) for h in verdict.also) and not any(refusal_kind(t) for t in ear.unread)
    assert [refusal_kind(one.heard.text) for one in await ear.leftover() if refusal_kind(one.heard.text)] == ["stop"]
    await ear.close()


class Talk(call_session.CallVoiceSession):
    def __init__(self) -> None:   # only what last_words() and hints() read
        self.ear = None


def ended(before: list[str], after: list[str], partial: str = "", *, seen: int = 0, acted: bool = False) -> str | None:
    """`before`: turns that were answered; `after`: what the caller said since our last line, `seen` of it looked at when it was said."""
    talk = Talk()
    for text in (*before, *after[:seen]):
        talk._a_turn(text)
    talk.partial_words = partial
    lines = [{"who": "assistant", "text": "Hello"}, *({"who": "caller", "text": t} for t in before), {"who": "assistant", "text": "Yes"}, *({"who": "caller", "text": t} for t in after)]
    talk.last_words(lines, acted=acted)
    talk.hints()
    return None if talk.call_again.changed_their_mind else "disputed" if talk.call_again.disputed else talk.take_late_refusal()


@pytest.mark.parametrize("seen", [0, 1, 2])
@pytest.mark.parametrize(("after", "kind"), [
    ([STOP, "ok bye"], "stop"), (["hello", STOP], "stop"), ([STOP, "please call me"], None), (["please call me", STOP], "stop"), (["మళ్ళీ కాల్ చేయొద్దు", "సరే అండి"], "stop"), (["blue one", "how much is it"], None),
    (["call me", "ok bye"], None), (["డోంట్ కాల్ మీ", "సరే"], "unsure")])
def test_everything_they_said_since_our_last_line_counts(after: list[str], kind: str | None, seen: int) -> None:
    assert ended(["what is the price"], after, seen=seen) == kind
    assert ended([], after, seen=seen) == kind


def test_the_same_words_twice_are_two_turns() -> None:
    assert ended(["ok"], ["ok", "ok"], seen=1) is None
    talk = Talk()
    talk._a_turn("ok")
    talk.last_words([{"who": "assistant", "text": "a"}, {"who": "caller", "text": "ok"}, {"who": "caller", "text": "ok"}], acted=False)
    assert [n for n, _ in talk.own_turns] == [1, 2]


def test_a_hint_needs_no_second_recogniser() -> None:
    assert ended(["ప్లీజ్ డోంట్ కాల్ మీ"], ["thank you"]) == "unsure"   # (a turn that was answered, by a call without one)
    assert ended(["ప్లీజ్ డోంట్ కాల్ మీ"], ["please call me"]) is None


@pytest.mark.parametrize(("own", "other"), [("call చేయండి", "call చేయకండి"), ("call చేయకండి", "call చేయండి"), ("please call me", STOP), (STOP, "please call me")])
def test_one_turn_heard_both_ways_is_for_the_team(own: str, other: str) -> None:
    again = CallAgain()
    again.said(1, own)
    again.heard(1, own, Heard("te", 0.99, other))
    assert again.disputed and not again.changed_their_mind and again.take() is None, "and the call itself asks nothing"
    again.said(2, STOP)
    assert not again.disputed, "a clear one after it"
    again = CallAgain()
    again.heard(1, own, Heard("te", 0.99, other))
    again.said(2, "please call me")
    assert not again.disputed


@pytest.mark.parametrize(("own", "other"), [("please call me", STOP), (STOP, "please call me")])
@arun
async def test_the_two_recognisers_disagree_in_the_last_turn(own: str, other: str) -> None:
    result = await hung_up_on(Own(final=own), slow_ear([other], [0.5], sure_from=0))
    if own == STOP:   # our reply has already said "we will not call you again": that stays so
        assert result.do_not_call and not result.do_not_call_unsure
    else:
        assert looked_at(result)


VISIT = "2026-12-28T18:00:00+05:30"
SAID = "appointment cancel చేయకండి, రేపు ఆరింటికి వస్తాను, call చేయండి"


@pytest.mark.parametrize("direction", ["inbound", "outbound"])
@pytest.mark.parametrize("category", ["visit_booked", None, "do_not_call"])
def test_an_unsure_one_keeps_the_visit_the_summary_and_the_number(direction: str, category: str | None) -> None:
    base = outcome.deterministic(answered=True, transcript=[{"who": "assistant", "text": "రేపు సాయంత్రం 6 కి రండి"}, {"who": "caller", "text": SAID}], end_reason="caller_hung_up", voicemail=False, stop_requested=False, handover=False, stop_unsure=True)
    raw = json.dumps({"summary": "They come tomorrow at six.", "outcome": "positive", "category": category, "visit_at": VISIT, "captured": {"name": "Asha"}, "owed": None, "stop_words": SAID})
    result = outcome.mark_follow_up(asyncio.run(outcome.from_model(FakeLlm((raw,)), "m", base, "te", "2026-12-27", offered_slots=[VISIT], owed=direction == "inbound")), direction)
    assert result.summary and result.captured["visit_at"] == VISIT and result.captured["name"] == "Asha" and looked_at(result)
    assert result.captured["refusal_to_check"] == "1", "the line it is about"
    assert "follow_up" not in result.captured and call_back_number.owes_a_call_back(result.captured, handover=False, do_not_call=False)


def test_a_check_beside_another_thing_to_do_and_none_without_a_doubt() -> None:
    lines = [{"who": "caller", "text": "send me the price"}]
    for unsure in (True, False):
        base = outcome.deterministic(answered=True, transcript=lines, end_reason="goodbye", voicemail=False, stop_requested=False, handover=False, stop_unsure=unsure)
        raw = json.dumps({"summary": "x", "captured": {"do_not_call": "no"}, "owed": {"what": "Send the price", "reason": "question"}})
        got = outcome.mark_follow_up(asyncio.run(outcome.from_model(FakeLlm((raw,)), "m", base, "en", "2026-12-27", owed=True)), "inbound")
        assert got.captured["next_step"] == "Send the price" and got.captured["follow_up"] == "question" and got.captured.get("refusal_to_check") == ("?" if unsure else None) and "do_not_call" not in got.captured


@arun
async def test_an_outgoing_call_reaches_today_and_the_number_is_not_cleared() -> None:
    written: list[Any] = []

    class Store(FakeCallStore):
        def record_follow_up(self, call_id: Any, why: str) -> bool:
            written.append((why, len(self.finished)))
            return True

    class Keeper:
        known, hung_up_on = True, False

        def __getattr__(self, name: str) -> Any:
            def noted(*_: Any) -> bool:
                written.append(name)
                return True

            return noted

    parts = replace(parts_for(), stt_for=lambda lang: Own(final="ప్లీజ్ డోంట్ కాల్ మీ"))
    call = await Call(parts, store=Store(), outcome_llm=FakeLlm((json.dumps({"summary": "x"}),)), model="m", number_keeper=Keeper()).start()
    await call.after_opening()
    await call.say()
    await until(lambda: any(t["who"] == "caller" for t in call.line.transcript), 5)
    await call.sim.hang_up()
    assert looked_at(await call.result())
    assert "keep" in written and "clear" not in written and not [w for w in written if isinstance(w, tuple)], "its number is kept; it is a question, not something to follow up"


@arun
async def test_a_failure_while_waiting_does_not_lose_the_hint() -> None:
    class Breaks(Ear):
        async def leftover(self, wait_s: float = 0.0) -> Any:
            raise RuntimeError

    ear = slow_ear(["x"], [None])
    ear.__class__ = Breaks
    assert looked_at(await hung_up_on(Own(final="ప్లీజ్ డోంట్ కాల్ మీ"), ear))


@arun
async def test_the_same_wait_when_we_end_the_call() -> None:
    ear = slow_ear([STOP], [2.0], sure_from=0)
    call = await Call(replace(parts_for("bye"), language_ear=lambda home: ear), outcome_llm=FakeLlm(("{}",)), model="m").start()
    await call.after_opening()
    await call.say()
    result = await call.result(20)
    assert result.end_reason == "goodbye" and (result.do_not_call or looked_at(result))


async def ended_by(who: str, delay: float | None, *, ear: bool = True, slow_close: bool = False, transfer: str | None = None) -> tuple[CallOutcome, list[str], dict[str, float]]:
    """One call, ended by us or by the caller: what happened in which order, and when (unscaled seconds after the end of the call). The second recogniser answers `delay` seconds after that end (they spoke into our goodbye)."""
    order: list[str] = []
    at: dict[str, float] = {}
    over = asyncio.Event()
    second = slow_ear([STOP], [delay], sure_from=0, after=over if delay else None) if ear else None

    def note(what: str) -> None:
        if what not in at:
            order.append(what)
            at[what] = time.monotonic()

    call = await Call(replace(parts_for("bye"), language_ear=(lambda home: second) if ear else None), outcome_llm=FakeLlm(("{}",)), model="m").start()
    call.line.transfer = transfer
    wire, finish, shut = call.line._wire, call.line._finish, call.line._wire.close  # type: ignore[attr-defined]

    def finished(reason: str) -> None:
        note("over")
        over.set()
        finish(reason)

    async def closing() -> None:
        note("closed")
        shut()
        if slow_close:   # the provider never answers our close
            await asyncio.Event().wait()

    save = call.store.finish

    def saved(*args: Any, **kw: Any) -> Any:
        note("saved")
        return save(*args, **kw)

    call.store.finish = saved  # type: ignore[method-assign]
    call.line._finish = finished  # type: ignore[method-assign]
    wire.close = closing  # type: ignore[attr-defined]
    if second is not None:
        take = second._take

        def taken(*args: Any) -> Any:
            if "over" in at:
                note("taken")
            return take(*args)

        second._take = taken  # type: ignore[method-assign, assignment]
    await call.after_opening()
    await call.say()
    if who == "caller":
        await call.sim.hang_up()
    result = await call.result(20)
    return result, order, {k: (v - at["over"]) / SCALE for k, v in at.items()}


@arun
async def test_when_we_end_the_call_the_line_is_closed_first_and_the_second_recogniser_finishes_after_that(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(language_ear, "FINISH_S", 60.0)   # (the goodbye is not scaled: it must not run out while that plays)
    result, order, at = await ended_by("us", 2.0)
    assert result.end_reason == "goodbye" and (result.do_not_call or looked_at(result))
    assert order == ["over", "closed", "taken", "saved"], order
    assert 0.9 <= at["closed"] <= 1.9 and 1.9 <= at["taken"] <= 3.4, at


@arun
async def test_a_provider_that_does_not_answer_our_close_holds_nothing_up(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(language_ear, "FINISH_S", 60.0)
    result, order, at = await ended_by("us", 2.0, slow_close=True)
    assert order == ["over", "closed", "taken", "saved"] and at["taken"] <= 3.6, at
    assert result.do_not_call or looked_at(result)


@pytest.mark.parametrize("ear", [True, False])
@arun
async def test_nothing_at_work_closes_the_line_at_once_when_we_end_the_call(ear: bool) -> None:
    _, order, at = await ended_by("us", 0.0, ear=ear)
    assert order[:2] == ["over", "closed"] and order[-1] == "saved" and at["closed"] < 0.6, at


@arun
async def test_a_caller_who_hung_up_and_a_call_on_its_way_to_a_person_are_not_closed_by_us() -> None:
    assert "closed" not in (await ended_by("caller", 0.0))[1]
    assert "closed" not in (await ended_by("us", 0.0, transfer="requested"))[1]


NOT_US = [
    "don't call the doctor", "please don't call the police, it is nothing", "do not ring the bell, call my phone", "don't ring the doorbell, the baby sleeps", "remove my old number, write the new one", "delete my old number and save this one",
    "డాక్టర్ కి కాల్ చేయకండి", "బెల్ కొట్టకండి, ఫోన్ చేయండి", "నా పాత నంబర్ తీసేయండి, కొత్తది రాసుకోండి", "डॉक्टर को कॉल मत करना", "घंटी मत बजाना, फोन करना", "मेरा पुराना नंबर हटा दो, नया लिखो", "ಡಾಕ್ಟರ್ ಗೆ ಕಾಲ್ ಮಾಡಬೇಡಿ",
    "ನನ್ನ ಹಳೆ ನಂಬರ್ ಡಿಲೀಟ್ ಮಾಡಿ, ಹೊಸ ನಂಬರ್ ಬರೆದುಕೊಳ್ಳಿ", SAID, "don't cancel my appointment, call me"]


@pytest.mark.parametrize("text", NOT_US)
def test_somebody_else_the_bell_or_an_old_number_is_no_refusal(text: str) -> None:
    THEY_RANG.set(True)
    assert refusal_kind(text) is None and not refusal_hint(text)


@pytest.mark.parametrize("text", ["don't call my husband, call me", "don't call my mother", "do not call home, call my mobile", "remove my old number"])
def test_somebody_near_them_is_never_a_stop(text: str) -> None:
    assert refusal_kind(text) == "unsure"


@pytest.mark.parametrize("text", [f"{a}. {b}" for a in (NOT_US[0], NOT_US[2], NOT_US[4], NOT_US[6]) for b in (STOP, "మళ్ళీ కాల్ చేయొద్దు", "मुझे कॉल मत करना")] + ["remove my number", "don't call my number", "don't call this number again", "don't call me at home", "don't ring me"])
@pytest.mark.parametrize("they_rang", [True, False])
def test_and_a_real_one_beside_it_still_is(text: str, they_rang: bool) -> None:
    THEY_RANG.set(they_rang)
    assert refusal_kind(text) == "stop"


# ---- the third review (27 Dec 2026) --------------------------------------------------------------------------------------------------------------
PERHAPS_US = [
    "don't call the doctor again", "please don't call our hospital", "don't call the driver or me", "don't ring my bell or my phone again", "don't call the doctor. me too", "don't call the taxi any more", "don't call any doctor here", "don't call the doctor every time", "aaj ke baad doctor ko call mat karna", "आज के बाद डॉक्टर को कॉल मत करना",
    "डॉक्टर को बार बार कॉल मत करना", "ಡಾಕ್ಟರ್ ಗೆ ಪದೇ ಪದೇ ಫೋನ್ ಮಾಡಬೇಡಿ", "ಪದೇ ಪದೇ ಡಾಕ್ಟರ್ ಗೆ ಫೋನ್ ಮಾಡಬೇಡಿ", "డాక్టర్ గారికి పదే పదే ఫోన్ చేయకండి",
    "డాక్టర్ గారికి ఫోన్ చేయకండి ఇంకోసారి", "మా డాక్టర్ గారికి కాల్ చేయొద్దు", "ಡಾಕ್ಟರ್ ಗೆ ಫೋನ್ ಮಾಡಬೇಡಿ ಇನ್ಮೇಲೆ", "ಡಾಕ್ಟರ್ ಗೆ ಫೋನ್ ಮಾಡಬೇಡಿ, ನನಗೂ ಮಾಡಬೇಡಿ", "हमारे डॉक्टर साहब को फोन मत करना दोबारा"]
ME_TOO = ["నాకు కూడా చేయకండి", "मुझे भी मत करना", "ನನಗೂ ಮಾಡಬೇಡಿ"]


@pytest.mark.parametrize("text", PERHAPS_US + ME_TOO)
def test_again_ours_or_me_too_is_never_nothing(text: str) -> None:
    THEY_RANG.set(True)
    assert refusal_kind(text) == "unsure"


@pytest.mark.parametrize("text", [*PERHAPS_US, "don't call the doctor", "do not ring the bell, call my phone", "డాక్టర్ కి కాల్ చేయకండి", "डॉक्टर को कॉल मत करना", "ಡಾಕ್ಟರ್ ಗೆ ಕಾಲ್ ಮಾಡಬೇಡಿ"])
def test_when_we_rang_them_the_exception_does_not_exist(text: str) -> None:
    assert refusal_kind(text) == "stop"


@pytest.mark.parametrize("direction", ["inbound", "outbound"])
@pytest.mark.parametrize(("words", "inbound"), [("don't call the doctor", "nothing"), ("don't call the doctor again", "asked"), ("మా డాక్టర్ గారికి కాల్ చేయొద్దు", "asked")])
@arun
async def test_a_whole_call_knows_who_rang(direction: str, words: str, inbound: str) -> None:
    call = Call(parts_for(words), outcome_llm=FakeLlm(("{}",)), model="m")
    call.plan = replace(call.plan, direction=direction)
    await call.start()
    await call.after_opening()
    await call.say()
    await until(lambda: any(t["who"] == "caller" for t in call.line.transcript), 5)
    await asyncio.sleep(0.3)
    await call.sim.hang_up()
    result = await call.result()
    if direction == "outbound":
        assert result.do_not_call
    elif inbound == "nothing":
        assert not result.do_not_call and not result.do_not_call_unsure
    else:
        assert looked_at(result)


@pytest.mark.parametrize("later", ["please call me", "sorry, call me tomorrow"])
@pytest.mark.parametrize("sure", [True, False])
@arun
async def test_what_we_have_promised_stays(later: str, sure: bool) -> None:
    """We have said "we will not call you again": neither the second recogniser, nor their last words, nor the summary lifts it."""
    model = json.dumps({"summary": "x", "category": "call_back_later", "callback_at": "2027-01-02T10:00:00+05:30"})
    result = await hung_up_on(Own(final=STOP), slow_ear([later], [0.5], sure_from=0 if sure else 99), model)
    assert result.do_not_call and not result.do_not_call_unsure and result.callback_at is None and "refusal_to_check" not in result.captured


def test_the_line_it_is_about() -> None:
    talk = Talk()
    lines = [{"who": "assistant", "text": "a"}, {"who": "caller", "text": "ok"}, {"who": "assistant", "text": "b"}, {"who": "caller", "text": "blue"}, {"who": "caller", "text": "ok"}]
    for text in ("ok", "blue", "ok"):
        talk._a_turn(text)
    assert [talk.line_of(lines, n) for n in (1, 2, 3, 4, None)] == [1, 3, 4, None, None]


def test_the_model_cannot_write_the_question_itself() -> None:
    base = outcome.deterministic(answered=True, transcript=[{"who": "caller", "text": "blue"}], end_reason="goodbye", voicemail=False, stop_requested=False, handover=False)
    got = outcome.mark_follow_up(asyncio.run(outcome.from_model(FakeLlm((json.dumps({"summary": "x", "captured": {"refusal_to_check": "3"}}),)), "m", base, "en", "2026-12-27", owed=True)), "inbound")
    assert "refusal_to_check" not in got.captured


@pytest.mark.parametrize("they_rang", [True, False])
def test_off_your_list(they_rang: bool) -> None:
    THEY_RANG.set(they_rang)
    for text in ("take my number off your list", "please take our number off your list", "strike my name off your list", "take my number off the calling list", "take my name out of your database", "take my number off the phone list", "take me off your list",
                 "remove my number", "remove my number from your list", "remove my name from the list", "remove my name from the waiting list and from your calling list", "take my name off the waiting list and do not call me again"):
        assert refusal_kind(text) == "stop", text
    for text in ("take my old number off your list", "take our number off the list", "take my number off", "remove my number from the website", "take my name off your saree list", "take my name off your list for tomorrow"):
        assert refusal_kind(text) == "unsure", text


# every word added for a refusal comes with ordinary sentences that must stay nothing
ORDINARY = [
    "please take my name off the waiting list", "I will drop my number off at the reception", "take my number off the old order", "get my number from your system and send the photos", "take my name off the appointment list for tomorrow, I am coming Friday",
    "remove my name from the waiting list", "remove my name from the guest list", "please remove my name from Friday's booking", "remove this name from the bill", "take my name off the bill and put my wife's name", "take my number off the box",
    "take me off the waiting list", "remove me from the appointment list", "get my old one repaired", "get my old number back", "drop my old one at the shop", "take my old one and give me a new one", "take my number and send the photos",
    "take my number from the reception", "get my number off your list and send the photos", "drop my name in the box", "take the saree off the list", "take the blue one off my order",
    "వెయిటింగ్ లిస్ట్ నుంచి నా పేరు తీసేయండి", "waiting list నుంచి నా నంబర్ తీసేయండి", "वेटिंग लिस्ट से मेरा नंबर हटा दीजिए", "ऑर्डर से मेरा नाम हटा दो", "ವೇಟಿಂಗ್ ಲಿಸ್ಟ್ ನಿಂದ ನನ್ನ ನಂಬರ್ ತೆಗೆದುಹಾಕಿ"]


@pytest.mark.parametrize("text", ORDINARY)
@pytest.mark.parametrize("they_rang", [True, False])
def test_ordinary_words_about_a_number_or_a_list_are_nothing(text: str, they_rang: bool) -> None:
    THEY_RANG.set(they_rang)
    assert refusal_kind(text) is None and not refusal_hint(text)


@pytest.mark.parametrize("text", [
    "remove my number from the parcel", "take me off hold please", "remove this name and write Ravi", "remove my number plate please", "take me off your wedding offers", "remove my number from your order calls", "remove my number from your card offers",
    "remove my number from your booking reminders", "remove my name from your visit reminder calls", "take me off your list for bill reminders", "take me off your booking list", "మీ ఆర్డర్ లిస్ట్ నుంచి నా నంబర్ తీసేయండి",
    "you keep calling me, take me off the order list", "why do you always call me in the evening. take me off the order list", "take me off the order list. why do you always call me", "take me off the bill list, no more reminders"])
@pytest.mark.parametrize("they_rang", [True, False])
def test_what_was_a_stop_and_is_no_ordinary_list_is_asked_about(text: str, they_rang: bool) -> None:
    """Rule 1 (28 Dec 2026): never nothing, unless it is on the short list of ordinary lists and papers with no word of calls, offers or reminders."""
    THEY_RANG.set(they_rang)
    assert refusal_kind(text) in ("unsure", "stop")


@pytest.mark.parametrize("text", [
    "शाम को कॉल करना, सुबह कॉल मत कीजिए", "कल कॉल करना. दस बजे से पहले कॉल मत कीजिए", "कल कॉल करना, मेरी पत्नी को फिर कॉल मत कीजिए", "कल कॉल करना, दुकान पर फोन मत कीजिए", "कल कॉल करना, ड्राइवर को फोन मत कीजिए",
    "ನಾಳೆ ಕರೆ ಮಾಡಿ, ಅವರಿಗೆ ಮತ್ತೆ ಕರೆ ಮಾಡಬೇಡಿ", "ನಾಳೆ ಕರೆ ಮಾಡಿ. ಆ ನಂಬರ್ ಗೆ ಮತ್ತೆ ಕರೆ ಮಾಡಬೇಡಿ",
    "कल कॉल कीजिए, मैडम को फिर कॉल मत कीजिए", "कल कॉल कीजिए, सर को फिर कॉल मत कीजिए", "ನಾಳೆ ಕರೆ ಮಾಡಿ, ಸರ್ ಗೆ ಮತ್ತೆ ಕರೆ ಮಾಡಬೇಡಿ", "ನಾಳೆ ಕರೆ ಮಾಡಿ, ಮೇಡಂ ಅವರಿಗೆ ಮತ್ತೆ ಕರೆ ಮಾಡಬೇಡಿ"])
@pytest.mark.parametrize("they_rang", [True, False])
def test_a_refusal_after_a_wish_with_something_else_in_it_is_no_stop(text: str, they_rang: bool) -> None:
    """Rule 2: a time, a person, a place or another number beside it."""
    THEY_RANG.set(they_rang)
    assert refusal_kind(text) != "stop"


@pytest.mark.parametrize("text", [
    "don't call me again, sir", "don't call me again madam", "call me tomorrow. no, don't call me again, sir", "कल कॉल कीजिए, नहीं मैडम, फिर कॉल मत कीजिए", "कल कॉल कीजिए, सर, मुझे फिर कॉल मत कीजिए", "ನಾಳೆ ಕರೆ ಮಾಡಿ, ಬೇಡ ಸರ್, ಮತ್ತೆ ಕರೆ ಮಾಡಬೇಡಿ",
    "రేపు కాల్ చేయండి, వద్దు సార్, మళ్ళీ కాల్ చేయకండి"])
def test_sir_and_madam_spoken_to_are_politeness(text: str) -> None:
    assert refusal_kind(text) == "stop"


@pytest.mark.parametrize("text", ["don't call any auto", "don't call a taxi here", "don't call any auto here", "do not ring the bell here", "please do not ring any bell", "don't call the ambulance here"])
def test_a_thing_that_nobody_answers_for_is_nothing(text: str) -> None:
    THEY_RANG.set(True)
    assert refusal_kind(text) is None and not refusal_hint(text)


@pytest.mark.parametrize("text", ["please do not call doctor's number", "don't call the hospital number", "don't call any driver", "don't call the doctor here"])
def test_somebody_they_may_answer_for_is_asked_about(text: str) -> None:
    THEY_RANG.set(True)
    assert refusal_kind(text) == "unsure"
    THEY_RANG.set(False)
    assert refusal_kind(text) == "stop"


# ---- said in one breath, or joined by the wait for an unfinished sentence (28 Dec 2026) ----------------------------------------------------------
JOINED = [   # a wish, a refusal, and what the refusal is by itself
    ("call me tomorrow", "no, don't call me again", "stop"), ("please call me later", "never phone me again", "stop"),
    ("రేపు కాల్ చేయండి", "వద్దు, మళ్ళీ కాల్ చేయకండి", "stop"), ("సాయంత్రం ఫోన్ చేయండి", "వద్దు, ఇంకెప్పుడూ కాల్ వద్దు", "unsure"),
    ("कल कॉल करना", "नहीं, दोबारा कॉल मत करना", "stop"), ("कल कॉल करना", "नहीं, फिर कॉल मत कीजिए", "stop"), ("कल मुझे फोन कीजिए", "नहीं, मुझे कॉल मत करिए", "stop"), ("शाम को कॉल करो", "नहीं, कभी कॉल न करें", "unsure"),
    ("ನಾಳೆ ಕರೆ ಮಾಡಿ", "ಬೇಡ, ಮತ್ತೆ ಕರೆ ಮಾಡಬೇಡಿ", "stop"), ("ಸಂಜೆ ಫೋನ್ ಮಾಡಿ", "ಬೇಡ, ಮತ್ತೆ ಕರೆ ಮಾಡಬೇಡಿ", "stop"), ("ನಾಳೆ ಕಾಲ್ ಮಾಡಿ", "ಬೇಡ, ಮತ್ತೆ ಫೋನ್ ಮಾಡಬೇಡಿ", "stop"), ("ನಾಳೆ ಕರೆ ಮಾಡಿ", "ಬೇಡ, ಇನ್ನು ಮೇಲೆ ಫೋನ್ ಮಾಡಬೇಡ", "unsure")]


@pytest.mark.parametrize(("wish", "refusal", "kind"), JOINED)
@pytest.mark.parametrize("between", [". ", ", ", " "])
def test_a_refusal_after_a_wish_counts_as_if_it_stood_alone(wish: str, refusal: str, kind: str, between: str) -> None:
    assert refusal_kind(refusal) == kind and refusal_kind(wish + between + refusal) == kind and not wants_call(wish + between + refusal)


@pytest.mark.parametrize("between", [". ", ", ", " "])
@pytest.mark.parametrize(("text", "kind"), [
    ("don't call me again|call me tomorrow", "stop"), ("మళ్ళీ కాల్ చేయకండి|రేపు కాల్ చేయండి", "stop"), ("नहीं, फिर कॉल मत कीजिए|कल कॉल करना", "unsure"), ("ಬೇಡ, ಮತ್ತೆ ಕರೆ ಮಾಡಬೇಡಿ|ನಾಳೆ ಕರೆ ಮಾಡಿ", None), ("ಬೇಡ, ಮತ್ತೆ ಕರೆ ಮಾಡಬೇಡಿ|ಸಂಜೆ ಫೋನ್ ಮಾಡಿ", "unsure")])
def test_a_wish_after_the_refusal_is_read_as_before(text: str, kind: str | None, between: str) -> None:
    assert refusal_kind(text.replace("|", between)) == kind


@pytest.mark.parametrize("text", [
    "call me tomorrow, don't call now", "do not call now, call me in the evening", "రేపు కాల్ చేయండి, ఇప్పుడు కాల్ చేయకండి", "ఇప్పుడు కాల్ చేయకండి, రేపు కాల్ చేయండి", "कल कॉल करना, अभी कॉल मत करना", "अभी कॉल मत करना, कल कॉल करना",
    "ನಾಳೆ ಕರೆ ಮಾಡಿ, ಈಗ ಕರೆ ಮಾಡಬೇಡಿ", "ಈಗ ಕರೆ ಮಾಡಬೇಡಿ, ನಾಳೆ ಕರೆ ಮಾಡಿ", "call me tomorrow, I do not want the blue one", "రేపు కాల్ చేయండి, blue వద్దు", "कल कॉल करना, नीली साड़ी नहीं चाहिए", "ನಾಳೆ ಕರೆ ಮಾಡಿ. ನೀಲಿ ಸೀರೆ ಬೇಡ",
    "call me tomorrow. no, I will come at five", "कल फोन करना, भूलना मत", "రేపు కాల్ చేయండి, మర్చిపోకండి", "ನಾಳೆ ಕರೆ ಮಾಡಿ, ಮರೆಯಬೇಡಿ"])
def test_not_now_or_no_to_something_else_beside_a_wish_is_nothing(text: str) -> None:
    assert refusal_kind(text) is None


@pytest.mark.parametrize("wish", ["call me tomorrow. ", "రేపు కాల్ చేయండి. ", "कल कॉल करना। ", "ನಾಳೆ ಕರೆ ಮಾಡಿ. "])
def test_the_ordinary_sentences_stay_nothing_after_a_wish(wish: str) -> None:
    assert [text for text in ORDINARY if refusal_kind(wish + text) is not None] == []


@pytest.mark.parametrize("before", ["", "नहीं, ", "कल कॉल करना। नहीं, "])
@pytest.mark.parametrize("again", ["", "फिर ", "फिर से ", "दोबारा ", "दुबारा ", "अब ", "अब से ", "मुझे ", "मुझे दोबारा "])
@pytest.mark.parametrize("phone", ["फोन", "फ़ोन", "phone", "कॉल", "call"])
def test_hindi_do_not_phone_is_never_nothing(before: str, again: str, phone: str) -> None:
    """It can also mean "I do not want to phone": asked about. What was "stop" already stays so."""
    for no in ("नहीं करना", "नही करना", "न करना", "ना करना", "नहीं करना है"):
        kind = refusal_kind(f"{before}{again}{phone} {no}")
        assert kind == "unsure" or (kind == "stop" and phone in ("कॉल", "call") and no.startswith("नहीं")), (again, phone, no)
    assert refusal_kind(f"{before}{again}{phone} मत करना") == "stop"


@pytest.mark.parametrize("text", [
    "मुझे फोन नहीं करना है, मैं दुकान आऊँगा", "मुझे दोबारा फोन नहीं करना है, मैं दुकान आऊँगी", "हमें फोन नहीं करना है, हम कल आएंगे", "मैं फोन नहीं करना चाहता", "आपको दोबारा फोन नहीं करना पड़ेगा", "मैं दोबारा फोन नहीं करूँगा", "अब मैं फोन नहीं कर सकता",
    "अभी फोन नहीं करना, शाम को कॉल करना", "अभी फोन नहीं करना", "अब फोन नहीं करना, कल करना", "डॉक्टर को फोन नहीं करना", "फोन करना है", "दोबारा फोन करना"])
def test_hindi_words_about_themselves_somebody_else_or_a_better_time_stay_nothing(text: str) -> None:
    THEY_RANG.set(True)
    assert refusal_kind(text) is None and not refusal_hint(text)
