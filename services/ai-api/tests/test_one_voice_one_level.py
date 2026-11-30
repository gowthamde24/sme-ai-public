"""One reply, one voice, one level (owner, 30 Nov 2026: "సరే అండీ" sounded like another voice and the
first word was sometimes very loud). A short opener is spoken with the words after it, in one
request; a voice's level is learned once and kept, and a soft first syllable is never blown up."""

from __future__ import annotations

import array
import asyncio
import math
from collections.abc import AsyncIterator

import pytest

from app.conversation.chunker import ClauseBuffer
from app.conversation.fallback import FallbackTts
from app.conversation.voices import VoiceChoice, default_config
from app.voice import loudness as ld


def pieces(*deltas: str) -> list[str]:
    buffer = ClauseBuffer()
    out = [p for d in deltas for p in buffer.feed(d)]
    return out + buffer.flush()


@pytest.mark.parametrize("opener", [
    "సరే అండీ,", "హా అండీ,", "అవును అండీ,", "తప్పకుండా అండీ.", "హా!", "Okay, sure.",
    "Yes, sir,", "हाँ जी,", "ಸರಿ,",
])
def test_an_opener_is_never_sent_alone(opener: str) -> None:
    got = pieces(opener + " ", "మీకు ఏ రకం చీరలు కావాలో చెప్పండి. ", "Photos పంపనా?")
    assert got[0].startswith(opener) and len(got[0]) > len(opener) + 3, got
    assert " ".join(got).split() == f"{opener} మీకు ఏ రకం చీరలు కావాలో చెప్పండి. Photos పంపనా?".split()


def test_a_reply_that_is_only_an_opener_is_still_spoken_when_the_reply_ends() -> None:
    assert pieces("సరే అండీ.") == ["సరే అండీ."]
    assert pieces("Bye!") == ["Bye!"]


def test_the_wait_is_short_when_no_mark_follows() -> None:
    got = pieces("సరే అండీ, " + "మాట " * 30)
    assert len(got[0]) <= 36 and got[0].startswith("సరే అండీ, మాట")


def test_a_full_first_clause_still_goes_at_once() -> None:
    buffer = ClauseBuffer()
    assert buffer.feed("మా దగ్గర ఆ చీర ఉందండీ, ") == ["మా దగ్గర ఆ చీర ఉందండీ,"]


def _tone(amplitude: int, ms: int, rate: int = 24000) -> bytes:
    angle = 2 * math.pi * 220 / rate
    wave = (int(amplitude * math.sin(angle * i)) for i in range(rate * ms // 1000))
    return array.array("h", wave).tobytes()


def _loudness_db(pcm: bytes) -> float:
    return 20 * math.log10(ld.voiced_rms(pcm) / ld.TARGET_RMS)


@pytest.mark.parametrize("size", [960, 1920, 4800])
def test_a_soft_first_syllable_does_not_make_the_first_word_loud(size: int) -> None:
    # 60 ms of a soft start, then the word at the voice's own level, in the pieces an engine sends
    audio = _tone(900, 60) + _tone(4300, 900)
    norm = ld.StreamNormaliser()
    out = b"".join(norm.process(audio[i : i + size]) for i in range(0, len(audio), size))
    start, later = out[2880 : 2880 + 12000], out[-12000:]
    assert _loudness_db(start) - _loudness_db(later) < 2.0
    assert abs(_loudness_db(later)) < 1.5


class _Engine:
    sample_rate = 24000

    def __init__(self) -> None:
        self.first_amplitude = 4300

    async def stream(self, text: str, language: str) -> AsyncIterator[bytes]:
        for _ in range(8):
            yield _tone(self.first_amplitude, 100)

    def set_pace(self, pace: float) -> None:
        pass

    async def prewarm(self) -> None:
        pass


def test_the_next_reply_and_the_next_piece_start_at_the_level_the_voice_already_has() -> None:
    engine = _Engine()

    def factory(choice: VoiceChoice, language: str) -> _Engine:
        return engine

    tts = FallbackTts(default_config(), factory, chosen={"te": "te-ramya"}, gender="female")

    async def say() -> bytes:
        return b"".join([c async for c in tts.stream("నమస్కారం అండీ", "te")])

    async def go() -> tuple[bytes, bytes]:
        tts.begin_turn()
        first = await say()
        tts.begin_turn()
        engine.first_amplitude = 1500   # the next piece starts softly, as an opening syllable does
        return first, await say()

    first, second = asyncio.run(go())
    jump = ld.rms_of(second[:4800]) / 1500
    usual = ld.rms_of(first[-4800:]) / 4300
    assert 20 * math.log10(jump / usual) < 2.0, "the gain was not set afresh from the soft start"
