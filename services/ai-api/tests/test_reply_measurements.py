"""1 Dec 2026: the call logs did not hold the wait that ends the caller's turn (`wait_end_of_turn_ms` read 0 on every real reply) or anything about the line. These measurements decide nothing: they are numbers on the log."""

# ruff: noqa: E501

from __future__ import annotations

import array
import asyncio
import logging
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from app.browser_voice.audio import IN_RATE, OUT_RATE, FrameBus
from app.conversation.fakes import FakeAudioSource, FakeLlm, FakePlayout, FakeStt, FakeTts
from app.conversation.parts import TurnTimings
from app.conversation.pipeline import Conversation, Session  # type: ignore[attr-defined]
from app.telephony import exotel
from app.telephony.line import PhoneLine
from app.telephony.pcm import tone
from tests.test_ph_line import connected


class Clock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def pcm(level: int, ms: int) -> bytes:
    return array.array("h", [level, -level] * (IN_RATE * ms // 2000)).tobytes()


def test_the_bus_knows_when_the_last_loud_slice_arrived() -> None:
    clock = Clock()
    bus = FrameBus(clock)
    assert bus.last_voice_at is None
    bus.push(pcm(3000, 100))
    assert bus.last_voice_at == pytest.approx(100.0)
    clock.now = 100.5
    bus.push(pcm(40, 100))   # quiet: nothing moves
    assert bus.last_voice_at == pytest.approx(100.0)
    clock.now = 101.0
    bus.push(pcm(3000, 40) + pcm(40, 60))   # loud then quiet inside one piece: the loud part ended 60 ms before it arrived
    assert bus.last_voice_at == pytest.approx(101.0 - 0.06)


def test_the_phone_lines_own_level_raises_the_bar_and_the_audio_is_untouched() -> None:
    clock = Clock()
    bus = FrameBus(clock)
    bus.voice_threshold = lambda: 1500.0
    bus.push(pcm(900, 100))   # a hiss under this line's bar
    assert bus.last_voice_at is None
    bus.push(pcm(2500, 100))
    assert bus.last_voice_at is not None and bus.bytes_in == 2 * len(pcm(0, 100)) and bus.recent() == pcm(900, 100) + pcm(2500, 100)


def test_the_new_numbers_and_the_old_ones() -> None:
    tm = TurnTimings(end_of_speech_at=10.0, eot_at=10.0, final_at=10.15, first_audio_at=11.0, last_voice_at=9.62)
    assert tm.eot_ms == 0 and tm.heard_quiet_ms == pytest.approx(380) and tm.from_last_voice_ms == pytest.approx(1380) and tm.total_ms == pytest.approx(1000), "the old numbers keep their meaning"
    assert TurnTimings(end_of_speech_at=1.0, eot_at=1.0, first_audio_at=2.0).heard_quiet_ms is None, "unknown is unknown, never 0"
    tm.filler_at = 10.6
    assert tm.from_last_voice_ms == pytest.approx(980)


def test_the_line_says_when_a_turn_left_and_how_late_the_played_word_came(caplog: pytest.LogCaptureFixture) -> None:
    async def run() -> tuple[PhoneLine, float, float | None]:
        line, sim = await connected()
        before = line._clock()   # noqa: SLF001
        assert line.first_sent_at_or_after(before) is None
        await line.send_bytes(tone(300.0, 200, OUT_RATE))
        await line.flush()
        sent = line.first_sent_at_or_after(before)
        with caplog.at_level(logging.INFO, logger="app.telephony.line"):
            line._on_event(exotel.Mark(f"turn-{line._seq}"))   # noqa: SLF001
            line._on_event(exotel.Mark(f"turn-{line._seq}"))   # noqa: SLF001 - the same word twice: logged once
            line._on_event(exotel.Mark("+910000000000"))   # noqa: SLF001 - a name we did not send is never written
        return line, before, sent

    line, before, sent = asyncio.run(run())
    assert sent is not None and sent >= before and line.first_sent_at_or_after(sent + 60) is None
    said = [r.getMessage() for r in caplog.records if "phone_mark_played" in r.getMessage()]
    assert len(said) == 1 and re.fullmatch(r"phone_mark_played mark=turn-\d+ late_ms=-?\d+", said[0]), said


def test_a_turn_the_caller_cut_off_is_not_measured(caplog: pytest.LogCaptureFixture) -> None:
    async def run() -> None:
        line, _sim = await connected()
        await line.send_bytes(tone(300.0, 400, OUT_RATE))
        await line.flush()
        line._last_clear_at = line._clock() + 1   # noqa: SLF001
        with caplog.at_level(logging.INFO, logger="app.telephony.line"):
            line._on_event(exotel.Mark(f"turn-{line._seq}"))   # noqa: SLF001

    asyncio.run(run())
    assert not [r for r in caplog.records if "phone_mark_played" in r.getMessage()]


def test_the_report_tool_still_reads_a_new_turn_line_and_an_old_one() -> None:
    root = Path(__file__).resolve().parents[3] / "scripts"
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]); import call_latency_report as r\n"
        "old = 'phone_turn n=1 wait_end_of_turn_ms=0 transcript_ms=125 model_first_token_ms=617 voice_first_audio_ms=333 since_transcript_ms=1157 to_first_sound_ms=1282 route_ms=54 piece_wait_ms=153 tier=strong engine=sarvam_v4 filler=False speculative=False interrupted=False held_ms=0 lang=te'\n"
        "new = old.replace('wait_end_of_turn_ms=0', 'wait_end_of_turn_ms=410') + ' quiet_set_ms=350 from_last_voice_ms=1692 send_wait_ms=3'\n"
        "for line in (old, new):\n"
        "    m = r.LINE.search(line); assert m and m.groups()[-1] == 'te', line\n"
        "print('ok')\n"
    )
    done = subprocess.run([sys.executable, "-I", "-c", code, str(root)], capture_output=True, text=True, check=False)   # noqa: S603 - our own interpreter and our own words
    assert done.returncode == 0 and done.stdout.strip() == "ok", done.stderr


