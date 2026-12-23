#!/usr/bin/env python3
"""What does the recogniser really do with a caller who speaks another language than the line's? (23 Dec 2026; app/telephony/language_ear.py) OPT-IN, PAID: never run by the tests or CI.

    python scripts/call_language_check.py CLIPS_DIR                          # counts the clips and prints the cost; sends nothing
    SARVAM_API_KEY=... python scripts/call_language_check.py CLIPS_DIR --spend  # sends them

CLIPS_DIR holds 16 kHz mono 16-bit WAV files named by the language spoken: te-01.wav, kn-01.wav, hi-01.wav, en-01.wav ... Synthetic or our own recordings ONLY, never a real caller's audio. Each clip is played in real time,
narrowed to the telephone's 8 kHz, to two recognisers as a call does it: one locked to the line's language and the detector. Printed per clip: which script the locked one wrote, what the detector heard and how sure it
was, how many points the turn is worth, and how much later than the locked one the detector finished (the reply waits at most WAIT_S for it). Counts and codes only, no words."""

# ruff: noqa: E501

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
import wave
from collections.abc import AsyncIterator
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "ai-api"))
from app.assistant.language import _counts
from app.conversation.parts import SttEvent
from app.conversation.providers import SarvamRealtimeStt
from app.telephony.language_ear import MIN_CONFIDENCE, OPEN_AFTER_S, WAIT_S, points
from app.telephony.pcm import Resampler

RUPEES_PER_MINUTE = 0.50   # Sarvam's list price for speech to text, pay as you go
RATE, FRAME, QUIET_S = 16000, 640, 1.5
MAX_MINUTES = 15.0         # a run never sends more than this


def read(path: Path) -> bytes:
    with wave.open(str(path)) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (RATE, 1, 2):
            raise SystemExit(f"{path.name}: must be 16 kHz mono 16-bit")
        return w.readframes(w.getnframes())


async def played(pcm: bytes) -> AsyncIterator[bytes]:
    began = time.monotonic()
    pcm += b"\0" * int(QUIET_S * RATE) * 2
    for i, at in enumerate(range(0, len(pcm), FRAME)):
        await asyncio.sleep(max(0.0, began + i * FRAME / 2 / RATE - time.monotonic()))
        yield pcm[at : at + FRAME]


async def final(key: str, language: str, model: str, pcm: bytes, wait_s: float) -> tuple[SttEvent | None, float]:
    """The final words and when they came (the clock). The second connection opens a little later, as on a call."""
    await asyncio.sleep(wait_s)
    async for ev in SarvamRealtimeStt(key, language=language, model=model).events(played(pcm)):
        if ev.kind == "final":
            return ev, time.monotonic() - wait_s   # (played in real time from its own start: the head start is taken off)
    return None, time.monotonic() - wait_s


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("clips", type=Path)
    ap.add_argument("--line", default="te", help="the line's language (the locked recogniser)")
    ap.add_argument("--model", default="saaras:v3-realtime", choices=("saaras:v3-realtime", "saaras:v4"))
    ap.add_argument("--spend", action="store_true", help="really send the audio (paid)")
    args = ap.parse_args()
    clips = [(p, read(p)) for p in sorted(args.clips.glob("*.wav"))]
    minutes = sum(len(pcm) / 2 / RATE + QUIET_S for _, pcm in clips) * 2 / 60
    print(f"{len(clips)} clips, {minutes:.1f} minutes sent (both recognisers), about Rs {minutes * RUPEES_PER_MINUTE:.2f}")
    if minutes > MAX_MINUTES:
        raise SystemExit(f"more than {MAX_MINUTES:.0f} minutes: use fewer clips")
    if not args.spend:
        print("nothing was sent (add --spend)")
        return 0
    key = os.environ.get("SARVAM_API_KEY", "")
    if not key:
        raise SystemExit("SARVAM_API_KEY is not set")
    right = sure = 0
    for path, wide in clips:
        spoken = path.name.split("-")[0]
        narrow = Resampler(RATE, 8000).process(wide)
        pcm = Resampler(8000, RATE).process(narrow)
        (locked, locked_at), (auto, auto_at) = await asyncio.gather(final(key, args.line, args.model, pcm, 0.0), final(key, "auto", args.model, pcm, OPEN_AFTER_S))
        letters = {lang: n for lang, n in _counts(locked.text)[0].items() if n} if locked else {}
        heard, how_sure = (auto.language, auto.confidence) if auto else (None, None)
        right += heard == spoken
        sure += heard == spoken and how_sure is not None and how_sure >= MIN_CONFIDENCE
        print(f"{path.stem:16} spoken={spoken} locked_letters={letters} heard={heard} confidence={how_sure} points={points(heard, auto.text) if auto and heard else 0} detector_later_ms={round((auto_at - locked_at) * 1000)}")
    print(f"right {right}/{len(clips)}, right and sure (>= {MIN_CONFIDENCE}) {sure}/{len(clips)}; the reply waits at most {round(WAIT_S * 1000)} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
