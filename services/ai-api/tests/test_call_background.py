"""The call's background is heard (30 Nov 2026): it goes on in the pauses of a phone call without
ever counting as the assistant speaking, and a rehearsal tells the browser what to loop."""

from __future__ import annotations

import asyncio
import math
import shutil
import subprocess
from typing import Any

import pytest

from app.telephony import ambience, background_samples
from app.telephony.line import PhoneLine
from app.voice import loudness


def _db(rms: float) -> float:
    return 20 * math.log10(rms / 32768)


def test_the_calibrated_level_and_the_default_over_it_and_off_stays_off() -> None:
    """The audio is calibrated 25 to 30 dB under speech (the level of a saved -24). Since 1 Dec 2026
    the DEFAULT is 7 dB over that (the owner's ear on the website sample): about 19 dB under the
    voice in the pauses and 23 under it while it speaks."""
    pauses = ambience.BED_DB
    speaking = ambience.BED_DB + ambience.DUCK_DB
    assert -30.0 <= speaking <= pauses <= -25.0
    assert ambience.browser_bed("off", None) is None
    assert ambience.load_bed("off") is None
    got = ambience.browser_bed("shop", background_samples.sample_url("shop"))
    assert got is not None and got["url"] == "/v1/background-samples/shop.mp3"
    voice = _db(loudness.TARGET_RMS)
    at_default = voice + pauses + ambience.volume_change_db(None)
    assert abs(ambience.PREVIEW_DBFS + float(str(got["gain_db"])) - at_default) < 0.2
    assert pauses + ambience.volume_change_db(None) == -19.0
    assert float(str(got["speaking_gain_db"])) == pytest.approx(
        float(str(got["gain_db"])) + ambience.DUCK_DB)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg to read the mp3 files")
def test_the_stored_loops_are_at_the_level_the_gains_assume() -> None:
    for sound in ambience.BACKGROUNDS:
        if sound == "off":
            continue
        pcm = subprocess.run(  # noqa: S603
            ["ffmpeg", "-v", "error", "-i", str(background_samples.PREVIEWS / f"{sound}.mp3"),  # noqa: S607
             "-f", "s16le", "-ac", "1", "-ar", "8000", "-"],
            capture_output=True, check=True,
        ).stdout
        assert abs(_db(loudness.rms_of(pcm)) - ambience.PREVIEW_DBFS) < 1.0, sound


class _Wire:
    def __init__(self) -> None:
        self.sent: list[str] = []

    async def send_text(self, text: str) -> None:
        self.sent.append(text)


def _line(clock: list[float]) -> tuple[Any, _Wire]:
    wire = _Wire()
    line: Any = PhoneLine.__new__(PhoneLine)
    line._clock = lambda: clock[0]  # noqa: SLF001
    line._play_until, line._bed_until, line._speech_began = 0.0, 0.0, -1e9  # noqa: SLF001
    line._pending, line._sent = bytearray(), bytearray()  # noqa: SLF001
    line._closed, line.taken_over, line.rate, line.chunk = False, False, 8000, 320
    line.start = type("S", (), {"stream_sid": "s"})()
    line._wire = wire  # noqa: SLF001
    line._p = type("P", (), {"media_message": staticmethod(lambda sid, c, r: f"media:{len(c)}")})()
    line.ambience = ambience.load_bed("shop", 8000)
    line.bed_chunks_out = 0
    return line, wire


def test_in_a_pause_the_bed_is_sent_one_piece_at_a_time_and_is_never_our_speaking() -> None:
    clock = [10.0]
    line, wire = _line(clock)

    async def run() -> None:
        for _ in range(5):
            wait = await line.fill_one()
            assert 0 < wait <= 0.02 + 1e-9
            clock[0] += wait

    asyncio.run(run())
    assert wire.sent == ["media:320"] * 5 and line.bed_chunks_out == 5
    assert line._play_until == 0.0 and line._speech_began == -1e9 and line._sent == b""  # noqa: SLF001
    assert not line.playing()


def test_nothing_while_we_speak_while_a_person_has_the_call_or_after_the_end() -> None:
    clock = [10.0]
    line, wire = _line(clock)
    line._play_until = 11.0  # noqa: SLF001 - our words are still playing
    asyncio.run(line.fill_one())
    line._play_until, line.taken_over = 0.0, True  # noqa: SLF001
    asyncio.run(line.fill_one())
    line.taken_over, line.ambience = False, None
    asyncio.run(line.fill_one())
    line.ambience = ambience.load_bed("shop", 8000)
    line._closed = True  # noqa: SLF001
    asyncio.run(line.fill_one())
    assert wire.sent == []