@pytest.mark.parametrize("heard_at", [3.25, None])
def test_the_conversation_loop_puts_the_wait_on_the_turn(heard_at: float | None) -> None:
    """Through the loop itself: the quiet the recogniser was told to wait, and when the caller was last heard (when the source knows it; when it does not, the turn says so and no 0 is made up)."""

    class Source(FakeAudioSource):
        last_voice_at: float | None = heard_at

    async def run() -> TurnTimings:
        conv = Conversation(stt=FakeStt(), llm=FakeLlm(("Okay. ",)), tts=FakeTts(chunks=1, chunk_ms=20), playout=FakePlayout(), session=Session(system="s", language="te"), models={"fast": "m", "strong": "m"}, clock=lambda: 4.0)
        tm = TurnTimings()
        assert await conv.listen(Source(), tm)
        return tm

    tm = asyncio.run(run())
    assert tm.last_voice_at == heard_at and tm.heard_quiet_ms == (None if heard_at is None else pytest.approx(750.0))
    assert tm.quiet_set_ms is None, "the loop without semantic turns sets no quiet of its own"


def test_with_semantic_turns_the_quiet_that_was_asked_for_is_kept() -> None:
    class Stt(FakeStt):
        def set_silence_ms(self, ms: int) -> None:
            self.silence_ms = ms

    async def run() -> tuple[TurnTimings, int]:
        stt = Stt()
        conv = Conversation(stt=stt, llm=FakeLlm(("Okay. ",)), tts=FakeTts(chunks=1, chunk_ms=20), playout=FakePlayout(), session=Session(system="s", language="te"), models={"fast": "m", "strong": "m"}, semantic_turns=True)
        tm = TurnTimings()
        assert await conv.listen(FakeAudioSource(trailing_ms=900), tm)
        return tm, stt.silence_ms

    tm, told = asyncio.run(run())
    assert tm.quiet_set_ms == told == 350


