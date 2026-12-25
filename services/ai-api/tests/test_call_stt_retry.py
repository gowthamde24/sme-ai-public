"""The call's own recogniser is refused or breaks (25 Dec 2026): it is tried again after 0.3 s and 0.6 s with the caller's sound kept, and given up after the same number of failures as before. Fakes only, invented words."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import replace
from typing import Any

import pytest

from app.browser_voice.audio import FrameBus
from app.browser_voice.session import MAX_STT_FAILURES
from app.conversation.fakes import FakeStt
from app.conversation.parts import SttEvent, TurnTimings
from app.conversation.pipeline import Conversation
from app.telephony.call_session import STT_RETRY_S
from app.voice.interface import VoiceError
from tests.test_call_language_ear import arun
from tests.test_dv_browser_voice import until
from tests.test_ph_call import Call, parts_for


class Line:
    """A recogniser: each connection is refused, breaks after some frames, or writes "words" when it has been given `enough` bytes. What each was given is kept."""

    sample_rate = 16000

    def __init__(self, *plan: int | None, enough: int = 6400, code: str = "unreachable") -> None:
        self.plan, self.enough, self.code = list(plan), enough, code   # 0: refused; n: breaks after n frames; None: works
        self.given: list[bytes] = []
        self.at: list[float] = []

    async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
        breaks = self.plan.pop(0) if self.plan else None
        self.at.append(asyncio.get_running_loop().time())
        self.given.append(b"")
        if breaks == 0:
            raise VoiceError(self.code)
        n = 0
        async for frame in frames:
            assert len(frame) <= 3200
            if not n:
                yield SttEvent("speech_start")
            self.given[-1] += frame
            n += 1
            if n == breaks:
                yield SttEvent("partial", "wor")
                raise VoiceError(self.code)
            if breaks is None and len(self.given[-1]) >= self.enough:
                yield SttEvent("speech_end")
                yield SttEvent("final", "words")
                return


def conversation(stt: Any, waits: tuple[float, ...] = (0.03, 0.06)) -> Conversation:
    conv: Any = Conversation.__new__(Conversation)
    Conversation.__init__(conv, stt=stt, llm=None, tts=None, playout=type("P", (), {"active": False})(), session=type("S", (), {"language": "te", "history": [], "system": ""})(), models={})  # type: ignore[arg-type]
    conv.stt_retry_s = waits
    conv.stt_retry_more_s = lambda: 0.0
    return conv  # type: ignore[no-any-return]


def frame(n: int) -> bytes:
    return bytes([n % 256]) * 640


async def talking(bus: FrameBus, frames: int, gap: float = 0.005) -> None:
    for n in range(frames):
        bus.push(frame(n))
        await asyncio.sleep(gap)


@pytest.mark.parametrize("code", ["unreachable", "stt_rate_limit"])
@pytest.mark.parametrize("plan", [(0,), (0, 0), (3,), (3, 2), (0, 3)])
@arun
async def test_everything_the_caller_said_reaches_the_connection_that_works(plan: tuple[int, ...], code: str) -> None:
    stt, bus = Line(*plan, enough=40 * 640, code=code), FrameBus()
    speaking = asyncio.ensure_future(talking(bus, 40))
    assert await asyncio.wait_for(conversation(stt).listen(bus, TurnTimings()), 5) == "words"
    await speaking
    assert stt.given[-1] == b"".join(frame(n) for n in range(40)), "in order, nothing missing, nothing twice"
    assert len(stt.given) == len(plan) + 1


@arun
async def test_it_waits_before_each_new_try_and_gives_up_after_the_last() -> None:
    stt = Line(0, 0, 0, 0)
    with pytest.raises(VoiceError) as err:
        await conversation(stt).listen(FrameBus(), TurnTimings())
    assert err.value.code == "unreachable" and err.value.tries == 3 and len(stt.at) == 3
    assert stt.at[1] - stt.at[0] >= 0.029 and stt.at[2] - stt.at[1] >= 0.059


def test_the_calls_own_numbers() -> None:
    assert STT_RETRY_S == (0.3, 0.6) and len(STT_RETRY_S) + 1 == MAX_STT_FAILURES, "as many tries in a row as before"
    assert Conversation.stt_retry_s == (), "everything that is not a phone call: as before"


@arun
async def test_without_it_the_first_error_goes_on_as_before() -> None:
    stt = Line(0)
    with pytest.raises(VoiceError) as err:
        await conversation(stt, ()).listen(FrameBus(), TurnTimings())
    assert err.value.tries == 1 and len(stt.at) == 1


@arun
async def test_a_connection_that_works_gets_the_same_frames_as_before() -> None:
    got = []
    for waits in ((), (0.3, 0.6)):
        stt, bus = Line(), FrameBus()
        for n in range(10):
            bus.push(frame(n))
        assert await conversation(stt, waits).listen(bus, TurnTimings()) == "words"
        got.append((stt.given, len(stt.at)))
    assert got[0] == got[1]


@arun
async def test_only_the_last_seconds_are_kept() -> None:
    stt, bus = Line(20, enough=5 * 640), FrameBus()
    conv = conversation(stt)
    conv.STT_KEEP_S = 0.1
    for n in range(20):
        bus.push(frame(n))
    assert await conv.listen(bus, TurnTimings()) == "words"
    assert stt.given[-1] == b"".join(frame(n) for n in range(15, 20))


@arun
async def test_a_wait_is_ended_at_once_when_the_call_is_over() -> None:
    stt = Line(0)
    task = asyncio.ensure_future(conversation(stt, (30.0,)).listen(FrameBus(), TurnTimings()))
    await asyncio.sleep(0.02)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 1)


@arun
async def test_each_wait_gets_a_small_random_part() -> None:
    stt, more = Line(0, 0, 0), [0.05, 0.02]
    conv = conversation(stt, (0.01, 0.01))
    conv.stt_retry_more_s = lambda: more.pop(0)
    with pytest.raises(VoiceError):
        await conv.listen(FrameBus(), TurnTimings())
    assert more == [] and stt.at[1] - stt.at[0] >= 0.059 and stt.at[2] - stt.at[1] >= 0.029
    drawn = [Conversation.stt_retry_more_s() for _ in range(200)]
    assert min(drawn) >= 0.0 and max(drawn) <= 0.2 and len(set(drawn)) > 100


@pytest.mark.parametrize("carried", [False, True])
@arun
async def test_words_that_were_understood_are_answered_when_the_rest_cannot_be_heard(carried: bool) -> None:
    """"I want two sarees and ..." was understood, then the recogniser stays away."""
    stt, bus = Line(*(() if carried else (None,)), 0, 0, 0, 0, 0, 0), FrameBus()
    conv = conversation(stt)
    conv.semantic_turns = True
    conv._hold_s = lambda text: 5.0  # type: ignore[method-assign]
    for n in range(10):
        bus.push(frame(n))
    listening = conv.finish_turn(bus, TurnTimings(), "words") if carried else conv.listen(bus, TurnTimings())
    assert await asyncio.wait_for(listening, 5) == "words" and len(stt.given) == (3 if carried else 4)
    with pytest.raises(VoiceError) as err:   # the next listening fails as before
        await conv.listen(bus, TurnTimings())
    assert err.value.tries == 3
    stt = Line(*(() if carried else (None,)), 0)
    conv = conversation(stt, ())   # not a phone call: as before
    conv.semantic_turns = True
    conv._hold_s = lambda text: 5.0  # type: ignore[method-assign]
    bus = FrameBus()
    for n in range(10):
        bus.push(frame(n))
    with pytest.raises(VoiceError):
        await (conv.finish_turn(bus, TurnTimings(), "words") if carried else conv.listen(bus, TurnTimings()))


# ---- through a whole call -----------------------------------------------------------------------------------------------------------------------------------


class Refused(FakeStt):
    """The real detector over the frames, but these connections are refused first."""

    left = 0
    opened = 0

    async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
        type(self).opened += 1
        if type(self).left > 0:
            type(self).left -= 1
            raise VoiceError("unreachable")
        async for ev in super().events(frames):
            yield ev


@arun
async def test_a_caller_is_answered_when_the_connection_breaks_in_the_middle_of_their_words() -> None:
    """Broken twice while they talk. All of their sound has arrived by then: before, it was thrown away and nobody answered."""

    class Stt(FakeStt):
        opened = 0

        async def events(self, frames: AsyncIterator[bytes]) -> AsyncIterator[SttEvent]:
            type(self).opened += 1
            async for ev in super().events(frames):
                yield ev
                if type(self).opened <= 2:
                    await asyncio.sleep(0.05)
                    raise VoiceError("unreachable")

    call = await Call(replace(parts_for(), stt_for=lambda lang: Stt("what time do you open?"))).start()
    await call.after_opening()
    await call.say()
    await until(lambda: any(t["who"] == "caller" for t in call.line.transcript), 4)
    await until(lambda: sum(t["who"] == "assistant" for t in call.line.transcript) >= 2, 5)
    assert Stt.opened >= 3 and [t["text"] for t in call.line.transcript if t["who"] == "caller"] == ["what time do you open?"]
    await call.sim.hang_up()
    assert (await call.result()).end_reason == "caller_hung_up"


@arun
async def test_a_recogniser_that_stays_away_ends_the_call_after_as_many_tries_as_before() -> None:
    class Stt(Refused):
        left = 99

    call = await Call(replace(parts_for(), stt_for=lambda lang: Stt())).start()
    await until(lambda: call.task is not None and call.task.done(), 10)
    assert Stt.opened == MAX_STT_FAILURES
    await call.result()
