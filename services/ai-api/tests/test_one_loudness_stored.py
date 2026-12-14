"""Stored voice audio is at the same level as live speech (30 Nov 2026): fillers are levelled as
they are loaded, and the committed samples are levelled files."""

from __future__ import annotations

import math
import shutil
import subprocess
from pathlib import Path

import pytest

from app.conversation.fillers import FillerBank
from app.voice import loudness

DATA = Path(__file__).resolve().parents[1] / "app" / "conversation" / "data"


def _off_db(pcm: bytes) -> float:
    return 20 * math.log10(loudness.voiced_rms(pcm) / loudness.TARGET_RMS)


def test_every_filler_of_every_voice_comes_out_at_the_level() -> None:
    bank = FillerBank.from_disk()
    assert len(bank._audio) >= 40  # noqa: SLF001
    for (_, voice), clips in bank._audio.items():  # noqa: SLF001
        for text, pcm in clips.items():
            # 2.5 dB: the 14 Dec situation clips rendered by the owner (te-sarika's soft delivery sits 1.4 to 2.1 dB under)
            assert abs(_off_db(pcm)) <= 2.5, (voice, text, _off_db(pcm))
            assert loudness.peak_of(pcm) <= loudness.CEILING, voice


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg to read the mp3 files")
def test_the_stored_samples_of_the_voices_people_compare_are_at_one_level() -> None:
    names = ["te-sarika", "te-bhavani", "te-kavitha", "te-ramya", "styles/te-sarika.friendly.te"]
    for name in names:
        out = subprocess.run(  # noqa: S603
            ["ffmpeg", "-v", "error", "-i", str(DATA / "samples" / f"{name}.mp3"),  # noqa: S607
             "-f", "s16le", "-ac", "1", "-ar", "24000", "-"],
            capture_output=True, check=True,
        ).stdout
        assert abs(_off_db(out)) <= 2.0, (name, _off_db(out))
