"""A recogniser that begins and then does not hear the caller (review of 26 Dec 2026): after about two seconds of speech without any answer, or three turns of speech without a word, the call goes on with the spare, and what was said is not lost.
A caller who says nothing never causes that. A real connection to a service on this machine."""

# ruff: noqa: E501

from __future__ import annotations

import asyncio
import random
import struct
import time
from collections.abc import AsyncIterator, Iterator
from typing import Any

import pytest

from app.borrowed_words import without_hyphens
from app.browser_voice.audio import FrameBus
from app.conversation import providers
from app.conversation.parts import Opens, TurnTimings
from app.conversation.providers import DEAF_S, EMPTY_FINALS, V3, V4, Fell, SarvamRealtimeStt, _Took
from app.telephony import persona
from tests.test_call_language_ear import arun
from tests.test_call_line_request import LineCall, line_stt
from tests.test_call_stt_retry import conversation
from tests.test_call_word_hints_line import SAID, Bad
from tests.test_ph_call import parts_for


@pytest.fixture(autouse=True)
def alone(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(providers, "SARVAM_WS", providers.SARVAM_WS)   # (put back after each test)
    monkeypatch.setattr(providers, "STT_OPENS", Opens())


def frame(level: int) -> bytes:
    return struct.pack("<320h", *([level, -level] * 160))


def speech(seconds: float) -> Iterator[bytes]:
    """Syllables of 160 ms with 100 ms between them, on a quiet line."""
    for n in range(int(seconds * 50)):
        yield frame(3000 if n % 13 < 8 else 40)


def noise(seconds: float, level: int) -> Iterator[bytes]:
    pick = random.Random(3)   # noqa: S311 - a test's noise
    for _ in range(int(seconds * 50)):
        yield frame(int(level * pick.uniform(0.7, 1.3)))


def clicks(seconds: float) -> Iterator[bytes]:
    for n in range(int(seconds * 50)):
        yield frame(6000 if n % 150 < 4 else 40)   # (a click every three seconds)


async def measured(frames: Iterator[bytes]) -> _Took:
    async def live() -> AsyncIterator[bytes]:
        for one in frames:
            yield one

    took = _Took(live())
    async for _ in took.frames():
        pass
    return took


@arun
async def test_what_counts_as_speech() -> None:
    assert 1.5 <= (await measured(speech(2.0))).speech <= 2.05
    for quiet in (noise(60, 40), noise(60, 250), noise(60, 900), noise(60, 4000), clicks(120)):
        assert (await measured(quiet)).said < DEAF_S / 2, "a silent caller, a hissing or a loud line, some clicks"


@arun
async def test_sound_that_waited_and_goes_out_at_once_gives_the_service_its_time() -> None:
    took = await measured(speech(5.0))
    assert took.speech >= DEAF_S and not took.deaf
    took.since = asyncio.get_running_loop().time() - DEAF_S
    assert took.deaf
    took.answered = True
    assert not took.deaf


async def feed(bus: FrameBus, frames: Iterator[bytes]) -> None:
    for one in frames:
        bus.push(one)
        await asyncio.sleep(0.02)


@pytest.mark.parametrize("line", [True, False])
@arun
async def test_a_service_that_never_answers_is_left_and_the_turn_is_heard_by_the_spare(line: bool) -> None:
    async with Bad("mute") as service:
        bus, fell = FrameBus(), Fell()
        stt = line_stt(fell) if line else SarvamRealtimeStt("k", model=V4, spare=V3, fell=fell)
        speaking, began = asyncio.ensure_future(feed(bus, speech(4.0))), time.monotonic()
        assert await asyncio.wait_for(conversation(stt).listen(bus, TurnTimings()), 8) == SAID
        assert DEAF_S <= time.monotonic() - began < DEAF_S + 1.5 and fell.yes and service.kinds == [True, False]
        assert service.sound[1].startswith(b"".join(speech(0.2))), "from the caller's first word on"
        await speaking


@pytest.mark.parametrize("quiet", ["silent", "hiss"])
@arun
async def test_a_silent_caller_leaves_nobody(quiet: str) -> None:
    async with Bad("mute") as service:
        bus, fell = FrameBus(), Fell()
        listening = asyncio.ensure_future(conversation(line_stt(fell)).listen(bus, TurnTimings()))
        await feed(bus, noise(5.0, 40 if quiet == "silent" else 900))
        assert not listening.done() and not fell.yes and service.kinds == [True]
        listening.cancel()
        await asyncio.gather(listening, return_exceptions=True)


@arun
async def test_a_service_that_answers_is_kept_however_long_they_speak() -> None:
    async with Bad("ok") as service:
        bus, fell = FrameBus(), Fell()
        speaking = asyncio.ensure_future(feed(bus, speech(3.0)))
        assert await asyncio.wait_for(conversation(line_stt(fell)).listen(bus, TurnTimings()), 8) == SAID
        await speaking
        assert not fell.yes and service.kinds == [True]


@arun
async def test_turns_of_speech_that_come_back_empty_end_on_the_spare() -> None:
    async with Bad("empty") as service:
        fell = Fell()

        async def turn(frames: Iterator[bytes]) -> Any:
            bus = FrameBus()
            speaking = asyncio.ensure_future(feed(bus, frames))
            try:
                await asyncio.sleep(1.0)   # (all of it waits when the line opens: the fake answers after a few pieces)
                return await asyncio.wait_for(conversation(line_stt(fell)).listen(bus, TurnTimings()), 8)
            finally:
                speaking.cancel()

        for n in range(EMPTY_FINALS):
            fell.empty = n
            assert not fell.yes
            said = await turn(speech(3.0))
        assert said == SAID and fell.yes and service.kinds == [True] * EMPTY_FINALS + [False]


@arun
async def test_a_whole_call_is_not_deaf() -> None:
    async with Bad("mute") as service:
        parts, fell = parts_for(), Fell()
        parts.line_stt_for = lambda lang: line_stt(fell)
        parts.stt_for = lambda lang: SarvamRealtimeStt("k", language=lang, spare=V3)
        call = await LineCall(parts).start()
        await call.after_opening()
        for _ in range(8):   # (a simulated caller sends all of one sound at once: the time passes between them)
            await call.say(400)
            await asyncio.sleep(0.4)
        out = await call.result(30)
        said = [t["text"] for t in out.transcript]
        assert SAID in said and "We open at nine. Come any time." in said and persona.CALL_CHECK_IN["en"] not in said[: said.index(SAID)]
        assert fell.yes and service.kinds[0] and not any(service.kinds[1:])


# ---- an ending joined with a hyphen ----------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("wrote", "read"), [
    ("మీ manager-తో మాట్లాడొచ్చా?", "మీ manager తో మాట్లాడొచ్చా?"), ("Monday 11-కి వస్తాను.", "Monday 11 కి వస్తాను."), ("black color-ನಲ್ಲಿದೆಯಾ?", "black color ನಲ್ಲಿದೆಯಾ?"), ("owner-से बात", "owner से बात"),
    ("X-ray ఉందా", "X-ray ఉందా"), ("10-12 గంటలకి", "10-12 గంటలకి"), ("- హలో", "- హలో"), ("T-shirt-లు", "T-shirt లు"), ("ఒకటి-రెండు", "ఒకటి-రెండు"), ("", ""),
])
def test_a_hyphen_before_an_ending_is_a_space(wrote: str, read: str) -> None:
    assert without_hyphens(wrote) == read


@arun
async def test_the_call_gets_the_text_without_it(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("tests.test_call_word_hints_line.SAID", "owner-తో మాట్లాడాలి")
    async with Bad("ok"):
        bus = FrameBus()
        speaking = asyncio.ensure_future(feed(bus, speech(1.0)))
        assert await asyncio.wait_for(conversation(line_stt()).listen(bus, TurnTimings()), 8) == "owner తో మాట్లాడాలి"
        await speaking
