"""3 Dec 2026, the Bhavani test call: a question the caller asked over the tail of our answer (two ignored sounds of 400 and 340 ms, 1 s before the answer ended) was thrown away with everything else that came in while we talked
(`bus.drop_before(0.0)` at the end of every turn), so the caller had to ask again. Now the line says how much of the audio to keep; the session keeps it. No network."""

# ruff: noqa: E501
from __future__ import annotations

import asyncio

import pytest

from app.browser_voice.audio import IN_RATE, PREROLL_S, FrameBus
from app.browser_voice.session import VoiceSession
from app.telephony import call_session as cs
from app.telephony.line import TAIL_KEEP_S, TAIL_MAX_S
from tests.test_dv_browser_voice import arun
from tests.test_ph_line import drain, keep_speaking, speaking_line


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def _frame(ms: int = 20) -> bytes:
    return b"\x10\x00" * (IN_RATE * ms // 1000)


def test_the_bus_keeps_what_the_session_asks_for_and_drops_the_rest() -> None:
    clock = FakeClock()
    bus = FrameBus(clock)
    for _ in range(100):   # 2 s of the caller's audio, one 20 ms frame at a time
        bus.push(_frame())
        clock.now += 0.02
    kept_all = len(bus._frames)  # noqa: SLF001
    assert bus.drop_before(0.0) == kept_all and len(bus._frames) == 0, "today's end of a turn: everything that came in while we talked is dropped"
    clock.now = 1000.0
    bus2 = FrameBus(clock)
    for _ in range(100):
        bus2.push(_frame())
        clock.now += 0.02
    bus2.drop_before(1.0)   # the 1.0 s the line asked to keep (the question's start and everything after it)
    assert 45 <= len(bus2._frames) <= 55, "about the last second of 20 ms frames survives"  # noqa: SLF001


def test_the_base_session_keeps_nothing_and_the_call_session_asks_the_line() -> None:
    class Line:
        def __init__(self, seconds: float) -> None:
            self.seconds = seconds

        def kept_sound_s(self) -> float:
            return self.seconds

    class Sock:
        def __init__(self, seconds: float) -> None:
            self._line = Line(seconds)

    assert VoiceSession._kept_after_turn_s(object()) == 0.0, "a browser: the microphone carries our own voice, nothing is kept"  # type: ignore[arg-type]
    holder = type("S", (), {"socket": Sock(1.4)})()
    assert cs.CallVoiceSession._kept_after_turn_s(holder) == 1.4
    assert cs.CallVoiceSession._kept_after_turn_s(type("S", (), {"socket": Sock(0.0)})()) == 0.0
    assert cs.CallVoiceSession._kept_after_turn_s(type("S", (), {"socket": None})()) == 0.0


@pytest.mark.serial   # real time: the line's grace periods and drain() wait on the clock, so this runs alone after the parallel tests (a rerun that passes is not a fix)
@arun
async def test_a_word_length_sound_that_was_ignored_while_we_talked_is_kept_once() -> None:
    line, sim, logs = await speaking_line()
    try:
        keep_speaking(line)
        await asyncio.sleep(0.33)   # the first 300 ms of our own speech never count
        await sim.speak_for(500)    # long enough to be words, no word had arrived: ignored
        await sim.quiet_for(300)
        await drain(line)
        assert line.interruptions == {"stopped": 0, "ignored": 1}
        kept = line.kept_sound_s()
        assert 0.75 <= kept <= 1.2, kept   # 500 ms of sound + 300 ms of quiet after it + a 300 ms lead-in, in AUDIO seconds
        assert line.kept_sound_s() == 0.0, "read once: the sound belongs to the next listen"
        await sim.close()
    finally:
        logs.close()


@pytest.mark.serial   # real time
@arun
async def test_a_short_blip_and_a_silent_turn_keep_nothing() -> None:
    line, sim, logs = await speaking_line()
    try:
        assert line.kept_sound_s() == 0.0, "nothing was heard"
        keep_speaking(line)
        await asyncio.sleep(0.33)
        await sim.speak_for(250)    # shorter than 350 ms: a 'haan', a cough, a click
        await sim.quiet_for(300)
        await drain(line)
        assert line.interruptions["ignored"] == 1 and line.kept_sound_s() == 0.0
        await sim.close()
    finally:
        logs.close()


@pytest.mark.serial   # real time
@arun
async def test_the_log_case_two_ignored_runs_of_400_and_340_ms_are_kept_from_the_first() -> None:
    """Call 4d669cab, 91.6 s and 92.2 s: 400 ms (loud) then 340 ms, 570 ms apart, ~1 s before the answer ended."""
    line, sim, logs = await speaking_line()
    try:
        keep_speaking(line)
        await asyncio.sleep(0.33)
        await sim.speak_for(400)
        await sim.quiet_for(570)
        await sim.speak_for(300)   # (the log's 340 ms run: shorter than 350 ms, so on its own it is not kept)
        await sim.quiet_for(300)
        await drain(line)
        assert line.interruptions["stopped"] == 0 and line.interruptions["ignored"] == 2   # 400 ms (kept) and a shorter one (not on its own)
        kept = line.kept_sound_s()
        assert 1.6 <= kept <= 2.1, kept   # from the start of the 400 ms run: both runs, the quiet between them (570 ms) and the end quiet
        await sim.close()
    finally:
        logs.close()


@pytest.mark.serial   # real time
@arun
async def test_a_sound_that_ended_long_ago_or_a_stop_is_not_kept_and_the_amount_is_capped() -> None:
    line, sim, logs = await speaking_line()
    try:
        line.bytes_in = 32000 * 40   # 40 s of the caller's audio so far
        now = line._heard_s()  # noqa: SLF001
        line._ignored_run = (now - 9.0, now - (TAIL_KEEP_S + 0.5))  # noqa: SLF001
        assert line.kept_sound_s() == 0.0, "older than TAIL_KEEP_S: dropped as before"
        line._ignored_run = (now - 30.0, now - 1.0)  # noqa: SLF001
        assert line.kept_sound_s() == TAIL_MAX_S, "never more than TAIL_MAX_S"
        line._talk_ms, line._stopped_run, line._run_start = 800, True, now - 1.0  # noqa: SLF001
        assert line.kept_sound_s() == 0.0, "a sound that stopped the voice is the next turn already (the preroll keeps its start)"
        assert PREROLL_S == 0.3
        await sim.close()
    finally:
        logs.close()