def test_a_whole_call_writes_the_new_numbers_on_each_replys_log_line(caplog: pytest.LogCaptureFixture) -> None:
    """A whole call on the simulated telephone: the reply's `phone_turn` line carries a real wait (not the old constant 0), the quiet asked for, the time from the caller's last sound, and the line's send wait."""
    from tests.test_ph_call import Call, parts_for, until  # type: ignore[attr-defined]

    async def run() -> None:
        call = await Call(parts_for()).start()
        await call.after_opening()
        await call.say()
        await until(lambda: any("phone_turn n=1 " in r.getMessage() for r in caplog.records), 8)
        await call.sim.hang_up()
        await call.result()

    with caplog.at_level(logging.INFO):
        asyncio.run(run())
    line = next(r.getMessage() for r in caplog.records if "phone_turn n=1 " in r.getMessage())
    got = dict(re.findall(r"(\w+)=(\S+)", line))
    assert got["wait_end_of_turn_ms"] != "-" and 0 <= int(got["wait_end_of_turn_ms"]) < 5000, line   # (the simulator runs with no real-time pace, so the wait itself is tiny)
    assert got["quiet_set_ms"] == "-", "this fake recogniser cannot be told a quiet; the real one can (tested through the loop above)"
    assert int(got["from_last_voice_ms"]) >= int(got["wait_end_of_turn_ms"]) and int(got["send_wait_ms"]) >= 0, line


# ---- the early-start SHADOW measurement: it only looks ----------------------------------------------------------------------------------------------
class PartialStt(FakeStt):
    """Says words as partials, then that the caller stopped, then the final words (which may differ)."""

    def __init__(self, partial: str, final: str) -> None:
        super().__init__(final)
        self.partial = partial

    async def events(self, frames: Any) -> Any:
        from app.conversation.parts import SttEvent

        async for _ in frames:
            pass
        yield SttEvent("speech_start")
        yield SttEvent("partial", self.partial)
        yield SttEvent("speech_end")
        yield SttEvent("final", self.text)


@pytest.mark.parametrize("partial,final,expected", [
    ("ఈ saree ధర ఎంత అండీ", "ఈ saree ధర ఎంత అండీ?", "same"),
    ("ఈ saree ధర ఎంత అండీ", "ఈ saree ధర ఎంత అండి", "differs"),
    ("ఈ saree", "ఈ saree ధర ఎంత అండీ?", "short"),
    ("", "ఈ saree ధర ఎంత అండీ?", "-"),
])
def test_the_shadow_says_what_an_early_start_would_have_met_and_starts_nothing(partial: str, final: str, expected: str) -> None:
    async def run() -> tuple[TurnTimings, Conversation]:
        conv = Conversation(stt=PartialStt(partial, final), llm=FakeLlm(("Okay. ",)), tts=FakeTts(chunks=1, chunk_ms=20), playout=FakePlayout(), session=Session(system="s", language="te"), models={"fast": "m", "strong": "m"})
        tm = TurnTimings()
        assert await conv.listen(FakeAudioSource(), tm)
        return tm, conv

    tm, conv = asyncio.run(run())
    assert tm.shadow == expected
    assert conv.speculations == {"started": 0, "used": 0, "dropped": 0}, "the shadow starts nothing"
    assert tm.speculative is False and tm.reply_text == "" and tm.first_audio_at is None, "no model was asked, nothing was spoken"


def test_the_word_comparison_keeps_vowel_signs_and_still_ignores_marks_and_case() -> None:
    from app.conversation.pipeline import _same_words

    assert _same_words("ఈ saree ధర ఎంత అండీ?", "ఈ Saree ధర ఎంత అండీ") and _same_words("क्या आप AI हैं", "क्या आप ai हैं?")
    assert not _same_words("ఈ saree ధర ఎంత అండీ", "ఈ saree ధర ఎంత అండి") and not _same_words("ధర", "దర") and not _same_words("हैं", "है")
